"""Plugin 08: FunASR SeACo-Paraformer-zh (Chinese high-precision ASR + CER swallow diff)."""

from __future__ import annotations

from pathlib import Path
from typing import Dict, List, Optional, Tuple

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
        default_enabled=False,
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
        presets=(),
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

            hw_set = {(it.get("hotwords") or "").strip() for it in ctx.eval_items}
            if len(ctx.audios) > 1 and len(hw_set) == 1 and hasattr(m, "transcribe_batch"):
                shared_hw = next(iter(hw_set)) or None
                shared_hw_norm = shared_hw or ""
                # Include any paired source_path audio not already present as an is_source item in this batch
                extra_src_paths: List[str] = []
                for idx_i in non_source_indices:
                    it_i = ctx.eval_items[idx_i]
                    if (it_i.get("ref_text") or "").strip() or (it_i.get("_auto_src_ref") or "").strip():
                        continue
                    sp_raw = it_i.get("source_path")
                    if not sp_raw:
                        continue
                    sp_res = str(Path(str(sp_raw)).resolve())
                    if sp_res not in source_paths_in_stage and sp_res in ctx.audio_by_resolved and sp_res not in extra_src_paths:
                        extra_src_paths.append(sp_res)

                batch_paths = [a.wav16k_path for a in ctx.audios] + [
                    ctx.audio_by_resolved[sp].wav16k_path for sp in extra_src_paths
                ]
                all_hyps = m.transcribe_batch(batch_paths, hotwords=shared_hw)
                hyps = all_hyps[: len(ctx.audios)]
                for sp_res, sp_hyp in zip(extra_src_paths, all_hyps[len(ctx.audios) :]):
                    extra_src_txt[(sp_res, shared_hw_norm)] = str(sp_hyp or "").strip()

                for idx_i in source_indices:
                    r_s = ctx.results[idx_i]
                    hyp_s = str(hyps[idx_i] or "")
                    if r_s.path and hyp_s.strip():
                        src_txt_by_path[str(Path(r_s.path).resolve())] = hyp_s.strip()

                for idx_i in source_indices + non_source_indices:
                    it = ctx.eval_items[idx_i]
                    r = ctx.results[idx_i]
                    hyp = str(hyps[idx_i] or "")
                    manual_ref = (it.get("ref_text") or "").strip() or None
                    eff_ref: Optional[str] = manual_ref
                    if not manual_ref and not r.is_source:
                        sp_raw = it.get("source_path")
                        if sp_raw:
                            sp_res = str(Path(str(sp_raw)).resolve())
                            eff_ref = (
                                src_txt_by_path.get(sp_res)
                                or extra_src_txt.get((sp_res, shared_hw_norm))
                                or ((it.get("_auto_src_ref") or "").strip() or None)
                            )
                        else:
                            eff_ref = (
                                ((it.get("_auto_src_ref") or "").strip() or None)
                                or (src_txt_by_path.get(unique_src_path) if unique_src_path else None)
                            )
                    r.asr_text = hyp
                    r.raw_metrics["asr_text"] = hyp
                    if eff_ref:
                        cer, diffs = compute_cer_and_diff(eff_ref, hyp)
                        r.raw_metrics["asr_cer"] = cer
                        r.asr_diff = list(diffs)
                    else:
                        r.raw_metrics["asr_cer"] = None
                        r.asr_diff = []
                    if not manual_ref and eff_ref:
                        r.raw_metrics["asr_ref_mode"] = "source_asr"
                        it["_resolved_auto_src_ref"] = eff_ref
            else:
                for idx_i in source_indices + non_source_indices:
                    ctx.check_cancel()
                    it = ctx.eval_items[idx_i]
                    a = ctx.audios[idx_i]
                    r = ctx.results[idx_i]
                    manual_ref = (it.get("ref_text") or "").strip() or None
                    eff_ref = manual_ref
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
                                    ctx.audio_by_resolved[sp_res].wav16k_path,
                                    ref_text=None,
                                    hotwords=it.get("hotwords"),
                                )
                                extra_src_txt[(sp_res, hw_norm)] = str(src_out.get("asr_text") or "").strip()
                                eff_ref = extra_src_txt[(sp_res, hw_norm)] or None
                        else:
                            eff_ref = (
                                ((it.get("_auto_src_ref") or "").strip() or None)
                                or (src_txt_by_path.get(unique_src_path) if unique_src_path else None)
                            )
                    asr_out = m.evaluate(
                        a.wav16k_path,
                        ref_text=eff_ref,
                        hotwords=it.get("hotwords"),
                    )
                    r.asr_text = str(asr_out.get("asr_text") or "")
                    r.raw_metrics["asr_text"] = r.asr_text
                    r.asr_diff = list(asr_out.get("asr_diff") or [])
                    r.raw_metrics["asr_cer"] = asr_out.get("asr_cer")
                    if r.is_source and r.path and r.asr_text.strip():
                        src_txt_by_path[str(Path(r.path).resolve())] = r.asr_text.strip()
                    if not manual_ref and eff_ref:
                        r.raw_metrics["asr_ref_mode"] = "source_asr"
                        it["_resolved_auto_src_ref"] = eff_ref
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
