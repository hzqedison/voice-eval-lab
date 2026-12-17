import itertools
import unittest

import numpy as np

from vc_eval.workbench.listening import events


def compare(dry_samples, output_samples, offset=0):
    dry = dict(pulses=np.asarray(dry_samples, dtype=int),
               strength=np.full(len(dry_samples), 9.), rms=np.ones(200))
    out = dict(pulses=np.asarray(output_samples), strength=np.full(len(output_samples), 9.))
    start, end = int(output_samples[0] // 16), int(output_samples[-1] // 16 + 1)
    row = events.event("crackle", start, end, "synthetic")
    row["origin"] = "unknown"
    if not events.compare_texture(row, out, dry, [start + offset, end + offset]):
        raise AssertionError("Lost crackle candidate")
    return row


class PulseMatchingTests(unittest.TestCase):
    def test_dense_regression(self):
        peaks = np.array([26400, 26496, 27360, 27456])
        row = compare(peaks, peaks + 56)
        self.assertEqual((row["origin"], row["level"]), ("shared", 2))
        self.assertEqual(row["evidence"]["matched_pulses"], 4)

    def test_signed_sweep_and_compensated_offset(self):
        for gap in (80, 96, 144, 800):
            peaks = np.array([16000, 16000 + gap, 17520, 17520 + gap])
            for shift in range(-160, 161):
                with self.subTest(gap=gap, shift=shift):
                    row = compare(peaks, peaks + shift)
                    ev = row["evidence"]
                    if abs(shift) <= 64:
                        self.assertEqual((row["origin"], row["level"]), ("shared", 2))
                        self.assertEqual(ev["matched_pulses"], 4)
                        self.assertEqual(ev["residual_min_samples"], shift)
                        self.assertEqual(ev["residual_max_samples"], shift)
                    else:
                        self.assertEqual((row["origin"], row["level"]), ("unknown", 1))
                        self.assertLess(ev["matched_pulses"], 4)
                        self.assertEqual(ev["possible_pulses"], 4)
                        self.assertTrue(ev["pulse_ambiguity"])
            for shift in (-160, 160):
                self.assertEqual(compare(peaks, peaks + shift, -shift // 16)["origin"], "shared")

    def test_local_shift_missing_and_new(self):
        p = np.array([16000, 16800, 17600, 18400])
        row = compare(p, p + [0, 72, -88, 160])
        self.assertEqual(row["origin"], "unknown")
        self.assertEqual(row["evidence"]["matched_pulses"], 1)
        self.assertEqual(row["evidence"]["possible_pulses"], 4)
        self.assertEqual(compare(p[:3], p)["origin"], "shared")
        self.assertEqual(compare(p, p[:3])["origin"], "shared")
        self.assertEqual(compare(p[:2], p)["origin"], "unknown")
        for jitter in (-161, 161):
            self.assertEqual(compare(p + jitter, p)["origin"], "unknown")
        for shift in (-162, 162, 375, -730, 1597, -1599, 1600, -1601):
            row = compare(p + shift, p)
            self.assertEqual(row["origin"], "unknown")
        for dry in ([], p + 4500, p[:1]):
            added = compare(dry, p)
            self.assertEqual((added["origin"], added["level"]), ("added", 0))

    def test_ties_and_one_to_one(self):
        from vc_eval.workbench.listening.pulse_matching import ordered_pairs

        self.assertEqual(ordered_pairs([100], [60, 140], 64), ([(0, 0)], True))
        self.assertEqual(ordered_pairs([60, 140], [100], 64), ([(0, 0)], True))
        self.assertEqual(ordered_pairs([60, 140], [110], 64), ([(1, 0)], False))
        row = compare([15960, 16040, 16800, 17600], [16000, 16800, 17600])
        self.assertEqual(row["origin"], "unknown")
        self.assertEqual(row["evidence"]["pulse_ambiguity"], "equal_cost")

    def test_small_cases_against_exhaustive_oracle(self):
        from vc_eval.workbench.listening.pulse_matching import ordered_pairs

        rng = np.random.default_rng(411)
        for _ in range(100):
            t, p = np.cumsum(rng.integers(1, 120, size=(2, 5)), axis=1)
            for radius in (64, 160):
                pairs, tied = ordered_pairs(t, p, radius)
                def cost(path):
                    return sum(abs(t[i] - p[j]) for i, j in path)
                for n in range(5, -1, -1):
                    choices = list(itertools.combinations(range(5), n))
                    paths = [list(zip(a, b)) for a in choices for b in choices
                             if all(abs(t[i] - p[j]) <= radius for i, j in zip(a, b))]
                    if paths:
                        best = min(map(cost, paths))
                        winners = [path for path in paths if cost(path) == best]
                        self.assertIn(pairs, winners)
                        self.assertEqual(tied, len(winners) > 1)
                        break

    def test_full_length_dense_train(self):
        from vc_eval.workbench.listening.pulse_matching import ordered_pairs

        p = np.arange(0, 120 * 16000, 80)
        pairs, tied = ordered_pairs(p + 56, p, 64)
        self.assertEqual(len(pairs), len(p))
        self.assertFalse(tied)
