"""Automated unit tests for vc-eval core scoring, grading, AI debug logs, history diffing, and calibration."""

from __future__ import annotations

import json
import sys
import tempfile
import unittest
from pathlib import Path

import numpy as np
import soundfile as sf
import yaml

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from vc_eval.human_aligner import fit_weights_from_votes
from vc_eval.audio_io import (
    compute_dsp_stats,
    ensure_playable_audio_path,
    extract_audio_tracks_to_wav,
    load_audio_multi,
    prepare_audio,
    probe_media_info,
)
from vc_eval.diagnostics_ai import (
    build_ai_debug_markdown,
    build_ai_debug_payload,
    compute_spectral_profile,
    compute_vocal_clarity_profile,
    detect_timeline_anomalies,
)
from vc_eval.history import build_cross_version_diff_md
from vc_eval.metrics_asr import compute_cer_and_diff
from vc_eval.scoring import SampleEvalResult, assign_grade, compare_pair, compute_scores, recompute_all


def _make_sample(name: str, utmos: float, cer: float, is_source: bool = False) -> SampleEvalResult:
    return SampleEvalResult(
        name=name,
        path=f"{name}.wav",
        is_source=is_source,
        dsp={
            "orig_sr": 16000,
            "duration_sec": 12.0,
            "rms_db": -22.0,
            "noise_floor_db": -70.0,
            "band_low_60_300_pct": 18.0,
            "band_mid_300_3k_pct": 68.0,
            "band_high_3k_7k5_pct": 14.0,
            "spectral_centroid_hz": 1420.0,
            "edge_flags": [],
        },
        raw_metrics={
            "utmosv2_mos": utmos,
            "nisqa_tts_mos": utmos + 0.5,
            "aes_pq": 7.0,
            "aes_ce": 6.2,
            "nisqa_col": 4.4,
            "nisqa_dis": 4.7,
            "nisqa_noi": 4.5,
            "nisqa_mos": 4.6,
            "dns_sig": 3.7,
            "dns_bak": 4.1,
            "dns_ovr": 3.5,
            "squim_pesq": 3.5,
            "squim_stoi": 0.96,
            "squim_sisdr": 20.0,
            "asr_cer": cer,
            "src_speaker_sim": None if is_source else 0.12,
            "timbre_consistency_mean": 0.90,
            "timbre_consistency_min": 0.82,
            "prosody_f0_corr": None if is_source else 0.72,
            "prosody_energy_corr": None if is_source else 0.78,
        },
        timelines={
            "utmos": [
                {"start": 0.0, "end": 4.0, "score": utmos + 0.2},
                {"start": 4.0, "end": 8.0, "score": max(1.5, utmos - 0.8)},
                {"start": 8.0, "end": 12.0, "score": utmos + 0.1},
            ],
            "timbre": [
                {"start": 0.0, "end": 4.0, "sim": 0.91},
                {"start": 4.0, "end": 8.0, "sim": 0.68},
            ],
        },
        asr_text="测试语音样本",
        asr_diff=[] if cer == 0 else ["错音[测→彻]"],
    )


class TestVCEvalCore(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        with open(ROOT / "config.yaml", "r", encoding="utf-8") as f:
            cls.cfg = yaml.safe_load(f)

    def tearDown(self) -> None:
        import gc
        try:
            from PySide6.QtCore import QEvent, QTimer
            from PySide6.QtWidgets import QApplication

            app = QApplication.instance()
            if app is not None:
                for w in list(app.topLevelWidgets()):
                    pb = getattr(w, "player_bar", None)
                    if pb is not None and hasattr(pb, "stop"):
                        try:
                            pb.stop()
                        except Exception:
                            pass
                    for tm in w.findChildren(QTimer):
                        try:
                            tm.stop()
                        except Exception:
                            pass
                    try:
                        w.close()
                    except Exception:
                        pass
                    try:
                        w.deleteLater()
                    except Exception:
                        pass
                app.sendPostedEvents(None, QEvent.DeferredDelete)
                app.processEvents()
                gc.collect()
                app.sendPostedEvents(None, QEvent.DeferredDelete)
                app.processEvents()
        except Exception:
            pass

    def test_cer_and_diff(self) -> None:
        cer, diffs = compute_cer_and_diff("我们是开发运营方判断本次检测属于误报", "我们是开发运方判断本次建呵属于误报")
        self.assertGreater(cer, 0.10)
        self.assertTrue(any("吞字[营]" in d for d in diffs))
        self.assertTrue(any("错音" in d for d in diffs))

    def test_audio_dsp_and_spectral(self) -> None:
        sr = 16000
        t = np.linspace(0, 3.0, 3 * sr, endpoint=False)
        wav = np.zeros_like(t, dtype=np.float32)
        wav[sr : 2 * sr] = 0.25 * np.sin(2 * np.pi * 440.0 * t[:sr])
        # Inject tail click
        wav[int(2.6 * sr) : int(2.63 * sr)] = 0.2
        with tempfile.TemporaryDirectory() as tmp:
            p = Path(tmp) / "tone.wav"
            sf.write(p, wav, sr, subtype="PCM_16")
            audio = prepare_audio(str(p), tmp, alias="tone")
            dsp = compute_dsp_stats(audio)
            spec = compute_spectral_profile(audio.waveform_16k)
            self.assertAlmostEqual(audio.duration_sec, 3.0, delta=0.05)
            self.assertTrue(any("句尾" in f for f in dsp["edge_flags"]))
            self.assertGreater(spec["band_mid_300_3k_pct"], 80.0)

    def test_scoring_grading_recompute_and_ai_logs(self) -> None:
        src = compute_scores(_make_sample("原声基准", 3.6, 0.0, is_source=True), self.cfg)
        a = compute_scores(_make_sample("方案A", 3.4, 0.0), self.cfg)
        b = compute_scores(_make_sample("竞品B", 2.5, 0.12), self.cfg)

        self.assertGreater(a.total_score, b.total_score)
        self.assertIn(a.grade, {"S", "A", "B", "C"})
        self.assertEqual(assign_grade(4.45)[0], "S")
        self.assertEqual(assign_grade(3.10)[0], "C")

        ab = compare_pair(a, b, self.cfg)
        self.assertIn("方案A", ab[-1]["winner"])

        # Instant weight recomputation should change total deterministically
        old_tot = a.total_score
        recompute_all([src, a, b], self.cfg, weights_override={"naturalness": 0.70, "acoustic": 0.10, "intelligibility": 0.10, "stability": 0.10})
        self.assertNotEqual(old_tot, a.total_score)

        # Timeline anomalies & AI debug artifacts
        anoms = detect_timeline_anomalies(b)
        self.assertGreaterEqual(len(anoms), 2)
        payload = build_ai_debug_payload([src, a, b], self.cfg, ref_text="测试语音样本", source_path="src.wav")
        self.assertEqual(payload["schema_version"], "vc-eval-ai-debug-v1")
        md = build_ai_debug_markdown([src, a, b], self.cfg, ref_text="测试语音样本", source_path="src.wav")
        self.assertIn("秒级异常时间点清单", md)
        self.assertIn("方案A", md)

        # Cross-version history diff
        diff_md = build_cross_version_diff_md(payload, payload)
        self.assertIn("0.0000", diff_md)

    def test_blind_weight_calibration(self) -> None:
        a = compute_scores(_make_sample("ours_1", 3.5, 0.0), self.cfg)
        b = compute_scores(_make_sample("comp_1", 2.4, 0.1), self.cfg)
        c = compute_scores(_make_sample("ours_2", 3.2, 0.02), self.cfg)
        d = compute_scores(_make_sample("comp_2", 2.6, 0.08), self.cfg)

        def _rec(r: SampleEvalResult) -> dict:
            rec = {"name": r.name, "path": r.path, "total_score": r.total_score}
            rec.update({f"dim_{k}": v for k, v in r.dim_scores.items()})
            rec.update({f"eng_{k}": v for k, v in r.engine_scores.items()})
            return rec

        out = fit_weights_from_votes(
            [_rec(x) for x in (a, b, c, d)],
            [("ours_1", "comp_1", "A"), ("comp_2", "ours_2", "B")],
            self.cfg,
        )
        self.assertEqual(out["matched_pairs"], 2)
        self.assertAlmostEqual(sum(out["new_weights"].values()), 1.0, places=2)
        self.assertGreaterEqual(out["after_acc"], 99.0)

    def test_model_manifest_and_exe_launcher(self) -> None:
        from vc_eval.engines import get_all_plugins, get_default_engines_for_language, get_score_columns
        from vc_eval.metrics_whisper import compute_wer_or_cer_diff
        from vc_eval.model_updater import MODEL_REGISTRY, get_local_model_manifest

        plugins = get_all_plugins()
        self.assertGreaterEqual(len(plugins), 11)
        self.assertGreaterEqual(len(get_score_columns()), 12)

        # Language routing safety (v0.46.0 Slim Core): unified Qwen3-ASR 0.6B covers zh + overseas (or FunASR/Whisper fallback when unsupported)
        from vc_eval.accelerator import is_qwen3_asr_supported

        qwen3_ok = is_qwen3_asr_supported()
        zh_eng = get_default_engines_for_language("zh", preset="all")
        self.assertEqual(zh_eng["qwen3_asr"], qwen3_ok)
        self.assertEqual(zh_eng["asr"], not qwen3_ok)
        self.assertFalse(zh_eng["whisper"])
        for lang_code in ("en", "ru", "pt", "es", "ja", "ko", "global"):
            ov_eng = get_default_engines_for_language(lang_code, preset="all")
            self.assertFalse(ov_eng["asr"], f"Chinese ASR should be disabled for {lang_code}")
            self.assertEqual(ov_eng["whisper"], not qwen3_ok)
            self.assertEqual(ov_eng["qwen3_asr"], qwen3_ok)
            self.assertTrue(ov_eng["scoreq"])
            self.assertTrue(ov_eng["emotion"])

        # Overseas WER (English / Russian ё->е / Portuguese NFC) vs CJK CER (Japanese)
        import unicodedata
        from vc_eval.i18n import get_ui_language, set_ui_language

        prev_ui = get_ui_language()
        try:
            set_ui_language("zh")
            wer, en_diffs, en_kind = compute_wer_or_cer_diff("hello world voice lab", "hello word voice", language="en")
            self.assertEqual(en_kind, "WER")
            self.assertGreater(wer, 0.25)
            self.assertTrue(any("漏词[lab]" in d for d in en_diffs))

            cer, ja_diffs, ja_kind = compute_wer_or_cer_diff("こんにちは世界", "こんにち世界", language="ja")
            self.assertEqual(ja_kind, "CER")
            self.assertGreater(cer, 0.1)
            self.assertTrue(any("吞字[は]" in d for d in ja_diffs))

            # English UI diff labels
            set_ui_language("en")
            wer_en, en_diffs_ui, _ = compute_wer_or_cer_diff("hello world voice lab", "hello word voice", language="en")
            self.assertEqual(wer_en, wer)
            self.assertTrue(any("Omit[lab]" in d for d in en_diffs_ui))

            # Russian ё/е equivalence
            wer_ru, ru_diffs, ru_kind = compute_wer_or_cer_diff("Пойдём на мид, флешка!", "Пойдем на мид флешка", language="ru")
            self.assertEqual(ru_kind, "WER")
            self.assertEqual(wer_ru, 0.0)
            self.assertEqual(ru_diffs, [])

            # Brazilian Portuguese NFD vs NFC diacritics equivalence + omission diff
            pt_ref = unicodedata.normalize("NFD", "Atenção, inimigo no meio!")
            pt_hyp_exact = unicodedata.normalize("NFC", "atencao inimigo no meio")
            wer_pt_diff, pt_diffs, pt_kind = compute_wer_or_cer_diff(pt_ref, pt_hyp_exact, language="pt")
            self.assertEqual(pt_kind, "WER")
            self.assertGreater(wer_pt_diff, 0.0)  # 'atenção' vs 'atencao' differs as expected
            wer_pt_ok, pt_diffs_ok, _ = compute_wer_or_cer_diff(pt_ref, "Atenção inimigo no meio", language="pt")
            self.assertEqual(wer_pt_ok, 0.0)
            self.assertEqual(pt_diffs_ok, [])
            _, pt_omit_diffs, _ = compute_wer_or_cer_diff("Atenção inimigo no meio", "Atenção no meio", language="pt")
            self.assertTrue(any("Omit[inimigo]" in d for d in pt_omit_diffs))
        finally:
            set_ui_language(prev_ui)

        manifest = get_local_model_manifest()
        self.assertEqual(set(manifest.keys()), set(MODEL_REGISTRY.keys()))
        for entry in manifest.values():
            self.assertIn("local_version", entry)
            self.assertIn("ready", entry)

        # Cross-platform Windows launcher source/builder + macOS bundle template & icons exist under scripts/
        self.assertTrue((ROOT / "scripts" / "launcher" / "VoiceEvalLabLauncher.cs").is_file())
        self.assertTrue((ROOT / "scripts" / "launcher" / "build_exe.ps1").is_file())
        self.assertTrue((ROOT / "assets" / "voice_eval_lab.ico").is_file())
        self.assertTrue((ROOT / "assets" / "voice_eval_lab.icns").is_file())
        self.assertTrue((ROOT / "scripts" / "setup_mac.sh").is_file())
        self.assertTrue((ROOT / "scripts" / "macos" / "VoiceEvalLab.app" / "Contents" / "Info.plist").is_file())
        self.assertTrue((ROOT / "scripts" / "macos" / "VoiceEvalLab.app" / "Contents" / "MacOS" / "VoiceEvalLab").is_file())
        self.assertTrue((ROOT / "scripts" / "macos" / "VoiceEvalLab.app" / "Contents" / "Resources" / "VoiceEvalLab.icns").is_file())

    def test_perceptual_tail_active_ratio_and_safe_alias(self) -> None:
        from vc_eval.audio_io import chunk_active_ratio

        sr = 16000
        # 90% silence + 10% tone -> should have active_ratio < 0.20 (filtered out as lead-in silence)
        mostly_silent = np.zeros(4 * sr, dtype=np.float32)
        t = np.linspace(0, 0.4, int(0.4 * sr), endpoint=False)
        mostly_silent[-len(t) :] = 0.25 * np.sin(2 * np.pi * 440.0 * t)
        self.assertLess(chunk_active_ratio(mostly_silent, sr=sr), 0.20)

        # Full speech tone -> active_ratio >= 0.90
        full_tone = 0.2 * np.sin(2 * np.pi * 440.0 * np.linspace(0, 2.0, 2 * sr, endpoint=False)).astype(np.float32)
        self.assertGreaterEqual(chunk_active_ratio(full_tone, sr=sr), 0.90)

        # Safe alias sanitization on Windows-illegal characters
        with tempfile.TemporaryDirectory() as tmp:
            p = Path(tmp) / "src.wav"
            sf.write(p, full_tone, sr, subtype="PCM_16")
            audio = prepare_audio(str(p), tmp, alias='方案A: 测试*1 / "v2"|ok')
            self.assertTrue(Path(audio.wav16k_path).is_file())
            dsp = compute_dsp_stats(audio)
            self.assertIsInstance(dsp["active_rms_db"], float)
            spec = compute_spectral_profile(audio.waveform_16k, audio.waveform_orig, audio.orig_sr)
            self.assertIn("effective_bw98_hz", spec)
            self.assertIn("f0_dynamic_std_st", spec)

        # Psychoacoustic p20 tail penalizes a clip with a severe glitch window
        clean = _make_sample("clean", 3.5, 0.0)
        clean.raw_metrics["utmosv2_p20"] = 3.4
        glitchy = _make_sample("glitchy", 3.5, 0.0)
        glitchy.raw_metrics["utmosv2_p20"] = 1.6
        compute_scores(clean, self.cfg)
        compute_scores(glitchy, self.cfg)
        self.assertGreater(clean.engine_scores["utmos"], glitchy.engine_scores["utmos"])

        # Anti-monotone emotion guard penalizes dead-flat robot delivery (f0_std = 0.4 st)
        alive = _make_sample("alive", 3.5, 0.0)
        alive.raw_metrics["emotion_consistency"] = 0.92
        alive.dsp["f0_dynamic_std_st"] = 3.8
        robot = _make_sample("robot", 3.5, 0.0)
        robot.raw_metrics["emotion_consistency"] = 0.92
        robot.dsp["f0_dynamic_std_st"] = 0.4
        compute_scores(alive, self.cfg)
        compute_scores(robot, self.cfg)
        self.assertGreater(alive.engine_scores["emotion"], robot.engine_scores["emotion"])

    def test_i18n_and_ascii_repo_structure(self) -> None:
        from vc_eval.i18n import get_ui_language, set_ui_language, tr, tr_engine_meta

        prev = get_ui_language()
        try:
            for code, expected_nav in [("en", "Compare"), ("zh", "对比评测"), ("ja", "比較評価"), ("ko", "비교 평가")]:
                set_ui_language(code)
                self.assertEqual(tr("nav.compare"), expected_nav)
                self.assertNotEqual(tr("lang.ru"), "lang.ru")
                self.assertNotEqual(tr("lang.pt"), "lang.pt")
                self.assertNotEqual(tr("lang.es"), "lang.es")
            set_ui_language("en")
            e_name, e_badge, _ = tr_engine_meta("whisper", "Whisper 多语ASR", "海外 99 语种", "src")
            self.assertEqual(e_name, "OpenAI Whisper")
            self.assertIn("99", e_badge)
        finally:
            set_ui_language(prev)

        # Ensure root storefront README, i18n EN README, and EN/ZH showcase screenshots exist
        self.assertTrue((ROOT / "README.md").is_file())
        self.assertTrue((ROOT / "docs" / "i18n" / "README_EN.md").is_file())
        self.assertTrue((ROOT / "docs" / "images" / "en" / "01_compare_overview.png").is_file())
        self.assertTrue((ROOT / "docs" / "images" / "zh" / "01_compare_overview.png").is_file())

    def test_loopback_capture_latency_and_perf(self) -> None:
        from vc_eval.capture import (
            ProcessPerfMonitor,
            align_and_trim_recording,
            classify_latency_grade,
            estimate_envelope_latency_ms,
            list_audio_devices,
        )

        # 1. Enumerate local audio devices without crashing
        devs = list_audio_devices()
        self.assertIn("inputs", devs)
        self.assertIn("outputs", devs)

        # 2. Construct realistic speech-like envelope (4s, varied syllables) & pitch-shifted VC output (+8 st, 85ms / 165ms lag)
        sr = 16000
        dur = 4.0
        n = int(sr * dur)
        t = np.arange(n, dtype=np.float32) / sr
        rng = np.random.default_rng(123)

        # Syllable-modulated source (130 Hz male voice)
        syllable_env = (
            (np.sin(2 * np.pi * 2.1 * t) > -0.2).astype(np.float32)
            * (0.4 + 0.6 * np.abs(np.sin(2 * np.pi * 0.75 * t)))
        ).astype(np.float32)
        syllable_env[: int(0.1 * sr)] = 0.0
        src = (0.35 * np.sin(2 * np.pi * 130.0 * t) + 0.15 * np.sin(2 * np.pi * 260.0 * t)) * syllable_env

        # Pitch-shifted (+8 semitones ≈ 1.587x F0 = 206 Hz) simulated VC voice with light background noise
        ratio = 2.0 ** (8.0 / 12.0)
        vc_voice = (0.30 * np.sin(2 * np.pi * (130.0 * ratio) * t) + 0.18 * np.sin(2 * np.pi * (260.0 * ratio) * t)) * syllable_env

        lead_pad = 0.5
        tail_pad = 1.5
        for true_ms in (85.0, 165.0):
            total_pad = lead_pad + true_ms / 1000.0
            rec = np.zeros(int((lead_pad + dur + tail_pad) * sr), dtype=np.float32)
            st_idx = int(round(total_pad * sr))
            ed_idx = min(len(rec), st_idx + len(vc_voice))
            rec[st_idx:ed_idx] = vc_voice[: ed_idx - st_idx]
            rec += rng.normal(0.0, 0.002, size=len(rec)).astype(np.float32)

            est_ms, corr = estimate_envelope_latency_ms(src, rec, sr=sr, lead_pad_sec=lead_pad)
            self.assertGreaterEqual(corr, 0.70, f"Low correlation {corr} at true_ms={true_ms}")
            self.assertLess(abs(est_ms - true_ms), 8.0, f"Latency error too big: est={est_ms}, true={true_ms}")

            trimmed = align_and_trim_recording(rec, sr=sr, src_duration_sec=dur, lead_pad_sec=lead_pad, latency_ms=est_ms)
            self.assertAlmostEqual(len(trimmed) / float(sr), dur + 0.35, delta=0.10)
            self.assertGreater(float(np.max(np.abs(trimmed))), 0.15)

        # 3. Silent recording returns (0.0, 0.0) safely
        silent_rec = np.zeros(int(3.0 * sr), dtype=np.float32)
        self.assertEqual(estimate_envelope_latency_ms(src, silent_rec, sr=sr), (0.0, 0.0))

        # 4. Latency tier classification
        self.assertEqual(classify_latency_grade(42.0)[0], "S")
        self.assertEqual(classify_latency_grade(88.0)[0], "A")
        self.assertEqual(classify_latency_grade(135.0)[0], "B")
        self.assertEqual(classify_latency_grade(210.0)[0], "C")

        # 5. Process performance monitor samples current Python PID cleanly
        import os
        import time

        with ProcessPerfMonitor(pids=[os.getpid()], interval_sec=0.2) as mon:
            time.sleep(0.55)
        perf = mon.summary()
        self.assertGreaterEqual(perf["samples"], 1)
        self.assertGreater(perf["ram_peak_mb"], 0.0)

    def test_t3_gaming_corpus_builder(self) -> None:
        import pandas as pd
        from vc_eval.corpus import (
            apply_fast_callout,
            apply_shout_burst,
            build_gaming_corpus,
            export_recording_script_md,
            mix_at_active_snr,
            synthesize_mechanical_keyboard_noise,
        )

        sr = 48000
        dur = 2.0
        n = int(sr * dur)
        t = np.arange(n, dtype=np.float32) / sr
        speech = (0.25 * np.sin(2 * np.pi * 220.0 * t) * (np.sin(2 * np.pi * 2.5 * t) > -0.2)).astype(np.float32)

        kb = synthesize_mechanical_keyboard_noise(n, sr=sr, clicks_per_sec=8.0, seed=42)
        self.assertEqual(len(kb), n)
        self.assertGreater(float(np.max(np.abs(kb))), 0.1)

        noisy = mix_at_active_snr(speech, kb, sr=sr, snr_db=12.0)
        self.assertLessEqual(float(np.max(np.abs(noisy))), 0.95)

        shout = apply_shout_burst(speech, sr=sr, boost_db=7.5)
        self.assertLessEqual(float(np.max(np.abs(shout))), 0.96)
        self.assertGreater(float(np.max(np.abs(shout))), float(np.max(np.abs(speech))))

        fast = apply_fast_callout(speech, sr=sr, rate=1.18)
        self.assertLess(len(fast), len(speech))

        with tempfile.TemporaryDirectory() as tmp:
            td = Path(tmp)
            sc_path = td / "script.md"
            export_recording_script_md(sc_path, lang="zh")
            self.assertIn("zh_01.wav", sc_path.read_text(encoding="utf-8"))

            in_dir = td / "raw"
            in_dir.mkdir()
            sf.write(in_dir / "zh_01.wav", speech, sr, subtype="PCM_16")
            sf.write(in_dir / "zh_02.wav", speech, sr, subtype="PCM_16")

            out_dir = td / "corpus"
            res = build_gaming_corpus(in_dir, out_dir, language="zh", sr=sr, mode="all")
            self.assertEqual(res["input_files"], 2)
            self.assertEqual(res["generated_clips"], 8)
            for sub in ("S1_clean", "S2_keyboard", "S3_shout", "S4_fast"):
                self.assertTrue((out_dir / sub).is_dir())
            mdf = pd.read_csv(out_dir / "manifest.csv")
            self.assertEqual(len(mdf), 8)
            self.assertTrue((out_dir / "texts.csv").is_file())

    def test_t4_blind_web_export_and_analyze(self) -> None:
        import json
        import pandas as pd
        from vc_eval.blind_web import analyze_blind_responses, export_blind_web_bundle

        sr = 24000
        t = np.linspace(0, 1.5, int(1.5 * sr), endpoint=False, dtype=np.float32)
        sig_a = (0.20 * np.sin(2 * np.pi * 240.0 * t)).astype(np.float32)
        sig_b = (0.35 * np.sin(2 * np.pi * 280.0 * t)).astype(np.float32)

        with tempfile.TemporaryDirectory() as tmp:
            td = Path(tmp)
            dir_a = td / "sys_a"
            dir_b = td / "sys_b"
            dir_src = td / "src"
            for d in (dir_a, dir_b, dir_src):
                d.mkdir()
            for stem in ("clip_01", "clip_02", "clip_03"):
                sf.write(dir_a / f"{stem}.wav", sig_a, sr, subtype="PCM_16")
                sf.write(dir_b / f"{stem}.wav", sig_b, sr, subtype="PCM_16")
                sf.write(dir_src / f"{stem}.wav", sig_a, sr, subtype="PCM_16")

            study_dir = td / "study"
            exp = export_blind_web_bundle(
                systems=[("ours_secret", dir_a), ("comp_secret", dir_b)],
                out_dir=study_dir,
                source_dir=dir_src,
                default_lang="en",
                max_pairs=3,
            )
            html_txt = Path(exp["index_html"]).read_text(encoding="utf-8")
            self.assertNotIn("ours_secret", html_txt)
            self.assertNotIn("comp_secret", html_txt)
            self.assertIn("Português", html_txt)
            self.assertIn("Русский", html_txt)

            key_obj = json.loads(Path(exp["answer_key_json"]).read_text(encoding="utf-8"))
            real_trials = [x for x in key_obj["trials"] if not x["is_anchor"]]
            anchor = [x for x in key_obj["trials"] if x["is_anchor"]][0]

            resp_dir = td / "responses"
            resp_dir.mkdir()
            # Create 18 valid voters (15 prefer ours_secret A, 3 prefer comp_secret B) + 2 spam voters failing anchor
            for p_idx in range(20):
                is_spam = p_idx >= 18
                answers = []
                for idx_t, tr_item in enumerate(real_trials):
                    swapped = (p_idx + idx_t) % 2 == 1
                    wanted = "B" if (p_idx < 3) else "A"
                    raw_v = ("R" if wanted == "A" else "L") if swapped else ("L" if wanted == "A" else "R")
                    answers.append(
                        {
                            "trial_id": tr_item["trial_id"],
                            "swapped": swapped,
                            "vote": raw_v,
                            "reasons": ["robotic"] if wanted == "A" else ["muffled"],
                        }
                    )
                # Anchor: expected is "A"; spam voter picks "B" ("R" when unswapped)
                anc_vote = "R" if is_spam else "L"
                answers.append({"trial_id": anchor["trial_id"], "swapped": False, "vote": anc_vote, "reasons": []})
                (resp_dir / f"p_{p_idx:02d}.json").write_text(
                    json.dumps({"participant_id": f"p_{p_idx}", "ui_language": "pt", "answers": answers}),
                    encoding="utf-8",
                )

            ana = analyze_blind_responses(exp["answer_key_json"], resp_dir, out_dir=td / "analysis")
            self.assertEqual(ana["total_participants"], 20)
            self.assertEqual(ana["valid_participants"], 18)
            self.assertEqual(ana["filtered_spam"], 2)
            ps = ana["pair_summaries"][0]
            self.assertEqual(ps["a_wins"], 45)
            self.assertEqual(ps["b_wins"], 9)
            self.assertTrue(ps["significant_p05"])
            self.assertLess(ps["p_value"], 0.001)
            self.assertTrue(Path(ana["report_md"]).is_file())

            # Seamless handoff into calibrate.fit_weights_from_votes()
            bdf = pd.read_csv(ana["calibrate_csv"])
            votes = [(str(r["sample_a"]), str(r["sample_b"]), str(r["human_winner"])) for _, r in bdf.iterrows()]
            eval_recs = []
            for stem in ("clip_01", "clip_02", "clip_03"):
                ra = compute_scores(_make_sample(str(dir_a / f"{stem}.wav"), 3.8, 0.0), self.cfg)
                ra.path = str((dir_a / f"{stem}.wav").resolve())
                rb = compute_scores(_make_sample(str(dir_b / f"{stem}.wav"), 2.4, 0.1), self.cfg)
                rb.path = str((dir_b / f"{stem}.wav").resolve())
                for rec_obj in (ra, rb):
                    rec = {"name": rec_obj.name, "path": rec_obj.path, "total_score": rec_obj.total_score}
                    rec.update({f"dim_{k}": v for k, v in rec_obj.dim_scores.items()})
                    rec.update({f"eng_{k}": v for k, v in rec_obj.engine_scores.items()})
                    eval_recs.append(rec)
            fit_out = fit_weights_from_votes(eval_recs, votes, self.cfg)
            self.assertEqual(fit_out["matched_pairs"], 54)
            # 15/18 voters chose A -> exact mathematical ceiling on alignment is 83.3%
            self.assertGreaterEqual(fit_out["after_acc"], 83.0)

    def test_wizard_exe_and_tab_smoke(self) -> None:
        import copy
        import os
        if sys.platform.startswith("linux") and not os.environ.get("DISPLAY"):
            os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
        os.environ["VC_EVAL_NO_SPLASH"] = "1"
        from PySide6.QtWidgets import QApplication
        from gui_app import VCEvalMainWindow
        from vc_eval.i18n import get_ui_language, set_ui_language, tr

        self.assertTrue((ROOT / "scripts" / "launcher" / "VoiceEvalLabLauncher.cs").is_file())
        self.assertIn("WIZARD_ENTRY", (ROOT / "scripts" / "launcher" / "VoiceEvalLabLauncher.cs").read_text(encoding="utf-8"))

        prev_ui = get_ui_language()
        try:
            set_ui_language("en")
            self.assertEqual(tr("nav.wizard"), "Test Wizard")
            set_ui_language("zh")
            self.assertEqual(tr("nav.wizard"), "测试向导")
        finally:
            set_ui_language(prev_ui)

        app = QApplication.instance() or QApplication([])
        cfg_copy = copy.deepcopy(self.cfg)
        cfg_copy.setdefault("runtime", {})["ui_language"] = "zh"
        win = VCEvalMainWindow(cfg_copy, initial_page=5)
        self.assertEqual(win.stack.currentIndex(), 5)
        for step_idx in range(4):
            win.tab_wizard._goto_step(step_idx)
            app.processEvents()
            self.assertEqual(win.tab_wizard.step_stack.currentIndex(), step_idx)

        with tempfile.TemporaryDirectory() as tmp:
            td = Path(tmp)
            sys1 = td / "ours"
            (sys1 / "S1_clean").mkdir(parents=True)
            sf.write(sys1 / "S1_clean" / "a.wav", np.zeros(16000, dtype=np.float32), 16000, subtype="PCM_16")
            src = td / "src"
            src.mkdir()
            sf.write(src / "a.wav", np.zeros(16000, dtype=np.float32), 16000, subtype="PCM_16")
            tcsv = td / "texts.csv"
            tcsv.write_text("a.wav,hello\n", encoding="utf-8")

            win.tab_batch.load_from_wizard([("ours", str(sys1))], source_dir=str(src), texts_csv=str(tcsv))
            self.assertEqual(len(win.tab_batch.folder_list.get_systems()), 1)
            self.assertEqual(win.tab_batch.folder_list.table.item(0, 1).text(), "1")
        win.close()

    def test_video_mp4_audio_extraction_and_playback_cache(self) -> None:
        import av
        from vc_eval.blind_web import export_blind_web_bundle
        from vc_eval.corpus import build_gaming_corpus

        def _make_video(
            out_path: Path,
            sr: int = 48000,
            dur: float = 0.8,
            audio_codecs: tuple[str, ...] = ("aac",),
        ) -> None:
            with av.open(str(out_path), mode="w") as container:
                vstream = container.add_stream("mpeg4", rate=10)
                vstream.width = 64
                vstream.height = 64
                vstream.pix_fmt = "yuv420p"

                astreams = []
                resamplers = []
                for ac in audio_codecs:
                    astream = container.add_stream(ac, rate=sr)
                    astreams.append(astream)
                    fmt_name = astream.codec_context.format.name if astream.codec_context.format else "fltp"
                    lay_name = astream.codec_context.layout.name if astream.codec_context.layout else "stereo"
                    resamplers.append(av.AudioResampler(format=fmt_name, layout=lay_name, rate=sr))

                # Encode 8 black video frames (0.8s @ 10fps)
                blank = np.zeros((64, 64, 3), dtype=np.uint8)
                for _ in range(int(round(dur * 10))):
                    vf = av.VideoFrame.from_ndarray(blank, format="rgb24")
                    for pkt in vstream.encode(vf):
                        container.mux(pkt)
                for pkt in vstream.encode():
                    container.mux(pkt)

                t = np.linspace(0, dur, int(sr * dur), endpoint=False, dtype=np.float32)
                tone = (0.3 * np.sin(2 * np.pi * 220.0 * t)).astype(np.float32)
                for idx_a, (astream, rsm) in enumerate(zip(astreams, resamplers)):
                    fsize = int(getattr(astream.codec_context, "frame_size", 0) or 1024)
                    sig = tone * (1.0 if idx_a == 0 else 0.5)
                    in_frame = av.AudioFrame.from_ndarray(sig[None, :], format="flt", layout="mono")
                    in_frame.sample_rate = sr
                    out_frames = rsm.resample(in_frame) + rsm.resample(None)
                    # Re-chunk into codec frame_size when fixed frame_size is required
                    buf = [rf.to_ndarray() for rf in out_frames]
                    if buf:
                        joined = np.concatenate(buf, axis=-1) if buf[0].ndim == 2 and buf[0].shape[0] <= 2 else np.concatenate([b.reshape(-1) for b in buf])
                        total_s = joined.shape[-1]
                        if joined.ndim == 1:
                            joined = joined[None, :]
                        fmt_name = astream.codec_context.format.name
                        lay_name = astream.codec_context.layout.name
                        for off in range(0, total_s, fsize):
                            sl = joined[:, off : off + fsize]
                            if sl.shape[-1] < fsize:
                                pad = np.zeros((joined.shape[0], fsize - sl.shape[-1]), dtype=joined.dtype)
                                sl = np.concatenate([sl, pad], axis=-1)
                            af = av.AudioFrame.from_ndarray(np.ascontiguousarray(sl), format=fmt_name, layout=lay_name)
                            af.sample_rate = sr
                            af.pts = off
                            for pkt in astream.encode(af):
                                container.mux(pkt)
                    for pkt in astream.encode():
                        container.mux(pkt)

        with tempfile.TemporaryDirectory() as tmp:
            td = Path(tmp)
            mp4_ok = td / "dingtalk_clip.mp4"
            mp4_silent = td / "video_only.mp4"
            mkv_multi = td / "obs_two_tracks.mkv"
            _make_video(mp4_ok, audio_codecs=("aac",))
            _make_video(mp4_silent, audio_codecs=())
            _make_video(mkv_multi, audio_codecs=("aac", "flac"))

            # 1. Load, prepare, probe & DSP stats on .mp4
            orig, wav16, wav48, orig_sr = load_audio_multi(str(mp4_ok))
            self.assertEqual(orig_sr, 48000)
            self.assertGreater(len(wav16), 8000)
            self.assertGreater(len(wav48), 24000)

            work = td / "work"
            adata = prepare_audio(str(mp4_ok), str(work))
            dsp = compute_dsp_stats(adata)
            self.assertTrue(dsp.get("source_is_video"))
            self.assertEqual(dsp.get("source_container"), "MP4")
            self.assertEqual(dsp.get("source_codec"), "AAC")
            self.assertFalse(dsp.get("multi_track_note"))

            # 2. Multi-track note & video-only clear ValueError
            info_multi = probe_media_info(str(mkv_multi))
            self.assertEqual(info_multi["audio_streams"], 2)
            self.assertIn("2 条音轨", info_multi["multi_track_note"])
            with self.assertRaises(ValueError):
                load_audio_multi(str(mp4_silent))

            # 3. Playable audio cache for QMediaPlayer
            cached_wav = Path(ensure_playable_audio_path(str(mp4_ok)))
            self.assertTrue(cached_wav.is_file())
            self.assertEqual(cached_wav.suffix.lower(), ".wav")

            # 4. Batch extract to WAV (handles partial failure cleanly)
            ext_dir = td / "extracted_wavs"
            ext_res = extract_audio_tracks_to_wav([mp4_ok, mp4_silent, mkv_multi], ext_dir, target_sr=48000)
            self.assertEqual(len(ext_res["extracted"]), 2)
            self.assertEqual(len(ext_res["failed"]), 1)
            self.assertEqual(len(ext_res["multi_track_notes"]), 1)

            # 5. End-to-end compatibility with corpus builder & blind web export directly from .mp4
            raw_dir = td / "raw_vid"
            raw_dir.mkdir()
            import shutil

            shutil.copy2(mp4_ok, raw_dir / "zh_01.mp4")
            corpus_dir = td / "corpus_vid"
            c_summary = build_gaming_corpus(raw_dir, corpus_dir, language="zh", mode="all")
            self.assertEqual(c_summary["generated_clips"], 4)

            sys_b = td / "sys_b"
            sys_b.mkdir()
            shutil.copy2(mkv_multi, sys_b / "zh_01.mkv")
            web_dir = td / "blind_vid"
            w_res = export_blind_web_bundle(systems=[("A", raw_dir), ("B", sys_b)], out_dir=web_dir, max_pairs=1)
            self.assertGreaterEqual(w_res["real_trials"], 1)

    def test_version_080_and_hf_sync_optimizations(self) -> None:
        import os
        import plistlib
        from unittest import mock

        import huggingface_hub
        import huggingface_hub.constants as hf_consts

        import vc_eval
        import vc_eval.model_updater as mu
        from vc_eval.net_env import check_models_cache_writable, configure_hf_mirror

        # 1. Version 0.72.0 consistency across Python package & macOS Info.plist
        self.assertEqual(vc_eval.__version__, "0.72.0")
        plist = plistlib.loads((ROOT / "scripts" / "macos" / "VoiceEvalLab.app" / "Contents" / "Info.plist").read_bytes())
        self.assertEqual(plist["CFBundleShortVersionString"], "0.72.0")
        self.assertEqual(plist["CFBundleVersion"], "0.72.0")

        # 2. Live HF_ENDPOINT + huggingface_hub.constants.ENDPOINT synchronization + writability check
        ok_w, msg_w = check_models_cache_writable()
        self.assertTrue(ok_w, msg_w)

        orig_env = os.environ.get("HF_ENDPOINT")
        orig_const = getattr(hf_consts, "ENDPOINT", "https://huggingface.co")
        try:
            configure_hf_mirror("mirror")
            self.assertEqual(os.environ.get("HF_ENDPOINT"), "https://hf-mirror.com")
            self.assertEqual(hf_consts.ENDPOINT, "https://hf-mirror.com")
            configure_hf_mirror("official")
            self.assertIsNone(os.environ.get("HF_ENDPOINT"))
            self.assertEqual(hf_consts.ENDPOINT, "https://huggingface.co")

            # 3. Single-file UTMOSv2 sync, lightweight Whisper sync, and auto mirror fallback
            with tempfile.TemporaryDirectory() as tmp:
                tmp_manifest = Path(tmp) / "manifest.json"
                dl_calls = []
                snap_calls = []

                def _fake_hf_dl(**kwargs):
                    dl_calls.append(kwargs)
                    if len(dl_calls) == 1:
                        raise RuntimeError("simulated official hub stall")
                    return str(Path(tmp) / "fold0_s42_best_model.pth")

                def _fake_snap_dl(**kwargs):
                    snap_calls.append(kwargs)
                    return str(Path(tmp) / "snap")

                fake_info = mock.Mock(sha="abcdef1234567890")
                fake_api_cls = mock.Mock(return_value=mock.Mock(model_info=mock.Mock(return_value=fake_info)))

                with (
                    mock.patch.object(mu, "MANIFEST_PATH", tmp_manifest),
                    mock.patch.object(huggingface_hub, "hf_hub_download", side_effect=_fake_hf_dl),
                    mock.patch.object(huggingface_hub, "snapshot_download", side_effect=_fake_snap_dl),
                    mock.patch.object(huggingface_hub, "HfApi", fake_api_cls),
                ):
                    res_utmos = mu.sync_engine_update("utmos", allow_mirror_fallback=True)
                    self.assertIn("hf-mirror.com", res_utmos)
                    self.assertEqual(len(dl_calls), 2)
                    self.assertEqual(dl_calls[0]["filename"], "fold0_s42_best_model.pth")
                    self.assertEqual(dl_calls[1]["endpoint"], "https://hf-mirror.com")
                    self.assertEqual(
                        [s.get("repo_id") for s in snap_calls],
                        ["facebook/wav2vec2-base", "timm/tf_efficientnetv2_s.in21k_ft_in1k"],
                    )

                    res_wh = mu.sync_engine_update("whisper", allow_mirror_fallback=True)
                    self.assertIn("abcdef12", res_wh)
                    self.assertEqual(len(snap_calls), 3)
                    ign = set(snap_calls[2].get("ignore_patterns") or [])
                    self.assertTrue({"*.h5", "*.msgpack", "pytorch_model.bin"}.issubset(ign))
        finally:
            if orig_env is not None:
                os.environ["HF_ENDPOINT"] = orig_env
            else:
                os.environ.pop("HF_ENDPOINT", None)
            hf_consts.ENDPOINT = orig_const

    def test_v090_vocal_clarity_and_phlegm_detection(self) -> None:
        from scipy import signal as sps

        sr = 16000
        dur = 4.0
        t = np.linspace(0.0, dur, int(sr * dur), endpoint=False, dtype=np.float32)

        # Clear multi-harmonic voice (140 Hz F0 + crisp harmonics across 0.7-3.5 kHz)
        clean = np.zeros_like(t)
        for h in range(1, 20):
            clean += (0.18 / (h ** 0.7)) * np.sin(2 * np.pi * (140.0 * h) * t)
        clean = np.clip(clean, -0.8, 0.8).astype(np.float32)

        # Phlegmy/muddy voice: 0.1-0.9s unvoiced 400-3200Hz wet-breath smear + weak-mid noisy voiced 1.0-4.0s
        rng = np.random.default_rng(42)
        muddy = np.zeros_like(t)
        # Pre-onset wet-breath smear (0.1s..0.9s @ ~ -32 dBFS, 600-2800 Hz bandpass)
        sos_sm = sps.butter(4, [600, 2800], btype="bandpass", fs=sr, output="sos")
        breath = sps.sosfiltfilt(sos_sm, rng.normal(0.0, 1.0, size=len(t))).astype(np.float32)
        breath = breath / (np.std(breath) + 1e-9) * 0.028
        m_pre = (t >= 0.10) & (t < 0.90)
        muddy[m_pre] = breath[m_pre]

        # Voiced segment 1.0..4.0s: intact low harmonics (140, 280Hz) + noisy smeared 700-3500 Hz band
        low_voiced = 0.22 * np.sin(2 * np.pi * 140.0 * t) + 0.14 * np.sin(2 * np.pi * 280.0 * t)
        sos_mid = sps.butter(4, [750, 3200], btype="bandpass", fs=sr, output="sos")
        mid_noise = sps.sosfiltfilt(sos_mid, rng.normal(0.0, 1.0, size=len(t))).astype(np.float32)
        mid_noise = mid_noise / (np.std(mid_noise) + 1e-9) * 0.14
        m_v = t >= 1.0
        muddy[m_v] = (low_voiced + mid_noise)[m_v]

        dsp_clean, tl_clean = compute_vocal_clarity_profile(clean)
        dsp_mud, tl_mud = compute_vocal_clarity_profile(muddy)
        # Strictly deterministic 0.0000 repeatability
        dsp_mud2, tl_mud2 = compute_vocal_clarity_profile(muddy)
        self.assertEqual(dsp_mud, dsp_mud2)
        self.assertEqual(tl_mud, tl_mud2)

        self.assertGreater(dsp_clean["mid_hnr_db"], 6.0)
        self.assertEqual(dsp_clean["wet_smear_sec"], 0.0)
        self.assertLess(dsp_mud["mid_hnr_db"], -1.5)
        self.assertGreaterEqual(dsp_mud["wet_smear_sec"], 0.5)
        self.assertGreaterEqual(dsp_mud["wet_smear_pct"], 10.0)

        r_clean = _make_sample("clean", 3.8, 0.0)
        r_clean.dsp = dict(dsp_clean)
        r_mud = _make_sample("muddy", 3.8, 0.0)
        r_mud.dsp = dict(dsp_mud)
        r_mud.timelines["clarity"] = tl_mud

        compute_scores(r_clean, self.cfg)
        compute_scores(r_mud, self.cfg)
        self.assertLess(r_mud.total_score, r_clean.total_score - 0.15)
        self.assertTrue(any("带痰感" in d or "发糊" in d for d in r_mud.diagnostics))
        self.assertTrue(any("湿糊" in d for d in r_mud.diagnostics))

        anoms = detect_timeline_anomalies(r_mud)
        self.assertTrue(any(a["start_sec"] < 0.9 for a in anoms))
        self.assertTrue(any("MidHNR" in a["type"] or "谐波" in a["type"] for a in anoms))

    def test_v0100_engine_selector_language_routing_ux(self) -> None:
        import copy
        from PySide6.QtCore import Qt
        from PySide6.QtWidgets import QApplication
        from vc_eval.gui.tab_compare import CompareTab
        from vc_eval.i18n import get_ui_language, set_ui_language

        app = QApplication.instance() or QApplication([])
        prev_ui = get_ui_language()
        try:
            set_ui_language("zh")
            cfg_copy = copy.deepcopy(self.cfg)
            cfg_copy.setdefault("runtime", {})["language"] = "zh"
            cfg_copy["runtime"].pop("engines", None)
            tab = CompareTab(cfg_copy)

            # Chinese mode: 11/11 Core Elite (Qwen3-ASR on modern stack, FunASR fallback on Intel Mac)
            from vc_eval.accelerator import is_qwen3_asr_supported

            qwen3_ok = is_qwen3_asr_supported()
            self.assertIn("11/11", tab.sec_engines.btn_header.text())
            self.assertEqual(tab.engine_checks["qwen3_asr"].isChecked(), qwen3_ok)
            self.assertTrue(tab.engine_checks["asr"].isEnabled())
            self.assertEqual(tab.engine_checks["asr"].isChecked(), not qwen3_ok)
            self.assertTrue(tab.engine_checks["whisper"].isEnabled())
            self.assertFalse(tab.engine_checks["whisper"].isChecked())

            # Switch Speech Lang to English -> legacy FunASR unchecked+disabled, Qwen3-ASR or Whisper fallback active
            en_idx = tab.cmb_lang.findData("en")
            self.assertGreaterEqual(en_idx, 0)
            tab.cmb_lang.setCurrentIndex(en_idx)
            app.processEvents()

            self.assertIn("11/11", tab.sec_engines.btn_header.text())
            self.assertFalse(tab.engine_checks["asr"].isEnabled())
            self.assertFalse(tab.engine_checks["asr"].isChecked())
            self.assertEqual(tab.engine_checks["qwen3_asr"].isEnabled(), qwen3_ok)
            self.assertEqual(tab.engine_checks["qwen3_asr"].isChecked(), qwen3_ok)
            self.assertTrue(tab.engine_checks["whisper"].isEnabled())
            self.assertEqual(tab.engine_checks["whisper"].isChecked(), not qwen3_ok)
            self.assertFalse(tab.get_selected_engines()["asr"])
            self.assertEqual(tab.get_selected_engines()["qwen3_asr"], qwen3_ok)
            self.assertEqual(tab.get_selected_engines()["whisper"], not qwen3_ok)
            tab.close()
        finally:
            set_ui_language(prev_ui)

    def test_v0110_interactive_timeline_pills_and_crosshair(self) -> None:
        from PySide6.QtWidgets import QApplication
        from vc_eval.gui.debug_charts import TimelineChartWidget

        app = QApplication.instance() or QApplication([])
        chart = TimelineChartWidget()

        ra = _make_sample("Source", 4.2, 0.0, is_source=True)
        ra.timelines = {
            "utmos": [{"start": 0.0, "end": 4.0, "score": 4.3}, {"start": 4.0, "end": 8.0, "score": 4.1}],
            "clarity": [{"start": 0.0, "end": 0.5, "score": 4.5, "mid_hnr": 5.2, "smear_pct": 0.0}, {"start": 6.0, "end": 6.5, "score": 4.2, "mid_hnr": 4.1, "smear_pct": 0.0}],
            "timbre": [{"start": 0.0, "end": 4.0, "score": 0.96, "sim": 0.96}, {"start": 4.0, "end": 8.0, "score": 0.95, "sim": 0.95}],
        }
        rb = _make_sample("PlanA", 3.5, 0.0)
        rb.timelines = {
            "utmos": [{"start": 0.0, "end": 4.0, "score": 3.4}, {"start": 4.0, "end": 8.0, "score": 2.9}],
            "clarity": [{"start": 0.0, "end": 0.5, "score": 3.2, "mid_hnr": 0.4, "smear_pct": 5.0}, {"start": 6.0, "end": 6.5, "score": 1.1, "mid_hnr": -4.6, "smear_pct": 60.0}],
            "timbre": [{"start": 0.0, "end": 4.0, "score": 0.91, "sim": 0.91}, {"start": 4.0, "end": 8.0, "score": 0.93, "sim": 0.93}],
        }
        rc = _make_sample("CompB", 3.9, 0.0)
        rc.timelines = {
            "utmos": [{"start": 0.0, "end": 4.0, "score": 3.8}, {"start": 4.0, "end": 8.0, "score": 3.9}],
            "clarity": [{"start": 0.0, "end": 0.5, "score": 3.7, "mid_hnr": 2.1, "smear_pct": 0.0}, {"start": 6.0, "end": 6.5, "score": 3.6, "mid_hnr": 1.8, "smear_pct": 0.0}],
            "timbre": [{"start": 0.0, "end": 4.0, "score": 0.93, "sim": 0.93}, {"start": 4.0, "end": 8.0, "score": 0.92, "sim": 0.92}],
        }

        chart.plot_timelines([ra, rb, rc])
        app.processEvents()
        self.assertEqual(set(chart._pills.keys()), {"Source", "PlanA", "CompB"})

        # 1. Hover spotlighting: PlanA alpha=1.0 & bolded; others dimmed (< 0.25)
        chart._on_pill_hover("PlanA")
        self.assertAlmostEqual(chart._series_artists["PlanA"]["lines"][0].get_alpha(), 1.0, places=2)
        self.assertLess(chart._series_artists["CompB"]["lines"][0].get_alpha(), 0.25)
        self.assertEqual(chart._series_artists["PlanA"]["lines"][0].get_linewidth(), chart._series_artists["PlanA"]["base_lws"][0] + 1.3)
        chart._on_pill_unhover("PlanA")
        self.assertAlmostEqual(chart._series_artists["CompB"]["lines"][0].get_alpha(), 0.90, places=2)

        # 2. Click toggle hide/show
        chart._on_pill_toggle("Source")
        self.assertFalse(chart._series_artists["Source"]["visible"])
        self.assertFalse(chart._series_artists["Source"]["lines"][0].get_visible())

        # 3. Double-click Solo + Show All restore
        chart._on_pill_solo("CompB")
        self.assertFalse(chart._series_artists["Source"]["visible"])
        self.assertFalse(chart._series_artists["PlanA"]["visible"])
        self.assertTrue(chart._series_artists["CompB"]["visible"])
        self.assertEqual(chart.cmb_play_target.currentText(), "CompB")

        chart.show_all_samples()
        self.assertTrue(all(chart._series_artists[k]["visible"] for k in ("Source", "PlanA", "CompB")))

        # 4. Hover readout formats live millisecond timestamp + MidHNR/Smear/UTMOS
        chart._update_hover_readout(6.25, focus_name="PlanA")
        txt = chart.lbl_hover_info.text()
        self.assertIn("00:06.250", txt)
        self.assertIn("PlanA", txt)
        self.assertIn("MidHNR -4.6 dB", txt)
        chart.close()

    def test_v0120_dead_local_proxy_auto_bypass(self) -> None:
        import os
        import urllib.request
        from unittest import mock

        import requests.utils
        import vc_eval.net_env as ne

        keys = ("HTTP_PROXY", "HTTPS_PROXY", "ALL_PROXY", "http_proxy", "https_proxy", "all_proxy", "NO_PROXY", "no_proxy")
        saved_env = {k: os.environ.get(k) for k in keys}
        orig_getp = urllib.request.getproxies
        saved_bypass = list(ne._BYPASSED_DEAD_PROXIES)
        saved_syn = ne._SYNTHETIC_NO_PROXY
        try:
            for k in keys:
                os.environ.pop(k, None)
            os.environ["HTTPS_PROXY"] = "http://127.0.0.1:59999"
            dead_map = {"http": "http://127.0.0.1:59999", "https": "http://127.0.0.1:59999"}

            with (
                mock.patch.object(ne, "_ORIG_GETPROXIES", return_value=dead_map),
                mock.patch.object(ne, "_is_tcp_port_open", return_value=False),
            ):
                note = ne.sanitize_dead_local_proxies()
                self.assertIn("127.0.0.1:59999", note)
                self.assertIsNone(os.environ.get("HTTPS_PROXY"))
                self.assertEqual(os.environ.get("NO_PROXY"), "*")
                self.assertEqual(urllib.request.getproxies(), {})
                self.assertEqual(requests.utils.get_environ_proxies("https://modelscope.cn"), {})

            # When dead proxies are later removed, clean restore happens automatically
            with mock.patch.object(ne, "_ORIG_GETPROXIES", return_value={}):
                note2 = ne.sanitize_dead_local_proxies()
                self.assertEqual(note2, "")
                self.assertIsNone(os.environ.get("NO_PROXY"))
                self.assertEqual(ne._BYPASSED_DEAD_PROXIES, [])
        finally:
            ne._patch_proxy_getters(disable=False)
            urllib.request.getproxies = orig_getp
            ne._BYPASSED_DEAD_PROXIES = saved_bypass
            ne._SYNTHETIC_NO_PROXY = saved_syn
            for k, val in saved_env.items():
                if val is not None:
                    os.environ[k] = val
                else:
                    os.environ.pop(k, None)

    def test_v0130_millisecond_playhead_timeline_sync(self):
        """v0.13.0: Bottom player bar & 3-track timeline share exact 0..dur X-axis and MM:SS.mmm playhead."""
        import copy
        from PySide6.QtCore import Qt
        from PySide6.QtWidgets import QApplication
        from vc_eval.gui.widgets import _fmt_ms
        from vc_eval.gui.debug_charts import TimelineChartWidget, _fmt_tl_sec
        from gui_app import VCEvalMainWindow

        app = QApplication.instance() or QApplication([])

        self.assertEqual(_fmt_ms(6245), "00:06.245")
        self.assertEqual(_fmt_tl_sec(6.25), "00:06.250")

        chart = TimelineChartWidget()
        dur_sec = 21.35
        sample_path = str(ROOT / "dummy_sample_a.wav")
        rec = _make_sample("PlanA", 3.5, 0.0)
        rec.path = sample_path
        rec.dsp["duration_sec"] = dur_sec
        rec.timelines = {
            "utmos": [
                {"start": 0.0, "end": 4.0, "score": 3.8},
                {"start": 18.0, "end": dur_sec, "score": 2.4},
            ],
            "clarity": [
                {"start": 0.0, "end": 0.5, "score": 3.5, "mid_hnr": -2.5, "smear_pct": 12.0},
                {"start": 20.5, "end": dur_sec, "score": 2.1, "mid_hnr": -5.5, "smear_pct": 42.0},
            ],
            "timbre": [
                {"start": 0.0, "end": 4.0, "sim": 0.85},
                {"start": 18.0, "end": dur_sec, "sim": 0.78},
            ],
        }
        chart.plot_timelines([rec])
        app.processEvents()
        self.assertEqual(len(chart._play_markers), 4)
        self.assertEqual(chart._axes[0].get_xlim(), (0.0, dur_sec))

        chart.set_playhead_position(sample_path, 6245, 21350)
        for pm in chart._play_markers:
            self.assertAlmostEqual(float(pm.get_xdata()[0]), 6.245, places=3)
            self.assertTrue(pm.get_visible())
        txt = chart.lbl_hover_info.text()
        self.assertIn("00:06.245", txt)
        self.assertIn("00:21.350", txt)
        chart.close()

        cfg_copy = copy.deepcopy(self.cfg)
        cfg_copy.setdefault("runtime", {})["ui_language"] = "zh"
        win = VCEvalMainWindow(cfg_copy, initial_page=0)
        win.tab_compare.timeline_widget.plot_timelines([rec])
        win.player_bar.position_updated.emit(sample_path, 6245, 21350)
        app.processEvents()
        self.assertAlmostEqual(win.tab_compare.timeline_widget._playhead_sec, 6.245, places=3)
        win.close()

    def test_v0140_download_accel_diag_and_offline_pack(self) -> None:
        """v0.14.0: HF_HUB_DISABLE_XET on mirror, speed-benchmark routing, audiobox trim, diag log & zip pack."""
        import copy
        import os
        import zipfile
        from unittest import mock

        import huggingface_hub
        from huggingface_hub import constants as hf_consts
        from PySide6.QtWidgets import QApplication

        import vc_eval.download_diag as dd
        import vc_eval.model_updater as mu
        import vc_eval.net_env as ne
        from vc_eval.gui.tab_env import EnvModelsTab

        orig_ep = os.environ.get("HF_ENDPOINT")
        orig_xet = os.environ.get("HF_HUB_DISABLE_XET")
        orig_consts_ep = getattr(hf_consts, "ENDPOINT", "https://huggingface.co")
        orig_consts_xet = getattr(hf_consts, "HF_HUB_DISABLE_XET", False)

        try:
            # 1. Manual mirror disables XET bypass; official restores it
            ne.configure_hf_mirror("mirror")
            self.assertEqual(os.environ.get("HF_HUB_DISABLE_XET"), "1")
            ne.configure_hf_mirror("official")
            self.assertNotEqual(os.environ.get("HF_HUB_DISABLE_XET"), "1")

            # 2. Auto speed benchmark routes throttled official (40 KB/s) -> mirror (2800 KB/s) + disables XET
            os.environ.pop("HF_ENDPOINT", None)

            def _fake_probe(url: str, max_bytes: int = 131072, timeout: float = 4.0):
                if "hf-mirror.com" in url:
                    return {"ok": True, "ttfb_ms": 25.0, "elapsed_ms": 45.0, "bytes_read": max_bytes, "kbps": 2800.0, "error": ""}
                return {"ok": True, "ttfb_ms": 180.0, "elapsed_ms": 3200.0, "bytes_read": max_bytes, "kbps": 40.0, "error": ""}

            with mock.patch.object(ne, "_probe_stream_speed", side_effect=_fake_probe):
                msg_ep = ne.configure_hf_mirror("auto")
            self.assertIn("hf-mirror.com", msg_ep)
            self.assertEqual(os.environ.get("HF_ENDPOINT"), ne.HF_MIRROR_ENDPOINT)
            self.assertEqual(os.environ.get("HF_HUB_DISABLE_XET"), "1")

            # 3. Audiobox trims redundant .pt files and uses max_workers=8
            with tempfile.TemporaryDirectory() as tmp:
                tmp_path = Path(tmp)
                tmp_manifest = tmp_path / "manifest.json"
                snap_calls = []

                def _fake_snap(**kwargs):
                    snap_calls.append(kwargs)
                    return str(tmp_path / "snap_ab")

                fake_info = mock.Mock(sha="1234567890abcdef")
                fake_api_cls = mock.Mock(return_value=mock.Mock(model_info=mock.Mock(return_value=fake_info)))
                with (
                    mock.patch.object(mu, "MANIFEST_PATH", tmp_manifest),
                    mock.patch.object(huggingface_hub, "snapshot_download", side_effect=_fake_snap),
                    mock.patch.object(huggingface_hub, "HfApi", fake_api_cls),
                ):
                    ab_msg = mu.sync_engine_update("audiobox", allow_mirror_fallback=True)
                self.assertIn("12345678", ab_msg)
                self.assertEqual(len(snap_calls), 1)
                self.assertIn("*.pt", set(snap_calls[0].get("ignore_patterns") or []))
                self.assertEqual(snap_calls[0].get("max_workers"), 8)

                # 4. Language-scoped sync keeps unified Qwen3-ASR (or FunASR/Whisper fallback on Intel Mac)
                from vc_eval.accelerator import is_qwen3_asr_supported

                qwen3_ok = is_qwen3_asr_supported()
                exp_zh = ["utmos", "qwen3_asr"] if qwen3_ok else ["utmos", "asr"]
                exp_en = ["utmos", "qwen3_asr"] if qwen3_ok else ["utmos", "whisper"]
                self.assertEqual(mu.filter_targets_for_language(["utmos", "qwen3_asr", "asr", "whisper"], "zh"), exp_zh)
                self.assertEqual(mu.filter_targets_for_language(["utmos", "qwen3_asr", "asr", "whisper"], "en"), exp_en)

                # 5. Download diagnostic recorder writes sanitized log without local machine/home leaks
                fake_log = tmp_path / "model_sync_diag.log"
                with (
                    mock.patch.object(dd, "DIAG_LOG_PATH", fake_log),
                    mock.patch.object(dd, "collect_network_diag_snapshot", return_value={"timestamp": "2026-12-08", "app_version": "0.14.0", "os": "test", "python": "3.11"}),
                ):
                    rec = dd.SyncDiagRecorder("auto", ["utmos"], endpoint_desc="https://hf-mirror.com")
                    rec.record_engine("utmos", "huggingface", "https://hf-mirror.com", 4.0, 40.0, "ok", f"path={ROOT}")
                    saved_p = rec.finish_and_save(4.0, 40.0)
                log_txt = saved_p.read_text(encoding="utf-8")
                self.assertNotIn(str(ROOT), log_txt)
                self.assertNotIn(str(Path.home()), log_txt)
                self.assertIn("avg=10.00 MB/s", log_txt)

                # 6. Offline pack export/import round-trip + ZipSlip rejection
                src_cache = tmp_path / "cache_src"
                (src_cache / "dnsmos").mkdir(parents=True)
                (src_cache / "dnsmos" / "sig_bak_ovr.onnx").write_bytes(b"X" * 2048)
                pack_zip = tmp_path / "pack.zip"
                with mock.patch.object(mu, "MODELS_CACHE_DIR", src_cache):
                    exp_res = mu.export_models_cache_pack(pack_zip)
                self.assertEqual(exp_res["file_count"], 1)

                dst_cache = tmp_path / "cache_dst"
                with (
                    mock.patch.object(mu, "MODELS_CACHE_DIR", dst_cache),
                    mock.patch.object(mu, "inspect_models_status", return_value=[{"key": "dnsmos", "ready": True}]),
                ):
                    imp_res = mu.import_models_cache_pack(pack_zip)
                self.assertEqual(imp_res["file_count"], 1)
                self.assertTrue((dst_cache / "dnsmos" / "sig_bak_ovr.onnx").is_file())

                evil_zip = tmp_path / "evil.zip"
                with zipfile.ZipFile(evil_zip, "w") as zf:
                    zf.writestr("../../evil.txt", "boom")
                with (
                    mock.patch.object(mu, "MODELS_CACHE_DIR", dst_cache),
                    self.assertRaises(ValueError),
                ):
                    mu.import_models_cache_pack(evil_zip)

            # 7. EnvModelsTab exposes new controls cleanly
            app = QApplication.instance() or QApplication([])
            cfg_copy = copy.deepcopy(self.cfg)
            tab = EnvModelsTab(cfg_copy)
            self.assertTrue(hasattr(tab, "chk_lang_only"))
            self.assertTrue(hasattr(tab, "btn_export_pack"))
            self.assertTrue(hasattr(tab, "btn_import_pack"))
            self.assertTrue(hasattr(tab, "btn_copy_diag"))
            tab.close()
            app.processEvents()
        finally:
            if orig_ep is not None:
                os.environ["HF_ENDPOINT"] = orig_ep
            else:
                os.environ.pop("HF_ENDPOINT", None)
            if orig_xet is not None:
                os.environ["HF_HUB_DISABLE_XET"] = orig_xet
            else:
                os.environ.pop("HF_HUB_DISABLE_XET", None)
            hf_consts.ENDPOINT = orig_consts_ep
            if hasattr(hf_consts, "HF_HUB_DISABLE_XET"):
                setattr(hf_consts, "HF_HUB_DISABLE_XET", orig_consts_xet)
            ne._close_hf_hub_session()

    def test_v0150_daw_timeline_ab_loop_anom_jump_and_vbr_cache(self) -> None:
        """v0.15.0: VBR MP3 PCM cache, anomaly jump, A-B loop, in-place switch, sidebar collapse & clean topbar."""
        import copy
        import av
        from PySide6.QtCore import QUrl
        from PySide6.QtWidgets import QApplication, QLabel
        from vc_eval.gui.debug_charts import TimelineChartWidget
        from vc_eval.gui.widgets import AudioPlayerBar
        from gui_app import VCEvalMainWindow

        app = QApplication.instance() or QApplication([])

        # 1. Lossy/VBR MP3 caches to canonical WAV; lossless WAV stays direct
        with tempfile.TemporaryDirectory() as tmp:
            td = Path(tmp)
            wav_p = td / "plain.wav"
            sf.write(str(wav_p), np.zeros(8000, dtype=np.float32), 16000, subtype="PCM_16")
            self.assertEqual(Path(ensure_playable_audio_path(str(wav_p))).resolve(), wav_p.resolve())

            mp3_p = td / "vbr_test.mp3"
            with av.open(str(mp3_p), mode="w") as cont:
                st = cont.add_stream("libmp3lame", rate=44100)
                pcm = (np.sin(2 * np.pi * 220 * np.arange(44100 // 2) / 44100.0) * 0.2).astype(np.float32)
                for off in range(0, len(pcm), 1152):
                    seg = pcm[off : off + 1152]
                    af = av.AudioFrame.from_ndarray(seg.reshape(1, -1), format="fltp", layout="mono")
                    af.sample_rate = 44100
                    af.pts = off
                    for pkt in st.encode(af):
                        cont.mux(pkt)
                for pkt in st.encode():
                    cont.mux(pkt)
            cached_mp3 = Path(ensure_playable_audio_path(str(mp3_p)))
            self.assertTrue(cached_mp3.is_file())
            self.assertEqual(cached_mp3.suffix.lower(), ".wav")

            # 2. TimelineChartWidget: anomalies, quick-jump, A/B switch, A-B Only & loop spans
            chart = TimelineChartWidget()
            ra = _make_sample("Source", 4.1, 0.0, is_source=True)
            ra.path = str(wav_p)
            rb = _make_sample("PlanA", 3.6, 0.0)
            rb.path = str(td / "a.wav")
            rb.timelines = {
                "utmos": [{"start": 0.0, "end": 4.0, "score": 3.5}, {"start": 4.0, "end": 8.0, "score": 1.8}],
                "clarity": [{"start": 5.0, "end": 5.5, "score": 1.5, "mid_hnr": -3.2, "smear_pct": 45.0}, {"start": 10.0, "end": 10.5, "score": 3.8, "mid_hnr": 1.2, "smear_pct": 0.0}],
                "timbre": [{"start": 0.0, "end": 4.0, "sim": 0.90}, {"start": 12.0, "end": 16.0, "sim": 0.65}],
            }
            rc = _make_sample("PlanB", 3.7, 0.0)
            rc.path = str(td / "b.wav")
            rc.timelines = {
                "utmos": [{"start": 0.0, "end": 4.0, "score": 3.9}, {"start": 4.0, "end": 8.0, "score": 3.7}],
                "clarity": [{"start": 0.0, "end": 0.5, "score": 4.0, "mid_hnr": 2.0, "smear_pct": 0.0}],
                "timbre": [{"start": 0.0, "end": 4.0, "sim": 0.94}],
            }

            chart.plot_timelines([ra, rb, rc])
            app.processEvents()
            self.assertGreaterEqual(len(chart._anomalies_by_sample["PlanA"]), 2)

            seeks = []
            switches = []
            chart.seek_play_requested.connect(lambda p, n, s: seeks.append((p, n, s)))
            chart.switch_sample_requested.connect(lambda p, n: switches.append((p, n)))

            chart.switch_to_sample_index(2)  # PlanA
            chart.jump_next_anomaly()
            self.assertTrue(seeks)
            self.assertEqual(seeks[-1][1], "PlanA")
            self.assertAlmostEqual(seeks[-1][2], max(0.0, chart._anomalies_by_sample["PlanA"][0]["sec"] - 0.4), places=2)

            chart.switch_to_sample_index(3)  # PlanB
            chart.toggle_ab_sample()          # flips back to PlanA
            self.assertEqual(switches[-1][1], "PlanA")
            self.assertEqual(chart._playhead_name, "PlanA")

            chart.set_ab_only_mode(True)
            self.assertFalse(chart._series_artists["Source"]["visible"])
            self.assertTrue(chart._series_artists["PlanA"]["visible"])
            self.assertTrue(chart._series_artists["PlanB"]["visible"])
            chart.show_all_samples()
            self.assertTrue(chart._series_artists["Source"]["visible"])

            chart.set_loop_range(4.0, 8.5)
            self.assertEqual(len(chart._loop_spans), 4)
            self.assertTrue(all(sp.get_visible() for sp in chart._loop_spans))
            chart.clear_loop_range()
            self.assertTrue(all(not sp.get_visible() for sp in chart._loop_spans))
            chart.close()

            # 3. AudioPlayerBar A-B loop & seamless in-place clamping
            sf.write(str(td / "a.wav"), np.zeros(8000, dtype=np.float32), 16000, subtype="PCM_16")
            sf.write(str(td / "b.wav"), np.zeros(8000, dtype=np.float32), 16000, subtype="PCM_16")
            bar = AudioPlayerBar()
            bar.set_loop_range(4.0, 8.5)
            self.assertEqual(bar._loop_range_ms, (4000, 8500))
            bar._current_path = str((td / "a.wav").resolve())
            bar._pending_seek_ms = 6200
            bar.switch_sample_in_place(str(td / "b.wav"), "PlanB")
            self.assertGreaterEqual(bar._pending_seek_ms or int(bar.player.position()), 0)
            bar.stop()
            bar.player.setSource(QUrl())
            bar.close()
            app.processEvents()

            # 4. VCEvalMainWindow sidebar toggle & non-duplicated topbar version label
            import vc_eval

            cfg_copy = copy.deepcopy(self.cfg)
            cfg_copy.setdefault("runtime", {})["ui_language"] = "zh"
            win = VCEvalMainWindow(cfg_copy, initial_page=0)
            self.assertIn(vc_eval.__version__, win.windowTitle())
            top_widget = win.centralWidget().layout().itemAt(0).widget()
            top_labels = [lbl.text() for lbl in top_widget.findChildren(QLabel)]
            self.assertFalse(any(vc_eval.__version__ in t for t in top_labels))

            self.assertFalse(win.tab_compare._sidebar_collapsed)
            win.tab_compare.toggle_sidebar()
            self.assertTrue(win.tab_compare._sidebar_collapsed)
            self.assertTrue(win.tab_compare._sidebar.isHidden())
            win.tab_compare.toggle_sidebar()
            self.assertFalse(win.tab_compare._sidebar_collapsed)
            self.assertFalse(win.tab_compare._sidebar.isHidden())
            win.close()

    def test_v0160_actionable_insights_relative_delta_and_auto_src_asr(self) -> None:
        """v0.16.0: R&D tuning insights, relative baseline delta column, and auto source-ASR CER reference."""
        import copy
        from unittest import mock

        from PySide6.QtWidgets import QApplication

        from vc_eval.audio_io import AudioData
        from vc_eval.engines.base import EvalStageContext
        from vc_eval.engines.p08_asr import FunASRZhPlugin
        from vc_eval.gui.tab_compare import CompareTab
        from vc_eval.i18n import get_ui_language, set_ui_language
        from vc_eval.scoring import build_actionable_recommendations

        app = QApplication.instance() or QApplication([])
        prev_ui = get_ui_language()
        try:
            set_ui_language("zh")

            src = _make_sample("SourceRef", 3.9, 0.0, is_source=True)
            src.dsp.update({"band_low_60_300_pct": 35.8, "effective_bw98_hz": 7523.0, "mid_hnr_db": 2.03})
            src.raw_metrics.update({"utmosv2_mos": 2.96, "emotion_label": "中立/neutral", "emotion_consistency": 0.81})

            vc_a = _make_sample("Calibrated", 3.6, 0.0)
            vc_a.dsp.update({
                "band_low_60_300_pct": 69.6,
                "band_mid_300_3k_pct": 23.4,
                "band_air_7k5_16k_pct": 0.02,
                "effective_bw98_hz": 4359.0,
                "mid_hnr_db": -0.76,
                "muddy_voiced_pct": 39.8,
                "wet_smear_pct": 14.6,
                "wet_smear_sec": 1.27,
            })
            vc_a.raw_metrics.update({
                "utmosv2_mos": 2.81,
                "utmosv2_min": 1.76,
                "nisqa_tts_mos": 4.31,
                "emotion_label": "难过/sad",
                "emotion_src_sim": 0.15,
                "emotion_consistency": 0.39,
                "prosody_f0_corr": 0.40,
            })

            vc_b = _make_sample("Competitor", 3.1, 0.0)
            vc_b.dsp.update({"band_low_60_300_pct": 52.0, "effective_bw98_hz": 3656.0, "mid_hnr_db": 1.42})
            vc_b.raw_metrics.update({"emotion_src_sim": 0.96, "prosody_f0_corr": 0.50})

            compute_scores(src, self.cfg)
            compute_scores(vc_a, self.cfg)
            compute_scores(vc_b, self.cfg)

            # 1. Recommendation engine flags low-freq buildup, F0/emotion drift, bandwidth cutoff & UTMOS dip
            recs = build_actionable_recommendations(vc_a, source=src, peer=vc_b)
            titles = " | ".join(r["title"] for r in recs)
            self.assertIn("低频淤积", titles)
            self.assertIn("修复 F0 语调", titles)
            self.assertIn("带宽", titles)
            self.assertIn("局部低谷", titles)
            self.assertEqual(recs[0]["severity"], "high")

            # 2. Exported AI debug payload & Markdown include prioritized tuning actions
            payload = build_ai_debug_payload([src, vc_a, vc_b], self.cfg, source_path="src.wav")
            self.assertTrue(payload.get("actionable_recommendations"))
            md = build_ai_debug_markdown([src, vc_a, vc_b], self.cfg, source_path="src.wav")
            self.assertIn("优先调优建议", md)

            # 3. FunASRZhPlugin uses Source ASR transcription automatically when manual ref_text is None
            calls = []

            class _FakeFunASR:
                def evaluate(self, wav16k_path, ref_text=None, hotwords=None):
                    calls.append((wav16k_path, ref_text))
                    if wav16k_path == "src16.wav":
                        return {"asr_text": "你好世界", "asr_diff": [], "asr_cer": None}
                    return {"asr_text": "你好世", "asr_diff": ["漏[界]"], "asr_cer": 0.25 if ref_text else None}

            r_src = _make_sample("Source", 3.9, 0.0, is_source=True)
            r_vc = _make_sample("VC1", 3.7, 0.0)
            a_src = AudioData(path="src.wav", name="Source", waveform_16k=np.zeros(100, dtype=np.float32), waveform_orig=np.zeros(100, dtype=np.float32), orig_sr=16000, duration_sec=1.0, wav16k_path="src16.wav", wav48k_path="src48.wav")
            a_vc = AudioData(path="vc1.wav", name="VC1", waveform_16k=np.zeros(100, dtype=np.float32), waveform_orig=np.zeros(100, dtype=np.float32), orig_sr=16000, duration_sec=1.0, wav16k_path="vc16.wav", wav48k_path="vc48.wav")
            ctx = EvalStageContext(
                cfg=self.cfg,
                device="cpu",
                seed=42,
                language="zh",
                eval_items=[{"name": "Source", "ref_text": None}, {"name": "VC1", "ref_text": None}],
                audios=[a_src, a_vc],
                results=[r_src, r_vc],
                audio_by_resolved={},
                check_cancel=lambda: None,
                emit=lambda _m: None,
            )
            with mock.patch("vc_eval.metrics_asr.FunASRMetric", return_value=_FakeFunASR()):
                FunASRZhPlugin().run_stage(ctx)
            self.assertEqual(calls[0][1], None)
            self.assertEqual(calls[1][1], "你好世界")
            self.assertEqual(r_vc.raw_metrics.get("asr_cer"), 0.25)
            self.assertEqual(r_vc.raw_metrics.get("asr_ref_mode"), "source_asr")

            # 4. Overview Tab renders 9 columns (Plan A: no redundant Play column) with relative delta, tuning cards, and Timeline jump button
            cfg_copy = copy.deepcopy(self.cfg)
            tab = CompareTab(cfg_copy)
            tab.results = [src, vc_a, vc_b]
            tab._render_results()
            app.processEvents()
            self.assertEqual(tab.tbl_rank.columnCount(), 9)
            self.assertEqual(tab.tbl_rank.item(0, 8).text(), "基准 (100%)")
            self.assertIn("%)", tab.tbl_rank.item(1, 8).text())
            self.assertGreaterEqual(tab.cmb_insight_target.count(), 2)
            idx_cal = tab.cmb_insight_target.findText("Calibrated")
            self.assertGreaterEqual(idx_cal, 0)
            tab.cmb_insight_target.setCurrentIndex(idx_cal)
            app.processEvents()
            self.assertIn("高优必改", tab.txt_insights.toHtml())
            tab._jump_to_timeline_for_insight()
            self.assertIs(tab.res_tabs.currentWidget(), tab.timeline_widget)
            tab.close()
        finally:
            set_ui_language(prev_ui)

    def test_v0170_multilingual_github_readmes(self) -> None:
        """v0.17.0 / v0.48.0: Sole root README.md (Chinese) + clean docs/i18n/ localized READMEs with valid relative assets & switcher links."""
        import re
        import vc_eval
        from vc_eval.engines.base import LANGUAGE_PROFILES
        from vc_eval.i18n import UI_LANGUAGES

        codes = {c for c, _, _ in LANGUAGE_PROFILES if c != "global"} | {c for c, _ in UI_LANGUAGES}
        self.assertEqual(codes, {"zh", "zh-tw", "yue", "en", "ja", "ko", "ru", "pt", "es", "fr", "de", "id", "vi", "th", "tr", "ar"})

        readme_codes = {"zh", "en", "ja", "ko", "ru", "pt", "es"}
        readme_files = {
            c: (ROOT / "README.md" if c == "zh" else ROOT / "docs" / "i18n" / f"README_{c.upper()}.md")
            for c in readme_codes
        }

        default_txt = (ROOT / "README.md").read_text(encoding="utf-8")
        self.assertIn("多引擎", default_txt)
        self.assertIn("**简体中文**", default_txt)
        self.assertFalse((ROOT / "README_ZH.md").exists(), "Duplicate README_ZH.md should not clutter repo root")

        for key, path in readme_files.items():
            self.assertTrue(path.is_file(), f"Missing README for {key}: {path}")
            self.assertTrue(path.name.isascii(), f"Non-ASCII README name: {path.name}")
            txt = path.read_text(encoding="utf-8")
            self.assertIn(f"v{vc_eval.__version__}", txt, f"Version mismatch in {path}")
            for other in sorted(readme_codes):
                if other == key:
                    continue
                target_name = "README.md" if other == "zh" else f"README_{other.upper()}.md"
                self.assertIn(target_name, txt, f"Missing switcher link {target_name} in {path}")
            for img_rel in re.findall(r'<img\s+src="([^"]+)"', txt):
                resolved_img = (path.parent / img_rel).resolve()
                self.assertTrue(resolved_img.is_file(), f"Broken image in {path}: {img_rel} -> {resolved_img}")

    def test_v0180_authenticity_wavlm_sv_and_target_voice_slot(self) -> None:
        """v0.18.0: 13 engines (authenticity + wavlm_sv), Target Reference Voice slot, and new R&D rules."""
        import copy
        from unittest import mock

        import soundfile as sf
        from PySide6.QtWidgets import QApplication

        from vc_eval.audio_io import AudioData
        from vc_eval.engines import get_all_plugins, get_plugin
        from vc_eval.engines.base import EvalStageContext
        from vc_eval.engines.p10_speaker import SpeakerCAMPPPlugin
        from vc_eval.engines.p12_authenticity import AuthenticityPlugin
        from vc_eval.engines.p13_wavlm_sv import WavLMSVPlugin
        from vc_eval.gui.tab_compare import CompareTab
        from vc_eval.i18n import get_ui_language, set_ui_language
        from vc_eval.metrics_authenticity import _resolve_real_label_index
        from vc_eval.scoring import build_actionable_recommendations

        # 1. Auto-discovered engine registry (>= 13)
        plugins = get_all_plugins(force_reload=True)
        self.assertGreaterEqual(len(plugins), 13)
        keys = {p.spec.key for p in plugins}
        self.assertIn("authenticity", keys)
        self.assertIn("wavlm_sv", keys)
        self.assertIsNotNone(get_plugin("authenticity"))
        self.assertIsNotNone(get_plugin("wavlm_sv"))

        # Label resolver sanity check
        self.assertEqual(_resolve_real_label_index({"0": "fake", "1": "real"}), 1)
        self.assertEqual(_resolve_real_label_index({"0": "bonafide", "1": "spoof"}), 0)

        # 2. AuthenticityPlugin scoring & diagnostics (mocked offline)
        auth_p = AuthenticityPlugin()
        r_real = _make_sample("RealLike", 4.0, 0.0)
        r_real.raw_metrics.update({"auth_real_prob": 0.94, "auth_real_p20": 0.88, "auth_real_min": 0.82})
        s_real = auth_p.normalize_scores(r_real, self.cfg)["authenticity"]
        self.assertGreater(s_real, 4.5)
        self.assertEqual(auth_p.check_diagnostics(r_real), [])

        r_fake = _make_sample("VocoderTrace", 3.2, 0.0)
        r_fake.raw_metrics.update({"auth_real_prob": 0.25, "auth_real_p20": 0.12, "auth_real_min": 0.08})
        s_fake = auth_p.normalize_scores(r_fake, self.cfg)["authenticity"]
        self.assertLess(s_fake, 2.2)
        self.assertTrue(any("AI 合成" in d for d in auth_p.check_diagnostics(r_fake)))

        # 3. WavLMSVPlugin run_stage (with source + target ref) & SpeakerCAMPPPlugin target blending
        wlm_p = WavLMSVPlugin()
        spk_p = SpeakerCAMPPPlugin()

        # Backward compatibility when tgt_speaker_sim is absent
        r_no_tgt = _make_sample("NoTarget", 3.8, 0.0)
        r_no_tgt.raw_metrics.update({"timbre_consistency_mean": 0.85, "timbre_consistency_min": 0.80, "src_speaker_sim": 0.25})
        s_no_tgt = spk_p.normalize_scores(r_no_tgt, self.cfg)["campp"]
        r_with_low_tgt = _make_sample("WithLowTarget", 3.8, 0.0)
        r_with_low_tgt.raw_metrics.update({
            "timbre_consistency_mean": 0.85,
            "timbre_consistency_min": 0.80,
            "src_speaker_sim": 0.25,
            "tgt_speaker_sim": 0.22,
        })
        s_low_tgt = spk_p.normalize_scores(r_with_low_tgt, self.cfg)["campp"]
        self.assertIsNotNone(s_no_tgt)
        self.assertLess(s_low_tgt, s_no_tgt)

        # Mocked WavLM run_stage verifying target_path embedding comparison
        class _FakeWavLM:
            def extract_embedding(self, wav, sr=16000):
                val = float(np.mean(wav))
                return np.array([1.0, val], dtype=np.float32)

            def evaluate(self, wav, sr=16000, src_emb=None, tgt_emb=None):
                return {
                    "wavlm_consistency_mean": 0.91,
                    "wavlm_consistency_min": 0.86,
                    "wavlm_src_sim": 0.52 if src_emb is not None else None,
                    "wavlm_tgt_sim": 0.88 if tgt_emb is not None else None,
                }

        with tempfile.TemporaryDirectory() as tmp:
            td = Path(tmp)
            src_wav = td / "src.wav"
            tgt_wav = td / "tgt.wav"
            vc_wav = td / "vc.wav"
            for p in (src_wav, tgt_wav, vc_wav):
                sf.write(str(p), np.ones(16000, dtype=np.float32) * 0.1, 16000, subtype="PCM_16")

            a_src = AudioData(path=str(src_wav), name="Src", waveform_16k=np.ones(16000, dtype=np.float32) * 0.1, waveform_orig=np.ones(16000, dtype=np.float32) * 0.1, orig_sr=16000, duration_sec=1.0, wav16k_path=str(src_wav), wav48k_path=str(src_wav))
            a_tgt = AudioData(path=str(tgt_wav), name="Tgt", waveform_16k=np.ones(16000, dtype=np.float32) * 0.5, waveform_orig=np.ones(16000, dtype=np.float32) * 0.5, orig_sr=16000, duration_sec=1.0, wav16k_path=str(tgt_wav), wav48k_path=str(tgt_wav))
            a_vc = AudioData(path=str(vc_wav), name="VC", waveform_16k=np.ones(16000, dtype=np.float32) * 0.4, waveform_orig=np.ones(16000, dtype=np.float32) * 0.4, orig_sr=16000, duration_sec=1.0, wav16k_path=str(vc_wav), wav48k_path=str(vc_wav))

            r_vc = _make_sample("VC", 3.8, 0.0)
            ctx = EvalStageContext(
                cfg=self.cfg,
                device="cpu",
                seed=42,
                language="en",
                eval_items=[{"name": "VC", "source_path": str(src_wav), "target_path": str(tgt_wav)}],
                audios=[a_vc],
                results=[r_vc],
                audio_by_resolved={str(src_wav.resolve()): a_src, str(tgt_wav.resolve()): a_tgt},
                check_cancel=lambda: None,
                emit=lambda _m: None,
            )
            with mock.patch("vc_eval.metrics_wavlm_sv.WavLMSpeakerMetric", return_value=_FakeWavLM()):
                wlm_p.run_stage(ctx)
            self.assertEqual(r_vc.raw_metrics.get("wavlm_tgt_sim"), 0.88)
            s_wlm = wlm_p.normalize_scores(r_vc, self.cfg)["wavlm_sv"]
            self.assertGreater(s_wlm, 4.0)

            # 4. Actionable R&D recommendations for AI synthetic trace & low target match
            prev_ui = get_ui_language()
            app = QApplication.instance() or QApplication([])
            try:
                set_ui_language("zh")
                r_bad = _make_sample("BadTargetAndSynth", 3.0, 0.0)
                r_bad.raw_metrics.update({
                    "auth_real_prob": 0.28,
                    "auth_real_min": 0.10,
                    "tgt_speaker_sim": 0.35,
                    "wavlm_tgt_sim": 0.58,
                })
                recs = build_actionable_recommendations(r_bad)
                titles = " | ".join(x["title"] for x in recs)
                self.assertIn("AI 合成味", titles)
                self.assertIn("目标参考音色贴合度", titles)

                # 5. CompareTab Target Reference Voice UI slot in both Mode 1 and Mode 2
                cfg_copy = copy.deepcopy(self.cfg)
                tab = CompareTab(cfg_copy)
                self.assertIsNotNone(tab.target_card)
                self.assertTrue(tab.sec_target_ref.isVisibleTo(tab))
                tab.target_card.set_file(str(tgt_wav))
                app.processEvents()
                self.assertEqual(tab.target_card.file_path, str(tgt_wav.resolve()))
                self.assertIn("tgt.wav", tab.sec_target_ref.btn_header.text())
                tab._set_mode(2)
                self.assertFalse(tab.sec_target_ref.isHidden())
                tab.target_card.clear()
                tab.close()
            finally:
                set_ui_language(prev_ui)

    def test_v0230_waveform_scrub_sync_and_onset_alignment(self) -> None:
        """v0.23.0: 4th sharex waveform scrub bar achieves 1:1 playhead sync + energy cross-correlation onset alignment."""
        import soundfile as sf
        from PySide6.QtWidgets import QApplication

        from vc_eval.audio_io import compute_speech_onset_offsets
        from vc_eval.gui.debug_charts import TimelineChartWidget
        from vc_eval.scoring import SampleEvalResult

        sr = 16000
        # Distinctive 3-pulse speech-like AM burst train starting at 0.50s (src) vs 1.75s (delayed by +1.25s)
        t_sig = np.linspace(0.0, 5.0, sr * 5, endpoint=False, dtype=np.float32)
        env = (
            (np.exp(-((t_sig - 0.8) ** 2) / 0.04)
             + 0.7 * np.exp(-((t_sig - 2.1) ** 2) / 0.06)
             + 1.1 * np.exp(-((t_sig - 3.6) ** 2) / 0.05))
            * (0.5 + 0.5 * np.sin(2 * np.pi * 4.0 * t_sig))
        ).astype(np.float32)
        src_body = (0.45 * np.sin(2 * np.pi * 240.0 * t_sig) * env).astype(np.float32)
        wav_src = np.concatenate([np.zeros(int(0.50 * sr), dtype=np.float32), src_body])
        wav_del = np.concatenate([np.zeros(int(1.75 * sr), dtype=np.float32), src_body])

        with tempfile.TemporaryDirectory() as tmp:
            p_src = Path(tmp) / "src.wav"
            p_del = Path(tmp) / "delayed.wav"
            sf.write(str(p_src), wav_src, sr, subtype="PCM_16")
            sf.write(str(p_del), wav_del, sr, subtype="PCM_16")

            r_src = SampleEvalResult(name="SourceRef", path=str(p_src), is_source=True)
            r_src.dsp = {"duration_sec": round(len(wav_src) / sr, 2), "head_lead_sec": 0.50}
            r_src.timelines = {"utmos": [{"start": 1.0, "end": 5.0, "score": 3.5}], "clarity": [], "timbre": []}

            r_del = SampleEvalResult(name="DelayedVC", path=str(p_del), is_source=False)
            r_del.dsp = {"duration_sec": round(len(wav_del) / sr, 2), "head_lead_sec": 1.75}
            r_del.timelines = {"utmos": [{"start": 2.25, "end": 6.25, "score": 3.2}], "clarity": [], "timbre": []}

            offs = compute_speech_onset_offsets([r_src, r_del])
            self.assertAlmostEqual(offs["SourceRef"], 0.0, delta=0.01)
            self.assertAlmostEqual(offs["DelayedVC"], 1.25, delta=0.05)

            app = QApplication.instance() or QApplication([])
            chart = TimelineChartWidget()
            chart.plot_timelines([r_src, r_del])
            chart.show()
            app.processEvents()

            self.assertFalse(chart.btn_toggle_sidebar.isVisible())
            self.assertEqual(len(chart._axes), 4)
            self.assertEqual(chart._axes[3].get_xlim(), chart._axes[0].get_xlim())

            # 1:1 coaxial playhead sync across all 4 axes & waveform knob
            chart.set_playhead_position(str(p_src), 3000, int(len(wav_src) / sr * 1000))
            self.assertEqual(len(chart._play_markers), 4)
            for pm in chart._play_markers:
                self.assertAlmostEqual(float(pm.get_xdata()[0]), 3.0, delta=0.001)
            self.assertIsNotNone(chart._wave_knob)
            self.assertAlmostEqual(float(chart._wave_knob.get_xdata()[0]), 3.0, delta=0.001)

            # Enable onset alignment: DelayedVC curve shifts left by ~1.25s & Tab switch adjusts seek time cleanly
            seeks = []
            chart.seek_play_requested.connect(lambda p, n, s: seeks.append((p, n, s)))
            chart.btn_align_onset.setChecked(True)
            app.processEvents()
            del_ut_x = float(chart._series_artists["DelayedVC"]["ut_pts"][0][0])
            src_ut_x = float(chart._series_artists["SourceRef"]["ut_pts"][0][0])
            self.assertAlmostEqual(del_ut_x, src_ut_x, delta=0.06)

            chart.switch_to_sample_name("DelayedVC")
            self.assertTrue(seeks)
            self.assertEqual(seeks[-1][1], "DelayedVC")
            self.assertAlmostEqual(float(seeks[-1][2]), 3.0 + float(offs["DelayedVC"]), delta=0.06)

            # Reverse mapping from raw file playback position back to aligned timeline X
            chart.set_playhead_position(str(p_del), int(round(seeks[-1][2] * 1000)), int(len(wav_del) / sr * 1000))
            self.assertAlmostEqual(float(chart._playhead_sec), 3.0, delta=0.06)
            chart.close()

    def test_v0240_hover_guide_popovers_and_blind_before_after_preview(self) -> None:
        """v0.24.0: Reusable HoverGuideButton popovers across 6 workspaces + Blind before/after rank preview table."""
        import copy
        from PySide6.QtWidgets import QApplication

        from vc_eval.gui.guides import get_feature_guide
        from vc_eval.gui.tab_batch import BatchTab
        from vc_eval.gui.tab_blind import BlindCalibrationTab, build_blind_before_after_rows
        from vc_eval.gui.tab_compare import CompareTab
        from vc_eval.gui.tab_env import EnvModelsTab
        from vc_eval.gui.tab_history import HistoryTab
        from vc_eval.gui.widgets import HoverGuideButton
        from vc_eval.i18n import get_ui_language, set_ui_language

        prev_ui = get_ui_language()
        try:
            # 1. All 6 feature guides contain rich before/after tables in both ZH & EN
            keys = ("blind", "timeline", "weights", "batch", "history", "models")
            for lang in ("zh", "en"):
                set_ui_language(lang)
                for k in keys:
                    g = get_feature_guide(k)
                    self.assertTrue(g.get("title"), f"missing title for {lang}/{k}")
                    self.assertIn("<table", g.get("html", ""), f"missing comparison table for {lang}/{k}")

            set_ui_language("zh")
            app = QApplication.instance() or QApplication([])

            # 2. All 6 UI areas mount HoverGuideButton & popover stays inside screen availableGeometry
            cmp_tab = CompareTab(copy.deepcopy(self.cfg))
            batch_tab = BatchTab(copy.deepcopy(self.cfg), lambda: {}, lambda: {}, lambda: "zh")
            blind_tab = BlindCalibrationTab(copy.deepcopy(self.cfg), lambda: [], lambda: {}, lambda: "zh")
            hist_tab = HistoryTab()
            env_tab = EnvModelsTab(copy.deepcopy(self.cfg))

            guide_btns = [
                cmp_tab.timeline_widget.btn_guide,
                cmp_tab.btn_weights_guide,
                batch_tab.btn_guide,
                blind_tab.btn_guide,
                hist_tab.btn_guide,
                env_tab.btn_guide,
            ]
            for idx, btn in enumerate(guide_btns):
                self.assertIsInstance(btn, HoverGuideButton)
                self.assertEqual(btn._guide_key, ("timeline", "weights", "batch", "blind", "history", "models")[idx])

            blind_tab.resize(960, 680)
            blind_tab.show()
            app.processEvents()
            blind_tab.btn_guide.show_popover_now()
            pop = blind_tab.btn_guide._popover
            self.assertIsNotNone(pop)
            self.assertTrue(pop.isVisible())
            avail = (QApplication.screenAt(pop.pos()) or QApplication.primaryScreen()).availableGeometry()
            self.assertGreaterEqual(pop.x(), avail.left())
            self.assertGreaterEqual(pop.y(), avail.top())
            self.assertLessEqual(pop.x() + pop.width(), avail.right() + 2)
            self.assertLessEqual(pop.y() + pop.height(), avail.bottom() + 2)
            blind_tab.btn_guide.hide_popover()
            self.assertFalse(pop.isVisible())

            # 3. Blind before/after score & rank preview calculation + HTML rendering
            with tempfile.TemporaryDirectory() as tmp:
                p1 = str((Path(tmp) / "m1.wav").resolve())
                p2 = str((Path(tmp) / "m2.wav").resolve())
                p3 = str((Path(tmp) / "m3.wav").resolve())
                cache = {
                    p1: {"name": "ModelA_Clear", "path": p1, "dim_naturalness": 4.2, "dim_acoustic": 3.5, "dim_intelligibility": 4.8, "dim_stability": 4.1, "total_score": 4.1},
                    p2: {"name": "ModelB_Loud", "path": p2, "dim_naturalness": 3.8, "dim_acoustic": 4.7, "dim_intelligibility": 3.2, "dim_stability": 4.0, "total_score": 3.99},
                    p3: {"name": "ModelC_Mid", "path": p3, "dim_naturalness": 3.4, "dim_acoustic": 3.4, "dim_intelligibility": 3.5, "dim_stability": 3.4, "total_score": 3.42},
                }
                trials = [
                    {"left_path": p1, "left_name": "ModelA_Clear", "right_path": p2, "right_name": "ModelB_Loud", "vote": "A"},
                    {"left_path": p2, "left_name": "ModelB_Loud", "right_path": p3, "right_name": "ModelC_Mid", "vote": "B"},
                    {"left_path": p1, "left_name": "ModelA_Clear", "right_path": p3, "right_name": "ModelC_Mid", "vote": "A"},
                ]
                old_w = {"naturalness": 0.30, "acoustic": 0.30, "intelligibility": 0.20, "stability": 0.20}
                new_w = {"naturalness": 0.45, "acoustic": 0.05, "intelligibility": 0.40, "stability": 0.10}
                rows = build_blind_before_after_rows(cache, trials, old_w, new_w)
                self.assertEqual(len(rows), 3)
                self.assertEqual(rows[0]["name"], "ModelA_Clear")
                self.assertGreater(rows[0]["delta"], 0.2)

                blind_tab.eval_cache = cache
                blind_tab.trials = trials
                blind_tab._finish_calibration()
                cal_html = blind_tab.txt_cal.toHtml()
                self.assertIn("应用前 vs 应用后", cal_html)
                self.assertIn("ModelA_Clear", cal_html)
                self.assertIn("ModelB_Loud", cal_html)

            for w in (cmp_tab, batch_tab, blind_tab, hist_tab, env_tab):
                w.close()
        finally:
            set_ui_language(prev_ui)

    def test_v0190_ui_no_clipping_and_scroll_clearance(self) -> None:
        """v0.19.0: Horizontal scrollbars never occlude timeline pills/anomaly chips and tables have anti-clipping widths."""
        import copy
        from PySide6.QtCore import Qt
        from PySide6.QtWidgets import QApplication

        from vc_eval.gui.debug_charts import TimelineChartWidget
        from vc_eval.gui.styles import APP_QSS
        from vc_eval.gui.tab_compare import CompareTab
        from vc_eval.i18n import get_ui_language, set_ui_language

        self.assertIn("QScrollBar:horizontal", APP_QSS)
        app = QApplication.instance() or QApplication([])
        prev_ui = get_ui_language()
        try:
            set_ui_language("zh")
            chart = TimelineChartWidget()
            chart.setStyleSheet(APP_QSS)
            chart.resize(980, 680)

            samples = []
            for idx in range(7):
                nm = f"LongSampleName_{idx}_CalibratedVoice" if idx > 0 else "OriginalSourceReferenceVoice"
                r = _make_sample(nm, 3.8 - 0.1 * idx, 0.0, is_source=(idx == 0))
                r.timelines = {
                    "utmos": [{"start": float(t), "end": float(t + 2), "score": 1.6 if idx == 1 and t % 4 == 0 else 4.0} for t in range(0, 24, 2)],
                    "clarity": [{"start": float(t), "end": float(t + 0.5), "score": 1.4 if idx == 1 and t in (2, 4, 6, 8, 10, 12, 14, 16, 18, 20) else 3.9, "mid_hnr": -3.0 if idx == 1 and t in (2, 4, 6, 8, 10, 12, 14, 16, 18, 20) else 2.2, "smear_pct": 40.0 if idx == 1 and t in (2, 4, 6, 8, 10, 12, 14, 16, 18, 20) else 0.0} for t in range(24)],
                    "timbre": [{"start": float(t), "end": float(t + 2), "sim": 0.90} for t in range(0, 24, 2)],
                }
                samples.append(r)

            chart.plot_timelines(samples)
            chart.switch_to_sample_index(2)  # LongSampleName_1_CalibratedVoice (12+ anomalies)
            chart.show()
            for _ in range(4):
                app.processEvents()

            self.assertGreater(chart.anom_scroll.horizontalScrollBar().maximum(), 0)
            self.assertGreater(chart.pill_scroll.horizontalScrollBar().maximum(), 0)
            self.assertGreaterEqual(len(chart._anom_buttons), 10)
            self.assertGreaterEqual(chart.anom_scroll.viewport().height(), chart._anom_buttons[0][1].height())
            first_pill = next(iter(chart._pills.values()))
            self.assertGreaterEqual(chart.pill_scroll.viewport().height(), first_pill.btn_main.height())
            chart.close()

            set_ui_language("en")
            tab = CompareTab(copy.deepcopy(self.cfg))
            self.assertGreaterEqual(tab.tbl_rank.columnWidth(0), 56)
            self.assertGreaterEqual(tab.tbl_rank.columnWidth(2), 50)
            self.assertGreaterEqual(tab.tbl_rank.columnWidth(5), 62)
            self.assertGreaterEqual(tab.vc_list.table.columnWidth(1), 52)
            tab.close()
        finally:
            set_ui_language(prev_ui)

    def test_v0200_fair_source_baseline_and_bandwidth_guard(self) -> None:
        """v0.20.0: Unified Source-vs-VC rulers & HF bandwidth/MidHNR/boom guards prevent muffled VC > Source inversion."""
        sw = self.cfg.get("sub_weights", {})
        self.assertEqual(sw.get("g1_authenticity"), 0.06)
        g1_sum = sum(float(sw[k]) for k in ("g1_utmos", "g1_scoreq", "g1_nisqa_tts", "g1_audiobox", "g1_authenticity"))
        self.assertAlmostEqual(g1_sum, 1.0, places=4)

        src = _make_sample("SourceCleanMic", 3.9, 0.0, is_source=True)
        src.asr_text = "今天天气不错我们一起测试语音"
        src.raw_metrics.pop("asr_cer", None)
        src.raw_metrics.update({
            "utmosv2_mos": 2.96,
            "utmosv2_p20": 2.53,
            "nisqa_mos": 4.60,
            "nisqa_tts_mos": 4.07,
            "aes_pq": 7.31,
            "aes_ce": 4.97,
            "scoreq_mos": 3.23,
            "scoreq_p20": 3.19,
            "auth_real_prob": 0.91,
            "auth_real_p20": 1.0,
            "dns_sig": 3.72,
            "dns_bak": 4.05,
            "squim_stoi": 0.992,
            "squim_pesq": 3.21,
            "squim_sisdr": 20.88,
            "emotion_consistency": 0.81,
        })
        src.dsp.update({
            "effective_bw98_hz": 7523.0,
            "mid_hnr_db": 2.03,
            "wet_smear_pct": 17.1,
            "band_low_60_300_pct": 35.8,
        })

        # Over-denoised / narrowband VC: higher raw noise-gate metrics + 100% auth_real_prob + 0.0 CER
        vc = _make_sample("MuffledNoiseGatedVC", 3.9, 0.0, is_source=False)
        vc.asr_text = "今天天气不错我们一起测试语音"
        vc.raw_metrics.update({
            "utmosv2_mos": 2.48,
            "utmosv2_p20": 1.97,
            "nisqa_mos": 4.85,
            "nisqa_tts_mos": 4.11,
            "aes_pq": 7.46,
            "aes_ce": 5.32,
            "scoreq_mos": 3.18,
            "scoreq_p20": 3.00,
            "auth_real_prob": 1.0,
            "auth_real_p20": 1.0,
            "dns_sig": 3.79,
            "dns_bak": 4.18,
            "squim_stoi": 0.996,
            "squim_pesq": 3.69,
            "squim_sisdr": 23.46,
            "asr_cer": 0.0,
            "asr_ref_mode": "source_asr",
            "src_speaker_sim": 0.07,
            "emotion_src_sim": 0.88,
            "emotion_consistency": 0.78,
            "prosody_f0_corr": 0.61,
            "prosody_energy_corr": 0.94,
        })
        vc.dsp.update({
            "effective_bw98_hz": 3680.0,
            "mid_hnr_db": -1.02,
            "wet_smear_pct": 11.7,
            "band_low_60_300_pct": 71.2,
        })

        compute_scores(src, self.cfg)
        compute_scores(vc, self.cfg)
        self.assertGreater(src.total_score, vc.total_score)
        self.assertGreater(src.dim_scores["intelligibility"], vc.dim_scores["intelligibility"])
        self.assertGreater(src.dim_scores["acoustic"], vc.dim_scores["acoustic"])
        self.assertGreaterEqual(src.engine_scores["emotion"], 4.5)

    def test_v0210_perf_tooltip_handshake_and_emotion_floor(self) -> None:
        """v0.21.0: High-contrast tooltips, clean player label, two-way single-instance ACK, offline guard, & emotion floor."""
        import os
        from unittest import mock
        import soundfile as sf
        from PySide6.QtCore import QUrl
        from PySide6.QtNetwork import QLocalServer
        from PySide6.QtWidgets import QApplication

        import gui_app
        from vc_eval.engines.p11_emotion import Emotion2VecPlugin
        from vc_eval.gui.styles import APP_QSS
        from vc_eval.gui.widgets import AudioPlayerBar
        from vc_eval.net_env import get_optimal_inference_profile, local_hf_offline_guard

        # 1. QToolTip & QComboBox QAbstractItemView explicit contrast rules
        self.assertIn("QToolTip", APP_QSS)
        self.assertIn("color: #FFFFFF", APP_QSS)
        self.assertIn("QComboBox QAbstractItemView", APP_QSS)

        # 2. Inference profile & offline HF guard
        prof = get_optimal_inference_profile("cpu")
        self.assertGreaterEqual(prof["cpu_threads"], 2)
        self.assertGreaterEqual(prof["utmos_batch_size"], 4)
        self.assertGreaterEqual(prof["hf_batch_size"], 4)

        prev_hf = os.environ.pop("HF_HUB_OFFLINE", None)
        try:
            with local_hf_offline_guard(True):
                self.assertEqual(os.environ.get("HF_HUB_OFFLINE"), "1")
                self.assertEqual(os.environ.get("TRANSFORMERS_OFFLINE"), "1")
            self.assertIsNone(os.environ.get("HF_HUB_OFFLINE"))
        finally:
            if prev_hf is not None:
                os.environ["HF_HUB_OFFLINE"] = prev_hf

        # 3. Single-instance two-way ACK handshake (isolated test socket key via real lightweight subprocess server)
        import subprocess
        import sys

        app = QApplication.instance() or QApplication([])
        test_key = f"voice_eval_test_sock_{os.getpid()}"

        def _spawn_test_server(reply_ok: bool) -> subprocess.Popen:
            srv_code = (
                "import sys\n"
                "from PySide6.QtCore import QCoreApplication, QTimer\n"
                "from PySide6.QtNetwork import QLocalServer\n"
                "app = QCoreApplication([])\n"
                "srv = QLocalServer()\n"
                f"k = {test_key!r}\n"
                "QLocalServer.removeServer(k)\n"
                "assert srv.listen(k)\n"
                "def on_conn():\n"
                "    c = srv.nextPendingConnection()\n"
                "    if not c:\n"
                "        return\n"
                "    c.waitForReadyRead(200)\n"
                f"    if {reply_ok!r}:\n"
                "        c.write(b'OK\\n')\n"
                "        c.flush()\n"
                "        c.waitForBytesWritten(200)\n"
                "    c.close()\n"
                "    QTimer.singleShot(50, app.quit)\n"
                "srv.newConnection.connect(on_conn)\n"
                "QTimer.singleShot(4000, app.quit)\n"
                "print('READY', flush=True)\n"
                "app.exec()\n"
            )
            proc = subprocess.Popen(
                [sys.executable, "-c", srv_code],
                stdout=subprocess.PIPE,
                stderr=subprocess.PIPE,
                text=True,
                creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
            )
            ready = proc.stdout.readline().strip() if proc.stdout else ""
            self.assertEqual(ready, "READY")
            return proc

        p_ok = _spawn_test_server(reply_ok=True)
        try:
            with mock.patch.object(gui_app, "SINGLE_INSTANCE_KEY", test_key):
                self.assertTrue(gui_app._try_activate_existing_instance([]))
        finally:
            p_ok.communicate(timeout=3)
            QLocalServer.removeServer(test_key)

        # Silent/zombie server that does not reply OK must NOT hijack startup
        p_dead = _spawn_test_server(reply_ok=False)
        try:
            with mock.patch.object(gui_app, "SINGLE_INSTANCE_KEY", test_key):
                self.assertFalse(gui_app._try_activate_existing_instance([]))
        finally:
            p_dead.communicate(timeout=3)
            QLocalServer.removeServer(test_key)

        # 4. AudioPlayerBar lbl_now omits static start timestamp
        with tempfile.TemporaryDirectory() as tmp:
            wp = Path(tmp) / "p.wav"
            sf.write(str(wp), np.zeros(8000, dtype=np.float32), 16000, subtype="PCM_16")
            bar = AudioPlayerBar()
            bar.play_file(str(wp), label="SampleA", start_sec=4.829)
            self.assertIn("SampleA", bar.lbl_now.text())
            self.assertNotIn("00:04", bar.lbl_now.text())
            bar.stop()
            bar.player.setSource(QUrl())
            bar.close()
            app.processEvents()

        # 5. Expressive cross-timbre emotion floor protects natural dynamic voices from 1.00 floor
        emo_p = Emotion2VecPlugin()
        r_dyn = _make_sample("ExpressiveWarmer", 3.7, 0.0)
        r_dyn.dsp["f0_dynamic_std_st"] = 7.18
        r_dyn.raw_metrics.update({"emotion_src_sim": 0.155, "emotion_consistency": 0.394, "prosody_energy_corr": 0.907})
        s_dyn = emo_p.normalize_scores(r_dyn, self.cfg)["emotion"]
        self.assertGreaterEqual(s_dyn, 2.6)

        r_robot = _make_sample("FlatRobot", 3.2, 0.0)
        r_robot.dsp["f0_dynamic_std_st"] = 0.45
        r_robot.raw_metrics.update({"emotion_src_sim": 0.155, "emotion_consistency": 0.394, "prosody_energy_corr": 0.30})
        s_robot = emo_p.normalize_scores(r_robot, self.cfg)["emotion"]
        self.assertLess(s_robot, 1.5)

    def test_v0220_overview_layout_sync_and_voicemod_calibration(self) -> None:
        """v0.22.0: Plan A full-width table, two-way sync, global sidebar toggle, and accent/glitch penalties."""
        import copy
        from PySide6.QtCore import Qt
        from PySide6.QtWidgets import QApplication
        import soundfile as sf

        from vc_eval.audio_io import AudioData, compute_dsp_stats
        from vc_eval.gui.tab_compare import CompareTab
        from vc_eval.i18n import get_ui_language, set_ui_language
        from vc_eval.scoring import assign_grade, build_actionable_recommendations, compute_scores

        # 1. Verify hf_glitch_per_10s DSP detector catches HF impulse spikes vs clean tone
        sr = 16000
        t = np.linspace(0, 2.0, sr * 2, endpoint=False, dtype=np.float32)
        clean_wav = (0.15 * np.sin(2 * np.pi * 220 * t)).astype(np.float32)
        glitch_wav = clean_wav.copy()
        for idx in range(4000, len(glitch_wav) - 100, 3200):
            glitch_wav[idx : idx + 20] += (0.35 * np.sin(2 * np.pi * 6200 * t[:20])).astype(np.float32)
        with tempfile.TemporaryDirectory() as tmp:
            p_clean = Path(tmp) / "clean_voice.wav"
            p_glitch = Path(tmp) / "glitch_voice.wav"
            sf.write(str(p_clean), clean_wav, sr, subtype="PCM_16")
            sf.write(str(p_glitch), np.clip(glitch_wav, -1.0, 1.0), sr, subtype="PCM_16")
            st_clean = compute_dsp_stats(AudioData(str(p_clean), "clean", clean_wav, clean_wav, sr, 2.0, str(p_clean), str(p_clean)))
            st_glitch = compute_dsp_stats(AudioData(str(p_glitch), "glitch", glitch_wav, glitch_wav, sr, 2.0, str(p_glitch), str(p_glitch)))
            self.assertGreater(st_glitch["hf_glitch_per_10s"], st_clean["hf_glitch_per_10s"] + 15.0)

            # 2. Scoring calibration: accent drift + 10% CER + local dip + noisy/limiter must pull bad sample below clean calibrated VC
            src = _make_sample("SourceRef_Original", 3.9, 0.0, is_source=True)
            src.audio_path = str(p_clean)
            src.path = str(p_clean)
            src.asr_text = "我们一起测试语音清晰度"
            src.raw_metrics.pop("asr_cer", None)
            src.dsp.update({"effective_bw98_hz": 7523.0, "mid_hnr_db": 2.0, "band_low_60_300_pct": 35.8, "peak_db": -10.6})
            compute_scores(src, self.cfg)

            vc_good = _make_sample("Calibrated_LongSample_Good", 3.7, 0.02)
            vc_good.path = str(p_clean)
            vc_good.raw_metrics.update({
                "utmosv2_mos": 2.81, "utmosv2_p20": 2.40, "utmosv2_min": 2.10,
                "auth_real_prob": 1.0, "auth_real_p20": 1.0, "auth_real_min": 1.0,
                "dns_bak": 4.20, "prosody_f0_corr": 0.55, "prosody_energy_corr": 0.92,
                "emotion_src_sim": 0.80, "emotion_consistency": 0.85,
            })
            vc_good.dsp.update({"effective_bw98_hz": 5500.0, "mid_hnr_db": 1.2, "band_low_60_300_pct": 52.0, "peak_db": -9.0})
            compute_scores(vc_good, self.cfg)

            vc_accent_noisy = _make_sample("AccentNoisy_Mod_SuperLongFilenameTest", 3.7, 0.10)
            vc_accent_noisy.path = str(p_glitch)
            vc_accent_noisy.raw_metrics.update({
                "utmosv2_mos": 2.48, "utmosv2_p20": 1.47, "utmosv2_min": 0.87,
                "nisqa_tts_mos": 3.68, "auth_real_prob": 0.909, "auth_real_p20": 1.0, "auth_real_min": 0.0,
                "dns_sig": 3.59, "dns_bak": 3.89, "squim_stoi": 0.99,
                "prosody_f0_corr": 0.33, "prosody_energy_corr": 0.93,
                "emotion_src_sim": 0.84, "emotion_consistency": 0.88,
            })
            vc_accent_noisy.dsp.update({
                "effective_bw98_hz": 4565.0, "mid_hnr_db": 2.99, "band_low_60_300_pct": 57.0,
                "peak_db": -0.11, "hf_glitch_per_10s": 25.0,
            })
            compute_scores(vc_accent_noisy, self.cfg)

            self.assertLess(vc_accent_noisy.engine_scores["asr"], 3.1)
            self.assertLessEqual(vc_accent_noisy.dim_scores["intelligibility"], vc_accent_noisy.engine_scores["asr"] + 0.25)
            self.assertLess(vc_accent_noisy.engine_scores["prosody"], 3.15)
            self.assertGreater(vc_good.total_score, vc_accent_noisy.total_score + 0.45)
            self.assertEqual(assign_grade(vc_accent_noisy.total_score)[0], "C")
            recs = build_actionable_recommendations(vc_accent_noisy, source=src)
            titles = " | ".join(r["title"] for r in recs)
            self.assertTrue("口音" in titles or "Accent" in titles)
            self.assertTrue("杂音" in titles or "Micro-Noise" in titles)

            # 3. GUI Plan A verification: 9-col full-width table, double-click play, two-way sync, sort_by_rank, global sidebar toggle
            app = QApplication.instance() or QApplication([])
            prev_ui = get_ui_language()
            set_ui_language("zh")
            try:
                tab = CompareTab(copy.deepcopy(self.cfg))
                tab.setMinimumSize(1240, 720)
                tab.resize(1280, 820)
                # Load VC list in reverse order (AccentNoisy first, Calibrated second)
                tab.vc_list.add_paths([str(p_glitch), str(p_clean)])
                tab.results = [src, vc_accent_noisy, vc_good]
                tab.show()
                tab._render_results()
                for _ in range(4):
                    app.processEvents()

                self.assertEqual(tab.tbl_rank.columnCount(), 9)
                self.assertGreaterEqual(tab.tbl_rank.columnWidth(1), 200)
                self.assertTrue(tab.vc_list.btn_sort_rank.isEnabled())

                # Double-click rank row triggers play_requested
                played = []
                tab.play_requested.connect(lambda p, n: played.append((p, n)))
                tab.tbl_rank.cellDoubleClicked.emit(1, 1)
                self.assertEqual(len(played), 1)
                self.assertEqual(played[0][1], vc_good.name)

                # Right table row selection syncs left list + insight combobox
                tab.tbl_rank.selectRow(2)  # vc_accent_noisy
                app.processEvents()
                sel_left = tab.vc_list.table.selectionModel().selectedRows()
                self.assertTrue(sel_left)
                self.assertEqual(
                    Path(tab.vc_list.table.item(sel_left[0].row(), 0).data(Qt.UserRole)).resolve(),
                    Path(p_glitch).resolve(),
                )
                self.assertEqual(tab.cmb_insight_target.currentText(), vc_accent_noisy.name)

                # Sort sidebar by rank (#1 Calibrated_LongSample_Good first)
                tab.vc_list.sort_by_rank()
                items_after = tab.vc_list.get_items()
                self.assertEqual(Path(items_after[0][0]).resolve(), Path(p_clean).resolve())

                # Global sidebar toggle works across any sub-tab
                self.assertTrue(tab._sidebar.isVisible())
                tab.btn_global_sidebar.click()
                app.processEvents()
                self.assertFalse(tab._sidebar.isVisible())
                self.assertIn("展开", tab.btn_global_sidebar.text())
                tab.btn_global_sidebar.click()
                app.processEvents()
                self.assertTrue(tab._sidebar.isVisible())
                tab.close()
            finally:
                set_ui_language(prev_ui)

    def test_v0250_audio_player_architecture_and_weights_blind_bridge(self) -> None:
        """v0.25.0: PortAudio stereo playback architecture, equal-loudness limiter, presets, blind bridge & session safety."""
        import copy
        from unittest import mock
        from PySide6.QtWidgets import QApplication

        from gui_app import VCEvalMainWindow
        from vc_eval.audio_io import ensure_playable_audio_path
        from vc_eval.audio_player import PortAudioPlayer, compute_equal_loudness_gain, list_audio_output_devices
        from vc_eval.gui.session import WEIGHT_PRESET_MAP, save_ui_language_only
        from vc_eval.gui.widgets import AudioPlayerBar
        from vc_eval.i18n import get_ui_language, set_ui_language

        prev_ui = get_ui_language()
        try:
            with tempfile.TemporaryDirectory() as tmp:
                td = Path(tmp)
                # 1. ensure_playable_audio_path converts 32-bit float WAV to stereo PCM_16 while keeping 16k PCM_16 direct
                wav_pcm = td / "ok_16k.wav"
                sf.write(str(wav_pcm), np.zeros(4000, dtype=np.float32), 16000, subtype="PCM_16")
                self.assertEqual(Path(ensure_playable_audio_path(str(wav_pcm))).resolve(), wav_pcm.resolve())

                wav_f32 = td / "float32_high.wav"
                sf.write(str(wav_f32), np.zeros(8000, dtype=np.float32), 48000, subtype="FLOAT")
                converted = Path(ensure_playable_audio_path(str(wav_f32)))
                self.assertNotEqual(converted.resolve(), wav_f32.resolve())
                info_c = sf.info(str(converted))
                self.assertEqual(info_c.subtype, "PCM_16")
                self.assertEqual(info_c.channels, 2)

                # 2. Device enumeration excludes unstable WDM-KS on Windows
                devs = list_audio_output_devices(refresh=False)
                for d in devs:
                    self.assertNotIn("WDM-KS", d.hostapi)
                    self.assertGreater(d.max_channels, 0)

                # 3. PortAudioPlayer deterministic stereo render, bidirectional equal-loudness gain, limiter & loop wrap
                g_quiet = compute_equal_loudness_gain(-34.0, enabled=True)
                g_loud = compute_equal_loudness_gain(-10.0, enabled=True)
                self.assertGreater(g_quiet, 1.5)
                self.assertLessEqual(g_quiet, 3.0)
                self.assertAlmostEqual(g_loud, 0.2135, delta=0.02)

                pa = PortAudioPlayer()
                tone = np.full((16000, 2), 0.7, dtype=np.float32)
                pa.load_decoded_for_render(tone, 16000, path="mem.wav", rms_db=-34.0)
                pa.set_equal_loudness(True)
                pa.set_loop_range_ms((200, 400))  # frames [3200, 6400)
                blk = pa.render_frames(4000)
                self.assertEqual(blk.shape, (4000, 2))
                self.assertEqual(blk.dtype, np.float32)
                # Peak limited cleanly < 0.98 even with >2.5x boost
                self.assertLessEqual(float(np.max(np.abs(blk))), 0.98)
                # Loop wrapped back into [200ms, 400ms)
                self.assertGreaterEqual(pa.position_ms, 200)
                self.assertLess(pa.position_ms, 400)

                # Graceful Qt fallback when sounddevice.OutputStream raises
                sf.write(str(td / "s1.wav"), np.zeros(8000, dtype=np.float32), 16000, subtype="PCM_16")
                sf.write(str(td / "s2.wav"), np.zeros(8000, dtype=np.float32), 16000, subtype="PCM_16")
                with mock.patch("sounddevice.OutputStream", side_effect=RuntimeError("mock pa failure")):
                    ok_pa, err_pa = pa.load_and_play(str(td / "s1.wav"))
                    self.assertFalse(ok_pa)
                    self.assertTrue(bool(err_pa))
                pa.close()

                # 4. AudioPlayerBar device dropdown, loop clear, playback_state_changed, cleanup
                app = QApplication.instance() or QApplication([])
                bar = AudioPlayerBar()
                self.assertGreaterEqual(bar.cmb_device.count(), 2)
                states = []
                bar.playback_state_changed.connect(lambda p, st: states.append((p, st)))
                bar.set_loop_range(1.0, 2.0)
                self.assertIsNotNone(bar._loop_range_ms)
                bar.clear_loop_range()
                self.assertIsNone(bar._loop_range_ms)
                bar.cleanup()

                # 5. Weight presets, blind bridge auto-import, tbl_trials click & save_ui_language_only protection
                set_ui_language("zh")
                cfg_copy = copy.deepcopy(self.cfg)
                cfg_copy.setdefault("runtime", {})["ui_language"] = "zh"
                win = VCEvalMainWindow(cfg_copy, initial_page=0)
                cmp_t = win.tab_compare
                blind_t = win.tab_blind

                self.assertEqual(cmp_t.get_weight_source(), "default")
                cmp_t.apply_preset("entertainment")
                self.assertEqual(cmp_t.get_weight_source(), "preset:entertainment")
                self.assertAlmostEqual(cmp_t.get_current_weights()["naturalness"], WEIGHT_PRESET_MAP["entertainment"]["naturalness"], places=3)

                # Adding 2 samples enables 1-click import CTA & transitions cleanly into BlindCalibrationTab
                cmp_t.vc_list.add_paths([str(td / "s1.wav"), str(td / "s2.wav")])
                self.assertIn("1 题", cmp_t.lbl_blind_ready.text())
                cmp_t.btn_go_blind.click()
                app.processEvents()
                self.assertEqual(win.stack.currentIndex(), 2)
                self.assertEqual(len(blind_t.trials), 1)

                # Verify save_ui_language_only preserves factory weights even when session weights differ
                cfg_file = td / "config.yaml"
                cfg_file.write_text(yaml.safe_dump(self.cfg, allow_unicode=True, sort_keys=False), encoding="utf-8")
                save_ui_language_only(cfg_file, "en")
                reloaded = yaml.safe_load(cfg_file.read_text(encoding="utf-8"))
                self.assertEqual(reloaded["runtime"]["ui_language"], "en")
                self.assertAlmostEqual(reloaded["weights"]["naturalness"], 0.30, places=3)

                win.close()
        finally:
            set_ui_language(prev_ui)

    def test_v0260_singing_engines_weights_and_timeline_anomaly_callout(self) -> None:
        """v0.26.0: 15-engine registry with SingMOS-Pro & Singing Pitch, Singing Mode presets, and in-chart red-X callout."""
        import copy
        from PySide6.QtWidgets import QApplication

        from vc_eval.engines import get_all_plugins, get_default_engines_for_language
        from vc_eval.engines.p14_singmos import SingMOSPlugin
        from vc_eval.engines.p15_sing_pitch import SingingPitchPlugin
        from vc_eval.gui.debug_charts import TimelineChartWidget
        from vc_eval.gui.tab_compare import CompareTab
        from vc_eval.i18n import get_ui_language, set_ui_language
        from vc_eval.metrics_sing_pitch import compute_singing_pitch_metrics
        from vc_eval.metrics_singmos import SingMOSProModel, convert_s3prl_singmos_state_dict
        from vc_eval.scoring import SampleEvalResult, compute_scores

        prev_ui = get_ui_language()
        try:
            # 1. Auto-discovered engines (>=15 historical baseline, now 18) + Speech vs Singing default routing
            plugins = get_all_plugins(force_reload=True)
            self.assertGreaterEqual(len(plugins), 18)
            keys = {p.spec.key for p in plugins}
            self.assertIn("singmos", keys)
            self.assertIn("sing_pitch", keys)

            sp_def = get_default_engines_for_language("zh", preset="all", content_type="speech")
            self.assertFalse(sp_def["singmos"])
            self.assertFalse(sp_def["sing_pitch"])

            sg_def = get_default_engines_for_language("zh", preset="all", content_type="singing")
            self.assertTrue(sg_def["singmos"])
            self.assertTrue(sg_def["sing_pitch"])
            self.assertFalse(sg_def["nisqa_tts"])
            self.assertFalse(sg_def["authenticity"])

            # 2. Pure PyTorch SingMOS-Pro key converter maps strictly onto torchaudio wav2vec2_model
            dummy_m = SingMOSProModel()
            tgt_keys = set(dummy_m.backbone.state_dict().keys())
            fake_raw = {
                "ssl_model.ssl_model.model.feature_extractor.conv_layers.0.0.weight": dummy_m.backbone.feature_extractor.conv_layers[0].conv.weight,
                "ssl_model.ssl_model.model.encoder.pos_conv.0.weight_g": dummy_m.backbone.encoder.transformer.pos_conv_embed.conv.parametrizations.weight.original0,
                "ssl_model.ssl_model.model.encoder.pos_conv.0.weight_v": dummy_m.backbone.encoder.transformer.pos_conv_embed.conv.parametrizations.weight.original1,
                "domain_emb.weight": dummy_m.domain_emb.weight,
                "decoder.net.0.weight": dummy_m.decoder.net[0].weight,
            }
            bb_sd, dom_sd, dec_sd = convert_s3prl_singmos_state_dict(fake_raw, target_backbone_keys=tgt_keys)
            self.assertIn("feature_extractor.conv_layers.0.conv.weight", bb_sd)
            self.assertIn("encoder.transformer.pos_conv_embed.conv.parametrizations.weight.original0", bb_sd)
            self.assertIn("weight", dom_sd)
            self.assertIn("net.0.weight", dec_sd)

            # 3. Singing Pitch wide-range 65-1100Hz: +12 st octave shift scores high; off-key crack scores low
            sr = 16000
            t = np.linspace(0.0, 2.5, int(sr * 2.5), endpoint=False, dtype=np.float32)
            f_src = 261.63 * np.exp(0.012 * np.sin(2 * np.pi * 5.0 * t))
            src_wav = (0.30 * np.sin(2 * np.pi * np.cumsum(f_src) / sr)).astype(np.float32)
            f_oct = 523.25 * np.exp(0.012 * np.sin(2 * np.pi * 5.0 * t))  # exact +12 semitones up!
            oct_wav = (0.30 * np.sin(2 * np.pi * np.cumsum(f_oct) / sr)).astype(np.float32)
            f_bad = np.where((t > 0.8) & (t < 1.8), 261.63 * (2 ** (3.5 / 12.0)), 261.63)
            bad_wav = (0.30 * np.sin(2 * np.pi * np.cumsum(f_bad) / sr)).astype(np.float32)

            p_oct = compute_singing_pitch_metrics(oct_wav, src_wav_16k=src_wav)
            p_bad = compute_singing_pitch_metrics(bad_wav, src_wav_16k=src_wav)
            self.assertEqual(p_oct["sing_octave_shift_st"], 12.0)
            self.assertGreater(p_oct["sing_rpa_50c"], 92.0)
            self.assertLess(p_oct["sing_f0_rmse_st"], 0.30)
            self.assertLess(p_bad["sing_rpa_50c"], 65.0)
            self.assertGreater(p_bad["sing_f0_rmse_st"], 1.3)

            sp_plugin = SingingPitchPlugin()
            sm_plugin = SingMOSPlugin()
            r_good = _make_sample("GoodSinger", 4.0, 0.0)
            r_good.raw_metrics.update(p_oct)
            r_good.raw_metrics.update({"singmos_mos": 4.35, "singmos_p20": 4.15, "singmos_min": 3.9})

            r_bad = _make_sample("OffKeySinger", 3.6, 0.0)
            r_bad.raw_metrics.update(p_bad)
            r_bad.raw_metrics.update({"singmos_mos": 2.45, "singmos_p20": 2.05, "singmos_min": 1.65})

            self.assertGreater(sp_plugin.normalize_scores(r_good, self.cfg)["sing_pitch"], 4.4)
            self.assertLess(sp_plugin.normalize_scores(r_bad, self.cfg)["sing_pitch"], 2.8)
            self.assertGreater(sm_plugin.normalize_scores(r_good, self.cfg)["singmos"], 4.2)
            self.assertTrue(any("跑调" in d for d in sp_plugin.check_diagnostics(r_bad)))
            self.assertTrue(any("SingMOS-Pro" in d for d in sm_plugin.check_diagnostics(r_bad)))

            sing_cfg = copy.deepcopy(self.cfg)
            sing_cfg.setdefault("runtime", {})["content_type"] = "singing"
            compute_scores(r_good, sing_cfg)
            compute_scores(r_bad, sing_cfg)
            self.assertGreater(r_good.total_score, r_bad.total_score + 0.5)

            # 4. CompareTab Speech <-> Singing toggle auto-switches engines & 35/25/10/30 weights
            set_ui_language("zh")
            app = QApplication.instance() or QApplication([])
            cmp_tab = CompareTab(copy.deepcopy(self.cfg))
            self.assertEqual(cmp_tab.get_content_type(), "speech")
            cmp_tab.cmb_content_type.setCurrentIndex(1)
            app.processEvents()
            self.assertEqual(cmp_tab.get_content_type(), "singing")
            self.assertEqual(cmp_tab.get_weight_source(), "preset:singing")
            self.assertAlmostEqual(cmp_tab.get_current_weights()["stability"], 0.30, places=3)
            self.assertTrue(cmp_tab.engine_checks["singmos"].isChecked())
            self.assertTrue(cmp_tab.engine_checks["sing_pitch"].isChecked())
            cmp_tab.close()

            # 5. TimelineChartWidget in-chart floating red-X hover callout & halo highlight
            chart = TimelineChartWidget()
            r_tl = SampleEvalResult(name="VocalVC", path="v.wav")
            r_tl.dsp = {"duration_sec": 12.0}
            r_tl.timelines = {
                "utmos": [{"start": 0.0, "end": 4.0, "score": 4.1}, {"start": 4.0, "end": 8.0, "score": 1.65}, {"start": 8.0, "end": 12.0, "score": 3.9}],
                "clarity": [{"start": 2.0, "end": 2.5, "score": 1.5, "mid_hnr": -2.8, "smear_pct": 42.0}],
                "timbre": [{"start": 0.0, "end": 4.0, "sim": 0.90}, {"start": 4.0, "end": 8.0, "sim": 0.63}],
            }
            chart.plot_timelines([r_tl])
            chart.resize(960, 560)
            chart.show()
            app.processEvents()

            near = chart._find_nearest_axis_anomaly(0, 6.0, 1.65, focus_name="VocalVC")
            self.assertIsNotNone(near)
            chart._show_anom_callout(near)
            app.processEvents()
            self.assertTrue(chart._anom_callout.isVisible())
            self.assertTrue(chart._anom_halos[0].get_visible())
            self.assertIn("6.0s", chart._anom_callout_lbl.text())
            self.assertIn("VocalVC", chart._anom_callout_lbl.text())
            crect = chart.canvas.rect()
            self.assertGreaterEqual(chart._anom_callout.x(), 0)
            self.assertLessEqual(chart._anom_callout.x() + chart._anom_callout.width(), crect.width() + 2)

            chart._show_anom_callout(None)
            self.assertFalse(chart._anom_callout.isVisible())
            self.assertFalse(chart._anom_halos[0].get_visible())
            chart.close()
        finally:
            set_ui_language(prev_ui)

    def test_v0270_modern_combobox_styling(self) -> None:
        """v0.27.0: Material 3 vector chevron QComboBox styling, rounded popup & width guards."""
        import copy
        from pathlib import Path

        from PySide6.QtCore import Qt
        from PySide6.QtWidgets import QApplication, QComboBox, QStyledItemDelegate

        import gui_app as gui_mod
        from vc_eval.gui.styles import APP_QSS, apply_app_theme, polish_combobox

        assets_dir = Path(gui_mod.__file__).resolve().parent / "assets"
        for svg_name in (
            "chevron_down.svg",
            "chevron_down_blue.svg",
            "chevron_up_blue.svg",
            "chevron_down_disabled.svg",
        ):
            p = assets_dir / svg_name
            self.assertTrue(p.is_file(), f"Missing chevron SVG asset: {p}")
            self.assertIn("<svg", p.read_text(encoding="utf-8"))

        for token in (
            "__CHEVRON_DOWN__",
            "__CHEVRON_DOWN_BLUE__",
            "__CHEVRON_UP_BLUE__",
            "__CHEVRON_DOWN_DISABLED__",
        ):
            self.assertNotIn(token, APP_QSS)

        self.assertIn("QComboBox::drop-down", APP_QSS)
        self.assertIn("QComboBox::down-arrow", APP_QSS)
        self.assertIn("QComboBox#TopLangCombo", APP_QSS)
        self.assertIn("QComboBox#PlayerDeviceCombo", APP_QSS)
        self.assertIn("QComboBox QAbstractItemView::item", APP_QSS)

        # Ensure url(...) uses forward slashes even on Windows
        for line in APP_QSS.splitlines():
            if "image: url(" in line:
                self.assertNotIn("\\", line)

        app = QApplication.instance() or QApplication([])
        apply_app_theme(app)
        flt1 = getattr(app, "_vc_combo_filter", None)
        self.assertIsNotNone(flt1)
        apply_app_theme(app)
        self.assertIs(getattr(app, "_vc_combo_filter", None), flt1)

        cmb = QComboBox()
        cmb.addItems(["Short", "Very Long Output Device Endpoint Name (Virtual Audio Cable)"])
        cmb.setFixedWidth(120)
        polish_combobox(cmb)
        self.assertTrue(cmb.property("_vc_modern_combo"))
        self.assertEqual(cmb.cursor().shape(), Qt.PointingHandCursor)
        self.assertIsInstance(cmb.view().itemDelegate(), QStyledItemDelegate)
        popup = cmb.view().window()
        if popup is not None and popup is not cmb.window():
            self.assertTrue(popup.testAttribute(Qt.WA_TranslucentBackground))
        self.assertGreater(cmb.view().minimumWidth(), 120)
        cmb.close()

        win = gui_mod.VCEvalMainWindow(copy.deepcopy(self.cfg), initial_page=0)
        self.assertEqual(win.cmb_ui_lang.objectName(), "TopLangCombo")
        self.assertGreaterEqual(win.cmb_ui_lang.width(), 104)
        self.assertEqual(win.player_bar.cmb_device.objectName(), "PlayerDeviceCombo")
        self.assertGreaterEqual(win.player_bar.cmb_device.width(), 172)
        win.close()

    def test_v0280_full_multilingual_i18n_and_zero_clipping(self) -> None:
        """v0.28.0: 100% 4-language parity (en/zh/ja/ko), localized diagnostics/guides, and zero UI clipping."""
        import copy
        import re

        from PySide6.QtWidgets import QApplication, QCheckBox, QComboBox, QLabel, QPushButton, QTableWidget, QWidget

        import gui_app as gui_mod
        from vc_eval.engines import get_all_plugins, get_score_columns
        from vc_eval.gui.guides import get_feature_guide
        from vc_eval.gui.styles import apply_app_theme
        from vc_eval.i18n import (
            TRANSLATIONS,
            get_ui_language,
            localize_diagnostic,
            set_ui_language,
            tr_engine_meta,
            tr_score_col,
        )

        base_keys = set(TRANSLATIONS["en"])
        for lang in ("zh", "ja", "ko"):
            self.assertEqual(set(TRANSLATIONS[lang]), base_keys, f"i18n key parity mismatch in {lang}")

        cjk_re = re.compile(r"[\u4e00-\u9fff]")
        prev_ui = get_ui_language()
        app = QApplication.instance() or QApplication([])
        apply_app_theme(app)

        try:
            for lang in ("en", "ja", "ko", "zh"):
                set_ui_language(lang)
                for feat in ("blind", "timeline", "weights", "batch", "history", "models"):
                    g = get_feature_guide(feat)
                    self.assertTrue(g.get("title") and g.get("html"))
                for p in get_all_plugins():
                    nm, bg, src = tr_engine_meta(p.spec.key, p.spec.name, p.spec.language_badge, p.spec.source_label)
                    self.assertTrue(nm and bg and src)
                    if lang == "en":
                        self.assertFalse(cjk_re.search(nm + bg + src), f"CJK in EN engine meta {p.spec.key}")
                for col in get_score_columns():
                    hdr, tip = tr_score_col(col.key, col.header, col.tooltip)
                    self.assertTrue(hdr and tip)
                    if lang == "en":
                        self.assertFalse(cjk_re.search(hdr + tip), f"CJK in EN score col {col.key}")

            set_ui_language("en")
            for zh_diag in (
                "高频有效带宽偏窄 (3680 Hz < 4.2 kHz)",
                "高频带宽偏窄/易发闷 (98% 能量截止 3680 Hz)",
                "存在削波爆音风险 (Clipping 1.25%)",
                "人声中高频谐波发糊/带痰感 (0.7–3.5kHz 谐噪比 -0.8 dB，最差20% -6.2 dB，请到【秒级排障曲线】点红叉跳听)",
                "句首前 0.35s 存在底噪/唇齿杂音峰值 (-41.0 dBFS)",
                "句尾后 0.42s 存在按键/环境杂音峰值 (-39.5 dBFS)",
                "检测到较明显的 AI 合成/声码器伪影痕迹 (真人拟真度=34.0%)",
                "歌声存在明显跑调偏移 (RMSE 1.85 半音 · ±50音分命中 52.0%)",
                "峰值逼近 0 dBFS 硬限幅临界，易产生毛刺与削波听感",
            ):
                en_diag = localize_diagnostic(zh_diag)
                self.assertNotEqual(en_diag, zh_diag)
                self.assertFalse(cjk_re.search(en_diag), f"Untranslated CJK in diag: {en_diag}")

            for lang in ("en", "ja", "ko", "zh"):
                set_ui_language(lang)
                cfg = copy.deepcopy(self.cfg)
                cfg.setdefault("runtime", {})["ui_language"] = lang
                win = gui_mod.VCEvalMainWindow(cfg, initial_page=0)
                win.resize(1340, 820)
                win.show()
                app.processEvents()

                dev_combos = {
                    win.player_bar.cmb_device,
                    win.tab_wizard.cmb_rec_mic,
                    win.tab_wizard.cmb_play_dev,
                    win.tab_wizard.cmb_rec_dev,
                    win.tab_wizard.cmb_rec_dev_2,
                    win.tab_wizard.cmb_web_lang,
                    win.cmb_ui_lang,
                }
                ls = win.tab_compare._left_scroll
                self.assertLessEqual(
                    ls.widget().sizeHint().width(),
                    ls.viewport().width() + 4,
                    f"Sidebar overflow in lang={lang}",
                )

                for p in range(6):
                    win._switch_page(p)
                    app.processEvents()
                    page = win.stack.currentWidget()
                    containers = []
                    if p == 0:
                        for st in range(win.tab_compare.res_tabs.count()):
                            win.tab_compare.res_tabs.setCurrentIndex(st)
                            app.processEvents()
                            containers.append(page)
                    elif p == 5:
                        for st in range(win.tab_wizard.step_stack.count()):
                            win.tab_wizard._goto_step(st)
                            app.processEvents()
                            containers.append(page)
                    else:
                        containers.append(page)

                    for root_w in containers:
                        for w in root_w.findChildren(QWidget):
                            if not w.isVisible():
                                continue
                            if lang == "en" and isinstance(w, (QPushButton, QLabel, QCheckBox)):
                                txt = (w.text() or "").strip()
                                if txt:
                                    self.assertFalse(cjk_re.search(txt), f"CJK leak in EN ({p}): {txt}")
                            if isinstance(w, QPushButton):
                                txt = (w.text() or "").strip()
                                if txt and "\n" not in txt:
                                    need = w.fontMetrics().horizontalAdvance(txt.replace("&&", "&")) + 8
                                    self.assertLessEqual(need, w.width() + 2, f"Clipped button in {lang}: {txt}")
                            elif lang == "en" and isinstance(w, QComboBox) and w not in dev_combos and not w.property("_vc_is_audio_dev"):
                                self.assertFalse(cjk_re.search(w.currentText() or ""))
                            elif isinstance(w, QTableWidget):
                                for c in range(w.columnCount()):
                                    hi = w.horizontalHeaderItem(c)
                                    if hi and hi.text():
                                        if lang == "en":
                                            self.assertFalse(cjk_re.search(hi.text()), f"CJK table hdr: {hi.text()}")
                                        need = w.fontMetrics().horizontalAdvance(hi.text()) + 8
                                        cw = w.columnWidth(c)
                                        if cw > 0:
                                            self.assertLessEqual(need, cw + 2, f"Clipped col in {lang}: {hi.text()}")

                win.player_bar.stop()
                win.close()
        finally:
            set_ui_language(prev_ui)

    def test_v0290_timeline_focus_lock_solo_and_point_callout(self) -> None:
        """v0.29.0: Strict active-voice focus lock, normal-node hover callout, Solo Active & 3-row timeline."""
        from types import SimpleNamespace
        from PySide6.QtWidgets import QApplication

        from vc_eval.gui.debug_charts import TimelineChartWidget
        from vc_eval.gui.styles import APP_QSS
        from vc_eval.i18n import get_ui_language, set_ui_language

        app = QApplication.instance() or QApplication([])
        prev_ui = get_ui_language()
        try:
            set_ui_language("zh")
            chart = TimelineChartWidget()
            chart.setStyleSheet(APP_QSS)
            chart.resize(960, 620)
            chart.show()

            ra = _make_sample("VoiceA", 3.5, 0.0, is_source=False)
            ra.dsp = {"duration_sec": 16.0}
            ra.timelines = {
                "utmos": [
                    {"start": 0.0, "end": 4.0, "score": 4.2},
                    {"start": 4.0, "end": 8.0, "score": 1.7},
                    {"start": 8.0, "end": 12.0, "score": 4.1},
                    {"start": 12.0, "end": 16.0, "score": 4.0},
                ],
                "clarity": [{"start": 1.0, "end": 1.5, "score": 4.0, "mid_hnr": 2.5, "smear_pct": 0.0}],
                "timbre": [{"start": 0.0, "end": 4.0, "sim": 0.92}],
            }
            rb = _make_sample("VoiceB", 3.9, 0.0, is_source=False)
            rb.dsp = {"duration_sec": 16.0}
            rb.timelines = {
                "utmos": [
                    {"start": 0.0, "end": 4.0, "score": 4.0},
                    {"start": 4.0, "end": 8.0, "score": 3.8},
                    {"start": 8.0, "end": 12.0, "score": 1.6},
                    {"start": 12.0, "end": 16.0, "score": 4.1},
                ],
                "clarity": [
                    {"start": 5.5, "end": 6.0, "score": 3.9, "mid_hnr": 2.0, "smear_pct": 0.0},
                    {"start": 13.75, "end": 14.25, "score": 1.4, "mid_hnr": -3.1, "smear_pct": 42.0},
                ],
                "timbre": [{"start": 0.0, "end": 4.0, "sim": 0.94}],
            }

            chart.plot_timelines([ra, rb])
            app.processEvents()
            self.assertTrue(chart.cmb_play_target.isHidden())
            self.assertTrue(chart.btn_ab_only.isHidden())

            chart.switch_to_sample_name("VoiceB")
            app.processEvents()
            self.assertEqual(chart.cmb_play_target.currentText(), "VoiceB")

            # 1. Background sample red-X scatters must be hidden when focused on VoiceB
            self.assertTrue(chart._series_artists["VoiceA"]["scatters"])
            for sc in chart._series_artists["VoiceA"]["scatters"]:
                self.assertFalse(sc.get_visible())
            for sc in chart._series_artists["VoiceB"]["scatters"]:
                self.assertTrue(sc.get_visible())

            # 2. Hovering right over VoiceA's 6.0s red-X must NOT leak VoiceA anomaly details
            leaked_anom = chart._find_nearest_axis_anomaly(
                0, 6.0, 1.7, focus_name=chart._active_focus_name()
            )
            self.assertIsNone(leaked_anom)

            # 3. Hovering VoiceB's normal 6.0s node keeps VoiceB locked & shows normal-node callout
            chart._on_mouse_move(
                SimpleNamespace(inaxes=chart._axes[0], xdata=6.0, ydata=3.8, button=1)
            )
            app.processEvents()
            self.assertEqual(chart._active_focus_name(), "VoiceB")
            self.assertIsNone(chart._chart_hovered_name)
            self.assertTrue(chart._anom_callout.isVisible())
            self.assertIsNotNone(chart._hovered_anom)
            self.assertFalse(bool(chart._hovered_anom.get("is_anomaly")))
            callout_txt = chart._anom_callout_lbl.text()
            self.assertIn("VoiceB", callout_txt)
            self.assertNotIn("VoiceA", callout_txt)

            # 4. Solo Active isolates selected voice & auto-follows sample switches
            chart.set_solo_active_mode(True)
            app.processEvents()
            self.assertFalse(chart._series_artists["VoiceA"]["visible"])
            self.assertTrue(chart._series_artists["VoiceB"]["visible"])
            chart.switch_to_sample_name("VoiceA")
            app.processEvents()
            self.assertTrue(chart._series_artists["VoiceA"]["visible"])
            self.assertFalse(chart._series_artists["VoiceB"]["visible"])
            chart.set_solo_active_mode(False)

            # 5. Prev/Next dip stepping updates counter badge (1/2 -> 2/2) & opens red-X callout
            chart.switch_to_sample_name("VoiceB")
            chart.jump_next_anomaly()
            app.processEvents()
            self.assertEqual(chart.lbl_anom_count.text(), "1/2")
            self.assertTrue(chart._anom_callout.isVisible())
            chart.jump_next_anomaly()
            app.processEvents()
            self.assertEqual(chart.lbl_anom_count.text(), "2/2")
            chart.jump_prev_anomaly()
            app.processEvents()
            self.assertEqual(chart.lbl_anom_count.text(), "1/2")

            # 6. 3+ samples reveals A/B Only toggle cleanly
            rc = _make_sample("VoiceC", 4.1, 0.0, is_source=True)
            rc.dsp = {"duration_sec": 16.0}
            rc.timelines = {"utmos": [{"start": 0.0, "end": 4.0, "score": 4.3}]}
            chart.plot_timelines([rc, ra, rb])
            app.processEvents()
            self.assertFalse(chart.btn_ab_only.isHidden())
            chart.close()
        finally:
            set_ui_language(prev_ui)

    def test_v0300_os_locale_detection_and_user_prefs(self) -> None:
        """v0.30.0: Ordered BCP-47 OS language matching (en fallback), auto speech-lang routing & local prefs."""
        import copy
        import tempfile
        from pathlib import Path
        from unittest import mock

        from PySide6.QtWidgets import QApplication

        import gui_app as gui_mod
        import vc_eval.i18n as i18n_mod
        from vc_eval.engine import SerialMultiEngineEvaluator
        from vc_eval.gui.session import load_user_ui_language_pref, save_user_ui_language_pref
        from vc_eval.gui.tab_compare import CompareTab

        # 1. Ordered BCP-47 OS language matching (Scheme A + RFC 4647/CLDR base subtag)
        ui_cases = [
            (["fr-FR", "zh-Hans-CN", "en-US"], "zh"),
            (["en-US", "zh-Hans-CN"], "en"),
            (["zh-Hant-TW", "en-US"], "zh"),
            (["zh_HK.UTF-8"], "zh"),
            (["ja-JP"], "ja"),
            (["ko-KR"], "ko"),
            (["de-DE", "fr-FR"], "en"),
            (["C", "POSIX", ""], "en"),
        ]
        for tags, expected in ui_cases:
            self.assertEqual(
                i18n_mod.detect_system_ui_language(tags),
                expected,
                f"UI locale match mismatch for {tags}",
            )

        # 2. Ordered speech language detection & "auto" resolution
        speech_cases = [
            (["zh-CN"], "zh"),
            (["ru-RU", "en-US"], "ru"),
            (["pt-BR"], "pt"),
            (["es-MX"], "es"),
            (["ja-JP"], "ja"),
            (["ko-KR"], "ko"),
            (["de-DE", "fr-FR"], "de"),
            (["sv-SE", "nb-NO"], "en"),
            (["C"], "en"),
        ]
        for tags, expected in speech_cases:
            self.assertEqual(i18n_mod.detect_system_speech_language(tags), expected)
            self.assertEqual(i18n_mod.resolve_speech_language("auto", tags), expected)
        self.assertEqual(i18n_mod.resolve_speech_language("global", ["zh-CN"]), "global")

        # 3. CompareTab & VoiceEvalEngine honor runtime.language="auto" + ASR auto-routing
        from vc_eval.accelerator import is_qwen3_asr_supported

        qwen3_ok = is_qwen3_asr_supported()
        app = QApplication.instance() or QApplication([])
        prev_ui = i18n_mod.get_ui_language()
        try:
            for mock_tags, exp_lang in [
                (["ja-JP"], "ja"),
                (["sv-SE"], "en"),
                (["zh-CN"], "zh"),
            ]:
                exp_asr = "qwen3_asr" if qwen3_ok else ("asr" if exp_lang == "zh" else "whisper")
                with mock.patch.object(i18n_mod, "get_system_preferred_languages", return_value=mock_tags):
                    cfg_auto = copy.deepcopy(self.cfg)
                    cfg_auto.setdefault("runtime", {})["language"] = "auto"
                    eng = SerialMultiEngineEvaluator(cfg_auto)
                    self.assertEqual(eng.language, exp_lang)
                    for k_asr in ("qwen3_asr", "asr", "whisper"):
                        self.assertEqual(bool(eng.engines.get(k_asr)), k_asr == exp_asr)

                    tab = CompareTab(copy.deepcopy(cfg_auto))
                    self.assertEqual(tab.get_language(), exp_lang)
                    for k_asr in ("qwen3_asr", "asr", "whisper"):
                        self.assertEqual(tab.engine_checks[k_asr].isChecked(), k_asr == exp_asr)
                    self.assertEqual(tab.engine_checks["asr"].isEnabled(), exp_lang == "zh")
                    tab.close()

            # 4. Local .user_prefs.json persistence never touches config.yaml
            with tempfile.TemporaryDirectory() as td_str:
                td = Path(td_str)
                prefs_p = td / "results" / ".user_prefs.json"
                cfg_p = td / "config.yaml"
                cfg_p.write_text("# header comment\nruntime:\n  ui_language: auto\n  language: auto\n", encoding="utf-8")
                before_cfg = cfg_p.read_text(encoding="utf-8")

                self.assertIsNone(load_user_ui_language_pref(prefs_p))
                save_user_ui_language_pref(prefs_p, "ja")
                self.assertEqual(load_user_ui_language_pref(prefs_p), "ja")
                save_user_ui_language_pref(prefs_p, "auto")
                self.assertEqual(load_user_ui_language_pref(prefs_p), "auto")
                self.assertEqual(cfg_p.read_text(encoding="utf-8"), before_cfg)

            # 5. Main window topbar includes Auto (OS) first item (5 items total) & resolves OS locale
            with mock.patch.object(i18n_mod, "get_system_preferred_languages", return_value=["fr-FR", "en-GB"]):
                cfg_win = copy.deepcopy(self.cfg)
                cfg_win.setdefault("runtime", {})["ui_language"] = "auto"
                cfg_win["runtime"]["language"] = "auto"
                win = gui_mod.VCEvalMainWindow(cfg_win, initial_page=0)
                self.assertEqual(win.cmb_ui_lang.count(), 5)
                self.assertEqual(win.cmb_ui_lang.itemData(0), "auto")
                self.assertEqual(win.cmb_ui_lang.currentData(), "auto")
                self.assertEqual(i18n_mod.get_ui_language(), "en")
                self.assertGreaterEqual(win.cmb_ui_lang.width(), 104)
                win.close()
        finally:
            i18n_mod.set_ui_language(prev_ui)

    def test_v0310_beginner_wizard_multimic_and_compare_handoff(self) -> None:
        """v0.31.0: Synchronized multi-loopback, LiveMultiMicSession, beginner Wizard & 1-click Compare handoff."""
        import copy
        import sys
        import tempfile
        import types
        from pathlib import Path
        from unittest import mock

        import soundfile as sf
        from PySide6.QtWidgets import QApplication

        import gui_app as gui_mod
        import vc_eval.capture as cap_mod
        from vc_eval.i18n import get_ui_language, set_ui_language

        sr = 48000
        dur = 0.6
        t = np.arange(int(dur * sr), dtype=np.float32) / float(sr)
        speech_burst = (0.30 * np.sin(2.0 * np.pi * 240.0 * t) * (0.5 + 0.5 * np.sin(2.0 * np.pi * 6.0 * t))).astype(np.float32)

        with tempfile.TemporaryDirectory() as tmp_str:
            td = Path(tmp_str)
            src_wav = td / "src.wav"
            sf.write(str(src_wav), speech_burst, sr, subtype="PCM_16")

            fake_devs = {
                "inputs": [
                    {"index": 0, "name": "Real Mic", "hostapi": "Windows WASAPI", "channels": 1, "is_virtual": False},
                    {"index": 1, "name": "Voicemod Virtual Audio", "hostapi": "Windows WASAPI", "channels": 2, "is_virtual": True},
                    {"index": 2, "name": "VoiceWave Mic Virtual", "hostapi": "Windows WASAPI", "channels": 2, "is_virtual": True},
                ],
                "outputs": [
                    {"index": 3, "name": "CABLE Input (VB-Audio)", "hostapi": "Windows WASAPI", "channels": 2, "is_virtual": True},
                ],
            }

            class _FakeInStream:
                def __init__(self, device=0, samplerate=48000, channels=1, dtype="float32", callback=None):
                    self.device = int(device)
                    self.samplerate = samplerate
                    self.channels = int(channels)
                    self.callback = callback
                    self._pos = 0

                def __enter__(self):
                    if self.callback is not None:
                        amp = 0.35 if self.device == 0 else (0.28 if self.device == 1 else 0.0)
                        blk = (amp * speech_burst[:4096]).reshape(-1, 1)
                        if self.channels > 1:
                            blk = np.repeat(blk, self.channels, axis=1)
                        self.callback(blk, len(blk), None, None)
                    return self

                def __exit__(self, *args):
                    return False

                def read(self, need):
                    total = np.concatenate([np.zeros(int(0.55 * sr), dtype=np.float32), speech_burst, np.zeros(int(1.6 * sr), dtype=np.float32)])
                    end = min(len(total), self._pos + int(need))
                    seg = total[self._pos : end]
                    if len(seg) < int(need):
                        seg = np.pad(seg, (0, int(need) - len(seg)))
                    self._pos += int(need)
                    col = seg.reshape(-1, 1)
                    if self.channels > 1:
                        col = np.repeat(col, self.channels, axis=1)
                    return col, False

            class _FakeOutStream:
                def __init__(self, device=0, samplerate=48000, channels=2, dtype="float32"):
                    pass

                def __enter__(self):
                    return self

                def __exit__(self, *args):
                    return False

                def write(self, data):
                    return None

            fake_sd = types.ModuleType("sounddevice")
            fake_sd.InputStream = _FakeInStream
            fake_sd.OutputStream = _FakeOutStream
            fake_sd.check_input_settings = lambda **kw: None
            fake_sd.check_output_settings = lambda **kw: None

            def _fake_resolve(spec, kind):
                idx = int(spec)
                pool = fake_devs["inputs" if kind == "input" else "outputs"]
                for item in pool:
                    if item["index"] == idx:
                        return idx, item
                raise ValueError(idx)

            with (
                mock.patch.dict(sys.modules, {"sounddevice": fake_sd}),
                mock.patch.object(cap_mod, "list_audio_devices", return_value=fake_devs),
                mock.patch.object(cap_mod, "resolve_device_index", side_effect=_fake_resolve),
            ):
                # 1. run_multi_loopback_clip records 2 virtual mics in one playback pass
                multi_out = cap_mod.run_multi_loopback_clip(src_wav, play_dev=3, rec_devices=[1, 2], sr=sr)
                self.assertEqual(len(multi_out), 2)
                for wav_out, meta in multi_out:
                    self.assertGreater(len(wav_out), int(0.5 * sr))
                    self.assertGreaterEqual(meta["envelope_corr"], 0.70)
                    self.assertIn("latency_ms", meta)

                # 2. LiveMultiMicSession records Source + 2 VC tracks sample-aligned & flags silent track
                sess = cap_mod.LiveMultiMicSession(
                    [("Source Ref", 0, True), ("Voicemod", 1, False), ("VoiceWave", 2, False)],
                    sr=sr,
                )
                sess.start()
                self.assertTrue(sess.is_running)
                live_res = sess.stop_and_save(td / "live_sess", clip_stem="take_01")
                self.assertFalse(sess.is_running)
                self.assertTrue(Path(live_res["source_path"]).is_file())
                self.assertEqual(len(live_res["vc_dirs"]), 2)
                durs = {tr_i["name"]: tr_i["duration_sec"] for tr_i in live_res["tracks"]}
                self.assertEqual(len(set(durs.values())), 1)
                silent_map = {tr_i["name"]: tr_i["silent"] for tr_i in live_res["tracks"]}
                self.assertFalse(silent_map["Source Ref"])
                self.assertFalse(silent_map["Voicemod"])
                self.assertTrue(silent_map["VoiceWave"])

            # 3. Beginner Wizard UI, Step 2 Dual Mode & 1-Click Send to CompareTab
            app = QApplication.instance() or QApplication([])
            prev_ui = get_ui_language()
            try:
                set_ui_language("zh")
                cfg = copy.deepcopy(self.cfg)
                cfg.setdefault("runtime", {})["ui_language"] = "zh"
                win = gui_mod.VCEvalMainWindow(cfg, initial_page=5)
                wiz = win.tab_wizard
                win.resize(1340, 820)
                win.show()
                app.processEvents()

                # Step 1 advanced section starts collapsed; quick-skip jumps to Step 2 Mode A
                self.assertFalse(wiz.sec_s1_adv.body.isVisible())
                wiz.btn_skip_to_live.click()
                app.processEvents()
                self.assertEqual(wiz.step_stack.currentIndex(), 1)
                self.assertEqual(wiz.cap_mode_stack.currentIndex(), 0)

                # Step 2 Mode B works cleanly & tbl_captured has 6 columns including Play button
                wiz._set_capture_mode(1)
                app.processEvents()
                self.assertEqual(wiz.cap_mode_stack.currentIndex(), 1)
                self.assertEqual(wiz.tbl_captured.columnCount(), 6)

                # Register live source + 2 product folders & verify Step 3 -> CompareTab handoff
                wiz._live_source_dir = Path(live_res["source_dir"])
                for vc in live_res["vc_dirs"]:
                    wiz._register_captured_system(vc["name"], vc["dir"], 1, f"0ms · {vc['active_rms_db']:.1f} dBFS")
                wiz.chk_auto_start_batch.setChecked(False)
                wiz._goto_step(2)
                app.processEvents()

                self.assertEqual(wiz.cmb_cmp_clip.currentData(), "take_01")
                wiz.btn_go_compare.click()
                app.processEvents()

                self.assertEqual(win.stack.currentIndex(), 0)
                cmp_t = win.tab_compare
                self.assertEqual(cmp_t.current_mode, 1)
                self.assertEqual(Path(cmp_t.source_card.file_path).resolve(), Path(live_res["source_path"]).resolve())
                loaded_names = [nm for _p, nm in cmp_t.vc_list.get_items()]
                self.assertEqual(loaded_names, ["Voicemod", "VoiceWave"])

                win.player_bar.stop()
                win.close()
            finally:
                set_ui_language(prev_ui)

    def test_v0320_new_perceptual_engines_and_presets(self) -> None:
        """v0.32.0: 18-engine registry (DistillMOS, DNSMOS Pro, SpeechBERTScore) + Golden vs Flagship presets."""
        from unittest import mock

        from vc_eval.engines import get_all_plugins, get_default_engines_for_language, get_plugin
        from vc_eval.engines.p16_distillmos import DistillMOSPlugin
        from vc_eval.engines.p17_dnsmos_pro import DNSMOSProPlugin
        from vc_eval.engines.p18_speech_bert import SpeechBERTPlugin
        from vc_eval.metrics_speech_bert import SpeechBERTScoreMetric
        from vc_eval.net_env import get_dnsmos_pro_weight_path, inspect_models_status

        plugins = get_all_plugins(force_reload=True)
        self.assertEqual(len(plugins), 22)
        keys = {p.spec.key for p in plugins}
        for k in ("distillmos", "dnsmos_pro", "speech_bert", "redimnet2", "qwen3_asr", "aasist3"):
            self.assertIn(k, keys)
            self.assertIsNotNone(get_plugin(k))

        # Tiered presets (v0.46): Core Elite (11) includes DistillMOS/DNSMOS Pro/Qwen3-ASR; Flagship (12) adds Spectra-AASIST3 while legacy SpeechBERT stays off
        std_zh = get_default_engines_for_language("zh", preset="all", content_type="speech")
        flg_zh = get_default_engines_for_language("zh", preset="flagship", content_type="speech")
        self.assertTrue(std_zh["distillmos"])
        self.assertTrue(std_zh["dnsmos_pro"])
        self.assertFalse(std_zh["speech_bert"])
        self.assertTrue(flg_zh["distillmos"])
        self.assertTrue(flg_zh["dnsmos_pro"])
        self.assertTrue(flg_zh["aasist3"])
        self.assertFalse(flg_zh["speech_bert"])

        # Inference check on DistillMOS & DNSMOS Pro + SpeechBERTScore cosine logic
        sr = 16000
        t = np.linspace(0, 2.0, 2 * sr, endpoint=False)
        sig = (0.25 * np.sin(2 * np.pi * 210.0 * t)).astype(np.float32)

        from vc_eval.metrics_distillmos import DistillMOSMetric
        dm = DistillMOSMetric(device="cpu")
        dm_out = dm.evaluate(sig, sr=sr)
        self.assertTrue(1.0 <= dm_out["distillmos_mos"] <= 5.0)
        self.assertTrue(len(dm_out["_timeline"]) >= 1)

        wp = get_dnsmos_pro_weight_path()
        if wp.is_file():
            from vc_eval.metrics_dnsmos_pro import DNSMOSProMetric
            dp = DNSMOSProMetric(wp, device="cpu")
            dp_out = dp.evaluate(sig, sr=sr)
            self.assertTrue(1.0 <= dp_out["dnsmos_pro_mos"] <= 5.0)
            self.assertGreaterEqual(dp_out["dnsmos_pro_var"], 0.0)

        # SpeechBERTScore F1 & score mapping
        sbm = SpeechBERTScoreMetric.__new__(SpeechBERTScoreMetric)
        v1 = np.eye(4, dtype=np.float32)
        v2 = v1.copy()
        res_same = sbm.evaluate_pair(v1, v2)
        self.assertAlmostEqual(res_same["speech_bert_f1"], 1.0, places=3)

        # Model readiness tracking includes new plugins cleanly
        statuses = {x["key"]: x for x in inspect_models_status(force_refresh=True)}
        self.assertTrue(statuses["distillmos"]["ready"])

        # Normalize & diagnostic paths
        r = _make_sample("NewFlag", 3.8, 0.0)
        r.raw_metrics.update({"distillmos_mos": 2.4, "distillmos_min": 1.8, "dnsmos_pro_mos": 2.5, "dnsmos_pro_var": 0.65, "speech_bert_f1": 0.65})
        self.assertLess(DistillMOSPlugin().normalize_scores(r, self.cfg)["distillmos"], 2.5)
        self.assertTrue(DistillMOSPlugin().check_diagnostics(r))
        self.assertTrue(DNSMOSProPlugin().check_diagnostics(r))
        self.assertTrue(SpeechBERTPlugin().check_diagnostics(r))

    def test_v0320_metallic_pitch_formant_click_diagnostics(self) -> None:
        """v0.32.0: Metallic ringing/buzz, F0 octave-jump glitch, LPC formants, streaming chunk clicks & EN localization."""
        from vc_eval.i18n import get_ui_language, localize_diagnostic, set_ui_language
        from vc_eval.voice_diagnostics import (
            compute_metallic_vocoder_profile,
            compute_pitch_and_formant_profile,
            compute_streaming_glitch_profile,
        )

        sr = 16000
        dur = 2.4
        t = np.arange(int(sr * dur), dtype=np.float32) / float(sr)

        # 1. Clean voiced pulse train vs harsh 55Hz ring-mod + high-band comb spike + pitch jump + chunk clicks
        clean = (0.28 * np.sin(2 * np.pi * 150.0 * t) + 0.14 * np.sin(2 * np.pi * 300.0 * t)).astype(np.float32)
        m_clean, _ = compute_metallic_vocoder_profile(clean, sr=sr)

        harsh = clean.copy()
        # High-frequency comb/ringing + 55Hz ring-modulator AM buzz
        harsh = harsh * (0.25 + 0.75 * np.sin(2 * np.pi * 55.0 * t))
        harsh += 0.28 * np.sin(2 * np.pi * 3600.0 * t) + 0.22 * np.sin(2 * np.pi * 4900.0 * t)
        m_harsh, ev_m = compute_metallic_vocoder_profile(harsh, sr=sr)
        self.assertGreater(m_harsh["metallic_harshness_index"], m_clean["metallic_harshness_index"] + 15.0)
        self.assertGreater(m_harsh["vocoder_buzz_index"], 15.0)
        self.assertTrue(len(ev_m) >= 1)

        # 2. Pitch octave jump (140 Hz -> 420 Hz -> 140 Hz abruptly in middle)
        y_jump = np.sin(2 * np.pi * 140.0 * t).astype(np.float32) * 0.28
        mid0, mid1 = int(0.9 * sr), int(1.3 * sr)
        y_jump[mid0:mid1] = np.sin(2 * np.pi * 420.0 * t[mid0:mid1]).astype(np.float32) * 0.28
        p_prof, p_ev = compute_pitch_and_formant_profile(y_jump, sr=sr)
        self.assertGreaterEqual(p_prof["pitch_glitch_count"], 1)
        self.assertTrue(len(p_ev) >= 1)
        self.assertGreater(p_prof["f1_median_hz"], 200.0)

        # 3. Streaming impulsive chunk clicks (2ms high-pass spikes spaced 0.4s apart)
        y_clk = clean.copy() * 0.25
        for sec in (0.4, 0.9, 1.4, 1.9):
            i0 = int(sec * sr)
            y_clk[i0 : i0 + 8] = 0.85 * np.array([1, -1, 1, -1, 1, -1, 1, -1], dtype=np.float32)
        c_prof, c_ev = compute_streaming_glitch_profile(y_clk, sr=sr)
        self.assertGreaterEqual(c_prof["chunk_click_count"], 3)
        self.assertTrue(len(c_ev) >= 3)

        # 4. Perceptual veto penalty & 4-language diagnostic localization (0 CJK in EN)
        r_bad = _make_sample("MetalFail", 3.9, 0.0)
        r_good = _make_sample("CleanWin", 3.9, 0.0)
        r_bad.dsp.update({
            "metallic_harshness_index": 78.0,
            "vocoder_buzz_index": 72.0,
            "pitch_glitch_count": 4,
            "pitch_glitch_pct": 5.5,
            "chunk_click_count": 5,
            "formant_issue": "pitch_only_shift",
            "f0_median_hz": 235.0,
            "formant_f0_mismatch": -0.18,
            "vad_onset_clip_risk": True,
        })
        compute_scores(r_bad, self.cfg)
        compute_scores(r_good, self.cfg)
        self.assertLess(r_bad.total_score, r_good.total_score - 0.25)

        prev_ui = get_ui_language()
        try:
            set_ui_language("en")
            import re
            cjk = re.compile(r"[\u4e00-\u9fff]")
            for diag in r_bad.diagnostics:
                loc = localize_diagnostic(diag)
                self.assertFalse(cjk.search(loc), f"CJK leak in EN diag: {loc}")
        finally:
            set_ui_language(prev_ui)

    def test_v0320_voip_opus_link_simulation(self) -> None:
        """v0.32.0: Real PyAV libopus VoIP link roundtrip (Discord 32k / Game VoIP 24k / Live 48k)."""
        from vc_eval.voip_sim import VOIP_PROFILES, simulate_voip_chain

        self.assertIn("discord_32k", VOIP_PROFILES)
        self.assertIn("game_voip_24k", VOIP_PROFILES)
        sr = 48000
        t = np.arange(sr * 2, dtype=np.float32) / float(sr)
        wav = (0.30 * np.sin(2 * np.pi * 220.0 * t) + 0.12 * np.sin(2 * np.pi * 4500.0 * t)).astype(np.float32)

        out_none, m_none = simulate_voip_chain(wav, sr, profile="none")
        self.assertEqual(len(out_none), len(wav))
        self.assertEqual(m_none["voip_profile"], "none")

        out_32, m_32 = simulate_voip_chain(wav, sr, profile="discord_32k")
        self.assertEqual(len(out_32), len(wav))
        self.assertEqual(m_32["voip_codec"], "opus")
        self.assertEqual(m_32["voip_bitrate_kbps"], 32)
        self.assertGreater(m_32["voip_hf_retention_pct"], 10.0)

        out_24, m_24 = simulate_voip_chain(wav, sr, profile="game_voip_24k")
        self.assertEqual(len(out_24), len(wav))
        self.assertEqual(m_24["voip_bitrate_kbps"], 24)

    def test_v0320_extended_stress_corpus_and_global_languages(self) -> None:
        """v0.32.0: 14 global languages, 13 GAMING_SCRIPTS, S1-S7 extended stress pack, Whisper tiers + Thai CER."""
        from vc_eval.corpus import (
            FLEURS_LANG_MAP,
            GAMING_SCRIPTS,
            apply_vocalization_burst,
            apply_whisper_breath,
            build_gaming_corpus,
            synthesize_game_bgm_bleed,
        )
        from vc_eval.engines import LANGUAGE_PROFILES
        from vc_eval.metrics_whisper import compute_wer_or_cer_diff, resolve_whisper_repo

        codes = {c for c, _, _ in LANGUAGE_PROFILES}
        for need in ("zh", "en", "ru", "pt", "es", "ja", "ko", "fr", "de", "id", "vi", "th", "ar", "global"):
            self.assertIn(need, codes)
            if need != "global":
                self.assertIn(need, GAMING_SCRIPTS)
                self.assertIn(need, FLEURS_LANG_MAP)
                self.assertGreaterEqual(len(GAMING_SCRIPTS[need]), 4)

        self.assertEqual(resolve_whisper_repo("small")[1], "openai/whisper-small")
        self.assertEqual(resolve_whisper_repo("turbo")[1], "openai/whisper-large-v3-turbo")

        err_th, _, kind_th = compute_wer_or_cer_diff("สวัสดีครับ", "สวัสดี", language="th")
        self.assertEqual(kind_th, "CER")
        self.assertGreater(err_th, 0.2)

        sr = 48000
        t = np.arange(sr * 2, dtype=np.float32) / float(sr)
        speech = (0.28 * np.sin(2 * np.pi * 200.0 * t)).astype(np.float32)
        whisp = apply_whisper_breath(speech, sr=sr)
        bgm = synthesize_game_bgm_bleed(len(speech), sr=sr)
        burst = apply_vocalization_burst(speech, sr=sr)
        self.assertEqual(len(whisp), len(speech))
        self.assertEqual(len(bgm), len(speech))
        self.assertEqual(len(burst), len(speech))

        with tempfile.TemporaryDirectory() as tmp:
            td = Path(tmp)
            in_d = td / "raw"
            out_d = td / "ext"
            in_d.mkdir()
            sf.write(in_d / "ja_01.wav", speech, sr, subtype="PCM_16")
            res = build_gaming_corpus(in_d, out_d, language="ja", sr=sr, mode="extended")
            self.assertEqual(res["generated_clips"], 8)
            for sub in ("S5_whisper_breath", "S6_bgm_bleed", "S7_vocalization_burst", "S8_noise_only"):
                self.assertTrue((out_d / sub).is_dir())

    def test_v0320_human_aligner_elo_active_learning_and_self_evolution(self) -> None:
        """v0.32.0: Bradley-Terry Elo, SRCC/KTAU, CV promotion gate, persistent bank, active picker & regional blind."""
        from vc_eval.blind_web import analyze_blind_responses, export_blind_web_bundle
        from vc_eval.human_aligner import (
            evolve_alignment_profile,
            fit_bradley_terry_elo,
            load_evolution_history,
            load_vote_bank,
            suggest_active_blind_pairs,
        )

        # Construct 4 clear samples & synthetic blind votes aligning closely with naturalness+stability
        s1 = compute_scores(_make_sample("ModelA", 4.3, 0.0), self.cfg)
        s2 = compute_scores(_make_sample("ModelB", 3.7, 0.02), self.cfg)
        s3 = compute_scores(_make_sample("ModelC", 3.1, 0.06), self.cfg)
        s4 = compute_scores(_make_sample("ModelD", 2.4, 0.12), self.cfg)
        recs = []
        for idx, r in enumerate((s1, s2, s3, s4)):
            rec = {"name": r.name, "path": r.path, "total_score": r.total_score, "dsp_metallic_harshness_index": idx * 25.0}
            rec.update({f"dim_{k}": v for k, v in r.dim_scores.items()})
            rec.update({f"eng_{k}": v for k, v in r.engine_scores.items()})
            recs.append(rec)

        votes = [
            ("ModelA", "ModelB", "A"),
            ("ModelA", "ModelC", "A"),
            ("ModelA", "ModelD", "A"),
            ("ModelB", "ModelC", "A"),
            ("ModelB", "ModelD", "A"),
            ("ModelC", "ModelD", "A"),
        ]
        bt = fit_bradley_terry_elo(votes, n_bootstrap=40)
        self.assertEqual([x["name"] for x in bt["elo_ranking"]], ["ModelA", "ModelB", "ModelC", "ModelD"])

        with tempfile.TemporaryDirectory() as tmp:
            td = Path(tmp)
            bank_p = td / "vote_bank.json"
            log_p = td / "evo_log.json"
            ev = evolve_alignment_profile(
                recs,
                votes,
                self.cfg,
                region="us_eu",
                persist=True,
                vote_bank_path=bank_p,
                evolution_log_path=log_p,
            )
            self.assertGreaterEqual(ev["srcc_after"], 0.90)
            self.assertGreaterEqual(ev["cv_after_acc"], 80.0)
            self.assertEqual(len(load_vote_bank(bank_p)), 6)
            self.assertEqual(len(load_evolution_history(log_p)), 1)

            # Active disagreement picker excludes voted pairs & returns informative remaining or handles all-voted cleanly
            picks_all = suggest_active_blind_pairs(recs, existing_votes=votes[:2], top_k=4)
            self.assertGreaterEqual(len(picks_all), 2)

            # Regional blind web analysis with multiple participant languages
            sys_a = td / "OurVC"
            sys_b = td / "CompVC"
            sys_a.mkdir()
            sys_b.mkdir()
            sr = 24000
            t = np.arange(sr, dtype=np.float32) / sr
            for i in range(4):
                sf.write(sys_a / f"clip_{i}.wav", 0.25 * np.sin(2 * np.pi * 220 * t), sr, subtype="PCM_16")
                sf.write(sys_b / f"clip_{i}.wav", 0.25 * np.sin(2 * np.pi * 180 * t), sr, subtype="PCM_16")
            bundle = export_blind_web_bundle([("OurVC", str(sys_a)), ("CompVC", str(sys_b))], td / "web", max_pairs=4)
            key_obj = json.loads(Path(bundle["answer_key_json"]).read_text(encoding="utf-8"))
            resp_dir = td / "resps"
            resp_dir.mkdir()
            for r_i, ui_l in enumerate(("ja", "ja", "en", "en")):
                ans = []
                for tr_item in key_obj["trials"]:
                    vote_val = tr_item["expected"] if tr_item.get("is_anchor") else "A"
                    ans.append({"trial_id": tr_item["trial_id"], "vote": vote_val, "swapped": False})
                (resp_dir / f"r_{r_i}.json").write_text(json.dumps({"ui_language": ui_l, "answers": ans}), encoding="utf-8")
            ana = analyze_blind_responses(bundle["answer_key_json"], resp_dir, out_dir=td / "ana")
            self.assertTrue(ana["elo_ranking"])
            self.assertIn("ja", ana["per_language_summaries"])
            self.assertIn("ja", ana["regional_calibrate_csvs"])

    def test_v0320_badcase_html_batch_pareto_trend_and_ci_gate(self) -> None:
        """v0.32.0: Badcase Auto-Miner, HTML battle report, Batch matrix+Pareto, History trend, CI gate & 4-lang GUI."""
        import copy
        import subprocess
        from PySide6.QtWidgets import QApplication

        import gui_app as gui_mod
        from vc_eval.badcase_miner import export_badcase_bundle
        from vc_eval.batch_analytics import build_batch_analytics, export_batch_analytics_files
        from vc_eval.history import build_history_trend_series, evaluate_regression_gate
        from vc_eval.html_report import build_interactive_html_report
        from vc_eval.i18n import get_ui_language, set_ui_language

        with tempfile.TemporaryDirectory() as tmp:
            td = Path(tmp)
            sr = 16000
            t = np.arange(sr * 3, dtype=np.float32) / float(sr)
            wav = (0.25 * np.sin(2 * np.pi * 220.0 * t)).astype(np.float32)

            src_p = td / "src.wav"
            d_our = td / "OurVC"
            d_comp = td / "CompVC"
            d_our.mkdir()
            d_comp.mkdir()
            sf.write(src_p, wav, sr, subtype="PCM_16")
            sf.write(d_our / "en_01_M_S1.wav", wav, sr, subtype="PCM_16")
            sf.write(d_our / "en_02_F_S2.wav", wav, sr, subtype="PCM_16")
            sf.write(d_comp / "en_01_M_S1.wav", wav, sr, subtype="PCM_16")
            sf.write(d_comp / "en_02_F_S2.wav", wav, sr, subtype="PCM_16")
            (d_our / "capture_summary.json").write_text(
                json.dumps({"avg_latency_ms": 42.0, "latency_grade": "S", "process_perf": {"cpu_avg_pct": 11.5}}),
                encoding="utf-8",
            )
            (d_comp / "capture_summary.json").write_text(
                json.dumps({"avg_latency_ms": 88.0, "latency_grade": "A", "process_perf": {"cpu_avg_pct": 22.0}}),
                encoding="utf-8",
            )

            r_src = compute_scores(_make_sample("Source", 4.4, 0.0, is_source=True), self.cfg)
            r_src.path = str(src_p)
            r1 = compute_scores(_make_sample("OurVC/en_01_M_S1.wav", 4.1, 0.01), self.cfg)
            r1.group = "OurVC"
            r1.path = str(d_our / "en_01_M_S1.wav")
            r2 = compute_scores(_make_sample("OurVC/en_02_F_S2.wav", 3.8, 0.02), self.cfg)
            r2.group = "OurVC"
            r2.path = str(d_our / "en_02_F_S2.wav")
            r3 = compute_scores(_make_sample("CompVC/en_01_M_S1.wav", 3.2, 0.08), self.cfg)
            r3.group = "CompVC"
            r3.path = str(d_comp / "en_01_M_S1.wav")
            r4 = compute_scores(_make_sample("CompVC/en_02_F_S2.wav", 2.9, 0.12), self.cfg)
            r4.group = "CompVC"
            r4.path = str(d_comp / "en_02_F_S2.wav")

            # 1. Badcase Auto-Miner
            bc = export_badcase_bundle([r_src, r1, r3], td / "badcases", top_k=2)
            self.assertGreaterEqual(bc["exported_count"], 2)
            self.assertTrue(Path(bc["manifest_json"]).is_file())
            self.assertTrue(Path(bc["readme_md"]).is_file())

            # 2. Batch Analytics + Pareto Frontier
            analytics = build_batch_analytics([r1, r2, r3, r4], system_dirs={"OurVC": str(d_our), "CompVC": str(d_comp)})
            self.assertIn("S1", analytics["condition_matrix"])
            self.assertIn("en", analytics["language_matrix"])
            self.assertTrue(analytics["system_summary"][0]["is_pareto"])
            an_files = export_batch_analytics_files(analytics, td / "an", prefix="t")
            self.assertTrue(Path(an_files["breakdown_csv"]).is_file())

            # 3. Single-File Interactive HTML Battle Report (with embedded audio + SVG radar)
            html_str = build_interactive_html_report([r_src, r1, r3], self.cfg, batch_analytics=analytics, embed_audio=True)
            self.assertIn("<svg", html_str)
            self.assertIn("data:audio/", html_str)
            self.assertIn("seekPlay", html_str)

            # 4. CI Regression Gate PASS vs FAIL
            base_doc = copy.deepcopy(analytics)
            cur_good = copy.deepcopy(analytics)
            cur_bad = copy.deepcopy(analytics)
            cur_bad["system_summary"][0]["total_score"] -= 0.25
            self.assertTrue(evaluate_regression_gate(base_doc, cur_good, max_drop=0.05)["passed"])
            self.assertFalse(evaluate_regression_gate(base_doc, cur_bad, max_drop=0.05)["passed"])

            # 5. History trend series builder (list_history() is newest-first -> reversed chronologically)
            trend = build_history_trend_series([
                {"run_id": "", "timestamp": "2026-12-08T11:00:00", "label": "v2", "best_name": "OurVC", "best_score": 3.9},
                {"run_id": "", "timestamp": "2026-12-08T10:00:00", "label": "v1", "best_name": "OurVC", "best_score": 3.5},
            ])
            self.assertEqual(len(trend), 2)
            self.assertEqual(trend[1]["total_score"], 3.9)

            # 6. Full GUI render across v0.32.0 Batch / History / Wizard / Compare widgets
            app = QApplication.instance() or QApplication([])
            prev_ui = get_ui_language()
            try:
                set_ui_language("en")
                win = gui_mod.VCEvalMainWindow(copy.deepcopy(self.cfg), initial_page=1)
                win.resize(1340, 820)
                win.show()
                app.processEvents()
                win.tab_batch._populate_matrix_tab(analytics)
                win.tab_batch._render_pareto_tab(analytics)
                self.assertEqual(win.tab_batch.res_tabs.count(), 5)
                win.tab_wizard.cmb_syn_mode.setCurrentIndex(1)
                self.assertEqual(win.tab_wizard.cmb_syn_mode.currentData(), "extended")
                win.player_bar.stop()
                win.close()
            finally:
                set_ui_language(prev_ui)

    def test_v0330_runtime_cache_parallel_and_fast_preset(self) -> None:
        """v0.33.0: VRAM-aware LRU model cache, EvalResultHashCache, CPU/GPU parallel safety & Fast-5 preset."""
        import copy
        from vc_eval.engines import get_default_engines_for_language
        from vc_eval.runtime_cache import (
            EvalResultHashCache,
            ModelResidentCache,
            build_eval_cache_key,
            compute_audio_digest,
            get_resident_budget,
        )

        # 1. Slim Core Elite 11 speech engines (unified Qwen3-ASR or FunASR fallback + ReDimNet2) + pure-Core Fast-5 preset (no legacy Audiobox)
        from vc_eval.accelerator import is_qwen3_asr_supported

        rec_zh = get_default_engines_for_language("zh", preset="all", content_type="speech")
        self.assertEqual(sum(1 for v in rec_zh.values() if v), 11)
        self.assertTrue(rec_zh["distillmos"])
        self.assertTrue(rec_zh["dnsmos_pro"])
        self.assertTrue(rec_zh["redimnet2"])
        self.assertTrue(rec_zh["qwen3_asr" if is_qwen3_asr_supported() else "asr"])

        fast_zh = get_default_engines_for_language("zh", preset="fast", content_type="speech")
        enabled_fast = {k for k, v in fast_zh.items() if v}
        self.assertEqual(enabled_fast, {"distillmos", "nisqa", "dnsmos_pro", "squim", "speaker"})

        # 2. VRAM budget tiers & LRU eviction
        self.assertEqual(get_resident_budget("auto", vram_gb=12.0)["max_gpu_models"], 6)
        self.assertEqual(get_resident_budget("auto", vram_gb=8.0)["max_gpu_models"], 3)
        self.assertEqual(get_resident_budget("auto", vram_gb=4.0)["max_gpu_models"], 0)
        self.assertEqual(get_resident_budget("off", vram_gb=12.0)["mode"], "off")

        rc = ModelResidentCache()
        loads = {"n": 0}
        def _loader(tag: str):
            loads["n"] += 1
            return {"tag": tag}

        m1, ret1 = rc.get_or_load("cpu_a", lambda: _loader("a"), est_mb=300, on_gpu=False, mode="auto")
        m1_again, ret1_b = rc.get_or_load("cpu_a", lambda: _loader("a2"), est_mb=300, on_gpu=False, mode="auto")
        self.assertTrue(ret1 and ret1_b)
        self.assertIs(m1, m1_again)
        self.assertEqual(loads["n"], 1)

        m_off, ret_off = rc.get_or_load("cpu_b", lambda: _loader("b"), est_mb=300, on_gpu=False, mode="off")
        self.assertFalse(ret_off)
        self.assertEqual(loads["n"], 2)
        rc.clear()

        # 3. Persistent EvalResultHashCache roundtrip + isolation between reference-free and source-dependent keys
        w1 = (0.2 * np.sin(2 * np.pi * 180.0 * np.linspace(0, 1.0, 16000, endpoint=False))).astype(np.float32)
        d1 = compute_audio_digest(w1)
        k_free1 = build_eval_cache_key("distillmos", d1, voip_profile="none")
        k_free2 = build_eval_cache_key("distillmos", d1, voip_profile="discord_32k")
        k_src1 = build_eval_cache_key("wavlm_sv", d1, source_digest="src_aaa")
        k_src2 = build_eval_cache_key("wavlm_sv", d1, source_digest="src_bbb")
        self.assertNotEqual(k_free1, k_free2)
        self.assertNotEqual(k_src1, k_src2)

        with tempfile.TemporaryDirectory() as td:
            hc = EvalResultHashCache(cache_file=Path(td) / "eval_cache.json")
            hc.store(k_free1, {"raw_metrics": {"distillmos_mos": 4.123}, "timelines": {"distillmos": []}}, flush=True)
            hc2 = EvalResultHashCache(cache_file=Path(td) / "eval_cache.json")
            hit = hc2.lookup(k_free1)
            self.assertIsNotNone(hit)
            self.assertAlmostEqual(hit["raw_metrics"]["distillmos_mos"], 4.123, places=3)

            # Verify config.yaml runtime performance flags
            cfg_copy = copy.deepcopy(self.cfg)
            self.assertIn("model_cache_mode", cfg_copy.get("runtime", {}))
            self.assertTrue(cfg_copy.get("runtime", {}).get("enable_eval_cache", False))
            self.assertTrue(cfg_copy.get("runtime", {}).get("parallel_cpu_gpu", False))

    def test_v0330_mushra_anchor_screening_web_and_pack_evolution(self) -> None:
        """v0.33.0: ITU-R BS.1534 MUSHRA 3.5kHz anchor, assessor screening, Web MUSHRA & competitor pack evolution."""
        import soundfile as sf
        from vc_eval.blind_web import analyze_mushra_web_results, export_mushra_web_pack
        from vc_eval.mushra import (
            build_mushra_trial,
            generate_mushra_low_anchor,
            import_real_competitor_pack,
            mushra_to_votes_and_mos,
            screen_mushra_assessor,
        )

        sr = 24000
        t = np.linspace(0, 1.5, int(1.5 * sr), endpoint=False)
        sig = (0.20 * np.sin(2 * np.pi * 220.0 * t) + 0.15 * np.sin(2 * np.pi * 6200.0 * t)).astype(np.float32)
        anch = generate_mushra_low_anchor(sig, sr=sr, cutoff_hz=3500.0)
        # Verify high-band 6.2kHz energy heavily attenuated in 3.5kHz anchor
        spec_orig = np.abs(np.fft.rfft(sig))
        spec_anch = np.abs(np.fft.rfft(anch))
        freqs = np.fft.rfftfreq(len(sig), d=1.0 / sr)
        hi = freqs > 5000.0
        self.assertLess(float(np.mean(spec_anch[hi] ** 2)), float(np.mean(spec_orig[hi] ** 2)) * 0.05)

        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            for sname, sdir in [("Ours", root / "Ours"), ("CompA", root / "CompA"), ("source", root / "source")]:
                sdir.mkdir(parents=True, exist_ok=True)
                sf.write(str(sdir / "utt01.wav"), sig * (0.95 if sname != "CompA" else 0.70), sr)

            pk = import_real_competitor_pack(root)
            self.assertEqual(pk["kind"], "audio_pack_dir")
            self.assertEqual(pk["trial_count"], 1)
            self.assertIsNotNone(pk["source_dir"])

            built = build_mushra_trial(
                [(str(root / "Ours" / "utt01.wav"), "Ours"), (str(root / "CompA" / "utt01.wav"), "CompA")],
                source_path=str(root / "source" / "utt01.wav"),
                work_dir=root / "work",
                seed=7,
            )
            stims = built["stimuli"]
            self.assertEqual(len(stims), 4)  # Ours, CompA, Hidden Ref, Hidden 3.5kHz Anchor

            # Good assessor screening passes; bad assessor (anchor=85 or ref=40) rejected
            good_scores = {}
            bad_scores = {}
            for st in stims:
                if st["is_anchor"]:
                    good_scores[st["id"]] = 18.0
                    bad_scores[st["id"]] = 85.0
                elif st["is_reference"]:
                    good_scores[st["id"]] = 96.0
                    bad_scores[st["id"]] = 35.0
                elif st["system"] == "Ours":
                    good_scores[st["id"]] = 82.0
                    bad_scores[st["id"]] = 80.0
                else:
                    good_scores[st["id"]] = 55.0
                    bad_scores[st["id"]] = 78.0

            scr_good = screen_mushra_assessor([{"stimuli": stims, "scores": good_scores}])
            scr_bad = screen_mushra_assessor([{"stimuli": stims, "scores": bad_scores}])
            self.assertTrue(scr_good["accepted"])
            self.assertFalse(scr_bad["accepted"])

            conv = mushra_to_votes_and_mos([{"stimuli": stims, "scores": good_scores}])
            self.assertEqual(conv["votes_by_system"], [("Ours", "CompA", "A")] if stims[0]["system"] == "Ours" or conv["votes_by_system"][0][0] == "Ours" else [("CompA", "Ours", "B")])
            self.assertGreater(conv["system_mos"]["Ours"]["mushra_mean"], conv["system_mos"]["CompA"]["mushra_mean"])

            # Export Web MUSHRA pack & analyze results (confirming bad rater filtered)
            web_dir = root / "web_mushra"
            exp = export_mushra_web_pack(
                {"Ours": str(root / "Ours"), "CompA": str(root / "CompA")},
                str(web_dir),
                source_dir=str(root / "source"),
            )
            self.assertTrue(Path(exp["html_path"]).is_file())
            key_doc = json.loads(Path(exp["key_path"]).read_text(encoding="utf-8"))
            tid = key_doc["trials"][0]["trial_id"]
            stims_web = key_doc["trials"][0]["stimuli"]

            def _make_sub(ok: bool) -> dict:
                sc = {}
                for st in stims_web:
                    if st["is_anchor"]:
                        sc[st["id"]] = 15.0 if ok else 88.0
                    elif st["is_reference"]:
                        sc[st["id"]] = 95.0 if ok else 30.0
                    elif st["system"] == "Ours":
                        sc[st["id"]] = 84.0
                    else:
                        sc[st["id"]] = 52.0
                return {"ratings": [{"trial_id": tid, "scores": sc}]}

            f_ok = root / "sub_ok.json"
            f_bad = root / "sub_bad.json"
            f_ok.write_text(json.dumps(_make_sub(True)), encoding="utf-8")
            f_bad.write_text(json.dumps(_make_sub(False)), encoding="utf-8")
            ana = analyze_mushra_web_results(exp["key_path"], [str(f_ok), str(f_bad)], out_dir=str(root / "web_ana"))
            self.assertEqual(ana["valid_participants"], 1)
            self.assertEqual(ana["filtered_assessors"], 1)
            self.assertEqual(ana["mushra_leaderboard"][0]["name"], "Ours")

    def test_v0330_lazy_gui_transposed_matrix_and_1280x720_zero_overflow(self) -> None:
        """v0.33.0: Lazy tab loading, EnginePickerDialog, Vertical Matrix, Env filters, MUSHRA GUI & 1280x720 4-lang fit."""
        import copy
        from PySide6.QtWidgets import QApplication
        import gui_app as gui_mod
        from vc_eval.i18n import get_ui_language, set_ui_language

        app = QApplication.instance() or QApplication([])
        prev_ui = get_ui_language()
        try:
            for lang in ("zh", "en", "ja", "ko"):
                set_ui_language(lang)
                cfg_c = copy.deepcopy(self.cfg)
                cfg_c.setdefault("runtime", {})["ui_language"] = lang
                win = gui_mod.VCEvalMainWindow(cfg_c)
                win.resize(1280, 720)
                win.show()
                app.processEvents()

                # 1. Verify lazy startup only built CompareTab (index 0)
                self.assertEqual(set(win._loaded_tabs.keys()), {0})

                # 2. Verify Transposed Vertical Matrix + EnginePickerDialog in CompareTab
                ct = win.tab_compare
                r1 = _make_sample("ModelA", 4.1, 0.05)
                r2 = _make_sample("ModelB", 3.6, 0.12)
                r1.engine_scores["distillmos"] = 4.35
                r2.engine_scores["distillmos"] = 3.20
                ct._on_finished([r1, r2], save_history=False)
                self.assertTrue(ct._eng_matrix_vertical)
                self.assertEqual(ct.tbl_eng.columnCount(), 4)  # Metric | ModelA | ModelB | Spread Δ
                ct._toggle_eng_matrix_orientation()
                self.assertFalse(ct._eng_matrix_vertical)
                ct._toggle_eng_matrix_orientation()
                self.assertTrue(hasattr(ct, "engine_picker_dlg"))

                # 3. Verify all 6 tabs fit <= 1250px minimumSizeHint width across all 4 UI languages
                for idx, name in [(0, "Compare"), (1, "Batch"), (2, "Blind"), (3, "History"), (4, "Models"), (5, "Wizard")]:
                    win._switch_page(idx)
                    app.processEvents()
                    mh = win.stack.widget(idx).minimumSizeHint()
                    self.assertLessEqual(
                        mh.width(),
                        1250,
                        f"Horizontal overflow at 1280x720 on lang={lang}, tab={name}: minWidth={mh.width()}",
                    )

                # 4. Verify MUSHRA toggle & Env filter pills
                win.tab_blind.set_eval_mode("mushra")
                self.assertEqual(win.tab_blind.aud_stack.currentIndex(), 1)
                win.tab_env._set_model_filter("missing")
                self.assertEqual(win.tab_env._env_filter, "missing")
                win.player_bar.stop()
                win.close()
        finally:
            set_ui_language(prev_ui)

    def test_v0340_global_weight_pill_rules_dialog_and_effective_shares(self) -> None:
        """v0.34.0: Global top-right weight pill, live 2-way sync, 3-tab rules dialog & exact effective engine share math."""
        import copy
        from PySide6.QtWidgets import QApplication
        import gui_app as gui_mod
        from vc_eval.i18n import get_ui_language, set_ui_language
        from vc_eval.engines import get_default_engines_for_language
        from vc_eval.scoring import PERCEPTUAL_VETO_RULES, compute_effective_weight_breakdown

        # 1. Exact effective weight math across default 14 engines, Fast 5, and Singing domain
        self.assertEqual(len(PERCEPTUAL_VETO_RULES), 15)
        vr_by_key = {vr["key"]: vr for vr in PERCEPTUAL_VETO_RULES}
        for req_k in ("cpps", "chunk_pumping", "clipping", "vad_edge", "bottleneck_drag", "tail_dip", "deid_gate"):
            self.assertIn(req_k, vr_by_key)
        self.assertIn("SCOREQ", vr_by_key["tail_dip"]["trigger"])
        self.assertIn("DistillMOS", vr_by_key["tail_dip"]["trigger"])
        from vc_eval.i18n import TRANSLATIONS as _I18N_STRINGS
        for lang_k in ("zh", "en", "ja", "ko"):
            for vr in PERCEPTUAL_VETO_RULES:
                tk = f"guide.veto_{vr['key']}"
                self.assertIn(tk, _I18N_STRINGS[lang_k], f"Missing {tk} in {lang_k}")
                self.assertTrue(_I18N_STRINGS[lang_k][tk].strip())
        for preset, ctype in [("all", "speech"), ("fast", "speech"), ("singing", "singing")]:
            sel = get_default_engines_for_language("zh", preset=preset, content_type=ctype)
            bd = compute_effective_weight_breakdown(self.cfg, selected_engines=sel, content_type=ctype)
            self.assertEqual(bd["content_type"], ctype)
            self.assertGreater(bd["active_engine_count"], 0)
            enabled_sum = sum(r["total_share_pct"] for r in bd["rows"] if r["enabled"])
            # Sum of enabled engine shares + G3 acoustic clarity share (+ any empty group's DSP fallback)
            non_empty_group_sum = sum(
                bd["group_weights"][g] * 100.0
                for g in ("naturalness", "acoustic", "intelligibility", "stability")
                if any(r["enabled"] for r in bd["rows"] if r["group"] == g) or g == "intelligibility"
            )
            self.assertAlmostEqual(
                enabled_sum + bd["g3_acoustic_clarity_total_pct"],
                non_empty_group_sum,
                delta=0.35,
                msg=f"Effective share mismatch for preset={preset}, ctype={ctype}",
            )
            if preset == "fast":
                # Fast 5 disables ASR, so G3 falls back 100% to acoustic clarity
                self.assertAlmostEqual(
                    bd["g3_acoustic_clarity_total_pct"],
                    bd["group_weights"]["intelligibility"] * 100.0,
                    delta=0.2,
                )

        # 2. Live TopBar weight pill + 3-tab ScoringRulesAndWeightsDialog 2-way sync across all 4 languages
        app = QApplication.instance() or QApplication([])
        prev_ui = get_ui_language()
        try:
            for lang in ("zh", "en", "ja", "ko"):
                set_ui_language(lang)
                cfg_c = copy.deepcopy(self.cfg)
                cfg_c.setdefault("runtime", {})["ui_language"] = lang
                win = gui_mod.VCEvalMainWindow(cfg_c)
                win.resize(1280, 720)
                win.show()
                app.processEvents()

                # Initial default pill state: 30/30/20/20 + WeightPillDefault
                self.assertIn("30/30/20/20", win.btn_weight_pill.text())
                self.assertEqual(win.btn_weight_pill.objectName(), "WeightPillDefault")

                # Verify TopBar zero overflow at 1280x720 even on widest preset + model pill
                from vc_eval.i18n import tr as _tr
                win.lbl_model_pill.setText(_tr("top.models_missing", ok=15, total=18, miss=3))
                win.tab_compare.apply_preset("sea_mobile_voip")
                app.processEvents()
                tb = win.findChild(gui_mod.QFrame, "TopBar")
                self.assertLessEqual(
                    tb.minimumSizeHint().width(),
                    1240,
                    f"TopBar overflow on lang={lang}: minW={tb.minimumSizeHint().width()}",
                )

                # Preset Singing -> WeightPillSinging (35/25/10/30)
                win.tab_compare.apply_preset("singing")
                app.processEvents()
                self.assertEqual(win.btn_weight_pill.objectName(), "WeightPillSinging")
                self.assertIn("35/25/10/30", win.btn_weight_pill.text())

                # Blind Calibration -> WeightPillCalibrated
                win.tab_compare.apply_external_weights(
                    {"naturalness": 0.40, "acoustic": 0.25, "intelligibility": 0.15, "stability": 0.20},
                    source="blind",
                )
                app.processEvents()
                self.assertEqual(win.btn_weight_pill.objectName(), "WeightPillCalibrated")
                self.assertIn("40/25/15/20", win.btn_weight_pill.text())

                # Manual slider override -> WeightPillCustom
                win.tab_compare.apply_external_weights(
                    {"naturalness": 0.25, "acoustic": 0.25, "intelligibility": 0.25, "stability": 0.25},
                    source="manual",
                )
                app.processEvents()
                self.assertEqual(win.btn_weight_pill.objectName(), "WeightPillCustom")
                self.assertIn("25/25/25/25", win.btn_weight_pill.text())

                # Switching engines to Fast 5 refreshes tooltip active engine count immediately
                win.tab_compare._select_preset("fast")
                app.processEvents()
                self.assertIn("5/22", win.btn_weight_pill.toolTip())

                # 3-Tab ScoringRulesAndWeightsDialog live sync back into MainWindow TopBar pill
                dlg = gui_mod.ScoringRulesAndWeightsDialog(
                    parent=win,
                    cfg=win.cfg,
                    get_state_fn=win._get_live_weight_state,
                    on_apply_preset=lambda pk: win.tab_compare.apply_preset(pk),
                    on_open_sliders=lambda: (win._switch_page(0), win.tab_compare.open_weight_tuning_tab()),
                    on_open_blind=lambda: win._switch_page(2),
                )
                self.assertEqual(dlg.tabs.count(), 3)
                self.assertGreater(dlg.tbl_eff.rowCount(), 10)
                dlg._apply_preset_and_refresh("us_eu_gaming")
                app.processEvents()
                self.assertEqual(win.btn_weight_pill.objectName(), "WeightPillDefault")
                self.assertIn("28/32/22/18", win.btn_weight_pill.text())
                self.assertEqual(dlg._dim_bars["intelligibility"][1].text(), "22%")
                dlg.close()

                # Deep-link helper jumps directly to Weight Tuning sub-tab
                win.tab_compare.open_weight_tuning_tab()
                self.assertEqual(win.tab_compare.res_tabs.currentIndex(), 5)

                win.player_bar.stop()
                win.close()
        finally:
            set_ui_language(prev_ui)

    def test_v0350_aurora_splash_and_live_eval_stage(self) -> None:
        """v0.35.0: AI Aurora cold-start splash IPC, structured engine events, FluidWaveProgressBar & LiveEvalStageWidget."""
        import copy
        from unittest import mock
        import soundfile as sf
        from PySide6.QtWidgets import QApplication
        import gui_app as gui_mod
        from vc_eval.engine import SerialMultiEngineEvaluator
        from vc_eval.engines import get_all_plugins
        from vc_eval.gui.eval_stage import FluidWaveProgressBar, LiveEvalStageWidget
        from vc_eval.gui.splash import (
            build_splash_stage_spec,
            detect_splash_language,
            read_splash_state,
            write_splash_state,
        )
        from vc_eval.i18n import get_ui_language, set_ui_language

        # 1. Cold-start splash 4-language spec & atomic JSON IPC state roundtrip
        for lang in ("zh", "en", "ja", "ko"):
            sp = build_splash_stage_spec(lang)
            self.assertTrue(sp.get("subtitle"))
            self.assertEqual(len(sp["stages"]), 4)
            self.assertEqual(detect_splash_language(explicit_lang=lang), lang)

        with tempfile.TemporaryDirectory() as tmp:
            st_file = Path(tmp) / "splash_state.json"
            write_splash_state(st_file, pct=64, stage="building_ui", close=False)
            loaded = read_splash_state(st_file)
            self.assertIsNotNone(loaded)
            self.assertEqual(loaded["pct"], 64)
            self.assertEqual(loaded["stage"], "building_ui")
            self.assertFalse(loaded["close"])

            # 2. Engine structured event_cb emits run_start -> preprocess -> engine_start -> engine_done -> scoring -> run_done
            wav_p = Path(tmp) / "tone.wav"
            sr = 16000
            t = np.linspace(0.0, 1.5, int(sr * 1.5), endpoint=False, dtype=np.float32)
            sf.write(str(wav_p), 0.25 * np.sin(2 * np.pi * 220.0 * t), sr, subtype="PCM_16")

            fake_plugin = mock.MagicMock()
            fake_plugin.spec.key = "distillmos"
            fake_plugin.spec.name = "DistillMOS"
            fake_plugin.spec.desc = "Mock MOS"
            fake_plugin.spec.supports_cuda = True
            fake_plugin.spec.default_enabled = True
            fake_plugin.run_stage.side_effect = lambda ctx: [
                r.raw_metrics.update({"distillmos_mos": 4.2}) for r in ctx.results
            ]

            ev_list = []
            cfg_fast = copy.deepcopy(self.cfg)
            cfg_fast.setdefault("runtime", {})["enable_eval_cache"] = False
            with mock.patch("vc_eval.engine.get_all_plugins", return_value=[fake_plugin]):
                ev = SerialMultiEngineEvaluator(cfg_fast, selected_engines={"distillmos": True}, language="zh")
                ev.evaluate_items(
                    [{"path": str(wav_p), "name": "Demo", "group": "Demo", "is_source": False}],
                    include_source_baseline=False,
                    event_cb=lambda e: ev_list.append(e),
                )
            ev_types = [e["type"] for e in ev_list]
            for req_t in ("run_start", "stage_preprocess", "engine_start", "engine_done", "stage_scoring", "run_done"):
                self.assertIn(req_t, ev_types, f"Missing stage event {req_t}: {ev_types}")

        # 3. FluidWaveProgressBar + LiveEvalStageWidget + CompareTab right_stack across all 4 languages at 1280x720
        app = QApplication.instance() or QApplication([])
        prev_ui = get_ui_language()
        try:
            sample_specs = [
                {"key": p.spec.key, "name": p.spec.name, "desc": p.spec.desc, "cuda": bool(p.spec.supports_cuda)}
                for p in get_all_plugins()[:6]
            ]
            for lang in ("zh", "en", "ja", "ko"):
                set_ui_language(lang)
                cfg_c = copy.deepcopy(self.cfg)
                cfg_c.setdefault("runtime", {})["ui_language"] = lang
                win = gui_mod.VCEvalMainWindow(cfg_c)
                win.resize(1280, 720)
                win.show()
                app.processEvents()

                ct = win.tab_compare
                self.assertIsInstance(ct.progress, FluidWaveProgressBar)
                self.assertIsInstance(ct.eval_stage, LiveEvalStageWidget)
                self.assertEqual(ct.right_stack.currentIndex(), 0)
                self.assertFalse(ct.btn_back_to_stage.isVisible())

                # Simulate live multi-engine evaluation run with parallel CPU+GPU + cache hit
                ct._eval_running = True
                ct.progress.set_state("running")
                ct.progress.setValue(8)
                ct.eval_stage.start_run(sample_specs, sample_count=3, has_prev_results=True)
                ct.right_stack.setCurrentIndex(1)
                ct._on_stage_event(
                    {"type": "run_start", "total_engines": len(sample_specs), "sample_count": 3, "device": "cuda", "parallel": True, "engines": sample_specs}
                )
                ct._on_stage_event({"type": "engine_start", "key": sample_specs[0]["key"], "pct": 20})
                ct._on_stage_event({"type": "engine_start", "key": sample_specs[1]["key"], "pct": 25})
                self.assertEqual(len(ct.eval_stage._running_keys), 2)
                ct._on_stage_event({"type": "engine_done", "key": sample_specs[0]["key"], "status": "cached", "elapsed_sec": 0.0, "completed": 1, "total": len(sample_specs), "pct": 42})
                ct._on_stage_event({"type": "engine_done", "key": sample_specs[1]["key"], "status": "done", "elapsed_sec": 1.4, "completed": 2, "total": len(sample_specs), "pct": 64})
                app.processEvents()

                # Verify zero horizontal overflow at 1280x720 while Live Eval Stage is visible
                self.assertLessEqual(
                    ct.minimumSizeHint().width(),
                    1250,
                    f"CompareTab LiveEvalStage overflow on lang={lang}: minW={ct.minimumSizeHint().width()}",
                )

                # Peek previous results toggles right_stack 1 -> 0 and reveals btn_back_to_stage
                ct.eval_stage.btn_peek_results.click()
                app.processEvents()
                self.assertEqual(ct.right_stack.currentIndex(), 0)
                self.assertTrue(ct.btn_back_to_stage.isVisible())

                # Clicking btn_back_to_stage returns to Live Eval Stage
                ct.btn_back_to_stage.click()
                app.processEvents()
                self.assertEqual(ct.right_stack.currentIndex(), 1)
                self.assertFalse(ct.btn_back_to_stage.isVisible())

                # Finishing run auto-returns to page 0 and stops all timers cleanly
                r1 = _make_sample("ModelA", 4.2, 0.05)
                ct._on_finished([r1], save_history=False)
                app.processEvents()
                self.assertEqual(ct.right_stack.currentIndex(), 0)
                self.assertEqual(ct.progress.value(), 100)
                self.assertFalse(ct.progress._timer.isActive())
                self.assertFalse(ct.eval_stage._clock_timer.isActive())
                self.assertFalse(ct.eval_stage.wave_canvas._timer.isActive())

                win.player_bar.stop()
                win.close()
        finally:
            set_ui_language(prev_ui)

    def test_v0360_history_trend_sample_selector_i18n_and_hover(self) -> None:
        """v0.36.0: Per-sample trend selector, MM-DD HH:MM ticks, 4-lang localization, config-change markers & hover callout."""
        import copy
        from unittest import mock
        from PySide6.QtWidgets import QApplication
        from vc_eval.gui.tab_history import HistoryTab
        from vc_eval.history import build_history_trend_series, list_history_sample_names
        from vc_eval.i18n import get_ui_language, set_ui_language

        fake_runs = {
            "run_20261208_100000": {
                "generated_at": "2026-12-08T10:00:00",
                "language": "zh",
                "weights": {"naturalness": 0.30, "acoustic": 0.30, "intelligibility": 0.20, "stability": 0.20},
                "samples": [
                    {
                        "name": "ModelA",
                        "is_source": False,
                        "total_score": 4.10,
                        "grade": "A",
                        "group_scores": {"naturalness": 3.9, "acoustic": 4.2, "intelligibility": 4.1, "stability": 4.2},
                        "dsp_and_spectral": {"eval_stage_timings_sec": {"utmos": 1.0, "nisqa": 0.2, "asr": 0.5}},
                    },
                    {
                        "name": "ModelB",
                        "is_source": False,
                        "total_score": 3.60,
                        "grade": "B",
                        "group_scores": {"naturalness": 3.4, "acoustic": 3.7, "intelligibility": 3.6, "stability": 3.8},
                        "dsp_and_spectral": {"eval_stage_timings_sec": {"utmos": 1.0, "nisqa": 0.2, "asr": 0.5}},
                    },
                ],
            },
            "run_20261209_013000": {
                "generated_at": "2026-12-09T01:30:00",
                "language": "zh",
                "weights": {"naturalness": 0.25, "acoustic": 0.30, "intelligibility": 0.25, "stability": 0.20},
                "samples": [
                    {
                        "name": "ModelC",
                        "is_source": False,
                        "total_score": 4.25,
                        "grade": "A",
                        "group_scores": {"naturalness": 4.1, "acoustic": 4.3, "intelligibility": 4.2, "stability": 4.4},
                        "dsp_and_spectral": {"eval_stage_timings_sec": {"utmos": 1.0, "nisqa": 0.2, "asr": 0.5, "distillmos": 0.2}},
                    },
                    {
                        "name": "ModelB",
                        "is_source": False,
                        "total_score": 3.88,
                        "grade": "A",
                        "group_scores": {"naturalness": 3.7, "acoustic": 3.9, "intelligibility": 3.9, "stability": 4.0},
                        "dsp_and_spectral": {"eval_stage_timings_sec": {"utmos": 1.0, "nisqa": 0.2, "asr": 0.5, "distillmos": 0.2}},
                    },
                ],
            },
        }
        fake_entries = [
            {"run_id": "run_20261209_013000", "timestamp": "2026-12-09T01:30:00", "mode": "vc_vs_vc", "best_name": "ModelC", "best_grade": "A", "best_score": 4.25, "sample_count": 2, "label": "Run 2"},
            {"run_id": "run_20261208_100000", "timestamp": "2026-12-08T10:00:00", "mode": "vc_vs_vc", "best_name": "ModelA", "best_grade": "A", "best_score": 4.10, "sample_count": 2, "label": "Run 1"},
        ]

        with mock.patch("vc_eval.history.load_history_run", side_effect=lambda rid: fake_runs.get(rid)), \
             mock.patch("vc_eval.gui.tab_history.list_history", return_value=fake_entries), \
             mock.patch("vc_eval.gui.tab_history.load_history_run", side_effect=lambda rid: fake_runs.get(rid)):
            # 1. Sample discovery & exact non-#1 sample tracking + config-change detection
            names = list_history_sample_names(fake_entries)
            self.assertEqual(names[0], ("ModelB", 2))

            pts_b = build_history_trend_series(fake_entries, sample_name="ModelB")
            self.assertEqual(len(pts_b), 2)
            self.assertEqual([p["total_score"] for p in pts_b], [3.6, 3.88])
            self.assertEqual([p["rank"] for p in pts_b], [2, 2])
            self.assertEqual([p["short_time"] for p in pts_b], ["12-08 10:00", "12-09 01:30"])
            self.assertEqual([p["engine_count"] for p in pts_b], [3, 4])
            self.assertEqual([p["weights_str"] for p in pts_b], ["30/30/20/20", "25/30/25/20"])
            self.assertFalse(pts_b[0]["config_changed"])
            self.assertTrue(pts_b[1]["config_changed"])

            # 2. HistoryTab UI across all 4 languages: mixed warning -> single sample -> hover callout -> zero overflow
            app = QApplication.instance() or QApplication([])
            prev_ui = get_ui_language()
            try:
                for lang in ("zh", "en", "ja", "ko"):
                    set_ui_language(lang)
                    tab = HistoryTab()
                    tab.resize(1240, 680)
                    tab.right_tabs.setCurrentIndex(1)
                    tab.show()
                    app.processEvents()

                    # Mixed-sample warning shown when All Runs plots ModelA + ModelC
                    self.assertTrue(tab.lbl_trend_banner.isVisible())
                    self.assertIn("2", tab.lbl_trend_banner.text())

                    # Select ModelB from dropdown -> exact single-sample tracking
                    idx_b = tab.cmb_trend_sample.findData("ModelB")
                    self.assertGreater(idx_b, 0)
                    tab.cmb_trend_sample.setCurrentIndex(idx_b)
                    app.processEvents()
                    self.assertEqual(len(tab._trend_pts), 2)
                    self.assertIn("ModelB", tab._trend_ax.get_title())
                    self.assertIn("ModelB", tab.lbl_trend_banner.text())

                    # Trigger hover callout on index 1 -> shows score, engines, weights & config change
                    tab._show_hover_for_index(1)
                    self.assertTrue(tab._hover_annot.get_visible())
                    tip_txt = tab._hover_annot.get_text()
                    self.assertIn("ModelB", tip_txt)
                    self.assertIn("3.880", tip_txt)
                    self.assertIn("25/30/25/20", tip_txt)
                    tab._hide_hover()
                    self.assertFalse(tab._hover_annot.get_visible())

                    self.assertLessEqual(tab.minimumSizeHint().width(), 1250)
                    tab.close()
            finally:
                set_ui_language(prev_ui)

    def test_v0370_all_tabs_vertical_scroll_and_no_crushed_widgets(self) -> None:
        """v0.37.0: Permanent 6-tab x 4-lang gate preventing collapsed wordWrap labels, crushed tables, or wheel-scroll traps."""
        import copy
        from PySide6.QtCore import QPoint, QPointF, Qt
        from PySide6.QtGui import QWheelEvent
        from PySide6.QtWidgets import QApplication, QLabel, QScrollArea, QTableWidget
        import gui_app as gui_mod
        from vc_eval.gui.styles import apply_app_theme
        from vc_eval.i18n import get_ui_language, set_ui_language

        app = QApplication.instance() or QApplication([])
        apply_app_theme(app)
        prev_ui = get_ui_language()
        try:
            for lang in ("zh", "en", "ja", "ko"):
                set_ui_language(lang)
                cfg_c = copy.deepcopy(self.cfg)
                cfg_c.setdefault("runtime", {})["ui_language"] = lang
                win = gui_mod.VCEvalMainWindow(cfg_c)
                win.resize(1280, 720)
                win.show()
                app.processEvents()

                for idx, name in [(0, "Compare"), (1, "Batch"), (2, "Blind"), (3, "History"), (4, "Models"), (5, "Wizard")]:
                    win._switch_page(idx)
                    app.processEvents()
                    page = win.stack.widget(idx)

                    # 1. Zero horizontal OR vertical minimumSizeHint overflow at 1280x720
                    mh = page.minimumSizeHint()
                    self.assertLessEqual(mh.width(), 1250, f"Width overflow lang={lang} tab={name}: {mh.width()}")
                    self.assertLessEqual(mh.height(), 600, f"Vertical overflow lang={lang} tab={name}: {mh.height()}")

                    # 2. Zero Ignored+wordWrap collapse bombs (narrow vertical pillars or bloated >140px labels)
                    for lb in page.findChildren(QLabel):
                        if lb.isVisible() and lb.text().strip():
                            self.assertFalse(
                                lb.width() < 24 and lb.height() > 48,
                                f"Collapsed wordWrap label bomb on lang={lang} tab={name}: {lb.text()[:40]!r} ({lb.width()}x{lb.height()})",
                            )
                            self.assertLessEqual(
                                lb.height(),
                                140,
                                f"Vertically bloated label on lang={lang} tab={name}: {lb.text()[:40]!r} (h={lb.height()})",
                            )

                    # 3. Every visible QTableWidget has usable height (no 58px slit regressions!)
                    for tb in page.findChildren(QTableWidget):
                        if tb.isVisible():
                            self.assertGreaterEqual(
                                tb.height(),
                                100,
                                f"Crushed table on lang={lang} tab={name}: {tb.width()}x{tb.height()}",
                            )

                # 4. Specific generous viewport height assertions at 1280x720 + mandatory QScrollArea on scrollable tabs
                win._switch_page(4)
                app.processEvents()
                self.assertGreaterEqual(win.tab_env.table.height(), 250, f"Models table too short on {lang}")
                self.assertTrue(any(sa.widgetResizable() for sa in win.tab_env.findChildren(QScrollArea)))

                win._switch_page(2)
                win.tab_blind.set_eval_mode("ab")
                app.processEvents()
                self.assertGreaterEqual(win.tab_blind.tbl_trials.height(), 220, f"Blind trials table too short on {lang}")
                self.assertTrue(any(sa.widgetResizable() for sa in win.tab_blind.findChildren(QScrollArea)))

                win._switch_page(1)
                app.processEvents()
                self.assertGreaterEqual(win.tab_batch.tbl_sum.height(), 200, f"Batch summary table too short on {lang}")
                self.assertTrue(any(sa.widgetResizable() for sa in win.tab_batch.findChildren(QScrollArea)))

                # 5. Also verify minimum window size (1080x660) keeps Models table usable & zero collapsed labels
                win.resize(1080, 660)
                win._switch_page(4)
                app.processEvents()
                self.assertGreaterEqual(win.tab_env.table.height(), 240, f"Models table crushed at 1080x660 on {lang}")

                # 6. Closed QComboBox never hijacks wheel scroll or mutates selection accidentally
                cmb = win.tab_env.cmb_mirror
                before_idx = cmb.currentIndex()
                we = QWheelEvent(
                    QPointF(10, 10),
                    QPointF(10, 10),
                    QPoint(0, -120),
                    QPoint(0, -120),
                    Qt.NoButton,
                    Qt.NoModifier,
                    Qt.NoScrollPhase,
                    False,
                )
                QApplication.sendEvent(cmb, we)
                app.processEvents()
                self.assertEqual(cmb.currentIndex(), before_idx, f"Closed QComboBox hijacked wheel event on {lang}")

                win.player_bar.stop()
                win.close()
                win.deleteLater()
                app.processEvents()
        finally:
            set_ui_language(prev_ui)

    def test_v0380_deep_subtabs_mushra_wizard_dialogs_ui_integrity(self) -> None:
        """v0.38.0: Deep full-app UI integrity gate across all Compare sub-tabs, 6-slider MUSHRA, 4 Wizard steps & both dialogs."""
        import copy
        from PySide6.QtCore import QPoint
        from PySide6.QtWidgets import QApplication, QLabel, QPushButton, QTableWidget
        import gui_app as gui_mod
        from vc_eval.gui.styles import apply_app_theme
        from vc_eval.i18n import get_ui_language, set_ui_language

        app = QApplication.instance() or QApplication([])
        apply_app_theme(app)
        prev_ui = get_ui_language()

        def _assert_clean_view(root_w, tag: str) -> None:
            for lb in root_w.findChildren(QLabel):
                if lb.isVisible() and lb.text().strip():
                    txt = lb.text().strip()
                    if len(txt) <= 1 and lb.width() <= 16:
                        continue  # single-glyph brand dot in TopBar
                    self.assertFalse(
                        lb.width() < 24 and lb.height() > 44,
                        f"Collapsed label in {tag}: {txt[:30]!r} ({lb.width()}x{lb.height()})",
                    )
                    self.assertLessEqual(
                        lb.height(),
                        155,
                        f"Bloated label in {tag}: {txt[:30]!r} ({lb.width()}x{lb.height()})",
                    )
            for btn in root_w.findChildren(QPushButton):
                if btn.isVisible() and btn.text().strip():
                    self.assertGreaterEqual(
                        btn.height(),
                        20,
                        f"Squished button in {tag}: {btn.text()[:24]!r} (h={btn.height()})",
                    )
            for tb in root_w.findChildren(QTableWidget):
                if tb.isVisible():
                    self.assertGreaterEqual(
                        tb.height(),
                        95,
                        f"Crushed table in {tag}: {tb.width()}x{tb.height()}",
                    )

        try:
            for lang in ("zh", "en", "ja", "ko"):
                set_ui_language(lang)
                cfg_c = copy.deepcopy(self.cfg)
                cfg_c.setdefault("runtime", {})["ui_language"] = lang
                win = gui_mod.VCEvalMainWindow(cfg_c)
                win.resize(1280, 720)
                win.show()
                app.processEvents()

                # 1. CompareTab all 6 sub-tabs with populated samples (including Engine Breakdown >= 240px & no "None dBFS")
                ct = win.tab_compare
                r1 = _make_sample("ModelA", 4.15, 0.04)
                r2 = _make_sample("ModelB", 3.65, 0.09)
                ct._on_finished([r1, r2], save_history=False)
                for st_i in range(ct.res_tabs.count()):
                    ct.res_tabs.setCurrentIndex(st_i)
                    app.processEvents()
                    _assert_clean_view(win, f"{lang}/Compare/sub{st_i}")
                ct.res_tabs.setCurrentIndex(1)
                app.processEvents()
                self.assertGreaterEqual(ct.tbl_eng.height(), 240, f"Engine breakdown table too short on {lang}")
                self.assertNotIn("None dBFS", ct.txt_diag.toPlainText())

                # 2. BlindCalibrationTab MUSHRA mode with 6 stimuli: zero button squish & zero overlap with Save footer
                win._switch_page(2)
                win.tab_blind.mushra_trials = [{
                    "trial_id": "T1",
                    "rated": False,
                    "reference_path": "",
                    "stimuli": [
                        {"id": f"s{i}", "blind_label": f"S{i+1}", "system": f"Sys{i}", "path": "", "is_anchor": i == 5, "is_reference": i == 0}
                        for i in range(6)
                    ],
                    "scores": {f"s{i}": 50.0 + i * 5 for i in range(6)},
                }]
                win.tab_blind.cur_idx = 0
                win.tab_blind.set_eval_mode("mushra")
                win.tab_blind._render_current_mushra_sliders()
                app.processEvents()
                _assert_clean_view(win, f"{lang}/Blind/MUSHRA")
                # Assert mushra_scroll bottom sits strictly ABOVE btn_mushra_save_next top (zero overlap!)
                sc_bot = win.tab_blind.mushra_scroll.mapToGlobal(QPoint(0, win.tab_blind.mushra_scroll.height())).y()
                btn_top = win.tab_blind.btn_mushra_save_next.mapToGlobal(QPoint(0, 0)).y()
                self.assertLessEqual(
                    sc_bot,
                    btn_top + 2,
                    f"MUSHRA scroll overlaps Save button on {lang}: scroll_bottom={sc_bot} > btn_top={btn_top}",
                )

                # 3. Wizard all 4 steps
                win._switch_page(5)
                for wsi in range(4):
                    win.tab_wizard._goto_step(wsi)
                    app.processEvents()
                    _assert_clean_view(win, f"{lang}/Wizard/step{wsi}")

                # 4. Both Dialogs (EnginePickerDialog & ScoringRulesAndWeightsDialog all 3 tabs)
                ct.engine_picker_dlg.show()
                app.processEvents()
                _assert_clean_view(ct.engine_picker_dlg, f"{lang}/EnginePickerDialog")
                ct.engine_picker_dlg.hide()

                dlg = gui_mod.ScoringRulesAndWeightsDialog(
                    parent=win,
                    cfg=win.cfg,
                    get_state_fn=win._get_live_weight_state,
                    on_apply_preset=lambda pk: ct.apply_preset(pk),
                    on_open_sliders=lambda: None,
                    on_open_blind=lambda: None,
                )
                dlg.show()
                for dti in range(dlg.tabs.count()):
                    dlg.tabs.setCurrentIndex(dti)
                    app.processEvents()
                    _assert_clean_view(dlg, f"{lang}/RulesDialog/tab{dti}")
                dlg.close()

                win.player_bar.stop()
                win.close()
                win.deleteLater()
                app.processEvents()
        finally:
            set_ui_language(prev_ui)

    def test_v0390_multi_sample_splitter_expand_battle_card_and_radar(self) -> None:
        """v0.39.0: 8-sample draggable vertical split, 1-click Full Rank, HD Battle Card PNG & anti-clutter radar."""
        import copy
        from unittest import mock

        from PySide6.QtWidgets import QApplication

        import gui_app as gui_mod
        from vc_eval.gui.battle_card import render_comparison_card_pixmap
        from vc_eval.gui.styles import apply_app_theme
        from vc_eval.i18n import get_ui_language, set_ui_language
        from vc_eval.scoring import SampleEvalResult

        app = QApplication.instance() or QApplication([])
        apply_app_theme(app)
        prev_ui = get_ui_language()

        def _make_row(name: str, score: float, is_src: bool = False) -> SampleEvalResult:
            r = SampleEvalResult(name=name, path=f"{name}.wav", is_source=is_src)
            r.total_score = score
            r.dim_scores = {
                "naturalness": round(max(1.5, score - 0.15), 2),
                "acoustic": round(min(4.9, score + 0.08), 2),
                "intelligibility": round(min(4.95, score + 0.18), 2),
                "stability": round(min(4.85, score + 0.12), 2),
            }
            r.engine_scores = {"utmos": r.dim_scores["naturalness"], "nisqa_mos": r.dim_scores["acoustic"]}
            r.metrics = {
                "utmos_mos": r.dim_scores["naturalness"],
                "nisqa_tts_mos": r.dim_scores["naturalness"],
                "prosody_f0_corr": 0.42 if not is_src else 1.0,
                "emotion_label": "中性/neutral",
                "emotion_src_sim": 0.94,
            }
            r.dsp = {
                "duration_sec": 6.4,
                "active_rms_dbfs": -21.2,
                "noise_floor_dbfs": -58.5,
                "rolloff98_hz": 3620.0 if not is_src else 7480.0,
                "hf_air_ratio_pct": 0.2 if not is_src else 3.8,
                "wet_smear_ratio": 0.65 if not is_src else 0.05,
                "wet_smear_sec": 1.8 if not is_src else 0.1,
            }
            return r

        rows_8 = [_make_row("原声基准(原录音)", 4.18, is_src=True)] + [
            _make_row(f"Model_V{i}_Candidate", round(3.92 - i * 0.14, 3), is_src=False)
            for i in range(1, 8)
        ]

        try:
            for lang in ("zh", "en"):
                set_ui_language(lang)
                cfg_c = copy.deepcopy(self.cfg)
                cfg_c.setdefault("runtime", {})["ui_language"] = lang
                win = gui_mod.VCEvalMainWindow(cfg_c)
                win.resize(1280, 720)
                win.show()
                app.processEvents()

                ct = win.tab_compare
                ct._on_finished(rows_8, save_history=False)
                app.processEvents()

                # 1. Compact 28px row density activated for >= 6 rows & vertical splitter auto-grown
                self.assertEqual(ct.tbl_rank.rowCount(), 8)
                self.assertEqual(ct.tbl_rank.verticalHeader().defaultSectionSize(), 28)
                self.assertTrue(ct.btn_copy_card.isEnabled())
                normal_tbl_h = ct.tbl_rank.height()
                self.assertGreaterEqual(normal_tbl_h, 190)
                self.assertTrue(ct.ov_bottom_wrap.isVisible())

                # 2. Radar caps clutter to Source + Top 4 VC initially, then overlays selected #6 row dynamically
                self.assertEqual(len(ct.radar._last_plotted_names), 5)
                self.assertTrue(bool(ct.radar._last_truncated_note))
                ct.tbl_rank.selectRow(6)  # #6 VC sample (index 6 since row 0 is Source)
                app.processEvents()
                self.assertEqual(len(ct.radar._last_plotted_names), 6)
                self.assertIn("Model_V6_Candidate", ct.radar._last_plotted_names)

                # 3. 1-click Full Rank expansion hides bottom wrap and gives tbl_rank >= 360px at 720p
                ct.toggle_expand_rank(True)
                app.processEvents()
                self.assertFalse(ct.ov_bottom_wrap.isVisible())
                self.assertTrue(ct.btn_expand_rank.isChecked())
                self.assertGreaterEqual(ct.tbl_rank.height(), 360)

                # Restoring split brings back radar + insights cleanly
                ct.toggle_expand_rank(False)
                app.processEvents()
                self.assertTrue(ct.ov_bottom_wrap.isVisible())
                self.assertFalse(ct.btn_expand_rank.isChecked())
                self.assertGreaterEqual(ct.ov_bottom_wrap.height(), 200)

                # 4. Full-length HD Battle Card renders ALL 8 rows unclipped & hands CF_DIB + PNG to clipboard
                cb = QApplication.clipboard()
                captured_mime = {}
                if cb is not None:
                    orig_set_mime = cb.setMimeData

                    def _spy_mime(md):
                        captured_mime["has_img"] = md.hasImage()
                        captured_mime["png"] = bytes(md.data("image/png"))
                        orig_set_mime(md)

                    with mock.patch.object(cb, "setMimeData", side_effect=_spy_mime):
                        pix, _ = ct.copy_comparison_card(save_file=False)
                else:
                    pix, _ = ct.copy_comparison_card(save_file=False)
                self.assertIsNotNone(pix)
                self.assertFalse(pix.isNull())
                self.assertEqual(pix.width(), 1160)
                self.assertGreaterEqual(pix.height(), 720)
                if cb is not None:
                    self.assertTrue(captured_mime.get("has_img"))
                    self.assertTrue(captured_mime.get("png", b"").startswith(b"\x89PNG\r\n\x1a\n"))

                # Card height scales strictly with more rows (8 rows > 3 rows)
                pix_small = render_comparison_card_pixmap(rows_8[:3], cfg_c, weight_pill_text="Default 30/30/20/20")
                self.assertGreater(pix.height(), pix_small.height() + 140)

                win.player_bar.stop()
                win.close()
                win.deleteLater()
                app.processEvents()
        finally:
            set_ui_language(prev_ui)

    def test_v0400_gpu_npu_macos_mps_accelerator_ram_standby_and_ui(self) -> None:
        """v0.40.0: Cross-platform GPU/NPU/macOS MPS+ANE router, VRAM+RAM standby pool & GUI precision UI."""
        import copy
        from unittest import mock

        from PySide6.QtWidgets import QApplication

        import gui_app as gui_mod
        from vc_eval.accelerator import (
            PRECISION_FAST,
            PRECISION_STRICT,
            detect_accelerators,
            get_onnx_providers,
        )
        from vc_eval.engines import get_all_plugins
        from vc_eval.gui.eval_stage import LiveEvalStageWidget
        from vc_eval.gui.styles import apply_app_theme
        from vc_eval.i18n import get_ui_language, set_ui_language
        from vc_eval.runtime_cache import ModelResidentCache, get_resident_budget

        # 1. Accelerator detection & ONNX provider routing across Windows DirectML / Intel NPU / macOS CoreML ANE
        acc = detect_accelerators(force_refresh=True)
        self.assertIn("summary_badge", acc)
        self.assertIn("ort_providers", acc)
        self.assertEqual(get_onnx_providers(prefer_accelerator=True, precision_mode=PRECISION_STRICT), ["CPUExecutionProvider"])

        with mock.patch(
            "vc_eval.accelerator.detect_accelerators",
            return_value={
                "ort_providers": ["CoreMLExecutionProvider", "CPUExecutionProvider"],
                "ov_devices": [],
                "cuda_available": False,
            },
        ), mock.patch("vc_eval.accelerator.sys.platform", "darwin"):
            mac_p = get_onnx_providers(prefer_accelerator=True, precision_mode=PRECISION_FAST)
            self.assertEqual(mac_p[0][0], "CoreMLExecutionProvider")
            self.assertEqual(mac_p[-1], "CPUExecutionProvider")

        with mock.patch(
            "vc_eval.accelerator.detect_accelerators",
            return_value={
                "ort_providers": ["OpenVINOExecutionProvider", "DmlExecutionProvider", "CPUExecutionProvider"],
                "ov_devices": ["CPU", "GPU", "NPU"],
                "cuda_available": False,
            },
        ), mock.patch("vc_eval.accelerator.sys.platform", "win32"):
            win_npu_p = get_onnx_providers(prefer_accelerator=True, precision_mode=PRECISION_FAST)
            self.assertEqual(win_npu_p[0], ("OpenVINOExecutionProvider", {"device_type": "NPU"}))
            self.assertIn("DmlExecutionProvider", win_npu_p)

        # 2. Apple Silicon MPS unlocked across 8 PyTorch engines + Unified Memory resident budget
        mps_keys = {p.spec.key for p in get_all_plugins() if p.spec.supports_mps}
        for req_k in ("utmos", "singmos", "audiobox", "authenticity", "wavlm_sv", "distillmos", "dnsmos_pro", "speech_bert"):
            self.assertIn(req_k, mps_keys, f"Missing macOS MPS unlock on {req_k}")

        mac_budget = get_resident_budget("auto", vram_gb=0.0, mps_available=True, ram_gb=16.0)
        self.assertTrue(mac_budget.get("unified_mps"))
        self.assertEqual(mac_budget["max_gpu_models"], 2)
        self.assertEqual(mac_budget["max_ram_offload_mb"], 0)
        self.assertGreaterEqual(mac_budget["max_gpu_mb"], 1800)

        # 3. Two-Tier GPU VRAM -> Host RAM Standby offload & fast restore without disk reload
        class _DummyGPUModel:
            def __init__(self, tag: str) -> None:
                self.tag = tag
                self.device = "cuda:0"
                self.moves = []

            def move_to_device(self, dev: str) -> bool:
                self.device = dev
                self.moves.append(dev)
                return True

        rc = ModelResidentCache()
        load_cnt = {"n": 0}
        with mock.patch(
            "vc_eval.runtime_cache.get_resident_budget",
            return_value={
                "mode": "auto",
                "max_gpu_mb": 1000,
                "max_gpu_models": 1,
                "max_cpu_mb": 500,
                "max_cpu_models": 2,
                "max_ram_offload_mb": 4000,
                "max_ram_offload_models": 5,
            },
        ):
            def _mk(tag: str):
                load_cnt["n"] += 1
                return _DummyGPUModel(tag)

            m_a, ret_a = rc.get_or_load("mod_a|cuda:0", lambda: _mk("A"), est_mb=600, on_gpu=True)
            m_b, ret_b = rc.get_or_load("mod_b|cuda:0", lambda: _mk("B"), est_mb=600, on_gpu=True)
            self.assertTrue(ret_a and ret_b)
            # m_a was offloaded to CPU RAM standby rather than deleted
            self.assertEqual(m_a.device, "cpu")
            self.assertEqual(rc.stats()["ram_standby_count"], 1)

            # Re-requesting m_a restores from Host RAM back to cuda:0 without calling loader again!
            m_a2, ret_a2 = rc.get_or_load("mod_a|cuda:0", lambda: _mk("A_NEW"), est_mb=600, on_gpu=True)
            self.assertIs(m_a2, m_a)
            self.assertTrue(ret_a2)
            self.assertEqual(m_a2.device, "cuda:0")
            self.assertEqual(load_cnt["n"], 2)
            self.assertEqual(rc.stats()["ram_restores"], 1)
            rc.clear()

        # 4. GUI EnvModelsTab precision combo + LiveEvalStageWidget heterogeneous badge in ZH & EN
        app = QApplication.instance() or QApplication([])
        apply_app_theme(app)
        prev_ui = get_ui_language()
        try:
            for lang in ("zh", "en"):
                set_ui_language(lang)
                cfg_c = copy.deepcopy(self.cfg)
                cfg_c.setdefault("runtime", {})["ui_language"] = lang
                win = gui_mod.VCEvalMainWindow(cfg_c)
                win.resize(1280, 720)
                win._switch_page(4)
                win.show()
                app.processEvents()

                env_tab = win.tab_env
                self.assertEqual(env_tab.cmb_precision.count(), 2)
                self.assertGreaterEqual(env_tab.cmb_precision.height(), 22)
                self.assertGreaterEqual(env_tab.table.height(), 240)

                stage = LiveEvalStageWidget()
                stage.start_run([{"key": "utmos", "name": "UTMOSv2", "desc": "MOS", "cuda": True}], sample_count=2)
                stage.handle_stage_event({
                    "type": "run_start",
                    "device": "mps",
                    "parallel": True,
                    "accel_badge": "Apple MPS (16GB) + ANE NPU",
                    "sample_count": 2,
                    "engines": [{"key": "utmos", "name": "UTMOSv2", "desc": "MOS", "cuda": True}],
                })
                self.assertIn("ANE NPU", stage.lbl_hw_pill.text())
                stage.stop_animations()
                stage.close()
                win.player_bar.stop()
                win.close()
        finally:
            set_ui_language(prev_ui)

    def test_v0410_deid_gate_fairness_penalties_s8_and_stats(self) -> None:
        """v0.41.0: De-ID hard cap gate, input fairness warnings, capped penalties & deep-voice boom guard, S8 anti-hallucination, noise-resilient prosody, Wilcoxon & Fleiss' Kappa."""
        import copy
        import json
        import tempfile
        from pathlib import Path
        import pandas as pd
        import soundfile as sf
        from PySide6.QtWidgets import QApplication

        import gui_app as gui_mod
        from vc_eval.audio_io import resample_deterministic
        from vc_eval.batch_analytics import (
            build_batch_analytics,
            export_batch_analytics_files,
            parse_sample_metadata,
        )
        from vc_eval.blind_web import analyze_blind_responses, export_blind_web_bundle
        from vc_eval.corpus import (
            STRESS_CONDITION_DIRS,
            mix_at_active_snr,
            synthesize_mechanical_keyboard_noise,
            synthesize_noise_only_clip,
        )
        from vc_eval.gui.battle_card import render_comparison_card_pixmap
        from vc_eval.gui.styles import apply_app_theme
        from vc_eval.html_report import build_interactive_html_report
        from vc_eval.i18n import get_ui_language, set_ui_language
        from vc_eval.metrics_prosody import compute_prosody_preservation
        from vc_eval.report import build_markdown_report
        from vc_eval.scoring import (
            PERCEPTUAL_VETO_RULES,
            SampleEvalResult,
            check_input_fairness,
            compute_scores,
            generate_plain_summary,
            recompute_all,
        )
        from vc_eval.voice_diagnostics import compute_noise_hallucination_metrics

        # ---- 1. Task 1: De-ID Hard Cap Gate (G2_SEVERE, G1_MILD, G0_PASS, G_NA, mild_beautify exemption) ----
        self.assertTrue(any(vr["key"] == "deid_gate" for vr in PERCEPTUAL_VETO_RULES))
        src_ref = _make_sample("SourceVoice", 4.4, 0.0, is_source=True)
        src_ref.dsp["band_low_60_300_pct"] = 35.0
        compute_scores(src_ref, self.cfg)

        vc_passthrough = _make_sample("PassthroughCheat", 4.6, 0.0, is_source=False)
        vc_passthrough.raw_metrics["src_speaker_sim"] = 0.85
        vc_passthrough.raw_metrics["wavlm_src_sim"] = 0.90
        compute_scores(vc_passthrough, self.cfg, source_ref=src_ref)
        self.assertEqual(vc_passthrough.dsp["deid_gate_status"], "G2_SEVERE")
        self.assertGreater(vc_passthrough.dsp["raw_total_score"], 4.0)
        self.assertLessEqual(vc_passthrough.total_score, 2.60)
        self.assertEqual(vc_passthrough.grade, "C")
        self.assertTrue(any("G2" in d for d in vc_passthrough.diagnostics))

        vc_mild = _make_sample("MildLeakVC", 4.5, 0.0, is_source=False)
        vc_mild.raw_metrics["src_speaker_sim"] = 0.62
        compute_scores(vc_mild, self.cfg, source_ref=src_ref)
        self.assertEqual(vc_mild.dsp["deid_gate_status"], "G1_MILD")
        self.assertLessEqual(vc_mild.total_score, 3.30)
        self.assertEqual(vc_mild.grade, "B")

        vc_wlm_only = _make_sample("WavLMLeakOnly", 4.5, 0.0, is_source=False)
        vc_wlm_only.raw_metrics["src_speaker_sim"] = None
        vc_wlm_only.raw_metrics["wavlm_src_sim"] = 0.88
        compute_scores(vc_wlm_only, self.cfg, source_ref=src_ref)
        self.assertEqual(vc_wlm_only.dsp["deid_gate_status"], "G2_SEVERE")
        self.assertLessEqual(vc_wlm_only.total_score, 2.60)

        vc_clean = _make_sample("CleanDeID", 4.5, 0.0, is_source=False)
        vc_clean.raw_metrics["src_speaker_sim"] = 0.14
        compute_scores(vc_clean, self.cfg, source_ref=src_ref)
        self.assertEqual(vc_clean.dsp["deid_gate_status"], "G0_PASS")
        self.assertAlmostEqual(vc_clean.total_score, vc_clean.dsp["raw_total_score"], places=4)
        self.assertGreater(vc_clean.total_score, 4.0)

        # mild_beautify mode exempts high source similarity from capping
        cfg_mild = copy.deepcopy(self.cfg)
        cfg_mild.setdefault("deid_gate", {})["mode"] = "mild_beautify"
        vc_beautify = _make_sample("MildBeautify", 4.6, 0.0, is_source=False)
        vc_beautify.raw_metrics["src_speaker_sim"] = 0.88
        compute_scores(vc_beautify, cfg_mild, source_ref=src_ref)
        self.assertEqual(vc_beautify.dsp["deid_gate_status"], "G_EXEMPT")
        self.assertAlmostEqual(vc_beautify.total_score, vc_beautify.dsp["raw_total_score"], places=4)
        self.assertGreater(vc_beautify.total_score, 4.0)

        # Missing source reference -> G_NA + summary warning note
        vc_no_src = _make_sample("NoSrcVC", 4.2, 0.0, is_source=False)
        vc_no_src.raw_metrics["src_speaker_sim"] = None
        vc_no_src.raw_metrics["wavlm_src_sim"] = None
        compute_scores(vc_no_src, self.cfg)
        self.assertEqual(vc_no_src.dsp["deid_gate_status"], "G_NA")
        sum_no_src = generate_plain_summary([vc_no_src], self.cfg)
        self.assertTrue(any("去原声" in b or "De-ID" in b for b in sum_no_src["bullets"]))

        # ---- 2. Task 2: Input encoding / bitrate / SR fairness warnings ----
        s_hi = _make_sample("HiQual_48k", 4.2, 0.0, is_source=False)
        s_hi.path = "hi_48k.mp3"
        s_hi.dsp.update({"orig_sr": 48000, "source_codec": "mp3", "source_bit_rate_kbps": 128.0, "active_rms_db": -20.0})
        s_lo = _make_sample("LowBit_16k", 3.6, 0.0, is_source=False)
        s_lo.path = "lo_16k.mp3"
        s_lo.dsp.update({"orig_sr": 16000, "source_codec": "mp3", "source_bit_rate_kbps": 33.0, "active_rms_db": -21.0})
        recompute_all([s_hi, s_lo], self.cfg)
        f_fwd = check_input_fairness([s_hi, s_lo])
        f_rev = check_input_fairness([s_lo, s_hi])
        self.assertEqual([x["kind"] for x in f_fwd], [x["kind"] for x in f_rev])
        kinds = {x["kind"] for x in f_fwd}
        self.assertIn("low_bitrate", kinds)
        self.assertIn("bitrate_ratio", kinds)
        self.assertIn("sample_rate_mismatch", kinds)

        # Matched lossless WAVs -> zero warnings
        w1 = _make_sample("WavA", 4.0, 0.0, is_source=False)
        w1.path = "a.wav"
        w1.dsp.update({"orig_sr": 48000, "source_codec": "pcm_s16le", "source_bit_rate_kbps": 768.0, "active_rms_db": -20.0})
        w2 = _make_sample("WavB", 4.0, 0.0, is_source=False)
        w2.path = "b.wav"
        w2.dsp.update({"orig_sr": 48000, "source_codec": "pcm_s16le", "source_bit_rate_kbps": 768.0, "active_rms_db": -20.5})
        self.assertEqual(check_input_fairness([w1, w2]), [])

        # ---- 3. Task 3: Capped penalties + deep male voice boom_pen anti-false-positive ----
        vc_extreme = _make_sample("MultiFlawVC", 3.2, 0.05, is_source=False)
        vc_extreme.raw_metrics.update({"prosody_f0_corr": 0.15, "dns_bak": 3.4, "utmosv2_min": 0.8})
        vc_extreme.dsp.update({
            "effective_bw98_hz": 2800.0,
            "mid_hnr_db": -2.5,
            "wet_smear_pct": 65.0,
            "band_low_60_300_pct": 75.0,
            "f0_median_hz": 180.0,
            "peak_db": -0.1,
            "metallic_harshness_index": 90.0,
            "vocoder_buzz_index": 85.0,
            "pitch_glitch_pct": 12.0,
            "formant_issue": "pitch_only_shift",
            "chunk_click_count": 10,
        })
        compute_scores(vc_extreme, self.cfg)
        pb = vc_extreme.dsp["penalty_breakdown"]
        self.assertGreater(pb["g1_pen_raw"], 1.25)
        self.assertGreater(pb["g2_pen_raw"], 1.25)
        self.assertAlmostEqual(pb["g1_pen_capped"], 1.25, places=4)
        self.assertAlmostEqual(pb["g2_pen_capped"], 1.25, places=4)
        self.assertLessEqual(pb["g4_pen_capped"], 0.90)

        # Clean deep male voice must NOT be falsely penalized by boom_pen
        vc_deep_clean = _make_sample("DeepCleanMale", 4.2, 0.0, is_source=False)
        vc_deep_clean.dsp.update({
            "band_low_60_300_pct": 66.0,
            "mid_hnr_db": 2.1,
            "f0_median_hz": 112.0,
            "low_freq_delta_vs_ref_pct": 5.0,
            "effective_bw98_hz": 7200.0,
        })
        compute_scores(vc_deep_clean, self.cfg)
        self.assertEqual(vc_deep_clean.dsp["penalty_breakdown"]["boom_pen"], 0.0)

        # Muddy low-end buildup DOES trigger boom_pen
        vc_muddy_boom = _make_sample("MuddyBoom", 4.2, 0.0, is_source=False)
        vc_muddy_boom.dsp.update({
            "band_low_60_300_pct": 68.0,
            "mid_hnr_db": -0.9,
            "f0_median_hz": 112.0,
        })
        compute_scores(vc_muddy_boom, self.cfg)
        self.assertGreater(vc_muddy_boom.dsp["penalty_breakdown"]["boom_pen"], 0.0)

        # Penalties toggle off
        cfg_nopen = copy.deepcopy(self.cfg)
        cfg_nopen.setdefault("penalties", {})["enabled"] = False
        compute_scores(vc_extreme, cfg_nopen)
        self.assertEqual(vc_extreme.dsp["penalty_breakdown"]["g1_pen_capped"], 0.0)
        self.assertEqual(vc_extreme.dsp["penalty_breakdown"]["g2_pen_capped"], 0.0)

        # ---- 4. Task 4: S8_noise_only anti-hallucination + noise-resilient prosody ----
        self.assertIn(("S8", "S8_noise_only"), STRESS_CONDITION_DIRS)
        s8_48k = synthesize_noise_only_clip(duration_sec=10.0, sr=48000, seed=42)
        s8_48k_b = synthesize_noise_only_clip(duration_sec=10.0, sr=48000, seed=42)
        self.assertEqual(len(s8_48k), 480000)
        self.assertTrue(np.allclose(s8_48k, s8_48k_b))

        # Pure silence -> 0.0% hallucination
        sil_m = compute_noise_hallucination_metrics(np.zeros(16000 * 5, dtype=np.float32), sr=16000)
        self.assertEqual(sil_m["hallucination_voiced_pct"], 0.0)
        self.assertEqual(sil_m["false_trigger_sec"], 0.0)
        self.assertEqual(sil_m["false_trigger_peak_db"], -90.0)

        # Raw S8 mechanical keyboard + fan -> near-zero false trigger
        s8_16k = resample_deterministic(s8_48k, 48000, 16000)
        raw_s8_m = compute_noise_hallucination_metrics(s8_16k, sr=16000)
        self.assertLess(raw_s8_m["hallucination_voiced_pct"], 1.0)

        # Inject 1.5s pseudo-voiced speech harmonic burst -> reliably detected
        halluc_16k = s8_16k.copy()
        t_h = np.arange(int(1.5 * 16000), dtype=np.float32) / 16000.0
        voiced_burst = (
            0.14 * np.sin(2.0 * np.pi * 185.0 * t_h)
            + 0.09 * np.sin(2.0 * np.pi * 370.0 * t_h)
            + 0.05 * np.sin(2.0 * np.pi * 555.0 * t_h)
            + 0.03 * np.sin(2.0 * np.pi * 740.0 * t_h)
        ).astype(np.float32)
        halluc_16k[16000 * 3 : 16000 * 3 + len(voiced_burst)] += voiced_burst
        hal_m = compute_noise_hallucination_metrics(halluc_16k, sr=16000)
        self.assertGreaterEqual(hal_m["hallucination_voiced_pct"], 10.0)
        self.assertGreaterEqual(hal_m["false_trigger_sec"], 1.0)
        self.assertGreater(hal_m["false_trigger_peak_db"], -25.0)

        # Prosody preservation under S2 mechanical keyboard noise stays high & deterministic
        sr16 = 16000
        t_p = np.arange(sr16 * 3, dtype=np.float32) / float(sr16)
        f0_contour = 150.0 + 45.0 * np.sin(2.0 * np.pi * 0.7 * t_p)
        phase = 2.0 * np.pi * np.cumsum(f0_contour) / float(sr16)
        env = 0.55 + 0.45 * np.sin(2.0 * np.pi * 1.4 * t_p)
        clean_sp = (env * (0.16 * np.sin(phase) + 0.08 * np.sin(2.0 * phase) + 0.04 * np.sin(3.0 * phase))).astype(np.float32)
        kb16 = synthesize_mechanical_keyboard_noise(len(clean_sp), sr=sr16, clicks_per_sec=6.0, seed=7)
        noisy_sp = mix_at_active_snr(clean_sp, kb16, sr=sr16, snr_db=10.0)
        pr1 = compute_prosody_preservation(noisy_sp, clean_sp)
        pr2 = compute_prosody_preservation(noisy_sp, clean_sp)
        self.assertEqual(pr1, pr2)
        self.assertGreater(pr1["prosody_f0_corr"], 0.70)

        # ---- 5. Task 5: Paired Wilcoxon + 95% Bootstrap CI + Conversion Bucket + S8 batch + Fleiss' Kappa ----
        meta_m2f = parse_sample_metadata("OurVC/zh_01_S1_M2F.wav", "/data/M2F/S1_clean/zh_01_S1_M2F.wav")
        self.assertEqual(meta_m2f["condition"], "S1")
        self.assertEqual(meta_m2f["bucket"], "M2F")
        meta_s8 = parse_sample_metadata("OurVC/zh_01_S8.wav", "/data/S8_noise_only/zh_01_S8.wav")
        self.assertEqual(meta_s8["condition"], "S8")

        batch_rows = []
        for idx_c in range(6):
            bkt = "M2F" if idx_c < 3 else "M2M"
            cond = "S1" if idx_c % 2 == 0 else "S2"
            stem = f"zh_{idx_c+1:02d}_{cond}_{bkt}.wav"
            ra = _make_sample(f"SysA/{stem}", 4.35 + 0.04 * idx_c, 0.0, is_source=False)
            ra.group = "SysA"
            ra.path = f"/tmp/SysA/{bkt}/{stem}"
            compute_scores(ra, self.cfg)
            rb = _make_sample(f"SysB/{stem}", 3.55 + 0.03 * idx_c, 0.04, is_source=False)
            rb.group = "SysB"
            rb.path = f"/tmp/SysB/{bkt}/{stem}"
            compute_scores(rb, self.cfg)
            batch_rows.extend([ra, rb])

        # Add S8 clips for both systems
        s8_a = _make_sample("SysA/noise_01_S8.wav", 3.5, 0.0, is_source=False)
        s8_a.group = "SysA"
        s8_a.path = "/tmp/SysA/S8_noise_only/noise_01_S8.wav"
        s8_a.dsp.update({"hallucination_voiced_pct": 0.0, "false_trigger_sec": 0.0, "false_trigger_peak_db": -90.0})
        compute_scores(s8_a, self.cfg)
        s8_b = _make_sample("SysB/noise_01_S8.wav", 3.5, 0.0, is_source=False)
        s8_b.group = "SysB"
        s8_b.path = "/tmp/SysB/S8_noise_only/noise_01_S8.wav"
        s8_b.dsp.update({"hallucination_voiced_pct": 14.5, "false_trigger_sec": 1.45, "false_trigger_peak_db": -16.2})
        compute_scores(s8_b, self.cfg)
        batch_rows.extend([s8_a, s8_b])

        an_fwd = build_batch_analytics(batch_rows)
        an_rev = build_batch_analytics(list(reversed(batch_rows)))
        # Strict 0.0000 drift between forward and reverse ordering
        self.assertEqual(an_fwd["pairwise_significance"], an_rev["pairwise_significance"])
        self.assertEqual(an_fwd["bucket_matrix"], an_rev["bucket_matrix"])
        self.assertEqual(an_fwd["noise_hallucination_summary"], an_rev["noise_hallucination_summary"])

        self.assertEqual(len(an_fwd["pairwise_significance"]), 1)
        ps0 = an_fwd["pairwise_significance"][0]
        # S8 noise-only clips are isolated from speech Wilcoxon pairing (6 speech pairs)
        self.assertEqual(ps0["n_paired"], 6)
        self.assertNotIn("S8", an_fwd["condition_matrix"])
        self.assertTrue(ps0["significant_p05"])
        self.assertLess(ps0["wilcoxon_p"], 0.05)
        self.assertGreater(ps0["ci95_low"], 0.0)
        self.assertEqual(ps0["wins_a"], 6)
        self.assertIn("M2F", an_fwd["bucket_matrix"])
        self.assertIn("M2M", an_fwd["bucket_matrix"])
        self.assertEqual(len(an_fwd["noise_hallucination_summary"]), 2)

        with tempfile.TemporaryDirectory() as tmp:
            td = Path(tmp)
            exp_files = export_batch_analytics_files(an_fwd, td, prefix="test_b")
            df_bm = pd.read_csv(exp_files["breakdown_csv"])
            self.assertIn("Bucket", set(df_bm["axis"]))
            md_txt = build_markdown_report([src_ref, vc_passthrough, s_hi, s_lo], self.cfg, batch_analytics=an_fwd)
            html_txt = build_interactive_html_report([src_ref, vc_passthrough, s_hi, s_lo], self.cfg, batch_analytics=an_fwd, embed_audio=False)
            self.assertIn("Wilcoxon", md_txt)
            self.assertIn("S8", md_txt)
            self.assertIn("Wilcoxon", html_txt)
            self.assertIn("fair-banner", html_txt)
            self.assertIn("gate-g2", html_txt)

            # Blind web Fleiss' Kappa (unanimous vs split raters)
            d_a = td / "sys_a"
            d_b = td / "sys_b"
            d_a.mkdir()
            d_b.mkdir()
            for k_i in range(4):
                sf.write(d_a / f"c{k_i}.wav", clean_sp[:16000], 16000, subtype="PCM_16")
                sf.write(d_b / f"c{k_i}.wav", clean_sp[:16000] * 0.7, 16000, subtype="PCM_16")
            b_meta = export_blind_web_bundle([("SysA", d_a), ("SysB", d_b)], td / "blind_pack", max_pairs=4)
            key_obj = json.loads(Path(b_meta["answer_key_json"]).read_text(encoding="utf-8"))
            real_tids = [t["trial_id"] for t in key_obj["trials"] if not t["is_anchor"]]
            anc_tid = next(t["trial_id"] for t in key_obj["trials"] if t["is_anchor"])

            # 3 raters with 100% unanimous agreement (2 A, 2 B) -> Fleiss' Kappa == 1.0
            resp_dir = td / "resp_agree"
            resp_dir.mkdir()
            for r_i in range(3):
                ans = [{"trial_id": anc_tid, "swapped": False, "vote": "L"}]
                for ti, tid in enumerate(real_tids):
                    ans.append({"trial_id": tid, "swapped": False, "vote": "L" if ti < 2 else "R"})
                (resp_dir / f"r{r_i}.json").write_text(
                    json.dumps({"participant_id": f"rater_{r_i}", "ui_language": "en", "answers": ans}),
                    encoding="utf-8",
                )
            an_agree = analyze_blind_responses(b_meta["answer_key_json"], resp_dir, out_dir=td / "out_agree")
            self.assertEqual(an_agree["fleiss_kappa"], 1.0)
            self.assertEqual(an_agree["inter_rater_agreement_pct"], 100.0)
            self.assertEqual(an_agree["agreement_level"], "substantial")
            self.assertEqual(len(an_agree["per_rater_summaries"]), 3)
            self.assertIn("Fleiss' Kappa", Path(an_agree["report_md"]).read_text(encoding="utf-8"))

            # 3 raters completely split (A, B, TIE on every trial) -> poor_split (< 0.21)
            resp_split = td / "resp_split"
            resp_split.mkdir()
            votes_cycle = ["L", "R", "TIE"]
            for r_i in range(3):
                ans = [{"trial_id": anc_tid, "swapped": False, "vote": "L"}]
                for tid in real_tids:
                    ans.append({"trial_id": tid, "swapped": False, "vote": votes_cycle[r_i]})
                (resp_split / f"r{r_i}.json").write_text(
                    json.dumps({"participant_id": f"split_{r_i}", "ui_language": "zh", "answers": ans}),
                    encoding="utf-8",
                )
            an_split = analyze_blind_responses(b_meta["answer_key_json"], resp_split, out_dir=td / "out_split")
            self.assertLess(an_split["fleiss_kappa"], 0.21)
            self.assertEqual(an_split["agreement_level"], "poor_split")

        # ---- 6. GUI: CompareTab G2 badge + Fairness banner + RulesDialog De-ID Gate live toggle + Battle Card ----
        app = QApplication.instance() or QApplication([])
        apply_app_theme(app)
        prev_ui = get_ui_language()
        try:
            for lang in ("zh", "en"):
                set_ui_language(lang)
                cfg_c = copy.deepcopy(self.cfg)
                cfg_c.setdefault("runtime", {})["ui_language"] = lang
                win = gui_mod.VCEvalMainWindow(cfg_c)
                win.resize(1280, 720)
                win.show()
                app.processEvents()

                # Populate CompareTab with source + G2-capped + mismatched bitrate/SR sample
                r_list = [copy.deepcopy(src_ref), copy.deepcopy(vc_passthrough), copy.deepcopy(s_lo), copy.deepcopy(vc_clean)]
                recompute_all(r_list, cfg_c)
                win.tab_compare.results = r_list
                win.tab_compare._render_results()
                app.processEvents()

                self.assertTrue(win.tab_compare.lbl_fairness_banner.isVisible())
                row_names = [win.tab_compare.tbl_rank.item(i, 1).text() for i in range(win.tab_compare.tbl_rank.rowCount())]
                self.assertTrue(any("G2" in nm for nm in row_names), f"Missing G2 badge in {row_names}")

                # Battle Card renders cleanly with fairness banner + G2 pill
                pix = render_comparison_card_pixmap(r_list, cfg_c, weight_pill_text="Balanced 30/30/20/20")
                self.assertFalse(pix.isNull())
                self.assertGreater(pix.height(), 500)

                # RulesDialog Tab 2 live De-ID gate toggle switches passthrough from G2_SEVERE -> G_EXEMPT
                dlg = gui_mod.ScoringRulesAndWeightsDialog(
                    parent=win,
                    cfg=cfg_c,
                    get_state_fn=win._get_live_weight_state,
                    on_rules_changed=win.tab_compare.recompute_after_rules_changed,
                    persist_config=False,
                )
                dlg.tabs.setCurrentIndex(1)
                dlg.show()
                app.processEvents()
                self.assertTrue(dlg.chk_deid_gate.isChecked())
                idx_mild = dlg.cmb_deid_mode.findData("mild_beautify")
                dlg.cmb_deid_mode.setCurrentIndex(idx_mild)
                app.processEvents()
                pt_after = next(r for r in win.tab_compare.results if r.name == "PassthroughCheat")
                self.assertEqual(pt_after.dsp["deid_gate_status"], "G_EXEMPT")
                self.assertGreater(pt_after.total_score, 4.0)
                dlg.close()
                win.player_bar.stop()
                win.close()
        finally:
            set_ui_language(prev_ui)

    def test_v0420_s8_isolation_mixed_fairness_ci_gate_and_engine_diagnostics(self) -> None:
        import copy
        from vc_eval.batch_analytics import build_batch_analytics
        from vc_eval.history import evaluate_regression_gate
        from vc_eval.human_aligner import evolve_alignment_profile
        from vc_eval.scoring import check_input_fairness

        # 1. S8 noise-only isolation: clean silence on S8 must NOT drag down SysA speech total_score
        rows = []
        for idx in range(5):
            stem = f"zh_{idx+1:02d}_S1_M2F.wav"
            ra = _make_sample(f"SysA/{stem}", 4.30, 0.0, is_source=False)
            ra.group = "SysA"
            ra.path = f"/tmp/SysA/{stem}"
            compute_scores(ra, self.cfg)
            rb = _make_sample(f"SysB/{stem}", 3.60, 0.04, is_source=False)
            rb.group = "SysB"
            rb.path = f"/tmp/SysB/{stem}"
            compute_scores(rb, self.cfg)
            rows.extend([ra, rb])

        s8_a = _make_sample("SysA/noise_S8.wav", 1.10, 0.0, is_source=False)
        s8_a.group = "SysA"
        s8_a.path = "/tmp/SysA/S8_noise_only/noise_S8.wav"
        s8_a.dsp.update({"hallucination_voiced_pct": 0.0, "false_trigger_sec": 0.0, "false_trigger_peak_db": -90.0})
        compute_scores(s8_a, self.cfg)

        s8_b = _make_sample("SysB/noise_S8.wav", 3.80, 0.0, is_source=False)
        s8_b.group = "SysB"
        s8_b.path = "/tmp/SysB/S8_noise_only/noise_S8.wav"
        s8_b.dsp.update({"hallucination_voiced_pct": 18.0, "false_trigger_sec": 1.80, "false_trigger_peak_db": -14.0})
        compute_scores(s8_b, self.cfg)
        rows.extend([s8_a, s8_b])

        an_fwd = build_batch_analytics(rows)
        an_rev = build_batch_analytics(list(reversed(rows)))
        self.assertEqual(an_fwd["system_summary"], an_rev["system_summary"])
        self.assertEqual(an_fwd["pairwise_significance"], an_rev["pairwise_significance"])

        sum_map = {s["system"]: s for s in an_fwd["system_summary"]}
        self.assertEqual(sum_map["SysA"]["speech_count"], 5)
        self.assertEqual(sum_map["SysA"]["s8_count"], 1)
        self.assertTrue(sum_map["SysA"]["s8_pass_clean"])
        self.assertFalse(sum_map["SysB"]["s8_pass_clean"])
        self.assertGreater(sum_map["SysA"]["total_score"], 4.0)
        self.assertNotIn("S8", an_fwd["condition_matrix"])
        self.assertEqual(an_fwd["pairwise_significance"][0]["n_paired"], 5)

        # 2. CI regression gate catches S8 hallucination regression AND new G2_SEVERE leakage
        base_doc = {
            "system_summary": [
                {
                    "system": "OurVC",
                    "total_score": 4.20,
                    "dim_naturalness": 4.20,
                    "dim_acoustic": 4.20,
                    "dim_intelligibility": 4.20,
                    "dim_stability": 4.20,
                    "s8_hallucination_pct": 0.0,
                    "s8_pass_clean": True,
                    "deid_g2_count": 0,
                }
            ],
            "condition_matrix": {"S1": {"OurVC": 4.20}},
        }
        curr_s8_regressed = copy.deepcopy(base_doc)
        curr_s8_regressed["system_summary"][0]["s8_hallucination_pct"] = 9.5
        curr_s8_regressed["system_summary"][0]["s8_pass_clean"] = False
        gate_s8 = evaluate_regression_gate(base_doc, curr_s8_regressed, target_system="OurVC")
        self.assertFalse(gate_s8["passed"])
        self.assertTrue(any("S8" in f for f in gate_s8["failures"]))

        curr_g2_regressed = copy.deepcopy(base_doc)
        curr_g2_regressed["system_summary"][0]["deid_g2_count"] = 1
        gate_g2 = evaluate_regression_gate(base_doc, curr_g2_regressed, target_system="OurVC")
        self.assertFalse(gate_g2["passed"])
        self.assertTrue(any("G2_SEVERE" in f for f in gate_g2["failures"]))

        # 3. Mixed lossless WAV vs lossy 96kbps MP3 input fairness check
        s_wav = _make_sample("Ours.wav", 4.1, 0.0)
        s_wav.dsp.update({"orig_sr": 48000, "source_codec": "pcm_s16le", "source_bit_rate_kbps": 768.0, "active_rms_db": -22.0})
        s_mp3 = _make_sample("Comp.mp3", 3.9, 0.0)
        s_mp3.path = "Comp.mp3"
        s_mp3.dsp.update({"orig_sr": 48000, "source_codec": "mp3", "source_bit_rate_kbps": 96.0, "active_rms_db": -22.0})
        fair_alerts = check_input_fairness([s_wav, s_mp3])
        mixed = [a for a in fair_alerts if a["kind"] == "mixed_lossless_lossy"]
        self.assertEqual(len(mixed), 1)
        self.assertEqual(mixed[0]["severity"], "warning")

        # 4. Human aligner flagged_engines (negative SRCC / low agreement) + low Fleiss' Kappa promotion block
        eval_recs = []
        votes = []
        for i in range(6):
            na, nb = f"A_{i}", f"B_{i}"
            eval_recs.append({
                "name": na,
                "path": f"{na}.wav",
                "dim_naturalness": 4.4,
                "dim_acoustic": 4.3,
                "dim_intelligibility": 4.2,
                "dim_stability": 4.3,
                "eng_utmos": 4.4 - 0.02 * i,
                "eng_dnsmos": 2.1 + 0.05 * i,  # deliberately inverted vs human preference
            })
            eval_recs.append({
                "name": nb,
                "path": f"{nb}.wav",
                "dim_naturalness": 3.4,
                "dim_acoustic": 3.5,
                "dim_intelligibility": 3.6,
                "dim_stability": 3.5,
                "eng_utmos": 3.4 - 0.02 * i,
                "eng_dnsmos": 4.6 - 0.05 * i,  # inverted
            })
            votes.append((na, nb, "A"))

        align_res = evolve_alignment_profile(eval_recs, votes, self.cfg, inter_rater_kappa=0.12)
        self.assertFalse(align_res["promoted"])
        self.assertIsNotNone(align_res["promotion_blocked_reason"])
        flagged_keys = {x["key"] for x in align_res["flagged_engines"]}
        self.assertIn("dnsmos", flagged_keys)

    def test_v0430_redimnet2_qwen3_asr_and_spectra_aasist3(self) -> None:
        """v0.43.0: 21-engine registry with ReDimNet2-B6 (ONNX + deid_gate), Qwen3-ASR 0.6B & Spectra-AASIST3."""
        import copy
        from unittest import mock

        from vc_eval.engines import get_all_plugins, get_default_engines_for_language, get_plugin
        from vc_eval.engines.p19_redimnet2 import ReDimNet2Plugin
        from vc_eval.engines.p20_qwen3_asr import Qwen3ASRPlugin
        from vc_eval.engines.p21_aasist3 import SpectraAASIST3Plugin
        from vc_eval.i18n import get_ui_language, localize_diagnostic, set_ui_language, tr_engine_meta, tr_score_col
        from vc_eval.metrics_aasist3 import (
            AASIST3_WINDOW_SAMPLES,
            SpectraAASIST3Metric,
            apply_preemphasis,
            logits_to_bonafide_probs,
            pad_or_crop_aasist3,
        )
        from vc_eval.metrics_qwen3_asr import QWEN3_LANG_MAP, _clean_qwen3_transcript
        from vc_eval.metrics_redimnet2 import REDIMNET2_INPUT_SAMPLES, ReDimNet2SpeakerMetric, _prepare_fixed_6s
        from vc_eval.net_env import inspect_models_status
        from vc_eval.scoring import compute_scores

        # 1. Auto-discovery & presets (21 total engines)
        plugins = get_all_plugins(force_reload=True)
        self.assertEqual(len(plugins), 22)
        for key in ("redimnet2", "qwen3_asr", "aasist3"):
            self.assertIsNotNone(get_plugin(key))

        from vc_eval.accelerator import is_qwen3_asr_supported

        exp_zh_asr = "qwen3_asr" if is_qwen3_asr_supported() else "asr"
        std_zh = get_default_engines_for_language("zh", preset="all", content_type="speech")
        flg_zh = get_default_engines_for_language("zh", preset="flagship", content_type="speech")
        fast_zh = get_default_engines_for_language("zh", preset="fast", content_type="speech")
        self.assertTrue(std_zh["redimnet2"])
        self.assertTrue(std_zh[exp_zh_asr])
        self.assertFalse(std_zh["aasist3"])
        self.assertTrue(flg_zh["redimnet2"])
        self.assertTrue(flg_zh[exp_zh_asr])
        self.assertTrue(flg_zh["aasist3"])
        self.assertFalse(fast_zh["qwen3_asr"])
        self.assertFalse(fast_zh["asr"])
        self.assertFalse(fast_zh["aasist3"])

        # 2. ReDimNet2-B6 preprocessing, deid_gate integration & live ONNX inference if cached
        short_x = np.linspace(-0.2, 0.2, 16000, dtype=np.float32)
        padded_6s = _prepare_fixed_6s(short_x)
        self.assertEqual(padded_6s.shape, (REDIMNET2_INPUT_SAMPLES,))
        long_x = np.arange(120000, dtype=np.float32)
        cropped_6s = _prepare_fixed_6s(long_x)
        self.assertEqual(cropped_6s.shape, (REDIMNET2_INPUT_SAMPLES,))
        self.assertEqual(cropped_6s[0], float((120000 - REDIMNET2_INPUT_SAMPLES) // 2))

        # ReDimNet2 alone triggers deid_gate G2_SEVERE & G1_MILD
        vc_rdm_sev = _make_sample("ReDimLeakSevere", 4.5, 0.0, is_source=False)
        vc_rdm_sev.raw_metrics["src_speaker_sim"] = None
        vc_rdm_sev.raw_metrics["wavlm_src_sim"] = None
        vc_rdm_sev.raw_metrics["redimnet2_src_sim"] = 0.76
        vc_rdm_sev.raw_metrics["redimnet2_consistency_mean"] = 0.85
        vc_rdm_sev.raw_metrics["redimnet2_consistency_min"] = 0.78
        compute_scores(vc_rdm_sev, self.cfg)
        self.assertEqual(vc_rdm_sev.dsp["deid_gate_status"], "G2_SEVERE")
        self.assertLessEqual(vc_rdm_sev.total_score, 2.60)
        self.assertTrue(any("ReDimNet2" in d for d in vc_rdm_sev.diagnostics))

        vc_rdm_ok = _make_sample("ReDimClean", 4.4, 0.0, is_source=False)
        vc_rdm_ok.raw_metrics["src_speaker_sim"] = None
        vc_rdm_ok.raw_metrics["wavlm_src_sim"] = None
        vc_rdm_ok.raw_metrics["redimnet2_src_sim"] = 0.12
        vc_rdm_ok.raw_metrics["redimnet2_tgt_sim"] = 0.74
        vc_rdm_ok.raw_metrics["redimnet2_consistency_mean"] = 0.88
        vc_rdm_ok.raw_metrics["redimnet2_consistency_min"] = 0.80
        compute_scores(vc_rdm_ok, self.cfg)
        self.assertEqual(vc_rdm_ok.dsp["deid_gate_status"], "G0_PASS")
        self.assertGreater(vc_rdm_ok.engine_scores["redimnet2"], 4.2)

        # If ReDimNet2 ONNX is cached locally, verify real deterministic ONNX execution + DirectML==CPU parity!
        statuses = {x["key"]: x for x in inspect_models_status(force_refresh=True)}
        if statuses.get("redimnet2", {}).get("ready"):
            rm = ReDimNet2SpeakerMetric(prefer_accelerator=True)
            rm_cpu = ReDimNet2SpeakerMetric(prefer_accelerator=False)
            sr = 16000
            tt = np.arange(sr * 3, dtype=np.float32) / float(sr)
            sig = (0.22 * np.sin(2.0 * np.pi * 175.0 * tt) + 0.08 * np.sin(2.0 * np.pi * 350.0 * tt)).astype(np.float32)
            emb_a = rm.extract_embedding(sig)
            emb_b = rm.extract_embedding(sig)
            emb_cpu = rm_cpu.extract_embedding(sig)
            self.assertIsNotNone(emb_a)
            self.assertEqual(emb_a.shape, (192,))
            self.assertAlmostEqual(float(np.linalg.norm(emb_a)), 1.0, places=3)
            self.assertTrue(np.allclose(emb_a, emb_b, atol=1e-5))
            self.assertGreater(float(np.dot(emb_a, emb_cpu)), 0.9999)
            ev = rm.evaluate(sig, src_emb=emb_a)
            self.assertAlmostEqual(ev["redimnet2_src_sim"], 1.0, places=3)

        # 3. Qwen3-ASR 0.6B parsing, language coverage, score normalization & diagnostics
        from vc_eval.runtime_cache import REFERENCE_FREE_PLUGINS

        self.assertEqual(Qwen3ASRPlugin.spec.repo_id, "Qwen/Qwen3-ASR-0.6B-hf")
        self.assertIn("aasist3", REFERENCE_FREE_PLUGINS)
        self.assertIn("zh", QWEN3_LANG_MAP)
        self.assertIn("en", QWEN3_LANG_MAP)
        self.assertIsNone(QWEN3_LANG_MAP["global"])
        self.assertEqual(_clean_qwen3_transcript("language Chinese<asr_text>你好世界"), "你好世界")
        self.assertEqual(_clean_qwen3_transcript("hello world"), "hello world")

        r_q = _make_sample("QwenASRTest", 4.1, 0.0, is_source=False)
        r_q.raw_metrics["asr_cer"] = None
        r_q.raw_metrics["qwen3_asr_err"] = 0.08
        r_q.raw_metrics["qwen3_asr_metric_kind"] = "WER"
        r_q.asr_diff = ["Omit[hello]"]
        q_score = Qwen3ASRPlugin().normalize_scores(r_q, self.cfg)["qwen3_asr"]
        self.assertIsNotNone(q_score)
        import math

        wer_scale = max(0.1, float(self.cfg.get("sub_weights", {}).get("wer_penalty_scale", 2.0)))
        self.assertAlmostEqual(q_score, 1.0 + 4.0 * math.exp(-wer_scale * 0.08), places=3)
        self.assertTrue(Qwen3ASRPlugin().check_diagnostics(r_q))
        r_qc = _make_sample("QwenASRCER", 4.1, 0.0, is_source=False)
        r_qc.raw_metrics["qwen3_asr_err"] = 0.08
        r_qc.raw_metrics["qwen3_asr_metric_kind"] = "CER"
        cer_scale = float(self.cfg.get("sub_weights", {}).get("cer_penalty_scale", 4.0))
        self.assertAlmostEqual(Qwen3ASRPlugin().normalize_scores(r_qc, self.cfg)["qwen3_asr"], 5.0 * (1.0 - 0.08 * cer_scale), places=3)
        r_qc.raw_metrics["qwen3_asr_err"] = 0.30
        q_tail = Qwen3ASRPlugin().normalize_scores(r_qc, self.cfg)["qwen3_asr"]
        self.assertIsNotNone(q_tail)
        self.assertGreater(q_tail, 1.0)

        # 4. Spectra-AASIST3 preemphasis, fixed windowing, bonafide softmax & score normalization
        x_pre = np.array([1.0, 2.0, 4.0, 8.0], dtype=np.float32)
        y_pre = apply_preemphasis(x_pre, 0.97)
        self.assertAlmostEqual(float(y_pre[0]), 1.0, places=5)
        self.assertTrue(np.allclose(y_pre[1:], x_pre[1:] - 0.97 * x_pre[:-1]))

        w_pad = pad_or_crop_aasist3(np.ones(1000, dtype=np.float32))
        self.assertEqual(w_pad.shape, (AASIST3_WINDOW_SAMPLES,))

        # index 0 = spoof, index 1 = bonafide
        probs = logits_to_bonafide_probs(np.array([[-4.0, 4.0], [4.0, -4.0], [0.0, 0.0]], dtype=np.float32))
        self.assertGreater(probs[0], 0.999)
        self.assertLess(probs[1], 0.001)
        self.assertAlmostEqual(float(probs[2]), 0.5, places=5)

        # Mocked ONNX session end-to-end deterministic run on SpectraAASIST3Metric
        fake_m = SpectraAASIST3Metric.__new__(SpectraAASIST3Metric)
        fake_sess = mock.MagicMock()
        fake_sess.run.side_effect = lambda _outs, feed: [
            np.tile(np.array([[-2.0, 2.0]], dtype=np.float32), (feed["x"].shape[0], 1))
        ]
        fake_m.session = fake_sess
        fake_m.input_name = "x"
        fake_m.output_name = "logits"
        t_s = np.arange(16000 * 6, dtype=np.float32) / 16000.0
        sig6 = (0.2 * np.sin(2.0 * np.pi * 200.0 * t_s)).astype(np.float32)
        aa_out = fake_m.evaluate(sig6, sr=16000)
        self.assertGreater(aa_out["aasist3_bonafide_prob"], 0.95)
        self.assertGreaterEqual(len(aa_out["_timeline"]), 2)

        r_aa = _make_sample("AASIST3Spoof", 4.0, 0.0, is_source=False)
        r_aa.raw_metrics.update({"aasist3_bonafide_prob": 0.15, "aasist3_bonafide_p20": 0.08, "aasist3_bonafide_min": 0.05})
        self.assertLess(SpectraAASIST3Plugin().normalize_scores(r_aa, self.cfg)["aasist3"], 2.0)
        self.assertTrue(SpectraAASIST3Plugin().check_diagnostics(r_aa))

        # 5. 4-language engine metadata, score columns & diagnostic localization (zero Chinese leaks in EN)
        prev_ui = get_ui_language()
        try:
            for lang in ("en", "ja", "ko"):
                set_ui_language(lang)
                for k in ("redimnet2", "qwen3_asr", "aasist3"):
                    nm, bg, src = tr_engine_meta(k, k, "", "")
                    hdr, tip = tr_score_col(k, k, "")
                    self.assertTrue(bool(nm and hdr and tip))
                    if lang == "en":
                        for txt in (nm, bg, src, hdr, tip):
                            self.assertFalse(any("\u4e00" <= ch <= "\u9fff" for ch in txt), f"CJK leak in EN for {k}: {txt}")
                for d_msg in (
                    ReDimNet2Plugin().check_diagnostics(vc_rdm_sev)[0],
                    Qwen3ASRPlugin().check_diagnostics(r_q)[0],
                    SpectraAASIST3Plugin().check_diagnostics(r_aa)[0],
                ):
                    loc = localize_diagnostic(d_msg)
                    if lang == "en":
                        self.assertFalse(any("\u4e00" <= ch <= "\u9fff" for ch in loc), f"CJK leak in EN diag: {loc}")
        finally:
            set_ui_language(prev_ui)

    def test_v0440_diagnostic_audit_fixes_and_scientific_upgrades(self) -> None:
        """Verify Option B P0/P1 fixes across cache safety, DSP physics, collaborative De-ID, Gwet AC2, Group-CV, MUSHRA & VoIP."""
        import copy
        import re
        from unittest import mock
        from vc_eval.batch_analytics import _paired_clip_key, build_batch_analytics, compute_pairwise_significance
        from vc_eval.blind_web import analyze_blind_responses, analyze_mushra_web_results, export_blind_web_bundle, export_mushra_web_pack
        from vc_eval.diagnostics_ai import compute_spectral_profile, compute_vocal_clarity_profile
        from vc_eval.engines.p08_asr import FunASRZhPlugin
        from vc_eval.engines.p09_whisper import WhisperMultilingualPlugin
        from vc_eval.gui.tab_compare import CompareTab
        from vc_eval.history import evaluate_regression_gate
        from vc_eval.human_aligner import append_votes_to_bank, evolve_alignment_profile, fit_bradley_terry_elo, suggest_active_blind_pairs
        from vc_eval.i18n import get_ui_language, set_ui_language
        from vc_eval.metrics_sing_pitch import compute_singing_pitch_metrics
        from vc_eval.metrics_whisper import compute_wer_or_cer_diff
        from vc_eval.mushra import build_mushra_trial, screen_mushra_assessor
        from vc_eval.net_env import get_hardware_summary
        from vc_eval.runtime_cache import ModelResidentCache, REFERENCE_FREE_PLUGINS, build_eval_cache_key
        from vc_eval.scoring import SampleEvalResult, compute_scores
        from vc_eval.voice_diagnostics import (
            compute_metallic_vocoder_profile,
            compute_noise_hallucination_metrics,
            compute_pitch_and_formant_profile,
        )
        from vc_eval.voip_sim import VOIP_PROFILES, simulate_voip_chain

        # 1. Runtime cache safety: sing_pitch is source-dependent, precision/48k/UI isolated, pin() blocks eviction
        self.assertNotIn("sing_pitch", REFERENCE_FREE_PLUGINS)
        k_sp1 = build_eval_cache_key("sing_pitch", "d_vc", source_digest="src_1", is_source=False)
        k_sp2 = build_eval_cache_key("sing_pitch", "d_vc", source_digest="src_2", is_source=False)
        self.assertNotEqual(k_sp1, k_sp2)
        self.assertNotEqual(
            build_eval_cache_key("utmos", "d_vc", precision_mode="fast_fp16"),
            build_eval_cache_key("utmos", "d_vc", precision_mode="strict_fp32"),
        )
        self.assertNotEqual(
            build_eval_cache_key("nisqa", "d_vc", audio48k_digest="h48_a"),
            build_eval_cache_key("nisqa", "d_vc", audio48k_digest="h48_b"),
        )
        self.assertNotEqual(
            build_eval_cache_key("asr", "d_vc", ui_language="zh"),
            build_eval_cache_key("asr", "d_vc", ui_language="en"),
        )

        rc = ModelResidentCache()
        rc.get_or_load("cpu_pinned", lambda: {"id": 1}, est_mb=400, on_gpu=False, mode="auto")
        with rc.pin("cpu_pinned"):
            # Requesting a second oversized CPU entry must NOT evict pinned model
            rc._evict_pool_until(on_gpu=False, max_mb=450, max_count=1, reserve_mb=400)
            self.assertIn("cpu_pinned", rc.stats()["keys"])
        rc.clear()

        # 2. DSP & Scoring physics: 95Hz clean male voice no buzz, 195Hz female voice no chest leak, whisper measurable, smooth ASR curve, collaborative De-ID
        sr = 16000
        t = np.linspace(0.0, 2.0, sr * 2, endpoint=False, dtype=np.float32)
        male_95 = sum((0.20 / h) * np.sin(2.0 * np.pi * (95.0 * h) * t) for h in range(1, 14)).astype(np.float32)
        m_buzz, _ = compute_metallic_vocoder_profile(male_95, sr=sr)
        self.assertLess(m_buzz["vocoder_buzz_index"], 38.0)

        fem_195 = sum((0.18 / h) * np.sin(2.0 * np.pi * (195.0 * h) * t) for h in range(1, 12)).astype(np.float32)
        pf_fem, _ = compute_pitch_and_formant_profile(fem_195, sr=sr)
        self.assertNotEqual(pf_fem["formant_issue"], "male_chest_leak")

        whisper_sig = fem_195 * 0.012  # ~ -41 dBFS quiet speech
        cl_w, _ = compute_vocal_clarity_profile(whisper_sig)
        self.assertIn("cpps_db", cl_w)
        self.assertGreater(cl_w["cpps_db"], 0.0)

        # Robust f0_dynamic_std_st ignores single-frame YIN octave glitch
        sp_clean = compute_spectral_profile(fem_195)
        self.assertLess(sp_clean["f0_dynamic_std_st"], 1.0)

        # Smooth exponential ASR curve retains discrimination beyond 20% error rate (both FunASR & Whisper WER/CER)
        p_asr = FunASRZhPlugin()
        r_e25 = _make_sample("ASR_25", 4.0, 0.25)
        r_e60 = _make_sample("ASR_60", 4.0, 0.60)
        sc_e25 = p_asr.normalize_scores(r_e25, self.cfg)["asr"]
        sc_e60 = p_asr.normalize_scores(r_e60, self.cfg)["asr"]
        self.assertGreater(sc_e25, sc_e60 + 0.35)
        self.assertGreater(sc_e25, 1.3)
        p_wh = WhisperMultilingualPlugin()
        r_w25 = _make_sample("WH_25", 4.0, 0.0)
        r_w25.raw_metrics["whisper_err"] = 0.25
        r_w25.raw_metrics["whisper_metric_kind"] = "WER"
        self.assertGreater(p_wh.normalize_scores(r_w25, self.cfg)["whisper"], 3.0)

        # Arabic orthographic normalization
        wer_ar, _, kind_ar = compute_wer_or_cer_diff("إلى المدرسة", "الى المدرسه", language="ar")
        self.assertEqual(kind_ar, "WER")
        self.assertEqual(wer_ar, 0.0)

        # Collaborative De-ID gate: clean CAM++ (0.35) + borderline same-gender WavLM (0.81) does NOT false-cap
        r_same_gen = _make_sample("SameGenderClean", 4.4, 0.0, is_source=False)
        r_same_gen.raw_metrics["src_speaker_sim"] = 0.35
        r_same_gen.raw_metrics["wavlm_src_sim"] = 0.81
        r_same_gen.raw_metrics["tgt_speaker_sim"] = 0.78
        compute_scores(r_same_gen, self.cfg)
        self.assertEqual(r_same_gen.dsp["deid_gate_status"], "G0_PASS")
        self.assertAlmostEqual(r_same_gen.dsp["target_source_margin"], 0.43, places=3)

        # pitch_break_pen triggers when pg_cnt >= 3 even if pg_pct < 2.5
        r_pg = _make_sample("PitchCrackLong", 4.0, 0.0, is_source=False)
        r_pg.dsp["pitch_glitch_count"] = 5
        r_pg.dsp["pitch_glitch_pct"] = 1.2
        compute_scores(r_pg, self.cfg)
        self.assertGreater(r_pg.dsp["penalty_breakdown"]["pitch_break_pen"], 0.0)

        # Non-octave +4 semitone singing transpose mode
        f_base = 220.0 * np.exp(0.01 * np.sin(2.0 * np.pi * 5.0 * t))
        s_src = (0.25 * np.sin(2.0 * np.pi * np.cumsum(f_base) / sr)).astype(np.float32)
        s_up4 = (0.25 * np.sin(2.0 * np.pi * np.cumsum(f_base * (2.0 ** (4.0 / 12.0))) / sr)).astype(np.float32)
        sp_semi = compute_singing_pitch_metrics(s_up4, src_wav_16k=s_src, allow_semitone_transpose=True)
        self.assertGreater(sp_semi["sing_rpa_50c"], 90.0)

        # Stationary fan hum exemption in S8
        fan_only = (0.04 * np.sin(2.0 * np.pi * 120.0 * t) + 0.02 * np.sin(2.0 * np.pi * 240.0 * t)).astype(np.float32)
        fan_m = compute_noise_hallucination_metrics(fan_only, sr=sr)
        self.assertEqual(fan_m["hallucination_voiced_pct"], 0.0)

        # 3. Psychometrics: Davidson BT + disconnected graph handling + Gwet AC2 solves prevalence paradox + GroupCV + MUSHRA
        bt_conn = fit_bradley_terry_elo([("A", "B", "A"), ("B", "C", "TIE"), ("C", "A", "B")], n_bootstrap=30)
        self.assertTrue(bt_conn["is_connected"])
        bt_disc = fit_bradley_terry_elo([("u1_A", "u1_B", "A"), ("u2_A", "u2_B", "A")], n_bootstrap=20)
        self.assertFalse(bt_disc["is_connected"])
        self.assertEqual(bt_disc["connected_components"], 2)

        with tempfile.TemporaryDirectory() as tmp:
            td = Path(tmp)
            da, db = td / "SysA", td / "SysB"
            da.mkdir()
            db.mkdir()
            for i in range(4):
                sf.write(da / f"utt_{i}.wav", male_95[:16000], 16000, subtype="PCM_16")
                sf.write(db / f"utt_{i}.wav", male_95[:16000] * 0.7, 16000, subtype="PCM_16")
            bpack = export_blind_web_bundle([("SysA", da), ("SysB", db)], td / "prevalence_web", max_pairs=4)
            kdoc = json.loads(Path(bpack["answer_key_json"]).read_text(encoding="utf-8"))
            rt_tids = [tr_x["trial_id"] for tr_x in kdoc["trials"] if not tr_x["is_anchor"]]
            anc_t = next(tr_x["trial_id"] for tr_x in kdoc["trials"] if tr_x["is_anchor"])
            rdir = td / "resp_prev"
            rdir.mkdir()
            # Unanimous overwhelming winner ("L" on all real trials) triggers Fleiss paradox (p_e~1 -> kappa=0), but Gwet AC2 == 1.0!
            for ri in range(4):
                ans = [{"trial_id": anc_t, "swapped": False, "vote": "L"}] + [
                    {"trial_id": tid_x, "swapped": False, "vote": "L"} for tid_x in rt_tids
                ]
                (rdir / f"r{ri}.json").write_text(json.dumps({"participant_id": f"p{ri}", "ui_language": "en", "answers": ans}), encoding="utf-8")
            aprev = analyze_blind_responses(bpack["answer_key_json"], rdir, out_dir=td / "out_prev")
            self.assertEqual(aprev["gwet_ac2"], 1.0)
            self.assertEqual(aprev["agreement_level"], "substantial")

            # MUSHRA 7.0 kHz optional mid-anchor + ITU per-trial <90 screening + secret JSON skipping
            tr7 = build_mushra_trial(
                [(str(da / "utt_0.wav"), "SysA"), (str(db / "utt_0.wav"), "SysB")],
                source_path=str(da / "utt_0.wav"),
                work_dir=td / "mw",
                include_mid_anchor=True,
            )
            self.assertEqual(len(tr7["stimuli"]), 5)
            href_id = next(s["id"] for s in tr7["stimuli"] if s["is_reference"])
            anch_id = next(s["id"] for s in tr7["stimuli"] if s["system"] == "__ANCHOR_3500HZ__")
            cand_ids = [s["id"] for s in tr7["stimuli"] if not s["is_anchor"] and not s["is_reference"]]
            # 4 trials where 2 out of 4 href < 90 (50% > 15%) despite mean=88 > 80 -> ITU per-trial rule rejects!
            bad_itu = []
            for ti in range(4):
                sc_m = {href_id: 84.0 if ti < 2 else 92.0, anch_id: 25.0, cand_ids[0]: 75.0, cand_ids[1]: 55.0}
                bad_itu.append({"stimuli": tr7["stimuli"], "scores": sc_m})
            scr_itu = screen_mushra_assessor(bad_itu)
            self.assertFalse(scr_itu["accepted"])
            self.assertTrue(any("itu_href_below_90" in rsn for rsn in scr_itu["reasons"]))

            # Canonical vote bank deduplication preserves A/B regardless of presentation order + rater separation
            recs_b = [
                {"name": "Alpha", "path": "a.wav", "dim_naturalness": 4.2, "dim_acoustic": 4.1, "dim_intelligibility": 4.0, "dim_stability": 4.2, "total_score": 4.1},
                {"name": "Beta", "path": "b.wav", "dim_naturalness": 3.2, "dim_acoustic": 3.3, "dim_intelligibility": 3.4, "dim_stability": 3.1, "total_score": 3.2},
            ]
            bp = td / "bank.json"
            self.assertEqual(append_votes_to_bank(recs_b, [("Alpha", "Beta", "A")], bank_path=bp, rater_id="r1"), 1)
            self.assertEqual(append_votes_to_bank(recs_b, [("Beta", "Alpha", "B")], bank_path=bp, rater_id="r1"), 0)
            self.assertEqual(append_votes_to_bank(recs_b, [("Beta", "Alpha", "B")], bank_path=bp, rater_id="r2"), 1)
            # Active pair fisher_norm & zero-feature trap guard
            picks_b = suggest_active_blind_pairs(recs_b, top_k=2)
            self.assertGreater(picks_b[0]["fisher_norm"], 0.5)

        # 4. Batch analytics: clip key collision guard across condition dirs, Holm-Bonferroni, S8-only system, history ValueError
        s1_r = _make_sample("Sys1/01", 4.1, 0.0)
        s1_r.group = "Sys1"
        s1_r.path = "/tmp/Sys1/S1_clean/01.wav"
        s2_r = _make_sample("Sys1/01", 3.2, 0.0)
        s2_r.group = "Sys1"
        s2_r.path = "/tmp/Sys1/S2_noise/01.wav"
        self.assertNotEqual(_paired_clip_key(s1_r), _paired_clip_key(s2_r))

        s8_only_r = _make_sample("SysOnlyS8/n1", 4.5, 0.0)
        s8_only_r.group = "SysOnlyS8"
        s8_only_r.path = "/tmp/SysOnlyS8/S8_noise_only/n1.wav"
        compute_scores(s8_only_r, self.cfg)
        an_s8only = build_batch_analytics([s8_only_r])
        self.assertTrue(an_s8only["system_summary"][0]["s8_only"])
        self.assertIsNone(an_s8only["system_summary"][0]["total_score"])
        self.assertIsNone(an_s8only["system_summary"][0]["rank"])

        with self.assertRaises(ValueError):
            evaluate_regression_gate({"system_summary": [{"system": "OurVC", "total_score": 4.0}]}, {"system_summary": [{"system": "OurVC", "total_score": 4.0}]}, target_system="MisspelledVC")

        # 5. VoIP loss profile + CPU i18n zero CJK + CompareTab regional preset key alignment
        self.assertIn("discord_32k_loss5", VOIP_PROFILES)
        sr48 = 48000
        w48 = (0.25 * np.sin(2.0 * np.pi * 220.0 * np.linspace(0, 1.0, sr48, endpoint=False))).astype(np.float32)
        _, vm = simulate_voip_chain(w48, sr48, profile="discord_32k_loss5")
        self.assertEqual(vm["voip_packet_loss_pct"], 5.0)

        prev_ui = get_ui_language()
        try:
            set_ui_language("en")
            env_info = get_hardware_summary()
            self.assertFalse(re.search(r"[\u4e00-\u9fff]", env_info["accel_label"]), f"CJK leak: {env_info['accel_label']}")
            # Explicitly test CPU-only branch (net_env.py L645) under English UI
            with mock.patch(
                "vc_eval.accelerator.detect_accelerators",
                return_value={
                    "cuda_available": False,
                    "mps_available": False,
                    "vram_gb": 0.0,
                    "onnx_accelerator": "cpu",
                    "onnx_label": "",
                    "npu_label": "",
                    "has_npu": False,
                    "ram_gb": 16.0,
                },
            ):
                cpu_env = get_hardware_summary()
                self.assertFalse(re.search(r"[\u4e00-\u9fff]", cpu_env["accel_label"]), f"CPU CJK leak: {cpu_env['accel_label']}")

            # Verify CompareTab regional weight pill preset keys match session.py names
            dummy_tab = CompareTab.__new__(CompareTab)
            dummy_tab.get_current_weights = lambda: {"naturalness": 0.3, "acoustic": 0.3, "intelligibility": 0.2, "stability": 0.2}
            for pk in ("preset:jp_kr_vtuber", "preset:cn_voiceroom", "preset:sea_mobile_voip"):
                dummy_tab._weight_source = pk
                pill_txt = dummy_tab._get_weight_pill_summary()
                self.assertNotIn("Custom", pill_txt, f"Preset key fallback to manual for {pk}: {pill_txt}")
        finally:
            set_ui_language(prev_ui)

    def test_v0450_singing_overhaul_key_align_mode2_bgm_and_speech_exemptions(self) -> None:
        """v0.45.0: Auto key transposition, Mode-2 anti-flatline/12-TET, BGM pre-check & singing speech-penalty isolation."""
        import copy

        from vc_eval.engines import get_default_engines_for_language
        from vc_eval.engines.p15_sing_pitch import SingingPitchPlugin
        from vc_eval.i18n import get_ui_language, localize_diagnostic, set_ui_language, tr
        from vc_eval.metrics_sing_pitch import (
            compute_singing_pitch_metrics,
            detect_singing_accompaniment_or_reverb,
        )
        from vc_eval.scoring import (
            check_input_fairness,
            compute_effective_weight_breakdown,
            compute_scores,
        )

        sr = 16000
        dur = 3.2
        t = np.linspace(0.0, dur, int(sr * dur), endpoint=False, dtype=np.float32)

        # Build a clean 4-note expressive vocal melody (C4 -> E4 -> G4 -> A4 with gentle vibrato & 0.3s pauses)
        notes_hz = np.where(t < 0.7, 261.63, np.where(t < 1.5, 329.63, np.where(t < 2.3, 392.00, 440.00)))
        env = np.where(((t > 0.62) & (t < 0.72)) | ((t > 1.42) & (t < 1.52)) | ((t > 2.22) & (t < 2.32)), 0.0, 1.0)
        f_src = notes_hz * np.exp(0.010 * np.sin(2.0 * np.pi * 5.2 * t))
        src_wav = (0.28 * env * np.sin(2.0 * np.pi * np.cumsum(f_src) / sr)).astype(np.float32)

        # 1a. Full-song +5 semitone clean key transposition (non-octave) -> auto mode aligns cleanly!
        f_key5 = f_src * (2.0 ** (5.0 / 12.0))
        key5_wav = (0.28 * env * np.sin(2.0 * np.pi * np.cumsum(f_key5) / sr)).astype(np.float32)
        p_key5 = compute_singing_pitch_metrics(key5_wav, src_wav_16k=src_wav, pitch_align_mode="auto")
        self.assertEqual(p_key5["sing_octave_shift_st"], 5.0)
        self.assertTrue(p_key5["sing_transposed_non_octave"])
        self.assertGreater(p_key5["sing_rpa_50c"], 90.0)
        self.assertLess(p_key5["sing_f0_rmse_st"], 0.35)
        self.assertFalse(p_key5["singing_bgm_suspected"])

        # 1b. Partial off-key drift (+3.5 st on middle 1.0s only) -> auto mode stays octave-aligned & catches off-key!
        f_partial_bad = np.where((t > 1.0) & (t < 2.1), f_src * (2.0 ** (3.5 / 12.0)), f_src)
        bad_wav = (0.28 * env * np.sin(2.0 * np.pi * np.cumsum(f_partial_bad) / sr)).astype(np.float32)
        p_bad = compute_singing_pitch_metrics(bad_wav, src_wav_16k=src_wav, pitch_align_mode="auto")
        self.assertEqual(p_bad["sing_octave_shift_st"], 0.0)
        self.assertFalse(p_bad["sing_transposed_non_octave"])
        self.assertLess(p_bad["sing_rpa_50c"], 72.0)
        self.assertGreater(p_bad["sing_f0_rmse_st"], 1.1)

        # 2. Mode 2 (no reference): expressive in-tune melody beats robotic flatlined single-pitch output!
        flat_wav = (0.28 * np.sin(2.0 * np.pi * 261.63 * t)).astype(np.float32)
        m2_good = compute_singing_pitch_metrics(src_wav, src_wav_16k=None, pitch_align_mode="auto")
        m2_flat = compute_singing_pitch_metrics(flat_wav, src_wav_16k=None, pitch_align_mode="auto")
        self.assertFalse(m2_good["sing_melody_flat_flag"])
        self.assertTrue(m2_flat["sing_melody_flat_flag"])

        sp_plug = SingingPitchPlugin()
        r_m2_good = _make_sample("M2Expressive", 4.1, 0.0)
        r_m2_good.raw_metrics.update(m2_good)
        r_m2_flat = _make_sample("M2FlatRobot", 4.1, 0.0)
        r_m2_flat.raw_metrics.update(m2_flat)
        sc_good = sp_plug.normalize_scores(r_m2_good, self.cfg)["sing_pitch"]
        sc_flat = sp_plug.normalize_scores(r_m2_flat, self.cfg)["sing_pitch"]
        self.assertGreater(sc_good, 4.3)
        self.assertLess(sc_flat, 3.6)
        self.assertTrue(any("音域过窄" in d for d in sp_plug.check_diagnostics(r_m2_flat)))

        # 3. Accompaniment (BGM) pre-check: dry vocal -> False; vocal + 55Hz sub-bass/noise backing -> True + fairness alert
        rng = np.random.default_rng(42)
        bgm = (0.14 * np.sin(2.0 * np.pi * 55.0 * t) + 0.06 * rng.standard_normal(len(t))).astype(np.float32)
        mixed_wav = np.clip(src_wav + bgm, -1.0, 1.0).astype(np.float32)
        bgm_dry = detect_singing_accompaniment_or_reverb(src_wav)
        bgm_wet = detect_singing_accompaniment_or_reverb(mixed_wav)
        self.assertFalse(bgm_dry["singing_bgm_suspected"])
        self.assertTrue(bgm_wet["singing_bgm_suspected"])

        r_bgm = _make_sample("CoverWithBGM", 4.0, 0.0)
        r_bgm.raw_metrics.update(bgm_wet)
        r_bgm.raw_metrics["dns_bak"] = 2.4
        sing_cfg = copy.deepcopy(self.cfg)
        sing_cfg.setdefault("runtime", {})["content_type"] = "singing"
        compute_scores(r_bgm, sing_cfg)
        self.assertEqual(r_bgm.dsp["penalty_breakdown"]["bak_pen"], 0.0)
        fair_bgm = check_input_fairness([r_bgm])
        self.assertTrue(any(a["kind"] == "singing_bgm" for a in fair_bgm))
        self.assertTrue(any("伴奏" in d for d in sp_plug.check_diagnostics(r_bgm)))

        # 4. Speech-only penalties & false diagnostics are cleanly exempted in singing mode (still fire in speech!)
        def _build_bright_vocal(name: str):
            r = _make_sample(name, 4.2, 0.0, is_source=False)
            r.dsp.update({
                "peak_db": -0.30,
                "mid_hnr_db": -0.40,
                "metallic_harshness_index": 56.0,
                "vocoder_buzz_index": 42.0,
                "pitch_glitch_count": 4,
                "pitch_glitch_pct": 3.8,
                "formant_issue": "pitch_only_shift",
                "f0_median_hz": 360.0,
                "formant_f0_mismatch": -0.18,
            })
            r.raw_metrics.update({
                "utmosv2_min": 1.60,
                "dns_bak": 3.45,
                "singmos_mos": 4.35,
                "singmos_p20": 4.15,
                "singmos_min": 3.85,
                "src_speaker_sim": None,
                "wavlm_src_sim": 0.89,
                "redimnet2_src_sim": 0.58,  # speech mild (>=0.55), singing clean (<0.61)
            })
            return r

        r_sing = _build_bright_vocal("BrightSoprano_Sing")
        r_spch = _build_bright_vocal("BrightSoprano_Speech")
        spch_cfg = copy.deepcopy(self.cfg)
        spch_cfg.setdefault("runtime", {})["content_type"] = "speech"
        compute_scores(r_sing, sing_cfg)
        compute_scores(r_spch, spch_cfg)

        pb_s = r_sing.dsp["penalty_breakdown"]
        pb_p = r_spch.dsp["penalty_breakdown"]
        for pk in ("mud_pen", "bak_pen", "peak_pen", "metal_pen", "pitch_break_pen", "formant_pen"):
            self.assertEqual(pb_s[pk], 0.0, f"Singing mode unexpectedly triggered {pk}={pb_s[pk]}")
            self.assertGreater(pb_p[pk], 0.0, f"Speech mode failed to trigger {pk}")
        self.assertEqual(r_sing.dsp["deid_gate_status"], "G0_PASS")
        self.assertIn(r_spch.dsp["deid_gate_status"], ("G1_MILD", "G2_SEVERE"))
        for bad_tok in ("UTMOSv2 最低窗", "八度跳变", "共振峰", "峰值逼近", "金属指数"):
            self.assertFalse(any(bad_tok in d for d in r_sing.diagnostics), f"False speech diag in singing: {bad_tok}")

        from vc_eval.scoring import build_actionable_recommendations

        recs_sing = build_actionable_recommendations(r_sing)
        self.assertFalse(any(rc.get("severity") == "high" for rc in recs_sing), f"False high-prio speech rec on clean singing: {recs_sing}")
        recs_bgm = build_actionable_recommendations(r_bgm)
        self.assertTrue(any("伴奏" in rc.get("title", "") or "BGM" in rc.get("title", "") for rc in recs_bgm))

        # 5. Singing effective weight math: SingMOS dominates G1 (>55%) and G3 uses 65% acoustic clarity
        sel_sg = get_default_engines_for_language("zh", preset="singing", content_type="singing")
        bd_sg = compute_effective_weight_breakdown(self.cfg, selected_engines=sel_sg, content_type="singing")
        sm_row = next(r for r in bd_sg["rows"] if r["col_key"] == "singmos")
        self.assertGreater(sm_row["group_share_pct"], 55.0)
        self.assertAlmostEqual(bd_sg["g3_acoustic_clarity_total_pct"], 6.5, delta=0.1)

        # 6. 4-language localization zero-CJK-leak check
        prev_ui = get_ui_language()
        try:
            for lang in ("en", "ja", "ko"):
                set_ui_language(lang)
                f_msg = tr("fair.singing_bgm", items="DemoCover")
                f_adv = tr("fair.singing_bgm_advice")
                self.assertTrue(bool(f_msg and f_adv))
                d_bgm = localize_diagnostic(sp_plug.check_diagnostics(r_bgm)[0])
                d_flt = localize_diagnostic(sp_plug.check_diagnostics(r_m2_flat)[0])
                d_gate = localize_diagnostic(
                    "[去原声硬门控 G2] 严重原声漏底 (ReDimNet2=0.810)，总分硬封顶 2.60（封顶前 4.210）（如测同声线美化翻唱，可在右上角规则弹窗切至「同声线微美化」豁免）"
                )
                if lang == "en":
                    for txt in (f_msg, f_adv, d_bgm, d_flt, d_gate):
                        self.assertFalse(any("\u4e00" <= ch <= "\u9fff" for ch in txt), f"CJK leak in EN: {txt}")
        finally:
            set_ui_language(prev_ui)

    def test_v0460_slim_11_core_tiers_legacy_archive_and_cache_purge(self) -> None:
        """v0.46.0: 3-tier slim architecture (11 Core Elite / 3 Specialty / 7 Archived Legacy), Core-first sync, safe legacy purge & UI."""
        import copy
        from PySide6.QtWidgets import QApplication

        import gui_app as gui_mod
        from vc_eval.engines import (
            CORE_ENGINE_KEYS,
            LEGACY_ENGINE_KEYS,
            SPECIALTY_ENGINE_KEYS,
            get_all_plugins,
            get_default_engines_for_language,
            get_engine_tier,
        )
        from vc_eval.gui.tab_compare import CompareTab
        from vc_eval.gui.tab_env import EnvModelsTab
        from vc_eval.i18n import get_ui_language, set_ui_language
        from vc_eval.model_updater import (
            filter_core_sync_targets,
            inspect_legacy_cache_reclaimable,
            purge_legacy_model_caches,
        )

        # 1. Exact disjoint 11 + 4 + 7 = 22 tier partition
        all_keys = {p.spec.key for p in get_all_plugins(force_reload=True)}
        self.assertEqual(len(CORE_ENGINE_KEYS), 11)
        self.assertEqual(len(SPECIALTY_ENGINE_KEYS), 4)
        self.assertEqual(len(LEGACY_ENGINE_KEYS), 7)
        self.assertFalse(CORE_ENGINE_KEYS & SPECIALTY_ENGINE_KEYS)
        self.assertFalse(CORE_ENGINE_KEYS & LEGACY_ENGINE_KEYS)
        self.assertFalse(SPECIALTY_ENGINE_KEYS & LEGACY_ENGINE_KEYS)
        self.assertEqual(CORE_ENGINE_KEYS | SPECIALTY_ENGINE_KEYS | LEGACY_ENGINE_KEYS, all_keys)
        for k in CORE_ENGINE_KEYS:
            self.assertEqual(get_engine_tier(k), "core")
        for k in SPECIALTY_ENGINE_KEYS:
            self.assertEqual(get_engine_tier(k), "specialty")
        for k in LEGACY_ENGINE_KEYS:
            self.assertEqual(get_engine_tier(k), "legacy")

        # 2. Presets stay strictly clean (zero legacy engines auto-selected except FunASR fallback on Intel Mac)
        from vc_eval.accelerator import is_qwen3_asr_supported

        qwen3_ok = is_qwen3_asr_supported()
        allowed_legacy = set() if qwen3_ok else {"asr"}
        for preset, ctype, exp_cnt in [
            ("all", "speech", 11),
            ("standard", "speech", 8),
            ("fast", "speech", 5),
            ("flagship", "speech", 12),
            ("singing", "singing", 11),
        ]:
            sel = get_default_engines_for_language("zh", preset=preset, content_type=ctype)
            on_keys = {k for k, v in sel.items() if v}
            self.assertEqual(len(on_keys), exp_cnt, f"Preset {preset}/{ctype} count mismatch: {on_keys}")
            self.assertFalse((on_keys & LEGACY_ENGINE_KEYS) - allowed_legacy, f"Preset {preset}/{ctype} unexpectedly enabled legacy: {on_keys & LEGACY_ENGINE_KEYS}")

        # 3. Core-first sync target filtering
        sample_missing = ["utmos", "qwen3_asr", "singmos", "aasist3", "audiobox", "wavlm_sv", "whisper"]
        if qwen3_ok:
            self.assertEqual(filter_core_sync_targets(sample_missing), ["utmos", "qwen3_asr"])
            self.assertEqual(
                filter_core_sync_targets(sample_missing, include_specialty=True),
                ["utmos", "qwen3_asr", "singmos", "aasist3"],
            )
            self.assertEqual(
                filter_core_sync_targets(sample_missing, include_legacy=True),
                ["utmos", "qwen3_asr", "audiobox", "wavlm_sv", "whisper"],
            )
        else:
            self.assertEqual(filter_core_sync_targets(sample_missing), ["utmos", "whisper"])
            self.assertEqual(
                filter_core_sync_targets(sample_missing, include_specialty=True),
                ["utmos", "singmos", "aasist3", "whisper"],
            )
            self.assertEqual(
                filter_core_sync_targets(sample_missing, include_legacy=True),
                ["utmos", "audiobox", "wavlm_sv", "whisper"],
            )

        # 4. Safe isolated legacy cache inspection & purge (never touches Core/Specialty weights)
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp) / "models_cache"
            # Core + Specialty weights that MUST survive
            core_utmos = root / "huggingface" / "hub" / "models--sarulab-speech--UTMOSv2" / "model.pth"
            core_qwen = root / "huggingface" / "hub" / "models--Qwen--Qwen3-ASR-0.6B-hf" / "model.safetensors"
            spec_sing = root / "singmos" / "singmos_pro.pt"
            # Legacy weights that SHOULD be reclaimed
            leg_ab = root / "huggingface" / "hub" / "models--facebook--audiobox-aesthetics" / "model.safetensors"
            leg_wh = root / "huggingface" / "hub" / "models--openai--whisper-small" / "model.safetensors"
            leg_wh_t = root / "huggingface" / "hub" / "models--openai--whisper-large-v3-turbo" / "model.safetensors"
            leg_wavlm = root / "huggingface" / "hub" / "models--microsoft--wavlm-base-plus-sv" / "model.bin"
            leg_ntts = root / "nisqa" / "nisqa_tts.tar"
            leg_ms_asr = root / "modelscope" / "models" / "iic--speech_seaco_paraformer_large_asr_nat-zh-cn-16k-common-vocab8404-pytorch" / "model.pt"

            for fp, nbytes in [
                (core_utmos, 2 * 1024 * 1024),
                (core_qwen, 3 * 1024 * 1024),
                (spec_sing, 1 * 1024 * 1024),
                (leg_ab, 2 * 1024 * 1024),
                (leg_wh, 2 * 1024 * 1024),
                (leg_wh_t, 2 * 1024 * 1024),
                (leg_wavlm, 1 * 1024 * 1024),
                (leg_ntts, 1 * 1024 * 1024),
                (leg_ms_asr, 2 * 1024 * 1024),
            ]:
                fp.parent.mkdir(parents=True, exist_ok=True)
                fp.write_bytes(b"\x01" * nbytes)

            scan = inspect_legacy_cache_reclaimable(cache_root=root)
            self.assertAlmostEqual(scan["total_mb"], 10.0, delta=0.2)
            found_keys = {e["key"] for e in scan["entries"]}
            self.assertTrue({"audiobox", "whisper", "nisqa_tts", "asr"}.issubset(found_keys))
            self.assertFalse(found_keys & CORE_ENGINE_KEYS)
            self.assertFalse(found_keys & SPECIALTY_ENGINE_KEYS)

            # Attempting to pass a core key must be ignored safely
            noop = purge_legacy_model_caches(keys=["utmos", "qwen3_asr"], cache_root=root)
            self.assertEqual(noop["removed_keys"], [])
            self.assertTrue(core_utmos.is_file() and core_qwen.is_file())

            # Full legacy purge frees ~10 MB while preserving Core & Specialty 100%
            purged = purge_legacy_model_caches(cache_root=root)
            self.assertEqual(purged["errors"], [])
            self.assertAlmostEqual(purged["freed_mb"], 10.0, delta=0.2)
            self.assertTrue(core_utmos.is_file() and core_qwen.is_file() and spec_sing.is_file())
            self.assertFalse(leg_ab.exists() or leg_wh.exists() or leg_wh_t.exists() or leg_wavlm.exists() or leg_ntts.exists() or leg_ms_asr.exists())
            self.assertEqual(inspect_legacy_cache_reclaimable(cache_root=root)["total_mb"], 0.0)

        # 5. GUI verification: EnginePickerDialog collapsed legacy section, EnvModelsTab 5 chips + purge button, TopBar 11/11 Core pill
        app = QApplication.instance() or QApplication([])
        prev_ui = get_ui_language()
        try:
            for lang in ("zh", "en", "ja", "ko"):
                set_ui_language(lang)
                cfg_c = copy.deepcopy(self.cfg)
                cfg_c.setdefault("runtime", {})["ui_language"] = lang

                cmp_tab = CompareTab(copy.deepcopy(cfg_c))
                self.assertTrue(hasattr(cmp_tab, "sec_legacy_engines"))
                self.assertFalse(cmp_tab.sec_legacy_engines._expanded)
                self.assertEqual(len(cmp_tab.engine_checks), 22)
                cmp_tab.close()

                env_tab = EnvModelsTab(copy.deepcopy(cfg_c))
                self.assertEqual(set(env_tab._flt_btns.keys()), {"all", "core", "flagship", "legacy", "missing"})
                self.assertIn("(11)", env_tab._flt_btns["core"].text())
                self.assertIn("(4)", env_tab._flt_btns["flagship"].text())
                self.assertIn("(7)", env_tab._flt_btns["legacy"].text())
                self.assertTrue(hasattr(env_tab, "btn_purge_legacy"))
                env_tab._set_model_filter("legacy")
                vis_rows = sum(1 for r in range(env_tab.table.rowCount()) if not env_tab.table.isRowHidden(r))
                self.assertEqual(vis_rows, 7)
                env_tab.close()
                env_tab.deleteLater()

                win = gui_mod.VCEvalMainWindow(cfg_c)
                win._refresh_model_pill()
                pill_txt = win.lbl_model_pill.text()
                pill_tip = win.lbl_model_pill.toolTip()
                self.assertIn("/11", pill_txt)
                if lang == "en":
                    self.assertFalse(any("\u4e00" <= ch <= "\u9fff" for ch in pill_txt + pill_tip), f"CJK leak: {pill_txt} / {pill_tip}")
                win.close()
                win.deleteLater()
                app.processEvents()
        finally:
            set_ui_language(prev_ui)

    def test_v0470_github_dual_channel_app_updater_and_release_workflow(self) -> None:
        """v0.47.0: GitHub Releases dual-channel updater, SHA-256/ZipSlip/user-data guards, AV-safe EXE staging, workflow YAML & 4-lang UI."""
        import copy
        import io
        import json
        import urllib.error
        import zipfile
        from unittest import mock
        import yaml
        from PySide6.QtWidgets import QApplication

        import gui_app as gui_mod
        import vc_eval.app_updater as au
        from vc_eval.gui.session import load_user_ui_language_pref, save_user_ui_language_pref
        from vc_eval.i18n import get_ui_language, set_ui_language

        # 1. Semver comparison, mirror prefix, SHA256SUMS parsing & platform asset selection
        self.assertEqual(au.parse_semver("v0.47.0"), (0, 47, 0))
        self.assertTrue(au.is_newer_version("v0.48.0", "0.47.0"))
        self.assertFalse(au.is_newer_version("v0.47.0", "0.47.0"))
        self.assertFalse(au.is_newer_version("v0.46.9", "0.47.0"))

        self.assertEqual(
            au.apply_github_mirror("https://github.com/hzqedison/voice-eval-lab/releases/download/v0.48.0/a.zip", "https://gh-proxy.com"),
            "https://gh-proxy.com/https://github.com/hzqedison/voice-eval-lab/releases/download/v0.48.0/a.zip",
        )
        self.assertEqual(au.apply_github_mirror("https://github.com/x/y", "not-a-url"), "https://github.com/x/y")

        h1 = "a" * 64
        h2 = "b" * 64
        parsed = au.parse_sha256sums(f"{h1}  VoiceEvalLab-v0.48.0-Windows-Portable.zip\n{h2}  VoiceEvalLab-v0.48.0-macOS.zip\n")
        self.assertEqual(parsed["VoiceEvalLab-v0.48.0-Windows-Portable.zip"], h1)
        self.assertEqual(parsed["VoiceEvalLab-v0.48.0-macOS.zip"], h2)

        fake_assets = [
            {"name": "VoiceEvalLab-v0.48.0-Windows-Portable.zip", "size": 5242880, "browser_download_url": "https://github.com/hzqedison/voice-eval-lab/releases/download/v0.48.0/VoiceEvalLab-v0.48.0-Windows-Portable.zip"},
            {"name": "VoiceEvalLab-v0.48.0-macOS.zip", "size": 4194304, "browser_download_url": "https://github.com/hzqedison/voice-eval-lab/releases/download/v0.48.0/VoiceEvalLab-v0.48.0-macOS.zip"},
            {"name": "SHA256SUMS.txt", "size": 256, "browser_download_url": "https://github.com/hzqedison/voice-eval-lab/releases/download/v0.48.0/SHA256SUMS.txt"},
        ]
        win_a, csum_a = au.select_platform_release_asset(fake_assets, platform_name="win32")
        mac_a, _ = au.select_platform_release_asset(fake_assets, platform_name="darwin")
        self.assertIn("Windows-Portable", win_a["name"])
        self.assertIn("macOS", mac_a["name"])
        self.assertEqual(csum_a["name"], "SHA256SUMS.txt")

        # 2. Mocked GitHub Releases API check (newer, ignored, up-to-date, HTTP 404, offline)
        fake_payload = json.dumps({
            "tag_name": "v0.48.0",
            "name": "Voice Eval Lab v0.48.0",
            "body": "## Highlights\n- Smarter real-time diagnostics",
            "published_at": "2026-12-15T00:00:00Z",
            "html_url": "https://github.com/hzqedison/voice-eval-lab/releases/tag/v0.48.0",
            "assets": fake_assets,
        }).encode("utf-8")

        with mock.patch.object(au, "_http_get_bytes", return_value=fake_payload):
            info_new = au.check_github_release_update(current_version="0.47.0", mirror_prefix="https://gh-proxy.com/", platform_name="win32")
            self.assertTrue(info_new["ok"] and info_new["update_available"])
            self.assertEqual(info_new["status"], "update_available")
            self.assertEqual(info_new["latest_version"], "0.48.0")
            self.assertTrue(info_new["asset_url"].startswith("https://gh-proxy.com/https://github.com/"))

            info_ign = au.check_github_release_update(current_version="0.47.0", ignore_version="0.48.0", platform_name="win32")
            self.assertEqual(info_ign["status"], "ignored")
            self.assertFalse(info_ign["update_available"])

            info_same = au.check_github_release_update(current_version="0.48.0", platform_name="win32")
            self.assertEqual(info_same["status"], "up_to_date")
            self.assertFalse(info_same["update_available"])

        err_404 = urllib.error.HTTPError("https://api.github.com/x", 404, "Not Found", {}, io.BytesIO(b""))
        with mock.patch.object(au, "_http_get_bytes", side_effect=err_404):
            info_404 = au.check_github_release_update(current_version="0.47.0")
            self.assertTrue(info_404["ok"])
            self.assertEqual(info_404["status"], "no_release")

        with mock.patch.object(au, "_http_get_bytes", side_effect=TimeoutError("timed out")):
            info_off = au.check_github_release_update(current_version="0.47.0")
            self.assertFalse(info_off["ok"])
            self.assertEqual(info_off["status"], "offline")

        # 3. Portable ZIP apply: SHA-256 guard, ZipSlip guard, user-data preservation, AV-safe unchanged EXE, staged changed EXE & requirements delta
        with tempfile.TemporaryDirectory() as tmp:
            tmp_p = Path(tmp)
            app_root = tmp_p / "portable_install"
            (app_root / "models_cache" / "utmos").mkdir(parents=True)
            (app_root / "results").mkdir(parents=True)
            (app_root / ".venv").mkdir(parents=True)
            (app_root / "vc_eval").mkdir(parents=True)

            (app_root / "models_cache" / "utmos" / "w.bin").write_bytes(b"KEEP_MODEL")
            (app_root / "results" / "hist.json").write_text('{"keep":true}', encoding="utf-8")
            (app_root / ".venv" / "marker.txt").write_text("KEEP_VENV", encoding="utf-8")
            (app_root / "config.yaml").write_text("user_custom: true\n", encoding="utf-8")
            (app_root / "requirements.txt").write_text("torch==2.6.0\n", encoding="utf-8")
            (app_root / "vc_eval" / "__init__.py").write_text('__version__ = "0.47.0"\n', encoding="utf-8")
            (app_root / "VoiceEvalLab.exe").write_bytes(b"SAME_EXE_BYTES")
            (app_root / "VoiceTestWizard.exe").write_bytes(b"OLD_WIZARD_EXE")

            # Build valid release ZIP wrapped in single top-level folder
            good_zip = tmp_p / "VoiceEvalLab-v0.48.0-Windows-Portable.zip"
            pfx = "VoiceEvalLab-v0.48.0-Windows-Portable/"
            with zipfile.ZipFile(good_zip, "w") as zf:
                zf.writestr(pfx + "vc_eval/__init__.py", '__version__ = "0.48.0"\n')
                zf.writestr(pfx + "requirements.txt", "torch==2.6.0\nnewpkg==1.0.0\n")
                zf.writestr(pfx + "config.yaml", "OVERWRITE_ATTEMPT: true\n")
                zf.writestr(pfx + "models_cache/utmos/w.bin", b"CORRUPT_MODEL")
                zf.writestr(pfx + "results/hist.json", '{"overwrite":true}')
                zf.writestr(pfx + "VoiceEvalLab.exe", b"SAME_EXE_BYTES")
                zf.writestr(pfx + "VoiceTestWizard.exe", b"NEW_WIZARD_EXE")

            good_sha = au.compute_file_sha256(good_zip)

            # Wrong SHA-256 aborts BEFORE touching anything
            with self.assertRaises(ValueError):
                au.apply_portable_zip_update(good_zip, root_dir=app_root, expected_sha256="0" * 64)
            self.assertIn("0.47.0", (app_root / "vc_eval" / "__init__.py").read_text(encoding="utf-8"))

            # ZipSlip archive aborts atomically before writing
            bad_zip = tmp_p / "evil.zip"
            with zipfile.ZipFile(bad_zip, "w") as zf:
                zf.writestr("vc_eval/ok.py", "x = 1\n")
                zf.writestr("../../escaped.txt", "evil")
            with self.assertRaises(ValueError):
                au.apply_portable_zip_update(bad_zip, root_dir=app_root)
            self.assertFalse((app_root / "vc_eval" / "ok.py").exists())

            # Valid SHA-256 extraction updates code, preserves user data, skips unchanged EXE, stages changed EXE & detects req delta
            self.assertEqual(au.detect_install_mode(app_root), "portable")
            res = au.apply_portable_zip_update(good_zip, root_dir=app_root, expected_sha256=good_sha)
            self.assertTrue(res["ok"])
            self.assertTrue(res["deps_changed"])
            self.assertEqual(res["skipped_unchanged_exe"], 1)
            self.assertEqual(res["staged_launchers"], ["VoiceTestWizard.exe"])
            self.assertTrue(Path(res["swap_script"]).is_file())
            self.assertIn("0.48.0", (app_root / "vc_eval" / "__init__.py").read_text(encoding="utf-8"))
            self.assertEqual((app_root / "models_cache" / "utmos" / "w.bin").read_bytes(), b"KEEP_MODEL")
            self.assertEqual((app_root / "results" / "hist.json").read_text(encoding="utf-8"), '{"keep":true}')
            self.assertEqual((app_root / ".venv" / "marker.txt").read_text(encoding="utf-8"), "KEEP_VENV")
            self.assertEqual((app_root / "config.yaml").read_text(encoding="utf-8"), "user_custom: true\n")
            self.assertFalse((app_root / "VoiceEvalLab.exe.new").exists())
            self.assertEqual((app_root / "VoiceTestWizard.exe.new").read_bytes(), b"NEW_WIZARD_EXE")

            # 4. Updater prefs merge cleanly into .user_prefs.json preserving ui_language
            prefs_p = app_root / "results" / ".user_prefs.json"
            save_user_ui_language_pref(prefs_p, "ja")
            au.save_updater_prefs(prefs_p, ignored_version="0.48.0", mirror_prefix="https://gh-proxy.com")
            self.assertEqual(load_user_ui_language_pref(prefs_p), "ja")
            up = au.load_updater_prefs(prefs_p)
            self.assertEqual(up["ignored_version"], "0.48.0")
            self.assertEqual(up["mirror_prefix"], "https://gh-proxy.com/")

        # 5. GitHub Actions Release workflow YAML validity & required artifacts
        wf_path = ROOT / ".github" / "workflows" / "release.yml"
        self.assertTrue(wf_path.is_file())
        wf_txt = wf_path.read_text(encoding="utf-8")
        wf = yaml.safe_load(wf_txt)
        self.assertIsInstance(wf, dict)
        self.assertIn("release", wf.get("jobs", {}))
        self.assertIn("Windows-Portable.zip", wf_txt)
        self.assertIn("macOS.zip", wf_txt)
        self.assertIn("SHA256SUMS.txt", wf_txt)

        # 6. GUI TopBar UpdatePill + AppUpdateDialog + EnvModelsTab button across 4 languages (zero CJK leak in EN)
        app = QApplication.instance() or QApplication([])
        prev_ui = get_ui_language()
        try:
            mock_rel = {
                "ok": True,
                "status": "update_available",
                "update_available": True,
                "current_version": "0.47.0",
                "latest_version": "0.48.0",
                "tag_name": "v0.48.0",
                "release_notes": "## v0.48.0\n- Faster ONNX inference\n- Better singing alignment",
                "html_url": "https://github.com/hzqedison/voice-eval-lab/releases/tag/v0.48.0",
                "asset_name": "VoiceEvalLab-v0.48.0-Windows-Portable.zip",
                "asset_url": "https://github.com/hzqedison/voice-eval-lab/releases/download/v0.48.0/VoiceEvalLab-v0.48.0-Windows-Portable.zip",
                "asset_size_mb": 4.8,
                "checksums_url": "",
                "install_mode": "portable",
                "message": "Update available",
            }
            for lang in ("zh", "en", "ja", "ko"):
                set_ui_language(lang)
                cfg_c = copy.deepcopy(self.cfg)
                cfg_c.setdefault("runtime", {})["ui_language"] = lang
                win = gui_mod.VCEvalMainWindow(cfg_c)
                win.resize(1280, 720)
                self.assertFalse(win.btn_update_pill.isVisible())
                win._on_update_check_finished(mock_rel)
                self.assertTrue(win.btn_update_pill.isVisibleTo(win))
                self.assertIn("0.48.0", win.btn_update_pill.text())

                dlg = gui_mod.AppUpdateDialog(parent=win, release_info=mock_rel, auto_check=False)
                dlg.show()
                app.processEvents()
                self.assertTrue(dlg.btn_update_now.isEnabled())
                self.assertTrue(dlg.btn_import_zip.isEnabled())
                self.assertTrue(dlg.btn_open_gh.isEnabled())
                for b_check in (dlg.btn_open_gh, dlg.btn_import_zip, dlg.btn_skip, dlg.btn_update_now):
                    self.assertGreaterEqual(
                        b_check.width() + 2,
                        b_check.sizeHint().width(),
                        f"AppUpdateDialog button clipped in lang={lang}: {b_check.text()} ({b_check.width()} < {b_check.sizeHint().width()})",
                    )
                if lang == "en":
                    for txt in (
                        win.btn_update_pill.text(),
                        win.btn_update_pill.toolTip(),
                        dlg.windowTitle(),
                        dlg.lbl_ver.text(),
                        dlg.lbl_status.text(),
                        dlg.btn_update_now.text(),
                        dlg.btn_import_zip.text(),
                        dlg.btn_open_gh.text(),
                    ):
                        self.assertFalse(any("\u4e00" <= ch <= "\u9fff" for ch in txt), f"CJK leak in EN updater UI: {txt}")
                dlg.close()

                # Option A regression guard: when already up-to-date (even in git mode),
                # btn_update_now & btn_skip must stay hidden and disabled across _set_busy cycles.
                cur_rel = {
                    "ok": True,
                    "status": "up_to_date",
                    "update_available": False,
                    "current_version": "0.56.0",
                    "latest_version": "0.56.0",
                    "tag_name": "v0.56.0",
                    "release_notes": "# v0.56.0\nAlready on latest.",
                    "html_url": "https://github.com/hzqedison/voice-eval-lab/releases/tag/v0.56.0",
                    "install_mode": "git",
                    "message": "Up to date",
                }
                for imode in ("git", "portable"):
                    with mock.patch.object(gui_mod, "detect_install_mode", return_value=imode):
                        dlg_cur = gui_mod.AppUpdateDialog(parent=win, release_info=cur_rel, auto_check=False)
                        dlg_cur.show()
                        app.processEvents()
                        self.assertFalse(dlg_cur.btn_update_now.isVisibleTo(dlg_cur))
                        self.assertFalse(dlg_cur.btn_update_now.isEnabled())
                        self.assertFalse(dlg_cur.btn_skip.isVisibleTo(dlg_cur))
                        dlg_cur._set_busy(True)
                        app.processEvents()
                        self.assertFalse(dlg_cur.btn_update_now.isVisibleTo(dlg_cur))
                        self.assertFalse(dlg_cur.btn_update_now.isEnabled())
                        dlg_cur._set_busy(False)
                        app.processEvents()
                        self.assertFalse(dlg_cur.btn_update_now.isVisibleTo(dlg_cur))
                        self.assertFalse(dlg_cur.btn_update_now.isEnabled())
                        dlg_cur.close()

                env_t = win.tab_env
                self.assertTrue(hasattr(env_t, "btn_app_update"))
                win.close()
                win.deleteLater()
                app.processEvents()
        finally:
            set_ui_language(prev_ui)

    def test_v0480_clean_github_root_and_storefront_links(self) -> None:
        """v0.48.0: Keep GitHub root ultra-clean (<=15 tracked items, zero root .exe/extra READMEs) & validate all local storefront links."""
        import re
        import subprocess

        # 1. Tracked top-level Git entries stay ultra-clean (<=15 items, down from 34!)
        proc = subprocess.run(
            ["git", "ls-files"],
            cwd=str(ROOT),
            capture_output=True,
            text=True,
            timeout=10,
        )
        self.assertEqual(proc.returncode, 0)
        tracked_files = [ln.strip() for ln in proc.stdout.splitlines() if ln.strip()]
        top_entries = {p.split("/", 1)[0] for p in tracked_files}
        self.assertLessEqual(
            len(top_entries),
            15,
            f"GitHub root has too many top-level items ({len(top_entries)}): {sorted(top_entries)}",
        )
        self.assertFalse(any(p.endswith(".exe") for p in tracked_files), "Compiled .exe binaries must ship via GitHub Releases, not Git root")
        self.assertFalse(any(p.startswith("README_") for p in tracked_files), "Non-default README_*.md must live under docs/i18n/")
        self.assertTrue((ROOT / "docs" / "CHANGELOG.md").is_file())
        self.assertTrue((ROOT / "docs" / "THIRD_PARTY_LICENSES.md").is_file())
        self.assertTrue((ROOT / "docs" / "ARCHITECTURE_AND_CLI.md").is_file())
        self.assertTrue((ROOT / ".github" / "CONTRIBUTING.md").is_file())

        # 2. Validate every local markdown link across README.md, docs/i18n/README_*.md & docs/ARCHITECTURE_AND_CLI.md
        md_docs = [ROOT / "README.md", ROOT / "docs" / "ARCHITECTURE_AND_CLI.md"] + sorted((ROOT / "docs" / "i18n").glob("README_*.md"))
        link_re = re.compile(r"\]\(([^)]+)\)")
        for md_p in md_docs:
            txt = md_p.read_text(encoding="utf-8")
            if md_p.name.startswith("README"):
                self.assertIn("releases/latest", txt, f"Missing GitHub Releases CTA in {md_p}")
            for raw_target in link_re.findall(txt):
                target = raw_target.strip().split("#", 1)[0]
                if not target or target.startswith(("http://", "https://", "mailto:")):
                    continue
                resolved = (md_p.parent / target).resolve()
                self.assertTrue(resolved.exists(), f"Broken local link `{raw_target}` in {md_p} -> {resolved}")

        # 3. Moved CLI scripts resolve ROOT_DIR cleanly via --help without import errors
        for script_rel in ("scripts/eval_vc.py", "scripts/calibrate.py", "scripts/tools/build_gaming_corpus.py", "scripts/tools/export_blind_web.py"):
            sp = ROOT / script_rel
            self.assertTrue(sp.is_file(), f"Missing script: {sp}")
            res = subprocess.run([sys.executable, str(sp), "--help"], cwd=str(ROOT), capture_output=True, text=True, timeout=15)
            self.assertEqual(res.returncode, 0, f"{script_rel} --help failed: {res.stderr}")

    def test_v0490_combobox_popup_tail_table_selection_and_zero_truncation_gate(self) -> None:
        """v0.49.0: Permanent interactive UI gate — zero QComboBox empty bottom void, full-row SelectRows, no .locks paths, no EN CJK leaks, zero key-col clipping."""
        import copy
        from PySide6.QtWidgets import QAbstractItemView, QApplication, QComboBox, QTableWidget

        import gui_app as gui_mod
        from vc_eval.gui.styles import APP_QSS, apply_app_theme
        from vc_eval.i18n import get_ui_language, set_ui_language
        from vc_eval.net_env import _find_first

        # 1. Global QSS declares explicit Material 3 selected-row styling (prevents harsh OS native blue single-cell blocks)
        self.assertIn("QTableWidget::item:selected", APP_QSS)

        # 2. _find_first strictly skips HuggingFace `.locks/` directories
        with tempfile.TemporaryDirectory() as tmp:
            hub = Path(tmp) / "hub"
            (hub / ".locks" / "models--demo--foo").mkdir(parents=True)
            (hub / "models--demo--foo").mkdir(parents=True)
            found = _find_first(hub, "models--demo--*")
            self.assertIsNotNone(found)
            self.assertNotIn(".locks", found.parts)

        # 3. Live opened QComboBox popups, QTableWidget SelectRows & zero-truncation check across zh & en
        app = QApplication.instance() or QApplication([])
        apply_app_theme(app)
        prev_ui = get_ui_language()
        try:
            for lang in ("zh", "en"):
                set_ui_language(lang)
                cfg_c = copy.deepcopy(self.cfg)
                cfg_c.setdefault("runtime", {})["ui_language"] = lang
                win = gui_mod.VCEvalMainWindow(cfg_c)
                win.resize(1280, 720)
                win.show()
                for tab_i in range(6):
                    win._switch_page(tab_i)
                    for _ in range(5):
                        app.processEvents()

                # Every QComboBox popup must fit its visible rows tightly (<= 10px bottom tail, zero 35-80px empty void!)
                for cb in win.findChildren(QComboBox):
                    if cb.count() == 0:
                        continue
                    cb.showPopup()
                    for _ in range(6):
                        app.processEvents()
                    v = cb.view()
                    n = min(cb.count(), cb.maxVisibleItems())
                    r_first = v.visualRect(cb.model().index(0, 0))
                    r_last = v.visualRect(cb.model().index(n - 1, 0))
                    # Subtract r_first.top() so auto-scrolled popups (when currentIndex >= maxVisibleItems) measure true span height
                    span_h = r_last.bottom() - r_first.top() + 1
                    dead_tail = v.viewport().height() - (span_h + 2)
                    cb.hidePopup()
                    self.assertLessEqual(
                        dead_tail,
                        10,
                        f"QComboBox popup empty bottom void in lang={lang} obj={cb.objectName()}: dead_tail={dead_tail}px (vp_h={v.viewport().height()}, span_h={span_h}, first_top={r_first.top()}, last_bottom={r_last.bottom()})",
                    )

                # Every QTableWidget must use clean SelectRows (never jarring SelectItems single-cell highlight)
                for tbl in win.findChildren(QTableWidget):
                    self.assertEqual(
                        tbl.selectionBehavior(),
                        QAbstractItemView.SelectRows,
                        f"QTableWidget not using SelectRows in lang={lang}: cols={tbl.columnCount()}",
                    )

                # EnvModelsTab: zero `.locks`, relative cache paths, zero CJK leak in EN, zero clipped status/version/size/name cols
                env_tbl = win.tab_env.table
                fm = env_tbl.fontMetrics()
                for r in range(env_tbl.rowCount()):
                    for c in range(env_tbl.columnCount()):
                        it = env_tbl.item(r, c)
                        if it is None:
                            continue
                        txt = it.text()
                        self.assertNotIn(".locks", txt, f".locks leaked into EnvModelsTab cell ({r},{c}): {txt}")
                        if lang == "en" and c in (3, 4, 5):
                            self.assertFalse(any("\u4e00" <= ch <= "\u9fff" for ch in txt), f"CJK leak in EN EnvModelsTab ({r},{c}): {txt}")
                for c in (0, 1, 3, 4, 5, 6):
                    cw = env_tbl.columnWidth(c)
                    hdr = env_tbl.horizontalHeaderItem(c).text()
                    max_w = max(
                        fm.horizontalAdvance(hdr) + 14,
                        max((fm.horizontalAdvance(env_tbl.item(r, c).text()) + 14 for r in range(env_tbl.rowCount()) if env_tbl.item(r, c)), default=0),
                    )
                    self.assertLessEqual(
                        max_w,
                        cw + 4,
                        f"EnvModelsTab Col {c} ({hdr}) clipped in lang={lang}: need={max_w}px > width={cw}px",
                    )

                # HistoryTab: compact YYYY-MM-DD HH:MM timestamps never clip in Col 0
                hist_tbl = win.tab_history.table
                h_fm = hist_tbl.fontMetrics()
                ts_cw = hist_tbl.columnWidth(0)
                for r in range(min(hist_tbl.rowCount(), 10)):
                    it0 = hist_tbl.item(r, 0)
                    if it0 and it0.text():
                        self.assertNotIn("T", it0.text())
                        self.assertLessEqual(h_fm.horizontalAdvance(it0.text()) + 14, ts_cw + 2)

                win.close()
                win.deleteLater()
                for _ in range(3):
                    app.processEvents()
        finally:
            set_ui_language(prev_ui)

    def test_v0500_env_active_default_deprecated_badges_and_skip_check(self) -> None:
        """v0.50.0: Default Active-14 model view, archived/deprecated badges excluded from Missing, tier sorting & skipped remote update checks."""
        import copy
        from unittest import mock
        from PySide6.QtWidgets import QApplication

        import vc_eval.gui.tab_env as tab_env_mod
        import vc_eval.model_updater as mu
        from vc_eval.engines import CORE_ENGINE_KEYS, LEGACY_ENGINE_KEYS, SPECIALTY_ENGINE_KEYS, get_all_plugins, get_engine_tier
        from vc_eval.i18n import get_ui_language, set_ui_language, tr

        # 1. Build deterministic mocked status: all 11 Core + 3 Specialty ready, 1 legacy cached (nisqa_tts) + 6 legacy uncached
        fake_statuses = []
        fake_manifest = {}
        for p in get_all_plugins():
            k = p.spec.key
            tier = get_engine_tier(k)
            is_ready = (tier != "legacy") or (k == "nisqa_tts")
            fake_statuses.append({
                "key": k,
                "name": p.spec.name,
                "language_badge": p.spec.language_badge,
                "source": p.spec.desc,
                "ready": is_ready,
                "size_mb": 100.0 if is_ready else 0.0,
                "path": str(ROOT / "models_cache" / k),
            })
            fake_manifest[k] = {"local_version": "abc12345" if is_ready else "未下载"}

        # 2. check_all_updates skips all 7 legacy engines without making remote calls for them
        called_hf_repos = []

        class _FakeHfApi:
            def __init__(self, *args, **kwargs):
                pass

            def model_info(self, repo_id, **kwargs):
                called_hf_repos.append(repo_id)
                return mock.Mock(sha="deadbeef1234")

        with (
            mock.patch.object(mu, "check_repo_update", return_value={"status": "up_to_date", "message": "ok", "can_pull": False}),
            mock.patch.object(mu, "get_local_model_manifest", return_value={k: {"ready": (get_engine_tier(k) != "legacy") or (k == "nisqa_tts"), "local_version": "abc12345"} for k in CORE_ENGINE_KEYS | SPECIALTY_ENGINE_KEYS | LEGACY_ENGINE_KEYS}),
            mock.patch.object(mu, "_http_get_json", return_value=[{"sha": "11223344"}]),
            mock.patch("huggingface_hub.HfApi", _FakeHfApi),
        ):
            # Also stub modelscope HubApi so zero network hits occur (even if modelscope is optional/not installed)
            import sys as _sys
            import types as _types

            fake_ms_cls = mock.Mock(return_value=mock.Mock(
                get_model=mock.Mock(return_value={"UpdatedAt": 0}),
                get_model_branches_and_tags=mock.Mock(return_value=([], ["master"])),
                get_model_files=mock.Mock(return_value=[]),
            ))
            fake_ms_root = _types.ModuleType("modelscope")
            fake_ms_hub = _types.ModuleType("modelscope.hub")
            fake_ms_api = _types.ModuleType("modelscope.hub.api")
            fake_ms_api.HubApi = fake_ms_cls
            fake_ms_hub.api = fake_ms_api
            fake_ms_root.hub = fake_ms_hub
            with mock.patch.dict(
                _sys.modules,
                {"modelscope": fake_ms_root, "modelscope.hub": fake_ms_hub, "modelscope.hub.api": fake_ms_api},
            ):
                upd_res = mu.check_all_updates()

        for lk in LEGACY_ENGINE_KEYS:
            ent = upd_res["engines"][lk]
            self.assertIn(ent["status"], ("deprecated", "deprecated_cached"))
            self.assertFalse(ent["update_available"])
        self.assertFalse(any("audiobox" in r or "whisper" in r or "wavlm" in r for r in called_hf_repos))

        # 3. GUI EnvModelsTab across all 4 languages
        app = QApplication.instance() or QApplication([])
        prev_ui = get_ui_language()
        try:
            for lang in ("zh", "en", "ja", "ko"):
                set_ui_language(lang)
                with (
                    mock.patch.object(tab_env_mod, "inspect_models_status", return_value=fake_statuses),
                    mock.patch.object(tab_env_mod, "get_local_model_manifest", return_value=fake_manifest),
                    mock.patch.object(tab_env_mod, "inspect_legacy_cache_reclaimable", return_value={"total_mb": 0.0, "entries": []}),
                ):
                    tab = tab_env_mod.EnvModelsTab(copy.deepcopy(self.cfg))
                    # Default view shows ONLY Active 15 (11 Core + 4 Specialty), excluding 7 archived legacy
                    vis_default = sum(1 for r in range(tab.table.rowCount()) if not tab.table.isRowHidden(r))
                    self.assertEqual(vis_default, 15)
                    self.assertIn("(15)", tab._flt_btns["all"].text())
                    self.assertIn("(0)", tab._flt_btns["missing"].text())  # Archived legacy never inflates Missing!
                    self.assertFalse(tab.btn_purge_legacy.isVisible())  # Auto-hidden when 0 MB reclaimable!
                    self.assertFalse(tab.chk_lang_only.isVisible())

                    # Tier sorting: Core (0..10) -> Specialty (11..14) -> Legacy (15..21)
                    tiers = [t for (_k, t, _r) in tab._model_row_meta]
                    self.assertEqual(tiers[:11], ["core"] * 11)
                    self.assertEqual(tiers[11:15], ["specialty"] * 4)
                    self.assertEqual(tiers[15:], ["legacy"] * 7)

                    # Switch to Archived Legacy: shows 7 rows with deprecated badges & replacement tooltips, NEVER Pending!
                    tab._set_model_filter("legacy")
                    vis_leg = sum(1 for r in range(tab.table.rowCount()) if not tab.table.isRowHidden(r))
                    self.assertEqual(vis_leg, 7)
                    for row_i in range(15, 22):
                        k_i, _t, rdy_i = tab._model_row_meta[row_i]
                        st_item = tab.table.item(row_i, 3)
                        ver_item = tab.table.item(row_i, 4)
                        upd_item = tab.table.item(row_i, 5)
                        self.assertNotEqual(st_item.text(), tr("env.st_missing"))
                        if rdy_i:
                            self.assertEqual(st_item.text(), tr("env.st_legacy_cached"))
                            self.assertEqual(upd_item.text(), tr("env.upd_can_clean"))
                        else:
                            self.assertEqual(st_item.text(), tr("env.st_legacy_off"))
                            self.assertEqual(ver_item.text(), "-")
                            self.assertEqual(upd_item.text(), tr("env.upd_superseded"))
                        self.assertTrue(bool(upd_item.toolTip()), f"Missing replacement tooltip for {k_i}")
                        if lang == "en":
                            for txt in (st_item.text(), ver_item.text(), upd_item.text(), upd_item.toolTip()):
                                self.assertFalse(any("\u4e00" <= ch <= "\u9fff" for ch in txt), f"CJK leak in EN legacy row {k_i}: {txt}")
                    tab.close()
        finally:
            set_ui_language(prev_ui)

    def test_v0510_multi_agent_hardening_and_new_engines_audit(self) -> None:
        """v0.51.0: DirectML lock, offline guard restore, SQUIM silence, collaborative De-ID, MUSHRA/GUI fixes & CLI/updater."""
        import copy
        import os
        import subprocess
        import threading
        import zipfile
        from unittest import mock
        from PySide6.QtWidgets import QApplication

        import gui_app as gui_mod
        import vc_eval.app_updater as au
        import vc_eval.gui.tab_blind as tab_blind_mod
        import vc_eval.metrics_squim as squim_mod
        from vc_eval.accelerator import _DML_EXEC_LOCK, _LockedOnnxSession, amp_autocast
        from vc_eval.audio_io import AudioData, compute_dsp_stats
        from vc_eval.i18n import get_ui_language, set_ui_language, tr
        from vc_eval.metrics_prosody import compute_prosody_preservation
        from vc_eval.mushra import build_mushra_trial
        from vc_eval.net_env import local_hf_offline_guard
        from vc_eval.scoring import SampleEvalResult, compute_scores

        # 1. _LockedOnnxSession serializes run() & amp_autocast("mps") propagates exceptions cleanly
        calls: list = []

        class _FakeInnerSess:
            def run(self, outputs, inputs):
                calls.append((outputs, inputs))
                return [np.array([1.0], dtype=np.float32)]

            def get_inputs(self):
                return ["x"]

        wrapped = _LockedOnnxSession(_FakeInnerSess(), _DML_EXEC_LOCK)
        out = wrapped.run(None, {"x": np.zeros((1, 4), dtype=np.float32)})
        self.assertEqual(len(out), 1)
        self.assertEqual(wrapped.get_inputs(), ["x"])
        with self.assertRaises(ValueError):
            with amp_autocast("mps", "fp16"):
                raise ValueError("mps_boom")

        # 2. local_hf_offline_guard restores HF_HUB_OFFLINE cleanly even when HF loaded lazily
        import huggingface_hub.constants as hf_consts

        prev_env_off = os.environ.get("HF_HUB_OFFLINE")
        prev_const_off = hf_consts.HF_HUB_OFFLINE
        with local_hf_offline_guard(True):
            self.assertEqual(os.environ.get("HF_HUB_OFFLINE"), "1")
            self.assertTrue(hf_consts.HF_HUB_OFFLINE)
        self.assertEqual(hf_consts.HF_HUB_OFFLINE, prev_const_off)
        self.assertEqual(os.environ.get("HF_HUB_OFFLINE"), prev_env_off)

        # 3. SQUIM silence -> None (no NaN), empty DSP & short <160 prosody guards
        sq = squim_mod.SQUIMMetric.__new__(squim_mod.SQUIMMetric)
        sq.device = "cpu"
        sq.model = mock.MagicMock()
        sq_res = sq.evaluate(np.zeros(32000, dtype=np.float32))
        self.assertIsNone(sq_res["squim_stoi"])
        self.assertIsNone(sq_res["squim_pesq"])
        self.assertIsNone(sq_res["squim_sisdr"])
        dsp_empty = compute_dsp_stats(
            AudioData(
                path="empty.wav",
                name="empty",
                waveform_16k=np.zeros(0, dtype=np.float32),
                waveform_orig=np.zeros(0, dtype=np.float32),
                orig_sr=16000,
                duration_sec=0.0,
                wav16k_path="empty.wav",
                wav48k_path="empty.wav",
            )
        )
        self.assertIsInstance(dsp_empty, dict)
        self.assertIn("active_rms_db", dsp_empty)
        pr_short = compute_prosody_preservation(np.zeros(80, dtype=np.float32), np.zeros(80, dtype=np.float32))
        self.assertEqual(pr_short["prosody_f0_corr"], 0.0)

        # 4. Collaborative De-ID gate (single-sided CAM++ suppressed in non-ZH/singing vs joint cap, plus G_EXEMPT)
        cfg_d = copy.deepcopy(self.cfg)
        cfg_en = copy.deepcopy(cfg_d)
        cfg_en.setdefault("runtime", {})["language"] = "en"
        r_single = SampleEvalResult(name="SingleSide", path="single.wav", is_source=False)
        r_single.raw_metrics.update({"utmos": 4.2, "nisqa": 4.2, "dnsmos_sig": 4.2, "dnsmos_bak": 4.2, "dnsmos_ovr": 4.2, "src_speaker_sim": 0.64, "redimnet2_src_sim": 0.25})
        compute_scores(r_single, cfg_en)
        self.assertEqual(r_single.dsp.get("deid_gate_status"), "G0_PASS")

        r_joint = SampleEvalResult(name="JointLeak", path="joint.wav", is_source=False)
        r_joint.raw_metrics.update({"utmos": 4.2, "nisqa": 4.2, "dnsmos_sig": 4.2, "dnsmos_bak": 4.2, "dnsmos_ovr": 4.2, "src_speaker_sim": 0.76, "redimnet2_src_sim": 0.74})
        compute_scores(r_joint, cfg_d)
        self.assertEqual(r_joint.dsp.get("deid_gate_status"), "G2_SEVERE")
        self.assertLessEqual(r_joint.total_score, float(cfg_d["deid_gate"]["severe_cap"]) + 1e-4)

        cfg_ex = copy.deepcopy(cfg_d)
        cfg_ex["deid_gate"]["mode"] = "mild_beautify"
        r_ex = SampleEvalResult(name="MildExempt", path="ex.wav", is_source=False)
        r_ex.raw_metrics.update({"utmos": 4.2, "src_speaker_sim": 0.90, "redimnet2_src_sim": 0.90})
        compute_scores(r_ex, cfg_ex)
        self.assertEqual(r_ex.dsp.get("deid_gate_status"), "G_EXEMPT")
        self.assertFalse(any("原声" in str(d) or "de-ID" in str(d).lower() for d in (r_ex.diagnostics or [])))

        # 5. build_mushra_trial TemporaryDirectory unwrap + BlindCalibrationTab MUSHRA 1-9 & reveal gating
        import soundfile as sf
        sr = 16000
        tone = (0.2 * np.sin(2.0 * np.pi * 220.0 * np.arange(sr, dtype=np.float32) / sr)).astype(np.float32)
        with tempfile.TemporaryDirectory() as tmp_obj, tempfile.TemporaryDirectory() as tmp_work_parent:
            w_dir = tempfile.TemporaryDirectory(prefix="m_tmp_", dir=tmp_work_parent)
            try:
                p_a = Path(tmp_obj) / "a.wav"
                p_b = Path(tmp_obj) / "b.wav"
                sf.write(str(p_a), tone, sr)
                sf.write(str(p_b), tone * 0.9, sr)
                mt = build_mushra_trial([(str(p_a), "SysA"), (str(p_b), "SysB")], work_dir=w_dir, seed=7, trial_id="T01")
                self.assertEqual(len(mt["stimuli"]), 3)  # SysA + SysB + 3.5kHz anchor

                app = QApplication.instance() or QApplication([])
                blind_tab = tab_blind_mod.BlindCalibrationTab(copy.deepcopy(self.cfg), lambda: [], lambda: {}, lambda: "zh")
                r_samp = SampleEvalResult(name="SysA", path=str(p_a), is_source=True)
                r_samp.total_score = 4.2
                r_samp.dim_scores = {"naturalness": 4.2, "acoustic": 4.1, "intelligibility": 4.3, "stability": 4.0}
                blind_tab.cache_eval_results([r_samp])
                rec_cached = blind_tab.eval_cache[str(p_a.resolve())]
                self.assertTrue(rec_cached["is_source"])

                blind_tab._init_mushra_trials([mt])
                self.assertFalse(blind_tab.btn_reveal.isEnabled())
                played_m = []
                blind_tab.play_requested.connect(lambda p, n: played_m.append((p, n)))
                blind_tab.play_mushra_index(1)
                self.assertEqual(len(played_m), 1)
                blind_tab._save_mushra_and_next()
                self.assertTrue(blind_tab.btn_reveal.isEnabled())
                blind_tab.cleanup()
                blind_tab.close()
            finally:
                w_dir.cleanup()

        # 6. ScoringRulesAndWeightsDialog Tab 3 ON/OFF badges across all 4 languages
        app = QApplication.instance() or QApplication([])
        prev_ui = get_ui_language()
        try:
            for lang in ("zh", "en", "ja", "ko"):
                set_ui_language(lang)
                dlg = gui_mod.ScoringRulesAndWeightsDialog(
                    cfg=copy.deepcopy(self.cfg),
                    get_state_fn=lambda: {
                        "weights": {"naturalness": 0.30, "acoustic": 0.30, "intelligibility": 0.20, "stability": 0.20},
                        "source": "preset:balanced",
                        "selected_engines": {"utmos": True, "audiobox": False, "qwen3_asr": True},
                        "content_type": "speech",
                    },
                    persist_config=False,
                )
                dlg.refresh_contents()
                html_t3 = dlg.txt_engines.toHtml()
                self.assertIn(tr("guide.status_on"), html_t3)
                self.assertIn(tr("guide.status_off"), html_t3)
                dlg.close()
        finally:
            set_ui_language(prev_ui)

        # 7. CLI ci-gate, --domain, --engines flags
        for cli_args in (
            [sys.executable, str(ROOT / "scripts" / "eval_vc.py"), "ci-gate", "--help"],
            [sys.executable, str(ROOT / "scripts" / "eval_vc.py"), "compare", "--help"],
            [sys.executable, str(ROOT / "scripts" / "calibrate.py"), "--help"],
        ):
            cp = subprocess.run(cli_args, cwd=str(ROOT), capture_output=True, text=True, timeout=15)
            self.assertEqual(cp.returncode, 0, f"CLI failed {cli_args}: {cp.stderr}")
            if "compare" in cli_args:
                self.assertIn("--domain", cp.stdout)
                self.assertIn("--engines", cp.stdout)

        # 8. App updater swap script chcp 65001, strict SHA256 abort, and ZIP extraction mode check
        with tempfile.TemporaryDirectory() as upd_tmp:
            u_root = Path(upd_tmp) / "app"
            u_root.mkdir(parents=True)
            sw_p = au.write_launcher_swap_script(u_root, ["VoiceEvalLab.exe"])
            self.assertIsNotNone(sw_p)
            self.assertIn("chcp 65001 >nul", sw_p.read_text(encoding="utf-8"))

            with mock.patch.object(au, "_http_get_bytes", side_effect=RuntimeError("checksum fetch fail")):
                res_fail = au.perform_app_update(
                    release_info={
                        "asset_name": "pkg.zip",
                        "raw_asset_url": "https://github.com/x/y/releases/download/v1/pkg.zip",
                        "asset_url": "https://github.com/x/y/releases/download/v1/pkg.zip",
                        "raw_checksums_url": "https://github.com/x/y/releases/download/v1/SHA256SUMS.txt",
                        "checksums_url": "https://github.com/x/y/releases/download/v1/SHA256SUMS.txt",
                    },
                    root_dir=u_root,
                )
            self.assertFalse(res_fail["ok"])
            self.assertIn("SHA256SUMS", res_fail["message"])

            z_p = Path(upd_tmp) / "upd.zip"
            with zipfile.ZipFile(z_p, "w") as zf:
                zi = zipfile.ZipInfo("pkg/scripts/setup_mac.sh")
                zi.create_system = 3
                zi.external_attr = 0o100755 << 16
                zf.writestr(zi, "#!/bin/sh\necho ok\n")
            res_ext = au.apply_portable_zip_update(z_p, root_dir=u_root)
            self.assertTrue(res_ext["ok"])
            self.assertTrue((u_root / "scripts" / "setup_mac.sh").is_file())

    def test_v0520_sidebar_4step_workflow_dual_blind_and_parity(self) -> None:
        """v0.52.0: 4-unit collapsible sidebar, 4-step workflow, global pills, dual MUSHRA & true blind randomness."""
        import copy
        from unittest import mock

        from PySide6.QtWidgets import QAbstractItemView, QApplication, QComboBox, QFrame, QMessageBox

        import gui_app as gui_mod
        from vc_eval.blind_web import export_mushra_web_pack
        from vc_eval.i18n import set_ui_language
        from vc_eval.mushra import build_mushra_trial, screen_mushra_assessor

        # 1. MUSHRA seed=42 determinism vs seed=None true randomness & 5-level screening
        with tempfile.TemporaryDirectory() as tmp_d:
            td = Path(tmp_d)
            wav_a = td / "sys_alpha.wav"
            wav_b = td / "sys_beta.wav"
            wav_src = td / "source.wav"
            for wp, fq in ((wav_a, 210.0), (wav_b, 330.0), (wav_src, 180.0)):
                sr = 16000
                t_arr = np.linspace(0.0, 0.5, sr // 2, endpoint=False)
                sig = (0.25 * np.sin(2.0 * np.pi * fq * t_arr)).astype(np.float32)
                import soundfile as sf

                sf.write(str(wp), sig, sr)

            t_det1 = build_mushra_trial([(str(wav_a), "Alpha"), (str(wav_b), "Beta")], source_path=str(wav_src), work_dir=tmp_d, seed=42, trial_id="D1")
            t_det2 = build_mushra_trial([(str(wav_a), "Alpha"), (str(wav_b), "Beta")], source_path=str(wav_src), work_dir=tmp_d, seed=42, trial_id="D1")
            self.assertEqual(
                [x["id"] for x in t_det1["stimuli"]],
                [x["id"] for x in t_det2["stimuli"]],
            )
            t_rand = build_mushra_trial([(str(wav_a), "Alpha"), (str(wav_b), "Beta")], source_path=str(wav_src), work_dir=tmp_d, seed=None, trial_id="R1")
            self.assertGreaterEqual(len(t_rand["stimuli"]), 3)

            # 5-level listener screening: accepts Ref=70 or 90 with Anchor=10; rejects inverted Anchor>Ref
            ref_id = next(s["id"] for s in t_det1["stimuli"] if s["is_reference"])
            anc_id = next(s["id"] for s in t_det1["stimuli"] if s["is_anchor"])
            sys_ids = [s["id"] for s in t_det1["stimuli"] if not s["is_reference"] and not s["is_anchor"]]
            ok_trial = dict(t_det1, scores={ref_id: 70.0, anc_id: 10.0, **{sid: 50.0 for sid in sys_ids}})
            bad_trial = dict(t_det1, scores={ref_id: 30.0, anc_id: 70.0, **{sid: 50.0 for sid in sys_ids}})
            scr_5_pass = screen_mushra_assessor([ok_trial], five_level_mode=True)
            scr_100_fail = screen_mushra_assessor([ok_trial], five_level_mode=False)
            scr_inv_fail = screen_mushra_assessor([bad_trial], five_level_mode=True)
            self.assertTrue(scr_5_pass["accepted"])
            self.assertFalse(scr_100_fail["accepted"])
            self.assertFalse(scr_inv_fail["accepted"])

            # 2. Web MUSHRA export: client-side shuffleArr, dual-mode toggle, and 4-language parity
            dir_a = td / "SysA"
            dir_b = td / "SysB"
            dir_a.mkdir()
            dir_b.mkdir()
            for fn in ("u01.wav", "u02.wav"):
                import shutil

                shutil.copy2(wav_a, dir_a / fn)
                shutil.copy2(wav_b, dir_b / fn)
            out_web = td / "web_pack"
            pack_res = export_mushra_web_pack(
                system_dirs={"SysA": str(dir_a), "SysB": str(dir_b)},
                out_dir=str(out_web),
                ui_lang="ja",
                rating_style="5level",
                seed=None,
            )
            html_txt = Path(pack_res["html_path"]).read_text(encoding="utf-8")
            self.assertIn("shuffleArr(RAW_PACK.trials)", html_txt)
            self.assertIn('"rating_style": "5level"', html_txt)
            self.assertIn("let ratingMode = PACK.rating_style", html_txt)
            self.assertIn("原音リファレンス再生", html_txt)

        # 3. GUI: 4-unit collapsible sidebar, global TopBar pills across ALL 4 units, 4-step workflow, Step 1 state & Step 4 auto-collapse
        app = QApplication.instance() or QApplication([])
        with tempfile.TemporaryDirectory() as tmp_gui:
            tg = Path(tmp_gui)
            s_a = tg / "ProdA"
            s_b = tg / "ProdB"
            s_a.mkdir()
            s_b.mkdir()
            import soundfile as sf

            sr = 16000
            sig = (0.2 * np.sin(2.0 * np.pi * 220.0 * np.linspace(0, 0.3, int(sr * 0.3)))).astype(np.float32)
            for fn in ("c01.wav", "c02.wav"):
                sf.write(str(s_a / fn), sig, sr)
                sf.write(str(s_b / fn), sig * 0.9, sr)
            single_clip = tg / "solo.wav"
            sf.write(str(single_clip), sig, sr)

            cfg_win = copy.deepcopy(self.cfg)
            cfg_win.setdefault("runtime", {})["ui_language"] = "zh"
            with mock.patch.object(gui_mod, "save_user_ui_language_pref"):
                win = gui_mod.VCEvalMainWindow(cfg_win, initial_page=6)
                win.resize(1280, 720)
                win.show()
                app.processEvents()

                # Initial page 6 = Step 1 (Import Materials) inside sidebar unit 0
                self.assertEqual(win.stack.currentIndex(), 6)
                self.assertEqual(len(win.nav_btns), 4)
                self.assertTrue(win.nav_btns[0].isChecked())
                self.assertTrue(win.stepper_bar.isVisible())

                # Collapsible sidebar 158 <-> 52 & global TopBar pills across ALL 4 units
                self.assertEqual(win.nav_sidebar.width(), 158)
                win._toggle_app_sidebar()
                app.processEvents()
                self.assertEqual(win.nav_sidebar.width(), 52)
                win._toggle_app_sidebar()
                app.processEvents()
                self.assertEqual(win.nav_sidebar.width(), 158)

                tb = win.findChild(QFrame, "TopBar")
                self.assertIsNotNone(tb)
                for page_target in (6, 3, 4, 5, 6):
                    win._switch_page(page_target)
                    app.processEvents()
                    self.assertTrue(win.btn_weight_pill.isVisible(), f"weight pill hidden on page {page_target}")
                    self.assertTrue(win.lbl_model_pill.isVisible(), f"model pill hidden on page {page_target}")
                    self.assertLessEqual(tb.minimumSizeHint().width(), 1280)
                    self.assertEqual(win.stepper_bar.isVisible(), page_target == 6)

                # Step 1 controls across pages 6 & 7: SelectRows & QComboBox popup dead_tail <= 10px
                self.assertEqual(win.wf_import.folder_box.table.selectionBehavior(), QAbstractItemView.SelectRows)
                for p_idx in (6, 7):
                    win._switch_page(p_idx)
                    app.processEvents()
                    w_page = win.stack.widget(p_idx)
                    for cmb in w_page.findChildren(QComboBox):
                        popup = cmb.view().parentWidget()
                        if popup is not None:
                            dead_tail = max(0, popup.height() - cmb.view().viewport().height())
                            self.assertLessEqual(dead_tail, 10, f"Combo dead tail {dead_tail}px on page {p_idx}")

                # Step 1: Flagship preset, target/ref/hotwords + Mode-2 auto-switch on single clip without source
                win._switch_page(6)
                app.processEvents()
                win.wf_import.set_material_mode("single")
                win.wf_import.single_vc_list.add_paths([str(single_clip), str(s_a / "c01.wav")])
                win.wf_import.single_ref_txt.setPlainText("test ref")
                win.wf_import.single_hotwords.setText("hotword")
                fi = win.wf_import.cmb_preset.findData("flagship")
                self.assertGreaterEqual(fi, 0)
                win.wf_import.cmb_preset.setCurrentIndex(fi)
                win.wf_import.sync_materials_to_underlying_tabs()
                self.assertEqual(win.tab_compare.current_mode, 2)
                self.assertEqual(win.tab_compare.txt_ref.toPlainText(), "test ref")
                self.assertEqual(win.tab_compare.inp_hotwords.text(), "hotword")

                # Switch to Batch mode, populate 2 folders, verify language switch preserves Step 1 + MUSHRA style
                win.wf_import.load_batch_from_external([("ProdA", str(s_a)), ("ProdB", str(s_b))])
                win._wf_goto_blind_step()
                app.processEvents()
                self.assertEqual(win.stack.currentIndex(), 2)
                self.assertEqual(win.tab_blind.mushra_rating_style, "5level")
                win.tab_blind.set_mushra_rating_style("slider100")
                app.processEvents()

                # Final trial Save emits blind_finished_requested -> Step 3
                win.tab_blind.mushra_trials = win.tab_blind.mushra_trials[:1]
                win.tab_blind.cur_idx = 0
                win.tab_blind._goto(0)
                win.tab_blind._save_mushra_and_next()
                app.processEvents()
                self.assertEqual(win.stack.currentIndex(), 7)

                # Validation-abort guard on Step 3 MUST NOT lock btn_run_eval
                win.wf_import.folder_box.clear_all()
                with mock.patch.object(QMessageBox, "warning", return_value=QMessageBox.Ok):
                    win._wf_start_machine_eval()
                self.assertTrue(win.wf_eval.btn_run_eval.isEnabled())

                # Re-populate batch, verify UI language switch preserves Step 1 & slider100 across 4 langs
                win._switch_page(6)
                win.wf_import.load_batch_from_external([("ProdA", str(s_a)), ("ProdB", str(s_b))])
                for code in ("en", "ja", "ko", "zh"):
                    li = win.cmb_ui_lang.findData(code)
                    self.assertGreaterEqual(li, 0)
                    win.cmb_ui_lang.setCurrentIndex(li)
                    app.processEvents()
                    self.assertEqual(len(win.wf_import.folder_box.get_systems()), 2)
                    self.assertEqual(win.tab_blind.mushra_rating_style, "slider100")
                    self.assertLessEqual(win.findChild(QFrame, "TopBar").minimumSizeHint().width(), 1280)

                # Step 4 Single-Clip Report auto-collapses CompareTab sidebar while keeping expand button visible
                win._wf_switch_report_view("single")
                app.processEvents()
                self.assertEqual(win.stack.currentIndex(), 0)
                self.assertTrue(win.tab_compare._sidebar_collapsed)
                self.assertTrue(win.tab_compare.btn_global_sidebar.isVisible())

                # Anti-spoiler check on BlindCalibrationTab._load_active_disputed_pairs
                pa_1 = str((s_a / "c01.wav").resolve())
                pb_1 = str((s_b / "c01.wav").resolve())
                win.tab_blind.eval_cache = {
                    pa_1: {"path": pa_1, "name": "ProdA/c01.wav", "is_source": False, "total_score": 4.1, "dim_naturalness": 4.3, "dim_acoustic": 3.8, "eng_utmos": 4.2},
                    pb_1: {"path": pb_1, "name": "ProdB/c01.wav", "is_source": False, "total_score": 4.05, "dim_naturalness": 3.7, "dim_acoustic": 4.3, "eng_utmos": 3.8},
                }
                with mock.patch.object(QMessageBox, "information", return_value=QMessageBox.Ok):
                    win.tab_blind._load_active_disputed_pairs()
                cal_plain = win.tab_blind.txt_cal.toPlainText()
                self.assertIn("#1", cal_plain)
                self.assertNotIn("ProdA", cal_plain)
                self.assertNotIn("ProdB", cal_plain)

                win.close()
        set_ui_language("auto")

    def test_v0530_dual_mode_pro_default_guided_live_stage_and_prefs(self) -> None:
        """v0.53.0: Pro Mode default (6-tab), instant lossless Pro<->Guided switch, LiveStage in Step 3 & pref persistence."""
        import copy
        from unittest import mock

        from PySide6.QtWidgets import QApplication, QFrame
        import soundfile as sf

        import gui_app as gui_mod
        from vc_eval.gui.session import (
            load_user_ui_language_pref,
            load_user_ui_mode_pref,
            save_user_ui_language_pref,
            save_user_ui_mode_pref,
        )
        from vc_eval.i18n import set_ui_language

        # 1. Dual preference persistence: ui_language and ui_mode coexist in .user_prefs.json
        with tempfile.TemporaryDirectory() as tmp_p:
            pref_file = Path(tmp_p) / ".user_prefs.json"
            self.assertIsNone(load_user_ui_mode_pref(pref_file))
            save_user_ui_language_pref(pref_file, "en")
            save_user_ui_mode_pref(pref_file, "guided")
            self.assertEqual(load_user_ui_language_pref(pref_file), "en")
            self.assertEqual(load_user_ui_mode_pref(pref_file), "guided")
            save_user_ui_mode_pref(pref_file, "pro")
            self.assertEqual(load_user_ui_mode_pref(pref_file), "pro")
            self.assertEqual(load_user_ui_language_pref(pref_file), "en")

        app = QApplication.instance() or QApplication([])
        with tempfile.TemporaryDirectory() as tmp_d:
            td = Path(tmp_d)
            src_wav = td / "src.wav"
            vc_wav = td / "vc_cand.wav"
            sr = 16000
            sig = (0.2 * np.sin(2.0 * np.pi * 220.0 * np.linspace(0, 0.3, int(sr * 0.3)))).astype(np.float32)
            sf.write(str(src_wav), sig, sr)
            sf.write(str(vc_wav), sig * 0.85, sr)

            cfg_win = copy.deepcopy(self.cfg)
            cfg_win.setdefault("runtime", {})["ui_language"] = "zh"
            with mock.patch.object(gui_mod, "save_user_ui_mode_pref"), mock.patch.object(gui_mod, "save_user_ui_language_pref"):
                # Default startup = Pro Mode (classic 6 tabs, CompareTab index 0, sidebar & stepper hidden)
                win = gui_mod.VCEvalMainWindow(cfg_win)
                win.resize(1280, 720)
                win.show()
                app.processEvents()

                self.assertEqual(win._ui_mode, "pro")
                self.assertEqual(win.stack.currentIndex(), 0)
                self.assertEqual(len(win.nav_btns), 6)
                self.assertTrue(win.nav_sidebar.isVisible())
                self.assertFalse(win.stepper_bar.isVisible())
                self.assertFalse(win.tab_compare._sidebar_collapsed)
                self.assertTrue(win.btn_mode_pro.isChecked())
                self.assertFalse(win.btn_mode_guided.isChecked())

                # Verify BlindCalibrationTab defaults to 5level even in Pro Mode
                self.assertEqual(win.tab_blind.mushra_rating_style, "5level")

                # Verify TopBar <= 1280px across all 4 languages in BOTH Pro and Guided modes (with UpdatePill visible)
                tb = win.findChild(QFrame, "TopBar")
                self.assertIsNotNone(tb)
                for code in ("en", "ja", "ko", "zh"):
                    li = win.cmb_ui_lang.findData(code)
                    win.cmb_ui_lang.setCurrentIndex(li)
                    app.processEvents()
                    win.btn_update_pill.setText("Release v0.99.0")
                    win.btn_update_pill.setVisible(True)
                    app.processEvents()
                    self.assertLessEqual(
                        tb.minimumSizeHint().width(),
                        1280,
                        f"TopBar overflow in {win._ui_mode}/{code}: minW={tb.minimumSizeHint().width()}",
                    )

                # Load materials in Pro Mode -> switch Pro -> Guided -> verify zero loss
                win.tab_compare.source_card.set_file(str(src_wav))
                win.tab_compare.vc_list.add_paths([str(vc_wav)])
                win.tab_compare.txt_ref.setPlainText("hello world")
                win.tab_compare.inp_hotwords.setText("brandX")
                win.tab_compare.apply_preset("singing")
                app.processEvents()

                win.set_ui_mode("guided")
                app.processEvents()
                self.assertEqual(win._ui_mode, "guided")
                self.assertEqual(len(win.nav_btns), 4)
                self.assertTrue(win.nav_sidebar.isVisible())
                self.assertTrue(win.stepper_bar.isVisible())
                self.assertEqual(win.stack.currentIndex(), 6)
                self.assertTrue(win.btn_mode_guided.isChecked())
                self.assertEqual(win.wf_import.material_mode, "single")
                self.assertEqual(Path(win.wf_import.single_source.file_path).resolve(), src_wav.resolve())
                self.assertEqual(len(win.wf_import.single_vc_list.get_items()), 1)
                self.assertEqual(win.wf_import.single_ref_txt.toPlainText(), "hello world")
                self.assertEqual(win.wf_import.single_hotwords.text(), "brandX")
                self.assertIn("35/25/10/30", win.btn_weight_pill.text())

                # Guided Step 3: LiveEvalStageWidget integration & signal lifecycle
                win._switch_page(7)
                app.processEvents()
                self.assertEqual(win.stack.currentIndex(), 7)
                self.assertEqual(win.wf_eval.body_stack.currentIndex(), 0)
                win.wf_eval.start_live_stage(
                    [{"key": "utmos", "name": "UTMOSv2", "desc": "MOS", "cuda": False}],
                    sample_count=2,
                )
                app.processEvents()
                self.assertEqual(win.wf_eval.body_stack.currentIndex(), 1)
                win.wf_eval.handle_stage_event({"type": "engine_done", "key": "utmos", "status": "done", "elapsed_sec": 0.4, "completed": 1, "pct": 90})
                app.processEvents()
                win.wf_eval.set_done("<p>OK</p>")
                app.processEvents()
                self.assertEqual(win.wf_eval.body_stack.currentIndex(), 0)
                self.assertTrue(win.wf_eval.btn_run_eval.isEnabled())

                # Switch Guided -> Pro -> verify classic 6-tab CompareTab restored with same data
                win.set_ui_mode("pro")
                app.processEvents()
                self.assertEqual(win._ui_mode, "pro")
                self.assertEqual(len(win.nav_btns), 6)
                self.assertTrue(win.nav_sidebar.isVisible())
                self.assertEqual(win.stack.currentIndex(), 0)
                self.assertEqual(Path(win.tab_compare.source_card.file_path).resolve(), src_wav.resolve())
                self.assertEqual(len(win.tab_compare.vc_list.get_items()), 1)
                self.assertEqual(win.tab_compare.txt_ref.toPlainText(), "hello world")
                self.assertIn("35/25/10/30", win.btn_weight_pill.text())

                win.close()
                win.deleteLater()
                app.processEvents()
        set_ui_language("auto")

    def test_v0540_prominent_mode_switcher_inplace_transition_and_release_fix(self) -> None:
        """v0.54.0: Prominent color-coded mode pill, zero-destruction in-place swap, frosted veil & NISQA master.zip."""
        import copy
        import time
        from unittest import mock

        from PySide6.QtWidgets import QApplication, QFrame
        import soundfile as sf

        import gui_app as gui_mod
        from vc_eval.i18n import set_ui_language

        # 1. Release workflow NISQA branch fix
        rel_txt = (ROOT / ".github" / "workflows" / "release.yml").read_text(encoding="utf-8")
        self.assertIn("gabrielmittag/NISQA/archive/refs/heads/master.zip", rel_txt)
        self.assertNotIn("gabrielmittag/NISQA/archive/refs/heads/main.zip", rel_txt)

        app = QApplication.instance() or QApplication([])
        with tempfile.TemporaryDirectory() as tmp_d:
            td = Path(tmp_d)
            src_wav = td / "src.wav"
            vc_wav = td / "vc.wav"
            sr = 16000
            sig = (0.2 * np.sin(2.0 * np.pi * 220.0 * np.linspace(0, 0.3, int(sr * 0.3)))).astype(np.float32)
            sf.write(str(src_wav), sig, sr)
            sf.write(str(vc_wav), sig * 0.85, sr)

            cfg_win = copy.deepcopy(self.cfg)
            cfg_win.setdefault("runtime", {})["ui_language"] = "zh"
            with mock.patch.object(gui_mod, "save_user_ui_mode_pref"), mock.patch.object(gui_mod, "save_user_ui_language_pref"):
                win = gui_mod.VCEvalMainWindow(cfg_win)
                win.resize(1280, 720)
                win.show()
                app.processEvents()

                # Prominent color-coded switcher geometry + TopBar fit across all 4 languages
                self.assertGreaterEqual(win._mode_seg_wrap.height(), 32)
                self.assertEqual(win.btn_mode_pro.objectName(), "ModeSegBtnPro")
                self.assertEqual(win.btn_mode_guided.objectName(), "ModeSegBtnGuided")
                tb = win.findChild(QFrame, "TopBar")
                for code in ("en", "ja", "ko", "zh"):
                    li = win.cmb_ui_lang.findData(code)
                    win.cmb_ui_lang.setCurrentIndex(li)
                    app.processEvents()
                    self.assertGreaterEqual(win.cmb_ui_lang.width(), 104)
                    self.assertLessEqual(tb.minimumSizeHint().width(), 1240, f"TopBar minW overflow on {code}")

                # Zero-destruction in-place identity check
                cid_central = id(win.centralWidget())
                cid_compare = id(win.tab_compare)
                cid_player = id(win.player_bar)

                win.tab_compare.source_card.set_file(str(src_wav))
                win.tab_compare.vc_list.add_paths([str(vc_wav)])

                # Animate = True executes _ModeTransitionVeil cleanly and restores settled state
                win.set_ui_mode("guided", animate=True)
                self.assertTrue(win._transition_veil.isVisible())
                deadline = time.monotonic() + 1.5
                while win._mode_switching and time.monotonic() < deadline:
                    app.processEvents()
                    time.sleep(0.01)
                app.processEvents()

                self.assertFalse(win._mode_switching)
                self.assertFalse(win._transition_veil.isVisible())
                self.assertEqual(win._ui_mode, "guided")
                self.assertEqual(id(win.centralWidget()), cid_central)
                self.assertEqual(id(win.tab_compare), cid_compare)
                self.assertEqual(id(win.player_bar), cid_player)
                self.assertEqual(Path(win.wf_import.single_source.file_path).resolve(), src_wav.resolve())

                # Switch back to Pro in-place
                win.set_ui_mode("pro", animate=False)
                app.processEvents()
                self.assertEqual(win._ui_mode, "pro")
                self.assertEqual(id(win.centralWidget()), cid_central)
                self.assertEqual(id(win.tab_compare), cid_compare)
                self.assertEqual(id(win.player_bar), cid_player)
                win.close()
        set_ui_language("auto")

    def test_v0550_package_c_full_parity_2d_blind_checkpoint_mel_and_s8_corpus(self) -> None:
        """v0.55.0: Verify Package A + B features (VoIP loss presets, DSP parity, 9-col Batch+Sig tab, Excel/Checkpoint, 2D MUSHRA, 16kHz A-B Mel, S1-S8 CLI & wire_baseline_ms)."""
        import copy
        import subprocess
        import sys
        from unittest import mock

        import openpyxl
        import soundfile as sf
        from PySide6.QtWidgets import QApplication

        from vc_eval.batch_analytics import (
            BatchCheckpointStore,
            build_batch_analytics,
            compute_batch_config_sig,
            export_batch_analytics_files,
            export_batch_excel_workbook,
        )
        from vc_eval.blind_web import analyze_mushra_web_results, export_mushra_web_pack
        from vc_eval.gui.debug_charts import SpectrogramCompareWidget
        from vc_eval.gui.tab_batch import BatchTab
        from vc_eval.gui.tab_blind import BlindCalibrationTab
        from vc_eval.gui.tab_compare import CompareTab
        from vc_eval.gui.tab_wizard import LoopbackCaptureWorker, TestWizardTab
        from vc_eval.gui.workflow_pages import WorkflowImportPage
        from vc_eval.html_report import build_interactive_html_report
        from vc_eval.i18n import TRANSLATIONS, get_ui_language, localize_diagnostic, set_ui_language
        from vc_eval.mushra import build_mushra_trial, mushra_to_votes_and_mos
        from vc_eval.report import build_markdown_report
        from vc_eval.scoring import SampleEvalResult, compute_scores

        # 1. Config singing sub-weights cleanup & sum parity
        ssw = self.cfg.get("sub_weights_singing") or {}
        self.assertEqual(float(ssw.get("g1_audiobox", -1)), 0.0)
        self.assertEqual(float(ssw.get("g4_wavlm_sv", -1)), 0.0)
        self.assertAlmostEqual(
            sum(float(ssw[k]) for k in ("g1_singmos", "g1_scoreq", "g1_utmos", "g1_distillmos")),
            1.0,
            places=4,
        )
        self.assertAlmostEqual(
            sum(float(ssw[k]) for k in ("g4_sing_pitch", "g4_redimnet2", "g4_campp", "g4_prosody", "g4_emotion")),
            1.0,
            places=4,
        )

        # 2. 4-language parity on all v0.55.0 keys + chunk_pumping localization
        v0530_keys = (
            "cmp.voip_discord32_loss5",
            "cmp.voip_game24_loss10",
            "diag.meta_pumping",
            "diag.meta_cpps",
            "batch.sum_hdrs_v3",
            "batch.tab_sig",
            "batch.sig_hdrs",
            "batch.btn_open_wb",
            "batch.btn_resume",
            "wiz.s2_wire_lbl",
            "blind.chk_mid_anchor",
            "blind.mushra_2d_btn",
            "blind.mushra_axis_nat",
            "blind.mushra_axis_timbre",
            "blind.reliability_card",
            "mel.chk_residual",
            "mel.fmax_16k",
            "mel.diff_title",
        )
        for lc in ("en", "zh", "ja", "ko"):
            for k in v0530_keys:
                self.assertIn(k, TRANSLATIONS[lc], f"Missing {k} in lang={lc}")
                self.assertTrue(str(TRANSLATIONS[lc][k]).strip())

        prev_ui = get_ui_language()
        try:
            # 3. chunk_pumping_index & cpps_db -> diagnostics, localization, CompareTab HTML, MD & HTML reports
            r_pump = SampleEvalResult(
                name="ProdA/S1_clip01.wav",
                path="a1.wav",
                group="ProdA",
                dsp={
                    "duration_sec": 3.0,
                    "orig_sr": 48000,
                    "rms_db": -18.0,
                    "chunk_pumping_index": 34.5,
                    "cpps_db": 11.8,
                    "metallic_harshness_index": 12.0,
                },
                raw_metrics={"utmosv2_mos": 4.0, "nisqa_mos": 4.0, "dns_ovr": 4.0, "dns_sig": 4.2, "dns_bak": 4.2},
            )
            compute_scores(r_pump, self.cfg)
            self.assertTrue(any("泵浦指数" in d for d in r_pump.diagnostics))
            set_ui_language("en")
            en_diag = localize_diagnostic(next(d for d in r_pump.diagnostics if "泵浦指数" in d))
            self.assertIn("Chunk Pumping", en_diag)
            self.assertFalse(any("\u4e00" <= ch <= "\u9fff" for ch in en_diag))

            batch_res_list = [r_pump]
            for ci in range(2, 6):
                ra = SampleEvalResult(
                    name=f"ProdA/S1_clip0{ci}.wav",
                    path=f"a{ci}.wav",
                    group="ProdA",
                    dsp={"duration_sec": 3.0, "orig_sr": 48000, "rms_db": -18.0, "chunk_pumping_index": 29.0, "cpps_db": 12.1},
                    raw_metrics={"utmosv2_mos": 3.9, "nisqa_mos": 3.9, "dns_ovr": 3.9, "dns_sig": 4.1, "dns_bak": 4.1},
                )
                compute_scores(ra, self.cfg)
                batch_res_list.append(ra)
            for ci in range(1, 6):
                rb = SampleEvalResult(
                    name=f"ProdB/S1_clip0{ci}.wav",
                    path=f"b{ci}.wav",
                    group="ProdB",
                    dsp={"duration_sec": 3.0, "orig_sr": 48000, "rms_db": -18.0, "chunk_pumping_index": 5.0, "cpps_db": 14.2},
                    raw_metrics={"utmosv2_mos": 4.25, "nisqa_mos": 4.25, "dns_ovr": 4.25, "dns_sig": 4.45, "dns_bak": 4.45},
                )
                compute_scores(rb, self.cfg)
                batch_res_list.append(rb)
            r_b = batch_res_list[5]

            analytics = build_batch_analytics(batch_res_list)
            self.assertEqual(len(analytics["pairwise_significance"]), 1)
            self.assertEqual(analytics["pairwise_significance"][0]["n_paired"], 5)
            self.assertTrue(analytics["pairwise_significance"][0]["underpowered_n_lt_6"])

            md_txt = build_markdown_report(batch_res_list, self.cfg, batch_analytics=analytics)
            html_txt = build_interactive_html_report(batch_res_list, self.cfg, batch_analytics=analytics, embed_audio=False)
            self.assertIn("ChunkPump=34.5", md_txt)
            self.assertIn("CPPS=11.8 dB", md_txt)
            self.assertIn("Holm p_adj", md_txt)
            self.assertIn("Low Power (N<6)", md_txt)
            self.assertIn("De-ID (G1/G2)", md_txt)
            self.assertIn("Holm p_adj", html_txt)
            self.assertIn("Low Power (N&lt;6)", html_txt)
            self.assertIn("De-ID Gate", html_txt)

            # 4. BatchCheckpointStore + 5-Sheet Excel Workbook
            with tempfile.TemporaryDirectory() as tmp:
                tmp_p = Path(tmp)
                ckpt_file = tmp_p / "batch_ckpt.jsonl"
                sig = compute_batch_config_sig(self.cfg, {"utmos": True})
                store = BatchCheckpointStore(ckpt_file, config_sig=sig)
                items_ck = [
                    {"path": str(tmp_p / "a1.wav"), "name": "ProdA/a1.wav", "group": "ProdA"},
                    {"path": str(tmp_p / "b1.wav"), "name": "ProdB/b1.wav", "group": "ProdB"},
                ]
                store.record_ok(f"ProdA::{str((tmp_p / 'a1.wav').resolve())}", r_pump)
                store.record_error(f"ProdB::{str((tmp_p / 'b1.wav').resolve())}", "simulated error")

                store_reloaded = BatchCheckpointStore(ckpt_file, config_sig=sig)
                done_res, pending = store_reloaded.split_pending(items_ck, retry_failed=True)
                self.assertEqual(len(done_res), 1)
                self.assertEqual(done_res[0].name, "ProdA/S1_clip01.wav")
                self.assertEqual(len(pending), 1)
                self.assertEqual(pending[0]["group"], "ProdB")

                # Different config signature must invalidate stale records cleanly
                store_diff = BatchCheckpointStore(ckpt_file, config_sig="different_sig_123")
                done2, pending2 = store_diff.split_pending(items_ck)
                self.assertEqual(len(done2), 0)
                self.assertEqual(len(pending2), 2)

                wb_path = export_batch_excel_workbook(analytics, [r_pump, r_b], tmp_p / "exec.xlsx")
                self.assertTrue(Path(wb_path).is_file())
                wb = openpyxl.load_workbook(wb_path)
                self.assertEqual(
                    set(wb.sheetnames),
                    {"System_Summary", "Slice_Matrix", "Pairwise_Significance", "S8_Anti_Hallucination", "Clip_Details"},
                )
                wb.close()
                an_files = export_batch_analytics_files(analytics, tmp_p, prefix="t0530", results=[r_pump, r_b])
                self.assertTrue(Path(an_files["workbook_xlsx"]).is_file())

                # 5. Orthogonal 2D MUSHRA backend + HTML5 Web export + Mid-Anchor
                sr = 48000
                t = np.linspace(0, 1.0, sr, endpoint=False, dtype=np.float32)
                w_src = (0.25 * np.sin(2.0 * np.pi * 220.0 * t)).astype(np.float32)
                w_a = (0.25 * np.sin(2.0 * np.pi * 280.0 * t) + 0.04 * np.sin(2.0 * np.pi * 9500.0 * t)).astype(np.float32)
                w_b = (0.25 * np.sin(2.0 * np.pi * 260.0 * t)).astype(np.float32)
                d_src, d_sys_a, d_sys_b = tmp_p / "source", tmp_p / "SysA", tmp_p / "SysB"
                for d_i in (d_src, d_sys_a, d_sys_b):
                    d_i.mkdir(parents=True, exist_ok=True)
                sf.write(str(d_src / "u01.wav"), w_src, sr, subtype="PCM_16")
                sf.write(str(d_sys_a / "u01.wav"), w_a, sr, subtype="PCM_16")
                sf.write(str(d_sys_b / "u01.wav"), w_b, sr, subtype="PCM_16")

                mt_mid = build_mushra_trial(
                    [(str(d_sys_a / "u01.wav"), "SysA"), (str(d_sys_b / "u01.wav"), "SysB")],
                    source_path=str(d_src / "u01.wav"),
                    work_dir=tmp_p / "anch",
                    seed=42,
                    trial_id="T2D",
                    include_mid_anchor=True,
                )
                self.assertEqual(len(mt_mid["stimuli"]), 5)  # SysA, SysB, HiddenRef, 3.5kHz, 7.0kHz
                self.assertTrue(any(s["system"] == "__ANCHOR_7000HZ__" for s in mt_mid["stimuli"]))

                sid_a = next(s["id"] for s in mt_mid["stimuli"] if s["system"] == "SysA")
                sid_b = next(s["id"] for s in mt_mid["stimuli"] if s["system"] == "SysB")
                sid_r = next(s["id"] for s in mt_mid["stimuli"] if s["system"] == "__HIDDEN_REF__")
                sid_35 = next(s["id"] for s in mt_mid["stimuli"] if s["system"] == "__ANCHOR_3500HZ__")
                sid_70 = next(s["id"] for s in mt_mid["stimuli"] if s["system"] == "__ANCHOR_7000HZ__")
                mt_mid["scores"] = {sid_a: 50.0, sid_b: 82.0, sid_r: 95.0, sid_35: 20.0, sid_70: 45.0}
                mt_mid["timbre_scores"] = {sid_a: 88.0, sid_b: 60.0, sid_r: 95.0, sid_35: 20.0, sid_70: 45.0}

                conv_2d = mushra_to_votes_and_mos([mt_mid])
                self.assertTrue(conv_2d["has_orthogonal_2d"])
                self.assertEqual(conv_2d["leaderboard"][0]["name"], "SysB")
                self.assertEqual(conv_2d["timbre_leaderboard"][0]["name"], "SysA")
                self.assertEqual(conv_2d["system_mos"]["SysA"]["timbre_bias_delta"], 38.0)

                web_dir = tmp_p / "web_2d"
                web_res = export_mushra_web_pack(
                    {"SysA": str(d_sys_a), "SysB": str(d_sys_b)},
                    out_dir=str(web_dir),
                    source_dir=str(d_src),
                    seed=42,
                    ui_lang="zh",
                    include_mid_anchor=True,
                    orthogonal_2d=True,
                )
                web_html = Path(web_res["html_path"]).read_text(encoding="utf-8")
                self.assertIn("timbreAnswers", web_html)
                self.assertIn('"orthogonal_2d": true', web_html)
                key_obj = json.loads(Path(web_res["key_path"]).read_text(encoding="utf-8"))
                self.assertTrue(any(s["system"] == "__ANCHOR_7000HZ__" for s in key_obj["trials"][0]["stimuli"]))

                sub_file = tmp_p / "rater1.json"
                w_stims = key_obj["trials"][0]["stimuli"]
                ws_a = next(s["id"] for s in w_stims if s["system"] == "SysA")
                ws_b = next(s["id"] for s in w_stims if s["system"] == "SysB")
                ws_r = next(s["id"] for s in w_stims if s["system"] == "__HIDDEN_REF__")
                ws_35 = next(s["id"] for s in w_stims if s["system"] == "__ANCHOR_3500HZ__")
                ws_70 = next(s["id"] for s in w_stims if s["system"] == "__ANCHOR_7000HZ__")
                sub_file.write_text(
                    json.dumps({
                        "rating_style": "slider100",
                        "orthogonal_2d": True,
                        "ratings": [{
                            "trial_id": "M01",
                            "scores": {ws_a: 45, ws_b: 84, ws_r: 96, ws_35: 18, ws_70: 50},
                            "timbre_scores": {ws_a: 86, ws_b: 58, ws_r: 96, ws_35: 18, ws_70: 50},
                        }],
                    }),
                    encoding="utf-8",
                )
                ana_2d = analyze_mushra_web_results(web_res["key_path"], [str(sub_file)], out_dir=str(tmp_p / "web_ana"))
                self.assertTrue(ana_2d["has_orthogonal_2d"])
                self.assertEqual(ana_2d["timbre_leaderboard"][0]["name"], "SysA")

                # 6. CLI `build_gaming_corpus.py --mode extended` (S1..S8) & --conditions
                ext_out = tmp_p / "ext_corpus"
                proc_cli = subprocess.run(
                    [
                        sys.executable,
                        str(ROOT / "scripts" / "tools" / "build_gaming_corpus.py"),
                        "build",
                        "--input",
                        str(d_src),
                        "--out",
                        str(ext_out),
                        "--lang",
                        "zh",
                        "--mode",
                        "extended",
                    ],
                    capture_output=True,
                    text=True,
                    check=True,
                )
                for sub_dir in (
                    "S1_clean",
                    "S2_keyboard",
                    "S3_shout",
                    "S4_fast",
                    "S5_whisper_breath",
                    "S6_bgm_bleed",
                    "S7_vocalization_burst",
                    "S8_noise_only",
                ):
                    self.assertTrue((ext_out / sub_dir).is_dir(), f"Missing {sub_dir} in extended corpus")
                self.assertIn("S8_noise_only", proc_cli.stdout)

                # 7. GUI Widgets: VoIP loss options, Spectrogram 16kHz + A-B + click seek, BatchTab 9-col + Tab4, BlindTab 2D + AC2, WizardTab wire_baseline
                app = QApplication.instance() or QApplication([])
                set_ui_language("zh")

                cmp_tab = CompareTab(copy.deepcopy(self.cfg))
                self.assertGreaterEqual(cmp_tab.cmb_voip_profile.findData("discord_32k_loss5"), 0)
                self.assertGreaterEqual(cmp_tab.cmb_voip_profile.findData("game_voip_24k_loss10"), 0)

                wf_imp = WorkflowImportPage(lambda: cmp_tab, lambda: None)
                self.assertGreaterEqual(wf_imp.cmb_voip.findData("discord_32k_loss5"), 0)
                self.assertGreaterEqual(wf_imp.cmb_voip.findData("game_voip_24k_loss10"), 0)

                spec = SpectrogramCompareWidget()
                self.assertEqual(spec.cmb_fmax.currentData(), 16000)
                self.assertTrue(spec.chk_residual.isChecked())
                r_sa = SampleEvalResult(name="SysA", path=str(d_sys_a / "u01.wav"))
                r_sb = SampleEvalResult(name="SysB", path=str(d_sys_b / "u01.wav"))
                spec.set_results([r_sa, r_sb])
                self.assertEqual(len(spec.fig.axes), 3)  # A, B, and A-B Residual
                seeks = []
                spec.seek_play_requested.connect(lambda p, n, sec: seeks.append((p, n, sec)))
                ev_click = mock.MagicMock(button=1, xdata=0.42, inaxes=spec.fig.axes[0])
                spec._on_canvas_click(ev_click)
                self.assertEqual(len(seeks), 1)
                self.assertAlmostEqual(seeks[0][2], 0.42, places=3)

                bt = BatchTab(copy.deepcopy(self.cfg), lambda: {"utmos": True}, lambda: self.cfg["weights"])
                self.assertGreaterEqual(bt.cmb_voip.findData("discord_32k_loss5"), 0)
                self.assertEqual(bt.tbl_sum.columnCount(), 9)
                self.assertEqual(bt.res_tabs.count(), 5)
                bt._populate_sig_tab(analytics)
                self.assertEqual(bt.tbl_sig.rowCount(), 1)

                bl = BlindCalibrationTab(
                    copy.deepcopy(self.cfg),
                    lambda: [(str(d_sys_a / "u01.wav"), "SysA"), (str(d_sys_b / "u01.wav"), "SysB")],
                    lambda: {"utmos": True},
                )
                bl.chk_mid_anchor.setChecked(True)
                bl._init_mushra_trials([mt_mid])
                bl.set_mushra_orthogonal_2d(True)
                bl.set_reliability_stats({"gwet_ac2": 0.785, "krippendorff_alpha": 0.761, "raters": 4})
                bl.eval_cache = {
                    str((d_sys_a / "u01.wav").resolve()): {
                        "name": "SysA",
                        "path": str((d_sys_a / "u01.wav").resolve()),
                        "total_score": 3.8,
                        "dim_naturalness": 3.9,
                        "dim_acoustic": 3.7,
                        "dim_intelligibility": 3.8,
                        "dim_stability": 3.8,
                        "eng_utmos": 3.8,
                    },
                    str((d_sys_b / "u01.wav").resolve()): {
                        "name": "SysB",
                        "path": str((d_sys_b / "u01.wav").resolve()),
                        "total_score": 4.2,
                        "dim_naturalness": 4.3,
                        "dim_acoustic": 4.1,
                        "dim_intelligibility": 4.2,
                        "dim_stability": 4.2,
                        "eng_utmos": 4.3,
                    },
                }
                bl._finish_calibration()
                cal_html = bl.txt_cal.toHtml()
                self.assertIn("0.785", cal_html)
                self.assertIn("0.761", cal_html)
                self.assertIn("SysA", cal_html)

                wiz = TestWizardTab(copy.deepcopy(self.cfg))
                self.assertEqual(wiz.spn_wire_baseline.value(), 0.0)
                wiz.spn_wire_baseline.setValue(14.5)
                cap_w = LoopbackCaptureWorker(d_src, 0, [("SysA", 1, tmp_p / "cap")], None, wire_baseline_ms=14.5)
                self.assertEqual(cap_w.wire_baseline_ms, 14.5)
                bl.cleanup()
        finally:
            set_ui_language(prev_ui)

    def test_v0560_studio_design_system_shell_and_hero(self) -> None:
        """v0.56.0: Swiss Acoustic Gallery tokens, Unified StudioPageHeader, Compare Hero Seal & zero vc_list void."""
        import copy
        from unittest import mock

        import soundfile as sf
        from PySide6.QtWidgets import QApplication, QFrame

        import gui_app as gui_mod
        from vc_eval.gui.shell import AcousticScoreSeal, StudioPageHeader, make_studio_icon
        from vc_eval.gui.styles import THEME_TOKENS, apply_app_theme, build_app_qss, get_theme_tokens
        from vc_eval.gui.tab_compare import CompareTab
        from vc_eval.i18n import get_ui_language, set_ui_language

        # 1. Dual-theme semantic token engine
        self.assertIn("light", THEME_TOKENS)
        self.assertIn("dark", THEME_TOKENS)
        for theme in ("light", "dark"):
            tok = get_theme_tokens(theme)
            self.assertIn("canvas", tok)
            self.assertIn("accent", tok)
            qss = build_app_qss(theme)
            self.assertNotIn("{{", qss)
            self.assertNotIn("__CHEVRON_", qss)
            for sel in ("StudioPageHeader", "HeroKpiCard", "EmptyStageCard", 'QTableWidget[frameless="true"]'):
                self.assertIn(sel, qss)

        app = QApplication.instance() or QApplication([])
        apply_app_theme(app, "light")

        # 2. Shell widgets & crisp studio vector icons
        hdr = StudioPageHeader("Studio Title", "Subtitle")
        self.assertEqual(hdr.objectName(), "StudioPageHeader")
        seal = AcousticScoreSeal(size=46)
        seal.set_grade("S")
        self.assertEqual(seal.grade, "S")
        for kind in ("pro", "guided", "weights", "waveform", "history", "models", "mic", "sun", "moon", "play", "pause", "stop", "ab", "certificate", "brand"):
            self.assertFalse(make_studio_icon(kind).isNull(), f"Icon {kind} should be non-null")
        hdr.close()
        seal.close()

        # 2b. Surface purity QSS rule (transparent QWidget + pageRoot canvas)
        from vc_eval.gui.battle_card import render_comparison_card_pixmap
        from vc_eval.gui.session import load_user_theme_pref, save_user_theme_pref
        from vc_eval.gui.styles import get_current_theme

        self.assertIn("QWidget {\n    background-color: transparent;", build_app_qss("light"))
        self.assertIn('QWidget[pageRoot="true"]', build_app_qss("dark"))

        prev_ui = get_ui_language()
        try:
            with tempfile.TemporaryDirectory() as tmp_d:
                td = Path(tmp_d)
                sr = 16000
                sig = (0.2 * np.sin(2.0 * np.pi * 220.0 * np.linspace(0, 0.3, int(sr * 0.3)))).astype(np.float32)
                src_p = td / "src.wav"
                c1_p = td / "cand1.wav"
                c2_p = td / "cand2.wav"
                sf.write(str(src_p), sig, sr)
                sf.write(str(c1_p), sig * 0.9, sr)
                sf.write(str(c2_p), sig * 0.7, sr)

                set_ui_language("zh")
                tab = CompareTab(copy.deepcopy(self.cfg))
                tab.resize(1280, 720)
                tab.show()
                app.processEvents()

                # Idle empty stage & hidden empty vc_list table
                self.assertEqual(tab.ov_state_stack.currentIndex(), 0)
                self.assertFalse(tab.hero_seal.isVisible())
                self.assertFalse(tab.vc_list.table.isVisible())

                # Adding 2 samples tightly fits vc_list table (no 140px white void)
                tab.vc_list.add_paths([str(c1_p), str(c2_p)])
                app.processEvents()
                self.assertTrue(tab.vc_list.table.isVisible())
                self.assertLessEqual(tab.vc_list.table.height(), 125)

                # Rendering results switches to Hero Seal + Monospace Hero Score + Splitter
                from vc_eval.scoring import compute_scores

                r0 = _make_sample("Source", 4.4, 0.0, is_source=True)
                r1 = _make_sample("Cand1", 4.35, 0.0)
                r2 = _make_sample("Cand2", 3.10, 0.12)
                for _rx in (r0, r1, r2):
                    compute_scores(_rx, self.cfg)
                tab.results = [r0, r1, r2]
                tab._render_results()
                app.processEvents()
                self.assertEqual(tab.ov_state_stack.currentIndex(), 1)
                self.assertTrue(tab.hero_seal.isVisible())
                self.assertTrue(tab.lbl_hero_score.isVisible())
                self.assertGreater(float(tab.lbl_hero_score.text()), 0.0)

                # _kpi_bar hides cleanly when LiveEvalStage takes focus & restores at index 0
                tab.right_stack.setCurrentIndex(1)
                app.processEvents()
                self.assertFalse(tab._kpi_bar.isVisible())
                tab.right_stack.setCurrentIndex(0)
                app.processEvents()
                self.assertTrue(tab._kpi_bar.isVisible())

                # Dual-theme Laboratory Acoustic Certificates
                for th_c in ("light", "dark"):
                    pm_cert = render_comparison_card_pixmap([r0, r1, r2], self.cfg, weight_pill_text="Default 30/30/20/20", theme=th_c)
                    self.assertFalse(pm_cert.isNull())
                    self.assertGreater(pm_cert.height(), 360)
                tab.close()

                # Theme preference persistence
                pref_file = td / ".user_prefs.json"
                save_user_theme_pref(pref_file, "dark")
                self.assertEqual(load_user_theme_pref(pref_file), "dark")
                save_user_theme_pref(pref_file, "light")
                self.assertEqual(load_user_theme_pref(pref_file), "light")

                # MainWindow TopBar, Theme Toggle, Studio Transport Deck & Unified Page Headers across 4 languages
                cfg_win = copy.deepcopy(self.cfg)
                cfg_win.setdefault("runtime", {})["ui_language"] = "zh"
                with mock.patch.object(gui_mod, "save_user_ui_mode_pref"), mock.patch.object(gui_mod, "save_user_ui_language_pref"), mock.patch.object(gui_mod, "save_user_theme_pref"):
                    win = gui_mod.VCEvalMainWindow(cfg_win, ui_theme="light")
                    win.resize(1280, 720)
                    win.show()
                    app.processEvents()
                    for p_idx in (1, 2, 3, 4, 5):
                        win._switch_page(p_idx)
                        app.processEvents()
                        page_w = win._loaded_tabs[p_idx]
                        self.assertIsNotNone(getattr(page_w, "page_header", None), f"Missing StudioPageHeader on page {p_idx}")
                    self.assertTrue(hasattr(win, "btn_theme_toggle"))
                    self.assertTrue(all(bool(b.property("navTab")) for b in win._pro_nav_btns))
                    # Instant Dark <-> Light theme switching
                    win.set_ui_theme("dark", save_pref=False)
                    app.processEvents()
                    self.assertEqual(get_current_theme(), "dark")
                    win.set_ui_theme("light", save_pref=False)
                    app.processEvents()
                    self.assertEqual(get_current_theme(), "light")
                    # Studio Transport Deck waveform scrub compatibility & A/B pair
                    win.player_bar.slider.setRange(0, 5000)
                    win.player_bar.slider.setValue(1250)
                    self.assertEqual(win.player_bar.slider.value(), 1250)
                    self.assertFalse(win.player_bar.slider.isSliderDown())
                    win.player_bar.set_ab_pair(str(src_p), "Source", str(c1_p), "Cand1")
                    self.assertTrue(win.player_bar.btn_ab_toggle.isEnabled())

                    tb = win.findChild(QFrame, "TopBar")
                    for code in ("en", "ja", "ko", "zh"):
                        li = win.cmb_ui_lang.findData(code)
                        win.cmb_ui_lang.setCurrentIndex(li)
                        app.processEvents()
                        self.assertLessEqual(tb.minimumSizeHint().width(), 1240, f"TopBar minW overflow on {code}: {tb.minimumSizeHint().width()}")
                    win.close()
                    win.deleteLater()
                    app.processEvents()
        finally:
            set_ui_language(prev_ui)

    def test_v0600_macos_unified_memory_and_onnx_guard(self) -> None:
        """Verify macOS Apple Silicon Unified Memory guards: CoreML opt-out on dynamic shapes, serialized MPS stages & RSS logging."""
        import copy
        from unittest import mock

        from vc_eval.accelerator import PRECISION_FAST, create_onnx_session, get_onnx_providers
        from vc_eval.engine import SerialMultiEngineEvaluator
        from vc_eval.net_env import get_optimal_inference_profile
        from vc_eval.runtime_cache import get_resident_budget

        # 1. allow_coreml=False skips CoreMLExecutionProvider for heavy dynamic-shape ONNX models on darwin
        with mock.patch(
            "vc_eval.accelerator.detect_accelerators",
            return_value={
                "ort_providers": ["CoreMLExecutionProvider", "CPUExecutionProvider"],
                "ov_devices": [],
                "cuda_available": False,
            },
        ), mock.patch("vc_eval.accelerator.sys.platform", "darwin"):
            p_default = get_onnx_providers(prefer_accelerator=True, precision_mode=PRECISION_FAST)
            self.assertEqual(p_default[0][0], "CoreMLExecutionProvider")
            p_no_coreml = get_onnx_providers(prefer_accelerator=True, precision_mode=PRECISION_FAST, allow_coreml=False)
            self.assertEqual(p_no_coreml, ["CPUExecutionProvider"])

            # create_onnx_session must NOT disable enable_mem_pattern on macOS/CPU (only DirectML needs it)
            captured_opts = []

            class _FakeSess:
                def get_providers(self):
                    return ["CPUExecutionProvider"]

            def _fake_ort_sess(mpath, sess_options=None, providers=None):
                captured_opts.append(sess_options)
                return _FakeSess()

            with mock.patch("onnxruntime.InferenceSession", side_effect=_fake_ort_sess):
                create_onnx_session("dummy.onnx", prefer_accelerator=True, precision_mode=PRECISION_FAST, allow_coreml=True)
            self.assertEqual(len(captured_opts), 1)
            self.assertTrue(captured_opts[0].enable_mem_pattern)

        # 2. DirectML still disables enable_mem_pattern safely
        with mock.patch(
            "vc_eval.accelerator.detect_accelerators",
            return_value={
                "ort_providers": ["DmlExecutionProvider", "CPUExecutionProvider"],
                "ov_devices": [],
                "cuda_available": False,
            },
        ), mock.patch("vc_eval.accelerator.sys.platform", "win32"):
            dml_opts = []

            class _FakeDmlSess:
                def get_providers(self):
                    return ["DmlExecutionProvider"]

            with mock.patch("onnxruntime.InferenceSession", side_effect=lambda m, sess_options=None, providers=None: dml_opts.append(sess_options) or _FakeDmlSess()):
                create_onnx_session("dummy.onnx", prefer_accelerator=True, precision_mode=PRECISION_FAST)
            self.assertEqual(len(dml_opts), 1)
            self.assertFalse(dml_opts[0].enable_mem_pattern)

        # 3. 24GB macOS Unified Memory budget prevents host-RAM standby hoarding & caps resident models
        b24 = get_resident_budget("auto", vram_gb=0.0, mps_available=True, ram_gb=24.0)
        self.assertTrue(b24.get("unified_mps"))
        self.assertEqual(b24["max_ram_offload_mb"], 0)
        self.assertEqual(b24["max_ram_offload_models"], 0)
        self.assertEqual(b24["max_gpu_models"], 2)
        self.assertEqual(b24["max_gpu_mb"], 2400)
        prof_mps = get_optimal_inference_profile("mps")
        self.assertLessEqual(prof_mps["utmos_batch_size"], 4)
        self.assertLessEqual(prof_mps["hf_batch_size"], 4)

        # 4. SerialMultiEngineEvaluator serializes MPS plugins (parallel=False) & records stage RSS telemetry
        with tempfile.TemporaryDirectory() as td:
            wav_p = Path(td) / "clip.wav"
            t_arr = np.linspace(0, 2.0, 32000, dtype=np.float32)
            sf.write(str(wav_p), 0.15 * np.sin(2.0 * np.pi * 220.0 * t_arr), 16000)

            cfg_m = copy.deepcopy(self.cfg)
            cfg_m.setdefault("runtime", {})["device"] = "mps"
            cfg_m["runtime"]["parallel_cpu_gpu"] = True
            cfg_m["runtime"]["enable_eval_cache"] = False
            from vc_eval.engines import get_engine_catalog

            ev = SerialMultiEngineEvaluator(
                cfg_m,
                selected_engines={row[0]: (row[0] == "sing_pitch") for row in get_engine_catalog()},
                language="zh",
            )
            events = []
            with mock.patch("vc_eval.engine._release_device_memory") as rel_mock:
                res = ev.evaluate_items(
                    [{"path": str(wav_p), "name": "clip", "group": "clip", "ref_text": None, "hotwords": None, "source_path": None, "target_path": None, "is_source": False}],
                    event_cb=events.append,
                )
            run_start_ev = next((e for e in events if e.get("type") == "run_start"), {})
            self.assertFalse(run_start_ev.get("parallel", True))
            self.assertGreaterEqual(rel_mock.call_count, 1)
            self.assertIn("eval_stage_rss_mb", res[0].dsp)
            self.assertIn("sing_pitch", res[0].dsp["eval_stage_rss_mb"])

        # 5. SQUIM long-audio window cap keeps <=6 chunks deterministically
        import torch
        from vc_eval.metrics_squim import SQUIMMetric

        with mock.patch("torchaudio.pipelines.SQUIM_OBJECTIVE.get_model") as mock_get_m:
            fake_mod = mock.MagicMock()
            fake_mod.eval.return_value = fake_mod
            fake_mod.side_effect = lambda tensor: (torch.tensor([0.92]), torch.tensor([3.85]), torch.tensor([18.4]))
            mock_get_m.return_value = fake_mod
            sq = SQUIMMetric(device="cpu")
            long_wav = 0.12 * np.sin(2.0 * np.pi * 240.0 * np.arange(45 * 16000, dtype=np.float32) / 16000.0)
            out_sq = sq.evaluate(long_wav)
            self.assertLessEqual(fake_mod.call_count, 6)
            self.assertGreaterEqual(out_sq["squim_pesq"], 3.5)

    def test_v0630_cloud_indigo_theme_unified_sidebar_and_4_components(self) -> None:
        """v0.72.0: Kettu Workbench Light default + Pure Charcoal Dark, floating sheet, 4 components & Web SPA sync."""
        import copy
        from unittest import mock

        from PySide6.QtWidgets import QApplication, QWidget

        import gui_app as gui_mod
        from vc_eval.gui.styles import THEME_TOKENS
        from vc_eval.gui.tab_batch import BatchTab

        # 1. Theme token contract: Kettu Workbench (Light) & Pure Charcoal Obsidian (Dark)
        light = THEME_TOKENS["light"]
        dark = THEME_TOKENS["dark"]
        self.assertEqual(light["canvas"], "#F0F0F2")
        self.assertEqual(light["surface"], "#FFFFFF")
        self.assertEqual(light["surface_alt"], "#F4F4F5")
        self.assertEqual(light["primary_bg"], "#18181B")
        self.assertEqual(light["accent"], "#F2581B")
        self.assertEqual(light["blue_soft"], "#EFF6FF")
        self.assertEqual(dark["canvas"], "#0E0E10")
        self.assertEqual(dark["surface"], "#161618")
        self.assertEqual(dark["card"], "#1D1D20")
        self.assertEqual(dark["raised"], "#2A2A2D")
        self.assertEqual(dark["primary_bg"], "#F4F4F5")
        self.assertEqual(dark["primary_fg"], "#141416")
        self.assertEqual(dark["accent"], "#F2581B")
        self.assertNotEqual(dark["canvas"], "#0B0E17")

        # 2. Desktop UI: Unified left sidebar + FloatingWorkspaceSheet + C1/C2/C4 widgets
        app = QApplication.instance() or QApplication([])
        cfg_win = copy.deepcopy(self.cfg)
        cfg_win.setdefault("runtime", {})["ui_language"] = "zh"
        with (
            mock.patch.object(gui_mod, "save_user_ui_mode_pref", lambda *a, **kw: None),
            mock.patch.object(gui_mod, "save_user_theme_pref", lambda *a, **kw: None),
            mock.patch.object(gui_mod, "save_user_ui_language_pref", lambda *a, **kw: None),
        ):
            win = gui_mod.VCEvalMainWindow(cfg_win)
            try:
                self.assertEqual(win._ui_theme, "light")
                self.assertIsNotNone(win.findChild(QWidget, "FloatingWorkspaceSheet"))
                win.set_ui_theme("dark", save_pref=False)
                app.processEvents()
                win.set_ui_theme("light", save_pref=False)
                win.resize(1280, 720)
                win.show()
                app.processEvents()

                # Unified sidebar active in Pro mode AND Guided mode
                self.assertEqual(win._ui_mode, "pro")
                self.assertTrue(win.nav_sidebar.isVisible())
                self.assertFalse(win._pro_nav_wrap.isVisible())
                win.set_ui_mode("guided", animate=False)
                app.processEvents()
                self.assertEqual(win._ui_mode, "guided")
                self.assertTrue(win.nav_sidebar.isVisible())
                win.set_ui_mode("pro", animate=False)
                app.processEvents()

                # C1: LiveEvalStageWidget has TriMetricDeck
                stage_w = getattr(win.tab_compare, "eval_stage", None)
                self.assertIsNotNone(stage_w)
                self.assertIsNotNone(getattr(stage_w, "tri_deck", None))
                self.assertEqual(stage_w.tri_deck.objectName(), "TriMetricDeck")

                # C2: BatchTab has MergedKpiCard + non-truncating unified column widths
                batch_tab = win.findChild(BatchTab)
                self.assertIsNotNone(batch_tab)
                self.assertIsNotNone(getattr(batch_tab, "batch_kpi_card", None))
                self.assertEqual(batch_tab.batch_kpi_card.objectName(), "MergedKpiCard")
                batch_tab.tbl_sum.setColumnCount(9)
                batch_tab._apply_sum_table_column_widths(has_mixed_dom=False, has_src_base=False)
                for col_i in (3, 4, 5, 6):
                    self.assertGreaterEqual(batch_tab.tbl_sum.columnWidth(col_i), 70)
                self.assertGreaterEqual(batch_tab.tbl_sum.columnWidth(7), 84)
                batch_tab.tbl_sum.setColumnCount(12)
                batch_tab._apply_sum_table_column_widths(has_mixed_dom=True, has_src_base=True)
                self.assertGreaterEqual(batch_tab.tbl_sum.columnWidth(9), 84)
                self.assertGreaterEqual(batch_tab.tbl_sum.columnWidth(11), 108)

                # C4: AppUpdateDialog uses StepListCard
                dlg = gui_mod.AppUpdateDialog(
                    parent=win,
                    release_info={
                        "current_version": "0.72.0",
                        "latest_version": "0.72.1",
                        "notes": "Kettu verification",
                    },
                    auto_check=False,
                )
                try:
                    self.assertIsNotNone(dlg.findChild(QWidget, "StepListCard"))
                finally:
                    dlg.close()
                    dlg.deleteLater()
            finally:
                win.close()
                win.deleteLater()
                app.processEvents()

        # 3. Web Studio SPA, Workbench & Listening Pack sync assertions
        web_dir = ROOT / "vc_eval" / "web" / "static"
        idx_html = (web_dir / "index.html").read_text(encoding="utf-8")
        css_txt = (web_dir / "styles.css").read_text(encoding="utf-8")
        js_txt = (web_dir / "app.js").read_text(encoding="utf-8")
        listen_html = (web_dir / "listening.html").read_text(encoding="utf-8")
        wb_css = (ROOT / "vc_eval" / "workbench" / "static" / "style.css").read_text(encoding="utf-8")
        self.assertIn('data-theme="light"', idx_html)
        import vc_eval as _vc_ver
        self.assertIn(f"v{_vc_ver.__version__}", idx_html)
        for cls in ("app-sidebar", "tri-metric-deck", "merged-kpi-card", "step-list-card"):
            self.assertIn(cls, idx_html)
        self.assertIn("#F2581B", css_txt)
        self.assertIn("#0E0E10", css_txt)
        self.assertIn("#F0F0F2", css_txt)
        self.assertIn('theme: "light"', js_txt)
        self.assertIn("Kettu Light", js_txt)
        self.assertNotIn("Cloud Indigo", js_txt)
        self.assertIn("#F2581B", listen_html)
        self.assertNotIn("#4B6BFB", listen_html)
        self.assertIn("#F2581B", wb_css)
        self.assertNotIn("#4B6BFB", wb_css)

        # 4. Cross-version batch checkpoint continuity (SCORING_VERSION stays 0.71.1)
        import tempfile
        from vc_eval.batch_analytics import BatchCheckpointStore, compute_batch_config_sig
        from vc_eval.scoring import SCORING_VERSION, SampleEvalResult

        self.assertEqual(SCORING_VERSION, "0.71.1")
        sig_cur = compute_batch_config_sig(self.cfg, {"utmos": True})
        with tempfile.TemporaryDirectory() as td:
            ckpt = Path(td) / "ckpt.jsonl"
            store = BatchCheckpointStore(ckpt, sig_cur)
            store.record_ok(
                "item_1",
                SampleEvalResult(name="clip1.wav", path=str(Path(td) / "clip1.wav"), total_score=4.2),
            )
            reloaded = BatchCheckpointStore(ckpt, sig_cur)
            self.assertEqual(len(reloaded.load_state()), 1)

    def test_v0660_intel_mac_compat_fallback(self) -> None:
        """v0.66.0: Intel Mac x86_64 CPU-only compatibility mode, pins, and automatic FunASR/Whisper fallback."""
        import copy
        from unittest import mock

        from PySide6.QtWidgets import QApplication
        import vc_eval.accelerator as accel
        from vc_eval.engine import SerialMultiEngineEvaluator
        from vc_eval.engines import get_default_engines_for_language
        from vc_eval.gui.tab_compare import CompareTab
        from vc_eval.i18n import get_ui_language, set_ui_language
        from vc_eval.model_updater import filter_core_sync_targets

        try:
            # 1. Architecture detection helper
            with mock.patch.object(accel.sys, "platform", "darwin"), mock.patch.object(
                accel.platform, "machine", return_value="x86_64"
            ):
                self.assertTrue(accel.is_intel_mac())
                self.assertFalse(accel.is_qwen3_asr_supported(force_refresh=True))
            with mock.patch.object(accel.sys, "platform", "darwin"), mock.patch.object(
                accel.platform, "machine", return_value="arm64"
            ):
                self.assertFalse(accel.is_intel_mac())
            with mock.patch.object(accel.sys, "platform", "win32"), mock.patch.object(
                accel.platform, "machine", return_value="AMD64"
            ):
                self.assertFalse(accel.is_intel_mac())

            # 2. Version threshold checks for Qwen3-ASR support
            with mock.patch.object(accel, "is_intel_mac", return_value=False):
                with mock.patch.object(accel.torch, "__version__", "2.2.2"), mock.patch.object(
                    accel.importlib.metadata, "version", return_value="5.27.0"
                ):
                    self.assertFalse(accel.is_qwen3_asr_supported(force_refresh=True))
                with mock.patch.object(accel.torch, "__version__", "2.6.0"), mock.patch.object(
                    accel.importlib.metadata, "version", return_value="4.49.0"
                ):
                    self.assertFalse(accel.is_qwen3_asr_supported(force_refresh=True))
                with mock.patch.object(accel.torch, "__version__", "2.6.0"), mock.patch.object(
                    accel.importlib.metadata, "version", return_value="5.27.0"
                ):
                    self.assertTrue(accel.is_qwen3_asr_supported(force_refresh=True))

            # 3. Mocked Intel Mac behavior across accelerator, engine defaults, EvaluationEngine, sync filter, and GUI
            with (
                mock.patch.object(accel.sys, "platform", "darwin"),
                mock.patch.object(accel.platform, "machine", return_value="x86_64"),
                mock.patch.object(accel.torch.cuda, "is_available", return_value=False),
            ):
                accel.is_qwen3_asr_supported(force_refresh=True)
                self.assertEqual(accel.resolve_torch_device("auto"), "cpu")
                self.assertEqual(accel.resolve_torch_device("mps"), "cpu")

                class _DummyOrt:
                    __version__ = "1.23.2"

                    @staticmethod
                    def get_available_providers():
                        return ["CoreMLExecutionProvider", "CPUExecutionProvider"]

                with mock.patch.dict(sys.modules, {"onnxruntime": _DummyOrt}):
                    info = accel.detect_accelerators(force_refresh=True)
                    self.assertTrue(info["is_intel_mac"])
                    self.assertFalse(info["qwen3_asr_supported"])
                    self.assertFalse(info["mps_available"])
                    self.assertIn("Intel Mac CPU", info["summary_badge"])
                    providers = accel.get_onnx_providers(prefer_accelerator=True)
                    self.assertNotIn("CoreMLExecutionProvider", [p[0] if isinstance(p, tuple) else p for p in providers])
                    self.assertEqual(providers, ["CPUExecutionProvider"])

                zh_def = get_default_engines_for_language("zh", preset="all")
                self.assertFalse(zh_def["qwen3_asr"])
                self.assertTrue(zh_def["asr"])
                self.assertFalse(zh_def["whisper"])

                en_def = get_default_engines_for_language("en", preset="all")
                self.assertFalse(en_def["qwen3_asr"])
                self.assertFalse(en_def["asr"])
                self.assertTrue(en_def["whisper"])

                fast_zh = get_default_engines_for_language("zh", preset="fast")
                self.assertFalse(fast_zh["qwen3_asr"])
                self.assertFalse(fast_zh["asr"])
                self.assertFalse(fast_zh["whisper"])

                sing_zh = get_default_engines_for_language("zh", preset="all", content_type="singing")
                self.assertFalse(sing_zh["qwen3_asr"])
                self.assertTrue(sing_zh["asr"])

                cfg_zh = copy.deepcopy(self.cfg)
                eng_zh = SerialMultiEngineEvaluator(cfg_zh, selected_engines={"nisqa": True, "qwen3_asr": True}, language="zh")
                self.assertFalse(eng_zh.engines["qwen3_asr"])
                self.assertTrue(eng_zh.engines["asr"])

                cfg_en = copy.deepcopy(self.cfg)
                eng_en = SerialMultiEngineEvaluator(cfg_en, selected_engines={"nisqa": True, "qwen3_asr": True}, language="en")
                self.assertFalse(eng_en.engines["qwen3_asr"])
                self.assertTrue(eng_en.engines["whisper"])

                filtered = filter_core_sync_targets(["utmos", "qwen3_asr", "asr", "whisper"])
                self.assertEqual(filtered, ["utmos", "asr", "whisper"])

                # GUI CompareTab routing check
                app = QApplication.instance() or QApplication([])
                prev_ui = get_ui_language()
                try:
                    set_ui_language("zh")
                    cfg_gui = copy.deepcopy(self.cfg)
                    cfg_gui.setdefault("runtime", {})["language"] = "zh"
                    cfg_gui["runtime"].pop("engines", None)
                    tab = CompareTab(cfg_gui)
                    try:
                        self.assertFalse(tab.engine_checks["qwen3_asr"].isEnabled())
                        self.assertFalse(tab.engine_checks["qwen3_asr"].isChecked())
                        self.assertTrue(tab.engine_checks["asr"].isEnabled())
                        self.assertTrue(tab.engine_checks["asr"].isChecked())

                        en_idx = tab.cmb_lang.findData("en")
                        self.assertGreaterEqual(en_idx, 0)
                        tab.cmb_lang.setCurrentIndex(en_idx)
                        app.processEvents()

                        self.assertFalse(tab.engine_checks["qwen3_asr"].isEnabled())
                        self.assertFalse(tab.engine_checks["asr"].isEnabled())
                        self.assertTrue(tab.engine_checks["whisper"].isEnabled())
                        self.assertTrue(tab.engine_checks["whisper"].isChecked())
                    finally:
                        tab.close()
                        tab.deleteLater()
                        app.processEvents()
                finally:
                    set_ui_language(prev_ui)

            # 4. Pin files and setup_mac.sh x86_64 branch + LF endings
            c_file = ROOT / "scripts" / "constraints-macos-intel.txt"
            r_file = ROOT / "scripts" / "requirements-macos-intel.txt"
            sh_file = ROOT / "scripts" / "setup_mac.sh"
            self.assertTrue(c_file.is_file())
            self.assertTrue(r_file.is_file())
            self.assertTrue(sh_file.is_file())
            c_txt = c_file.read_text(encoding="utf-8")
            r_txt = r_file.read_text(encoding="utf-8")
            sh_bytes = sh_file.read_bytes()
            self.assertNotIn(b"\r\n", sh_bytes)
            sh_txt = sh_bytes.decode("utf-8")
            self.assertIn("torch==2.2.2", c_txt)
            self.assertIn("numpy>=1.26.0,<2.0.0", c_txt)
            self.assertIn("transformers>=4.46.0,<4.50.0", c_txt)
            self.assertIn("transformers>=4.46.0,<4.50.0", r_txt)
            self.assertIn("x86_64", sh_txt)
            self.assertIn("scripts/constraints-macos-intel.txt", sh_txt)
            self.assertIn("scripts/requirements-macos-intel.txt", sh_txt)
        finally:
            accel.is_qwen3_asr_supported(force_refresh=True)
            accel.detect_accelerators(force_refresh=True)


if __name__ == "__main__":
    unittest.main()
