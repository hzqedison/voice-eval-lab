"""Plugin 15: Wide-range singing pitch accuracy, octave alignment & vocal crack detector (65-1100 Hz)."""

from __future__ import annotations

from pathlib import Path
from typing import Dict, List, Optional

import numpy as np

from ..scoring import SampleEvalResult
from .base import BaseEnginePlugin, EngineSpec, EvalStageContext, ScoreColumn


class SingingPitchPlugin(BaseEnginePlugin):
    spec = EngineSpec(
        key="sing_pitch",
        name="歌声宽域音准",
        desc="65–1100Hz 跑调/八度对齐/破音跳频检测 (内置确定性)",
        org="Voice Eval Lab",
        upstream_repo="built-in/sing-pitch-dsp",
        order=96,
        default_enabled=False,
        languages=("all",),
        language_badge="歌声专用",
        source_type="builtin",
        source_label="内置宽域音准与破音引擎（免下载）",
        repo_id="built-in/sing-pitch",
        cache_spec={"local_kind": "builtin"},
        score_columns=(
            ScoreColumn(
                key="sing_pitch",
                header="音准唱功",
                group="stability",
                sub_weight_key="g4_sing_pitch",
                default_sub_weight=0.40,
                tooltip="宽域歌声 F0 (65–1100 Hz)：支持男↔女声 ±12/24 半音跨八度自动对齐，测算半音跑调 RMSE、±50 音分音准命中率 (RPA) 与高音破音跳频密度。",
            ),
        ),
        presets=("singing",),
        supports_cuda=False,
        supports_mps=False,
    )

    def run_stage(self, ctx: EvalStageContext) -> None:
        from ..metrics_sing_pitch import compute_singing_pitch_metrics

        for item, a, r in zip(ctx.eval_items, ctx.audios, ctx.results):
            ctx.check_cancel()
            src_wav = None
            sp = item.get("source_path")
            if sp and not r.is_source:
                src_a = ctx.audio_by_resolved.get(str(Path(sp).resolve()))
                if src_a is not None:
                    src_wav = src_a.waveform_16k
            out = compute_singing_pitch_metrics(a.waveform_16k, src_wav_16k=src_wav)
            tl = out.pop("_timeline", [])
            r.raw_metrics.update(out)
            r.timelines["sing_pitch"] = list(tl)

    def normalize_scores(self, result: SampleEvalResult, cfg: dict) -> Dict[str, Optional[float]]:
        m = result.raw_metrics
        brk = m.get("sing_break_pct")
        if brk is None:
            return {"sing_pitch": None}

        jitter = float(m.get("sing_pitch_jitter_st") or 0.0)
        brk_v = float(brk)
        rpa = m.get("sing_rpa_50c")
        rmse = m.get("sing_f0_rmse_st")
        corr = m.get("sing_f0_corr")

        if rpa is not None and rmse is not None:
            rpa_sc = float(np.clip(1.0 + (float(rpa) - 45.0) / 51.0 * 4.0, 1.0, 5.0))
            rmse_sc = float(np.clip(5.0 - (float(rmse) - 0.25) / 1.95 * 4.0, 1.0, 5.0))
            corr_sc = float(np.clip(1.0 + (float(corr or 0.0) - 0.40) / 0.55 * 4.0, 1.0, 5.0))
            base = 0.45 * rpa_sc + 0.35 * rmse_sc + 0.20 * corr_sc
            pen = min(1.5, brk_v * 0.14 + max(0.0, jitter - 0.18) * 1.8)
            score = float(np.clip(base - pen, 1.0, 5.0))
        else:
            # Mode 2 (without reference vocal): score pitch smoothness & break-free singing stability
            score = float(np.clip(4.8 - brk_v * 0.24 - max(0.0, jitter - 0.12) * 3.0, 1.0, 5.0))
        return {"sing_pitch": round(score, 4)}

    def check_diagnostics(self, result: SampleEvalResult) -> List[str]:
        m = result.raw_metrics
        out: List[str] = []
        rpa = m.get("sing_rpa_50c")
        rmse = m.get("sing_f0_rmse_st")
        brk = m.get("sing_break_pct")
        if not result.is_source and rmse is not None and (float(rmse) > 1.2 or float(rpa or 100.0) < 65.0):
            out.append(
                f"歌声存在明显跑调偏移 (RMSE {float(rmse):.2f} 半音 · ±50音分命中 {float(rpa or 0):.1f}%)"
            )
        if brk is not None and float(brk) >= 3.5:
            out.append(
                f"检测到高音破音 / 异常八度跳频 (跳频帧占比 {float(brk):.1f}%，请到【秒级排障曲线】点红叉复听)"
            )
        return out
