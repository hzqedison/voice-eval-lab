import io
import time
import base64
from types import SimpleNamespace
import json
import unittest
from unittest.mock import patch

import numpy as np
import soundfile as sf

from vc_eval.ai_judge.protocol import prepare, parse, score, prompt, Invalid
from vc_eval.ai_judge.providers.antigravity_acp import ACP, collect, exchange, trial_directory


class CoreTests(unittest.TestCase):
    def test_cleanup_keeps_success(self):
        with (patch("tempfile.TemporaryDirectory") as factory, patch("time.sleep"),
              patch("shutil.which", return_value="agy"), patch("subprocess.Popen"),
              patch("vc_eval.ai_judge.providers.antigravity_acp.exchange",return_value="ok") as send,
              self.assertLogs("vc_eval.ai_judge.providers.antigravity_acp",level="WARNING")):
            factory.return_value.cleanup.side_effect = OSError("busy")
            self.assertEqual(ACP("agy","model",True).judge("single",[b"x"]), "ok")
            send.assert_called_once()

    def test_busy_directory_does_not_repeat_trial(self):
        with patch("tempfile.TemporaryDirectory") as factory:
            cleanup = factory.return_value.cleanup
            cleanup.side_effect = [PermissionError(), None]
            with trial_directory() as folder:
                self.assertEqual(folder, factory.return_value.name)
            self.assertEqual(cleanup.call_count, 2)

    def test_prepare(self):
        f = io.BytesIO()
        sf.write(f, np.sin(np.arange(3200)) * 0.3, 16000, format="WAV")
        f.seek(0)
        data = prepare(f, "matched")
        self.assertTrue(data.startswith(b"RIFF"))
        self.assertNotIn(b"LIST", data)
        self.assertLess(np.max(np.abs(sf.read(io.BytesIO(data))[0])), 0.9)

    def test_scales(self):
        d = dict.fromkeys([f"D{i}" for i in range(1, 9)])
        d.update(D1=5, D2=1)
        self.assertEqual(score(d), (57.14, 35))
        obj = dict(status="heard", scores=d, reason="D5 无法评分。", defects=[])
        self.assertEqual(parse("single", json.dumps(obj), 4)["scores"], d)
        for bad in (True, 3.25, 6, "4"):
            d["D1"] = bad
            with self.assertRaises(Invalid):
                parse("single", json.dumps(obj), 4)
        for result in ("NO_AUDIO", "{}", "[]", '{"choice":"A"}'):
            with self.assertRaises(Invalid):
                parse("pair", result, 3)

    def test_reference(self):
        self.assertIn("R2", prompt("target"))
        with self.assertRaises(Invalid):
            parse("source", '{"status":"heard","scores":{"R2":5},"reason":"ok","defects":[]}', 2)

    def test_no_external(self):
        with patch("subprocess.Popen") as p:
            with self.assertRaises(PermissionError):
                ACP("agy", "mock").judge("single", [b"x"])
            p.assert_not_called()

    def test_boundaries(self):
        with self.assertRaises(PermissionError):
            ACP("agy", "fake", "false").judge("single", [b"x"])
        with self.assertRaises(Invalid):
            parse("pair", '{"status":"heard","choice":"A","choice":"B","reason":"ok"}', 2)
        with self.assertRaises(Invalid):
            parse("pair", '{"status":"heard","choice":"A","reason":"NO_AUDIO"}', 2)
        with self.assertRaises(Invalid):
            parse("pair", '{"status":"heard","choice":"A","reason":"无法听到音频，拒绝评分。"}', 2)
        for reason in ("听不到音频", "无法访问音频", "无法播放音频文件，无法评分。", "没有收到音频文件。", "我没有收到附件，不能进行评价。"):
            with self.assertRaises(Invalid):
                parse("pair", json.dumps(dict(status="heard", choice="A", reason=reason)), 2)
        partial = dict(
            status="heard",
            scores={f"D{i}": 4 if i != 5 else None for i in range(1, 9)},
            reason="无法听到音频中的呼吸声，D5 留空。",
            defects=[],
        )
        self.assertEqual(score(parse("single", json.dumps(partial), 2)["scores"]), (75, 90))
        with self.assertRaises(Invalid):
            collect(
                dict(
                    method="session/update",
                    params=dict(
                        sessionId="s",
                        update=dict(
                            sessionUpdate="agent_message_chunk", content=dict(type="text", text=42)
                        ),
                    ),
                ),
                "s",
                [],
            )
        f = io.BytesIO()
        sf.write(f, np.zeros(16000), 16000, format="WAV")
        with self.assertRaises(Invalid):
            prepare(io.BytesIO(f.getvalue()), "raw")

    def test_session(self):
        f = io.BytesIO()
        sf.write(f, np.sin(np.arange(16000)), 16000, format="WAV")
        audio = f.getvalue() + b"LIST-INAM-private"

        def reply(i, result):
            return dict(id=i, result=result)

        chunk = dict(
            method="session/update",
            params=dict(
                sessionId="s",
                update=dict(
                    sessionUpdate="agent_message_chunk",
                    content=dict(type="text", text='{"status":"heard","choice":"tie","reason":"ok"}'),
                ),
            ),
        )

        def run(inputs, cap=True, early=False, timeout=10):
            events = [
                reply(1, dict(agentCapabilities=dict(promptCapabilities=dict(audio=cap)))),
                reply(
                    2,
                    dict(
                        sessionId="s",
                        models=dict(currentModelId="m", availableModels=[dict(modelId="x")]),
                    ),
                ),
                *([chunk, reply(3, {})] if early else [chunk]),
                reply(4, dict(stopReason="end_turn")),
            ]
            import threading

            sent = threading.Event()

            class Pipe(io.BytesIO):
                def flush(self):
                    if b"session/prompt" in self.getvalue():
                        sent.set()

            def stream():
                for event in events:
                    if event is chunk and not early:
                        sent.wait(1)
                    yield json.dumps(event)

            p = SimpleNamespace(stdin=Pipe(), stdout=stream())
            result = exchange(p, ".", "x" if early else "m", "pair", inputs, time.monotonic() + timeout)
            last = json.loads(p.stdin.getvalue().splitlines()[-1])
            self.assertNotIn(b"private", base64.b64decode(last["params"]["prompt"][-1]["data"]))
            return result

        self.assertEqual(run([audio] * 2)["choice"], "tie")
        for inputs, opts in [
            ([b"", audio], {}),
            ([audio] * 2, dict(cap="false")),
            ([audio] * 2, dict(early=True)),
        ]:
            with self.assertRaises(Invalid):
                run(inputs, **opts)
        with self.assertRaises(TimeoutError):
            run([audio] * 2, timeout=-1)

    def test_events(self):
        pieces = []
        for part in ["12", "3"]:
            collect(
                {
                    "method": "session/update",
                    "params": {
                        "sessionId": "abc",
                        "update": {
                            "sessionUpdate": "agent_message_chunk",
                            "content": {"type": "text", "text": part},
                        },
                    },
                },
                "abc",
                pieces,
            )
        self.assertEqual("".join(pieces), "123")
        for event in (
            {"id": 1, "method": "session/request_permission"},
            {
                "method": "session/update",
                "params": {"sessionId": "abc", "update": {"sessionUpdate": "tool_call"}},
            },
        ):
            with self.assertRaises(Invalid):
                collect(event, "abc", pieces)
