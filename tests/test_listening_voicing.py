"""Synthetic pause voicing controls from audit F, without reading recordings."""
import unittest

import numpy as np

from vc_eval.workbench.listening import events


class PauseVoicing(unittest.TestCase):
    def setUp(self):
        rng = np.random.default_rng(710)
        t = np.arange(96000) / 16000
        amp = np.repeat(rng.choice([.025, .07, .13, .2], 60), 1600)
        amp[32000:40800] = 0
        amp[28800:32000] = .2
        self.tone = np.sin(2*np.pi*200*t)
        self.base = amp*self.tone + rng.normal(0, .0006, len(t))
        self.mask = (t >= 2.28) & (t < 2.36)
        self.pulse = self.tone*self.mask

    def candidate(self, dry, output):
        rows, state = events.dual(dry, output, events.mapping(dry, output))
        self.assertEqual(state, "complete")
        row, = [r for r in rows if r["kind"] == "extra_voicing"]
        return row

    def assert_uncertain(self, row):
        self.assertEqual((row["level"], row["confidence"]), (2, "低"))
        self.assertEqual((row["origin"], row["origin_confidence"]), ("unknown", "低"))
        self.assertRegex(row["confidence_reason"], "[一-龥]")
        self.assertRegex(row["evidence"]["reason"], "[一-龥]")

    def test_denoising_same_component(self):
        noise = np.random.default_rng(33).normal(0, .02, len(self.base))*self.mask
        for amp in (.005, .008):
            with self.subTest(amp=amp):
                output = self.base + amp*self.pulse
                row = self.candidate(output + noise, output)
                self.assert_uncertain(row)
                self.assertEqual(row["dry"], [2280, row["end"]])
                self.assertLess(row["evidence"]["hf_gain_db"], -20)

    def test_weak_source_line_in_either_phase(self):
        for amp, delay in ((.0003, 0), (-.0003, 70)):
            with self.subTest(amp=amp):
                dry = np.pad(self.base + amp*self.pulse, (delay*16, 0))
                row = self.candidate(dry, self.base + .032*self.pulse)
                self.assert_uncertain(row)
                self.assertEqual(row["dry"][0], 2280+delay)
                self.assertGreater(row["evidence"]["source_line_db"], 10)

    def test_output_only_and_offset(self):
        for ms, delay in ((30, 0), (80, 70)):
            with self.subTest(ms=ms):
                output = self.base.copy()
                span = slice(2280*16, (2280+ms)*16)
                output[span] += .032*self.tone[span]
                row = self.candidate(self.base, np.pad(output, (delay*16, 0)))
                self.assertEqual(row["dry"], [2280, 2280+ms])
                self.assertEqual(row["start"], 2280+delay)
                self.assertEqual(row["level"], 0)
                self.assertIn(row["confidence"], ("中", "高"))
                self.assertEqual((row["origin"], row["origin_confidence"]), ("added", "中"))
                self.assertEqual(row["evidence"]["line_hz"], 200)

    def test_no_attribution_across_gap(self):
        aligned = dict(offset=0, segments=[[[0, 0], [2290, 2290]], [[2300, 2300], [6000, 6000]]])
        rows, state = events.dual(self.base, self.base + .032*self.pulse, aligned)
        self.assertEqual(state, "partial")
        self.assertFalse(any(r["kind"] == "extra_voicing" for r in rows))

    def test_low_frequency_denoising(self):
        from scipy.signal import sosfilt, butter
        for seed in range(33,41):
            w = sosfilt(butter(6,1000,fs=16000,output="sos"),
                        np.random.default_rng(seed).standard_normal(len(self.base)))
            for amp in (.006,.008):
                y = self.base+amp*self.pulse
                self.assert_uncertain(self.candidate(y+w/w.std()*.018*self.mask, y))
