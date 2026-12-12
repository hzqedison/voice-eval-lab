"""Plugin 09 (NEW Engine #11): OpenAI Whisper Multilingual ASR (99 languages, WER for EN/EU, CER for CJK)."""

from __future__ import annotations

from pathlib import Path
from typing import Dict, List, Optional, Tuple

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
        presets=("all", "standard"),
        supports_cuda=True,
        supports_mps=False,
    )

    def run_stage(self, ctx: EvalStageContext) -> None:
        from ..metrics_whisper import WhisperMultilingualASRMetric, resolve_whisper_repo
        from ..runtime_cache import get_cache_mode_from_ctx, get_or_load_model

        tier_pref = str(ctx.cfg.get("runtime", {}).get("whisper_model", "small"))
        tier, repo_id = resolve_whisper_repo(tier_pref)
        dev = ctx.effective_device(self.spec)
        est_mb = 2200 if "turbo" in str(repo_id).lower() else 1050
        m, retained = get_or_load_model(
            f"whisper|{dev}|{repo_id}",
            lambda: WhisperMultilingualASRMetric(device=dev, repo_id=repo_id),
            est_mb=est_mb,
            on_gpu=dev.startswith("cuda"),
            mode=get_cache_mode_from_ctx(ctx),
        )
        try:
            source_indices = [i for i, r in enumerate(ctx.results) if r.is_source]
            non_source_indices = [i for i, r in enumerate(ctx.results) if not r.is_source]
            source_paths_in_stage = list(
                dict.fromkeys(
                    str(Path(ctx.results[i].path).resolve())
                    for i in source_indices
                    if ctx.results[i].path
                )
            )
            unique_src_path: Optional[str] = source_paths_in_stage[0] if len(source_paths_in_stage) == 1 else None
            src_txt_by_path: Dict[str, str] = {}
            extra_src_txt: Dict[Tuple[str, str], str] = {}

            for idx_i in source_indices + non_source_indices:
                ctx.check_cancel()
                it = ctx.eval_items[idx_i]
                a = ctx.audios[idx_i]
                r = ctx.results[idx_i]
                manual_ref = (it.get("ref_text") or "").strip() or None
                eff_ref: Optional[str] = manual_ref
                if not manual_ref and not r.is_source:
                    sp_raw = it.get("source_path")
                    hw_norm = (it.get("hotwords") or "").strip()
                    if sp_raw:
                        sp_res = str(Path(str(sp_raw)).resolve())
                        eff_ref = (
                            src_txt_by_path.get(sp_res)
                            or extra_src_txt.get((sp_res, hw_norm))
                            or ((it.get("_auto_src_ref") or "").strip() or None)
                        )
                        if not eff_ref and (sp_res, hw_norm) not in extra_src_txt and sp_res in ctx.audio_by_resolved:
                            src_out = m.evaluate(
                                ctx.audio_by_resolved[sp_res].waveform_16k,
                                ref_text=None,
                                language=ctx.language,
                                hotwords=it.get("hotwords"),
                            )
                            extra_src_txt[(sp_res, hw_norm)] = str(src_out.get("whisper_text") or "").strip()
                            eff_ref = extra_src_txt[(sp_res, hw_norm)] or None
                    else:
                        eff_ref = (
                            ((it.get("_auto_src_ref") or "").strip() or None)
                            or (src_txt_by_path.get(unique_src_path) if unique_src_path else None)
                        )
                out = m.evaluate(
                    a.waveform_16k,
                    ref_text=eff_ref,
                    language=ctx.language,
                    hotwords=it.get("hotwords"),
                )
                w_text = str(out.get("whisper_text") or "")
                r.raw_metrics["whisper_text"] = w_text
                if not r.asr_text:
                    r.asr_text = w_text
                if not r.asr_diff and out.get("whisper_diff"):
                    r.asr_diff = list(out["whisper_diff"])
                r.raw_metrics["whisper_err"] = out.get("whisper_err")
                r.raw_metrics["whisper_metric_kind"] = out.get("whisper_metric_kind")
                r.raw_metrics["whisper_model_tier"] = tier
                if r.is_source and r.path and w_text.strip():
                    src_txt_by_path[str(Path(r.path).resolve())] = w_text.strip()
                if not manual_ref and eff_ref:
                    r.raw_metrics["whisper_ref_mode"] = "source_asr"
                    it["_resolved_auto_src_ref"] = eff_ref
        finally:
            if not retained:
                del m

    def normalize_scores(self, result: SampleEvalResult, cfg: dict) -> Dict[str, Optional[float]]:
        err = result.raw_metrics.get("whisper_err")
        if err is None:
            return {"whisper": None}
        kind = str(result.raw_metrics.get("whisper_metric_kind") or "WER").upper()
        sw = cfg.get("sub_weights", {})
        e = max(0.0, float(err))
        if kind == "CER":
            scale = float(sw.get("cer_penalty_scale", 4.0))
            if e <= 0.15:
                val = 5.0 * (1.0 - e * scale)
            else:
                s_edge = max(1.0, 5.0 * (1.0 - 0.15 * scale))
                val = 1.0 + (s_edge - 1.0) * float(np.exp(-4.5 * (e - 0.15)))
        else:
            scale = float(sw.get("wer_penalty_scale", 2.0))
            val = 1.0 + 4.0 * float(np.exp(-max(0.1, scale) * e))
        return {"whisper": round(float(np.clip(val, 1.0, 5.0)), 4)}

    def check_diagnostics(self, result: SampleEvalResult) -> List[str]:
        err = result.raw_metrics.get("whisper_err")
        if err is not None and float(err) > 0.03:
            kind = result.raw_metrics.get("whisper_metric_kind") or "WER"
            return [f"多语种清晰度/漏词 ({kind}={float(err)*100:.1f}%): {'；'.join(result.asr_diff[:5])}"]
        return []
