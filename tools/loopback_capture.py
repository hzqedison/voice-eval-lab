"""Automated virtual-cable loopback capture, ms latency measurement & multi-mic CLI tool for Voice Eval Lab."""

from __future__ import annotations

import argparse
import csv
import json
import sys
import time
from datetime import datetime
from pathlib import Path
from typing import Any, Dict, List

import numpy as np
import soundfile as sf

ROOT_DIR = Path(__file__).resolve().parent.parent
if str(ROOT_DIR) not in sys.path:
    sys.path.insert(0, str(ROOT_DIR))

from vc_eval.net_env import configure_local_model_cache  # noqa: E402

configure_local_model_cache()

from vc_eval.capture import (  # noqa: E402
    ProcessPerfMonitor,
    classify_latency_grade,
    list_audio_devices,
    run_loopback_clip,
    run_multimic_recording,
)

AUDIO_EXTS = {".wav", ".mp3", ".flac", ".m4a", ".ogg", ".aac", ".opus"}


def _collect_audio_files(corpus_path: Path) -> List[Path]:
    if corpus_path.is_file():
        return [corpus_path]
    if not corpus_path.is_dir():
        raise SystemExit(f"Corpus path not found: {corpus_path}")
    files = sorted(
        p for p in corpus_path.rglob("*") if p.is_file() and p.suffix.lower() in AUDIO_EXTS
    )
    if not files:
        raise SystemExit(f"No audio files found under {corpus_path}")
    return files


def cmd_devices(_args: argparse.Namespace) -> None:
    devs = list_audio_devices()
    print("\n=== Playback / Output Devices (播放输出设备 — 选虚拟声卡输入端如 CABLE Input) ===")
    for d in devs["outputs"]:
        tag = " [VIRTUAL]" if d["is_virtual"] else ""
        nm = d["name"].replace("\r", "").replace("\n", " ")
        print(f"  [{d['index']:>2}] {nm:<52} | {d['hostapi']:<18} | {int(d['default_sr'])} Hz | {d['channels']}ch{tag}")

    print("\n=== Capture / Input Devices (录音输入设备 — 选变声器虚拟麦如 Voicemod Virtual Audio) ===")
    for d in devs["inputs"]:
        tag = " [VIRTUAL]" if d["is_virtual"] else ""
        nm = d["name"].replace("\r", "").replace("\n", " ")
        print(f"  [{d['index']:>2}] {nm:<52} | {d['hostapi']:<18} | {int(d['default_sr'])} Hz | {d['channels']}ch{tag}")

    try:
        import psutil

        keywords = ("voice", "cable", "rvc", "easeus", "magicmic", "dub", "morph", "clownfish")
        seen: Dict[str, int] = {}
        for p in psutil.process_iter(["name"]):
            nm = str(p.info.get("name") or "")
            if any(k in nm.lower() for k in keywords):
                seen[nm] = seen.get(nm, 0) + 1
        if seen:
            print("\n=== Detected Audio / Voice-Changer Processes (可传入 --process 监控 CPU/GPU) ===")
            for nm, cnt in sorted(seen.items()):
                print(f"  • {nm} ({cnt} process{'es' if cnt > 1 else ''})")
    except Exception:
        pass
    print()


def cmd_loopback(args: argparse.Namespace) -> None:
    corpus_root = Path(args.corpus).resolve()
    files = _collect_audio_files(corpus_root)
    out_dir = Path(args.out).resolve()
    out_dir.mkdir(parents=True, exist_ok=True)

    print("=" * 72)
    print(f"Voice Eval Lab · Mode A Standard Loopback Capture ({args.name})")
    print(f"  Corpus  : {corpus_root} ({len(files)} clips)")
    print(f"  Play -> : {args.play}")
    print(f"  Rec  <- : {args.rec}")
    print(f"  Out dir : {out_dir}")
    print(f"  Process : {args.process or '(disabled)'}")
    print("Tip: Keep ONLY ONE target voice changer open for fair quality, latency & GPU/CPU measurement.")
    print("=" * 72)

    rows: List[Dict[str, Any]] = []
    mon = ProcessPerfMonitor(process_keyword=args.process) if args.process else None
    if mon is not None:
        mon.start()

    try:
        for idx, fp in enumerate(files, 1):
            rel = fp.relative_to(corpus_root) if corpus_root.is_dir() else Path(fp.name)
            dest = (out_dir / rel).with_suffix(".wav")
            dest.parent.mkdir(parents=True, exist_ok=True)

            print(f"\n[{idx}/{len(files)}] Playing & capturing: {rel} ...", flush=True)
            trimmed, meta = run_loopback_clip(
                src_path=fp,
                play_dev=args.play,
                rec_dev=args.rec,
                sr=args.sr,
                lead_pad_sec=args.lead_pad,
                tail_pad_sec=args.tail_pad,
            )
            sf.write(str(dest), trimmed, args.sr, subtype="PCM_16")
            meta["system"] = args.name
            meta["relative_file"] = str(rel).replace("\\", "/")
            meta["output_wav"] = str(dest)
            rows.append(meta)

            warn_s = f"  ⚠ {meta['warning']}" if meta["warning"] else ""
            print(
                f"   ✓ Latency: {meta['latency_ms']:.1f} ms [{meta['latency_grade']}] | "
                f"Corr: {meta['envelope_corr']:.3f} | Active RMS: {meta['active_rms_db']:.1f} dBFS{warn_s}"
            )
            if idx < len(files) and args.gap > 0:
                time.sleep(float(args.gap))
    finally:
        perf_summary = mon.stop() if mon is not None else None

    csv_path = out_dir / "perf_latency.csv"
    fieldnames = [
        "system",
        "relative_file",
        "latency_ms",
        "latency_grade",
        "latency_tier",
        "envelope_corr",
        "active_rms_db",
        "peak_amp",
        "clipped",
        "source_duration_sec",
        "captured_duration_sec",
        "sample_rate",
        "warning",
        "output_wav",
    ]
    with open(csv_path, "w", newline="", encoding="utf-8-sig") as f:
        writer = csv.DictWriter(f, fieldnames=fieldnames)
        writer.writeheader()
        for r in rows:
            writer.writerow({k: r.get(k) for k in fieldnames})

    valid_lat = [r["latency_ms"] for r in rows if r["envelope_corr"] >= 0.35]
    avg_lat = round(float(np.mean(valid_lat)), 2) if valid_lat else 0.0
    p95_lat = round(float(np.percentile(valid_lat, 95)), 2) if valid_lat else 0.0
    avg_grade, avg_tier = classify_latency_grade(avg_lat)

    summary = {
        "mode": "loopback",
        "system": args.name,
        "captured_at": datetime.now().isoformat(timespec="seconds"),
        "clips": len(rows),
        "valid_clips": len(valid_lat),
        "avg_latency_ms": avg_lat,
        "p95_latency_ms": p95_lat,
        "latency_grade": avg_grade,
        "latency_tier": avg_tier,
        "process_perf": perf_summary,
        "rows": rows,
    }
    json_path = out_dir / "capture_summary.json"
    with open(json_path, "w", encoding="utf-8") as f:
        json.dump(summary, f, ensure_ascii=False, indent=2)

    print("\n" + "=" * 72)
    print(f"Capture Complete [{args.name}]: {len(valid_lat)}/{len(rows)} valid clips")
    print(f"  Avg Latency : {avg_lat:.1f} ms (P95: {p95_lat:.1f} ms) -> Grade {avg_grade} ({avg_tier})")
    if perf_summary and perf_summary.get("samples", 0) > 0:
        gpu_s = f"{perf_summary['gpu_avg_pct']:.1f}%" if perf_summary["gpu_avg_pct"] is not None else "N/A"
        vram_s = f"{perf_summary['vram_peak_mb']:.0f} MB" if perf_summary["vram_peak_mb"] is not None else "N/A"
        print(
            f"  Process Perf: CPU Avg {perf_summary['cpu_avg_pct']:.2f}% (P95 {perf_summary['cpu_p95_pct']:.2f}%) | "
            f"RAM Peak {perf_summary['ram_peak_mb']:.0f} MB | GPU Avg {gpu_s} | VRAM Peak {vram_s}"
        )
    print(f"  Saved CSV   : {csv_path}")
    print(f"  Next step   : Drag `{out_dir}` into Voice Eval Lab -> Batch Bench!")
    print("=" * 72)


def cmd_multimic(args: argparse.Namespace) -> None:
    if len(args.recs) != len(args.names):
        raise SystemExit("--recs and --names must have the same number of entries.")
    out_dir = Path(args.out).resolve()
    print("=" * 72)
    print("Voice Eval Lab · Mode B Real-Time Multi-Mic Simultaneous Capture")
    print("Note: Ideal for quick live listening. For strict latency/perf benchmarks, use `loopback` mode.")
    for d, n in zip(args.recs, args.names):
        print(f"  • {n:<16} <- device {d}")
    if args.duration and args.duration > 0:
        print(f"Recording for {args.duration:.1f}s... Speak into your microphone now!")
    else:
        print("Recording... Speak into your microphone now, then press [Enter] to stop & save.")
    print("=" * 72)

    tracks = run_multimic_recording(
        rec_devices=args.recs,
        names=args.names,
        out_dir=out_dir,
        sr=args.sr,
        duration_sec=args.duration,
    )
    print("\nSaved synchronized tracks:")
    for t in tracks:
        print(f"  ✓ {t['name']:<16} | {t['duration_sec']}s | Active RMS {t['active_rms_db']} dBFS -> {t['path']}")
    print(f"\nNext step: Drag `{out_dir}/*.wav` into Voice Eval Lab -> Compare!")


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Voice Eval Lab — Virtual-Cable Loopback Capture, ms Latency & Multi-Mic Recorder"
    )
    sub = parser.add_subparsers(dest="cmd", required=True)

    sub.add_parser("devices", help="List audio input/output devices & detect virtual audio cables")

    p_lb = sub.add_parser("loopback", help="Mode A: Play frozen source corpus through a virtual cable & measure ms latency + CPU/GPU")
    p_lb.add_argument("--corpus", required=True, help="Frozen dry source WAV/MP3 file or directory")
    p_lb.add_argument("--play", required=True, help="Playback device index or substring (e.g. 'CABLE Input')")
    p_lb.add_argument("--rec", required=True, help="Capture device index or substring (e.g. 'Voicemod')")
    p_lb.add_argument("--out", required=True, help="Output folder for aligned 48 kHz WAVs + perf_latency.csv")
    p_lb.add_argument("--name", default="system", help="System label in perf_latency.csv (e.g. ours, voicemod)")
    p_lb.add_argument("--process", default=None, help="Optional process name keyword to monitor CPU/RAM/GPU (e.g. Voicemod)")
    p_lb.add_argument("--sr", type=int, default=48000, help="Capture sample rate (default: 48000)")
    p_lb.add_argument("--lead-pad", type=float, default=0.5, help="Pre-roll silence before each clip (seconds)")
    p_lb.add_argument("--tail-pad", type=float, default=1.5, help="Tail silence after each clip for latency tail (seconds)")
    p_lb.add_argument("--gap", type=float, default=0.8, help="Cooldown pause between clips (seconds)")

    p_mm = sub.add_parser("multimic", help="Mode B: Record 2+ live microphones simultaneously into synchronized WAV tracks")
    p_mm.add_argument("--recs", nargs="+", required=True, help="Input device indices or substrings (2 or more)")
    p_mm.add_argument("--names", nargs="+", required=True, help="Track names matching --recs (e.g. source ours comp)")
    p_mm.add_argument("--out", required=True, help="Output directory for synchronized WAV files")
    p_mm.add_argument("--sr", type=int, default=48000, help="Recording sample rate (default: 48000)")
    p_mm.add_argument("--duration", type=float, default=None, help="Optional fixed duration in seconds (default: press Enter to stop)")

    args = parser.parse_args()
    if args.cmd == "devices":
        cmd_devices(args)
    elif args.cmd == "loopback":
        cmd_loopback(args)
    elif args.cmd == "multimic":
        cmd_multimic(args)


if __name__ == "__main__":
    main()
