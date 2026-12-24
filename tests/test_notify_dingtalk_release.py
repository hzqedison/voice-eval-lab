"""Offline unit tests for .github/scripts/notify_dingtalk_release.py."""

from __future__ import annotations

import importlib.util
import re
import unittest
from pathlib import Path


def _load_notifier():
    script = (
        Path(__file__).resolve().parent.parent
        / ".github"
        / "scripts"
        / "notify_dingtalk_release.py"
    )
    spec = importlib.util.spec_from_file_location("notify_dingtalk_release", script)
    assert spec is not None and spec.loader is not None
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


class TestNotifyDingTalkRelease(unittest.TestCase):
    def setUp(self):
        self.mod = _load_notifier()

    def test_extract_changelog_section_specific_and_latest(self):
        sample = (
            "# Changelog\n\n"
            "## [v0.70.0] - 2026-12-23\n\n"
            "- **Feature A (`vc_eval/a.py`)**:\n"
            "  - details\n\n"
            "## [v0.69.2] - 2026-12-22\n\n"
            "- **Bugfix B (`scripts/b.py`)**:\n"
        )
        tag_latest, body_latest = self.mod.extract_changelog_section(sample)
        self.assertEqual(tag_latest, "v0.70.0")
        self.assertIn("Feature A", body_latest)
        self.assertNotIn("Bugfix B", body_latest)

        tag_old, body_old = self.mod.extract_changelog_section(sample, "v0.69.2")
        self.assertEqual(tag_old, "v0.69.2")
        self.assertIn("Bugfix B", body_old)
        self.assertNotIn("Feature A", body_old)

    def test_extract_highlights_cleans_paths_assigns_emoji_and_caps(self):
        body = (
            "## [v0.70.0] - 2026-12-23\n"
            "### Headline\n"
            "- **Per-Sample Eval (`vc_eval/engine.py`, `config.yaml`)**:\n"
            "  - nested detail ignored\n"
            "- **Bugfix crash guard (`vc_eval/a.py`)**:\n"
            "- **UI polish & i18n parity (`vc_eval/gui/tab.py`)**:\n"
            "- Item 4\n"
            "- Item 5\n"
            "- Item 6 overflow\n"
        )
        items = self.mod.extract_highlights(body, max_items=5)
        self.assertEqual(len(items), 6)  # 5 + overflow line
        self.assertTrue(items[0].startswith("- \u2728 Per-Sample Eval"))
        self.assertNotIn("vc_eval/engine.py", items[0])
        self.assertTrue(items[1].startswith("- \U0001F6E0\uFE0F Bugfix crash guard"))
        self.assertTrue(items[2].startswith("- \U0001F3A8 UI polish & i18n parity"))
        self.assertIn("更多细节", items[-1])

    def test_build_release_card_normal_size_xiaohongshu_style(self):
        payload = self.mod.build_release_card(
            repo_slug="hzqedison/voice-eval-lab",
            tag="v0.70.0",
            name="Voice Eval Lab v0.70.0",
            body="- **Mixed Speech/Singing Eval (`vc_eval/engine.py`)**:\n",
            author="hzqedison",
            timestamp_bjt="2026-12-24 23:30",
            keyword="\U0001F449",
        )
        self.assertEqual(payload["msgtype"], "markdown")
        self.assertNotIn("at", payload)
        md = payload["markdown"]
        self.assertEqual(md["title"], "\U0001F449 \u2728 Voice Eval Lab 上新｜v0.70.0")
        text = md["text"]
        self.assertTrue(text.startswith("**\U0001F449 \u2728 Voice Eval Lab 上新｜v0.70.0**"))
        self.assertIsNone(re.search(r"^#{1,6}\s", text, re.M))
        self.assertIn("releases/tag/v0.70.0", text)
        self.assertIn("VoiceEvalLab-v0.70.0-Windows-Portable.zip", text)
        self.assertIn("VoiceEvalLab-v0.70.0-macOS.zip", text)
        self.assertIn("https://hzqedison.github.io/voice-eval-lab/", text)
        self.assertIn("`#VoiceEvalLab` `#版本上新`", text)
        self.assertIn("> \u270D\uFE0F hzqedison · 2026-12-24 23:30 (UTC+8)", text)

    def test_sign_dingtalk_webhook_url(self):
        base = "https://oapi.dingtalk.com/robot/send?access_token=dummy"
        self.assertEqual(self.mod.sign_dingtalk_webhook_url(base, ""), base)
        signed = self.mod.sign_dingtalk_webhook_url(base, "sec123", 1700000000000)
        self.assertIn("&timestamp=1700000000000&sign=", signed)


if __name__ == "__main__":
    unittest.main()
