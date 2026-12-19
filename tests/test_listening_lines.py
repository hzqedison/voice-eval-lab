"""Offline regressions for the encoded 3C counterexamples."""
import io
import unittest
from itertools import product

import numpy as np
import soundfile as sf
from scipy.signal import butter, resample_poly, sosfilt

from vc_eval.workbench.listening import acoustic, events


T = np.arange(64000) / 16000


def tone(hz):
    return np.sin(2*np.pi*hz*T)


def gate(start=1600, end=2000):
    return (T >= start/1000) & (T < end/1000)


env = np.interp(T, np.linspace(0, 4, 51), np.random.default_rng(12).uniform(.07, 1, 51))
env[gate(1580, 2040)] = .68
BASE = (.15*tone(200) + .03*tone(400))*env
LINE = tone(4100)*gate()


def analyse(dry, output, rate=48000):
    def encode(x, sr, fmt):
        data = io.BytesIO()
        sf.write(data, resample_poly(x, sr, 16000, axis=0), sr, format=fmt)
        return data.getvalue()

    pair = encode(dry, 48000, "WAV"), encode(output, rate, "MP3")
    tracks = {k: acoustic.measure(data, k) for k, data in zip(("dry", "output"), pair)}
    return events.analyse(pair, tracks, {}, True)


class Lines(unittest.TestCase):
    def one_buzz(self, result):
        self.assertFalse([r for r in result["suppressed"] if r["kind"] == "buzz"])
        rows = [r for r in result["events"] if r["kind"] == "buzz"]
        self.assertEqual(len(rows), 1)
        return rows[0]

    def test_shared_rough_with_octave_masking(self):
        noise = sosfilt(butter(5, [600, 2600], fs=16000, btype="bandpass", output="sos"),
                        np.random.default_rng(240316).normal(size=len(T)))
        dry = BASE + .06*(noise/noise.std())*gate()
        result = analyse(dry, dry + .06*LINE)
        self.assertIn(("rough", "shared"), [(r["kind"], r.get("origin")) for r in result["events"]])
        row = self.one_buzz(result)
        self.assertEqual((row["origin"], row["level"]), ("unknown", 1))
        self.assertGreater(row["evidence"]["octave_masked_ms"], 0)
        self.assertAlmostEqual(row["evidence"]["frequency"], 4100, delta=16)
        self.assertAlmostEqual(row["start"], 1600, delta=20)
        self.assertAlmostEqual(row["end"], 2000, delta=20)

    def test_overlapping_lines(self):
        for amp, start in product((.056, .08), (1600, 1700, 1800)):
            with self.subTest(amp=amp, start=start):
                y = BASE + .056*LINE + .036*tone(4300)*gate(start)
                dry = BASE + amp*LINE
                row = self.one_buzz(analyse(dry, y))
                self.assertEqual((row["origin"], row["level"]), ("unknown", 1))
                self.assertAlmostEqual(row["evidence"]["secondary_hz"], 4300, delta=16)
                self.assertIn("未独立归因", row["evidence"]["reason"])

    def test_shared_double_lines(self):
        # 3G: both independently sustained lines have dry counterparts.
        # Simultaneous onset alone is no reason to request another listen.
        for start in (1600, 1700, 1800):
            with self.subTest(start=start):
                y = BASE + .056*LINE + .036*tone(4300)*gate(start)
                row = self.one_buzz(analyse(y, y))
                self.assertEqual((row["origin"], row["level"]), ("shared", 2))
                self.assertTrue(row["evidence"]["secondary_same_kind"])
                self.assertAlmostEqual(row["evidence"]["secondary_start"], start, delta=20)

    def test_alternating_dominance(self):
        k = (np.arange(T.size)//1280) % 2
        a = (.03+.01*k)*LINE
        b = (.04-.01*k)*tone(4300)*gate()
        for q in (a, b):
            row = self.one_buzz(analyse(BASE, BASE+q))
            self.assertEqual((row["origin"], row["level"]), ("added", 0))
        y = BASE+a+b
        for dry, level in ((BASE, 1), (y, 2)):
            with self.subTest(level=level):
                row = self.one_buzz(analyse(dry, y))
                self.assertEqual(row["level"], level)
                e = row["evidence"]
                self.assertEqual(sorted([e["frequency"], e["secondary_hz"]]), [4094, 4297])
                self.assertGreaterEqual(e["secondary_end"]-e["secondary_start"], 380)

    def test_short_octave_with_lower_fundamental(self):
        y = BASE + .045*LINE + .08*tone(100)*gate(1760, 1840)
        pitch = np.full(200, 200.)
        pitch[88:92] = 100
        p = acoustic.texture(y, pitch)
        self.assertFalse(p["octave_masked"].any())
        rows = events.candidates(p, kinds=["buzz"])
        self.assertEqual(len(rows), 2)
        self.assertLessEqual(rows[0]["end"], 1760)
        self.assertGreaterEqual(rows[1]["start"], 1840)

    def test_real_octave_change(self):
        y = BASE + .045*LINE + .08*tone(100)*gate(1660, 1940)
        pitch = np.full(200, 200.)
        pitch[83:97] = 100
        p = acoustic.texture(y, pitch)
        self.assertFalse(p["octave_masked"].any())
        self.assertFalse(events.candidates(p, kinds=["buzz"]))
        result = analyse(y, y)
        self.assertFalse([r for r in result["events"] + result["suppressed"] if r["kind"] == "buzz"])

    def test_secondary_requires_continuous_duration(self):
        y = BASE + .056*LINE + .036*tone(4300)*gate(1800)
        p = acoustic.texture(y, [200]*200)
        for duration, expected in [(120, True), (300, False)]:
            row, = events.candidates(p, dict(events.DEFAULT, duration=duration), ["buzz"])
            self.assertEqual("secondary_hz" in row["evidence"], expected)

    def test_disconnected_secondary_peaks_do_not_accumulate(self):
        p = acoustic.texture(BASE + .056*LINE, [200]*200)
        for start in (82, 90):
            p["lines"][start:start+5, 0] = 4300
            p["line_power"][start:start+5, 0] = .04
            p["off_harmonic"][start:start+5, 0] = True
        row, = events.candidates(p, kinds=["buzz"])
        self.assertNotIn("secondary_hz", row["evidence"])
        row, = events.candidates(p, dict(events.DEFAULT, duration=100), ["buzz"])
        self.assertEqual(row["evidence"]["secondary_hz"], 4300)
        self.assertEqual(row["evidence"]["secondary_end"] - row["evidence"]["secondary_start"], 100)

    def test_harmonics_and_single_lines(self):
        for f0, freq in [(200, 4000), (100, 4100)]:
            y = BASE + .06*tone(freq)*gate()
            self.assertFalse(events.candidates(acoustic.texture(y, [f0]*200), kinds=["buzz"]))
        for amp, target, origin in [(0, .045, "added"), (0, .056, "unknown"), (.03, .056, "stronger"),
                                    (.056, .056, "shared"), (.08, .056, "reduced")]:
            result = analyse(BASE + amp*LINE, BASE + target*LINE)
            rows = [r for r in result["events"] + result["suppressed"] if r["kind"] == "buzz"]
            self.assertEqual([r["origin"] for r in rows], [origin])

    def test_local_phase_loss(self):
        pulses = np.zeros_like(T)
        pulses[[1650*16, 1710*16, 1770*16, 1830*16]] = .68
        for rate, extra in [(48000, pulses), (44100, .05*tone(4000)*gate())]:
            for sign in (1, -1):
                with self.subTest(rate=rate, sign=sign):
                    y = np.column_stack((BASE+extra, BASE+sign*extra))
                    coverage = analyse(BASE, y, rate)["coverage"]
                    self.assertEqual(coverage["phase_warning"], ["output"] if sign < 0 else [])
                    self.assertEqual(coverage["clicks"], "partial" if sign < 0 else "complete")

    def test_band_edges_remain_in_bounds(self):
        for hz in (15,48,55,60,1300,1310,1360):
            p = acoustic.texture(.2*tone(hz),[None]*200)
            self.assertTrue(np.isfinite(p["buzz"]).all())


    def test_later_secondary_has_independent_support(self):
        main = BASE + .056*LINE
        extra = .036*tone(4300)*gate(1860,2000)
        for end in (1800,1820):
            dry = main + .036*tone(4300)*gate(1600,end)
            r = self.one_buzz(analyse(dry,dry+extra))
            self.assertEqual(r["level"],1)
            spans = r["evidence"]["secondary_lines"]
            self.assertEqual([s["same_kind"] for s in spans],[True,False])
            self.assertGreaterEqual(spans[1]["start"],1860)
