"""ASLP-lab/VoiceJudge Chinese 5-dimension reward model & pairwise/group scoring utilities.

Architecture (audio-only, 100% order-invariant scalar reward model):
    16 kHz mono waveform (zero-mean unit-variance normalized)
      -> Frozen Chinese HuBERT-Base (extract selected hidden layers)
      -> Learnable softmax-weighted layer fusion
      -> Linear(768 -> dim) + LayerNorm + GELU + Dropout
      -> Pre-Norm TransformerEncoder (layers=2, heads=8, ffn_dim=1024)
      -> Masked statistical pooling (concat[mean, max, std] -> 3 * dim)
      -> Bias-free Linear(3 * dim -> 1) -> scalar reward r(x)

All PyTorch / Transformers imports are intentionally lazy so lightweight CLI tools
and `scripts/web_app.py --export-static` stay 100% torchless.
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any, Dict, List, Optional, Sequence, Tuple

import numpy as np

from .audio_io import select_active_window_starts

SAMPLE_RATE = 16000
DEFAULT_WIN_SEC = 6.0
DEFAULT_HOP_SEC = 3.0
DEFAULT_MAX_WINDOWS = 16

VOICEJUDGE_SSL_REPO = "ASLP-lab/voicejudge-chinese-hubert-base"
VOICEJUDGE_SSL_HF_DIR = "models--ASLP-lab--voicejudge-chinese-hubert-base"

# Note: upstream pause repos use underscores, NOT hyphens.
VOICEJUDGE_PUBLIC_DIMS: Tuple[str, ...] = (
    "naturalness",
    "intelligibility",
    "expressiveness",
    "punctuation_pause",
    "in_sentence_pause",
)

VOICEJUDGE_DIM_REPOS: Dict[str, str] = {
    dim: f"ASLP-lab/voicejudge-{dim}" for dim in VOICEJUDGE_PUBLIC_DIMS
}

VOICEJUDGE_DIM_HF_DIRS: Dict[str, str] = {
    dim: f"models--ASLP-lab--voicejudge-{dim}" for dim in VOICEJUDGE_PUBLIC_DIMS
}

VOICEJUDGE_DIM_LABELS_ZH: Dict[str, str] = {
    "naturalness": "自然度",
    "intelligibility": "清晰度",
    "expressiveness": "表现力",
    "punctuation_pause": "标点停顿",
    "in_sentence_pause": "句内停顿",
}

VOICEJUDGE_DIM_LABELS_EN: Dict[str, str] = {
    "naturalness": "Naturalness",
    "intelligibility": "Intelligibility",
    "expressiveness": "Expressiveness",
    "punctuation_pause": "Punct. Pause",
    "in_sentence_pause": "Intra-Sent. Pause",
}

VOICEJUDGE_MODES: Tuple[str, ...] = ("win6s", "full")


def normalize_voicejudge_mode(mode: Optional[str]) -> str:
    m = str(mode or "win6s").strip().lower()
    if m == "full":
        return "full"
    return "win6s"


def normalize_waveform_np(wav: np.ndarray, eps: float = 1e-7) -> np.ndarray:
    """Zero-mean unit-variance normalization matching upstream Wav2Vec2FeatureExtractor."""
    arr = np.asarray(wav, dtype=np.float32).reshape(-1)
    if arr.size == 0:
        return np.zeros(1600, dtype=np.float32)
    arr = np.nan_to_num(arr, nan=0.0, posinf=1.0, neginf=-1.0)
    mean = float(np.mean(arr))
    var = float(np.var(arr))
    return ((arr - mean) / float(np.sqrt(var + eps))).astype(np.float32, copy=False)


def normalize_voicejudge_to_mos5(raw_scalar: float) -> float:
    """Map raw unbounded VoiceJudge scalar reward linearly to a 1.0–5.0 display reference scale.

    Empirically real Chinese VC raw scores span roughly [-2.5, +4.0], so
    `clip(3.0 + 0.5 * r, 1.0, 5.0)` maps -4 -> 1.0, 0 -> 3.0, +4 -> 5.0 while
    preserving exact monotonicity and order invariance.
    """
    val = float(raw_scalar)
    if not np.isfinite(val):
        return 3.0
    return float(np.clip(3.0 + 0.5 * val, 1.0, 5.0))


def pairwise_compare(score_a: float, score_b: float, tie_tau: float = 0.0) -> Dict[str, Any]:
    """Deterministic, 100% order-invariant A/B comparison from scalar VoiceJudge scores."""
    sa = float(score_a)
    sb = float(score_b)
    delta = float(sa - sb)
    if abs(delta) <= float(tie_tau):
        winner = "tie"
    else:
        winner = "A" if delta > 0.0 else "B"
    return {
        "score_a": sa,
        "score_b": sb,
        "delta": delta,
        "winner": winner,
    }


def score_group_votes(
    scores: Sequence[float],
    vote_mode: str = "graded",
    vote_tau: float = 0.8,
    vote_deadzone: float = 0.1,
    tie_tau: float = 0.1,
) -> Tuple[List[float], Dict[str, Any]]:
    """Compute intra-group pairwise relative rewards for GRPO / RL post-training.

    Matches upstream `ASLP-lab/VoiceJudge` `score_group_votes()` exactly.
    Returns `(rewards, stats)` where `rewards[i]` is the mean pairwise vote in `[-1, 1]`.
    """
    n = len(scores)
    if n == 0:
        return [], {"win": 0, "lose": 0, "tie": 0, "vote_mass": 0.0}
    if n == 1:
        return [0.0], {"win": 0, "lose": 0, "tie": 0, "vote_mass": 0.0}

    votes = [[0.0] * n for _ in range(n)]
    win = lose = tie = 0
    vote_mass = 0.0
    mode_norm = str(vote_mode or "graded").strip().lower()
    tau = max(float(vote_tau), 1e-6)
    dz = float(vote_deadzone)
    tt = float(tie_tau)

    for i in range(n):
        for j in range(i + 1, n):
            d = float(scores[i]) - float(scores[j])
            if mode_norm == "binary":
                v = 1.0 if d > tt else (-1.0 if d < -tt else 0.0)
            else:
                if abs(d) <= dz:
                    v = 0.0
                else:
                    v = max(-1.0, min(1.0, d / tau))
            if v > 0.0:
                win += 1
            elif v < 0.0:
                lose += 1
            else:
                tie += 1
            vote_mass += abs(v)
            votes[i][j] = v
            votes[j][i] = -v

    rewards = [sum(row) / (n - 1) for row in votes]
    n_pairs = n * (n - 1) // 2
    return rewards, {
        "win": win,
        "lose": lose,
        "tie": tie,
        "vote_mass": vote_mass / max(n_pairs, 1),
    }


def _build_head_classes():
    """Lazily define `TransformerHead` and `VoiceJudgeHead` once `torch` is imported."""
    import torch
    from torch import nn
    from torch.nn.utils.rnn import pad_sequence

    def _masked_stats_pooling(values: torch.Tensor, mask: torch.Tensor) -> torch.Tensor:
        values = values.float()
        count = mask.sum(dim=1, keepdim=True).clamp_min(1)
        mean = values.masked_fill(~mask[..., None], 0.0).sum(dim=1) / count
        maximum = values.masked_fill(~mask[..., None], -torch.inf).amax(dim=1)
        var = ((values - mean[:, None, :]).masked_fill(~mask[..., None], 0.0).square().sum(dim=1)) / count
        std = var.clamp_min(1e-5).sqrt()
        return torch.cat((mean, maximum, std), dim=-1)

    class TransformerHead(nn.Module):
        """Pre-norm Transformer encoder + masked statistical pooling + linear scalar scorer."""

        def __init__(
            self,
            dim: int = 256,
            layers: int = 2,
            ffn_dim: int = 1024,
            num_heads: int = 8,
            transformer_dropout: float = 0.1,
            pooled_dropout: float = 0.5,
        ):
            super().__init__()
            layer = nn.TransformerEncoderLayer(
                d_model=dim,
                nhead=num_heads,
                dim_feedforward=ffn_dim,
                dropout=transformer_dropout,
                activation="gelu",
                batch_first=True,
                norm_first=True,
            )
            self.transformer = nn.TransformerEncoder(
                encoder_layer=layer,
                num_layers=layers,
                norm=nn.LayerNorm(dim),
                enable_nested_tensor=False,
            )
            self.dropout = nn.Dropout(pooled_dropout)
            self.scorer = nn.Linear(3 * dim, 1, bias=False)

        def forward(self, values: torch.Tensor, mask: torch.Tensor) -> torch.Tensor:
            values = self.transformer(values, src_key_padding_mask=~mask)
            pooled = _masked_stats_pooling(values, mask)
            return self.scorer(self.dropout(pooled)).squeeze(-1)

    class VoiceJudgeHead(nn.Module):
        """Trainable dimension-specific head sharing one frozen Chinese HuBERT-Base SSL backbone.

        State-dict keys strictly match released HuggingFace checkpoints:
        `layer_logits`, `projection.*`, `head.*`.
        """

        def __init__(
            self,
            ssl_hidden_size: int,
            ssl_layer_indices: Sequence[int],
            dim: int = 256,
            layers: int = 2,
            ffn_dim: int = 1024,
            num_heads: int = 8,
            transformer_dropout: float = 0.1,
            projection_dropout: float = 0.5,
            pooled_dropout: float = 0.5,
        ):
            super().__init__()
            self.ssl_hidden_size = int(ssl_hidden_size)
            self.ssl_layer_indices = tuple(int(i) for i in ssl_layer_indices)
            self.dim = int(dim)
            self.layers = int(layers)
            self.ffn_dim = int(ffn_dim)
            self.num_heads = int(num_heads)
            self.transformer_dropout = float(transformer_dropout)
            self.projection_dropout = float(projection_dropout)
            self.pooled_dropout = float(pooled_dropout)

            self.layer_logits = nn.Parameter(torch.zeros(len(self.ssl_layer_indices)))
            self.projection = nn.Sequential(
                nn.Linear(self.ssl_hidden_size, self.dim),
                nn.LayerNorm(self.dim),
                nn.GELU(),
                nn.Dropout(self.projection_dropout),
            )
            self.head = TransformerHead(
                dim=self.dim,
                layers=self.layers,
                ffn_dim=self.ffn_dim,
                num_heads=self.num_heads,
                transformer_dropout=self.transformer_dropout,
                pooled_dropout=self.pooled_dropout,
            )

        def forward_from_hidden_states(
            self,
            hidden_states_list: Sequence[Sequence[torch.Tensor]],
        ) -> torch.Tensor:
            weights = self.layer_logits.softmax(dim=0)
            feats = [
                sum(w * states[idx].float() for w, idx in zip(weights, self.ssl_layer_indices)).squeeze(0)
                for states in hidden_states_list
            ]
            values = pad_sequence(feats, batch_first=True)
            lengths = torch.tensor([f.shape[0] for f in feats], device=values.device)
            mask = torch.arange(values.shape[1], device=values.device)[None, :] < lengths[:, None]
            return self.head(self.projection(values.float()), mask)

    return TransformerHead, VoiceJudgeHead


def _resolve_device_str(device: str) -> str:
    import torch

    d = str(device or "auto").strip().lower()
    if d == "auto":
        if torch.cuda.is_available():
            return "cuda:0"
        if hasattr(torch.backends, "mps") and torch.backends.mps.is_available():
            return "mps"
        return "cpu"
    return d


def _default_hf_cache_dir(cache_dir: Optional[Path] = None) -> Path:
    if cache_dir is not None:
        return Path(cache_dir)
    from .net_env import MODELS_CACHE_DIR

    return MODELS_CACHE_DIR / "huggingface" / "hub"


def _find_snapshot_dir(hf_hub: Path, hf_dir_name: str, required_files: Sequence[str]) -> Optional[Path]:
    """Find a local HF snapshot directory containing all `required_files`."""
    repo_dir = hf_hub / hf_dir_name
    if not repo_dir.is_dir():
        return None
    snaps_root = repo_dir / "snapshots"
    if not snaps_root.is_dir():
        return None
    candidates: List[Path] = []
    ref_main = repo_dir / "refs" / "main"
    if ref_main.is_file():
        rev = ref_main.read_text(encoding="utf-8", errors="ignore").strip()
        if rev and (snaps_root / rev).is_dir():
            candidates.append(snaps_root / rev)
    for p in sorted(snaps_root.iterdir(), reverse=True):
        if p.is_dir() and p not in candidates:
            candidates.append(p)
    for snap in candidates:
        if all((snap / fn).is_file() and (snap / fn).stat().st_size > 0 for fn in required_files):
            return snap
    return None


def _resolve_dim_head_dir(dim: str, hf_hub: Path, local_files_only: bool) -> Path:
    repo_id = VOICEJUDGE_DIM_REPOS[dim]
    hf_dir = VOICEJUDGE_DIM_HF_DIRS[dim]
    snap = _find_snapshot_dir(hf_hub, hf_dir, ("config.json", "model.pt"))
    if snap is not None:
        return snap
    if local_files_only:
        raise FileNotFoundError(
            f"缺少 VoiceJudge 维度权重 [{dim}] ({repo_id})，缓存目录: {hf_hub}。"
            "请在【模型管理】中下载 VoiceJudge 中文5维，或使用 CLI 参数 --download。"
        )
    from huggingface_hub import snapshot_download

    local_dir = snapshot_download(
        repo_id=repo_id,
        cache_dir=str(hf_hub),
        local_files_only=False,
        allow_patterns=["config.json", "model.pt"],
    )
    return Path(local_dir)


def _resolve_ssl_dir(hf_hub: Path, local_files_only: bool) -> Path:
    snap = _find_snapshot_dir(hf_hub, VOICEJUDGE_SSL_HF_DIR, ("config.json", "pytorch_model.bin"))
    if snap is None:
        snap = _find_snapshot_dir(hf_hub, VOICEJUDGE_SSL_HF_DIR, ("config.json", "model.safetensors"))
    if snap is not None:
        return snap
    if local_files_only:
        raise FileNotFoundError(
            f"缺少 VoiceJudge 主干权重 ({VOICEJUDGE_SSL_REPO})，缓存目录: {hf_hub}。"
            "请在【模型管理】中下载 VoiceJudge 中文5维，或使用 CLI 参数 --download。"
        )
    from huggingface_hub import snapshot_download

    local_dir = snapshot_download(
        repo_id=VOICEJUDGE_SSL_REPO,
        cache_dir=str(hf_hub),
        local_files_only=False,
        allow_patterns=["config.json", "pytorch_model.bin", "model.safetensors", "preprocessor_config.json"],
    )
    return Path(local_dir)


def load_voicejudge_head_from_dir(ckpt_dir: Path, ssl_hidden_size_fallback: int = 768):
    """Load a single VoiceJudge dimension head strictly with `weights_only=True`.

    Accepts either a checkpoint directory containing `model.pt` + `config.json`, or an
    explicit `.pt`/`.pth`/`.bin` weight file path alongside a sibling `config.json`.
    """
    import torch

    _, VoiceJudgeHead = _build_head_classes()
    p = Path(ckpt_dir)
    if p.is_file() or p.suffix.lower() in (".pt", ".pth", ".bin"):
        weight_file = p
        cfg_json = p.parent / "config.json"
    else:
        weight_file = p / "model.pt"
        cfg_json = p / "config.json"
    if not weight_file.is_file():
        raise FileNotFoundError(f"Missing weight file {weight_file.name} in {weight_file.parent}")
    if not cfg_json.is_file():
        raise FileNotFoundError(f"Missing config.json in {cfg_json.parent}")

    raw_cfg = json.loads(cfg_json.read_text(encoding="utf-8"))
    mcfg = raw_cfg.get("model", raw_cfg)
    raw_state = torch.load(weight_file, map_location="cpu", weights_only=True)
    if isinstance(raw_state, dict) and "model" in raw_state:
        state = raw_state["model"]
    else:
        state = raw_state

    head = VoiceJudgeHead(
        ssl_hidden_size=int(mcfg.get("ssl_hidden_size", ssl_hidden_size_fallback)),
        ssl_layer_indices=mcfg["ssl_layer_indices"],
        dim=int(mcfg["dim"]),
        layers=int(mcfg["layers"]),
        ffn_dim=int(mcfg["ffn_dim"]),
        num_heads=int(mcfg["num_heads"]),
        transformer_dropout=float(mcfg.get("transformer_dropout", 0.1)),
        projection_dropout=float(mcfg.get("projection_dropout", 0.5)),
        pooled_dropout=float(mcfg.get("pooled_dropout", 0.5)),
    )
    head.load_state_dict(state, strict=True)
    head.eval()
    return head


def _compute_p20(values: Sequence[float]) -> float:
    arr = np.sort(np.asarray(values, dtype=np.float64))
    if arr.size == 0:
        return 0.0
    k = max(1, int(np.ceil(0.20 * arr.size)))
    return float(np.mean(arr[:k]))


class VoiceJudgeMetric:
    """Shared-SSL multi-dimension VoiceJudge evaluator with `win6s` & exact upstream `full` modes."""

    def __init__(
        self,
        device: str = "auto",
        dimensions: Sequence[str] = VOICEJUDGE_PUBLIC_DIMS,
        mode: str = "win6s",
        local_files_only: bool = True,
        cache_dir: Optional[Path] = None,
        precision_mode: str = "fp32",
        ssl_model: Any = None,
        heads: Optional[Dict[str, Any]] = None,
        custom_heads: Optional[Dict[str, Any]] = None,
    ):
        import torch

        self.precision_mode = str(precision_mode or "fp32")
        self.device_str = _resolve_device_str(device)
        self.device = torch.device(self.device_str)
        self.mode = normalize_voicejudge_mode(mode)
        self.public_dimensions: Tuple[str, ...] = tuple(dimensions)
        for d in self.public_dimensions:
            if d not in VOICEJUDGE_DIM_REPOS:
                raise ValueError(
                    f"Unsupported VoiceJudge dimension {d!r}. Public dimensions: {VOICEJUDGE_PUBLIC_DIMS}"
                )
        self.custom_head_names: Tuple[str, ...] = tuple((custom_heads or {}).keys())
        for cname in self.custom_head_names:
            if cname in self.public_dimensions:
                raise ValueError(
                    f"Custom head name {cname!r} collides with public VoiceJudge dimension."
                )
        self.dimensions: Tuple[str, ...] = self.public_dimensions + self.custom_head_names
        if not self.dimensions:
            raise ValueError("VoiceJudgeMetric requires at least one public dimension or custom head.")

        if ssl_model is not None and heads is not None:
            self.ssl = ssl_model.to(self.device).float().eval()
            self.ssl.requires_grad_(False)
            self.heads = {d: heads[d].to(self.device).float().eval() for d in self.public_dimensions}
            ssl_hidden = int(getattr(getattr(self.ssl, "config", None), "hidden_size", 768))
            for cname, cspec in (custom_heads or {}).items():
                if isinstance(cspec, (str, Path)):
                    h = load_voicejudge_head_from_dir(Path(cspec), ssl_hidden_size_fallback=ssl_hidden)
                else:
                    h = cspec
                self.heads[cname] = h.to(self.device).float().eval()
            return

        from .net_env import configure_local_model_cache
        from transformers import AutoModel

        configure_local_model_cache()
        hf_hub = _default_hf_cache_dir(cache_dir)
        ssl_dir = _resolve_ssl_dir(hf_hub, local_files_only=local_files_only)
        ssl = AutoModel.from_pretrained(
            str(ssl_dir),
            local_files_only=True,
            attn_implementation="sdpa",
        )
        ssl.requires_grad_(False)
        ssl.eval()
        self.ssl = ssl.to(self.device).float()

        ssl_hidden = int(getattr(getattr(self.ssl, "config", None), "hidden_size", 768))
        loaded_heads: Dict[str, Any] = {}
        for d in self.public_dimensions:
            h_dir = _resolve_dim_head_dir(d, hf_hub, local_files_only=local_files_only)
            h = load_voicejudge_head_from_dir(h_dir, ssl_hidden_size_fallback=ssl_hidden)
            loaded_heads[d] = h.to(self.device).float().eval()
        for cname, cspec in (custom_heads or {}).items():
            if isinstance(cspec, (str, Path)):
                h = load_voicejudge_head_from_dir(Path(cspec), ssl_hidden_size_fallback=ssl_hidden)
            else:
                h = cspec
            loaded_heads[cname] = h.to(self.device).float().eval()
        self.heads = loaded_heads

    def move_to_device(self, target_device: str) -> bool:
        """Move SSL backbone and all heads cleanly for Host-RAM standby offload/restore."""
        try:
            import torch

            dev = torch.device(target_device)
            self.ssl.to(dev)
            for h in self.heads.values():
                h.to(dev)
            self.device = dev
            self.device_str = str(target_device)
            return True
        except Exception:
            return False

    def _select_segments(self, wav_16k: np.ndarray, eff_mode: str) -> List[Tuple[int, np.ndarray]]:
        arr = np.asarray(wav_16k, dtype=np.float32).reshape(-1)
        if arr.size < 1600:
            arr = np.pad(arr, (0, 1600 - arr.size))
        win_samples = int(DEFAULT_WIN_SEC * SAMPLE_RATE)
        if eff_mode == "full" or arr.size <= win_samples:
            return [(0, arr)]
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
            return [(0, arr[:win_samples])]
        return [(int(st), arr[int(st) : int(st) + win_samples]) for st in starts]

    def evaluate(self, wav_16k: np.ndarray, mode: Optional[str] = None) -> Dict[str, Any]:
        """Score one 16 kHz mono waveform across all loaded VoiceJudge dimensions."""
        import torch

        eff_mode = normalize_voicejudge_mode(self.mode if mode is None else mode)
        segments = self._select_segments(wav_16k, eff_mode)

        per_dim_windows: Dict[str, List[float]] = {d: [] for d in self.dimensions}
        timeline: List[Dict[str, Any]] = []
        avg_dims = set(self.public_dimensions) if self.public_dimensions else set(self.dimensions)

        with torch.inference_mode():
            for st_sample, seg in segments:
                norm_seg = normalize_waveform_np(seg)
                x = torch.from_numpy(norm_seg).unsqueeze(0).to(self.device)
                states = self.ssl(x, output_hidden_states=True, return_dict=True).hidden_states
                seg_vals: List[float] = []
                for d in self.dimensions:
                    val = float(self.heads[d].forward_from_hidden_states([states]).detach().cpu().item())
                    per_dim_windows[d].append(val)
                    if d in avg_dims:
                        seg_vals.append(val)
                seg_avg = float(np.mean(seg_vals)) if seg_vals else 0.0
                timeline.append({
                    "t": round(float(st_sample) / float(SAMPLE_RATE), 2),
                    "score": round(normalize_voicejudge_to_mos5(seg_avg), 4),
                    "raw": round(seg_avg, 4),
                })

        out: Dict[str, Any] = {
            "vj_mode": eff_mode,
            "vj_n_windows": len(segments),
        }
        dim_means: List[float] = []
        dim_p20s: List[float] = []
        for d in self.dimensions:
            vals = per_dim_windows[d]
            dm = float(np.mean(vals)) if vals else 0.0
            dp = _compute_p20(vals)
            out[f"vj_{d}"] = round(dm, 4)
            out[f"vj_{d}_p20"] = round(dp, 4)
            if d in avg_dims:
                dim_means.append(dm)
                dim_p20s.append(dp)

        avg5 = float(np.mean(dim_means)) if dim_means else 0.0
        avg5_p20 = float(np.mean(dim_p20s)) if dim_p20s else 0.0
        out["vj_avg5"] = round(avg5, 4)
        out["vj_avg5_p20"] = round(avg5_p20, 4)
        out["_timeline"] = timeline
        return out

    def compare_waveforms(
        self,
        wav_a: np.ndarray,
        wav_b: np.ndarray,
        mode: Optional[str] = None,
        tie_tau: float = 0.0,
    ) -> Dict[str, Any]:
        """Exact order-invariant A/B comparison across all loaded dimensions + overall avg5."""
        res_a = self.evaluate(wav_a, mode=mode)
        res_b = self.evaluate(wav_b, mode=mode)
        res_a.pop("_timeline", None)
        res_b.pop("_timeline", None)

        comparisons: Dict[str, Dict[str, Any]] = {}
        for d in self.dimensions:
            comparisons[d] = pairwise_compare(res_a[f"vj_{d}"], res_b[f"vj_{d}"], tie_tau=tie_tau)
        comparisons["avg5"] = pairwise_compare(res_a["vj_avg5"], res_b["vj_avg5"], tie_tau=tie_tau)
        return {
            "mode": res_a["vj_mode"],
            "tie_tau": float(tie_tau),
            "scores_a": res_a,
            "scores_b": res_b,
            "comparisons": comparisons,
        }

    def rank_group(
        self,
        wavs: Sequence[np.ndarray],
        mode: Optional[str] = None,
        vote_mode: str = "graded",
        vote_tau: float = 0.8,
        vote_deadzone: float = 0.1,
        tie_tau: float = 0.1,
    ) -> Dict[str, Any]:
        """Evaluate a candidate group and compute GRPO/RL intra-group relative votes."""
        items: List[Dict[str, Any]] = []
        for w in wavs:
            r = self.evaluate(w, mode=mode)
            r.pop("_timeline", None)
            items.append(r)

        avg_scores = [float(it["vj_avg5"]) for it in items]
        avg_votes, avg_stats = score_group_votes(
            avg_scores,
            vote_mode=vote_mode,
            vote_tau=vote_tau,
            vote_deadzone=vote_deadzone,
            tie_tau=tie_tau,
        )

        per_dim_votes: Dict[str, List[float]] = {}
        per_dim_stats: Dict[str, Dict[str, Any]] = {}
        for d in self.dimensions:
            d_scores = [float(it[f"vj_{d}"]) for it in items]
            dv, ds = score_group_votes(
                d_scores,
                vote_mode=vote_mode,
                vote_tau=vote_tau,
                vote_deadzone=vote_deadzone,
                tie_tau=tie_tau,
            )
            per_dim_votes[d] = [round(v, 4) for v in dv]
            per_dim_stats[d] = ds

        for idx, it in enumerate(items):
            it["vj_group_vote"] = round(float(avg_votes[idx]), 4)
            if "naturalness" in per_dim_votes:
                it["vj_group_vote_nat"] = per_dim_votes["naturalness"][idx]

        return {
            "mode": items[0]["vj_mode"] if items else normalize_voicejudge_mode(self.mode if mode is None else mode),
            "vote_mode": str(vote_mode or "graded"),
            "vote_tau": float(vote_tau),
            "vote_deadzone": float(vote_deadzone),
            "tie_tau": float(tie_tau),
            "items": items,
            "avg5_votes": [round(float(v), 4) for v in avg_votes],
            "avg5_stats": avg_stats,
            "per_dim_votes": per_dim_votes,
            "per_dim_stats": per_dim_stats,
        }
