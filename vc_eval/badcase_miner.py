"""Badcase Auto-Miner: slices worst timestamped failure segments + source/peer refs for R&D fine-tuning."""

from __future__ import annotations

import csv
import json
import re
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

import numpy as np
import soundfile as sf

from .audio_io import load_audio_single, resample_deterministic
from .diagnostics_ai import detect_timeline_anomalies
from .i18n import get_ui_language
from .scoring import (
    SampleEvalResult,
    display_total_score,
    get_result_content_type,
    get_result_eval_coverage,
    is_result_rank_eligible,
)


def _safe_slug(text: str) -> str:
    clean = re.sub(r"[^A-Za-z0-9._-]+", "_", str(text or "sample")).strip("._")
    return clean[:36] or "sample"


def _load_full_audio(path: Path) -> Tuple[np.ndarray, int]:
    orig, orig_sr = load_audio_single(str(path), target_sr=None)
    return orig, int(orig_sr)


def _slice_wav(wav: np.ndarray, sr: int, s0: float, s1: float) -> np.ndarray:
    i0 = max(0, int(round(s0 * sr)))
    i1 = min(len(wav), int(round(s1 * sr)))
    if i1 <= i0:
        return wav[: min(len(wav), sr)]
    return wav[i0:i1].astype(np.float32)


def _anomaly_severity(anom: Dict[str, Any]) -> float:
    t = str(anom.get("type", "")).lower()
    if "metallic" in t or "金属" in t:
        return 95.0
    if "octave" in t or "f0 glitch" in t or "八度" in t:
        return 92.0
    if "singpitch" in t or "跑调" in t or "破音" in t:
        return 91.0
    if "click" in t or "咔嗒" in t:
        return 88.0
    if "aasist3" in t or "vocoder artifact" in t or "合成伪影" in t:
        return 86.0
    if "singmos" in t or "歌声自然度" in t:
        return 85.0
    if "utmos" in t or "scoreq" in t:
        return 84.0
    if "midhnr" in t or "mud" in t or "谐波" in t:
        return 76.0
    if "smear" in t or "wet" in t or "湿糊" in t:
        return 72.0
    if "timbre" in t or "音色" in t:
        return 68.0
    return 55.0


def export_badcase_bundle(
    results: List[SampleEvalResult],
    out_dir: str | Path,
    top_k: int = 5,
    pad_sec: float = 0.8,
    max_clip_sec: float = 4.0,
    content_type: Optional[str] = None,
) -> Dict[str, Any]:
    """Extract worst Top-K failure slices per sample alongside source/peer A/B reference clips."""
    out_root = Path(out_dir).resolve()
    clips_dir = out_root / "clips"
    clips_dir.mkdir(parents=True, exist_ok=True)

    srcs = [r for r in results if r.is_source and r.path and Path(r.path).is_file()]
    src_by_ct: Dict[str, SampleEvalResult] = {get_result_content_type(r): r for r in srcs}

    raw_vcs = [r for r in results if not r.is_source and r.path and Path(r.path).is_file()]

    def _badcase_sort_key(x: SampleEvalResult) -> Tuple[int, float, str]:
        dt = display_total_score(x)
        if dt is None:
            return (0, 0.0, str(x.name))
        return (1, float(dt), str(x.name))

    vcs = sorted(raw_vcs, key=_badcase_sort_key)

    best_peer_by_ct: Dict[str, SampleEvalResult] = {}
    for dom_k in ("speech", "singing"):
        dom_elig = [
            x for x in vcs
            if get_result_content_type(x) == dom_k
            and is_result_rank_eligible(x)
            and display_total_score(x) is not None
        ]
        if len(dom_elig) >= 2:
            best_peer_by_ct[dom_k] = max(dom_elig, key=lambda x: float(display_total_score(x) or 0.0))

    audio_cache: Dict[str, Optional[Tuple[np.ndarray, int]]] = {}

    def _get_audio(path_str: str) -> Optional[Tuple[np.ndarray, int]]:
        try:
            rp = str(Path(path_str).resolve())
        except Exception:
            return None
        if rp not in audio_cache:
            if not Path(rp).is_file():
                audio_cache[rp] = None
                return None
            try:
                audio_cache[rp] = _load_full_audio(Path(rp))
            except Exception:
                audio_cache[rp] = None
        return audio_cache[rp]

    records: List[Dict[str, Any]] = []
    idx_seq = 0
    for r in vcs:
        if content_type is not None:
            eff_ctype = str(content_type).strip().lower() or "speech"
        else:
            rm = r.raw_metrics or {}
            if str(getattr(r, "content_type", "") or "").strip():
                eff_ctype = get_result_content_type(r)
            else:
                eff_ctype = (
                    "singing"
                    if (
                        rm.get("singmos_mos") is not None
                        or rm.get("sing_break_pct") is not None
                        or bool(r.timelines.get("sing_pitch"))
                        or bool(r.timelines.get("singmos"))
                    )
                    else "speech"
                )
        src_r = src_by_ct.get(eff_ctype)
        best_peer = best_peer_by_ct.get(eff_ctype)
        disp_tot_r = display_total_score(r)
        cov_r = get_result_eval_coverage(r)
        anoms = list(detect_timeline_anomalies(r, content_type=eff_ctype, source_ref=src_r))
        # Fallback to lowest UTMOSv2 / SingMOS / AASIST3 window if no formal threshold alert tripped
        if not anoms:
            picked_fb = None
            for fb_key, fb_type in (("utmos", "Lowest Window (UTMOSv2)"), ("singmos", "Lowest Window (SingMOS-Pro)"), ("aasist3", "Lowest Window (AASIST3)")):
                tl_fb = r.timelines.get(fb_key) or []
                if tl_fb:
                    worst = min(tl_fb, key=lambda x: float(x.get("score", x.get("bonafide_prob", 5.0))))
                    picked_fb = {
                        "time_range": f"{float(worst['start']):.1f}s-{float(worst['end']):.1f}s",
                        "start_sec": float(worst["start"]),
                        "end_sec": float(worst["end"]),
                        "type": fb_type,
                        "value": round(float(worst.get("score", worst.get("bonafide_prob", 0.0))), 3),
                        "hint": "Worst segment of this clip by sliding-window score",
                    }
                    break
            if picked_fb is not None:
                anoms = [picked_fb]
            else:
                dur = float(r.dsp.get("duration_sec") or 2.0)
                anoms = [{
                    "time_range": f"0.0s-{min(dur, max_clip_sec):.1f}s",
                    "start_sec": 0.0,
                    "end_sec": min(dur, max_clip_sec),
                    "type": "Full Clip Summary" if disp_tot_r is not None else "Unscored / Incomplete Clip",
                    "value": round(float(disp_tot_r), 3) if disp_tot_r is not None else None,
                    "hint": "Overall lowest-scoring clip" if disp_tot_r is not None else f"Evidence status: {cov_r['evidence_status']}",
                }]

        anoms.sort(key=_anomaly_severity, reverse=True)
        picked_spans: List[Tuple[float, float]] = []
        chosen: List[Dict[str, Any]] = []
        dur_total = float(r.dsp.get("duration_sec") or 10.0)

        for a in anoms:
            s0 = max(0.0, float(a.get("start_sec", 0.0)) - pad_sec)
            s1 = min(dur_total, max(s0 + 0.6, float(a.get("end_sec", 1.0)) + pad_sec))
            if s1 - s0 > max_clip_sec:
                mid = 0.5 * (float(a.get("start_sec", 0.0)) + float(a.get("end_sec", 1.0)))
                s0 = max(0.0, mid - 0.5 * max_clip_sec)
                s1 = min(dur_total, s0 + max_clip_sec)
            # Deduplicate heavily overlapping windows
            overlap = any(min(s1, p1) - max(s0, p0) > 0.5 * (s1 - s0) for p0, p1 in picked_spans)
            if overlap:
                continue
            picked_spans.append((s0, s1))
            chosen.append({"anom": a, "s0": round(s0, 2), "s1": round(s1, 2)})
            if len(chosen) >= max(1, int(top_k)):
                break

        vc_loaded = _get_audio(r.path)
        if vc_loaded is None:
            continue
        vc_wav, vc_sr = vc_loaded

        for item in chosen:
            idx_seq += 1
            a = item["anom"]
            s0, s1 = item["s0"], item["s1"]
            slug = _safe_slug(r.name)
            kind_slug = _safe_slug(str(a.get("type", "anom")).split("(")[0])
            base_stem = f"{idx_seq:03d}_{slug}_{s0:.1f}s_{kind_slug}"

            vc_clip = _slice_wav(vc_wav, vc_sr, s0, s1)
            if vc_clip.size == 0 or vc_sr <= 0:
                continue
            vc_out = clips_dir / f"{base_stem}_VC.wav"
            try:
                sf.write(str(vc_out), vc_clip, vc_sr, subtype="PCM_16")
            except (OSError, RuntimeError):
                continue

            src_out_str = ""
            if src_r is not None:
                src_loaded = _get_audio(src_r.path)
                if src_loaded is not None:
                    try:
                        swav, ssr = src_loaded
                        s_clip = _slice_wav(swav, ssr, s0, s1)
                        if s_clip.size > 0 and ssr > 0:
                            s_out = clips_dir / f"{base_stem}_SOURCE.wav"
                            sf.write(str(s_out), s_clip, ssr, subtype="PCM_16")
                            src_out_str = str(s_out)
                    except (OSError, RuntimeError):
                        src_out_str = ""

            peer_out_str = ""
            if best_peer is not None and best_peer.path != r.path:
                peer_loaded = _get_audio(best_peer.path)
                if peer_loaded is not None:
                    try:
                        pwav, psr = peer_loaded
                        p_clip = _slice_wav(pwav, psr, s0, s1)
                        if p_clip.size > 0 and psr > 0:
                            if psr != vc_sr:
                                p_clip = resample_deterministic(p_clip, psr, vc_sr)
                                psr = vc_sr
                            p_out = clips_dir / f"{base_stem}_PEER.wav"
                            sf.write(str(p_out), p_clip, psr, subtype="PCM_16")
                            peer_out_str = str(p_out)
                    except (OSError, RuntimeError, ValueError):
                        peer_out_str = ""

            records.append({
                "index": idx_seq,
                "sample": r.name,
                "content_type": eff_ctype,
                "evidence_status": cov_r["evidence_status"],
                "total_score": disp_tot_r,
                "start_sec": s0,
                "end_sec": s1,
                "anomaly_type": a.get("type"),
                "value": a.get("value"),
                "hint": a.get("hint"),
                "vc_clip": str(vc_out),
                "source_clip": src_out_str,
                "peer_clip": peer_out_str,
            })

    m_json = out_root / "badcase_manifest.json"
    m_json.write_text(json.dumps(records, ensure_ascii=False, indent=2), encoding="utf-8")

    m_csv = out_root / "badcase_manifest.csv"
    fieldnames = ["index", "sample", "content_type", "evidence_status", "total_score", "start_sec", "end_sec", "anomaly_type", "value", "hint", "vc_clip", "source_clip", "peer_clip"]
    with open(m_csv, "w", newline="", encoding="utf-8-sig") as f:
        w = csv.DictWriter(f, fieldnames=fieldnames)
        w.writeheader()
        w.writerows(records)

    is_zh = get_ui_language() == "zh"
    lines = [
        "# Voice Eval Lab — R&D 坏例切片诊断包 (Badcase Bundle)" if is_zh else "# Voice Eval Lab — R&D Badcase Diagnostic Bundle",
        "",
        f"- {'导出片段数' if is_zh else 'Exported badcase slices'}: **{len(records)}**",
        f"- {'切片清单 JSON' if is_zh else 'Manifest JSON'}: `{m_json.name}` | CSV: `{m_csv.name}`",
        "",
        "| # | Sample | Window | Anomaly Type | Value | Hint |",
        "| :---: | :--- | :---: | :--- | :---: | :--- |",
    ]
    for rec in records:
        lines.append(
            f"| {rec['index']} | {rec['sample']} | `{rec['start_sec']:.1f}s - {rec['end_sec']:.1f}s` | {rec['anomaly_type']} | `{rec['value']}` | {rec['hint']} |"
        )
    readme_p = out_root / "README_BADCASES.md"
    readme_p.write_text("\n".join(lines) + "\n", encoding="utf-8")

    return {
        "out_dir": str(out_root),
        "exported_count": len(records),
        "records": records,
        "manifest_json": str(m_json),
        "manifest_csv": str(m_csv),
        "readme_md": str(readme_p),
    }
