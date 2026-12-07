"""Engine #11: OpenAI Whisper (multilingual 99-language ASR + WER/CER diff) via Transformers.

Zero extra pip dependencies (reuses installed `transformers` + `huggingface_hub`), caches strictly
inside `<project_root>/models_cache/huggingface/hub/`, runs deterministically (greedy decoding,
`do_sample=False, num_beams=1`) on CUDA / Apple Silicon MPS / CPU, and handles both:
  - Word-level WER + word diff for English & space-separated overseas languages (`en`, `es`, `fr`, `de`, `global`)
  - Character-level CER + char diff for CJK languages (`zh`, `ja`, `ko`)
"""

from __future__ import annotations

import re
from difflib import SequenceMatcher
from typing import Any, Dict, List, Optional, Tuple

import numpy as np
import torch

from .net_env import configure_local_model_cache

WHISPER_REPO_ID = "openai/whisper-small"

# Map our Language Profile codes to Whisper language hints (None = auto-detect)
WHISPER_LANG_MAP = {
    "en": "english",
    "ja": "japanese",
    "ko": "korean",
    "es": "spanish",
    "fr": "french",
    "de": "german",
    "zh": "chinese",
    "global": None,
}

CJK_LANGS = {"zh", "ja", "ko"}


def _norm_words(text: str) -> List[str]:
    clean = re.sub(r"[^\w\s']", " ", (text or "").lower())
    return [w for w in clean.split() if w]


def _norm_chars(text: str) -> str:
    return re.sub(r"[\s，。！？、；：\"'‘’“”（）()【】\[\]《》<>—\-·.,!?;:/\\]+", "", (text or "").lower())


def compute_wer_or_cer_diff(ref_text: str, hyp_text: str, language: str = "en") -> Tuple[float, List[str], str]:
    """Compute exact WER (for space-separated languages) or CER (for CJK) + readable diff chips.

    Returns: (error_rate, diff_list, metric_kind 'WER'|'CER')
    """
    lang = (language or "en").lower()
    # If global mode and ref_text contains mostly CJK chars, automatically use CER
    is_cjk = lang in CJK_LANGS or (
        lang == "global" and sum(1 for ch in ref_text if "\u4e00" <= ch <= "\u9fff" or "\u3040" <= ch <= "\u30ff") > len(ref_text) * 0.25
    )

    if is_cjk:
        r = _norm_chars(ref_text)
        h = _norm_chars(hyp_text)
        if not r:
            return 0.0, [], "CER"
        sm = SequenceMatcher(None, r, h)
        errs = 0
        diffs: List[str] = []
        for tag, i1, i2, j1, j2 in sm.get_opcodes():
            if tag == "equal":
                continue
            rs, hs = r[i1:i2], h[j1:j2]
            if tag == "delete":
                errs += len(rs)
                diffs.append(f"吞字[{rs}]")
            elif tag == "insert":
                errs += len(hs)
                diffs.append(f"多字[{hs}]")
            elif tag == "replace":
                errs += max(len(rs), len(hs))
                diffs.append(f"错音[{rs}→{hs}]")
        return round(min(1.0, errs / max(1, len(r))), 4), diffs[:12], "CER"

    rw = _norm_words(ref_text)
    hw = _norm_words(hyp_text)
    if not rw:
        return 0.0, [], "WER"
    sm = SequenceMatcher(None, rw, hw)
    errs = 0
    diffs = []
    for tag, i1, i2, j1, j2 in sm.get_opcodes():
        if tag == "equal":
            continue
        rs = " ".join(rw[i1:i2])
        hs = " ".join(hw[j1:j2])
        if tag == "delete":
            errs += i2 - i1
            diffs.append(f"漏词[{rs}]")
        elif tag == "insert":
            errs += j2 - j1
            diffs.append(f"多词[{hs}]")
        elif tag == "replace":
            errs += max(i2 - i1, j2 - j1)
            diffs.append(f"错词[{rs}→{hs}]")
    return round(min(1.0, errs / max(1, len(rw))), 4), diffs[:12], "WER"


class WhisperMultilingualASRMetric:
    def __init__(self, device: str = "cuda:0", repo_id: str = WHISPER_REPO_ID) -> None:
        configure_local_model_cache()
        from transformers import AutoModelForSpeechSeq2Seq, AutoProcessor

        self.device = device if (str(device).startswith("cuda") and torch.cuda.is_available()) else "cpu"
        self.processor = AutoProcessor.from_pretrained(repo_id)
        self.model = AutoModelForSpeechSeq2Seq.from_pretrained(repo_id).to(self.device).eval()

    def transcribe(self, waveform_16k: np.ndarray, sr: int = 16000, language: str = "en") -> str:
        wav = np.asarray(waveform_16k, dtype=np.float32)
        chunk_len = int(28.0 * sr)  # Keep safely under Whisper's 30s receptive window
        lang_hint = WHISPER_LANG_MAP.get((language or "global").lower())

        texts: List[str] = []
        for s in range(0, max(1, len(wav)), chunk_len):
            chunk = wav[s : s + chunk_len]
            if len(chunk) < int(0.2 * sr):
                continue
            inputs = self.processor(chunk, sampling_rate=sr, return_tensors="pt")
            feats = inputs.input_features.to(self.device)
            gen_kwargs: Dict[str, Any] = {
                "task": "transcribe",
                "do_sample": False,
                "num_beams": 1,
            }
            if lang_hint:
                gen_kwargs["language"] = lang_hint
            with torch.no_grad():
                pred_ids = self.model.generate(feats, **gen_kwargs)
            txt = self.processor.batch_decode(pred_ids, skip_special_tokens=True)[0].strip()
            if txt:
                texts.append(txt)
        return " ".join(texts).strip()

    def evaluate(
        self,
        waveform_16k: np.ndarray,
        ref_text: Optional[str] = None,
        language: str = "en",
    ) -> Dict[str, Any]:
        hyp = self.transcribe(waveform_16k, language=language)
        err_rate: Optional[float] = None
        diffs: List[str] = []
        kind = "WER"
        if ref_text and ref_text.strip():
            err_rate, diffs, kind = compute_wer_or_cer_diff(ref_text, hyp, language=language)
        return {
            "whisper_text": hyp,
            "whisper_err": err_rate,
            "whisper_diff": diffs,
            "whisper_metric_kind": kind,
        }
