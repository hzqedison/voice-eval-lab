import unittest

import numpy as np

from vc_eval.workbench.listening.events import intonation


class ShiftReference(unittest.TestCase):
    def test_background_cannot_determine_shift(self):
        dry = np.full(400, 160.)
        aligned = dict(offset=0, segments=[[[0,0],[8000,8000]]])
        for st in (0, 4, -4):
            out = dry * 2**(st / 12)
            out[:300] /= 2
            rows, stat = intonation(dry, out, aligned, interference=[dict(start=0, end=6000)])
            self.assertEqual(stat["shift"], st)
            self.assertLess(stat["fit_ms"], 2000)
            self.assertFalse(stat["stable"])
            self.assertTrue(all(r["level"] == 2 and r["end"] <= 6000 for r in rows))
        rows, stat = intonation(dry, out, aligned, interference=[dict(start=0, end=7600)])
        self.assertEqual(rows, [])
        self.assertIsNone(stat["shift"])
        self.assertGreater(stat["valid_ms"], stat["fit_ms"])
        self.assertEqual(stat["reason"], "insufficient_clean_pitch")

    def test_two_octave_regimes(self):
        aligned = dict(offset=0, segments=[[[0,0],[6000,6000]]])
        x = np.full(300, 160.)
        y = x.copy()
        y[:250] /= 2
        z = x.copy()
        z[:250] *= 2
        for dry, out in ((x,y),(y,x),(x,z*2**(4/12))):
            rows, stat = intonation(dry, out, aligned)
            self.assertEqual(stat["reason"], "octave_conflict")
            self.assertFalse(any(r["level"] == 0 for r in rows))
