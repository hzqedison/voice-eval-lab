"""Regression tests for VoiceJudge-inspired QC upgrades in ai_judge.report and blind_web."""

from __future__ import annotations

import csv
import json
import tempfile
import unittest
from pathlib import Path

import numpy as np
import soundfile as sf

from vc_eval.ai_judge.protocol import WEIGHTS
from vc_eval.ai_judge.report import export as export_ai_report
from vc_eval.ai_judge.report import summarize as summarize_ai_report
from vc_eval.blind_web import analyze_blind_responses, export_blind_web_bundle


def _single_row(trial: str, group: str, scene: str, clip: str, score_val: float | None) -> dict:
    scores = {k: score_val for k in WEIGHTS}
    return {
        "trial": trial,
        "group": group,
        "scene": scene,
        "kind": "single",
        "control": "",
        "parent": "",
        "labels": [clip],
        "model": "mock",
        "result": {"status": "heard", "scores": scores, "defects": []},
    }


def _pair_row(
    trial: str,
    group: str,
    scene: str,
    labels: list[str],
    choice: str,
    *,
    control: str = "",
    parent: str = "",
    defective: int | None = None,
    error: str | None = None,
) -> dict:
    row = {
        "trial": trial,
        "group": group,
        "scene": scene,
        "kind": "pair",
        "control": control,
        "parent": parent,
        "labels": labels,
        "model": "mock",
        "defective": defective,
    }
    if error is not None:
        row["error"] = error
    else:
        row["result"] = {"status": "heard", "choice": choice, "scores": {}, "defects": []}
    return row


class TestAIJudgeBidirectionalAndSingleDiff(unittest.TestCase):
    def test_bidirectional_downgrade_position_bias_and_single_diff(self) -> None:
        rows = [
            # Consistent decisive win: A picked in both AB and BA orders (raw A then raw B)
            _pair_row("p1", "g1", "quiet", ["sys_a", "sys_b"], "A"),
            _pair_row("p1r", "g1", "quiet", ["sys_b", "sys_a"], "B", control="reverse", parent="p1"),
            # Flipped pair (B bias): both orders pick slot B -> order_inconsistent, MUST NOT count as win
            _pair_row("p2", "g1", "quiet", ["sys_a", "sys_c"], "B"),
            _pair_row("p2r", "g1", "quiet", ["sys_c", "sys_a"], "B", control="reverse", parent="p2"),
            # Consistent tie
            _pair_row("p3", "g1", "quiet", ["sys_b", "sys_c"], "tie"),
            _pair_row("p3r", "g1", "quiet", ["sys_c", "sys_b"], "tie", control="reverse", parent="p3"),
            # Unverified pair (reverse trial failed)
            _pair_row("p4", "g2", "noisy", ["sys_a", "sys_b"], "A"),
            _pair_row("p4r", "g2", "noisy", ["sys_b", "sys_a"], "B", control="reverse", parent="p4", error="TIMEOUT"),
            # Control aa/cut MUST be excluded from position_bias
            _pair_row("aa1", "g1", "quiet", ["sys_a", "sys_a"], "B", control="aa"),
            _pair_row("cut1", "g1", "quiet", ["sys_a", "sys_a"], "B", control="cut", defective=0),
            # Single-clip evaluations for single_diff comparison (tau=6.25 on 0-100 scale == 0.25 raw 1-5)
            _single_row("s1", "g1", "quiet", "sys_a", 4.4),  # 85.0
            _single_row("s2", "g1", "quiet", "sys_b", 3.9),  # 72.5 -> diff a-b = +12.5 > 6.25 -> sys_a wins
            _single_row("s3", "g1", "quiet", "sys_c", 3.7),  # 67.5 -> diff b-c = +5.0 <= 6.25 -> tie
        ]

        stats = summarize_ai_report(rows)

        # Legacy scenes behavior preserved verbatim
        self.assertEqual(stats["scenes"]["quiet"]["wins"]["sys_a"], 1)
        self.assertEqual(stats["scenes"]["quiet"]["wins"]["sys_c"], 1)
        self.assertEqual(stats["scenes"]["quiet"]["tie"], 1)
        self.assertEqual(stats["reverse"], {"hits": 2, "n": 3})

        # Position bias covers only non-error pair trials with control in ("", "reverse")
        # p1(A), p1r(B), p2(B), p2r(B), p3(tie), p3r(tie), p4(A) -> total=7, raw_a=2, raw_b=3, raw_tie=2
        pb = stats["position_bias"]
        self.assertEqual(pb["total"], 7)
        self.assertEqual(pb["raw_a"], 2)
        self.assertEqual(pb["raw_b"], 3)
        self.assertEqual(pb["raw_tie"], 2)
        self.assertEqual(pb["raw_unknown"], 0)
        self.assertAlmostEqual(pb["b_preference_rate"], round(3 / 5, 4))
        self.assertAlmostEqual(pb["tie_collapse_rate"], round(2 / 7, 4))

        # Bidirectional scenes downgrade flipped p2 and mark p4 unverified
        bi_q = stats["bidirectional_scenes"]["quiet"]
        self.assertEqual(bi_q["wins"], {"sys_a": 1})
        self.assertEqual(bi_q["tie"], 1)
        self.assertEqual(bi_q["order_inconsistent"], 1)
        self.assertEqual(bi_q["unverified"], 0)
        self.assertEqual(stats["bidirectional_scenes"]["noisy"]["unverified"], 1)
        self.assertEqual(stats["bidirectional_summary"]["verified_wins"], 1)
        self.assertEqual(stats["bidirectional_summary"]["verified_ties"], 1)
        self.assertEqual(stats["bidirectional_summary"]["order_inconsistent"], 1)
        self.assertEqual(stats["bidirectional_summary"]["unverified"], 1)
        self.assertAlmostEqual(stats["bidirectional_summary"]["consistency_rate"], round(2 / 3, 4))

        # single_diff with default tau=6.25 (0-100 scale == 0.25 on raw 1-5 scale)
        self.assertEqual(stats["single_diff_tie_tau"], 6.25)
        sd_map = {(x["clip_a"], x["clip_b"]): x for x in stats["single_diff"]}
        self.assertEqual(sd_map[("sys_a", "sys_b")]["winner"], "sys_a")
        self.assertEqual(sd_map[("sys_a", "sys_c")]["winner"], "sys_a")
        self.assertEqual(sd_map[("sys_b", "sys_c")]["winner"], "tie")

        # pair_vs_single_agreement compares verified pairs p1 (sys_a) and p3 (tie)
        pva = stats["pair_vs_single_agreement"]
        self.assertEqual(pva["compared"], 2)
        self.assertEqual(pva["agreed"], 2)
        self.assertEqual(pva["disagreed"], 0)
        self.assertEqual(pva["decisive_compared"], 1)
        self.assertEqual(pva["decisive_agreed"], 1)
        self.assertEqual(pva["agreement_rate"], 1.0)
        self.assertEqual(pva["decisive_agreement_rate"], 1.0)

        # Custom tighter tau=2.5 (0.10 on raw 1-5 scale) flips b vs c (delta=5.0) from tie to sys_b
        stats_tight = summarize_ai_report(rows, single_tie_tau=2.5)
        self.assertEqual(stats_tight["single_diff_tie_tau"], 2.5)
        sd_tight = {(x["clip_a"], x["clip_b"]): x for x in stats_tight["single_diff"]}
        self.assertEqual(sd_tight[("sys_b", "sys_c")]["winner"], "sys_b")
        self.assertEqual(stats_tight["pair_vs_single_agreement"]["disagreed"], 1)

        with tempfile.TemporaryDirectory() as td:
            out = Path(td)
            export_ai_report(rows, out, single_tie_tau=6.25)
            rep = json.loads((out / "report.json").read_text(encoding="utf-8"))
            self.assertIn("bidirectional_summary", rep["stats"])
            self.assertIn("single_diff", rep["stats"])
            self.assertIn("pair_vs_single_agreement", rep["stats"])
            md = (out / "report.md").read_text(encoding="utf-8")
            self.assertIn("bidirectional_summary", md)


class TestBlindWebVoiceJudgeQC(unittest.TestCase):
    def test_asymmetric_qc_split_bias_flags_and_in_place_rerun(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            trials = [
                {
                    "trial_id": f"t_{i}",
                    "is_anchor": False,
                    "stem": f"s_{i}",
                    "sys_a": "SysA",
                    "sys_b": "SysB",
                    "a_path": f"/a/{i}.wav",
                    "b_path": f"/b/{i}.wav",
                }
                for i in range(1, 7)
            ]
            trials.append({
                "trial_id": "t_anchor_01",
                "is_anchor": True,
                "expected": "A",
                "stem": "anc",
                "sys_a": "__anchor_clean__",
                "sys_b": "__anchor_degraded__",
                "a_path": "/anc/ok.wav",
                "b_path": "",
            })
            key_path = root / "answer_key.json"
            key_path.write_text(json.dumps({"title": "QC Test", "systems": ["SysA", "SysB"], "trials": trials}), encoding="utf-8")

            resp_dir = root / "responses"
            resp_dir.mkdir()

            # t_1: 2A unanimous -> gold_eval (A)
            # t_2: 2A + 1B (2/3 majority) -> gold_eval (A)
            # t_3: 1A + 1TIE -> train_only (A, weight 0.5)
            # t_4: 1A + 1B -> needs_arbitration
            # t_5: 1A + 1B + 1TIE -> dropped_conflict_tie
            # t_6: 3TIE -> dropped_tie
            r1 = {
                "participant_id": "r1_left_biased",
                "ui_language": "zh",
                "answers": [
                    {"trial_id": "t_anchor_01", "vote": "L", "swapped": False},
                    {"trial_id": "t_1", "vote": "L", "swapped": False, "score_a": 4.5, "score_b": 2.5},
                    {"trial_id": "t_2", "vote": "L", "swapped": False, "score_a": 4.0, "score_b": 3.0},
                    {"trial_id": "t_3", "vote": "L", "swapped": False},
                    {"trial_id": "t_4", "vote": "L", "swapped": False},
                    {"trial_id": "t_5", "vote": "L", "swapped": False},
                    {"trial_id": "t_6", "vote": "TIE", "swapped": False},
                    # Extra note: L-only on 5 decisive + 0 R is < 6 decisive; add a duplicate-free test below for slot_position_bias
                ],
            }
            r2 = {
                "participant_id": "r2_panel",
                "ui_language": "zh",
                "answers": [
                    {"trial_id": "t_anchor_01", "vote": "L", "swapped": False},
                    {"trial_id": "t_1", "vote": "A", "swapped": True, "score_a": 4.2, "score_b": 2.8},
                    {"trial_id": "t_2", "vote": "A", "swapped": True, "score_a": 4.1, "score_b": 3.2},
                    {"trial_id": "t_3", "vote": "TIE", "swapped": False},
                    {"trial_id": "t_4", "vote": "B", "swapped": False},
                    {"trial_id": "t_5", "vote": "B", "swapped": False},
                    {"trial_id": "t_6", "vote": "TIE", "swapped": False},
                ],
            }
            r3 = {
                "participant_id": "r3_tie_heavy",
                "ui_language": "en",
                "answers": [
                    {"trial_id": "t_anchor_01", "vote": "L", "swapped": False},
                    {"trial_id": "t_2", "vote": "B", "swapped": True},
                    {"trial_id": "t_5", "vote": "TIE", "swapped": False},
                    {"trial_id": "t_6", "vote": "TIE", "swapped": False},
                ],
            }
            for idx, payload in enumerate((r1, r2, r3), start=1):
                (resp_dir / f"rater_{idx}.json").write_text(json.dumps(payload), encoding="utf-8")

            res = analyze_blind_responses(key_path, resp_dir, out_dir=resp_dir)
            qc = res["qc_summary"]
            self.assertEqual(qc["gold_eval_trials"], 2)
            self.assertEqual(qc["train_only_trials"], 1)
            self.assertEqual(qc["needs_arbitration_trials"], 1)
            self.assertEqual(qc["dropped_conflict_tie_trials"], 1)
            self.assertEqual(qc["dropped_tie_trials"], 1)

            with open(res["gold_eval_csv"], encoding="utf-8-sig", newline="") as fh:
                gold_rows = list(csv.DictReader(fh))
            self.assertEqual([r["trial_id"] for r in gold_rows], ["t_1", "t_2"])
            self.assertTrue(all(r["human_winner"] == "A" and r["consensus_tier"] == "gold_eval" for r in gold_rows))

            with open(res["train_cleaned_csv"], encoding="utf-8-sig", newline="") as fh:
                train_rows = list(csv.DictReader(fh))
            self.assertEqual([r["trial_id"] for r in train_rows], ["t_1", "t_2", "t_3"])
            t3_row = next(r for r in train_rows if r["trial_id"] == "t_3")
            self.assertEqual(t3_row["consensus_tier"], "train_only")
            self.assertEqual(t3_row["confidence_weight"], "0.5")

            arb_q = json.loads(Path(res["arbitration_queue_json"]).read_text(encoding="utf-8"))
            self.assertEqual(len(arb_q), 1)
            self.assertEqual(arb_q[0]["trial_id"], "t_4")
            self.assertEqual(arb_q[0]["reason"], "opposing_decisive_conflict")
            self.assertEqual(arb_q[0]["raters"], {"r1_left_biased": "A", "r2_panel": "B"})

            # Check continuous score_b - score_a median bias for r1 (-2.0, -1.0, -1.0, -1.0, -1.0, 0.0 -> -1.0)
            by_pid = {r["participant_id"]: r for r in res["per_rater_summaries"]}
            self.assertEqual(by_pid["r1_left_biased"]["raw_left_clicks"], 5)
            self.assertEqual(by_pid["r1_left_biased"]["raw_slot_bias_rate"], 100.0)
            self.assertAlmostEqual(by_pid["r1_left_biased"]["median_signed_bias"], -1.0)
            self.assertIsNotNone(by_pid["r1_left_biased"]["centered_disagreement_mean"])
            # r2 voted A with swapped=True on t_1 & t_2 (raw slot R) and B with swapped=False on t_4 & t_5 (raw slot R) -> 4
            self.assertEqual(by_pid["r2_panel"]["raw_right_clicks"], 4)

            # Re-running in-place MUST cleanly skip blind_analysis.json and arbitration_queue.json
            res2 = analyze_blind_responses(key_path, resp_dir, out_dir=resp_dir)
            self.assertEqual(res2["valid_participants"], 3)
            self.assertEqual(res2["qc_summary"], qc)

            md_txt = Path(res["report_md"]).read_text(encoding="utf-8")
            self.assertIn("Rater Bias Diagnostics & Asymmetric QC Split", md_txt)

    def test_bias_flags_slot_and_excessive_tie(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            trials = [
                {
                    "trial_id": f"t_{i}",
                    "is_anchor": False,
                    "stem": f"s_{i}",
                    "sys_a": "SysA",
                    "sys_b": "SysB",
                    "a_path": f"/a/{i}.wav",
                    "b_path": f"/b/{i}.wav",
                }
                for i in range(1, 7)
            ]
            key_path = root / "answer_key.json"
            key_path.write_text(json.dumps({"title": "Bias Flags", "systems": ["SysA", "SysB"], "trials": trials}), encoding="utf-8")
            resp_dir = root / "resps"
            resp_dir.mkdir()
            (resp_dir / "slot.json").write_text(
                json.dumps({
                    "participant_id": "left_clicker",
                    "ui_language": "zh",
                    "answers": [{"trial_id": f"t_{i}", "vote": "L", "swapped": False} for i in range(1, 7)],
                }),
                encoding="utf-8",
            )
            (resp_dir / "tie.json").write_text(
                json.dumps({
                    "participant_id": "tie_spammer",
                    "ui_language": "en",
                    "answers": [{"trial_id": f"t_{i}", "vote": "TIE", "swapped": False} for i in range(1, 7)],
                }),
                encoding="utf-8",
            )
            res = analyze_blind_responses(key_path, resp_dir, out_dir=root / "out")
            by_pid = {r["participant_id"]: r for r in res["per_rater_summaries"]}
            self.assertIn("slot_position_bias", by_pid["left_clicker"]["bias_flags"])
            self.assertIn("excessive_tie", by_pid["tie_spammer"]["bias_flags"])
            self.assertEqual(res["qc_summary"]["flagged_raters"], 2)
            # Flags are diagnostic only: valid participants are NOT silently dropped
            self.assertEqual(res["valid_participants"], 2)

    def test_export_optional_aa_control_filters_failed_raters(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            da = root / "sys_a"
            db = root / "sys_b"
            da.mkdir()
            db.mkdir()
            t = np.arange(16000, dtype=np.float32) / 16000.0
            wav_a = (0.25 * np.sin(2.0 * np.pi * 220.0 * t)).astype(np.float32)
            wav_b = (0.25 * np.sin(2.0 * np.pi * 330.0 * t)).astype(np.float32)
            sf.write(str(da / "clip1.wav"), wav_a, 16000, subtype="PCM_16")
            sf.write(str(db / "clip1.wav"), wav_b, 16000, subtype="PCM_16")

            # Default keeps anchor_trials == 1
            b_def = export_blind_web_bundle([("SysA", da), ("SysB", db)], root / "def_pack", max_pairs=1)
            self.assertEqual(b_def["anchor_trials"], 1)
            self.assertEqual(b_def["real_trials"], 1)

            # include_aa_control=True injects t_anchor_aa expecting TIE
            b_aa = export_blind_web_bundle(
                [("SysA", da), ("SysB", db)],
                root / "aa_pack",
                max_pairs=1,
                include_aa_control=True,
            )
            self.assertEqual(b_aa["anchor_trials"], 2)
            self.assertEqual(b_aa["real_trials"], 1)
            key_data = json.loads(Path(b_aa["answer_key_json"]).read_text(encoding="utf-8"))
            aa_entry = next(x for x in key_data["trials"] if x["trial_id"] == "t_anchor_aa")
            self.assertTrue(aa_entry["is_anchor"])
            self.assertEqual(aa_entry["anchor_kind"], "aa_identical")
            self.assertEqual(aa_entry["expected"], "TIE")
            real_tid = next(x["trial_id"] for x in key_data["trials"] if not x.get("is_anchor"))

            resp_dir = root / "aa_resps"
            resp_dir.mkdir()
            (resp_dir / "pass.json").write_text(
                json.dumps({
                    "participant_id": "good_rater",
                    "ui_language": "zh",
                    "answers": [
                        {"trial_id": "t_anchor_01", "vote": "L", "swapped": False},
                        {"trial_id": "t_anchor_aa", "vote": "TIE", "swapped": False},
                        {"trial_id": real_tid, "vote": "L", "swapped": False},
                    ],
                }),
                encoding="utf-8",
            )
            (resp_dir / "fail_aa.json").write_text(
                json.dumps({
                    "participant_id": "bad_aa_rater",
                    "ui_language": "zh",
                    "answers": [
                        {"trial_id": "t_anchor_01", "vote": "L", "swapped": False},
                        {"trial_id": "t_anchor_aa", "vote": "L", "swapped": False},
                        {"trial_id": real_tid, "vote": "R", "swapped": False},
                    ],
                }),
                encoding="utf-8",
            )
            analysis = analyze_blind_responses(b_aa["answer_key_json"], resp_dir, out_dir=root / "aa_out")
            self.assertEqual(analysis["total_participants"], 2)
            self.assertEqual(analysis["valid_participants"], 1)
            self.assertEqual(analysis["filtered_spam"], 1)
            self.assertEqual([r["participant_id"] for r in analysis["per_rater_summaries"]], ["good_rater"])


if __name__ == "__main__":
    unittest.main()
