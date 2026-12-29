"""Regression tests for v0.72.3 standalone Workbench audit & silent release gate."""

from __future__ import annotations

import http.client
import importlib.util
import io
import json
import os
import shutil
import subprocess
import tempfile
import threading
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parent.parent
WB_STATIC = ROOT / "vc_eval" / "workbench" / "static"


def _load_notifier():
    script = ROOT / ".github" / "scripts" / "notify_dingtalk_release.py"
    spec = importlib.util.spec_from_file_location("notify_dingtalk_release_v0723", script)
    assert spec is not None and spec.loader is not None
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


class TestV0723WorkbenchAudit(unittest.TestCase):
    def test_version_and_scoring_continuity(self) -> None:
        from vc_eval import __version__
        from vc_eval.scoring import SCORING_VERSION

        self.assertEqual(__version__, "0.72.3")
        self.assertEqual(SCORING_VERSION, "0.71.1")

    def test_favicon_svg_served_under_strict_csp_and_kettu_logo(self) -> None:
        from vc_eval.workbench.server import Handler, WorkbenchServer

        srv = WorkbenchServer(("127.0.0.1", 0), Handler)
        srv.store = None
        srv.dry = None
        t = threading.Thread(target=srv.serve_forever, daemon=True)
        t.start()
        try:
            conn = http.client.HTTPConnection("127.0.0.1", srv.server_port, timeout=5)
            try:
                conn.request("GET", "/favicon.svg")
                resp = conn.getresponse()
                body = resp.read().decode("utf-8")
                self.assertEqual(resp.status, 200)
                self.assertIn("image/svg+xml", resp.getheader("Content-Type") or "")
                self.assertIn("default-src 'self'", resp.getheader("Content-Security-Policy") or "")
                self.assertIn("#18181B", body)
                self.assertIn("#F2581B", body)
            finally:
                conn.close()
        finally:
            srv.shutdown()
            srv.server_close()

        index_html = (WB_STATIC / "index.html").read_text(encoding="utf-8")
        self.assertIn('href="/favicon.svg"', index_html)
        self.assertIn("#18181B", index_html)
        self.assertIn("#F2581B", index_html)
        self.assertNotIn("data:image/svg+xml", index_html)
        self.assertNotIn("#4B6BFB", index_html)
        self.assertNotIn("#6A63FF", index_html)

    def test_notify_dingtalk_skips_v0723_without_breaking_other_tags(self) -> None:
        mod = _load_notifier()
        fake_resp = mock.MagicMock()
        fake_resp.status = 200
        fake_resp.read.return_value = b'{"errcode": 0, "errmsg": "ok"}'
        fake_resp.__enter__.return_value = fake_resp
        fake_resp.__exit__.return_value = False

        env_skip = {
            "RELEASE_TAG": "v0.72.3",
            "DINGTALK_WEBHOOK_URL": "https://oapi.dingtalk.com/robot/send?access_token=dummy",
            "GITHUB_REPOSITORY": "hzqedison/voice-eval-lab",
        }
        for args in ([], ["--strict"], ["--dry-run"]):
            buf = io.StringIO()
            with (
                mock.patch.dict(os.environ, env_skip, clear=True),
                mock.patch.object(mod.urllib.request, "urlopen", return_value=fake_resp) as m_open,
                mock.patch("sys.stdout", buf),
            ):
                rc = mod.main(args)
            self.assertEqual(rc, 0)
            self.assertEqual(m_open.call_count, 0)
            data = json.loads(buf.getvalue())
            self.assertTrue(data["ok"])
            self.assertTrue(data["skipped"])
            self.assertEqual(data["tag"], "v0.72.3")
            if "--dry-run" in args:
                self.assertTrue(data["dryRun"])

        # Other tags still follow normal live-send path
        env_normal = {
            "RELEASE_TAG": "v0.72.2",
            "DINGTALK_WEBHOOK_URL": "https://oapi.dingtalk.com/robot/send?access_token=dummy",
            "GITHUB_REPOSITORY": "hzqedison/voice-eval-lab",
        }
        buf_normal = io.StringIO()
        with (
            mock.patch.dict(os.environ, env_normal, clear=True),
            mock.patch.object(mod.urllib.request, "urlopen", return_value=fake_resp) as m_open,
            mock.patch("sys.stdout", buf_normal),
        ):
            rc = mod.main([])
        self.assertEqual(rc, 0)
        self.assertEqual(m_open.call_count, 1)
        self.assertTrue(json.loads(buf_normal.getvalue())["sent"])

    def test_workbench_assets_zero_legacy_indigo_and_dry_polish(self) -> None:
        banned = (
            "#4b6bfb",
            "#6a63ff",
            "#4b62ed",
            "#eef1ff",
            "#354ed4",
            "#304ac3",
            "#3452be",
            "#3455bc",
            "#f2f6fe",
            "#5565c9",
            "#233762",
            "#152751",
            "#e5eeff",
            "#edf1f6",
            "#11293666",
            "#eff6ff",
            "#1d4ed8",
            "#93c5fd",
        )
        for fname in ("index.html", "style.css", "listening.css", "listening.js"):
            lower = (WB_STATIC / fname).read_text(encoding="utf-8").lower()
            for hex_code in banned:
                self.assertNotIn(hex_code, lower, f"{fname} still contains legacy color {hex_code}")

        dry_js = (WB_STATIC / "dry.js").read_text(encoding="utf-8")
        self.assertIn('<div class="row"><a href="${href}">进度、试听与报告 →</a>', dry_js)
        self.assertIn("仅唱歌场景启用音准与破音检测", dry_js)

    def test_workbench_library_gating_and_submit_race_vm(self) -> None:
        node = shutil.which("node")
        if not node:
            self.skipTest("node is not installed")
        app_js_path = WB_STATIC / "app.js"
        script = r"""
const fs = require("fs");
const vm = require("vm");
const assert = require("assert");
const src = fs.readFileSync(process.argv[1], "utf8").replace(/\nrender\(\);\s*$/, "\n");

function makeEl(extra = {}) {
  return {
    disabled: false,
    title: "",
    textContent: "",
    innerHTML: "",
    value: "",
    hidden: false,
    checked: false,
    indeterminate: false,
    isConnected: true,
    dataset: {},
    style: {},
    addEventListener() {},
    close() {},
    showModal() {},
    querySelectorAll() { return []; },
    querySelector() { return null; },
    closest() { return this; },
    ...extra,
  };
}

function boot({ fetchImpl, initialHash = "#draft" }) {
  const els = new Map();
  const get = (k) => {
    if (!els.has(k)) els.set(k, makeEl());
    return els.get(k);
  };
  const submitBtn = get('[data-act="submit"]');
  submitBtn.dataset.act = "submit";
  const allBtn = get('[data-act="all"]');
  allBtn.dataset.act = "all";
  const noneBtn = get('[data-act="none"]');
  noneBtn.dataset.act = "none";
  const draftBtns = [makeEl({ dataset: { act: "draft" } }), makeEl({ dataset: { act: "draft" } })];
  const filterInput = get("#filter");
  filterInput.value = "";
  const pairTitle = get("#pair-title");
  get("#selected");

  let clickHandler;
  const location = {
    _hash: initialHash,
    get hash() { return this._hash; },
    set hash(v) { this._hash = v.startsWith("#") ? v : "#" + v; },
  };
  const doc = {
    querySelector: (s) => get(s),
    querySelectorAll: (s) => (s === '[data-act="draft"]' ? draftBtns : []),
    addEventListener: (ev, fn) => { if (ev === "click") clickHandler = fn; },
  };
  const ctx = {
    console,
    setTimeout,
    clearTimeout,
    Date,
    URL,
    Blob,
    Map,
    Set,
    Array,
    Object,
    String,
    Number,
    JSON,
    Error,
    confirm: () => true,
    window: { scrollTo() {}, onhashchange: null },
    location,
    document: doc,
    fetch: fetchImpl,
  };
  vm.runInNewContext(src, ctx);
  return { ctx, get, location, submitBtn, allBtn, noneBtn, draftBtns, clickHandler: (b) => clickHandler({ target: b }) };
}

(async () => {
  // 1) #library gating: empty, 1 output, 33 assets across 2 versions (ALLOWED!), 33 distinct versions (BLOCKED!)
  {
    const h = boot({ initialHash: "#library", fetchImpl: async () => ({ ok: true, json: async () => ({}) }) });
    vm.runInContext("catalog = []; chosen.clear(); selection();", h.ctx);
    assert.strictEqual(h.allBtn.disabled, true);
    assert.strictEqual(h.noneBtn.disabled, true);
    assert.strictEqual(h.draftBtns[0].disabled, true);
    assert.strictEqual(h.draftBtns[1].disabled, true);

    // Clicking disabled-logic draft keeps buttons disabled via finally
    await h.clickHandler(h.draftBtns[0]);
    assert.strictEqual(h.draftBtns[0].disabled, true);

    // 33 output assets spanning only 2 distinct versions MUST keep draft enabled
    vm.runInContext(`
      catalog = Array.from({ length: 33 }, (_, i) => ({
        id: "id" + i, role: "output", sample: "s" + i, version: i % 2 === 0 ? "v1" : "v2",
        file: "f" + i + ".wav", tags: "", sha: "abc" + i
      }));
      chosen = new Set(catalog.map(a => a.id));
      selection();
    `, h.ctx);
    assert.strictEqual(h.allBtn.disabled, false);
    assert.strictEqual(h.noneBtn.disabled, false);
    assert.strictEqual(h.draftBtns[0].disabled, false);

    // 33 distinct output versions MUST disable draft
    vm.runInContext(`
      catalog = Array.from({ length: 33 }, (_, i) => ({
        id: "id" + i, role: "output", sample: "s0", version: "v" + i,
        file: "f" + i + ".wav", tags: "", sha: "abc" + i
      }));
      chosen = new Set(catalog.map(a => a.id));
      selection();
    `, h.ctx);
    assert.strictEqual(h.draftBtns[0].disabled, true);
    assert.strictEqual(h.draftBtns[1].disabled, true);
    assert.match(h.draftBtns[0].title, /32/);
  }

  // 2) Slow /api/create: mid-flight refreshGroups() cannot re-enable submit; double-click creates once
  {
    const calls = [];
    let releaseCreate;
    const h = boot({
      fetchImpl: async (url) => {
        calls.push(url);
        if (url === "/api/create") {
          return new Promise((resolve) => {
            releaseCreate = () => resolve({ ok: true, json: async () => ({ id: "runSlow" }) });
          });
        }
        return { ok: true, json: async () => ({}) };
      },
    });
    vm.runInContext(`
      draft = { name: "t", versions: ["a", "b"], groups: [{ sample: "s", voice: "", tier: "", dry: null, target: null, clips: { a: "a1", b: "b1" } }], base: "a", mode: "base", pairs: [], schedule: "fast", workers: 2 };
      refreshGroups();
    `, h.ctx);
    assert.strictEqual(h.submitBtn.disabled, false);
    const first = h.clickHandler(h.submitBtn);
    await new Promise((r) => setTimeout(r, 15));
    assert.strictEqual(h.submitBtn.disabled, true);
    // Simulate user editing a group/schedule mid-flight
    vm.runInContext("refreshGroups();", h.ctx);
    assert.strictEqual(h.submitBtn.disabled, true);
    await h.clickHandler(h.submitBtn);
    assert.strictEqual(calls.filter((u) => u === "/api/create").length, 1);
    releaseCreate();
    await first;
    assert.strictEqual(h.location.hash, "#detail/runSlow");
    assert.strictEqual(h.submitBtn.disabled, true);
  }

  // 3) Fast /api/create + delayed /api/detail: old submit button stays disabled while hash is #detail/...
  {
    const calls = [];
    const h = boot({
      fetchImpl: async (url) => {
        calls.push(url);
        if (url === "/api/create") return { ok: true, json: async () => ({ id: "runFast" }) };
        if (url === "/api/detail") return new Promise(() => {}); // hang detail fetch
        return { ok: true, json: async () => ({}) };
      },
    });
    vm.runInContext(`
      draft = { name: "t", versions: ["a", "b"], groups: [{ sample: "s", voice: "", tier: "", dry: null, target: null, clips: { a: "a1", b: "b1" } }], base: "a", mode: "base", pairs: [], schedule: "fast", workers: 2 };
      refreshGroups();
    `, h.ctx);
    await h.clickHandler(h.submitBtn);
    h.ctx.window.onhashchange();
    assert.strictEqual(h.location.hash, "#detail/runFast");
    assert.strictEqual(h.submitBtn.disabled, true);
    await h.clickHandler(h.submitBtn);
    assert.strictEqual(calls.filter((u) => u === "/api/create").length, 1);
  }

  // 4) Failed /api/create stays on #draft and re-enables submit for retry
  {
    let attempt = 0;
    const h = boot({
      fetchImpl: async (url) => {
        if (url === "/api/create") {
          attempt += 1;
          if (attempt === 1) return { ok: false, json: async () => ({ error: "boom" }) };
          return { ok: true, json: async () => ({ id: "runRetry" }) };
        }
        return { ok: true, json: async () => ({}) };
      },
    });
    vm.runInContext(`
      draft = { name: "t", versions: ["a", "b"], groups: [{ sample: "s", voice: "", tier: "", dry: null, target: null, clips: { a: "a1", b: "b1" } }], base: "a", mode: "base", pairs: [], schedule: "fast", workers: 2 };
      refreshGroups();
    `, h.ctx);
    await h.clickHandler(h.submitBtn);
    assert.strictEqual(h.location.hash, "#draft");
    assert.strictEqual(h.submitBtn.disabled, false);
    assert.strictEqual(h.get("[role=alert]").textContent, "boom");
    await h.clickHandler(h.submitBtn);
    assert.strictEqual(attempt, 2);
    assert.strictEqual(h.location.hash, "#detail/runRetry");
  }
})().catch((e) => { console.error(e); process.exit(1); });
"""
        proc = subprocess.run(
            [node, "-e", script, str(app_js_path)],
            capture_output=True,
            text=True,
            encoding="utf-8",
            timeout=30,
        )
        self.assertEqual(proc.returncode, 0, msg=f"STDOUT:\n{proc.stdout}\nSTDERR:\n{proc.stderr}")


if __name__ == "__main__":
    unittest.main()
