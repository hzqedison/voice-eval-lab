"""Plugin 09 (NEW Engine #11): OpenAI Whisper Multilingual ASR (99 languages, WER for EN/EU, CER for CJK)."""

from __future__ import annotations

from typing import Dict, List, Optional

import numpy as np

from ..scoring import SampleEvalResult
from .base import BaseEnginePlugin, EngineSpec, EvalStageContext, ScoreColumn


class WhisperMultilingualPlugin(BaseEnginePlugin):
    spec = EngineSpec(
        key="whisper",
        name="Whisper 多语ASR",
        desc="海外 99 语种清晰度（英文 WER / 日韩 CER）",
        org="OpenAI (Transformers)",
        upstream_repo="openai/whisper-small",
        order=75,
        default_enabled=False,  # Auto-enabled whenever user selects en / ja / ko / global!
        languages=("all",),
        language_badge="海外 99 语种",
        source_type="huggingface",
        source_label="海外多语 ASR（HuggingFace）",
        repo_id="openai/whisper-small",
        cache_spec={"hf_dir_name": "models--openai--whisper-small", "glob": "*.safetensors", "alt_glob": "*.bin", "key_file": "model.safetensors"},
        score_columns=(
            ScoreColumn(
                key="whisper",
                header="多语ASR",
                group="intelligibility",
                sub_weight_key="g3_whisper",
                default_sub_weight=1.0,
                tooltip="OpenAI Whisper-small 99 语种识别：海外英/欧美语种按词错率 WER 计分，日韩按字错率 CER 计分。",
            ),
        ),
        presets=("all", "fast"),
        supports_cuda=True,
        supports_mps=False,
    )

    def run_stage(self, ctx: EvalStageContext) -> None:
        from ..metrics_whisper import WhisperMultilingualASRMetric, resolve_whisper_repo

        tier_pref = str(ctx.cfg.get("runtime", {}).get("whisper_model", "small"))
        tier, repo_id = resolve_whisper_repo(tier_pref)
        m = WhisperMultilingualASRMetric(device=ctx.effective_device(self.spec), repo_id=repo_id)
        try:
            auto_src_ref: Optional[str] = None
            for it, a, r in zip(ctx.eval_items, ctx.audios, ctx.results):
                ctx.check_cancel()
                manual_ref = (it.get("ref_text") or "").strip() or None
                eff_ref = manual_ref or (auto_src_ref if (not r.is_source and auto_src_ref) else None)
                out = m.evaluate(
                    a.waveform_16k,
                    ref_text=eff_ref,
                    language=ctx.language,
                    hotwords=it.get("hotwords"),
                )
                w_text = str(out.get("whisper_text") or "")
                if not r.asr_text:
                    r.asr_text = w_text
                if not r.asr_diff and out.get("whisper_diff"):
                    r.asr_diff = list(out["whisper_diff"])
                r.raw_metrics["whisper_err"] = out.get("whisper_err")
                r.raw_metrics["whisper_metric_kind"] = out.get("whisper_metric_kind")
                r.raw_metrics["whisper_model_tier"] = tier
                if r.is_source and w_text.strip():
                    auto_src_ref = w_text.strip()
                if not manual_ref and eff_ref:
                    r.raw_metrics["whisper_ref_mode"] = "source_asr"
        finally:
            del m

    def normalize_scores(self, result: SampleEvalResult, cfg: dict) -> Dict[str, Optional[float]]:
        err = result.raw_metrics.get("whisper_err")
        if err is None:
            return {"whisper": None}
        scale = float(cfg.get("sub_weights", {}).get("cer_penalty_scale", 4.0))
        return {"whisper": round(float(np.clip(5.0 * (1.0 - float(err) * scale), 1.0, 5.0)), 4)}

    def check_diagnostics(self, result: SampleEvalResult) -> List[str]:
        err = result.raw_metrics.get("whisper_err")
        if err is not None and float(err) > 0.03:
            kind = result.raw_metrics.get("whisper_metric_kind") or "WER"
            return [f"多语种清晰度/漏词 ({kind}={float(err)*100:.1f}%): {'；'.join(result.asr_diff[:5])}"]
        return []
