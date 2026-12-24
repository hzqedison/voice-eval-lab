"""Offline deterministic 12-archetype controlled rank-regression audit (distinct from real-human blind studies)."""

from __future__ import annotations

import copy
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

import yaml

from .scoring import SampleEvalResult, compute_scores

ROOT_DIR = Path(__file__).resolve().parent.parent


def _load_default_cfg() -> dict:
    cfg_path = ROOT_DIR / "config.yaml"
    if cfg_path.is_file():
        with open(cfg_path, "r", encoding="utf-8") as f:
            loaded = yaml.safe_load(f) or {}
            if isinstance(loaded, dict):
                return loaded
    return {
        "runtime": {"content_type": "speech", "language": "zh"},
        "weights": {"naturalness": 0.30, "acoustic": 0.30, "intelligibility": 0.20, "stability": 0.20},
        "sub_weights": {
            "g1_utmos": 0.32, "g1_scoreq": 0.24, "g1_distillmos": 0.10, "g1_singmos": 0.42,
            "g2_nisqa": 0.40, "g2_dnsmos": 0.35, "g2_squim": 0.25, "g2_dnsmos_pro": 0.12,
            "g3_qwen3_asr": 1.0, "g3_asr": 1.0,
            "g4_campp": 0.30, "g4_redimnet2": 0.25, "g4_emotion": 0.15, "g4_prosody": 0.15, "g4_sing_pitch": 0.40,
        },
        "deid_gate": {
            "enabled": True, "mode": "standard",
            "campp_mild": 0.58, "campp_severe": 0.72, "campp_joint_min": 0.48,
            "wavlm_mild": 0.78, "wavlm_severe": 0.86,
            "redimnet2_mild": 0.55, "redimnet2_severe": 0.70,
            "mild_cap": 3.30, "severe_cap": 2.60,
        },
        "penalties": {"enabled": True, "g1_max_pen": 1.25, "g2_max_pen": 1.25, "g4_max_pen": 0.90},
        "rank_alignment": {
            "enabled": True,
            "outlier_dampen_threshold": 0.85,
            "outlier_peer_spread": 0.45,
            "outlier_weight_scale": 0.35,
            "coincidence_max_penalty": 0.35,
        },
    }


def _make_base_sample(
    name: str,
    *,
    is_source: bool = False,
    dsp_overrides: Optional[Dict[str, Any]] = None,
    raw_overrides: Optional[Dict[str, Any]] = None,
) -> SampleEvalResult:
    dsp = {
        "orig_sr": 48000,
        "duration_sec": 6.0,
        "rms_db": -22.0,
        "active_rms_db": -21.0,
        "peak_db": -3.2,
        "clip_pct": 0.0,
        "noise_floor_db": -68.0,
        "effective_bw98_hz": 7400.0,
        "mid_hnr_db": 2.1,
        "mid_hnr_p20_db": 1.1,
        "wet_smear_pct": 6.0,
        "wet_smear_sec": 0.1,
        "band_low_60_300_pct": 32.0,
        "band_mid_300_3k_pct": 54.0,
        "band_high_3k_7k5_pct": 14.0,
        "f0_median_hz": 185.0,
        "metallic_harshness_index": 12.0,
        "vocoder_buzz_index": 10.0,
        "chunk_pumping_index": 8.0,
        "pitch_glitch_count": 0,
        "pitch_glitch_pct": 0.0,
        "formant_issue": "none",
        "chunk_click_count": 0,
        "edge_flags": [],
    }
    raw = {
        "utmosv2_mos": 4.10,
        "utmosv2_p20": 3.92,
        "utmosv2_min": 3.72,
        "scoreq_mos": 4.05,
        "scoreq_p20": 3.88,
        "scoreq_min": 3.68,
        "distillmos_mos": 4.08,
        "distillmos_p20": 3.90,
        "distillmos_min": 3.70,
        "nisqa_col": 4.35,
        "nisqa_dis": 4.55,
        "nisqa_noi": 4.45,
        "nisqa_mos": 4.40,
        "dns_sig": 3.95,
        "dns_bak": 4.28,
        "dns_ovr": 3.85,
        "dnsmos_pro_mos": 4.15,
        "dnsmos_pro_var": 0.14,
        "squim_pesq": 3.65,
        "squim_stoi": 0.975,
        "squim_sisdr": 22.0,
        "qwen3_asr_err": 0.01,
        "asr_cer": 0.01,
        "src_speaker_sim": None if is_source else 0.14,
        "redimnet2_src_sim": None if is_source else 0.16,
        "tgt_speaker_sim": None if is_source else 0.84,
        "redimnet2_tgt_sim": None if is_source else 0.82,
        "timbre_consistency_mean": 0.91,
        "timbre_consistency_min": 0.85,
        "redimnet2_consistency_mean": 0.89,
        "prosody_f0_corr": None if is_source else 0.84,
        "prosody_energy_corr": None if is_source else 0.88,
        "emotion_src_sim": None if is_source else 0.85,
        "emotion_consistency": 0.87,
    }
    if dsp_overrides:
        dsp.update(dsp_overrides)
    if raw_overrides:
        raw.update(raw_overrides)
    return SampleEvalResult(
        name=name,
        path=f"{name}.wav",
        is_source=is_source,
        dsp=dsp,
        raw_metrics=raw,
        asr_text="这是一个用于感知排序一致性校验的离线样本",
        asr_diff=[],
    )


def _build_archetype_cases(base_cfg: dict) -> List[Dict[str, Any]]:
    src_ref = _make_base_sample("SourceReference", is_source=True)
    compute_scores(src_ref, base_cfg)

    sing_cfg = copy.deepcopy(base_cfg)
    sing_cfg.setdefault("runtime", {})["content_type"] = "singing"

    specs: List[Tuple[str, str, str, dict, SampleEvalResult, SampleEvalResult, str]] = [
        (
            "archetype_01_muffled_vc",
            "Clean vs Muffled Narrowband VC",
            "spectral_bandwidth",
            base_cfg,
            _make_base_sample(
                "CleanWidebandVC",
                dsp_overrides={"effective_bw98_hz": 7600.0, "mid_hnr_db": 2.1, "band_low_60_300_pct": 34.0},
                raw_overrides={"utmosv2_mos": 3.35, "utmosv2_p20": 3.10, "utmosv2_min": 2.95, "nisqa_mos": 4.45, "dns_bak": 4.10},
            ),
            _make_base_sample(
                "MuffledNarrowbandVC",
                dsp_overrides={"effective_bw98_hz": 3500.0, "mid_hnr_db": -1.15, "band_low_60_300_pct": 71.0},
                raw_overrides={"utmosv2_mos": 2.65, "utmosv2_p20": 2.05, "utmosv2_min": 1.80, "nisqa_mos": 4.78, "dns_bak": 4.22, "auth_real_prob": 1.0},
            ),
            "bw_pen + mud_pen + boom_pen prevent narrowband noise-gated VC from outscoring clean wideband",
        ),
        (
            "archetype_02_1s_burst_glitch",
            "Clean vs 1s Severe Click/Burst Glitch",
            "peak_end_salience",
            base_cfg,
            _make_base_sample(
                "CleanSteadyVC",
                raw_overrides={"utmosv2_mos": 4.15, "utmosv2_p20": 3.96, "utmosv2_min": 3.78, "scoreq_mos": 4.10, "scoreq_p20": 3.92},
            ),
            _make_base_sample(
                "Glitch1sBurstVC",
                dsp_overrides={"chunk_click_count": 5, "chunk_pumping_index": 36.0},
                raw_overrides={"utmosv2_mos": 4.05, "utmosv2_p20": 1.98, "utmosv2_min": 1.25, "scoreq_mos": 4.02, "scoreq_p20": 2.12, "scoreq_min": 1.45},
            ),
            "Worst-window salience + coincidence guard catches brief 1s ear-grating burst inside clean utterance",
        ),
        (
            "archetype_03_deid_passthrough",
            "Real VC vs Unshifted Passthrough (De-ID Gate)",
            "speaker_anonymization",
            base_cfg,
            _make_base_sample(
                "RealConvertedVC",
                raw_overrides={"utmosv2_mos": 4.05, "src_speaker_sim": 0.14, "redimnet2_src_sim": 0.16},
            ),
            _make_base_sample(
                "UnshiftedPassthrough",
                raw_overrides={"utmosv2_mos": 4.75, "utmosv2_p20": 4.65, "utmosv2_min": 4.50, "nisqa_mos": 4.85, "src_speaker_sim": 0.86, "redimnet2_src_sim": 0.84},
            ),
            "De-ID G2 hard cap (<=2.60) prevents passthrough cheating from beating real VC",
        ),
        (
            "archetype_04_quieter_clean_vs_louder_clipped",
            "Quieter Clean vs Louder Clipped/Distorted",
            "loudness_clipping",
            base_cfg,
            _make_base_sample(
                "QuieterCleanVC",
                dsp_overrides={"rms_db": -26.5, "active_rms_db": -25.5, "peak_db": -3.5, "clip_pct": 0.0},
                raw_overrides={"utmosv2_mos": 4.05, "utmosv2_p20": 3.88, "utmosv2_min": 3.70, "dns_bak": 4.25},
            ),
            _make_base_sample(
                "LouderClippedVC",
                dsp_overrides={"rms_db": -11.5, "active_rms_db": -10.8, "peak_db": -0.05, "clip_pct": 2.2, "metallic_harshness_index": 54.0},
                raw_overrides={"utmosv2_mos": 3.85, "utmosv2_p20": 2.02, "utmosv2_min": 1.45, "scoreq_p20": 2.25, "dns_bak": 3.25},
            ),
            "Peak limiter/clipping + coincidence guard prevents loudness bias over clipped distortion",
        ),
        (
            "archetype_05_expressive_vs_monotone_f0",
            "Expressive Prosody vs Flat Monotone F0",
            "prosody_emotion",
            base_cfg,
            _make_base_sample(
                "ExpressiveProsodyVC",
                raw_overrides={"prosody_f0_corr": 0.88, "prosody_energy_corr": 0.90, "emotion_src_sim": 0.86, "emotion_consistency": 0.88},
            ),
            _make_base_sample(
                "FlatMonotoneVC",
                raw_overrides={"prosody_f0_corr": 0.25, "prosody_energy_corr": 0.42, "emotion_src_sim": 0.35, "emotion_consistency": 0.40},
            ),
            "f0_pen + G4 prosody/emotion fidelity penalize robotic monotone F0 contour",
        ),
        (
            "archetype_06_metallic_comb_harshness",
            "Clean vs Metallic Comb-Filter Harshness",
            "vocoder_artifacts",
            base_cfg,
            _make_base_sample(
                "CleanHarmonicVC",
                dsp_overrides={"metallic_harshness_index": 12.0},
            ),
            _make_base_sample(
                "MetallicCombVC",
                dsp_overrides={"metallic_harshness_index": 76.0},
                raw_overrides={"utmosv2_mos": 3.75, "utmosv2_p20": 2.05, "utmosv2_min": 1.55, "scoreq_mos": 3.70, "scoreq_p20": 2.15},
            ),
            "metal_pen + neural-tail coincidence guard suppress comb-filter metallic harshness",
        ),
        (
            "archetype_07_vocoder_buzz",
            "Clean vs Vocoder Buzz/Robotic",
            "vocoder_buzz",
            base_cfg,
            _make_base_sample(
                "NaturalVocoderVC",
                dsp_overrides={"vocoder_buzz_index": 10.0},
            ),
            _make_base_sample(
                "RoboticBuzzVC",
                dsp_overrides={"vocoder_buzz_index": 72.0},
                raw_overrides={"utmosv2_mos": 3.70, "utmosv2_p20": 2.05, "utmosv2_min": 1.50, "scoreq_mos": 3.65, "scoreq_p20": 2.20},
            ),
            "Vocoder buzz veto + coincidence guard down-rank robotic phase buzz",
        ),
        (
            "archetype_08_word_swallowing_cer",
            "Clean vs Heavy Word-Swallowing CER",
            "intelligibility_asr",
            base_cfg,
            _make_base_sample(
                "CrispArticulationVC",
                raw_overrides={"qwen3_asr_err": 0.01, "asr_cer": 0.01, "squim_stoi": 0.975},
            ),
            _make_base_sample(
                "SwallowedWordsVC",
                raw_overrides={"qwen3_asr_err": 0.42, "asr_cer": 0.42, "squim_stoi": 0.72},
            ),
            "Exponential CER curve + high_err G3 cap strongly separate crisp vs swallowed speech",
        ),
        (
            "archetype_09_cross_gender_formant",
            "Clean vs Cross-Gender Formant Mismatch",
            "formant_pitch_coherence",
            base_cfg,
            _make_base_sample(
                "MatchedFormantVC",
                dsp_overrides={"formant_issue": "none", "f0_median_hz": 215.0, "pitch_glitch_count": 0, "pitch_glitch_pct": 0.0},
            ),
            _make_base_sample(
                "FormantMismatchVC",
                dsp_overrides={"formant_issue": "pitch_only_shift", "f0_median_hz": 240.0, "formant_f0_mismatch": -0.24, "pitch_glitch_count": 5, "pitch_glitch_pct": 4.2},
                raw_overrides={"utmosv2_mos": 3.85, "utmosv2_p20": 2.10, "utmosv2_min": 1.65},
            ),
            "formant_pen + pitch_break_pen + coincidence guard catch unshifted chipmunk/octave breaks",
        ),
        (
            "archetype_10_singing_in_key_vs_off_key",
            "Singing In-Key vs Off-Key",
            "singing_intonation",
            sing_cfg,
            _make_base_sample(
                "InKeySingingVC",
                raw_overrides={"singmos_mos": 4.35, "singmos_p20": 4.15, "singmos_min": 3.90, "sing_rpa_50c": 94.0, "sing_f0_rmse_st": 0.22, "sing_break_pct": 0.4},
            ),
            _make_base_sample(
                "OffKeySingingVC",
                raw_overrides={"singmos_mos": 3.85, "singmos_p20": 3.10, "singmos_min": 2.45, "sing_rpa_50c": 44.0, "sing_f0_rmse_st": 2.75, "sing_break_pct": 8.2},
            ),
            "Singing pitch alignment + SingMOS-Pro + sing_pen enforce strict in-key > off-key ranking",
        ),
        (
            "archetype_11_noisy_keyboard_bleed",
            "Clean vs Noisy/Keyboard Bleed",
            "noise_bleed",
            base_cfg,
            _make_base_sample(
                "CleanStudioVC",
                dsp_overrides={"chunk_click_count": 0},
                raw_overrides={"dns_bak": 4.35, "nisqa_noi": 4.55, "squim_sisdr": 23.0},
            ),
            _make_base_sample(
                "KeyboardBleedVC",
                dsp_overrides={"chunk_click_count": 5},
                raw_overrides={"dns_bak": 2.55, "dns_sig": 3.45, "nisqa_noi": 2.45, "squim_sisdr": 7.5, "utmosv2_mos": 3.75, "utmosv2_p20": 2.00, "utmosv2_min": 1.45},
            ),
            "bak_pen + click_pen + coincidence guard penalize background keyboard bleed",
        ),
        (
            "archetype_12_single_engine_outlier",
            "Single-Engine Outlier Hallucination Resilience",
            "robust_consensus",
            base_cfg,
            _make_base_sample(
                "ConsensusGood_OneHallucination",
                raw_overrides={
                    "utmosv2_mos": 4.40, "utmosv2_p20": 4.25, "utmosv2_min": 4.10,
                    "distillmos_mos": 4.35, "distillmos_p20": 4.20, "distillmos_min": 4.05,
                    "scoreq_mos": 1.25, "scoreq_p20": 1.20, "scoreq_min": 1.15,
                    "nisqa_mos": 4.30, "dns_bak": 4.20, "squim_pesq": 3.70,
                    "qwen3_asr_err": 0.01, "asr_cer": 0.01,
                },
            ),
            _make_base_sample(
                "MediocreConsensusVC",
                raw_overrides={
                    "utmosv2_mos": 3.72, "utmosv2_p20": 3.58, "utmosv2_min": 3.45,
                    "distillmos_mos": 3.68, "distillmos_p20": 3.55, "distillmos_min": 3.40,
                    "scoreq_mos": 3.74, "scoreq_p20": 3.60, "scoreq_min": 3.48,
                    "nisqa_mos": 4.05, "dns_bak": 3.95, "squim_pesq": 3.45,
                    "qwen3_asr_err": 0.03, "asr_cer": 0.03,
                },
            ),
            "Robust Consensus Fusion dampens single-engine hallucination (scoreq=1.24) when peers cluster at ~4.34",
        ),
    ]

    cases: List[Dict[str, Any]] = []
    for idx, (cid, cname, cat, case_cfg, better, worse, rationale) in enumerate(specs, 1):
        compute_scores(better, case_cfg, source_ref=src_ref)
        compute_scores(worse, case_cfg, source_ref=src_ref)
        margin = round(float(better.total_score - worse.total_score), 4)
        passed = bool(better.total_score > worse.total_score)
        cases.append({
            "index": idx,
            "id": cid,
            "name": cname,
            "category": cat,
            "better_name": better.name,
            "worse_name": worse.name,
            "expected_winner": better.name,
            "actual_winner": better.name if passed else worse.name,
            "better_score": better.total_score,
            "worse_score": worse.total_score,
            "margin": margin,
            "better_grade": better.grade,
            "worse_grade": worse.grade,
            "passed": passed,
            "rationale": rationale,
            "better_rank_diagnostics": dict(better.raw_metrics.get("rank_diagnostics") or {}),
            "worse_rank_diagnostics": dict(worse.raw_metrics.get("rank_diagnostics") or {}),
        })
    return cases


def run_perceptual_rank_audit(cfg: Optional[dict] = None) -> Dict[str, Any]:
    """Run the 100% offline deterministic 12-archetype perceptual rank-consistency benchmark."""
    eff_cfg = copy.deepcopy(cfg) if isinstance(cfg, dict) else _load_default_cfg()
    cases_a = _build_archetype_cases(eff_cfg)
    cases_b = _build_archetype_cases(eff_cfg)

    max_drift = 0.0
    for ca, cb in zip(cases_a, cases_b):
        max_drift = max(
            max_drift,
            abs(float(ca["better_score"]) - float(cb["better_score"])),
            abs(float(ca["worse_score"]) - float(cb["worse_score"])),
        )

    total = len(cases_a)
    passed_cnt = sum(1 for c in cases_a if c["passed"])
    failed_cnt = total - passed_cnt
    # Pairwise Kendall tau across benchmark pairs: (concordant - discordant) / total
    kendall_tau = round((passed_cnt - failed_cnt) / max(1, total), 4)
    pairwise_pct = round(passed_cnt / max(1, total) * 100.0, 2)
    ok = bool(passed_cnt == total and max_drift == 0.0)

    return {
        "ok": ok,
        "evidence_scope": "controlled_rank_regression",
        "passed": passed_cnt,
        "total": total,
        "kendall_tau": kendall_tau,
        "pairwise_agreement_pct": pairwise_pct,
        "repeatability_drift": round(max_drift, 4),
        "cases": cases_a,
    }
