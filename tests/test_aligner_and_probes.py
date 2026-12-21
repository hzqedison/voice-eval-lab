"""Comprehensive offline tests for v0.69.0 Combination A:
1. Pillar 1: Anti-leakage prompt/speaker Macro CV & MUSHRA continuous margin weighting (`human_aligner.py`).
2. Pillar 2: Controlled 6-defect waveform probe regression gate (`waveform_probes.py`, torchless).
3. Pillar 3: Complete 6.8 MB custom VC TransformerHead trainer + inference loading + CLI (`voicejudge_trainer.py`).
"""

from __future__ import annotations

import copy
import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

import numpy as np
import pandas as pd
import soundfile as sf
import yaml

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from vc_eval.audio_io import AudioData
from vc_eval.engines.base import EvalStageContext
from vc_eval.engines.p22_voicejudge import VoiceJudgePlugin
from vc_eval.human_aligner import (
    compute_pair_confidence_weights,
    evolve_alignment_profile,
    fit_bradley_terry_elo,
    load_blind_qc_votes_csv,
    optimize_perceptual_rank_profile,
    parse_rich_votes,
)
from vc_eval.metrics_voicejudge import (
    VOICEJUDGE_PUBLIC_DIMS,
    VoiceJudgeMetric,
    _build_head_classes,
    load_voicejudge_head_from_dir,
)
from vc_eval.scoring import SampleEvalResult
from vc_eval.voicejudge_trainer import (
    load_pairwise_training_manifest,
    split_pairs_grouped,
    train_custom_vc_head,
)
from vc_eval.waveform_probes import run_dsp_waveform_probe_gate


def _make_fake_ssl(hidden_size: int = 32, num_layers: int = 13):
    import torch
    from torch import nn

    class _FakeSSL(nn.Module):
        def __init__(self):
            super().__init__()
            self.config = SimpleNamespace(hidden_size=hidden_size)
            self.proj = nn.Linear(1, hidden_size)

        def forward(self, x, output_hidden_states=True, return_dict=True):
            b, t = x.shape
            steps = max(4, t // 320)
            pooled = x[:, : steps * 320].reshape(b, steps, -1).mean(dim=-1, keepdim=True)
            base = self.proj(pooled)
            states = tuple(base + 0.01 * i for i in range(num_layers))
            return SimpleNamespace(hidden_states=states)

    return _FakeSSL()


class TestAlignerProbesAndCustomHead(unittest.TestCase):
    def setUp(self) -> None:
        self.cfg = yaml.safe_load((ROOT / "config.yaml").read_text(encoding="utf-8"))

    def test_pillar1_macro_cv_and_mushra_margin_weighting(self) -> None:
        # 1. Confidence weights: legacy None -> exact 1.0; large margin > small margin
        w_leg = compute_pair_confidence_weights([None, None])
        np.testing.assert_allclose(w_leg, [1.0, 1.0])
        w_m = compute_pair_confidence_weights([1.0, 25.0, 40.0], margin_scale=25.0)
        self.assertLess(w_m[0], w_m[1])
        self.assertAlmostEqual(w_m[1], 2.0, places=5)
        self.assertAlmostEqual(w_m[2], 2.0, places=5)

        # 2. Prompt/speaker grouped anti-leakage Macro CV (4 distinct prompt groups)
        eval_recs = []
        votes = []
        for gi in range(4):
            na = f"p{gi}_A"
            nb = f"p{gi}_B"
            eval_recs.append({
                "name": na,
                "prompt_id": f"prompt_{gi}",
                "dim_naturalness": 4.4,
                "dim_acoustic": 3.5,
                "dim_intelligibility": 3.5,
                "dim_stability": 3.5,
            })
            eval_recs.append({
                "name": nb,
                "prompt_id": f"prompt_{gi}",
                "dim_naturalness": 3.2,
                "dim_acoustic": 4.2,
                "dim_intelligibility": 3.9,
                "dim_stability": 3.9,
            })
            votes.append({
                "a": na,
                "b": nb,
                "winner": "A",
                "margin": 24.0,
                "group_id": f"prompt_{gi}",
            })
            votes.append({
                "a": nb,
                "b": na,
                "winner": "B",
                "margin": 22.0,
                "group_id": f"prompt_{gi}",
            })

        ev = evolve_alignment_profile(eval_recs, votes, self.cfg)
        self.assertEqual(ev["cv_split_mode"], "prompt_speaker_group")
        self.assertTrue(ev["margin_weighted"])
        self.assertIsNotNone(ev["macro_cv_after_acc"])
        self.assertIsNotNone(ev["intra_cv_after_acc"])
        self.assertGreater(ev["new_weights"]["naturalness"], ev["old_weights"]["naturalness"])

        opt = optimize_perceptual_rank_profile(votes, eval_recs, self.cfg)
        self.assertEqual(opt["cv_gate"]["cv_split_mode"], "prompt_speaker_group")
        self.assertTrue(opt["cv_gate"]["margin_weighted"])
        self.assertIsNotNone(opt["cv_gate"]["macro_cv_after_acc"])

        # 3. Weighted BT Elo favors higher-margin win over lower-margin loss
        bt = fit_bradley_terry_elo(
            [("X", "Y", "A"), ("Y", "X", "A")],
            n_bootstrap=0,
            pair_weights=[2.5, 0.5],
        )
        self.assertGreater(bt["elo_map"]["X"], bt["elo_map"]["Y"])

        # 4. Blind QC CSV loader round-trip
        with tempfile.TemporaryDirectory() as tmp:
            csv_p = Path(tmp) / "blind_votes_train_cleaned.csv"
            pd.DataFrame([
                {"a": "s1", "b": "s2", "winner": "A", "score_diff": 18.5, "prompt_id": "p01", "confidence": 1.2},
                {"a": "s2", "b": "s3", "winner": "TIE", "score_diff": 0.5, "prompt_id": "p02", "confidence": 0.8},
            ]).to_csv(csv_p, index=False, encoding="utf-8-sig")
            loaded = load_blind_qc_votes_csv(csv_p)
            self.assertEqual(len(loaded), 2)
            self.assertEqual(loaded[0]["group_id"], "p01")
            self.assertAlmostEqual(loaded[0]["margin"], 18.5)
            self.assertAlmostEqual(loaded[0]["weight"], 1.2)

    def test_pillar2_six_defect_waveform_probe_gate_and_torchless(self) -> None:
        res = run_dsp_waveform_probe_gate(cfg=self.cfg, seed=42)
        self.assertEqual(res["total"], 6)
        self.assertTrue(
            res["all_passed"],
            f"Probe failures: {[p for p in res['probes'] if not p['passed']]}",
        )
        for p in res["probes"]:
            self.assertTrue(p["detector_passed"], f"{p['key']}: {p['detector_detail']}")
            self.assertGreater(p["score_drop"], 0.0, f"{p['key']} did not lower total_score")

        # Confirm waveform_probes stays 100% torchless for lightweight CI / static exports
        proc = subprocess.run(
            [
                sys.executable,
                "-c",
                "import sys; import vc_eval.waveform_probes; assert 'torch' not in sys.modules, 'torch leaked!'",
            ],
            cwd=str(ROOT),
            capture_output=True,
            text=True,
            timeout=15,
        )
        self.assertEqual(proc.returncode, 0, proc.stderr)

    def test_pillar3_custom_head_train_reload_and_inference(self) -> None:
        ssl = _make_fake_ssl(hidden_size=32)
        rng = np.random.default_rng(123)
        with tempfile.TemporaryDirectory() as tmp:
            td = Path(tmp)
            paths = {}
            for i in range(4):
                p_good = td / f"g{i}_good.wav"
                p_bad = td / f"g{i}_bad.wav"
                t = np.arange(16000 * 2, dtype=np.float32) / 16000.0
                # Distinct acoustic signature so lightweight head separates easily
                sf.write(str(p_good), 0.25 * np.sin(2.0 * np.pi * 220.0 * t), 16000)
                sf.write(str(p_bad), 0.25 * rng.standard_normal(16000 * 2).astype(np.float32), 16000)
                paths[i] = (p_good, p_bad)

            manifest = td / "pairs.jsonl"
            lines = []
            for i in range(4):
                lines.append(json.dumps({
                    "audio_a": str(paths[i][0]),
                    "audio_b": str(paths[i][1]),
                    "winner": "A",
                    "margin": 20.0,
                    "group_id": f"grp_{i}",
                }))
            manifest.write_text("\n".join(lines), encoding="utf-8")

            loaded_pairs = load_pairwise_training_manifest(manifest)
            self.assertEqual(len(loaded_pairs), 4)
            trn, val, smode = split_pairs_grouped(loaded_pairs, val_ratio=0.25, seed=42)
            self.assertEqual(smode, "prompt_speaker_group")
            self.assertEqual(len(trn) + len(val), 4)

            out_dir = td / "custom_vc_head"
            rep = train_custom_vc_head(
                pairs=loaded_pairs,
                out_dir=out_dir,
                head_name="custom_vc",
                mode="win6s",
                epochs=4,
                lr=5e-3,
                val_ratio=0.25,
                seed=42,
                device="cpu",
                dim=16,
                layers=1,
                ffn_dim=32,
                num_heads=4,
                ssl_model=ssl,
            )
            self.assertTrue(rep["ok"])
            self.assertTrue((out_dir / "model.pt").is_file())
            self.assertTrue((out_dir / "config.json").is_file())
            self.assertTrue((out_dir / "training_report.json").is_file())

            # Strict weights_only=True reload check
            head = load_voicejudge_head_from_dir(out_dir, ssl_hidden_size_fallback=32)
            self.assertIsNotNone(head)

            # Inference alongside public heads (shared SSL pass) + solo custom head
            _, VoiceJudgeHead = _build_head_classes()
            pub_heads = {
                d: VoiceJudgeHead(
                    ssl_hidden_size=32,
                    ssl_layer_indices=(8, 12),
                    dim=16,
                    layers=1,
                    ffn_dim=32,
                    num_heads=4,
                )
                for d in VOICEJUDGE_PUBLIC_DIMS
            }
            metric = VoiceJudgeMetric(
                device="cpu",
                dimensions=VOICEJUDGE_PUBLIC_DIMS,
                mode="win6s",
                ssl_model=ssl,
                heads=pub_heads,
                custom_heads={"custom_vc": out_dir},
            )
            w_good = sf.read(str(paths[0][0]), dtype="float32")[0]
            w_bad = sf.read(str(paths[0][1]), dtype="float32")[0]
            ev_g = metric.evaluate(w_good)
            self.assertIn("vj_custom_vc", ev_g)
            self.assertIn("vj_avg5", ev_g)

            # Plugin wires custom_vc delta + GRPO vote cleanly
            plugin = VoiceJudgePlugin()
            a0 = AudioData(path="g.wav", name="Good", waveform_16k=w_good, waveform_orig=w_good, orig_sr=16000, duration_sec=2.0, wav16k_path="", wav48k_path="")
            a1 = AudioData(path="b.wav", name="Bad", waveform_16k=w_bad, waveform_orig=w_bad, orig_sr=16000, duration_sec=2.0, wav16k_path="", wav48k_path="")
            r0 = SampleEvalResult(name="Good", group="vc", path="g.wav", is_source=True)
            r1 = SampleEvalResult(name="Bad", group="vc", path="b.wav", is_source=False)
            cfg = copy.deepcopy(self.cfg)
            cfg.setdefault("runtime", {})["voicejudge_custom_head"] = str(out_dir)
            ctx = EvalStageContext(
                cfg=cfg,
                device="cpu",
                seed=42,
                language="zh",
                eval_items=[],
                audios=[a0, a1],
                results=[r0, r1],
                audio_by_resolved={},
                check_cancel=lambda: None,
                emit=lambda _m: None,
            )
            with mock.patch("vc_eval.metrics_voicejudge.VoiceJudgeMetric", return_value=metric), mock.patch(
                "vc_eval.runtime_cache.acquire_cached_model"
            ) as m_acq:
                m_acq.return_value.__enter__.return_value = metric
                m_acq.return_value.__exit__.return_value = False
                plugin.run_stage(ctx)
            self.assertIn("vj_delta_custom_vc", r1.raw_metrics)
            self.assertIn("vj_group_vote_custom", r1.raw_metrics)

    def test_v0691_deep_hardening_bugfixes(self) -> None:
        """Regression suite for v0.69.1 fixes: blind QC CSV end-to-end, MUSHRA rich_votes,
        VoiceJudge move_to_device/timeline/cache-isolation, trainer guards & i18n zero-CJK-leak."""
        from vc_eval.blind_web import analyze_blind_responses
        from vc_eval.engine import SerialMultiEngineEvaluator
        from vc_eval.engines.p22_voicejudge import (
            VOICEJUDGE_BATCH_METRIC_KEYS,
            recompute_voicejudge_cross_sample_metrics,
            strip_voicejudge_batch_metrics,
            voicejudge_custom_head_fingerprint,
        )
        from vc_eval.i18n import localize_diagnostics, set_ui_language
        from vc_eval.mushra import mushra_to_votes_and_mos
        from vc_eval.runtime_cache import EvalResultHashCache, _try_move_model_device

        # 1. Real blind_web QC CSV -> load_blind_qc_votes_csv & load_pairwise_training_manifest
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            trials = [
                {
                    "trial_id": "t_1",
                    "is_anchor": False,
                    "stem": "prompt_alpha",
                    "sys_a": "SysA",
                    "sys_b": "SysB",
                    "a_path": str(root / "a1.wav"),
                    "b_path": str(root / "b1.wav"),
                },
                {
                    "trial_id": "t_2",
                    "is_anchor": False,
                    "stem": "prompt_beta",
                    "sys_a": "SysA",
                    "sys_b": "SysB",
                    "a_path": str(root / "a2.wav"),
                    "b_path": str(root / "b2.wav"),
                },
            ]
            key_path = root / "answer_key.json"
            key_path.write_text(json.dumps({"title": "T", "systems": ["SysA", "SysB"], "trials": trials}), encoding="utf-8")
            resp_dir = root / "resps"
            resp_dir.mkdir()
            (resp_dir / "r1.json").write_text(
                json.dumps({
                    "participant_id": "r1",
                    "ui_language": "zh",
                    "answers": [
                        {"trial_id": "t_1", "vote": "L", "swapped": False},
                        {"trial_id": "t_2", "vote": "R", "swapped": False},
                    ],
                }),
                encoding="utf-8",
            )
            (resp_dir / "r2.json").write_text(
                json.dumps({
                    "participant_id": "r2",
                    "ui_language": "zh",
                    "answers": [
                        {"trial_id": "t_1", "vote": "L", "swapped": False},
                        {"trial_id": "t_2", "vote": "TIE", "swapped": False},
                    ],
                }),
                encoding="utf-8",
            )
            analysis = analyze_blind_responses(key_path, resp_dir, out_dir=root / "out")
            qc_votes = load_blind_qc_votes_csv(Path(analysis["train_cleaned_csv"]))
            self.assertEqual(len(qc_votes), 2)
            by_grp = {v["group_id"]: v for v in qc_votes}
            self.assertEqual(by_grp["prompt_alpha"]["winner"], "A")
            self.assertAlmostEqual(by_grp["prompt_alpha"]["weight"], 1.0)
            self.assertEqual(by_grp["prompt_beta"]["winner"], "B")
            self.assertAlmostEqual(by_grp["prompt_beta"]["weight"], 0.5)

            manifest_pairs = load_pairwise_training_manifest(Path(analysis["train_cleaned_csv"]))
            self.assertEqual(len(manifest_pairs), 2)
            _trn, _val, smode = split_pairs_grouped(manifest_pairs, val_ratio=0.5, seed=42)
            self.assertEqual(smode, "prompt_speaker_group")

            # Missing audio file raises clear FileNotFoundError before training
            with self.assertRaises(FileNotFoundError):
                train_custom_vc_head(
                    pairs=manifest_pairs,
                    out_dir=root / "out_head",
                    epochs=1,
                    device="cpu",
                    ssl_model=_make_fake_ssl(hidden_size=16),
                )

        # 2. MUSHRA rich_votes preserve continuous margins & utterance group_ids
        mushra_trials = [
            {
                "utterance_id": "utt_01",
                "stimuli": [
                    {"id": "s1", "system": "A", "path": "a1.wav"},
                    {"id": "s2", "system": "B", "path": "b1.wav"},
                ],
                "scores": {"s1": 85.0, "s2": 55.0},
            },
            {
                "utterance_id": "utt_02",
                "stimuli": [
                    {"id": "s1", "system": "A", "path": "a2.wav"},
                    {"id": "s2", "system": "B", "path": "b2.wav"},
                ],
                "scores": {"s1": 62.0, "s2": 56.0},
            },
        ]
        mconv = mushra_to_votes_and_mos(mushra_trials, tie_margin=5.0)
        self.assertEqual(len(mconv["rich_votes"]), 2)
        self.assertAlmostEqual(mconv["rich_votes"][0]["margin"], 30.0)
        self.assertEqual(mconv["rich_votes"][0]["group_id"], "utt_01")
        self.assertAlmostEqual(mconv["rich_votes"][1]["margin"], 6.0)
        self.assertEqual(mconv["rich_votes"][1]["group_id"], "utt_02")

        # 3. VoiceJudgeMetric move_to_device -> True, timeline isolation & validation guards
        ssl = _make_fake_ssl(hidden_size=16)
        _, VoiceJudgeHead = _build_head_classes()
        pub_heads = {
            d: VoiceJudgeHead(ssl_hidden_size=16, ssl_layer_indices=(8, 12), dim=8, layers=1, ffn_dim=16, num_heads=2)
            for d in VOICEJUDGE_PUBLIC_DIMS
        }
        custom_h = VoiceJudgeHead(ssl_hidden_size=16, ssl_layer_indices=(8, 12), dim=8, layers=1, ffn_dim=16, num_heads=2)
        # Push custom head scorer weights huge so any timeline contamination is obvious
        import torch
        with torch.no_grad():
            custom_h.head.scorer.weight.fill_(50.0)
        m_pub = VoiceJudgeMetric(device="cpu", dimensions=VOICEJUDGE_PUBLIC_DIMS, ssl_model=ssl, heads=pub_heads)
        m_both = VoiceJudgeMetric(
            device="cpu",
            dimensions=VOICEJUDGE_PUBLIC_DIMS,
            ssl_model=ssl,
            heads=pub_heads,
            custom_heads={"custom_vc": custom_h},
        )
        self.assertTrue(m_both.move_to_device("cpu"))
        self.assertTrue(_try_move_model_device(m_both, "cpu"))

        wav = (0.2 * np.sin(2.0 * np.pi * 240.0 * np.arange(32000, dtype=np.float32) / 16000.0)).astype(np.float32)
        res_pub = m_pub.evaluate(wav)
        res_both = m_both.evaluate(wav)
        self.assertAlmostEqual(res_pub["vj_avg5"], res_both["vj_avg5"], places=4)
        self.assertEqual(res_pub["_timeline"], res_both["_timeline"])

        with self.assertRaises(ValueError):
            VoiceJudgeMetric(device="cpu", dimensions=(), ssl_model=ssl, heads={})
        with self.assertRaises(ValueError):
            VoiceJudgeMetric(
                device="cpu",
                dimensions=("naturalness",),
                ssl_model=ssl,
                heads={"naturalness": pub_heads["naturalness"]},
                custom_heads={"naturalness": custom_h},
            )

        # 4. Cache isolation: voicejudge_mode & custom_head fingerprint + batch-metric strip/recompute
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            p_a = root / "a.wav"
            p_b = root / "b.wav"
            p_c = root / "c.wav"
            t_arr = np.arange(16000 * 2, dtype=np.float32) / 16000.0
            sf.write(str(p_a), 0.25 * np.sin(2.0 * np.pi * 220.0 * t_arr), 16000)
            sf.write(str(p_b), 0.25 * np.sin(2.0 * np.pi * 330.0 * t_arr), 16000)
            sf.write(str(p_c), 0.25 * np.sin(2.0 * np.pi * 440.0 * t_arr), 16000)

            ch_dir = root / "ch"
            ch_dir.mkdir()
            (ch_dir / "model.pt").write_bytes(b"v1-bytes")
            fp1 = voicejudge_custom_head_fingerprint({"runtime": {"voicejudge_custom_head": str(ch_dir)}})
            (ch_dir / "model.pt").write_bytes(b"v2-longer-bytes")
            fp2 = voicejudge_custom_head_fingerprint({"runtime": {"voicejudge_custom_head": str(ch_dir)}})
            self.assertNotEqual(fp1, fp2)

            stripped = strip_voicejudge_batch_metrics({"vj_avg5": 1.2, "vj_group_vote": 0.9, "vj_delta_vs_ref": 0.4})
            self.assertEqual(stripped, {"vj_avg5": 1.2})
            for bk in ("vj_group_vote", "vj_delta_vs_ref"):
                self.assertIn(bk, VOICEJUDGE_BATCH_METRIC_KEYS)

            # Full pipeline EvalResultHashCache test: mode switch busts cache; batch switch recomputes cross-sample metrics
            ev_cache = EvalResultHashCache(cache_file=root / "eval_cache.json")
            call_modes = []

            def _fake_vj_run(self_p, ctx):
                vm = (ctx.cfg or {}).get("runtime", {}).get("voicejudge_mode", "win6s")
                call_modes.append(vm)
                score_map = {"A": 2.0, "B": 0.5, "C": -1.0}
                for r in ctx.results:
                    base = score_map.get(r.name, 0.0) + (0.25 if vm == "full" else 0.0)
                    r.raw_metrics.update({
                        "vj_mode": vm,
                        "vj_avg5": base,
                        "vj_naturalness": base,
                        "vj_intelligibility": base,
                        "vj_expressiveness": base,
                        "vj_punctuation_pause": base,
                        "vj_in_sentence_pause": base,
                    })
                recompute_voicejudge_cross_sample_metrics(ctx.results)

            cfg_vj = copy.deepcopy(self.cfg)
            cfg_vj.setdefault("runtime", {})["enable_eval_cache"] = True
            cfg_vj["runtime"]["voicejudge_mode"] = "win6s"
            from vc_eval.engines import get_all_plugins
            selected = {p.spec.key: (p.spec.key == "voicejudge") for p in get_all_plugins()}

            with mock.patch("vc_eval.engine.get_eval_cache", return_value=ev_cache), mock.patch(
                "vc_eval.engine.inspect_models_status",
                return_value=[{"key": "voicejudge", "ready": True, "size_mb": 394.0}],
            ), mock.patch(
                "vc_eval.engines.p22_voicejudge.VoiceJudgePlugin.run_stage", new=_fake_vj_run
            ):
                ev1 = SerialMultiEngineEvaluator(cfg_vj, selected_engines=selected, language="zh")
                res1 = ev1.evaluate_items(
                    [
                        {"path": str(p_a), "name": "A", "group": "vc", "is_source": True},
                        {"path": str(p_b), "name": "B", "group": "vc", "is_source": False},
                    ]
                )
                self.assertEqual(call_modes, ["win6s"])
                self.assertAlmostEqual(res1[1].raw_metrics["vj_delta_vs_ref"], -1.5, places=3)

                # Run 2: same mode, A cached + C new -> A must NOT keep stale B-batch vote; C gets fresh delta vs A
                res2 = ev1.evaluate_items(
                    [
                        {"path": str(p_a), "name": "A", "group": "vc", "is_source": True},
                        {"path": str(p_c), "name": "C", "group": "vc", "is_source": False},
                    ]
                )
                self.assertEqual(len(call_modes), 2)
                self.assertAlmostEqual(res2[1].raw_metrics["vj_delta_vs_ref"], -3.0, places=3)
                self.assertEqual(res2[1].raw_metrics["vj_ref_label"], "A")
                self.assertGreater(res2[0].raw_metrics["vj_group_vote"], 0.0)
                self.assertLess(res2[1].raw_metrics["vj_group_vote"], 0.0)

                # Run 3: 100% cache hit on (B, C) without source -> ref switches to leader B, fresh delta
                res3 = ev1.evaluate_items(
                    [
                        {"path": str(p_b), "name": "B", "group": "vc", "is_source": False},
                        {"path": str(p_c), "name": "C", "group": "vc", "is_source": False},
                    ]
                )
                self.assertEqual(len(call_modes), 2)  # 100% cached, no plugin run
                self.assertEqual(res3[1].raw_metrics["vj_ref_label"], "B")
                self.assertAlmostEqual(res3[1].raw_metrics["vj_delta_vs_ref"], -1.5, places=3)

                # Run 4: switch to mode='full' -> MUST bust cache and re-run with full mode
                cfg_full = copy.deepcopy(cfg_vj)
                cfg_full["runtime"]["voicejudge_mode"] = "full"
                ev_full = SerialMultiEngineEvaluator(cfg_full, selected_engines=selected, language="zh")
                res4 = ev_full.evaluate_items(
                    [
                        {"path": str(p_a), "name": "A", "group": "vc", "is_source": True},
                        {"path": str(p_b), "name": "B", "group": "vc", "is_source": False},
                    ]
                )
                self.assertEqual(call_modes[-1], "full")
                self.assertEqual(res4[0].raw_metrics["vj_mode"], "full")
                self.assertAlmostEqual(res4[0].raw_metrics["vj_avg5"], 2.25, places=3)

        # 5. i18n zero-CJK leak for VoiceJudge diagnostics in en/ja/ko
        plugin_vj = VoiceJudgePlugin()
        r_bad = SampleEvalResult(name="bad", group="vc", path="bad.wav")
        r_bad.raw_metrics = {"vj_naturalness": -1.2, "vj_intelligibility": -0.9, "vj_in_sentence_pause": -0.8}
        zh_diags = plugin_vj.check_diagnostics(r_bad)
        self.assertEqual(len(zh_diags), 3)
        try:
            for lang in ("en", "ja", "ko"):
                set_ui_language(lang)
                loc = localize_diagnostics(zh_diags)
                self.assertEqual(len(loc), 3)
                for orig, tr_msg in zip(zh_diags, loc):
                    self.assertNotEqual(orig, tr_msg, f"Untranslated VoiceJudge diag in {lang}: {tr_msg}")
                    if lang == "en":
                        self.assertFalse(any("\u4e00" <= ch <= "\u9fff" for ch in tr_msg), f"CJK leak in en: {tr_msg}")
        finally:
            set_ui_language("zh")

    def test_v0692_deep_audit_bugfixes(self) -> None:
        """Regression suite for v0.69.2 fixes: calibrate.py CLI UnboundLocalError, rich-vote pack/bank/active,
        MUSHRA web CSV margin+utterance_id, non-model.pt custom head & config.json fingerprint,
        HF_HUB_OFFLINE forwarding, trainer Path/empty-layer guards, and ai_judge cross-scene common scoping.
        """
        import json
        import os
        import subprocess
        import sys
        import tempfile
        from unittest import mock

        import soundfile as sf

        from vc_eval.ai_judge import report as aij_report
        from vc_eval.blind_web import analyze_mushra_web_results
        from vc_eval.engines.p22_voicejudge import VoiceJudgePlugin, voicejudge_custom_head_fingerprint
        from vc_eval.human_aligner import append_votes_to_bank, suggest_active_blind_pairs
        from vc_eval.metrics_voicejudge import VoiceJudgeMetric, load_voicejudge_head_from_dir
        from vc_eval.mushra import import_real_competitor_pack
        from vc_eval.voicejudge_trainer import train_custom_vc_head
        from vc_eval.waveform_probes import inject_defect, synthesize_clean_speech_probe

        with tempfile.TemporaryDirectory() as tmp:
            td = Path(tmp)

            # 1. scripts/calibrate.py CLI subprocess without --blind-analysis (must NOT raise UnboundLocalError)
            eval_csv = td / "eval.csv"
            eval_csv.write_text(
                "name,dim_naturalness,dim_acoustic,dim_intelligibility,dim_stability\n"
                "s1_a.wav,4.4,4.2,4.3,4.2\n"
                "s1_b.wav,3.2,3.1,3.4,3.3\n"
                "s2_a.wav,4.3,4.1,4.2,4.1\n"
                "s2_b.wav,3.0,3.2,3.1,3.0\n",
                encoding="utf-8",
            )
            blind_csv = td / "blind_votes_train_cleaned.csv"
            blind_csv.write_text(
                "sample_a,sample_b,human_winner,trial_id,sys_a,sys_b,consensus_tier,confidence_weight,votes_a,votes_b,votes_tie,stem\n"
                "s1_a.wav,s1_b.wav,A,T01,ours,bad,gold_eval,1.0,2,0,0,utt01\n"
                "s2_b.wav,s2_a.wav,B,T02,bad,ours,train_only,0.5,0,1,0,utt02\n",
                encoding="utf-8-sig",
            )
            proc = subprocess.run(
                [
                    sys.executable,
                    str(ROOT / "scripts" / "calibrate.py"),
                    "--eval-csv",
                    str(eval_csv),
                    "--blind-csv",
                    str(blind_csv),
                    "--out",
                    str(td / "cal_out.yaml"),
                ],
                capture_output=True,
                text=True,
                encoding="utf-8",
                errors="replace",
            )
            self.assertEqual(proc.returncode, 0, msg=f"calibrate.py failed:\nSTDOUT:{proc.stdout}\nSTDERR:{proc.stderr}")
            self.assertIn("2", proc.stdout)

            # 2. import_real_competitor_pack: rich-vote JSON (no KeyError: 0) & CSV rich_votes preservation
            vj_json = td / "rich_votes.json"
            vj_json.write_text(
                json.dumps({"votes": [{"a": "s1_a.wav", "b": "s1_b.wav", "winner": "A", "margin": 22.5, "group_id": "utt01"}]}),
                encoding="utf-8",
            )
            pk_json = import_real_competitor_pack(vj_json)
            self.assertEqual(pk_json["kind"], "votes_json")
            self.assertEqual(len(pk_json["rich_votes"]), 1)
            self.assertAlmostEqual(pk_json["rich_votes"][0]["margin"], 22.5)
            self.assertEqual(pk_json["rich_votes"][0]["group_id"], "utt01")

            pk_csv = import_real_competitor_pack(blind_csv)
            self.assertEqual(pk_csv["kind"], "votes_csv")
            self.assertEqual(len(pk_csv["rich_votes"]), 2)
            self.assertAlmostEqual(pk_csv["rich_votes"][1]["weight"], 0.5)
            self.assertEqual(pk_csv["rich_votes"][0]["group_id"], "utt01")

            # 3. analyze_mushra_web_responses preserves margin & utterance_id in mushra_calib_votes.csv
            key_p = td / "mushra_key_secret.json"
            key_p.write_text(
                json.dumps(
                    {
                        "format": "mushra_bs1534_v1",
                        "title": "Test",
                        "trials": [
                            {
                                "trial_id": "M01",
                                "utt_key": "prompt_42",
                                "stimuli": [
                                    {"id": "S1", "blind_label": "S1", "system": "ours", "path": "s1_a.wav", "is_anchor": False, "is_reference": False},
                                    {"id": "S2", "blind_label": "S2", "system": "comp", "path": "s1_b.wav", "is_anchor": False, "is_reference": False},
                                    {"id": "S3", "blind_label": "S3", "system": "__ANCHOR_3500HZ__", "path": "anch.wav", "is_anchor": True, "is_reference": False},
                                ],
                            }
                        ],
                    }
                ),
                encoding="utf-8",
            )
            sub_p = td / "listener1.json"
            sub_p.write_text(
                json.dumps({"ratings": [{"trial_id": "M01", "scores": {"S1": 90, "S2": 58, "S3": 20}}]}),
                encoding="utf-8",
            )
            m_ana = analyze_mushra_web_results(str(key_p), [str(sub_p)], out_dir=str(td / "m_out"))
            pk_mushra = import_real_competitor_pack(m_ana["analysis_json"])
            self.assertEqual(len(pk_mushra["rich_votes"]), 1)
            self.assertAlmostEqual(pk_mushra["rich_votes"][0]["margin"], 32.0)
            self.assertEqual(pk_mushra["rich_votes"][0]["group_id"], "prompt_42")

            # 4. append_votes_to_bank & suggest_active_blind_pairs accept rich vote dicts without ValueError
            recs = [
                {"name": "s1_a.wav", "path": str(td / "s1_a.wav"), "dim_naturalness": 4.4, "dim_acoustic": 4.2, "dim_intelligibility": 4.3, "dim_stability": 4.2},
                {"name": "s1_b.wav", "path": str(td / "s1_b.wav"), "dim_naturalness": 3.2, "dim_acoustic": 3.1, "dim_intelligibility": 3.4, "dim_stability": 3.3},
                {"name": "s2_a.wav", "path": str(td / "s2_a.wav"), "dim_naturalness": 4.0, "dim_acoustic": 3.9, "dim_intelligibility": 4.0, "dim_stability": 3.9},
            ]
            added = append_votes_to_bank(recs, pk_json["rich_votes"], bank_path=td / "vote_bank.json")
            self.assertEqual(added, 1)
            sugg = suggest_active_blind_pairs(recs, existing_votes=pk_json["rich_votes"], top_k=5)
            self.assertTrue(all({p["left_name"], p["right_name"]} != {"s1_a.wav", "s1_b.wav"} for p in sugg))

            # 5. Non-model.pt custom head file loading + config.json fingerprint invalidation + trainer Path/empty guards
            wav_a = synthesize_clean_speech_probe(duration_sec=1.5, sr=16000, seed=7)
            wav_b = inject_defect(wav_a, 16000, "hard_clipping", seed=7)
            pa, pb = td / "pa.wav", td / "pb.wav"
            sf.write(str(pa), wav_a, 16000)
            sf.write(str(pb), wav_b, 16000)
            dummy_ssl = _make_fake_ssl(hidden_size=16, num_layers=5)
            with self.assertRaises(ValueError):
                train_custom_vc_head(
                    pairs=[{"audio_a": pa, "audio_b": pb, "winner": "A", "margin": 10.0, "weight": 1.0, "group_id": "g1"}],
                    out_dir=td / "bad_layers",
                    epochs=1,
                    device="cpu",
                    ssl_layer_indices=(),
                    ssl_model=dummy_ssl,
                )
            # Path objects in pairs must not raise KeyError
            tr_dir = td / "custom_head"
            rep_t = train_custom_vc_head(
                pairs=[{"audio_a": pa, "audio_b": pb, "winner": "A", "margin": 15.0, "weight": 1.0, "group_id": "g1"}],
                out_dir=tr_dir,
                epochs=2,
                device="cpu",
                ssl_layer_indices=(1, 3),
                dim=16,
                layers=1,
                ffn_dim=32,
                num_heads=4,
                ssl_model=dummy_ssl,
            )
            self.assertTrue(rep_t["ok"])
            # Rename model.pt -> custom_vc_v2.pt and load directly by filename
            renamed_pt = tr_dir / "custom_vc_v2.pt"
            (tr_dir / "model.pt").rename(renamed_pt)
            h_loaded = load_voicejudge_head_from_dir(renamed_pt, ssl_hidden_size_fallback=16)
            self.assertIsNotNone(h_loaded)
            fp1 = voicejudge_custom_head_fingerprint({"runtime": {"voicejudge_custom_head": str(renamed_pt)}})
            (tr_dir / "config.json").write_text(
                (tr_dir / "config.json").read_text(encoding="utf-8") + "\n ", encoding="utf-8"
            )
            fp2 = voicejudge_custom_head_fingerprint({"runtime": {"voicejudge_custom_head": str(renamed_pt)}})
            self.assertNotEqual(fp1, fp2)
            # Load via VoiceJudgeMetric custom_heads pointing directly to custom_vc_v2.pt
            vj_m = VoiceJudgeMetric(
                device="cpu",
                dimensions=(),
                ssl_model=dummy_ssl,
                heads={},
                custom_heads={"custom_vc": renamed_pt},
            )
            out_custom = vj_m.evaluate(wav_a)
            self.assertIn("vj_custom_vc", out_custom)

            # 6. VoiceJudgePlugin respects HF_HUB_OFFLINE instead of hardcoding local_files_only=True
            seen_lfo: list = []

            class _StubVJ:
                def __init__(self, **kw):
                    seen_lfo.append(kw.get("local_files_only"))

                def evaluate(self, _wav, mode="win6s"):
                    return {"vj_mode": mode, "vj_avg5": 1.0, "vj_naturalness": 1.0, "_timeline": []}

            from vc_eval.audio_io import AudioData
            from vc_eval.engines.base import EvalStageContext
            from vc_eval.scoring import SampleEvalResult

            ctx_stub = EvalStageContext(
                cfg={"runtime": {"voicejudge_mode": "win6s", "model_cache_mode": "off"}},
                device="cpu",
                seed=42,
                language="zh",
                eval_items=[{"path": str(pa), "name": "pa"}],
                audios=[AudioData(path=str(pa), name="pa", waveform_16k=wav_a, waveform_orig=wav_a, orig_sr=16000, duration_sec=1.5, wav16k_path=str(pa), wav48k_path=str(pa))],
                results=[SampleEvalResult(name="pa", group="vc", path=str(pa))],
                audio_by_resolved={},
                check_cancel=lambda: None,
                emit=lambda _m: None,
            )
            with mock.patch("vc_eval.metrics_voicejudge.VoiceJudgeMetric", _StubVJ):
                with mock.patch.dict(os.environ, {"HF_HUB_OFFLINE": "0"}):
                    VoiceJudgePlugin().run_stage(ctx_stub)
                with mock.patch.dict(os.environ, {"HF_HUB_OFFLINE": "1"}):
                    VoiceJudgePlugin().run_stage(ctx_stub)
            self.assertEqual(seen_lfo, [False, True])

            # 7. ai_judge/report.py scopes common dimensions & export lookup per (group, scene)
            w_keys = list(aij_report.WEIGHTS.keys())
            s_chat = {k: (None if idx == len(w_keys) - 1 else 5) for idx, k in enumerate(w_keys)}
            s_sing = {k: 2 for k in w_keys}
            s_rows = [
                {
                    "trial": "t1", "parent": "", "group": "g1", "scene": "chat", "kind": "single", "control": "",
                    "labels": ["A"], "model": "m",
                    "result": {"scores": s_chat, "defects": []},
                },
                {
                    "trial": "t2", "parent": "", "group": "g1", "scene": "sing", "kind": "single", "control": "",
                    "labels": ["A"], "model": "m",
                    "result": {"scores": s_sing, "defects": []},
                },
            ]
            aij_out = td / "aij_out"
            aij_out.mkdir()
            aij_report.export(s_rows, aij_out)
            rep_csv_txt = (aij_out / "report.csv").read_text(encoding="utf-8-sig")
            # chat scene has score 100.0 (N/C/A/T=5), sing scene has score 25.0 (all=2); must not overwrite each other
            self.assertIn(",100.0,", rep_csv_txt)
            self.assertIn(",25.0,", rep_csv_txt)


if __name__ == "__main__":
    unittest.main()
