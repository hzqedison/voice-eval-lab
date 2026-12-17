"""A2.4 configuration, cache isolation and offline calibration."""
import unittest


class Parameters(unittest.TestCase):
    def test_config(self):
        from vc_eval.workbench.listening.acoustic_params import resolve, DEFAULT, PRESETS
        self.assertEqual(resolve({})["values"], DEFAULT)
        self.assertEqual(len(DEFAULT), 6)
        self.assertEqual(len(PRESETS), 3)
        for bad in (None, [], {"preset":"x"}, {"version":"old"}, {"params":{}},
                    {"overrides":{"period":float("nan")}}, {"overrides":{"click":float("inf")}},
                    {"overrides":{"click":True}}, {"overrides":{"click":"3"}},
                    {"overrides":{"duration":91}}, {"overrides":{"extra":3}},
                    {"overrides":{"high":-1}}, {"overrides":[]}, {"overrides":{"click":10**500}}):
            with self.assertRaises(ValueError, msg=str(bad)):
                resolve(bad)
        custom = resolve({"preset":"sensitive", "overrides":{"click":6}})
        self.assertEqual(custom["values"]["click"],6)
        self.assertNotEqual(PRESETS["sensitive"]["click"],6)
        self.assertEqual(custom["values"]["duration"],80)

    def test_full_snapshot_first_switch(self):
        from test_listening import ListeningTests
        from vc_eval.workbench.store import encode
        base = ListeningTests()
        base.setUp()
        self.addCleanup(base.doCleanups)
        q, a = base.service.acoustic, base.a
        saved = q.owner.check_job(a)
        parts = {k:dict(coverage="complete",events=[]) for k in ("clicks","metallic","pitch_glitches")}
        parts["clicks"]["events"].append(dict(start=.1,end=.13))
        saved["metrics"]["acoustic"] = dict(schema=1, parts=parts)
        with base.db.conn as db:
            db.execute("UPDATE dry_jobs SET result=? WHERE id=?", (encode(saved),a["job"]))
        for preset in ("conservative","sensitive","balanced"):
            data = q.request(dict(a,op="lookup",events=True,config=dict(preset=preset)))
            self.assertEqual(data["basic"], parts)
            self.assertEqual(len(data["review"]["events"]),int(preset=="balanced"))

    def test_local_invalidation(self):
        import time
        from unittest.mock import patch
        from test_listening import ListeningTests
        base = ListeningTests()
        base.setUp()
        self.addCleanup(base.doCleanups)
        q, a = base.service.acoustic, base.a

        def run(config):
            request = dict(a, events=True, config=config)
            token = q.request(dict(request,op="start"))["token"]
            for _ in range(600):
                status = q.poll(a,token)
                if status["state"] not in q.active:
                    break
                time.sleep(.05)
            self.assertEqual(status["state"],"done",status)
            return q.request(dict(request,op="lookup"))["review"]

        first = run({})
        self.assertEqual(first["config"]["preset"],"balanced")
        self.assertIn("numpy",first["dependencies"])
        with patch("vc_eval.workbench.listening.acoustic_jobs.measure",side_effect=AssertionError), \
                patch("vc_eval.workbench.listening.acoustic.texture",side_effect=AssertionError), \
                patch("vc_eval.workbench.listening.events.dual",side_effect=AssertionError):
            other = run({"overrides":{"click":4}})
            self.assertEqual(other["config"]["values"]["click"],4)
            with patch("vc_eval.voice_diagnostics.compute_streaming_glitch_profile",side_effect=AssertionError):
                run({"overrides":{"click":4, "duration":160}})
                self.assertEqual(first, run({}))
                with self.assertRaises(ValueError):
                    run({"preset":"invalid"})
                self.assertEqual(first, run({}))


class Calibration(unittest.TestCase):
    def test_injection(self):
        from scripts.tools.acoustic_calibration import synthetic
        from vc_eval.workbench.listening.acoustic_params import PRESETS
        rows = synthetic()
        for name in PRESETS:
            batch = [r for r in rows if r["preset"] == name]
            self.assertEqual(len(batch), 11)
            self.assertEqual(batch[0]["candidates"], [])
            self.assertEqual({r["kind"] for r in batch if r["start_error_ms"] is not None},
                             {"click","crackle","rough","buzz","hiss"})
            self.assertTrue(any(r["kind"] and r["start_error_ms"] is None for r in batch))


    def test_blind_split(self):
        from scripts.tools.acoustic_calibration import manifest
        records = [dict(source="song"+str(i//2), dry=f"{i//2+200:064x}",output=f"{i:064x}",
                        duration=5000,scene="singing",exposed=False) for i in range(100)]
        first = manifest(records)
        self.assertEqual(first, manifest(records[::-1]))
        for group in range(50):
            self.assertEqual(len({r["split"] for r in first["key"] if r["source"]=="song"+str(group)}),1)
        self.assertEqual({r["split"] for r in first["key"]},{"development","validation","holdout"})
        self.assertTrue(all(set(r)=={"id","start","end"} and r["start"]==0 for r in first["blind"]))
        with self.assertRaises(ValueError):
            manifest(records+[records[0]])

    def test_metrics(self):
        from scripts.tools.acoustic_calibration import evaluate, cost
        def pt(t, level=0):
            return dict(kind="click", start=t,end=None,level=level)
        obs = [pt(100),pt(101),pt(3000,2),pt(6000),pt(9000)]
        human = [pt(100),pt(3000),pt(6000),pt(7500)]
        scores = evaluate(10000,human,obs,[[5500,6500],[5800,6300]])
        raw = scores["all"]["types"]["click"]
        self.assertEqual((raw["matched"],raw["truth"],raw["candidates"]),(2,3,4))
        self.assertEqual(scores["visible"]["types"]["click"]["matched"],1)
        self.assertEqual(raw["point_abs_ms"],[0,0])
        self.assertAlmostEqual(raw["fp_min"],2*60/9)
        self.assertEqual(scores["unknown_ratio"],.1)
        self.assertEqual(cost([pt(2000),pt(5000),pt(8000),pt(11000)],13000),14000)
        tied = [dict(kind=k,start=a,end=b) for k,a,b in (
            ("hiss",2000,4000),("rough",5000,9000),("buzz",5000,5500))]
        self.assertEqual(cost(tied,12000),15500)
        self.assertEqual(cost(tied[::-1],12000),15500)
        empty = evaluate(10000,[],obs,[[0,10000]])["all"]["types"]["click"]
        for k in ("recall","precision","fp_min"):
            self.assertIsNone(empty[k])
        interval = dict(kind="rough",start=100,end=500,level=0)
        rows = evaluate(1000,[interval],[dict(interval,start=110,end=450)],[])
        self.assertEqual(rows["visible"]["types"]["rough"]["boundary_ms"],[[10,-50]])
        self.assertEqual(evaluate(1000,[pt(100),pt(200)],[pt(150),pt(220)],[])["all"]["types"]["click"]["matched"],2)
