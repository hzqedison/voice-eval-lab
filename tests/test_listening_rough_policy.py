import unittest
from unittest.mock import patch
import numpy as np

from vc_eval.workbench.listening import events as E


class RoughPolicy(unittest.TestCase):
    def test_tier_independent(self):
        for kind in "click clip level metallic pitch intonation backing breath tail_burst rebound extra_voicing rough hiss buzz crackle".split():
            confidence = E.event(kind,0,100,"test")["confidence"]
            for priority in range(3):
                with patch.dict(E.PRIORITY, {kind:priority}):
                    row = E.event(kind,0,100,"test")
                    self.assertEqual(row["confidence"],confidence)
                    self.assertTrue(row["confidence_reason"])

    def test_nonperiodic_branch(self):
        rows = E.backing(np.random.default_rng(24).normal(0,.05,32000))
        self.assertIn("非周期",rows[0]["evidence"]["branch"])
        self.assertLess(rows[0]["evidence"]["bass_pct"],8)

    def test_cluster_retains_bounds(self):
        p = {k:np.ones(100)*.2 for k in ("rms","tonal","modulation","period")}
        p["rough"] = np.zeros(100)
        p["rough"][4:8] = .2
        p["rough"][63:67] = .2
        self.assertFalse(E.candidates(p,kinds=["rough"]))
        p["rough"][63:67] = 0
        p["rough"][57:61] = .2
        rows = E.candidates(p,kinds=["rough"])
        self.assertEqual([(r["start"],r["end"]) for r in rows],[(80,160),(1140,1220)])
        for evidence,expected in (({},2),({"hnr_drop_db":4,"cpps_drop_db":1},1),
                ({"hnr_drop_db":4,"cpps_drop_db":-3},2),
                ({"hnr_drop_db":4,"cpps_drop_db":1,"pitch_change_st":6},2)):
            row = dict(rows[0],origin="unknown",evidence=rows[0]["evidence"].copy())
            E.rank_rough(row,dict(voiced=4,frames=4,swing_db=9,**evidence))
            self.assertEqual(row["level"],expected)
            self.assertEqual(row["origin"],"unknown")

    def test_glide_with_level_transition(self):
        row=dict(E.event("rough",100,220,"test"),origin="unknown")
        E.rank_rough(row,dict(voiced=6,frames=6,swing_db=19,pitch_change_st=3.1))
        self.assertTrue(row["evidence"]["weak_transition"])
        self.assertEqual(row["level"],2)

    def test_shared_brief_cues_and_modulation(self):
        from test_listening_same_kind import profile, run_pair
        p = profile("rough",0)
        p["rough"][20:24] = p["rough"][36:40] = .1
        rows,_ = run_pair(p,p)
        self.assertEqual(len(rows),2)
        for r in rows:
            E.rank_rough(r,dict(voiced=4,frames=4,swing_db=4,cpps_drop_db=1,hnr_drop_db=4))
            self.assertEqual(r["level"],2)
        row = dict(E.event("rough",100,500,"test"), origin="added", level=0)
        E.rank_rough(row,dict(voiced=20,frames=20,swing_db=2,pitch_change_st=3))
        self.assertEqual((row["origin"], row["origin_confidence"]),("unknown","低"))


    def test_narrow_lines_are_not_priority_roughness(self):
        from vc_eval.workbench.listening.acoustic import texture
        t = np.arange(48000)/16000
        gate = (t>=1.2) & (t<1.6)
        signal = .1*(np.sin(400*np.pi*t)+.2*np.sin(800*np.pi*t))
        for f in (950,1050,1150,1250,1450,1650,1900):
            output = signal+.054*gate*np.sin(2*np.pi*f*t)
            row, = E.candidates(texture(output,[200]*150),kinds=["rough"])
            row.update(origin="added",level=0)
            E.rank_rough(row,dict(voiced=20,frames=20,swing_db=1,pitch_change_st=.1))
            self.assertEqual((row["level"],row["origin"]),(1,"unknown"))


    def test_narrow_line_cannot_promote_transition(self):
        for share in (0,.399,.4,.7):
            row = dict(E.event("rough",100,260,"test",evidence=dict(line_share=share)),origin="unknown")
            E.rank_rough(row,dict(voiced=8,frames=8,swing_db=19,pitch_change_st=4))
            self.assertEqual(row["level"],2)
            self.assertTrue(row["evidence"]["weak_transition"])
