"""Offline adapters. No model acquisition or AI provider calls."""
import io
import threading
from pathlib import Path

import numpy as np
import soundfile as sf
import yaml

from vc_eval.ai_judge.protocol import prepare
from vc_eval.ai_judge.risk import VERSION, assess
from vc_eval.audio_io import AudioData, compute_dsp_stats, resample_deterministic
from vc_eval.diagnostics_ai import compute_spectral_profile, compute_vocal_clarity_profile
from vc_eval.metrics_dnsmos import DNSMOSMetric
from vc_eval.net_env import get_dnsmos_weight_path
from vc_eval.scoring import SampleEvalResult, compute_scores
from vc_eval.voice_diagnostics import (
    compute_metallic_vocoder_profile,
    compute_noise_hallucination_metrics,
    compute_pitch_and_formant_profile,
    compute_streaming_glitch_profile,
)
from .store import digest

PACKAGE = Path(__file__).resolve().parents[1]


class LocalDNS(DNSMOSMetric):
    """Use the existing metric with a CPU session over the exact hashed bytes."""

    # Concurrent DSP jobs must not multiply the convolution workspace.
    max_batch_size = 1
    _inference = threading.Lock()

    def evaluate(self, waveform_16k):
        with self._inference:
            return super().evaluate(waveform_16k)

    def __init__(self, data):
        import onnxruntime as ort

        opts = ort.SessionOptions()
        opts.enable_cpu_mem_arena = False
        opts.intra_op_num_threads = 1
        opts.inter_op_num_threads = 1
        self.sess = ort.InferenceSession(
            data, sess_options=opts, providers=["CPUExecutionProvider"]
        )
        self.input_name = self.sess.get_inputs()[0].name
        self.active_provider = "CPUExecutionProvider"


def waveform(data):
    samples, hz = sf.read(io.BytesIO(data), dtype="float32", always_2d=True)
    x = samples.mean(axis=1)
    if not np.isfinite(x).all() or not len(x) or np.ptp(x) < 1 / 32768:
        raise ValueError("音频无有效信号")
    x = np.clip(x, -1, 1)
    return x, hz, resample_deterministic(x, hz, 16000)


def timeline_snapshot(result, frames):
    """Full output-native evidence, independent of the compact legacy report."""
    # Keep early returns in voice_diagnostics distinct from an analysed empty list.
    available = {
        "clicks": frames >= 6400,
        "metallic": frames >= 1024 and result.dsp.get("metallic_peak_ratio_p85", 0) > 0,
        "pitch_glitches": frames >= 1664 and result.dsp.get("f0_median_hz", 0) > 0,
    }
    parts = {}
    for kind, valid in available.items():
        events = result.timelines.get(kind, [])
        coverage = "complete" if valid or events else "unavailable"
        parts[kind] = dict(events=events, count=len(events), coverage=coverage)
    clarity = dict(windows=result.timelines.get("clarity", []), cpps_db=result.dsp.get("cpps_db"))
    return dict(schema=1, source="measurements", seconds=frames / 16000, parts=parts, clarity=clarity)


def measurements(data, is_source):
    x, hz, y = waveform(data)
    audio = AudioData("", "track", y, x, hz, len(y) / 16000, "", "")
    result = SampleEvalResult(name="track", path="", is_source=is_source)
    result.dsp = compute_dsp_stats(audio)
    result.dsp.update(compute_spectral_profile(y, x, hz))
    for name, fn in [
        ("clarity", compute_vocal_clarity_profile),
        ("metallic", compute_metallic_vocoder_profile),
        ("pitch_glitches", compute_pitch_and_formant_profile),
        ("clicks", compute_streaming_glitch_profile),
    ]:
        stats, events = fn(y)
        result.dsp.update(stats)
        if events:
            result.timelines[name] = events
    result.dsp.update(compute_noise_hallucination_metrics(y))
    return result, y


class Analyzer:
    def __init__(self, path=None):
        self.path = path or get_dnsmos_weight_path()
        raw = (PACKAGE.parent / "config.yaml").read_bytes()
        self.cfg = yaml.safe_load(raw.decode("utf-8-sig"))
        self.cfg.setdefault("runtime", {}).update(content_type="speech", language="zh")
        self.lock = threading.Lock()
        self.metric = None
        self.model_hash = None
        files = sorted(
            f
            for sub in [PACKAGE, PACKAGE / "engines", PACKAGE / "ai_judge", PACKAGE / "workbench"]
            for f in sub.glob("*.py")
        )
        self.identity = dict(
            engine="DNSMOS CPU",
            config=digest(raw),
            risk=VERSION,
            risk_code=digest(
                b"".join(
                    (PACKAGE / f).read_bytes()
                    for f in ("ai_judge/protocol.py", "ai_judge/risk.py", "audio_io.py")
                )
            ),
            code=digest(b"".join(f.read_bytes() for f in files)),
        )

    def snapshot(self, objective):
        with self.lock:
            if not objective:
                return {**self.identity, "model": None}, None
            try:
                buf = self.path.read_bytes()
                sha = digest(buf)
                if sha != self.model_hash:
                    self.metric = LocalDNS(buf)
                    self.model_hash = sha
                return {**self.identity, "model": sha}, self.metric
            except Exception:
                return {**self.identity, "model": "unavailable"}, None

    def evaluate(self, audio, dry, objective, risk, level, frozen=None):
        meta, model = frozen or self.snapshot(objective)
        out = dict(identity=meta, errors=[], total=None, ovr=None, risk=None, dsp={}, dimensions={})
        try:
            result, x = measurements(audio, False)
            out["dsp"] = {
                k: result.dsp.get(k)
                for k in (
                    "rms_db",
                    "peak_db",
                    "clip_pct",
                    "chunk_click_count",
                    "pitch_glitch_count",
                )
            }
            cpps = result.dsp.get("cpps_db")
            out["dsp"]["cpps_db"] = float(cpps) if cpps is not None and np.isfinite(cpps) else None
            out["clicks"] = result.timelines.get("clicks", [])
            if objective:
                if model is None:
                    out["errors"].append("DNSMOS 本机权重缺失或不可用")
                else:
                    ref = None
                    result.raw_metrics.update(model.evaluate(x))
                    out["ovr"] = float(result.raw_metrics["dns_ovr"])
                    if dry:
                        try:
                            ref, y = measurements(dry, True)
                            ref.raw_metrics.update(model.evaluate(y))
                            compute_scores(ref, self.cfg)
                        except Exception as exc:
                            ref = None
                            out["errors"].append("干声评分失败，已按无参考评分 · " + type(exc).__name__)
                    out["reference"] = ref is not None
                    compute_scores(result, self.cfg, source_ref=ref)
                    out.update(
                        total=float(result.total_score),
                        dimensions=result.dim_scores,
                    )
        except Exception as exc:
            out["errors"].append("客观分析失败 · " + type(exc).__name__)
        if risk:
            try:
                source = prepare(io.BytesIO(dry), "raw") if dry else None
                out["risk"] = assess(source, prepare(io.BytesIO(audio), level), local_evidence=True)
            except Exception as exc:
                out["errors"].append("双轨分析失败 · " + type(exc).__name__)
                out["risk"] = dict(status="unknown", reason="invalid_audio")
        return out
