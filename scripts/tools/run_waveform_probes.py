"""CLI runner for the 6-defect controlled waveform probe regression gate.

Examples:
    # Fast Layer-1 DSP + production compute_scores() gate (< 2s, torchless)
    .venv\\Scripts\\python.exe scripts/tools/run_waveform_probes.py --fast

    # Inject 6 defects onto a real Chinese WAV file
    .venv\\Scripts\\python.exe scripts/tools/run_waveform_probes.py --fast --wav sample.wav --out probes.json

    # Layer-2 deep check including optional neural engines (e.g. voicejudge)
    .venv\\Scripts\\python.exe scripts/tools/run_waveform_probes.py --wav sample.wav --with-engines voicejudge
"""

from __future__ import annotations

import argparse
import json
import sys
import tempfile
from pathlib import Path
from typing import Any, Dict, List, Optional, Sequence

import soundfile as sf

ROOT_DIR = Path(__file__).resolve().parents[2]
if str(ROOT_DIR) not in sys.path:
    sys.path.insert(0, str(ROOT_DIR))

from vc_eval.audio_io import load_audio_single
from vc_eval.waveform_probes import DEFECT_CATALOG, inject_defect, run_dsp_waveform_probe_gate


def _print_dsp_report(report: Dict[str, Any]) -> None:
    print(f"=== 6 类受控变声缺陷波形探针门禁 (Clean Score={report['clean_score']:.4f}) ===")
    print(f"{'缺陷探针':<22} {'状态':<6} {'分降':>8}  {'检测器明细'}")
    print("-" * 80)
    for p in report["probes"]:
        st = "PASS" if p["passed"] else "FAIL"
        print(f"{p['label_zh']:<18} {st:<6} {p['score_drop']:+8.4f}  {p['detector_detail']}")
    print(f"\n总计: {report['passed']}/{report['total']} 通过")


def _run_neural_layer(base_wav, base_sr: int, engines: Sequence[str], seed: int) -> Dict[str, Any]:
    results: Dict[str, Any] = {}
    with tempfile.TemporaryDirectory() as tmp:
        td = Path(tmp)
        clean_p = td / "clean.wav"
        sf.write(str(clean_p), base_wav, base_sr)
        def_paths = {}
        for spec in DEFECT_CATALOG:
            dk = spec["key"]
            dw = inject_defect(base_wav, base_sr, dk, seed=seed)
            dp = td / f"{dk}.wav"
            sf.write(str(dp), dw, base_sr)
            def_paths[dk] = dp

        for eng in engines:
            ek = eng.strip().lower()
            if ek == "voicejudge":
                from vc_eval.metrics_voicejudge import VoiceJudgeMetric

                try:
                    m = VoiceJudgeMetric(device="auto", mode="win6s", local_files_only=True)
                except FileNotFoundError as exc:
                    results["voicejudge"] = {"error": str(exc)}
                    continue
                cw, _ = load_audio_single(str(clean_p), target_sr=16000)
                c_out = m.evaluate(cw)
                c_nat = float(c_out["vj_naturalness"])
                rows = []
                for dk, dp in def_paths.items():
                    dw, _ = load_audio_single(str(dp), target_sr=16000)
                    d_out = m.evaluate(dw)
                    d_nat = float(d_out["vj_naturalness"])
                    rows.append({
                        "key": dk,
                        "clean_vj_naturalness": round(c_nat, 4),
                        "defect_vj_naturalness": round(d_nat, 4),
                        "delta": round(c_nat - d_nat, 4),
                        "clean_wins": c_nat > d_nat,
                    })
                results["voicejudge"] = {
                    "passed": sum(1 for r in rows if r["clean_wins"]),
                    "total": len(rows),
                    "probes": rows,
                }
            else:
                results[ek] = {"note": "Use GUI/eval_vc.py for full pipeline neural runs on custom engines."}
    return results


def main(argv: Optional[Sequence[str]] = None) -> int:
    for _st in (sys.stdout, sys.stderr):
        if hasattr(_st, "reconfigure"):
            try:
                _st.reconfigure(encoding="utf-8", errors="replace")
            except Exception:
                pass
    parser = argparse.ArgumentParser(description="Run 6-defect controlled waveform probe regression gate.")
    parser.add_argument("--fast", action="store_true", help="Run fast torchless DSP + compute_scores() gate.")
    parser.add_argument("--wav", type=Path, default=None, help="Optional real WAV file to inject defects onto.")
    parser.add_argument("--seed", type=int, default=42, help="Deterministic RNG seed.")
    parser.add_argument("--with-engines", type=str, default="", help="Optional comma-separated engines (e.g. voicejudge).")
    parser.add_argument("--out", type=Path, default=None, help="Optional JSON report output path.")
    args = parser.parse_args(argv)

    base_wav = None
    base_sr = 48000
    if args.wav is not None:
        base_wav, base_sr = load_audio_single(str(args.wav), target_sr=None)

    report = run_dsp_waveform_probe_gate(base_wav=base_wav, base_sr=base_sr, seed=args.seed)
    _print_dsp_report(report)

    if args.with_engines.strip():
        from vc_eval.waveform_probes import synthesize_clean_speech_probe

        eng_wav = base_wav if base_wav is not None else synthesize_clean_speech_probe(sr=base_sr, seed=args.seed)
        eng_list = [x.strip() for x in args.with_engines.split(",") if x.strip()]
        report["neural_layer"] = _run_neural_layer(eng_wav, base_sr, eng_list, args.seed)
        print("\n=== Layer-2 神经模型探针结果 ===")
        for ek, ev in report["neural_layer"].items():
            if "passed" in ev:
                print(f"- {ek}: {ev['passed']}/{ev['total']} clean > defect")
            elif "error" in ev:
                print(f"- {ek}: [SKIPPED] {ev['error']}")
            else:
                print(f"- {ek}: {ev.get('note', '')}")

    if args.out is not None:
        args.out.parent.mkdir(parents=True, exist_ok=True)
        args.out.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
        print(f"\n已导出报告: {args.out}")

    return 0 if report["all_passed"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
