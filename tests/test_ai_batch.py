import json
import tempfile
import unittest
from pathlib import Path

import numpy as np
import soundfile as sf

from vc_eval.ai_judge.scheduler import plan, execute, digest
from vc_eval.ai_judge.report import summarize, export
from vc_eval.ai_judge.protocol import WEIGHTS


class Fake:
    model = "fake"
    calls = 0

    def judge(self, kind, audio):
        self.calls += 1
        if self.calls == 1:
            raise TimeoutError()
        if kind == "pair":
            return dict(status="heard", choice="tie", reason="same", model=self.model)
        return dict(
            scores=dict.fromkeys(WEIGHTS if kind == "single" else ["R1"], 4),
            reason="ok",
            status="heard",
            defects=[],
            model=self.model,
        )


class BatchTests(unittest.TestCase):
    def setUp(self):
        td = tempfile.TemporaryDirectory()
        self.addCleanup(td.cleanup)
        self.out = Path(td.name)
        self.files = {}
        for i, name in enumerate("abc"):
            path = self.out / (name + ".wav")
            sf.write(path, np.sin(np.arange(16000) * (i + 1)) * 0.3, 16000)
            self.files[name] = str(path)
        self.groups = [dict(id="g", scene="quiet", clips=self.files)]

    def test_modes(self):
        with self.assertRaises(ValueError):
            plan([dict(self.groups[0], scene=[])], "pairs", "raw", 2)
        for mode, count in [("single", 3), ("pairs", 3), ("both", 6), ("baseline", 5)]:
            rows = plan(self.groups, mode, "matched", 42)
            self.assertEqual(len(rows), count)
        key = digest(rows[0], "fake")
        self.assertNotEqual(key, digest(rows[0], "other"))
        self.assertNotEqual(key, digest(dict(rows[0], trial="other"), "fake"))

    def test_resume(self):
        self.groups[0]["source"] = self.files["a"]
        rows = plan(self.groups, "both", "raw", 42, controls=True)
        fake = Fake()
        (self.out / "PAUSE").touch()
        self.assertEqual(execute(rows, fake, self.out, workers=1), [])
        (self.out / "PAUSE").unlink()
        data = execute(rows, fake, self.out, workers=1)
        self.assertEqual(len(data), len(rows))
        self.assertEqual(fake.calls, len(rows) + 1)
        self.assertEqual(data, execute(rows, fake, self.out))
        self.assertEqual(fake.calls, len(rows) + 1)
        stats = summarize(data)
        self.assertEqual(stats["aa"]["hits"], 1)
        self.assertEqual(stats["reverse"]["hits"], 3)
        self.assertEqual(stats["repeat_mae"], 0)
        export(data, self.out)
        for ext in ("csv", "md", "json"):
            self.assertTrue((self.out / ("report." + ext)).exists())

    def test_cache_control_and_scene(self):
        rows = plan(self.groups, "both", "matched", 2, True)
        data = execute(rows, Fake(), self.out)
        for row in data:
            if row["control"] and row["kind"] == "pair":
                row["result"]["choice"] = "unknown"
        stats = summarize(data)
        self.assertEqual(stats["controls"]["unknown"], 5)
        self.assertEqual(stats["unknown"], 0)
        self.assertEqual(stats["scenes"]["quiet"]["tie"], 3)
        r = next(r for r in data if not r["control"] and r["kind"] == "pair")
        path = self.out / "cache" / (r["key"] + ".json")
        path.write_text(json.dumps(dict(r, labels=r["labels"][::-1])))
        again = execute(rows, Fake(), self.out)
        self.assertEqual(next(x for x in again if x["key"] == r["key"]), r)

    def test_failures(self):
        class Bad(Fake):
            def judge(self, *args):
                raise TimeoutError()

        data = execute(plan(self.groups, "pairs", "raw", 2), Bad(), self.out)
        self.assertTrue(all(r["error"] for r in data))
        self.assertEqual(summarize(data)["failed"], 3)

    def test_pack_after_recovery(self):
        import sys
        from unittest.mock import patch
        from scripts import ai_listen

        path = self.out / "manifest.json"
        path.write_text(json.dumps(self.groups))
        fake = Fake()
        args = [
            "listen",
            str(path),
            str(self.out),
            "--workers",
            "1",
            "--retries",
            "0",
            "--allow-upload",
            "--pages",
        ]
        with patch.object(sys, "argv", args), patch.object(ai_listen, "ACP", return_value=fake):
            self.assertEqual(ai_listen.main(), 1)
            self.assertFalse((self.out / "mapping.json").exists())
            self.assertEqual(ai_listen.main(), 0)
            self.assertTrue((self.out / "mapping.json").exists())
            self.assertEqual(fake.calls, 7)
