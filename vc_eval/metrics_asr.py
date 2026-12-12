"""Deterministic Chinese/English ASR intelligibility (CER) and phoneme diff via FunASR Paraformer."""

from __future__ import annotations

import difflib
import unicodedata
from typing import Dict, List, Optional, Tuple


def normalize_text(text: str) -> str:
    """NFKC-normalize fullwidth chars; strip punctuation & whitespace; preserve letters, digits & combining marks."""
    norm = unicodedata.normalize("NFKC", text or "").lower()
    return "".join(ch for ch in norm if unicodedata.category(ch)[0] in ("L", "N", "M"))


def _tokenize_mixed(text: str) -> List[str]:
    """Tokenize Chinese into single characters and contiguous ASCII alphanumerics into words."""
    norm = normalize_text(text)
    tokens: List[str] = []
    buf: List[str] = []
    for ch in norm:
        if ch.isascii() and ch.isalnum():
            buf.append(ch)
        else:
            if buf:
                tokens.append("".join(buf))
                buf.clear()
            tokens.append(ch)
    if buf:
        tokens.append("".join(buf))
    return tokens


def compute_cer_and_diff(ref_text: str, hyp_text: str) -> Tuple[float, List[str]]:
    """Compute exact token/character error rate and readable substitution/deletion/insertion diffs."""
    ref_toks = _tokenize_mixed(ref_text)
    hyp_toks = _tokenize_mixed(hyp_text)
    if not ref_toks:
        return 0.0, []

    # Exact Levenshtein distance
    m, n = len(ref_toks), len(hyp_toks)
    dp = list(range(n + 1))
    for i in range(1, m + 1):
        prev = dp[0]
        dp[0] = i
        for j in range(1, n + 1):
            cur = dp[j]
            cost = 0 if ref_toks[i - 1] == hyp_toks[j - 1] else 1
            dp[j] = min(dp[j] + 1, dp[j - 1] + 1, prev + cost)
            prev = cur
    cer = round(dp[n] / float(m), 4)

    diffs: List[str] = []
    sm = difflib.SequenceMatcher(None, ref_toks, hyp_toks, autojunk=False)
    for tag, i1, i2, j1, j2 in sm.get_opcodes():
        if tag == "equal":
            continue
        r_seg = "".join(ref_toks[i1:i2])
        h_seg = "".join(hyp_toks[j1:j2])
        if tag == "delete":
            diffs.append(f"吞字[{r_seg}]")
        elif tag == "insert":
            diffs.append(f"多字[+{h_seg}]")
        elif tag == "replace":
            diffs.append(f"错音[{r_seg}→{h_seg}]")
    return cer, diffs


class FunASRMetric:
    def __init__(self, device: str = "cpu", precision_mode: str = "fast_fp16") -> None:
        from funasr import AutoModel

        from .net_env import resolve_local_modelscope_dir

        self.device = device if str(device).startswith("cuda") else "cpu"
        self.precision_mode = precision_mode
        local_dir = resolve_local_modelscope_dir(
            "iic/speech_seaco_paraformer_large_asr_nat-zh-cn-16k-common-vocab8404-pytorch",
            "model.pt",
        )
        self.model = AutoModel(
            model=local_dir or "paraformer-zh",
            device=self.device,
            disable_update=True,
            disable_pbar=True,
            disable_log=True,
        )

    def move_to_device(self, target_device: str) -> bool:
        try:
            inner = getattr(self.model, "model", None)
            if inner is not None and hasattr(inner, "to"):
                inner.to(target_device)
            if hasattr(self.model, "kwargs") and isinstance(self.model.kwargs, dict):
                self.model.kwargs["device"] = target_device
            self.device = target_device
            return True
        except Exception:
            return False

    def transcribe_batch(self, wav16k_paths: List[str], hotwords: Optional[str] = None) -> List[str]:
        """Batch-transcribe multiple clips in a single GPU/CPU pass (eliminates per-clip overhead)."""
        if not wav16k_paths:
            return []
        if len(wav16k_paths) == 1:
            return [str(self.evaluate(wav16k_paths[0], hotwords=hotwords).get("asr_text") or "")]
        kwargs: Dict[str, object] = {"input": list(wav16k_paths), "batch_size_s": 300}
        if hotwords:
            kwargs["hotword"] = hotwords
        try:
            res = self.model.generate(**kwargs)
            if isinstance(res, list) and len(res) == len(wav16k_paths):
                return [str(item.get("text", "")).strip() if isinstance(item, dict) else "" for item in res]
        except Exception:
            pass
        return [str(self.evaluate(p, hotwords=hotwords).get("asr_text") or "") for p in wav16k_paths]

    def evaluate(
        self, wav16k_path: str, ref_text: Optional[str] = None, hotwords: Optional[str] = None
    ) -> Dict[str, object]:
        kwargs = {"input": wav16k_path, "batch_size_s": 300}
        if hotwords:
            kwargs["hotword"] = hotwords
        res = self.model.generate(**kwargs)
        hyp = ""
        if isinstance(res, list) and res:
            hyp = str(res[0].get("text", "")).strip()
        elif isinstance(res, dict):
            hyp = str(res.get("text", "")).strip()

        out: Dict[str, object] = {"asr_text": hyp, "asr_cer": None, "asr_diff": []}
        if ref_text:
            cer, diffs = compute_cer_and_diff(ref_text, hyp)
            out["asr_cer"] = cer
            out["asr_diff"] = diffs
        return out
