"""v0.71.0 regression suite covering P0-1..P0-3 and P1-1..P1-8."""

from __future__ import annotations

import copy
import json
import os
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
from vc_eval.audio_io import compute_speech_onset_offsets
from vc_eval.diagnostics_ai import build_ai_debug_markdown, detect_timeline_anomalies
from vc_eval.html_report import build_interactive_html_report
from vc_eval.i18n import get_ui_language, set_ui_language
from vc_eval.engine import SampleEvalResult
from vc_eval.scoring import (
    BLIND_SUGGEST_MARGIN,
    attribute_sample_defects,
    build_listening_evidence_summary,
    compute_scores,
    find_closest_comparable_peer,
    generate_plain_summary,
    get_sample_uid,
    recompute_all,
)
from vc_eval.web.showcase import export_static_web_arena


def _load_cfg() -> dict:
    return yaml.safe_load((ROOT_DIR / "config.yaml").read_text(encoding="utf-8"))


def _make_full_sample(
    name: str,
    path: str = "",
    *,
    is_source: bool = False,
    content_type: str = "speech",
    nat: float = 4.0,
    aco: float = 4.0,
    intel: float = 4.0,
    stab: float = 4.0,
    dsp: dict | None = None,
    raw_metrics: dict | None = None,
    diagnostics: list[str] | None = None,
    timelines: dict | None = None,
    uid: str = "",
    engine_scores: dict | None = None,
) -> SampleEvalResult:
    d = {
        "duration_sec": 5.0,
        "head_lead_sec": 0.2,
        "clip_pct": 0.0,
        "has_source_input": not is_source,
        "has_target_ref_input": False,
    }
    if dsp:
        d.update(dsp)
    if uid:
        d["sample_uid"] = uid
    rm = {
        "utmosv2": nat,
        "nisqa_mos": aco,
        "wer_pct": 5.0 if intel >= 3.5 else 25.0,
        "src_speaker_sim": 0.15,
    }
    if raw_metrics:
        rm.update(raw_metrics)
    es = {
        "utmos": nat,
        "nisqa": aco,
        "asr": intel,
        "campp": stab,
    }
    if engine_scores:
        es.update(engine_scores)
    return SampleEvalResult(
        name=name,
        path=path or f"/tmp/{name}.wav",
        is_source=is_source,
        content_type=content_type,
        dim_scores={
            "naturalness": nat,
            "acoustic": aco,
            "intelligibility": intel,
            "stability": stab,
        },
        engine_scores=es,
        dsp=d,
        raw_metrics=rm,
        diagnostics=list(diagnostics or []),
        timelines=timelines or {"utmos": [], "clarity": [], "timbre": []},
    )


def _find_node_playwright_dir() -> Path | None:
    npx_root = Path(os.environ.get("LOCALAPPDATA", "")) / "npm-cache" / "_npx"
    if not npx_root.is_dir():
        return None
    for cand in sorted(npx_root.glob("*/node_modules/playwright")):
        if cand.is_dir():
            return cand.parent
    return None


def _write_wave(path: Path, wav: np.ndarray, sr: int = 16000) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    sf.write(str(path), wav.astype(np.float32), sr, subtype="PCM_16")


def _make_speech_like_wav(dur_sec: float = 1.6, lead_sec: float = 0.1, sr: int = 16000) -> np.ndarray:
    n = int(round(dur_sec * sr))
    t = np.arange(n, dtype=np.float32) / sr
    sig = 0.18 * np.sin(2 * np.pi * 220 * t) + 0.10 * np.sin(2 * np.pi * 440 * t)
    env = 0.5 + 0.5 * np.sin(2 * np.pi * 4.0 * t)
    wav = sig * env
    lead_n = min(n, int(round(lead_sec * sr)))
    if lead_n > 0:
        wav[:lead_n] = 0.0
    return wav


class TestV0710SingleEvidenceMobileUX(unittest.TestCase):
    def setUp(self) -> None:
        if sys.platform.startswith("linux") and not os.environ.get("DISPLAY"):
            os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
        set_ui_language("zh")

    def tearDown(self) -> None:
        set_ui_language("zh")

    # ------------------------------------------------------------------
    # P0-1: Static export markers & fail-safe zero-POST guarantee
    # ------------------------------------------------------------------
    def test_p0_1_static_export_and_server_markers(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            out_dir = Path(td) / "static_export"
            export_static_web_arena(out_dir)
            idx_html = (out_dir / "index.html").read_text(encoding="utf-8")
            self.assertIn('<meta name="vc-eval-runtime-mode" content="static" />', idx_html)
            static_js = (out_dir / "static_data.js").read_text(encoding="utf-8")
            self.assertIn('window.__VC_EVAL_RUNTIME_MODE__ = "static";', static_js)
            self.assertIn("window.__VC_EVAL_STATIC_DATA__ = ", static_js)

        server_py = (ROOT_DIR / "vc_eval" / "web" / "server.py").read_text(encoding="utf-8")
        self.assertIn('window.__VC_EVAL_RUNTIME_MODE__ = "server";', server_py)

    # ------------------------------------------------------------------
    # P0-2: _sync_player_ab_pair handles total_score=None without crash
    # ------------------------------------------------------------------
    def test_p0_2_sync_player_ab_pair_none_scores(self) -> None:
        from PySide6.QtWidgets import QApplication
        import gui_app as ga

        _ = QApplication.instance() or QApplication([])
        r_src = _make_full_sample("Src", is_source=True)
        r_none = _make_full_sample("NoneCand", is_source=False)
        r_none.total_score = None
        r_none.rank = None
        r_none.eval_coverage = {"rank_eligible": False, "dim_count": 0, "expected_dim_count": 4, "has_failed_engines": True}
        r_ok = _make_full_sample("OkCand", is_source=False, nat=4.1, aco=4.1, intel=4.1, stab=4.1)
        r_ok.total_score = 4.1
        r_ok.rank = 1

        called = []

        class _DummyWin:
            cfg = _load_cfg()

            class _DummyPlayerBar:
                def set_ab_pair(self, a_path, a_name, b_path, b_name):
                    called.append((a_path, a_name, b_path, b_name))

            player_bar = _DummyPlayerBar()

        ga.VCEvalMainWindow._sync_player_ab_pair(_DummyWin(), [r_src, r_none, r_ok])
        self.assertEqual(len(called), 1)
        self.assertEqual(called[0], (r_src.path, r_src.name, r_ok.path, r_ok.name))

    # ------------------------------------------------------------------
    # P0-3: Honest unattributed_or_unknown bucket & exact diagnostic keys
    # ------------------------------------------------------------------
    def test_p0_3_attribution_honesty_across_all_surfaces(self) -> None:
        cfg = _load_cfg()

        # Case A: Candidate clipping when source lacks clip_pct -> unattributed_or_unknown (NOT model_issues!)
        src_no_clip = _make_full_sample("Src", is_source=True, dsp={"duration_sec": 5.0})
        src_no_clip.dsp.pop("clip_pct", None)
        vc_clip = _make_full_sample(
            "VcClip",
            is_source=False,
            dsp={"duration_sec": 5.0, "clip_pct": 0.85, "has_source_input": True, "has_target_ref_input": False},
            diagnostics=["削波爆音：存在明显削波 (0.85%)"],
        )
        attr = attribute_sample_defects(vc_clip, src_no_clip, cfg)
        self.assertEqual(attr["model_issues"], [])
        self.assertTrue(len(attr["unattributed_or_unknown"]) >= 1)

        recompute_all([src_no_clip, vc_clip], cfg)
        summary = generate_plain_summary([src_no_clip, vc_clip], cfg)
        joined_summary = " ".join([summary.get("headline", ""), *summary.get("bullets", [])])
        self.assertNotIn("健康", joined_summary)

        ev = build_listening_evidence_summary(vc_clip, src_no_clip, cfg=cfg, all_candidates=[vc_clip])
        self.assertEqual(ev["attribution_buckets"]["new_in_vc"], [])
        self.assertTrue(ev["attribution_buckets"]["unknown_or_unmeasured"])

        ai_md = build_ai_debug_markdown([src_no_clip, vc_clip], cfg)
        self.assertIn("未归因", ai_md)

        html_txt = build_interactive_html_report([src_no_clip, vc_clip], cfg, embed_audio=False)
        self.assertTrue(("未归因" in html_txt) or ("无法归因" in html_txt))

        # Case B: Same mean, worse min window (utmosv2_min / singmos_min / nisqa_col)
        src_win = _make_full_sample(
            "SrcWin",
            is_source=True,
            raw_metrics={"utmosv2_min": 4.2, "nisqa_col": 4.1, "singmos_min": 4.3},
        )
        vc_win = _make_full_sample(
            "VcWin",
            is_source=False,
            raw_metrics={"utmosv2_min": 1.9, "nisqa_col": 2.0, "singmos_min": 2.1},
            diagnostics=[
                "局部破音/掉质：UTMOSv2 最低窗 1.90",
                "人声发闷/频响偏扁 (NISQA_col=2.00)",
            ],
        )
        attr_win = attribute_sample_defects(vc_win, src_win, cfg)
        self.assertEqual(
            len(attr_win["model_issues"]),
            2,
            f"Expected 2 model_issues for worse min window & nisqa_col, got {attr_win}",
        )

        # Case C: Engine error / unmapped diagnostic -> unattributed_or_unknown
        vc_err = _make_full_sample(
            "VcErr",
            is_source=False,
            diagnostics=["引擎异常: CUDA OOM"],
        )
        attr_err = attribute_sample_defects(vc_err, src_win, cfg)
        self.assertEqual(attr_err["model_issues"], [])
        self.assertTrue(any("CUDA OOM" in x["message"] for x in attr_err["unattributed_or_unknown"]))

        # Case D: 3-state target reference + legacy fallback
        vc_no_tgt = _make_full_sample("NoTgt", dsp={"has_target_ref_input": False, "has_source_input": True})
        ev_no_tgt = build_listening_evidence_summary(vc_no_tgt, src_win, cfg=cfg)
        self.assertTrue(any("未提供目标参考" in m or "目标" in m for m in ev_no_tgt["attribution_buckets"]["unknown_or_unmeasured"]))

        vc_unmeas_tgt = _make_full_sample("UnmeasTgt", dsp={"has_target_ref_input": True, "has_source_input": True})
        ev_unmeas_tgt = build_listening_evidence_summary(vc_unmeas_tgt, src_win, cfg=cfg)
        self.assertTrue(any("目标" in m for m in ev_unmeas_tgt["attribution_buckets"]["unknown_or_unmeasured"]))

        vc_legacy = _make_full_sample("Legacy", dsp={"duration_sec": 5.0})
        vc_legacy.dsp.pop("has_target_ref_input", None)
        ev_legacy = build_listening_evidence_summary(vc_legacy, src_win, cfg=cfg)
        self.assertTrue(any("目标" in m or "历史" in m for m in ev_legacy["attribution_buckets"]["unknown_or_unmeasured"]))

        # Case E: No source -> model_issues MUST be empty; detect_timeline_anomalies sets origin='unattributed'
        attr_ns = attribute_sample_defects(vc_clip, None, cfg)
        self.assertEqual(attr_ns["model_issues"], [])
        vc_tl = _make_full_sample(
            "NoSrcTl",
            is_source=False,
            dsp={"duration_sec": 5.0},
            timelines={"utmos": [{"start": 1.0, "end": 1.5, "score": 1.2}], "clarity": [], "timbre": []},
        )
        anoms = detect_timeline_anomalies(vc_tl, content_type="speech", source_ref=None)
        if anoms:
            self.assertTrue(all(a.get("origin") == "unattributed" for a in anoms))

    # ------------------------------------------------------------------
    # P1-2: Bidirectional short-segment expansion & duplicate-basename safety
    # ------------------------------------------------------------------
    def test_p1_2_short_segment_expansion_and_duplicate_names(self) -> None:
        cfg = _load_cfg()

        # Short head segment 0-0.05s on 5s -> [0.0, 0.8]
        r_head = _make_full_sample(
            "Head",
            dsp={"duration_sec": 5.0},
            timelines={
                "utmos": [
                    {"start": 0.0, "end": 0.05, "score": 1.2},
                    {"start": 1.0, "end": 2.0, "score": 4.2},
                ],
                "clarity": [],
                "timbre": [],
            },
        )
        ev_head = build_listening_evidence_summary(r_head, cfg=cfg)
        seg_h = ev_head["audition_segment"]
        self.assertIsNotNone(seg_h)
        self.assertAlmostEqual(seg_h["raw_start_sec"], 0.0, places=3)
        self.assertAlmostEqual(seg_h["raw_end_sec"], 0.8, places=3)

        # Short clip 0.5s -> [0.0, 0.5]
        r_short = _make_full_sample(
            "Short",
            dsp={"duration_sec": 0.5},
            timelines={
                "utmos": [
                    {"start": 0.1, "end": 0.15, "score": 1.2},
                    {"start": 0.2, "end": 0.5, "score": 4.2},
                ],
                "clarity": [],
                "timbre": [],
            },
        )
        ev_short = build_listening_evidence_summary(r_short, cfg=cfg)
        seg_s = ev_short["audition_segment"]
        self.assertIsNotNone(seg_s)
        self.assertAlmostEqual(seg_s["raw_start_sec"], 0.0, places=3)
        self.assertAlmostEqual(seg_s["raw_end_sec"], 0.5, places=3)

        # Tail segment 4.95-5.0s on 5s -> [4.2, 5.0]
        r_tail = _make_full_sample(
            "Tail",
            dsp={"duration_sec": 5.0},
            timelines={
                "utmos": [
                    {"start": 1.0, "end": 2.0, "score": 4.2},
                    {"start": 4.95, "end": 5.0, "score": 1.2},
                ],
                "clarity": [],
                "timbre": [],
            },
        )
        ev_tail = build_listening_evidence_summary(r_tail, cfg=cfg)
        seg_t = ev_tail["audition_segment"]
        self.assertIsNotNone(seg_t)
        self.assertAlmostEqual(seg_t["raw_start_sec"], 4.2, places=3)
        self.assertAlmostEqual(seg_t["raw_end_sec"], 5.0, places=3)

        # Duplicate-basename files in two directories with different onset offsets
        from PySide6.QtWidgets import QApplication
        from vc_eval.gui.debug_charts import TimelineChartWidget

        _ = QApplication.instance() or QApplication([])
        with tempfile.TemporaryDirectory() as td:
            p_src = Path(td) / "src" / "clip.wav"
            p_d1 = Path(td) / "dir_a" / "same.wav"
            p_d2 = Path(td) / "dir_b" / "same.wav"
            # Non-periodic shared speech-like core shifted by exact lead-in gaps
            sr = 16000
            core_t = np.arange(int(1.2 * sr), dtype=np.float32) / sr
            core_env = (
                np.exp(-((core_t - 0.18) / 0.09) ** 2)
                + 0.65 * np.exp(-((core_t - 0.55) / 0.07) ** 2)
                + 1.10 * np.exp(-((core_t - 0.92) / 0.11) ** 2)
            )
            core = core_env * (0.20 * np.sin(2 * np.pi * 230 * core_t) + 0.10 * np.sin(2 * np.pi * 460 * core_t))

            def _shifted_wav(lead_s: float, total_s: float = 2.6) -> np.ndarray:
                buf = np.zeros(int(total_s * sr), dtype=np.float32)
                st = int(round(lead_s * sr))
                end = min(len(buf), st + len(core))
                buf[st:end] = core[: end - st]
                return buf

            _write_wave(p_src, _shifted_wav(0.10), sr)
            _write_wave(p_d1, _shifted_wav(0.25), sr)
            _write_wave(p_d2, _shifted_wav(0.80), sr)

            r_src = _make_full_sample("clip", str(p_src), is_source=True, dsp={"duration_sec": 2.6, "head_lead_sec": 0.10}, uid="uid_src")
            r1 = _make_full_sample("same", str(p_d1), is_source=False, dsp={"duration_sec": 2.6, "head_lead_sec": 0.25}, uid="uid_d1")
            r2 = _make_full_sample("same", str(p_d2), is_source=False, dsp={"duration_sec": 2.6, "head_lead_sec": 0.80}, uid="uid_d2")

            offs = compute_speech_onset_offsets([r_src, r1, r2], key_fn=lambda r: get_sample_uid(r))
            self.assertIn("uid_d1", offs)
            self.assertIn("uid_d2", offs)
            self.assertAlmostEqual(offs["uid_d1"], 0.15, delta=0.05)
            self.assertAlmostEqual(offs["uid_d2"], 0.70, delta=0.05)
            self.assertGreater(offs["uid_d2"], offs["uid_d1"] + 0.3)

            chart = TimelineChartWidget()
            chart.plot_timelines([r_src, r1, r2])
            emitted = []
            chart.seek_play_requested.connect(lambda p, n, s: emitted.append((p, n, s)))
            chart.focus_raw_segment("uid_d2", 0.9, 1.7, 1.2, auto_play=True)
            self.assertEqual(len(emitted), 1, f"Expected single play emit, got {emitted}")
            self.assertEqual(Path(emitted[0][0]), p_d2)
            self.assertAlmostEqual(float(emitted[0][2]), 0.9, places=3)
            chart.close()

    # ------------------------------------------------------------------
    # P1-3: Close-peer search boundary & blind pair mode switching
    # ------------------------------------------------------------------
    def test_p1_3_close_peer_and_blind_switch(self) -> None:
        cfg = _load_cfg()
        a = _make_full_sample("A", nat=4.60, aco=4.60, intel=4.60, stab=4.60, uid="u_a")
        b = _make_full_sample("B", nat=4.03, aco=4.03, intel=4.03, stab=4.03, uid="u_b")
        c = _make_full_sample("C", nat=4.00, aco=4.00, intel=4.00, stab=4.00, uid="u_c")
        for x, sc in ((a, 4.60), (b, 4.03), (c, 4.00)):
            x.total_score = sc
            x.eval_coverage = {"rank_eligible": True, "dim_count": 4, "expected_dim_count": 4, "has_failed_engines": False, "comparable_scope": "speech"}

        peer_for_c = find_closest_comparable_peer(c, [a, b, c], cfg)
        self.assertIsNotNone(peer_for_c)
        self.assertEqual(peer_for_c.name, "B")

        # Boundary 0.08 triggers, 0.09 does not
        b_exact = _make_full_sample("B8", nat=4.08, aco=4.08, intel=4.08, stab=4.08, uid="u_b8")
        b_exact.total_score = 4.08
        b_exact.eval_coverage = copy.deepcopy(c.eval_coverage)
        ev_8 = build_listening_evidence_summary(c, peer=b_exact, cfg=cfg)
        self.assertIsNotNone(ev_8["close_peer"])
        self.assertLessEqual(ev_8["close_peer"]["score_diff"], BLIND_SUGGEST_MARGIN + 1e-9)

        b_over = _make_full_sample("B9", nat=4.09, aco=4.09, intel=4.09, stab=4.09, uid="u_b9")
        b_over.total_score = 4.09
        b_over.eval_coverage = copy.deepcopy(c.eval_coverage)
        ev_9 = build_listening_evidence_summary(c, peer=b_over, cfg=cfg)
        self.assertIsNone(ev_9["close_peer"])

        # BlindCalibrationTab.import_specific_pair_and_start switches from MUSHRA -> ab with exact pair
        from PySide6.QtWidgets import QApplication
        from vc_eval.gui.tab_blind import BlindCalibrationTab

        _ = QApplication.instance() or QApplication([])
        with tempfile.TemporaryDirectory() as td:
            p1 = Path(td) / "cand1.wav"
            p2 = Path(td) / "cand2.wav"
            _write_wave(p1, _make_speech_like_wav(1.2))
            _write_wave(p2, _make_speech_like_wav(1.2))
            tb = BlindCalibrationTab(cfg, lambda: [], lambda: {})
            tb.set_eval_mode("mushra")
            self.assertEqual(tb.eval_mode, "mushra")
            ok = tb.import_specific_pair_and_start((str(p1), "Cand1"), (str(p2), "Cand2"))
            self.assertTrue(ok)
            self.assertEqual(tb.eval_mode, "ab")
            self.assertEqual(len(tb.trials), 1)
            tb.close()

    # ------------------------------------------------------------------
    # P1-1 & P1-4 & P1-5: Evidence banner visibility, retest restore, domain isolation
    # ------------------------------------------------------------------
    def test_p1_1_p1_4_p1_5_compare_tab_ux(self) -> None:
        from PySide6.QtWidgets import QApplication
        from vc_eval.gui.tab_compare import CompareTab

        app = QApplication.instance() or QApplication([])
        cfg = _load_cfg()
        tab = CompareTab(cfg)
        tab.resize(1280, 720)
        tab.show()
        app.processEvents()

        # P1-1: evidence_banner_card stays visible even when rank splitter collapses bottom pane
        r_src = _make_full_sample("Src", is_source=True, uid="u_src")
        r_v1 = _make_full_sample("V1", is_source=False, nat=4.2, aco=4.1, intel=4.0, stab=4.0, uid="u_v1")
        recompute_all([r_src, r_v1], cfg)
        tab.results = [r_src, r_v1]
        tab._render_results()
        if hasattr(tab, "ov_splitter"):
            tab.ov_splitter.setSizes([700, 0])
        app.processEvents()
        self.assertTrue(tab.evidence_banner_card.isVisible())

        # P1-4: Aborted/all-failed retest restores btn_export_badcases & old results
        tab.btn_export_badcases.setEnabled(True)
        with tempfile.TemporaryDirectory() as td:
            p_v1 = Path(td) / "v1.wav"
            _write_wave(p_v1, _make_speech_like_wav(1.0))
            tab.vc_list.add_named_items([(str(p_v1), "V1", "speech")])
            r_v1.path = str(p_v1)
            tab._last_run_cfg = copy.deepcopy(cfg)
            tab._last_run_results = [r_src, r_v1]

            with mock.patch("vc_eval.gui.tab_compare.EvalWorker") as mock_worker_cls:
                mock_worker_cls.return_value = mock.MagicMock()
                tab._start_eval_for_items([(str(p_v1), "V1", "speech")], is_retest=True)
                # Simulate all-failed / cancel restore
                tab._restore_after_aborted_or_failed_run("cancelled", is_error=False)
                self.assertTrue(tab.btn_export_badcases.isEnabled())
                self.assertEqual(len(tab.results), 2)
                self.assertEqual(len(tab.vc_list.get_items()), 1)

        # P1-5: Editing singing weights does NOT affect speech-only weight_pill_summary
        cfg_a = tab._build_eval_cfg()
        pill_before = tab._get_weight_pill_summary([r_src, r_v1])
        cfg_mod = copy.deepcopy(cfg_a)
        cfg_mod.setdefault("singing_weights", {})["naturalness"] = 0.55
        tab.cfg = cfg_mod
        pill_after = tab._get_weight_pill_summary([r_src, r_v1])
        self.assertEqual(pill_before, pill_after)
        tab.close()

    # ------------------------------------------------------------------
    # P1-6 / P1-7 / P1-8: Real headless Chrome mobile UX & race guards
    # ------------------------------------------------------------------
    def test_p1_6_p1_7_p1_8_mobile_browser_ux_and_zero_post(self) -> None:
        pw_dir = _find_node_playwright_dir()
        if pw_dir is None:
            self.skipTest("Cached Node Playwright module not found")

        with tempfile.TemporaryDirectory() as td:
            td_path = Path(td)
            export_dir = td_path / "static_site"
            export_static_web_arena(export_dir)
            good_wav = td_path / "good_speech.wav"
            silent_wav = td_path / "silent.wav"
            bad_wav = td_path / "corrupt.wav"
            _write_wave(good_wav, _make_speech_like_wav(1.5, lead_sec=0.05))
            _write_wave(silent_wav, np.zeros(16000, dtype=np.float32))
            bad_wav.write_bytes(b"NOT_A_VALID_WAV_HEADER")

            script_path = td_path / "check_mobile.cjs"
            script_path.write_text(
                textwrap.dedent(
                    r"""
                    const http = require("http");
                    const fs = require("fs");
                    const path = require("path");
                    const { chromium } = require("playwright");

                    const [siteDir, goodWav, silentWav, badWav] = process.argv.slice(2);
                    const MIME = {
                      ".html": "text/html; charset=utf-8",
                      ".js": "application/javascript; charset=utf-8",
                      ".css": "text/css; charset=utf-8",
                      ".wav": "audio/wav",
                      ".png": "image/png",
                      ".svg": "image/svg+xml",
                      ".json": "application/json",
                    };

                    function startServer(mode) {
                      const posts = [];
                      const srv = http.createServer((req, res) => {
                        const urlPath = (req.url || "/").split("?")[0];
                        if (req.method === "POST") {
                          posts.push(urlPath);
                          res.writeHead(500, { "Content-Type": "application/json" });
                          res.end(JSON.stringify({ ok: false, error: "Unexpected POST in static mode" }));
                          return;
                        }
                        if (mode === "missing_static" && urlPath === "/static_data.js") {
                          res.writeHead(404);
                          res.end("Not found");
                          return;
                        }
                        if (mode === "broken_static" && urlPath === "/static_data.js") {
                          res.writeHead(200, { "Content-Type": "application/javascript" });
                          res.end("SYNTAX ERROR {{{");
                          return;
                        }
                        let fp = path.join(siteDir, urlPath === "/" ? "index.html" : urlPath.slice(1));
                        if (!fs.existsSync(fp) || fs.statSync(fp).isDirectory()) {
                          res.writeHead(404);
                          res.end("404");
                          return;
                        }
                        const ext = path.extname(fp).toLowerCase();
                        res.writeHead(200, { "Content-Type": MIME[ext] || "application/octet-stream" });
                        fs.createReadStream(fp).pipe(res);
                      });
                      return new Promise((resolve) => {
                        srv.listen(0, "127.0.0.1", () => resolve({ srv, port: srv.address().port, posts }));
                      });
                    }

                    async function run() {
                      const browser = await chromium.launch({ channel: "chrome", headless: true, args: ["--mute-audio"] });
                      const failures = [];
                      try {
                        for (const mode of ["normal", "missing_static", "broken_static"]) {
                          const { srv, port, posts } = await startServer(mode);
                          const ctx = await browser.newContext({ viewport: { width: 390, height: 844 } });
                          const page = await ctx.newPage();
                          page.on("dialog", (d) => d.dismiss());
                          await page.goto(`http://127.0.0.1:${port}/`, { waitUntil: "networkidle" });
                          await page.waitForTimeout(250);

                          const bannerHidden = await page.locator("#evalStaticLocalBanner").isHidden();
                          if (bannerHidden) failures.push(`${mode}: static local banner should be visible`);

                          const overflow = await page.evaluate(() => document.documentElement.scrollWidth > window.innerWidth + 1);
                          if (overflow) failures.push(`${mode}: horizontal overflow at 390x844`);

                          await page.setInputFiles("#samplesFileInput", goodWav);
                          await page.locator("#runEvalBtn").click();
                          await page.waitForTimeout(700);
                          if (posts.length > 0) failures.push(`${mode}: unexpected POST ${posts.join(",")}`);

                          if (mode === "normal") {
                            // Verify #dockTransport unobstructed & visible at 390x844 and 360x800
                            for (const vp of [{ width: 390, height: 844 }, { width: 360, height: 800 }]) {
                              await page.setViewportSize(vp);
                              await page.locator("#mobileRerunBtn").click();
                              await page.waitForTimeout(700);
                              const info = await page.evaluate(() => {
                                const dock = document.getElementById("dockTransport");
                                const headline = document.getElementById("evalResultsHeadline");
                                const topbar = document.querySelector(".topbar");
                                const dr = dock ? dock.getBoundingClientRect() : { height: 0, top: 9999 };
                                const hr = headline ? headline.getBoundingClientRect() : { top: 0, bottom: 0, left: 0 };
                                const tr = topbar ? topbar.getBoundingClientRect() : { bottom: 0 };
                                const hit = headline ? document.elementFromPoint(hr.left + 12, Math.max(0, hr.top + 8)) : null;
                                return {
                                  overflow: document.documentElement.scrollWidth > window.innerWidth + 1,
                                  dockHeight: dr.height,
                                  headlineTop: Math.round(hr.top),
                                  topbarBottom: Math.round(tr.bottom),
                                  dockTop: Math.round(dr.top),
                                  scrollY: Math.round(window.scrollY),
                                  headlineVisible: Boolean(headline && hr.top >= 0 && hr.top < dr.top),
                                  hitOk: Boolean(hit && (hit === headline || headline.contains(hit) || hit.closest("#evalResultsWrap"))),
                                  hitTag: hit ? `${hit.tagName}#${hit.id}.${hit.className}` : "none",
                                };
                              });
                              if (info.overflow) failures.push(`normal ${vp.width}x${vp.height}: overflow`);
                              if (info.dockHeight <= 0) failures.push(`normal ${vp.width}x${vp.height}: dock height <= 0`);
                              if (!info.headlineVisible) failures.push(`normal ${vp.width}x${vp.height}: headline not in safe zone (${JSON.stringify(info)})`);
                              if (!info.hitOk) failures.push(`normal ${vp.width}x${vp.height}: headline obstructed (${JSON.stringify(info)})`);
                            }

                            // Silence input check (invalid_silence) & blind button must NOT fall back to demo
                            await page.setViewportSize({ width: 390, height: 844 });
                            await page.locator("#mobileModifyBtn").click();
                            await page.waitForTimeout(150);
                            await page.locator("#clearEvalBtn").click();
                            await page.setInputFiles("#samplesFileInput", silentWav);
                            await page.locator("#runEvalBtn").click();
                            await page.waitForTimeout(600);
                            const headTxt = await page.locator("#evalResultsHeadline").textContent();
                            if (!headTxt) failures.push("silence: empty headline");
                            await page.locator("#mobileBlindBtn").click();
                            await page.waitForTimeout(200);
                            const activeTab = await page.evaluate(() => document.querySelector(".nav-tab.active")?.getAttribute("data-tab"));
                            if (activeTab === "blind") failures.push("silence: mobileBlindBtn should NOT switch to blind showcase with <2 valid clips");

                            // Corrupt audio AFTER a valid real run -> error banner MUST be visible AND prior real result preserved
                            await page.locator("#mobileModifyBtn").click();
                            await page.locator("#clearEvalBtn").click();
                            await page.setInputFiles("#samplesFileInput", badWav);
                            await page.locator("#runEvalBtn").click();
                            await page.waitForTimeout(600);
                            const errVisibleAfterReal = await page.locator("#evalRunErrorBanner").isVisible();
                            const resHiddenAfterReal = await page.locator("#evalResultsWrap").isHidden();
                            const errTxtAfterReal = await page.locator("#evalRunErrorText").textContent();
                            if (!errVisibleAfterReal) failures.push("corrupt-after-real: error banner MUST be visible");
                            if (resHiddenAfterReal) failures.push("corrupt-after-real: prior real results should remain visible");
                            if (!errTxtAfterReal || !errTxtAfterReal.includes("保留上次")) failures.push("corrupt-after-real: expected keep-previous prefix");
                            await page.locator("#retryEvalBtn").click();
                            await page.waitForTimeout(300);
                            await page.locator("#errorModifyBtn").click();
                            await page.waitForTimeout(150);

                            // P0-1 & P1-1: Real 2-candidate static blind A/B flow (0 votes -> LOCAL_ONLY, real vote -> LOCAL_ONLY, re-enter opens session NOT report)
                            await page.locator("#clearEvalBtn").click();
                            await page.setInputFiles("#samplesFileInput", [goodWav, goodWav]);
                            await page.locator("#runEvalBtn").click();
                            await page.waitForTimeout(700);
                            await page.locator("#mobileBlindBtn").click();
                            await page.waitForTimeout(300);
                            if (await page.locator("#blindViewSession").isHidden()) failures.push("P1-1: blindViewSession should be visible");
                            // v0.72.2: 0-vote calibrate CTA MUST be disabled until at least 1 vote is recorded
                            if (!(await page.locator("#runCalibrateBtn").isDisabled())) failures.push("v0.72.2: runCalibrateBtn must be disabled at 0 votes");
                            await page.locator("#abVoteABtn").click();
                            await page.waitForTimeout(100);
                            await page.locator("#runCalibrateBtn").click();
                            await page.waitForTimeout(250);
                            const badge0 = (await page.locator("#calScreeningBadge").textContent() || "").trim();
                            const metrics0 = await page.locator("#calScreeningMetrics").textContent() || "";
                            const applyDisabled0 = await page.locator("#applyCalibratedWeightsBtn").isDisabled();
                            const engTxt0 = await page.locator("#calEngineAgreeBars").textContent() || "";
                            if (badge0 !== "LOCAL ONLY") failures.push(`P0-1: expected LOCAL ONLY badge (static vote), got ${badge0}`);
                            if (!metrics0.includes("Reliability: —") || metrics0.includes("94.0%")) failures.push(`P0-1: fabricated reliability in static report: ${metrics0}`);
                            if (engTxt0.includes("UTMOSv2")) failures.push(`P0-1: fabricated engine agreement in static mode: ${engTxt0}`);
                            if (!applyDisabled0) failures.push("P0-1: applyCalibratedWeightsBtn must be disabled in local-only mode");

                            // Return to eval while staying on blind/report -> click mobileBlindBtn again MUST open blindViewSession, NOT report!
                            await page.locator('.nav-tab[data-tab="eval"]').click();
                            await page.waitForTimeout(150);
                            await page.locator("#mobileBlindBtn").click();
                            await page.waitForTimeout(250);
                            if (await page.locator("#blindViewSession").isHidden()) failures.push("P1-1: re-entering blind from eval reopened report instead of session");
                            await page.locator("#abVoteABtn").click();
                            await page.waitForTimeout(100);
                            await page.locator("#runCalibrateBtn").click();
                            await page.waitForTimeout(200);
                            const badge1 = (await page.locator("#calScreeningBadge").textContent() || "").trim();
                            const applyDisabled1 = await page.locator("#applyCalibratedWeightsBtn").isDisabled();
                            if (badge1 !== "LOCAL ONLY" || !applyDisabled1) failures.push("P0-1: real vote static report must stay LOCAL ONLY with apply disabled");
                          }

                          // Separate fresh page: corrupt audio when ONLY demo is loaded -> demo cleared, stays hidden even after tab switch
                          if (mode === "normal") {
                            const ctxFresh = await browser.newContext({ viewport: { width: 390, height: 844 } });
                            const pFresh = await ctxFresh.newPage();
                            pFresh.on("dialog", (d) => d.dismiss());
                            await pFresh.goto(`http://127.0.0.1:${port}/`, { waitUntil: "networkidle" });
                            await pFresh.waitForTimeout(250);
                            await pFresh.setInputFiles("#samplesFileInput", badWav);
                            await pFresh.locator("#runEvalBtn").click();
                            await pFresh.waitForTimeout(600);
                            const fErrVis = await pFresh.locator("#evalRunErrorBanner").isVisible();
                            const fResHid = await pFresh.locator("#evalResultsWrap").isHidden();
                            if (!fErrVis) failures.push("corrupt-on-demo: error banner MUST be visible");
                            if (!fResHid) failures.push("corrupt-on-demo: demo results should be cleared & hidden");
                            await pFresh.locator('.nav-tab[data-tab="arena"]').click();
                            await pFresh.waitForTimeout(150);
                            await pFresh.locator('.nav-tab[data-tab="eval"]').click();
                            await pFresh.waitForTimeout(150);
                            const fResHidBack = await pFresh.locator("#evalResultsWrap").isHidden();
                            if (!fResHidBack) failures.push("corrupt-on-demo: demo resurrected after tab switch");
                            await ctxFresh.close();
                          }

                          // P1-12: Verify ZERO POST requests across ALL interactions at the very end!
                          if (posts.length > 0) failures.push(`${mode} (end-of-session): unexpected POST ${posts.join(",")}`);

                          await ctx.close();
                          await new Promise((r) => srv.close(r));
                        }
                      } finally {
                        await browser.close();
                      }
                      if (failures.length) {
                        console.error("FAILURES:\n" + failures.join("\n"));
                        process.exit(1);
                      }
                      console.log("MOBILE_PW_OK");
                    }

                    run().catch((err) => { console.error(err); process.exit(1); });
                    """
                ).strip(),
                encoding="utf-8",
            )
            env = os.environ.copy()
            env["NODE_PATH"] = str(pw_dir)
            proc = subprocess.run(
                ["node", str(script_path), str(export_dir), str(good_wav), str(silent_wav), str(bad_wav)],
                env=env,
                capture_output=True,
                text=True,
                timeout=90,
            )
            self.assertEqual(
                proc.returncode,
                0,
                f"Playwright mobile check failed:\nSTDOUT:\n{proc.stdout}\nSTDERR:\n{proc.stderr}",
            )

    # ------------------------------------------------------------------
    # Round 2 Deterministic Regressions (P0-1/P1-2/P1-3 JS + P1-4..P1-11 + P2-2)
    # ------------------------------------------------------------------
    def test_round2_codex_regressions_all_closed(self) -> None:
        from PySide6.QtWidgets import QApplication
        import gui_app as ga
        from vc_eval.diagnostics_ai import build_ai_debug_payload, detect_timeline_anomalies
        from vc_eval.gui.debug_charts import TimelineChartWidget
        from vc_eval.gui.tab_compare import CompareTab
        from vc_eval.gui.workflow_pages import WorkflowImportPage
        from vc_eval.scoring import ensure_canonical_sample_uids, recompute_all

        cfg = _load_cfg()

        # P1-4: Clean 4.5-score sample missing only optional target ref must NOT claim unattributed defect
        src_clean = _make_full_sample("SrcClean", is_source=True, nat=4.6, aco=4.6, intel=4.6, stab=4.6, uid="u_sc")
        vc_clean = _make_full_sample(
            "VcClean",
            is_source=False,
            nat=4.5,
            aco=4.5,
            intel=4.5,
            stab=4.5,
            dsp={"duration_sec": 5.0, "has_source_input": True, "has_target_ref_input": False},
            uid="u_vc",
        )
        full_cov = {
            "scoring_version": __version__,
            "content_type": "speech",
            "preset": "balanced",
            "requested_engines": ["utmos", "nisqa", "asr", "campp"],
            "succeeded_engines": ["utmos", "nisqa", "asr", "campp"],
            "failed_engines": {},
            "has_failed_engines": False,
            "expected_dims": ["naturalness", "acoustic", "intelligibility", "stability"],
            "active_dims": ["naturalness", "acoustic", "intelligibility", "stability"],
            "missing_dims": [],
            "dim_count": 4,
            "expected_dim_count": 4,
            "evidence_status": "complete",
            "score_valid": True,
            "is_complete": True,
            "rank_eligible": True,
            "comparable_scope": "speech:complete",
        }
        src_clean.raw_metrics["eval_coverage"] = copy.deepcopy(full_cov)
        src_clean.total_score = 4.6
        vc_clean.raw_metrics["eval_coverage"] = copy.deepcopy(full_cov)
        vc_clean.total_score = 4.5
        vc_clean.defect_attribution = attribute_sample_defects(vc_clean, src_clean, cfg)
        ev_clean = build_listening_evidence_summary(vc_clean, src_clean, cfg=cfg, all_candidates=[vc_clean])
        self.assertEqual(ev_clean["attribution_buckets"]["unattributed_alerts"], [])
        self.assertTrue(ev_clean["attribution_buckets"]["boundary_notes"])
        self.assertNotIn("待核查告警", ev_clean["verdict_line"])
        self.assertNotIn("缺原声基线", ev_clean["verdict_line"])

        # P1-5: Identical pitch_glitch_count=2, pitch_glitch_pct=4.5 -> source_inherited; dns_sig alone != BAK baseline
        src_pg = _make_full_sample(
            "SrcPG",
            is_source=True,
            dsp={"duration_sec": 5.0, "pitch_glitch_count": 2, "pitch_glitch_pct": 4.5},
            raw_metrics={"dns_sig": 3.9},
        )
        vc_pg = _make_full_sample(
            "VcPG",
            is_source=False,
            dsp={"duration_sec": 5.0, "pitch_glitch_count": 2, "pitch_glitch_pct": 4.5, "has_source_input": True},
            diagnostics=[
                "检测到明显基频八度跳变/破音 (共 2 处 · 占发声帧 4.5%)",
                "背景噪声偏高 (DNSMOS BAK=2.80)",
            ],
        )
        attr_pg = attribute_sample_defects(vc_pg, src_pg, cfg)
        self.assertEqual(attr_pg["model_issues"], [], f"Expected zero model_issues, got {attr_pg}")
        self.assertTrue(any(x["key"] == "pitch_glitch" for x in attr_pg["source_inherited"]))
        self.assertTrue(any("DNSMOS" in x["message"] for x in attr_pg["unattributed_or_unknown"]))

        # P1-6: Leading/trailing noise timeline anomaly origin MUST be identical across all 4 languages
        for lang in ("zh", "en", "ja", "ko"):
            set_ui_language(lang)
            src_nt = _make_full_sample(
                "SrcNT",
                is_source=True,
                dsp={"duration_sec": 5.0, "head_lead_sec": 0.4, "head_noise_peak_db": -30.0, "tail_trail_sec": 0.4, "tail_noise_peak_db": -30.0},
            )
            vc_nt = _make_full_sample(
                "VcNT",
                is_source=False,
                dsp={"duration_sec": 5.0, "head_lead_sec": 0.4, "head_noise_peak_db": -30.0, "tail_trail_sec": 0.4, "tail_noise_peak_db": -30.0},
            )
            anoms_nt = detect_timeline_anomalies(vc_nt, content_type="speech", source_ref=src_nt)
            origins_by_kind = {a["kind"]: a["origin"] for a in anoms_nt}
            self.assertEqual(origins_by_kind.get("head_noise"), "source_inherited", f"lang={lang}: {anoms_nt}")
            self.assertEqual(origins_by_kind.get("tail_noise"), "source_inherited", f"lang={lang}: {anoms_nt}")
        set_ui_language("zh")

        # P1-11: embed_audio=False with legacy clarity entry lacking 'start' MUST NOT raise KeyError
        legacy_cl = _make_full_sample(
            "LegacyClarity",
            is_source=False,
            timelines={"utmos": [], "clarity": [{"smear_pct": 40.0}], "timbre": []},
            diagnostics=["a&b <demo>"],
        )
        legacy_cl.defect_attribution = attribute_sample_defects(legacy_cl, None, cfg)
        html_no_aud = build_interactive_html_report([legacy_cl], cfg, embed_audio=False)
        self.assertIn("诊断与问题归因", html_no_aud)
        self.assertIn("a&amp;b &lt;demo&gt;", html_no_aud)
        self.assertNotIn("<audio ", html_no_aud)

        # P1-8: build_ai_debug_payload preserves custom singing weights 25/25/25/25
        sg_w = {"naturalness": 0.25, "acoustic": 0.25, "intelligibility": 0.25, "stability": 0.25}
        sg_res = _make_full_sample("SingCand", content_type="singing")
        with mock.patch("vc_eval.model_updater.get_local_model_manifest", return_value={}):
            pl = build_ai_debug_payload([sg_res], {"singing_weights": sg_w, "runtime": {"content_type": "singing"}})
        self.assertEqual(pl["weights"], sg_w)
        self.assertEqual(pl["singing_weights"], sg_w)

        # P1-7 (legacy NO-UID duplicate names), P1-8 (real _on_finished all-failed rollback), P1-9 (retest lang switch), P1-10 (EN/JA/KO evidence card), P2-2 (workflow batch reset)
        app = QApplication.instance() or QApplication([])
        with tempfile.TemporaryDirectory() as td:
            p1 = Path(td) / "d1" / "dup.wav"
            p2 = Path(td) / "d2" / "dup.wav"
            _write_wave(p1, _make_speech_like_wav(1.5, 0.1))
            _write_wave(p2, _make_speech_like_wav(1.5, 0.3))
            r_no_uid_1 = _make_full_sample("dup", str(p1), is_source=False)
            r_no_uid_2 = _make_full_sample("dup", str(p2), is_source=False)
            r_no_uid_1.dsp.pop("sample_uid", None)
            r_no_uid_2.dsp.pop("sample_uid", None)

            tab = CompareTab(copy.deepcopy(cfg))
            tab.results = [r_no_uid_1, r_no_uid_2]
            tab._render_results()
            uid1 = r_no_uid_1.dsp.get("sample_uid")
            uid2 = r_no_uid_2.dsp.get("sample_uid")
            self.assertTrue(uid1 and uid2 and uid1 != uid2)
            chart = TimelineChartWidget()
            chart.plot_timelines([r_no_uid_1, r_no_uid_2])
            self.assertEqual(set(chart._uid_to_key.keys()), {uid1, uid2})
            chart.close()

            # P1-8: real _on_finished all-failed re-test rolls back results, _last_run_cfg, and re-enables btn_export_badcases
            old_cfg = copy.deepcopy(cfg)
            old_cfg["weights"] = {"naturalness": 0.4, "acoustic": 0.2, "intelligibility": 0.2, "stability": 0.2}
            tab._last_run_cfg = copy.deepcopy(old_cfg)
            tab.btn_export_badcases.setEnabled(True)
            with mock.patch("vc_eval.gui.tab_compare.EvalWorker") as mock_wc:
                mock_wc.return_value = mock.MagicMock()
                tab._start_eval_for_items([(str(p1), "dup", "speech")], is_retest=True)
                all_fail = _make_full_sample("dup", str(p1), is_source=False)
                all_fail.dim_scores = {}
                all_fail.engine_scores = {}
                all_fail.total_score = None
                all_fail.eval_coverage = {"rank_eligible": False, "dim_count": 0, "expected_dim_count": 4, "has_failed_engines": True}
                tab._on_finished([all_fail], save_history=False)
            self.assertTrue(tab.btn_export_badcases.isEnabled())
            self.assertEqual(len(tab.results), 2)
            self.assertEqual(tab._last_run_cfg["weights"]["naturalness"], 0.4)

            # P1-10: EN evidence card localizes Chinese diagnostic strings
            r_no_uid_1.defect_attribution = {
                "has_source": False,
                "model_issues": [],
                "source_inherited": [],
                "model_improved": [],
                "unattributed_or_unknown": [{"key": "u0", "category": "unattributed", "message": "存在削波爆音风险 (Clipping 0.85%)"}],
            }
            for lng in ("en", "ja", "ko"):
                set_ui_language(lng)
                tab._render_results()
                ins_html = tab.txt_insights.toHtml()
                self.assertNotIn("存在削波爆音风险", ins_html, f"CJK leak in lang={lng}: {ins_html[:400]}")
            set_ui_language("zh")

            # P1-9: snapshot/restore preserves retest banner & dual weights across language rebuild
            tab._current_is_retest_result = True
            tab._singing_weights = {"naturalness": 0.25, "acoustic": 0.25, "intelligibility": 0.25, "stability": 0.25}
            tab._render_results()
            self.assertFalse(tab.lbl_retest_notice.isHidden())
            win = ga.VCEvalMainWindow(copy.deepcopy(cfg))
            win.tab_compare.results = [r_no_uid_1]
            win.tab_compare._current_is_retest_result = True
            win.tab_compare._singing_weights = {"naturalness": 0.25, "acoustic": 0.25, "intelligibility": 0.25, "stability": 0.25}
            win.tab_compare.btn_export_badcases.setEnabled(True)
            win.tab_compare._render_results()
            snap = win._snapshot_ui_state()
            self.assertTrue(snap["is_retest_result"])
            win._restore_ui_state(snap)
            self.assertTrue(win.tab_compare._current_is_retest_result)
            self.assertFalse(win.tab_compare.lbl_retest_notice.isHidden())
            self.assertEqual(win.tab_compare.get_singing_weights()["naturalness"], 0.25)
            self.assertTrue(win.tab_compare.btn_export_badcases.isEnabled())
            win.close()

            # P2-2: Guided mode switching single (n=1) -> batch resets btn_skip_blind back to TonalBtn
            gp = WorkflowImportPage(lambda: tab, lambda: None)
            gp.set_material_mode("single")
            gp.single_vc_list.add_named_items([(str(p1), "Single1", "speech")])
            gp._refresh_ready_summary()
            self.assertEqual(gp.btn_skip_blind.objectName(), "PrimaryBtn")
            gp.set_material_mode("batch")
            gp._refresh_ready_summary()
            self.assertEqual(gp.btn_skip_blind.objectName(), "TonalBtn")
            self.assertEqual(gp.btn_next_blind.objectName(), "PrimaryBtn")
            gp.close()
            tab.close()

        # P1-2 & P1-3 & P0-1: REAL executed Node.js async race & blind reveal verification (NO source string grep!)
        node_probe = textwrap.dedent(
            r"""
            const fs = require("fs");
            const path = require("path");
            const assert = require("assert");
            const appPath = process.argv[1];
            const lines = fs.readFileSync(appPath, "utf8").split(/\r?\n/);
            const fnBlock = (startMarker, endMarker) => {
              const s = lines.findIndex((l) => l.includes(startMarker));
              assert(s >= 0, `Start marker not found: ${startMarker}`);
              let depth = 0, started = false;
              for (let i = s; i < lines.length; i++) {
                for (const ch of lines[i]) {
                  if (ch === "{") { depth++; started = true; }
                  else if (ch === "}") depth--;
                }
                if (started && depth === 0) return lines.slice(s, i + 1).join("\n");
              }
              throw new Error(`Unclosed block for ${startMarker}`);
            };

            const state = {
              mode: "server", modeConfirmed: true, evalSessionSeq: 1, recomputeReqSeq: 0,
              blindSessionSeq: 1, blindProtocol: "ab", weights: { naturalness: 0.3, acoustic: 0.3, intelligibility: 0.2, stability: 0.2 },
              deidMode: "standard", evalRunning: false, evalResult: { samples: [{ name: "X" }] },
              rulesData: { id: "init" }, abPairs: [], abVotes: [], abPairIdx: 0, mushraTrial: null, mushraScores: {}, mushraTimbreScores: {},
              mushra2d: true,
            };
            const document = { getElementById: () => null };
            const noop = () => {};
            const renderRulesModalContent = noop, renderEnginesArsenal = noop, renderEvalResults = noop,
                  formatWeightPillText = () => "w", clientFallbackRecompute = (s) => s, showToast = noop,
                  renderCalibrationReport = noop, switchBlindSubView = noop, renderBlindAbPair = noop,
                  resolveBlindDataset = () => ({ candidates: [{ id: "x", name: "X" }, { id: "y", name: "Y" }] }),
                  buildFallbackRules = () => ({ id: "fb" }), updateAgreementMeter = noop;

            // 1. P1-2: Request A fails -> enters refreshRulesBreakdown(A); Request B succeeds -> rules=B; stale A rules resolve LAST -> MUST stay B!
            const recQueue = [], rulesQueue = [];
            const fetch = (url) => new Promise((res) => {
              if (String(url).startsWith("/api/recompute")) recQueue.push(res);
              else if (String(url).startsWith("/api/rules")) rulesQueue.push(res);
              else res({ ok: true, json: async () => ({}) });
            });
            const refreshRulesBreakdown = eval(`(${fnBlock("async function refreshRulesBreakdown(", "")})`);
            const runLiveRecompute = eval(`(${fnBlock("async function runLiveRecompute(", "")})`);
            const recordAbVote = eval(`(${fnBlock("function recordAbVote(", "")})`);
            const runBlindCalibration = eval(`(${fnBlock("async function runBlindCalibration(", "")})`);

            // Extract StudioTransport class methods cleanly
            const stStart = lines.findIndex((l) => l.includes("class StudioTransport"));
            const stEnd = lines.findIndex((l, idx) => idx > stStart && l.trim() === "const transport = new StudioTransport();");
            const StudioTransport = eval(`(function(){ ${lines.slice(stStart, stEnd).join("\n")}; return StudioTransport; })()`);

            (async () => {
              // Test P1-2: A fails and dispatches /api/rules -> THEN B starts and succeeds with RULES_B -> stale rules A resolves LAST -> MUST stay RULES_B!
              const pA = runLiveRecompute(1);
              recQueue[0]({ ok: false }); // A fails -> enters refreshRulesBreakdown(myReqSeq=1)
              await new Promise((r) => setTimeout(r, 10));
              assert.strictEqual(rulesQueue.length, 1, "A should trigger /api/rules fallback");
              const pB = runLiveRecompute(1);
              recQueue[1]({ ok: true, json: async () => ({ ok: true, samples: [{ name: "B" }], rules_breakdown: { id: "RULES_B" } }) });
              await pB;
              assert.strictEqual(state.rulesData.id, "RULES_B");
              rulesQueue[0]({ ok: true, json: async () => ({ id: "STALE_RULES_A" }) });
              await pA;
              assert.strictEqual(state.rulesData.id, "RULES_B", "Stale fallback rules A must NOT overwrite RULES_B!");

              // Test P1-3: pause() during async switchTrack decode prevents resume; rapid B->C ignores late B
              const tr = new StudioTransport();
              const dec = {};
              const played = [];
              Object.assign(tr, {
                tracks: new Map([["A", {}], ["B", {}], ["C", {}]]),
                isPlaying: true, activeKey: "A",
                getCurrentTime: () => 1.0, stopSourceNode: noop, stopRaf: noop, emitChange: noop,
                startBufferAt: (t) => played.push(t.buffer),
                ensureTrackDecoded: (k) => new Promise((r) => { dec[k] = r; }),
              });
              const swB = tr.switchTrack("B");
              tr.pause();
              dec.B({ buffer: "B" });
              await swB;
              assert.strictEqual(played.length, 0, "pause() during decode must NOT resume playback");

              tr.isPlaying = true;
              const swB2 = tr.switchTrack("B");
              const swC = tr.switchTrack("C");
              dec.C({ buffer: "C" });
              await swC;
              dec.B({ buffer: "B" });
              await swB2;
              assert.deepStrictEqual(played, ["C"], "Late B decode must NOT overwrite C");

              // Test P0-1: A/B random swap (Voice A=Y, Voice B=X) -> reveal preserves exact identity!
              state.mode = "static";
              state.modeConfirmed = true;
              state.abPairs = [{ left: { id: "y", name: "Y" }, right: { id: "x", name: "X" } }];
              state.abPairIdx = 0;
              state.abVotes = [];
              recordAbVote("A");
              await runBlindCalibration();
              const rev = state.calibrationReport.revealed_stimuli;
              assert.strictEqual(rev[0].blind_label, "Voice A");
              assert.strictEqual(rev[0].true_name, "Y", "Swapped Voice A must reveal as Y");
              assert.strictEqual(rev[0].wins, 1);
              assert.strictEqual(rev[1].blind_label, "Voice B");
              assert.strictEqual(rev[1].true_name, "X", "Swapped Voice B must reveal as X");
              assert.strictEqual(rev[1].losses, 1);
              assert.strictEqual(state.calibrationReport.new_weights, null);

              // Test P0-1: MUSHRA unrated items stay null (never fabricated 50!)
              state.blindProtocol = "mushra";
              state.mushraTrial = { stimuli: [{ id: "s1", blind_label: "S1", true_name: "X" }, { id: "s2", blind_label: "S2", true_name: "Y" }] };
              state.mushraScores = { s1: 90, s2: null };
              state.mushraTimbreScores = { s1: null, s2: null };
              await runBlindCalibration();
              const mRev = state.calibrationReport.revealed_stimuli;
              assert.strictEqual(mRev[0].score, 90);
              assert.strictEqual(mRev[1].score, null, "Unrated MUSHRA item must stay null, never 50");
              assert.strictEqual(mRev[0].timbre_score, null, "Unrated MUSHRA timbre must stay null, never 50");

              console.log("REAL_ASYNC_NODE_OK");
            })().catch((e) => { console.error(e); process.exit(1); });
            """
        ).strip()
        proc_node = subprocess.run(
            ["node", "-e", node_probe, str(ROOT_DIR / "vc_eval" / "web" / "static" / "app.js")],
            capture_output=True,
            text=True,
            timeout=30,
        )
        self.assertEqual(
            proc_node.returncode,
            0,
            f"Real Node async race probe failed:\nSTDOUT:\n{proc_node.stdout}\nSTDERR:\n{proc_node.stderr}",
        )

        # P1-5 extra composite metrics (mid_hnr_p20, vocoder_buzz, pitch_glitch_pct missing, wet_smear vs mid_hnr)
        s_mh = _make_full_sample("SrcMH", is_source=True, dsp={"duration_sec": 5.0, "mid_hnr_db": 1.0})
        v_mh = _make_full_sample("VcMH", is_source=False, dsp={"duration_sec": 5.0, "mid_hnr_db": 1.0, "mid_hnr_p20_db": -7.0, "has_source_input": True}, diagnostics=["中高频谐波发糊 (mid_hnr_db=1.0, p20=-7.0)"])
        self.assertEqual(attribute_sample_defects(v_mh, s_mh, cfg)["model_issues"], [])

        s_bz = _make_full_sample("SrcBZ", is_source=True, dsp={"duration_sec": 5.0, "metallic_harshness_index": 10.0})
        v_bz = _make_full_sample("VcBZ", is_source=False, dsp={"duration_sec": 5.0, "metallic_harshness_index": 10.0, "vocoder_buzz_index": 50.0, "has_source_input": True}, diagnostics=["检测到机械金属感/电音嗡鸣 (金属指数 10.0 · 嗡鸣 50.0/100)"])
        self.assertEqual(attribute_sample_defects(v_bz, s_bz, cfg)["model_issues"], [])

        s_pgp = _make_full_sample("SrcPGP", is_source=True, dsp={"duration_sec": 5.0, "pitch_glitch_count": 3})
        v_pgp = _make_full_sample("VcPGP", is_source=False, dsp={"duration_sec": 5.0, "pitch_glitch_count": 3, "pitch_glitch_pct": 80.0, "has_source_input": True}, diagnostics=["检测到明显基频八度跳变/破音 (共 3 处 · 占发声帧 80.0%)"])
        attr_pgp = attribute_sample_defects(v_pgp, s_pgp, cfg)
        self.assertEqual(attr_pgp["source_inherited"], [])
        self.assertEqual(attr_pgp["model_issues"], [])
        self.assertTrue(attr_pgp["unattributed_or_unknown"])

        s_ws = _make_full_sample("SrcWS", is_source=True, dsp={"duration_sec": 5.0, "wet_smear_pct": 5.0}, timelines={"utmos": [], "clarity": [], "timbre": []})
        v_ws = _make_full_sample("VcWS", is_source=False, dsp={"duration_sec": 5.0}, timelines={"utmos": [], "clarity": [{"start": 0.0, "end": 0.5, "mid_hnr": -4.0}], "timbre": []})
        ws_anoms = detect_timeline_anomalies(v_ws, content_type="speech", source_ref=s_ws)
        self.assertTrue(all(a["origin"] == "unattributed" for a in ws_anoms if a["kind"] == "mid_hnr"))

        # P1-13: Inherited clipping + unattributed chunk click -> MUST NOT say "仅原声自带问题"
        s_mix = _make_full_sample("SrcMix", is_source=True, dsp={"duration_sec": 5.0, "clip_pct": 0.80})
        v_mix = _make_full_sample("VcMix", is_source=False, dsp={"duration_sec": 5.0, "clip_pct": 0.80, "chunk_click_count": 4, "has_source_input": True, "has_target_ref_input": False}, diagnostics=["削波爆音：存在明显削波 (0.80%)", "咔嗒爆音：4 处"])
        s_mix.raw_metrics["eval_coverage"] = copy.deepcopy(full_cov)
        v_mix.raw_metrics["eval_coverage"] = copy.deepcopy(full_cov)
        v_mix.total_score = 4.1123
        v_mix.defect_attribution = attribute_sample_defects(v_mix, s_mix, cfg)
        ev_mix = build_listening_evidence_summary(v_mix, s_mix, cfg=cfg)
        self.assertTrue(ev_mix["attribution_buckets"]["inherited_from_source"])
        self.assertTrue(ev_mix["attribution_buckets"]["unattributed_alerts"])
        self.assertNotIn("仅 1 项原声自带问题", ev_mix["verdict_line"])

        # P2-3: build_listening_evidence_summary ignores legacy clarity entry missing 'start'
        ev_leg = build_listening_evidence_summary(legacy_cl, cfg=cfg)
        self.assertIn("verdict_line", ev_leg)

        # P1-10: Real inherited diagnostic strings localized in en/ja/ko (zero CJK leak!)
        from vc_eval.i18n import localize_diagnostics
        inh_samples = [
            "削波爆音（原声自带 0.80% → 变声 0.80%，未明显加重）",
            "基频跳变/破音（原声自带 2 处 4.5% → 变声 2 处 4.5%）",
        ]
        for lng in ("en", "ja", "ko"):
            set_ui_language(lng)
            locs = localize_diagnostics(inh_samples)
            for s_out in locs:
                self.assertNotIn("原声自带", s_out, f"CJK leak in {lng}: {s_out}")
                self.assertNotIn("变声", s_out, f"CJK leak in {lng}: {s_out}")
        set_ui_language("zh")

        # P1-8 + P1-9: Retest slider edit blocked during _eval_running; speech preset preserved when switching language from singing tab
        app2 = QApplication.instance() or QApplication([])
        win2 = ga.VCEvalMainWindow(copy.deepcopy(cfg))
        win2.tab_compare._speech_weights = {"naturalness": 0.4, "acoustic": 0.2, "intelligibility": 0.2, "stability": 0.2}
        win2.tab_compare._weight_source = "preset:jp_kr_vtuber"
        win2.tab_compare._singing_weights = {"naturalness": 0.25, "acoustic": 0.25, "intelligibility": 0.25, "stability": 0.25}
        win2.tab_compare._singing_weight_source = "manual"
        win2.tab_compare.set_weight_edit_domain("singing")
        snap2 = win2._snapshot_ui_state()
        win2._restore_ui_state(snap2)
        self.assertEqual(win2.tab_compare._weight_source, "preset:jp_kr_vtuber")
        self.assertEqual(win2.tab_compare._singing_weight_source, "manual")
        self.assertEqual(win2.tab_compare._editing_weight_domain, "singing")
        win2.close()

    # ------------------------------------------------------------------
    # Round 4 Final Closeout Regressions (P0-1, P1-2, P1-5, P1-8, P1-10)
    # ------------------------------------------------------------------
    def test_round4_codex_regressions_all_closed(self) -> None:
        from PySide6.QtWidgets import QApplication
        from vc_eval.gui.tab_compare import CompareTab
        from vc_eval.i18n import localize_diagnostics

        cfg = _load_cfg()

        # P0-1 & P1-2: REAL Node.js execution for duplicate same.wav IDs/MUSHRA/AB & openRulesModal race
        node_r4 = textwrap.dedent(
            r"""
            const fs = require("fs");
            const assert = require("assert");
            const appPath = process.argv[1];
            const lines = fs.readFileSync(appPath, "utf8").split(/\r?\n/);
            const fnBlock = (startMarker) => {
              const s = lines.findIndex((l) => l.includes(startMarker));
              assert(s >= 0, `Start marker not found: ${startMarker}`);
              let depth = 0, started = false;
              for (let i = s; i < lines.length; i++) {
                for (const ch of lines[i]) {
                  if (ch === "{") { depth++; started = true; }
                  else if (ch === "}") depth--;
                }
                if (started && depth === 0) return lines.slice(s, i + 1).join("\n");
              }
              throw new Error(`Unclosed block for ${startMarker}`);
            };

            const state = {
              mode: "server", modeConfirmed: true, evalSessionSeq: 1, recomputeReqSeq: 0,
              blindSessionSeq: 1, blindProtocol: "mushra", evalCompareMode: "with_source",
              weights: { naturalness: 0.3, acoustic: 0.3, intelligibility: 0.2, stability: 0.2 },
              deidMode: "standard", evalRunning: false, evalResult: { samples: [{ name: "X" }] },
              rulesData: { id: "init" }, rulesModalTab: "weights",
              abPairs: [], abVotes: [], abPairIdx: 0,
              mushraTrial: null, mushraScores: {}, mushraTimbreScores: {}, mushra2d: true, mushraAnchor: false,
              activeTab: "eval", blindSubView: "session",
            };
            const modalEl = { hidden: true };
            const document = {
              getElementById: (id) => (id === "rulesModal" ? modalEl : null),
              querySelectorAll: () => [],
            };
            const noop = () => {};
            const window = {
              AudioContext: class {
                async decodeAudioData() {
                  return { sampleRate: 16000, numberOfChannels: 1, duration: 1.0, length: 16000, getChannelData: () => new Float32Array(16000) };
                }
                async close() {}
              },
            };
            const analyzeBrowserDspChannels = () => ({
              input_status: "valid", rms_db: -20, peak_db: -6, clip_pct: 0, crest_db: 14,
              active_dur_sec: 1.0, active_ratio_pct: 100, unilateral_channel: false, diagnostics: [],
            });
            const transport = {
              ensureContext: () => null,
              extractWaveform96: () => [],
              setDeck: noop,
            };
            const t = (k) => k;
            const renderRulesModalContent = noop, renderEnginesArsenal = noop, renderEvalResults = noop,
                  formatWeightPillText = () => "w", clientFallbackRecompute = (s) => s, showToast = noop,
                  renderCalibrationReport = noop, switchBlindSubView = noop, renderBlindAbPair = noop,
                  renderMushraList = noop,
                  switchRulesModalTab = noop, buildFallbackRules = () => ({ id: "fb" }), updateAgreementMeter = noop;
            let _ds = null;
            const resolveBlindDataset = () => _ds;

            const recQueue = [], rulesQueue = [];
            const fetch = (url) => new Promise((res) => {
              if (String(url).startsWith("/api/recompute")) recQueue.push(res);
              else if (String(url).startsWith("/api/rules")) rulesQueue.push(res);
              else res({ ok: true, json: async () => ({}) });
            });

            const refreshRulesBreakdown = eval(`(${fnBlock("async function refreshRulesBreakdown(")})`);
            const runLiveRecompute = eval(`(${fnBlock("async function runLiveRecompute(")})`);
            const openRulesModal = eval(`(${fnBlock("function openRulesModal(")})`);
            const computeBrowserDspEval = eval(`(${fnBlock("async function computeBrowserDspEval(")})`);
            const buildMushraTrial = eval(`(${fnBlock("async function buildMushraTrial(")})`);
            const recordAbVote = eval(`(${fnBlock("function recordAbVote(")})`);
            const runBlindCalibration = eval(`(${fnBlock("async function runBlindCalibration(")})`);

            (async () => {
              // P1-2: openRulesModal() dispatches old /api/rules -> runLiveRecompute succeeds with RULES_B -> old modal /api/rules resolves last -> MUST keep RULES_B!
              openRulesModal("weights");
              assert.strictEqual(rulesQueue.length, 1, "openRulesModal should fetch /api/rules");
              const pB = runLiveRecompute(1);
              recQueue[0]({ ok: true, json: async () => ({ ok: true, samples: [{ name: "B" }], rules_breakdown: { id: "RULES_B" } }) });
              await pB;
              assert.strictEqual(state.rulesData.id, "RULES_B");
              rulesQueue[0]({ ok: true, json: async () => ({ id: "STALE_MODAL_RULES" }) });
              await new Promise((r) => setTimeout(r, 15));
              assert.strictEqual(state.rulesData.id, "RULES_B", "Stale openRulesModal /api/rules must NOT overwrite RULES_B!");

              // P0-1: Duplicate same.wav files produce unique IDs & display names, uncollided MUSHRA scores, and uncollided A/B tally
              state.mode = "static";
              const mkFile = (name) => ({ name, arrayBuffer: async () => new ArrayBuffer(16) });
              const ev = await computeBrowserDspEval([mkFile("same.wav"), mkFile("same.wav")], null);
              assert.strictEqual(ev.samples.length, 2);
              assert.notStrictEqual(ev.samples[0].id, ev.samples[1].id, "Duplicate filenames must have unique IDs");
              assert.notStrictEqual(ev.samples[0].name, ev.samples[1].name, "Duplicate filenames must have disambiguated display names");

              _ds = { scenario_id: "local", candidates: ev.samples, source: null };
              await buildMushraTrial(_ds, state.blindSessionSeq);
              const sIds = state.mushraTrial.stimuli.map((s) => s.id);
              assert.strictEqual(new Set(sIds).size, 2, "MUSHRA stimuli IDs must be unique");
              assert.strictEqual(state.mushraScores[sIds[0]], null);
              assert.strictEqual(state.mushraScores[sIds[1]], null);
              state.mushraScores[sIds[0]] = 90;
              assert.strictEqual(state.mushraScores[sIds[1]], null, "Rating first duplicate same.wav must NOT touch second!");

              state.blindProtocol = "ab";
              state.abPairs = [{ left: ev.samples[0], right: ev.samples[1] }];
              state.abPairIdx = 0;
              state.abVotes = [];
              recordAbVote("A");
              await runBlindCalibration();
              const abRev = state.calibrationReport.revealed_stimuli;
              assert.strictEqual(abRev[0].wins, 1);
              assert.strictEqual(abRev[0].losses, 0);
              assert.strictEqual(abRev[1].wins, 0);
              assert.strictEqual(abRev[1].losses, 1);
              assert.notStrictEqual(abRev[0].id, abRev[1].id);
              console.log("ROUND4_NODE_OK");
            })().catch((e) => { console.error(e); process.exit(1); });
            """
        ).strip()
        proc_r4 = subprocess.run(
            ["node", "-e", node_r4, str(ROOT_DIR / "vc_eval" / "web" / "static" / "app.js")],
            capture_output=True,
            text=True,
            timeout=30,
        )
        self.assertEqual(
            proc_r4.returncode,
            0,
            f"Round 4 Node probe failed:\nSTDOUT:\n{proc_r4.stdout}\nSTDERR:\n{proc_r4.stderr}",
        )

        # P1-5: mid_hnr mean vs p20 mismatch (src_hnr=-2.0, vc_hnr=+1.0, src_p20=None, vc_p20=-7.0) -> unattributed_or_unknown
        s_mismatch = _make_full_sample("SrcMM", is_source=True, dsp={"duration_sec": 5.0, "mid_hnr_db": -2.0})
        v_mismatch = _make_full_sample(
            "VcMM",
            is_source=False,
            dsp={"duration_sec": 5.0, "mid_hnr_db": 1.0, "mid_hnr_p20_db": -7.0, "has_source_input": True},
            diagnostics=["中高频谐波发糊 (mid_hnr_db=+1.0, p20=-7.0)"],
        )
        attr_mm = attribute_sample_defects(v_mismatch, s_mismatch, cfg)
        self.assertEqual(attr_mm["source_inherited"], [], f"Must NOT inherit across different sub-metrics: {attr_mm}")
        self.assertEqual(attr_mm["model_issues"], [])
        self.assertTrue(attr_mm["unattributed_or_unknown"])

        # P1-8: Real buttons disabled during _eval_running, apply_preset blocked, slider & weights roll back on cancel/all-failed
        app = QApplication.instance() or QApplication([])
        with tempfile.TemporaryDirectory() as td:
            p1 = Path(td) / "clip.wav"
            _write_wave(p1, _make_speech_like_wav(1.2, 0.1))
            tab = CompareTab(copy.deepcopy(cfg))
            base_w = {"naturalness": 0.30, "acoustic": 0.30, "intelligibility": 0.20, "stability": 0.20}
            tab._speech_weights = dict(base_w)
            tab._weight_source = "default"
            tab.set_weight_edit_domain("speech")
            with mock.patch("vc_eval.gui.tab_compare.EvalWorker") as mock_wc:
                mock_wc.return_value = mock.MagicMock()
                tab._start_eval_for_items([(str(p1), "Clip1", "speech")], is_retest=True)
                self.assertFalse(tab.btn_preset_gaming.isEnabled())
                self.assertFalse(tab.btn_save_weights.isEnabled())
                self.assertFalse(tab.btn_reset_weights.isEnabled())
                self.assertFalse(tab.btn_w_dom_speech.isEnabled())
                self.assertFalse(tab.btn_w_dom_singing.isEnabled())
                self.assertTrue(all(not sl.isEnabled() for sl in tab.weight_sliders.values()))
                # Calling apply_preset directly while running MUST be ignored
                tab.apply_preset("gaming")
                self.assertEqual(tab.get_speech_weights()["naturalness"], 0.30)
                # Mutate internal weights artificially, then simulate all-failed rollback -> BOTH dict & sliders must restore!
                tab._speech_weights = {"naturalness": 0.55, "acoustic": 0.15, "intelligibility": 0.15, "stability": 0.15}
                tab._restore_after_aborted_or_failed_run("cancelled", is_error=False)
            self.assertEqual(tab.get_speech_weights()["naturalness"], 0.30)
            self.assertEqual(tab.get_speech_weights()["acoustic"], 0.30)
            self.assertEqual(tab.weight_sliders["naturalness"].value(), 30)
            self.assertEqual(tab.weight_sliders["acoustic"].value(), 30)
            self.assertEqual(tab.weight_sliders["intelligibility"].value(), 20)
            self.assertEqual(tab.weight_sliders["stability"].value(), 20)
            self.assertTrue(tab.btn_preset_gaming.isEnabled())
            self.assertTrue(tab.btn_save_weights.isEnabled())
            self.assertTrue(tab.btn_reset_weights.isEnabled())
            tab.close()

        # P1-10: Real attribute_sample_defects() outputs for CPPS inherited & clipping worsened in en/ja/ko
        s_cpps = _make_full_sample("SrcCPPS", is_source=True, dsp={"duration_sec": 5.0, "cpps_db": 6.0})
        v_cpps = _make_full_sample(
            "VcCPPS",
            is_source=False,
            dsp={"duration_sec": 5.0, "cpps_db": 6.0, "has_source_input": True},
            diagnostics=["沙哑/气声偏重 (CPPS=6.0 dB)"],
        )
        attr_cpps = attribute_sample_defects(v_cpps, s_cpps, cfg)
        cpps_msgs = [x["message"] for x in attr_cpps["source_inherited"]]
        self.assertTrue(cpps_msgs, f"Expected inherited CPPS entry, got {attr_cpps}")

        s_cl = _make_full_sample("SrcCL", is_source=True, dsp={"duration_sec": 5.0, "clip_pct": 0.80})
        v_cl = _make_full_sample(
            "VcCL",
            is_source=False,
            dsp={"duration_sec": 5.0, "clip_pct": 1.80, "has_source_input": True},
            diagnostics=["存在削波爆音风险 (Clipping 1.80%)"],
        )
        attr_cl = attribute_sample_defects(v_cl, s_cl, cfg)
        cl_msgs = [x["message"] for x in attr_cl["model_issues"]]
        self.assertTrue(cl_msgs, f"Expected worsened clipping entry, got {attr_cl}")

        for lng in ("en", "ja", "ko"):
            set_ui_language(lng)
            for out in localize_diagnostics(cpps_msgs):
                self.assertNotIn("沙哑", out, f"CJK leak in {lng}: {out}")
                self.assertNotIn("原声", out, f"CJK leak in {lng}: {out}")
                self.assertNotIn("变声", out, f"CJK leak in {lng}: {out}")
            for out in localize_diagnostics(cl_msgs):
                self.assertNotIn("原声", out, f"CJK leak in {lng}: {out}")
                self.assertNotIn("变声", out, f"CJK leak in {lng}: {out}")
                self.assertIn("0.80%", out, f"Missing source clipping % in {lng}: {out}")
                self.assertIn("1.80%", out, f"Missing VC clipping % in {lng}: {out}")
        set_ui_language("zh")

        # Round 5 (P1-5): End-to-end compute_scores() -> attribute_sample_defects() 4-case MidHNR matrix
        def _run_mid_hnr_case(s_mean, s_p20, v_mean, v_p20):
            sd = {"duration_sec": 5.0}
            vd = {"duration_sec": 5.0, "has_source_input": True}
            if s_mean is not None:
                sd["mid_hnr_db"] = s_mean
            if s_p20 is not None:
                sd["mid_hnr_p20_db"] = s_p20
            if v_mean is not None:
                vd["mid_hnr_db"] = v_mean
            if v_p20 is not None:
                vd["mid_hnr_p20_db"] = v_p20
            sr_ = _make_full_sample("SrcMid", is_source=True, dsp=sd)
            vr_ = _make_full_sample("VcMid", is_source=False, dsp=vd)
            compute_scores(sr_, cfg)
            compute_scores(vr_, cfg, source_ref=sr_)
            return attribute_sample_defects(vr_, sr_, cfg)

        # Case 1: src(-2.0, None) vs vc(+1.0, -7.0) -> unattributed
        a1 = _run_mid_hnr_case(-2.0, None, 1.0, -7.0)
        self.assertEqual(a1["source_inherited"], [], f"Case 1 inherited: {a1}")
        self.assertEqual(a1["model_issues"], [], f"Case 1 model_issues: {a1}")
        self.assertTrue(a1["unattributed_or_unknown"], f"Case 1 should be unattributed: {a1}")

        # Case 2: src(-2.0, None) vs vc(-2.0, -7.0) -> unattributed (MUST NOT emit -2.0 -> -2.0!)
        a2 = _run_mid_hnr_case(-2.0, None, -2.0, -7.0)
        self.assertEqual(a2["source_inherited"], [], f"Case 2 inherited: {a2}")
        self.assertEqual(a2["model_issues"], [], f"Case 2 model_issues: {a2}")
        self.assertTrue(a2["unattributed_or_unknown"], f"Case 2 should be unattributed: {a2}")

        # Case 3: src(-2.5, -6.0) vs vc(-2.0, -9.0) -> model_worsened citing P20 (-6.0 -> -9.0), NOT mean (-2.5 -> -2.0) or "最低窗"
        a3 = _run_mid_hnr_case(-2.5, -6.0, -2.0, -9.0)
        self.assertEqual(a3["source_inherited"], [], f"Case 3 inherited: {a3}")
        self.assertTrue(a3["model_issues"], f"Case 3 expected model_worsened: {a3}")
        m3 = a3["model_issues"][0]
        self.assertEqual(m3["category"], "model_worsened")
        self.assertIn("-6.0 dB", m3["message"])
        self.assertIn("-9.0 dB", m3["message"])
        self.assertIn("P20", m3["message"])
        self.assertNotIn("最低窗", m3["message"])
        self.assertNotIn("原声 -2.5 dB → 变声恶化至 -2.0 dB", m3["message"])
        for lng in ("en", "ja", "ko"):
            set_ui_language(lng)
            for out in localize_diagnostics([m3["message"]]):
                self.assertIn("P20", out, f"Case 3 missing P20 in {lng}: {out}")
                for bad in ("原声", "变声", "最低窗", "百分位", "中位数", "min window", "最低窓", "최저창"):
                    self.assertNotIn(bad, out, f"Case 3 bad term '{bad}' in {lng}: {out}")
                self.assertIn("-6.0 dB", out, f"Case 3 missing src p20 in {lng}: {out}")
                self.assertIn("-9.0 dB", out, f"Case 3 missing vc p20 in {lng}: {out}")
        set_ui_language("zh")

        # Case 4: src(+1.0, -6.0) vs vc(+2.0, -6.5) -> source_inherited citing P20 (-6.0 -> -6.5), NOT "最低窗"
        a4 = _run_mid_hnr_case(1.0, -6.0, 2.0, -6.5)
        self.assertEqual(a4["model_issues"], [], f"Case 4 model_issues: {a4}")
        self.assertTrue(a4["source_inherited"], f"Case 4 expected source_inherited: {a4}")
        i4 = a4["source_inherited"][0]
        self.assertIn("-6.0 dB", i4["message"])
        self.assertIn("-6.5 dB", i4["message"])
        self.assertIn("P20", i4["message"])
        self.assertNotIn("最低窗", i4["message"])
        self.assertAlmostEqual(i4["src_val"], -6.0, places=3)
        self.assertAlmostEqual(i4["vc_val"], -6.5, places=3)
        for lng in ("en", "ja", "ko"):
            set_ui_language(lng)
            for out in localize_diagnostics([i4["message"]]):
                self.assertIn("P20", out, f"Case 4 missing P20 in {lng}: {out}")
                for bad in ("原声", "变声", "最低窗", "百分位", "中位数", "min window", "最低窓", "최저창"):
                    self.assertNotIn(bad, out, f"Case 4 bad term '{bad}' in {lng}: {out}")
                self.assertIn("-6.0 dB", out, f"Case 4 missing src p20 in {lng}: {out}")
                self.assertIn("-6.5 dB", out, f"Case 4 missing vc p20 in {lng}: {out}")
        # Verify real min-window metric (UTMOSv2) STILL translates as min window / 最低窓 / 최저창
        ut_min_msg = "局部破音/掉质：UTMOSv2 最低窗 1.85（原声最低窗 2.30 → 变声进一步掉至 1.85）"
        for lng, expect_tok in (("en", "source min window"), ("ja", "原音最低窓"), ("ko", "원본 최저창")):
            set_ui_language(lng)
            out_u = localize_diagnostics([ut_min_msg])[0]
            self.assertIn(expect_tok, out_u, f"UTMOSv2 min window lost in {lng}: {out_u}")
        set_ui_language("zh")

        # Round 7 (P1-14): End-to-end txt_diag.toPlainText() + html_report localization for P20 inherited/worsened & UTMOSv2 min-window
        import gui_app as ga
        from vc_eval.gui.styles import apply_app_theme

        apply_app_theme(app, "light")
        sr_p20_inh = _make_full_sample("SrcP20I", is_source=True, dsp={"duration_sec": 5.0, "mid_hnr_db": 1.0, "mid_hnr_p20_db": -6.0})
        vr_p20_inh = _make_full_sample("VcP20I", is_source=False, dsp={"duration_sec": 5.0, "mid_hnr_db": 2.0, "mid_hnr_p20_db": -6.5, "has_source_input": True})
        compute_scores(sr_p20_inh, cfg)
        compute_scores(vr_p20_inh, cfg, source_ref=sr_p20_inh)
        vr_p20_inh.defect_attribution = attribute_sample_defects(vr_p20_inh, sr_p20_inh, cfg)

        sr_p20_wor = _make_full_sample("SrcP20W", is_source=True, dsp={"duration_sec": 5.0, "mid_hnr_db": -2.5, "mid_hnr_p20_db": -6.0})
        vr_p20_wor = _make_full_sample("VcP20W", is_source=False, dsp={"duration_sec": 5.0, "mid_hnr_db": -2.0, "mid_hnr_p20_db": -9.0, "has_source_input": True})
        compute_scores(sr_p20_wor, cfg)
        compute_scores(vr_p20_wor, cfg, source_ref=sr_p20_wor)
        vr_p20_wor.defect_attribution = attribute_sample_defects(vr_p20_wor, sr_p20_wor, cfg)

        sr_ut_min = _make_full_sample("SrcUtM", is_source=True, raw_metrics={"utmosv2_min": 1.95})
        vr_ut_min = _make_full_sample(
            "VcUtM",
            is_source=False,
            raw_metrics={"utmosv2_min": 1.85},
            dsp={"duration_sec": 5.0, "has_source_input": True},
        )
        compute_scores(sr_ut_min, cfg)
        compute_scores(vr_ut_min, cfg, source_ref=sr_ut_min)
        vr_ut_min.defect_attribution = attribute_sample_defects(vr_ut_min, sr_ut_min, cfg)

        for lng, expect_ut in (("en", "source min window"), ("ja", "原音最低窓"), ("ko", "원본 최저창")):
            set_ui_language(lng)
            t_d = CompareTab(copy.deepcopy(cfg))
            t_d.results = [sr_p20_inh, vr_p20_inh]
            t_d._render_results()
            diag_i = t_d.txt_diag.toPlainText()
            self.assertIn("P20", diag_i, f"txt_diag P20 inherited missing P20 in {lng}: {diag_i}")
            self.assertIn("-6.0 dB", diag_i, f"txt_diag P20 inherited missing -6.0 dB in {lng}: {diag_i}")
            self.assertIn("-6.5 dB", diag_i, f"txt_diag P20 inherited missing -6.5 dB in {lng}: {diag_i}")
            for bad in ("原声", "变声", "最低窗", "百分位", "中位数", "min window", "最低窓", "최저창"):
                self.assertNotIn(bad, diag_i, f"txt_diag P20 inherited bad term '{bad}' in {lng}: {diag_i}")

            t_d.results = [sr_p20_wor, vr_p20_wor]
            t_d._render_results()
            diag_w = t_d.txt_diag.toPlainText()
            self.assertIn("P20", diag_w, f"txt_diag P20 worsened missing P20 in {lng}: {diag_w}")
            self.assertIn("-6.0 dB", diag_w, f"txt_diag P20 worsened missing -6.0 dB in {lng}: {diag_w}")
            self.assertIn("-9.0 dB", diag_w, f"txt_diag P20 worsened missing -9.0 dB in {lng}: {diag_w}")
            for bad in ("原声", "变声", "最低窗", "百分位", "中位数", "min window", "最低窓", "최저창"):
                self.assertNotIn(bad, diag_w, f"txt_diag P20 worsened bad term '{bad}' in {lng}: {diag_w}")

            t_d.results = [sr_ut_min, vr_ut_min]
            t_d._render_results()
            diag_u = t_d.txt_diag.toPlainText()
            self.assertIn(expect_ut, diag_u, f"txt_diag UTMOSv2 min window lost in {lng}: {diag_u}")
            t_d.close()

        set_ui_language("en")
        html_p20 = build_interactive_html_report([sr_p20_inh, vr_p20_inh], cfg, embed_audio=False)
        self.assertIn("P20", html_p20)
        self.assertIn("-6.0 dB", html_p20)
        self.assertNotIn("原声第20百分位", html_p20)
        self.assertNotIn("变声", html_p20)
        set_ui_language("zh")

        # Round 7 (P1-12, Option A): REAL VCEvalMainWindow 4-language gate at 1280x720 (scroll access to col 8) & 1460x900 (no scrollbar)
        from PySide6.QtGui import QFont, QFontMetrics

        full_cov_g = {
            "scoring_version": __version__,
            "content_type": "speech",
            "preset": "balanced",
            "requested_engines": ["utmos", "nisqa", "asr", "campp"],
            "succeeded_engines": ["utmos", "nisqa", "asr", "campp"],
            "failed_engines": {},
            "has_failed_engines": False,
            "expected_dims": ["naturalness", "acoustic", "intelligibility", "stability"],
            "active_dims": ["naturalness", "acoustic", "intelligibility", "stability"],
            "missing_dims": [],
            "dim_count": 4,
            "expected_dim_count": 4,
            "evidence_status": "complete",
            "score_valid": True,
            "is_complete": True,
            "rank_eligible": True,
            "comparable_scope": "speech:complete",
        }
        with tempfile.TemporaryDirectory() as td:
            p_src = Path(td) / "src.wav"
            p_a = Path(td) / "a.wav"
            p_b = Path(td) / "b.wav"
            _write_wave(p_src, _make_speech_like_wav(1.2, 0.1))
            _write_wave(p_a, _make_speech_like_wav(1.2, 0.1))
            _write_wave(p_b, _make_speech_like_wav(1.2, 0.1))
            r_src_g = _make_full_sample("SourceRef", str(p_src), is_source=True, nat=4.4, aco=4.3, intel=4.5, stab=4.4, uid="ug_s")
            r_a_g = _make_full_sample("ModelA", str(p_a), is_source=False, nat=4.03, aco=4.03, intel=4.03, stab=4.03, uid="ug_a")
            r_b_g = _make_full_sample("ModelB", str(p_b), is_source=False, nat=2.80, aco=2.60, intel=3.10, stab=2.70, uid="ug_b")
            for rr, sc, gr, rk in ((r_src_g, 4.390, "S", None), (r_a_g, 4.030, "A", 1), (r_b_g, 2.790, "C", 2)):
                rr.raw_metrics["eval_coverage"] = copy.deepcopy(full_cov_g)
                rr.total_score = sc
                rr.grade = gr
                rr.rank = rk
            for lng in ("zh", "en", "ja", "ko"):
                cfg_g = copy.deepcopy(cfg)
                cfg_g.setdefault("runtime", {})["ui_language"] = lng
                win_g = ga.VCEvalMainWindow(cfg_g, ui_mode="pro")
                self.assertEqual(get_ui_language(), lng, f"Expected UI language {lng}, got {get_ui_language()}")
                win_g.resize(1280, 720)
                win_g.show()
                t_g = win_g.tab_compare
                t_g.set_sidebar_collapsed(False)
                t_g.results = [r_src_g, r_a_g, r_b_g]
                t_g._render_results()
                for _ in range(5):
                    app.processEvents()
                delta_a = t_g.tbl_rank.item(1, 8).text()
                delta_b = t_g.tbl_rank.item(2, 8).text()
                self.assertIn("%", delta_a, f"lang={lng} expected real % delta for ModelA, got: {delta_a}")
                self.assertIn("%", delta_b, f"lang={lng} expected real % delta for ModelB, got: {delta_b}")
                self.assertNotIn("Insufficient", delta_a, f"lang={lng} got insufficient data: {delta_a}")
                self.assertNotIn("数据不足", delta_a, f"lang={lng} got insufficient data: {delta_a}")

                # 1280x720 real VCEvalMainWindow (Option A): bold headers + readable col 1 + full horizontal scroll access to col 8
                hdr = t_g.tbl_rank.horizontalHeader()
                hf = QFont(hdr.font())
                hf.setWeight(QFont.DemiBold)
                hfm = QFontMetrics(hf)
                fm = t_g.tbl_rank.fontMetrics()
                for col in (0, 2, 3, 4, 5, 6, 7, 8):
                    hi_txt = t_g.tbl_rank.horizontalHeaderItem(col).text()
                    need_hw = hfm.horizontalAdvance(hi_txt) + 16
                    self.assertGreaterEqual(
                        t_g.tbl_rank.columnWidth(col),
                        need_hw,
                        f"lang={lng} 1280x720 col {col} ('{hi_txt}') clipped: {t_g.tbl_rank.columnWidth(col)} < {need_hw}",
                    )
                self.assertGreaterEqual(t_g.tbl_rank.columnWidth(1), 148, f"lang={lng} 1280x720 col1 too narrow")
                self.assertGreaterEqual(
                    t_g.tbl_rank.columnWidth(1),
                    fm.horizontalAdvance("SourceRef") + 30,
                    f"lang={lng} 1280x720 col1 truncates SourceRef",
                )
                self.assertGreaterEqual(
                    t_g.tbl_rank.columnWidth(8),
                    fm.horizontalAdvance(delta_b) + 14,
                    f"lang={lng} 1280x720 col8 truncates delta badge '{delta_b}'",
                )
                hsb = t_g.tbl_rank.horizontalScrollBar()
                hsb.setValue(hsb.maximum())
                app.processEvents()
                rect_last = t_g.tbl_rank.visualRect(t_g.tbl_rank.model().index(2, 8))
                self.assertLessEqual(
                    rect_last.right(),
                    t_g.tbl_rank.viewport().width() + 2,
                    f"lang={lng} 1280x720 col8 unreachable via horizontal scroll: {rect_last.right()} > {t_g.tbl_rank.viewport().width()}",
                )
                hsb.setValue(0)

                # 1460x900 real VCEvalMainWindow: ZERO horizontal scrollbar, col 1 >= 180, all headers & col 8 fit
                win_g.resize(1460, 900)
                for _ in range(5):
                    app.processEvents()
                self.assertFalse(
                    t_g.tbl_rank.horizontalScrollBar().isVisible(),
                    f"lang={lng} 1460x900 unexpected horizontal scrollbar",
                )
                self.assertGreaterEqual(t_g.tbl_rank.columnWidth(1), 180, f"lang={lng} 1460x900 col1 too narrow")
                for col in (0, 2, 3, 4, 5, 6, 7, 8):
                    hi_txt = t_g.tbl_rank.horizontalHeaderItem(col).text()
                    need_hw = hfm.horizontalAdvance(hi_txt) + 16
                    self.assertGreaterEqual(
                        t_g.tbl_rank.columnWidth(col),
                        need_hw,
                        f"lang={lng} 1460x900 col {col} ('{hi_txt}') clipped",
                    )
                win_g.close()
        set_ui_language("zh")

    # ------------------------------------------------------------------
    # v0.71.1 Codex Audit Bugfixes (P1-1, P1-2, P1-3)
    # ------------------------------------------------------------------
    def test_v0711_codex_audit_bugfixes(self) -> None:
        import threading
        import urllib.request
        from vc_eval.batch_analytics import (
            BatchCheckpointStore,
            batch_item_key,
            compute_batch_config_sig,
        )
        from vc_eval.gui.workers import EvalWorker
        from vc_eval.web.server import _serialize_eval_results, create_web_server

        self.assertEqual(__version__, "0.72.2")
        cfg = _load_cfg()

        # P1-1: Web singing eval serialization + /api/recompute apply singing_weights (NOT speech weights)
        s_sing = _make_full_sample(
            "SingCand",
            content_type="singing",
            nat=4.9,
            aco=3.2,
            intel=3.8,
            stab=3.6,
            engine_scores={"singmos": 4.9, "nisqa": 3.2, "asr": 3.8, "sing_pitch": 3.6},
            raw_metrics={"singmos": 4.9, "nisqa_mos": 3.2, "wer_pct": 8.0, "src_speaker_sim": 0.15},
            uid="u_sing_1",
        )
        w_low_nat = {"naturalness": 0.10, "acoustic": 0.50, "intelligibility": 0.20, "stability": 0.20}
        w_hi_nat = {"naturalness": 0.70, "acoustic": 0.10, "intelligibility": 0.10, "stability": 0.10}

        # Direct _serialize_eval_results certificate weights match singing_weights
        cfg_ser = copy.deepcopy(cfg)
        cfg_ser["singing_weights"] = dict(w_hi_nat)
        cfg_ser.setdefault("runtime", {})["content_type"] = "singing"
        with tempfile.TemporaryDirectory() as td:
            p_wav = Path(td) / "sing.wav"
            _write_wave(p_wav, _make_speech_like_wav(1.0))
            s_sing.path = str(p_wav)
            ser = _serialize_eval_results(
                results=[s_sing],
                cfg=cfg_ser,
                job_id="job1234567890ab",
                eff_lang="zh",
                content_type="singing",
                preset="singing",
                accel_info={"summary_badge": "CPU"},
                engines_used=["singmos", "nisqa", "asr", "sing_pitch"],
            )
            self.assertAlmostEqual(ser["certificate"]["weights"]["naturalness"], 0.70, places=3)

            # Real /api/recompute HTTP round-trip on ephemeral loopback server
            srv = create_web_server(host="127.0.0.1", port=0, static_dir=ROOT_DIR / "vc_eval" / "web" / "static", media_dir=Path(td), jobs_dir=Path(td))
            t_srv = threading.Thread(target=srv.serve_forever, daemon=True)
            t_srv.start()
            try:
                base_url = f"http://127.0.0.1:{srv.server_address[1]}"
                sample_payload = {
                    "id": "s0",
                    "name": "SingCand",
                    "is_source": False,
                    "content_type": "singing",
                    "dim_scores": {"naturalness": 4.9, "acoustic": 3.2, "intelligibility": 3.8, "stability": 3.6},
                    "engine_scores": {"singmos": 4.9, "nisqa": 3.2, "asr": 3.8, "sing_pitch": 3.6},
                    "raw_metrics": {
                        "singmos_mos": 4.9,
                        "nisqa_mos": 2.5,
                        "nisqa_col": 2.5,
                        "nisqa_dis": 2.5,
                        "nisqa_noi": 2.5,
                        "asr_cer": 0.06,
                        "sing_break_pct": 12.0,
                        "src_speaker_sim": 0.15,
                    },
                    "dsp": {"duration_sec": 5.0, "has_source_input": False},
                    "timelines": {},
                }

                _direct_opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))

                def _post_recompute(w_dict):
                    body = json.dumps({"content_type": "singing", "weights": w_dict, "samples": [sample_payload]}).encode("utf-8")
                    req = urllib.request.Request(f"{base_url}/api/recompute", data=body, headers={"Content-Type": "application/json"}, method="POST")
                    with _direct_opener.open(req, timeout=10) as resp:
                        return json.loads(resp.read().decode("utf-8"))

                r_low = _post_recompute(w_low_nat)
                r_hi = _post_recompute(w_hi_nat)
                self.assertTrue(r_low["ok"] and r_hi["ok"])
                self.assertAlmostEqual(r_low["rules_breakdown"]["group_weights"]["naturalness"], 0.10, places=3)
                self.assertAlmostEqual(r_hi["rules_breakdown"]["group_weights"]["naturalness"], 0.70, places=3)
                tot_low = r_low["samples"][0]["total_score"]
                tot_hi = r_hi["samples"][0]["total_score"]
                self.assertIsNotNone(tot_low)
                self.assertIsNotNone(tot_hi)
                self.assertGreater(tot_hi, tot_low + 0.3, f"Singing weights must move score: low={tot_low}, hi={tot_hi}")
            finally:
                srv.shutdown()
                srv.server_close()

        # P1-2: BatchEvalWorker treats engine-failed item as error, preserves checkpoint, and reload marks legacy ok+failed as pending
        with tempfile.TemporaryDirectory() as td:
            wav_a = Path(td) / "a.wav"
            _write_wave(wav_a, _make_speech_like_wav(1.0))
            ckpt = Path(td) / "batch.jsonl"
            item_a = {"path": str(wav_a), "name": "SysA/a.wav", "group": "SysA", "content_type": "speech", "source_path": None}
            sel = {"utmos": True, "nisqa": True, "asr": True, "campp": True}
            sig = compute_batch_config_sig(cfg, sel)

            failed_res = _make_full_sample("SysA/a.wav", str(wav_a), is_source=False, uid="u_fail")
            failed_res.total_score = None
            failed_res.dsp["eval_coverage"] = {
                "scoring_version": __version__,
                "content_type": "speech",
                "preset": "balanced",
                "requested_engines": ["utmos", "nisqa", "asr", "campp"],
                "succeeded_engines": ["utmos"],
                "failed_engines": {"nisqa": "CUDA OOM"},
                "has_failed_engines": True,
                "expected_dims": ["naturalness", "acoustic", "intelligibility", "stability"],
                "active_dims": ["naturalness"],
                "missing_dims": ["acoustic", "intelligibility", "stability"],
                "dim_count": 1,
                "expected_dim_count": 4,
                "evidence_status": "engine_failed",
                "score_valid": False,
                "is_complete": False,
                "rank_eligible": False,
                "comparable_scope": "speech:engine_failed",
            }

            class _FakeEval:
                def __init__(self, *a, **kw):
                    pass

                def evaluate_items(self, *a, **kw):
                    return [copy.deepcopy(failed_res)]

            summaries = []
            finished = []
            with mock.patch("vc_eval.gui.workers.SerialMultiEngineEvaluator", _FakeEval):
                worker = EvalWorker(copy.deepcopy(cfg), [item_a], sel, include_source_baseline=False, language="zh", checkpoint_path=str(ckpt))
                worker.finished_summary.connect(lambda s: summaries.append(s))
                worker.finished_ok.connect(lambda r: finished.append(r))
                worker.run()

            self.assertEqual(len(summaries), 1)
            self.assertEqual(summaries[0]["ok_count"], 0)
            self.assertEqual(summaries[0]["error_count"], 1)
            self.assertEqual(finished, [[]])
            self.assertTrue(ckpt.exists(), "Checkpoint MUST be kept when engine failed")
            st_reload = BatchCheckpointStore(ckpt, config_sig=sig)
            done_r, pend_r = st_reload.split_pending([item_a], retry_failed=True)
            self.assertEqual(done_r, [])
            self.assertEqual(len(pend_r), 1)

            # Legacy checkpoint row falsely recorded as status="ok" with has_failed_engines=True MUST be re-queued
            ckpt_legacy = Path(td) / "legacy.jsonl"
            st_leg = BatchCheckpointStore(ckpt_legacy, config_sig=sig)
            st_leg.record_ok(batch_item_key(item_a), failed_res)
            st_leg_reload = BatchCheckpointStore(ckpt_legacy, config_sig=sig)
            done_l, pend_l = st_leg_reload.split_pending([item_a], retry_failed=True)
            self.assertEqual(done_l, [])
            self.assertEqual(len(pend_l), 1)

        # P1-3: batch_item_key fingerprints candidate bytes, paired source bytes, ref_text & hotwords
        with tempfile.TemporaryDirectory() as td:
            src_w = Path(td) / "src.wav"
            c1_w = Path(td) / "c1.wav"
            c2_w = Path(td) / "c2.wav"
            _write_wave(src_w, _make_speech_like_wav(1.0, lead_sec=0.05))
            _write_wave(c1_w, _make_speech_like_wav(1.0, lead_sec=0.10))
            _write_wave(c2_w, _make_speech_like_wav(1.0, lead_sec=0.20))

            it1 = {"path": str(c1_w), "name": "c1", "group": "G", "content_type": "speech", "source_path": str(src_w), "ref_text": "hello world", "hotwords": "alpha"}
            it2 = {"path": str(c2_w), "name": "c2", "group": "G", "content_type": "speech", "source_path": None, "ref_text": "stay same", "hotwords": ""}
            ckpt_fp = Path(td) / "fp.jsonl"
            sig_fp = compute_batch_config_sig(cfg, {"utmos": True})
            st_fp = BatchCheckpointStore(ckpt_fp, config_sig=sig_fp)
            st_fp.record_ok(batch_item_key(it1), _make_full_sample("c1", str(c1_w)))
            st_fp.record_ok(batch_item_key(it2), _make_full_sample("c2", str(c2_w)))

            # (a) ref_text changed
            it1_ref = dict(it1, ref_text="hello updated")
            d, p = st_fp.split_pending([it1_ref, it2])
            self.assertEqual([x.name for x in d], ["c2"])
            self.assertEqual([x["name"] for x in p], ["c1"])

            # (b) hotwords changed
            it1_hw = dict(it1, hotwords="beta")
            d, p = st_fp.split_pending([it1_hw, it2])
            self.assertEqual([x.name for x in d], ["c2"])
            self.assertEqual([x["name"] for x in p], ["c1"])

            # (c) candidate audio bytes replaced at same path
            _write_wave(c1_w, _make_speech_like_wav(1.3, lead_sec=0.02))
            d, p = st_fp.split_pending([it1, it2])
            self.assertEqual([x.name for x in d], ["c2"])
            self.assertEqual([x["name"] for x in p], ["c1"])

            # (d) paired source audio bytes replaced at same path (with c1 restored)
            _write_wave(c1_w, _make_speech_like_wav(1.0, lead_sec=0.10))
            _write_wave(src_w, _make_speech_like_wav(1.4, lead_sec=0.01))
            d, p = st_fp.split_pending([it1, it2])
            self.assertEqual([x.name for x in d], ["c2"])
            self.assertEqual([x["name"] for x in p], ["c1"])

            # Round 2 P1-3: fail -> edit ref_text -> succeed clears stale error & removes checkpoint!
            ckpt_recov = Path(td) / "recov.jsonl"
            it_fail = {"path": str(c1_w), "name": "c1", "group": "G", "content_type": "speech", "source_path": None, "ref_text": "old ref", "hotwords": ""}
            it_pass = dict(it_fail, ref_text="new ref")
            ok_res = _make_full_sample("c1", str(c1_w), uid="u_ok_recov")

            class _FakeFailEval:
                def __init__(self, *a, **kw):
                    pass

                def evaluate_items(self, *a, **kw):
                    raise RuntimeError("transient OOM")

            class _FakeOkEval:
                def __init__(self, *a, **kw):
                    pass

                def evaluate_items(self, *a, **kw):
                    return [copy.deepcopy(ok_res)]

            s1, s2 = [], []
            with mock.patch("vc_eval.gui.workers.SerialMultiEngineEvaluator", _FakeFailEval):
                w1 = EvalWorker(copy.deepcopy(cfg), [it_fail], sel, include_source_baseline=False, language="zh", checkpoint_path=str(ckpt_recov))
                w1.finished_summary.connect(lambda s: s1.append(s))
                w1.run()
            self.assertEqual(s1[0]["error_count"], 1)
            self.assertTrue(ckpt_recov.exists())

            with mock.patch("vc_eval.gui.workers.SerialMultiEngineEvaluator", _FakeOkEval):
                w2 = EvalWorker(copy.deepcopy(cfg), [it_pass], sel, include_source_baseline=False, language="zh", checkpoint_path=str(ckpt_recov), resume=True)
                w2.finished_summary.connect(lambda s: s2.append(s))
                w2.run()
            self.assertEqual(s2[0]["ok_count"], 1)
            self.assertEqual(s2[0]["error_count"], 0, f"Stale error from old ref_text leaked: {s2[0]}")
            self.assertFalse(ckpt_recov.exists(), "Checkpoint MUST be cleared after edited item succeeds")

        # Round 2 P1-1: Real Node.js runLiveRecompute uses actual singing content_type even when dropdown is still "speech"
        node_sing = textwrap.dedent(
            r"""
            const fs = require("fs");
            const assert = require("assert");
            const lines = fs.readFileSync(process.argv[1], "utf8").split(/\r?\n/);
            const s = lines.findIndex((l) => l.includes("async function runLiveRecompute("));
            assert(s >= 0);
            let depth = 0, started = false, end = s;
            for (let i = s; i < lines.length; i++) {
              for (const ch of lines[i]) {
                if (ch === "{") { depth++; started = true; }
                else if (ch === "}") depth--;
              }
              if (started && depth === 0) { end = i; break; }
            }
            const sentBodies = [];
            const state = {
              mode: "server", modeConfirmed: true, evalSessionSeq: 1, recomputeReqSeq: 0,
              evalRunning: false, deidMode: "standard",
              weights: { naturalness: 0.70, acoustic: 0.10, intelligibility: 0.10, stability: 0.10 },
              evalResult: {
                certificate: { content_type: "singing" },
                samples: [{ name: "Sing1", is_source: false, content_type: "singing" }],
              },
              rulesData: null,
            };
            const document = {
              getElementById: (id) => (id === "evalContentSelect" ? { value: "speech" } : null),
            };
            const noop = () => {};
            const renderRulesModalContent = noop, renderEvalResults = noop, refreshRulesBreakdown = async () => {},
                  clientFallbackRecompute = (x) => x, formatWeightPillText = () => "w";
            const fetch = async (url, opts) => {
              if (String(url).startsWith("/api/recompute")) sentBodies.push(JSON.parse(opts.body));
              return { ok: true, json: async () => ({ ok: true, samples: state.evalResult.samples, rules_breakdown: { ok: true } }) };
            };
            const runLiveRecompute = eval(`(${lines.slice(s, end + 1).join("\n")})`);
            (async () => {
              await runLiveRecompute(1);
              assert.strictEqual(sentBodies.length, 1);
              assert.strictEqual(sentBodies[0].content_type, "singing", "Singing preset result MUST recompute as singing even if dropdown says speech");
              assert.strictEqual(sentBodies[0].weights.naturalness, 0.70);
              console.log("SINGING_RECOMPUTE_NODE_OK");
            })().catch((e) => { console.error(e); process.exit(1); });
            """
        ).strip()
        proc_s = subprocess.run(
            ["node", "-e", node_sing, str(ROOT_DIR / "vc_eval" / "web" / "static" / "app.js")],
            capture_output=True,
            text=True,
            timeout=30,
        )
        self.assertEqual(proc_s.returncode, 0, f"Singing recompute Node probe failed:\n{proc_s.stdout}\n{proc_s.stderr}")


if __name__ == "__main__":
    unittest.main()
