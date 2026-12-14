"""Deterministic dual-track fixtures. No user audio or remote provider."""
import io
import json
import tempfile
import unittest
from pathlib import Path

import numpy as np
import soundfile as sf

from vc_eval.ai_judge.risk import assess


def wav(x, sr=16000):
    buf = io.BytesIO()
    sf.write(buf, x, sr, format="WAV", subtype="PCM_16")
    return buf.getvalue()


def phrase(seed=7):
    rng = np.random.default_rng(seed)
    t = np.arange(64000) / 16000
    x = rng.normal(0, 0.0005, len(t))
    for start, end in [
        (0.51, 0.81),
        (1.07, 1.44),
        (1.61, 1.78),
        (2.13, 2.67),
        (3.16, 3.37),
        (3.48, 3.8),
    ]:
        sel = (t >= start) & (t < end)
        x[sel] += 0.2 * np.sin(2 * np.pi * 135 * t[sel]) * np.hanning(sel.sum()) ** 0.35
    return t, x


class RiskTests(unittest.TestCase):
    def test_events_and_time_mapping(self):
        t, x = phrase()
        y = x.copy()
        for lo, hi in [(0.21, 0.31), (1.47, 1.55)]:
            i = (t >= lo) & (t < hi)
            y[i] += 0.025 * np.sin(2 * np.pi * 4400 * t[i])
        i = (t >= 2.75) & (t < 2.82)
        y[i] += 0.022 * np.sin(2 * np.pi * 217 * t[i])
        for lag in [-6, 9]:
            delayed = np.roll(y, lag * 160)
            a = assess(wav(x), wav(delayed))
            self.assertEqual(a["status"], "review")
            self.assertAlmostEqual(a["offset_sec"], lag / 100, delta=0.01)
            for kind, center in [
                ("breath", 0.26),
                ("tail_burst", 1.51),
                ("extra_voicing", 2.78),
                ("rebound", 2.78),
            ]:
                self.assertTrue(
                    any(
                        e["kind"] == kind
                        and e["source_start"] <= center < e["source_end"]
                        and e["start"] <= center + lag / 100 < e["end"]
                        for e in a["events"]
                    ),
                    (kind, a),
                )

    def test_genuine_breath_weak_vowel_noise_and_one_bin_spike(self):
        t, x = phrase()
        i = (t >= 0.21) & (t < 0.33)
        x[i] += np.random.default_rng(54).normal(0, 0.021, i.sum())
        x += 0.012 * np.sin(2 * np.pi * 178 * t) * ((t > 2.75) & (t < 2.84))
        y = 0.4 * x
        y[4400:4410] += 0.15
        a = assess(wav(x), wav(y))
        self.assertEqual(a["status"], "clear", a)
        self.assertEqual(a["events"], [])

    def test_insufficient_reference_or_drift(self):
        t, x = phrase()
        wrong = np.random.default_rng(25).normal(0, 0.05, len(t))
        shift = np.r_[x[:32000], np.roll(x[32000:], 2400)]
        for a, b in [
            (None, wav(x)),
            (wav(x), wav(x, 8000)),
            (wav(x), wav(x[:2800])),
            (wav(x), wav(wrong)),
            (wav(x), wav(shift)),
            (wav(x), wav(x * 0)),
        ]:
            r = assess(a, b)
            self.assertEqual(r["status"], "unknown", r)
            self.assertTrue(r["reason"])
            self.assertIsNone(r["events"])

    def test_local_cli_and_report_isolation(self):
        from unittest.mock import patch
        from scripts.ai_listen import main
        from vc_eval.ai_judge.risk_report import export_risks
        from vc_eval.ai_judge.scheduler import plan, digest

        t, x = phrase()
        y = x.copy()
        y += 0.023 * np.sin(2 * np.pi * 189 * t) * ((t >= 2.76) & (t < 2.86))
        with tempfile.TemporaryDirectory() as td:
            d = Path(td)
            (d / "dry.wav").write_bytes(wav(x))
            (d / "wet.wav").write_bytes(wav(y))
            g = dict(id="case", clips={"=x": "wet.wav", "other": "dry.wav"}, local_source="dry.wav")
            manifest = d / "input.json"
            manifest.write_text(json.dumps([g]))
            out = d / "local"
            cmd = ["ai_listen", str(manifest), str(out), "--local-risk-only"]
            with patch("scripts.ai_listen.ACP") as client, patch("sys.argv", cmd):
                self.assertEqual(main(), 0)
                client.assert_not_called()
                with self.assertRaises(FileExistsError):
                    main()
            with patch("sys.argv", cmd + ["--allow-upload"]), self.assertRaises(SystemExit):
                main()
            report = json.loads((out / "risk.json").read_bytes())
            self.assertEqual([r["status"] for r in report], ["review", "clear"])
            self.assertIn("'=x", (out / "risk.csv").read_text("utf-8-sig"))
            event = report[0]["events"][0]
            for key in ("source_wav", "output_wav"):
                self.assertIn(event[key], (out / "risk.md").read_text("utf8"))
                self.assertGreater(sf.info(out / event[key]).frames, 1600)
            group = dict(g, clips={k: d / v for k, v in g["clips"].items()})
            before = plan([group], "pairs", "matched", 12, True)
            group["local_source"] = d / "dry.wav"
            after = plan([group], "pairs", "matched", 12, True)
            self.assertEqual(before, after)
            self.assertTrue(all(a["kind"] == "pair" for a in after))
            keys = [digest(a, "fake") for a in after]
            self.assertEqual(export_risks(after, [group], d / "pairs"), report)
            self.assertEqual(keys, [digest(a, "fake") for a in after])
            group["local_source"] = d / "missing.wav"
            unknown = export_risks(after, [group], d / "missing")
            self.assertTrue(all(a["reason"] == "invalid_source" for a in unknown))

    def test_local_change_cannot_hide_behind_global_correlation(self):
        t, x = phrase()
        lost = np.r_[x[:-16000], np.random.default_rng(32).normal(0, 0.0005, 16000)]
        shift = np.insert(x, 16000, np.zeros(2400))
        for y in [lost, shift]:
            self.assertEqual(assess(wav(x), wav(y))["status"], "unknown")
        y = x + 0.06 * np.sin(2 * np.pi * 4400 * t) * ((t >= 0.21) & (t < 0.27))
        self.assertEqual([e["kind"] for e in assess(wav(x), wav(y))["events"]], ["breath"])

    def test_frozen_reference_and_bad_neighbor(self):
        import hashlib
        from vc_eval.ai_judge.risk_report import offline_tasks, freeze_sources, export_risks
        from vc_eval.ai_judge.report import export
        from vc_eval.ai_judge.scheduler import plan, execute
        from vc_eval.ai_judge.protocol import WEIGHTS
        from unittest.mock import Mock

        with tempfile.TemporaryDirectory() as td:
            d = Path(td)
            t, x = phrase()
            (d / "dry.wav").write_bytes(wav(x))
            (d / "ok.wav").write_bytes(wav(x))
            (d / "tiny.wav").write_bytes(wav(x[:160] + 0.2))
            g = dict(
                id="g",
                local_source=d / "dry.wav",
                clips={"ok": d / "ok.wav", "tiny": d / "tiny.wav"},
            )
            risks = export_risks(offline_tasks([g], "matched"), [g], d)
            self.assertEqual([r["status"] for r in risks], ["clear", "unknown"])
            del g["clips"]["tiny"]
            tasks = plan([g], "single", "matched", 42)
            refs = freeze_sources([g])
            (d / "dry.wav").write_bytes(wav(x * 0))
            fake = Mock(model="fake")
            fake.judge.return_value = dict(
                status="heard", model="fake", scores=dict.fromkeys(WEIGHTS, 4)
            )
            rows = execute(tasks, fake, d)
            export(rows, d, tasks=tasks)
            report = json.loads((d / "report.json").read_bytes())["rows"][0]
            risk = export_risks(tasks, [g], d / "frozen", refs)[0]
            self.assertEqual(risk["status"], "clear")
            self.assertEqual(report["audio_sha256"], [risk["sha256"]])
            self.assertEqual(risk["source_sha256"], hashlib.sha256(refs["g"]).hexdigest())
            self.assertNotIn("audio_sha256", rows[0])

    def test_shifted_prefix_truncation_and_loud_insert(self):
        t, x = phrase()
        for samples in (1300, 1600, 2080, 2400):
            for gain in (1, 0.5):
                y = x.copy()
                y[:16000] *= gain
                result = assess(wav(x), wav(np.insert(y, 16000, np.zeros(samples))))
                self.assertEqual(result["status"], "unknown", (samples, gain, result))
        self.assertEqual(assess(wav(x), wav(x[:54400]))["reason"], "truncated")
        self.assertEqual(assess(wav(x), wav(x[:62400]))["status"], "clear")
        for length in (0.07, 0.08, 0.12):
            y = x + 0.09 * np.sin(2 * np.pi * 217 * t) * ((t >= 2.75) & (t < 2.75 + length))
            a = assess(wav(x), wav(y))
            self.assertEqual(a["status"], "review", a)
            self.assertIn("extra_voicing", [e["kind"] for e in a["events"]])

    def test_preexisting_attack_and_added_noise(self):
        t, x = phrase()
        for start, kind in ((0.21, "breath"), (1.47, "tail_burst")):
            tone = np.sin(2 * np.pi * 4700 * t) * ((t >= start) & (t < start + 0.08))
            out = wav(x + 0.035 * tone)
            new = assess(wav(x), out)
            self.assertIn(kind, [e["kind"] for e in new["events"]])
            self.assertEqual(new["deferred"], [])
            shared = assess(wav(x + 0.004 * tone), out)
            self.assertEqual(shared["status"], "deferred")
            self.assertEqual(shared["events"], [])
            self.assertIn(kind, [e["kind"] for e in shared["deferred"]])
            self.assertTrue(all(e["screen"] == "shared_attack" for e in shared["deferred"]))

    def test_steady_high_frequency_and_short_periodic(self):
        t, x = phrase(19)
        tone = np.sin(2 * np.pi * 4900 * t) * np.clip((0.49 - t) / 0.35, 0, 1)
        case = assess(wav(x), wav(x + 0.025 * tone))
        self.assertEqual(case["status"], "deferred")
        self.assertEqual(case["deferred"][0]["screen"], "no_attack")
        for hz in (127, 217, 305):
            y = x + 0.018 * np.sin(2 * np.pi * hz * t) * ((t >= 2.75) & (t < 2.80))
            found = assess(wav(x), wav(y))
            self.assertTrue(
                any(
                    e["kind"] == "extra_voicing" and e["start"] <= 2.775 < e["end"]
                    for e in found["events"]
                ),
                found,
            )

    def test_shared_attack_does_not_hide_later_spike(self):
        t, x = phrase()
        tone = np.sin(2 * np.pi * 4700 * t) * ((t >= 0.21) & (t < 0.39))
        y = x + tone * (0.022 + 0.08 * (t >= 0.31))
        result = assess(wav(x + 0.003 * tone), wav(y))
        self.assertEqual(result["status"], "review")
        self.assertTrue(
            any(
                e["screen"] == "added_attack" and e["start"] <= 0.31 < e["end"]
                for e in result["events"]
            )
        )

    def test_locked_risk_evidence(self):
        from unittest.mock import patch
        from scripts.ai_listen import main
        from vc_eval.ai_judge.risk_report import export_risks

        with tempfile.TemporaryDirectory() as td:
            d = Path(td)
            g = dict(id="old", clips=dict(out="tone.wav"))
            (d / "tone.wav").write_bytes(wav(phrase()[1]))
            (d / "m.json").write_text(json.dumps([g]))
            (d / "risk.json").write_text("previous")
            with self.assertRaises(FileExistsError):
                export_risks([], [], d)
            cmd = ["ai_listen", str(d / "m.json"), td, "--allow-upload", "--mode", "single"]
            with patch("scripts.ai_listen.ACP") as client, patch(
                "sys.argv", cmd
            ), self.assertRaises(SystemExit):
                main()
            client.assert_not_called()
            self.assertEqual((d / "risk.json").read_text(), "previous")
