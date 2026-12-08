"""Regenerate sanitized EN & ZH desktop screenshots in `docs/images/` for GitHub READMEs.

Always run with native Qt platform plugin (NEVER `QT_QPA_PLATFORM=offscreen`, which lacks CJK fonts):
    $env:VC_EVAL_NO_SPLASH='1'; .venv/Scripts/python tools/refresh_readme_screenshots.py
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

ROOT_DIR = Path(__file__).resolve().parents[1]
if str(ROOT_DIR) not in sys.path:
    sys.path.insert(0, str(ROOT_DIR))

os.environ["VC_EVAL_NO_SPLASH"] = "1"
if os.environ.get("QT_QPA_PLATFORM") == "offscreen":
    os.environ.pop("QT_QPA_PLATFORM", None)

from PySide6.QtCore import QTimer, QUrl  # noqa: E402
from PySide6.QtWidgets import QApplication  # noqa: E402

import gui_app as gui_mod  # noqa: E402
from vc_eval.audio_io import AudioData  # noqa: E402
from vc_eval.engines import get_all_plugins  # noqa: E402
from vc_eval.gui import tab_env as tab_env_mod  # noqa: E402
from vc_eval.gui.styles import apply_app_theme  # noqa: E402
from vc_eval.i18n import set_ui_language  # noqa: E402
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
        "nisqa": 1.0,
        "nisqa_tts": 1.2,
        "audiobox": 792.5,
        "authenticity": 360.8,
        "scoreq": 720.9,
        "dnsmos": 1.1,
        "squim": 28.2,
        "asr": 952.7,
        "whisper": 1852.7,
        "speaker": 27.5,
        "wavlm_sv": 378.4,
        "emotion": 1069.3,
    }
    raw = _real_inspect()
    out: List[Dict[str, Any]] = []
    for item in raw:
        key = item["key"]
        p = str(item.get("path") or "")
        if key == "authenticity":
            clean_p = r"<VoiceEvalLab>\models_cache\huggingface\hub\models--MelodyMachine--Deepfake-audio-detection-V2"
        elif key == "wavlm_sv":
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
        "nisqa": "b1f74030",
        "nisqa_tts": "b1f74030",
        "audiobox": "9b1dd8e5",
        "authenticity": "de3cde5a",
        "scoreq": "8e1e8458",
        "dnsmos": "82f1b17e",
        "squim": "torchaudio 2.6.0",
        "asr": "v2.0.9",
        "whisper": "973afd24",
        "speaker": "v2.0.2",
        "wavlm_sv": "feb593a6",
        "emotion": "master",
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
            "nisqa_mos": 4.62, "nisqa_tts_mos": 4.55,
            "aes_pq": 7.6, "aes_ce": 7.1,
            "scoreq_mos": 4.42, "scoreq_p20": 4.30,
            "auth_real_prob": 0.96, "auth_real_p20": 0.93, "auth_real_min": 0.89,
            "dnsmos_sig": 4.02, "dnsmos_bak": 4.24,
            "squim_pesq": 3.92, "squim_stoi": 0.97, "squim_sisdr": 21.5,
            "timbre_consistency_mean": 0.93, "timbre_consistency_min": 0.89,
            "wavlm_consistency_mean": 0.96, "wavlm_consistency_min": 0.93,
            "emotion_label": "愉悦/happy", "emotion_consistency": 0.91,
        },
        asr_text="欢迎使用十三引擎语音评测实验室，支持 AI 拟真检测与目标音色参考。" if is_zh else "Welcome to Voice Eval Lab thirteen-engine studio with anti-spoof and target voice matching.",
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
            "nisqa_mos": 4.42, "nisqa_tts_mos": 4.34,
            "aes_pq": 7.1, "aes_ce": 6.6,
            "scoreq_mos": 4.18, "scoreq_p20": 4.02,
            "auth_real_prob": 0.89, "auth_real_p20": 0.82, "auth_real_min": 0.76,
            "dnsmos_sig": 3.88, "dnsmos_bak": 4.16,
            "squim_pesq": 3.74, "squim_stoi": 0.95, "squim_sisdr": 18.6,
            "asr_cer": 0.0,
            "timbre_consistency_mean": 0.90, "timbre_consistency_min": 0.86,
            "src_speaker_sim": 0.184, "tgt_speaker_sim": 0.79,
            "wavlm_consistency_mean": 0.93, "wavlm_consistency_min": 0.89,
            "wavlm_src_sim": 0.56, "wavlm_tgt_sim": 0.88,
            "prosody_f0_corr": 0.876, "prosody_energy_corr": 0.84,
            "emotion_label": "愉悦/happy", "emotion_src_sim": 0.892,
        },
        asr_text="欢迎使用十三引擎语音评测实验室，支持 AI 拟真检测与目标音色参考。" if is_zh else "Welcome to Voice Eval Lab thirteen-engine studio with anti-spoof and target voice matching.",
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
            "nisqa_mos": 3.68, "nisqa_tts_mos": 3.42,
            "aes_pq": 5.6, "aes_ce": 5.1,
            "scoreq_mos": 3.24, "scoreq_p20": 2.48,
            "auth_real_prob": 0.34, "auth_real_p20": 0.19, "auth_real_min": 0.14,
            "dnsmos_sig": 3.44, "dnsmos_bak": 3.92,
            "squim_pesq": 2.95, "squim_stoi": 0.87, "squim_sisdr": 13.2,
            "asr_cer": 0.068, "asr_ref_mode": "source_asr",
            "timbre_consistency_mean": 0.78, "timbre_consistency_min": 0.64,
            "src_speaker_sim": 0.362, "tgt_speaker_sim": 0.44,
            "wavlm_consistency_mean": 0.83, "wavlm_consistency_min": 0.74,
            "wavlm_src_sim": 0.73, "wavlm_tgt_sim": 0.61,
            "prosody_f0_corr": 0.424, "prosody_energy_corr": 0.56,
            "emotion_label": "中立/neutral", "emotion_src_sim": 0.418,
        },
        asr_text="欢迎使用十三引擎语音评实验室，支持 AI 拟真测与目标声参考。" if is_zh else "Welcome Voice Eval Lab thirteen studio with anti-spoof and voice matching.",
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
    win.resize(1460, 900)
    tab = win.tab_compare
    tab.source_card.set_file(str(audio_paths["source"]))
    tab.target_card.set_file(str(audio_paths["target"]))
    tab.vc_list.add_paths([str(audio_paths["cand"]), str(audio_paths["base"])])
    tab.results = _build_showcase_results(audio_paths, cfg, ui_lang)
    tab._render_results()
    tab.btn_copy_ai.setEnabled(True)
    tab.btn_export.setEnabled(True)

    # Select Baseline v2.1 in Priority Tuning Insights so rich actionable R&D cards show in 01_compare_overview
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

    # 5. Model Cache & 13-Engine Version Control Center (taller so all 13 rows fit cleanly)
    win.resize(1460, 960)
    win._switch_page(4)
    win.tab_env.refresh()
    app.processEvents()
    _grab("05_model_cache.png", 320)

    win.player_bar.stop()
    win.player_bar.player.setSource(QUrl())
    win.close()
    app.processEvents()
    print(f"[{ui_lang}] refreshed 5 screenshots -> {out_dir}")


def main() -> None:
    app = QApplication.instance() or QApplication([])
    apply_app_theme(app)
    cfg_base = yaml.safe_load((ROOT_DIR / "config.yaml").read_text(encoding="utf-8"))

    with (
        mock.patch.object(gui_mod, "inspect_models_status", side_effect=_sanitized_model_statuses),
        mock.patch.object(tab_env_mod, "inspect_models_status", side_effect=_sanitized_model_statuses),
        mock.patch.object(tab_env_mod, "get_local_model_manifest", side_effect=_sanitized_manifest),
        mock.patch.object(tab_env_mod, "get_hardware_summary", side_effect=_sanitized_hw_summary),
        tempfile.TemporaryDirectory() as tmp,
    ):
        audio_paths = _synthesize_showcase_audio(Path(tmp))
        _capture_language(app, cfg_base, audio_paths, "zh")
        _capture_language(app, cfg_base, audio_paths, "en")


if __name__ == "__main__":
    main()
