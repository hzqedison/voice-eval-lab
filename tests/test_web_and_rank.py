"""Deterministic offline unit & integration tests for Perceptual Rank Alignment and Web Arena."""

from __future__ import annotations

import copy
import http.client
import json
import subprocess
import sys
import tempfile
import threading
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
        self.assertGreater(clean.total_score, glitched.total_score + 0.35)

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
                self.assertEqual(eng_cat["summary"]["specialty"], 3)
                self.assertEqual(eng_cat["summary"]["legacy"], 7)
                self.assertEqual(eng_cat["summary"]["total"], 21)
                self.assertEqual(len(eng_cat["engines"]), 21)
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
                    raw_line = sse_resp.fp.readline()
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
            prefix = "window.__VC_EVAL_STATIC_DATA__ = "
            self.assertTrue(js_txt.startswith(prefix))
            data = json.loads(js_txt[len(prefix) :].rstrip(" ;\r\n"))
            self.assertEqual(data["mode"], "static")
            self.assertEqual(len(data["scenarios"]), 4)
            self.assertEqual(data["rank_audit"]["passed"], 12)
            self.assertEqual(data["engines_catalog"]["summary"]["total"], 21)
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
        self.assertEqual(len(plugins), 21)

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
        self.assertEqual(len(cmp_tab.engine_checks), 21)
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


if __name__ == "__main__":
    unittest.main()
