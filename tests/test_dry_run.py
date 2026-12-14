import hashlib
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from vc_eval.workbench.rendering import Renderer
from vc_eval.workbench.store import Store


class DryTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name)
        self.sources = self.root / "source"
        self.sources.mkdir()
        self.clip = self.sources / "红豆.m4a"
        self.clip.write_bytes(b"test")
        self.renderer = Renderer(self.root, self.sources)

    def test_scan(self):
        (self.sources / "红豆.wav").write_bytes(b"test2")
        (self.sources / "log.txt").write_text("x")
        scan = self.renderer.scan("")
        self.assertEqual(len(scan["files"]), 2)
        self.assertEqual(len(scan["ignored"]), 1)
        self.assertEqual(scan, self.renderer.scan(str(self.sources)))
        for path in ["..", str(self.root), "../source", "wrong"]:
            with self.assertRaises(ValueError):
                self.renderer.scan(path)

    def test_large_parent_still_navigable(self):
        sub = self.sources / "origin"
        sub.mkdir()
        (sub / "sample.wav").write_bytes(b"test")
        # Put the only subdirectory beyond the original scan limit.
        with patch.object(Path, "iterdir", return_value=iter([self.clip] * 1000 + [sub])):
            scan = self.renderer.scan(".")
        self.assertTrue(scan["oversized"])
        self.assertEqual(scan["folders"], ["origin"])
        self.assertEqual(scan["files"], [])
        self.assertEqual(self.renderer.scan("origin")["files"], ["sample.wav"])

    def test_changed_input(self):
        sha = hashlib.sha256(self.clip.read_bytes()).hexdigest()
        self.clip.write_bytes(b"edited")
        with self.assertRaisesRegex(ValueError, "变更"):
            self.renderer.source(self.clip.name, sha)

    def make_runs(self):
        from types import SimpleNamespace
        from vc_eval.workbench.dry import DryRuns

        self.db = Store(self.root / "home", self.sources)
        self.addCleanup(self.db.close)
        self.analyzer = SimpleNamespace(identity={"code": "test"})
        self.renderer.voices = lambda: ({"v1": "甲", "v2": "乙"}, {})
        self.renderer.preset = lambda path, scene: path.name.encode()
        self.renderer.engine = lambda: "engine"
        self.renderer.resources = lambda *args: {"test": "hash"}
        self.runs = DryRuns(self.db, self.renderer, self.analyzer)
        self.body = dict(scene="singing", name="测试", voices=["v1"], engine="engine",
                         files=[self.clip.name], folder=".", pitch=True, dns=False, calibrate=True)

    def test_validation(self):
        self.make_runs()
        for changed in (dict(files=["missing"]), dict(files=["../x"]), dict(voices=["bad"]),
                        dict(voices=["v1", "v1"]), dict(engine="changed"), dict(scene="speech"),
                        dict(calibrate=1), dict(pitch="false"), dict(folder="..")):
            with self.assertRaises(ValueError):
                self.runs.create({**self.body, **changed})
        self.assertEqual(self.runs.history(), [])

    @patch("vc_eval.workbench.dry.analyze", return_value=({"sing_rpa_50c": 50}, []))
    def test_pair_retry_resume(self, analyze):
        from vc_eval.workbench.dry import DryRuns
        self.make_runs()
        (self.sources / "红豆.wav").write_bytes(b"test")
        self.body.update(files=[self.clip.name, "红豆.wav"], voices=["v1", "v2"])
        rid = self.runs.create(self.body)["id"]
        result = (b"dry", b"audio", 71.3, 71.1)
        with patch.object(self.renderer, "render", side_effect=[result, ValueError("失败"), result, result, result]) as render:
            self.assertTrue(self.runs.tick())
            self.db.conn.execute("UPDATE dry_jobs SET state='rendering' WHERE state='pending'")
            self.runs = DryRuns(self.db, self.renderer, self.analyzer)
            while self.runs.tick():
                pass
            self.assertEqual(self.runs.history()[0]["failed"], 1)
            self.runs.retry(rid)
            self.assertTrue(self.runs.tick())
            self.assertFalse(self.runs.tick())
            self.assertEqual(render.call_count, 5)
        self.assertEqual(analyze.call_count, 4)
        jobs = self.runs.detail(rid)["jobs"]
        self.assertEqual(len({(j["spec"]["source"], j["spec"]["voice"]) for j in jobs}), 4)
        self.assertTrue(all(j["state"] == "done" for j in jobs))
        jid = jobs[0]["id"]
        sha = jobs[0]["result"]["output_sha"]
        with self.assertRaisesRegex(ValueError, "过期"):
            self.runs.audio(jid, "output", "old")
        self.assertEqual(self.runs.audio(jid, "output", sha), b"audio")
        (self.runs.home / jid / "output.mp3").write_bytes(b"changed")
        with self.assertRaises(ValueError):
            self.runs.audio(jid, "output", sha)

    @patch("vc_eval.ai_judge.providers.antigravity_acp.ACP.judge")
    @patch("vc_eval.ai_judge.protocol.prepare", return_value=b"stripped")
    @patch("vc_eval.workbench.dry.analyze", return_value=({}, ["模型缺失"]))
    def test_ai_consent(self, analyze, prepare, judge):
        from vc_eval.workbench.dry import MODEL
        self.make_runs()
        rid = self.runs.create(self.body)["id"]
        with patch.object(self.renderer, "render", return_value=(b"private", b"output", 12, 12)):
            self.runs.tick()
        self.runs.agy = "fake"
        checker = patch("vc_eval.workbench.dry.check_output", return_value=12)
        checker.start()
        self.addCleanup(checker.stop)
        job = self.runs.detail(rid)["jobs"][0]
        self.assertEqual(job["state"], "partial")
        body = dict(job=job["id"], sha=job["result"]["output_sha"], model=MODEL, allow_upload=True)
        for change in (dict(allow_upload=False), dict(allow_upload=1), dict(model="other"), dict(sha="bad")):
            with self.assertRaises(ValueError):
                self.runs.listen({**body, **change})
        judge.assert_not_called()
        judge.return_value = dict(scores={"D1": 4}, reason="test", model=MODEL)
        self.assertEqual(self.runs.listen(body)["value"], 75)
        self.assertEqual(prepare.call_args.args[0].getvalue(), b"output")
        judge.assert_called_once_with("single", [b"stripped"])
        with self.assertRaises(ValueError):
            self.runs.listen(body)
        self.runs.retry(rid)
        with patch.object(self.renderer, "render") as render:
            analyze.side_effect = ValueError("fail")
            self.assertTrue(self.runs.tick())
            render.assert_not_called()
        retried = self.runs.detail(rid)["jobs"][0]
        self.assertEqual(retried["result"], job["result"])
        self.assertEqual(retried["ai"]["value"], 75)

    def test_render_selection_and_missing_output(self):
        from types import SimpleNamespace
        from vc_eval.workbench.store import digest
        self.make_runs()
        rid = self.runs.create(self.body)["id"]
        run = self.runs.detail(rid)
        job = run["jobs"][0]["spec"]
        self.renderer.ffmpeg = "fake"
        def execute(args, **kw):
            if args[0] == "fake":
                Path(args[-1]).write_bytes(b"dry")
                return SimpleNamespace(returncode=0)
            self.assertEqual((Path(args[-1]) / "preset.yaml").read_bytes(), b"v1")
            for n in ("3_HighQuality_F0_Mode3_", "2_RealtimeDefault_F0_Mode2_"):
                (Path(args[-1]) / (n + "dry.mp3")).write_bytes(n.encode())
            return SimpleNamespace(returncode=0, stdout="离线A/B渲染完成] req=3001 离线A/B渲染完成] req=3002 ".encode())
        self.assertEqual(job["preset_sha"], digest(b"v1"))
        with patch("vc_eval.workbench.rendering.subprocess.run", side_effect=execute), patch(
                "vc_eval.workbench.rendering.audio_check", return_value=25):
            for mode, prefix in ((True, b"3_"), (False, b"2_")):
                result = self.renderer.render({**run["config"], "calibrate": mode}, job, self.root)
                self.assertTrue(result[1].startswith(prefix))
        self.assertFalse(list(self.root.glob("tmp*")))
        with patch("vc_eval.workbench.rendering.subprocess.run", return_value=SimpleNamespace(returncode=1)):
            with self.assertRaisesRegex(ValueError, "FFmpeg"):
                self.renderer.render(run["config"], job, self.root)

    def test_invalid_audio_and_limit(self):
        import io
        import numpy as np
        import soundfile as sf
        from vc_eval.workbench.rendering import audio_check

        for n in (48000, 120*48000+1):
            buf = io.BytesIO()
            x = np.zeros(n, dtype="float32")
            if n > 48000:
                x[0] = 0.25
            sf.write(buf, x, 48000, format="WAV")
            with self.assertRaises(ValueError):
                audio_check(buf.getvalue())

    def test_encoded_output_and_short_duration(self):
        import io
        import numpy as np
        import soundfile as sf
        from vc_eval.workbench.rendering import check_output
        from vc_eval.workbench.store import digest

        def tone(fmt, rate, seconds, channels):
            buf = io.BytesIO()
            x = np.sin(np.arange(int(rate * seconds)) * 440 * 2 * np.pi / rate) * 0.2
            sf.write(buf, np.tile(x[:, None], (1, channels)), rate, format=fmt)
            return buf.getvalue()

        dry = tone("WAV", 48000, 1, 1)
        with self.assertRaisesRegex(ValueError, "相同"):
            check_output(dry, 1, digest(dry), "other")
        with self.assertRaisesRegex(ValueError, "MP3"):
            check_output(dry, 1, "other", "source")
        if "MP3" not in sf.available_formats():
            self.skipTest("MP3 encoding unavailable")
        for rate, channels in ((44100, 2), (48000, 1)):
            output = tone("MP3", rate, 1, channels)
            with self.assertRaisesRegex(ValueError, "相同"):
                check_output(output, 1, digest(dry), digest(output))
            self.assertAlmostEqual(check_output(output, 1, digest(dry), "source"), 1, delta=0.08)
        with self.assertRaisesRegex(ValueError, "时长"):
            check_output(tone("MP3", 44100, .1, 2), 1, digest(dry), "source")

    def test_preserve_partial_metrics_and_provenance(self):
        from vc_eval.workbench.dry import merge_metrics
        prior = dict(metrics=dict(rms_db=-10, sing_rpa_50c=None, model="unavailable"),
                     analysis="first")
        data, versions = merge_metrics(prior, dict(rms_db=-20, dns_ovr=4, model="sha"), "second")
        self.assertEqual(data, dict(rms_db=-10, sing_rpa_50c=None, dns_ovr=4, model="sha"))
        self.assertEqual(versions, dict(dsp="first", pitch="first", dns="second"))

    def test_source_mp3_never_sent(self):
        from vc_eval.workbench.dry import MODEL
        self.make_runs()
        self.runs.agy = "fake"
        self.clip = self.clip.with_suffix(".mp3")
        self.clip.write_bytes(b"source")
        self.body["files"] = [self.clip.name]
        rid = self.runs.create(self.body)["id"]
        with patch.object(self.renderer, "render", return_value=(b"dry", b"source", 10, 10)), patch(
                "vc_eval.workbench.dry.analyze", return_value=({}, ["missing"])):
            self.runs.tick()
        job = self.runs.detail(rid)["jobs"][0]
        with patch("vc_eval.ai_judge.providers.antigravity_acp.ACP.judge") as judge:
            with self.assertRaisesRegex(ValueError, "相同"):
                self.runs.listen(dict(job=job["id"], model=MODEL, allow_upload=True,sha=job["result"]["output_sha"]))
            judge.assert_not_called()
        self.runs.retry(rid)
        with patch("vc_eval.workbench.dry.analyze") as analyze, self.assertLogs(level="ERROR"):
            self.runs.tick()
            analyze.assert_not_called()

    def test_engine_failures(self):
        import subprocess
        from types import SimpleNamespace
        self.make_runs()
        run = self.runs.detail(self.runs.create(self.body)["id"])
        job = run["jobs"][0]["spec"]
        self.renderer.ffmpeg = "fake"

        def invoke(args, **kw):
            if args[0] == "fake":
                Path(args[-1]).write_bytes(b"dry")
                return SimpleNamespace(returncode=0)
            if failure == "timeout":
                raise subprocess.TimeoutExpired("mock", 1)
            if failure != "missing":
                (Path(args[-1]) / "3_HighQuality_F0_Mode3_dry.mp3").write_bytes(b"three")
            req = "3002" if failure == "marker" else "3001"
            return SimpleNamespace(returncode=int(failure == "exit"), stdout=f"离线A/B渲染完成] req={req} ".encode())

        with patch("vc_eval.workbench.rendering.subprocess.run", side_effect=invoke), patch(
                "vc_eval.workbench.rendering.audio_check", return_value=4):
            for failure in ["missing", "exit", "marker", "timeout"]:
                with self.assertRaises(subprocess.TimeoutExpired if failure == "timeout" else ValueError):
                    self.renderer.render(run["config"], job, self.root)
                self.assertFalse(list(self.root.glob("tmp*")))
            self.renderer.resources = lambda *args: {"test": "changed"}
            with self.assertRaisesRegex(ValueError, "模型"):
                self.renderer.render(run["config"], job, self.root)

    def test_preset_filter(self):
        import yaml
        d = self.root / "models/voices/test"
        (d / "assets").mkdir(parents=True)
        for f in ("spk_emb.enc", "register.enc"):
            (d / "assets" / f).write_bytes(b"asset")
        common = self.root / "models/common_models/mvc2"
        common.mkdir(parents=True)
        (common / "dit_base.enc").write_bytes(b"test")
        defaults = dict(enabled=True, model_encrypted=True, encoder="source/红豆.m4a",
                        pitch="source/红豆.m4a", vocoder="source/红豆.m4a",
                        assets_dir="models/voices/test/assets", vocoder_type="vocos",
                        dit="models/common_models/mvc2/dit_base_vanilla.enc")
        path = d / "mvc2_test_rt.yaml"
        for props in (dict(dit="custom.enc"),dict(master_hex="dummy"),dict(vocoder_type="wavehax")):
            path.write_text(yaml.safe_dump({"mvc2": {**defaults, **props}}), encoding="utf8")
            self.assertFalse(self.renderer.voices()[0])
        path.write_text(yaml.safe_dump({"mvc2":defaults}), encoding="utf8")
        for scene, expected in (("singing","sing"),("speech","speech")):
            preset = yaml.safe_load(self.renderer.preset(path,scene))["mvc2"]
            self.assertEqual(preset["mode"],expected)
            self.assertFalse(preset["dit_vanilla"])
        self.assertEqual(yaml.safe_load(path.read_bytes())["mvc2"], defaults)

    def test_no_external_replay(self):
        from vc_eval.workbench.dry import DryRuns, MODEL
        self.make_runs()
        rid = self.runs.create(self.body)["id"]
        with patch.object(self.renderer, "render", return_value=(b"dry", b"out", 71, 71)), patch(
                "vc_eval.workbench.dry.analyze", return_value=({}, [])):
            self.runs.tick()
        job = self.runs.detail(rid)["jobs"][0]
        self.db.conn.execute("UPDATE dry_jobs SET ai='running'")
        resumed = DryRuns(self.db, self.renderer, self.analyzer)
        self.assertIsNone(resumed.detail(rid)["jobs"][0]["ai"])
        resumed.agy = "fake"
        with patch("vc_eval.ai_judge.providers.antigravity_acp.ACP.judge") as judge:
            self.assertFalse(resumed.tick())
            with self.assertRaisesRegex(ValueError, "60 秒"):
                resumed.listen(dict(job=job["id"], model=MODEL, allow_upload=True,sha=job["result"]["output_sha"]))
            judge.assert_not_called()

    def test_dry_http_routes(self):
        import http.client
        import json
        import threading
        from vc_eval.workbench.server import serve

        self.make_runs()
        web = serve(self.db, 0, self.runs)
        thread = threading.Thread(target=web.serve_forever, daemon=True)
        thread.start()
        self.addCleanup(web.server_close)
        self.addCleanup(web.shutdown)
        conn = http.client.HTTPConnection(*web.server_address, timeout=5)
        self.addCleanup(conn.close)

        def post(route, body, status=200, extra=None):
            headers = {"Content-Type": "application/json", "X-Workbench": "1"}
            conn.request("POST", "/api/dry/" + route, json.dumps(body), {**headers, **(extra or {})})
            res = conn.getresponse()
            payload = res.read()
            self.assertEqual(res.status, status, payload)
            return payload if res.getheader("Content-Type").startswith("audio/") else json.loads(payload)

        post("create", self.body, 403, {"Origin": "https://example.org"})
        post("listen", {"job": "other"}, 400)
        post("scan", {"folder": ".."}, 400)
        self.assertEqual(post("scan", {"folder": "."})["files"], ["红豆.m4a"])
        self.assertEqual(post("options", {})["engine"], "engine")
        rid = post("create", self.body)
        self.assertEqual(post("history", {})[0]["total"], 1)
        with patch.object(self.renderer, "render", return_value=(b"dry", b"output", 10, 10)), patch(
                "vc_eval.workbench.dry.analyze", return_value=({}, [])):
            self.runs.tick()
        job = post("detail", rid)["jobs"][0]
        args = {"job": job["id"], "kind": "output", "sha": job["result"]["output_sha"]}
        self.assertEqual(post("audio", args), b"output")
        post("audio", {**args, "kind": "dry"}, 400)
        post("audio", {**args, "sha": "stale"}, 400)
        post("retry", rid, 400)

    def test_real_long_singing_analysis(self):
        import io
        import numpy as np
        import soundfile as sf
        from vc_eval.workbench.dry import analyze

        # Last 11s are the only voiced region. A 60s truncation would erase it.
        x = np.zeros(71 * 16000, dtype="float32")
        x[60 * 16000:] = 0.15 * np.sin(2 * np.pi * 220 * np.arange(11 * 16000) / 16000)
        buf = io.BytesIO()
        sf.write(buf, x, 16000, format="WAV")
        metrics, errors = analyze(None, {"dns": False, "pitch": True}, buf.getvalue(), buf.getvalue())
        self.assertFalse(errors)
        self.assertGreater(metrics["sing_rpa_50c"], 95)
