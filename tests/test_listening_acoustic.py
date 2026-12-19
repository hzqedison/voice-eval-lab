"""A2.1 offline regression. No model, network API or renderer needed."""
import io
import json
import tempfile
import threading
import time
import unittest
from pathlib import Path
from unittest.mock import Mock, patch

import numpy as np
import soundfile as sf

from test_listening import DryRuns, Listening, Store, seed
from vc_eval.workbench import analysis, dry
from vc_eval.workbench.store import encode


class AcousticTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        base = Path(tmp.name)
        (base / "input").mkdir()
        self.db = Store(base / "home", base / "input")
        self.addCleanup(self.db.close)
        self.dry = DryRuns(self.db, Mock(), Mock())
        self.a, self.b = seed(self.dry, count=2)
        self.service = Listening(self.dry)
        self.addCleanup(self.service.close)

    def test_partial_and_valid(self):
        for row in [self.a, self.b]:
            self.assertTrue(all(self.service.pair(row)))
        with self.assertRaises(ValueError):
            self.service.pair(dict(self.b, dry_sha="0"*64))

    def test_legacy_coverage(self):
        self.assertEqual(dry.timeline_summary({"chunk_click_count": 3})["clicks"]["coverage"], "missing")
        metrics = {"clicks": [{"start": 0.1, "end": 0.2}]*50}
        for count, coverage in [(None, "possibly_truncated"), (51, "truncated"), (50, "complete")]:
            metrics["chunk_click_count"] = count
            self.assertEqual(dry.timeline_summary(metrics)["clicks"]["coverage"], coverage)

    def test_new_measurements(self):
        result = Mock(dsp={"rms_db": -3, "chunk_click_count": 53},
                      timelines={"clicks": [{"start": 0.2, "end": 0.3}]*53,
                                 "pitch_glitches": [{"start": 0.1, "end": 0.2}]})
        with patch.object(analysis, "measurements", return_value=(result, np.zeros(16000))):
            def measure():
                return dry.analyze(None, {"pitch": False, "dns": False}, b"", b"")[0]
            metrics = measure()
            self.assertEqual(len(metrics["clicks"]), 50)
            self.assertEqual(len(dry.timeline_summary(metrics)["clicks"]["events"]), 53)
            with patch.object(analysis, "timeline_snapshot", side_effect=ValueError):
                with self.assertLogs(level="WARNING"):
                    self.assertEqual(measure()["rms_db"], -3)

    def test_tracks(self):
        from vc_eval.workbench.listening.acoustic import measure
        for rate, hz in [(44100, 220), (48000, 440)]:
            x = np.zeros(65*rate, dtype=np.float32)
            x[63*rate:] = .25*np.sin(np.arange(2*rate)*hz*2*np.pi/rate)
            x[rate:rate*2] = np.random.default_rng(42).normal(0, .05, rate)
            data = io.BytesIO()
            sf.write(data, x, rate, format="WAV")
            frames = measure(data.getvalue(), "dry")
            self.assertEqual(frames["duration"], 65000)
            self.assertIsNone(frames["pitch"][75])
            self.assertIsNone(frames["pitch"][500])
            self.assertIsNone(frames["level"][500])
            self.assertAlmostEqual(frames["pitch"][3200], hz, delta=4)
            self.assertAlmostEqual(frames["level"][3200], -15.05, delta=.25)
            encode(frames)


    def test_cache(self):
        from vc_eval.workbench.listening.acoustic_jobs import Cache
        cache = Cache(self.db)
        key = cache.key(self.a, "dry")
        self.assertEqual(key, cache.key(dict(self.a, output_sha="new"), "dry"))
        self.assertNotEqual(key, cache.key(self.a, "output"))
        self.assertNotEqual(cache.key(self.a, "compare", "v1"), cache.key(self.a, "compare", "v2"))
        frame = dict(track="dry", duration=20, step=20, pitch=[None], level=[-1.0])
        cache.put(key, frame)
        self.assertEqual(cache.read(key), frame)
        with self.db.conn as conn:
            conn.execute("CREATE TRIGGER fail BEFORE INSERT ON acoustic_cache BEGIN SELECT RAISE(ABORT, 'full'); END")
        import sqlite3
        with self.assertRaises(sqlite3.IntegrityError):
            cache.put(key, dict(frame, level=[-3.0]))
        self.assertEqual(cache.read(key), frame)
        with self.db.conn as conn:
            conn.execute("DROP TRIGGER fail")
            conn.execute("UPDATE acoustic_cache SET payload='{}'")
        self.assertIsNone(cache.read(key))
        cache.put(key, frame)
        cache.budget = len(encode(frame).encode()) + 1
        cache.put("new", frame)
        self.assertIsNone(cache.read(key))
        self.assertEqual(cache.read("new"), frame)


    def wait_for(self, queue, row, token, state="done"):
        deadline = time.monotonic()+12
        while time.monotonic() < deadline:
            status = queue.poll(row, token)
            if status["state"] == state:
                return status
            time.sleep(.02)
        self.fail(str(status))

    def test_priority_and_cancel(self):
        from vc_eval.workbench.listening.acoustic_jobs import Jobs
        queue = Jobs(self.service)
        self.addCleanup(queue.close)
        started, release = threading.Event(), threading.Event()
        calls = []
        def fake(data, name):
            calls.append((len(data), name))
            started.set()
            release.wait(4)
            return dict(track=name, duration=20, step=20, pitch=[None], level=[-4])
        current = seed(self.dry, seconds=1)[0]
        with patch("vc_eval.workbench.listening.acoustic_jobs.measure", fake):
            first = queue.start(self.a, "background")
            self.assertTrue(started.wait(3))
            second = queue.start(self.b, "batch")
            queue.poll(self.a, first, cancel=True)
            self.assertEqual(queue.poll(self.a, first)["state"], "cancelled")
            urgent = queue.start(current, "current")
            gone = queue.start(current, "batch")
            queue.poll(current, gone, cancel=True)
            release.set()
            self.wait_for(queue, current, urgent)
            self.wait_for(queue, self.b, second)
            self.assertEqual(len(calls), 4)
            self.assertEqual(calls[1], (len(self.service.pair(current)[0]), "dry"))
            with self.assertRaises(ValueError):
                queue.poll(self.b, first)
            queue.close()
            with self.assertRaises(ValueError):
                queue.start(current, "current")


    def test_failed_part_retry_and_last_cancel(self):
        from vc_eval.workbench.listening.acoustic_jobs import Jobs
        queue = Jobs(self.service)
        self.addCleanup(queue.close)
        ok = dict(track="output", duration=20, step=20, pitch=[None], level=[-4])
        with patch("vc_eval.workbench.listening.acoustic_jobs.measure", side_effect=[
            ValueError("故障"), ok, dict(ok, track="dry")
        ]) as calc, self.assertLogs(level="WARNING"):
            token = queue.start(self.a, "current")
            failure = self.wait_for(queue, self.a, token, "failed")
            self.assertEqual(failure["finished"], ["output"])
            self.wait_for(queue, self.a, queue.start(self.a, "current"))
            self.assertEqual(calc.call_count, 3)
        new = seed(self.dry, seconds=1)[0]
        gate = threading.Event()
        def slow(*args):
            gate.set()
            time.sleep(.12)
            return ok
        with patch("vc_eval.workbench.listening.acoustic_jobs.measure", slow):
            token = queue.start(new, "current")
            self.assertTrue(gate.wait(3))
            queue.poll(new, token, cancel=True)
            queue.close()
            self.assertIsNone(queue.cache.read(queue.cache.key(new, "dry")))


    def test_api(self):
        from vc_eval.workbench.server import serve
        import http.client
        web = serve(self.db, 0, self.dry)
        self.addCleanup(web.server_close)
        threading.Thread(target=web.serve_forever, daemon=True).start()
        self.addCleanup(web.shutdown)
        conn = http.client.HTTPConnection("127.0.0.1", web.server_port, timeout=15)
        self.addCleanup(conn.close)
        def post(body, expected=200, **headers):
            conn.request("POST", "/api/listening/acoustic", encode(body),
                         {"X-Workbench": "1", "Content-Type": "application/json", **headers})
            res = conn.getresponse()
            data = json.loads(res.read())
            self.assertEqual(res.status, expected, data)
            return data
        before = self.db.query("SELECT result FROM dry_jobs")
        query = dict(self.a, op="lookup")
        post(query, 403, Origin="https://invalid.example")
        post(dict(query, path="dry.wav"), 400)
        post(dict(query, dry_sha="f"*64), 400)
        post(dict(query, run=seed(self.dry)[0]["run"]), 400)
        self.assertEqual(post(query)["missing"], ["dry", "output"])
        mixed = post(dict(op="start", priority="batch", run=self.a["run"],
                          items=[self.a, dict(self.b, output_sha="0"*64)]))["items"]
        self.assertIn("error", mixed[1])
        token = mixed[0]["token"]
        post(dict(self.b, op="status", token=token), 400)
        self.wait_for(web.listening.acoustic, self.a, token)
        page = post(dict(query, start=100, end=200))
        self.assertEqual(page["missing"], [])
        self.assertEqual(len(page["tracks"]["dry"]["pitch"]), 5)
        self.assertEqual(page["basic"]["clicks"]["coverage"], "missing")
        with patch("vc_eval.workbench.listening.acoustic_jobs.measure") as measure:
            token = post(dict(self.a, op="start", priority="current"))["token"]
            self.wait_for(web.listening.acoustic, self.a, token)
            measure.assert_not_called()
        self.assertEqual(before, self.db.query("SELECT result FROM dry_jobs WHERE run=?", self.a["run"]))
        (self.dry.home / self.a["job"] / "output.mp3").write_bytes(b"replaced")
        post(query, 400)
        self.assertFalse(self.dry.renderer.mock_calls)
        self.assertFalse(self.dry.analyzer.mock_calls)


    def test_unavailable_coverage(self):
        row = Mock(timelines={}, dsp={"f0_median_hz": 0, "metallic_peak_ratio_p85": 0})
        parts = analysis.timeline_snapshot(row, 1600)["parts"]
        for item in parts.values():
            self.assertEqual(item["coverage"], "unavailable")
        row.dsp["f0_median_hz"] = 200
        self.assertEqual(analysis.timeline_snapshot(row, 16000)["parts"]["pitch_glitches"]["coverage"], "complete")

    def test_shared_error(self):
        queue = self.service.acoustic
        ready, resume = threading.Event(), threading.Event()
        def compute(data, track):
            if track == "dry":
                ready.set()
                resume.wait(3)
                raise ValueError("无有效帧")
            return dict(track=track, step=20, pitch=[None], level=[-3], duration=20)
        with patch("vc_eval.workbench.listening.acoustic_jobs.measure", side_effect=compute) as calc, self.assertLogs(level="WARNING"):
            first = queue.start(self.a, "current")
            self.assertTrue(ready.wait(3))
            second = queue.start(self.b, "batch")
            resume.set()
            a = self.wait_for(queue, self.a, first, "failed")
            b = self.wait_for(queue, self.b, second, "failed")
            self.assertEqual(a["errors"], b["errors"])
            self.assertEqual(calc.call_count, 2)


    def test_shared_publication_error(self):
        queue = self.service.acoustic
        ready, resume = threading.Event(), threading.Event()
        write = queue.cache.put
        def publish(key, frames):
            if frames["track"] == "dry" and not ready.is_set():
                ready.set()
                resume.wait(3)
                raise OSError("write failed")
            write(key, frames)
        def compute(data, track):
            return dict(track=track, step=20, pitch=[None], level=[-3], duration=20)
        with patch.object(queue.cache, "put", publish), self.assertLogs(level="WARNING"), patch(
            "vc_eval.workbench.listening.acoustic_jobs.measure", side_effect=compute
        ) as calc:
            first = queue.start(self.a, "current")
            self.assertTrue(ready.wait(3))
            second = queue.start(self.b, "batch")
            resume.set()
            for row, token in ((self.a, first), (self.b, second)):
                state = self.wait_for(queue, row, token, "failed")
                self.assertEqual(list(state["errors"]), ["dry"])
            self.assertEqual(calc.call_count, 2)
            self.wait_for(queue, self.a, queue.start(self.a, "current"))
            self.assertEqual(calc.call_count, 3)
