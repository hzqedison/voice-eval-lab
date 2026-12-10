"""Plugin 21: Spectra-AASIST3 (XLS-R-300M + KAN-AASIST) Next-Gen Vocoder Artifact & Deepfake Detection."""

from __future__ import annotations

from typing import Dict, List, Optional

import numpy as np

from ..scoring import SampleEvalResult
from .base import BaseEnginePlugin, EngineSpec, EvalStageContext, ScoreColumn


class SpectraAASIST3Plugin(BaseEnginePlugin):
    spec = EngineSpec(
        key="aasist3",
        name="Spectra-AASIST3",
        desc="2026 ASVspoof 5 新一代神经声码器伪影/鉴伪检测 (KAN-AASIST ONNX)",
        org="Lab260 (ASVspoof 5)",
        upstream_repo="lab260/Spectra-AASIST3",
        order=43,
        default_enabled=False,
        languages=("all",),
        language_badge="全球通用",
        source_type="huggingface",
        source_label="新一代声码器鉴伪 ONNX（HuggingFace）",
        repo_id="lab260/Spectra-AASIST3",
        cache_spec={
            "hf_dir_name": "models--lab260--Spectra-AASIST3",
            "glob": "*.onnx",
            "key_file": "spectra-aasist3.onnx",
        },
        score_columns=(
            ScoreColumn(
                key="aasist3",
                header="AASIST3鉴伪",
                group="naturalness",
                sub_weight_key="g1_aasist3",
                default_sub_weight=0.08,
                tooltip="Spectra-AASIST3（XLS-R-300M + KAN 图注意力 ONNX）：专抓新一代 Flow-Matching / Diffusion / HiFi-GAN 神经声码器相位与高频合成伪影。",
            ),
        ),
        presets=("flagship",),
        supports_cuda=False,
        supports_mps=False,
    )

    def run_stage(self, ctx: EvalStageContext) -> None:
        from ..accelerator import detect_accelerators, get_precision_mode_from_ctx
        from ..metrics_aasist3 import SpectraAASIST3Metric
        from ..runtime_cache import acquire_cached_model, get_cache_mode_from_ctx

        pm = get_precision_mode_from_ctx(ctx)
        is_dml = detect_accelerators().get("onnx_accelerator") == "directml"
        with acquire_cached_model(
            f"aasist3|onnx|{pm}",
            lambda: SpectraAASIST3Metric(precision_mode=pm),
            est_mb=1500 if is_dml else 1350,
            on_gpu=bool(is_dml),
            mode=get_cache_mode_from_ctx(ctx),
            gpu_device="cuda:0" if is_dml else "",
        ) as m:
            for a, r in zip(ctx.audios, ctx.results):
                ctx.check_cancel()
                out = m.evaluate(a.waveform_16k)
                tl = out.pop("_timeline", [])
                r.raw_metrics.update(out)
                if tl:
                    r.timelines["aasist3"] = list(tl)

    def normalize_scores(self, result: SampleEvalResult, cfg: dict) -> Dict[str, Optional[float]]:
        m = result.raw_metrics
        real_mean = m.get("aasist3_bonafide_prob")
        if real_mean is None:
            return {"aasist3": None}
        real_p20 = m.get("aasist3_bonafide_p20", real_mean)
        blended = 0.78 * float(real_mean) + 0.22 * float(real_p20)
        score = float(np.clip(1.0 + 4.0 * blended, 1.0, 5.0))
        real_min = m.get("aasist3_bonafide_min")
        if not result.is_source and real_min is not None and float(real_min) < 0.20:
            score = float(np.clip(score - min(1.20, (0.20 - float(real_min)) * 6.0), 1.0, 5.0))
        return {"aasist3": round(score, 4)}

    def check_diagnostics(self, result: SampleEvalResult) -> List[str]:
        m = result.raw_metrics
        out: List[str] = []
        real_mean = m.get("aasist3_bonafide_prob")
        real_min = m.get("aasist3_bonafide_min")
        if real_mean is not None and float(real_mean) < 0.45:
            out.append(
                f"Spectra-AASIST3 检出明显神经声码器合成伪影 (真人概率={float(real_mean) * 100:.1f}%)"
            )
        elif real_min is not None and float(real_min) < 0.20:
            out.append(
                f"Spectra-AASIST3 检出局部合成伪影/相位异常段落 (最低真人概率={float(real_min) * 100:.1f}%)"
            )
        return out
