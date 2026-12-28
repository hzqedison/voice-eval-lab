from __future__ import annotations

import json
import math
import os
import shutil
import struct
import subprocess
import sys
import tempfile
import threading
import unittest
import urllib.error
import urllib.request
import wave
from pathlib import Path
from unittest import mock

import yaml

os.environ.setdefault("VC_EVAL_NO_SPLASH", "1")
os.environ.setdefault("VC_EVAL_NO_UPDATE_CHECK", "1")

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))


def _load_cfg() -> dict:
    with open(ROOT / "config.yaml", "r", encoding="utf-8") as f:
        return yaml.safe_load(f)


def _write_wav(path: Path, freq: float = 240.0, dur: float = 0.5, sr: int = 16000) -> Path:
    n = int(dur * sr)
    frames = bytearray()
    for i in range(n):
        v = int(0.25 * 32767 * math.sin(2.0 * math.pi * freq * i / sr))
        frames.extend(struct.pack("<h", v))
    with wave.open(str(path), "wb") as wf:
        wf.setnchannels(1)
        wf.setsampwidth(2)
        wf.setframerate(sr)
        wf.writeframes(bytes(frames))
    return path


class TestV0722UiAuditFixes(unittest.TestCase):
    def test_desktop_blind_stale_preview_inflight_race_domain_cache_and_row_types(self) -> None:
        from PySide6.QtWidgets import QApplication
        from vc_eval.engine import SampleEvalResult

        import gui_app

        _ = QApplication.instance() or QApplication([])
        cfg = _load_cfg()
        win = gui_app.VCEvalMainWindow(cfg)
        try:
            cmp_tab = win.tab_compare
            btab = win.tab_blind
            wf_eval = win.wf_eval

            with tempfile.TemporaryDirectory() as td:
                p_a = _write_wav(Path(td) / "song_a.wav", 260.0)
                p_b = _write_wav(Path(td) / "song_b.wav", 330.0)
                p_sp = _write_wav(Path(td) / "talk_c.wav", 190.0)

                def _make_res(path: Path, name: str, ctype: str, nat: float, aco: float) -> SampleEvalResult:
                    return SampleEvalResult(
                        name=name,
                        path=str(path),
                        group=name,
                        is_source=False,
                        content_type=ctype,
                        grade="A",
                        dsp={},
                        raw_metrics={},
                        engine_scores={"utmos": nat, "dnsmos": aco},
                        dim_scores={
                            "naturalness": nat,
                            "acoustic": aco,
                            "intelligibility": 4.0,
                            "stability": 4.0,
                        },
                        timelines={},
                        total_score=round((nat + aco) / 2.0, 3),
                        asr_text=None,
                        asr_diff=None,
                        diagnostics=[],
                    )

                # 1. Domain-isolated eval_cache: same file cached under speech is a cache miss under singing
                res_a_sp = _make_res(p_a, "SongA", "speech", 4.6, 3.8)
                res_b_sp = _make_res(p_b, "SongB", "speech", 3.4, 4.2)
                btab.cache_eval_results([res_a_sp, res_b_sp], content_type="speech")
                self.assertIsNotNone(btab._get_cached_record_for_domain(str(p_a.resolve()), "speech"))
                self.assertIsNone(btab._get_cached_record_for_domain(str(p_a.resolve()), "singing"))

                # 2. Top dropdown stays 'speech', but two Compare rows are explicitly 'singing'
                idx_sp = cmp_tab.cmb_content_type.findData("speech")
                if idx_sp >= 0:
                    cmp_tab.cmb_content_type.setCurrentIndex(idx_sp)
                cmp_tab.vc_list.clear()
                cmp_tab.vc_list._append_row(str(p_a), "SongA", content_type="singing")
                cmp_tab.vc_list._append_row(str(p_b), "SongB", content_type="singing")
                cmp_tab.set_weight_edit_domain("speech")
                speech_w_before = cmp_tab.get_speech_weights()
                singing_w_before = cmp_tab.get_singing_weights()

                btab.set_eval_mode("ab")
                btab._load_from_compare()
                self.assertEqual(len(btab.trials), 1)
                self.assertEqual(btab._resolve_active_blind_content_type(), "singing")
                btab.trials[0]["vote"] = "A"

                # Because only speech cache exists, _start_reveal_and_calibrate MUST request singing worker!
                spawned_cfgs = []

                class _FakeWorker:
                    def __init__(self, run_cfg, items, **_kw):
                        spawned_cfgs.append((run_cfg, items))
                        self.progress = mock.MagicMock()
                        self.finished_ok = mock.MagicMock()
                        self.failed = mock.MagicMock()
                        self.finished = mock.MagicMock()
                        self._running = True

                    def isRunning(self):
                        return self._running

                    def start(self):
                        pass

                with mock.patch("vc_eval.gui.tab_blind.EvalWorker", side_effect=_FakeWorker):
                    btab._start_reveal_and_calibrate()
                self.assertEqual(len(spawned_cfgs), 1)
                self.assertEqual(spawned_cfgs[0][0]["runtime"]["content_type"], "singing")
                self.assertEqual(spawned_cfgs[0][1][0]["content_type"], "singing")
                self.assertTrue(btab.is_calibrating())

                # 3. Mid-flight race: switch mode while worker running -> stale completion MUST NOT overwrite calibration
                stale_worker = btab.worker
                btab.set_eval_mode("mushra")
                self.assertFalse(btab.is_calibrating())
                res_a_sg = _make_res(p_a, "SongA", "singing", 4.8, 4.5)
                res_b_sg = _make_res(p_b, "SongB", "singing", 3.2, 3.3)
                with mock.patch.object(btab, "sender", return_value=stale_worker):
                    btab._on_missing_eval_done([res_a_sg, res_b_sg])
                # Stale worker still populated singing cache, but MUST NOT set last_fit or enable btn_apply!
                self.assertIsNotNone(btab._get_cached_record_for_domain(str(p_a.resolve()), "singing"))
                self.assertIsNone(btab.last_fit)
                self.assertFalse(btab.btn_apply.isEnabled())

                # 4. Now switch back to A/B and calibrate with singing cache already populated ->
                #    MUST use singing_weights as baseline, and applying MUST update singing_weights ONLY (not speech)!
                btab.set_eval_mode("ab")
                btab.worker = None
                captured_fit_cfgs = []
                new_singing_w = {"naturalness": 0.45, "acoustic": 0.30, "intelligibility": 0.08, "stability": 0.17}

                def _fake_fit(records, votes, fit_cfg, **_kw):
                    captured_fit_cfgs.append((list(records), dict(fit_cfg)))
                    return {
                        "old_weights": dict(fit_cfg["weights"]),
                        "new_weights": dict(new_singing_w),
                        "promoted": True,
                        "before_acc": 50.0,
                        "after_acc": 100.0,
                        "cv_before_acc": 50.0,
                        "cv_after_acc": 100.0,
                        "srcc_before": 0.2,
                        "srcc_after": 0.9,
                        "ktau_after": 0.9,
                        "eng_accs": {"utmos": 100.0},
                    }

                with mock.patch("vc_eval.gui.tab_blind.fit_weights_from_votes", side_effect=_fake_fit):
                    btab._start_reveal_and_calibrate()
                self.assertEqual(len(captured_fit_cfgs), 1)
                used_records, used_cfg = captured_fit_cfgs[0]
                self.assertEqual(used_cfg["runtime"]["content_type"], "singing")
                self.assertEqual(used_cfg["weights"], singing_w_before)
                self.assertTrue(all(r.get("content_type") == "singing" for r in used_records))
                self.assertEqual(btab.get_last_fit_content_type(), "singing")
                self.assertTrue(btab.can_apply_calibration())

                # Verify Guided Step 3 shows calib HTML, and invalidating clears BOTH txt_cal and txt_preview
                win._refresh_wf_eval_context()
                self.assertTrue(wf_eval._preview_showing_calib)
                self.assertIn("45.0%", wf_eval.txt_preview.toPlainText())

                # Guard while CompareTab is running: _apply_calibrated_weights MUST NOT emit or overwrite
                cmp_tab._eval_running = True
                with mock.patch("vc_eval.gui.tab_blind.QMessageBox.information") as m_info:
                    btab._apply_calibrated_weights()
                m_info.assert_not_called()
                self.assertEqual(cmp_tab.get_singing_weights(), singing_w_before)
                cmp_tab._eval_running = False

                # Apply while CompareTab editor is on SPEECH -> MUST apply to SINGING only!
                cmp_tab.set_weight_edit_domain("speech")
                cal_out = Path(td) / "config_calibrated.yaml"
                with (
                    mock.patch("vc_eval.gui.tab_blind.ROOT_DIR", Path(td)),
                    mock.patch("vc_eval.gui.tab_blind.QMessageBox.information"),
                ):
                    btab._apply_calibrated_weights()
                self.assertEqual(cmp_tab.get_speech_weights(), speech_w_before)
                self.assertAlmostEqual(cmp_tab.get_singing_weights()["naturalness"], 0.45, places=2)
                saved_cfg = yaml.safe_load(cal_out.read_text(encoding="utf-8"))
                self.assertAlmostEqual(saved_cfg["singing_weights"]["naturalness"], 0.45, places=2)

                # Invalidating calibration MUST clear stale txt_cal AND Guided Step 3 txt_preview!
                btab._invalidate_calibration()
                self.assertNotIn("45.0%", btab.txt_cal.toPlainText())
                self.assertNotIn("45.0%", wf_eval.txt_preview.toPlainText())
                self.assertFalse(wf_eval._preview_showing_calib)

                # Machine eval summary from set_done() MUST NOT be clobbered by empty calib_html refresh!
                wf_eval.set_done("<p>MACHINE_SUMMARY_MARKER</p>")
                win._refresh_wf_eval_context()
                self.assertIn("MACHINE_SUMMARY_MARKER", wf_eval.txt_preview.toPlainText())

                # 5. Mixed speech + singing items MUST be blocked from combined calibration
                cmp_tab.vc_list.clear()
                cmp_tab.vc_list._append_row(str(p_a), "SongA", content_type="singing")
                cmp_tab.vc_list._append_row(str(p_sp), "TalkC", content_type="speech")
                btab._load_from_compare()
                btab.trials[0]["vote"] = "A"
                self.assertEqual(btab._resolve_active_blind_content_type(), "mixed")
                failed_msgs = []
                btab.calibration_failed.connect(failed_msgs.append)
                btab._start_reveal_and_calibrate()
                self.assertTrue(len(failed_msgs) >= 1)
                self.assertIsNone(btab.last_fit)
                self.assertFalse(btab.btn_apply.isEnabled())
        finally:
            win.close()

    def test_web_mushra_null_and_zero_gating_async_rebuild_cross_domain_and_locks(self) -> None:
        node = shutil.which("node")
        if not node:
            self.skipTest("node not installed")

        js_script = r"""
const fs = require("fs");
const vm = require("vm");

const appCode = fs.readFileSync(process.env.APP_JS_PATH, "utf8");
const elements = new Map();

class FakeClassList {
  constructor() { this.set = new Set(); }
  add(...xs) { xs.forEach((x) => this.set.add(x)); }
  remove(...xs) { xs.forEach((x) => this.set.delete(x)); }
  toggle(x, force) {
    if (force === undefined) { if (this.set.has(x)) this.set.delete(x); else this.set.add(x); }
    else if (force) this.set.add(x); else this.set.delete(x);
  }
  contains(x) { return this.set.has(x); }
}

class FakeEl {
  constructor(id = "", tag = "div", attrs = {}) {
    this.id = id;
    this.tagName = tag.toUpperCase();
    this.attrs = { ...attrs };
    this.style = {};
    this.dataset = {};
    this.classList = new FakeClassList();
    this.listeners = {};
    this.children = [];
    this.disabled = false;
    this.hidden = false;
    this.checked = false;
    this.value = "";
    this.textContent = "";
    this._innerHTML = "";
    this.nextElementSibling = { textContent: "" };
    this.clickCount = 0;
  }
  get innerHTML() { return this._innerHTML; }
  set innerHTML(v) { this._innerHTML = String(v); }
  setAttribute(k, v) { this.attrs[k] = String(v); }
  getAttribute(k) { return this.attrs[k] ?? null; }
  addEventListener(ev, fn) { (this.listeners[ev] ||= []).push(fn); }
  dispatch(ev, extra = {}) {
    const e = { target: this, preventDefault() {}, stopPropagation() {}, ...extra };
    (this.listeners[ev] || []).forEach((fn) => fn(e));
  }
  click() {
    this.clickCount += 1;
    if (this.disabled) return;
    this.dispatch("click");
  }
  querySelector(sel) {
    if (sel === "span") return new FakeEl("", "span");
    return null;
  }
  querySelectorAll(sel) {
    if (this.id === "mushraStimuliList" && sel === "[data-mushra-5]") return this._m5 || [];
    if (this.id === "mushraStimuliList" && sel === "[data-mushra-sl]") return this._msl || [];
    if (this.id === "mushraStimuliList" && sel === "[data-mushra-timbre]") return this._mt || [];
    if (this.id === "mushraStimuliList" && sel === "[data-mushra-play]") return [];
    if (this.id === "samplesAttachedList" && sel === "[data-rm-sample]") return this._rmBtns || [];
    return [];
  }
  getContext() {
    return {
      clearRect() {}, fillRect() {}, strokeRect() {}, beginPath() {}, closePath() {}, moveTo() {}, lineTo() {}, stroke() {},
      arc() {}, fill() {}, save() {}, restore() {}, setLineDash() {}, fillText() {}, setTransform() {}, scale() {}, translate() {},
      measureText() { return { width: 10 }; },
      createLinearGradient() { return { addColorStop() {} }; },
    };
  }
  getBoundingClientRect() { return { left: 0, top: 0, width: 320, height: 120 }; }
  setPointerCapture() {}
  scrollIntoView() {}
}

function getEl(id, tag = "div", attrs = {}) {
  if (!elements.has(id)) elements.set(id, new FakeEl(id, tag, attrs));
  return elements.get(id);
}

const knownIds = [
  "appVersionBadge","modeBadge","modeBadgeText","globalWeightPill","rankAuditHeaderPill","shareRouteBtn","helpModalBtn",
  "closeRulesModalBtn","rulesModal","themeToggleBtn","themeToggleLabel","themeSunIcon","themeMoonIcon","langSelect",
  "modeSrcVsVcBtn","modeDirectPkBtn","sourceRefSection","micDrawerToggleBtn","micRecorderDrawer","micRecordBtn","micTargetSelect",
  "sidebarToggleBtn","evalSidebar","evalWorkbench","sourceDropZone","samplesDropZone","sourceFileInput","samplesFileInput",
  "sourceFilePill","samplesAttachedList","sampleCountBadge","addSampleQuickBtn","loadDemoSamplesBtn","runEvalBtn","stopEvalBtn",
  "clearEvalBtn","exportCertBtn","copyAiLogBtn","sendToBlindBtn","retryEvalBtn","mobileRerunBtn","mobileBlindBtn",
  "errorModifyBtn","mobileModifyBtn","evalAccessTokenInput","evalAuthErrorBanner","jumpToEnginesWhitepaperBtn",
  "timelineCanvasWrap","timelinePrevAnomalyBtn","timelineNextAnomalyBtn","timelineSamplePills","timelineAnomalyCount",
  "timelineAnomaliesList","evalPresetSelect","evalContentSelect","evalLangSelect","evalVoipSelect","resetWeightsBtn",
  "recomputeStatusLabel","evalDiagCardsGrid","evalErrorBanner","evalRankTableBody","quickStartStrip","dismissQuickStartBtn",
  "blindSourceSelect","protoAbBtn","protoMushraBtn","rebuildBlindTrialBtn","mushra5LevelBtn","mushraSliderBtn",
  "mushra2dCheckbox","mushraAnchorCheckbox","mushraPlayRefBtn","abVoteABtn","abVoteTieBtn","abVoteBBtn","runCalibrateBtn",
  "applyCalibratedWeightsBtn","blindAbContainer","blindMushraContainer","mushraOptionsBar","abPairTitle","abProgressPill",
  "abPairGrid","abTrialsBody","mushraStimuliList","mushraTrialIdPill","calibrationReportEmpty","calibrationReportBody",
  "calScreeningBadge","calScreeningMetrics","calTimbreAlerts","calRevealedBody","calEloList","calEngineAgreeBars",
  "calWeightsDiffLine","calShiftBody","blindViewSession","blindViewReport","blindViewAudit","dockPlayBtn","dockStopBtn",
  "dockAbFlashBtn","dockActiveTrack","dockTimecode","dockLoudnessBtn","dockLoopBtn","dockWaveformCanvas","dockWaveformWrap",
  "arenaScenarioSelect","arenaBlindBtn","arenaRevealBtn","arenaCardGrid","enginesSearchInput","enginesGrid",
  "latencyImportZipBtn","latencyImportZipInput","latencyPlayOriginBtn","latencyPlayTargetBtn","latencyPlayDualBtn",
  "latencyStopDualBtn","latencySaveClipBtn","toastContainer"
];
knownIds.forEach((id) => getEl(id));
getEl("evalPresetSelect").value = "balanced";
getEl("evalContentSelect").value = "speech";
getEl("evalLangSelect").value = "zh";
getEl("evalVoipSelect").value = "none";
getEl("blindSourceSelect").value = "sc_speech";

const rmChip1 = new FakeEl("removeSourceBtn", "button");
const rmChip2 = new FakeEl("rmSample0", "button");
const docQueryAll = (sel) => {
  if (sel === ".remove-chip-btn") return [rmChip1, rmChip2];
  return [];
};

const fetchCalls = [];
let pendingMushraResolve = null;
let pendingCalibResolve = null;
let holdCalibPromise = false;

const showcasePayload = {
  scenarios: [
    {
      id: "sc_speech",
      content_type: "speech",
      title: { zh: "Speech Demo", en: "Speech Demo" },
      source: { id: "src", name: "Source", audio_url: "/m/src.wav", waveform: [0.1, 0.2], duration_sec: 2.0 },
      candidates: [
        { id: "c1", brand_name: "Alpha", content_type: "speech", audio_url: "/m/a.wav", waveform: [0.2], duration_sec: 2.0, total_score: 4.2, dim_scores: { naturalness: 4.5, acoustic: 4.0, intelligibility: 4.1, stability: 4.0 }, engine_scores: { utmos: 4.5 } },
        { id: "c2", brand_name: "Beta", content_type: "speech", audio_url: "/m/b.wav", waveform: [0.2], duration_sec: 2.0, total_score: 3.8, dim_scores: { naturalness: 3.5, acoustic: 4.2, intelligibility: 3.9, stability: 3.8 }, engine_scores: { utmos: 3.5 } },
      ],
    },
    {
      id: "sc_sing",
      content_type: "singing",
      title: { zh: "Singing Demo", en: "Singing Demo" },
      source: { id: "src2", name: "VocalSrc", audio_url: "/m/s2.wav", waveform: [0.1, 0.2], duration_sec: 2.0 },
      candidates: [
        { id: "s1", brand_name: "SingA", content_type: "singing", audio_url: "/m/sa.wav", waveform: [0.2], duration_sec: 2.0, total_score: 4.4, dim_scores: { naturalness: 4.6, acoustic: 4.3, intelligibility: 4.0, stability: 4.5 }, engine_scores: { singmos: 4.6 } },
        { id: "s2", brand_name: "SingB", content_type: "singing", audio_url: "/m/sb.wav", waveform: [0.2], duration_sec: 2.0, total_score: 3.7, dim_scores: { naturalness: 3.4, acoustic: 3.9, intelligibility: 3.8, stability: 3.7 }, engine_scores: { singmos: 3.4 } },
      ],
    },
  ],
};

const fakeFetch = async (url, opts = {}) => {
  const body = opts.body ? JSON.parse(opts.body) : null;
  fetchCalls.push({ url, body });
  if (url.startsWith("/api/health")) {
    return { ok: true, status: 200, json: async () => ({ ok: true, mode: "server", ready_engines: 15, total_engines: 22 }) };
  }
  if (url.startsWith("/api/showcase")) {
    return { ok: true, status: 200, json: async () => showcasePayload };
  }
  if (url.startsWith("/api/rules-breakdown")) {
    return { ok: true, status: 200, json: async () => ({ ok: true, groups: [] }) };
  }
  if (url.startsWith("/api/recompute")) {
    return {
      ok: true, status: 200,
      json: async () => ({
        ok: true,
        samples: (body.samples || []).map((s) => ({ ...s, total_score: Number(((s.total_score || 3.5) + 0.11).toFixed(3)) })),
      }),
    };
  }
  if (url.startsWith("/api/blind/mushra-trial")) {
    const data = await new Promise((resolve) => {
      pendingMushraResolve = () => resolve({
        ok: true,
        trial_id: "T_MUSHRA_1",
        source_audio_url: "/m/src.wav",
        stimuli: [
          { id: "st_1", blind_label: "S1", true_name: "Alpha", is_anchor: false, is_reference: false, audio_url: "/m/a.wav" },
          { id: "st_2", blind_label: "S2", true_name: "Beta", is_anchor: false, is_reference: false, audio_url: "/m/b.wav" },
          { id: "st_a", blind_label: "S3", true_name: "Anchor", is_anchor: true, is_reference: false, audio_url: "/m/an.wav" },
        ],
      });
    });
    return { ok: true, status: 200, json: async () => data };
  }
  if (url.startsWith("/api/blind/calibrate")) {
    const makeResp = () => ({
      ok: true,
      content_type: body.content_type || "speech",
      screening: { accepted: true, passed: true, anchor_mean: 20, ref_mean: 95, reliability_pct: 95 },
      calibration: {
        matched_pairs: 2,
        promoted: true,
        old_weights: body.current_weights,
        new_weights: { naturalness: 0.42, acoustic: 0.28, intelligibility: 0.15, stability: 0.15 },
      },
      revealed_stimuli: [],
      preview_rows: [],
    });
    if (holdCalibPromise) {
      const data = await new Promise((resolve) => { pendingCalibResolve = () => resolve(makeResp()); });
      return { ok: true, status: 200, json: async () => data };
    }
    return { ok: true, status: 200, json: async () => makeResp() };
  }
  return { ok: true, status: 200, json: async () => ({ ok: true }) };
};

const toasts = [];
const sandbox = {
  console, Math, JSON, Date, Set, Map, Array, Object, Number, String, Boolean, Promise, RegExp, Error, URLSearchParams,
  setTimeout, clearTimeout, requestAnimationFrame: () => 1, cancelAnimationFrame: () => {},
  fetch: fakeFetch,
  localStorage: { _m: {}, getItem(k) { return this._m[k] ?? null; }, setItem(k, v) { this._m[k] = String(v); } },
  sessionStorage: { _m: {}, getItem(k) { return this._m[k] ?? null; }, setItem(k, v) { this._m[k] = String(v); } },
  navigator: { language: "zh-CN", clipboard: { writeText: async () => {} } },
  location: { hash: "", href: "http://127.0.0.1/", origin: "http://127.0.0.1", pathname: "/" },
  history: { replaceState() {}, pushState() {} },
  addEventListener() {},
  getComputedStyle: () => ({ getPropertyValue: () => "#18181B" }),
  matchMedia: () => ({ matches: false, addEventListener() {} }),
  document: {
    documentElement: new FakeEl("html", "html"),
    body: new FakeEl("body", "body"),
    getElementById: (id) => getEl(id),
    querySelector: (sel) => {
      if (sel.startsWith("#")) return getEl(sel.slice(1));
      return null;
    },
    querySelectorAll: docQueryAll,
    createElement: (tag) => new FakeEl("", tag),
    addEventListener(ev, fn) { if (ev === "DOMContentLoaded") this._dcl = fn; },
  },
};
sandbox.window = sandbox;

// Expose internal test hook right before IIFE closes
const patched = appCode.replace(
  /\n\}\)\(\);\s*$/,
  `\nwindow.__TEST__ = { state, setEvalRunningUi, renderEvalAttachments, renderTimelineSubTab, buildBlindSession, renderMushraList, runBlindCalibration, syncBlindCalibrateButton, hasCurrentBlindRatings, getBlindCalibrationBaselineWeights, resolveBlindDataset, toasts: () => document.getElementById("toastContainer").innerHTML };\n})();\n`
);

vm.runInNewContext(patched, sandbox);
const T = sandbox.__TEST__;

async function run() {
  if (sandbox.document._dcl) sandbox.document._dcl();
  await new Promise((r) => setTimeout(r, 80));

  // A. Empty workspace disables clearEvalBtn & 0-anomaly timeline disables prev/next buttons
  T.renderEvalAttachments();
  if (!getEl("clearEvalBtn").disabled) throw new Error("clearEvalBtn must be disabled when empty");
  T.renderTimelineSubTab([{ name: "Clean", is_source: false, timelines: { t: [0, 1], rms: [-20, -20] }, anomalies: [] }]);
  if (!getEl("timelinePrevAnomalyBtn").disabled || !getEl("timelineNextAnomalyBtn").disabled) {
    throw new Error("Timeline prev/next anomaly buttons must be disabled when 0 anomalies");
  }

  // B. Active eval locks remove chips, mic controls, dropzones, and blocks dropzone clicks
  T.state.evalSourceFile = { name: "src.wav", size: 1024 };
  T.state.evalSampleFiles = [{ name: "a.wav", size: 1024 }];
  T.state.evalRunning = true;
  T.setEvalRunningUi(true);
  if (!rmChip1.disabled || !rmChip2.disabled) throw new Error("remove-chip-btn must be disabled during evalRunning");
  if (!getEl("micDrawerToggleBtn").disabled || !getEl("micTargetSelect").disabled) throw new Error("mic controls must be disabled during evalRunning");
  if (!getEl("sourceDropZone").classList.contains("is-disabled")) throw new Error("sourceDropZone must have is-disabled class");
  const prevClicks = getEl("sourceFileInput").clickCount;
  getEl("sourceDropZone").dispatch("click");
  if (getEl("sourceFileInput").clickCount !== prevClicks) throw new Error("sourceDropZone click must be ignored during evalRunning");
  T.state.evalRunning = false;
  T.setEvalRunningUi(false);

  // C. Blind A/B empty votes -> runCalibrateBtn disabled
  T.state.mode = "server";
  T.state.modeConfirmed = true;
  T.state.showcase = showcasePayload;
  T.state.blindSourceKey = "sc_speech";
  T.state.blindProtocol = "ab";
  await T.buildBlindSession(true);
  if (!getEl("runCalibrateBtn").disabled) throw new Error("A/B runCalibrateBtn must be disabled at 0 votes");

  // D. Blind MUSHRA async rebuild clears old trial/scores & disables runCalibrateBtn while pending,
  //    then null-init stays disabled, and legitimate 0 score ENABLES it!
  T.state.blindProtocol = "mushra";
  const rebuildPromise = T.buildBlindSession(true);
  if (T.state.mushraTrial !== null) throw new Error("mushraTrial must be cleared before async fetch resolves");
  if (!getEl("runCalibrateBtn").disabled) throw new Error("runCalibrateBtn must be disabled during pending MUSHRA fetch");
  const calCallsBeforePending = fetchCalls.filter((c) => c.url.includes("/api/blind/calibrate")).length;
  await T.runBlindCalibration();
  if (fetchCalls.filter((c) => c.url.includes("/api/blind/calibrate")).length !== calCallsBeforePending) {
    throw new Error("Clicking calibrate during pending MUSHRA rebuild must NOT POST");
  }
  pendingMushraResolve();
  await rebuildPromise;
  // All scores are initialized to null -> MUST STILL BE DISABLED!
  if (!getEl("runCalibrateBtn").disabled) throw new Error("MUSHRA runCalibrateBtn must stay disabled when all scores are null");
  // Set score = 0 (legitimate boundary!) -> MUST ENABLE!
  T.state.mushraScores["st_1"] = 0;
  T.syncBlindCalibrateButton();
  if (getEl("runCalibrateBtn").disabled) throw new Error("MUSHRA runCalibrateBtn must enable when score is 0");

  // E. Cross-domain chain: Speech evalResult -> switch sidebar to singing_pro -> calibrate speech blind ->
  //    MUST send content_type="speech" & SPEECH baseline weights, and Apply MUST reconcile back to speech & recompute!
  T.state.evalResult = {
    isDemo: false,
    certificate: { content_type: "speech" },
    applied_weights: { naturalness: 0.30, acoustic: 0.30, intelligibility: 0.20, stability: 0.20 },
    applied_deid_mode: "standard",
    samples: [
      { id: "c1", name: "Alpha", is_source: false, content_type: "speech", audio_url: "/m/a.wav", total_score: 4.1, dim_scores: { naturalness: 4.5, acoustic: 4.0, intelligibility: 4.0, stability: 4.0 }, engine_scores: { utmos: 4.5 } },
      { id: "c2", name: "Beta", is_source: false, content_type: "speech", audio_url: "/m/b.wav", total_score: 3.7, dim_scores: { naturalness: 3.5, acoustic: 4.1, intelligibility: 3.8, stability: 3.7 }, engine_scores: { utmos: 3.5 } },
    ],
  };
  T.state.blindSourceKey = "current_eval";
  T.state.blindProtocol = "ab";
  await T.buildBlindSession(true);
  // Switch sidebar to singing_pro (creates pendingCrossDomain = true)
  getEl("evalPresetSelect").value = "singing_pro";
  getEl("evalPresetSelect").dispatch("change");
  if (!T.state.pendingCrossDomain) throw new Error("Expected pendingCrossDomain after switching to singing_pro");

  // Vote A on speech blind pair and calibrate with double-click lock test!
  getEl("abVoteABtn").click();
  holdCalibPromise = true;
  const p1 = T.runBlindCalibration();
  if (!getEl("runCalibrateBtn").disabled) throw new Error("runCalibrateBtn must lock during in-flight calibration");
  const p2 = T.runBlindCalibration(); // duplicate call while in-flight
  pendingCalibResolve();
  await Promise.all([p1, p2]);
  holdCalibPromise = false;

  const calPosts = fetchCalls.filter((c) => c.url.includes("/api/blind/calibrate"));
  if (calPosts.length !== 1) throw new Error("Double-click must only trigger 1 /api/blind/calibrate POST, got " + calPosts.length);
  if (calPosts[0].body.content_type !== "speech") throw new Error("Expected content_type=speech in calibrate POST, got " + calPosts[0].body.content_type);
  if (Math.abs(calPosts[0].body.current_weights.naturalness - 0.30) > 1e-6) {
    throw new Error("Calibration used wrong singing sidebar weight instead of speech baseline: " + JSON.stringify(calPosts[0].body.current_weights));
  }
  if (calPosts[0].body.eval_records[0].content_type !== "speech") {
    throw new Error("eval_records must preserve content_type");
  }

  // Click Apply -> MUST reconcile sidebar back to speech and recompute evalResult!
  const recomputesBefore = fetchCalls.filter((c) => c.url.includes("/api/recompute")).length;
  getEl("applyCalibratedWeightsBtn").click();
  await new Promise((r) => setTimeout(r, 260));
  if (getEl("evalContentSelect").value !== "speech") throw new Error("Apply must reconcile evalContentSelect back to speech");
  if (T.state.pendingCrossDomain) throw new Error("pendingCrossDomain must clear after reconciling calibrated speech weights");
  const recomputesAfter = fetchCalls.filter((c) => c.url.includes("/api/recompute")).length;
  if (recomputesAfter <= recomputesBefore) throw new Error("Apply calibrated weights must actually trigger /api/recompute!");

  // F. Cross-domain apply BLOCK: singing blind report MUST NOT apply onto speech evalResult
  T.state.blindSourceKey = "sc_sing";
  await T.buildBlindSession(true);
  getEl("abVoteABtn").click();
  await T.runBlindCalibration();
  const wBeforeBlockedApply = { ...T.state.weights };
  getEl("applyCalibratedWeightsBtn").click();
  if (JSON.stringify(T.state.weights) !== JSON.stringify(wBeforeBlockedApply)) {
    throw new Error("Singing calibration report must NOT overwrite weights when viewing speech evalResult");
  }

  // G. Mixed-domain blind dataset MUST be blocked from calibrating
  T.state.evalResult = {
    isDemo: false,
    samples: [
      { id: "m1", name: "Talk", is_source: false, content_type: "speech", audio_url: "/m/a.wav", total_score: 4.0, dim_scores: {}, engine_scores: {} },
      { id: "m2", name: "Song", is_source: false, content_type: "singing", audio_url: "/m/b.wav", total_score: 4.1, dim_scores: {}, engine_scores: {} },
    ],
  };
  T.state.blindSourceKey = "current_eval";
  await T.buildBlindSession(true);
  getEl("abVoteABtn").click();
  const calCountBeforeMixed = fetchCalls.filter((c) => c.url.includes("/api/blind/calibrate")).length;
  await T.runBlindCalibration();
  if (fetchCalls.filter((c) => c.url.includes("/api/blind/calibrate")).length !== calCountBeforeMixed) {
    throw new Error("Mixed speech+singing dataset must NOT POST /api/blind/calibrate");
  }

  console.log("WEB_V0722_ALL_OK");
}

run().catch((err) => { console.error(err); process.exit(1); });
"""
        with tempfile.TemporaryDirectory() as td:
            script_path = Path(td) / "test_v0722.js"
            script_path.write_text(js_script, encoding="utf-8")
            env = dict(os.environ)
            env["APP_JS_PATH"] = str(ROOT / "vc_eval" / "web" / "static" / "app.js")
            proc = subprocess.run([node, str(script_path)], capture_output=True, text=True, env=env, timeout=30)
            self.assertEqual(proc.returncode, 0, msg=f"STDOUT:\n{proc.stdout}\nSTDERR:\n{proc.stderr}")
            self.assertIn("WEB_V0722_ALL_OK", proc.stdout)

    def test_web_server_blind_calibrate_domain_isolation_and_mixed_rejection(self) -> None:
        from vc_eval.web.server import create_web_server

        opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
        with tempfile.TemporaryDirectory() as td:
            srv = create_web_server(host="127.0.0.1", port=0, cache_dir=Path(td))
            port = srv.server_address[1]
            t = threading.Thread(target=srv.serve_forever, daemon=True)
            t.start()
            try:
                base = f"http://127.0.0.1:{port}"

                # 1. Mixed speech + singing eval_records -> HTTP 400
                mixed_payload = json.dumps({
                    "mode": "ab",
                    "votes": [{"left_name": "Talk", "right_name": "Song", "choice": "A"}],
                    "eval_records": [
                        {"name": "Talk", "content_type": "speech", "total_score": 4.0, "dim_scores": {"naturalness": 4.0}, "engine_scores": {"utmos": 4.0}},
                        {"name": "Song", "content_type": "singing", "total_score": 4.2, "dim_scores": {"naturalness": 4.2}, "engine_scores": {"singmos": 4.2}},
                    ],
                }).encode("utf-8")
                req_mixed = urllib.request.Request(
                    f"{base}/api/blind/calibrate",
                    data=mixed_payload,
                    headers={"Content-Type": "application/json"},
                    method="POST",
                )
                with self.assertRaises(urllib.error.HTTPError) as ctx:
                    opener.open(req_mixed, timeout=10)
                self.assertEqual(ctx.exception.code, 400)

                # 2. Singing eval_records without explicit current_weights -> uses singing baseline & echoes content_type="singing"
                sing_payload = json.dumps({
                    "mode": "ab",
                    "content_type": "singing",
                    "votes": [{"left_name": "SingA", "right_name": "SingB", "choice": "A"}],
                    "eval_records": [
                        {"name": "SingA", "content_type": "singing", "total_score": 4.4, "dim_scores": {"naturalness": 4.6, "acoustic": 4.2, "intelligibility": 3.9, "stability": 4.5}, "engine_scores": {"singmos": 4.6}},
                        {"name": "SingB", "content_type": "singing", "total_score": 3.6, "dim_scores": {"naturalness": 3.4, "acoustic": 3.8, "intelligibility": 3.9, "stability": 3.5}, "engine_scores": {"singmos": 3.4}},
                    ],
                }).encode("utf-8")
                req_sing = urllib.request.Request(
                    f"{base}/api/blind/calibrate",
                    data=sing_payload,
                    headers={"Content-Type": "application/json"},
                    method="POST",
                )
                with opener.open(req_sing, timeout=10) as resp:
                    self.assertEqual(resp.status, 200)
                    body = json.loads(resp.read().decode("utf-8"))
                self.assertTrue(body.get("ok"))
                self.assertEqual(body.get("content_type"), "singing")
                cfg = _load_cfg()
                old_w = body["calibration"]["old_weights"]
                self.assertAlmostEqual(old_w["intelligibility"], float(cfg["singing_weights"]["intelligibility"]), places=2)
            finally:
                srv.shutdown()
                srv.server_close()


if __name__ == "__main__":
    unittest.main()
