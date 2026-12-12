"""Regenerate sanitized EN & ZH desktop screenshots in `docs/images/` for GitHub READMEs.

Always run with native Qt platform plugin (NEVER `QT_QPA_PLATFORM=offscreen`, which lacks CJK fonts):
    $env:VC_EVAL_NO_SPLASH='1'; .venv/Scripts/python scripts/tools/refresh_readme_screenshots.py
"""

from __future__ import annotations

import copy
import os
import sys
import tempfile
import wave
from pathlib import Path
from typing import Any, Dict, List
from unittest import mock

import numpy as np
import yaml

ROOT_DIR = Path(__file__).resolve().parents[2]
if str(ROOT_DIR) not in sys.path:
    sys.path.insert(0, str(ROOT_DIR))

os.environ["VC_EVAL_NO_SPLASH"] = "1"
if os.environ.get("QT_QPA_PLATFORM") == "offscreen":
    os.environ.pop("QT_QPA_PLATFORM", None)

from PySide6.QtCore import Qt, QTimer, QUrl  # noqa: E402
from PySide6.QtGui import QColor  # noqa: E402
from PySide6.QtWidgets import QApplication, QPushButton, QTableWidgetItem  # noqa: E402

import gui_app as gui_mod  # noqa: E402
from vc_eval.audio_io import AudioData  # noqa: E402
from vc_eval.engines import get_all_plugins, get_default_engines_for_language  # noqa: E402
from vc_eval.gui import tab_env as tab_env_mod  # noqa: E402
from vc_eval.gui.battle_card import render_comparison_card_pixmap  # noqa: E402
from vc_eval.gui.styles import apply_app_theme  # noqa: E402
from vc_eval.i18n import set_ui_language, tr  # noqa: E402
from vc_eval.net_env import inspect_models_status as _real_inspect  # noqa: E402
from vc_eval.scoring import SampleEvalResult, compute_scores  # noqa: E402


def _write_pcm16_wav(path: Path, samples: np.ndarray, sr: int = 16000) -> None:
    arr = np.clip(samples, -0.99, 0.99)
    pcm = (arr * 32767.0).astype("<i2")
    with wave.open(str(path), "wb") as wf:
        wf.setnchannels(1)
        wf.setsampwidth(2)
        wf.setframerate(sr)
        wf.writeframes(pcm.tobytes())


def _synthesize_showcase_audio(tmp_dir: Path) -> Dict[str, Path]:
    """Create 100% synthetic speech-like formants (full-band vs muffled baseline) for screenshots."""
    sr = 16000
    dur = 16.0
    t = np.linspace(0.0, dur, int(sr * dur), endpoint=False, dtype=np.float32)

    # Syllabic amplitude envelope with realistic breaths/pauses
    syll = np.maximum(0.0, np.sin(2 * np.pi * 2.2 * t)) ** 0.7
    phrase = ((t % 4.0) < 3.45).astype(np.float32)
    env = syll * phrase

    # Rich harmonic series up to ~7.3 kHz (clean speech)
    clean_harm = np.zeros_like(t)
    f0 = 175.0 + 28.0 * np.sin(2 * np.pi * 0.45 * t)
    for k in range(1, 38):
        amp = 1.0 / (k ** 0.92)
        clean_harm += amp * np.sin(2 * np.pi * k * np.cumsum(f0) / sr)
    clean_harm = (clean_harm / max(1e-6, float(np.max(np.abs(clean_harm))))) * 0.55

    rng = np.random.default_rng(42)
    src_sig = env * clean_harm + rng.normal(0.0, 0.0015, size=len(t)).astype(np.float32)
    cand_sig = env * (0.95 * clean_harm) + rng.normal(0.0, 0.0020, size=len(t)).astype(np.float32)

    # Muffled low-pass vocoder baseline (<3.5 kHz) with muddy 160-260Hz buildup + hiss floor
    muf_harm = np.zeros_like(t)
    for k in range(1, 17):
        weight = 1.35 if k <= 3 else (0.55 / (k ** 1.15))
        muf_harm += weight * np.sin(2 * np.pi * k * (145.0 + 6.0 * np.sin(2 * np.pi * 0.25 * t)) * t)
    muf_harm = (muf_harm / max(1e-6, float(np.max(np.abs(muf_harm))))) * 0.62
    base_sig = env * muf_harm + rng.normal(0.0, 0.014, size=len(t)).astype(np.float32)

    tgt_sig = env * (0.85 * clean_harm) + rng.normal(0.0, 0.0018, size=len(t)).astype(np.float32)

    paths = {
        "source": tmp_dir / "source_reference.wav",
        "cand": tmp_dir / "candidate_v2_4.wav",
        "base": tmp_dir / "baseline_v2_1.wav",
        "target": tmp_dir / "target_voice_ref.wav",
    }
    _write_pcm16_wav(paths["source"], src_sig, sr)
    _write_pcm16_wav(paths["cand"], cand_sig, sr)
    _write_pcm16_wav(paths["base"], base_sig, sr)
    _write_pcm16_wav(paths["target"], tgt_sig, sr)
    return paths


def _sanitized_hw_summary() -> Dict[str, str]:
    return {
        "os": "Windows 11",
        "python": "3.12.8",
        "torch": "2.6.0+cu124",
        "accel_label": "NVIDIA GeForce RTX 3060 Ti (8.0 GB CUDA)",
        "cache_root": r"<VoiceEvalLab>\models_cache",
        "hf_endpoint": "https://huggingface.co (auto)",
    }


def _sanitized_model_statuses() -> List[Dict[str, Any]]:
    sizes = {
        "utmos": 1561.2,
        "singmos": 1211.2,
        "nisqa": 1.0,
        "distillmos": 0.0,
        "nisqa_tts": 1.2,
        "audiobox": 792.5,
        "authenticity": 360.8,
        "scoreq": 720.9,
        "dnsmos": 1.1,
        "dnsmos_pro": 26.8,
        "squim": 28.2,
        "asr": 952.7,
        "whisper": 1852.7,
        "speech_bert": 378.4,
        "speaker": 27.5,
        "wavlm_sv": 378.4,
        "redimnet2": 62.4,
        "qwen3_asr": 1536.0,
        "aasist3": 84.5,
        "emotion": 1069.3,
        "sing_pitch": 0.0,
    }
    raw = _real_inspect()
    out: List[Dict[str, Any]] = []
    for item in raw:
        key = item["key"]
        p = str(item.get("path") or "")
        if key in ("distillmos", "sing_pitch"):
            clean_p = "built-in deterministic engine"
        elif key == "authenticity":
            clean_p = r"<VoiceEvalLab>\models_cache\huggingface\hub\models--MelodyMachine--Deepfake-audio-detection-V2"
        elif key in ("wavlm_sv", "speech_bert"):
            clean_p = r"<VoiceEvalLab>\models_cache\huggingface\hub\models--microsoft--wavlm-base-plus-sv"
        elif "models_cache" in p:
            rel = p.split("models_cache", 1)[1].lstrip("\\/")
            clean_p = str(Path("<VoiceEvalLab>") / "models_cache" / rel)
        else:
            clean_p = rf"<VoiceEvalLab>\models_cache\{key}"
        out.append({
            **item,
            "ready": True,
            "size_mb": sizes.get(key, max(12.0, float(item.get("size_mb") or 42.0))),
            "path": clean_p,
        })
    return out


def _sanitized_manifest() -> Dict[str, Dict[str, Any]]:
    vers = {
        "utmos": "506474f2",
        "singmos": "e890d305",
        "nisqa": "b1f74030",
        "distillmos": "distillmos v7",
        "nisqa_tts": "b1f74030",
        "audiobox": "9b1dd8e5",
        "authenticity": "de3cde5a",
        "scoreq": "8e1e8458",
        "dnsmos": "82f1b17e",
        "dnsmos_pro": "sha:04b280a2",
        "squim": "torchaudio 2.6.0",
        "asr": "v2.0.9",
        "whisper": "973afd24",
        "speech_bert": "feb593a6",
        "speaker": "v2.0.2",
        "wavlm_sv": "feb593a6",
        "redimnet2": "a4c19e02",
        "qwen3_asr": "c72e1140",
        "aasist3": "d91b5f08",
        "emotion": "master",
        "sing_pitch": "built-in DSP",
    }
    out: Dict[str, Dict[str, Any]] = {}
    for p in get_all_plugins():
        s = p.spec
        out[s.key] = {
            "name": s.name,
            "ready": True,
            "local_version": vers.get(s.key, "v1.0.0"),
            "source_type": s.source_type,
            "repo_id": s.repo_id or "torchaudio",
            "language_badge": s.language_badge,
            "size_mb": 100.0,
        }
    return out


def _build_showcase_results(audio_paths: Dict[str, Path], cfg: dict, ui_lang: str) -> List[SampleEvalResult]:
    is_zh = ui_lang == "zh"
    src_name = "原声基准" if is_zh else "Source Ref"
    cand_name = "候选方案 v2.4" if is_zh else "Candidate v2.4"
    base_name = "基线方案 v2.1" if is_zh else "Baseline v2.1"

    r_src = SampleEvalResult(
        name=src_name,
        path=str(audio_paths["source"]),
        is_source=True,
        dsp={
            "duration_sec": 16.0,
            "active_rms_db": -21.4,
            "noise_floor_db": -78.2,
            "effective_bw98_hz": 7420,
            "mid_hnr_db": 3.4,
            "wet_smear_pct": 1.2,
            "wet_smear_sec": 0.14,
            "f0_dynamic_std_st": 4.92,
            "band_low_60_300_pct": 38.4,
            "band_mid_300_3k_pct": 51.2,
            "band_high_3k_7k5_pct": 10.4,
            "band_air_7k5_16k_pct": 2.4,
        },
        raw_metrics={
            "utmosv2_mos": 4.46, "utmosv2_p20": 4.35, "utmosv2_min": 4.21,
            "distillmos_mos": 4.52, "distillmos_p20": 4.41, "distillmos_min": 4.28,
            "nisqa_mos": 4.62, "nisqa_tts_mos": 4.55,
            "aes_pq": 7.6, "aes_ce": 7.1,
            "scoreq_mos": 4.42, "scoreq_p20": 4.30,
            "auth_real_prob": 0.96, "auth_real_p20": 0.93, "auth_real_min": 0.89,
            "dnsmos_sig": 4.02, "dnsmos_bak": 4.24, "dnsmos_pro_mos": 4.48,
            "squim_pesq": 3.92, "squim_stoi": 0.97, "squim_sisdr": 21.5,
            "speech_bert_f1": 0.98,
            "timbre_consistency_mean": 0.93, "timbre_consistency_min": 0.89,
            "wavlm_consistency_mean": 0.96, "wavlm_consistency_min": 0.93,
            "emotion_label": "愉悦/happy", "emotion_consistency": 0.91,
        },
        asr_text="欢迎使用 Voice Eval Lab 自进化多引擎语音评测实验室，全面对齐人耳真实听感。" if is_zh else "Welcome to Voice Eval Lab self-evolving multi-engine studio aligned with human ears.",
        timelines={
            "utmos": [{"start": 0.0, "end": 4.0, "score": 4.48}, {"start": 4.0, "end": 8.0, "score": 4.52}, {"start": 8.0, "end": 12.0, "score": 4.41}, {"start": 12.0, "end": 16.0, "score": 4.43}],
            "clarity": [{"start": float(k) * 0.5, "end": float(k + 1) * 0.5, "score": 4.35, "mid_hnr": 3.2, "smear_pct": 0.0} for k in range(32)],
            "timbre": [{"start": 0.0, "end": 4.0, "sim": 0.95}, {"start": 4.0, "end": 8.0, "sim": 0.94}, {"start": 8.0, "end": 12.0, "sim": 0.93}, {"start": 12.0, "end": 16.0, "sim": 0.94}],
        },
    )

    r_cand = SampleEvalResult(
        name=cand_name,
        path=str(audio_paths["cand"]),
        is_source=False,
        dsp={
            "duration_sec": 16.0,
            "active_rms_db": -22.1,
            "noise_floor_db": -76.5,
            "effective_bw98_hz": 6840,
            "mid_hnr_db": 2.35,
            "wet_smear_pct": 2.4,
            "wet_smear_sec": 0.28,
            "f0_dynamic_std_st": 4.68,
            "band_low_60_300_pct": 42.1,
            "band_mid_300_3k_pct": 48.6,
            "band_high_3k_7k5_pct": 9.3,
            "band_air_7k5_16k_pct": 1.85,
        },
        raw_metrics={
            "utmosv2_mos": 4.24, "utmosv2_p20": 4.10, "utmosv2_min": 3.96,
            "distillmos_mos": 4.31, "distillmos_p20": 4.18, "distillmos_min": 4.02,
            "nisqa_mos": 4.42, "nisqa_tts_mos": 4.34,
            "aes_pq": 7.1, "aes_ce": 6.6,
            "scoreq_mos": 4.18, "scoreq_p20": 4.02,
            "auth_real_prob": 0.89, "auth_real_p20": 0.82, "auth_real_min": 0.76,
            "dnsmos_sig": 3.88, "dnsmos_bak": 4.16, "dnsmos_pro_mos": 4.26,
            "squim_pesq": 3.74, "squim_stoi": 0.95, "squim_sisdr": 18.6,
            "speech_bert_f1": 0.92,
            "asr_cer": 0.0,
            "timbre_consistency_mean": 0.90, "timbre_consistency_min": 0.86,
            "src_speaker_sim": 0.184, "tgt_speaker_sim": 0.79,
            "wavlm_consistency_mean": 0.93, "wavlm_consistency_min": 0.89,
            "wavlm_src_sim": 0.56, "wavlm_tgt_sim": 0.88,
            "prosody_f0_corr": 0.876, "prosody_energy_corr": 0.84,
            "emotion_label": "愉悦/happy", "emotion_src_sim": 0.892,
        },
        asr_text="欢迎使用 Voice Eval Lab 自进化多引擎语音评测实验室，全面对齐人耳真实听感。" if is_zh else "Welcome to Voice Eval Lab self-evolving multi-engine studio aligned with human ears.",
        timelines={
            "utmos": [{"start": 0.0, "end": 4.0, "score": 4.22}, {"start": 4.0, "end": 8.0, "score": 4.31}, {"start": 8.0, "end": 12.0, "score": 4.18}, {"start": 12.0, "end": 16.0, "score": 4.25}],
            "clarity": [{"start": float(k) * 0.5, "end": float(k + 1) * 0.5, "score": 4.1, "mid_hnr": 2.3, "smear_pct": 0.0} for k in range(32)],
            "timbre": [{"start": 0.0, "end": 4.0, "sim": 0.91}, {"start": 4.0, "end": 8.0, "sim": 0.92}, {"start": 8.0, "end": 12.0, "sim": 0.89}, {"start": 12.0, "end": 16.0, "sim": 0.90}],
        },
    )

    cl_base = []
    for k in range(32):
        st = k * 0.5
        if k in (4, 5, 10, 11, 12, 13, 22, 23, 24, 28, 29):
            cl_base.append({"start": st, "end": st + 0.5, "score": 1.35, "mid_hnr": -3.8, "smear_pct": 48.0})
        elif k in (16, 18):
            cl_base.append({"start": st, "end": st + 0.5, "score": 1.85, "mid_hnr": -2.4, "smear_pct": 30.0})
        else:
            cl_base.append({"start": st, "end": st + 0.5, "score": 3.45, "mid_hnr": 0.6, "smear_pct": 4.0})

    r_base = SampleEvalResult(
        name=base_name,
        path=str(audio_paths["base"]),
        is_source=False,
        dsp={
            "duration_sec": 16.0,
            "active_rms_db": -16.8,
            "noise_floor_db": -51.4,
            "effective_bw98_hz": 3680,
            "mid_hnr_db": -0.76,
            "muddy_voiced_pct": 36.2,
            "wet_smear_pct": 14.8,
            "wet_smear_sec": 1.42,
            "f0_dynamic_std_st": 2.41,
            "band_low_60_300_pct": 66.8,
            "band_mid_300_3k_pct": 29.4,
            "band_high_3k_7k5_pct": 3.8,
            "band_air_7k5_16k_pct": 0.03,
        },
        raw_metrics={
            "utmosv2_mos": 3.12, "utmosv2_p20": 2.05, "utmosv2_min": 1.82,
            "distillmos_mos": 3.04, "distillmos_p20": 2.18, "distillmos_min": 1.90,
            "nisqa_mos": 3.68, "nisqa_tts_mos": 3.42,
            "aes_pq": 5.6, "aes_ce": 5.1,
            "scoreq_mos": 3.24, "scoreq_p20": 2.48,
            "auth_real_prob": 0.34, "auth_real_p20": 0.19, "auth_real_min": 0.14,
            "dnsmos_sig": 3.44, "dnsmos_bak": 3.92, "dnsmos_pro_mos": 3.22,
            "squim_pesq": 2.95, "squim_stoi": 0.87, "squim_sisdr": 13.2,
            "speech_bert_f1": 0.79,
            "asr_cer": 0.068, "asr_ref_mode": "source_asr",
            "timbre_consistency_mean": 0.78, "timbre_consistency_min": 0.64,
            "src_speaker_sim": 0.362, "tgt_speaker_sim": 0.44,
            "wavlm_consistency_mean": 0.83, "wavlm_consistency_min": 0.74,
            "wavlm_src_sim": 0.73, "wavlm_tgt_sim": 0.61,
            "prosody_f0_corr": 0.424, "prosody_energy_corr": 0.56,
            "emotion_label": "中立/neutral", "emotion_src_sim": 0.418,
        },
        asr_text="欢迎使用十八引擎自进化语音评实验室，全面对齐人耳听感。" if is_zh else "Welcome Voice Eval Lab eighteen studio aligned human ears.",
        asr_diff=(["吞字[测]", "错音[检→测]", "吞字[音]"] if is_zh else ["Del[to]", "Del[engine]", "Del[target]"]),
        diagnostics=(
            [
                "检测到较明显的 AI 合成/声码器伪影痕迹 (真人拟真度=34.0%)",
                "与目标参考音色相似度偏低 (CAM++ 目标相似度=0.440)",
                "高频有效带宽偏窄 (3680 Hz < 4.2 kHz)，存在发闷或低采样声码器截断风险",
                "存在 3 处吞字/错音 (CER 6.80%)，建议核查音素内容编码器",
            ]
            if is_zh
            else [
                "Noticeable AI/vocoder synthetic trace detected (Human Authenticity=34.0%)",
                "Low similarity to Target Reference Voice (CAM++ target sim=0.440)",
                "Narrow effective bandwidth (3680 Hz < 4.2 kHz); risk of muffled vocoder cutoff",
                "3 word omissions (WER 6.80%); inspect phonetic content encoder",
            ]
        ),
        timelines={
            "utmos": [{"start": 0.0, "end": 4.0, "score": 3.45}, {"start": 4.0, "end": 8.0, "score": 1.82}, {"start": 8.0, "end": 12.0, "score": 3.38}, {"start": 12.0, "end": 16.0, "score": 2.95}],
            "clarity": cl_base,
            "timbre": [{"start": 0.0, "end": 4.0, "sim": 0.82}, {"start": 4.0, "end": 8.0, "sim": 0.64}, {"start": 8.0, "end": 12.0, "sim": 0.80}, {"start": 12.0, "end": 16.0, "sim": 0.78}],
        },
    )

    for s in (r_src, r_cand, r_base):
        compute_scores(s, cfg)
    return [r_src, r_cand, r_base]


def _capture_language(app: QApplication, cfg_base: dict, audio_paths: Dict[str, Path], ui_lang: str) -> None:
    out_dir = ROOT_DIR / "docs" / "images" / ui_lang
    out_dir.mkdir(parents=True, exist_ok=True)

    set_ui_language(ui_lang)
    cfg = copy.deepcopy(cfg_base)
    cfg.setdefault("runtime", {})["ui_language"] = ui_lang
    cfg["runtime"]["language"] = "zh" if ui_lang == "zh" else "en"

    win = gui_mod.VCEvalMainWindow(cfg, initial_page=0)
    win.set_ui_theme("light", save_pref=False)
    win.resize(1460, 900)
    tab = win.tab_compare
    tab.source_card.set_file(str(audio_paths["source"]))
    tab.target_card.set_file(str(audio_paths["target"]))
    tab.vc_list.add_paths([str(audio_paths["cand"]), str(audio_paths["base"])])
    tab.results = _build_showcase_results(audio_paths, cfg, ui_lang)
    tab._render_results()
    tab.btn_copy_ai.setEnabled(True)
    tab.btn_export.setEnabled(True)
    win.player_bar.slider.set_envelope([0.2 + 0.7 * abs(((i * 37) % 19) / 19.0) for i in range(96)])
    win.player_bar.slider.setRange(0, 8400)
    win.player_bar.slider.setValue(3100)
    win.player_bar.lbl_time.setText("00:03.100 / 00:08.400")

    # Select Baseline v2.1 in Priority Tuning Insights so rich actionable R&D cards show in 01_compare_overview
    cand_name = tab.results[1].name
    base_name = tab.results[2].name
    idx_base = tab.cmb_insight_target.findText(base_name)
    if idx_base >= 0:
        tab.cmb_insight_target.setCurrentIndex(idx_base)

    def _grab(name: str, settle_ms: int = 240) -> None:
        def _do():
            win.grab().save(str(out_dir / name))
            app.quit()

        QTimer.singleShot(settle_ms, _do)
        app.exec()

    win.show()
    app.processEvents()

    # 1. Overview & Radar (+ Actionable R&D Tuning Insights + Target Reference chip)
    tab.res_tabs.setCurrentIndex(0)
    app.processEvents()
    _grab("01_compare_overview.png", 340)

    # 2. DAW Timeline Curves (3 tracks + active A-B loop + playhead cursor + anomaly quick-jump on Baseline)
    tab.res_tabs.setCurrentIndex(2)
    tab.timeline_widget.switch_to_sample_index(3)  # Baseline v2.1 (shows anomaly chips & 3 tracks clearly)
    win.player_bar.player.pause()
    tab.timeline_widget.set_loop_range(5.0, 8.5)
    base_res_p = str(audio_paths["base"].resolve())
    tab.timeline_widget.set_playhead_position(base_res_p, 6420, 16000)
    win.player_bar._pending_seek_ms = 0
    win.player_bar.player.setPosition(6420)
    win.player_bar.slider.setValue(6420)
    win.player_bar.lbl_time.setText("00:06.420 / 00:16.000")
    app.processEvents()
    _grab("02_timeline_debug.png", 340)

    # Clear active playback & loop before static tabs (03/04/05)
    win.player_bar.stop()
    tab.timeline_widget.clear_loop_range()
    app.processEvents()

    # 3. Mel-Spectrogram Compare (Candidate full-band vs Baseline muffled cutoff)
    tab.res_tabs.setCurrentIndex(3)
    tab.spec_widget.cmb_a.setCurrentText(tab.results[1].name)
    tab.spec_widget.cmb_b.setCurrentText(base_name)
    tab.spec_widget.render_selected()
    app.processEvents()
    _grab("03_mel_spectrogram.png", 350)

    # 4. Diagnostics & ASR Diff
    tab.res_tabs.setCurrentIndex(4)
    app.processEvents()
    _grab("04_diagnostics_asr.png", 260)

    # 5. Model Cache & 18-Engine Version Control Center
    win.resize(1460, 960)
    win._switch_page(4)
    win.tab_env.refresh()
    app.processEvents()
    _grab("05_model_cache.png", 320)

    # 6. AI Aurora Acoustic-Wave Live Eval Stage Console (14 active engines, cache hits + CUDA/CPU parallel)
    win.resize(1380, 820)
    win._switch_page(0)
    sel_map = get_default_engines_for_language("zh" if ui_lang == "zh" else "en", preset="all")
    specs = [
        {"key": p.spec.key, "name": p.spec.name, "desc": p.spec.desc, "cuda": bool(p.spec.supports_cuda)}
        for p in get_all_plugins()
        if sel_map.get(p.spec.key)
    ]
    tab._eval_running = True
    tab.progress.set_state("running")
    tab.progress.setValue(58)
    tab.eval_stage.start_run(specs, sample_count=3, has_prev_results=True)
    tab.right_stack.setCurrentIndex(1)
    tab._on_stage_event({"type": "run_start", "total_engines": len(specs), "sample_count": 3, "device": "cuda", "parallel": True, "engines": specs})
    for i_c, sp in enumerate(specs[:3]):
        tab._on_stage_event({"type": "engine_done", "key": sp["key"], "status": "cached", "elapsed_sec": 0.0, "completed": i_c + 1, "total": len(specs), "pct": 12 + i_c * 7})
    for i_d, sp in enumerate(specs[3:7]):
        tab._on_stage_event({"type": "engine_done", "key": sp["key"], "status": "done", "elapsed_sec": 0.3 + i_d * 0.4, "completed": i_d + 4, "total": len(specs), "pct": 32 + i_d * 7})
    for sp in specs[7:9]:
        tab._on_stage_event({"type": "engine_start", "key": sp["key"], "pct": 58})
    msg_live = "运行引擎 微软 DistillMOS（多语种自然度感知 MOS）..." if ui_lang == "zh" else "Running Microsoft DistillMOS (Multilingual Perceptual MOS)..."
    tab._on_progress(58, msg_live)
    tab.eval_stage.lbl_warmup_hint.setVisible(True)
    for _ in range(24):
        tab.progress._on_tick()
        tab.eval_stage.stage_bar._on_tick()
        tab.eval_stage.wave_canvas._tick()
    app.processEvents()
    _grab("06_aurora_live_stage.png", 260)
    tab.stop_animations()
    tab.progress.setValue(0)
    tab.progress.setVisible(False)
    tab.lbl_status.setText(tr("cmp.status_ready"))
    tab.right_stack.setCurrentIndex(0)

    # 7. ITU-R BS.1534 MUSHRA 2D Orthogonal + 7.0kHz Mid-Anchor Calibration
    win.resize(1460, 960)
    win._switch_page(2)
    win.tab_blind.mushra_trials = [{
        "trial_id": "M01",
        "rated": True,
        "reference_path": str(audio_paths["source"]),
        "stimuli": [
            {"id": "s1", "blind_label": "S1", "system": "Hidden Ref", "path": str(audio_paths["source"]), "is_anchor": False, "is_reference": True},
            {"id": "s2", "blind_label": "S2", "system": cand_name, "path": str(audio_paths["cand"]), "is_anchor": False, "is_reference": False},
            {"id": "s3", "blind_label": "S3", "system": "Anchor 3.5kHz", "path": str(audio_paths["base"]), "is_anchor": True, "is_reference": False},
        ],
        "scores": {"s1": 96.0, "s2": 86.0, "s3": 18.0},
        "timbre_scores": {"s1": 98.0, "s2": 91.0, "s3": 22.0},
    }]
    win.tab_blind.cur_idx = 0
    if hasattr(win.tab_blind, "chk_mid_anchor"):
        win.tab_blind.chk_mid_anchor.setChecked(True)
    win.tab_blind.set_eval_mode("mushra")
    win.tab_blind.set_mushra_orthogonal_2d(True)
    win.tab_blind._refresh_mushra_table(revealed=False)
    app.processEvents()
    _grab("07_mushra_blind.png", 280)

    # 8. Guided Mode (4-Unit Collapsible Sidebar + 4-Step Pipeline + Prominent Mode Switcher)
    win.resize(1460, 900)
    win._switch_page(0)
    win.set_ui_mode("guided", animate=False)
    win._switch_page(6)
    app.processEvents()
    _grab("08_guided_workflow.png", 280)
    win.set_ui_mode("pro", animate=False)

    # 9. Batch Multi-System Benchmark + Holm-Bonferroni Significance / De-ID / S8 Gate
    win.resize(1460, 920)
    win._switch_page(1)
    bt = win.tab_batch
    bt.folder_list.clear_all()
    comp_name = "竞品方案 A" if ui_lang == "zh" else "Competitor A"
    demo_dirs = [
        (cand_name, "24", r"<VoiceEvalLab>\benchmarks\candidate_v2_4"),
        (comp_name, "24", r"<VoiceEvalLab>\benchmarks\competitor_a"),
        (base_name, "24", r"<VoiceEvalLab>\benchmarks\baseline_v2_1"),
    ]
    tbl_d = bt.folder_list.table
    tbl_d.setRowCount(len(demo_dirs))
    for r_i, (s_nm, s_cnt, s_p) in enumerate(demo_dirs):
        tbl_d.setItem(r_i, 0, QTableWidgetItem(s_nm))
        c_it = QTableWidgetItem(s_cnt)
        c_it.setTextAlignment(Qt.AlignCenter)
        c_it.setFlags(c_it.flags() & ~Qt.ItemIsEditable)
        tbl_d.setItem(r_i, 1, c_it)
        p_it = QTableWidgetItem(s_p)
        p_it.setFlags(p_it.flags() & ~Qt.ItemIsEditable)
        tbl_d.setItem(r_i, 2, p_it)
        btn_rm = QPushButton("×")
        btn_rm.setObjectName("MiniBtn")
        tbl_d.setCellWidget(r_i, 3, btn_rm)
    bt.inp_src_dir.setText(r"<VoiceEvalLab>\benchmarks\source_ref")
    idx_voip = bt.cmb_voip.findData("discord_32k_loss5")
    if idx_voip >= 0:
        bt.cmb_voip.setCurrentIndex(idx_voip)

    batch_analytics = {
        "system_summary": [
            {
                "rank": 1, "system": cand_name, "count": 24,
                "dim_naturalness": 4.24, "dim_acoustic": 4.19, "dim_intelligibility": 4.58, "dim_stability": 4.66,
                "total_score": 4.3820, "avg_latency_ms": 14.2, "cpu_avg_pct": 11.0, "is_pareto": True,
                "deid_g1_count": 0, "deid_g2_count": 0, "s8_hallucination_pct": 0.0, "s8_pass_clean": True,
            },
            {
                "rank": 2, "system": comp_name, "count": 24,
                "dim_naturalness": 3.88, "dim_acoustic": 3.74, "dim_intelligibility": 4.22, "dim_stability": 3.91,
                "total_score": 3.9150, "avg_latency_ms": 23.6, "cpu_avg_pct": 19.0, "is_pareto": False,
                "deid_g1_count": 1, "deid_g2_count": 0, "s8_hallucination_pct": 2.1, "s8_pass_clean": True,
            },
            {
                "rank": 3, "system": base_name, "count": 24,
                "dim_naturalness": 2.94, "dim_acoustic": 2.68, "dim_intelligibility": 3.52, "dim_stability": 3.08,
                "total_score": 2.9940, "avg_latency_ms": 34.8, "cpu_avg_pct": 28.0, "is_pareto": False,
                "deid_g1_count": 1, "deid_g2_count": 2, "s8_hallucination_pct": 18.4, "s8_pass_clean": False,
            },
        ],
        "pairwise_significance": [
            {
                "sys_a": cand_name, "sys_b": comp_name, "n_paired": 24,
                "mean_diff": 0.4670, "ci95_low": 0.342, "ci95_high": 0.591,
                "wilcoxon_p_adj": 0.0004, "significant_p05": True, "practical_significant": True,
            },
            {
                "sys_a": cand_name, "sys_b": base_name, "n_paired": 24,
                "mean_diff": 1.3880, "ci95_low": 1.184, "ci95_high": 1.592,
                "wilcoxon_p_adj": 0.0001, "significant_p05": True, "practical_significant": True,
            },
            {
                "sys_a": comp_name, "sys_b": base_name, "n_paired": 24,
                "mean_diff": 0.9210, "ci95_low": 0.715, "ci95_high": 1.127,
                "wilcoxon_p_adj": 0.0002, "significant_p05": True, "practical_significant": True,
            },
        ],
        "noise_hallucination_summary": [
            {"system": cand_name, "avg_hallucination_voiced_pct": 0.0, "pass_clean": True},
            {"system": base_name, "avg_hallucination_voiced_pct": 18.4, "pass_clean": False},
        ],
    }
    bt.tbl_sum.setRowCount(len(batch_analytics["system_summary"]))
    for ri, row in enumerate(batch_analytics["system_summary"]):
        gate_bits: List[str] = []
        if row["deid_g1_count"] or row["deid_g2_count"]:
            gate_bits.append(f"G1:{row['deid_g1_count']}/G2:{row['deid_g2_count']}")
        gate_bits.append(f"S8:{row['s8_hallucination_pct']:.1f}%")
        gate_bits.append(f"{row['avg_latency_ms']:.1f}ms ★" if row["is_pareto"] else f"{row['avg_latency_ms']:.1f}ms")
        vals = [
            tr("batch.rank_fmt", n=row["rank"]),
            row["system"],
            str(row["count"]),
            f"{row['dim_naturalness']:.3f}",
            f"{row['dim_acoustic']:.3f}",
            f"{row['dim_intelligibility']:.3f}",
            f"{row['dim_stability']:.3f}",
            f"{row['total_score']:.4f}",
            " · ".join(gate_bits),
        ]
        for ci, txt in enumerate(vals):
            it = QTableWidgetItem(txt)
            it.setFlags(it.flags() & ~Qt.ItemIsEditable)
            it.setTextAlignment(Qt.AlignCenter if ci != 1 else (Qt.AlignVCenter | Qt.AlignLeft))
            if ci == 8 and (row["deid_g2_count"] > 0 or not row["s8_pass_clean"]):
                it.setForeground(QColor("#C5221F"))
            elif ci == 8 and row["deid_g1_count"] > 0:
                it.setForeground(QColor("#B06000"))
            bt.tbl_sum.setItem(ri, ci, it)
    bt._last_analytics = batch_analytics
    bt._populate_sig_tab(batch_analytics)
    bt._update_batch_kpi_card(batch_analytics)
    bt.btn_export_badcases.setEnabled(True)
    bt.btn_open_wb.setEnabled(True)
    bt.btn_open_html.setEnabled(True)
    bt.progress.setValue(100)
    bt.lbl_status.setText(tr("batch.status_done"))
    bt.res_tabs.setCurrentIndex(3)
    app.processEvents()
    _grab("09_batch_significance.png", 280)

    # 10. Acoustic Obsidian Dark Theme Overview
    win.set_ui_theme("dark", save_pref=False)
    win.resize(1460, 900)
    win._switch_page(0)
    tab.right_stack.setCurrentIndex(0)
    tab.res_tabs.setCurrentIndex(0)
    app.processEvents()
    _grab("10_dark_obsidian.png", 300)

    # 11. Laboratory Acoustic Certificate (Dark Acoustic Obsidian)
    pm_cert = render_comparison_card_pixmap(
        tab.results,
        cfg,
        weight_pill_text=tab._get_weight_pill_summary(),
        highlight_name=tab.cmb_insight_target.currentText(),
        theme="dark",
    )
    pm_cert.save(str(out_dir / "11_lab_certificate.png"), "PNG")

    win.set_ui_theme("light", save_pref=False)
    win.player_bar.stop()
    win.player_bar.player.setSource(QUrl())
    win.close()
    app.processEvents()
    print(f"[{ui_lang}] refreshed 11 screenshots -> {out_dir}")


def main() -> None:
    app = QApplication.instance() or QApplication([])
    apply_app_theme(app)
    cfg_base = yaml.safe_load((ROOT_DIR / "config.yaml").read_text(encoding="utf-8"))

    with (
        mock.patch.object(gui_mod, "save_user_ui_mode_pref", lambda *a, **kw: None),
        mock.patch.object(gui_mod, "save_user_theme_pref", lambda *a, **kw: None),
        mock.patch.object(gui_mod, "inspect_models_status", side_effect=_sanitized_model_statuses),
        mock.patch.object(tab_env_mod, "inspect_models_status", side_effect=_sanitized_model_statuses),
        mock.patch.object(tab_env_mod, "get_local_model_manifest", side_effect=_sanitized_manifest),
        mock.patch.object(tab_env_mod, "get_hardware_summary", side_effect=_sanitized_hw_summary),
        mock.patch.object(
            tab_env_mod,
            "inspect_legacy_cache_reclaimable",
            return_value={"total_mb": 4345.7, "entries": [{"key": "whisper", "name": "Whisper", "size_mb": 1852.7, "paths": []}]},
        ),
        tempfile.TemporaryDirectory() as tmp,
    ):
        audio_paths = _synthesize_showcase_audio(Path(tmp))
        _capture_language(app, cfg_base, audio_paths, "zh")
        _capture_language(app, cfg_base, audio_paths, "en")


if __name__ == "__main__":
    main()
