"""Deterministic Chinese/English ASR intelligibility (CER) and phoneme diff via FunASR Paraformer."""

from __future__ import annotations

import difflib
import re
from typing import Dict, List, Optional, Tuple


_PUNCT_RE = re.compile(r"[\s\W_]+", re.UNICODE)


def normalize_text(text: str) -> str:
    """Strip punctuation & whitespace; lowercase English; preserve Chinese chars & alphanumerics."""
    cleaned = _PUNCT_RE.sub("", text or "")
    return cleaned.lower()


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
    sm = difflib.SequenceMatcher(None, ref_toks, hyp_toks)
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
    def __init__(self, device: str = "cpu") -> None:
        from funasr import AutoModel

        from .net_env import resolve_local_modelscope_dir

        self.device = device
        local_dir = resolve_local_modelscope_dir(
            "iic/speech_seaco_paraformer_large_asr_nat-zh-cn-16k-common-vocab8404-pytorch",
            "model.pt",
        )
        self.model = AutoModel(
            model=local_dir or "paraformer-zh",
            device=device,
            disable_update=True,
            disable_pbar=True,
            disable_log=True,
        )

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
