"""v0.70.1 regression suite covering P0-1..P0-4, P1-1, P1-2, P1-6, and P2-1."""

from __future__ import annotations

import copy
import json
import os
from pathlib import Path
import shutil
import subprocess
import tempfile
import unittest
from unittest import mock

import numpy as np
import soundfile as sf

ROOT_DIR = Path(__file__).resolve().parent.parent


def _write_wav(path: Path, samples: np.ndarray, sr: int = 16000) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    sf.write(str(path), samples, sr, subtype="PCM_16")


def _make_base_cfg() -> dict:
    return {
        "runtime": {"content_type": "speech", "language": "zh", "voip_profile": "none"},
        "weights": {"naturalness": 0.30, "acoustic": 0.30, "intelligibility": 0.20, "stability": 0.20},
        "singing_weights": {"naturalness": 0.35, "acoustic": 0.25, "intelligibility": 0.10, "stability": 0.30},
        "sub_weights": {
            "g1_utmos": 0.32,
            "g1_scoreq": 0.24,
            "g1_distillmos": 0.10,
            "g1_singmos": 0.42,
            "g2_nisqa": 0.40,
            "g2_dnsmos": 0.35,
            "g2_squim": 0.25,
            "g2_dnsmos_pro": 0.12,
            "g3_qwen3_asr": 1.0,
            "g3_asr": 1.0,
            "g4_campp": 0.30,
            "g4_redimnet2": 0.25,
            "g4_emotion": 0.15,
            "g4_prosody": 0.15,
            "g4_sing_pitch": 0.40,
        },
        "penalties": {"enabled": True},
        "deid_gate": {"enabled": True, "mode": "standard"},
        "pairwise": {"dimension_tie_margin": 0.05, "total_tie_margin": 0.04},
    }


def _make_complete_sample(
    name: str,
    *,
    group: str = "sysA",
    is_source: bool = False,
    content_type: str = "speech",
    utmos: float = 4.2,
    nisqa: float = 4.3,
    cer: float = 0.01,
    timbre: float = 0.90,
    src_sim: float | None = 0.18,
    path: str | None = None,
) -> "SampleEvalResult":
    from vc_eval.scoring import SampleEvalResult

    r = SampleEvalResult(
        name=name,
        path=path or f"{name}.wav",
        group=group,
        is_source=is_source,
        content_type=content_type,
    )
    r.raw_metrics = {
        "utmosv2_mos": utmos,
        "singmos_mos": utmos if content_type == "singing" else None,
        "nisqa_mos": nisqa,
        "nisqa_col": nisqa,
        "nisqa_dis": nisqa,
        "nisqa_noi": nisqa,
        "dns_sig": 4.1,
        "dns_bak": 4.2,
        "dns_ovr": 4.0,
        "asr_cer": cer,
        "timbre_consistency_mean": timbre,
        "src_speaker_sim": None if is_source else src_sim,
        "sing_break_pct": 1.5 if content_type == "singing" else None,
        "sing_pitch_jitter_st": 0.25 if content_type == "singing" else None,
    }
    r.dsp = {
        "orig_sr": 48000,
        "duration_sec": 4.0,
        "rms_db": -20.0,
        "active_rms_db": -19.5,
        "peak_db": -3.0,
        "clip_pct": 0.0,
        "mid_hnr_db": 2.5,
        "cpps_db": 13.0,
    }
    return r


class TestV0701ReliabilityAndComparability(unittest.TestCase):
    def test_p0_1_p1_6_p2_1_web_dsp_silence_unilateral_crest_deid_recompute_and_clipboard(self) -> None:
        """Execute real vc_eval/web/static/app.js in Node to verify P0-1, P1-6, and P2-1."""
        node_bin = shutil.which("node")
        if not node_bin:
            self.skipTest("node runtime unavailable")

        app_js_path = (ROOT_DIR / "vc_eval" / "web" / "static" / "app.js").resolve()
        harness = r"""
const fs = require("fs");
const vm = require("vm");
const assert = require("assert");

const code = fs.readFileSync(process.argv[1], "utf8");
const toasts = [];
const prompts = [];
const elements = {};
function makeEl(id) {
  if (!elements[id]) {
    elements[id] = {
      id,
      hidden: false,
      textContent: "",
      innerHTML: "",
      value: "",
      style: {},
      classList: { toggle() {}, add() {}, remove() {} },
      setAttribute() {},
      getAttribute() { return ""; },
      addEventListener() {},
      querySelectorAll() { return []; },
      appendChild() {},
      remove() {},
      select() {},
      getContext() { return null; },
    };
  }
  return elements[id];
}

let clipboardShouldReject = true;
let execCmdResult = false;
const document = {
  documentElement: { setAttribute() {}, dataset: {} },
  body: { appendChild() {}, removeChild() {} },
  getElementById: (id) => makeEl(id),
  querySelector: () => makeEl("__q"),
  querySelectorAll: () => [],
  createElement: (tag) => makeEl("__el_" + tag),
  addEventListener() {},
  execCommand: () => execCmdResult,
};

const windowObj = {
  document,
  location: { href: "https://example.test/#eval", hash: "#eval", protocol: "https:" },
  history: { replaceState() {}, pushState() {} },
  isSecureContext: true,
  localStorage: { getItem: () => null, setItem() {} },
  navigator: {
    clipboard: {
      writeText: (txt) => clipboardShouldReject
        ? Promise.reject(new Error("Permission denied"))
        : Promise.resolve(txt),
    },
  },
  addEventListener() {},
  getComputedStyle: () => ({ getPropertyValue: () => "#ffffff" }),
  prompt: (msg, val) => { prompts.push({ msg, val }); return val; },
  requestAnimationFrame: (cb) => cb(),
  cancelAnimationFrame() {},
};

const ctx = {
  window: windowObj,
  document,
  navigator: windowObj.navigator,
  location: windowObj.location,
  history: windowObj.history,
  localStorage: windowObj.localStorage,
  getComputedStyle: windowObj.getComputedStyle,
  requestAnimationFrame: windowObj.requestAnimationFrame,
  cancelAnimationFrame: windowObj.cancelAnimationFrame,
  console,
  Math,
  Number,
  String,
  Boolean,
  Array,
  Object,
  Map,
  Set,
  Date,
  Promise,
  Float32Array,
  Uint8Array,
  JSON,
  setTimeout: () => 1,
  clearTimeout() {},
  encodeURIComponent,
  decodeURIComponent,
  URLSearchParams,
};
ctx.globalThis = ctx;

vm.runInNewContext(code, ctx);
const H = windowObj.__vcEvalDspHelpers;
assert.ok(H, "Expected __vcEvalDspHelpers on window");

// 1. 5s 16kHz all-zero silence -> invalid_silence, RMS -100, Clip 0%, Crest null, no grade
const sr = 16000;
const silence = new Float32Array(sr * 5);
const resSil = H.analyzeBrowserDspChannels([silence], sr, 5.0);
assert.strictEqual(resSil.input_status, "invalid_silence");
assert.strictEqual(resSil.rms_db, -100.0);
assert.strictEqual(resSil.clip_pct, 0.0);
assert.strictEqual(resSil.crest_db, null);
assert.strictEqual(H.assignGrade(null), null);
assert.strictEqual(H.assignGrade(0), null);

// 2. Short noise burst (40ms impulse inside 2s silence) -> invalid_short_noise
const shortBurst = new Float32Array(sr * 2);
for (let i = 0; i < Math.floor(sr * 0.04); i++) {
  shortBurst[i] = 0.2 * Math.sin(2 * Math.PI * 1000 * i / sr);
}
const resShort = H.analyzeBrowserDspChannels([shortBurst], sr, 2.0);
assert.strictEqual(resShort.input_status, "invalid_short_noise");

// 3. Unilateral stereo voice (L=zeros, R=normal 2s speech-like signal) -> NOT all-silent!
const rightVoice = new Float32Array(sr * 2);
for (let i = 0; i < rightVoice.length; i++) {
  rightVoice[i] = 0.25 * Math.sin(2 * Math.PI * 220 * i / sr) + 0.1 * Math.sin(2 * Math.PI * 660 * i / sr);
}
const resUni = H.analyzeBrowserDspChannels([new Float32Array(sr * 2), rightVoice], sr, 2.0);
assert.strictEqual(resUni.input_status, "ok");
assert.strictEqual(resUni.unilateral_channel, true);
assert.ok(resUni.rms_db > -25 && resUni.rms_db < -5);

// 4. Low signal (-48 dBFS) -> low_signal warning, NOT invalid_silence
const lowSig = new Float32Array(sr * 2);
for (let i = 0; i < lowSig.length; i++) {
  lowSig[i] = 0.005 * Math.sin(2 * Math.PI * 300 * i / sr);
}
const resLow = H.analyzeBrowserDspChannels([lowSig], sr, 2.0);
assert.strictEqual(resLow.input_status, "low_signal");

// 5. Crest factor invariance under uniform -6 dB attenuation without clipping (P1-6)
const fullSig = new Float32Array(sr * 2);
const halfSig = new Float32Array(sr * 2);
for (let i = 0; i < fullSig.length; i++) {
  const s = 0.4 * Math.sin(2 * Math.PI * 180 * i / sr) + 0.2 * Math.sin(2 * Math.PI * 540 * i / sr);
  fullSig[i] = s;
  halfSig[i] = s * 0.5;
}
const resFull = H.analyzeBrowserDspChannels([fullSig], sr, 2.0);
const resHalf = H.analyzeBrowserDspChannels([halfSig], sr, 2.0);
assert.ok(resFull.crest_db != null && resHalf.crest_db != null);
assert.ok(Math.abs(resFull.crest_db - resHalf.crest_db) <= 0.05, `crest drift: ${resFull.crest_db} vs ${resHalf.crest_db}`);
assert.ok(Math.abs((resFull.rms_db - resHalf.rms_db) - 6.0) <= 0.2);

// 6. De-ID Gate pass summary: ONLY G0_PASS/PASS counts; DSP-PRE, G_NA, G_EXEMPT, missing stay separate
const gateSum = H.summarizeDeidGatePass([
  { name: "src", is_source: true, deid_gate: "REF" },
  { name: "a", is_source: false, deid_gate: "G0_PASS" },
  { name: "b", is_source: false, deid_gate: "G1_MILD" },
  { name: "c", is_source: false, deid_gate: "G_EXEMPT" },
  { name: "d", is_source: false, deid_gate: "DSP-PRE" },
  { name: "e", is_source: false, deid_gate: "G_NA" },
  { name: "f", is_source: false },
]);
assert.strictEqual(gateSum.pass, 1);
assert.strictEqual(gateSum.fail, 1);
assert.strictEqual(gateSum.tested, 2);
assert.strictEqual(gateSum.exempt, 1);
assert.strictEqual(gateSum.untested, 3);

const dspGateOnly = H.summarizeDeidGatePass([{ name: "sil.wav", is_source: false, deid_gate: "DSP-PRE" }]);
assert.strictEqual(dspGateOnly.pass, 0);
assert.strictEqual(dspGateOnly.tested, 0);
assert.strictEqual(dspGateOnly.untested, 1);
assert.ok(dspGateOnly.label === "未检测" || dspGateOnly.label === "Untested", `Expected concise untested label, got: ${dspGateOnly.label}`);

// 6b. Real input without measured timelines MUST NOT synthesize fake 3.8 curves or fake anomalies (R3 P0-1)
const realNoTl = H.getTimelineSeriesForSample({ name: "sil.wav", duration_sec: 5.0, timelines: {} }, false);
assert.strictEqual(realNoTl.hasMeasuredSeries, false);
assert.strictEqual(realNoTl.utmos.length, 0);
assert.strictEqual(realNoTl.clarity.length, 0);
assert.strictEqual(realNoTl.timbre.length, 0);
assert.strictEqual(realNoTl.anomalies.length, 0);

// Real input WITH measured start/end/score & sim tracks preserves exact real points
const realWithTl = H.getTimelineSeriesForSample({
  name: "real.wav",
  duration_sec: 6.0,
  timelines: {
    utmos: [{ start: 0.0, end: 2.0, score: 3.1 }, { start: 2.0, end: 4.0, score: 4.2 }],
    timbre: [{ start: 0.0, end: 3.0, sim: 0.85 }, { start: 3.0, end: 6.0, sim: 0.70 }],
  },
}, false);
assert.strictEqual(realWithTl.hasMeasuredSeries, true);
assert.strictEqual(realWithTl.isSynthetic, false);
assert.strictEqual(realWithTl.utmos.length, 2);
assert.strictEqual(realWithTl.utmos[0].t, 1.0);
assert.strictEqual(realWithTl.utmos[0].score, 3.1);
assert.strictEqual(realWithTl.timbre.length, 2);
assert.strictEqual(realWithTl.timbre[0].sim, 0.85);
assert.strictEqual(realWithTl.clarity.length, 0);

// Explicit demo mode may synthesize preview curves
const demoTl = H.getTimelineSeriesForSample({ name: "demo.wav", duration_sec: 6.0, total_score: 4.1, timelines: {} }, true);
assert.strictEqual(demoTl.hasMeasuredSeries, true);
assert.strictEqual(demoTl.isSynthetic, true);
assert.ok(demoTl.utmos.length >= 2);

// 7. Secondary recompute MUST NEVER restore empty/DSP/partial scores into 3.5 / B
const recomputed = H.clientFallbackRecompute(
  [
    { name: "sil.wav", is_source: false, mode: "browser_dsp", input_status: "invalid_silence", score_valid: false, total_score: null, grade: null, dim_scores: { naturalness: null, acoustic: null, intelligibility: null, stability: null }, deid_gate: "DSP-PRE" },
    { name: "partial.wav", is_source: false, total_score: null, grade: null, dim_scores: { naturalness: null, acoustic: null, intelligibility: 4.7, stability: null }, deid_gate: "G_NA" },
  ],
  { naturalness: 0.3, acoustic: 0.3, intelligibility: 0.2, stability: 0.2 },
  "standard"
);
assert.strictEqual(recomputed[0].total_score, null);
assert.strictEqual(recomputed[0].grade, null);
assert.strictEqual(recomputed[0].rank, null);
assert.strictEqual(recomputed[1].total_score, null);
assert.strictEqual(recomputed[1].grade, null);
assert.strictEqual(recomputed[1].rank, null);

// 8. P2-1 Clipboard rejection -> manual prompt fallback, NEVER success toast
(async () => {
  await H.copyShareRouteLink();
  assert.strictEqual(prompts.length, 1, "Expected manual copy prompt on clipboard failure");
  const toastMsg = makeEl("toastBanner").textContent;
  assert.ok(!toastMsg.includes("已复制"), `Unexpected success toast on failure: ${toastMsg}`);

  clipboardShouldReject = false;
  await H.copyShareRouteLink();
  const okMsg = makeEl("toastBanner").textContent;
  assert.ok(okMsg.includes("仅指向") || okMsg.includes("page URL only"), `Missing page-only disclaimer: ${okMsg}`);
  console.log("WEB_DSP_ALL_OK");
})().catch((err) => {
  console.error(err);
  process.exit(1);
});
"""
        proc = subprocess.run(
            [node_bin, "-e", harness, str(app_js_path)],
            capture_output=True,
            text=True,
            timeout=20,
            check=False,
        )
        self.assertEqual(proc.returncode, 0, f"Node harness failed:\nSTDOUT: {proc.stdout}\nSTDERR: {proc.stderr}")
        self.assertIn("WEB_DSP_ALL_OK", proc.stdout)

    def test_p0_2_engine_failure_partial_evidence_legacy_cache_and_cross_surface_parity(self) -> None:
        """Verify P0-2 across engine, scoring, summary, report, HTML, history, batch, and server."""
        from vc_eval.batch_analytics import (
            build_batch_analytics,
            compute_pairwise_significance,
            sample_result_from_dict,
            sample_result_to_dict,
        )
        from vc_eval.engine import SerialMultiEngineEvaluator
        from vc_eval.engines.base import BaseEnginePlugin, EngineSpec, ScoreColumn
        from vc_eval.history import build_history_trend_series, save_run_to_history
        from vc_eval.html_report import build_interactive_html_report
        from vc_eval.report import build_markdown_report, export_artifacts
        from vc_eval.scoring import (
            SampleEvalResult,
            assign_grade,
            compute_scores,
            display_grade,
            display_total_score,
            generate_plain_summary,
            get_result_eval_coverage,
            is_result_rank_eligible,
            recompute_all,
        )
        from vc_eval.web.server import _serialize_eval_results

        cfg = _make_base_cfg()

        # 1. assign_grade never maps None / 0.0 to "C"
        self.assertEqual(assign_grade(None)[0], "N/A")
        self.assertEqual(assign_grade(0.0)[0], "N/A")
        self.assertEqual(assign_grade(4.45)[0], "S")

        # 2. Sole enabled engine crashes on silence -> progress reports failure, score=None, grade=N/A
        class CrashingUTMOS(BaseEnginePlugin):
            spec = EngineSpec(
                key="utmos",
                name="CrashingUTMOS",
                desc="crash test",
                org="test",
                upstream_repo="test/utmos",
                order=1,
                default_enabled=True,
                score_columns=[ScoreColumn("utmos", "UTMOS", "naturalness", "g1_utmos", 0.32, "crash test")],
            )

            def run_stage(self, ctx) -> None:
                raise RuntimeError("injected CUDA OOM")

            def normalize_scores(self, result, cfg):
                return {"utmos": None}

        with tempfile.TemporaryDirectory() as td:
            sil_p = Path(td) / "silence.wav"
            _write_wav(sil_p, np.zeros(16000 * 2, dtype=np.float32), sr=16000)
            progress_msgs: list[str] = []
            events: list[dict] = []
            with mock.patch("vc_eval.engine.get_all_plugins", return_value=[CrashingUTMOS()]):
                ev = SerialMultiEngineEvaluator(cfg, selected_engines={"utmos": True}, language="zh")
                res_fail = ev.evaluate_items(
                    [{"path": str(sil_p), "name": "sil_fail", "group": "vc", "is_source": False}],
                    progress_cb=lambda _pct, msg: progress_msgs.append(msg),
                    event_cb=lambda ev_d: events.append(ev_d),
                    include_source_baseline=False,
                )
            self.assertEqual(len(res_fail), 1)
            r_f = res_fail[0]
            self.assertIsNone(r_f.total_score)
            self.assertEqual(r_f.grade, "N/A")
            self.assertIsNone(display_total_score(r_f, cfg))
            self.assertEqual(display_grade(r_f, cfg), "N/A")
            self.assertFalse(is_result_rank_eligible(r_f, cfg))
            self.assertTrue(get_result_eval_coverage(r_f, cfg)["has_failed_engines"])
            self.assertTrue(any("失败" in m for m in progress_msgs), f"Completion hid failure: {progress_msgs}")
            done_ev = [e for e in events if e.get("type") == "run_done"]
            self.assertEqual(done_ev[-1]["error_count"], 1)

        # 3. Clarity-only 1-dim sample vs 4-dim complete sample + 4-dim source
        src = compute_scores(_make_complete_sample("Source", is_source=True, utmos=4.3, nisqa=4.4), cfg)
        full_vc = compute_scores(
            _make_complete_sample("Complete4Dim", utmos=4.35, nisqa=4.35, cer=0.0, timbre=0.92),
            cfg,
            source_ref=src,
        )
        partial_vc = SampleEvalResult(
            name="ClarityOnly1Dim",
            path="clarity_only.wav",
            group="sysPartial",
            is_source=False,
            content_type="speech",
            dsp={"mid_hnr_db": 4.0, "cpps_db": 14.5, "duration_sec": 4.0, "orig_sr": 48000, "rms_db": -20.0},
            raw_metrics={"asr_cer": 0.0},
        )
        compute_scores(partial_vc, cfg, source_ref=src)

        self.assertIsNotNone(partial_vc.dim_scores["intelligibility"])
        self.assertGreater(partial_vc.dim_scores["intelligibility"], 4.5)
        self.assertEqual(partial_vc.grade, "N/A")
        self.assertFalse(is_result_rank_eligible(partial_vc, cfg))
        self.assertIsNone(display_total_score(partial_vc, cfg))
        self.assertIsNone(partial_vc.relative_to_source)
        self.assertIsNotNone(full_vc.relative_to_source)

        # Summary must pick Complete4Dim, never ClarityOnly1Dim
        summ = generate_plain_summary([src, partial_vc, full_vc], cfg)
        self.assertIn("Complete4Dim", summ["headline"])
        self.assertNotIn("ClarityOnly1Dim", summ["headline"])
        self.assertTrue(any("ClarityOnly1Dim" in b for b in summ["bullets"]))

        # Recompute must keep partial sample unranked and without relative retention
        recompute_all([src, partial_vc, full_vc], cfg)
        self.assertEqual(partial_vc.grade, "N/A")
        self.assertIsNone(partial_vc.relative_to_source)

        # Markdown, HTML, JSON export, and Web server serialization all agree
        with tempfile.TemporaryDirectory() as td:
            md = build_markdown_report([src, partial_vc, full_vc], cfg)
            self.assertIn("| - | **ClarityOnly1Dim**", md)
            html_s = build_interactive_html_report([src, partial_vc, full_vc], cfg, embed_audio=False)
            self.assertIn("<td><b>—</b></td><td>ClarityOnly1Dim</td><td><span class='pill'>N/A</span></td>", html_s)
            arts = export_artifacts([src, partial_vc, full_vc], cfg, td, prefix="p02_check")
            recs = json.loads(Path(arts["json"]).read_text(encoding="utf-8"))
            by_nm = {x["name"]: x for x in recs}
            self.assertIsNone(by_nm["ClarityOnly1Dim"]["total_score"])
            self.assertEqual(by_nm["ClarityOnly1Dim"]["grade"], "N/A")
            self.assertIsNotNone(by_nm["Complete4Dim"]["total_score"])

        srv = _serialize_eval_results(
            [src, partial_vc, full_vc],
            cfg,
            job_id="job12345",
            eff_lang="zh",
            content_type="speech",
            preset="standard",
            accel_info={"summary_badge": "CPU"},
            engines_used=["utmos"],
        )
        srv_by_nm = {x["name"]: x for x in srv["samples"]}
        self.assertIsNone(srv_by_nm["ClarityOnly1Dim"]["total_score"])
        self.assertEqual(srv_by_nm["ClarityOnly1Dim"]["grade"], "N/A")
        self.assertIsNone(srv_by_nm["ClarityOnly1Dim"]["rank"])
        self.assertEqual(srv["certificate"]["winner_name"], "Complete4Dim")

        # CompareTab native Qt rendering parity: partial sample is unranked, N/A grade, — total, — delta
        from PySide6.QtWidgets import QApplication
        from vc_eval.gui.tab_compare import CompareTab

        _app = QApplication.instance() or QApplication([])
        cmp_tab = CompareTab(copy.deepcopy(cfg))
        cmp_tab.results = [src, partial_vc, full_vc]
        cmp_tab._render_results()
        rows_by_name = {}
        for row_i in range(cmp_tab.tbl_rank.rowCount()):
            nm_txt = cmp_tab.tbl_rank.item(row_i, 1).text()
            rows_by_name[nm_txt] = [cmp_tab.tbl_rank.item(row_i, c).text() for c in range(9)]
        part_key = next(k for k in rows_by_name if "ClarityOnly1Dim" in k)
        full_key = next(k for k in rows_by_name if "Complete4Dim" in k)
        self.assertEqual(rows_by_name[part_key][0], "—")
        self.assertEqual(rows_by_name[part_key][2], "N/A")
        self.assertEqual(rows_by_name[part_key][7], "—")
        from vc_eval.i18n import tr as _tr
        self.assertEqual(rows_by_name[part_key][8], _tr("cmp.delta_no_evidence"))
        self.assertEqual(rows_by_name[full_key][0], "#1")
        self.assertIn(rows_by_name[full_key][2], {"S", "A", "B", "C"})

        # R3 P0-2: battle_card, badcase_miner, and no-score batch export/display must NOT crash on None total_score
        from vc_eval.badcase_miner import export_badcase_bundle
        from vc_eval.batch_analytics import export_batch_analytics_files
        from vc_eval.gui.battle_card import render_comparison_card_pixmap
        from vc_eval.gui.tab_batch import BatchTab

        unscored_none = SampleEvalResult(
            name="AllFailedNone",
            path="failed_none.wav",
            group="SysFailed",
            is_source=False,
            content_type="speech",
            dsp={"duration_sec": 2.0, "orig_sr": 16000, "rms_db": -100.0},
            raw_metrics={},
        )
        compute_scores(unscored_none, cfg, source_ref=src)
        self.assertIsNone(unscored_none.total_score)
        self.assertEqual(unscored_none.grade, "N/A")

        pix = render_comparison_card_pixmap([src, full_vc, partial_vc, unscored_none], cfg)
        self.assertFalse(pix.isNull())
        self.assertGreater(pix.width(), 500)

        # R3 follow-up: [ref, full, empty] render + row/target click selection + double-empty + no-evidence advice
        from vc_eval.i18n import get_ui_language, set_ui_language
        from vc_eval.scoring import build_actionable_recommendations

        prev_lang = get_ui_language()
        try:
            for ui_lang in ("zh", "en"):
                set_ui_language(ui_lang)
                # Empty sample with no MidHNR must NOT claim "healthy/balanced" or fabricate "MidHNR +0.0 dB"
                recs_empty = build_actionable_recommendations(unscored_none, source=src, peer=full_vc)
                self.assertEqual(len(recs_empty), 1)
                self.assertNotEqual(recs_empty[0]["severity"], "strength")
                joined_empty = f"{recs_empty[0]['tag']} {recs_empty[0]['title']} {recs_empty[0]['evidence']} {recs_empty[0]['action']}"
                self.assertNotIn("健康均衡", joined_empty)
                self.assertNotIn("Balanced Acoustic", joined_empty)
                self.assertNotIn("+0.0 dB", joined_empty)
                self.assertTrue(
                    ("重测" in joined_empty) or ("重新评测" in joined_empty) or ("re-run" in joined_empty.lower()),
                    f"Missing retry guidance in {joined_empty}",
                )

                # Partial sample without MidHNR and without issues must not fabricate MidHNR +0.0 dB or "healthy"
                partial_no_hnr = SampleEvalResult(
                    name="PartialNoHNR",
                    path="partial_no_hnr.wav",
                    group="vc",
                    content_type="speech",
                    dsp={"duration_sec": 3.0, "orig_sr": 48000, "rms_db": -20.0},
                    raw_metrics={"asr_cer": 0.0},
                )
                compute_scores(partial_no_hnr, cfg, source_ref=src)
                recs_part = build_actionable_recommendations(partial_no_hnr, source=src, peer=full_vc)
                joined_part = " ".join(
                    f"{x['title']} {x['evidence']} {x['action']}" for x in recs_part
                )
                self.assertNotIn("+0.0 dB", joined_part)
                self.assertNotIn("健康均衡", joined_part)
                self.assertNotIn("Balanced Acoustic", joined_part)

                # Partial sample WITH real measured defect still surfaces its real diagnostic normally
                partial_real_defect = SampleEvalResult(
                    name="PartialHighCER",
                    path="partial_high_cer.wav",
                    group="vc",
                    content_type="speech",
                    dsp={"duration_sec": 3.0, "orig_sr": 48000, "rms_db": -20.0},
                    raw_metrics={"asr_cer": 0.28},
                )
                compute_scores(partial_real_defect, cfg, source_ref=src)
                recs_defect = build_actionable_recommendations(partial_real_defect, source=src, peer=full_vc)
                joined_defect = " ".join(
                    f"{x['tag']} {x['title']} {x['evidence']} {x['action']}" for x in recs_defect
                )
                self.assertEqual(recs_defect[0]["severity"], "high")
                self.assertIn("28.0%", joined_defect)
                self.assertNotIn("+0.0 dB", joined_defect)

            # [ref, full, empty] CompareTab render + click/select every row and switch insight target
            set_ui_language("zh")
            cmp_r3 = CompareTab(copy.deepcopy(cfg))
            cmp_r3.results = [src, full_vc, unscored_none]
            cmp_r3._render_results()
            for r_idx in range(cmp_r3.tbl_rank.rowCount()):
                cmp_r3.tbl_rank.selectRow(r_idx)
                _app.processEvents()
            for t_idx in range(cmp_r3.cmb_insight_target.count()):
                cmp_r3.cmb_insight_target.setCurrentIndex(t_idx)
                cmp_r3._render_insights_for_selected()
                _app.processEvents()
            idx_empty = cmp_r3.cmb_insight_target.findText("AllFailedNone")
            self.assertGreaterEqual(idx_empty, 0)
            cmp_r3.cmb_insight_target.setCurrentIndex(idx_empty)
            cmp_r3._render_insights_for_selected()
            empty_txt = cmp_r3.txt_insights.toPlainText()
            self.assertNotIn("健康均衡", empty_txt)
            self.assertNotIn("+0.0 dB", empty_txt)
            self.assertTrue(("暂无" in empty_txt) or ("重测" in empty_txt))

            # Double-empty samples render cleanly without TypeError or fabricated score/MidHNR
            unscored_none_2 = SampleEvalResult(
                name="AllFailedNone2",
                path="failed_none_2.wav",
                group="SysFailed2",
                is_source=False,
                content_type="speech",
                dsp={"duration_sec": 2.0, "orig_sr": 16000, "rms_db": -100.0},
                raw_metrics={},
            )
            compute_scores(unscored_none_2, cfg)
            cmp_r3.results = [unscored_none, unscored_none_2]
            cmp_r3._render_results()
            for r_idx in range(cmp_r3.tbl_rank.rowCount()):
                cmp_r3.tbl_rank.selectRow(r_idx)
                _app.processEvents()
            for t_idx in range(cmp_r3.cmb_insight_target.count()):
                cmp_r3.cmb_insight_target.setCurrentIndex(t_idx)
                cmp_r3._render_insights_for_selected()
                txt_d = cmp_r3.txt_insights.toPlainText()
                self.assertNotIn("健康均衡", txt_d)
                self.assertNotIn("+0.0 dB", txt_d)
            sum_double_empty = generate_plain_summary([unscored_none, unscored_none_2], cfg)
            self.assertFalse(sum_double_empty["has_valid_winner"])
            self.assertEqual(cmp_r3.tbl_rank.item(0, 2).text(), "N/A")
            self.assertEqual(cmp_r3.tbl_rank.item(1, 2).text(), "N/A")
        finally:
            set_ui_language(prev_lang)

        with tempfile.TemporaryDirectory() as td_bc:
            sr_bc = 16000
            wav_bc = (0.2 * np.sin(2 * np.pi * 220 * np.linspace(0, 1.5, int(1.5 * sr_bc), endpoint=False))).astype(np.float32)
            p_src_bc = Path(td_bc) / "src.wav"
            p_ok_bc = Path(td_bc) / "ok.wav"
            p_none_bc = Path(td_bc) / "none.wav"
            p_sing_bc = Path(td_bc) / "sing.wav"
            for p_w in (p_src_bc, p_ok_bc, p_none_bc, p_sing_bc):
                _write_wav(p_w, wav_bc, sr=sr_bc)
            src_bc = copy.deepcopy(src)
            src_bc.path = str(p_src_bc)
            ok_bc = copy.deepcopy(full_vc)
            ok_bc.path = str(p_ok_bc)
            none_bc = copy.deepcopy(unscored_none)
            none_bc.path = str(p_none_bc)
            sing_bc = compute_scores(_make_complete_sample("SingOnly", content_type="singing", path=str(p_sing_bc)), cfg)

            bc_res = export_badcase_bundle([src_bc, ok_bc, none_bc, sing_bc], Path(td_bc) / "badcases")
            self.assertGreaterEqual(bc_res["exported_count"], 3)
            bc_recs = json.loads(Path(bc_res["manifest_json"]).read_text(encoding="utf-8"))
            by_bc_nm = {x["sample"]: x for x in bc_recs}
            self.assertIsNone(by_bc_nm["AllFailedNone"]["total_score"])
            self.assertEqual(by_bc_nm["SingOnly"]["source_clip"], "")  # speech src not paired to singing clip

            # Batch with ZERO valid scores (all-failed) exports & renders cleanly without crash or 0.000
            an_empty = build_batch_analytics([none_bc])
            self.assertIsNone(an_empty["system_summary"][0]["total_score"])
            self.assertIsNone(an_empty["system_summary"][0]["rank"])
            an_files = export_batch_analytics_files(an_empty, Path(td_bc) / "batch_out", prefix="noscore", results=[none_bc])
            self.assertTrue(Path(an_files["analytics_json"]).is_file())
            art_empty = export_artifacts([none_bc], cfg, Path(td_bc) / "batch_out", prefix="noscore", batch_analytics=an_empty)
            self.assertIn("N/A", Path(art_empty["html"]).read_text(encoding="utf-8"))
            bt_none = BatchTab(copy.deepcopy(cfg), lambda: {"utmos": True}, lambda: cfg["weights"])
            bt_none._populate_clip_details_tab([none_bc])
            bt_none._update_batch_kpi_card(an_empty)
            bt_none._render_pareto_tab(an_empty)
            self.assertEqual(bt_none.tbl_clips.item(0, 4).text(), "N/A")
        _app.processEvents()

        # 4. Legacy cache round-trip without eval_coverage never turns None/0 or 1-dim into a valid winner
        old_dict_zero = sample_result_to_dict(partial_vc)
        old_dict_zero["dsp"].pop("eval_coverage", None)
        old_dict_zero["total_score"] = 0.0
        old_dict_zero["dim_scores"] = {"naturalness": None, "acoustic": None, "intelligibility": None, "stability": None}
        restored_zero = sample_result_from_dict(old_dict_zero)
        self.assertIsNone(restored_zero.total_score)
        self.assertEqual(restored_zero.grade, "N/A")
        self.assertFalse(is_result_rank_eligible(restored_zero, cfg))

        # 5. History save & trend skip all-failed runs (never record 0.0 as best_score)
        with tempfile.TemporaryDirectory() as td:
            h_dir = Path(td)
            with mock.patch("vc_eval.history.HISTORY_DIR", h_dir), mock.patch("vc_eval.history.INDEX_FILE", h_dir / "index.json"):
                e_fail = save_run_to_history([restored_zero], cfg, label="all_failed")
                self.assertIsNone(e_fail["best_score"])
                self.assertEqual(e_fail["best_grade"], "N/A")
                trend = build_history_trend_series([e_fail])
                self.assertEqual(trend, [])

        # 6. Batch analytics excludes incomplete/failed clips from means & preserves S8 anti-hallucination
        s8_clip = _make_complete_sample("SysA/S8_noise_01.wav", group="SysA", path="a/S8_noise_01.wav")
        s8_clip.dsp["hallucination_voiced_pct"] = 0.5
        s8_clip.dsp["false_trigger_sec"] = 0.02
        compute_scores(s8_clip, cfg)
        partial_vc.group = "SysPartialOnly"
        full_vc.group = "SysA"
        an = build_batch_analytics([full_vc, partial_vc, s8_clip])
        by_sys = {row["system"]: row for row in an["system_summary"]}
        self.assertIsNone(by_sys["SysPartialOnly"]["total_score"])
        self.assertIsNone(by_sys["SysPartialOnly"]["rank"])
        self.assertEqual(by_sys["SysPartialOnly"]["incomplete_count"], 1)
        self.assertEqual(by_sys["SysA"]["rank"], 1)
        self.assertEqual(len(an["noise_hallucination_summary"]), 1)
        self.assertTrue(an["noise_hallucination_summary"][0]["pass_clean"])
        self.assertEqual(compute_pairwise_significance([full_vc, partial_vc]), [])

    def test_p0_4_batch_directory_first_source_pairing_ambiguity_and_checkpoint_key(self) -> None:
        """Verify P0-4: same-dir priority, order invariance (10 pairs), cross-dir ambiguity, checkpoint key."""
        from vc_eval.batch_analytics import (
            BatchCheckpointStore,
            batch_item_key,
            compute_batch_config_sig,
            compute_pairwise_significance,
        )
        from vc_eval.gui.tab_batch import BatchTab
        from vc_eval.scoring import compute_scores

        cfg = _make_base_cfg()
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            for order_tag, spk_pair in (("fwd", ("Alice", "Bob")), ("rev", ("Zebra", "Alpha"))):
                src_dir = root / f"src_{order_tag}"
                for spk in spk_pair:
                    for i in range(1, 6):
                        _write_wav(src_dir / spk / f"{i:02d}.wav", np.zeros(1600, dtype=np.float32))

                src_map, stems_desc = BatchTab._build_source_index(str(src_dir))
                # Same-dir prefixed file Bob/vc_01.wav MUST match Bob/01.wav, never Alice/01.wav
                spk0, spk1 = spk_pair
                p_spk1, rel_spk1, amb_spk1 = BatchTab._match_source_detailed(
                    f"{spk1}/vc_01.wav", "vc_01.wav", "vc_01", src_map, stems_desc
                )
                self.assertFalse(amb_spk1)
                self.assertEqual(Path(p_spk1).resolve(), (src_dir / spk1 / "01.wav").resolve())
                self.assertEqual(rel_spk1.lower(), f"{spk1.lower()}/01.wav")

                # Cross-directory duplicate stem under an unknown directory -> AMBIGUOUS (None, None, True)
                p_amb, rel_amb, is_amb = BatchTab._match_source_detailed(
                    "UnknownSpk/vc_01.wav", "vc_01.wav", "vc_01", src_map, stems_desc
                )
                self.assertTrue(is_amb)
                self.assertIsNone(p_amb)
                self.assertIsNone(rel_amb)

                # Paired Wilcoxon on 2 speakers x 5 clips = 10 pairs regardless of directory ordering
                batch_rows = []
                for spk in spk_pair:
                    for i in range(1, 6):
                        p_a, rel_a, amb_a = BatchTab._match_source_detailed(
                            f"{spk}/vc_{i:02d}.wav", f"vc_{i:02d}.wav", f"vc_{i:02d}", src_map, stems_desc
                        )
                        self.assertFalse(amb_a)
                        ra = _make_complete_sample(f"SysA/{spk}/vc_{i:02d}.wav", group="SysA", utmos=4.35, nisqa=4.4)
                        ra.dsp["paired_source_key"] = rel_a.lower()
                        ra.dsp["paired_source_stem"] = Path(p_a).stem.lower()
                        compute_scores(ra, cfg)
                        rb = _make_complete_sample(f"SysB/{spk}/vc_{i:02d}.wav", group="SysB", utmos=3.45, nisqa=3.6)
                        rb.dsp["paired_source_key"] = rel_a.lower()
                        rb.dsp["paired_source_stem"] = Path(p_a).stem.lower()
                        compute_scores(rb, cfg)
                        batch_rows.extend([ra, rb])

                # Add ambiguous clips to both systems -> MUST NOT enter paired count
                amb_a_res = _make_complete_sample("SysA/Unknown/vc_01.wav", group="SysA", utmos=2.0, nisqa=2.0)
                amb_a_res.dsp["source_match_ambiguous"] = True
                compute_scores(amb_a_res, cfg)
                amb_b_res = _make_complete_sample("SysB/Unknown/vc_01.wav", group="SysB", utmos=4.5, nisqa=4.5)
                amb_b_res.dsp["source_match_ambiguous"] = True
                compute_scores(amb_b_res, cfg)
                batch_rows.extend([amb_a_res, amb_b_res])

                pw = compute_pairwise_significance(batch_rows)
                self.assertEqual(len(pw), 1)
                self.assertEqual(pw[0]["n_paired"], 10)

            # Checkpoint key invalidates when source_path changes or becomes ambiguous
            it_src1 = {"group": "SysA", "path": str(root / "a.wav"), "content_type": "speech", "source_path": str(root / "src_a.wav")}
            it_src2 = {"group": "SysA", "path": str(root / "a.wav"), "content_type": "speech", "source_path": str(root / "src_b.wav")}
            it_amb = {"group": "SysA", "path": str(root / "a.wav"), "content_type": "speech", "source_path": None, "source_match_ambiguous": True}
            it_none = {"group": "SysA", "path": str(root / "a.wav"), "content_type": "speech", "source_path": None}
            keys = {batch_item_key(it_src1), batch_item_key(it_src2), batch_item_key(it_amb), batch_item_key(it_none)}
            self.assertEqual(len(keys), 4)

            ckpt = root / "pair_ckpt.jsonl"
            sig = compute_batch_config_sig(cfg, {"utmos": True})
            store = BatchCheckpointStore(ckpt, config_sig=sig)
            r_ok = compute_scores(_make_complete_sample("SysA/a.wav", group="SysA"), cfg)
            store.record_ok(batch_item_key(it_src1), r_ok)
            done, pending = store.split_pending([it_src2])
            self.assertEqual(len(done), 0)
            self.assertEqual(len(pending), 1)

    def test_p1_1_mixed_speech_singing_grouped_summary_and_same_domain_source(self) -> None:
        """Verify P1-1: mixed speech+singing never declares cross-domain winner or uses cross-domain source."""
        from vc_eval.engine import SerialMultiEngineEvaluator
        from vc_eval.engines.base import BaseEnginePlugin, EngineSpec, ScoreColumn
        from vc_eval.report import build_markdown_report
        from vc_eval.scoring import compute_scores, generate_plain_summary, recompute_all

        cfg = _make_base_cfg()

        # 1. Shared source with mixed speech + singing -> engine inserts BOTH speech & singing source baselines
        class DummySpeechAndSinging(BaseEnginePlugin):
            spec = EngineSpec(
                key="utmos",
                name="DummyAll",
                desc="dummy",
                org="test",
                upstream_repo="test/utmos",
                order=1,
                default_enabled=True,
                score_columns=[ScoreColumn("utmos", "UTMOS", "naturalness", "g1_utmos", 0.32, "dummy")],
            )

            def run_stage(self, ctx) -> None:
                for it, r in zip(ctx.eval_items, ctx.results):
                    r.raw_metrics.update({
                        "utmosv2_mos": 4.2,
                        "singmos_mos": 4.0 if it["content_type"] == "singing" else None,
                        "nisqa_mos": 4.3,
                        "nisqa_col": 4.3,
                        "nisqa_dis": 4.3,
                        "nisqa_noi": 4.3,
                        "dns_sig": 4.2,
                        "dns_bak": 4.2,
                        "dns_ovr": 4.1,
                        "asr_cer": 0.0,
                        "timbre_consistency_mean": 0.90,
                        "sing_break_pct": 1.0 if it["content_type"] == "singing" else None,
                        "sing_pitch_jitter_st": 0.2 if it["content_type"] == "singing" else None,
                    })

            def normalize_scores(self, result, cfg):
                return {"utmos": result.raw_metrics.get("utmosv2_mos")}

        with tempfile.TemporaryDirectory() as td:
            sr = 16000
            t = np.linspace(0, 1.5, int(sr * 1.5), endpoint=False, dtype=np.float32)
            wav = 0.25 * np.sin(2 * np.pi * 220 * t)
            p_src = Path(td) / "shared_src.wav"
            p_sp = Path(td) / "cand_speech.wav"
            p_sg = Path(td) / "cand_sing.wav"
            for p in (p_src, p_sp, p_sg):
                _write_wav(p, wav, sr=sr)

            with mock.patch("vc_eval.engine.get_all_plugins", return_value=[DummySpeechAndSinging()]):
                ev = SerialMultiEngineEvaluator(cfg, selected_engines={"utmos": True}, language="zh")
                mixed_res = ev.evaluate_items(
                    [
                        {"path": str(p_sp), "name": "TalkA", "group": "vc", "source_path": str(p_src), "content_type": "speech"},
                        {"path": str(p_sg), "name": "SingB", "group": "vc", "source_path": str(p_src), "content_type": "singing"},
                    ],
                    include_source_baseline=True,
                )

            srcs = [r for r in mixed_res if r.is_source]
            self.assertEqual({r.content_type for r in srcs}, {"speech", "singing"})
            summ = generate_plain_summary(mixed_res, cfg)
            self.assertTrue(summ["is_mixed_domains"])
            self.assertFalse(summ["has_valid_winner"])
            self.assertIn("speech", summ["domain_summaries"])
            self.assertIn("singing", summ["domain_summaries"])

            md = build_markdown_report(mixed_res, cfg)
            self.assertTrue(("Speech #1" in md) or ("说话 #1" in md))
            self.assertTrue(("Singing #1" in md) or ("唱歌 #1" in md))

        # 2. If only a speech source exists during recompute_all, singing candidate MUST hide relative_to_source
        src_sp = compute_scores(_make_complete_sample("SrcSpeech", is_source=True, content_type="speech"), cfg)
        vc_sp = compute_scores(_make_complete_sample("TalkVC", content_type="speech"), cfg, source_ref=src_sp)
        vc_sg = compute_scores(_make_complete_sample("SingVC", content_type="singing"), cfg, source_ref=src_sp)
        self.assertIsNotNone(vc_sp.relative_to_source)
        self.assertIsNone(vc_sg.relative_to_source)
        recompute_all([src_sp, vc_sp, vc_sg], cfg)
        self.assertIsNotNone(vc_sp.relative_to_source)
        self.assertIsNone(vc_sg.relative_to_source)

    def test_p0_3_bidirectional_speech_singing_sync_and_p1_2_wording(self) -> None:
        """Verify P0-3 Pro<->Guided/language-rebuild/2-tuple sync in native Qt and P1-2 evidence wording."""
        from PySide6.QtWidgets import QApplication
        from vc_eval import __version__
        from vc_eval.gui.tab_compare import CompareTab
        from vc_eval.gui.widgets import MultiAudioDropList
        from vc_eval.gui.workflow_pages import WorkflowImportPage
        from vc_eval.rank_audit import run_perceptual_rank_audit

        self.assertEqual(__version__, "0.72.3")
        audit = run_perceptual_rank_audit()
        self.assertTrue(audit["ok"])
        self.assertEqual(audit["evidence_scope"], "controlled_rank_regression")

        readme_zh = (ROOT_DIR / "README.md").read_text(encoding="utf-8")
        readme_en = (ROOT_DIR / "docs" / "i18n" / "README_EN.md").read_text(encoding="utf-8")
        self.assertIn("v0.72.3", readme_zh)
        self.assertIn("12 项排序回归通过", readme_zh)
        self.assertNotIn("与人耳感知严丝合缝", readme_zh)
        self.assertIn("v0.72.3", readme_en)
        self.assertIn("12/12 Rank Regression Passed", readme_en)

        app = QApplication.instance() or QApplication([])
        with tempfile.TemporaryDirectory() as td:
            p_a = Path(td) / "A.wav"
            p_b = Path(td) / "B.wav"
            p_c = Path(td) / "C.wav"
            for p in (p_a, p_b, p_c):
                _write_wav(p, np.zeros(1600, dtype=np.float32))

            # Legacy 2-tuple backward compatibility
            lst = MultiAudioDropList()
            lst.add_named_items([(str(p_a), "LegacyA")])
            self.assertEqual(lst.get_items_with_types(), [(str(p_a.resolve()), "LegacyA", "speech")])

            # Pro -> Guided -> modify -> sync back to Pro -> export/restore (language switch)
            cfg = _make_base_cfg()
            cmp_tab = CompareTab(cfg)
            cmp_tab.vc_list.add_named_items([
                (str(p_a), "A", "speech"),
                (str(p_b), "B", "singing"),
                (str(p_c), "C", "speech"),
            ])
            wf = WorkflowImportPage(get_compare_tab_fn=lambda: cmp_tab, get_batch_tab_fn=lambda: None)
            wf.load_single_from_external("", cmp_tab.vc_list.get_items_with_types())
            self.assertEqual(
                [x[2] for x in wf.single_vc_list.get_items_with_types()],
                ["speech", "singing", "speech"],
            )

            # Change B -> speech, C -> singing in Guided and sync back (also used by skip-blind-test)
            wf.single_vc_list.set_row_content_type(str(p_b), "speech")
            wf.single_vc_list.set_row_content_type(str(p_c), "singing")
            wf.sync_materials_to_underlying_tabs()
            self.assertEqual(
                [x[2] for x in cmp_tab.vc_list.get_items_with_types()],
                ["speech", "speech", "singing"],
            )

            # Export / restore state (UI language switch rebuild)
            st = wf.export_state()
            wf2 = WorkflowImportPage(get_compare_tab_fn=lambda: cmp_tab, get_batch_tab_fn=lambda: None)
            wf2.restore_state(st)
            self.assertEqual(
                [x[2] for x in wf2.single_vc_list.get_items_with_types()],
                ["speech", "speech", "singing"],
            )
            app.processEvents()


if __name__ == "__main__":
    unittest.main()
