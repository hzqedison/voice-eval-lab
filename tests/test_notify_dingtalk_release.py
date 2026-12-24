"""Offline unit tests for .github/scripts/notify_dingtalk_release.py."""

from __future__ import annotations

import importlib.util
import os
import re
import tempfile
import unittest
from pathlib import Path
from unittest import mock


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

    def test_extract_changelog_section_chinese_specific_and_latest(self):
        sample = (
            "# 更新日志\n\n"
            "## [v0.70.0] - 2026-12-23\n\n"
            "- 单样本支持说话/唱歌混合评测\n\n"
            "## [v0.69.2] - 2026-12-22\n\n"
            "- 修复校准脚本崩溃问题\n"
        )
        tag_latest, body_latest = self.mod.extract_changelog_section(sample)
        self.assertEqual(tag_latest, "v0.70.0")
        self.assertIn("混合评测", body_latest)
        self.assertNotIn("校准脚本", body_latest)

        tag_old, body_old = self.mod.extract_changelog_section(sample, "v0.69.2")
        self.assertEqual(tag_old, "v0.69.2")
        self.assertIn("校准脚本", body_old)
        self.assertNotIn("混合评测", body_old)

    def test_extract_highlights_chinese_emoji_cap_and_english_guard(self):
        zh_body = (
            "## [v0.70.0] - 2026-12-23\n"
            "- 新增相对原声保留率分级\n"
            "- 修复批量模式标签切换问题\n"
            "- 优化多语言界面与提示文案\n"
            "- 支持繁体中文与土耳其语\n"
            "- 扩展智能原声配对缓存\n"
            "- 超出五条的补充项\n"
        )
        items = self.mod.extract_highlights(zh_body, max_items=5)
        self.assertEqual(len(items), 6)  # 5 + overflow line
        self.assertTrue(items[0].startswith("- \u2728 新增相对原声保留率分级"))
        self.assertTrue(items[1].startswith("- \U0001F6E0\uFE0F 修复批量模式标签切换问题"))
        self.assertTrue(items[2].startswith("- \U0001F3A8 优化多语言界面与提示文案"))
        self.assertIn("更多细节", items[-1])

        en_only = "## [v0.71.0]\n- Added cool feature\n- Fixed crash\n"
        fallback = self.mod.extract_highlights(en_only)
        self.assertEqual(len(fallback), 1)
        self.assertIn("新版本已发布", fallback[0])
        self.assertNotIn("Added cool feature", fallback[0])

    def test_resolve_release_context_prefers_chinese_changelog(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            docs = root / "docs"
            docs.mkdir()
            (docs / "CHANGELOG_ZH.md").write_text(
                "## [v0.70.0] - 2026-12-23\n\n- 新增中文摘要内容测试条目\n",
                encoding="utf-8",
            )
            en_notes = root / "RELEASE_NOTES.md"
            en_notes.write_text(
                "## [v0.70.0] - 2026-12-23\n\n- English only bullet\n",
                encoding="utf-8",
            )
            env = {
                "RELEASE_TAG": "v0.70.0",
                "RELEASE_NAME": "Voice Eval Lab v0.70.0",
                "RELEASE_BODY_FILE": str(en_notes),
                "GITHUB_REPOSITORY": "hzqedison/voice-eval-lab",
                "GITHUB_ACTOR": "hzqedison",
            }
            with mock.patch.dict(os.environ, env, clear=True):
                ctx = self.mod._resolve_release_context(root)
            self.assertEqual(ctx["tag"], "v0.70.0")
            self.assertIn("中文摘要内容测试条目", ctx["body"])
            self.assertNotIn("English only bullet", ctx["body"])

    def test_build_release_card_full_chinese_normal_size(self):
        payload = self.mod.build_release_card(
            repo_slug="hzqedison/voice-eval-lab",
            tag="v0.70.0",
            name="Voice Eval Lab v0.70.0",
            body="- 单样本支持说话/唱歌混合评测\n- 修复批量模式切换问题\n",
            author="hzqedison",
            timestamp_bjt="2026-12-24 23:35",
            keyword="\U0001F449",
        )
        self.assertEqual(payload["msgtype"], "markdown")
        self.assertNotIn("at", payload)
        md = payload["markdown"]
        self.assertEqual(md["title"], "\U0001F449 \u2728 语音评测实验室上新｜v0.70.0")
        text = md["text"]
        self.assertTrue(text.startswith("**\U0001F449 \u2728 语音评测实验室上新｜v0.70.0**"))
        self.assertIsNone(re.search(r"^#{1,6}\s", text, re.M))
        self.assertIn("[更新详情](https://github.com/hzqedison/voice-eval-lab/releases/tag/v0.70.0)", text)
        self.assertIn("[Win 便携版](https://github.com/hzqedison/voice-eval-lab/releases/download/v0.70.0/VoiceEvalLab-v0.70.0-Windows-Portable.zip)", text)
        self.assertIn("[Mac 版](https://github.com/hzqedison/voice-eval-lab/releases/download/v0.70.0/VoiceEvalLab-v0.70.0-macOS.zip)", text)
        self.assertIn("[在线体验](https://hzqedison.github.io/voice-eval-lab/)", text)
        self.assertIn("`#语音评测实验室` `#版本上新`", text)
        self.assertIn("> \u270D\uFE0F hzqedison · 2026-12-24 23:35 (UTC+8)", text)

    def test_sign_dingtalk_webhook_url(self):
        base = "https://oapi.dingtalk.com/robot/send?access_token=dummy"
        self.assertEqual(self.mod.sign_dingtalk_webhook_url(base, ""), base)
        signed = self.mod.sign_dingtalk_webhook_url(base, "sec123", 1700000000000)
        self.assertIn("&timestamp=1700000000000&sign=", signed)


if __name__ == "__main__":
    unittest.main()
