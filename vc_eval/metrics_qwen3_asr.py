"""Engine #20: Qwen3-ASR-0.6B Next-Gen Multilingual + 22-Dialect ASR via native Transformers.

Zero extra pip dependencies (reuses installed `transformers >= 5.27` + `huggingface_hub`), caches
strictly inside `<project_root>/models_cache/huggingface/hub/`, runs deterministically (greedy
decoding `do_sample=False`) on CUDA / Apple Silicon MPS / CPU, supports host-RAM hot standby,
and covers 30+ global languages + 22 Chinese dialects + English accents with hotword prompting.
"""

from __future__ import annotations

from typing import Any, Dict, List, Optional

import numpy as np
import torch

from .accelerator import PRECISION_FAST, amp_autocast, resolve_torch_device
from .metrics_whisper import compute_wer_or_cer_diff
from .net_env import MODELS_CACHE_DIR, configure_local_model_cache

QWEN3_ASR_REPO_ID = "Qwen/Qwen3-ASR-0.6B-hf"

QWEN3_LANG_MAP: Dict[str, Optional[str]] = {
    "zh": "Chinese",
    "zh-tw": "Chinese",
    "en": "English",
    "ja": "Japanese",
    "ko": "Korean",
    "yue": "Cantonese",
    "ru": "Russian",
    "pt": "Portuguese",
    "pt-br": "Portuguese",
    "es": "Spanish",
    "fr": "French",
    "de": "German",
    "id": "Indonesian",
    "vi": "Vietnamese",
    "th": "Thai",
    "tr": "Turkish",
    "ar": "Arabic",
    "global": None,
}


def _clean_qwen3_transcript(raw_text: str, processor: Any = None) -> str:
    txt = str(raw_text or "").strip()
    if not txt:
        return ""
    if processor is not None and hasattr(processor, "parse_output"):
        try:
            parsed = processor.parse_output(txt)
            if isinstance(parsed, dict) and parsed.get("transcription"):
                return str(parsed["transcription"]).strip()
            if isinstance(parsed, str) and parsed.strip():
                txt = parsed.strip()
        except Exception:
            pass
    if "<asr_text>" in txt:
        txt = txt.split("<asr_text>", 1)[-1].strip()
    return txt


class Qwen3ASRMetric:
    """Multilingual + 22 Chinese dialect ASR intelligibility metric via Qwen/Qwen3-ASR-0.6B."""

    def __init__(
        self,
        device: str = "cuda:0",
        repo_id: str = QWEN3_ASR_REPO_ID,
        precision_mode: str = PRECISION_FAST,
    ) -> None:
        configure_local_model_cache()
        try:
            from transformers import Qwen3ASRForConditionalGeneration, Qwen3ASRProcessor
        except ImportError as exc:
            raise RuntimeError(
                "Qwen3-ASR-0.6B requires transformers>=5.27.0 and torch>=2.6 (unsupported on Intel Mac x86_64). "
                "Please use FunASR (zh) or Whisper (multilingual) fallback."
            ) from exc

        from .accelerator import detect_accelerators

        self.device = resolve_torch_device(device, allow_mps=True)
        self.repo_id = repo_id
        self.precision_mode = precision_mode

        load_dtype = torch.float32
        accel = detect_accelerators()
        if self.precision_mode == PRECISION_FAST and self.device.startswith("cuda"):
            if accel.get("cuda_bf16_ok"):
                load_dtype = torch.bfloat16
            elif accel.get("cuda_fp16_ok"):
                load_dtype = torch.float16
        elif self.precision_mode == PRECISION_FAST and self.device == "mps":
            load_dtype = torch.float16
        self._load_dtype = load_dtype

        hub_cache = str(MODELS_CACHE_DIR / "huggingface" / "hub")
        try:
            self.processor = Qwen3ASRProcessor.from_pretrained(
                repo_id,
                cache_dir=hub_cache,
                local_files_only=True,
            )
            self.model = Qwen3ASRForConditionalGeneration.from_pretrained(
                repo_id,
                cache_dir=hub_cache,
                local_files_only=True,
                dtype=load_dtype,
            )
        except Exception:
            self.processor = Qwen3ASRProcessor.from_pretrained(repo_id, cache_dir=hub_cache)
            self.model = Qwen3ASRForConditionalGeneration.from_pretrained(
                repo_id,
                cache_dir=hub_cache,
                dtype=load_dtype,
            )

        self.model = self.model.to(self.device).eval()

    def move_to_device(self, target_device: str) -> bool:
        try:
            self.model = self.model.to(target_device)
            self.device = target_device
            return True
        except Exception:
            return False

    def transcribe(
        self,
        waveform_16k: np.ndarray,
        sr: int = 16000,
        language: str = "zh",
        hotwords: Optional[str] = None,
    ) -> str:
        wav = np.asarray(waveform_16k, dtype=np.float32).reshape(-1)
        if wav.size < int(0.15 * sr):
            return ""
        chunk_len = int(28.0 * sr)
        lang_hint = QWEN3_LANG_MAP.get((language or "global").lower())
        prompt_txt = hotwords.strip() if (hotwords and hotwords.strip()) else None

        texts: List[str] = []
        for s in range(0, wav.size, chunk_len):
            chunk = wav[s : s + chunk_len]
            if chunk.size < int(0.2 * sr):
                continue
            inputs = self.processor.apply_transcription_request(
                audio=chunk,
                language=lang_hint,
                prompt=prompt_txt,
                tokenize=True,
                return_tensors="pt",
            )
            inputs = {
                k: (
                    v.to(device=self.device, dtype=self._load_dtype)
                    if (hasattr(v, "to") and torch.is_floating_point(v))
                    else (v.to(self.device) if hasattr(v, "to") else v)
                )
                for k, v in inputs.items()
            }
            in_len = int(inputs["input_ids"].shape[1]) if "input_ids" in inputs else 0
            if self.precision_mode == PRECISION_FAST and self.device.startswith("cuda"):
                ctx_amp = torch.amp.autocast("cuda", dtype=self._load_dtype)
            else:
                ctx_amp = amp_autocast(self.device, self.precision_mode)
            with torch.no_grad(), ctx_amp:
                gen_ids = self.model.generate(
                    **inputs,
                    do_sample=False,
                    max_new_tokens=256,
                )
            new_ids = gen_ids[:, in_len:] if in_len > 0 and gen_ids.shape[1] >= in_len else gen_ids
            raw_txt = self.processor.batch_decode(new_ids, skip_special_tokens=True)[0]
            clean = _clean_qwen3_transcript(raw_txt, self.processor)
            if clean:
                texts.append(clean)
        return " ".join(texts).strip()

    def evaluate(
        self,
        waveform_16k: np.ndarray,
        ref_text: Optional[str] = None,
        language: str = "zh",
        hotwords: Optional[str] = None,
    ) -> Dict[str, Any]:
        hyp = self.transcribe(waveform_16k, language=language, hotwords=hotwords)
        err_rate: Optional[float] = None
        diffs: List[str] = []
        kind = "CER" if (language or "zh").lower() in {"zh", "zh-tw", "yue", "ja", "ko", "th"} else "WER"
        if ref_text and ref_text.strip():
            err_rate, diffs, kind = compute_wer_or_cer_diff(ref_text, hyp, language=language)
        return {
            "qwen3_asr_text": hyp,
            "qwen3_asr_err": err_rate,
            "qwen3_asr_diff": diffs,
            "qwen3_asr_metric_kind": kind,
        }
