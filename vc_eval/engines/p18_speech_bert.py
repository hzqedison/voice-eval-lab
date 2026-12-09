"""Plugin 18: SpeechBERTScore (VERSA / DiscreteSpeechMetrics SSL articulation similarity)."""

from __future__ import annotations

from pathlib import Path
from typing import Dict, List, Optional

import numpy as np

from ..scoring import SampleEvalResult
from .base import BaseEnginePlugin, EngineSpec, EvalStageContext, ScoreColumn


class SpeechBERTPlugin(BaseEnginePlugin):
    spec = EngineSpec(
        key="speech_bert",
        name="SpeechBERT",
        desc="VERSA 隐层语义与咬字结构保真（复用 WavLM）",
        org="CMU VERSA / DiscreteSpeech",
        upstream_repo="microsoft/wavlm-base-plus-sv",
        order=78,
        default_enabled=False,
        languages=("all",),
        language_badge="旗舰·无需文案清晰度",
        source_type="huggingface",
        source_label="复用 WavLM-SV 隐藏层（免额外下载）",
        repo_id="microsoft/wavlm-base-plus-sv",
        cache_spec={
            "hf_dir_name": "models--microsoft--wavlm-base-plus-sv",
            "glob": "*.bin",
            "alt_glob": "*.safetensors",
            "key_file": "pytorch_model.bin",
        },
        score_columns=(
            ScoreColumn(
                key="speech_bert",
                header="SpeechBERT",
                group="intelligibility",
                sub_weight_key="g3_speech_bert",
                default_sub_weight=0.35,
                tooltip="源自 CMU VERSA / DiscreteSpeechMetrics 的 SpeechBERTScore：基于 WavLM 第 8 层隐层表征计算变声与原声的逐帧语义咬字 F1（无需参考文案，远超传统 MCD）。",
            ),
        ),
        presets=("flagship",),
        supports_cuda=True,
        supports_mps=True,
    )

    def run_stage(self, ctx: EvalStageContext) -> None:
        # Only run feature extraction when at least one non-source sample has a paired source_path
        src_paths = {
            str(Path(str(it["source_path"])).resolve())
            for it, r in zip(ctx.eval_items, ctx.results)
            if not r.is_source and it.get("source_path")
        }
        if not src_paths:
            return

        from ..accelerator import get_precision_mode_from_ctx
        from ..metrics_speech_bert import SpeechBERTScoreMetric
        from ..runtime_cache import get_cache_mode_from_ctx, get_or_load_model

        dev = ctx.effective_device(self.spec)
        pm = get_precision_mode_from_ctx(ctx)
        m, retained = get_or_load_model(
            f"speech_bert|{dev}|{pm}",
            lambda: SpeechBERTScoreMetric(device=dev, precision_mode=pm),
            est_mb=460,
            on_gpu=dev.startswith("cuda") or dev == "mps",
            mode=get_cache_mode_from_ctx(ctx),
            gpu_device=dev,
        )
        try:
            src_feats_cache: Dict[str, Optional[np.ndarray]] = {}
            for sp in src_paths:
                ctx.check_cancel()
                a_src = ctx.audio_by_resolved.get(sp)
                if a_src is not None:
                    src_feats_cache[sp] = m.extract_frame_features(a_src.waveform_16k)

            for it, a, r in zip(ctx.eval_items, ctx.audios, ctx.results):
                ctx.check_cancel()
                if r.is_source or not it.get("source_path"):
                    continue
                sp = str(Path(str(it["source_path"])).resolve())
                sf_arr = src_feats_cache.get(sp)
                if sf_arr is None:
                    continue
                vf_arr = m.extract_frame_features(a.waveform_16k)
                r.raw_metrics.update(m.evaluate_pair(vf_arr, sf_arr))
        finally:
            if not retained:
                del m

    def normalize_scores(self, result: SampleEvalResult, cfg: dict) -> Dict[str, Optional[float]]:
        f1 = result.raw_metrics.get("speech_bert_f1")
        if f1 is None:
            return {"speech_bert": None}
        score = float(np.clip(1.0 + (float(f1) - 0.58) / (0.94 - 0.58) * 4.0, 1.0, 5.0))
        return {"speech_bert": round(score, 4)}

    def check_diagnostics(self, result: SampleEvalResult) -> List[str]:
        if result.is_source:
            return []
        f1 = result.raw_metrics.get("speech_bert_f1")
        if f1 is not None and float(f1) < 0.72:
            return [f"SpeechBERTScore 隐层语义咬字保真偏低 (F1={float(f1):.3f})，存在音素扭曲或含糊段落"]
        return []
