"""Core engine evidence and workbench policy must share measurements, not scores."""
import unittest
from unittest.mock import patch

import numpy as np

from vc_eval.workbench.listening import events


class Core(unittest.TestCase):
    def test_automatic_transposition(self):
        from vc_eval.metrics_sing_pitch import singing_shift
        src = np.linspace(45, 67, 100)
        for shift in (12, -12, 4, -3):
            self.assertEqual(singing_shift(src + shift, src, "auto")[0], shift)
        out = src.copy()
        out[70:] -= 10
        self.assertEqual(singing_shift(out,src,"auto")[0], 0)

    def test_snapshots_and_retry(self):
        from vc_eval.workbench import dry
        from types import SimpleNamespace
        pitch = [dict(start=0.,end=1.,rmse_st=9.)]
        clarity = [dict(start=0.,end=.5,mid_hnr=3.)]
        result = SimpleNamespace(timelines={"clarity":clarity},dsp={"cpps_db":12.})
        x = np.zeros(16000)
        with patch("vc_eval.workbench.analysis.measurements",return_value=(result,x)), \
                patch("vc_eval.workbench.analysis.waveform",return_value=(None,None,x)), \
                patch("vc_eval.metrics_sing_pitch.compute_singing_pitch_metrics",
                      return_value=dict(sing_rpa_50c=20, _timeline=pitch)):
            data, errors = dry.analyze(None,dict(pitch=True,dns=False),b"",b"")
        self.assertFalse(errors)
        self.assertEqual(data["sing_timeline"]["windows"],pitch)
        self.assertEqual(data["acoustic"]["clarity"]["windows"],clarity)
        older = dict(analysis="old", metrics=dict(rms_db=-20,sing_rpa_50c=None))
        merged,versions = dry.merge_metrics(older,data,"new")
        self.assertEqual(versions,dict(dsp="old",pitch="new"))
        self.assertEqual(merged["sing_timeline"],data["sing_timeline"])
        self.assertNotIn("acoustic",merged)
        self.assertEqual(merged["rms_db"],-20)

    def test_direction_and_limits(self):
        full = dict(offset=0, segments=[[[0,0],[3000,3000]]])
        dry = np.full(150,300.)
        out = dry.copy()
        out[100:115] *= 2**(-10/12)
        saved = dict(metrics=dict(sing_timeline=dict(schema=1,mode="auto",windows=[
            dict(start=1.5,end=2.5,rmse_st=9.)])))
        rows, coverage = events.intonation(dry,out,full,saved)
        self.assertEqual(coverage["shift"],0)
        self.assertEqual(rows[0]["level"],0)
        self.assertEqual(rows[0]["evidence"]["deviation"],-10)
        self.assertEqual(rows[0]["evidence"]["rmse_st"],9.)
        backing = [dict(start=1700,end=2600)]
        self.assertEqual(events.intonation(dry,out,full,saved,backing)[0][0]["level"],2)
        self.assertEqual(events.intonation(dry,dry*2**(4/12),full)[0],[])
        gap = dict(offset=0,segments=[[[0,0],[1980,1980]],[[2400,2400],[3000,3000]]])
        self.assertEqual(events.intonation(dry,out,gap,saved)[0],[])
        self.assertEqual(events.intonation(dry,dry*2**(2*np.sin(np.arange(150))/12),full)[0],[])

    def test_transition_and_roughness(self):
        x = .2*np.sin(np.arange(32000)*200*np.pi/8000)
        stable = dict(pitch=[200]*100,level=[-20.]*100)
        weak = dict(pitch=stable["pitch"].copy(), level=stable["level"].copy())
        weak["pitch"][41:44] = [None]*3
        weak["level"][41:44] = [-49.]*3
        rough = events.event("rough",800,920,"test")
        rough["origin"] = "unknown"
        extra = events.event("extra_voicing",810,870,"risk")
        ctx = events.rough_context(x,x,weak,rough)
        self.assertEqual(ctx["voiced"],3)
        events.rank_rough(rough,ctx)
        self.assertEqual((rough["level"],extra["level"]),(2,0))
        self.assertTrue(rough["evidence"]["weak_transition"])
        strong = dict(rough,origin="added",level=0,dry=[800,920],evidence={})
        ctx = events.rough_context(x,x,stable,strong)
        self.assertGreater(ctx["cpps_db"],0)
        self.assertIn("hnr_db",ctx)
        events.rank_rough(strong,ctx)
        self.assertEqual(strong["level"],0)


    def test_no_smoothed_evidence_across_silence(self):
        from vc_eval.diagnostics_ai import compute_vocal_clarity_profile
        t = np.arange(16000)/16000
        x = np.sin(t*2*np.pi*180)*.2
        x[5000:10000] = 0
        frames = {}
        result = compute_vocal_clarity_profile(x, frame_evidence=frames)
        self.assertEqual(result, compute_vocal_clarity_profile(x))
        self.assertTrue(np.isnan(frames["cpps_db"][~frames["voiced"]]).all())
        self.assertTrue(np.isnan(frames["cpps_db"][40:55]).all())

    def test_voice_jump_is_not_singing_evidence(self):
        saved = dict(metrics=dict(acoustic=dict(schema=1,parts={
            k:dict(coverage="complete",events=[dict(start=.1,end=.2)])
            for k in ("clicks","metallic","pitch_glitches")})))
        for singing, kinds in [(True, ["metallic"]), (False, ["metallic","pitch"])]:
            rows, _ = events.baseline(np.zeros(16000),saved,singing=singing)
            self.assertEqual([row["kind"] for row in rows],kinds)


    def test_full_pitch_window(self):
        dry = np.full(200,300.)
        out = dry.copy()
        out[100:112] = 150
        gap = dict(offset=0, segments=[[[0,0],[1800,1800]],[[2000,2000],[4000,4000]]])
        rows,_ = events.intonation(dry,out,gap)
        self.assertFalse(any(r["level"] == 0 for r in rows))
        self.assertEqual(rows[0]["start"],2040)

    def test_large_subsegment(self):
        dry = np.full(200,300.)
        out = dry.copy()
        out[80:100] = 245
        out[100:112] = 150
        full = dict(offset=0, segments=[[[0,0],[4000,4000]]])
        for backing in ([],[dict(start=1000,end=2000)]):
            rows,_ = events.intonation(dry,out,full,interference=backing)
            self.assertEqual([(r["start"],r["end"],r["level"]) for r in rows],
                             [(1600,2240,2)] if backing else [(1600,2000,2),(2000,2240,0)])

    def test_backing_tail(self):
        signal = np.zeros(44800)
        signal[-200:] = 1
        def detect(samples, **kwargs):
            return dict(singing_bgm_suspected=bool(samples[-1]),singing_heavy_reverb=False,sing_subbass_pct=1.)
        with patch("vc_eval.metrics_sing_pitch.detect_singing_accompaniment_or_reverb",detect):
            self.assertEqual(events.backing(signal)[-1]["end"],2800)

    def test_missing_first_pitch(self):
        x = np.zeros(32000)
        out = dict(pitch=[200]*100, level=[-20.]*100)
        out["pitch"][40] = None
        out["level"][40] = -50
        row = dict(events.event("rough",800,920,"test"),origin="unknown")
        events.rank_rough(row,events.rough_context(x,x,out,row))
        self.assertEqual(row["level"],2)
