"""Deterministic offline unit & integration tests for Perceptual Rank Alignment and Web Arena."""

from __future__ import annotations

import copy
import http.client
import json
import subprocess
import sys
import tempfile
import threading
import time
import unittest
import urllib.error
import urllib.request
import uuid
import wave
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

import numpy as np
import yaml

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from vc_eval.audio_io import AudioData, compute_dsp_stats, load_audio_multi
from vc_eval.human_aligner import diagnose_rank_disagreements, optimize_perceptual_rank_profile
from vc_eval.rank_audit import run_perceptual_rank_audit
from vc_eval.scoring import SampleEvalResult, _robust_weighted_avg, _robust_weighted_avg_with_diag, compute_scores
from vc_eval.web.server import create_web_server
from vc_eval.web.showcase import export_static_web_arena


def _write_test_wav(path: Path, freq: float = 220.0, dur_sec: float = 0.6, sr: int = 16000) -> bytes:
    n = int(sr * dur_sec)
    t = np.arange(n, dtype=np.float32) / float(sr)
    env = np.maximum(0.0, np.sin(np.pi * np.linspace(0.0, 1.0, n, dtype=np.float32))) ** 0.5
    wav = (0.25 * np.sin(2.0 * np.pi * freq * t) * env).astype(np.float32)
    pcm = (np.clip(wav, -1.0, 1.0) * 32767.0).astype("<i2")
    path.parent.mkdir(parents=True, exist_ok=True)
    with wave.open(str(path), "wb") as wf:
        wf.setnchannels(1)
        wf.setsampwidth(2)
        wf.setframerate(sr)
        wf.writeframes(pcm.tobytes())
    return path.read_bytes()


def _encode_multipart(fields: Dict[str, str], files: List[Tuple[str, str, bytes]]) -> Tuple[bytes, str]:
    boundary = f"----VCEvalBoundary{uuid.uuid4().hex[:12]}"
    chunks: List[bytes] = []
    for k, v in fields.items():
        chunks.append(
            f"--{boundary}\r\nContent-Disposition: form-data; name=\"{k}\"\r\n\r\n{v}\r\n".encode("utf-8")
        )
    for field_name, filename, data in files:
        chunks.append(
            (
                f"--{boundary}\r\n"
                f"Content-Disposition: form-data; name=\"{field_name}\"; filename=\"{filename}\"\r\n"
                f"Content-Type: audio/wav\r\n\r\n"
            ).encode("utf-8")
            + data
            + b"\r\n"
        )
    chunks.append(f"--{boundary}--\r\n".encode("utf-8"))
    return b"".join(chunks), f"multipart/form-data; boundary={boundary}"


def _make_scoring_sample(
    name: str,
    *,
    is_source: bool = False,
    dsp_overrides: Optional[Dict[str, Any]] = None,
    raw_overrides: Optional[Dict[str, Any]] = None,
) -> SampleEvalResult:
    dsp = {
        "orig_sr": 48000,
        "duration_sec": 4.0,
        "rms_db": -22.0,
        "active_rms_db": -21.0,
        "peak_db": -3.0,
        "clip_pct": 0.0,
        "noise_floor_db": -68.0,
        "effective_bw98_hz": 7400.0,
        "mid_hnr_db": 2.2,
        "mid_hnr_p20_db": 1.2,
        "wet_smear_pct": 5.0,
        "wet_smear_sec": 0.08,
        "band_low_60_300_pct": 30.0,
        "band_mid_300_3k_pct": 56.0,
        "band_high_3k_7k5_pct": 14.0,
        "f0_median_hz": 180.0,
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
        "utmosv2_min": 3.74,
        "scoreq_mos": 4.08,
        "scoreq_p20": 3.88,
        "scoreq_min": 3.70,
        "distillmos_mos": 4.06,
        "distillmos_p20": 3.90,
        "distillmos_min": 3.72,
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
        "src_speaker_sim": None if is_source else 0.15,
        "redimnet2_src_sim": None if is_source else 0.17,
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
    return SampleEvalResult(name=name, path=f"{name}.wav", is_source=is_source, dsp=dsp, raw_metrics=raw)


class _FastFakeEvaluator:
    """Offline deterministic evaluator avoiding heavy ML downloads during Web API integration tests."""

    def __init__(self, cfg: dict, selected_engines: Optional[dict] = None, language: str = "zh") -> None:
        self.cfg = cfg
        self.selected_engines = selected_engines or {}
        self.language = language
        self.accel_info = {"summary_badge": "CPU (Offline Test)"}

    def evaluate_items(
        self,
        items: List[Dict[str, Optional[str]]],
        progress_cb=None,
        include_source_baseline: bool = True,
        event_cb=None,
    ) -> List[SampleEvalResult]:
        if progress_cb:
            progress_cb(15, "Loading audio...")
        if event_cb:
            event_cb({"type": "engine_start", "key": "utmosv2", "name": "UTMOSv2", "pct": 35, "status": "running"})

        results: List[SampleEvalResult] = []
        src_res: Optional[SampleEvalResult] = None
        first_src_path = next((it.get("source_path") for it in items if it.get("source_path")), None)
        if include_source_baseline and first_src_path:
            orig_s, w16_s, _, osr_s = load_audio_multi(first_src_path)
            aud_s = AudioData(
                path=str(first_src_path),
                name=Path(first_src_path).stem,
                waveform_16k=w16_s,
                waveform_orig=orig_s,
                orig_sr=osr_s,
                duration_sec=round(len(w16_s) / 16000.0, 2),
                wav16k_path=str(first_src_path),
                wav48k_path=str(first_src_path),
            )
            dsp_s = compute_dsp_stats(aud_s)
            src_res = SampleEvalResult(
                name=Path(first_src_path).stem,
                path=str(first_src_path),
                is_source=True,
                dsp=dsp_s,
                raw_metrics={
                    "utmosv2_mos": 3.45,
                    "utmosv2_p20": 3.20,
                    "scoreq_mos": 3.50,
                    "nisqa_mos": 3.55,
                    "dns_bak": 3.10,
                    "dns_ovr": 3.25,
                    "dns_sig": 3.70,
                    "qwen3_asr_err": 0.02,
                },
            )
            compute_scores(src_res, self.cfg)
            results.append(src_res)

        for idx, it in enumerate(items):
            p = str(it["path"])
            orig, w16, _, osr = load_audio_multi(p)
            aud = AudioData(
                path=p,
                name=str(it.get("name") or Path(p).stem),
                waveform_16k=w16,
                waveform_orig=orig,
                orig_sr=osr,
                duration_sec=round(len(w16) / 16000.0, 2),
                wav16k_path=p,
                wav48k_path=p,
            )
            dsp = compute_dsp_stats(aud)
            boost = 0.75 if idx == 0 else -0.45
            res = SampleEvalResult(
                name=str(it.get("name") or Path(p).stem),
                path=p,
                is_source=False,
                dsp=dsp,
                raw_metrics={
                    "utmosv2_mos": round(3.65 + boost, 3),
                    "utmosv2_p20": round(3.45 + boost, 3),
                    "scoreq_mos": round(3.60 + boost, 3),
                    "nisqa_mos": round(3.75 + boost, 3),
                    "dns_bak": round(3.85 + boost * 0.5, 3),
                    "dns_ovr": round(3.65 + boost * 0.5, 3),
                    "dns_sig": round(3.80 + boost * 0.5, 3),
                    "qwen3_asr_err": 0.01 if idx == 0 else 0.08,
                    "src_speaker_sim": 0.16,
                    "redimnet2_src_sim": 0.18,
                    "timbre_consistency_mean": 0.90 if idx == 0 else 0.78,
                    "prosody_f0_corr": 0.85 if idx == 0 else 0.62,
                    "prosody_energy_corr": 0.88 if idx == 0 else 0.70,
                },
            )
            compute_scores(res, self.cfg, source_ref=src_res)
            results.append(res)

        if event_cb:
            event_cb({"type": "engine_done", "key": "utmosv2", "name": "UTMOSv2", "pct": 92, "status": "done"})
        if progress_cb:
            progress_cb(100, "Done")
        return results


class TestWebAndRank(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        with open(ROOT / "config.yaml", "r", encoding="utf-8") as fh:
            cls.cfg = yaml.safe_load(fh)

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

    def test_rank_audit_12_of_12_and_zero_drift(self) -> None:
        rep1 = run_perceptual_rank_audit(copy.deepcopy(self.cfg))
        rep2 = run_perceptual_rank_audit(copy.deepcopy(self.cfg))

        self.assertTrue(rep1["ok"])
        self.assertEqual(rep1["passed"], 12)
        self.assertEqual(rep1["total"], 12)
        self.assertEqual(rep1["kendall_tau"], 1.0)
        self.assertEqual(rep1["pairwise_agreement_pct"], 100.0)
        self.assertEqual(rep1["repeatability_drift"], 0.0)
        self.assertEqual(len(rep1["cases"]), 12)

        for c1, c2 in zip(rep1["cases"], rep2["cases"]):
            self.assertTrue(c1["passed"], f"Archetype failed: {c1['id']} ({c1['rationale']})")
            self.assertGreater(c1["better_score"], c1["worse_score"])
            self.assertGreater(c1["margin"], 0.0)
            self.assertEqual(c1["better_score"], c2["better_score"])
            self.assertEqual(c1["worse_score"], c2["worse_score"])

    def test_robust_weighted_avg_and_coincidence_guard(self) -> None:
        # 1. Outlier dampening when 2+ peers cluster tightly and 1 engine hallucinates far away
        parts = [(0.32, 4.18), (0.24, 4.12), (0.20, 1.85)]
        score_rob, spread, outliers = _robust_weighted_avg_with_diag(
            parts,
            outlier_dampen_threshold=0.85,
            outlier_peer_spread=0.45,
            outlier_weight_scale=0.35,
            engine_names=["utmos", "scoreq", "distillmos"],
        )
        naive = (0.32 * 4.18 + 0.24 * 4.12 + 0.20 * 1.85) / (0.32 + 0.24 + 0.20)
        self.assertIsNotNone(score_rob)
        self.assertGreater(score_rob, naive + 0.20)
        self.assertEqual(outliers, ["distillmos"])
        self.assertAlmostEqual(spread, 4.18 - 1.85, places=3)
        self.assertEqual(_robust_weighted_avg(parts), score_rob)

        # No dampening when remaining peers do NOT cluster within outlier_peer_spread
        wide_parts = [(0.35, 4.20), (0.35, 3.00), (0.30, 1.50)]
        _s_w, _sp_w, out_w = _robust_weighted_avg_with_diag(
            wide_parts,
            outlier_dampen_threshold=0.85,
            outlier_peer_spread=0.45,
            outlier_weight_scale=0.35,
            engine_names=["a", "b", "c"],
        )
        self.assertEqual(out_w, [])

        # 2. Worst-window salience & cross-signal coincidence guard
        clean = _make_scoring_sample("Clean")
        glitched = _make_scoring_sample(
            "Glitched",
            dsp_overrides={"metallic_harshness_index": 64.0, "chunk_click_count": 4},
            raw_overrides={"utmosv2_p20": 1.85, "utmosv2_min": 1.65, "scoreq_p20": 2.05},
        )
        src_ref = _make_scoring_sample("Source", is_source=True)
        compute_scores(src_ref, self.cfg)
        compute_scores(clean, self.cfg, source_ref=src_ref)
        compute_scores(glitched, self.cfg, source_ref=src_ref)

        diag_src = src_ref.raw_metrics.get("rank_diagnostics") or {}
        diag_clean = clean.raw_metrics.get("rank_diagnostics") or {}
        diag_gl = glitched.raw_metrics.get("rank_diagnostics") or {}

        self.assertEqual(diag_src.get("coincidence_penalty"), 0.0)
        self.assertEqual(diag_clean.get("coincidence_penalty"), 0.0)
        self.assertGreater(diag_gl.get("coincidence_penalty", 0.0), 0.0)
        self.assertLessEqual(diag_gl.get("coincidence_penalty", 0.0), 0.35)
        self.assertIn("metallic", diag_gl.get("coincidence_triggers", []))
        self.assertIn("click", diag_gl.get("coincidence_triggers", []))
        self.assertGreater(diag_gl.get("salience_tail_drop", 0.0), 1.5)
        # v0.70.0 tonal (zh) G1 weights raise distillmos (0.55) over English-centric UTMOSv2/SCOREQ;
        # glitched sample with unchanged distillmos still trails clean by > 0.30 (and > 0.35 in en)
        self.assertGreater(clean.total_score, glitched.total_score + 0.30)

    def test_human_aligner_diagnose_and_optimize_profile(self) -> None:
        # Synthetic records where SampleB has inflated acoustic/nisqa, while human strongly prefers SampleA (naturalness + stability)
        records = [
            {
                "name": "SampleA",
                "total_score": 3.85,
                "dim_naturalness": 4.55,
                "dim_acoustic": 3.10,
                "dim_intelligibility": 4.20,
                "dim_stability": 4.40,
                "eng_utmos": 4.55,
                "eng_nisqa": 3.05,
                "dsp_penalty_breakdown": {"click_pen": 0.0},
            },
            {
                "name": "SampleB",
                "total_score": 3.98,
                "dim_naturalness": 3.40,
                "dim_acoustic": 4.85,
                "dim_intelligibility": 4.10,
                "dim_stability": 3.45,
                "eng_utmos": 3.35,
                "eng_nisqa": 4.90,
                "dsp_penalty_breakdown": {"click_pen": 0.0},
            },
            {
                "name": "SampleC",
                "total_score": 3.30,
                "dim_naturalness": 3.20,
                "dim_acoustic": 3.35,
                "dim_intelligibility": 3.40,
                "dim_stability": 3.25,
                "eng_utmos": 3.20,
                "eng_nisqa": 3.35,
                "dsp_penalty_breakdown": {"click_pen": 0.25},
            },
        ]
        votes = [
            ("SampleA", "SampleB", "A"),
            ("SampleA", "SampleC", "A"),
            ("SampleB", "SampleC", "A"),
        ]

        diag = diagnose_rank_disagreements(votes, records, self.cfg)
        self.assertTrue(diag["ok"])
        self.assertEqual(diag["matched_pairs"], 3)
        self.assertEqual(diag["inversion_count"], 1)
        self.assertEqual(diag["inversions"][0]["human_winner"], "SampleA")
        self.assertEqual(diag["inversions"][0]["human_loser"], "SampleB")
        self.assertEqual(diag["inversions"][0]["responsible_dimension"], "acoustic")
        self.assertTrue(len(diag["leave_one_engine_out"]) >= 1)
        harmful_names = [h["engine"] for h in diag["harmful_engines"]]
        self.assertIn("nisqa", harmful_names)

        opt = optimize_perceptual_rank_profile(votes, records, self.cfg)
        self.assertTrue(opt["ok"])
        self.assertIn("new_weights", opt)
        self.assertAlmostEqual(sum(opt["new_weights"].values()), 1.0, places=3)
        self.assertGreaterEqual(opt["after"]["pairwise_agreement_pct"], opt["before"]["pairwise_agreement_pct"])
        self.assertGreater(opt["new_weights"]["naturalness"], opt["old_weights"]["naturalness"])

    def test_web_server_api_media_range_traversal_vote_and_eval(self) -> None:
        with tempfile.TemporaryDirectory() as tmp_dir:
            td = Path(tmp_dir)
            media_dir = td / "media"
            votes_path = td / "votes.jsonl"
            jobs_dir = td / "jobs"

            srv = create_web_server(
                host="127.0.0.1",
                port=0,
                media_dir=media_dir,
                votes_path=votes_path,
                jobs_dir=jobs_dir,
                evaluator_factory=_FastFakeEvaluator,
            )
            port = srv.server_address[1]
            t = threading.Thread(target=srv.serve_forever, daemon=True)
            t.start()
            conn_ka = http.client.HTTPConnection("127.0.0.1", port, timeout=15)

            def _req(method: str, path: str, body: Optional[bytes] = None, headers: Optional[Dict[str, str]] = None) -> Tuple[int, Any, bytes]:
                conn_ka.request(method, path, body=body, headers=headers or {})
                resp = conn_ka.getresponse()
                raw = resp.read()
                return resp.status, resp.headers, raw

            try:
                # 1. Static SPA assets + /static_data.js contract
                for p in ("/", "/styles.css", "/app.js", "/static_data.js"):
                    st, _hdrs, raw = _req("GET", p)
                    self.assertEqual(st, 200, f"Failed GET {p}")
                    body = raw.decode("utf-8")
                    if p == "/static_data.js":
                        self.assertIn("window.__VC_EVAL_STATIC_DATA__ = null", body)

                # 2. GET /api/health
                st, _hdrs, raw = _req("GET", "/api/health")
                self.assertEqual(st, 200)
                health = json.loads(raw.decode("utf-8"))
                self.assertTrue(health["ok"])
                self.assertEqual(health["mode"], "server")
                self.assertEqual(health["rank_audit_summary"]["passed"], 12)
                self.assertEqual(health["rank_audit_summary"]["kendall_tau"], 1.0)

                # 3. GET /api/showcase
                st, _hdrs, raw = _req("GET", "/api/showcase")
                self.assertEqual(st, 200)
                sc = json.loads(raw.decode("utf-8"))
                self.assertIn("brand", sc)
                self.assertEqual(len(sc["scenarios"]), 4)
                first_sc = sc["scenarios"][0]
                self.assertIn("source", first_sc)
                self.assertEqual(len(first_sc["source"]["waveform"]), 96)
                ours = next(c for c in first_sc["candidates"] if c["is_ours"])
                self.assertEqual(ours["rank"], 1)
                self.assertEqual(len(ours["waveform"]), 96)
                core_11 = {
                    "utmos", "distillmos", "scoreq", "nisqa", "dnsmos", "dnsmos_pro",
                    "squim", "qwen3_asr", "redimnet2", "speaker", "emotion",
                }
                for sc_item in sc["scenarios"]:
                    for cand in sc_item["candidates"]:
                        self.assertTrue(
                            core_11.issubset(set(cand.get("engine_scores", {}).keys())),
                            f"Missing core engine_scores in {sc_item['id']}:{cand['id']}",
                        )
                        self.assertIn("rank_diagnostics", cand)

                # 3b. GET /api/engines (21 engines catalog + 12 veto guards)
                st, _hdrs, raw = _req("GET", "/api/engines")
                self.assertEqual(st, 200)
                eng_cat = json.loads(raw.decode("utf-8"))
                self.assertTrue(eng_cat["ok"])
                self.assertEqual(eng_cat["summary"]["core"], 11)
                self.assertEqual(eng_cat["summary"]["specialty"], 4)
                self.assertEqual(eng_cat["summary"]["legacy"], 7)
                self.assertEqual(eng_cat["summary"]["total"], 22)
                self.assertEqual(len(eng_cat["engines"]), 22)
                self.assertEqual(len(eng_cat["groups"]), 4)
                self.assertGreaterEqual(len(eng_cat["veto_rules"]), 10)
                legacy_items = [e for e in eng_cat["engines"] if e.get("tier") == "legacy"]
                self.assertEqual(len(legacy_items), 7)
                for leg in legacy_items:
                    self.assertTrue(leg.get("replaced_by"), f"Missing replaced_by on {leg['key']}")
                    self.assertTrue(leg.get("evolution_reason", {}).get("zh"), f"Missing evolution_reason on {leg['key']}")

                # 4. GET /api/media/<sid>/<file> (200 + Range 206 + traversal block)
                st, hdrs, full_wav = _req("GET", ours["audio_url"])
                self.assertEqual(st, 200)
                self.assertEqual(hdrs.get("Accept-Ranges"), "bytes")
                self.assertTrue(full_wav.startswith(b"RIFF"))

                st, hdrs, chunk = _req("GET", ours["audio_url"], headers={"Range": "bytes=0-127"})
                self.assertEqual(st, 206)
                self.assertEqual(hdrs.get("Content-Range"), f"bytes 0-127/{len(full_wav)}")
                self.assertEqual(chunk, full_wav[:128])

                for bad_path in (
                    "/api/media/../../config.yaml",
                    f"/api/media/{first_sc['id']}/%2e%2e/secret.wav",
                    f"/api/media/{first_sc['id']}/does_not_exist.wav",
                ):
                    st_bad, _h_bad, _r_bad = _req("GET", bad_path)
                    self.assertIn(st_bad, (400, 403, 404), f"Unexpected status {st_bad} for {bad_path}")

                # 5. GET /api/rank-audit
                st, _hdrs, raw = _req("GET", "/api/rank-audit")
                self.assertEqual(st, 200)
                ra = json.loads(raw.decode("utf-8"))
                self.assertTrue(ra["ok"])
                self.assertEqual(ra["passed"], 12)
                self.assertEqual(ra["kendall_tau"], 1.0)

                # 6. POST /api/blind/vote (aligned vote + dissenting vote)
                for cid in (ours["id"], next(c["id"] for c in first_sc["candidates"] if not c["is_ours"])):
                    st, _hdrs, raw = _req(
                        "POST",
                        "/api/blind/vote",
                        body=json.dumps({"scenario_id": first_sc["id"], "chosen_candidate_id": cid}).encode("utf-8"),
                        headers={"Content-Type": "application/json"},
                    )
                    self.assertEqual(st, 200)
                    v_res = json.loads(raw.decode("utf-8"))
                    self.assertTrue(v_res["ok"])
                self.assertEqual(v_res["total_votes"], 2)
                self.assertAlmostEqual(v_res["our_win_pct"], 50.0, places=1)
                self.assertIn("disagreement_diagnosis", v_res)

                # 7. POST /api/evaluate -> SSE /api/jobs/<id>/events + polling /api/jobs/<id>
                src_b = _write_test_wav(td / "src.wav", freq=150.0)
                c1_b = _write_test_wav(td / "cand1.wav", freq=220.0)
                c2_b = _write_test_wav(td / "cand2.wav", freq=310.0)

                # Reject bad extension
                bad_body, bad_ct = _encode_multipart({"language": "zh"}, [("samples", "evil.txt", b"hello")])
                st_b, _h_b, _r_b = _req("POST", "/api/evaluate", body=bad_body, headers={"Content-Type": bad_ct})
                self.assertEqual(st_b, 400)

                mp_body, mp_ct = _encode_multipart(
                    {"language": "zh", "content_type": "speech", "preset": "strict_naturalness"},
                    [("source", "source.wav", src_b), ("samples", "cand1.wav", c1_b), ("samples", "cand2.wav", c2_b)],
                )
                st, _hdrs, raw = _req("POST", "/api/evaluate", body=mp_body, headers={"Content-Type": mp_ct})
                self.assertEqual(st, 200)
                ev_init = json.loads(raw.decode("utf-8"))
                job_id = ev_init["job_id"]

                sse_events: List[Tuple[str, dict]] = []
                conn_sse = http.client.HTTPConnection("127.0.0.1", port, timeout=15)
                conn_sse.request("GET", f"/api/jobs/{job_id}/events")
                sse_resp = conn_sse.getresponse()
                self.assertEqual(sse_resp.status, 200)
                cur_ev = "message"
                while True:
                    try:
                        raw_line = sse_resp.fp.readline()
                    except (ConnectionResetError, BrokenPipeError):
                        break
                    if not raw_line:
                        break
                    line = raw_line.decode("utf-8", errors="replace").rstrip("\r\n")
                    if line.startswith("event:"):
                        cur_ev = line[len("event:") :].strip()
                    elif line.startswith("data:"):
                        sse_events.append((cur_ev, json.loads(line[len("data:") :].strip())))
                        if cur_ev in ("done", "error"):
                            break
                conn_sse.close()

                ev_names = [e[0] for e in sse_events]
                self.assertIn("done", ev_names, f"SSE events did not finish cleanly: {sse_events}")
                done_payload = next(p for n, p in sse_events if n == "done")
                self.assertTrue(done_payload["ok"])
                self.assertEqual(len(done_payload["samples"]), 3)
                self.assertIn("certificate", done_payload)
                self.assertEqual(done_payload["certificate"]["preset"], "flagship")
                vc_samples = [s for s in done_payload["samples"] if not s["is_source"]]
                self.assertEqual({s["rank"] for s in vc_samples}, {1, 2})
                for s in done_payload["samples"]:
                    self.assertEqual(len(s["waveform"]), 96)

                st, _hdrs, raw = _req("GET", f"/api/jobs/{job_id}")
                self.assertEqual(st, 200)
                poll_res = json.loads(raw.decode("utf-8"))
                self.assertEqual(poll_res["status"], "done")
                self.assertEqual(len(poll_res["result"]["samples"]), 3)
            finally:
                conn_ka.close()
                srv.shutdown()
                srv.server_close()

    def test_export_static_web_arena(self) -> None:
        with tempfile.TemporaryDirectory() as tmp_dir:
            out_dir = Path(tmp_dir) / "static_arena"
            summary = export_static_web_arena(out_dir)
            self.assertEqual(summary["scenario_count"], 4)
            self.assertEqual(summary["media_count"], 16)
            for fname in ("index.html", "styles.css", "app.js", "static_data.js"):
                fp = out_dir / fname
                self.assertTrue(fp.is_file(), f"Missing exported file: {fname}")
                self.assertGreater(fp.stat().st_size, 100)

            js_txt = (out_dir / "static_data.js").read_text(encoding="utf-8")
            mode_line = 'window.__VC_EVAL_RUNTIME_MODE__ = "static";'
            self.assertIn(mode_line, js_txt)
            prefix = "window.__VC_EVAL_STATIC_DATA__ = "
            pos = js_txt.find(prefix)
            self.assertGreaterEqual(pos, 0)
            data = json.loads(js_txt[pos + len(prefix) :].rstrip(" ;\r\n"))
            idx_html = (out_dir / "index.html").read_text(encoding="utf-8")
            self.assertIn('<meta name="vc-eval-runtime-mode" content="static" />', idx_html)
            self.assertEqual(data["mode"], "static")
            self.assertEqual(len(data["scenarios"]), 4)
            self.assertEqual(data["rank_audit"]["passed"], 12)
            self.assertEqual(data["engines_catalog"]["summary"]["total"], 22)
            self.assertGreaterEqual(len(data["engines_catalog"]["veto_rules"]), 10)
            for sc in data["scenarios"]:
                self.assertTrue((out_dir / sc["source"]["audio_url"]).is_file())
                for cand in sc["candidates"]:
                    self.assertTrue((out_dir / cand["audio_url"]).is_file())

    def test_cli_help_and_repo_ascii_hygiene(self) -> None:
        proc_help = subprocess.run(
            [sys.executable, str(ROOT / "scripts" / "web_app.py"), "--help"],
            cwd=str(ROOT),
            capture_output=True,
            text=True,
            timeout=15,
        )
        self.assertEqual(proc_help.returncode, 0, proc_help.stderr)
        self.assertIn("--export-static", proc_help.stdout)
        self.assertIn("--port", proc_help.stdout)

        proc_git = subprocess.run(
            ["git", "status", "--porcelain=v1", "-uall"],
            cwd=str(ROOT),
            capture_output=True,
            text=True,
            timeout=10,
        )
        self.assertEqual(proc_git.returncode, 0)

        proc_ls = subprocess.run(
            ["git", "ls-files"],
            cwd=str(ROOT),
            capture_output=True,
            text=True,
            timeout=10,
        )
        self.assertEqual(proc_ls.returncode, 0)
        all_paths = [ln.strip() for ln in proc_ls.stdout.splitlines() if ln.strip()]
        for ln in proc_git.stdout.splitlines():
            if len(ln) > 3:
                p = ln[3:].strip().strip('"')
                if p and p not in all_paths and not p.startswith("results/"):
                    all_paths.append(p)

        non_ascii = [p for p in all_paths if not p.isascii()]
        self.assertEqual(non_ascii, [], f"Non-ASCII filenames found: {non_ascii}")

        top_entries = {p.split("/", 1)[0] for p in all_paths}
        self.assertLessEqual(len(top_entries), 15, f"Root top-level entries > 15: {sorted(top_entries)}")

    def test_desktop_21_engine_svg_logos_and_gui_wiring(self) -> None:
        from PySide6.QtCore import QSize
        from PySide6.QtWidgets import QApplication

        import gui_app as gui_mod
        from vc_eval.engines import get_all_plugins
        from vc_eval.gui.eval_stage import LiveEvalStageWidget
        from vc_eval.gui.shell import make_engine_logo_icon, make_engine_logo_pixmap, resolve_engine_logo_key
        from vc_eval.gui.tab_compare import CompareTab
        from vc_eval.gui.tab_env import EnvModelsTab
        from vc_eval.scoring import compute_scores

        app = QApplication.instance() or QApplication([])
        plugins = get_all_plugins()
        self.assertEqual(len(plugins), 22)

        # 1. All 21 canonical keys + metric aliases render crisp 2x HiDPI SVG pixmaps/icons & hit cache
        for theme in ("light", "dark"):
            for p in plugins:
                k = p.spec.key
                self.assertEqual(resolve_engine_logo_key(k), k)
                px1 = make_engine_logo_pixmap(k, size=18, theme=theme)
                px2 = make_engine_logo_pixmap(k, size=18, theme=theme)
                self.assertFalse(px1.isNull(), f"Null pixmap for {k} ({theme})")
                self.assertEqual(px1.devicePixelRatio(), 2.0)
                self.assertIs(px1, px2)
                ic1 = make_engine_logo_icon(k, size=18, theme=theme)
                ic2 = make_engine_logo_icon(k, size=18, theme=theme)
                self.assertFalse(ic1.isNull(), f"Null icon for {k} ({theme})")
                self.assertIs(ic1, ic2)

        self.assertEqual(resolve_engine_logo_key("campp"), "speaker")
        self.assertEqual(resolve_engine_logo_key("prosody"), "speaker")
        self.assertEqual(resolve_engine_logo_key("dnsmos_pro"), "dnsmos_pro")
        self.assertEqual(resolve_engine_logo_key("utmosv2_mos"), "utmos")
        self.assertEqual(resolve_engine_logo_key("unknown_xyz"), "sing_pitch")

        # 2. EnvModelsTab Col 0 icons
        env_tab = EnvModelsTab(copy.deepcopy(self.cfg))
        self.assertEqual(env_tab.table.iconSize(), QSize(20, 20))
        self.assertGreaterEqual(env_tab.table.rowCount(), 11)
        for r in range(env_tab.table.rowCount()):
            it0 = env_tab.table.item(r, 0)
            self.assertIsNotNone(it0)
            self.assertFalse(it0.icon().isNull(), f"Missing icon on EnvModelsTab row {r}")
        env_tab.apply_theme("dark")
        env_tab.close()

        # 3. LiveEvalStageWidget 18x18 chip logos + theme switch
        stage = LiveEvalStageWidget()
        specs = [{"key": p.spec.key, "name": p.spec.name, "desc": p.spec.desc, "cuda": bool(p.spec.supports_cuda)} for p in plugins[:6]]
        stage.start_run(specs, sample_count=2)
        self.assertEqual(len(stage._chip_logo_map), 6)
        for k, lbl in stage._chip_logo_map.items():
            pm = lbl.pixmap()
            self.assertIsNotNone(pm, f"Missing pixmap on LiveEvalStage chip {k}")
            self.assertFalse(pm.isNull())
        stage.apply_theme("dark")
        stage.apply_theme("light")
        stage.stop_animations()
        stage.close()

        # 4. CompareTab EnginePickerDialog + _render_engine_breakdown_table icons
        cmp_tab = CompareTab(copy.deepcopy(self.cfg))
        self.assertEqual(len(cmp_tab.engine_checks), 22)
        for k, cb in cmp_tab.engine_checks.items():
            self.assertEqual(cb.iconSize(), QSize(18, 18))
            self.assertFalse(cb.icon().isNull(), f"Missing icon on EnginePickerDialog checkbox {k}")
        r0 = _make_scoring_sample("Source", is_source=True)
        r1 = _make_scoring_sample("CandidateA", is_source=False)
        compute_scores(r0, self.cfg)
        compute_scores(r1, self.cfg, source_ref=r0)
        cmp_tab.results = [r0, r1]
        cmp_tab._render_results()
        self.assertEqual(cmp_tab.tbl_eng.iconSize(), QSize(18, 18))
        self.assertGreater(cmp_tab.tbl_eng.rowCount(), 1)
        has_eng_icon = any(
            cmp_tab.tbl_eng.item(r_i, 0) is not None and not cmp_tab.tbl_eng.item(r_i, 0).icon().isNull()
            for r_i in range(cmp_tab.tbl_eng.rowCount())
        )
        self.assertTrue(has_eng_icon, "Expected at least one engine icon row in CompareTab.tbl_eng")
        cmp_tab.close()

        # 5. ScoringRulesAndWeightsDialog effective table icons
        dlg = gui_mod.ScoringRulesAndWeightsDialog(parent=None, cfg=copy.deepcopy(self.cfg), persist_config=False)
        self.assertEqual(dlg.tbl_eff.iconSize(), QSize(18, 18))
        self.assertGreater(dlg.tbl_eff.rowCount(), 0)
        self.assertFalse(dlg.tbl_eff.item(0, 1).icon().isNull())
        dlg.close()
        app.processEvents()

    def test_web_deployment_hardening_queue_token_cors_and_pages_ci(self) -> None:
        import time

        # 1. Verify .github/workflows/pages.yml structure & CLI --access-token
        pages_yml = ROOT / ".github" / "workflows" / "pages.yml"
        self.assertTrue(pages_yml.is_file(), "Missing .github/workflows/pages.yml")
        wf = yaml.safe_load(pages_yml.read_text(encoding="utf-8"))
        # Note: YAML 1.1 parses unquoted `on:` as boolean True or string 'on'
        on_block = wf.get("on") if "on" in wf else wf.get(True)
        self.assertIsInstance(on_block, dict)
        self.assertIn("main", on_block["push"]["branches"])
        self.assertIn("workflow_dispatch", on_block)
        build_steps = "\n".join(str(s.get("run") or "") + str(s.get("uses") or "") for s in wf["jobs"]["build"]["steps"])
        self.assertIn("--export-static _site", build_steps)
        self.assertIn("upload-pages-artifact", build_steps)
        deploy_steps = "\n".join(str(s.get("uses") or "") for s in wf["jobs"]["deploy"]["steps"])
        self.assertIn("deploy-pages", deploy_steps)

        proc_help = subprocess.run(
            [sys.executable, str(ROOT / "scripts" / "web_app.py"), "--help"],
            cwd=str(ROOT),
            capture_output=True,
            text=True,
            timeout=15,
        )
        self.assertEqual(proc_help.returncode, 0)
        self.assertIn("--access-token", proc_help.stdout)

        # 2. Verify access token guard, CORS preflight, 1-slot GPU queue serialization & temp job pruning
        active_lock = threading.Lock()
        active_cnt = 0
        max_active = 0
        job1_started = threading.Event()
        release_job1 = threading.Event()

        class _GatedSlowEvaluator(_FastFakeEvaluator):
            def evaluate_items(self, items, progress_cb=None, include_source_baseline=True, event_cb=None):
                nonlocal active_cnt, max_active
                with active_lock:
                    active_cnt += 1
                    max_active = max(max_active, active_cnt)
                    is_first = not job1_started.is_set()
                try:
                    if is_first:
                        job1_started.set()
                        release_job1.wait(timeout=8.0)
                    return super().evaluate_items(items, progress_cb=progress_cb, include_source_baseline=include_source_baseline, event_cb=event_cb)
                finally:
                    with active_lock:
                        active_cnt -= 1

        with tempfile.TemporaryDirectory() as tmp_dir:
            td = Path(tmp_dir)
            srv = create_web_server(
                host="127.0.0.1",
                port=0,
                media_dir=td / "media",
                votes_path=td / "votes.jsonl",
                jobs_dir=td / "jobs",
                evaluator_factory=_GatedSlowEvaluator,
                access_token="team-secret-42",
            )
            port = srv.server_address[1]
            th = threading.Thread(target=srv.serve_forever, daemon=True)
            th.start()
            conn = http.client.HTTPConnection("127.0.0.1", port, timeout=15)
            try:
                # Health reports auth_required=True; public endpoints stay accessible
                conn.request("GET", "/api/health")
                r_h = conn.getresponse()
                h_data = json.loads(r_h.read().decode("utf-8"))
                self.assertEqual(r_h.status, 200)
                self.assertTrue(h_data["auth_required"])

                conn.request("OPTIONS", "/api/evaluate")
                r_opt = conn.getresponse()
                r_opt.read()
                self.assertEqual(r_opt.status, 204)
                self.assertEqual(r_opt.getheader("Access-Control-Allow-Origin"), "*")
                self.assertIn("X-Access-Token", r_opt.getheader("Access-Control-Allow-Headers") or "")

                src_b = _write_test_wav(td / "src.wav", freq=150.0)
                c1_b = _write_test_wav(td / "cand1.wav", freq=220.0)
                mp_body, mp_ct = _encode_multipart(
                    {"language": "zh", "content_type": "speech", "preset": "fast"},
                    [("source", "src.wav", src_b), ("samples", "c1.wav", c1_b)],
                )

                # Missing / wrong token -> 401
                conn.request("POST", "/api/evaluate", body=mp_body, headers={"Content-Type": mp_ct})
                r_401a = conn.getresponse()
                r_401a.read()
                self.assertEqual(r_401a.status, 401)

                conn.request("POST", "/api/evaluate", body=mp_body, headers={"Content-Type": mp_ct, "X-Access-Token": "wrong"})
                r_401b = conn.getresponse()
                r_401b.read()
                self.assertEqual(r_401b.status, 401)

                # Valid token submits Job 1 (holds semaphore) + Job 2 (must queue at position 1)
                conn.request("POST", "/api/evaluate", body=mp_body, headers={"Content-Type": mp_ct, "X-Access-Token": "team-secret-42"})
                r_j1 = conn.getresponse()
                j1 = json.loads(r_j1.read().decode("utf-8"))
                self.assertEqual(r_j1.status, 200)
                jid1 = j1["job_id"]
                self.assertTrue(job1_started.wait(timeout=5.0))

                conn.request("POST", "/api/evaluate?token=team-secret-42", body=mp_body, headers={"Content-Type": mp_ct})
                r_j2 = conn.getresponse()
                j2 = json.loads(r_j2.read().decode("utf-8"))
                self.assertEqual(r_j2.status, 200)
                jid2 = j2["job_id"]

                # Poll Job 2 while Job 1 is running -> queued with queue_position == 1
                time.sleep(0.08)
                conn.request("GET", f"/api/jobs/{jid2}")
                r_q = conn.getresponse()
                q_state = json.loads(r_q.read().decode("utf-8"))
                self.assertEqual(q_state["status"], "queued")
                self.assertEqual(q_state["queue_position"], 1)

                release_job1.set()

                # Wait for both jobs to finish
                deadline = time.monotonic() + 12.0
                for jid in (jid1, jid2):
                    while time.monotonic() < deadline:
                        conn.request("GET", f"/api/jobs/{jid}")
                        st_j = json.loads(conn.getresponse().read().decode("utf-8"))
                        if st_j["status"] == "done":
                            break
                        time.sleep(0.05)
                    self.assertEqual(st_j["status"], "done")

                self.assertEqual(max_active, 1, "GPU semaphore failed to enforce single concurrency")
                self.assertTrue((td / "jobs" / jid1).is_dir())
                self.assertTrue((td / "jobs" / jid2).is_dir())

                # Prune expired jobs cleanly (max_jobs=1 keeps newest 1, deletes expired 1)
                pruned = srv._prune_old_jobs(max_age_sec=0.0, max_jobs=1)
                self.assertGreaterEqual(pruned, 1)
                remaining_dirs = [p for p in (td / "jobs").iterdir() if p.is_dir()]
                self.assertLessEqual(len(remaining_dirs), 1)
            finally:
                release_job1.set()
                conn.close()
                srv.shutdown()
                srv.server_close()

    def test_v0580_rules_recompute_mushra_calibrate_and_anomalies(self) -> None:
        config_cal = ROOT / "config_calibrated.yaml"
        had_cal_before = config_cal.exists()

        with tempfile.TemporaryDirectory() as tmp_dir:
            td = Path(tmp_dir)
            srv = create_web_server(
                host="127.0.0.1",
                port=0,
                media_dir=td / "media",
                votes_path=td / "votes.jsonl",
                jobs_dir=td / "jobs",
                evaluator_factory=_FastFakeEvaluator,
            )
            port = srv.server_address[1]
            th = threading.Thread(target=srv.serve_forever, daemon=True)
            th.start()
            conn = http.client.HTTPConnection("127.0.0.1", port, timeout=15)

            def _req(method: str, path: str, body: Optional[bytes] = None, headers: Optional[Dict[str, str]] = None) -> Tuple[int, Any, bytes]:
                conn.request(method, path, body=body, headers=headers or {})
                resp = conn.getresponse()
                return resp.status, resp.headers, resp.read()

            try:
                # 1. GET /api/rules (default + custom weights + singing + mild_beautify)
                st, _h, raw = _req("GET", "/api/rules")
                self.assertEqual(st, 200)
                r_def = json.loads(raw.decode("utf-8"))
                self.assertTrue(r_def["ok"])
                self.assertIn("group_weights", r_def)
                self.assertIn("effective_group_weights", r_def)
                self.assertEqual(len(r_def["veto_rules"]), 17)
                vr_map = {vr["key"]: vr for vr in r_def["veto_rules"]}
                for req_k in (
                    "cpps", "chunk_pumping", "clipping", "vad_edge",
                    "bottleneck_drag", "tail_dip", "robust_consensus", "peak_end_coincidence", "deid_gate",
                ):
                    self.assertIn(req_k, vr_map, f"Missing veto rule {req_k} in /api/rules")
                self.assertIn("SCOREQ", vr_map["tail_dip"]["trigger"])
                self.assertIn("DistillMOS", vr_map["tail_dip"]["trigger"])
                for vr in r_def["veto_rules"]:
                    for lang_k in ("zh", "en", "ja", "ko"):
                        self.assertTrue(vr["title"].get(lang_k), f"Missing {lang_k} title on {vr['key']}")
                        self.assertTrue(vr["pain_point"].get(lang_k), f"Missing {lang_k} pain_point on {vr['key']}")
                self.assertEqual(len(r_def["grades"]), 4)
                from vc_eval.scoring import GRADE_BANDS
                self.assertEqual(
                    [(g["grade"], float(g["min"])) for g in r_def["grades"]],
                    [(letter, float(thresh)) for letter, thresh, _, _, _ in GRADE_BANDS],
                )
                self.assertIn("balanced", r_def["presets"])
                eff_sum = sum(float(v) for v in r_def["effective_group_weights"].values())
                self.assertAlmostEqual(eff_sum, 1.0, places=3)
                sum_share = sum(float(row.get("total_share_pct") or 0.0) for row in r_def["rows"] if row.get("enabled"))
                # G3 intelligibility splits 60% ASR + 40% (8.0%) acoustic clarity SIG/STOI/MidHNR -> neural rows sum to 92.0%
                self.assertAlmostEqual(sum_share, 92.0, delta=2.0)

                st, _h, raw = _req(
                    "GET",
                    "/api/rules?w_nat=0.50&w_aco=0.20&w_int=0.15&w_sta=0.15&content_type=singing&deid_mode=mild_beautify",
                )
                self.assertEqual(st, 200)
                r_sing = json.loads(raw.decode("utf-8"))
                self.assertEqual(r_sing["content_type"], "singing")
                self.assertEqual(r_sing["deid_mode"], "mild_beautify")
                self.assertGreater(r_sing["group_weights"]["naturalness"], 0.45)

                # 2. Showcase richer serialization + anomalies + actionable_recommendations
                st, _h, raw = _req("GET", "/api/showcase")
                self.assertEqual(st, 200)
                sc_data = json.loads(raw.decode("utf-8"))
                sc0 = sc_data["scenarios"][0]
                for c in sc0["candidates"]:
                    self.assertIn("raw_metrics", c)
                    self.assertIn("dsp", c)
                    self.assertIn("anomalies", c["timelines"])
                    self.assertIn("actionable_recommendations", c)

                # 3. POST /api/recompute (weight shift + mild_beautify vs standard + 0.0000 drift)
                s_low_nat = {
                    "id": "s_low_nat",
                    "name": "LowNat_HighAco",
                    "is_source": False,
                    "dsp": {"deid_gate_status": "G1_MILD", "effective_bw98_hz": 7400.0, "mid_hnr_db": 2.0, "band_low_60_300_pct": 32.0},
                    "raw_metrics": {
                        "utmosv2_mos": 2.80, "utmosv2_p20": 2.55, "scoreq_mos": 2.85, "distillmos_mos": 2.85,
                        "nisqa_mos": 4.70, "dns_bak": 4.60, "dns_ovr": 4.55, "dns_sig": 4.40,
                        "dnsmos_pro_mos": 4.65, "squim_pesq": 4.20, "squim_stoi": 0.98, "squim_sisdr": 23.0,
                        "qwen3_asr_err": 0.01, "src_speaker_sim": 0.64, "redimnet2_src_sim": 0.62,
                        "timbre_consistency_mean": 0.90, "prosody_f0_corr": 0.85, "prosody_energy_corr": 0.86,
                    },
                    "timelines": {"utmos": [{"t": 0.4, "v": 2.9}, {"t": 1.2, "v": 2.1}, {"t": 2.0, "v": 3.1}]},
                }
                s_high_nat = {
                    "id": "s_high_nat",
                    "name": "HighNat_LowAco",
                    "is_source": False,
                    "dsp": {"effective_bw98_hz": 7600.0, "mid_hnr_db": 2.3, "band_low_60_300_pct": 30.0},
                    "raw_metrics": {
                        "utmosv2_mos": 4.55, "utmosv2_p20": 4.35, "scoreq_mos": 4.50, "distillmos_mos": 4.48,
                        "nisqa_mos": 3.05, "dns_bak": 2.95, "dns_ovr": 3.00, "dns_sig": 3.85,
                        "dnsmos_pro_mos": 3.10, "squim_pesq": 3.00, "squim_stoi": 0.92, "squim_sisdr": 15.0,
                        "qwen3_asr_err": 0.01, "src_speaker_sim": 0.16, "redimnet2_src_sim": 0.18,
                        "timbre_consistency_mean": 0.91, "prosody_f0_corr": 0.86, "prosody_energy_corr": 0.88,
                    },
                    "timelines": {"utmos": [{"t": 0.4, "v": 4.5}, {"t": 1.2, "v": 4.4}]},
                }
                rec_a_std = json.loads(_req(
                    "POST", "/api/recompute",
                    body=json.dumps({
                        "samples": [s_low_nat, s_high_nat],
                        "weights": {"naturalness": 0.10, "acoustic": 0.70, "intelligibility": 0.10, "stability": 0.10},
                        "deid_mode": "standard",
                    }).encode("utf-8"),
                    headers={"Content-Type": "application/json"},
                )[2].decode("utf-8"))
                rec_a_mild = json.loads(_req(
                    "POST", "/api/recompute",
                    body=json.dumps({
                        "samples": [s_low_nat, s_high_nat],
                        "weights": {"naturalness": 0.10, "acoustic": 0.70, "intelligibility": 0.10, "stability": 0.10},
                        "deid_mode": "mild_beautify",
                    }).encode("utf-8"),
                    headers={"Content-Type": "application/json"},
                )[2].decode("utf-8"))
                rec_b1 = json.loads(_req(
                    "POST", "/api/recompute",
                    body=json.dumps({
                        "samples": [s_low_nat, s_high_nat],
                        "weights": {"naturalness": 0.70, "acoustic": 0.10, "intelligibility": 0.10, "stability": 0.10},
                        "deid_mode": "standard",
                    }).encode("utf-8"),
                    headers={"Content-Type": "application/json"},
                )[2].decode("utf-8"))
                rec_b2 = json.loads(_req(
                    "POST", "/api/recompute",
                    body=json.dumps({
                        "samples": [s_low_nat, s_high_nat],
                        "weights": {"naturalness": 0.70, "acoustic": 0.10, "intelligibility": 0.10, "stability": 0.10},
                        "deid_mode": "standard",
                    }).encode("utf-8"),
                    headers={"Content-Type": "application/json"},
                )[2].decode("utf-8"))

                self.assertTrue(rec_a_std["ok"] and rec_a_mild["ok"] and rec_b1["ok"])
                low_std = next(x for x in rec_a_std["samples"] if x["id"] == "s_low_nat")
                low_mild = next(x for x in rec_a_mild["samples"] if x["id"] == "s_low_nat")
                self.assertGreater(low_mild["total_score"], low_std["total_score"])
                self.assertEqual(low_std["rank"], 2)  # standard De-ID gate caps it
                self.assertEqual(low_mild["rank"], 1)  # mild_beautify lifts cap so high acoustic wins
                self.assertEqual(next(x for x in rec_b1["samples"] if x["id"] == "s_high_nat")["rank"], 1)
                self.assertEqual(rec_b1["samples"][0]["total_score"], rec_b2["samples"][0]["total_score"])
                self.assertGreaterEqual(len(low_std["timelines"]["anomalies"]), 1)

                # 4. POST /api/evaluate with voip_profile + deid_mode + weights_json
                src_b = _write_test_wav(td / "src.wav", freq=150.0)
                c1_b = _write_test_wav(td / "c1.wav", freq=220.0)
                mp_body, mp_ct = _encode_multipart(
                    {
                        "language": "zh",
                        "content_type": "speech",
                        "preset": "balanced",
                        "voip_profile": "discord_32k",
                        "deid_mode": "mild_beautify",
                        "weights_json": json.dumps({"naturalness": 0.4, "acoustic": 0.3, "intelligibility": 0.15, "stability": 0.15}),
                    },
                    [("source", "src.wav", src_b), ("samples", "c1.wav", c1_b)],
                )
                st, _h, raw = _req("POST", "/api/evaluate", body=mp_body, headers={"Content-Type": mp_ct})
                self.assertEqual(st, 200)
                jid = json.loads(raw.decode("utf-8"))["job_id"]
                deadline = time.monotonic() + 10.0
                job_res = {}
                while time.monotonic() < deadline:
                    _, _, jraw = _req("GET", f"/api/jobs/{jid}")
                    job_res = json.loads(jraw.decode("utf-8"))
                    if job_res.get("status") == "done":
                        break
                    time.sleep(0.05)
                self.assertEqual(job_res.get("status"), "done")
                cert = job_res["result"]["certificate"]
                self.assertEqual(cert["voip_profile"], "discord_32k")
                self.assertEqual(cert["deid_mode"], "mild_beautify")
                self.assertAlmostEqual(cert["weights"]["naturalness"], 0.4, places=3)
                for s in job_res["result"]["samples"]:
                    self.assertIn("anomalies", s["timelines"])
                    self.assertIn("dsp", s)
                    self.assertIn("actionable_recommendations", s)

                # 5. POST /api/blind/mushra-trial (blinded stimuli, 3.5kHz hidden anchor servable + Range 206 + traversal guard)
                st, _h, raw = _req(
                    "POST", "/api/blind/mushra-trial",
                    body=json.dumps({"scenario_id": sc0["id"], "include_hidden_anchor": True, "include_hidden_ref": True, "seed": 42}).encode("utf-8"),
                    headers={"Content-Type": "application/json"},
                )
                self.assertEqual(st, 200)
                tr_data = json.loads(raw.decode("utf-8"))
                self.assertTrue(tr_data["ok"])
                trial_id = tr_data["trial_id"]
                stimuli = tr_data["stimuli"]
                self.assertGreaterEqual(len(stimuli), 5)  # 3 candidates + hidden ref + hidden 3.5kHz anchor
                for stim in stimuli:
                    self.assertNotIn("true_name", stim)
                    self.assertNotIn("is_anchor", stim)
                    self.assertNotIn("is_reference", stim)
                    self.assertTrue(stim["audio_url"].startswith("/api/"))

                job_media_st = next((s for s in stimuli if s["audio_url"].startswith("/api/job-media/")), stimuli[0])
                st_m, h_m, full_m = _req("GET", job_media_st["audio_url"])
                self.assertEqual(st_m, 200)
                self.assertTrue(full_m.startswith(b"RIFF"))
                st_r, h_r, chunk_m = _req("GET", job_media_st["audio_url"], headers={"Range": "bytes=0-63"})
                self.assertEqual(st_r, 206)
                self.assertEqual(h_r.get("Content-Range"), f"bytes 0-63/{len(full_m)}")
                self.assertEqual(chunk_m, full_m[:64])
                st_trav, _, _ = _req("GET", f"/api/job-media/mushra_{trial_id}/%2e%2e/secret.wav")
                self.assertIn(st_trav, (400, 403))

                # 6. POST /api/blind/calibrate (MUSHRA 2D + AB + empty edge guard + persist=False)
                # Peek server-side cache ONLY in test to assign realistic scores (ref=95, anchor=15, others=70..55)
                cached_trial = srv.mushra_cache[trial_id]["trial"]["stimuli"]
                scores_m = {}
                timbre_m = {}
                for idx_s, cst in enumerate(cached_trial):
                    sid = cst["id"]
                    if cst.get("is_reference"):
                        scores_m[sid] = 95
                        timbre_m[sid] = 92
                    elif cst.get("is_anchor"):
                        scores_m[sid] = 15
                        timbre_m[sid] = 20
                    else:
                        scores_m[sid] = max(35, 85 - idx_s * 10)
                        timbre_m[sid] = max(30, 80 - idx_s * 8)

                st, _h, raw = _req(
                    "POST", "/api/blind/calibrate",
                    body=json.dumps({
                        "mode": "mushra",
                        "rating_style": "5level",
                        "orthogonal_2d": True,
                        "trial_id": trial_id,
                        "scores": scores_m,
                        "timbre_scores": timbre_m,
                    }).encode("utf-8"),
                    headers={"Content-Type": "application/json"},
                )
                self.assertEqual(st, 200)
                cal_m = json.loads(raw.decode("utf-8"))
                self.assertTrue(cal_m["ok"])
                self.assertIn("screening", cal_m)
                self.assertTrue(cal_m["screening"]["passed"])
                self.assertTrue(cal_m["has_orthogonal_2d"])
                self.assertEqual(len(cal_m["revealed_stimuli"]), len(stimuli))
                self.assertGreaterEqual(len(cal_m["mushra_leaderboard"]), 3)
                self.assertGreaterEqual(len(cal_m["timbre_leaderboard"]), 3)
                self.assertIn("elo_ranking", cal_m)
                self.assertIn("calibration", cal_m)
                self.assertIn("preview_rows", cal_m)
                self.assertIn("vote_stats", cal_m)

                # AB calibrate
                cands = sc0["candidates"]
                st, _h, raw = _req(
                    "POST", "/api/blind/calibrate",
                    body=json.dumps({
                        "mode": "ab",
                        "scenario_id": sc0["id"],
                        "votes": [
                            {"left_name": cands[0]["brand_name"], "right_name": cands[1]["brand_name"], "choice": "A"},
                            {"left_name": cands[1]["brand_name"], "right_name": cands[2]["brand_name"], "choice": "A"},
                            {"left_name": cands[0]["brand_name"], "right_name": cands[2]["brand_name"], "choice": "A"},
                        ],
                    }).encode("utf-8"),
                    headers={"Content-Type": "application/json"},
                )
                self.assertEqual(st, 200)
                cal_ab = json.loads(raw.decode("utf-8"))
                self.assertTrue(cal_ab["ok"])
                self.assertGreaterEqual(len(cal_ab["elo_ranking"]), 3)
                self.assertGreaterEqual(len(cal_ab["preview_rows"]), 3)

                # Empty/minimal edge guard never returns 500
                st_emp, _h, raw_emp = _req(
                    "POST", "/api/blind/calibrate",
                    body=json.dumps({"mode": "ab", "votes": []}).encode("utf-8"),
                    headers={"Content-Type": "application/json"},
                )
                self.assertEqual(st_emp, 200)
                self.assertTrue(json.loads(raw_emp.decode("utf-8"))["ok"])

                # Ensure persist=False did not create config_calibrated.yaml
                if not had_cal_before:
                    self.assertFalse(config_cal.exists(), "Calibration endpoint must not mutate repo config_calibrated.yaml")

                # 7. Export static web arena contains rules_breakdown, timelines.anomalies & zero external CDNs
                exp_dir = td / "static_v0580"
                export_static_web_arena(exp_dir)
                sdata_txt = (exp_dir / "static_data.js").read_text(encoding="utf-8")
                self.assertIn('window.__VC_EVAL_RUNTIME_MODE__ = "static";', sdata_txt)
                prefix = "window.__VC_EVAL_STATIC_DATA__ = "
                sdata = json.loads(sdata_txt[sdata_txt.index(prefix) + len(prefix) :].rstrip(" ;\r\n"))
                self.assertIn('<meta name="vc-eval-runtime-mode" content="static" />', (exp_dir / "index.html").read_text(encoding="utf-8"))
                self.assertIn("rules_breakdown", sdata)
                self.assertIn("anomalies", sdata["scenarios"][0]["candidates"][0]["timelines"])
                for asset_name in ("index.html", "styles.css", "app.js"):
                    asset_txt = (exp_dir / asset_name).read_text(encoding="utf-8")
                    self.assertNotIn("fonts.googleapis", asset_txt)
                    self.assertNotIn("cdn.jsdelivr", asset_txt)
                    self.assertNotIn("unpkg.com", asset_txt)
            finally:
                conn.close()
                srv.shutdown()
                srv.server_close()

    def test_v0590_latency_analyzer_api_zip_import_and_static_export(self):
        import csv
        import http.client
        import io
        import math
        import struct
        import subprocess
        import wave
        import zipfile
        import numpy as np

        from vc_eval.latency import analyzer as latency_analyzer
        from vc_eval.latency import protocol as latency_protocol
        from vc_eval.web.server import create_web_server
        from vc_eval.web.showcase import export_static_web_arena

        default_lat = ROOT / "results" / "web_cache" / "latency"
        pre_default_sessions = set(default_lat.rglob("session.json")) if default_lat.exists() else set()

        def _write_pcm16_wav(wav_path: Path, samples: np.ndarray, sr: int = 48000) -> None:
            pcm = np.clip(np.round(samples * 32767.0), -32767, 32767).astype("<i2")
            with wave.open(str(wav_path), "wb") as wf:
                wf.setnchannels(1)
                wf.setsampwidth(2)
                wf.setframerate(sr)
                wf.writeframes(pcm.tobytes())

        def _synth_modulated_speech(delay_ms: float = 120.0, total_sec: float = 21.0, sr: int = 48000, quiet_only: bool = False):
            n = int(round(total_sec * sr))
            t = np.arange(n, dtype=np.float64) / sr
            # Steady ~-72 dBFS ambient floor
            sig_in = 0.00025 * np.sin(2.0 * math.pi * 130.0 * t)
            if not quiet_only:
                # 8 non-uniform multi-syllable bursts evenly spread over 3.2s..19.2s
                bursts = [
                    (3.2, [0.10, 0.14, 0.09], [0.34, 0.19, 0.28]),
                    (5.4, [0.14, 0.08, 0.16], [0.27, 0.36, 0.22]),
                    (7.6, [0.09, 0.15, 0.12], [0.32, 0.21, 0.38]),
                    (9.8, [0.13, 0.11, 0.15], [0.25, 0.35, 0.20]),
                    (12.0, [0.11, 0.16, 0.10], [0.37, 0.22, 0.31]),
                    (14.2, [0.15, 0.09, 0.14], [0.29, 0.34, 0.18]),
                    (16.4, [0.10, 0.13, 0.17], [0.35, 0.24, 0.29]),
                    (18.6, [0.16, 0.10, 0.12], [0.26, 0.37, 0.23]),
                ]
                carrier = (
                    0.65 * np.sin(2.0 * math.pi * 220.0 * t)
                    + 0.25 * np.sin(2.0 * math.pi * 440.0 * t)
                    + 0.10 * np.sin(2.0 * math.pi * 880.0 * t)
                )
                for b_start, durs, amps in bursts:
                    cursor = b_start
                    for dur, amp in zip(durs, amps):
                        i0 = int(round(cursor * sr))
                        i1 = min(n, int(round((cursor + dur) * sr)))
                        if i1 > i0:
                            env = np.sin(math.pi * np.linspace(0.05, 0.95, i1 - i0))
                            sig_in[i0:i1] += amp * env * carrier[i0:i1]
                        cursor += dur + 0.06
            shift = int(round(delay_ms * sr / 1000.0))
            if shift > 0:
                sig_out = np.concatenate([0.00025 * np.sin(2.0 * math.pi * 130.0 * (np.arange(shift) / sr)), sig_in[:-shift]])
            else:
                sig_out = sig_in.copy()
            return sig_in, sig_out

        def _write_qpc_session(
            folder: Path,
            delay_ms: float = 120.0,
            total_sec: float = 21.0,
            qpc_wrap: bool = False,
            same_device: bool = False,
            quiet_only: bool = False,
            protocol_id: str = "BM-MIC-60-v1",
        ) -> Path:
            folder.mkdir(parents=True, exist_ok=True)
            sr = 48000
            sig_in, sig_out = _synth_modulated_speech(delay_ms=delay_ms, total_sec=total_sec, sr=sr, quiet_only=quiet_only)
            _write_pcm16_wav(folder / "input.wav", sig_in, sr=sr)
            _write_pcm16_wav(folder / "output.wav", sig_out, sr=sr)

            qpc_freq = 10_000_000
            correction = ((1 << 64) + qpc_freq // 2) // qpc_freq if qpc_wrap else 0
            pkt_frames = 480  # 10 ms at 48 kHz
            pkt_ticks = 100_000
            n_frames = len(sig_in)
            base_qpc = 10_000_000
            for label in ("input", "output"):
                with (folder / f"{label}_packets.csv").open("w", encoding="utf-8", newline="") as fh:
                    writer = csv.writer(fh)
                    writer.writerow([
                        "wav_start_frame",
                        "frames",
                        "endpoint_qpc_100ns",
                        "api_return_qpc_100ns",
                        "timestamp_usable",
                        "flags",
                        "device_gap_frames",
                    ])
                    frame_pos = 0
                    idx = 0
                    while frame_pos + pkt_frames <= n_frames:
                        ep_qpc = base_qpc + idx * pkt_ticks
                        api_qpc = ep_qpc + correction + 100_000
                        writer.writerow([frame_pos, pkt_frames, ep_qpc, api_qpc, 1, 0, 0])
                        frame_pos += pkt_frames
                        idx += 1

            out_dev_id = "mic-hw-1" if same_device else "mic-vc-1"
            manifest = {
                "schema_version": 1,
                "status": "complete",
                "mode": "dual_wasapi_capture",
                "created_local": "2026-12-11T12:00:00+08:00",
                "elapsed_wall_seconds": total_sec,
                "qpc_frequency_hz": qpc_freq,
                "test_context": {
                    "protocol_id": protocol_id,
                    "app_version": "0.59.0",
                    "condition": {
                        "computer": "Synthetic-Bench-Node",
                        "software_version": "VoiceEvalLab/0.59.0",
                        "voice_settings": "Clean Studio / Default",
                        "batch": "ci-unit-v0590",
                    },
                },
                "streams": {
                    "input": {
                        "device": {"id": "mic-hw-1", "name": "Physical Reference Mic"},
                        "format": {"sample_rate": sr, "channels": 1, "block_align": 2, "bits_per_sample": 16, "format_tag": 1},
                    },
                    "output": {
                        "device": {"id": out_dev_id, "name": "Virtual Changer Mic"},
                        "format": {"sample_rate": sr, "channels": 1, "block_align": 2, "bits_per_sample": 16, "format_tag": 1},
                    },
                },
            }
            (folder / "session.json").write_text(json.dumps(manifest, ensure_ascii=False, indent=2), encoding="utf-8")
            return folder

        with tempfile.TemporaryDirectory() as tmp:
            td = Path(tmp)

            # 1. Deterministic 48 kHz QPC + onset analysis -> estimated ~120 ms
            qpc_dir = _write_qpc_session(td / "qpc_120ms", delay_ms=120.0, protocol_id="BM-MIC-60-v1")
            est_res = latency_analyzer.analyze(qpc_dir)
            self.assertEqual(est_res["status"], "estimated", est_res)
            self.assertEqual(est_res["method"], "qpc_speech_onset_rms")
            self.assertLessEqual(abs(float(est_res["latency_ms"]) - 120.0), 10.0, est_res)
            self.assertGreaterEqual(int(est_res["matched_events"]), 5)

            # 2. QPC counter wrap correction -> approximate (corrected_qpc_envelope_and_onset)
            wrap_dir = _write_qpc_session(td / "qpc_wrap_120ms", delay_ms=120.0, qpc_wrap=True)
            wrap_res = latency_analyzer.analyze(wrap_dir)
            self.assertEqual(wrap_res["status"], "approximate", wrap_res)
            self.assertEqual(wrap_res["method"], "corrected_qpc_envelope_and_onset")
            self.assertEqual(int(wrap_res["clock_diagnostics"]["input"].get("qpc_wraps", 0)), 1)
            self.assertLessEqual(abs(float(wrap_res["latency_ms"]) - 120.0), 10.0, wrap_res)

            # 3. Same-device & empty-speech recordings -> insufficient with no latency_ms
            same_dir = _write_qpc_session(td / "same_dev", same_device=True)
            same_res = latency_analyzer.analyze(same_dir)
            self.assertEqual(same_res["status"], "insufficient", same_res)
            self.assertIsNone(same_res.get("latency_ms"))

            empty_dir = _write_qpc_session(td / "empty_speech", quiet_only=True)
            empty_res = latency_analyzer.analyze(empty_dir)
            self.assertEqual(empty_res["status"], "insufficient", empty_res)
            self.assertIsNone(empty_res.get("latency_ms"))

            # 4. Live HTTP /api/latency/* endpoints (QPC ZIP import, Dual-WAV upload, Range 206, ZipSlip, traversal)
            latency_store = td / "latency_store"
            srv = create_web_server(
                host="127.0.0.1",
                port=0,
                media_dir=td / "media",
                votes_path=td / "votes.jsonl",
                jobs_dir=td / "jobs",
                latency_dir=latency_store,
            )
            port = srv.server_address[1]
            threading.Thread(target=srv.serve_forever, daemon=True).start()
            conn = http.client.HTTPConnection("127.0.0.1", port, timeout=15)

            def _req(method: str, path: str, body=None, headers=None):
                conn.request(method, path, body=body, headers=headers or {})
                resp = conn.getresponse()
                raw = resp.read()
                return resp.status, dict(resp.getheaders()), raw

            try:
                st, _, raw = _req("GET", "/api/latency/state")
                self.assertEqual(st, 200)
                self.assertTrue(json.loads(raw)["ok"])

                st, _, raw = _req("GET", "/api/latency/devices")
                self.assertEqual(st, 200)
                dev_obj = json.loads(raw)
                self.assertIn("ok", dev_obj)

                st, _, raw = _req("GET", "/api/latency/protocol.txt")
                self.assertEqual(st, 200)
                self.assertIn(latency_protocol.PROTOCOL_ID, raw.decode("utf-8"))

                st, _, raw = _req("GET", "/api/latency/history")
                self.assertEqual(st, 200)
                self.assertEqual(json.loads(raw)["sessions"], [])

                st, hdrs, raw = _req("GET", "/api/latency/summary.csv")
                self.assertEqual(st, 200)
                self.assertIn("text/csv", hdrs.get("Content-Type", ""))

                # Upload synthetic BM-MIC-60-v1 QPC ZIP
                qpc_zip_buf = io.BytesIO()
                with zipfile.ZipFile(qpc_zip_buf, "w", zipfile.ZIP_DEFLATED) as zf:
                    for fn in ("session.json", "input.wav", "output.wav", "input_packets.csv", "output_packets.csv"):
                        zf.write(qpc_dir / fn, f"bm_capture/{fn}")
                mbody, ctype = _encode_multipart({}, [("zip_file", "bm_capture.zip", qpc_zip_buf.getvalue())])
                st, _, raw = _req("POST", "/api/latency/import", mbody, {"Content-Type": ctype, "Content-Length": str(len(mbody))})
                self.assertEqual(st, 200, raw.decode("utf-8", errors="ignore"))
                imp_qpc = json.loads(raw)
                self.assertEqual(imp_qpc["latency"]["status"], "estimated")
                self.assertLessEqual(abs(float(imp_qpc["latency"]["latency_ms"]) - 120.0), 10.0)
                qpc_sess_id = imp_qpc["id"]

                # Upload paired Dual-WAV (85 ms delay)
                dw_in_wav = td / "dw_in.wav"
                dw_out_wav = td / "dw_out.wav"
                dw_in, dw_out = _synth_modulated_speech(delay_ms=85.0, total_sec=21.0, sr=48000)
                _write_pcm16_wav(dw_in_wav, dw_in, sr=48000)
                _write_pcm16_wav(dw_out_wav, dw_out, sr=48000)
                mbody, ctype = _encode_multipart(
                    {"condition": json.dumps({"computer": "Lab-Node-B", "software_version": "0.59.0", "voice_settings": "PresetA", "batch": "dual-wav-r1"})},
                    [
                        ("input_wav", "input.wav", dw_in_wav.read_bytes()),
                        ("output_wav", "output.wav", dw_out_wav.read_bytes()),
                    ],
                )
                st, _, raw = _req("POST", "/api/latency/import", mbody, {"Content-Type": ctype, "Content-Length": str(len(mbody))})
                self.assertEqual(st, 200, raw.decode("utf-8", errors="ignore"))
                imp_dw = json.loads(raw)
                self.assertEqual(imp_dw["latency"]["status"], "approximate")
                self.assertLessEqual(abs(float(imp_dw["latency"]["latency_ms"]) - 85.0), 15.0)
                dw_sess_id = imp_dw["id"]

                # History reflects both sessions & batch_summary
                st, _, raw = _req("GET", "/api/latency/history")
                self.assertEqual(st, 200)
                hist = json.loads(raw)
                self.assertEqual(len(hist["sessions"]), 2)
                self.assertGreaterEqual(len(hist["batch_summary"]), 2)

                # Session detail, neutral report.html, export.zip, media + HTTP Range 206
                st, _, raw = _req("GET", f"/api/latency/session/{dw_sess_id}")
                self.assertEqual(st, 200)
                self.assertEqual(json.loads(raw)["id"], dw_sess_id)

                st, hdrs, raw = _req("GET", f"/api/latency/session/{qpc_sess_id}/report.html")
                self.assertEqual(st, 200)
                rep_html = raw.decode("utf-8")
                self.assertIn("<html", rep_html.lower())
                self.assertNotIn("BaoMiaoLatency", rep_html)

                st, hdrs, raw = _req("GET", f"/api/latency/session/{qpc_sess_id}/export.zip")
                self.assertEqual(st, 200)
                with zipfile.ZipFile(io.BytesIO(raw), "r") as zf:
                    znames = {Path(n).name for n in zf.namelist()}
                    self.assertTrue({"input.wav", "output.wav", "session.json", "latency.json"}.issubset(znames))
                    self.assertTrue(all(n.startswith(f"{qpc_sess_id}/") for n in zf.namelist()))

                st, hdrs, raw = _req("GET", f"/api/latency/session/{qpc_sess_id}/media/input.wav", headers={"Range": "bytes=0-127"})
                self.assertEqual(st, 206)
                self.assertEqual(len(raw), 128)
                self.assertIn("bytes 0-127/", hdrs.get("Content-Range", ""))

                # Traversal & ZipSlip rejections
                st, _, _ = _req("GET", "/api/latency/session/../secret/media/input.wav")
                self.assertIn(st, (400, 403))
                st, _, _ = _req("GET", f"/api/latency/session/{qpc_sess_id}/media/session.json")
                self.assertEqual(st, 403)

                zipslip_buf = io.BytesIO()
                with zipfile.ZipFile(zipslip_buf, "w", zipfile.ZIP_DEFLATED) as zf:
                    zf.writestr("../evil/session.json", b"{}")
                    zf.writestr("evil/input.wav", b"RIFF")
                mbody, ctype = _encode_multipart({}, [("zip_file", "slip.zip", zipslip_buf.getvalue())])
                st, _, _ = _req("POST", "/api/latency/import", mbody, {"Content-Type": ctype, "Content-Length": str(len(mbody))})
                self.assertIn(st, (400, 403))
            finally:
                conn.close()
                srv.shutdown()
                srv.server_close()

            # 5. Access-token enforcement on POST /api/latency/*
            tok_srv = create_web_server(
                host="127.0.0.1",
                port=0,
                media_dir=td / "tok_media",
                votes_path=td / "tok_votes.jsonl",
                jobs_dir=td / "tok_jobs",
                latency_dir=td / "tok_latency",
                access_token="lat-secret-token",
            )
            tport = tok_srv.server_address[1]
            threading.Thread(target=tok_srv.serve_forever, daemon=True).start()
            tconn = http.client.HTTPConnection("127.0.0.1", tport, timeout=15)
            try:
                for path, payload in (
                    ("/api/latency/reset", b"{}"),
                    ("/api/latency/analyze", json.dumps({"session": "missing"}).encode("utf-8")),
                    ("/api/latency/import", b"PK\x03\x04"),
                ):
                    tconn.request("POST", path, body=payload, headers={"Content-Type": "application/json"})
                    r = tconn.getresponse()
                    r.read()
                    self.assertEqual(r.status, 401, f"Expected 401 for unauthenticated POST {path}")

                tconn.request("POST", "/api/latency/reset", body=b"{}", headers={"X-Access-Token": "lat-secret-token"})
                r = tconn.getresponse()
                r.read()
                self.assertEqual(r.status, 200)
            finally:
                tconn.close()
                tok_srv.shutdown()
                tok_srv.server_close()

            # 6. Static export includes latency_demo cleanly with zero heavy deps & zero CDNs
            exp_dir = td / "static_v0590"
            export_static_web_arena(exp_dir)
            sdata_txt = (exp_dir / "static_data.js").read_text(encoding="utf-8")
            self.assertIn('window.__VC_EVAL_RUNTIME_MODE__ = "static";', sdata_txt)
            prefix = "window.__VC_EVAL_STATIC_DATA__ = "
            sdata = json.loads(sdata_txt[sdata_txt.index(prefix) + len(prefix) :].rstrip(" ;\r\n"))
            self.assertIn('<meta name="vc-eval-runtime-mode" content="static" />', (exp_dir / "index.html").read_text(encoding="utf-8"))
            self.assertIn("latency_demo", sdata)
            ldemo = sdata["latency_demo"]
            self.assertTrue(ldemo["ok"])
            self.assertEqual(ldemo["sample_session"]["latency"]["status"], "estimated")
            self.assertGreaterEqual(len(ldemo["sample_session"]["latency"]["events"]), 10)
            self.assertGreaterEqual(len(ldemo["sessions"]), 3)
            self.assertGreaterEqual(len(ldemo["batch_summary"]), 2)
            for asset_name in ("index.html", "styles.css", "app.js", "static_data.js"):
                asset_txt = (exp_dir / asset_name).read_text(encoding="utf-8")
                self.assertNotIn("BaoMiaoLatency", asset_txt)
                self.assertNotIn("fonts.googleapis", asset_txt)
                self.assertNotIn("cdn.jsdelivr", asset_txt)
                self.assertNotIn("unpkg.com", asset_txt)

            # Verify --export-static runs cleanly even when torch/PySide6/av/librosa are absent (Pages CI env)
            probe_dir = td / "cli_static"
            probe_code = (
                "import sys, runpy\n"
                "class _BlockHeavy:\n"
                "    def find_spec(self, name, path=None, target=None):\n"
                "        if name.split('.')[0] in {'torch', 'PySide6', 'av', 'librosa'}:\n"
                "            raise ImportError(f'Blocked {name}')\n"
                "sys.meta_path.insert(0, _BlockHeavy())\n"
                "sys.argv = ['scripts/web_app.py', '--export-static', sys.argv[1]]\n"
                "runpy.run_path('scripts/web_app.py', run_name='__main__')\n"
            )
            proc = subprocess.run(
                [sys.executable, "-c", probe_code, str(probe_dir)],
                cwd=str(ROOT),
                capture_output=True,
                text=True,
            )
            self.assertEqual(proc.returncode, 0, proc.stderr)
            self.assertTrue((probe_dir / "index.html").is_file())
            self.assertTrue((probe_dir / "static_data.js").is_file())

            # 7. Repo hygiene: zero tracked .exe, zero BaoMiaoLatency.exe anywhere, and zero committed desktop recordings
            for exe_file in ROOT.rglob("*BaoMiaoLatency*.exe"):
                self.fail(f"Unexpected reference executable inside repository: {exe_file}")
            tracked_exes = subprocess.run(
                ["git", "ls-files", "*.exe"],
                cwd=str(ROOT),
                capture_output=True,
                text=True,
            )
            self.assertEqual(tracked_exes.returncode, 0, tracked_exes.stderr)
            self.assertEqual(tracked_exes.stdout.strip(), "", f"Tracked .exe files found: {tracked_exes.stdout}")
            self.assertFalse((ROOT / "recordings").exists())
            tracked_recs = subprocess.run(
                ["git", "ls-files", "recordings", "results/web_cache", "results/latency_recordings"],
                cwd=str(ROOT),
                capture_output=True,
                text=True,
            )
            self.assertEqual(tracked_recs.returncode, 0, tracked_recs.stderr)
            self.assertEqual(tracked_recs.stdout.strip(), "", f"Tracked latency recordings found: {tracked_recs.stdout}")
            if default_lat.exists():
                self.assertEqual(set(default_lat.rglob("session.json")), pre_default_sessions)

            # Unified cache_dir overrides all 4 Web storage locations into one folder
            with tempfile.TemporaryDirectory() as _cdir:
                custom_cache = Path(_cdir) / "custom_web_cache"
                srv_c = create_web_server("127.0.0.1", 0, cache_dir=custom_cache)
                try:
                    self.assertEqual(srv_c.cache_dir, custom_cache)
                    self.assertEqual(srv_c.jobs_dir, custom_cache / "uploads")
                    self.assertEqual(srv_c.latency_dir, custom_cache / "latency")
                    self.assertEqual(srv_c.media_dir, custom_cache / "demo_media")
                    self.assertEqual(srv_c.votes_path, custom_cache / "blind_votes.jsonl")
                finally:
                    srv_c.server_close()

    def test_v0591_host_mic_isolation_and_browser_analyzer(self):
        import http.client
        import math
        import wave
        import numpy as np

        from vc_eval.web.server import create_web_server
        from vc_eval.web.showcase import export_static_web_arena

        def _make_wav_bytes(samples: np.ndarray, sr: int = 48000) -> bytes:
            with tempfile.NamedTemporaryFile(suffix=".wav", delete=False) as tf:
                tmp_p = Path(tf.name)
            try:
                pcm = np.clip(np.round(samples * 32767.0), -32767, 32767).astype("<i2")
                with wave.open(str(tmp_p), "wb") as wf:
                    wf.setnchannels(1)
                    wf.setsampwidth(2)
                    wf.setframerate(sr)
                    wf.writeframes(pcm.tobytes())
                return tmp_p.read_bytes()
            finally:
                tmp_p.unlink(missing_ok=True)

        with tempfile.TemporaryDirectory() as tmp:
            td = Path(tmp)
            srv = create_web_server(
                host="127.0.0.1",
                port=0,
                media_dir=td / "media",
                votes_path=td / "votes.jsonl",
                jobs_dir=td / "jobs",
                latency_dir=td / "latency_store",
            )
            port = srv.server_address[1]
            threading.Thread(target=srv.serve_forever, daemon=True).start()
            conn = http.client.HTTPConnection("127.0.0.1", port, timeout=15)

            def _req(method: str, path: str, body=None, headers=None):
                conn.request(method, path, body=body, headers=headers or {})
                resp = conn.getresponse()
                raw = resp.read()
                return resp.status, json.loads(raw.decode("utf-8"))

            try:
                # 1. Direct localhost loopback visitor -> is_local_client True
                st, loc_state = _req("GET", "/api/latency/state")
                self.assertEqual(st, 200)
                self.assertTrue(loc_state["is_local_client"])
                self.assertIn("host_wasapi_available", loc_state)

                st, loc_devs = _req("GET", "/api/latency/devices")
                self.assertEqual(st, 200)
                self.assertTrue(loc_devs["is_local_client"])

                # 2. Proxy-spoofed headers -> treated strictly as remote visitor
                for sh in (
                    {"X-Forwarded-For": "172.30.9.99, 127.0.0.1"},
                    {"X-Real-IP": "203.0.113.5"},
                    {"CF-Connecting-IP": "198.51.100.2"},
                ):
                    st, rem_state = _req("GET", "/api/latency/state", headers=sh)
                    self.assertEqual(st, 200)
                    self.assertFalse(rem_state["is_local_client"], f"Spoof failed on {sh}")
                    self.assertFalse(rem_state["capture_supported"], f"WASAPI leaked on {sh}")
                    for secret_key in ("computer", "input_device", "output_device"):
                        self.assertEqual(rem_state.get("settings", {}).get(secret_key, ""), "")

                    st, rem_devs = _req("GET", "/api/latency/devices", headers=sh)
                    self.assertEqual(st, 200)
                    self.assertFalse(rem_devs["is_local_client"])
                    self.assertFalse(rem_devs["capture_supported"])
                    self.assertEqual(rem_devs["devices"], [])
                    self.assertIsNone(rem_devs["suggested_input"])
                    self.assertIsNone(rem_devs["suggested_output"])

                    for ep in ("/api/latency/start", "/api/latency/stop", "/api/latency/reset"):
                        st, err_obj = _req("POST", ep, body=b"{}", headers={**sh, "Content-Type": "application/json"})
                        self.assertEqual(st, 403, f"Expected 403 for remote POST {ep} with {sh}")
                        self.assertFalse(err_obj["ok"])

                # 3. Remote client can still import Dual-WAV, view history, and re-analyze cleanly
                sr = 48000
                t = np.arange(sr * 18, dtype=np.float64) / sr
                sig_in = 0.00025 * np.sin(2.0 * math.pi * 130.0 * t)
                carrier = 0.7 * np.sin(2.0 * math.pi * 220.0 * t) + 0.3 * np.sin(2.0 * math.pi * 440.0 * t)
                for idx_b, b_start in enumerate((3.1, 5.2, 7.3, 9.4, 11.5, 13.6, 15.7)):
                    cur = b_start
                    for dur, amp in ((0.10 + 0.01 * (idx_b % 3), 0.35), (0.14, 0.22), (0.11, 0.30)):
                        i0, i1 = int(cur * sr), min(len(t), int((cur + dur) * sr))
                        sig_in[i0:i1] += amp * np.sin(math.pi * np.linspace(0.05, 0.95, i1 - i0)) * carrier[i0:i1]
                        cur += dur + 0.06
                shift = int(0.095 * sr)
                sig_out = np.concatenate([0.00025 * np.sin(2.0 * math.pi * 130.0 * (np.arange(shift) / sr)), sig_in[:-shift]])

                mbody, ctype = _encode_multipart(
                    {"condition": json.dumps({"computer": "Remote-Node", "batch": "remote-opt-a"})},
                    [
                        ("input_wav", "in.wav", _make_wav_bytes(sig_in, sr)),
                        ("output_wav", "out.wav", _make_wav_bytes(sig_out, sr)),
                    ],
                )
                rem_hdr = {"X-Forwarded-For": "172.30.9.99", "Content-Type": ctype, "Content-Length": str(len(mbody))}
                st, imp_obj = _req("POST", "/api/latency/import", body=mbody, headers=rem_hdr)
                self.assertEqual(st, 200, imp_obj)
                self.assertEqual(imp_obj["latency"]["status"], "approximate")

                st, hist_obj = _req("GET", "/api/latency/history", headers={"X-Forwarded-For": "172.30.9.99"})
                self.assertEqual(st, 200)
                self.assertEqual(len(hist_obj["sessions"]), 1)

                st, re_obj = _req(
                    "POST",
                    "/api/latency/analyze",
                    body=json.dumps({"session": imp_obj["id"]}).encode("utf-8"),
                    headers={"X-Forwarded-For": "172.30.9.99", "Content-Type": "application/json"},
                )
                self.assertEqual(st, 200)
                self.assertEqual(re_obj["id"], imp_obj["id"])

                # 4. Static export contains Hash Router + Option A client-local UI hooks cleanly
                exp_dir = td / "static_opt_a"
                export_static_web_arena(exp_dir)
                idx_txt = (exp_dir / "index.html").read_text(encoding="utf-8")
                app_txt = (exp_dir / "app.js").read_text(encoding="utf-8")
                for token in ("shareRouteBtn", "latencyCopyLinkBtn", "latencyRemoteHttpCard", "latencyBrowserMicBanner", "latencyScanBrowserMicBtn"):
                    self.assertIn(token, idx_txt)
                for fn in ("parseHashRoute", "applyHashRoute", "resolveLatencyOpMode", "analyzeBrowserDualPcm"):
                    self.assertIn(fn, app_txt)
            finally:
                conn.close()
                srv.shutdown()
                srv.server_close()

    def test_evaluation_precision_and_diagnostics_audit_guards(self) -> None:
        """Precision regression guard covering anti-aliased buzz/pumping, CPPS dB, exact Levenshtein CER/WER,
        DNSMOS downward exemption, NaN scoring hygiene, SingPitch timeline anomalies, Group-CV De-ID/OOF, and windowing."""
        import math
        import numpy as np

        from vc_eval.batch_analytics import compute_batch_config_sig
        from vc_eval.diagnostics_ai import compute_vocal_clarity_profile, detect_timeline_anomalies
        from vc_eval.human_aligner import _project_simplex_bounded, optimize_perceptual_rank_profile
        from vc_eval.metrics_asr import compute_cer_and_diff
        from vc_eval.metrics_distillmos import _extract_windows
        from vc_eval.metrics_sing_pitch import compute_singing_pitch_metrics
        from vc_eval.metrics_whisper import compute_wer_or_cer_diff
        from vc_eval.rank_audit import _make_base_sample
        from vc_eval.scoring import SampleEvalResult, compute_scores
        from vc_eval.voice_diagnostics import compute_metallic_vocoder_profile

        sr = 16000

        def _synth(f0_hz: float, pauses: bool = False, am_hz: float = 0.0, am_depth: float = 0.0, pump_hz: float = 0.0, noise_std: float = 0.0) -> np.ndarray:
            t = np.arange(int(3.0 * sr)) / float(sr)
            f0_inst = f0_hz * (1.0 + 0.10 * np.sin(2.0 * np.pi * 0.7 * t))
            phase = 2.0 * np.pi * np.cumsum(f0_inst) / float(sr)
            sig = np.zeros_like(t)
            for k in range(1, 25):
                fk = k * f0_hz
                if fk > 7000.0:
                    break
                amp = (1.0 / (k ** 1.1)) * (
                    1.0
                    + 3.0 * np.exp(-((fk - 550.0) / 120.0) ** 2)
                    + 2.0 * np.exp(-((fk - 1450.0) / 180.0) ** 2)
                    + 1.0 * np.exp(-((fk - 2550.0) / 250.0) ** 2)
                )
                sig += amp * np.sin(k * phase)
            if pauses:
                env = np.zeros_like(t)
                for s0, s1 in ((0.15, 0.85), (1.10, 1.75), (2.05, 2.75)):
                    m = (t >= s0) & (t < s1)
                    n_m = int(np.sum(m))
                    e = np.ones(n_m)
                    fd = min(int(0.025 * sr), n_m // 3)
                    e[:fd] = np.linspace(0.0, 1.0, fd)
                    e[-fd:] = np.linspace(1.0, 0.0, fd)
                    env[m] = e
                sig *= env
            if am_hz > 0.0 and am_depth > 0.0:
                sig *= (1.0 - am_depth + am_depth * (0.5 + 0.5 * np.sin(2.0 * np.pi * am_hz * t)))
            if pump_hz > 0.0:
                sig *= (0.45 + 0.55 * (0.5 + 0.5 * np.sin(2.0 * np.pi * pump_hz * t)))
            sig = sig / (float(np.max(np.abs(sig))) + 1e-8) * 0.5
            if noise_std > 0.0:
                sig += np.random.default_rng(42).normal(0.0, noise_std, size=len(sig))
            return np.clip(sig, -1.0, 1.0).astype(np.float32)

        # 1. Clean male/female voices (continuous & paused) must never false-trigger buzz aliasing or chunk pumping
        for f0 in (95.0, 155.0, 220.0, 285.0):
            for pauses in (False, True):
                prof, _ = compute_metallic_vocoder_profile(_synth(f0, pauses=pauses), sr=sr)
                self.assertLess(prof["vocoder_buzz_index"], 10.0, f"False buzz on clean {f0}Hz pauses={pauses}")
                self.assertLess(prof["chunk_pumping_index"], 10.0, f"False pumping on clean {f0}Hz pauses={pauses}")

        # Real AM buzz (55Hz male & 75Hz female) and real 20Hz pumping must still be strongly detected,
        # including on deep male voices (95Hz F0) where F0-notching must not blind pumping/buzz detectors.
        prof_b55, _ = compute_metallic_vocoder_profile(_synth(155.0, pauses=True, am_hz=55.0, am_depth=0.7), sr=sr)
        prof_b75, _ = compute_metallic_vocoder_profile(_synth(220.0, pauses=True, am_hz=75.0, am_depth=0.6), sr=sr)
        prof_p20, _ = compute_metallic_vocoder_profile(_synth(155.0, pauses=True, pump_hz=20.0), sr=sr)
        prof_95_p20, _ = compute_metallic_vocoder_profile(_synth(95.0, pauses=True, pump_hz=20.0), sr=sr)
        prof_95_b55, _ = compute_metallic_vocoder_profile(_synth(95.0, pauses=True, am_hz=55.0, am_depth=0.7), sr=sr)
        self.assertGreater(prof_b55["vocoder_buzz_index"], 55.0)
        self.assertGreater(prof_b75["vocoder_buzz_index"], 45.0)
        self.assertGreater(prof_p20["chunk_pumping_index"], 35.0)
        self.assertGreater(prof_95_p20["chunk_pumping_index"], 35.0)
        self.assertGreater(prof_95_b55["vocoder_buzz_index"], 55.0)

        # Narrowband 8kHz and non-finite inputs must never crash DSP filters
        from vc_eval.voice_diagnostics import compute_streaming_glitch_profile

        prof_8k, _ = compute_metallic_vocoder_profile(_synth(155.0)[::2], sr=8000)
        clk_8k, _ = compute_streaming_glitch_profile(_synth(155.0)[::2], sr=8000)
        prof_nan, _ = compute_metallic_vocoder_profile(np.array([np.nan] * 4000, dtype=np.float32), sr=sr)
        self.assertGreaterEqual(prof_8k["vocoder_buzz_index"], 0.0)
        self.assertEqual(clk_8k["chunk_click_count"], 0)
        self.assertEqual(prof_nan["vocoder_buzz_index"], 0.0)

        # 2. Clinical CPPS (dB, Praat power-domain smoothed) must stay in realistic dB range and drop below 10dB under heavy noise
        cl_clean, _ = compute_vocal_clarity_profile(_synth(155.0, pauses=True))
        cl_noisy, _ = compute_vocal_clarity_profile(_synth(155.0, pauses=True, noise_std=0.08))
        cl_heavy, _ = compute_vocal_clarity_profile(_synth(155.0, pauses=True, noise_std=0.18))
        self.assertGreater(cl_clean["cpps_db"], 12.0)
        self.assertGreater(cl_clean["cpps_db"], cl_noisy["cpps_db"])
        self.assertGreater(cl_noisy["cpps_db"], cl_heavy["cpps_db"])
        self.assertLess(cl_heavy["cpps_db"], 10.5)

        # 3. Exact Levenshtein CER/WER + NFKC fullwidth/CJK punctuation normalization + Thai combining marks preserved
        cer_fw, d_fw, _ = compute_wer_or_cer_diff("「Hello」１２３…", "Hello 123", language="zh")
        self.assertEqual(cer_fw, 0.0)
        self.assertEqual(d_fw, [])
        cer_asr_fw, _ = compute_cer_and_diff("「Hello」１２３…", "Hello 123")
        self.assertEqual(cer_asr_fw, 0.0)
        cer_th_tone, _, _ = compute_wer_or_cer_diff("ขาว", "ข้าว", language="th")
        cer_th_vowel, _, _ = compute_wer_or_cer_diff("สวัสดีครับ", "สวสดครบ", language="th")
        self.assertGreater(cer_th_tone, 0.2)
        self.assertGreater(cer_th_vowel, 0.2)
        ref_shift = "你好世界测试一下吧你好世界测试"
        hyp_shift = "世界测试你好世界测试一下吧"
        cer_w, _, _ = compute_wer_or_cer_diff(ref_shift, hyp_shift, language="zh")
        cer_exact, _ = compute_cer_and_diff(ref_shift, hyp_shift)
        self.assertEqual(cer_w, cer_exact)

        # 4. DNSMOS must be exempt from downward outlier dampening when DSP corroborates noise/clicks,
        # and NaN raw metrics must never leak NaN into engine_scores or fabricate a 3.0 G3 score.
        s_noisy = _make_base_sample(
            "NoisyMissedByPeers",
            dsp_overrides={"chunk_click_count": 5},
            raw_overrides={
                "nisqa_col": 4.3, "nisqa_dis": 4.3, "nisqa_noi": 4.3, "nisqa_mos": 4.3,
                "dnsmos_pro_mos": 4.2, "dnsmos_pro_var": 0.1,
                "squim_pesq": 3.8, "squim_stoi": 0.96, "squim_sisdr": 22.0,
                "dns_bak": 1.6, "dns_ovr": 1.8, "dns_sig": 2.4,
            },
        )
        compute_scores(s_noisy, self.cfg)
        self.assertNotIn("dnsmos", s_noisy.raw_metrics["rank_diagnostics"]["outlier_engines"])

        r_nan = SampleEvalResult(name="nan_guard", path="nan.wav", dsp={"mid_hnr_db": float("nan")})
        for k in ("utmosv2_mos", "nisqa_col", "nisqa_dis", "nisqa_noi", "nisqa_mos", "dns_sig", "dns_bak", "dns_ovr", "squim_stoi"):
            r_nan.raw_metrics[k] = float("nan")
        compute_scores(r_nan, self.cfg)
        self.assertTrue(all(v is None or math.isfinite(float(v)) for v in r_nan.engine_scores.values()))
        self.assertIsNone(r_nan.dim_scores["intelligibility"])

        # 5. Singing pitch timeline anomaly detection must read rmse_st / break_pct
        t3 = np.arange(int(3.0 * sr)) / float(sr)
        src_sing = (0.3 * np.sin(2.0 * np.pi * 220.0 * t3)).astype(np.float32)
        vc_sing = (0.3 * np.sin(2.0 * np.pi * np.where((t3 > 1.0) & (t3 < 2.0), 261.63, 220.0) * t3)).astype(np.float32)
        sp_out = compute_singing_pitch_metrics(vc_sing, src_sing, pitch_align_mode="octave_only")
        tl_sp = sp_out.pop("_timeline", [])
        r_sing = SampleEvalResult(name="OffKeySing", path="offkey.wav", raw_metrics=sp_out, timelines={"sing_pitch": tl_sp})
        anoms = detect_timeline_anomalies(r_sing, content_type="singing")
        self.assertGreaterEqual(len(anoms), 1)
        self.assertTrue(any("SingPitch" in str(a.get("type", "")) for a in anoms))

        # 6. Human aligner Group-CV respects De-ID cap, all-A vote OOF correlations, and exact simplex projection
        recs = []
        for idx, (nat, ac, intel, stab) in enumerate([
            (4.6, 3.5, 4.0, 4.0),
            (4.2, 3.8, 4.0, 4.0),
            (3.8, 4.2, 4.0, 4.0),
            (3.4, 4.5, 4.0, 4.0),
            (4.9, 4.9, 4.9, 4.9),
        ]):
            rec = {
                "name": f"S{idx}", "path": f"S{idx}.wav", "is_source": False,
                "dim_naturalness": nat, "dim_acoustic": ac, "dim_intelligibility": intel, "dim_stability": stab,
                "total_score": 0.3 * nat + 0.3 * ac + 0.2 * intel + 0.2 * stab,
            }
            if idx == 4:
                rec["dsp_deid_gate_cap"] = 2.60
                rec["total_score"] = 2.60
            recs.append(rec)
        votes_all_a = [(f"S{i}", f"S{j}", "A") for i in range(5) for j in range(i + 1, 5)]
        opt = optimize_perceptual_rank_profile(votes_all_a, recs, self.cfg)
        self.assertEqual(opt["cv_gate"]["cv_before_acc"], opt["before"]["pairwise_agreement_pct"])
        self.assertGreater(opt["cv_gate"]["cv_srcc_after"], 0.5)
        self.assertGreater(opt["cv_gate"]["cv_ktau_after"], 0.5)

        w_proj = _project_simplex_bounded(np.array([0.9, 0.9, 0.9, -2.0]), lo=0.05, hi=0.55, decimals=3)
        self.assertAlmostEqual(float(np.sum(w_proj)), 1.0, places=6)
        self.assertGreaterEqual(float(np.min(w_proj)), 0.05)
        self.assertLessEqual(float(np.max(w_proj)), 0.55)

        # 7. DistillMOS quiet fallback picks loudest window & batch config sig tracks scoring/singing gates
        quiet_lead = np.zeros(12 * sr, dtype=np.float32)
        quiet_lead[8 * sr : 11 * sr] = 0.004 * np.sin(2.0 * np.pi * 200.0 * np.arange(3 * sr) / float(sr))
        wins = _extract_windows(quiet_lead, sr=sr)
        self.assertGreaterEqual(wins[0][0], 5.0)
        sig1 = compute_batch_config_sig(self.cfg, {"utmos": True})
        cfg_alt = copy.deepcopy(self.cfg)
        cfg_alt.setdefault("deid_gate", {})["mode"] = "mild_beautify"
        sig2 = compute_batch_config_sig(cfg_alt, {"utmos": True})
        self.assertNotEqual(sig1, sig2)
        cfg_sing_a = copy.deepcopy(self.cfg)
        cfg_sing_a.setdefault("singing", {})["pitch_align_mode"] = "octave_only"
        cfg_sing_b = copy.deepcopy(self.cfg)
        cfg_sing_b.setdefault("singing", {})["pitch_align_mode"] = "semitone"
        self.assertNotEqual(
            compute_batch_config_sig(cfg_sing_a, {"sing_pitch": True}),
            compute_batch_config_sig(cfg_sing_b, {"sing_pitch": True}),
        )

        # 8. Summary De-ID scale separation (WavLM vs CAM++/ReDimNet2), p13 mild_beautify exemption,
        # badcase severity ordering, and WavLM/Authenticity windowing + short-clip guards
        from vc_eval.badcase_miner import _anomaly_severity
        from vc_eval.engines.p13_wavlm_sv import WavLMSVPlugin
        from vc_eval.metrics_authenticity import AuthenticityMetric
        from vc_eval.metrics_wavlm_sv import WavLMSpeakerMetric
        from vc_eval.scoring import generate_plain_summary

        src_s = compute_scores(_make_base_sample("SrcRef", is_source=True), self.cfg)
        vc_s = compute_scores(
            _make_base_sample("CleanVC", raw_overrides={"src_speaker_sim": 0.14, "redimnet2_src_sim": 0.16, "wavlm_src_sim": 0.65}),
            self.cfg,
            source_ref=src_s,
        )
        summ = generate_plain_summary([src_s, vc_s], self.cfg)
        self.assertFalse(any("0.65" in b for b in summ["bullets"]))

        r_wlm_hi = SampleEvalResult(name="beautify", path="b.wav", raw_metrics={"wavlm_src_sim": 0.90})
        self.assertEqual(WavLMSVPlugin().check_diagnostics(r_wlm_hi, cfg=cfg_alt), [])
        self.assertGreaterEqual(len(WavLMSVPlugin().check_diagnostics(r_wlm_hi, cfg=self.cfg)), 1)

        self.assertGreater(
            _anomaly_severity({"type": "Singing Pitch Off-Key / Break (SingPitch)"}),
            _anomaly_severity({"type": "Timbre Drift (CAM++)"}),
        )
        self.assertGreater(
            _anomaly_severity({"type": "Neural Vocoder Artifact (AASIST3)"}),
            _anomaly_severity({"type": "Timbre Drift (CAM++)"}),
        )

        # Mock-inference verification of WavLMSpeakerMetric short-clip baseline & silence-safe extract_embedding
        wlm_mock = WavLMSpeakerMetric.__new__(WavLMSpeakerMetric)
        wlm_mock.batch_size = 4
        encoded_energies = []

        def _fake_encode(seg, sr=16000):
            e = float(np.mean(np.asarray(seg, dtype=np.float32) ** 2))
            encoded_energies.append(e)
            return np.array([1.0, 0.0], dtype=np.float32)

        wlm_mock._encode_segment = _fake_encode
        wlm_mock._encode_equal_segments_batch = lambda segs, sr=16000: [_fake_encode(s, sr) for s in segs]
        short_out = wlm_mock.evaluate(np.ones(int(2.0 * sr), dtype=np.float32) * 0.1, sr=sr)
        self.assertEqual(short_out["wavlm_consistency_mean"], 0.85)
        encoded_energies.clear()
        long_lead_sil = np.zeros(24 * sr, dtype=np.float32)
        long_lead_sil[16 * sr : 22 * sr] = 0.2 * np.sin(2.0 * np.pi * 200.0 * np.arange(6 * sr) / float(sr))
        wlm_mock.extract_embedding(long_lead_sil, sr=sr)
        self.assertTrue(encoded_energies and all(e > 1e-4 for e in encoded_energies))

        # Mock-inference verification of AuthenticityMetric loudest fallback + CVaR p20
        auth_mock = AuthenticityMetric.__new__(AuthenticityMetric)
        auth_mock.batch_size = 4
        auth_seen_starts = []
        auth_scores_seq = iter([0.95, 0.90, 0.85, 0.80, 0.20])
        auth_mock._predict_chunk_real_prob = lambda ch, sr=16000: float(np.mean(ch ** 2) > 1e-7)
        auth_mock._predict_batch_real_probs = lambda chs, sr=16000: [next(auth_scores_seq, 0.9) for _ in chs]
        q_auth = auth_mock.evaluate(quiet_lead, sr=sr)
        self.assertGreaterEqual(q_auth["_timeline"][0]["t"], 5.0)
        act_wav = 0.2 * np.sin(2.0 * np.pi * 200.0 * np.arange(12 * sr) / float(sr)).astype(np.float32)
        cvar_auth = auth_mock.evaluate(act_wav, sr=sr)
        # Worst-20% CVaR of [0.95, 0.90, 0.85, 0.80, 0.20] is exact 0.20 (percentile(20) would interpolate to 0.68!)
        self.assertAlmostEqual(cvar_auth["auth_real_p20"], 0.20, places=4)

    def test_multisource_asr_cache_isolation_small_sample_gate_and_sparse_window_sampling(self) -> None:
        """Offline regression suite for multi-source ASR/cache isolation, tiny-sample promotion gate & sparse-speech windowing."""
        import copy
        from unittest import mock

        import soundfile as sf

        from vc_eval.audio_io import select_active_window_starts
        from vc_eval.engine import SerialMultiEngineEvaluator
        from vc_eval.human_aligner import evolve_alignment_profile, optimize_perceptual_rank_profile
        from vc_eval.metrics_aasist3 import SpectraAASIST3Metric
        from vc_eval.metrics_asr import compute_cer_and_diff
        from vc_eval.metrics_authenticity import AuthenticityMetric
        from vc_eval.metrics_distillmos import _extract_windows as distill_windows
        from vc_eval.metrics_dnsmos_pro import _chunk_for_dnsmos_pro
        from vc_eval.metrics_redimnet2 import ReDimNet2SpeakerMetric
        from vc_eval.metrics_singmos import SingMOSMetric
        from vc_eval.metrics_utmos import _extract_active_windows as utmos_windows
        from vc_eval.metrics_wavlm_sv import WavLMSpeakerMetric
        from vc_eval.metrics_whisper import compute_wer_or_cer_diff
        from vc_eval.runtime_cache import EvalResultHashCache

        sr = 16000

        # ------------------------------------------------------------------
        # 1. Sparse speech burst inside 180s silence (active-first windowing)
        # ------------------------------------------------------------------
        long_sparse = np.zeros(180 * sr, dtype=np.float32)
        burst_t = np.arange(4 * sr, dtype=np.float32) / float(sr)
        long_sparse[51 * sr : 55 * sr] = 0.22 * np.sin(2.0 * np.pi * 220.0 * burst_t)

        # Direct helper check: loud 4s burst & quiet 1s burst (below -40 dBFS)
        starts_4s = select_active_window_starts(long_sparse, sr=sr, win_samples=4 * sr, hop_samples=2 * sr, max_windows=16, active_thresh=0.25)
        self.assertTrue(starts_4s)
        self.assertTrue(all(48 * sr <= s <= 55 * sr for s in starts_4s))

        long_quiet_burst = np.zeros(180 * sr, dtype=np.float32)
        long_quiet_burst[51 * sr : 52 * sr] = 0.004 * np.sin(2.0 * np.pi * 220.0 * np.arange(sr, dtype=np.float32) / float(sr))
        q_starts = select_active_window_starts(long_quiet_burst, sr=sr, win_samples=4 * sr, hop_samples=2 * sr, max_windows=16, active_thresh=0.25, fallback_loudest=True)
        self.assertEqual(len(q_starts), 1)
        self.assertGreater(float(np.mean(long_quiet_burst[q_starts[0] : q_starts[0] + 4 * sr] ** 2)), 1e-8)

        # UTMOSv2, DistillMOS, DNSMOS Pro extractors all land on [51s..55s]
        u_wins = utmos_windows(long_sparse, sr=sr)
        self.assertTrue(u_wins and all(float(np.mean(ch ** 2)) > 1e-4 for _, _, ch in u_wins))
        d_wins = distill_windows(long_sparse, sr=sr)
        self.assertTrue(d_wins and all(float(np.mean(ch ** 2)) > 1e-4 for _, _, ch in d_wins))
        dp_wins = _chunk_for_dnsmos_pro(long_sparse, sr=sr)
        self.assertTrue(dp_wins and all(float(np.mean(ch ** 2)) > 1e-4 for _, _, ch in dp_wins))

        # SingMOS, AASIST3, ReDimNet2, WavLM-SV, Authenticity mocked inference checks
        sm_mock = SingMOSMetric.__new__(SingMOSMetric)
        sm_energies = []
        sm_mock._predict_chunk = lambda ch: (sm_energies.append(float(np.mean(ch ** 2))), 4.0)[1]
        sm_mock.evaluate(long_sparse)
        self.assertTrue(sm_energies and all(e > 1e-4 for e in sm_energies))

        aa_mock = SpectraAASIST3Metric.__new__(SpectraAASIST3Metric)
        aa_energies = []
        aa_mock._score_windows = lambda ws: [aa_energies.append(float(np.mean(w ** 2))) or 0.9 for w in ws]
        aa_mock.evaluate(long_sparse, sr=sr)
        self.assertTrue(aa_energies and all(e > 1e-5 for e in aa_energies))

        rd_mock = ReDimNet2SpeakerMetric.__new__(ReDimNet2SpeakerMetric)
        rd_energies = []
        rd_mock._encode_segment = lambda seg, sr=16000: (rd_energies.append(float(np.mean(seg ** 2))), np.array([1.0, 0.0], dtype=np.float32))[1]
        rd_mock.extract_embedding(long_sparse, sr=sr)
        self.assertTrue(rd_energies and all(e > 1e-4 for e in rd_energies))
        rd_energies.clear()
        rd_out = rd_mock.evaluate(long_sparse, sr=sr)
        self.assertTrue(rd_out["_timeline"] and all(e > 1e-4 for e in rd_energies))

        wlm_mock = WavLMSpeakerMetric.__new__(WavLMSpeakerMetric)
        wlm_mock.batch_size = 4
        wlm_energies = []
        wlm_mock._encode_segment = lambda seg, sr=16000: (wlm_energies.append(float(np.mean(seg ** 2))), np.array([1.0, 0.0], dtype=np.float32))[1]
        wlm_mock._encode_equal_segments_batch = lambda segs, sr=16000: [wlm_mock._encode_segment(s, sr=sr) for s in segs]
        wlm_mock.extract_embedding(long_sparse, sr=sr)
        self.assertTrue(wlm_energies and all(e > 1e-4 for e in wlm_energies))

        auth_mock = AuthenticityMetric.__new__(AuthenticityMetric)
        auth_mock.batch_size = 4
        auth_energies = []
        auth_mock._predict_chunk_real_prob = lambda ch, sr=16000: (auth_energies.append(float(np.mean(ch ** 2))), 0.9)[1]
        auth_mock._predict_batch_real_probs = lambda chs, sr=16000: [auth_mock._predict_chunk_real_prob(c, sr=sr) for c in chs]
        auth_mock.evaluate(long_sparse, sr=sr)
        self.assertTrue(auth_energies and all(e > 1e-4 for e in auth_energies))

        # ------------------------------------------------------------------
        # 2. HumanAligner tiny-sample (<6 decisive pairs or <4 distinct groups) promotion gate
        # ------------------------------------------------------------------
        tiny_recs = [
            {"name": "M0", "path": "M0.wav", "dim_naturalness": 4.8, "dim_acoustic": 2.0, "dim_intelligibility": 3.5, "dim_stability": 3.5, "total_score": 3.45},
            {"name": "M1", "path": "M1.wav", "dim_naturalness": 4.1, "dim_acoustic": 3.0, "dim_intelligibility": 3.5, "dim_stability": 3.5, "total_score": 3.53},
            {"name": "M2", "path": "M2.wav", "dim_naturalness": 3.2, "dim_acoustic": 4.2, "dim_intelligibility": 3.5, "dim_stability": 3.5, "total_score": 3.62},
            {"name": "M3", "path": "M3.wav", "dim_naturalness": 2.3, "dim_acoustic": 4.9, "dim_intelligibility": 3.5, "dim_stability": 3.5, "total_score": 3.56},
        ]
        # 5 decisive pairs (<6) must NEVER auto-promote in either entrypoint
        votes_5 = [("M0", "M1", "A"), ("M0", "M2", "A"), ("M0", "M3", "A"), ("M1", "M2", "A"), ("M1", "M3", "A")]
        ev5 = evolve_alignment_profile(tiny_recs, votes_5, self.cfg)
        self.assertFalse(ev5["promoted"])
        self.assertIsNotNone(ev5["promotion_blocked_reason"])
        opt5 = optimize_perceptual_rank_profile(votes_5, tiny_recs, self.cfg)
        self.assertFalse(opt5["promoted"])
        self.assertIsNotNone(opt5["cv_gate"]["blocked_reason"])

        # 8 decisive votes repeated on only 2 distinct pairs (<4 groups) must also be blocked
        votes_2grp = [("M0", "M3", "A")] * 4 + [("M1", "M2", "A")] * 4
        ev_2g = evolve_alignment_profile(tiny_recs, votes_2grp, self.cfg)
        self.assertFalse(ev_2g["promoted"])
        opt_2g = optimize_perceptual_rank_profile(votes_2grp, tiny_recs, self.cfg)
        self.assertFalse(opt_2g["promoted"])

        # 6 decisive pairs across 6 distinct pairs with genuine OOF gain CAN promote
        votes_6 = votes_5 + [("M2", "M3", "A")]
        opt6 = optimize_perceptual_rank_profile(votes_6, tiny_recs, self.cfg)
        self.assertTrue(opt6["promoted"])
        self.assertGreater(opt6["cv_gate"]["cv_after_acc"], opt6["cv_gate"]["cv_before_acc"])

        # ------------------------------------------------------------------
        # 3. Multi-source ASR pairing + multi-ASR cache isolation (FunASR + Whisper + Qwen3)
        # ------------------------------------------------------------------
        with tempfile.TemporaryDirectory() as tmp_d:
            td = Path(tmp_d)
            t1 = np.arange(int(1.2 * sr), dtype=np.float32) / float(sr)
            f_src1 = td / "src1.wav"
            f_src2 = td / "src2.wav"
            f_src_empty = td / "src_empty.wav"
            f_vc1 = td / "vc1.wav"
            f_vc2 = td / "vc2.wav"
            f_vc_empty = td / "vc_empty.wav"
            # Distinct waveforms so audio content digests differ
            sf.write(f_src1, 0.25 * np.sin(2.0 * np.pi * 220.0 * t1), sr, subtype="PCM_16")
            sf.write(f_src2, 0.25 * np.sin(2.0 * np.pi * 330.0 * t1), sr, subtype="PCM_16")
            sf.write(f_src_empty, 0.001 * np.sin(2.0 * np.pi * 150.0 * t1), sr, subtype="PCM_16")
            sf.write(f_vc1, 0.25 * np.sin(2.0 * np.pi * 240.0 * t1), sr, subtype="PCM_16")
            sf.write(f_vc2, 0.25 * np.sin(2.0 * np.pi * 350.0 * t1), sr, subtype="PCM_16")
            sf.write(f_vc_empty, 0.25 * np.sin(2.0 * np.pi * 180.0 * t1), sr, subtype="PCM_16")

            # Map waveform fundamental freq (or filename stem) -> engine-specific transcripts
            def _identify_clip(wav_or_path) -> str:
                if isinstance(wav_or_path, str):
                    low = Path(wav_or_path).name.lower()
                    for tag in ("src_empty", "vc_empty", "src1", "src2", "vc1", "vc2"):
                        if tag in low:
                            return tag
                arr = np.asarray(wav_or_path, dtype=np.float32).reshape(-1)
                if float(np.max(np.abs(arr))) < 0.01:
                    return "src_empty"
                spec = np.abs(np.fft.rfft(arr))
                freqs = np.fft.rfftfreq(len(arr), 1.0 / sr)
                f_peak = float(freqs[int(np.argmax(spec))])
                return min(
                    [("vc_empty", 180.0), ("src1", 220.0), ("vc1", 240.0), ("src2", 330.0), ("vc2", 350.0)],
                    key=lambda kv: abs(kv[1] - f_peak),
                )[0]

            call_counts = {"asr": 0, "whisper": 0, "qwen3_asr": 0}
            asr_map = {"src1": "你好世界", "vc1": "你好世界", "src2": "今天天气真好", "vc2": "今天天气真好", "src_empty": "", "vc_empty": "随便一句"}
            wh_map = {"src1": "你好世界啊", "vc1": "你好世界啊", "src2": "天气真不错", "vc2": "天气真不错", "src_empty": "", "vc_empty": "随便一句"}
            qw_map = {"src1": "你好呀世界", "vc1": "你好呀世界", "src2": "今日天气极佳", "vc2": "今日天气极佳", "src_empty": "", "vc_empty": "随便一句"}

            class _FakeFunASR:
                def transcribe_batch(self, paths, hotwords=None):
                    call_counts["asr"] += len(paths)
                    return [asr_map[_identify_clip(p)] for p in paths]

                def evaluate(self, path, ref_text=None, hotwords=None):
                    call_counts["asr"] += 1
                    hyp = asr_map[_identify_clip(path)]
                    if ref_text:
                        cer, diffs = compute_cer_and_diff(ref_text, hyp)
                    else:
                        cer, diffs = None, []
                    return {"asr_text": hyp, "asr_cer": cer, "asr_diff": diffs}

            class _FakeWhisper:
                def evaluate(self, wav_16k, ref_text=None, language="zh", hotwords=None):
                    call_counts["whisper"] += 1
                    hyp = wh_map[_identify_clip(wav_16k)]
                    if ref_text:
                        err, diffs, kind = compute_wer_or_cer_diff(ref_text, hyp, language=language)
                    else:
                        err, diffs, kind = None, [], "CER"
                    return {"whisper_text": hyp, "whisper_err": err, "whisper_diff": diffs, "whisper_metric_kind": kind}

            class _FakeQwen3:
                def evaluate(self, wav_16k, ref_text=None, language="zh", hotwords=None):
                    call_counts["qwen3_asr"] += 1
                    hyp = qw_map[_identify_clip(wav_16k)]
                    if ref_text:
                        err, diffs, kind = compute_wer_or_cer_diff(ref_text, hyp, language=language)
                    else:
                        err, diffs, kind = None, [], "CER"
                    return {"qwen3_asr_text": hyp, "qwen3_asr_err": err, "qwen3_asr_diff": diffs, "qwen3_asr_metric_kind": kind}

            import vc_eval.engine as eng_mod
            import vc_eval.metrics_asr as m_asr_mod
            import vc_eval.metrics_qwen3_asr as m_qw_mod
            import vc_eval.metrics_whisper as m_wh_mod
            import vc_eval.runtime_cache as rc_mod

            cache_inst = EvalResultHashCache(cache_file=td / "eval_cache.json")
            cfg_asr = copy.deepcopy(self.cfg)
            cfg_asr.setdefault("runtime", {})["language"] = "zh"
            cfg_asr["runtime"]["device"] = "cpu"
            cfg_asr["runtime"]["enable_eval_cache"] = True
            cfg_asr["runtime"]["parallel_cpu_gpu"] = False
            cfg_asr["runtime"]["model_cache_mode"] = "off"

            sel_engines = {k: False for k in cfg_asr.get("runtime", {}).get("engines", {})}
            sel_engines.update({"asr": True, "whisper": True, "qwen3_asr": True})

            fake_status = [{"key": k, "ready": True} for k in ("asr", "whisper", "qwen3_asr")]
            multi_items = [
                {"path": str(f_src1), "name": "src1", "is_source": True},
                {"path": str(f_src2), "name": "src2", "is_source": True},
                {"path": str(f_src_empty), "name": "src_empty", "is_source": True},
                {"path": str(f_vc1), "name": "vc1", "source_path": str(f_src1), "is_source": False},
                {"path": str(f_vc2), "name": "vc2", "source_path": str(f_src2), "is_source": False},
                {"path": str(f_vc_empty), "name": "vc_empty", "source_path": str(f_src_empty), "is_source": False},
            ]

            with (
                mock.patch.object(eng_mod, "is_qwen3_asr_supported", return_value=True),
                mock.patch.object(eng_mod, "get_eval_cache", return_value=cache_inst),
                mock.patch.object(eng_mod, "inspect_models_status", return_value=fake_status),
                mock.patch.object(m_asr_mod, "FunASRMetric", lambda **kw: _FakeFunASR()),
                mock.patch.object(m_wh_mod, "WhisperMultilingualASRMetric", lambda **kw: _FakeWhisper()),
                mock.patch.object(m_qw_mod, "Qwen3ASRMetric", lambda **kw: _FakeQwen3()),
                mock.patch.object(rc_mod, "get_or_load_model", lambda key, loader, **kw: (loader(), False)),
            ):
                ev = SerialMultiEngineEvaluator(cfg_asr, selected_engines=sel_engines, language="zh")
                res1 = ev.evaluate_items(multi_items, include_source_baseline=False)
                by_name1 = {r.name: r for r in res1}

                # Each VC matches its OWN source across all 3 ASR engines (zero cross-source overwrite!)
                for vc_nm in ("vc1", "vc2"):
                    self.assertEqual(by_name1[vc_nm].raw_metrics["asr_cer"], 0.0)
                    self.assertEqual(by_name1[vc_nm].raw_metrics["whisper_err"], 0.0)
                    self.assertEqual(by_name1[vc_nm].raw_metrics["qwen3_asr_err"], 0.0)
                    self.assertEqual(by_name1[vc_nm].raw_metrics["asr_text"], asr_map[vc_nm])
                    self.assertEqual(by_name1[vc_nm].raw_metrics["whisper_text"], wh_map[vc_nm])
                    self.assertEqual(by_name1[vc_nm].raw_metrics["qwen3_asr_text"], qw_map[vc_nm])

                # Empty source transcript never cross-contaminates with src1/src2
                self.assertIsNone(by_name1["vc_empty"].raw_metrics["asr_cer"])
                self.assertIsNone(by_name1["vc_empty"].raw_metrics["whisper_err"])
                self.assertIsNone(by_name1["vc_empty"].raw_metrics["qwen3_asr_err"])

                # Run 2 on valid paired items hits cache 100% across all 3 ASR engines (zero model calls!)
                call_counts.update({"asr": 0, "whisper": 0, "qwen3_asr": 0})
                valid_items = [it for it in multi_items if "empty" not in it["name"]]
                res2 = ev.evaluate_items(valid_items, include_source_baseline=False)
                by_name2 = {r.name: r for r in res2}
                self.assertEqual(call_counts, {"asr": 0, "whisper": 0, "qwen3_asr": 0})
                for vc_nm in ("vc1", "vc2"):
                    self.assertEqual(by_name2[vc_nm].raw_metrics["asr_cer"], 0.0)
                    self.assertEqual(by_name2[vc_nm].raw_metrics["whisper_err"], 0.0)
                    self.assertEqual(by_name2[vc_nm].raw_metrics["qwen3_asr_err"], 0.0)
                    self.assertEqual(by_name2[vc_nm].raw_metrics["whisper_text"], wh_map[vc_nm])
                    self.assertEqual(by_name2[vc_nm].raw_metrics["qwen3_asr_text"], qw_map[vc_nm])

                # Run 3: Multi-source extra_ref mode (NO is_source=True rows in items, only source_path!)
                cache_extra = EvalResultHashCache(cache_file=td / "eval_cache_extra.json")
                with mock.patch.object(eng_mod, "get_eval_cache", return_value=cache_extra):
                    extra_items = [
                        {"path": str(f_vc1), "name": "vc1", "source_path": str(f_src1), "is_source": False},
                        {"path": str(f_vc2), "name": "vc2", "source_path": str(f_src2), "is_source": False},
                    ]
                    res_ex1 = ev.evaluate_items(extra_items, include_source_baseline=False)
                    by_ex1 = {r.name: r for r in res_ex1}
                    for vc_nm in ("vc1", "vc2"):
                        self.assertEqual(by_ex1[vc_nm].raw_metrics["asr_cer"], 0.0)
                        self.assertEqual(by_ex1[vc_nm].raw_metrics["whisper_err"], 0.0)
                        self.assertEqual(by_ex1[vc_nm].raw_metrics["qwen3_asr_err"], 0.0)
                    # Second run in extra_ref mode hits cache cleanly (zero model calls!)
                    call_counts.update({"asr": 0, "whisper": 0, "qwen3_asr": 0})
                    res_ex2 = ev.evaluate_items(extra_items, include_source_baseline=False)
                    self.assertEqual(call_counts, {"asr": 0, "whisper": 0, "qwen3_asr": 0})
                    self.assertEqual(res_ex2[0].raw_metrics["qwen3_asr_err"], 0.0)
                    self.assertEqual(res_ex2[1].raw_metrics["qwen3_asr_err"], 0.0)

    def test_v0611_dynamic_free_vram_guard_and_web_idle_release(self) -> None:
        """Verify live free-VRAM budget contraction, release_idle_gpu_models(), and WebEvalServer idle release timer."""
        from unittest import mock
        from vc_eval.runtime_cache import ModelResidentCache, get_resident_budget

        # 1. get_resident_budget dynamically shrinks on low free VRAM (while keeping explicit vram_gb deterministic)
        b_full = get_resident_budget("auto", vram_gb=8.0, ram_gb=32.0, free_vram_gb=6.5)
        self.assertEqual(b_full["max_gpu_mb"], 2600)
        self.assertEqual(b_full["max_gpu_models"], 3)
        self.assertFalse(b_full["vram_tight"])

        b_tight = get_resident_budget("auto", vram_gb=8.0, ram_gb=32.0, free_vram_gb=2.6)
        self.assertTrue(b_tight["vram_tight"])
        self.assertLessEqual(b_tight["max_gpu_mb"], 1500)
        self.assertLessEqual(b_tight["max_gpu_models"], 2)

        b_starved = get_resident_budget("auto", vram_gb=8.0, ram_gb=32.0, free_vram_gb=1.1)
        self.assertTrue(b_starved["vram_tight"])
        self.assertEqual(b_starved["max_gpu_mb"], 0)
        self.assertEqual(b_starved["max_gpu_models"], 0)

        # 2. ModelResidentCache.release_idle_gpu_models evicts unpinned GPU entries & clears allocator
        cache = ModelResidentCache()
        with mock.patch("vc_eval.runtime_cache.get_resident_budget", return_value={
            "mode": "auto", "max_gpu_mb": 2600, "max_gpu_models": 3,
            "max_cpu_mb": 1600, "max_cpu_models": 4,
            "max_ram_offload_mb": 0, "max_ram_offload_models": 0,
        }), mock.patch("vc_eval.runtime_cache.detect_gpu_free_vram_gb", return_value=6.0):
            cache.get_or_load("k_gpu|cuda:0", lambda: object(), est_mb=500, on_gpu=True, gpu_device="cuda:0")
            cache.get_or_load("k_cpu|cpu", lambda: object(), est_mb=300, on_gpu=False)
            self.assertEqual(sum(1 for e in cache._entries.values() if e.on_gpu), 1)
            evicted = cache.release_idle_gpu_models(keep_in_ram=False)
            self.assertEqual(evicted, 1)
            self.assertEqual(sum(1 for e in cache._entries.values() if e.on_gpu), 0)
            self.assertEqual(sum(1 for e in cache._entries.values() if not e.on_gpu), 1)

        # 3. WebEvalServer automatically invokes release_idle_gpu_models(keep_in_ram=False) after idle timeout
        release_calls: List[bool] = []

        class _SpyCache:
            def release_idle_gpu_models(self, keep_in_ram: bool = False) -> int:
                release_calls.append(keep_in_ram)
                return 0

        with tempfile.TemporaryDirectory() as tmp_dir:
            td = Path(tmp_dir)
            srv = create_web_server(
                host="127.0.0.1",
                port=0,
                media_dir=td / "media",
                votes_path=td / "votes.jsonl",
                jobs_dir=td / "jobs",
                evaluator_factory=_FastFakeEvaluator,
                idle_vram_release_sec=0.15,
            )
            port = srv.server_address[1]
            threading.Thread(target=srv.serve_forever, daemon=True).start()
            try:
                with mock.patch("vc_eval.web.server.get_model_cache", return_value=_SpyCache()):
                    src_b = _write_test_wav(td / "s.wav", freq=180.0)
                    c1_b = _write_test_wav(td / "c1.wav", freq=240.0)
                    mp_body, mp_ct = _encode_multipart(
                        {"language": "zh", "content_type": "speech", "preset": "fast_5"},
                        [("source", "src.wav", src_b), ("samples", "c1.wav", c1_b)],
                    )
                    conn = http.client.HTTPConnection("127.0.0.1", port, timeout=10)
                    conn.request("POST", "/api/evaluate", body=mp_body, headers={"Content-Type": mp_ct})
                    r_post = conn.getresponse()
                    jid = json.loads(r_post.read().decode("utf-8"))["job_id"]
                    conn.close()

                    # Wait for job completion + 0.15s idle timer firing
                    deadline = time.monotonic() + 8.0
                    while time.monotonic() < deadline and not release_calls:
                        time.sleep(0.05)
                    self.assertTrue(len(release_calls) >= 1, f"Idle VRAM release did not trigger for job {jid}")
                    self.assertEqual(release_calls[0], False)

                    # Health endpoint exposes idle_vram_release_sec
                    conn_h = http.client.HTTPConnection("127.0.0.1", port, timeout=5)
                    conn_h.request("GET", "/api/health")
                    rh = json.loads(conn_h.getresponse().read().decode("utf-8"))
                    conn_h.close()
                    self.assertEqual(rh["idle_vram_release_sec"], 0.15)
                    self.assertIn("gpu_free_vram_gb", rh)
            finally:
                srv.shutdown()
                srv.server_close()

    def test_v0640_psychoacoustic_cpps_pumping_clipping_tail_and_bottleneck(self) -> None:
        """v0.64.0: CPPS hoarseness (with source protection), chunk pumping, clipping, VAD edge, cross-engine tail & bottleneck drag."""
        from vc_eval.rank_audit import _make_base_sample
        from vc_eval.scoring import build_actionable_recommendations, compute_scores

        cfg = copy.deepcopy(self.cfg)
        src_clean = _make_base_sample("SrcClean", is_source=True, dsp_overrides={"cpps_db": 15.2})
        compute_scores(src_clean, cfg)

        # 1. CPPS hoarseness penalty + source breathiness protection
        vc_clear = _make_base_sample("ClearHarmonic", dsp_overrides={"cpps_db": 15.0})
        vc_hoarse = _make_base_sample("HoarseCollapsed", dsp_overrides={"cpps_db": 6.6})
        compute_scores(vc_clear, cfg, source_ref=src_clean)
        compute_scores(vc_hoarse, cfg, source_ref=src_clean)
        self.assertEqual(vc_clear.dsp["penalty_breakdown"]["cpps_pen"], 0.0)
        self.assertGreater(vc_hoarse.dsp["penalty_breakdown"]["cpps_pen"], 0.18)
        self.assertGreater(vc_clear.total_score, vc_hoarse.total_score + 0.12)
        recs_hoarse = build_actionable_recommendations(vc_hoarse, source=src_clean)
        self.assertTrue(any("CPPS" in (r.get("evidence") or "") for r in recs_hoarse))

        src_breathy = _make_base_sample("SrcBreathy", is_source=True, dsp_overrides={"cpps_db": 8.4})
        vc_breathy_ok = _make_base_sample("BreathyInherited", dsp_overrides={"cpps_db": 8.0})
        compute_scores(src_breathy, cfg)
        compute_scores(vc_breathy_ok, cfg, source_ref=src_breathy)
        self.assertEqual(vc_breathy_ok.dsp["penalty_breakdown"]["cpps_pen"], 0.0)

        # 2. Direct rhythmic streaming chunk-pumping penalty even without neural tail < 2.0
        vc_steady = _make_base_sample("SteadyVC", dsp_overrides={"chunk_pumping_index": 8.0})
        vc_pumping = _make_base_sample("PumpingVC", dsp_overrides={"chunk_pumping_index": 58.0})
        compute_scores(vc_steady, cfg, source_ref=src_clean)
        compute_scores(vc_pumping, cfg, source_ref=src_clean)
        self.assertEqual(vc_steady.dsp["penalty_breakdown"]["pump_pen"], 0.0)
        self.assertGreater(vc_pumping.dsp["penalty_breakdown"]["pump_pen"], 0.15)
        self.assertGreater(vc_steady.total_score, vc_pumping.total_score + 0.08)

        # 3. Direct digital hard-clipping distortion penalty on both G1 & G2
        vc_clipped = _make_base_sample("ClippedVC", dsp_overrides={"clip_pct": 2.4, "peak_db": -0.02})
        compute_scores(vc_clipped, cfg, source_ref=src_clean)
        self.assertGreater(vc_clipped.dsp["penalty_breakdown"]["clip_pen"], 0.25)
        self.assertGreater(vc_steady.total_score, vc_clipped.total_score + 0.15)

        # 4. VAD onset/tail syllable truncation & severe edge leak penalty
        vc_edged = _make_base_sample(
            "VadChoppedVC",
            dsp_overrides={
                "vad_onset_clip_risk": True,
                "vad_tail_clip_risk": True,
                "head_lead_sec": 0.4,
                "head_noise_peak_db": -28.0,
            },
        )
        compute_scores(vc_edged, cfg, source_ref=src_clean)
        self.assertGreaterEqual(vc_edged.dsp["penalty_breakdown"]["edge_pen"], 0.14)
        self.assertGreater(vc_steady.total_score, vc_edged.total_score + 0.05)

        # 5. Cross-engine SCOREQ / DistillMOS tail collapse works even when UTMOSv2 is absent (e.g. Fast preset)
        vc_fast_ok = _make_base_sample(
            "FastClean",
            raw_overrides={"utmosv2_mos": None, "utmosv2_p20": None, "utmosv2_min": None},
        )
        vc_fast_dip = _make_base_sample(
            "FastGlitch",
            dsp_overrides={"chunk_click_count": 4},
            raw_overrides={
                "utmosv2_mos": None, "utmosv2_p20": None, "utmosv2_min": None,
                "scoreq_mos": 4.05, "scoreq_p20": 3.55, "scoreq_min": 1.20,
                "distillmos_mos": 4.05, "distillmos_p20": 3.50, "distillmos_min": 1.30,
            },
        )
        compute_scores(vc_fast_ok, cfg, source_ref=src_clean)
        compute_scores(vc_fast_dip, cfg, source_ref=src_clean)
        self.assertGreater(vc_fast_dip.dsp["penalty_breakdown"]["local_pen"], 0.15)
        self.assertGreater(vc_fast_dip.raw_metrics["rank_diagnostics"]["coincidence_penalty"], 0.15)
        self.assertGreater(vc_fast_ok.total_score, vc_fast_dip.total_score + 0.35)

        # 6. Non-compensatory bottleneck drag prevents catastrophic single-dimension failure from beating balanced voice
        vc_balanced = _make_base_sample(
            "BalancedVoice",
            raw_overrides={
                "utmosv2_mos": 3.90, "utmosv2_p20": 3.85, "utmosv2_min": 3.70,
                "scoreq_mos": 3.90, "scoreq_p20": 3.85, "scoreq_min": 3.70,
                "distillmos_mos": 3.90, "distillmos_p20": 3.85, "distillmos_min": 3.70,
                "nisqa_col": 3.90, "nisqa_dis": 3.90, "nisqa_noi": 3.90, "nisqa_mos": 3.90,
                "dns_sig": 3.90, "dns_bak": 4.15, "dns_ovr": 3.85,
                "dnsmos_pro_mos": 3.90, "squim_pesq": 3.60, "squim_stoi": 0.96, "squim_sisdr": 20.0,
                "qwen3_asr_err": 0.02, "asr_cer": 0.02,
            },
        )
        vc_swallow = _make_base_sample(
            "LopsidedSwallow",
            raw_overrides={
                "utmosv2_mos": 4.35, "utmosv2_p20": 4.25, "utmosv2_min": 4.10,
                "scoreq_mos": 4.35, "scoreq_p20": 4.25, "scoreq_min": 4.10,
                "distillmos_mos": 4.35, "distillmos_p20": 4.25, "distillmos_min": 4.10,
                "nisqa_col": 4.45, "nisqa_dis": 4.55, "nisqa_noi": 4.45, "nisqa_mos": 4.45,
                "dns_sig": 4.10, "dns_bak": 4.35, "dns_ovr": 4.05,
                "dnsmos_pro_mos": 4.30, "squim_pesq": 3.85, "squim_stoi": 0.97, "squim_sisdr": 23.0,
                "qwen3_asr_err": 0.52, "asr_cer": 0.52,
            },
        )
        compute_scores(vc_balanced, cfg, source_ref=src_clean)
        compute_scores(vc_swallow, cfg, source_ref=src_clean)
        self.assertEqual(vc_balanced.raw_metrics["rank_diagnostics"]["bottleneck_drag"], 0.0)
        self.assertGreater(vc_swallow.raw_metrics["rank_diagnostics"]["bottleneck_drag"], 0.10)
        self.assertEqual(vc_swallow.raw_metrics["rank_diagnostics"]["bottleneck_dim"], "intelligibility")
        self.assertGreater(vc_balanced.total_score, vc_swallow.total_score)

        # 7. Breathy source protection must also suppress CPPS R&D recommendation & singing BGM must exempt CPPS
        recs_breathy_ok = build_actionable_recommendations(vc_breathy_ok, source=src_breathy)
        self.assertFalse(any("CPPS" in (r.get("evidence") or "") for r in recs_breathy_ok))

        cfg_sing_bgm = copy.deepcopy(cfg)
        cfg_sing_bgm.setdefault("runtime", {})["content_type"] = "singing"
        vc_sing_bgm = _make_base_sample(
            "SingWithBGM",
            dsp_overrides={"cpps_db": 7.6, "singing_bgm_suspected": True},
            raw_overrides={"singing_bgm_suspected": True},
        )
        compute_scores(vc_sing_bgm, cfg_sing_bgm)
        self.assertEqual(vc_sing_bgm.dsp["penalty_breakdown"]["cpps_pen"], 0.0)
        recs_sing_bgm = build_actionable_recommendations(vc_sing_bgm)
        self.assertFalse(any("CPPS" in (r.get("evidence") or "") for r in recs_sing_bgm))

        # 8. Single-engine outlier hallucination (e.g. SCOREQ=1.25/min=1.15 when UTMOSv2=4.40 & DistillMOS=4.35, clean DSP)
        #    must NOT trigger local_pen or flip ranking against a mediocre 3.72 clip
        vc_sq_outlier = _make_base_sample(
            "ScoreqOutlier",
            raw_overrides={
                "utmosv2_mos": 4.40, "utmosv2_p20": 4.25, "utmosv2_min": 4.10,
                "distillmos_mos": 4.35, "distillmos_p20": 4.20, "distillmos_min": 4.05,
                "scoreq_mos": 1.25, "scoreq_p20": 1.20, "scoreq_min": 1.15,
            },
        )
        vc_mid_all = _make_base_sample(
            "MediocreAll",
            raw_overrides={
                "utmosv2_mos": 3.72, "utmosv2_p20": 3.58, "utmosv2_min": 3.45,
                "distillmos_mos": 3.68, "distillmos_p20": 3.55, "distillmos_min": 3.40,
                "scoreq_mos": 3.74, "scoreq_p20": 3.60, "scoreq_min": 3.48,
            },
        )
        compute_scores(vc_sq_outlier, cfg, source_ref=src_clean)
        compute_scores(vc_mid_all, cfg, source_ref=src_clean)
        self.assertIn("scoreq", vc_sq_outlier.raw_metrics["rank_diagnostics"]["outlier_engines"])
        self.assertEqual(vc_sq_outlier.dsp["penalty_breakdown"]["local_pen"], 0.0)
        self.assertGreater(vc_sq_outlier.total_score, vc_mid_all.total_score)

        # 9. HumanAligner parity: _compute_record_total mirrors bottleneck_drag (0 drift) & diagnose attributes v0.64.0 penalties
        from vc_eval.human_aligner import (
            _compute_record_total,
            _normalize_eval_record,
            _resolve_base_weights,
            diagnose_rank_disagreements,
        )

        w0, _, _ = _resolve_base_weights(cfg)
        rec_swallow = _normalize_eval_record(vc_swallow)
        ha_total = _compute_record_total(rec_swallow, w0, cfg=cfg)
        self.assertAlmostEqual(ha_total, vc_swallow.total_score, places=4)
        diag_inv = diagnose_rank_disagreements(
            votes=[("LopsidedSwallow", "BalancedVoice", "A")],
            eval_records=[vc_swallow, vc_balanced],
            cfg=cfg,
        )
        self.assertIn("bottleneck_drag", diag_inv["penalty_attribution_summary"])

        # 10. Disabling penalties cleanly disables all new penalties & bottleneck drag
        cfg_nopen = copy.deepcopy(cfg)
        cfg_nopen["penalties"]["enabled"] = False
        compute_scores(vc_swallow, cfg_nopen, source_ref=src_clean)
        self.assertEqual(vc_swallow.raw_metrics["rank_diagnostics"]["bottleneck_drag"], 0.0)
        self.assertAlmostEqual(
            _compute_record_total(_normalize_eval_record(vc_swallow), w0, cfg=cfg_nopen),
            vc_swallow.total_score,
            places=4,
        )

    def test_v0640_ui_polish_topdiv_env_col_width_aurora_and_batch_kpi(self) -> None:
        """v0.64.0: Verify Pro-mode TopBarDivider hidden, EnvModelsTab size col >= 104px, CompareTab 2x2 symmetry & Web DSP keys."""
        from PySide6.QtWidgets import QApplication
        import gui_app
        from vc_eval.gui.tab_batch import BatchTab
        from vc_eval.gui.tab_env import EnvModelsTab
        from vc_eval.web.showcase import _COMPACT_DSP_KEYS, _serialize_compact_dsp

        for key in (
            "cpps_db", "chunk_pumping_index", "clip_pct", "vad_onset_clip_risk", "vad_tail_clip_risk",
            "f0_median_hz", "low_freq_delta_vs_ref_pct", "hf_glitch_per_10s", "singing_bgm_suspected", "edge_flags",
        ):
            self.assertIn(key, _COMPACT_DSP_KEYS)

        # Verify _serialize_compact_dsp preserves list/scalar keys needed for zero-drift /api/recompute
        from vc_eval.scoring import SampleEvalResult, compute_scores
        full_dsp = {
            "effective_bw98_hz": 7400.0,
            "mid_hnr_db": 1.2,
            "band_low_60_300_pct": 66.0,
            "f0_median_hz": 210.0,
            "hf_glitch_per_10s": 24.0,
            "cpps_db": 11.5,
            "edge_flags": ["onset_chop"],
            "vad_onset_clip_risk": True,
        }
        compact = _serialize_compact_dsp(full_dsp)
        self.assertEqual(compact.get("f0_median_hz"), 210.0)
        self.assertEqual(compact.get("hf_glitch_per_10s"), 24.0)
        self.assertEqual(compact.get("edge_flags"), ["onset_chop"])

        raw_m = {
            "utmosv2_mos": 3.85, "utmosv2_p20": 2.10, "utmosv2_min": 1.90,
            "scoreq_mos": 3.80, "scoreq_p20": 3.55, "scoreq_min": 3.40,
            "distillmos_mos": 3.82, "distillmos_p20": 3.60, "distillmos_min": 3.45,
            "nisqa_mos": 4.00, "dns_bak": 4.20, "dns_ovr": 4.10, "dns_sig": 4.10,
            "dnsmos_pro_mos": 4.05, "squim_pesq": 3.70, "squim_stoi": 0.94, "squim_sisdr": 18.0,
            "qwen3_asr_err": 0.01, "src_speaker_sim": 0.18, "redimnet2_src_sim": 0.19,
            "timbre_consistency_mean": 0.90, "prosody_f0_corr": 0.84, "prosody_energy_corr": 0.85,
        }
        r_direct = SampleEvalResult(name="BoomGlitch", path="bg.wav", dsp=dict(full_dsp), raw_metrics=dict(raw_m))
        r_compact = SampleEvalResult(name="BoomGlitch", path="bg.wav", dsp=dict(compact), raw_metrics=dict(raw_m))
        compute_scores(r_direct, copy.deepcopy(self.cfg))
        compute_scores(r_compact, copy.deepcopy(self.cfg))
        self.assertGreater(r_direct.dsp["penalty_breakdown"]["boom_pen"], 0.0)
        self.assertGreater(r_direct.dsp["penalty_breakdown"]["coincidence_penalty"], 0.0)
        self.assertEqual(r_direct.total_score, r_compact.total_score)
        self.assertEqual(r_direct.dim_scores, r_compact.dim_scores)

        # Verify Web CSS guards (no collapsed Latency .compact-input, no Arena clipping, block-safe .veto-trigger)
        css_text = (ROOT / "vc_eval" / "web" / "static" / "styles.css").read_text(encoding="utf-8")
        self.assertIn(".sidebar-token-wrap .compact-input", css_text)
        self.assertIn("display: inline-block;\n  max-width: 100%;", css_text)
        self.assertIn("minmax(min(260px, 100%), 1fr)", css_text)
        self.assertIn("grid-template-columns: minmax(0, 1fr);", css_text)

        # Verify Web app.js clientFallbackRecompute mirrors mild_beautify full exemption & bottleneck_drag
        app_js = (ROOT / "vc_eval" / "web" / "static" / "app.js").read_text(encoding="utf-8")
        self.assertIn("_base_deid_gate", app_js)
        self.assertNotIn('deidMode === "mild_beautify" ? 3.20', app_js)
        self.assertIn("bVal < 2.45 && bGap >= 0.85", app_js)

        # Verify 4-language i18n parity for new telemetry keys & Qt mnemonic-safe && in English buttons/tabs
        import re
        from vc_eval.i18n import TRANSLATIONS

        for lang_code in ("en", "zh", "ja", "ko"):
            for k_diag in ("diag.meta_coincidence", "diag.meta_bottleneck", "diag.meta_outlier"):
                self.assertIn(k_diag, TRANSLATIONS[lang_code])
        for en_qt_key in (
            "batch.tab_leader", "batch.tab_sig", "wf.step3", "wf.btn_to_eval",
            "wf.btn_to_report", "wf.btn_back_eval", "wf.btn_run_all",
            "wf.btn_reveal_calib", "blind.mushra_finish_next", "blind.btn_save_evolve", "env.btn_pull",
        ):
            val_en = TRANSLATIONS["en"][en_qt_key]
            self.assertIsNone(
                re.search(r"(?<!&)&(?!&)", val_en),
                f"Unescaped single '&' in Qt button/tab i18n key {en_qt_key}: {val_en!r}",
            )

        app = QApplication.instance() or QApplication([])
        win = gui_app.VCEvalMainWindow(copy.deepcopy(self.cfg))
        try:
            win.resize(1280, 720)
            win.show()
            app.processEvents()

            win.set_ui_mode("pro", animate=False)
            app.processEvents()
            self.assertFalse(win._top_div.isVisible())
            self.assertEqual(win.tab_compare.btn_open_dir.objectName(), "MiniBtn")

            win.set_ui_mode("guided", animate=False)
            app.processEvents()
            self.assertTrue(win._top_div.isVisible())

            win.set_ui_mode("pro", animate=False)
            win._switch_page(1)
            win._switch_page(4)
            app.processEvents()
            batch_tab = win._loaded_tabs[1]
            env_tab = win._loaded_tabs[4]
            self.assertIsInstance(batch_tab, BatchTab)
            self.assertIsInstance(env_tab, EnvModelsTab)
            self.assertGreaterEqual(env_tab.table.columnWidth(6), 104)
            self.assertGreaterEqual(batch_tab.cmb_voip.minimumContentsLength(), 14)
        finally:
            win.close()
            win.deleteLater()
            app.processEvents()


if __name__ == "__main__":
    unittest.main()
