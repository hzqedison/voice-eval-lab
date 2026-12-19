"""Local A2 events, independent of voice models and private fixtures."""
import unittest
import numpy as np

from test_ai_risk import phrase
from vc_eval.workbench.listening import events


class Events(unittest.TestCase):
    def test_legacy(self):
        parts = {"clicks": dict(coverage="truncated", events=[
            {"start": .4, "end": .46, "peak_ratio_db": 21}, {"start": .99, "end": 1.2}]),
            "pitch_glitches": dict(coverage="missing", count=8),
            "metallic": dict(coverage="complete", events=[{"start": .1, "end": .2}])}
        rows = events.basic(parts, 1000, "legacy")
        self.assertEqual([r["kind"] for r in rows], ["click", "click", "metallic"])
        self.assertEqual(rows[0]["start"], 400)
        self.assertEqual(rows[1]["end"], 1000)
        self.assertEqual(rows[0]["coverage"], "truncated")
        self.assertEqual(rows[0]["source"], "legacy")
        self.assertIsNone(rows[0]["dry"])
        self.assertEqual(events.event("click", 310, None, "test")["end"], None)

    def test_gap(self):
        alignment = dict(offset=-40, segments=[[[100,60],[400,360]],[[500,460],[900,860]]])
        self.assertEqual(events.project(alignment, 120, 310), [80,270])
        self.assertIsNone(events.project(alignment, 310, 550))
        self.assertIsNone(events.project(alignment, 410, None))
        self.assertIsNone(events.project(alignment, 400, None))

    def test_level_and_clip(self):
        audio = np.zeros((44100, 2))
        audio[12] = 1
        audio[4410:4420, 0] = -1
        clipped = events.clips(audio, 44100)
        self.assertEqual(len(clipped), 1)
        self.assertEqual(clipped[0]["start"], 100)
        self.assertGreater(clipped[0]["end"], 100)
        self.assertFalse(events.jumps([None]*8 + [-20.]*10))
        self.assertTrue(events.jumps([-36.]*10 + [-12.]*10))

    def test_pitch_reference(self):
        aligned = dict(offset=0, segments=[[[0,0],[2000,2000]]])
        glide = np.linspace(140, 190, 100)
        output = glide * 2
        rows, coverage = events.intonation(glide, output, aligned)
        self.assertEqual(rows, [])
        self.assertAlmostEqual(coverage["shift"], 12)
        output[40:62] *= 1.25
        rows, _ = events.intonation(glide, output, aligned)
        self.assertEqual(len(rows), 1)
        self.assertEqual(rows[0]["start"], 800)
        self.assertIsNone(events.intonation([None]*100, output, aligned)[1]["shift"])
        self.assertFalse(events.intonation(glide, output, dict(segments=[]))[0])


    def test_dual(self):
        t, x = phrase()
        y = x.copy()
        for lo, hi in [(.21, .31), (1.47, 1.55)]:
            i = (t >= lo) & (t < hi)
            y[i] += .025*np.sin(2*np.pi*4400*t[i])
        i = (t >= 2.75) & (t < 2.82)
        y[i] += .022*np.sin(2*np.pi*217*t[i])
        full = dict(offset=0, segments=[[[0,0],[4000,4000]]])
        rows, coverage = events.dual(x, y, full)
        self.assertEqual({r["kind"] for r in rows}, {"breath","tail_burst","extra_voicing","rebound"})
        self.assertFalse(events.dual(x, y, dict(full, segments=[]))[0])
        self.assertFalse(events.dual(x, y, dict(full, offset=90))[0])
        self.assertFalse(events.dual(y, y*.4, full)[0])
        self.assertTrue(all(r["dry"] for r in rows))


    def test_dual_context(self):
        t, x = phrase()
        y = x.copy()
        mask = (t >= 2.75) & (t < 2.82)
        y[mask] += .022*np.sin(2*np.pi*217*t[mask])
        gap = dict(offset=0, segments=[[[0,0],[2740,2740]],[[2750,2750],[4000,4000]]])
        rows, state = events.dual(x, y, gap)
        self.assertFalse([r for r in rows if r["kind"] == "extra_voicing"])
        self.assertEqual(state, "partial")
        tone = np.sin(2*np.pi*4700*t)*((t >= .21) & (t < .29))
        full = dict(offset=0, segments=[[[0,0],[4000,4000]]])
        rows, state = events.dual(x + .004*tone, x + .035*tone, full)
        self.assertEqual((rows, state), ([], "deferred"))

    def test_risk_guard_is_applied_once(self):
        from unittest.mock import patch
        x = np.zeros(64000)
        full = dict(offset=0, segments=[[[0,0],[4000,4000]]])
        item = dict(kind="rebound", start=2.82, end=2.87, source_start=2.82, source_end=2.87,
                    rise_db=22, hf_gain_db=15, periodicity=.9, source_periodicity=.3)
        result = dict(offset_sec=0, partial=dict(valid=[dict(start=2.8, end=4)], events=[item]))
        with patch("vc_eval.ai_judge.risk.assess", return_value=result):
            rows, state = events.dual(x, x, full)
            self.assertEqual(([r["kind"] for r in rows], state), (["rebound"], "partial"))
            gap = dict(offset=0, segments=[[[0,0],[2500,2500]],[[2690,2690],[4000,4000]]])
            self.assertFalse(events.dual(x, x, gap)[0])

    def test_service_cache(self):
        from test_listening import ListeningTests
        base = ListeningTests()
        base.setUp()
        self.addCleanup(base.doCleanups)
        queue, a = base.service.acoustic, base.a
        import time
        query = dict(a, op="lookup", events=True)
        self.assertTrue(queue.request(query)["review"]["preliminary"])
        token = queue.request(dict(a, op="start", events=True))["token"]
        for _ in range(500):
            status = queue.poll(a, token)
            if status["state"] not in queue.active:
                break
            time.sleep(.05)
        self.assertEqual(status["finished"], ["dry","output","events"], status)
        data = queue.request(query)
        self.assertFalse(data["missing"])
        self.assertIn("dual", data["review"]["coverage"])
        self.assertNotIn("preliminary", data["review"])
        index = dict(op="index", run=a["run"], items=[a, base.b])
        result = queue.request(index)["items"]
        self.assertEqual(set(result), {a["job"]})
        self.assertEqual(result[a["job"]]["count"], len(data["review"]["events"]))
        (base.dry.home/a["job"]/"output.mp3").write_bytes(b"changed")
        self.assertEqual(queue.request(index)["items"], {})


    def test_close_waits_for_active_index(self):
        from threading import Event, Thread
        from vc_eval.workbench.server import serve
        server = serve(None, 0)
        self.addCleanup(server.server_close)
        started, release, closed = Event(), Event(), Event()

        def request():
            with server.operation() as allowed:
                if allowed:
                    started.set()
                    release.wait(4)

        reader = Thread(target=request)
        reader.start()
        self.addCleanup(release.set)
        self.assertTrue(started.wait(1))
        closer = Thread(target=lambda: (server.server_close(), closed.set()))
        closer.start()
        try:
            self.assertFalse(closed.wait(.1))
        finally:
            release.set()
            reader.join(3)
            closer.join(3)
        self.assertTrue(closed.is_set())
        with server.operation() as allowed:
            self.assertFalse(allowed)

class Special(unittest.TestCase):
    def test_high(self):
        pitch = [106]*40 + [154]*21 + [None]*4 + [154]*13 + [110]*35
        low = events.high_notes(pitch)
        self.assertEqual([(h["start"], h["end"]) for h in low], [(800,1220),(1300,1560)])
        self.assertEqual(low[0]["peak_hz"],154)
        self.assertGreater(low[-1]["fall_st"], 4)
        self.assertEqual(events.high_notes([v*2 if v else None for v in pitch])[0]["start"],800)
        self.assertEqual(events.high_notes([550]*160)[0]["end"],3200)
        self.assertFalse(events.high_notes([None]*50+[540]*4+[None]*20))
        self.assertFalse(events.high_notes(175+7*np.sin(np.arange(150)*.6)))
        self.assertFalse(events.high_notes([175]*100))
        spike = events.high_notes([280]*50+[962]+[360]*15+[270]*40)[0]
        self.assertEqual(spike["median_hz"],360)


    @staticmethod
    def voice(f0=200, hiss=0, rough=0, buzz=0, start=1.36, end=1.66):
        from scipy.signal import butter, sosfilt
        t = np.arange(48000)/16000
        active = (t >= start) & (t < end)
        x = .15*np.sin(2*np.pi*f0*t) + .03*np.sin(4*np.pi*f0*t)
        noise = np.random.default_rng(23).normal(size=t.size)
        def band(a, b):
            y = sosfilt(butter(4, (a,b), btype="bandpass", fs=16000, output="sos"),noise)
            return y/np.std(y)
        return x + active*(rough*band(500,2750)+hiss*band(3400,6750)+buzz*np.sin(2*np.pi*4110*t))

    def test_spectrum(self):
        from vc_eval.workbench.listening.acoustic import texture
        clean = self.voice()
        profile = texture(clean, [200]*150)
        self.assertGreater(profile["period"][60], .92)
        self.assertFalse(events.candidates(profile))
        for kind, value in [("rough",.055),("hiss",.047),("buzz",.06)]:
            obs = texture(self.voice(**{kind:value}), [200]*150)
            hits = [r for r in events.candidates(obs) if r["kind"] == kind]
            self.assertEqual(len(hits),1,kind)
            self.assertAlmostEqual(hits[0]["start"],1360,delta=40)
            self.assertAlmostEqual(hits[0]["end"],1660,delta=40)
        for f0 in (120, 200, 260, 350, 520):
            for kind in ("rough", "hiss"):
                profile = texture(self.voice(f0, **{kind:.055}), [f0]*150)
                self.assertIn(kind,[r["kind"] for r in events.candidates(profile)], (f0,kind))
        clean[16000] += .85
        self.assertFalse(events.candidates(texture(clean,[200]*150)))
        clean[[16800,17600,18400]] += .85
        self.assertIn("crackle",[r["kind"] for r in events.candidates(texture(clean,[200]*150))])


    def test_context(self):
        full = dict(offset=0,segments=[[[0,0],[3000,3000]]])
        for end in (100, 68, 59):
            f = [155]*30+[300]*(end-30)+[200]*(150-end)
            rows = events.textures(self.voice(), self.voice(buzz=.07),[200]*150,f,full)
            buzz = next(r for r in rows if r["kind"]=="buzz")
            self.assertEqual(buzz["high"]["start"],600)
            self.assertEqual(buzz["high"]["track"],"output")
            self.assertGreater(buzz["start"],buzz["high"]["start"])
        f = [None]*150
        rows = events.textures(self.voice(),self.voice(buzz=.07),f,f,dict(segments=[]))
        self.assertIsNone(rows[0]["high"])
        self.assertEqual(rows[0]["origin"],"unknown")
        f = [500]*150
        t = np.arange(48000)/16000
        x = self.voice(500)+.04*np.sin(2*np.pi*4500*t)
        for background in (0,.05*np.sin(2*np.pi*85*t)):
            self.assertFalse(events.textures(x,x+background,f,f,full))
        # Unvoiced breathing and a short sibilant in a pause.
        noise = self.voice(hiss=.06)-self.voice()
        self.assertFalse(events.textures(noise,noise,[None]*150,[None]*150,full))

    def test_origin(self):
        f = [200]*150
        full = dict(offset=0,segments=[[[0,0],[3000,3000]]])
        x = self.voice(rough=.055)
        for amp, wanted in [(.055,["shared"]),(.035,[]),(.095,["stronger"])]:
            rows = events.textures(x,self.voice(rough=amp),f,f,full)
            self.assertEqual([r["origin"] for r in rows if r["kind"]=="rough"],wanted)
        y = self.voice(rough=.055,buzz=.08)
        rows = events.textures(x,y,f,f,full)
        self.assertIn(("buzz","added",0),[(r["kind"],r["origin"],r["level"]) for r in rows])
        self.assertIn(("rough","shared",2),[(r["kind"],r["origin"],r["level"]) for r in rows])
        gap = dict(offset=0,segments=[[[0,0],[1350,1350]],[[1380,1380],[3000,3000]]])
        rows = events.textures(x,y,f,f,gap)
        self.assertTrue(rows)
        self.assertTrue(all(r["origin"]=="unknown" and r["level"]==1 and r["dry"] is None for r in rows))
        self.assertFalse([r for r in events.textures(x,x*.55,f,f,full) if r["level"]==0])
        rows = events.textures(x,y,[120]*25+[185]*34+[120]*91,f,full)
        self.assertEqual(next(r for r in rows if r["kind"]=="buzz")["high"]["track"],"dry")
        self.assertFalse([r for r in events.textures(x,self.voice(buzz=.06,start=0,end=3),f,f,full)
                          if r["level"]==0])


    def test_missing_voice_support(self):
        y = self.voice(buzz=.08)
        x = np.random.default_rng(1).normal(0,.012,len(y))
        full = dict(offset=0,segments=[[[0,0],[3000,3000]]])
        rows = events.textures(x,y,[None]*150,[200]*150,full)
        self.assertTrue(rows)
        self.assertTrue(all(r["origin"]=="unknown" for r in rows))
        # Same sound in a quiet pause, shifted by an overall playback gain.
        y = self.voice(hiss=.08)-self.voice()
        self.assertFalse(events.textures(y, y*.8, [None]*150,[None]*150,full))

    def test_conflicting_alignment(self):
        from unittest.mock import patch
        x = self.voice()
        y = self.voice(buzz=.07)
        full = dict(offset=0, segments=[[[0,0],[3000,3000]]])
        for result in [dict(offset_sec=.08),dict(offset_sec=0,partial=dict(blocked="drift")),
                       dict(offset_sec=0,partial=dict(events=[],valid=[dict(start=0,end=1.3)]))]:
            comparable = dict(segments=[])
            with patch("vc_eval.ai_judge.risk.assess",return_value=result):
                events.dual(x,y,full,comparable=comparable)
            rows = events.textures(x,y,[200]*150,[200]*150,comparable)
            self.assertTrue(rows)
            self.assertTrue(all(r["origin"]=="unknown" and not r["dry"] for r in rows))

    def test_independent_review(self):
        v = self.voice
        full = dict(offset=0,segments=[[[0,0],[3000,3000]]])
        f = [200]*150
        x = v(380,buzz=.07)
        dry = [380]*150
        dry[68:84] = [None]*16
        rows = events.textures(x,x,dry,[380]*150,full)
        self.assertTrue(rows)
        self.assertTrue(all(r["origin"] == "unknown" for r in rows))
        rows = events.textures(v(hiss=.06,buzz=.08),v(hiss=.06),f,f,full)
        self.assertIn(("hiss","shared"), [(r["kind"],r["origin"]) for r in rows])
        mixed = events.textures(v(hiss=.06),v(hiss=.06,buzz=.08),f,f,full)
        self.assertIn(("buzz","added"),[(r["kind"],r["origin"]) for r in mixed])
        self.assertIn(("hiss","shared"),[(r["kind"],r["origin"]) for r in mixed])

    def test_comparison_support(self):
        v = self.voice
        full = dict(offset=0,segments=[[[0,0],[3000,3000]]])
        f = [200]*150
        y = v(buzz=.023,start=0,end=1.36) + v(buzz=.026,start=1.36,end=3) - v()
        for h in (0,.08):
            x = np.r_[v(), v(start=0,end=3,buzz=h)[:8000]]
            rows = events.textures(x,y,[200]*175,f,full)
            self.assertTrue(rows)
            self.assertTrue(all(r["origin"]=="unknown" for r in rows))

    def test_crackle_anchors(self):
        y = self.voice()
        aligned = dict(offset=10,segments=[[[0,10],[2990,3000]]])
        f = [200]*150
        y[[16159,16799]] += .85
        self.assertFalse(events.textures(np.roll(y,160),y,f,f,aligned))
        y[17439] += .85
        rows = events.textures(np.roll(y,160),y,f,f,aligned)
        self.assertEqual([(r["kind"],r["origin"]) for r in rows],[("crackle","shared")])
        rows = events.textures(self.voice(),y,f,f,aligned)
        self.assertIn(("crackle","added"),[(r["kind"],r["origin"]) for r in rows])


    def test_texture_variants(self):
        full = dict(offset=0,segments=[[[0,0],[3000,3000]]])
        v, f = self.voice, [200]*150
        rows = events.textures(v(180,buzz=.045),v(buzz=.045),[180]*150,f,full)
        self.assertFalse([r for r in rows if r["level"]==0])
        t = np.arange(48000)/16000
        y = v(buzz=.08)+.06*np.sin(2*np.pi*4510*t)*((t>=1.36)&(t<1.66))
        rows = events.textures(v(),y,f,f,full)
        self.assertEqual([r["kind"] for r in rows],["buzz"])
        aligned = dict(offset=10,segments=[[[0,10],[2990,3000]]])
        y = v(100)
        y[[16159,16799,17439]] += .07
        y *= .64
        rows = events.textures(np.roll(y*.2,160),y,[100]*150,[100]*150,aligned)
        self.assertEqual([r["origin"] for r in rows],["shared"])
        y,x = v(),v()
        y[[16159,16799,17439]] += .2
        x[16479] += .2
        rows = events.textures(x,y,f,f,full)
        self.assertEqual([r["origin"] for r in rows],["added"])

    def test_encoded_sustain(self):
        import soundfile as sf
        from scipy.signal import resample_poly
        from vc_eval.workbench.listening.acoustic import measure
        from io import BytesIO

        def encode(x, kind):
            f = BytesIO()
            sf.write(f,resample_poly(x,3,1),48000,format=kind)
            return f.getvalue()

        t = np.arange(64000)/16000
        f = np.where((t>=.5)&(t<2.4),360.,196.)
        phi = np.cumsum(f)*np.pi/8000
        x = .14*(np.sin(phi)+.18*np.sin(phi*2))*(.64+.35*np.sin(7*t+4*t*t))
        y = x+.048*np.sin(2*np.pi*4110*t)*((t>1.46)&(t<1.74))
        pair = encode(x,"WAV"),encode(y,"MP3")
        tracks = {k:measure(z,k) for k,z in zip(("dry","output"),pair)}
        result = events.analyse(pair,tracks,{},True)
        buzz = [r for r in result["events"] if r["kind"]=="buzz"]
        self.assertEqual(len(buzz),1)
        self.assertTrue(buzz[0]["high"])
        self.assertAlmostEqual(buzz[0]["start"],1460,delta=40)
