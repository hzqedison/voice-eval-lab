"""Deterministic Microsoft DNSMOS P.835 (SIG / BAK / OVR) via official ONNX model."""

from __future__ import annotations

import os
from typing import Dict

import numpy as np
import onnxruntime as ort


INPUT_LENGTH_SEC = 9.01
SAMPLING_RATE = 16000
INPUT_SAMPLES = int(INPUT_LENGTH_SEC * SAMPLING_RATE)  # 144160

# Official Microsoft DNS-Challenge P.835 polynomial calibration curves
_P_OVR = np.poly1d([-0.06766283, 1.11546468, 0.04602535])
_P_SIG = np.poly1d([-0.08397278, 1.22083953, 0.0052439])
_P_BAK = np.poly1d([-0.13166888, 1.60915514, -0.39604546])


class DNSMOSMetric:
    def __init__(self, onnx_path: str) -> None:
        if not os.path.exists(onnx_path):
            raise FileNotFoundError(f"DNSMOS ONNX 权重不存在: {onnx_path}")
        sess_opts = ort.SessionOptions()
        sess_opts.intra_op_num_threads = min(8, os.cpu_count() or 4)
        sess_opts.inter_op_num_threads = 1
        # Use deterministic CPUExecutionProvider for bit-exact ONNX inference across runs
        self.sess = ort.InferenceSession(
            onnx_path, sess_options=sess_opts, providers=["CPUExecutionProvider"]
        )
        self.input_name = self.sess.get_inputs()[0].name

    def evaluate(self, waveform_16k: np.ndarray) -> Dict[str, float]:
        audio = np.asarray(waveform_16k, dtype=np.float32).reshape(-1)
        if len(audio) == 0:
            return {"dns_sig": 1.0, "dns_bak": 1.0, "dns_ovr": 1.0}

        # Pad short clips by repeating (matches official dnsmos_local.py)
        if len(audio) < INPUT_SAMPLES:
            reps = int(np.ceil(INPUT_SAMPLES / float(len(audio))))
            audio = np.tile(audio, reps)[:INPUT_SAMPLES]

        hop = SAMPLING_RATE  # 1-second stride
        n_hops = max(1, int(np.floor(len(audio) / hop) - INPUT_LENGTH_SEC) + 1)

        sigs, baks, ovrs = [], [], []
        for idx in range(n_hops):
            start = idx * hop
            seg = audio[start : start + INPUT_SAMPLES]
            if len(seg) < INPUT_SAMPLES:
                break
            inp = seg.astype(np.float32)[None, :]
            raw_sig, raw_bak, raw_ovr = self.sess.run(None, {self.input_name: inp})[0][0]
            sigs.append(float(np.clip(_P_SIG(raw_sig), 1.0, 5.0)))
            baks.append(float(np.clip(_P_BAK(raw_bak), 1.0, 5.0)))
            ovrs.append(float(np.clip(_P_OVR(raw_ovr), 1.0, 5.0)))

        if not ovrs:
            seg = audio[:INPUT_SAMPLES].astype(np.float32)[None, :]
            raw_sig, raw_bak, raw_ovr = self.sess.run(None, {self.input_name: seg})[0][0]
            sigs.append(float(np.clip(_P_SIG(raw_sig), 1.0, 5.0)))
            baks.append(float(np.clip(_P_BAK(raw_bak), 1.0, 5.0)))
            ovrs.append(float(np.clip(_P_OVR(raw_ovr), 1.0, 5.0)))

        return {
            "dns_sig": round(float(np.mean(sigs)), 4),
            "dns_bak": round(float(np.mean(baks)), 4),
            "dns_ovr": round(float(np.mean(ovrs)), 4),
        }
