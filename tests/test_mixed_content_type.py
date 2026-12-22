"""Tests for per-sample mixed speech + singing evaluation, dual weights, and selective engine routing."""

from __future__ import annotations

import copy
import tempfile
import unittest
from pathlib import Path
from typing import Dict, List
from unittest.mock import patch

import numpy as np
import soundfile as sf


def _make_base_cfg() -> dict:
    return {
        "runtime": {
            "seed": 42,
            "device": "cpu",
            "language": "zh",
            "content_type": "speech",
            "enable_eval_cache": False,
            "parallel_cpu_gpu": False,
        },
        "weights": {
            "naturalness": 0.30,
            "acoustic": 0.30,
            "intelligibility": 0.20,
            "stability": 0.20,
        },
        "singing_weights": {
            "naturalness": 0.35,
            "acoustic": 0.25,
            "intelligibility": 0.10,
            "stability": 0.30,
        },
        "sub_weights": {
            "g1_utmos": 0.32,
            "g1_scoreq": 0.24,
            "g1_singmos": 0.42,
            "g2_nisqa": 0.40,
            "g2_dnsmos": 0.35,
            "g2_squim": 0.25,
            "g3_asr": 1.0,
            "g4_campp": 0.30,
            "g4_redimnet2": 0.25,
            "g4_sing_pitch": 0.40,
        },
        "sub_weights_singing": {
            "g1_singmos": 0.66,
            "g1_scoreq": 0.16,
            "g1_utmos": 0.10,
            "g4_sing_pitch": 0.50,
            "g4_redimnet2": 0.22,
            "g4_campp": 0.18,
        },
        "penalties": {"enabled": False},
        "rank_alignment": {"enabled": False},
        "deid_gate": {"enabled": False},
    }


class TestMixedContentTypeCore(unittest.TestCase):
    def test_normalize_and_infer_content_type(self):
        from vc_eval.scoring import infer_sample_content_type, normalize_content_type

        self.assertEqual(normalize_content_type("singing"), "singing")
        self.assertEqual(normalize_content_type("唱歌"), "singing")
        self.assertEqual(normalize_content_type("speech"), "speech")
        self.assertEqual(normalize_content_type("", default="speech"), "speech")
        self.assertEqual(normalize_content_type(None, default="singing"), "singing")

        # Default is speech
        self.assertEqual(infer_sample_content_type("01_dialogue.wav"), "speech")
        self.assertEqual(infer_sample_content_type("S1/chat_01.wav"), "speech")

        # Auto-detect singing via directory or filename tokens
        self.assertEqual(infer_sample_content_type("singing/01.wav"), "singing")
        self.assertEqual(infer_sample_content_type("唱歌/片段1.wav"), "singing")
        self.assertEqual(infer_sample_content_type("02_sing_chorus.wav"), "singing")
        self.assertEqual(infer_sample_content_type("周杰伦_翻唱_01.wav"), "singing")
        self.assertEqual(infer_sample_content_type("track_song_03.wav"), "singing")

        # Explicit override always wins; auto_detect=False always falls back to speech
        self.assertEqual(infer_sample_content_type("singing/01.wav", explicit="speech"), "speech")
        self.assertEqual(infer_sample_content_type("01_dialogue.wav", explicit="singing"), "singing")
        self.assertEqual(infer_sample_content_type("singing/01.wav", auto_detect=False), "speech")

    def test_compute_scores_mixed_per_sample_weights_and_legacy_compat(self):
        from vc_eval.scoring import SampleEvalResult, compute_scores, recompute_all

        cfg = _make_base_cfg()

        def _mk_sample(name: str, ctype: str) -> SampleEvalResult:
            r = SampleEvalResult(name=name, path=f"{name}.wav", group="sysA", content_type=ctype)
            r.raw_metrics = {
                "utmosv2_mos": 4.2,
                "singmos_mos": 2.0,
                "nisqa_mos": 4.5,
                "nisqa_col": 4.5,
                "nisqa_dis": 4.5,
                "nisqa_noi": 4.5,
                "asr_cer": 0.0,
                "timbre_consistency_mean": 0.90,
                "sing_break_pct": 18.0,
                "sing_pitch_jitter_st": 0.9,
            }
            r.dsp = {
                "peak_db": -3.0,
                "clip_pct": 0.0,
                "wet_smear_pct": 25.0,
                "wet_smear_sec": 0.8,
            }
            return r

        r_sp = _mk_sample("clip_talk", "speech")
        r_sg = _mk_sample("clip_song", "singing")

        compute_scores(r_sp, cfg)
        compute_scores(r_sg, cfg)

        self.assertEqual(r_sp.content_type, "speech")
        self.assertEqual(r_sg.content_type, "singing")
        self.assertGreater(r_sp.total_score, r_sg.total_score + 0.3)

        # Wet smear 25% triggers diagnostic for speech (thr 10%) but NOT for singing (thr 35%)
        self.assertTrue(any("湿糊气声" in d for d in r_sp.diagnostics))
        self.assertFalse(any("湿糊气声" in d for d in r_sg.diagnostics))

        # Recompute with ONLY speech weights changed -> singing score MUST NOT move
        prev_sg = r_sg.total_score
        prev_sp = r_sp.total_score
        recompute_all(
            [r_sp, r_sg],
            cfg,
            weights_override={"naturalness": 0.10, "acoustic": 0.70, "intelligibility": 0.10, "stability": 0.10},
            singing_weights_override=dict(cfg["singing_weights"]),
        )
        self.assertAlmostEqual(r_sg.total_score, prev_sg, places=6)
        self.assertNotAlmostEqual(r_sp.total_score, prev_sp, places=3)

        # Recompute with ONLY singing weights changed -> speech score MUST NOT move
        prev_sp2 = r_sp.total_score
        recompute_all(
            [r_sp, r_sg],
            cfg,
            weights_override={"naturalness": 0.10, "acoustic": 0.70, "intelligibility": 0.10, "stability": 0.10},
            singing_weights_override={"naturalness": 0.10, "acoustic": 0.70, "intelligibility": 0.10, "stability": 0.10},
        )
        self.assertAlmostEqual(r_sp.total_score, prev_sp2, places=6)
        self.assertNotAlmostEqual(r_sg.total_score, prev_sg, places=3)

        # Backward compatibility: empty content_type inherits cfg["runtime"]["content_type"]
        legacy_r = _mk_sample("legacy_song", "")
        legacy_cfg = copy.deepcopy(cfg)
        legacy_cfg["runtime"]["content_type"] = "singing"
        compute_scores(legacy_r, legacy_cfg)
        self.assertFalse(any("湿糊气声" in d for d in legacy_r.diagnostics))

    def test_engine_routes_singing_only_plugins_exclusively_to_singing_items(self):
        from vc_eval import engine as engine_mod
        from vc_eval.engines.base import BaseEnginePlugin, EngineSpec, ScoreColumn

        with tempfile.TemporaryDirectory() as td:
            tmp_path = Path(td)
            t = np.linspace(0, 1.0, 16000, endpoint=False, dtype=np.float32)
            wav = 0.2 * np.sin(2 * np.pi * 220.0 * t)
            p_sp = tmp_path / "talk_01.wav"
            p_sg = tmp_path / "sing_01.wav"
            sf.write(str(p_sp), wav, 16000)
            sf.write(str(p_sg), wav, 16000)

            seen_calls: Dict[str, List[str]] = {}

            class _DummyCommonPlugin(BaseEnginePlugin):
                spec = EngineSpec(
                    key="utmos",
                    name="DummyUTMOS",
                    desc="dummy",
                    org="test",
                    upstream_repo="test/utmos",
                    order=1,
                    default_enabled=True,
                    score_columns=[ScoreColumn("utmos", "UTMOS", "naturalness", "g1_utmos", 0.32, "dummy")],
                )

                def run_stage(self, ctx):
                    seen_calls.setdefault("utmos", []).extend([it["name"] for it in ctx.eval_items])
                    for r in ctx.results:
                        r.raw_metrics["utmosv2"] = 4.0

                def normalize_scores(self, result, cfg):
                    return {"utmos": result.raw_metrics.get("utmosv2")}

            class _DummySingMosPlugin(BaseEnginePlugin):
                spec = EngineSpec(
                    key="singmos",
                    name="DummySingMOS",
                    desc="dummy",
                    org="test",
                    upstream_repo="test/singmos",
                    order=14,
                    default_enabled=False,
                    score_columns=[ScoreColumn("singmos", "SingMOS", "naturalness", "g1_singmos", 0.42, "dummy")],
                )

                def run_stage(self, ctx):
                    seen_calls.setdefault("singmos", []).extend([it["name"] for it in ctx.eval_items])
                    for r in ctx.results:
                        r.raw_metrics["singmos"] = 4.2

                def normalize_scores(self, result, cfg):
                    return {"singmos": result.raw_metrics.get("singmos")}

            class _DummySingPitchPlugin(BaseEnginePlugin):
                spec = EngineSpec(
                    key="sing_pitch",
                    name="DummySingPitch",
                    desc="dummy",
                    org="test",
                    upstream_repo="test/sing_pitch",
                    order=15,
                    default_enabled=False,
                    score_columns=[ScoreColumn("sing_pitch", "SingPitch", "stability", "g4_sing_pitch", 0.40, "dummy")],
                )

                def run_stage(self, ctx):
                    seen_calls.setdefault("sing_pitch", []).extend([it["name"] for it in ctx.eval_items])
                    for r in ctx.results:
                        r.raw_metrics["sing_pitch_score"] = 4.4

                def normalize_scores(self, result, cfg):
                    return {"sing_pitch": result.raw_metrics.get("sing_pitch_score")}

            dummy_plugins = [_DummyCommonPlugin(), _DummySingMosPlugin(), _DummySingPitchPlugin()]
            cfg = _make_base_cfg()
            with (
                patch.object(engine_mod, "get_all_plugins", return_value=dummy_plugins),
                patch("vc_eval.engines.get_all_plugins", return_value=dummy_plugins),
                patch.object(
                    engine_mod,
                    "inspect_models_status",
                    return_value=[
                        {"key": "utmos", "ready": True},
                        {"key": "singmos", "ready": True},
                        {"key": "sing_pitch", "ready": True},
                    ],
                ),
            ):
                ev = engine_mod.SerialMultiEngineEvaluator(
                    cfg,
                    selected_engines={"utmos": True, "singmos": False, "sing_pitch": False},
                    language="zh",
                )
                items = [
                    {"path": str(p_sp), "name": "talk_01", "group": "A", "content_type": "speech", "is_source": False},
                    {"path": str(p_sg), "name": "sing_01", "group": "A", "content_type": "singing", "is_source": False},
                ]
                res = ev.evaluate_items(items, include_source_baseline=False)

            self.assertEqual(len(res), 2)
            self.assertEqual(seen_calls["utmos"], ["talk_01", "sing_01"])
            self.assertEqual(seen_calls["singmos"], ["sing_01"])
            self.assertEqual(seen_calls["sing_pitch"], ["sing_01"])

            r_by_name = {r.name: r for r in res}
            self.assertEqual(r_by_name["talk_01"].content_type, "speech")
            self.assertNotIn("singmos", r_by_name["talk_01"].raw_metrics)
            self.assertEqual(r_by_name["sing_01"].content_type, "singing")
            self.assertEqual(r_by_name["sing_01"].raw_metrics.get("singmos"), 4.2)
            self.assertEqual(r_by_name["sing_01"].raw_metrics.get("sing_pitch_score"), 4.4)

    def test_batch_analytics_mixed_summary_and_checkpoint_invalidation(self):
        from vc_eval.batch_analytics import (
            BatchCheckpointStore,
            batch_item_key,
            build_batch_analytics,
            compute_batch_config_sig,
            export_batch_analytics_files,
        )
        from vc_eval.report import export_artifacts
        from vc_eval.scoring import SampleEvalResult

        results = [
            SampleEvalResult(name="SysA/talk_1.wav", path="a/talk_1.wav", group="SysA", content_type="speech", total_score=4.2, dim_scores={"naturalness": 4.2, "acoustic": 4.1, "intelligibility": 4.3, "stability": 4.2}),
            SampleEvalResult(name="SysA/sing_1.wav", path="a/sing_1.wav", group="SysA", content_type="singing", total_score=3.6, dim_scores={"naturalness": 3.5, "acoustic": 3.7, "intelligibility": 3.6, "stability": 3.6}),
            SampleEvalResult(name="SysB/talk_1.wav", path="b/talk_1.wav", group="SysB", content_type="speech", total_score=3.8, dim_scores={"naturalness": 3.8, "acoustic": 3.8, "intelligibility": 3.8, "stability": 3.8}),
            SampleEvalResult(name="SysB/sing_1.wav", path="b/sing_1.wav", group="SysB", content_type="singing", total_score=4.4, dim_scores={"naturalness": 4.5, "acoustic": 4.3, "intelligibility": 4.2, "stability": 4.5}),
        ]

        analytics = build_batch_analytics(results)
        self.assertTrue(analytics["has_mixed_domains"])
        self.assertIn("speech", analytics["domain_matrix"])
        self.assertIn("singing", analytics["domain_matrix"])

        by_sys = {row["system"]: row for row in analytics["system_summary"]}
        self.assertAlmostEqual(by_sys["SysA"]["speech_mean_score"], 4.2, places=4)
        self.assertAlmostEqual(by_sys["SysA"]["singing_mean_score"], 3.6, places=4)
        self.assertAlmostEqual(by_sys["SysB"]["speech_mean_score"], 3.8, places=4)
        self.assertAlmostEqual(by_sys["SysB"]["singing_mean_score"], 4.4, places=4)

        # Checkpoint key must differ when content_type changes between speech and singing
        it_sp = {"group": "SysA", "path": "/tmp/foo.wav", "content_type": "speech"}
        it_sg = {"group": "SysA", "path": "/tmp/foo.wav", "content_type": "singing"}
        self.assertNotEqual(batch_item_key(it_sp), batch_item_key(it_sg))

        cfg = _make_base_cfg()
        sig1 = compute_batch_config_sig(cfg, {"utmos": True})
        cfg2 = copy.deepcopy(cfg)
        cfg2["singing_weights"]["stability"] = 0.45
        sig2 = compute_batch_config_sig(cfg2, {"utmos": True})
        self.assertNotEqual(sig1, sig2)

        with tempfile.TemporaryDirectory() as td:
            ckpt = Path(td) / "ckpt.jsonl"
            store = BatchCheckpointStore(ckpt, config_sig=sig1)
            store.record_ok(batch_item_key(it_sg), results[1])
            done, pending = store.split_pending([it_sp, it_sg])
            self.assertEqual(len(done), 1)
            self.assertEqual(done[0].content_type, "singing")
            self.assertEqual(len(pending), 1)
            self.assertEqual(pending[0]["content_type"], "speech")

            # Export reports & excel workbook cleanly
            art = export_artifacts(results, cfg, td, prefix="mixed_test", batch_analytics=analytics)
            self.assertTrue(Path(art["html"]).is_file())
            self.assertIn("Speech Mean", Path(art["html"]).read_text(encoding="utf-8"))
            self.assertIn("Singing Mean", Path(art["html"]).read_text(encoding="utf-8"))
            an_out = export_batch_analytics_files(analytics, td, prefix="mixed_test", results=results)
            self.assertTrue(Path(an_out["analytics_json"]).is_file())


class TestMixedContentTypeGUI(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        import os

        os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
        from PySide6.QtWidgets import QApplication

        cls._app = QApplication.instance() or QApplication([])

    def test_compare_tab_per_sample_types_and_dual_weights(self):
        from vc_eval.gui.tab_compare import CompareTab
        from vc_eval.scoring import SampleEvalResult, compute_scores

        with tempfile.TemporaryDirectory() as td:
            wav = np.zeros(16000, dtype=np.float32)
            p1 = Path(td) / "talk_clip.wav"
            p2 = Path(td) / "sing_clip.wav"
            sf.write(str(p1), wav, 16000)
            sf.write(str(p2), wav, 16000)

            cfg = _make_base_cfg()
            tab = CompareTab(cfg)
            tab.vc_list.add_paths([str(p1), str(p2)])
            # Default is speech for all added samples
            self.assertEqual(
                [(n, ct) for _p, n, ct in tab.vc_list.get_items_with_types()],
                [("talk_clip", "speech"), ("sing_clip", "speech")],
            )
            tab.vc_list.set_row_content_type(str(p2), "singing")
            self.assertEqual(
                [(n, ct) for _p, n, ct in tab.vc_list.get_items_with_types()],
                [("talk_clip", "speech"), ("sing_clip", "singing")],
            )

            # Seed mixed results and verify live dual-weight slider isolation
            r_sp = SampleEvalResult(
                name="talk_clip",
                path=str(p1.resolve()),
                group="talk_clip",
                content_type="speech",
                raw_metrics={"utmosv2_mos": 4.2, "nisqa_mos": 3.0, "nisqa_col": 3.0, "nisqa_dis": 3.0, "nisqa_noi": 3.0, "asr_cer": 0.0, "timbre_consistency_mean": 0.85},
            )
            r_sg = SampleEvalResult(
                name="sing_clip",
                path=str(p2.resolve()),
                group="sing_clip",
                content_type="singing",
                raw_metrics={"utmosv2_mos": 4.0, "singmos_mos": 4.4, "nisqa_mos": 3.2, "nisqa_col": 3.2, "nisqa_dis": 3.2, "nisqa_noi": 3.2, "asr_cer": 0.0, "timbre_consistency_mean": 0.85, "sing_break_pct": 1.0, "sing_pitch_jitter_st": 0.1},
            )
            compute_scores(r_sp, cfg)
            compute_scores(r_sg, cfg)
            tab.results = [r_sp, r_sg]
            tab._render_results()

            # Mixed badges rendered in ranking table
            rendered_names = [tab.tbl_rank.item(i, 1).text() for i in range(tab.tbl_rank.rowCount())]
            self.assertTrue(any("说话" in t or "Speech" in t for t in rendered_names))
            self.assertTrue(any("唱歌" in t or "Singing" in t for t in rendered_names))

            # Adjust ONLY singing weights -> speech result stays unchanged, singing result updates
            sp_before = r_sp.total_score
            sg_before = r_sg.total_score
            tab.set_weight_edit_domain("singing")
            tab.weight_sliders["acoustic"].setValue(80)
            self.assertAlmostEqual(r_sp.total_score, sp_before, places=6)
            self.assertNotAlmostEqual(r_sg.total_score, sg_before, places=3)

            # sort_by_rank preserves per-sample content_type
            tab.vc_list.sort_by_rank()
            ct_map = {n: ct for _p, n, ct in tab.vc_list.get_items_with_types()}
            self.assertEqual(ct_map["talk_clip"], "speech")
            self.assertEqual(ct_map["sing_clip"], "singing")

    def test_batch_tab_unified_clip_types_auto_detect_and_mixed_leaderboard(self):
        from PySide6.QtCore import Qt
        from vc_eval.gui.tab_batch import BatchTab
        from vc_eval.scoring import SampleEvalResult

        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            wav = np.zeros(16000, dtype=np.float32)
            for sys_nm in ("SysA", "SysB"):
                (root / sys_nm / "singing").mkdir(parents=True)
                sf.write(str(root / sys_nm / "01_chat.wav"), wav, 16000)
                sf.write(str(root / sys_nm / "02_翻唱.wav"), wav, 16000)
                sf.write(str(root / sys_nm / "singing" / "03_chorus.wav"), wav, 16000)

            cfg = _make_base_cfg()
            tab = BatchTab(
                cfg,
                get_engines_fn=lambda: {"utmos": True},
                get_weights_fn=lambda: dict(cfg["weights"]),
                get_singing_weights_fn=lambda: dict(cfg["singing_weights"]),
            )
            tab.folder_list.add_folder(str(root / "SysA"), "SysA")
            tab.folder_list.add_folder(str(root / "SysB"), "SysB")

            # Deduplicated to 3 clips across 2 systems; auto-detect marks 2 as singing and 1 as speech
            ctypes = tab.get_clip_types()
            self.assertEqual(len(ctypes), 3)
            self.assertEqual(ctypes["01_chat.wav"], "speech")
            self.assertEqual(ctypes["02_翻唱.wav"], "singing")
            self.assertEqual(ctypes["singing/03_chorus.wav"], "singing")

            # Manual override works & persists across checkbox bulk actions
            tab.set_clip_type("02_翻唱.wav", "speech")
            self.assertEqual(tab.get_clip_types()["02_翻唱.wav"], "speech")

            # Checkbox bulk toggle back to singing
            for r in range(tab.tbl_clip_types.rowCount()):
                it0 = tab.tbl_clip_types.item(r, 0)
                if it0 and it0.data(Qt.UserRole) == "01_chat.wav":
                    it0.setCheckState(Qt.Checked)
            tab._apply_checked_clip_type("singing")
            self.assertEqual(tab.get_clip_types()["01_chat.wav"], "singing")

            # Verify mixed leaderboard with source baselines renders 12 columns (+Speech Mean, +Singing Mean, +vs Source)
            # and populates Tab 5 (Clip Details & Attribution)
            from vc_eval.scoring import classify_relative_to_source

            fake_results = [
                SampleEvalResult(
                    name="SysA/01_chat.wav",
                    path=str(root / "SysA" / "01_chat.wav"),
                    group="SysA",
                    content_type="speech",
                    total_score=4.2,
                    dim_scores={"naturalness": 4.2, "acoustic": 4.1, "intelligibility": 4.3, "stability": 4.2},
                    relative_to_source=classify_relative_to_source(4.2, 4.3),
                    defect_attribution={
                        "has_source": True,
                        "model_issues": [{"key": "m1", "category": "model_introduced", "message": "轻微金属感"}],
                        "source_inherited": [{"key": "s1", "category": "source_inherited", "message": "原声自带窄带"}],
                        "model_improved": [{"key": "p1", "category": "model_improved", "message": "降噪改善"}],
                    },
                ),
                SampleEvalResult(
                    name="SysA/singing/03_chorus.wav",
                    path=str(root / "SysA" / "singing" / "03_chorus.wav"),
                    group="SysA",
                    content_type="singing",
                    total_score=3.7,
                    dim_scores={"naturalness": 3.6, "acoustic": 3.8, "intelligibility": 3.7, "stability": 3.7},
                    relative_to_source=classify_relative_to_source(3.7, 4.0),
                ),
                SampleEvalResult(
                    name="SysB/01_chat.wav",
                    path=str(root / "SysB" / "01_chat.wav"),
                    group="SysB",
                    content_type="speech",
                    total_score=3.9,
                    dim_scores={"naturalness": 3.9, "acoustic": 3.9, "intelligibility": 3.9, "stability": 3.9},
                    relative_to_source=classify_relative_to_source(3.9, 4.3),
                ),
                SampleEvalResult(
                    name="SysB/singing/03_chorus.wav",
                    path=str(root / "SysB" / "singing" / "03_chorus.wav"),
                    group="SysB",
                    content_type="singing",
                    total_score=4.5,
                    dim_scores={"naturalness": 4.6, "acoustic": 4.4, "intelligibility": 4.3, "stability": 4.6},
                    relative_to_source=classify_relative_to_source(4.5, 4.0),
                ),
            ]
            tab._on_done(fake_results)
            self.assertEqual(tab.tbl_sum.columnCount(), 12)
            self.assertEqual(tab.tbl_sum.rowCount(), 2)
            self.assertIn("%", tab.tbl_sum.item(0, 10).text())
            self.assertEqual(tab.tbl_clips.rowCount(), 4)
            self.assertIn("轻微金属感", tab.tbl_clips.item(0, 6).text())
            self.assertIn("原声自带窄带", tab.tbl_clips.item(0, 7).text())
            self.assertIn("降噪改善", tab.tbl_clips.item(0, 8).text())

            # Verify smart suffix/token source pairing for prefixed VC filenames (e.g. 大饼变声器_宇文_女声日常版.mp3 -> 女声/女声日常版.mp3)
            src_root = root / "sources"
            (src_root / "女声").mkdir(parents=True)
            (src_root / "男声").mkdir(parents=True)
            for sfn in ("女声/女声日常版.wav", "女声/女声唱歌.wav", "男声/男声情绪版.wav"):
                sf.write(str(src_root / sfn), wav, 16000)
            src_map, stems_desc = BatchTab._build_source_index(str(src_root))
            m1 = BatchTab._match_source_path(
                "宇文/大饼变声器_宇文_女声日常版.wav",
                "大饼变声器_宇文_女声日常版.wav",
                "大饼变声器_宇文_女声日常版",
                src_map,
                stems_desc,
            )
            m2 = BatchTab._match_source_path(
                "极品青年2/暴喵变声器_极品青年2_女声唱歌.wav",
                "暴喵变声器_极品青年2_女声唱歌.wav",
                "暴喵变声器_极品青年2_女声唱歌",
                src_map,
                stems_desc,
            )
            m3 = BatchTab._match_source_path(
                "宇文/大饼变声器_宇文_男声情绪版.wav",
                "大饼变声器_宇文_男声情绪版.wav",
                "大饼变声器_宇文_男声情绪版",
                src_map,
                stems_desc,
            )
            self.assertTrue(m1 and m1.endswith("女声日常版.wav"))
            self.assertTrue(m2 and m2.endswith("女声唱歌.wav"))
            self.assertTrue(m3 and m3.endswith("男声情绪版.wav"))

    def test_relative_to_source_and_defect_attribution_end_to_end(self):
        from vc_eval.diagnostics_ai import build_ai_debug_markdown, detect_timeline_anomalies
        from vc_eval.gui.tab_compare import CompareTab
        from vc_eval.scoring import (
            SampleEvalResult,
            classify_relative_to_source,
            recompute_all,
        )

        # 1. Verify retention-first relative verdict tiers across both daily and studio sources
        self.assertEqual(classify_relative_to_source(2.92, 2.80)["tier"], "enhanced")
        self.assertTrue(classify_relative_to_source(2.92, 2.80)["source_low_quality"])
        self.assertEqual(classify_relative_to_source(2.70, 2.80)["tier"], "preserved")    # 96.4%
        self.assertEqual(classify_relative_to_source(2.55, 2.80)["tier"], "mild_loss")    # 91.1% daily
        self.assertEqual(classify_relative_to_source(3.64, 4.00)["tier"], "mild_loss")    # 91.0% studio
        self.assertEqual(classify_relative_to_source(2.35, 2.80)["tier"], "degraded")     # 83.9%
        self.assertEqual(classify_relative_to_source(3.40, 4.00)["tier"], "degraded")     # 85.0% / -0.60

        # 2. Verify defect attribution + symmetric penalty protection (ordinary daily mic source!)
        cfg = _make_base_cfg()
        cfg["penalties"] = {"enabled": True, "g1_max_pen": 1.25, "g2_max_pen": 1.25, "g4_max_pen": 0.90}

        src = SampleEvalResult(
            name="原声基准 (daily_mic)",
            path="/tmp/src.wav",
            group="原声基准",
            is_source=True,
            content_type="speech",
            raw_metrics={
                "utmosv2_mos": 2.4,
                "nisqa_mos": 2.4,
                "nisqa_col": 2.5,
                "nisqa_dis": 4.0,
                "nisqa_noi": 2.5,
                "dns_bak": 2.6,
                "asr_cer": 0.12,
                "timbre_consistency_mean": 0.78,
            },
            dsp={
                "clip_pct": 0.80,
                "peak_db": -0.2,
                "effective_bw98_hz": 3600.0,
                "mid_hnr_db": 1.5,
                "metallic_harshness_index": 18.0,
                "vocoder_buzz_index": 12.0,
            },
            timelines={
                "clicks": [{"start": 3.0, "end": 3.1, "peak_ratio_db": 14.0}],
            },
        )
        vc = SampleEvalResult(
            name="ModelA",
            path="/tmp/vc_a.wav",
            group="ModelA",
            is_source=False,
            content_type="speech",
            raw_metrics={
                "utmosv2_mos": 2.6,
                "nisqa_mos": 2.6,
                "nisqa_col": 2.6,
                "nisqa_dis": 4.0,
                "nisqa_noi": 3.8,
                "dns_bak": 4.0,  # Improved denoising over source!
                "asr_cer": 0.10,
                "timbre_consistency_mean": 0.78,
            },
            dsp={
                "clip_pct": 0.80,          # Inherited from source (not worsened)
                "peak_db": -0.2,           # Inherited from source (not worsened)
                "effective_bw98_hz": 3550.0,  # Inherited narrow-band mic
                "mid_hnr_db": 1.4,
                "metallic_harshness_index": 62.0,  # Model-introduced metallic harshness!
                "vocoder_buzz_index": 15.0,
            },
            timelines={
                "clicks": [
                    {"start": 3.05, "end": 3.15, "peak_ratio_db": 14.2},  # Inherited from source
                    {"start": 6.20, "end": 6.30, "peak_ratio_db": 16.0},  # Model-introduced
                ],
            },
        )

        recompute_all([src, vc], cfg)
        self.assertLess(src.total_score, 3.30)
        self.assertTrue(vc.relative_to_source["source_low_quality"])

        # Asymmetric clip/peak penalties were exempted because source already carried them!
        pb = vc.dsp["penalty_breakdown"]
        self.assertEqual(pb["clip_pen"], 0.0)
        self.assertEqual(pb["peak_pen"], 0.0)
        self.assertGreater(pb["metal_pen"], 0.0)

        # Attribution cleanly splits all 3 buckets
        attr = vc.defect_attribution
        self.assertIsNotNone(attr)
        self.assertTrue(attr["has_source"])
        inh_keys = {x["key"] for x in attr["source_inherited"]}
        imp_keys = {x["key"] for x in attr["model_improved"]}
        mod_msgs = " ".join(x["message"] for x in attr["model_issues"])
        self.assertIn("clipping", inh_keys)
        self.assertIn("bandwidth", inh_keys)
        self.assertIn("dns_bak", imp_keys)
        self.assertIn("机械金属感", mod_msgs)
        self.assertNotIn("削波爆音", mod_msgs)
        self.assertNotIn("高频带宽偏窄", mod_msgs)

        # Timeline anomalies distinguish source-inherited (3.05s) vs model-introduced (6.20s)
        anoms = detect_timeline_anomalies(vc, content_type="speech", source_ref=src)
        by_start = {round(a["start_sec"], 1): a for a in anoms}
        self.assertEqual(by_start[3.0]["origin"], "source_inherited")
        self.assertEqual(by_start[6.2]["origin"], "model_introduced")

        # AI debug markdown includes attributed sections
        md = build_ai_debug_markdown([src, vc], cfg)
        self.assertIn("需模型优化", md)
        self.assertIn("原声自带问题", md)
        self.assertIn("变声正向改善", md)

        # GUI renders low-source notice banner, relative tier in rank table, and 3-bucket diagnostics HTML
        tab = CompareTab(cfg)
        tab.results = [src, vc]
        tab._render_results()
        self.assertFalse(tab.lbl_fairness_banner.isHidden())
        banner_all = tab.lbl_fairness_banner.text() + tab.lbl_fairness_banner.toolTip()
        self.assertTrue(("日常录音" in banner_all) or ("Daily/ordinary" in banner_all))
        diag_html = tab.txt_diag.toHtml()
        self.assertTrue(("需模型优化" in diag_html) or ("Model-Introduced" in diag_html))
        self.assertTrue(("原声自带问题" in diag_html) or ("Source-Inherited" in diag_html))
        self.assertTrue(("变声正向改善" in diag_html) or ("Improved Over Source" in diag_html))

    def test_four_acoustic_language_groups_g1_weights_and_outlier_protection(self):
        from vc_eval.engines.base import LANGUAGE_LABELS
        from vc_eval.i18n import resolve_speech_language
        from vc_eval.metrics_whisper import _norm_words
        from vc_eval.scoring import (
            SampleEvalResult,
            compute_effective_weight_breakdown,
            compute_scores,
            resolve_acoustic_lang_group,
        )

        # 1. Verify all 9 overseas target languages map cleanly to the 4 acoustic families
        self.assertEqual(resolve_acoustic_lang_group("en"), "en")
        for lc in ("zh", "zh-tw", "yue", "th", "vi"):
            self.assertEqual(resolve_acoustic_lang_group(lc), "tonal")
        for lc in ("ja", "ko"):
            self.assertEqual(resolve_acoustic_lang_group(lc), "east_asian_jk")
        for lc in ("ru", "pt", "tr"):
            self.assertEqual(resolve_acoustic_lang_group(lc), "euro_eurasian")

        # 2. Verify zh-tw and tr are registered and resolvable
        self.assertEqual(resolve_speech_language("zh-tw"), "zh-tw")
        self.assertEqual(resolve_speech_language("tr"), "tr")
        self.assertIn("zh-tw", LANGUAGE_LABELS)
        self.assertIn("tr", LANGUAGE_LABELS)
        self.assertEqual(_norm_words("İstanbul Işık", "tr"), ["istanbul", "ışık"])

        # 3. Real Chinese livestream scenario: utmos=1.44, scoreq=1.17, distillmos=3.11
        # In English (en): factory baseline (utmos=0.32, scoreq=0.24, distillmos=0.10) + outlier dampen
        # In Tonal (zh / zh-tw / th / vi): strong tonal (distillmos=0.55, utmos=0.20, scoreq=0.15) & NO dampen of distillmos!
        cfg_en = _make_base_cfg()
        cfg_en["runtime"]["language"] = "en"
        cfg_en["rank_alignment"] = {"enabled": True}

        cfg_zh = _make_base_cfg()
        cfg_zh["runtime"]["language"] = "zh"
        cfg_zh["rank_alignment"] = {"enabled": True}

        def _mk_live():
            return SampleEvalResult(
                name="live_src",
                path="/tmp/live.wav",
                group="live",
                is_source=True,
                content_type="speech",
                raw_metrics={
                    "utmosv2_mos": 1.95,
                    "utmosv2_p20": 1.33,
                    "utmosv2_min": 0.92,
                    "scoreq_mos": 1.64,
                    "scoreq_p20": 1.33,
                    "scoreq_min": 1.05,
                    "distillmos_mos": 3.38,
                    "distillmos_p20": 2.69,
                    "distillmos_min": 1.98,
                },
            )

        r_en = _mk_live()
        r_zh = _mk_live()
        compute_scores(r_en, cfg_en)
        compute_scores(r_zh, cfg_zh)

        # In zh, DistillMOS is protected from being marked outlier and boosts G1 significantly (> +0.8 over en)
        self.assertNotIn("distillmos", r_zh.raw_metrics["rank_diagnostics"]["outlier_engines"])
        self.assertGreater(r_zh.dim_scores["naturalness"], r_en.dim_scores["naturalness"] + 0.8)
        self.assertGreater(r_zh.dim_scores["naturalness"], 2.35)

        # 4. Effective weight breakdown reflects VoiceJudge=0.30 for zh/zh-tw and 0.0 for en/th
        bd_zh = compute_effective_weight_breakdown(cfg_zh, selected_engines={"utmos": True, "scoreq": True, "distillmos": True, "voicejudge": True})
        vj_zh = next(r for r in bd_zh["rows"] if r["engine_key"] == "voicejudge")
        self.assertAlmostEqual(vj_zh["raw_sub_weight"], 0.30, places=4)
        self.assertGreater(vj_zh["group_share_pct"], 20.0)

        cfg_th = copy.deepcopy(cfg_zh)
        cfg_th["runtime"]["language"] = "th"
        bd_th = compute_effective_weight_breakdown(cfg_th, selected_engines={"utmos": True, "scoreq": True, "distillmos": True, "voicejudge": True})
        vj_th = next(r for r in bd_th["rows"] if r["engine_key"] == "voicejudge")
        self.assertEqual(vj_th["raw_sub_weight"], 0.0)


if __name__ == "__main__":
    unittest.main()
