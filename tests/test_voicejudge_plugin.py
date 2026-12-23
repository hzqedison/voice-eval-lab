"""Offline unit & integration tests for ASLP-lab/VoiceJudge plugin, CLI, scoring isolation & i18n."""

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
import soundfile as sf

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

import yaml

from vc_eval.audio_io import AudioData
from vc_eval.engines import SPECIALTY_ENGINE_KEYS, get_all_plugins, get_plugin
from vc_eval.engines.base import EvalStageContext
from vc_eval.engines.p22_voicejudge import VoiceJudgePlugin
from vc_eval.metrics_voicejudge import (
    VOICEJUDGE_DIM_HF_DIRS,
    VOICEJUDGE_PUBLIC_DIMS,
    VOICEJUDGE_SSL_HF_DIR,
    VoiceJudgeMetric,
    _build_head_classes,
    normalize_voicejudge_to_mos5,
    pairwise_compare,
    score_group_votes,
)
from vc_eval.runtime_cache import REFERENCE_FREE_PLUGINS
from vc_eval.scoring import SampleEvalResult, compute_scores


def _make_fake_ssl(hidden_size: int = 32, num_layers: int = 13):
    import torch
    from torch import nn

    class _FakeSSL(nn.Module):
        def __init__(self):
            super().__init__()
            self.config = SimpleNamespace(hidden_size=hidden_size)
            self.proj = nn.Linear(1, hidden_size)

        def forward(self, x, output_hidden_states=True, return_dict=True):
            # Downsample roughly like HuBERT (stride 320)
            b, t = x.shape
            steps = max(4, t // 320)
            pooled = x[:, : steps * 320].reshape(b, steps, -1).mean(dim=-1, keepdim=True)
            base = self.proj(pooled)
            states = tuple(base + 0.01 * i for i in range(num_layers))
            return SimpleNamespace(hidden_states=states)

    return _FakeSSL()


def _make_fake_metric(mode: str = "win6s", hidden_size: int = 32) -> VoiceJudgeMetric:
    _, VoiceJudgeHead = _build_head_classes()
    ssl = _make_fake_ssl(hidden_size=hidden_size)
    heads = {
        d: VoiceJudgeHead(
            ssl_hidden_size=hidden_size,
            ssl_layer_indices=(8, 12),
            dim=16,
            layers=1,
            ffn_dim=32,
            num_heads=4,
            transformer_dropout=0.0,
            projection_dropout=0.0,
            pooled_dropout=0.0,
        )
        for d in VOICEJUDGE_PUBLIC_DIMS
    }
    return VoiceJudgeMetric(
        device="cpu",
        dimensions=VOICEJUDGE_PUBLIC_DIMS,
        mode=mode,
        ssl_model=ssl,
        heads=heads,
    )


class TestVoiceJudgePlugin(unittest.TestCase):
    def setUp(self) -> None:
        self.cfg = yaml.safe_load((ROOT / "config.yaml").read_text(encoding="utf-8"))

    def test_registration_and_pairwise_and_group_votes(self) -> None:
        self.assertIn("voicejudge", SPECIALTY_ENGINE_KEYS)
        self.assertIn("voicejudge", REFERENCE_FREE_PLUGINS)
        p = get_plugin("voicejudge")
        self.assertIsNotNone(p)
        self.assertFalse(p.spec.default_enabled)
        self.assertEqual(p.spec.order, 44)
        self.assertEqual(p.spec.score_columns[0].default_sub_weight, 0.0)
        self.assertEqual(len(get_all_plugins(force_reload=True)), 22)

        # Order-invariant pairwise comparison
        ab = pairwise_compare(1.4, 0.6, tie_tau=0.1)
        ba = pairwise_compare(0.6, 1.4, tie_tau=0.1)
        self.assertEqual(ab["winner"], "A")
        self.assertEqual(ba["winner"], "B")
        self.assertAlmostEqual(ab["delta"], -ba["delta"], places=8)
        self.assertEqual(pairwise_compare(1.0, 1.05, tie_tau=0.1)["winner"], "tie")

        # Monotonic linear MOS mapping
        self.assertLess(normalize_voicejudge_to_mos5(-2.0), normalize_voicejudge_to_mos5(0.0))
        self.assertLess(normalize_voicejudge_to_mos5(0.0), normalize_voicejudge_to_mos5(2.0))
        self.assertEqual(normalize_voicejudge_to_mos5(-99.0), 1.0)
        self.assertEqual(normalize_voicejudge_to_mos5(99.0), 5.0)

        # GRPO group votes: sum-to-zero anti-symmetry
        r_graded, st_g = score_group_votes([2.0, 0.5, -0.5], vote_mode="graded", vote_tau=0.8, vote_deadzone=0.1)
        self.assertAlmostEqual(sum(r_graded), 0.0, places=7)
        self.assertGreater(r_graded[0], r_graded[1])
        self.assertGreater(r_graded[1], r_graded[2])
        self.assertEqual(st_g["win"] + st_g["lose"] + st_g["tie"], 3)

        r_bin, st_b = score_group_votes([1.0, 1.02, -0.5], vote_mode="binary", tie_tau=0.1)
        self.assertAlmostEqual(sum(r_bin), 0.0, places=7)
        self.assertEqual(st_b["tie"], 1)

    def test_metric_win6s_and_full_and_plugin_cross_sample(self) -> None:
        metric = _make_fake_metric(mode="win6s")
        rng = np.random.default_rng(42)
        wav_long = (0.15 * rng.standard_normal(16000 * 10)).astype(np.float32)
        wav_short = (0.12 * rng.standard_normal(16000 * 2)).astype(np.float32)

        out_w = metric.evaluate(wav_long, mode="win6s")
        self.assertEqual(out_w["vj_mode"], "win6s")
        self.assertGreaterEqual(out_w["vj_n_windows"], 2)
        self.assertIn("vj_avg5", out_w)
        self.assertIn("_timeline", out_w)
        self.assertEqual(len(out_w["_timeline"]), out_w["vj_n_windows"])

        out_f = metric.evaluate(wav_long, mode="full")
        self.assertEqual(out_f["vj_mode"], "full")
        self.assertEqual(out_f["vj_n_windows"], 1)

        # Plugin run_stage uses acquire_cached_model and populates pairwise Δ + GRPO votes
        plugin = VoiceJudgePlugin()
        a0 = AudioData(path="s.wav", name="Source", waveform_16k=wav_short, waveform_orig=wav_short, orig_sr=16000, duration_sec=2.0, wav16k_path="s.wav", wav48k_path="s.wav")
        a1 = AudioData(path="c.wav", name="Cand1", waveform_16k=wav_long, waveform_orig=wav_long, orig_sr=16000, duration_sec=10.0, wav16k_path="c.wav", wav48k_path="c.wav")
        r0 = SampleEvalResult(name="Source", group="source", path="s.wav", is_source=True)
        r1 = SampleEvalResult(name="Cand1", group="vc", path="c.wav", is_source=False)

        cfg = copy.deepcopy(self.cfg)
        cfg.setdefault("runtime", {})["voicejudge_mode"] = "win6s"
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
            emit=lambda _msg: None,
        )
        with mock.patch("vc_eval.metrics_voicejudge.VoiceJudgeMetric", return_value=metric), mock.patch(
            "vc_eval.runtime_cache.acquire_cached_model"
        ) as m_acq:
            m_acq.return_value.__enter__.return_value = metric
            m_acq.return_value.__exit__.return_value = False
            plugin.run_stage(ctx)

        self.assertTrue(m_acq.called)
        self.assertIn("voicejudge", r0.timelines)
        self.assertIn("vj_group_vote", r1.raw_metrics)
        self.assertIn("vj_delta_vs_ref", r1.raw_metrics)
        self.assertEqual(r1.raw_metrics["vj_ref_label"], "Source")
        self.assertAlmostEqual(r0.raw_metrics["vj_group_vote"] + r1.raw_metrics["vj_group_vote"], 0.0, places=4)

        # Host-RAM offload hook check
        metric.move_to_device("cpu")
        self.assertEqual(metric.device_str, "cpu")

    def test_total_score_isolation_and_solo_fallback(self) -> None:
        base = SampleEvalResult(name="Cand", group="vc", path="c.wav", is_source=False)
        base.raw_metrics = {
            "utmosv2_mos": 3.8,
            "utmosv2_p20": 3.6,
            "distillmos_mos": 3.9,
            "scoreq_mos": 3.7,
            "nisqa_mos": 3.8,
            "dns_ovr": 3.7,
            "dns_sig": 3.9,
            "dns_bak": 4.1,
            "squim_pesq": 3.2,
            "squim_stoi": 0.94,
            "squim_sisdr": 15.0,
        }
        with_vj = copy.deepcopy(base)
        with_vj.raw_metrics.update({
            "vj_avg5": -1.8,
            "vj_naturalness": -2.0,
            "vj_intelligibility": -1.5,
            "vj_expressiveness": -1.8,
            "vj_punctuation_pause": -1.7,
            "vj_in_sentence_pause": -2.0,
        })
        # 1. Under English (or zeroed tonal g1_voicejudge), VoiceJudge has ZERO impact on total score
        cfg_en = copy.deepcopy(self.cfg)
        cfg_en.setdefault("runtime", {})["language"] = "en"
        compute_scores(base, cfg_en)
        compute_scores(with_vj, cfg_en)
        self.assertEqual(base.total_score, with_vj.total_score)
        self.assertEqual(base.dim_scores, with_vj.dim_scores)
        self.assertIsNotNone(with_vj.engine_scores.get("voicejudge"))

        # 2. Under Chinese default 1A config (sub_weights_by_lang_group.tonal.g1_voicejudge == 0.30),
        #    enabling VoiceJudge actively lowers G1 naturalness when its score is low
        cfg_zh = copy.deepcopy(self.cfg)
        cfg_zh.setdefault("runtime", {})["language"] = "zh"
        base_zh = copy.deepcopy(base)
        vj_zh = copy.deepcopy(with_vj)
        compute_scores(base_zh, cfg_zh)
        compute_scores(vj_zh, cfg_zh)
        self.assertLess(vj_zh.dim_scores["naturalness"], base_zh.dim_scores["naturalness"])
        self.assertLess(vj_zh.total_score, base_zh.total_score)

        # 3. Solo VoiceJudge run falls back cleanly to g1 = voicejudge
        solo = SampleEvalResult(name="Solo", group="vc", path="s.wav", is_source=False)
        solo.raw_metrics = {"vj_avg5": 1.6, "vj_naturalness": 1.6}
        compute_scores(solo, self.cfg)
        self.assertAlmostEqual(solo.dim_scores["naturalness"], normalize_voicejudge_to_mos5(1.6), places=4)
        self.assertGreater(solo.total_score, 3.0)

    def test_partial_cache_readiness_check(self) -> None:
        from vc_eval import net_env

        with tempfile.TemporaryDirectory() as tmp:
            cache_root = Path(tmp)
            hf_hub = cache_root / "huggingface" / "hub"
            ssl_snap = hf_hub / VOICEJUDGE_SSL_HF_DIR / "snapshots" / "rev1"
            ssl_snap.mkdir(parents=True)
            (ssl_snap / "config.json").write_text("{}", encoding="utf-8")
            (ssl_snap / "pytorch_model.bin").write_bytes(b"12345")

            # Only 4 of 5 heads present -> MUST be ready=False
            dims = list(VOICEJUDGE_PUBLIC_DIMS)
            for d in dims[:-1]:
                hsnap = hf_hub / VOICEJUDGE_DIM_HF_DIRS[d] / "snapshots" / "rev1"
                hsnap.mkdir(parents=True)
                (hsnap / "config.json").write_text("{}", encoding="utf-8")
                (hsnap / "model.pt").write_bytes(b"12345")

            with mock.patch.object(net_env, "MODELS_CACHE_DIR", cache_root):
                st_partial = {x["key"]: x for x in net_env.inspect_models_status(force_refresh=True)}
                self.assertFalse(st_partial["voicejudge"]["ready"])

                # Add missing 5th head -> ready=True
                last_snap = hf_hub / VOICEJUDGE_DIM_HF_DIRS[dims[-1]] / "snapshots" / "rev1"
                last_snap.mkdir(parents=True)
                (last_snap / "config.json").write_text("{}", encoding="utf-8")
                (last_snap / "model.pt").write_bytes(b"12345")
                st_full = {x["key"]: x for x in net_env.inspect_models_status(force_refresh=True)}
                self.assertTrue(st_full["voicejudge"]["ready"])

    def test_standalone_cli_compare_and_group_votes(self) -> None:
        from scripts.tools import voicejudge_eval as cli

        metric = _make_fake_metric(mode="win6s")
        with tempfile.TemporaryDirectory() as tmp:
            td = Path(tmp)
            rng = np.random.default_rng(7)
            wav_a = td / "a.wav"
            wav_b = td / "b.wav"
            sf.write(str(wav_a), (0.1 * rng.standard_normal(16000 * 2)).astype(np.float32), 16000)
            sf.write(str(wav_b), (0.1 * rng.standard_normal(16000 * 2)).astype(np.float32), 16000)
            out_cmp = td / "cmp.json"
            out_grp = td / "grp.csv"

            with mock.patch.object(cli, "VoiceJudgeMetric", return_value=metric):
                rc1 = cli.main(["--compare", str(wav_a), str(wav_b), "--mode", "full", "--out", str(out_cmp)])
                self.assertEqual(rc1, 0)
                cmp_data = json.loads(out_cmp.read_text(encoding="utf-8"))
                self.assertEqual(cmp_data["mode"], "full")
                self.assertIn("avg5", cmp_data["comparisons"])

                rc2 = cli.main([str(wav_a), str(wav_b), "--group-votes", "--out", str(out_grp)])
                self.assertEqual(rc2, 0)
                csv_txt = out_grp.read_text(encoding="utf-8-sig")
                self.assertIn("vj_group_vote", csv_txt)

    def test_i18n_parity_and_torchless_export_static(self) -> None:
        from vc_eval.i18n import (
            ENGINE_EN_META,
            ENGINE_JA_META,
            ENGINE_KO_META,
            SCORE_COL_META,
            TRANSLATIONS,
        )

        new_keys = (
            "diag.meta_voicejudge",
            "stage.tip_voicejudge",
            "cmp.vj_mode_label",
            "cmp.vj_mode_win6s",
            "cmp.vj_mode_full",
        )
        for lang in ("en", "zh", "ja", "ko"):
            for k in new_keys:
                self.assertIn(k, TRANSLATIONS[lang], f"Missing {k} in {lang}")
        for tbl in (ENGINE_EN_META, ENGINE_JA_META, ENGINE_KO_META):
            self.assertIn("voicejudge", tbl)
        for lang in ("en", "ja", "ko"):
            self.assertIn("voicejudge", SCORE_COL_META[lang])

        # Verify importing plugin & metric stays torchless (for --export-static)
        proc = subprocess.run(
            [
                sys.executable,
                "-c",
                "import sys; import vc_eval.engines.p22_voicejudge; assert 'torch' not in sys.modules, 'torch leaked!'",
            ],
            cwd=str(ROOT),
            capture_output=True,
            text=True,
            timeout=15,
        )
        self.assertEqual(proc.returncode, 0, proc.stderr)


if __name__ == "__main__":
    unittest.main()
