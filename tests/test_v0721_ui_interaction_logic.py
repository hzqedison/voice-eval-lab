"""v0.72.1 UI interaction & state logic regression suite (Desktop PySide6 + Web Studio)."""

from __future__ import annotations

import copy
import os
import shutil
import subprocess
import sys
import tempfile
import textwrap
import unittest
from pathlib import Path
from unittest import mock

import numpy as np
import soundfile as sf
import yaml

ROOT_DIR = Path(__file__).resolve().parents[1]
if str(ROOT_DIR) not in sys.path:
    sys.path.insert(0, str(ROOT_DIR))

from vc_eval import __version__
from vc_eval.engine import SampleEvalResult
from vc_eval.i18n import set_ui_language
from vc_eval.mushra import build_mushra_trial


def _load_cfg() -> dict:
    return yaml.safe_load((ROOT_DIR / "config.yaml").read_text(encoding="utf-8"))


def _write_wav(path: Path, freq: float = 220.0, dur: float = 0.8, sr: int = 16000) -> str:
    path.parent.mkdir(parents=True, exist_ok=True)
    t = np.arange(int(dur * sr), dtype=np.float32) / sr
    wav = 0.2 * np.sin(2.0 * np.pi * freq * t)
    sf.write(str(path), wav, sr, subtype="PCM_16")
    return str(path.resolve())


def _make_sample(name: str, path: str, *, is_source: bool = False, score: float = 4.1) -> SampleEvalResult:
    r = SampleEvalResult(
        name=name,
        path=path,
        is_source=is_source,
        content_type="speech",
        total_score=score,
        grade="A",
        dim_scores={"naturalness": score, "acoustic": score, "intelligibility": score, "stability": score},
        engine_scores={"utmos": score, "nisqa": score, "asr": score, "campp": score},
        dsp={"duration_sec": 0.8, "clip_pct": 0.0, "has_source_input": not is_source},
        raw_metrics={"utmosv2": score, "nisqa_mos": score, "wer_pct": 4.0, "src_speaker_sim": 0.15},
        timelines={"utmos": [], "clarity": [], "timbre": []},
    )
    r.rank = None if is_source else 1
    return r


class TestV0721UiInteractionLogic(unittest.TestCase):
    def setUp(self) -> None:
        if sys.platform.startswith("linux") and not os.environ.get("DISPLAY"):
            os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
        set_ui_language("zh")

    def tearDown(self) -> None:
        set_ui_language("zh")

    def test_desktop_sidebar_light_icon_contrast_and_guided_blind_calibration_gates(self) -> None:
        from PySide6.QtGui import QColor
        from PySide6.QtWidgets import QApplication
        import gui_app as ga

        self.assertEqual(__version__, "0.72.2")
        _ = QApplication.instance() or QApplication([])
        cfg = _load_cfg()
        win = ga.VCEvalMainWindow(cfg, initial_page=0, ui_mode="pro", ui_theme="light")
        try:
            # 1. Active sidebar icon on Kettu Light MUST be dark ink (NOT invisible white #FFFFFF)
            win._switch_page(2)
            active_btn = win._pro_nav_btns[2]
            self.assertTrue(active_btn.isChecked())
            img = active_btn.icon().pixmap(15, 15).toImage()
            non_transparent = [
                QColor(img.pixelColor(x, y))
                for x in range(img.width())
                for y in range(img.height())
                if img.pixelColor(x, y).alpha() > 80
            ]
            self.assertTrue(non_transparent, "Active sidebar nav icon should draw visible strokes")
            avg_luma = sum(0.299 * c.red() + 0.587 * c.green() + 0.114 * c.blue() for c in non_transparent) / len(non_transparent)
            self.assertLess(avg_luma, 100.0, f"Active Light sidebar icon must be dark ink, got avg luma={avg_luma:.1f}")

            # 2. BlindTab A/B <-> MUSHRA mode switch sync + empty-state disabled buttons
            btab = win.tab_blind
            self.assertFalse(btab.btn_mushra_save_next.isEnabled())
            with tempfile.TemporaryDirectory() as td:
                p_src = _write_wav(Path(td) / "src.wav", 200.0)
                p_a = _write_wav(Path(td) / "candA.wav", 260.0)
                p_b = _write_wav(Path(td) / "candB.wav", 330.0)

                btab._init_trials([((p_a, "CandA"), (p_b, "CandB"))])
                btab._vote("A")
                self.assertEqual(btab.tbl_trials.rowCount(), 1)
                self.assertTrue(btab.btn_reveal.isEnabled())

                # Switching to empty MUSHRA must clear stale table rows & disable buttons
                btab.set_eval_mode("mushra")
                self.assertEqual(btab.tbl_trials.rowCount(), 0)
                self.assertFalse(btab.btn_mushra_save_next.isEnabled())
                self.assertFalse(btab.btn_reveal.isEnabled())
                self.assertFalse(btab.btn_prev.isEnabled())
                self.assertFalse(btab.btn_next.isEnabled())

                # Switching back to A/B restores rows & reveal button
                btab.set_eval_mode("ab")
                self.assertEqual(btab.tbl_trials.rowCount(), 1)
                self.assertTrue(btab.btn_reveal.isEnabled())

                # 3. A/B promotion gate: promoted=False MUST keep btn_apply & Guided btn_apply_calib disabled
                btab.cache_eval_results([_make_sample("CandA", p_a, score=4.2), _make_sample("CandB", p_b, score=3.6)])
                hold_fit = {
                    "old_weights": {"naturalness": 0.30, "acoustic": 0.30, "intelligibility": 0.20, "stability": 0.20},
                    "new_weights": {"naturalness": 0.45, "acoustic": 0.25, "intelligibility": 0.15, "stability": 0.15},
                    "before_acc": 50.0,
                    "after_acc": 50.0,
                    "eng_accs": {"utmos": 50.0},
                    "promoted": False,
                    "promotion_blocked_reason": "CV gain below threshold",
                }
                with mock.patch("vc_eval.gui.tab_blind.fit_weights_from_votes", return_value=hold_fit):
                    btab._finish_calibration()
                self.assertFalse(btab.can_apply_calibration())
                self.assertFalse(btab.btn_apply.isEnabled())

                # Guided Step 3 must respect promotion gate and NOT allow applying held weights
                wf_eval = win.wf_eval
                win._refresh_wf_eval_context()
                self.assertFalse(wf_eval.btn_apply_calib.isEnabled())

                applied_emitted = []
                btab.weights_calibrated.connect(lambda w: applied_emitted.append(w))
                btab._apply_calibrated_weights()
                self.assertEqual(applied_emitted, [], "Unpromoted calibration must not emit weights_calibrated")

                # 4. MUSHRA hidden-ref=70 passes 5-level -> switching to slider100 MUST invalidate calibration!
                mt = build_mushra_trial(
                    [(p_a, "CandA"), (p_b, "CandB")],
                    source_path=p_src,
                    work_dir=td,
                    seed=7,
                    trial_id="T70",
                    include_mid_anchor=False,
                )
                btab.set_mushra_rating_style("5level")
                btab._init_mushra_trials([mt])
                mt_cur = btab.mushra_trials[0]
                for st in mt_cur["stimuli"]:
                    if st.get("is_reference"):
                        mt_cur["scores"][st["id"]] = 70.0
                    elif st.get("is_anchor"):
                        mt_cur["scores"][st["id"]] = 30.0
                    else:
                        mt_cur["scores"][st["id"]] = 70.0 if st.get("system") == "CandA" else 50.0
                mt_cur["rated"] = True

                pass_fit = dict(hold_fit, promoted=True, promotion_blocked_reason="")
                with mock.patch("vc_eval.gui.tab_blind.fit_weights_from_votes", return_value=pass_fit):
                    btab._finish_calibration()
                self.assertTrue(btab.can_apply_calibration())
                self.assertTrue(btab.btn_apply.isEnabled())
                win._refresh_wf_eval_context()
                self.assertTrue(wf_eval.btn_apply_calib.isEnabled())

                # Switch 5level -> slider100: hidden ref=70 is invalid under strict slider100; old fit MUST be invalidated
                btab.set_mushra_rating_style("slider100")
                self.assertIsNone(btab.last_fit)
                self.assertFalse(btab.can_apply_calibration())
                self.assertFalse(btab.btn_apply.isEnabled())
                self.assertFalse(wf_eval.btn_apply_calib.isEnabled())

                # 5. Calibration failure MUST re-enable retry buttons on both BlindTab and Guided Step 3
                btab._calibrating = True
                btab.btn_reveal.setEnabled(False)
                win._refresh_wf_eval_context()
                self.assertFalse(wf_eval.btn_reveal_calib.isEnabled())
                with mock.patch("vc_eval.gui.tab_blind.QMessageBox.critical"):
                    btab._on_missing_eval_err("simulated calibration error")
                self.assertFalse(btab.is_calibrating())
                self.assertTrue(btab.btn_reveal.isEnabled())
                self.assertTrue(wf_eval.btn_reveal_calib.isEnabled())
        finally:
            win.close()

    def test_desktop_batch_compare_history_interaction_fixes(self) -> None:
        from PySide6.QtWidgets import QApplication
        from vc_eval.gui.tab_batch import BatchTab
        from vc_eval.gui.tab_compare import CompareTab
        from vc_eval.gui.tab_history import HistoryTab

        _ = QApplication.instance() or QApplication([])
        cfg = _load_cfg()

        with tempfile.TemporaryDirectory() as td:
            p_a = _write_wav(Path(td) / "only_one.wav", 240.0)
            sample_a = _make_sample("OnlyOne", p_a, score=4.15)

            # 1. BatchTab _on_err restores export/report buttons when previous results exist
            bt = BatchTab(cfg, get_engines_fn=lambda: {}, get_weights_fn=lambda: dict(cfg.get("weights", {})))
            bt.results = [sample_a]
            bt._last_html_path = str(Path(td) / "report.html")
            bt._last_workbook_path = str(Path(td) / "report.xlsx")
            bt.btn_export_badcases.setEnabled(False)
            bt.btn_open_html.setEnabled(False)
            bt.btn_open_wb.setEnabled(False)
            bt._on_err("Cancelled by user")
            self.assertTrue(bt.btn_export_badcases.isEnabled())
            self.assertTrue(bt.btn_open_html.isEnabled())
            self.assertTrue(bt.btn_open_wb.isEnabled())
            bt.close()

            # 2. CompareTab rollback with 1 sample (no close_peer) MUST NOT enable btn_open_blind_pair
            ct = CompareTab(cfg)
            ct.results = [sample_a]
            ct._render_results()
            self.assertFalse(ct.btn_open_blind_pair.isVisible())
            self.assertFalse(ct.btn_open_blind_pair.isEnabled())
            ct._pending_run_snapshot = {
                "results": [sample_a],
                "last_ref_text": None,
                "last_source_path": None,
                "last_run_cfg": copy.deepcopy(cfg),
                "was_retest_result": False,
            }
            ct._eval_running = True
            ct._restore_after_aborted_or_failed_run("cancelled", is_error=False)
            self.assertFalse(ct.btn_open_blind_pair.isVisible())
            self.assertFalse(ct.btn_open_blind_pair.isEnabled())
            self.assertTrue(ct.btn_replay_segment.isEnabled())
            ct.close()

            # 3. HistoryTab _compare_selected switches from Trend sub-tab (1) back to Details (0)
            ht = HistoryTab()
            run_old = {"run_id": "r1", "generated_at": "2026-12-28T10:00:00", "samples": []}
            run_new = {"run_id": "r2", "generated_at": "2026-12-28T11:00:00", "samples": []}
            ht.right_tabs.setCurrentIndex(1)
            with (
                mock.patch.object(ht, "_selected_run_ids", return_value=["r2", "r1"]),
                mock.patch("vc_eval.gui.tab_history.load_history_run", side_effect=lambda rid: run_new if rid == "r2" else run_old),
                mock.patch("vc_eval.gui.tab_history.build_cross_version_diff_md", return_value="# Diff OK"),
            ):
                ht._compare_selected()
            self.assertEqual(ht.right_tabs.currentIndex(), 0)
            self.assertIn("Diff OK", ht._current_md)
            ht.close()

    def test_web_studio_ab_toggle_blind_persistence_cross_domain_and_dead_buttons(self) -> None:
        node_bin = shutil.which("node")
        if not node_bin:
            self.skipTest("node runtime unavailable")

        app_js = str((ROOT_DIR / "vc_eval" / "web" / "static" / "app.js").resolve())
        index_html = (ROOT_DIR / "vc_eval" / "web" / "static" / "index.html").read_text(encoding="utf-8")
        styles_css = (ROOT_DIR / "vc_eval" / "web" / "static" / "styles.css").read_text(encoding="utf-8")

        # Initial HTML theme label & disabled CSS states
        self.assertIn('id="themeToggleLabel" class="theme-label">Kettu Light<', index_html)
        self.assertIn(".ab-flash-btn:disabled", styles_css)
        self.assertIn(".seg-btn:disabled", styles_css)

        probe = textwrap.dedent(
            r"""
            const fs = require("fs");
            const vm = require("vm");
            const assert = require("assert");

            const code = fs.readFileSync(process.argv[1], "utf8");
            const elements = {};
            const docListeners = {};
            const fetchCalls = [];
            let certHeaderText = "";
            let copiedLogText = "";

            function makeEl(id, tag = "div") {
              const listeners = {};
              const classes = new Set();
              const attrs = {};
              const el = {
                id,
                tagName: tag.toUpperCase(),
                hidden: false,
                disabled: false,
                checked: false,
                value: "",
                textContent: "",
                innerHTML: "",
                title: "",
                style: {},
                className: "",
                children: [],
                dataset: {},
                classList: {
                  add: (...cs) => cs.forEach((c) => classes.add(c)),
                  remove: (...cs) => cs.forEach((c) => classes.delete(c)),
                  toggle: (c, force) => {
                    if (force === undefined) { if (classes.has(c)) classes.delete(c); else classes.add(c); }
                    else if (force) classes.add(c); else classes.delete(c);
                  },
                  contains: (c) => classes.has(c),
                },
                setAttribute: (k, v) => { attrs[k] = String(v); },
                getAttribute: (k) => (k in attrs ? attrs[k] : null),
                addEventListener: (ev, fn) => { (listeners[ev] = listeners[ev] || []).push(fn); },
                dispatchEvent: (evObj) => {
                  const list = listeners[evObj.type] || [];
                  for (const fn of list) fn(evObj);
                },
                click: () => {
                  if (el.disabled) return;
                  for (const fn of (listeners.click || [])) fn({ target: el, preventDefault() {}, stopPropagation() {} });
                },
                querySelector: () => null,
                querySelectorAll: () => [],
                appendChild: (c) => { el.children.push(c); return c; },
                removeChild: () => {},
                remove: () => {},
                focus: () => {},
                blur: () => {},
                select: () => {},
                scrollIntoView: () => {},
                getBoundingClientRect: () => ({ left: 0, top: 0, width: 400, height: 60, bottom: 60 }),
                getContext: () => ({
                  setTransform() {},
                  fillRect() {},
                  clearRect() {},
                  beginPath() {},
                  roundRect() {},
                  arc() {},
                  moveTo() {},
                  lineTo() {},
                  fill() {},
                  stroke() {},
                  setLineDash() {},
                  createLinearGradient: () => ({ addColorStop() {} }),
                  fillText: (txt) => {
                    if (String(txt).includes("LAB ID ")) certHeaderText = String(txt);
                  },
                }),
                toDataURL: () => "data:image/png;base64,AAAA",
                offsetWidth: 100,
              };
              return el;
            }

            const preIds = [
              "evalPresetSelect", "evalContentSelect", "evalLangSelect", "evalVoipSelect",
              "modeSrcVsVcBtn", "modeDirectPkBtn", "deidModeStandardBtn", "deidModeMildBtn",
              "weightsDeidStdBtn", "weightsDeidMildBtn", "modalDeidStdBtn", "modalDeidMildBtn",
              "runEvalBtn", "stopEvalBtn", "retryEvalBtn", "mobileRerunBtn", "exportCertBtn", "copyAiLogBtn",
              "dockPlayBtn", "dockStopBtn", "dockAbFlashBtn", "dockEqBtn", "dockLoopBtn",
              "dockActiveTrackPill", "dockTimeReadout", "dockWaveformCanvas", "dockWaveformWrap",
              "abVoteABtn", "abVoteTieBtn", "abVoteBBtn", "runCalibrateBtn", "applyCalibratedWeightsBtn",
              "mushra5LevelBtn", "mushraSliderBtn", "mushra2dCheckbox", "mushraAnchorCheckbox", "mushraPlayRefBtn",
              "protoAbBtn", "protoMushraBtn", "rebuildBlindTrialBtn", "blindSourceSelect",
              "blindViewSessionBtn", "blindViewReportBtn", "blindViewAuditBtn",
              "blindViewSession", "blindViewReport", "blindViewAudit", "blindAbContainer", "blindMushraContainer", "mushraOptionsBar",
              "latencyPlayInBtn", "latencyPlayOutBtn", "latencyReanalyzeBtn", "latencyReportHtmlBtn", "latencyExportZipBtn", "latencyImportZipBtn",
              "recomputeStatusLabel", "certificateCanvas",
            ];
            preIds.forEach((id) => { elements[id] = makeEl(id); });
            elements.evalPresetSelect.value = "balanced";
            elements.evalContentSelect.value = "speech";
            elements.evalLangSelect.value = "zh";
            elements.evalVoipSelect.value = "none";
            elements.deidModeStandardBtn.setAttribute("data-deid-mode", "standard");
            elements.deidModeMildBtn.setAttribute("data-deid-mode", "mild_beautify");
            elements.wSliderNat = makeEl("wSliderNat", "input");
            elements.wSliderNat.setAttribute("data-wdim", "naturalness");
            elements.wSliderNat.value = "60";

            const selectorMap = {
              "[data-deid-mode]": [elements.deidModeStandardBtn, elements.deidModeMildBtn],
              ".studio-slider[data-wdim]": [elements.wSliderNat],
              "#blindSubViewPills .btn-pill": [elements.blindViewSessionBtn, elements.blindViewReportBtn, elements.blindViewAuditBtn],
            };
            elements.blindViewSessionBtn.setAttribute("data-blind-view", "session");
            elements.blindViewReportBtn.setAttribute("data-blind-view", "report");
            elements.blindViewAuditBtn.setAttribute("data-blind-view", "audit");

            const document = {
              documentElement: { setAttribute() {}, dataset: {} },
              body: { appendChild() {}, removeChild() {} },
              getElementById: (id) => (elements[id] || (elements[id] = makeEl(id))),
              querySelector: (sel) => (selectorMap[sel]?.[0] || null),
              querySelectorAll: (sel) => (selectorMap[sel] || []),
              createElement: (tag) => makeEl("__tmp_" + tag, tag),
              addEventListener: (ev, fn) => { (docListeners[ev] = docListeners[ev] || []).push(fn); },
              execCommand: () => true,
            };

            let pendingCalibResolve = null;
            const demoScenario = {
              id: "gaming_voip",
              content_type: "speech",
              title: "Gaming VoIP",
              source: { id: "src0", name: "Source", audio_url: "/s.wav", duration_sec: 4, total_score: 3.7, dim_scores: { naturalness: 3.7, acoustic: 3.7, intelligibility: 3.7, stability: 3.7 } },
              candidates: [
                { id: "c1", name: "CandA", audio_url: "/a.wav", duration_sec: 4, total_score: 4.3, rank: 1, dim_scores: { naturalness: 4.3, acoustic: 4.3, intelligibility: 4.3, stability: 4.3 } },
                { id: "c2", name: "CandB", audio_url: "/b.wav", duration_sec: 4, total_score: 3.8, rank: 2, dim_scores: { naturalness: 3.8, acoustic: 3.8, intelligibility: 3.8, stability: 3.8 } },
              ],
            };

            const fetch = (url, opts = {}) => {
              const u = String(url);
              fetchCalls.push({ url: u, body: opts.body ? String(opts.body) : null });
              if (u.startsWith("/api/health")) return Promise.resolve({ ok: true, json: async () => ({ ok: true, version: "0.72.1", engines_ready: 11, engines_total: 11 }) });
              if (u.startsWith("/api/showcase")) return Promise.resolve({ ok: true, json: async () => ({ brand: {}, scenarios: [demoScenario] }) });
              if (u.startsWith("/api/rank-audit")) return Promise.resolve({ ok: true, json: async () => ({ ok: true, passed: 12, total: 12, cases: [] }) });
              if (u.startsWith("/api/engines")) return Promise.resolve({ ok: true, json: async () => ({ engines: [], veto_rules: [] }) });
              if (u.startsWith("/api/rules")) return Promise.resolve({ ok: true, json: async () => ({ group_weights: { naturalness: 0.3, acoustic: 0.3, intelligibility: 0.2, stability: 0.2 }, rows: [] }) });
              if (u.startsWith("/api/recompute")) return Promise.resolve({ ok: true, json: async () => ({ ok: true, samples: demoScenario.candidates }) });
              if (u.startsWith("/api/blind/mushra-trial")) {
                return Promise.resolve({
                  ok: true,
                  json: async () => ({
                    ok: true,
                    trial_id: "t_mushra_1",
                    source_audio_url: "/s.wav",
                    stimuli: [
                      { id: "c1", blind_label: "S1", true_name: "CandA", audio_url: "/a.wav" },
                      { id: "c2", blind_label: "S2", true_name: "CandB", audio_url: "/b.wav" },
                      { id: "hidden_ref", blind_label: "S3", true_name: "Hidden Reference", is_reference: true, audio_url: "/s.wav" },
                      { id: "hidden_anchor_3500", blind_label: "S4", true_name: "3.5kHz Anchor", is_anchor: true, audio_url: "/s.wav", lowpassHz: 3500 },
                    ],
                  }),
                });
              }
              if (u.startsWith("/api/blind/calibrate")) {
                return new Promise((resolve) => { pendingCalibResolve = resolve; });
              }
              return Promise.resolve({ ok: true, json: async () => ({ ok: true }) });
            };

            const windowObj = {
              __VC_EVAL_RUNTIME_MODE__: "server",
              document,
              innerWidth: 1280,
              innerHeight: 800,
              location: { href: "http://127.0.0.1:8000/#eval", hash: "#eval", protocol: "http:", hostname: "127.0.0.1" },
              history: { replaceState() {}, pushState() {} },
              isSecureContext: true,
              localStorage: { getItem: () => null, setItem() {} },
              sessionStorage: { getItem: () => null, setItem() {} },
              navigator: {
                language: "zh-CN",
                clipboard: { writeText: (txt) => { copiedLogText = String(txt); return Promise.resolve(); } },
              },
              addEventListener() {},
              getComputedStyle: () => ({ getPropertyValue: () => "#222222" }),
              requestAnimationFrame: () => 0,
              cancelAnimationFrame() {},
              matchMedia: () => ({ matches: false }),
              URLSearchParams,
            };

            const ctx = {
              window: windowObj,
              document,
              navigator: windowObj.navigator,
              location: windowObj.location,
              history: windowObj.history,
              localStorage: windowObj.localStorage,
              sessionStorage: windowObj.sessionStorage,
              getComputedStyle: windowObj.getComputedStyle,
              requestAnimationFrame: windowObj.requestAnimationFrame,
              cancelAnimationFrame: windowObj.cancelAnimationFrame,
              URLSearchParams,
              performance: { now: () => Date.now() },
              fetch,
              console,
              Math, Number, String, Boolean, Array, Object, Map, Set, Date, Promise, Float32Array, Uint8Array,
              setTimeout, clearTimeout, setInterval, clearInterval,
            };

            // Instrument code slightly at end of IIFE to expose internal state & transport for whitebox assertions
            const patched = code.replace(
              "document.addEventListener(\"DOMContentLoaded\", init);",
              "window.__TEST_HOOKS__ = { state, transport, renderLatencyHero, renderLatencyModeAndControls, switchBlindSubView, runBlindCalibration, renderEvalAttachments, setEvalRunningUi }; document.addEventListener(\"DOMContentLoaded\", init);"
            );
            vm.runInNewContext(patched, ctx);

            (async () => {
              for (const fn of (docListeners.DOMContentLoaded || [])) fn();
              await new Promise((r) => setTimeout(r, 40));
              const H = windowObj.__TEST_HOOKS__;

              // 1. Empty samples -> mobileRerunBtn & retryEvalBtn MUST be disabled
              assert.strictEqual(elements.runEvalBtn.disabled, true);
              assert.strictEqual(elements.mobileRerunBtn.disabled, true);
              assert.strictEqual(elements.retryEvalBtn.disabled, true);

              // 2. Running eval MUST lock sidebar selects & mode buttons
              H.setEvalRunningUi(true);
              assert.strictEqual(elements.evalPresetSelect.disabled, true);
              assert.strictEqual(elements.evalContentSelect.disabled, true);
              assert.strictEqual(elements.evalLangSelect.disabled, true);
              assert.strictEqual(elements.evalVoipSelect.disabled, true);
              assert.strictEqual(elements.modeSrcVsVcBtn.disabled, true);
              assert.strictEqual(elements.modeDirectPkBtn.disabled, true);
              H.setEvalRunningUi(false);
              assert.strictEqual(elements.evalPresetSelect.disabled, false);

              // 3. Direct PK / Blind A/B toggleSourceCandidateAB MUST alternate between 2 candidate tracks
              H.transport.setDeck("blind", [
                { key: "ab_left", label: "Voice A", isSource: false, durationSec: 4 },
                { key: "ab_right", label: "Voice B", isSource: false, durationSec: 4 },
              ]);
              H.transport.activeKey = "ab_left";
              H.transport.lastCandidateKey = "ab_left";
              const sw1 = await H.transport.toggleSourceCandidateAB();
              assert.strictEqual(sw1, true);
              assert.strictEqual(H.transport.activeKey, "ab_right", "A/B flash MUST switch from ab_left to ab_right");
              const sw2 = await H.transport.toggleSourceCandidateAB();
              assert.strictEqual(sw2, true);
              assert.strictEqual(H.transport.activeKey, "ab_left", "Second A/B flash MUST switch back to ab_left");

              // Empty/single-track transport button disabled sync
              H.transport.setDeck("empty", []);
              assert.strictEqual(elements.dockPlayBtn.disabled, true);
              assert.strictEqual(elements.dockStopBtn.disabled, true);
              assert.strictEqual(elements.dockAbFlashBtn.disabled, true);
              H.transport.setDeck("single", [{ key: "only1", label: "Only", isSource: false, durationSec: 2 }]);
              assert.strictEqual(elements.dockPlayBtn.disabled, false);
              assert.strictEqual(elements.dockAbFlashBtn.disabled, true);

              // 4. Cross-domain isolation: current speech demo -> switch to singing_pro -> click De-ID & drag slider & export cert/log
              const recomputeBefore = fetchCalls.filter((c) => c.url.startsWith("/api/recompute")).length;
              elements.evalPresetSelect.value = "singing_pro";
              elements.evalPresetSelect.dispatchEvent({ type: "change", target: elements.evalPresetSelect });
              assert.strictEqual(elements.evalContentSelect.value, "singing");
              assert.strictEqual(H.state.pendingCrossDomain, true);

              // Clicking De-ID mode or dragging weight slider while cross-domain pending MUST NOT call /api/recompute!
              elements.deidModeMildBtn.click();
              elements.wSliderNat.dispatchEvent({ type: "input", target: elements.wSliderNat });
              await new Promise((r) => setTimeout(r, 200));
              const recomputeAfter = fetchCalls.filter((c) => c.url.startsWith("/api/recompute")).length;
              assert.strictEqual(recomputeAfter, recomputeBefore, "Cross-domain pending MUST block /api/recompute even after De-ID/slider edits");

              // Certificate & AI log MUST report actual applied speech weights (30/30/20/20), NOT pending singing weights!
              elements.exportCertBtn.click();
              elements.copyAiLogBtn.click();
              assert(certHeaderText.includes("W=30/30/20/20"), `Certificate leaked pending weights: ${certHeaderText}`);
              assert(copiedLogText.includes("30/30/20/20"), `AI log leaked pending weights: ${copiedLogText}`);

              // 5. Blind session sub-view roundtrip preserves votes & report; HOLD blocks apply; 5level->slider100 invalidates report & in-flight request!
              H.state.blindSourceKey = "gaming_voip";
              H.state.blindProtocol = "ab";
              await H.switchBlindSubView("session");
              assert.strictEqual(H.state.abPairs.length, 1);
              elements.abVoteABtn.click();
              assert.strictEqual(H.state.abVotes.length, 1);

              // Switch to report and back to session -> vote MUST be preserved!
              H.switchBlindSubView("report");
              H.switchBlindSubView("session");
              assert.strictEqual(H.state.abVotes.length, 1, "Switching blind sub-views must NOT wipe A/B votes");

              // MUSHRA HOLD screening/promotion blocks apply; switching 5level -> slider100 drops in-flight calibration & clears approved report
              elements.protoMushraBtn.click();
              await new Promise((r) => setTimeout(r, 30));
              assert.ok(H.state.mushraTrial && H.state.mushraTrial.stimuli.length === 4);
              H.state.mushraScores = { c1: 70, c2: 50, hidden_ref: 70, hidden_anchor_3500: 30 };

              // Start calibration -> returns HOLD (promoted: false) -> apply MUST stay disabled
              const calHoldP = H.runBlindCalibration();
              await new Promise((r) => setTimeout(r, 10));
              pendingCalibResolve({
                ok: true,
                json: async () => ({
                  ok: true,
                  screening: { accepted: true, passed: true, status: "PASS" },
                  calibration: { promoted: false, new_weights: { naturalness: 0.5, acoustic: 0.2, intelligibility: 0.15, stability: 0.15 } },
                }),
              });
              await calHoldP;
              assert.strictEqual(elements.applyCalibratedWeightsBtn.disabled, true, "HOLD (promoted=false) MUST disable applyCalibratedWeightsBtn");

              // Now return PASS + promoted=true under 5-level -> apply enabled -> switch to slider100 MUST invalidate!
              const calPassP = H.runBlindCalibration();
              await new Promise((r) => setTimeout(r, 10));
              pendingCalibResolve({
                ok: true,
                json: async () => ({
                  ok: true,
                  screening: { accepted: true, passed: true, status: "PASS" },
                  calibration: { promoted: true, new_weights: { naturalness: 0.5, acoustic: 0.2, intelligibility: 0.15, stability: 0.15 } },
                }),
              });
              await calPassP;
              assert.strictEqual(elements.applyCalibratedWeightsBtn.disabled, false);

              // Switch 5-level -> slider100 MUST invalidate report & disable apply button
              elements.mushraSliderBtn.click();
              assert.strictEqual(H.state.calibrationReport, null, "Switching 5level -> slider100 MUST clear calibrationReport");
              assert.strictEqual(elements.applyCalibratedWeightsBtn.disabled, true, "Switching 5level -> slider100 MUST disable apply button");

              // In-flight calibration request resolved AFTER rating-style switch MUST be discarded
              const calStaleP = H.runBlindCalibration();
              await new Promise((r) => setTimeout(r, 10));
              elements.mushra5LevelBtn.click(); // bumps blindCalibSeq while request is in flight
              pendingCalibResolve({
                ok: true,
                json: async () => ({
                  ok: true,
                  screening: { accepted: true, passed: true, status: "PASS" },
                  calibration: { promoted: true, new_weights: { naturalness: 0.55, acoustic: 0.15, intelligibility: 0.15, stability: 0.15 } },
                }),
              });
              await calStaleP;
              assert.strictEqual(H.state.calibrationReport, null, "Stale in-flight calibration response MUST be discarded after rating-style switch");

              // 6. Latency Hero empty state & waveform-only & static ZIP disable
              H.state.latency.activeSessionData = null;
              H.renderLatencyHero();
              assert.strictEqual(elements.latencyPlayInBtn.disabled, true);
              assert.strictEqual(elements.latencyPlayOutBtn.disabled, true);
              assert.strictEqual(elements.latencyReanalyzeBtn.disabled, true);
              assert.strictEqual(elements.latencyReportHtmlBtn.disabled, true);
              assert.strictEqual(elements.latencyExportZipBtn.disabled, true);

              // Waveform-only static stub MUST NOT enable play buttons
              H.state.latency.activeSessionData = { latency: { status: "approximate", latency_ms: 42 }, input_waveform: [0.1, 0.2], output_waveform: [0.1, 0.2] };
              H.renderLatencyHero();
              assert.strictEqual(elements.latencyPlayInBtn.disabled, true);
              assert.strictEqual(elements.latencyPlayOutBtn.disabled, true);

              // Static mode disables ZIP import button
              H.state.mode = "static";
              H.renderLatencyModeAndControls();
              assert.strictEqual(elements.latencyImportZipBtn.disabled, true);

              console.log("WEB_V0721_UI_LOGIC_OK");
            })().catch((e) => { console.error(e); process.exit(1); });
            """
        ).strip()

        proc = subprocess.run([node_bin, "-e", probe, app_js], capture_output=True, text=True, timeout=30)
        self.assertEqual(proc.returncode, 0, f"Web v0.72.1 probe failed:\nSTDOUT:\n{proc.stdout}\nSTDERR:\n{proc.stderr}")
        self.assertIn("WEB_V0721_UI_LOGIC_OK", proc.stdout)


if __name__ == "__main__":
    unittest.main()
