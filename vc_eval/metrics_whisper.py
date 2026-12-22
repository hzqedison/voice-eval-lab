"""Engine #11: OpenAI Whisper (multilingual 99-language ASR + WER/CER diff) via Transformers.

Zero extra pip dependencies (reuses installed `transformers` + `huggingface_hub`), caches strictly
inside `<project_root>/models_cache/huggingface/hub/`, runs deterministically (greedy decoding,
`do_sample=False, num_beams=1`) on CUDA / Apple Silicon MPS / CPU, and handles both:
  - Word-level WER + word diff for English & space-separated overseas languages (`en`, `es`, `fr`, `de`, `global`)
  - Character-level CER + char diff for CJK languages (`zh`, `ja`, `ko`)
"""

from __future__ import annotations

import re
import unicodedata
from difflib import SequenceMatcher
from typing import Any, Dict, List, Optional, Tuple

import numpy as np
import torch

from .i18n import get_ui_language
from .net_env import configure_local_model_cache

WHISPER_REPO_ID = "openai/whisper-small"
WHISPER_MODEL_TIERS: Dict[str, str] = {
    "small": "openai/whisper-small",
    "large-v3-turbo": "openai/whisper-large-v3-turbo",
}


def resolve_whisper_repo(tier: Optional[str] = None) -> Tuple[str, str]:
    """Resolve user-friendly Whisper tier name into `(canonical_tier, hf_repo_id)`."""
    t = str(tier or "small").strip().lower()
    if t in ("large-v3-turbo", "turbo", "large_v3_turbo", "large"):
        return "large-v3-turbo", WHISPER_MODEL_TIERS["large-v3-turbo"]
    return "small", WHISPER_MODEL_TIERS["small"]


# Map our Language Profile codes to Whisper language hints (None = auto-detect)
WHISPER_LANG_MAP = {
    "en": "english",
    "ru": "russian",
    "pt": "portuguese",
    "pt-br": "portuguese",
    "es": "spanish",
    "fr": "french",
    "de": "german",
    "ja": "japanese",
    "ko": "korean",
    "yue": "chinese",
    "id": "indonesian",
    "vi": "vietnamese",
    "th": "thai",
    "tr": "turkish",
    "ar": "arabic",
    "zh": "chinese",
    "zh-tw": "chinese",
    "global": None,
}

CJK_LANGS = {"zh", "zh-tw", "yue", "ja", "ko", "th"}


def _norm_words(text: str, language: str = "en") -> List[str]:
    lang = (language or "").lower()
    raw_txt = text or ""
    if lang == "tr":
        # Turkish dotted/dotless I normalization before lowercasing
        raw_txt = raw_txt.replace("\u0130", "i").replace("I", "\u0131")
    norm = unicodedata.normalize("NFKC", raw_txt).lower()
    if lang == "ru":
        # Russian orthography treats ё and е identically in casual speech/ASR transcripts
        norm = norm.replace("ё", "е")
    elif lang == "ar":
        # Arabic orthographic normalization: alef variants, teh marbuta, alef maksura, and diacritics/tashkeel
        norm = re.sub(r"[\u064b-\u065f\u0670\u0640]", "", norm)
        norm = norm.replace("أ", "ا").replace("إ", "ا").replace("آ", "ا").replace("ة", "ه").replace("ى", "ي")
    # Normalize typographic apostrophes and hyphens across EN/FR/DE/ES/PT
    norm = norm.replace("’", "'").replace("‘", "'").replace("-", " ")
    clean = "".join(
        ch if (ch == "'" or ch.isspace() or unicodedata.category(ch)[0] in ("L", "N", "M")) else " "
        for ch in norm
    )
    return [w for w in clean.split() if w]


def _norm_chars(text: str) -> str:
    # NFKC normalizes fullwidth ASCII/digits (e.g. １２３ -> 123, ＡＢＣ -> abc) cleanly;
    # filtering by Unicode category (Letters, Numbers, Combining Marks) strips punctuation
    # (「」『』, …, quotes, hyphens), whitespace, underscores, and symbols while preserving
    # Thai/Lao/Indic combining vowels and tone marks (category Mn/Mc).
    norm = unicodedata.normalize("NFKC", text or "").lower()
    return "".join(ch for ch in norm if unicodedata.category(ch)[0] in ("L", "N", "M"))


def _levenshtein_distance(ref: Any, hyp: Any) -> int:
    """Exact minimum edit distance (insertions + deletions + substitutions) on char or word sequences."""
    m, n = len(ref), len(hyp)
    if m == 0:
        return n
    if n == 0:
        return m
    dp = list(range(n + 1))
    for i in range(1, m + 1):
        prev = dp[0]
        dp[0] = i
        ri = ref[i - 1]
        for j in range(1, n + 1):
            cur = dp[j]
            cost = 0 if ri == hyp[j - 1] else 1
            v = dp[j] + 1
            ins = dp[j - 1] + 1
            sub = prev + cost
            if ins < v:
                v = ins
            if sub < v:
                v = sub
            dp[j] = v
            prev = cur
    return dp[n]


def compute_wer_or_cer_diff(ref_text: str, hyp_text: str, language: str = "en") -> Tuple[float, List[str], str]:
    """Compute exact Levenshtein WER (space-separated languages) or CER (CJK) + readable diff chips.

    Returns: (error_rate, diff_list, metric_kind 'WER'|'CER')
    """
    lang = (language or "en").lower()
    is_zh_ui = get_ui_language() == "zh"
    # If global mode and ref_text contains mostly CJK chars, automatically use CER
    is_cjk = lang in CJK_LANGS or (
        lang == "global" and sum(
            1 for ch in ref_text
            if ("\u4e00" <= ch <= "\u9fff") or ("\u3040" <= ch <= "\u30ff") or ("\uac00" <= ch <= "\ud7af") or ("\u0e00" <= ch <= "\u0e7f")
        ) > len(ref_text) * 0.25
    )

    if is_cjk:
        r = _norm_chars(ref_text)
        h = _norm_chars(hyp_text)
        if not r:
            return 0.0, [], "CER"
        errs = _levenshtein_distance(r, h)
        sm = SequenceMatcher(None, r, h, autojunk=False)
        diffs: List[str] = []
        for tag, i1, i2, j1, j2 in sm.get_opcodes():
            if tag == "equal":
                continue
            rs, hs = r[i1:i2], h[j1:j2]
            if tag == "delete":
                diffs.append(f"吞字[{rs}]" if is_zh_ui else f"Omit[{rs}]")
            elif tag == "insert":
                diffs.append(f"多字[{hs}]" if is_zh_ui else f"Extra[{hs}]")
            elif tag == "replace":
                diffs.append(f"错音[{rs}→{hs}]" if is_zh_ui else f"Sub[{rs} -> {hs}]")
        return round(min(1.0, errs / max(1, len(r))), 4), diffs[:12], "CER"

    rw = _norm_words(ref_text, language=lang)
    hw = _norm_words(hyp_text, language=lang)
    if not rw:
        return 0.0, [], "WER"
    errs = _levenshtein_distance(rw, hw)
    sm = SequenceMatcher(None, rw, hw, autojunk=False)
    diffs = []
    for tag, i1, i2, j1, j2 in sm.get_opcodes():
        if tag == "equal":
            continue
        rs = " ".join(rw[i1:i2])
        hs = " ".join(hw[j1:j2])
        if tag == "delete":
            diffs.append(f"漏词[{rs}]" if is_zh_ui else f"Omit[{rs}]")
        elif tag == "insert":
            diffs.append(f"多词[{hs}]" if is_zh_ui else f"Extra[{hs}]")
        elif tag == "replace":
            diffs.append(f"错词[{rs}→{hs}]" if is_zh_ui else f"Sub[{rs} -> {hs}]")
    return round(min(1.0, errs / max(1, len(rw))), 4), diffs[:12], "WER"


class WhisperMultilingualASRMetric:
    def __init__(self, device: str = "cuda:0", repo_id: str = WHISPER_REPO_ID) -> None:
        configure_local_model_cache()
        from transformers import AutoModelForSpeechSeq2Seq, AutoProcessor

        self.device = device if (str(device).startswith("cuda") and torch.cuda.is_available()) else "cpu"
        self.processor = AutoProcessor.from_pretrained(repo_id)
        self.model = AutoModelForSpeechSeq2Seq.from_pretrained(repo_id).to(self.device).eval()

    def transcribe(
        self,
        waveform_16k: np.ndarray,
        sr: int = 16000,
        language: str = "en",
        hotwords: Optional[str] = None,
    ) -> str:
        wav = np.asarray(waveform_16k, dtype=np.float32)
        chunk_len = int(28.0 * sr)  # Keep safely under Whisper's 30s receptive window
        lang_hint = WHISPER_LANG_MAP.get((language or "global").lower())

        prompt_ids = None
        if hotwords and hotwords.strip() and hasattr(self.processor, "get_prompt_ids"):
            try:
                prompt_ids = self.processor.get_prompt_ids(hotwords.strip(), return_tensors="pt").to(self.device)
            except Exception:
                prompt_ids = None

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
            if prompt_ids is not None:
                gen_kwargs["prompt_ids"] = prompt_ids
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
        hotwords: Optional[str] = None,
    ) -> Dict[str, Any]:
        hyp = self.transcribe(waveform_16k, language=language, hotwords=hotwords)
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
