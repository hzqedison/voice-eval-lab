"""Offline fixtures for synchronized playback and the local HTTP boundary."""
import io
import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import Mock

import numpy as np
import soundfile as sf

from vc_eval.workbench.dry import DryRuns
from vc_eval.workbench.store import Store, digest, encode, uid
from vc_eval.workbench.listening.service import Listening


def sound(seconds=3, mp3=False, stereo=False):
    t = np.arange(int(seconds * 48000)) / 48000
    x = 0.25 * np.sin(2 * np.pi * 233 * t) * (0.51 + 0.49 * np.sin(2 * t + 1.7 * t**2))
    f = io.BytesIO()
    sf.write(f, np.column_stack([x, x]) if stereo else x, 48000, format="MP3" if mp3 else "WAV")
    return f.getvalue()


def seed(dry, seconds=3, count=1):
    rid, data, output = uid(), sound(seconds), sound(seconds, True)
    cfg = dict(scene="singing", engine="fixture-engine", calibrate=True, folder="test",
               pitch=False, dns=False)
    keys = []
    with dry.db.conn as conn:
        conn.execute("INSERT INTO dry_runs VALUES(?,?,?,?)", (rid, "合成实验", 1, encode(cfg)))
        for i in range(count):
            j = uid()
            folder = dry.home / j
            folder.mkdir()
            (folder / "dry.wav").write_bytes(data)
            (folder / "output.mp3").write_bytes(output)
            spec = dict(source=f"test/{i:03}.wav", voice=str(i % 2), title=f"音色 {i % 2}")
            result = dict(dry_sha=digest(data), output_sha=digest(output), seconds=seconds,
                          length=seconds, metrics={"chunk_click_count": i % 3})
            conn.execute("INSERT INTO dry_jobs VALUES(?,?,?,?,?,?,?)",
                         (j, rid, encode(spec), "partial" if i == 0 else "done",
                          encode(result), None, None))
            keys.append(dict(run=rid, job=j, dry_sha=digest(data), output_sha=digest(output)))
    return keys


class ListeningTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        root = Path(tmp.name)
        (root / "inputs").mkdir()
        self.db = Store(root / "work", root / "inputs")
        self.addCleanup(self.db.close)
        self.dry = DryRuns(self.db, Mock(), Mock())
        self.a, self.b = seed(self.dry)[0], seed(self.dry)[0]
        self.service = Listening(self.dry)
        self.addCleanup(self.service.close)

    def test_verified_pair(self):
        a = self.a
        self.assertEqual([digest(x) for x in self.service.pair(a)], [a["dry_sha"], a["output_sha"]])
        for invalid in [dict(a, run=self.b["run"]), dict(a, dry_sha="f" * 64),
                        dict(a, job="../other")]:
            with self.assertRaises(ValueError):
                self.service.pair(invalid)
        with self.assertRaises(ValueError):
            self.dry.audio(a["job"], "other", a["dry_sha"])
        target = self.dry.home / a["job"] / "output.mp3"
        target.write_bytes(b"changed")
        with self.assertRaises(ValueError):
            self.service.pair(a)
        target.unlink()
        with self.assertRaises((ValueError, OSError)):
            self.service.pair(a)

    def test_state(self):
        a = self.a
        read = dict(run=a["run"], op="read")
        bookmark = dict(track="output", ms=1100, played=True, dry_sha=a["dry_sha"],
                        output_sha=a["output_sha"])
        payload = dict(current=a["job"], positions={a["job"]: bookmark}, order=[a["job"]],
                       filters={"group": "voice"})
        save = dict(read, op="save", payload=payload, revision=0)
        self.assertEqual(self.service.state(read)["revision"], 0)
        for bad in [dict(payload, order=[a["job"]] * 2), dict(payload, current=self.b["job"]),
                    dict(payload, filters=dict(query="x" * 100000)),
                    dict(payload, positions={a["job"]: dict(bookmark, ms=30000)})]:
            with self.assertRaises(ValueError):
                self.service.state(dict(save, payload=bad))
        self.assertEqual(self.service.state(save)["revision"], 1)
        self.assertTrue(self.service.state(save)["conflict"])
        other = Listening(self.dry)
        self.addCleanup(other.close)
        self.assertEqual(other.state(read)["payload"], payload)
        self.assertEqual(other.state(dict(read, run=self.b["run"]))["payload"], {})
        with self.db.conn as db:
            db.execute("UPDATE dry_jobs SET result=NULL WHERE id=?", (a["job"],))
        self.assertEqual(other.state(read)["payload"]["positions"], {})

    def test_retry_neighbor_and_final_write(self):
        a, b = seed(self.dry, count=2)
        pos = dict(track="output", ms=1000, played=True, dry_sha=a["dry_sha"],
                   output_sha=a["output_sha"])
        payload = dict(current=b["job"], positions={b["job"]:pos}, filters={},
                       order=[a["job"], b["job"]])
        req = dict(run=a["run"], op="save", revision=0, payload=payload)
        self.dry.retry(a["run"])
        first = uid()
        self.assertEqual(self.service.state(dict(req, write=first))["revision"], 1)
        pos["ms"] = 2000
        self.assertTrue(self.service.state(dict(req, replaces=uid()))["conflict"])
        self.assertEqual(self.service.state(dict(req, replaces=first))["revision"], 2)
        read = dict(op="read", run=a["run"])
        self.assertEqual(self.service.state(read)["payload"], payload)
        self.assertTrue(self.service.state(dict(req, replaces=first))["conflict"])
        # If the final snapshot arrives first, the older in-flight write loses.
        req["revision"] = 2
        self.assertEqual(self.service.state(dict(req, replaces=uid()))["revision"], 3)
        self.assertTrue(self.service.state(dict(req, write=first))["conflict"])
        with self.assertRaises(ValueError):
            self.service.state(dict(req, revision=3, payload=dict(payload, current=a["job"],
                               positions={a["job"]:pos})))

    def test_local_substitution(self):
        from vc_eval.workbench.listening.analysis import analyze
        for seed_id, floor in [(47, .015), (47, .05), (51, .05), (51, .015)]:
            with self.subTest(seed=seed_id, floor=floor):
                self.check_substitution(analyze, seed_id, floor)

    def check_substitution(self, analyze, seed_id, floor):
        rng = np.random.default_rng(seed_id)
        amp = np.repeat(rng.uniform(floor, .9, 500), 960)
        def audio(x, kind):
            f = io.BytesIO()
            sf.write(f, np.sin(np.arange(len(x))*2*np.pi*250/48000)*x, 48000, format=kind)
            return f.getvalue()
        dry = audio(amp, "WAV")
        for shift in (True, False):
            other = amp.copy()
            other[192000:288000] = (amp[172800:268800] if shift else
                                    np.repeat(rng.uniform(floor, .9, 100), 960))
            pair = dry, audio(other, "MP3")
            for part in ("base", "dynamic"):
                m = analyze(pair, part)["mapping"]
                self.assertTrue(m["segments"])
                for seg in m["segments"]:
                    if not shift:
                        self.assertFalse(seg[0][0] < 5700 and seg[-1][0] > 4300,
                                         (part, seg[0], seg[-1]))
                    if seg[0][0] <= 5000 <= seg[-1][0]:
                        u, v = min(seg, key=lambda p: abs(p[0]-5000))
                        self.assertTrue(shift and part == "dynamic" and abs(u-v-400) <= 50,
                                        (shift, part, u, v))

    def test_peaks(self):
        from vc_eval.workbench.listening.analysis import decode, peaks
        x = np.zeros(71003, dtype=np.float32)
        x[-1] = -1
        for level in peaks(x, 1000)["levels"]:
            self.assertEqual(level["values"][-2], -127)
        for mp3 in (True, False):
            self.assertTrue(decode(sound(.2, mp3, mp3), mp3)[0].size)
        for bad in [b"bad", sound(.1, True), b"x" * (64 * 1024**2 + 1)]:
            with self.assertRaises(ValueError):
                decode(bad, False)

    def test_offsets(self):
        from vc_eval.workbench.listening.alignment import mapping
        rng = np.random.default_rng(15)
        x = np.repeat(rng.uniform(.01, .9, 600), 160)
        y = np.r_[np.zeros(2880), x]
        for a, b, offset in [(x, y, -180), (y, x, 180), (x, x[:-2880], 0)]:
            m = mapping(a, b)
            self.assertLessEqual(abs(m["offset"] - offset), 20)
        for bad in [x[:80], np.zeros_like(x), np.tile(x[:3200], 30), x[::-1]]:
            self.assertFalse(mapping(bad, x if bad is not x else bad)["segments"])
        repeated = np.tile(x[:3200], 30)
        self.assertFalse(mapping(repeated, repeated)["segments"])

    def test_warp(self):
        from vc_eval.workbench.listening.alignment import mapping
        rng = np.random.default_rng(47)
        x = np.repeat(rng.uniform(.015, .9, 500), 320)
        y = x.copy()
        y[64000:96000] = np.interp(np.linspace(64000, 94720, 32000), np.arange(len(x)), x)
        mapped = mapping(x, y, True)
        self.assertTrue(mapped["segments"], mapped)
        points = [p for seg in mapped["segments"] for p in seg]
        self.assertTrue((np.diff(points, axis=0) > 0).all())
        u, v = min(points, key=lambda p: abs(p[0] - 5500))
        self.assertLessEqual(abs(u-5500), 50)
        self.assertLessEqual(abs(v-5440), 50)
        y[64000:96000] = 0
        self.assertFalse(any(seg[0][0] < 5000 < seg[-1][0] for seg in mapping(x, y, True)["segments"]))

    def test_levels(self):
        from vc_eval.workbench.listening.levels import measure, active_level
        from unittest.mock import patch
        import shutil
        x = np.sin(np.arange(48000) * .053) * .3
        self.assertIsNone(active_level(x, x * 0, 0))
        pair = active_level(x, x * .5, 0)
        self.assertAlmostEqual(pair[0] - pair[1], 6.02, places=1)
        if shutil.which("ffmpeg"):
            a = measure(x, 48000)
            b = measure(x * .5, 48000)
            self.assertAlmostEqual(a["lufs"] - b["lufs"], 6.02, delta=.2)
            self.assertAlmostEqual(a["peak"], -10.46, delta=.2)
        with patch("shutil.which", return_value=None), self.assertRaises(ValueError):
            measure(x, 48000)

    def test_cache(self):
        import threading
        from unittest.mock import patch
        req = dict(self.a, part="base")
        gate = threading.Event()
        with patch("vc_eval.workbench.listening.service.analyze",
                   side_effect=lambda *args: (gate.wait(2), dict(ok=True))[1]) as mock:
            self.assertEqual(self.service.analysis(req)["state"], "pending")
            self.service.analysis(req)
            gate.set()
            next(iter(self.service.pending.values())).result(timeout=3)
            self.assertEqual(self.service.analysis(req)["state"], "ready")
            self.assertEqual(mock.call_count, 1)
            self.assertEqual(self.service.analysis(dict(req, part="dynamic"))["state"], "pending")
            self.service.version += "-changed"
            self.assertEqual(self.service.analysis(req)["state"], "pending")
            self.service.version = self.service.version.removesuffix("-changed")
            (self.dry.home / req["job"] / "dry.wav").write_bytes(b"changed")
            with self.assertRaises(ValueError):
                self.service.analysis(req)

    def test_changed_pair_during_analysis(self):
        from unittest.mock import patch
        req = dict(self.a, part="base")
        # Failure in the worker must not turn a changed file into a harmless analysis error.
        with patch.object(self.service, "_compute", side_effect=ValueError("音频已变更")):
            self.service.analysis(req)
            with self.assertRaises(ValueError):
                next(iter(self.service.pending.values())).result(timeout=3)
            (self.dry.home / req["job"] / "output.mp3").write_bytes(b"changed")
            with self.assertRaisesRegex(ValueError, "音频已变更"):
                self.service.analysis(req)

    def test_retry_and_timeout(self):
        from unittest.mock import patch
        req = dict(self.a, part="dynamic")
        with patch("vc_eval.workbench.listening.service.analyze",
                   side_effect=[ValueError("超时"), {"ok": True}]):
            self.service.analysis(req)
            with self.assertRaises(ValueError):
                next(iter(self.service.pending.values())).result(timeout=3)
            self.assertEqual(self.service.analysis(req)["state"], "unavailable")
            self.assertEqual(self.service.analysis(req)["state"], "pending")
            next(iter(self.service.pending.values())).result(timeout=3)
            self.assertEqual(self.service.analysis(req)["state"], "ready")
        from vc_eval.workbench.listening.alignment import mapping
        x = np.repeat(np.random.default_rng(17).uniform(.01, .9, 500), 320)
        with patch("vc_eval.workbench.listening.alignment.time.monotonic", side_effect=[0, 10]):
            self.assertIn("超时", mapping(x, x, True)["reason"])

    def test_preview(self):
        from vc_eval.workbench.listening.analysis import decode
        original = self.service.pair(self.a)[1]
        expected, rate = decode(original, True)
        preview = self.service.preview(self.a)
        self.assertEqual(preview[:4], b"RIFF")
        actual, sr = decode(preview, False)
        self.assertEqual(rate, sr)
        np.testing.assert_array_equal(actual, expected)
        self.assertEqual(original, self.service.pair(self.a)[1])
        for bad in [dict(self.a, path="x"), dict(self.a, run=self.b["run"]),
                    dict(self.a, dry_sha="f"*64)]:
            with self.assertRaises(ValueError):
                self.service.preview(bad)
        (self.dry.home/self.a["job"]/"output.mp3").write_bytes(b"replacement")
        with self.assertRaises(ValueError):
            self.service.preview(self.a)

    def test_http(self):
        from vc_eval.workbench.server import serve
        import threading
        import http.client
        web = serve(self.db, 0, self.dry)
        self.addCleanup(web.server_close)
        threading.Thread(target=web.serve_forever, daemon=True).start()
        self.addCleanup(web.shutdown)
        conn = http.client.HTTPConnection("127.0.0.1", web.server_port, timeout=4)
        self.addCleanup(conn.close)
        def post(body, extra=None, endpoint="analysis"):
            headers = {"X-Workbench": "1", "Content-Type": "application/json", **(extra or {})}
            conn.request("POST", "/api/listening/" + endpoint, json.dumps(body), headers)
            res = conn.getresponse()
            res.read()
            return res.status
        body = dict(self.a, part="base")
        for h in [{"Origin": "https://invalid.example"}, {"X-Workbench": "0"}]:
            self.assertEqual(post(body, h), 403)
        for invalid in [dict(body, path="x"), dict(body, part="other"), dict(body, run=self.b["run"]),
                        dict(body, output_sha="old")]:
            self.assertEqual(post(invalid), 400)
        self.assertEqual(post(self.a, endpoint="preview"), 200)
        self.assertEqual(post(body, endpoint="preview"), 400)
        self.assertEqual(post(self.a, {"X-Workbench": "0"}, endpoint="preview"), 403)
        self.assertEqual(post(body), 200)
        self.assertEqual(post(dict(run=self.a["run"], op="read"), endpoint="state"), 200)
