import unittest
from unittest.mock import patch

import numpy as np

from vc_eval.workbench.listening import events


def profile(kind, value):
    p = {key: np.zeros(60) for key in ("rough", "hiss", "buzz", "period", "modulation")}
    p.update(rms=np.full(60, .1), tonal=np.full(60, .2), valid=np.ones(60, bool),
             frequency=np.full(60, 4000.), lines=np.zeros((60, 4)), line_power=np.zeros((60, 4)),
             pulses=np.array([], dtype=int), strength=np.array([]))
    p[kind][20:32] = value
    p["lines"][:, 0] = 4000
    p["line_power"][:, 0] = p["buzz"]
    return p


def run_pair(out, dry, **settings):
    samples = np.zeros(60 * 320)
    aligned = dict(offset=0, segments=[[[0, 0], [1200, 1200]]])
    suppressed = []
    with patch("vc_eval.workbench.listening.acoustic.texture", side_effect=[out, dry]):
        rows = events.textures(samples, samples, [200]*60, [200]*60, aligned,
                               dict(events.DEFAULT, **settings), suppressed=suppressed)
    return rows, suppressed


class SameKindTests(unittest.TestCase):
    def test_strong_incompatible_dry_is_visible(self):
        for kind in ("hiss", "buzz", "rough"):
            for value in (.08, .116, .117):
                with self.subTest(kind=kind, value=value):
                    dry = profile(kind, value)
                    dry["period"][:] = .99
                    dry["hiss"][[23, 24, 29, 30]] = 0
                    dry["buzz"][:] = 0
                    (r,), hidden = run_pair(profile(kind, .08), dry)
                    self.assertFalse(hidden)
                    self.assertEqual((r["origin"], r["level"], r["origin_confidence"]), ("unknown", 1, "低"))
                    self.assertIs(r["evidence"]["same_kind"], False)
                    self.assertRegex(r["evidence"]["reason"], "[一-龥]")

    def test_same_preset_time_frequency_and_cluster(self):
        out = profile("hiss", .12)
        dry = profile("hiss", .06)
        self.assertEqual(run_pair(out, dry, hf=1.5)[0][0]["origin"], "unknown")
        self.assertEqual(run_pair(out, dry)[0][0]["origin"], "stronger")
        dry["hiss"][:] = 0
        dry["hiss"][15:21] = .06
        dry["hiss"][22:24] = .06
        dry["hiss"][26:28] = .06
        dry["hiss"][29:31] = .06
        self.assertEqual(run_pair(out, dry)[0][0]["origin"], "unknown")
        buzz = profile("buzz", .08)
        buzz["frequency"][:] += 31.25
        buzz["lines"][:, 0] += 31.25
        self.assertEqual(run_pair(profile("buzz", .08), buzz)[0][0]["origin"], "unknown")
        out = profile("rough", .08)
        out["rough"][26:] = 0
        dry = profile("rough", .13)
        dry["rough"][24:28] = 0
        self.assertTrue(events.candidates(dry, kinds=["rough"])[0]["evidence"]["cluster"])
        (row,), hidden = run_pair(out, dry)
        self.assertFalse(hidden)
        self.assertEqual(row["origin"], "unknown")
        self.assertFalse(row["evidence"]["same_kind"])

    def test_display_and_detection_independent_of_origin(self):
        out = profile("hiss", 0)
        out["hiss"][20:27] = [.17, .06, .17, .06, .06, .17, .17]
        confidence = set()
        for strength, origin in [(0., "added"), (.08, "stronger"), (.17, "shared")]:
            dry = profile("hiss", strength)
            dry["hiss"][:] = strength
            (r,), _ = run_pair(out, dry)
            confidence.add(r["confidence"])
            self.assertEqual(r["origin"], origin)
            e = r["evidence"]
            self.assertEqual((e["strength"], e["current_strength"], e["dry_strength"],
                              e["contrast"], e["support_ms"]), (.17, .17, strength, .17, 140))
        self.assertEqual(len(confidence), 1)

    def test_reduction_and_missing_support(self):
        out = profile("rough", .08)
        dry = profile("rough", .116)
        self.assertEqual(run_pair(out, dry)[0][0]["origin"], "shared")
        dry["rough"][20:32] = .117
        rows, (r,) = run_pair(out, dry)
        self.assertFalse(rows)
        self.assertEqual(r["dry"], [400, 640])
        self.assertTrue(r["evidence"]["same_kind"])
        self.assertIn("减轻", r["evidence"]["reason"])
        dry["valid"][22] = False
        (r,), _ = run_pair(out, dry)
        self.assertEqual((r["origin"], r["evidence"]["support_ms"]), ("unknown", 0))

    def test_two_peaks_cannot_explain_cluster(self):
        out, dry = profile("hiss", 0), profile("hiss", 0)
        for p, n in [(out, 3), (dry, 2)]:
            p.update(pulses=np.array([6400, 7040, 7680][:n]), strength=np.full(n, 10.))
        (r,), _ = run_pair(out, dry)
        self.assertEqual(r["origin"], "unknown")
        self.assertFalse(r["evidence"]["same_kind"])
