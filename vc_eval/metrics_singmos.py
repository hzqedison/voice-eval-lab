"""SingMOS-Pro singing voice MOS predictor via pure PyTorch + torchaudio (zero s3prl/fairseq dependency).

Implements exact architecture compatibility with `South-Twilight/SingMOS` (`singmos_pro` checkpoint):
  - Backbone: `wav2vec2_large_ll60k` (24-layer 1024-dim SSL encoder via `torchaudio.models.wav2vec2_model`)
  - Domain ID embedding: `nn.Embedding(6, 128)` (default inference domain_id=1)
  - Projection decoder: `Linear(1152, 64) -> ReLU -> Dropout(0.3) -> Linear(64, 1)` + `Tanh() * 2.0 + 3.0`
"""

from __future__ import annotations

from pathlib import Path
from typing import Dict, List, Optional, Set, Tuple

import numpy as np
import torch
import torch.nn as nn
import torch.nn.functional as F

from .audio_io import chunk_active_ratio
from .net_env import get_singmos_weight_path


def _extract_state_dict(raw_ckpt: object) -> Dict[str, torch.Tensor]:
    if isinstance(raw_ckpt, dict):
        for candidate_key in ("state_dict", "model", "model_state_dict"):
            sub = raw_ckpt.get(candidate_key)
            if isinstance(sub, dict):
                return sub
        return raw_ckpt
    raise TypeError(f"Unexpected SingMOS checkpoint type: {type(raw_ckpt).__name__}")


def convert_s3prl_singmos_state_dict(
    raw_sd: Dict[str, torch.Tensor],
    target_backbone_keys: Optional[Set[str]] = None,
) -> Tuple[Dict[str, torch.Tensor], Dict[str, torch.Tensor], Dict[str, torch.Tensor]]:
    """Map S3PRL/fairseq `SingMOS-Pro` keys cleanly into `(backbone_sd, domain_sd, decoder_sd)`."""
    from torchaudio.models.wav2vec2.utils.import_fairseq import _map_key

    tgt_keys = set(target_backbone_keys or ())
    uses_param_norm = any("parametrizations.weight.original0" in k for k in tgt_keys)

    backbone_sd: Dict[str, torch.Tensor] = {}
    domain_sd: Dict[str, torch.Tensor] = {}
    decoder_sd: Dict[str, torch.Tensor] = {}

    for k, v in raw_sd.items():
        if k.startswith("domain_emb."):
            domain_sd[k[len("domain_emb.") :]] = v
            continue
        if k.startswith("decoder."):
            decoder_sd[k[len("decoder.") :]] = v
            continue

        sub_k = k
        for pref in (
            "ssl_model.ssl_model.upstream.model.",
            "ssl_model.upstream.model.",
            "ssl_model.ssl_model.model.",
            "ssl_model.model.",
            "ssl_model.ssl_model.",
        ):
            if sub_k.startswith(pref):
                sub_k = sub_k[len(pref) :]
                break

        try:
            mapped = _map_key(sub_k)
        except ValueError:
            mapped = None
        if mapped is None:
            continue

        if uses_param_norm:
            if mapped == "encoder.transformer.pos_conv_embed.conv.weight_g":
                mapped = "encoder.transformer.pos_conv_embed.conv.parametrizations.weight.original0"
            elif mapped == "encoder.transformer.pos_conv_embed.conv.weight_v":
                mapped = "encoder.transformer.pos_conv_embed.conv.parametrizations.weight.original1"

        backbone_sd[mapped] = v

    return backbone_sd, domain_sd, decoder_sd


class _SingMOSProjection(nn.Module):
    def __init__(self, in_dim: int = 1152, hidden_dim: int = 64) -> None:
        super().__init__()
        self.proj = nn.Tanh()
        self.net = nn.Sequential(
            nn.Linear(in_dim, hidden_dim),
            nn.ReLU(),
            nn.Dropout(0.3),
            nn.Linear(hidden_dim, 1),
        )

    def forward(self, x: torch.Tensor) -> torch.Tensor:
        return self.proj(self.net(x)) * 2.0 + 3.0


class SingMOSProModel(nn.Module):
    """Pure torchaudio/PyTorch reconstruction of official `South-Twilight/SingMOS` (`singmos_pro`)."""

    def __init__(self) -> None:
        super().__init__()
        from torchaudio.models import wav2vec2_model
        from torchaudio.pipelines import WAV2VEC2_LARGE_LV60K

        self.backbone = wav2vec2_model(**WAV2VEC2_LARGE_LV60K._params)
        self.domain_emb = nn.Embedding(6, 128)
        self.decoder = _SingMOSProjection(1024 + 128, 64)

    def forward(self, wav: torch.Tensor, domain_id: Optional[torch.Tensor] = None) -> torch.Tensor:
        if wav.dim() == 3:
            wav = wav.squeeze(1)
        # Fairseq wav2vec2_large_ll60k normalizes raw input audio per utterance
        wav_norm = F.layer_norm(wav, (wav.shape[-1],))
        features, _ = self.backbone.extract_features(wav_norm)
        ssl_feat = features[-1]  # [B, T, 1024]
        bs, t_len = ssl_feat.shape[0], ssl_feat.shape[1]
        if domain_id is None:
            domain_id = torch.ones((bs,), dtype=torch.long, device=ssl_feat.device)
        dom_feat = self.domain_emb(domain_id.long()).unsqueeze(1).expand(-1, t_len, -1)
        x = torch.cat((ssl_feat, dom_feat), dim=-1)
        frame_scores = self.decoder(x).squeeze(-1)
        return torch.mean(frame_scores, dim=1)


class SingMOSMetric:
    """Deterministic sliding-window SingMOS-Pro predictor for singing voice synthesis & conversion."""

    def __init__(self, device: str = "cpu", weight_path: str | Path | None = None) -> None:
        self.device = torch.device(device)
        wpath = Path(weight_path) if weight_path else get_singmos_weight_path("singmos_pro.pth")
        if not wpath.is_file() or wpath.stat().st_size < 10_000_000:
            from .model_updater import sync_engine_update

            sync_engine_update("singmos", allow_mirror_fallback=True)
            wpath = get_singmos_weight_path("singmos_pro.pth")

        raw_ckpt = torch.load(str(wpath), map_location="cpu", weights_only=False)
        raw_sd = _extract_state_dict(raw_ckpt)

        model = SingMOSProModel()
        backbone_sd, domain_sd, decoder_sd = convert_s3prl_singmos_state_dict(
            raw_sd,
            target_backbone_keys=set(model.backbone.state_dict().keys()),
        )
        model.backbone.load_state_dict(backbone_sd, strict=True)
        model.domain_emb.load_state_dict(domain_sd, strict=True)
        model.decoder.load_state_dict(decoder_sd, strict=True)
        model.eval()
        self.model = model.to(self.device)

    def _predict_chunk(self, chunk: np.ndarray) -> float:
        x = torch.from_numpy(chunk.astype(np.float32)).unsqueeze(0).to(self.device)
        with torch.no_grad():
            score = self.model(x)
        return float(np.clip(float(score.squeeze().item()), 1.0, 5.0))

    def evaluate(
        self,
        wav_16k: np.ndarray,
        window_sec: float = 6.0,
        hop_sec: float = 3.0,
    ) -> Dict[str, object]:
        wav = np.asarray(wav_16k, dtype=np.float32).reshape(-1)
        sr = 16000
        if len(wav) < int(0.4 * sr):
            return {"singmos_mos": None, "singmos_p20": None, "singmos_min": None, "_timeline": []}

        win = int(window_sec * sr)
        hop = int(hop_sec * sr)
        slices: List[Dict[str, float]] = []

        if len(wav) <= win:
            slices.append({
                "start": 0.0,
                "end": round(len(wav) / sr, 2),
                "score": round(self._predict_chunk(wav), 4),
            })
        else:
            pos = 0
            while pos < len(wav):
                chunk = wav[pos : pos + win]
                if len(chunk) < int(1.0 * sr) and slices:
                    break
                if chunk_active_ratio(chunk, sr=sr) < 0.15:
                    if pos + win >= len(wav):
                        break
                    pos += hop
                    continue
                slices.append({
                    "start": round(pos / sr, 2),
                    "end": round((pos + len(chunk)) / sr, 2),
                    "score": round(self._predict_chunk(chunk), 4),
                })
                if pos + win >= len(wav):
                    break
                pos += hop

            if not slices:
                slices.append({
                    "start": 0.0,
                    "end": round(len(wav) / sr, 2),
                    "score": round(self._predict_chunk(wav[:win]), 4),
                })

        scores = [s["score"] for s in slices]
        return {
            "singmos_mos": round(float(np.mean(scores)), 4),
            "singmos_p20": round(float(np.percentile(scores, 20)), 4),
            "singmos_min": round(float(np.min(scores)), 4),
            "_timeline": slices,
        }
