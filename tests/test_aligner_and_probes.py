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


if __name__ == "__main__":
    unittest.main()
