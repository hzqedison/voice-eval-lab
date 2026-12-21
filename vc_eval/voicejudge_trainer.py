"""Custom 6.8 MB VC-specific VoiceJudge TransformerHead training pipeline.

Reuses the exact frozen Chinese HuBERT-Base backbone (`ASLP-lab/voicejudge-chinese-hubert-base`)
and trains ONLY the lightweight `VoiceJudgeHead` (`layer_logits`, `projection.*`, `head.*`)
on pairwise blind-listening judgments with margin-weighted Bradley-Terry logistic loss and
strict prompt/speaker-grouped train/validation splitting.

All PyTorch / Transformers imports are intentionally lazy so importing this module stays torchless.
"""

from __future__ import annotations

import json
import math
import random
from collections import defaultdict
from datetime import datetime
from pathlib import Path
from typing import Any, Dict, List, Optional, Sequence, Tuple

import numpy as np
import pandas as pd

from .audio_io import load_audio_single, select_active_window_starts
from .human_aligner import compute_pair_confidence_weights, parse_rich_votes
from .metrics_voicejudge import (
    DEFAULT_HOP_SEC,
    DEFAULT_MAX_WINDOWS,
    DEFAULT_WIN_SEC,
    SAMPLE_RATE,
    VOICEJUDGE_SSL_REPO,
    _build_head_classes,
    _default_hf_cache_dir,
    _resolve_device_str,
    _resolve_ssl_dir,
    load_voicejudge_head_from_dir,
    normalize_voicejudge_mode,
    normalize_waveform_np,
)


def _resolve_audio_path(raw: str, audio_root: Optional[Path], base_dir: Path) -> str:
    p = Path(str(raw).strip())
    if p.is_file():
        return str(p.resolve())
    if audio_root is not None:
        cand = Path(audio_root) / p
        if cand.is_file():
            return str(cand.resolve())
        cand_name = Path(audio_root) / p.name
        if cand_name.is_file():
            return str(cand_name.resolve())
    cand_rel = base_dir / p
    if cand_rel.is_file():
        return str(cand_rel.resolve())
    return str(p)


def load_pairwise_training_manifest(
    path: Path,
    audio_root: Optional[Path] = None,
) -> List[Dict[str, Any]]:
    """Load pairwise judgments from `.csv`, `.jsonl`, or `.json` (including `blind_votes_*.csv`)."""
    p = Path(path)
    if not p.is_file():
        raise FileNotFoundError(f"Training manifest not found: {p}")

    ext = p.suffix.lower()
    raw_rows: List[dict] = []
    if ext == ".csv":
        df = pd.read_csv(p, encoding="utf-8-sig")
        raw_rows = df.where(pd.notna(df), None).to_dict(orient="records")
    elif ext == ".jsonl":
        for line in p.read_text(encoding="utf-8").splitlines():
            s = line.strip()
            if s:
                raw_rows.append(json.loads(s))
    elif ext == ".json":
        data = json.loads(p.read_text(encoding="utf-8"))
        if isinstance(data, list):
            raw_rows = list(data)
        elif isinstance(data, dict):
            raw_rows = list(data.get("pairs") or data.get("votes") or data.get("items") or [])
    else:
        raise ValueError(f"Unsupported manifest format: {ext} (use .csv, .jsonl, or .json)")

    parsed = parse_rich_votes(raw_rows)
    out: List[Dict[str, Any]] = []
    for row in parsed:
        pa = _resolve_audio_path(row["a"], audio_root, p.parent)
        pb = _resolve_audio_path(row["b"], audio_root, p.parent)
        out.append({
            "audio_a": pa,
            "audio_b": pb,
            "winner": row["winner"],
            "margin": row["margin"],
            "weight": float(row["weight"]),
            "group_id": str(row["group_id"] or ""),
        })
    return out


def split_pairs_grouped(
    pairs: Sequence[Dict[str, Any]],
    val_ratio: float = 0.2,
    seed: int = 42,
) -> Tuple[List[Dict[str, Any]], List[Dict[str, Any]], str]:
    """Split pairwise training data strictly by `group_id` (zero sentence/speaker leakage)."""
    n = len(pairs)
    if n <= 1:
        return list(pairs), [], "single_pair"

    explicit_groups = [str(p.get("group_id") or "").strip() for p in pairs]
    has_explicit = any(bool(g) for g in explicit_groups)
    if has_explicit:
        split_mode = "prompt_speaker_group"
        keys = [
            f"grp::{g}" if g else f"pair::{min(p['audio_a'], p['audio_b'])}||{max(p['audio_a'], p['audio_b'])}"
            for p, g in zip(pairs, explicit_groups)
        ]
    else:
        split_mode = "pair_disjoint"
        keys = [f"pair::{min(p['audio_a'], p['audio_b'])}||{max(p['audio_a'], p['audio_b'])}" for p in pairs]

    buckets: Dict[str, List[Dict[str, Any]]] = defaultdict(list)
    for k, item in zip(keys, pairs):
        buckets[k].append(item)

    uniq_keys = sorted(buckets.keys())
    if len(uniq_keys) < 2:
        return list(pairs), [], "single_group"

    rng = random.Random(int(seed))
    rng.shuffle(uniq_keys)
    n_val_groups = max(1, int(round(len(uniq_keys) * float(np.clip(val_ratio, 0.1, 0.4)))))
    if n_val_groups >= len(uniq_keys):
        n_val_groups = len(uniq_keys) - 1
    val_keys = set(uniq_keys[:n_val_groups])

    trn: List[Dict[str, Any]] = []
    val: List[Dict[str, Any]] = []
    for k in uniq_keys:
        if k in val_keys:
            val.extend(buckets[k])
        else:
            trn.extend(buckets[k])
    return trn, val, split_mode


def _select_segments(wav_16k: np.ndarray, eff_mode: str) -> List[np.ndarray]:
    arr = np.asarray(wav_16k, dtype=np.float32).reshape(-1)
    if arr.size < 1600:
        arr = np.pad(arr, (0, 1600 - arr.size))
    win_samples = int(DEFAULT_WIN_SEC * SAMPLE_RATE)
    if eff_mode == "full" or arr.size <= win_samples:
        return [arr]
    hop_samples = int(DEFAULT_HOP_SEC * SAMPLE_RATE)
    starts = select_active_window_starts(
        arr,
        sr=SAMPLE_RATE,
        win_samples=win_samples,
        hop_samples=hop_samples,
        max_windows=DEFAULT_MAX_WINDOWS,
        active_thresh=0.25,
        rms_thresh=0.01,
        include_tail=True,
        fallback_loudest=True,
    )
    if not starts:
        return [arr[:win_samples]]
    return [arr[int(st) : int(st) + win_samples] for st in starts]


def extract_frozen_hubert_features(
    audio_paths: Sequence[str],
    ssl_model: Any,
    device: str,
    mode: str = "win6s",
    ssl_layer_indices: Sequence[int] = (8, 12),
) -> Dict[str, List[Dict[int, Any]]]:
    """Extract ONLY needed frozen HuBERT layers once per unique audio onto CPU float32."""
    import torch

    eff_mode = normalize_voicejudge_mode(mode)
    dev = torch.device(device)
    ssl_model.to(dev).float().eval()
    ssl_model.requires_grad_(False)
    indices = tuple(int(i) for i in ssl_layer_indices)
    if not indices:
        raise ValueError("ssl_layer_indices must contain at least one hidden layer index.")

    feats: Dict[str, List[Dict[int, Any]]] = {}
    unique_paths = list(dict.fromkeys(str(p) for p in audio_paths))
    missing = [ap for ap in unique_paths if not Path(ap).is_file()]
    if missing:
        sample = ", ".join(missing[:5])
        raise FileNotFoundError(
            f"Missing {len(missing)} audio file(s) referenced by training manifest (e.g. {sample}). "
            "Pass --audio-root if manifest uses relative paths."
        )
    with torch.no_grad():
        for ap in unique_paths:
            wav, _ = load_audio_single(ap, target_sr=SAMPLE_RATE)
            segs = _select_segments(wav, eff_mode)
            seg_list: List[Dict[int, Any]] = []
            for seg in segs:
                x = torch.from_numpy(normalize_waveform_np(seg)).unsqueeze(0).to(dev)
                states = ssl_model(x, output_hidden_states=True, return_dict=True).hidden_states
                n_states = len(states)
                for idx in indices:
                    if idx < 0 or idx >= n_states:
                        raise IndexError(
                            f"ssl_layer_indices contains {idx}, out of range for backbone with {n_states} hidden states."
                        )
                seg_dict = {idx: states[idx].detach().cpu().float().clone() for idx in indices}
                seg_list.append(seg_dict)
            feats[ap] = seg_list
    return feats


def _score_cached_audio(head: Any, seg_feats: Sequence[Dict[int, Any]], device: Any) -> Any:
    """Differentiably score one audio by averaging across its cached segment features."""
    import torch

    if not seg_feats:
        return torch.tensor(0.0, device=device)
    state_list = []
    for seg_d in seg_feats:
        max_idx = max(seg_d.keys())
        arr: List[Any] = [None] * (max_idx + 1)
        for k, v in seg_d.items():
            arr[k] = v.to(device)
        state_list.append(arr)
    scores = head.forward_from_hidden_states(state_list)
    return scores.mean()


def _eval_split(
    head: Any,
    pairs: Sequence[Dict[str, Any]],
    feats: Dict[str, List[Dict[int, Any]]],
    device: Any,
    pair_weights: np.ndarray,
) -> Dict[str, Any]:
    import torch
    import torch.nn.functional as F

    if not pairs:
        return {"loss": 0.0, "pairwise_acc": 0.0, "macro_acc": 0.0, "n_decisive": 0}
    head.eval()
    losses: List[float] = []
    hits: List[bool] = []
    hit_groups: List[str] = []
    with torch.inference_mode():
        for i, p in enumerate(pairs):
            ra = _score_cached_audio(head, feats[str(p["audio_a"])], device)
            rb = _score_cached_audio(head, feats[str(p["audio_b"])], device)
            diff = ra - rb
            w_up = p["winner"]
            wt = float(pair_weights[i])
            if w_up == "A":
                losses.append(wt * float(F.softplus(-diff).item()))
                hits.append(bool(diff.item() > 0.0))
                hit_groups.append(p.get("group_id") or f"{i}")
            elif w_up == "B":
                losses.append(wt * float(F.softplus(diff).item()))
                hits.append(bool(diff.item() < 0.0))
                hit_groups.append(p.get("group_id") or f"{i}")
            else:
                losses.append(wt * 0.35 * float(F.softplus(diff.abs() - 0.5).item()))

    w_sum = float(np.sum(pair_weights)) or 1.0
    mean_loss = float(sum(losses) / w_sum)
    pair_acc = (sum(hits) / len(hits) * 100.0) if hits else 100.0
    grp_buckets: Dict[str, List[float]] = defaultdict(list)
    for h, g in zip(hits, hit_groups):
        grp_buckets[g].append(100.0 if h else 0.0)
    macro_acc = float(np.mean([np.mean(v) for v in grp_buckets.values()])) if grp_buckets else 100.0
    return {
        "loss": round(mean_loss, 5),
        "pairwise_acc": round(pair_acc, 2),
        "macro_acc": round(macro_acc, 2),
        "n_decisive": len(hits),
    }


def train_custom_vc_head(
    pairs: Sequence[Dict[str, Any]],
    out_dir: Path,
    head_name: str = "custom_vc",
    mode: str = "win6s",
    epochs: int = 20,
    lr: float = 3e-4,
    weight_decay: float = 1e-2,
    val_ratio: float = 0.2,
    seed: int = 42,
    device: str = "auto",
    cache_dir: Optional[Path] = None,
    local_files_only: bool = True,
    margin_scale: float = 25.0,
    ssl_layer_indices: Sequence[int] = (8, 12),
    dim: int = 256,
    layers: int = 2,
    ffn_dim: int = 1024,
    num_heads: int = 8,
    ssl_model: Any = None,
) -> Dict[str, Any]:
    """Train a lightweight ~6.8 MB VC-specific VoiceJudgeHead on frozen Chinese HuBERT features."""
    import torch
    import torch.nn.functional as F

    if not pairs:
        raise ValueError("Cannot train custom VC head with empty pair list.")
    if not tuple(ssl_layer_indices):
        raise ValueError("ssl_layer_indices must contain at least one hidden layer index.")

    random.seed(int(seed))
    np.random.seed(int(seed))
    torch.manual_seed(int(seed))

    eff_mode = normalize_voicejudge_mode(mode)
    dev_str = _resolve_device_str(device)
    dev = torch.device(dev_str)

    all_paths = [str(p["audio_a"]) for p in pairs] + [str(p["audio_b"]) for p in pairs]
    missing_paths = [ap for ap in dict.fromkeys(str(p) for p in all_paths) if not Path(ap).is_file()]
    if missing_paths:
        sample = ", ".join(missing_paths[:5])
        raise FileNotFoundError(
            f"Missing {len(missing_paths)} audio file(s) referenced by training manifest (e.g. {sample}). "
            "Pass --audio-root if manifest uses relative paths."
        )

    owns_ssl = ssl_model is None
    if ssl_model is None:
        from transformers import AutoModel

        hf_hub = _default_hf_cache_dir(cache_dir)
        ssl_dir = _resolve_ssl_dir(hf_hub, local_files_only=local_files_only)
        ssl = AutoModel.from_pretrained(str(ssl_dir), local_files_only=True, attn_implementation="sdpa")
    else:
        ssl = ssl_model

    ssl_hidden_size = int(getattr(getattr(ssl, "config", None), "hidden_size", 768))
    feats = extract_frozen_hubert_features(
        all_paths, ssl_model=ssl, device=dev_str, mode=eff_mode, ssl_layer_indices=ssl_layer_indices
    )
    if owns_ssl:
        del ssl
        if torch.cuda.is_available():
            torch.cuda.empty_cache()

    trn_pairs, val_pairs, split_mode = split_pairs_grouped(pairs, val_ratio=val_ratio, seed=seed)
    trn_weights = compute_pair_confidence_weights(
        [p.get("margin") for p in trn_pairs],
        base_weights=[float(p.get("weight", 1.0)) for p in trn_pairs],
        margin_scale=margin_scale,
    )
    val_weights = compute_pair_confidence_weights(
        [p.get("margin") for p in val_pairs],
        base_weights=[float(p.get("weight", 1.0)) for p in val_pairs],
        margin_scale=margin_scale,
    )

    _, VoiceJudgeHead = _build_head_classes()
    head = VoiceJudgeHead(
        ssl_hidden_size=ssl_hidden_size,
        ssl_layer_indices=tuple(int(i) for i in ssl_layer_indices),
        dim=int(dim),
        layers=int(layers),
        ffn_dim=int(ffn_dim),
        num_heads=int(num_heads),
        transformer_dropout=0.1,
        projection_dropout=0.35,
        pooled_dropout=0.35,
    ).to(dev)

    optimizer = torch.optim.AdamW(head.parameters(), lr=float(lr), weight_decay=float(weight_decay))
    total_epochs = max(1, int(epochs))
    scheduler = torch.optim.lr_scheduler.CosineAnnealingLR(optimizer, T_max=total_epochs)

    best_key: Optional[Tuple[float, float, float]] = None
    best_state: Optional[Dict[str, Any]] = None
    best_epoch = 0
    best_val_metrics: Dict[str, Any] = {}
    history: List[Dict[str, Any]] = []
    eval_set = val_pairs if val_pairs else trn_pairs
    eval_wt = val_weights if val_pairs else trn_weights

    for ep in range(1, total_epochs + 1):
        head.train()
        order = list(range(len(trn_pairs)))
        random.Random(int(seed) + ep).shuffle(order)
        optimizer.zero_grad(set_to_none=True)
        w_sum_epoch = max(float(np.sum(trn_weights)), 1e-6)
        trn_loss_acc = 0.0

        for idx in order:
            p = trn_pairs[idx]
            wt = float(trn_weights[idx])
            ra = _score_cached_audio(head, feats[str(p["audio_a"])], dev)
            rb = _score_cached_audio(head, feats[str(p["audio_b"])], dev)
            diff = ra - rb
            w_up = p["winner"]
            if w_up == "A":
                pair_loss = F.softplus(-diff)
            elif w_up == "B":
                pair_loss = F.softplus(diff)
            else:
                pair_loss = 0.35 * F.softplus(diff.abs() - 0.5)
            # Per-pair gradient accumulation: mathematically identical to full-epoch sum, O(1) peak memory
            scaled_loss = (wt / w_sum_epoch) * pair_loss
            scaled_loss.backward()
            trn_loss_acc += float(scaled_loss.detach().cpu().item())

        torch.nn.utils.clip_grad_norm_(head.parameters(), max_norm=1.0)
        optimizer.step()
        scheduler.step()

        val_m = _eval_split(head, eval_set, feats, dev, eval_wt)
        trn_loss_val = round(trn_loss_acc, 5)
        history.append({"epoch": ep, "train_loss": trn_loss_val, "val": val_m})
        cand_key = (float(val_m["pairwise_acc"]), float(val_m["macro_acc"]), -float(val_m["loss"]))
        if best_key is None or cand_key > best_key:
            best_key = cand_key
            best_epoch = ep
            best_val_metrics = dict(val_m)
            best_state = {k: v.detach().cpu().clone() for k, v in head.state_dict().items()}

    out_path = Path(out_dir)
    out_path.mkdir(parents=True, exist_ok=True)
    model_file = out_path / "model.pt"
    cfg_file = out_path / "config.json"
    rep_file = out_path / "training_report.json"

    torch.save(best_state, model_file)
    model_cfg = {
        "dimension": str(head_name),
        "ssl_repo": VOICEJUDGE_SSL_REPO,
        "model": {
            "ssl_hidden_size": int(ssl_hidden_size),
            "ssl_layer_indices": [int(i) for i in ssl_layer_indices],
            "dim": int(dim),
            "layers": int(layers),
            "ffn_dim": int(ffn_dim),
            "num_heads": int(num_heads),
            "transformer_dropout": 0.1,
            "projection_dropout": 0.35,
            "pooled_dropout": 0.35,
        },
        "training": {
            "trained_at": datetime.now().isoformat(timespec="seconds"),
            "mode": eff_mode,
            "epochs": total_epochs,
            "best_epoch": int(best_epoch),
            "lr": float(lr),
            "weight_decay": float(weight_decay),
            "seed": int(seed),
            "split_mode": split_mode,
            "n_total_pairs": len(pairs),
            "n_train_pairs": len(trn_pairs),
            "n_val_pairs": len(val_pairs),
            "margin_weighted": any(p.get("margin") is not None for p in pairs),
        },
    }
    cfg_file.write_text(json.dumps(model_cfg, ensure_ascii=False, indent=2), encoding="utf-8")

    # Verify strict weights_only=True round-trip reload immediately
    _ = load_voicejudge_head_from_dir(out_path, ssl_hidden_size_fallback=ssl_hidden_size)

    size_mb = round(float(model_file.stat().st_size) / (1024.0 * 1024.0), 3)
    report = {
        "ok": True,
        "head_name": str(head_name),
        "out_dir": str(out_path),
        "model_path": str(model_file),
        "config_path": str(cfg_file),
        "model_size_mb": size_mb,
        "split_mode": split_mode,
        "n_total_pairs": len(pairs),
        "n_train_pairs": len(trn_pairs),
        "n_val_pairs": len(val_pairs),
        "best_epoch": int(best_epoch),
        "best_val": best_val_metrics,
        "history": history,
    }
    rep_file.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
    return report
