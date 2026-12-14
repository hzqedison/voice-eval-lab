"""Offline integration checks for the local workbench."""
import json
import tempfile
import unittest
from pathlib import Path

import numpy as np
import soundfile as sf

from vc_eval.workbench.store import Store, pairs


class LibraryTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.base = Path(tmp.name)
        self.root = self.base / "inputs"
        self.root.mkdir()
        self.db = Store(self.base / "state", self.root)
        self.addCleanup(self.db.close)

    def tone(self, file, hz=230):
        path = self.root / file
        path.parent.mkdir(exist_ok=True, parents=True)
        sf.write(path, np.sin(np.arange(32000) * hz * np.pi / 8000) * 0.2, 16000)
        return path

    def populate(self):
        for role in ("dry", "v1", "v2"):
            self.tone(role + "/a.wav", 220 if role != "v2" else 240)
        return self.db.import_files(dict(path="", layout="versions", tags="男声"))["assets"]

    def test_import_and_integrity(self):
        assets = self.populate()
        self.assertEqual(len(assets), 3)
        self.assertEqual(len(self.populate()), 3)
        by = {a["version"]: a for a in assets}
        self.assertTrue(by["dry"]["managed"])
        self.assertFalse(by["v1"]["managed"])
        self.tone("dry/a.wav", 250)
        self.tone("v1/a.wav", 250)
        self.assertTrue(self.db.read(by["dry"]["id"]))
        with self.assertRaises(ValueError):
            self.db.read(by["v1"]["id"])
        self.assertEqual(len(list((self.db.home / "objects").glob("*.wav"))), 1)

    def test_material_layout_and_invalid_paths(self):
        self.tone("片段/基线.wav")
        self.tone("片段/原声.wav")
        (self.root / "片段/broken.wav").write_bytes(b"bad")
        result = self.db.import_files(dict(path="", layout="materials"))
        self.assertEqual(len(result["errors"]), 1)
        self.assertEqual(
            {(a["sample"], a["role"]) for a in result["assets"]}, {("片段", "dry"), ("片段", "output")}
        )
        with self.assertRaises(ValueError):
            self.db.import_files(dict(path="..", layout="materials"))
        with self.assertRaises(RuntimeError):
            Store(self.db.home, self.root)

    def test_pairs(self):
        versions = ["a", "b", "c"]
        self.assertEqual(pairs(versions, "base", "b", []), [["b", "a"], ["b", "c"]])
        self.assertEqual(len(pairs(versions, "all", "b", [])), 3)
        self.assertEqual(pairs(versions, "custom", "b", [["b", "a"]]), [["b", "a"]])
        for bad in ([], [["a", "a"]], [["a", "d"]], [["a", "b"], ["b", "a"]]):
            with self.assertRaises(ValueError):
                pairs(versions, "custom", "a", bad)

    def config(self):
        ids = {a["version"]: a["id"] for a in self.populate()}
        return dict(
            name="回归",
            versions=["v1", "v2"],
            base="v1",
            mode="base",
            groups=[dict(sample="a", dry=ids["dry"], clips={"v1": ids["v1"], "v2": ids["v2"]})],
        )

    def test_copy_manual_and_recovery(self):
        cfg = self.config()
        rid = self.db.create(cfg)
        duplicate = self.db.detail(rid)["config"]
        duplicate["groups"][0]["clips"]["v1"] = cfg["groups"][0]["clips"]["v2"]
        second = self.db.create(duplicate)
        self.assertNotEqual(rid, second)
        self.assertEqual(
            self.db.detail(rid)["config"]["groups"][0]["clips"], cfg["groups"][0]["clips"]
        )
        self.assertEqual(len(self.db.detail(second)["jobs"]), 2)
        cfg["groups"][0]["dry"] = cfg["groups"][0]["clips"]["v1"]
        with self.assertRaises(ValueError):
            self.db.create(cfg)
        self.db.action(rid, "pause")
        with self.db.lock, self.db.conn:
            self.db.conn.execute("UPDATE jobs SET state='running' WHERE run=?", (second,))
        self.db.close()
        store = Store(self.db.home, self.root)
        self.addCleanup(store.close)
        self.assertEqual(store.detail(rid)["state"], "paused")
        self.assertEqual(store.detail(second)["jobs"][0]["state"], "pending")

    def test_missing_model_keeps_diagnostics(self):
        from vc_eval.workbench.analysis import Analyzer

        cfg = self.config()
        a = Analyzer(self.base / "missing.onnx")
        result = a.evaluate(self.db.read(cfg["groups"][0]["dry"]), None, True, True, "raw")
        self.assertIsNone(result["total"])
        self.assertTrue(result["errors"])
        self.assertIn("rms_db", result["dsp"])
        self.assertEqual(result["risk"]["status"], "unknown")

    def test_queue_controls_cache_and_change(self):
        from vc_eval.workbench.queue import Queue, capacity

        class Fake:
            calls = 0

            def snapshot(self, flag):
                return {"model": "stub"}, 1

            def evaluate(self, *args):
                self.calls += 1
                return dict(errors=[], total=3.1, ovr=3.2, risk=None)

        fake = Fake()
        scheduler = Queue(self.db, fake)
        self.addCleanup(scheduler.stop)
        cfg = self.config()
        rid = self.db.create(cfg)
        self.db.action(rid, "pause")
        self.assertFalse(scheduler.tick())
        self.db.action(rid, "resume")
        scheduler.drain()
        self.assertEqual(self.db.detail(rid)["state"], "done")
        rid = self.db.create(cfg)
        scheduler.drain()
        self.assertEqual(fake.calls, 2)
        self.assertTrue(all(j["result"]["cached"] for j in self.db.detail(rid)["jobs"]))
        self.tone("v1/a.wav", 300)
        rid = self.db.create(cfg)
        scheduler.drain()
        self.assertEqual(self.db.detail(rid)["state"], "partial")
        bad = self.db.detail(rid)["jobs"][0]
        self.assertEqual(bad["state"], "failed")
        self.tone("v1/a.wav", 220)
        self.db.action(rid, "retry", bad["id"])
        scheduler.drain()
        self.assertEqual(self.db.detail(rid)["state"], "done")
        self.assertEqual(self.db.detail(rid)["jobs"][1]["attempts"], 1)
        cancelled = self.db.create(cfg)
        self.db.action(cancelled, "cancel")
        scheduler.drain()
        self.assertEqual(self.db.detail(cancelled)["state"], "cancelled")
        self.assertEqual(capacity("eco", 8), 1)

    def test_comparison_only_common_evidence(self):
        from vc_eval.workbench.report import compare

        a = dict(total=3, ovr=3, risk=dict(status="review", events=[1, 2]), identity={"model": "a"})
        b = dict(total=2, ovr=2, risk=dict(status="clear", events=[]), identity={"model": "a"})
        self.assertEqual(compare(a, b)["flag"], "conflict")
        self.assertEqual(compare(a, b)["delta"], -1)
        b["risk"] = dict(status="unknown", reason="drift")
        self.assertIsNone(compare(a, b)["risk_delta"])
        b["identity"] = {"model": "b"}
        self.assertIsNone(compare(a, b)["delta"])
        self.assertIsNone(compare(a, None)["delta"])

    def test_loopback_api(self):
        import http.client, threading
        from vc_eval.workbench.server import serve

        web = serve(self.db, 0)
        thread = threading.Thread(target=web.serve_forever, daemon=True)
        thread.start()
        self.addCleanup(web.server_close)
        self.addCleanup(web.shutdown)
        conn = http.client.HTTPConnection(*web.server_address)
        self.addCleanup(conn.close)
        headers = {"Content-Type": "application/json", "X-Workbench": "1"}
        for route, extra, status in [
            ("history", headers, 200),
            ("history", {}, 403),
            ("history", dict(headers, Origin="https://example.org"), 403),
            ("folders", headers, 400),
            ("history", dict(headers, Host="elsewhere"), 403),
        ]:
            conn.request("POST", "/api/" + route, '{"path":".."}', extra)
            res = conn.getresponse()
            res.read()
            self.assertEqual(res.status, status)

    def test_cancelled_inflight_on_restart(self):
        rid = self.db.create(self.config())
        self.db.conn.execute("UPDATE jobs SET state='running' WHERE run=? AND idx=0", (rid,))
        self.db.action(rid, "cancel")
        self.db.close()
        db = Store(self.base / "state", self.root)
        self.addCleanup(db.close)
        self.assertEqual({j["state"] for j in db.detail(rid)["jobs"]}, {"cancelled"})

    def test_retry_retains_partial_evidence(self):
        from vc_eval.workbench.queue import Queue

        rid = self.db.create(self.config())
        job = self.db.detail(rid)["jobs"][0]["id"]
        with self.db.conn:
            self.db.conn.execute("UPDATE runs SET state='partial' WHERE id=?", (rid,))
            self.db.conn.execute("UPDATE jobs SET state='done' WHERE run=?", (rid,))
            self.db.conn.execute(
                "UPDATE jobs SET state='partial',result=?,error='model',attempts=1 WHERE id=?",
                (json.dumps(dict(risk=dict(status="clear", events=[]))), job),
            )
        self.db.action(rid, "retry", job)
        self.assertEqual(self.db.detail(rid)["jobs"][0]["previous"][0]["error"], "model")
        (self.root / "v1/a.wav").unlink()
        q = Queue(self.db, None)
        self.addCleanup(q.stop)
        q.drain()
        current = self.db.detail(rid)["jobs"][0]
        self.assertEqual(current["state"], "failed")
        self.assertEqual(current["previous"][0]["result"]["risk"]["status"], "clear")

    def test_missing_dry_does_not_block_ovr(self):
        from unittest.mock import patch
        from types import SimpleNamespace
        from vc_eval.workbench.analysis import Analyzer

        fake = SimpleNamespace(dsp={}, timelines={}, raw_metrics={}, total_score=3, dim_scores={})
        model = SimpleNamespace(evaluate=lambda audio: dict(dns_ovr=3.5))
        with patch(
            "vc_eval.workbench.analysis.measurements", side_effect=[(fake, None), ValueError()]
        ), patch("vc_eval.workbench.analysis.compute_scores"):
            out = Analyzer().evaluate(b"output", b"silent", True, False, "raw", ({}, model))
        self.assertEqual(out["ovr"], 3.5)
        self.assertEqual(out["total"], 3)
        self.assertFalse(out["reference"])
        self.assertTrue(out["errors"])

    def test_cpps_weighting_is_part_of_score_basis(self):
        from types import SimpleNamespace
        from unittest.mock import patch
        from vc_eval.workbench.analysis import Analyzer
        from vc_eval.workbench.report import compare, report

        analyzer = Analyzer()
        model = SimpleNamespace(evaluate=lambda audio: {"dns_ovr": 3.5})

        def sample(cpps, total):
            fake = SimpleNamespace(dsp={"cpps_db": cpps}, timelines={}, raw_metrics={},
                                   total_score=total, dim_scores={"intelligibility": 3})
            with patch("vc_eval.workbench.analysis.measurements", return_value=(fake, None)), \
                    patch("vc_eval.workbench.analysis.compute_scores"):
                result = analyzer.evaluate(b"audio", None, True, False, "raw", ({}, model))
            self.assertFalse(result["errors"])
            json.dumps(result, allow_nan=False)
            return dict(result, risk={"status": "clear", "events": []})

        a, b = sample(0, 1.6245), sample(6.10, 1.5358)
        self.assertIsNone(compare(a, b)["delta"])
        self.assertTrue(compare(a, b)["cpps_mismatch"])
        self.assertEqual(compare(a, b)["risk_delta"], 0)
        self.assertEqual(compare(b, sample(12, 2))["delta"], 0.4642)
        for missing in (None, -1, float("nan"), float("inf")):
            self.assertEqual(compare(a, sample(missing, 2))["delta"], 0.3755)
        legacy = dict(a, dsp={})
        self.assertEqual(compare(legacy, legacy)["delta"], 0)
        self.assertIsNone(compare(legacy, a)["delta"])
        run = dict(config=dict(groups=[{}, {}, {}], pairs=[["a", "b"]]),
                   jobs=[dict(idx=i, version=v, result=x)
                         for i, row in enumerate(((a, b), (a, a), (b, b)))
                         for v, x in zip("ab", row)])
        pair = report(run)["pairs"][0]
        self.assertEqual((pair["n"], pair["risk_n"]), (2, 3))
        self.assertTrue(pair["mixed_score"])
        self.assertIsNone(pair["delta"])

    def test_independent_report_and_mixed_models(self):
        from vc_eval.workbench.report import compare, report

        def data(model, score):
            return dict(
                identity=dict(risk="v1", model=model),
                total=score,
                risk=dict(status="clear", events=[]),
            )

        a, b = data("m1", 3), data("unavailable", None)
        b["risk"]["events"] = [1]
        self.assertEqual(compare(a, b)["risk_delta"], 1)
        self.assertIsNone(compare(a, b)["delta"])
        self.assertEqual(compare(dict(total=None), dict(total=None))["flag"], "incomplete")
        run = dict(
            config=dict(groups=[{}, {}], pairs=[["a", "b"]]),
            jobs=[
                dict(idx=i, version=v, result=data(str(i), score))
                for i in range(2)
                for v, score in zip("ab", [2, 3 + i])
            ],
        )
        p = report(run)["pairs"][0]
        self.assertIsNone(p["delta"])
        self.assertTrue(p["mixed_score"])
        self.assertEqual(p["risk_n"], 2)

    def test_client_manual_pairing_and_direction(self):
        import shutil, subprocess

        if not shutil.which("node"):
            self.skipTest("requires node")
        app = Path(__file__).resolve().parents[1] / "vc_eval/workbench/static/app.js"
        script = (
            r"""
const assert=require("assert");
const document={querySelector:()=>({value:"C",addEventListener(){}}),addEventListener(){}};
const location={},window={};
"""
            + app.read_text("utf-8-sig").rstrip().removesuffix("render();")
            + """
redraw=()=>{};
api=async (op,data)=>{assert.deepStrictEqual(data.pairs,[["A","B"]]);return {id:"test"}};
selectedPairs=()=>[["A","B"]];
draft={versions:["A","B"],mode:"custom",pairs:[["B","A"]],groups:["v1","v2"].map(voice=>
  ({sample:"s",voice,clips:{A:"a",B:"b"}}))};
catalog=[{id:"c",role:"output",version:"C",sample:"s"}];
(async()=>{
  await act("submit","");
  await act("add","");
  assert(!draft.groups.some(ready));
})().catch(e=>{console.error(e);process.exitCode=1});
"""
        )
        subprocess.run(["node", "-"], input=script.encode(), check=True, capture_output=True)

    def test_resampling_changes_risk_identity(self):
        from unittest.mock import patch
        from vc_eval.workbench.analysis import Analyzer, PACKAGE
        from vc_eval.workbench.report import compare

        read = Path.read_bytes

        def changed(path):
            return read(path) + (b"#changed" if path == PACKAGE / "audio_io.py" else b"")

        first = Analyzer().identity
        with patch.object(Path, "read_bytes", changed):
            second = Analyzer().identity
        self.assertNotEqual(first["risk_code"], second["risk_code"])
        risk = {"status": "clear", "events": []}
        self.assertIsNone(
            compare(dict(identity=first, risk=risk), dict(identity=second, risk=risk))["risk_delta"]
        )

    def test_trial_labels(self):
        cfg = self.config()
        cfg["groups"][0].update(voice=" 柔和御姐 ", tier="校准档")
        self.db.create(cfg)
        self.db.create(cfg)
        self.assertEqual(self.db.labels(), dict(voice=["柔和御姐"], tier=["校准档"]))

    def test_trial_pairing(self):
        import shutil, subprocess

        if not shutil.which("node"):
            self.skipTest("requires node")
        app = Path(__file__).resolve().parents[1] / "vc_eval/workbench/static/app.js"
        code = (
            """const assert=require("assert");
const document={querySelector:()=>({addEventListener(){}}),addEventListener(){}};
const window={};
"""
            + app.read_text("utf-8-sig").rstrip().removesuffix("render();")
            + """
const dry={id:"x",role:"dry",version:"dry",sample:"a",file:"dry/a.wav",sha:"1",managed:true};
const alt={...dry,id:"y",tags:"tag"};
assert.equal(match([dry,alt]),"x");
for (const diff of [{sha:"2"},{file:"b.wav"},{managed:false},{version:"c"}])
  assert.equal(match([dry,{...alt,...diff}]),"?");
draft={versions:["one"],groups:[{sample:"s",clips:{one:"ok"}}]};
assert(!ready(draft.groups[0]));
assert(pairingIssue().includes("版本"));
draft.versions.push("two");
draft.groups[0].dry="?";
assert(pairingIssue().includes("干声"));
draft.groups[0].dry="x";
assert(pairingIssue().includes("two"));
draft.groups[0].clips.two="y";
assert.equal(pairingIssue(),"");
draft.groups.push({voice:"keep",tier:"t",clips:{}});
applyLabels([0],"new","");
assert.equal(draft.groups[0].voice,"new");
assert.equal(draft.groups[1].voice,"keep");
draft.groups[1]={...draft.groups[0],sample:" s ",voice:"other"};
applyLabels([0,1],"merged","");
assert.equal(eligibleGroups().length,0);
assert(pairingIssue().includes("重复"));
draft.groups[0].tier="other";
assert.equal(eligibleGroups().length,2);
checkCopiedIds(draft.groups,[dry]);
assert.equal(eligibleGroups().length,0);
assert(pairingIssue().includes("缺成品"));
"""
        )
        subprocess.run(["node", "-"], input=code.encode(), check=True)

    def test_trial_local_evidence(self):
        if __package__:
            from .test_ai_risk import phrase, wav
        else:
            from test_ai_risk import phrase, wav
        from vc_eval.ai_judge.risk import assess
        from vc_eval.workbench.report import count

        t, x = phrase()
        y = x.copy()
        y[(t > 1.1) & (t < 1.39)] *= 0.0001
        i = (t > 2.75) & (t < 2.82)
        y[i] += 0.022 * np.sin(2 * np.pi * 217 * t[i])
        for lag in (-6, 9):
            src, out = wav(x), wav(np.roll(y, lag * 160))
            self.assertEqual(assess(src, out)["reason"], "coverage")
            risk = assess(src, out, local_evidence=True)
            self.assertEqual(risk["status"], "unknown")
            self.assertIsNone(risk["events"])
            self.assertIsNone(count(dict(risk=risk)))
            partial = risk["partial"]
            gap = partial["gaps"][0]
            self.assertAlmostEqual(gap["start"] - gap["source_start"], lag / 100, delta=0.01)
            self.assertTrue(any(e["kind"] == "extra_voicing" for e in partial["events"]), partial)
            for event in partial["events"] + partial["deferred"]:
                self.assertTrue(
                    any(
                        r["start"] <= event["start"] and event["end"] <= r["end"]
                        for r in partial["valid"]
                    )
                )
        self.assertNotIn("partial", assess(None, out, local_evidence=True))

    def test_trial_new_root_excludes_old_references(self):
        import shutil

        old = self.populate()
        new_root = self.base / "elsewhere"
        shutil.copytree(self.root, new_root)
        self.db.close()
        db = Store(self.base / "state", new_root)
        self.addCleanup(db.close)
        active = db.import_files(dict(path="", layout="versions"))["assets"]
        self.assertEqual(
            {a["id"] for a in db.assets() if not a["managed"]},
            {a["id"] for a in active if not a["managed"]},
        )
        self.assertTrue(all(db.read(a["id"]) for a in active))
        self.assertTrue(all(db.read(a["id"]) for a in old if a["managed"]))

    def test_trial_weak_window_not_evidence(self):
        from vc_eval.ai_judge.risk import _align, _local_evidence
        from unittest.mock import patch

        rng = np.random.default_rng(42)
        a = rng.uniform(-60, -10, 1000)
        b = a.copy()
        a[110:132] = -10
        b[105:137] = -65
        a[400:600] = rng.uniform(-78, -52, 200)
        b[400:600] = np.roll(a[400:600], 25)
        # A loud matching neighbour can hide a disagreement in a shorter region.
        a[520:560] = b[520:560] = rng.uniform(-20, -10, 40)
        info = {}
        _align(a, b, info)
        with patch(
            "vc_eval.ai_judge.risk._events", return_value=([dict(start=4.75, end=4.86)], [])
        ):
            p = _local_evidence(None, None, info)
        self.assertEqual(p["events"], [])
        self.assertTrue(p["valid"])
        self.assertFalse(any(s["start"] <= 4.75 < s["end"] for s in p["valid"]))

    def test_trial_model_budget(self):
        from vc_eval.workbench.analysis import LocalDNS
        from vc_eval.metrics_dnsmos import DNSMOSMetric
        from concurrent.futures import ThreadPoolExecutor
        import threading, time

        class Session:
            active = 0
            peak = 0
            batches = []
            lock = threading.Lock()

            def run(self, _, inputs):
                n = len(inputs["x"])
                with self.lock:
                    self.batches.append(n)
                    self.active += 1
                    self.peak = max(self.peak, self.active)
                time.sleep(0.002)
                with self.lock:
                    self.active -= 1
                return [np.full((n, 3), 3.0)]

        model = LocalDNS.__new__(LocalDNS)
        model.sess = Session()
        model.input_name = "x"
        audio = np.zeros(16000 * 12, dtype=np.float32)
        with ThreadPoolExecutor(3) as pool:
            results = list(pool.map(model.evaluate, [audio] * 3))
        self.assertEqual(max(model.sess.batches), 1)
        self.assertEqual(model.sess.peak, 1)
        standard = DNSMOSMetric.__new__(DNSMOSMetric)
        standard.sess = Session()
        standard.input_name = "x"
        self.assertEqual(results[0], standard.evaluate(audio))
        self.assertEqual(standard.sess.batches[-1], 3)
        self.assertTrue(all(v == results[0] for v in results))

        from unittest.mock import patch

        minute = np.zeros(16000 * 60, dtype=np.float32)
        model.sess.batches.clear()
        with patch(
            "vc_eval.metrics_dnsmos.np.stack", side_effect=AssertionError("unbounded stack")
        ):
            single = model.evaluate(minute)
        self.assertEqual(model.sess.batches, [1] * 51)
        standard.sess.batches.clear()
        self.assertEqual(single, standard.evaluate(minute))
        self.assertEqual(standard.sess.batches, [32, 19])
