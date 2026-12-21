"""Regression tests for deep performance, memory, concurrency, and crash hardening."""

from __future__ import annotations

import ast
import http.client
import io
import json
import math
import shutil
import subprocess
import tempfile
import threading
import time
import types
import unittest
import zipfile
from pathlib import Path
from unittest import mock

import numpy as np
import soundfile as sf


def _make_sine_wav(path: Path, sr: int = 16000, sec: float = 1.5, freq: float = 220.0) -> None:
    t = np.arange(int(sr * sec), dtype=np.float32) / float(sr)
    sig = (0.3 * np.sin(2.0 * np.pi * freq * t)).astype(np.float32)
    sf.write(str(path), sig, sr, subtype="PCM_16")


class TestAudioDspAndMemoryHardening(unittest.TestCase):
    def test_resample_deterministic_edge_cases(self) -> None:
        from vc_eval.audio_io import resample_deterministic

        empty = np.zeros(0, dtype=np.float32)
        out = resample_deterministic(empty, 48000, 16000)
        self.assertEqual(out.size, 0)
        with self.assertRaises(ValueError):
            resample_deterministic(np.ones(16, dtype=np.float32), 0, 16000)
        with self.assertRaises(ValueError):
            resample_deterministic(np.ones(16, dtype=np.float32), 16000, -1)
        with self.assertRaises(ValueError):
            resample_deterministic(np.ones(16, dtype=np.float32), 0, 0)

    def test_load_audio_single_matches_multi_and_short_waveform_envelope(self) -> None:
        from vc_eval.audio_io import extract_waveform_envelope, load_audio_multi, load_audio_single

        with tempfile.TemporaryDirectory() as td:
            p = Path(td) / "tone.wav"
            _make_sine_wav(p, sr=48000, sec=0.5)
            orig_m, w16_m, w48_m, sr_m = load_audio_multi(str(p))
            orig_s, sr_s = load_audio_single(str(p), target_sr=None)
            w16_s, sr_s16 = load_audio_single(str(p), target_sr=16000)
            self.assertEqual(sr_m, sr_s)
            self.assertEqual(sr_m, sr_s16)
            np.testing.assert_allclose(orig_s, orig_m, atol=1e-6)
            np.testing.assert_allclose(w16_s, w16_m, atol=1e-6)

            # Ultra-short clip (< 40 samples) must not crash extract_waveform_envelope
            tiny = Path(td) / "tiny.wav"
            sf.write(str(tiny), np.linspace(-0.5, 0.5, 12, dtype=np.float32), 16000, subtype="PCM_16")
            ts, mn, mx, dur = extract_waveform_envelope(str(tiny), num_bins=600)
            self.assertEqual(len(ts), 12)
            self.assertEqual(len(mn), 12)
            self.assertEqual(len(mx), 12)
            self.assertGreater(dur, 0.0)

    def test_vocal_clarity_chunked_parity_and_frame_evidence(self) -> None:
        from vc_eval.diagnostics_ai import compute_vocal_clarity_profile

        sr = 16000
        t = np.arange(sr * 3, dtype=np.float32) / float(sr)
        # Voiced harmonic speech-like tone with an unvoiced silent pause in the middle
        wav = (0.25 * np.sin(2 * np.pi * 180 * t) + 0.12 * np.sin(2 * np.pi * 1080 * t)).astype(np.float32)
        wav[sr : int(sr * 1.6)] = 0.0

        ev: dict = {}
        dsp, tl = compute_vocal_clarity_profile(wav, frame_evidence=ev)
        self.assertIn("full_hnr_db", dsp)
        self.assertIn("mid_hnr_db", dsp)
        self.assertIn("cpps_db", dsp)
        self.assertTrue(all(math.isfinite(float(v)) for v in dsp.values()))
        self.assertTrue(len(tl) > 0)
        self.assertIn("cpps_db", ev)
        self.assertEqual(len(ev["cpps_db"]), len(ev["voiced"]))
        # Silent gap frames must remain NaN in local CPPS evidence
        gap_voiced = ev["voiced"][110:150]
        self.assertFalse(bool(np.any(gap_voiced)))
        self.assertTrue(bool(np.all(np.isnan(ev["cpps_db"][110:150]))))

    def test_streaming_glitch_median_filter_and_low_sr_hallucination_guard(self) -> None:
        from vc_eval.voice_diagnostics import (
            compute_noise_hallucination_metrics,
            compute_streaming_glitch_profile,
        )

        sr = 16000
        rng = np.random.default_rng(7)
        wav = (0.01 * rng.standard_normal(sr * 2)).astype(np.float32)
        # Inject one sharp impulsive click
        wav[16000 : 16004] = 0.95
        stats, events = compute_streaming_glitch_profile(wav, sr=sr)
        self.assertGreaterEqual(stats["chunk_click_count"], 1)
        self.assertGreaterEqual(len(events), 1)

        # Low sample rate where lag_max < lag_min or sr <= 0 must not crash
        hal = compute_noise_hallucination_metrics(np.ones(1024, dtype=np.float32) * 0.2, sr=2000)
        self.assertEqual(hal["hallucination_voiced_pct"], 0.0)
        hal0 = compute_noise_hallucination_metrics(np.ones(1024, dtype=np.float32) * 0.2, sr=0)
        self.assertEqual(hal0["hallucination_voiced_pct"], 0.0)

        # Chunked noise_hallucination_metrics across >2048 frames (25s) with harmonic voiced burst
        t25 = np.arange(sr * 25, dtype=np.float32) / float(sr)
        w25 = (0.02 * rng.standard_normal(len(t25))).astype(np.float32)
        # Inject dynamic voiced-like speech bursts spanning chunk boundaries (at ~10.2s = frame 1020..1080)
        seg = slice(int(10.0 * sr), int(12.0 * sr))
        fm = 180.0 + 30.0 * np.sin(2.0 * np.pi * 2.5 * t25[seg])
        w25[seg] = (0.25 * np.sin(2.0 * np.pi * np.cumsum(fm) / sr)).astype(np.float32)
        hal25 = compute_noise_hallucination_metrics(w25, sr=sr)
        self.assertGreater(hal25["hallucination_voiced_pct"], 0.0)
        self.assertGreater(hal25["false_trigger_sec"], 0.5)
        self.assertTrue(all(math.isfinite(float(v)) for v in hal25.values()))

    def test_mushra_blind_web_corpus_empty_audio_and_playable_replace_race(self) -> None:
        from vc_eval.audio_io import ensure_playable_audio_path
        from vc_eval.blind_web import _normalize_to_target_rms
        from vc_eval.corpus import _active_speech_rms
        from vc_eval.mushra import _match_loudness, generate_mushra_low_anchor

        empty = np.zeros(0, dtype=np.float32)
        self.assertEqual(_match_loudness(empty).size, 0)
        self.assertEqual(generate_mushra_low_anchor(empty).size, 0)
        self.assertEqual(_normalize_to_target_rms(empty).size, 0)
        self.assertTrue(math.isfinite(_active_speech_rms(empty, 16000)))

        # Simulate Windows concurrent PermissionError when cached_wav is already populated by a peer
        with tempfile.TemporaryDirectory() as td:
            src = Path(td) / "float32.wav"
            sf.write(str(src), np.zeros(4000, dtype=np.float32), 16000, subtype="FLOAT")
            out1 = Path(ensure_playable_audio_path(str(src)))
            self.assertTrue(out1.is_file() and out1.stat().st_size > 44)
            # Force miss check by patching os.replace to fail while out1 already exists on disk
            orig_is_file = Path.is_file
            first_hit = {"n": 0}

            def _fake_is_file(self_p: Path) -> bool:
                if self_p == out1 and first_hit["n"] == 0:
                    first_hit["n"] += 1
                    return False
                return orig_is_file(self_p)

            with mock.patch.object(Path, "is_file", _fake_is_file), mock.patch("vc_eval.audio_io.os.replace", side_effect=PermissionError("locked")):
                out2 = ensure_playable_audio_path(str(src))
            self.assertEqual(Path(out2), out1)


class TestAudioPlayerHardening(unittest.TestCase):
    def test_empty_rms_and_nan_gain_safe(self) -> None:
        from vc_eval.audio_player import _estimate_active_rms_db_from_mono, compute_equal_loudness_gain

        rms_db = _estimate_active_rms_db_from_mono(np.zeros(0, dtype=np.float32), 16000)
        self.assertTrue(math.isfinite(rms_db))
        self.assertEqual(rms_db, -100.0)
        self.assertEqual(compute_equal_loudness_gain(float("nan"), True), 0.90)
        self.assertEqual(compute_equal_loudness_gain(float("inf"), True), 0.90)

    def test_open_stream_closes_on_start_failure_and_deleted_file_cache_key(self) -> None:
        from vc_eval.audio_player import AudioOutputDevice, PortAudioPlayer

        closed_count = 0

        class _FakeStream:
            def start(self) -> None:
                raise RuntimeError("WASAPI exclusive failure")

            def close(self) -> None:
                nonlocal closed_count
                closed_count += 1

        fake_sd = mock.MagicMock()
        fake_sd.OutputStream.return_value = _FakeStream()

        with tempfile.TemporaryDirectory() as td:
            p = Path(td) / "clip.wav"
            _make_sine_wav(p, sr=16000, sec=0.25)
            player = PortAudioPlayer()
            track = player._get_or_load_track(str(p.resolve()))
            self.assertTrue(bool(track.cache_key))
            # Delete underlying file after caching — _pcm_for_sr must still work via cached key
            p.unlink()
            pcm48 = player._pcm_for_sr(track, 48000)
            self.assertGreater(len(pcm48), 0)

            dev = AudioOutputDevice("WASAPI::Fake", "Fake", "Windows WASAPI", 48000, 2, True, 0)
            with mock.patch.dict("sys.modules", {"sounddevice": fake_sd}):
                ok = player._open_stream_for_device(dev, track)
            self.assertFalse(ok)
            # Each candidate SR (48000, 44100) tried and closed its leaked stream cleanly
            self.assertEqual(closed_count, 2)


class TestRuntimeCacheConcurrency(unittest.TestCase):
    def test_single_flight_acquire_no_double_load_or_pin_clobber(self) -> None:
        from vc_eval.runtime_cache import ModelResidentCache

        cache = ModelResidentCache()
        load_calls = 0
        load_lock = threading.Lock()
        barrier = threading.Barrier(4)
        returned_ids: list[int] = []

        def _loader():
            nonlocal load_calls
            time.sleep(0.05)
            with load_lock:
                load_calls += 1
            return object()

        def _worker():
            barrier.wait(timeout=5.0)
            with cache.acquire("cpu_test_single_flight", _loader, est_mb=10, on_gpu=False, mode="auto") as m:
                returned_ids.append(id(m))
                time.sleep(0.02)

        threads = [threading.Thread(target=_worker) for _ in range(4)]
        for t in threads:
            t.start()
        for t in threads:
            t.join(timeout=5.0)

        self.assertEqual(load_calls, 1)
        self.assertEqual(len(set(returned_ids)), 1)
        self.assertEqual(cache._entries["cpu_test_single_flight"].in_use, 0)

    def test_evict_gpu_models_trims_ram_standby(self) -> None:
        from vc_eval.runtime_cache import ModelResidentCache, _CacheEntry

        cache = ModelResidentCache()
        for i in range(4):
            cache._entries[f"k{i}"] = _CacheEntry(f"k{i}", object(), est_mb=100, on_gpu=True, gpu_device="cuda:0")

        with mock.patch("vc_eval.runtime_cache.get_resident_budget", return_value={
            "max_ram_offload_mb": 200,
            "max_ram_offload_models": 2,
        }), mock.patch("vc_eval.runtime_cache._try_move_model_device", return_value=True):
            evicted = cache.evict_gpu_models(keep_in_ram=True)
        self.assertEqual(evicted, 4)
        self.assertLessEqual(len(cache._ram_standby), 2)

    def test_acquire_unpins_exact_entry_after_concurrent_clear(self) -> None:
        from vc_eval.runtime_cache import ModelResidentCache

        cache = ModelResidentCache()
        entered = threading.Event()
        release = threading.Event()

        def _holder_a():
            with cache.acquire("k_iso", lambda: object(), est_mb=10, on_gpu=False, mode="auto"):
                entered.set()
                release.wait(timeout=3.0)

        t = threading.Thread(target=_holder_a)
        t.start()
        self.assertTrue(entered.wait(timeout=3.0))
        cache.clear()
        with cache.acquire("k_iso", lambda: object(), est_mb=10, on_gpu=False, mode="auto"):
            self.assertEqual(cache._entries["k_iso"].in_use, 1)
            release.set()
            t.join(timeout=3.0)
            # Holder A exiting MUST NOT decrement Holder B's newer entry pin count!
            self.assertEqual(cache._entries["k_iso"].in_use, 1)
        self.assertEqual(cache._entries["k_iso"].in_use, 0)
        cache.clear()
        self.assertEqual(len(cache._key_locks), 0)

    def test_all_engine_plugins_use_acquire_cached_model_and_pin_during_inference(self) -> None:
        from vc_eval.audio_io import AudioData
        from vc_eval.engines.base import EvalStageContext
        from vc_eval.engines.p04_audiobox import AudioboxPlugin
        from vc_eval.engines.p08_asr import FunASRZhPlugin
        from vc_eval.engines.p09_whisper import WhisperMultilingualPlugin
        from vc_eval.engines.p12_authenticity import AuthenticityPlugin
        from vc_eval.engines.p13_wavlm_sv import WavLMSVPlugin
        from vc_eval.engines.p18_speech_bert import SpeechBERTPlugin
        from vc_eval.runtime_cache import ModelResidentCache
        from vc_eval.scoring import SampleEvalResult

        repo_root = Path(__file__).resolve().parents[1]
        engines_dir = repo_root / "vc_eval" / "engines"
        unpinned_files: list[str] = []
        pinned_files: list[str] = []
        for py in sorted(engines_dir.glob("p*.py")):
            tree = ast.parse(py.read_text(encoding="utf-8"), filename=str(py))
            names = {n.id for n in ast.walk(tree) if isinstance(n, ast.Name)}
            names.update(
                alias.name
                for n in ast.walk(tree)
                if isinstance(n, ast.ImportFrom)
                for alias in n.names
            )
            if "get_or_load_model" in names:
                unpinned_files.append(py.name)
            if "acquire_cached_model" in names:
                pinned_files.append(py.name)
        self.assertEqual(unpinned_files, [], f"Engine plugins still using unpinned get_or_load_model: {unpinned_files}")
        self.assertGreaterEqual(len(pinned_files), 20)

        # Runtime behavioral test on all 6 newly migrated GPU plugins:
        # 1. Entry must be pinned (in_use >= 1) during forward pass so concurrent evict_gpu_models() cannot evict it.
        # 2. Entry must be unpinned (in_use == 0) after run_stage exits.
        # 3. Unretained mode="off" on GPU must call _clear_torch_cache().
        wav = np.zeros(1600, dtype=np.float32)

        def _make_ctx(td: Path, mode: str) -> EvalStageContext:
            src_p = (td / "src.wav").resolve()
            vc_p = (td / "vc.wav").resolve()
            src_a = AudioData(
                path=str(src_p),
                name="src",
                waveform_16k=wav,
                waveform_orig=wav,
                orig_sr=16000,
                duration_sec=0.1,
                wav16k_path=str(src_p),
                wav48k_path=str(src_p),
            )
            vc_a = AudioData(
                path=str(vc_p),
                name="vc",
                waveform_16k=wav,
                waveform_orig=wav,
                orig_sr=16000,
                duration_sec=0.1,
                wav16k_path=str(vc_p),
                wav48k_path=str(vc_p),
            )
            items = [
                {"name": "src", "path": str(src_p), "is_source": True},
                {"name": "vc", "path": str(vc_p), "is_source": False, "source_path": str(src_p), "target_path": str(src_p)},
            ]
            results = [
                SampleEvalResult(name="src", path=str(src_p), is_source=True),
                SampleEvalResult(name="vc", path=str(vc_p), is_source=False),
            ]
            return EvalStageContext(
                eval_items=items,
                audios=[src_a, vc_a],
                results=results,
                audio_by_resolved={str(src_p): src_a, str(vc_p): vc_a},
                cfg={"runtime": {"model_cache_mode": mode, "precision_mode": "fp32", "whisper_model": "small"}},
                device="cuda:0",
                language="zh",
                seed=42,
                check_cancel=lambda: None,
                emit=lambda _msg: None,
            )

        with tempfile.TemporaryDirectory() as td_str:
            td = Path(td_str)
            cache = ModelResidentCache()
            pin_observations: dict[str, tuple[int, int]] = {}

            def _assert_pinned(tag: str) -> None:
                active = [e for e in cache._entries.values() if e.key.startswith(f"{tag}|")]
                self.assertEqual(len(active), 1, f"{tag}: expected 1 active entry in cache")
                in_use_before = active[0].in_use
                evicted_during = cache.evict_gpu_models(keep_in_ram=False)
                pin_observations[tag] = (in_use_before, evicted_during)

            class _FakeAudiobox:
                def __init__(self, **kw):
                    pass

                def evaluate_batch(self, wavs):
                    _assert_pinned("audiobox")
                    return [{"aes_pq": 6.0, "aes_ce": 6.0} for _ in wavs]

            class _FakeFunASR:
                def __init__(self, **kw):
                    pass

                def transcribe_batch(self, paths, hotwords=None):
                    _assert_pinned("asr")
                    return ["测试" for _ in paths]

            class _FakeWhisper:
                def __init__(self, **kw):
                    pass

                def evaluate(self, wav_16k, **kw):
                    _assert_pinned("whisper")
                    return {"whisper_text": "hello", "whisper_err": 0.0, "whisper_metric_kind": "WER", "whisper_diff": []}

            class _FakeAuth:
                def __init__(self, **kw):
                    pass

                def evaluate(self, wav_16k):
                    _assert_pinned("authenticity")
                    return {"auth_real_prob": 0.9, "_timeline": []}

            class _FakeWavLM:
                def __init__(self, **kw):
                    pass

                def extract_embedding(self, wav_16k):
                    _assert_pinned("wavlm_sv")
                    return np.ones(4, dtype=np.float32)

                def evaluate(self, wav_16k, src_emb=None, tgt_emb=None):
                    return {"wavlm_consistency_mean": 0.9}

            class _FakeSpeechBert:
                def __init__(self, **kw):
                    pass

                def extract_frame_features(self, wav_16k):
                    _assert_pinned("speech_bert")
                    return np.ones((4, 8), dtype=np.float32)

                def evaluate_pair(self, vf, sf):
                    return {"speech_bert_f1": 0.85}

            fake_mods = {
                "vc_eval.metrics_audiobox": types.SimpleNamespace(AudioboxAestheticsMetric=_FakeAudiobox),
                "vc_eval.metrics_asr": types.SimpleNamespace(
                    FunASRMetric=_FakeFunASR,
                    compute_cer_and_diff=lambda ref, hyp: (0.0, []),
                ),
                "vc_eval.metrics_whisper": types.SimpleNamespace(
                    WhisperMultilingualASRMetric=_FakeWhisper,
                    resolve_whisper_repo=lambda pref: ("small", "openai/whisper-small"),
                ),
                "vc_eval.metrics_authenticity": types.SimpleNamespace(AuthenticityMetric=_FakeAuth),
                "vc_eval.metrics_wavlm_sv": types.SimpleNamespace(WavLMSpeakerMetric=_FakeWavLM),
                "vc_eval.metrics_speech_bert": types.SimpleNamespace(SpeechBERTScoreMetric=_FakeSpeechBert),
            }

            plugins = [
                ("audiobox", AudioboxPlugin()),
                ("asr", FunASRZhPlugin()),
                ("whisper", WhisperMultilingualPlugin()),
                ("authenticity", AuthenticityPlugin()),
                ("wavlm_sv", WavLMSVPlugin()),
                ("speech_bert", SpeechBERTPlugin()),
            ]

            fake_budget = {
                "mode": "auto",
                "max_gpu_mb": 10000,
                "max_gpu_models": 10,
                "max_cpu_mb": 2000,
                "max_cpu_models": 6,
                "max_ram_offload_mb": 0,
                "max_ram_offload_models": 0,
            }
            with mock.patch("vc_eval.runtime_cache._RESIDENT_CACHE", cache), \
                 mock.patch("vc_eval.runtime_cache.get_resident_budget", return_value=fake_budget), \
                 mock.patch("vc_eval.runtime_cache.detect_gpu_free_vram_gb", return_value=None), \
                 mock.patch.dict("sys.modules", fake_mods):
                for tag, plugin in plugins:
                    ctx = _make_ctx(td, mode="auto")
                    plugin.run_stage(ctx)
                    self.assertIn(tag, pin_observations)
                    in_use_during, evicted_during = pin_observations[tag]
                    self.assertEqual(in_use_during, 1, f"{tag} was not pinned during inference")
                    self.assertEqual(evicted_during, 0, f"{tag} was evicted while pinned")
                    # After run_stage exits, entry must be unpinned
                    ent = [e for e in cache._entries.values() if e.key.startswith(f"{tag}|")][0]
                    self.assertEqual(ent.in_use, 0, f"{tag} remained pinned after exit")
                    cache.clear()

            # Unretained mode="off" on GPU must invoke _clear_torch_cache() on exit
            with mock.patch("vc_eval.runtime_cache._RESIDENT_CACHE", cache), \
                 mock.patch("vc_eval.runtime_cache._clear_torch_cache") as spy_clear, \
                 mock.patch.dict("sys.modules", fake_mods):
                class _NoPinCheckAudiobox:
                    def __init__(self, **kw):
                        pass

                    def evaluate_batch(self, wavs):
                        return [{"aes_pq": 6.0, "aes_ce": 6.0} for _ in wavs]

                fake_mods["vc_eval.metrics_audiobox"] = types.SimpleNamespace(AudioboxAestheticsMetric=_NoPinCheckAudiobox)
                with mock.patch.dict("sys.modules", fake_mods):
                    AudioboxPlugin().run_stage(_make_ctx(td, mode="off"))
                self.assertGreaterEqual(spy_clear.call_count, 1)


class TestWebServerAndLatencyHardening(unittest.TestCase):
    def test_web_server_nan_sanitization_recompute_desync_and_head_streaming(self) -> None:
        from vc_eval.web.server import WebEvalRequestHandler, WebEvalServer

        # Direct NaN/Inf + NumPy scalar sanitizer test
        sanitized = WebEvalRequestHandler._sanitize_json({
            "ok": np.bool_(True),
            "a": float("nan"),
            "b": [1.0, float("inf"), float("-inf"), np.float32("nan"), np.float32(1.5)],
            "c": (float("nan"), np.int64(7)),
        })
        encoded = json.dumps(sanitized, allow_nan=False)
        parsed = json.loads(encoded)
        self.assertTrue(parsed["ok"])
        self.assertIsNone(parsed["a"])
        self.assertEqual(parsed["b"], [1.0, None, None, None, 1.5])
        self.assertEqual(parsed["c"], [None, 7])

        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            media_dir = root / "media"
            (media_dir / "sc1").mkdir(parents=True)
            _make_sine_wav(media_dir / "sc1" / "clip.wav", sr=16000, sec=0.2)

            srv = WebEvalServer(
                ("127.0.0.1", 0),
                showcase_cfg={"scenarios": []},
                media_dir=media_dir,
                cache_dir=root / "cache",
                idle_vram_release_sec=0.0,
            )
            port = srv.server_address[1]
            t = threading.Thread(target=srv.serve_forever, daemon=True)
            t.start()
            try:
                # 1. Recompute with non-dict item & malformed dsp must not crash (no zip desync)
                conn = http.client.HTTPConnection("127.0.0.1", port, timeout=5)
                body = json.dumps({
                    "samples": [
                        None,
                        {"id": "s1", "name": "Good", "dsp": 123, "raw_metrics": {"utmos": 4.1}},
                    ]
                }).encode("utf-8")
                conn.request("POST", "/api/recompute", body=body, headers={"Content-Type": "application/json"})
                resp = conn.getresponse()
                data = json.loads(resp.read().decode("utf-8"))
                self.assertEqual(resp.status, 200)
                self.assertTrue(data["ok"])
                self.assertEqual(len(data["samples"]), 1)
                self.assertEqual(data["samples"][0]["name"], "Good")
                conn.close()

                # 2. Calibrate with non-numeric score must return valid JSON instead of dropping socket
                conn = http.client.HTTPConnection("127.0.0.1", port, timeout=5)
                cal_body = json.dumps({
                    "mode": "mushra",
                    "stimuli": [{"id": "s1", "blind_label": "S1", "true_name": "A"}],
                    "scores": {"s1": "not-a-number"},
                }).encode("utf-8")
                conn.request("POST", "/api/blind/calibrate", body=cal_body, headers={"Content-Type": "application/json"})
                resp = conn.getresponse()
                self.assertIn(resp.status, (200, 400))
                cal_json = json.loads(resp.read().decode("utf-8"))
                self.assertIsInstance(cal_json, dict)
                conn.close()

                # 3. HEAD & Range GET on media file
                conn = http.client.HTTPConnection("127.0.0.1", port, timeout=5)
                conn.request("HEAD", "/api/media/sc1/clip.wav")
                resp = conn.getresponse()
                self.assertEqual(resp.status, 200)
                cl = int(resp.getheader("Content-Length") or "0")
                self.assertGreater(cl, 44)
                self.assertEqual(resp.read(), b"")
                conn.close()

                conn = http.client.HTTPConnection("127.0.0.1", port, timeout=5)
                conn.request("GET", "/api/media/sc1/clip.wav", headers={"Range": "bytes=0-43"})
                resp = conn.getresponse()
                self.assertEqual(resp.status, 206)
                self.assertEqual(len(resp.read()), 44)
                conn.close()
            finally:
                srv.shutdown()
                srv.server_close()
                t.join(timeout=3.0)

    def test_latency_zip_bomb_guard_and_nonblocking_operation_lock(self) -> None:
        from vc_eval.latency import service as lat_svc

        with tempfile.TemporaryDirectory() as td:
            mgr = lat_svc.LatencySessionManager(Path(td) / "latency")

            # Build a valid small ZIP and lower MAX_UNCOMPRESSED_BYTES temporarily to trigger actual read cap
            buf = io.BytesIO()
            with zipfile.ZipFile(buf, "w", compression=zipfile.ZIP_DEFLATED) as zf:
                zf.writestr("s/input.wav", b"\x00" * 4096)
                zf.writestr("s/output.wav", b"\x00" * 4096)
                zf.writestr("s/session.json", json.dumps({"mode": "dual_wav_pair", "streams": {}}))
            blob = buf.getvalue()

            with mock.patch.object(lat_svc, "MAX_UNCOMPRESSED_BYTES", 2048):
                with self.assertRaises(ValueError):
                    mgr.import_recording_zip(blob)

            # Non-blocking operation lock check: holding _operation must fail fast without deadlocking _lock
            mgr._operation.acquire()
            try:
                with mock.patch.object(mgr, "is_capture_supported", return_value=True):
                    with self.assertRaises(ValueError):
                        mgr.start_recording({"input": "mic1", "output": "vc1", "seconds": 60})
            finally:
                mgr._operation.release()
            mgr.close()

    def test_latency_analyzer_rejects_truncated_and_malformed_wav_and_vectorized_parity(self) -> None:
        import struct
        from vc_eval.latency import analyzer

        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            # 1. Truncated WAV claiming 160000 bytes but holding only 100 bytes must raise ValueError
            trunc = root / "trunc.wav"
            hdr = struct.pack(
                "<4sI4s4sIHHIIHH4sI",
                b"RIFF", 160036, b"WAVE", b"fmt ", 16, 1, 1, 16000, 32000, 2, 16, b"data", 160000,
            )
            trunc.write_bytes(hdr + b"\x00" * 100)
            with self.assertRaises(ValueError):
                analyzer._read_wav_envelope_5ms(trunc)

            # 2. Oversized fmt chunk (>65536) must raise ValueError immediately without allocating
            bad_fmt = root / "bad_fmt.wav"
            bad_fmt.write_bytes(struct.pack("<4sI4s4sI", b"RIFF", 100, b"WAVE", b"fmt ", 0x7FFFFFFF))
            with self.assertRaises(ValueError):
                analyzer._read_wav_envelope_5ms(bad_fmt)

            # 3. Vectorized _read_wav_envelope_5ms parity across PCM16 stereo, PCM24 mono, FLOAT32 mono
            sr = 48000
            t = np.arange(int(sr * 0.25), dtype=np.float64) / float(sr)
            sig = 0.4 * np.sin(2.0 * np.pi * 440.0 * t)
            for fname, data, subtype in (
                ("st16.wav", np.column_stack([sig, sig * 0.5]).astype(np.float32), "PCM_16"),
                ("m24.wav", sig.astype(np.float32), "PCM_24"),
                ("f32.wav", sig.astype(np.float32), "FLOAT"),
            ):
                p = root / fname
                sf.write(str(p), data, sr, subtype=subtype)
                pts, fmt, dur = analyzer._read_wav_envelope_5ms(p)
                self.assertEqual(len(pts), 50)
                self.assertAlmostEqual(dur, 0.25, places=3)
                self.assertEqual(fmt["nonfinite_windows"], 0)
                # Expected RMS of 0.4*sin is ~0.2828 (-10.97 dBFS); stereo (0.4+0.2)/2=0.3 -> -13.47 dBFS
                mid_db = pts[25][1]
                expected_db = -13.47 if fname == "st16.wav" else -10.97
                self.assertAlmostEqual(mid_db, expected_db, delta=0.25)


class TestCaptureAndGuiHardening(unittest.TestCase):
    def test_live_multimic_abort_clears_buffers(self) -> None:
        from vc_eval.capture import LiveMultiMicSession

        sess = LiveMultiMicSession([("mic", 0, True)], sr=16000)
        sess._buffers[0].append(np.ones(1000, dtype=np.float32))
        sess.abort()
        self.assertEqual(sess._buffers, [[]])

    def test_gui_retire_qthread_lazy_mushra_dir_and_spectrogram_cache(self) -> None:
        import torch  # noqa: F401 - Windows invariant: import torch before PySide6
        from PySide6.QtCore import QCoreApplication, QEvent, QThread, Signal
        from PySide6.QtWidgets import QApplication, QLabel, QWidget
        import gui_app
        from vc_eval.gui.debug_charts import SpectrogramCompareWidget
        from vc_eval.gui.tab_blind import BlindCalibrationTab

        app = QApplication.instance() or QApplication([])

        # 1. _retire_qthread must safely detach a slow thread AND disconnect widget-bound slots
        gate = threading.Event()
        slot_errors: list[str] = []

        class _SlowThread(QThread):
            prog = Signal(int)

            def run(self) -> None:
                gate.wait(timeout=2.0)
                self.prog.emit(99)

        holder = QWidget()
        lbl = QLabel("init", holder)
        worker = _SlowThread(holder)

        def _on_prog(val: int) -> None:
            try:
                lbl.setText(str(val))
            except RuntimeError as exc:
                slot_errors.append(str(exc))

        worker.prog.connect(_on_prog)
        worker.start()
        gui_app._retire_qthread(worker, wait_ms=50)
        self.assertIsNone(worker.parent())
        self.assertIn(worker, gui_app._DETACHED_QTHREADS)
        holder.deleteLater()
        QCoreApplication.sendPostedEvents(None, QEvent.DeferredDelete)
        app.processEvents()
        gate.set()
        self.assertTrue(worker.wait(2000))
        app.processEvents()
        self.assertNotIn(worker, gui_app._DETACHED_QTHREADS)
        self.assertEqual(slot_errors, [])

        # 2. BlindCalibrationTab lazy MUSHRA temp directory: none created until needed, cleaned up on close
        tab = BlindCalibrationTab(
            cfg={},
            get_compare_items_fn=lambda: [],
            get_engines_fn=lambda: {},
            get_language_fn=lambda: "zh",
        )
        self.assertIsNone(tab._mushra_tmp_dir)
        tmp_path = Path(tab._ensure_mushra_tmp_dir())
        self.assertTrue(tmp_path.is_dir())
        tab.close()
        self.assertIsNone(tab._mushra_tmp_dir)
        self.assertFalse(tmp_path.exists())
        tab.deleteLater()

        # 3. SpectrogramCompareWidget caches melspectrograms across repeated renders
        with tempfile.TemporaryDirectory() as td:
            wav_p = Path(td) / "spec.wav"
            _make_sine_wav(wav_p, sr=16000, sec=0.5)
            spec_w = SpectrogramCompareWidget()
            with mock.patch("vc_eval.gui.debug_charts.load_audio_single", wraps=__import__("vc_eval.audio_io", fromlist=["load_audio_single"]).load_audio_single) as spy_load:
                s1 = spec_w._compute_cached_mel_db(str(wav_p), 16000, 1024, 256, 80, 8000)
                s2 = spec_w._compute_cached_mel_db(str(wav_p), 16000, 1024, 256, 80, 8000)
                self.assertEqual(spy_load.call_count, 1)
                np.testing.assert_array_equal(s1, s2)
            spec_w.close()
            spec_w.deleteLater()
            app.processEvents()

    def test_combo_popup_resize_filter_safe_after_immediate_delete_and_no_contextless_singleshot(self) -> None:
        import torch  # noqa: F401 - Windows invariant: import torch before PySide6
        from PySide6.QtCore import QCoreApplication, QEvent
        from PySide6.QtWidgets import QApplication, QComboBox
        from vc_eval.gui.styles import _ComboPopupResizeFilter, polish_combobox

        # Static invariant: every QTimer.singleShot in vc_eval/gui/*.py and gui_app.py must bind a receiver QObject (3 args)
        repo_root = Path(__file__).resolve().parents[1]
        gui_files = [repo_root / "gui_app.py"] + sorted((repo_root / "vc_eval" / "gui").glob("*.py"))
        bad_calls: list[str] = []
        for py in gui_files:
            tree = ast.parse(py.read_text(encoding="utf-8"), filename=str(py))
            for node in ast.walk(tree):
                if (
                    isinstance(node, ast.Call)
                    and isinstance(node.func, ast.Attribute)
                    and node.func.attr == "singleShot"
                    and isinstance(node.func.value, ast.Name)
                    and node.func.value.id == "QTimer"
                ):
                    if len(node.args) < 3:
                        bad_calls.append(f"{py.name}:{node.lineno}")
        self.assertEqual(bad_calls, [], f"Contextless QTimer.singleShot found: {bad_calls}")

        # Static invariant: QThread worker progress/summary signals must connect to bound QObject slots, not bare lambdas
        bad_worker_lambdas: list[str] = []
        for py in gui_files:
            tree = ast.parse(py.read_text(encoding="utf-8"), filename=str(py))
            for node in ast.walk(tree):
                if (
                    isinstance(node, ast.Call)
                    and isinstance(node.func, ast.Attribute)
                    and node.func.attr == "connect"
                    and isinstance(node.func.value, ast.Attribute)
                    and node.func.value.attr in ("progress", "finished_summary")
                    and node.args
                    and isinstance(node.args[0], ast.Lambda)
                ):
                    bad_worker_lambdas.append(f"{py.name}:{node.lineno}")
        self.assertEqual(
            bad_worker_lambdas,
            [],
            f"Bare lambda connected to worker signal (unsafe on widget deletion): {bad_worker_lambdas}",
        )

        # Behavioral test: schedule singleShot via QEvent.Show, immediately delete combo, then flush timers
        app = QApplication.instance() or QApplication([])
        combo = QComboBox()
        combo.addItems(["Alpha", "Beta", "Gamma"])
        polish_combobox(combo)
        flt = combo.findChild(_ComboPopupResizeFilter)
        self.assertIsNotNone(flt)
        view = combo.view()
        self.assertIsNotNone(view)
        flt.eventFilter(view, QEvent(QEvent.Show))
        combo.deleteLater()
        QCoreApplication.sendPostedEvents(None, QEvent.DeferredDelete)
        # Flushing the event loop must NOT raise RuntimeError on the deleted combo/view
        app.processEvents()

    def test_wizard_worker_reentrancy_guards_cleanup_and_live_session_active_check(self) -> None:
        import torch  # noqa: F401 - Windows invariant: import torch before PySide6
        from PySide6.QtCore import QCoreApplication, QEvent, QThread
        from PySide6.QtWidgets import QApplication
        import gui_app
        from vc_eval.gui.tab_wizard import TestWizardTab

        app = QApplication.instance() or QApplication([])
        with mock.patch("vc_eval.gui.tab_wizard.list_audio_devices", return_value={"inputs": [], "outputs": []}):
            wiz = TestWizardTab(cfg={})
        try:
            class _FakeRunningWorker:
                def isRunning(self) -> bool:
                    return True

            # Reentrancy guard check for all 5 worker launchers
            for attr, launcher_name, worker_cls_name in (
                ("_fetch_worker", "_start_fetch_fleurs", "FetchFleursWorker"),
                ("_build_worker", "_start_build_corpus", "BuildCorpusWorker"),
                ("_probe_worker", "_start_signal_probe", "SignalProbeWorker"),
                ("_cap_worker", "_start_loopback_capture", "LoopbackCaptureWorker"),
                ("_blind_worker", "_start_export_blind_web", "BlindWebExportWorker"),
            ):
                sentinel = _FakeRunningWorker()
                setattr(wiz, attr, sentinel)
                with mock.patch(f"vc_eval.gui.tab_wizard.{worker_cls_name}") as spy_cls:
                    getattr(wiz, launcher_name)()
                    self.assertEqual(spy_cls.call_count, 0, f"{launcher_name} bypassed reentrancy guard")
                    self.assertIs(getattr(wiz, attr), sentinel)
                setattr(wiz, attr, None)

            # Sequential real QThread completion must clean up child QThread objects and reset slot to None
            class _QuickThread(QThread):
                def run(self) -> None:
                    pass

            for _ in range(3):
                w = _QuickThread(parent=wiz)
                wiz._bind_worker("_fetch_worker", w)
                w.start()
                self.assertTrue(w.wait(2000))
                app.processEvents()
                QCoreApplication.sendPostedEvents(None, QEvent.DeferredDelete)
                app.processEvents()
            self.assertIsNone(wiz._fetch_worker)
            self.assertEqual(len(wiz.findChildren(QThread)), 0)

            # _delete_finished_worker must NOT call deleteLater() if w.isRunning() remains True after wait()
            class _StillRunningStub:
                def __init__(self) -> None:
                    self.deleted = False

                def isRunning(self) -> bool:
                    return True

                def wait(self, _ms: int) -> bool:
                    return False

                def deleteLater(self) -> None:
                    self.deleted = True

            still_w = _StillRunningStub()
            with mock.patch("vc_eval.gui.tab_wizard.QTimer.singleShot") as spy_retry:
                wiz._delete_finished_worker(still_w)  # type: ignore[arg-type]
                self.assertFalse(still_w.deleted)
                self.assertEqual(spy_retry.call_count, 1)

            # VCEvalMainWindow._has_active_background_workers must detect active TestWizardTab._live_session
            fake_win = types.SimpleNamespace(_loaded_tabs={5: wiz})
            wiz._live_session = types.SimpleNamespace(is_running=True)
            self.assertTrue(gui_app.VCEvalMainWindow._has_active_background_workers(fake_win))
            wiz._live_session = types.SimpleNamespace(is_running=False)
            self.assertFalse(gui_app.VCEvalMainWindow._has_active_background_workers(fake_win))
            wiz._live_session = None
        finally:
            wiz.close()
            wiz.deleteLater()
            QCoreApplication.sendPostedEvents(None, QEvent.DeferredDelete)
            app.processEvents()

    def test_other_tabs_worker_reentrancy_and_child_cleanup(self) -> None:
        import torch  # noqa: F401 - Windows invariant: import torch before PySide6
        from PySide6.QtCore import QCoreApplication, QEvent, QThread
        from PySide6.QtWidgets import QApplication
        from vc_eval.gui.tab_batch import BatchTab
        from vc_eval.gui.tab_blind import BlindCalibrationTab
        from vc_eval.gui.tab_compare import CompareTab
        from vc_eval.gui.tab_env import EnvModelsTab

        app = QApplication.instance() or QApplication([])

        class _FakeRunningWorker:
            def isRunning(self) -> bool:
                return True

        class _QuickThread(QThread):
            def run(self) -> None:
                pass

        # 1. CompareTab reentrancy guard & child cleanup
        cmp_tab = CompareTab(cfg={})
        try:
            sentinel = _FakeRunningWorker()
            cmp_tab.worker = sentinel  # type: ignore[assignment]
            with mock.patch("vc_eval.gui.tab_compare.EvalWorker") as spy_w:
                cmp_tab.start_eval()
                self.assertEqual(spy_w.call_count, 0)
                self.assertIs(cmp_tab.worker, sentinel)
            cmp_tab.worker = None
            w = _QuickThread(parent=cmp_tab)
            cmp_tab._bind_worker(w)  # type: ignore[arg-type]
            w.start()
            self.assertTrue(w.wait(2000))
            app.processEvents()
            QCoreApplication.sendPostedEvents(None, QEvent.DeferredDelete)
            app.processEvents()
            self.assertIsNone(cmp_tab.worker)
            self.assertEqual(len(cmp_tab.findChildren(QThread)), 0)
        finally:
            cmp_tab.close()
            cmp_tab.deleteLater()
            QCoreApplication.sendPostedEvents(None, QEvent.DeferredDelete)
            app.processEvents()

        # 2. BatchTab reentrancy guard & child cleanup
        batch_tab = BatchTab(
            cfg={},
            get_weights_fn=lambda: {},
            get_engines_fn=lambda: {},
            get_language_fn=lambda: "zh",
        )
        try:
            sentinel = _FakeRunningWorker()
            batch_tab.worker = sentinel  # type: ignore[assignment]
            with mock.patch("vc_eval.gui.tab_batch.EvalWorker") as spy_w:
                batch_tab.start_batch()
                self.assertEqual(spy_w.call_count, 0)
                self.assertIs(batch_tab.worker, sentinel)
            batch_tab.worker = None
            w = _QuickThread(parent=batch_tab)
            batch_tab._bind_worker(w)  # type: ignore[arg-type]
            w.start()
            self.assertTrue(w.wait(2000))
            app.processEvents()
            QCoreApplication.sendPostedEvents(None, QEvent.DeferredDelete)
            app.processEvents()
            self.assertIsNone(batch_tab.worker)
            self.assertEqual(len(batch_tab.findChildren(QThread)), 0)
        finally:
            batch_tab.close()
            batch_tab.deleteLater()
            QCoreApplication.sendPostedEvents(None, QEvent.DeferredDelete)
            app.processEvents()

        # 3. BlindCalibrationTab reentrancy guard & child cleanup
        blind_tab = BlindCalibrationTab(
            cfg={},
            get_compare_items_fn=lambda: [],
            get_engines_fn=lambda: {},
            get_language_fn=lambda: "zh",
        )
        try:
            sentinel = _FakeRunningWorker()
            blind_tab.worker = sentinel  # type: ignore[assignment]
            with mock.patch("vc_eval.gui.tab_blind.EvalWorker") as spy_w:
                blind_tab._start_reveal_and_calibrate()
                self.assertEqual(spy_w.call_count, 0)
                self.assertIs(blind_tab.worker, sentinel)
            blind_tab.worker = None
            w = _QuickThread(parent=blind_tab)
            blind_tab._bind_worker(w)  # type: ignore[arg-type]
            w.start()
            self.assertTrue(w.wait(2000))
            app.processEvents()
            QCoreApplication.sendPostedEvents(None, QEvent.DeferredDelete)
            app.processEvents()
            self.assertIsNone(blind_tab.worker)
            self.assertEqual(len(blind_tab.findChildren(QThread)), 0)
        finally:
            blind_tab.close()
            blind_tab.deleteLater()
            QCoreApplication.sendPostedEvents(None, QEvent.DeferredDelete)
            app.processEvents()

        # 4. EnvModelsTab child QThread cleanup across repeated runs
        env_tab = EnvModelsTab(cfg={})
        try:
            for _ in range(2):
                w = _QuickThread(parent=env_tab)
                env_tab._bind_worker("check_worker", w)
                w.start()
                self.assertTrue(w.wait(2000))
                app.processEvents()
                QCoreApplication.sendPostedEvents(None, QEvent.DeferredDelete)
                app.processEvents()
            self.assertIsNone(env_tab.check_worker)
            self.assertEqual(len(env_tab.findChildren(QThread)), 0)
        finally:
            env_tab.close()
            env_tab.deleteLater()
            QCoreApplication.sendPostedEvents(None, QEvent.DeferredDelete)
            app.processEvents()

    def test_web_app_js_syntax_and_runtime_hardening(self) -> None:
        app_js = Path(__file__).resolve().parents[1] / "vc_eval" / "web" / "static" / "app.js"
        wb_js = Path(__file__).resolve().parents[1] / "vc_eval" / "workbench" / "static" / "app.js"
        txt = app_js.read_text(encoding="utf-8")

        # Verify hardening invariants remain intact in app.js
        for needle in (
            "let micStarting = false;",
            "state.latency._browserStarting",
            "Promise.allSettled([openMic(inputId), openMic(outputId)])",
            "const ownedCtx = !sharedCtx;",
            "r.status === 404 || r.status === 410",
            "let pollInFlight = false;",
            "state.latency._stateInFlight",
            "MAX_BROWSER_SESSIONS",
            "evictedIds",
            "URL.revokeObjectURL(",
        ):
            self.assertIn(needle, txt, f"Missing JS hardening guard in app.js: {needle}")

        node_bin = shutil.which("node")
        if node_bin:
            for js_path in (app_js, wb_js):
                proc = subprocess.run(
                    [node_bin, "--check", str(js_path)],
                    capture_output=True,
                    text=True,
                    timeout=15,
                )
                self.assertEqual(proc.returncode, 0, f"node --check failed on {js_path}:\n{proc.stderr}")

            # Execute real app.js functions inside a stubbed Node vm runtime (no Playwright needed)
            harness = r"""
const fs = require("fs");
const vm = require("vm");
const assert = require("assert");

const src = fs.readFileSync(process.argv[1], "utf8");
const anchor = 'document.addEventListener("DOMContentLoaded", init);';
assert(src.includes(anchor), "DOMContentLoaded anchor missing in app.js");
const instrumented = src.replace(
  anchor,
  'globalThis.__TEST_API__ = { state, listenJobProgress, refreshLatencyState, startBrowserDualCapture, stopBrowserDualCapture, loadLatencySession };'
);

const revokedUrls = [];
let blobSeq = 0;
let activeFetch = async () => ({ ok: true, status: 200, json: async () => ({}) });
const fakeElems = new Map();
function makeEl(id) {
  return {
    id,
    value: "",
    textContent: "",
    innerHTML: "",
    hidden: false,
    disabled: false,
    style: {},
    dataset: {},
    classList: { add() {}, remove() {}, toggle() {}, contains() { return false; } },
    addEventListener() {},
    querySelector() { return makeEl("child"); },
    querySelectorAll() { return []; },
    getContext() { return null; },
    appendChild() {},
    replaceChildren() {},
    setAttribute() {},
    getAttribute() { return ""; },
  };
}
const documentStub = {
  documentElement: { setAttribute() {}, dataset: {} },
  body: makeEl("body"),
  getElementById(id) {
    if (!fakeElems.has(id)) fakeElems.set(id, makeEl(id));
    return fakeElems.get(id);
  },
  querySelector() { return null; },
  querySelectorAll() { return []; },
  createElement(tag) { return makeEl(tag); },
  addEventListener() {},
};

const esInstances = [];
class FakeEventSource {
  constructor(url) {
    this.url = url;
    this.listeners = {};
    this.closed = false;
    esInstances.push(this);
  }
  addEventListener(ev, fn) { (this.listeners[ev] ||= []).push(fn); }
  emit(ev, data) { for (const fn of (this.listeners[ev] || [])) fn(data); }
  close() { this.closed = true; }
}

const stoppedTracks = [];
const sandbox = {
  console,
  setTimeout,
  clearTimeout,
  setInterval,
  clearInterval,
  Promise,
  Math,
  Date,
  Number,
  String,
  Boolean,
  Array,
  Object,
  Set,
  Map,
  JSON,
  Error,
  Float32Array,
  Int16Array,
  Uint8Array,
  ArrayBuffer,
  DataView,
  encodeURIComponent,
  decodeURIComponent,
  performance: { now: () => Date.now() },
  Blob: class FakeBlob { constructor(parts, opts) { this.parts = parts; this.type = opts?.type || ""; } },
  URL: {
    createObjectURL() { return `blob:test/${++blobSeq}`; },
    revokeObjectURL(u) { revokedUrls.push(u); },
  },
  EventSource: FakeEventSource,
  localStorage: { getItem: () => null, setItem() {} },
  location: { hash: "", protocol: "http:", hostname: "127.0.0.1", pathname: "/", search: "" },
  history: { replaceState() {}, pushState() {} },
  navigator: { mediaDevices: { getUserMedia: null } },
  document: documentStub,
  fetch: (...args) => activeFetch(...args),
};
sandbox.window = sandbox;
sandbox.globalThis = sandbox;

vm.runInNewContext(instrumented, sandbox, { filename: "app.js" });
const api = sandbox.__TEST_API__;
assert(api && api.state, "__TEST_API__ not exported");

(async () => {
  // 1. Browser dual-mic session cap (12): 14 captures must revoke 4 Blob URLs AND prune evicted sessions from history
  api.state.mode = "static";
  api.state.latency.browserSessions = [];
  api.state.latency.history = [];
  const sampleChunk = new Float32Array(480);
  sampleChunk.fill(0.1);
  for (let i = 0; i < 14; i++) {
    const inProc = { onaudioprocess: () => {}, disconnect() {} };
    const outProc = { onaudioprocess: () => {}, disconnect() {} };
    const inChunks = [new Float32Array(sampleChunk)];
    const outChunks = [new Float32Array(sampleChunk)];
    api.state.latency.browserActiveRec = {
      ctx: { close: async () => {} },
      sampleRate: 48000,
      inStream: { getTracks: () => [{ stop() {} }] },
      outStream: { getTracks: () => [{ stop() {} }] },
      inSrc: { disconnect() {} },
      outSrc: { disconnect() {} },
      inProc,
      outProc,
      silentGain: { disconnect() {} },
      inChunks,
      outChunks,
      timer: null,
      condition: { system_name: `sys_${i}` },
    };
    await api.stopBrowserDualCapture();
    assert.strictEqual(inProc.onaudioprocess, null, "inProc.onaudioprocess not cleared");
    assert.strictEqual(outProc.onaudioprocess, null, "outProc.onaudioprocess not cleared");
    assert.strictEqual(inChunks.length, 0, "inChunks not drained");
    assert.strictEqual(outChunks.length, 0, "outChunks not drained");
  }
  assert.strictEqual(api.state.latency.browserSessions.length, 12, "browserSessions not capped at 12");
  assert.strictEqual(api.state.latency.history.length, 12, "evicted browser sessions leaked in state.latency.history");
  assert.strictEqual(revokedUrls.length, 4, "expected 4 revoked Blob URLs for 2 evicted sessions");
  const historyIds = new Set(api.state.latency.history.map((s) => s.id));
  const liveIds = new Set(api.state.latency.browserSessions.map((s) => s.id));
  assert.deepStrictEqual([...historyIds].sort(), [...liveIds].sort(), "history IDs diverged from live browserSessions");

  // 2. startBrowserDualCapture partial getUserMedia failure must stop already-opened mic stream tracks and clear _browserStarting
  documentStub.getElementById("latencyInputDev").value = "dev_in";
  documentStub.getElementById("latencyOutputDev").value = "dev_out";
  let openCalls = 0;
  sandbox.navigator.mediaDevices.getUserMedia = async () => {
    openCalls++;
    if (openCalls === 1) {
      return { getTracks: () => [{ stop() { stoppedTracks.push("in_track_1"); } }] };
    }
    throw new Error("second device busy");
  };
  await api.startBrowserDualCapture();
  assert.strictEqual(api.state.latency._browserStarting, false, "_browserStarting stuck true after error");
  assert.deepStrictEqual(stoppedTracks, ["in_track_1"], "first stream track leaked when second getUserMedia rejected");

  // 3. refreshLatencyState must serialize concurrent calls via _stateInFlight
  api.state.mode = "server";
  api.state.latency._stateInFlight = false;
  let stateFetchCount = 0;
  let releaseStateFetch = null;
  activeFetch = async (url) => {
    assert.strictEqual(url, "/api/latency/state");
    stateFetchCount++;
    await new Promise((r) => { releaseStateFetch = r; });
    return { ok: true, status: 200, json: async () => ({ status: "idle" }) };
  };
  const p1 = api.refreshLatencyState();
  const p2 = api.refreshLatencyState();
  assert.strictEqual(stateFetchCount, 1, "concurrent refreshLatencyState calls were not deduplicated");
  releaseStateFetch();
  await Promise.all([p1, p2]);
  assert.strictEqual(api.state.latency._stateInFlight, false, "_stateInFlight not reset in finally");

  // 4. listenJobProgress: SSE error falls back to polling, ignores late SSE progress after settled, and rejects on 404
  let progressEvents = 0;
  let pollFetchCalls = 0;
  activeFetch = async (url) => {
    assert.strictEqual(url, "/api/jobs/job_404");
    pollFetchCalls++;
    return { ok: false, status: 404, json: async () => ({}) };
  };
  const jobPromise = api.listenJobProgress("job_404", () => { progressEvents++; });
  const es = esInstances[esInstances.length - 1];
  es.emit("progress", { data: JSON.stringify({ pct: 10 }) });
  assert.strictEqual(progressEvents, 1);
  es.emit("error", {}); // trigger fallback to polling
  assert.strictEqual(es.closed, true, "EventSource not closed on fallback");
  await assert.rejects(jobPromise, /expired or not found/i);
  assert.strictEqual(pollFetchCalls, 1);
  // Late SSE progress event after rejection must be ignored
  es.emit("progress", { data: JSON.stringify({ pct: 99 }) });
  assert.strictEqual(progressEvents, 1, "late SSE progress event fired after settled");

  console.log("JS_RUNTIME_HARDENING_OK");
})().catch((err) => {
  console.error(err);
  process.exit(1);
});
"""
            proc = subprocess.run(
                [node_bin, "-e", harness, str(app_js)],
                capture_output=True,
                text=True,
                timeout=15,
            )
            self.assertEqual(
                proc.returncode,
                0,
                f"JS runtime hardening harness failed:\nSTDOUT:\n{proc.stdout}\nSTDERR:\n{proc.stderr}",
            )
            self.assertIn("JS_RUNTIME_HARDENING_OK", proc.stdout)

    def test_open_in_file_manager_and_batch_export_buttons(self) -> None:
        from PySide6.QtCore import QCoreApplication, QEvent, QThread
        from PySide6.QtWidgets import QApplication
        from vc_eval.badcase_miner import export_badcase_bundle
        from vc_eval.gui.tab_batch import BatchTab
        from vc_eval.net_env import open_in_file_manager
        from vc_eval.scoring import SampleEvalResult

        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            html_file = root / "batch_report_test.html"
            xlsx_file = root / "batch_report_test_workbook.xlsx"
            missing_html = root / "missing.html"
            new_dir = root / "results_new"
            html_file.write_text("<html>ok</html>", encoding="utf-8")
            xlsx_file.write_bytes(b"PK\x03\x04fake")

            # 1. Existing file must NOT raise FileExistsError on Windows or macOS
            with mock.patch("vc_eval.net_env.sys.platform", "win32"), mock.patch("vc_eval.net_env.os.startfile") as spy_start:
                self.assertTrue(open_in_file_manager(html_file))
                spy_start.assert_called_once_with(str(html_file.resolve()))
                self.assertTrue(open_in_file_manager(xlsx_file))
                self.assertEqual(spy_start.call_count, 2)

            with mock.patch("vc_eval.net_env.sys.platform", "darwin"), mock.patch("vc_eval.net_env.subprocess.Popen") as spy_popen:
                self.assertTrue(open_in_file_manager(html_file))
                spy_popen.assert_called_once_with(["open", str(html_file.resolve())], start_new_session=True)

            # 2. Nonexistent file path must return False without creating a bogus directory
            self.assertFalse(open_in_file_manager(missing_html))
            self.assertFalse(missing_html.exists())

            # 3. Nonexistent directory is created and opened
            with mock.patch("vc_eval.net_env.sys.platform", "darwin"), mock.patch("vc_eval.net_env.subprocess.Popen") as spy_popen:
                self.assertTrue(open_in_file_manager(new_dir))
                self.assertTrue(new_dir.is_dir())
                spy_popen.assert_called_once_with(["open", str(new_dir.resolve())], start_new_session=True)

            # 4. export_badcase_bundle tolerates a corrupt clip alongside a valid clip
            good_wav = root / "good.wav"
            bad_wav = root / "bad.wav"
            _make_sine_wav(good_wav, sr=16000, sec=1.2)
            bad_wav.write_bytes(b"not a real wav")
            good_res = SampleEvalResult(
                name="SysA/good.wav",
                group="SysA",
                is_source=False,
                path=str(good_wav),
                total_score=3.2,
                dsp={"duration_sec": 1.2},
            )
            bad_res = SampleEvalResult(
                name="SysA/bad.wav",
                group="SysA",
                is_source=False,
                path=str(bad_wav),
                total_score=1.5,
                dsp={"duration_sec": 1.0},
            )
            bc_out = export_badcase_bundle([bad_res, good_res], root / "bc_bundle", top_k=2)
            self.assertEqual(bc_out["exported_count"], 1)
            self.assertTrue(Path(bc_out["manifest_json"]).is_file())

            # 5. BatchTab buttons: HTML/Workbook open cleanly; Badcases exports asynchronously & cleans up QThread
            app = QApplication.instance() or QApplication([])
            tab = BatchTab(
                cfg={},
                get_weights_fn=lambda: {},
                get_engines_fn=lambda: {},
                get_language_fn=lambda: "zh",
            )
            try:
                tab._last_html_path = str(html_file)
                tab._last_workbook_path = str(xlsx_file)
                tab.btn_open_html.setEnabled(True)
                tab.btn_open_wb.setEnabled(True)
                tab.results = [bad_res, good_res]
                tab.btn_export_badcases.setEnabled(True)

                with mock.patch("vc_eval.gui.tab_batch.open_in_file_manager", return_value=True) as spy_open, mock.patch(
                    "vc_eval.gui.tab_batch.QMessageBox.warning"
                ) as spy_warn, mock.patch("vc_eval.gui.tab_batch.QMessageBox.information") as spy_info:
                    tab._open_html_report()
                    tab._open_workbook()
                    self.assertEqual(spy_open.call_count, 2)
                    self.assertEqual(spy_warn.call_count, 0)

                    with mock.patch("vc_eval.gui.tab_batch.ROOT_DIR", root):
                        tab._export_badcases()
                        worker = tab._badcase_worker
                        self.assertIsNotNone(worker)
                        self.assertFalse(tab.btn_export_badcases.isEnabled())
                        self.assertTrue(worker.wait(5000))
                        app.processEvents()
                        QCoreApplication.sendPostedEvents(None, QEvent.DeferredDelete)
                        app.processEvents()
                    self.assertIsNone(tab._badcase_worker)
                    self.assertTrue(tab.btn_export_badcases.isEnabled())
                    self.assertEqual(spy_info.call_count, 1)
                    self.assertEqual(spy_open.call_count, 3)
                    self.assertEqual(len(tab.findChildren(QThread)), 0)
            finally:
                tab.close()
                tab.deleteLater()
                QCoreApplication.sendPostedEvents(None, QEvent.DeferredDelete)
                app.processEvents()


if __name__ == "__main__":
    unittest.main()
