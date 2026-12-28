"""ITU-R BS.1534 MUSHRA listening test engine & real competitor pack importer.

Implements the international broadcast-grade MUSHRA (MUltiple Stimuli with Hidden
Reference and Anchor) methodology for Voice Changer perceptual alignment:
  1. `generate_mushra_low_anchor()`: 3.5 kHz 6th-order Butterworth low-pass anchor,
     loudness-matched to -22 dBFS with -1 dBFS ceiling protection.
  2. `build_mushra_trial()`: randomizes candidate stimuli + hidden 3.5 kHz anchor +
     optional hidden source reference into one multi-stimulus audition sheet.
  3. `screen_mushra_assessor()`: ITU-R BS.1534 post-screening rejecting assessors who
     score the hidden low anchor > 60, score a hidden reference < 80, or flatline (std < 5).
  4. `mushra_to_votes_and_mos()`: converts screened 0-100 ratings into pairwise A/B/TIE votes
     (for Bradley-Terry Elo & weight evolution) AND system-level 0-100 MUSHRA / 1-5 MOS means + 95% CIs.
  5. `import_real_competitor_pack()`: one-click importer for either aligned system directories
     (`ours/`, `competitor_a/`, ...) OR saved MUSHRA / blind JSON/CSV vote logs.
"""

from __future__ import annotations

import csv
import json
import random
from collections import defaultdict
from pathlib import Path
from typing import Any, Dict, Iterable, List, Optional, Tuple

import numpy as np
import soundfile as sf
from scipy.signal import butter, sosfilt

from .audio_io import AUDIO_EXTS, load_audio_single


def _load_wav(path: Path, sr: int = 24000) -> np.ndarray:
    wav, _ = load_audio_single(str(path), target_sr=sr)
    return wav


def _match_loudness(wav: np.ndarray, sr: int = 24000, target_db: float = -22.0) -> np.ndarray:
    arr = np.asarray(wav, dtype=np.float32).reshape(-1)
    if arr.size == 0:
        return arr
    frame_len = max(1, int(0.025 * sr))
    n_f = len(arr) // frame_len
    if n_f > 0:
        f_rms = np.sqrt(np.mean(arr[: n_f * frame_len].reshape(n_f, frame_len) ** 2, axis=1) + 1e-10)
        act = f_rms[f_rms > 0.01]
        cur_rms = float(np.sqrt(np.mean((act if len(act) else f_rms) ** 2) + 1e-10))
    else:
        cur_rms = float(np.sqrt(np.mean(arr * arr) + 1e-10))
    target_rms = 10.0 ** (float(target_db) / 20.0)
    scaled = arr * (target_rms / max(1e-6, cur_rms))
    peak = float(np.max(np.abs(scaled))) if len(scaled) else 0.0
    if peak > 0.89:
        scaled = scaled * (0.89 / peak)
    return np.clip(scaled, -1.0, 1.0).astype(np.float32)


def generate_mushra_low_anchor(wav: np.ndarray, sr: int = 24000, cutoff_hz: float = 3500.0) -> np.ndarray:
    """Create ITU-R BS.1534 3.5 kHz bandwidth-limited low anchor (loudness-matched)."""
    arr = np.asarray(wav, dtype=np.float64).reshape(-1)
    if arr.size == 0:
        return np.zeros(0, dtype=np.float32)
    nyq = 0.5 * float(sr)
    fc = min(float(cutoff_hz), nyq * 0.85)
    sos = butter(6, fc, btype="lowpass", fs=sr, output="sos")
    lp = sosfilt(sos, arr)
    return _match_loudness(lp.astype(np.float32), sr=sr, target_db=-22.0)


def build_mushra_trial(
    items: List[Tuple[str, str]],
    source_path: Optional[str] = None,
    work_dir: Optional[str | Path] = None,
    seed: Optional[int] = 42,
    trial_id: str = "T01",
    include_hidden_anchor: bool = True,
    include_hidden_ref: bool = True,
    include_mid_anchor: bool = False,
) -> Dict[str, Any]:
    """Build a randomized MUSHRA multi-stimulus trial containing candidates + hidden 3.5kHz (and optional 7kHz) anchor."""
    rng = random.Random() if seed is None else random.Random(int(seed))
    wdir = Path(getattr(work_dir, "name", work_dir)) if work_dir else Path.cwd() / "results" / ".mushra_tmp"
    wdir.mkdir(parents=True, exist_ok=True)

    stimuli: List[Dict[str, Any]] = []
    for item in items:
        p_str = item[0]
        name = item[1]
        ctype = str(item[2]).strip().lower() if len(item) >= 3 and item[2] else None
        st_rec: Dict[str, Any] = {
            "id": f"{trial_id}_{len(stimuli)+1}",
            "path": str(Path(p_str).resolve()),
            "true_name": str(name),
            "system": str(name),
            "is_anchor": False,
            "is_reference": False,
        }
        if ctype in ("speech", "singing"):
            st_rec["content_type"] = ctype
        stimuli.append(st_rec)

    ref_src_for_anchor = Path(source_path).resolve() if source_path and Path(source_path).is_file() else None
    if include_hidden_ref and ref_src_for_anchor is not None:
        stimuli.append({
            "id": f"{trial_id}_href",
            "path": str(ref_src_for_anchor),
            "true_name": "__HIDDEN_REF__",
            "system": "__HIDDEN_REF__",
            "is_anchor": False,
            "is_reference": True,
        })

    if include_hidden_anchor and stimuli:
        base_path = ref_src_for_anchor or Path(stimuli[0]["path"])
        try:
            wav = _load_wav(base_path, sr=24000)
            anch = generate_mushra_low_anchor(wav, sr=24000, cutoff_hz=3500.0)
            anch_path = (wdir / f"{trial_id}_hidden_anchor_3500hz.wav").resolve()
            sf.write(str(anch_path), anch, 24000, subtype="PCM_16")
            stimuli.append({
                "id": f"{trial_id}_anch",
                "path": str(anch_path),
                "true_name": "__ANCHOR_3500HZ__",
                "system": "__ANCHOR_3500HZ__",
                "is_anchor": True,
                "is_reference": False,
            })
            if include_mid_anchor:
                anch7 = generate_mushra_low_anchor(wav, sr=24000, cutoff_hz=7000.0)
                anch7_path = (wdir / f"{trial_id}_hidden_anchor_7000hz.wav").resolve()
                sf.write(str(anch7_path), anch7, 24000, subtype="PCM_16")
                stimuli.append({
                    "id": f"{trial_id}_anch7k",
                    "path": str(anch7_path),
                    "true_name": "__ANCHOR_7000HZ__",
                    "system": "__ANCHOR_7000HZ__",
                    "is_anchor": True,
                    "is_reference": False,
                })
        except Exception:
            pass

    rng.shuffle(stimuli)
    for idx, st in enumerate(stimuli, start=1):
        st["blind_label"] = f"S{idx}"

    return {
        "trial_id": trial_id,
        "source_path": str(ref_src_for_anchor) if ref_src_for_anchor else None,
        "stimuli": stimuli,
    }


def screen_mushra_assessor(
    ratings_by_trial: List[Dict[str, Any]],
    anchor_max: float = 60.0,
    ref_min: float = 80.0,
    min_std: float = 5.0,
    five_level_mode: bool = False,
) -> Dict[str, Any]:
    """Apply ITU-R BS.1534 assessor post-screening on anchor/reference & rating spread."""
    anchor_scores: List[float] = []
    ref_scores: List[float] = []
    all_scores: List[float] = []

    for tr in ratings_by_trial:
        scores_map: Dict[str, float] = tr.get("scores") or {}
        for st in tr.get("stimuli") or []:
            sid = str(st.get("id") or st.get("blind_label") or "")
            val = scores_map.get(sid)
            if val is None:
                val = scores_map.get(str(st.get("blind_label") or ""))
            if val is None:
                continue
            fv = float(val)
            all_scores.append(fv)
            if st.get("is_anchor"):
                anchor_scores.append(fv)
            elif st.get("is_reference"):
                ref_scores.append(fv)

    reasons: List[str] = []
    anch_mean = round(float(np.mean(anchor_scores)), 2) if anchor_scores else None
    ref_mean = round(float(np.mean(ref_scores)), 2) if ref_scores else None
    score_std = round(float(np.std(all_scores)), 2) if all_scores else 0.0

    eff_ref_min = min(float(ref_min), 70.0) if five_level_mode else float(ref_min)
    eff_href_cutoff = 70.0 if five_level_mode else 90.0

    if anch_mean is not None and anch_mean > float(anchor_max):
        reasons.append(f"anchor_too_high ({anch_mean:.1f} > {anchor_max:.0f})")
    if ref_mean is not None and ref_mean < eff_ref_min:
        reasons.append(f"hidden_ref_too_low ({ref_mean:.1f} < {eff_ref_min:.0f})")
    # ITU-R BS.1534 per-trial hidden-reference screening (adapted to 70 "Good" cutoff in discrete 5-level mode)
    if len(ref_scores) >= 4:
        below_ratio = sum(1 for rv in ref_scores if rv < eff_href_cutoff) / float(len(ref_scores))
        if below_ratio > 0.15:
            reasons.append(f"itu_href_below_{int(eff_href_cutoff)}_pct ({below_ratio*100:.0f}% > 15%)")
    if len(all_scores) >= 3 and score_std < float(min_std):
        reasons.append(f"flat_ratings_std ({score_std:.1f} < {min_std:.1f})")

    accepted = len(reasons) == 0 and len(all_scores) >= 2
    rel = 100.0
    if not accepted:
        rel = max(0.0, 50.0 - 20.0 * len(reasons))
    elif anch_mean is not None:
        rel = round(float(np.clip(100.0 - max(0.0, anch_mean - 25.0) * 0.6, 65.0, 100.0)), 1)

    return {
        "accepted": bool(accepted),
        "reasons": reasons,
        "anchor_mean": anch_mean,
        "ref_mean": ref_mean,
        "rating_std": score_std,
        "reliability_pct": rel,
        "n_ratings": len(all_scores),
    }


def _collect_mushra_axis(
    trials_with_ratings: List[Dict[str, Any]],
    score_field: str,
    tie_margin: float,
) -> Dict[str, Any]:
    sys_scores: Dict[str, List[float]] = defaultdict(list)
    votes_by_path: List[Tuple[str, str, str]] = []
    votes_by_system: List[Tuple[str, str, str]] = []
    rich_votes_by_path: List[Dict[str, Any]] = []

    for tr in trials_with_ratings:
        scores_map: Dict[str, float] = tr.get(score_field) or {}
        if not scores_map:
            continue
        utt_id = str(
            tr.get("utterance_id") or tr.get("utt_key") or tr.get("stem") or tr.get("trial_id") or ""
        ).strip()
        candidates: List[Tuple[str, str, float]] = []
        for st in tr.get("stimuli") or []:
            if st.get("is_anchor") or st.get("is_reference"):
                continue
            sid = str(st.get("id") or st.get("blind_label") or "")
            val = scores_map.get(sid)
            if val is None:
                val = scores_map.get(str(st.get("blind_label") or ""))
            if val is None:
                continue
            fv = float(np.clip(float(val), 0.0, 100.0))
            sys_name = str(st.get("system") or st.get("true_name") or sid)
            spath = str(st.get("path") or sys_name)
            sys_scores[sys_name].append(fv)
            candidates.append((spath, sys_name, fv))

        for i in range(len(candidates)):
            pa, sa, va = candidates[i]
            for j in range(i + 1, len(candidates)):
                pb, sb, vb = candidates[j]
                diff = va - vb
                if diff > float(tie_margin):
                    w = "A"
                elif diff < -float(tie_margin):
                    w = "B"
                else:
                    w = "TIE"
                votes_by_path.append((pa, pb, w))
                votes_by_system.append((sa, sb, w))
                rich_votes_by_path.append({
                    "a": pa,
                    "b": pb,
                    "winner": w,
                    "margin": round(abs(float(diff)), 2),
                    "group_id": utt_id,
                })

    system_mos: Dict[str, Dict[str, Any]] = {}
    for sys_name, vals in sorted(sys_scores.items()):
        arr = np.asarray(vals, dtype=np.float64)
        mean_100 = float(np.mean(arr))
        std_100 = float(np.std(arr, ddof=1)) if len(arr) > 1 else 0.0
        ci95 = float(1.96 * std_100 / np.sqrt(max(1, len(arr))))
        mos_5 = 1.0 + (mean_100 / 100.0) * 4.0
        system_mos[sys_name] = {
            "mushra_mean": round(mean_100, 2),
            "mos_5pt": round(mos_5, 3),
            "ci95": round(ci95, 2),
            "n": len(arr),
        }

    leaderboard = sorted(
        [{"name": k, **v} for k, v in system_mos.items()],
        key=lambda x: (-x["mushra_mean"], x["name"]),
    )
    for r_i, row in enumerate(leaderboard, 1):
        row["rank"] = r_i

    return {
        "votes": votes_by_path,
        "votes_by_system": votes_by_system,
        "rich_votes": rich_votes_by_path,
        "system_mos": system_mos,
        "leaderboard": leaderboard,
    }


def mushra_to_votes_and_mos(
    trials_with_ratings: List[Dict[str, Any]],
    tie_margin: float = 5.0,
) -> Dict[str, Any]:
    """Convert MUSHRA 0-100 trial ratings into pairwise A/B/TIE votes & system MOS leaderboard.

    When trials carry orthogonal ``timbre_scores`` (Target Voice Similarity / Timbre Fit),
    also returns ``has_orthogonal_2d=True`` with ``timbre_leaderboard`` and ``timbre_bias_delta``.
    """
    primary = _collect_mushra_axis(trials_with_ratings, "scores", tie_margin=tie_margin)
    has_2d = any(bool(tr.get("timbre_scores")) for tr in trials_with_ratings)

    out: Dict[str, Any] = {
        "votes": primary["votes"],
        "votes_by_system": primary["votes_by_system"],
        "rich_votes": primary["rich_votes"],
        "system_mos": primary["system_mos"],
        "leaderboard": primary["leaderboard"],
        "has_orthogonal_2d": False,
    }

    if has_2d:
        timbre = _collect_mushra_axis(trials_with_ratings, "timbre_scores", tie_margin=tie_margin)
        if timbre["system_mos"]:
            out["has_orthogonal_2d"] = True
            out["timbre_votes"] = timbre["votes"]
            out["timbre_votes_by_system"] = timbre["votes_by_system"]
            out["timbre_system_mos"] = timbre["system_mos"]
            out["timbre_leaderboard"] = timbre["leaderboard"]
            for sys_name, row in out["system_mos"].items():
                t_info = timbre["system_mos"].get(sys_name)
                if t_info:
                    t_mean = float(t_info["mushra_mean"])
                    row["timbre_mean"] = t_mean
                    row["timbre_ci95"] = float(t_info["ci95"])
                    row["timbre_bias_delta"] = round(t_mean - float(row["mushra_mean"]), 2)
            for lb_row in out["leaderboard"]:
                s_info = out["system_mos"].get(lb_row["name"], {})
                if "timbre_mean" in s_info:
                    lb_row["timbre_mean"] = s_info["timbre_mean"]
                    lb_row["timbre_ci95"] = s_info["timbre_ci95"]
                    lb_row["timbre_bias_delta"] = s_info["timbre_bias_delta"]

    return out


def _find_source_dir(root: Path) -> Optional[Path]:
    for cand in ("source", "src", "reference", "ref", "原声"):
        sub = root / cand
        if sub.is_dir():
            return sub
    return None


def import_real_competitor_pack(pack_path: str | Path) -> Dict[str, Any]:
    """Import a real product-vs-competitor audio directory OR exported MUSHRA/blind JSON/CSV pack."""
    p = Path(pack_path).resolve()
    if not p.exists():
        raise FileNotFoundError(f"Pack path not found: {p}")

    # Case 1: JSON listening result export (MUSHRA or blind votes)
    if p.is_file() and p.suffix.lower() == ".json":
        obj = json.loads(p.read_text(encoding="utf-8"))
        if isinstance(obj, dict) and isinstance(obj.get("trials"), list):
            screen = screen_mushra_assessor(obj["trials"])
            conv = mushra_to_votes_and_mos(obj["trials"])
            return {
                "kind": "mushra_json",
                "path": str(p),
                "trials": obj["trials"],
                "screening": screen,
                "votes": conv["votes"],
                "votes_by_system": conv["votes_by_system"],
                "rich_votes": conv["rich_votes"],
                "leaderboard": conv["leaderboard"],
                "has_orthogonal_2d": bool(conv.get("has_orthogonal_2d")),
                "timbre_leaderboard": conv.get("timbre_leaderboard") or [],
            }
        if isinstance(obj, dict) and "calibrate_csv" in obj and Path(str(obj["calibrate_csv"])).is_file():
            return import_real_competitor_pack(obj["calibrate_csv"])
        if isinstance(obj, dict) and (isinstance(obj.get("rich_votes"), list) or isinstance(obj.get("votes"), list)):
            from .human_aligner import parse_rich_votes

            raw_src = obj.get("rich_votes") if isinstance(obj.get("rich_votes"), list) else obj.get("votes")
            rich_parsed = parse_rich_votes(raw_src or [])
            votes = [(rv["a"], rv["b"], rv["winner"]) for rv in rich_parsed]
            return {
                "kind": "votes_json",
                "path": str(p),
                "votes": votes,
                "votes_by_system": votes,
                "rich_votes": rich_parsed,
            }
        raise ValueError(f"Unrecognized JSON listening format in {p}")

    # Case 2: CSV blind votes (`sample_a,sample_b,human_winner` + optional margin/weight/stem)
    if p.is_file() and p.suffix.lower() == ".csv":
        from .human_aligner import parse_rich_votes

        raw_rows: List[Dict[str, Any]] = []
        with open(p, "r", encoding="utf-8-sig") as f:
            reader = csv.DictReader(f)
            for row in reader:
                raw_rows.append(dict(row))
        rich_parsed = parse_rich_votes(raw_rows)
        votes_csv: List[Tuple[str, str, str]] = [(rv["a"], rv["b"], rv["winner"]) for rv in rich_parsed]
        return {
            "kind": "votes_csv",
            "path": str(p),
            "votes": votes_csv,
            "votes_by_system": votes_csv,
            "rich_votes": rich_parsed,
        }

    # Case 3: Structured directory (`ours/`, `competitor_a/`, optional `source/`)
    if p.is_dir():
        src_dir = _find_source_dir(p)
        sys_dirs: Dict[str, Path] = {}
        for sub in sorted(p.iterdir()):
            if not sub.is_dir():
                continue
            if src_dir is not None and sub.resolve() == src_dir.resolve():
                continue
            has_audio = any(f.is_file() and f.suffix.lower() in AUDIO_EXTS for f in sub.rglob("*"))
            if has_audio:
                sys_dirs[sub.name] = sub

        # If stems overlap across systems, align utterances per MUSHRA trial; otherwise index sequentially
        sys_files: Dict[str, Dict[str, Path]] = {}
        for sname, sdir in sys_dirs.items():
            fmap: Dict[str, Path] = {}
            for f in sorted(sdir.rglob("*")):
                if f.is_file() and f.suffix.lower() in AUDIO_EXTS:
                    fmap[f.stem] = f.resolve()
            sys_files[sname] = fmap

        src_files: Dict[str, Path] = {}
        if src_dir is not None:
            for f in sorted(src_dir.rglob("*")):
                if f.is_file() and f.suffix.lower() in AUDIO_EXTS:
                    src_files[f.stem] = f.resolve()

        trial_items: List[Dict[str, Any]] = []
        if len(sys_files) >= 2:
            common_stems = sorted(set.intersection(*(set(m.keys()) for m in sys_files.values())))
            if not common_stems:
                # Positional alignment fallback when competitor filenames differ
                min_n = min(len(m) for m in sys_files.values())
                ordered_lists = {sn: list(m.values())[:min_n] for sn, m in sys_files.items()}
                for idx in range(min_n):
                    trial_items.append({
                        "utterance_id": f"utt_{idx+1:02d}",
                        "source_path": None,
                        "systems": {sn: str(ordered_lists[sn][idx]) for sn in sys_files},
                    })
            else:
                for st in common_stems:
                    trial_items.append({
                        "utterance_id": st,
                        "source_path": str(src_files[st]) if st in src_files else None,
                        "systems": {sn: str(sys_files[sn][st]) for sn in sys_files},
                    })

        return {
            "kind": "audio_pack_dir",
            "path": str(p),
            "system_names": list(sys_dirs.keys()),
            "system_dirs": {k: str(v) for k, v in sys_dirs.items()},
            "source_dir": str(src_dir) if src_dir else None,
            "aligned_trials": trial_items,
            "trial_count": len(trial_items),
        }

    raise ValueError(f"Unsupported pack format: {p}")
