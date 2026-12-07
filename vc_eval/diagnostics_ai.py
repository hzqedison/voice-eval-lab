"""AI-readable structured debugging log generator & spectral/timeline anomaly analyzer.

Produces complete, deterministic diagnostic logs explicitly formatted so developers can
paste them into AI coding assistants (Cursor / Claude / Antigravity) to diagnose vocoder,
VAD, denoiser, pitch, and timbre-stability bugs immediately.
"""

from __future__ import annotations

import json
from datetime import datetime
from typing import Any, Dict, List, Optional

import librosa
import numpy as np

from .scoring import GROUP_META, SampleEvalResult, compare_pair, generate_plain_summary


def _fmt_sec(sec: float) -> str:
    s = max(0.0, float(sec))
    return f"{int(s // 60):02d}:{s % 60:04.1f}"


def compute_spectral_profile(wav_16k: np.ndarray) -> Dict[str, float]:
    """Extract deterministic frequency-band energy ratios to diagnose muffled/tinny/noisy vocoders."""
    y = np.asarray(wav_16k, dtype=np.float32).reshape(-1)
    sr = 16000
    if len(y) < 512:
        return {}
    S = np.abs(librosa.stft(y, n_fft=1024, hop_length=256)) ** 2
    freqs = librosa.fft_frequencies(sr=sr, n_fft=1024)
    total = float(np.sum(S) + 1e-12)

    low_r = float(np.sum(S[(freqs >= 60) & (freqs < 300), :]) / total)       # Chest/boom/muffle band
    mid_r = float(np.sum(S[(freqs >= 300) & (freqs < 3000), :]) / total)     # Core intelligibility formants
    high_r = float(np.sum(S[(freqs >= 3000) & (freqs < 7500), :]) / total)   # Air/sibilance/brightness
    centroid = float(np.mean(librosa.feature.spectral_centroid(S=np.sqrt(S), sr=sr)))
    flatness = float(np.mean(librosa.feature.spectral_flatness(S=np.sqrt(S))))
    rolloff85 = float(np.mean(librosa.feature.spectral_rolloff(S=np.sqrt(S), sr=sr, roll_percent=0.85)))

    return {
        "band_low_60_300_pct": round(low_r * 100.0, 2),
        "band_mid_300_3k_pct": round(mid_r * 100.0, 2),
        "band_high_3k_7k5_pct": round(high_r * 100.0, 2),
        "spectral_centroid_hz": round(centroid, 1),
        "spectral_rolloff85_hz": round(rolloff85, 1),
        "spectral_flatness": round(flatness, 5),
    }


def detect_timeline_anomalies(result: SampleEvalResult) -> List[Dict[str, Any]]:
    """Extract exact timestamped dips from sliding-window UTMOSv2 & CAM++ timelines."""
    anomalies: List[Dict[str, Any]] = []
    ut_tl = result.timelines.get("utmos") or []
    if len(ut_tl) >= 2:
        mean_ut = float(np.mean([p["score"] for p in ut_tl]))
        for pt in ut_tl:
            drop = pt["score"] - mean_ut
            if pt["score"] < 2.2 or drop <= -0.45:
                anomalies.append({
                    "time_range": f"{_fmt_sec(pt['start'])}-{_fmt_sec(pt['end'])}",
                    "start_sec": pt["start"],
                    "end_sec": pt["end"],
                    "type": "自然度骤降 (UTMOSv2)",
                    "value": round(pt["score"], 3),
                    "delta_vs_mean": round(drop, 3),
                    "hint": "该时间段可能存在电音、咬字失真、抽气杂音或声码器伪影",
                })

    spk_tl = result.timelines.get("timbre") or []
    if spk_tl:
        for pt in spk_tl:
            if pt["sim"] < 0.72:
                anomalies.append({
                    "time_range": f"{_fmt_sec(pt['start'])}-{_fmt_sec(pt['end'])}",
                    "start_sec": pt["start"],
                    "end_sec": pt["end"],
                    "type": "音色波动/漂移 (CAM++)",
                    "value": round(pt["sim"], 3),
                    "delta_vs_mean": round(pt["sim"] - float(result.raw_metrics.get("timbre_consistency_mean") or pt["sim"]), 3),
                    "hint": "该时间段音色偏离全局均值或与前段突变，检查变调/串音/断层",
                })

    # Add edge noise anomalies from DSP check
    dsp = result.dsp or {}
    if dsp.get("head_lead_sec", 0.0) >= 0.25 and dsp.get("head_noise_peak_db", -90.0) > -45.0:
        anomalies.append({
            "time_range": f"00:00.0-{_fmt_sec(dsp['head_lead_sec'])}",
            "start_sec": 0.0,
            "end_sec": float(dsp["head_lead_sec"]),
            "type": "句首非语音杂音泄漏 (DSP)",
            "value": dsp["head_noise_peak_db"],
            "delta_vs_mean": None,
            "hint": "起音前 VAD/门限未拦住环境噪、唇齿音或误转杂字",
        })
    if dsp.get("tail_trail_sec", 0.0) >= 0.20 and dsp.get("tail_noise_peak_db", -90.0) > -45.0:
        dur = float(dsp.get("duration_sec") or 0.0)
        st = max(0.0, dur - float(dsp["tail_trail_sec"]))
        anomalies.append({
            "time_range": f"{_fmt_sec(st)}-{_fmt_sec(dur)}",
            "start_sec": round(st, 2),
            "end_sec": round(dur, 2),
            "type": "句尾按键/底噪泄漏 (DSP)",
            "value": dsp["tail_noise_peak_db"],
            "delta_vs_mean": None,
            "hint": "尾音结束后门限关闭偏慢，漏出键盘/鼠标敲击或底噪",
        })

    anomalies.sort(key=lambda x: x["start_sec"])
    return anomalies


def build_ai_debug_payload(
    results: List[SampleEvalResult],
    cfg: dict,
    ref_text: Optional[str] = None,
    source_path: Optional[str] = None,
) -> Dict[str, Any]:
    """Build complete structured JSON payload designed for direct AI-assisted debugging & diffing."""
    src_rows = [r for r in results if r.is_source]
    vc_ranked = sorted([r for r in results if not r.is_source], key=lambda r: r.total_score, reverse=True)
    summary = generate_plain_summary(results, cfg)

    pairwise_diff = None
    if len(vc_ranked) >= 2:
        a, b = vc_ranked[0], vc_ranked[1]
        raw_deltas = {}
        for k in sorted(set(a.raw_metrics.keys()) | set(b.raw_metrics.keys())):
            va, vb = a.raw_metrics.get(k), b.raw_metrics.get(k)
            if isinstance(va, (int, float)) and isinstance(vb, (int, float)):
                raw_deltas[k] = {"best": va, "second": vb, "delta_best_minus_second": round(va - vb, 4)}
        pairwise_diff = {
            "best": a.name,
            "second": b.name,
            "group_comparison": compare_pair(a, b, cfg),
            "raw_metric_deltas": raw_deltas,
        }

    samples_data = []
    for r in src_rows + vc_ranked:
        samples_data.append({
            "name": r.name,
            "path": r.path,
            "is_source": r.is_source,
            "grade": r.grade,
            "total_score": r.total_score,
            "group_scores": r.dim_scores,
            "per_engine_normalized_scores": r.engine_scores,
            "raw_objective_metrics": r.raw_metrics,
            "dsp_and_spectral": r.dsp,
            "asr_transcription": r.asr_text,
            "asr_phoneme_diff": r.asr_diff,
            "diagnostics_alerts": r.diagnostics,
            "timestamped_anomalies": detect_timeline_anomalies(r),
            "timelines": r.timelines,
        })

    from .model_updater import get_local_model_manifest

    manifest = get_local_model_manifest()
    model_versions = {k: v["local_version"] for k, v in manifest.items() if v.get("ready")}

    return {
        "schema_version": "vc-eval-ai-debug-v1",
        "generated_at": datetime.now().isoformat(timespec="seconds"),
        "mode": "source_vs_vcs" if (source_path or src_rows) else "vc_vs_vc",
        "language": str(cfg.get("runtime", {}).get("language", "zh")),
        "weights": cfg.get("weights", {}),
        "model_versions": model_versions,
        "reference_text": ref_text,
        "summary": summary,
        "top2_diff": pairwise_diff,
        "samples": samples_data,
    }


def build_ai_debug_markdown(
    results: List[SampleEvalResult],
    cfg: dict,
    ref_text: Optional[str] = None,
    source_path: Optional[str] = None,
) -> str:
    """Generate a compact, information-dense Markdown log optimized for pasting directly into an AI assistant."""
    payload = build_ai_debug_payload(results, cfg, ref_text=ref_text, source_path=source_path)
    lines: List[str] = [
        "# VC-Eval AI 研发排障日志（可直接粘贴给 AI 分析问题与差异）",
        "",
        "## 给 AI 的排障指令提示",
        "请基于下方 100% 确定性 8 引擎客观评测数据、秒级时间轴低谷定位、频带能量剖面与 ASR 吞错 Diff，对比各样本差异并指出最可能出问题的模块（前端 VAD/降噪、音素内容编码器、基频 F0 预测、声码器重建或后处理门限），给出优先级排序的调优建议。",
        "",
        f"- **评测时间**：`{payload['generated_at']}`",
        f"- **对比模式**：`{payload['mode']}` · **测评语种**：`{payload.get('language', 'zh')}`",
        f"- **引擎版本指纹**：`{json.dumps(payload.get('model_versions', {}), ensure_ascii=False)}`",
        f"- **综合结论**：**{payload['summary']['headline']}**",
    ]
    for b in payload["summary"].get("bullets", []):
        lines.append(f"  - {b}")

    if payload.get("top2_diff"):
        td = payload["top2_diff"]
        lines += [
            "",
            f"## 关键差异对比（`{td['best']}` vs `{td['second']}`）",
            "",
            "| 能力组 | 第一名得分 | 第二名得分 | 差值 | 判定 |",
            "| :--- | :---: | :---: | :---: | :---: |",
        ]
        for row in td["group_comparison"]:
            ds = f"{row['diff']:+.4f}" if row["diff"] is not None else "N/A"
            lines.append(f"| {row['dim']} | {row['a']} | {row['b']} | {ds} | {row['winner']} |")

    lines += ["", "## 逐样本完整排障切片（含秒级异常时间点与频段剖面）", ""]
    for s in payload["samples"]:
        tag = "[原声基准] " if s["is_source"] else ""
        lines.append(f"### {tag}{s['name']} | 评级 `{s['grade']}` | 综合分 `{s['total_score']}`")
        lines.append(f"- **4 组得分**：`{json.dumps(s['group_scores'], ensure_ascii=False)}`")
        lines.append(f"- **8 引擎归一分**：`{json.dumps(s['per_engine_normalized_scores'], ensure_ascii=False)}`")
        lines.append(f"- **底层原始指标**：`{json.dumps(s['raw_objective_metrics'], ensure_ascii=False)}`")
        dsp = s["dsp_and_spectral"]
        lines.append(
            f"- **频段能量与声学**：时长 `{dsp.get('duration_sec')}s` | RMS `{dsp.get('rms_db')} dBFS` | "
            f"底噪 `{dsp.get('noise_floor_db')} dBFS` | 低频(60-300Hz) `{dsp.get('band_low_60_300_pct')}%` | "
            f"中频(300-3kHz) `{dsp.get('band_mid_300_3k_pct')}%` | 高频(3k-7.5kHz) `{dsp.get('band_high_3k_7k5_pct')}%` | "
            f"频谱质心 `{dsp.get('spectral_centroid_hz')} Hz`"
        )
        if s["asr_transcription"]:
            lines.append(f"- **ASR 转写**：`{s['asr_transcription']}`")
        if s["asr_phoneme_diff"]:
            lines.append(f"- **ASR 逐字吞错**：`{' ; '.join(s['asr_phoneme_diff'])}`")
        if s["timestamped_anomalies"]:
            lines.append("- **秒级异常时间点清单（研发可直接按秒复听）**：")
            for a in s["timestamped_anomalies"]:
                lines.append(f"  - `{a['time_range']}` | **{a['type']}** | 数值=`{a['value']}` | {a['hint']}")
        else:
            lines.append("- **秒级异常时间点清单**：无显著滑窗异常低谷。")
        lines.append("")

    return "\n".join(lines)
