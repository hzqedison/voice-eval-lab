"""Plugin 08: FunASR SeACo-Paraformer-zh (Chinese high-precision ASR + CER swallow diff)."""

from __future__ import annotations

from typing import Dict, List, Optional

import numpy as np

from ..scoring import SampleEvalResult
from .base import BaseEnginePlugin, EngineSpec, EvalStageContext, ScoreColumn


class FunASRZhPlugin(BaseEnginePlugin):
    spec = EngineSpec(
        key="asr",
        name="FunASR 中文ASR",
        desc="中文高精度字错率 CER & 吞字检测（仅中文）",
        org="阿里达摩院 (ModelScope)",
        upstream_repo="modelscope/FunASR",
        order=70,
        default_enabled=True,
        languages=("zh",),
        language_badge="仅中文",
        source_type="modelscope",
        source_label="中文清晰度/吞字（ModelScope）",
        repo_id="iic/speech_seaco_paraformer_large_asr_nat-zh-cn-16k-common-vocab8404-pytorch",
        cache_spec={"ms_glob": "*paraformer*", "weight_file": "model.pt", "glob": "*.pt"},
        score_columns=(
            ScoreColumn(
                key="asr",
                header="中文ASR",
                group="intelligibility",
                sub_weight_key="g3_asr",
                default_sub_weight=1.0,
                tooltip="达摩院 Paraformer-zh 中文识别字错率映射分（仅中文语境启用，支持热词），吞字越少分越高。",
            ),
        ),
        presets=("all", "standard"),
        supports_cuda=True,
        supports_mps=False,
    )

    def run_stage(self, ctx: EvalStageContext) -> None:
        from ..accelerator import get_precision_mode_from_ctx
        from ..metrics_asr import FunASRMetric, compute_cer_and_diff
        from ..runtime_cache import get_cache_mode_from_ctx, get_or_load_model

        dev = ctx.effective_device(self.spec)
        pm = get_precision_mode_from_ctx(ctx)
        m, retained = get_or_load_model(
            f"asr|{dev}|{pm}",
            lambda: FunASRMetric(device=dev, precision_mode=pm),
            est_mb=1200,
            on_gpu=dev.startswith("cuda"),
            mode=get_cache_mode_from_ctx(ctx),
            gpu_device=dev,
        )
        try:
            ctx.check_cancel()
            hw_set = {(it.get("hotwords") or "").strip() for it in ctx.eval_items}
            if len(ctx.audios) > 1 and len(hw_set) == 1 and hasattr(m, "transcribe_batch"):
                shared_hw = next(iter(hw_set)) or None
                hyps = m.transcribe_batch([a.wav16k_path for a in ctx.audios], hotwords=shared_hw)
                auto_src_ref: Optional[str] = None
                for it, r, hyp in zip(ctx.eval_items, ctx.results, hyps):
                    manual_ref = (it.get("ref_text") or "").strip() or None
                    eff_ref = manual_ref or (
                        auto_src_ref
                        or ((it.get("_auto_src_ref") or "").strip() or None)
                        if not r.is_source
                        else None
                    )
                    r.asr_text = hyp
                    if eff_ref:
                        cer, diffs = compute_cer_and_diff(eff_ref, hyp)
                        r.raw_metrics["asr_cer"] = cer
                        r.asr_diff = list(diffs)
                    else:
                        r.raw_metrics["asr_cer"] = None
                        r.asr_diff = []
                    if r.is_source and r.asr_text.strip():
                        auto_src_ref = r.asr_text.strip()
                    if not manual_ref and eff_ref:
                        r.raw_metrics["asr_ref_mode"] = "source_asr"
            else:
                auto_src_ref = None
                for it, a, r in zip(ctx.eval_items, ctx.audios, ctx.results):
                    ctx.check_cancel()
                    manual_ref = (it.get("ref_text") or "").strip() or None
                    eff_ref = manual_ref or (
                        auto_src_ref
                        or ((it.get("_auto_src_ref") or "").strip() or None)
                        if not r.is_source
                        else None
                    )
                    asr_out = m.evaluate(
                        a.wav16k_path,
                        ref_text=eff_ref,
                        hotwords=it.get("hotwords"),
                    )
                    r.asr_text = str(asr_out.get("asr_text") or "")
                    r.asr_diff = list(asr_out.get("asr_diff") or [])
                    r.raw_metrics["asr_cer"] = asr_out.get("asr_cer")
                    if r.is_source and r.asr_text.strip():
                        auto_src_ref = r.asr_text.strip()
                    if not manual_ref and eff_ref:
                        r.raw_metrics["asr_ref_mode"] = "source_asr"
        finally:
            if not retained:
                del m

    def normalize_scores(self, result: SampleEvalResult, cfg: dict) -> Dict[str, Optional[float]]:
        cer = result.raw_metrics.get("asr_cer")
        if cer is None:
            return {"asr": None}
        sw = cfg.get("sub_weights", {})
        scale = float(sw.get("cer_penalty_scale", 4.0))
        e = max(0.0, float(cer))
        # Linear scale in [0, 0.15] preserves standard benchmark anchors (err=0.10 -> 3.00);
        # smooth exponential tail above 0.15 prevents saturation at 20%+ error rates.
        if e <= 0.15:
            val = 5.0 * (1.0 - e * scale)
        else:
            s_edge = max(1.0, 5.0 * (1.0 - 0.15 * scale))
            val = 1.0 + (s_edge - 1.0) * float(np.exp(-4.5 * (e - 0.15)))
        return {"asr": round(float(np.clip(val, 1.0, 5.0)), 4)}

    def check_diagnostics(self, result: SampleEvalResult) -> List[str]:
        cer = result.raw_metrics.get("asr_cer")
        if cer is not None and float(cer) > 0.02:
            return [f"中文吞字/错音 (CER={float(cer)*100:.1f}%): {'；'.join(result.asr_diff[:5])}"]
        return []
