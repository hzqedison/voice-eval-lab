"""Offline regressions for the listening pitch grid and legacy scoring."""
import io
import unittest

import numpy as np
import soundfile as sf
from scipy.signal import resample_poly

from vc_eval.metrics_sing_pitch import extract_singing_frames, review_rms_cut
from vc_eval.workbench.listening import acoustic
from vc_eval.workbench.listening.analysis import decode


def encode(x, output=False):
    data = io.BytesIO()
    sf.write(data, x, 48000, format="MP3" if output else "WAV",
             subtype="MPEG_LAYER_III" if output else "FLOAT")
    return data.getvalue()


class PitchBlocks(unittest.TestCase):
    def compare_track(self, x, output=False):
        data = encode(x, output)
        curve = acoustic.measure(data, "output" if output else "dry")
        decoded, rate = decode(data, output)
        mono = resample_poly(decoded.mean(axis=1), 16000, rate)
        full = extract_singing_frames(mono, review=True)
        self.assertEqual(review_rms_cut(mono), max(.002, .06 * np.percentile(full["rms"], 80)))
        expected = [None] * len(curve["level"])
        for i in np.flatnonzero(full["voiced"][:len(expected)]):
            if curve["level"][i] is not None:
                expected[i] = round(float(440 * 2 ** ((full["midi"][i] - 69) / 12)), 2)
        self.assertEqual(curve["pitch"], expected)
        return expected

    def test_shift_across_block(self):
        t = np.arange(10800 * 48) / 48000
        env = np.repeat(np.random.default_rng(24).uniform(.12, .48, 270), 1920)
        for j in (6, 23, 64, 95, 120, 163, 180, 219):
            env[j * 1920:(j + 2) * 1920] = 0
        high = (t >= 9.68) & (t < 10.16)
        env[high] *= .15
        for output in (False, True):
            x = env * np.sin(2 * np.pi * np.where(high & output, 500, 250) * t)
            for pad in (0, 480):
                with self.subTest(output=output, pad=pad):
                    pitch = self.compare_track(np.pad(x, (pad * 48, (2400 - pad) * 48)), output)
                    start = (9680 + pad) // 20
                    self.assertTrue(all(pitch[start:start + 24]))
                    self.assertAlmostEqual(pitch[start + 12], 500 if output else 250, delta=3)

    def test_partial_tail_and_appended_silence(self):
        t = np.arange(10400 * 48) / 48000
        tone = np.sin(2 * np.pi * 500 * t)
        x = .2 * tone * (t >= 3)
        for ms in (1, 20, 21, 180, 400):
            with self.subTest(ms=ms):
                tail = self.compare_track(x[:(10000 + ms) * 48])[500:]
                self.assertEqual(sum(h is not None for h in tail), (ms + 19) // 20)
        weak = np.where(t < 9.6, .3, .03) * tone
        for extra in (0, 1200):
            pitch = self.compare_track(np.pad(weak, (0, extra * 48)))
            self.assertTrue(all(pitch[500:520]))
            self.assertFalse(any(pitch[520:]))

    def test_quiet_block_cannot_set_its_own_floor(self):
        # A local P80 would admit the entire second block, even though its
        # steady tone falls below the track-wide relative floor.
        t = np.arange(21 * 48000) / 48000
        x = np.where((t >= 9.6) & (t < 20.4), .008, .3) * np.sin(2 * np.pi * 250 * t)
        pitch = self.compare_track(x)
        self.assertTrue(pitch[450] and pitch[1030])
        self.assertFalse(any(pitch[500:1000]))

    def test_constant_amplitude(self):
        for hz in (200, 201, 250, 500, 501):
            with self.subTest(hz=hz):
                x = .15 * np.sin(2 * np.pi * hz * np.arange(48000) / 16000)
                curve = acoustic.measure(encode(resample_poly(x, 3, 1)), "dry")
                self.assertEqual(sum(h is not None for h in curve["pitch"]), 150)
                self.assertTrue(extract_singing_frames(x, review=True)["voiced"].all())

    def test_short_noise(self):
        noise = .05 * np.random.default_rng(42).standard_normal(1664)
        for n in (1023, 1024, 1500, 1663, 1664):
            with self.subTest(n=n):
                curve = acoustic.measure(encode(resample_poly(noise[:n], 3, 1)), "dry")
                self.assertFalse(any(curve["pitch"]))
                frames = extract_singing_frames(noise[:n], review=True)
                self.assertFalse(frames["voiced"].any())
                self.assertTrue((frames["nacf"] < .38).all())

    def test_scoring_keeps_historical_gate_and_short_clip_fallback(self):
        x = .15 * np.sin(2 * np.pi * 500 * np.arange(48000) / 16000)
        self.assertFalse(extract_singing_frames(x)["voiced"].any())
        noise = .05 * np.random.default_rng(42).standard_normal(1663)
        frames = extract_singing_frames(noise)
        self.assertTrue((frames["nacf"] == 1).all())
        self.assertEqual(frames["voiced"].sum(), 5)
