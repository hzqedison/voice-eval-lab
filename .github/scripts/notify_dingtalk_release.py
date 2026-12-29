"""Zero-dependency DingTalk custom bot release notifier for Voice Eval Lab.

Formats a concise, normal-font-size Markdown card (no `#` headings, no `@all`)
matching the Xiaohongshu-style layout. NEVER prints webhook URL, access_token,
or signing secret.
"""

from __future__ import annotations

import base64
import datetime as _dt
import hashlib
import hmac
import json
import os
import re
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path

DEFAULT_KEYWORD = "\U0001F449"  # 👉
DEFAULT_REPO_SLUG = "hzqedison/voice-eval-lab"
MAX_HIGHLIGHT_ITEMS = 5
MAX_HIGHLIGHT_CHARS = 120
SKIP_NOTIFY_TAGS = frozenset({"v0.72.3"})

_FILE_LIST_PAREN_RE = re.compile(r"\s*\([^)]*`[^`]+`[^)]*\)")
_HEADING_LINE_RE = re.compile(r"^\s*#{1,6}\s+")
_SECTION_RE = re.compile(r"^## \[(v[^\]]+)\].*?(?=^## \[v|\Z)", re.M | re.S)
_CJK_RE = re.compile(r"[\u4e00-\u9fff]")
_ZH_FALLBACK_HIGHLIGHT = "- \U0001F4CC 新版本已发布，详细更新内容请点击下方「更新详情」查看"


def is_chinese_text(text: str, min_chars: int = 6) -> bool:
    return len(_CJK_RE.findall(str(text or ""))) >= min_chars


def format_bjt_now(epoch_seconds: float | None = None) -> str:
    tz_bjt = _dt.timezone(_dt.timedelta(hours=8))
    dt = _dt.datetime.fromtimestamp(
        time.time() if epoch_seconds is None else epoch_seconds, tz=tz_bjt
    )
    return dt.strftime("%Y-%m-%d %H:%M")


def sign_dingtalk_webhook_url(
    webhook_url: str, secret: str = "", timestamp_ms: int | None = None
) -> str:
    url = str(webhook_url or "").strip()
    sec = str(secret or "").strip()
    if not url or not sec:
        return url
    ts = str(int(time.time() * 1000) if timestamp_ms is None else int(timestamp_ms))
    digest = hmac.new(
        sec.encode("utf-8"), f"{ts}\n{sec}".encode("utf-8"), hashlib.sha256
    ).digest()
    sign = urllib.parse.quote_plus(base64.b64encode(digest).decode("utf-8"))
    sep = "&" if "?" in url else "?"
    return f"{url}{sep}timestamp={urllib.parse.quote_plus(ts)}&sign={sign}"


def extract_changelog_section(changelog_text: str, tag: str = "") -> tuple[str, str]:
    text = str(changelog_text or "")
    target = str(tag or "").strip()
    if target:
        pat = re.compile(
            rf"^## \[{re.escape(target)}\].*?(?=^## \[v|\Z)", re.M | re.S
        )
        match = pat.search(text)
        if match:
            return target, match.group(0).strip()
        return target, ""
    match = _SECTION_RE.search(text)
    if match:
        return match.group(1).strip(), match.group(0).strip()
    return "", ""


def _pick_emoji(text: str) -> str:
    if any(k in text for k in ("修复", "解决", "崩溃", "异常")):
        return "\U0001F6E0\uFE0F"  # 🛠️
    if any(k in text for k in ("优化", "美化", "界面", "交互", "多语言")):
        return "\U0001F3A8"  # 🎨
    return "\u2728"  # ✨


def _clean_highlight_text(raw: str) -> str:
    text = str(raw or "").strip()
    # Strip trailing parenthetical lists that contain backticked file paths
    text = _FILE_LIST_PAREN_RE.sub("", text).strip()
    text = text.rstrip(":：").strip()
    # Remove wrapping bold markers only when the whole item is bold
    if text.startswith("**") and text.endswith("**") and text.count("**") == 2:
        text = text[2:-2].strip()
    text = text.rstrip(":：").strip()
    # Collapse internal whitespace
    text = re.sub(r"\s+", " ", text)
    if len(text) > MAX_HIGHLIGHT_CHARS:
        text = text[: MAX_HIGHLIGHT_CHARS - 1].rstrip() + "…"
    return text


def extract_highlights(body: str, max_items: int = MAX_HIGHLIGHT_ITEMS) -> list[str]:
    if not is_chinese_text(body):
        return [_ZH_FALLBACK_HIGHLIGHT]

    raw_lines = str(body or "").splitlines()
    top_bullets: list[str] = []
    plain_lines: list[str] = []

    for line in raw_lines:
        stripped = line.strip()
        if not stripped or stripped == "---" or _HEADING_LINE_RE.match(line):
            continue
        if re.match(r"^[-*]\s+", line):
            item = re.sub(r"^[-*]\s+", "", line).strip()
            cleaned = _clean_highlight_text(item)
            if cleaned:
                top_bullets.append(cleaned)
        elif not line.startswith((" ", "\t")):
            cleaned = _clean_highlight_text(stripped)
            if cleaned:
                plain_lines.append(cleaned)

    candidates = top_bullets if top_bullets else plain_lines
    if not candidates:
        return [_ZH_FALLBACK_HIGHLIGHT]

    shown = candidates[:max_items]
    result = [f"- {_pick_emoji(item)} {item}" for item in shown]
    if len(candidates) > max_items:
        result.append("- \U0001F4CC 更多细节请查看完整更新日志")
    return result


def build_release_card(
    *,
    repo_slug: str = DEFAULT_REPO_SLUG,
    tag: str = "",
    name: str = "",
    body: str = "",
    release_url: str = "",
    author: str = "unknown",
    timestamp_bjt: str | None = None,
    keyword: str = DEFAULT_KEYWORD,
) -> dict:
    kw = str(keyword or DEFAULT_KEYWORD).strip() or DEFAULT_KEYWORD
    slug = str(repo_slug or DEFAULT_REPO_SLUG).strip().strip("/")
    if "/" in slug:
        owner, repo_name = slug.split("/", 1)
    else:
        owner, repo_name = "hzqedison", slug or "voice-eval-lab"

    tag_s = str(tag or "").strip()
    name_s = str(name or "").strip()
    clean_name = re.sub(
        r"^(?:Voice\s+Eval\s+Lab|语音评测实验室)\s*", "", name_s, flags=re.I
    ).strip()
    if tag_s and clean_name and tag_s not in clean_name and is_chinese_text(clean_name, min_chars=2):
        label = f"{tag_s} · {clean_name}"
    else:
        label = tag_s or clean_name or "最新版本"

    title = f"{kw} \u2728 语音评测实验室上新｜{label}"
    highlights = extract_highlights(body, max_items=MAX_HIGHLIGHT_ITEMS)

    rel_url = str(release_url or "").strip()
    if not rel_url:
        rel_url = (
            f"https://github.com/{slug}/releases/tag/{tag_s}"
            if tag_s
            else f"https://github.com/{slug}/releases"
        )

    links = [f"\U0001F4E6 [更新详情]({rel_url})"]
    if tag_s.startswith("v"):
        links.append(
            f"\U0001FA9F [Win 便携版]"
            f"(https://github.com/{slug}/releases/download/{tag_s}/VoiceEvalLab-{tag_s}-Windows-Portable.zip)"
        )
        links.append(
            f"\U0001F34E [Mac 版]"
            f"(https://github.com/{slug}/releases/download/{tag_s}/VoiceEvalLab-{tag_s}-macOS.zip)"
        )
    links.append(f"\U0001F310 [在线体验](https://{owner}.github.io/{repo_name}/)")

    ts_bjt = timestamp_bjt if timestamp_bjt is not None else format_bjt_now()
    author_s = str(author or "unknown").strip() or "unknown"

    blocks = [
        f"**{title}**",
        "\n".join(highlights),
        "---",
        " ｜ ".join(links),
        "`#语音评测实验室` `#版本上新`",
        f"> \u270D\uFE0F {author_s} · {ts_bjt} (UTC+8)",
    ]

    return {
        "msgtype": "markdown",
        "markdown": {
            "title": title,
            "text": "\n\n".join(blocks),
        },
    }


def _resolve_release_context(repo_root: Path) -> dict[str, str]:
    repo_slug = os.environ.get("GITHUB_REPOSITORY") or DEFAULT_REPO_SLUG
    actor = os.environ.get("GITHUB_ACTOR") or "unknown"

    tag = ""
    name = ""
    release_url = ""
    body = ""
    author = actor

    # 1) Direct env vars from release.yml
    env_tag = (os.environ.get("RELEASE_TAG") or "").strip()
    env_body_file = (os.environ.get("RELEASE_BODY_FILE") or "").strip()
    if env_tag or env_body_file:
        tag = env_tag
        name = (os.environ.get("RELEASE_NAME") or "").strip()
        release_url = (os.environ.get("RELEASE_URL") or "").strip()
        if env_body_file and Path(env_body_file).is_file():
            body = Path(env_body_file).read_text(encoding="utf-8")
    else:
        # 2) GitHub release event payload
        event_path = (os.environ.get("GITHUB_EVENT_PATH") or "").strip()
        rel = None
        if event_path and Path(event_path).is_file():
            try:
                ev = json.loads(Path(event_path).read_text(encoding="utf-8"))
            except Exception:
                ev = {}
            rel = ev.get("release") if isinstance(ev, dict) else None
        if isinstance(rel, dict):
            rel_author = ""
            if isinstance(rel.get("author"), dict):
                rel_author = str(rel["author"].get("login") or "").strip()
            tag = str(rel.get("tag_name") or "").strip()
            name = str(rel.get("name") or "").strip()
            release_url = str(rel.get("html_url") or "").strip()
            body = str(rel.get("body") or "").strip()
            author = rel_author or actor
        else:
            # 3) workflow_dispatch / local --dry-run
            tag = (os.environ.get("DISPATCH_TAG") or "").strip()

    # Always prefer Simplified Chinese notes from docs/CHANGELOG_ZH.md
    if not is_chinese_text(body):
        zh_path = repo_root / "docs" / "CHANGELOG_ZH.md"
        zh_tag = ""
        zh_body = ""
        if zh_path.is_file():
            zh_text = zh_path.read_text(encoding="utf-8")
            zh_tag, zh_body = extract_changelog_section(zh_text, tag)
        if is_chinese_text(zh_body):
            tag = tag or zh_tag
            body = zh_body
        else:
            # Only discover latest tag from English CHANGELOG if tag is still empty;
            # keep body empty so DingTalk renders the Simplified Chinese fallback line.
            if not tag:
                en_path = repo_root / "docs" / "CHANGELOG.md"
                if en_path.is_file():
                    found_tag, _ = extract_changelog_section(
                        en_path.read_text(encoding="utf-8"), ""
                    )
                    tag = found_tag
            body = ""

    if not name and tag:
        name = f"语音评测实验室 {tag}"

    return {
        "repo_slug": repo_slug,
        "tag": tag,
        "name": name,
        "release_url": release_url,
        "body": body,
        "author": author,
    }


def main(argv: list[str] | None = None) -> int:
    if hasattr(sys.stdout, "reconfigure"):
        try:
            sys.stdout.reconfigure(encoding="utf-8")
        except Exception:
            pass

    args = sys.argv[1:] if argv is None else argv
    dry_run = "--dry-run" in args
    strict = "--strict" in args

    repo_root = Path.cwd()
    ctx = _resolve_release_context(repo_root)
    tag_norm = str(ctx.get("tag") or "").strip()
    if tag_norm in SKIP_NOTIFY_TAGS:
        out = {
            "ok": True,
            "skipped": True,
            "tag": tag_norm,
            "reason": f"Tag {tag_norm} is explicitly suppressed from DingTalk notifications.",
        }
        if dry_run:
            out["dryRun"] = True
        print(json.dumps(out, ensure_ascii=False))
        return 0

    keyword = os.environ.get("DINGTALK_KEYWORD") or DEFAULT_KEYWORD
    payload = build_release_card(
        repo_slug=ctx["repo_slug"],
        tag=ctx["tag"],
        name=ctx["name"],
        body=ctx["body"],
        release_url=ctx["release_url"],
        author=ctx["author"],
        keyword=keyword,
    )

    if dry_run:
        print(
            json.dumps(
                {"ok": True, "dryRun": True, "payload": payload},
                ensure_ascii=False,
                indent=2,
            )
        )
        return 0

    raw_webhook = (os.environ.get("DINGTALK_WEBHOOK_URL") or "").strip()
    if not raw_webhook:
        print(
            json.dumps(
                {
                    "ok": True,
                    "skipped": True,
                    "reason": "DINGTALK_WEBHOOK_URL secret is not configured; skipping live send.",
                },
                ensure_ascii=False,
            )
        )
        return 1 if strict else 0

    signed_url = sign_dingtalk_webhook_url(
        raw_webhook, os.environ.get("DINGTALK_SECRET") or ""
    )
    req = urllib.request.Request(
        signed_url,
        data=json.dumps(payload, ensure_ascii=False).encode("utf-8"),
        headers={"Content-Type": "application/json; charset=utf-8"},
        method="POST",
    )
    try:
        with urllib.request.urlopen(req, timeout=20) as resp:
            status = getattr(resp, "status", 200)
            resp_body = resp.read().decode("utf-8", errors="replace")
    except urllib.error.HTTPError as exc:
        print(
            json.dumps(
                {"ok": False, "status": exc.code, "errmsg": "http error"},
                ensure_ascii=False,
            ),
            file=sys.stderr,
        )
        return 1
    except Exception as exc:
        print(
            json.dumps(
                {"ok": False, "error": type(exc).__name__},
                ensure_ascii=False,
            ),
            file=sys.stderr,
        )
        return 1

    try:
        parsed = json.loads(resp_body) if resp_body else {}
    except json.JSONDecodeError:
        parsed = {}

    errcode = parsed.get("errcode", 0)
    if not (200 <= status < 300) or (isinstance(errcode, int) and errcode != 0):
        print(
            json.dumps(
                {
                    "ok": False,
                    "status": status,
                    "errcode": errcode,
                    "errmsg": parsed.get("errmsg") or "send failed",
                },
                ensure_ascii=False,
            ),
            file=sys.stderr,
        )
        return 1

    print(
        json.dumps(
            {
                "ok": True,
                "sent": True,
                "errcode": errcode,
                "title": payload["markdown"]["title"],
            },
            ensure_ascii=False,
        )
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
