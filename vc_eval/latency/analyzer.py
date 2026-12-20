"""QPC-aligned speech-onset latency analyzer + cross-platform Dual-WAV envelope estimator."""

from __future__ import annotations

import array
import csv
import json
import math
import shutil
import statistics
import struct
from datetime import datetime
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

import numpy as np

from .protocol import (
    ANALYZER_VERSION,
    COMPAT_PROTOCOL_IDS,
    PHRASES,
    attach,
    context as build_context,
    write_reports,
)

WINDOW_MS = 5
MAX_DELAY = 2.0
CLUSTER = 0.060
TICKS_PER_SECOND = 10_000_000
UINT64_MODULUS = 1 << 64


def percentile(values: List[float], percent: float) -> float:
    vals = sorted(values)
    if not vals:
        return 0.0
    at = (len(vals) - 1) * float(percent) / 100.0
    lower = int(at)
    return float(vals[lower] + (vals[min(lower + 1, len(vals) - 1)] - vals[lower]) * (at - lower))


def wave_data(file: Any) -> Tuple[int, int, bytes]:
    if file.read(4) != b"RIFF":
        raise ValueError("WAV 文件不是 RIFF 格式")
    file.read(4)
    if file.read(4) != b"WAVE":
        raise ValueError("WAV 文件头无效")
    fmt: Optional[bytes] = None
    while header := file.read(8):
        if len(header) != 8:
            break
        name, size = struct.unpack("<4sI", header)
        if name == b"fmt ":
            if size > 65536:
                raise ValueError("WAV fmt chunk 过大")
            fmt = file.read(size)
            if len(fmt) != size:
                raise ValueError("WAV fmt chunk 不完整")
            if size & 1:
                file.read(1)
        elif name == b"data":
            if fmt is None:
                raise ValueError("WAV 缺少音频格式")
            return file.tell(), size, fmt
        else:
            file.seek(size + (size & 1), 1)
    raise ValueError("WAV 缺少音频数据")


def _parse_fmt_chunk(raw_fmt: bytes) -> Dict[str, Any]:
    if len(raw_fmt) < 16:
        raise ValueError("WAV fmt chunk 过短")
    tag, channels, sample_rate, bytes_per_sec, block_align, bits = struct.unpack_from("<HHIIHH", raw_fmt, 0)
    fmt: Dict[str, Any] = {
        "format_tag": int(tag),
        "channels": int(channels),
        "sample_rate": int(sample_rate),
        "bytes_per_second": int(bytes_per_sec),
        "block_align": int(block_align),
        "bits_per_sample": int(bits),
    }
    if tag == 0xFFFE and len(raw_fmt) >= 40:
        import uuid

        fmt["valid_bits"] = struct.unpack_from("<H", raw_fmt, 18)[0]
        fmt["subformat_guid"] = str(uuid.UUID(bytes_le=raw_fmt[24:40]))
    return fmt


def decode(raw: bytes, fmt: Dict[str, Any]) -> Any:
    bits = int(fmt["bits_per_sample"])
    tag = int(fmt["format_tag"])
    sub = str(fmt.get("subformat_guid", ""))
    floating = tag == 3 or sub.startswith("00000003-")
    if floating and bits in (32, 64):
        return array.array("f" if bits == 32 else "d", raw)
    if tag != 1 and not (tag == 65534 and sub.startswith("00000001-")):
        raise ValueError("暂不支持此音频编码")
    if bits in (16, 32):
        scale = float(2 ** (bits - 1))
        return [x / scale for x in array.array("h" if bits == 16 else "i", raw)]
    if bits == 24:
        return [
            int.from_bytes(raw[i : i + 3], "little", signed=True) / 8388608.0
            for i in range(0, len(raw), 3)
        ]
    if bits == 8:
        return [(x - 128) / 128.0 for x in raw]
    raise ValueError("暂不支持此采样位深")


def envelopes(
    folder: Path,
    label: str,
    stream: Dict[str, Any],
    rows: List[Dict[str, Any]],
    clock_correction: int = 0,
) -> Tuple[List[Tuple[float, float]], List[Tuple[float, float]], Dict[str, Any]]:
    """Keep native packet times; do not concatenate through clock/data gaps."""
    fmt = stream["format"]
    rate, channels, align = int(fmt["sample_rate"]), int(fmt["channels"]), int(fmt["block_align"])
    if not 8000 <= rate <= 384000 or not 1 <= channels <= 64 or align != channels * (int(fmt["bits_per_sample"]) // 8):
        raise ValueError("采样格式异常")
    window = max(1, round(rate * WINDOW_MS / 1000))
    if not rows:
        raise ValueError("没有音频包记录")

    invalid: List[Tuple[float, float]] = []
    valid_rows: List[Tuple[int, int, float]] = []
    last_qpc: Optional[int] = None
    last_end: Optional[float] = None
    invalid_count = 0

    for index, row in enumerate(rows):
        qpc = int(row["endpoint_qpc_100ns"])
        frames = int(row["frames"])
        flags = int(row["flags"])
        qpc += int(clock_correction) if qpc > 0 else 0
        seconds = qpc / TICKS_PER_SECOND
        usable = row["timestamp_usable"] == "1" and qpc > 0 and not (flags & 4)
        if frames <= 0 or frames > rate * 5:
            raise ValueError("包长度异常")
        if last_qpc is not None and qpc <= last_qpc:
            usable = False
        gap = row.get("device_gap_frames", "")
        interrupted = (index > 0 and bool(flags & 1)) or (gap not in ("", "0"))
        if last_end is not None and abs(seconds - last_end) > 0.015:
            interrupted = True
        if not usable or interrupted:
            invalid_count += 1
            if qpc > 0:
                invalid.append((seconds - 0.25, seconds + frames / rate + 0.25))
            if last_end is not None:
                invalid.append((last_end - 0.25, last_end + 0.25))
        if usable:
            valid_rows.append((int(row["wav_start_frame"]), frames, seconds))
            last_qpc = qpc
        last_end = seconds + frames / rate if usable else None

    points: List[Tuple[float, float]] = []
    nonfinite = 0
    clipped = 0
    sample_count = 0
    with open(folder / (label + ".wav"), "rb") as file:
        offset, size, wav_fmt = wave_data(file)
        actual = struct.unpack_from("<HHIIHH", wav_fmt)
        if (actual[0], actual[1], actual[2], actual[4], actual[5]) != (
            int(fmt["format_tag"]),
            channels,
            rate,
            align,
            int(fmt["bits_per_sample"]),
        ):
            raise ValueError("WAV 格式与记录元数据不一致")
        for start_frame, frames, seconds in valid_rows:
            if start_frame < 0 or (start_frame + frames) * align > size:
                raise ValueError("WAV 与包记录长度不一致")
            file.seek(offset + start_frame * align)
            raw = file.read(frames * align)
            if len(raw) != frames * align:
                raise ValueError("WAV 数据不完整")
            values = decode(raw, fmt)
            for j in range(0, frames, window):
                count = min(window, frames - j)
                if count < window // 2:
                    continue
                segment = values[j * channels : (j + count) * channels]
                if any(not math.isfinite(x) for x in segment):
                    nonfinite += 1
                    continue
                sample_count += len(segment)
                clipped += sum(abs(x) >= 0.999 for x in segment)
                rms = math.sqrt(sum(x * x for x in segment) / len(segment))
                points.append((seconds + j / rate, max(-120.0, 20.0 * math.log10(max(rms, 1e-6)))))

    if not points:
        raise ValueError("没有可用的音频时间戳")
    return points, invalid, {
        "packets": len(rows),
        "excluded_packet_events": invalid_count,
        "nonfinite_windows": nonfinite,
        "clipped_sample_fraction": clipped / max(1, sample_count),
    }


def onsets(
    points: List[Tuple[float, float]],
    invalid: List[Tuple[float, float]],
    offset_db: float,
) -> Tuple[List[float], Dict[str, Any]]:
    levels = [db for _, db in points]
    noise, peak = percentile(levels, 15), percentile(levels, 99)
    if peak < -65 or peak - noise < 22:
        return [], {"noise_dbfs": noise, "peak_dbfs": peak, "reason": "静音或动态范围不足；请先安静 3 秒，再说短句"}
    threshold = max(noise + offset_db, peak - (55 - offset_db))
    times: List[float] = []
    quiet_since: Optional[float] = None
    candidate: Optional[float] = None
    active = False
    previous: Optional[float] = None
    for t, db in points:
        if previous is not None and t - previous > 0.015:
            quiet_since = candidate = None
            active = False
        previous = t
        if db < threshold - 6:
            if quiet_since is None:
                quiet_since = t
            candidate = None
            active = False
        elif db >= threshold:
            if candidate is None and not active:
                if quiet_since is not None and t - quiet_since >= 0.30:
                    candidate = t
                else:
                    active = True
                quiet_since = None
            if candidate is not None and t - candidate >= 0.020:
                if not any(start <= candidate <= end for start, end in invalid):
                    times.append(candidate)
                candidate = None
                quiet_since = None
                active = True
        elif candidate is not None:
            candidate = None
            active = True
    return times, {
        "noise_dbfs": round(noise, 2),
        "peak_dbfs": round(peak, 2),
        "onset_threshold_dbfs": round(threshold, 2),
        "onset_count": len(times),
    }


def match_onsets(inputs: List[float], outputs: List[float]) -> Optional[Dict[str, Any]]:
    candidates = sorted(b - a for a in inputs for b in outputs if 0 <= b - a <= MAX_DELAY)
    if not candidates:
        return None
    centers: List[float] = []
    for c in candidates:
        if not centers or c - centers[-1] > 0.025:
            centers.append(c)
    ranked = []
    for center in centers:
        possible = sorted(
            (abs((b - a) - center), i, j, b - a)
            for i, a in enumerate(inputs)
            for j, b in enumerate(outputs)
            if 0 <= b - a <= MAX_DELAY and abs((b - a) - center) <= CLUSTER
        )
        pairs, used_i, used_j = [], set(), set()
        for _, i, j, delay in possible:
            if i not in used_i and j not in used_j:
                pairs.append((i, j, delay))
                used_i.add(i)
                used_j.add(j)
        if pairs:
            delays = [p[2] for p in pairs]
            med = statistics.median(delays)
            mad = statistics.median(abs(x - med) for x in delays)
            ranked.append((len(pairs), -mad, med, pairs))
    if not ranked:
        return None
    ranked.sort(key=lambda x: (x[0], x[1]), reverse=True)
    best = ranked[0]
    ambiguous = any(other[0] >= best[0] * 0.8 and abs(other[2] - best[2]) > 0.150 for other in ranked[1:])
    delays_ms = [p[2] * 1000.0 for p in best[3]]
    coverage = len(delays_ms) / max(len(inputs), len(outputs), 1)
    return {
        "median_ms": round(statistics.median(delays_ms), 1),
        "p95_ms": round(percentile(delays_ms, 95), 1),
        "min_ms": round(min(delays_ms), 1),
        "max_ms": round(max(delays_ms), 1),
        "matched_events": len(delays_ms),
        "coverage": round(coverage, 3),
        "ambiguous": ambiguous,
        "events": [
            {"input_qpc_seconds": inputs[i], "output_qpc_seconds": outputs[j], "delay_ms": round(d * 1000.0, 2)}
            for i, j, d in best[3]
        ],
    }


def clock_diagnostics(rows: List[Dict[str, Any]], frequency: Any) -> Dict[str, Any]:
    stamps = [
        (int(row["endpoint_qpc_100ns"]), int(row["api_return_qpc_100ns"]))
        for row in rows
        if row["timestamp_usable"] == "1" and not (int(row["flags"]) & 4) and int(row["endpoint_qpc_100ns"]) > 0
    ]
    differences = [(arrival - endpoint) / TICKS_PER_SECOND for endpoint, arrival in stamps]
    if len(differences) < 10:
        raise ValueError("可用采集时间戳不足")
    offset = percentile(differences, 5)
    step = max(10, len(differences) // 6)
    chunks = [
        percentile(differences[i : i + step], 5)
        for i in range(0, len(differences), step)
        if len(differences[i : i + step]) >= 10
    ]
    diagnostics: Dict[str, Any] = {
        "observer_offset_seconds": offset,
        "jitter_p01_p99_ms": (percentile(differences, 99) - percentile(differences, 1)) * 1000.0,
        "offset_drift_ms": (max(chunks) - min(chunks)) * 1000.0,
        "system_epoch_plausible": -0.020 <= percentile(differences, 50) <= 2.0,
    }
    if diagnostics["system_epoch_plausible"] or type(frequency) is not int or not (0 < frequency <= 10 ** 10):
        return diagnostics

    wraps = round(statistics.median(differences) * TICKS_PER_SECOND * frequency / UINT64_MODULUS)
    if wraps <= 0 or diagnostics["jitter_p01_p99_ms"] > 20 or diagnostics["offset_drift_ms"] > 10:
        return diagnostics
    correction = (wraps * UINT64_MODULUS + frequency // 2) // frequency
    residuals = [(arrival - endpoint - correction) / TICKS_PER_SECOND for endpoint, arrival in stamps]
    if (
        percentile(residuals, 1) < -0.020
        or percentile(residuals, 99) > 0.100
        or any(abs(residual) > 0.250 for residual in residuals)
    ):
        return diagnostics
    if any((endpoint + correction) * frequency // UINT64_MODULUS != wraps for endpoint, _ in stamps):
        return diagnostics
    diagnostics.update(
        system_epoch_plausible=True,
        raw_observer_offset_seconds=offset,
        observer_offset_seconds=percentile(residuals, 5),
        qpc_wraps=wraps,
        qpc_correction_100ns=correction,
    )
    return diagnostics


def standard_capture(manifest: Dict[str, Any]) -> bool:
    ctx = manifest.get("test_context", {})
    condition = ctx.get("condition", {})
    return bool(
        ctx.get("protocol_id") in COMPAT_PROTOCOL_IDS
        and manifest.get("status") == "complete"
        and 59 <= float(manifest.get("elapsed_wall_seconds", 0) or 0) <= 63
        and condition.get("software_version")
        and condition.get("voice_settings")
    )


def approximate(
    result: Dict[str, Any],
    data: Dict[str, Tuple[List[Tuple[float, float]], List[Tuple[float, float]]]],
    clocks: Dict[str, Dict[str, Any]],
    corrected_qpc: bool = False,
    prompt_anchor: Optional[float] = None,
) -> Dict[str, Any]:
    """Corroborate an envelope estimate with segments and either prompts or onsets."""
    if corrected_qpc:
        result.update(
            method="corrected_qpc_envelope_and_onset",
            limitations="按计数器溢出量校正端点时间戳，延迟仍未经外部时钟校准。",
        )
    else:
        result.update(
            method="observer_aligned_envelope_and_onset",
            limitations="近似估计：端点时钟基准异常，使用采集返回时刻辅助对齐。两路采集缓冲偏差未校准。",
        )
    if any(c["jitter_p01_p99_ms"] > 20 or c["offset_drift_ms"] > 10 for c in clocks.values()):
        result["message"] = "时钟基准异常，且采集调度抖动或时钟漂移过大；本次不显示数值。"
        return result

    shifted: Dict[str, Tuple[List[Tuple[float, float]], List[Tuple[float, float]]]] = {}
    offsets = {k: 0.0 if corrected_qpc else float(clocks[k]["observer_offset_seconds"]) for k in data}
    base = min(data[k][0][0][0] + offsets[k] for k in data)
    for label, (points, invalid) in data.items():
        offset = offsets[label] - base
        shifted[label] = ([(t + offset, db) for t, db in points], [(s + offset, e + offset) for s, e in invalid])

    start = max(shifted[k][0][0][0] for k in shifted) + 0.05
    end = min(shifted[k][0][-1][0] for k in shifted) - 0.05
    if end - start < 12:
        result["message"] = "两路共同有效时长不足 12 秒，无法交叉核对。"
        return result

    grid = np.arange(start, end, 0.005)
    masks: Dict[str, np.ndarray] = {}
    envelopes_map: Dict[str, np.ndarray] = {}
    for label, (points, invalid) in shifted.items():
        times, levels = np.array(points).T
        envelopes_map[label] = np.interp(grid, times, levels)
        masks[label] = np.ones(len(grid), dtype=bool)
        for left, right in invalid:
            masks[label] &= ~((grid >= left) & (grid <= right))
        gaps = np.where(np.diff(times) > 0.015)[0]
        for index in gaps:
            masks[label] &= ~((grid > times[index]) & (grid < times[index + 1]))

    def correlate(select: Optional[np.ndarray] = None, floor: float = -65.0, minimum: int = 1000, same_window: bool = True) -> Dict[str, Any]:
        x, y = (np.clip(envelopes_map[k], floor, -10.0) for k in ("input", "output"))
        mx, my = masks["input"].copy(), masks["output"].copy()
        if select is not None:
            mx &= select
            if same_window:
                my &= select
        scores: List[float] = []
        for lag in range(-400, 401):
            left, right = (slice(None, -lag or None), slice(lag, None)) if lag >= 0 else (slice(-lag, None), slice(None, lag))
            valid = mx[left] & my[right]
            a, b = x[left][valid], y[right][valid]
            if len(a) < minimum or float(a.std()) < 2.0 or float(b.std()) < 2.0:
                scores.append(-1.0)
                continue
            r_val = float(np.corrcoef(a, b)[0, 1])
            scores.append(r_val if math.isfinite(r_val) else -1.0)
        best = int(np.argmax(scores))
        peak = scores[best]
        ambiguous = any(s >= peak * 0.95 for i, s in enumerate(scores) if abs(i - best) > 30)
        return {"lag_ms": (best - 400) * 5, "correlation": round(peak, 4), "ambiguous": ambiguous}

    whole = correlate()
    segments = [correlate((grid >= start + i * (end - start) / 3) & (grid < start + (i + 1) * (end - start) / 3)) for i in range(3)]
    variants = [correlate(floor=floor) for floor in (-75, -60, -50)]
    result.update(envelope=whole, segments=segments, envelope_floor_trials=variants)

    envelope_confirmed = (
        0 <= whole["lag_ms"] < MAX_DELAY * 1000
        and whole["correlation"] >= 0.75
        and not whole["ambiguous"]
        and all(s["correlation"] >= 0.6 and not s["ambiguous"] and abs(s["lag_ms"] - whole["lag_ms"]) <= 40 for s in segments)
        and all(v["correlation"] >= 0.70 and not v["ambiguous"] and abs(v["lag_ms"] - whole["lag_ms"]) <= 20 for v in variants)
    )
    if not envelope_confirmed:
        result["message"] = (
            "时钟已校正，两路音量变化的延迟不够一致。"
            if corrected_qpc
            else "时钟基准异常，按采集时刻对齐后，两路音量变化的延迟不够一致。"
        )
        return result

    if corrected_qpc and prompt_anchor is not None:
        trials = []
        for prompt_time, _ in PHRASES:
            at = prompt_anchor - base + prompt_time
            select = (grid >= at - 0.35) & (grid < at + 2.8)
            trial = correlate(select, minimum=600, same_window=False)
            accepted = (
                trial["correlation"] >= 0.80
                and not trial["ambiguous"]
                and abs(trial["lag_ms"] - whole["lag_ms"]) <= 30
            )
            trials.append(dict(trial, prompt_seconds=prompt_time, accepted=accepted))
        accepted_list = [trial for trial in trials if trial["accepted"]]
        lags = [trial["lag_ms"] for trial in accepted_list]
        thirds = [sum(i * 20 <= trial["prompt_seconds"] < (i + 1) * 20 for trial in accepted_list) for i in range(3)]
        confirmed = len(accepted_list) >= 7 and min(thirds) >= 2 and (max(lags) - min(lags) <= 40)
        result["prompt_window_check"] = dict(confirmed=confirmed, matched=len(accepted_list), total=len(trials), trials=trials)
        if confirmed:
            result.update(
                status="approximate",
                latency_ms=whole["lag_ms"],
                method="corrected_qpc_prompt_windows",
                metric_kind="envelope_correlation_peak",
                message=f"端点时钟已校正，{len(accepted_list)}/{len(trials)} 个提示时段的延迟与整段一致。",
            )
            return result

    thresholds = (15, 20, 25) if corrected_qpc else (20,)
    matches: Dict[int, Optional[Dict[str, Any]]] = {}
    for threshold in thresholds:
        ins, _ = onsets(*shifted["input"], threshold)
        outs, _ = onsets(*shifted["output"], threshold)
        matches[threshold] = match_onsets(ins, outs)

    supporting_matches = [
        match
        for match in matches.values()
        if match and match["matched_events"] >= 5 and not match["ambiguous"] and abs(match["median_ms"] - whole["lag_ms"]) <= 40
    ]
    onsets_confirmed = len(supporting_matches) >= (2 if corrected_qpc else 1)
    if onsets_confirmed:
        medians = [match["median_ms"] for match in supporting_matches]
        onsets_confirmed = max(medians) - min(medians) <= 20

    match = max(supporting_matches, key=lambda m: m["matched_events"], default=matches[20])
    result["approximate_onset_match"] = match
    if corrected_qpc:
        result["corrected_qpc_onset_trials"] = matches
    if not onsets_confirmed or match is None:
        prompt_check = result.get("prompt_window_check")
        if prompt_check:
            result["message"] = (
                f"时钟已校正，{prompt_check['matched']}/{prompt_check['total']} 个提示时段与整段延迟一致，"
                "逐句核对和语音起点核对均未通过。"
            )
        else:
            result["message"] = (
                "时钟已校正，可核对的语音起点不足或配对不稳定。"
                if corrected_qpc
                else "时钟基准异常，按采集时刻对齐后，语音起点配对仍不稳定。"
            )
        return result

    result.update(
        status="approximate",
        latency_ms=whole["lag_ms"],
        metric_kind="envelope_correlation_peak",
        matched_events=match["matched_events"],
        coverage=match["coverage"],
        onset_median_ms=match["median_ms"],
        onset_min_ms=match["min_ms"],
        onset_max_ms=match["max_ms"],
        events=match["events"],
        message=(
            "端点时钟溢出已校正。包络、三段录音及不同阈值下的语音起点核对通过。"
            if corrected_qpc
            else "时钟基准异常。包络相关、三段录音和语音起点交叉核对通过，提供近似延迟。"
        ),
    )
    return result


def analyze(folder: str | Path) -> Dict[str, Any]:
    folder_p = Path(folder)
    result: Dict[str, Any] = {
        "version": 2,
        "analyzer_version": ANALYZER_VERSION,
        "status": "insufficient",
        "method": "qpc_speech_onset_rms",
        "window_ms": WINDOW_MS,
        "search_delay_ms": [0, MAX_DELAY * 1000],
        "threshold_offsets_db": [15, 20, 25],
        "minimum_events": 5,
        "message": "还没有足够的有效语音起点。",
        "limitations": "语音起音延迟估计；5 ms 窗口不是绝对准确度。未校准驱动时间戳；变声导致的起音形变仍可能产生偏差。",
    }
    manifest = json.loads((folder_p / "session.json").read_text(encoding="utf-8"))
    if manifest.get("mode") == "dual_wav_pair":
        return _analyze_dual_wav_folder(folder_p, manifest, result)

    if manifest.get("status") not in ("complete", "stopped_by_user"):
        result["message"] = "记录尚未完成或采集失败，请完成一次有效录音。"
        return result
    if manifest.get("mode") == "same_endpoint_self_check":
        result["message"] = "这是同设备自检记录，不能作为变声延迟。"
        return result

    streams = manifest["streams"]
    for label in ("input", "output"):
        if not streams[label].get("device", {}).get("id"):
            result["message"] = "缺少设备标识，无法核对两路来源。"
            return result
    if streams["input"]["device"]["id"] == streams["output"]["device"]["id"]:
        result["message"] = "两路来自同一设备，不能作为变声延迟。"
        return result

    data: Dict[str, Tuple[List[Tuple[float, float]], List[Tuple[float, float]]]] = {}
    clocks: Dict[str, Dict[str, Any]] = {}
    result["quality"] = {}
    for label in ("input", "output"):
        with (folder_p / (label + "_packets.csv")).open(encoding="utf-8", newline="") as file:
            rows = list(csv.DictReader(file))
        clock = clocks[label] = clock_diagnostics(rows, manifest.get("qpc_frequency_hz"))
        points, invalid, quality = envelopes(folder_p, label, streams[label], rows, clock.get("qpc_correction_100ns", 0))
        data[label] = points, invalid
        result["quality"][label] = quality
        if (
            quality["excluded_packet_events"] / max(1, quality["packets"]) > 0.05
            or quality["nonfinite_windows"]
            or quality["clipped_sample_fraction"] > 0.01
        ):
            result["message"] = "时间戳、断流、削波或音频数值异常过多，无法可靠估计。"
            return result

    result["clock_diagnostics"] = clocks
    if not all(c["system_epoch_plausible"] for c in clocks.values()):
        return approximate(result, data, clocks)
    if any(c.get("qpc_wraps") for c in clocks.values()):
        anchor: Optional[float] = None
        if standard_capture(manifest):
            stamps = streams["output"].get("start_call_qpc_100ns")
            if isinstance(stamps, list) and len(stamps) == 2 and type(stamps[1]) is int:
                candidate = stamps[1] / TICKS_PER_SECOND
                if abs(candidate - data["input"][0][0][0]) < 0.5:
                    anchor = candidate
        return approximate(result, data, clocks, corrected_qpc=True, prompt_anchor=anchor)

    trials: List[Dict[str, Any]] = []
    for offset in (15, 20, 25):
        ins, iq = onsets(*data["input"], offset)
        outs, oq = onsets(*data["output"], offset)
        match = match_onsets(ins, outs)
        valid = bool(match and match["matched_events"] >= 5 and match["coverage"] >= 0.7 and not match["ambiguous"])
        trials.append({"offset_db": offset, "valid": valid, "input": iq, "output": oq, "match": match})

    result["trials"] = trials
    valid_trials = [t for t in trials if t["valid"]]
    if len(valid_trials) != 3:
        result["message"] = "语音起点不足或匹配不稳定。请安静 3 秒后，说至少 8 句不同短句，每句停顿 2～3 秒。"
        return result

    medians = [t["match"]["median_ms"] for t in valid_trials]
    sensitivity = round(max(medians) - min(medians), 1)
    if sensitivity > 20:
        result.update(
            status="unstable",
            message="起音形状对检测阈值过于敏感，本次不显示延迟结论。",
            threshold_sensitivity_ms=sensitivity,
        )
        return result

    primary = trials[1]["match"]
    result.update(
        status="estimated",
        message="已得到语音起音延迟估计。请结合试听确认两路内容对应。",
        latency_ms=primary["median_ms"],
        metric_kind="matched_onset_median",
        median_ms=primary["median_ms"],
        p95_ms=primary["p95_ms"],
        min_ms=primary["min_ms"],
        max_ms=primary["max_ms"],
        matched_events=primary["matched_events"],
        coverage=primary["coverage"],
        threshold_sensitivity_ms=sensitivity,
        events=primary["events"],
    )
    return result


def _decode_numpy(raw: bytes, fmt: Dict[str, Any]) -> np.ndarray:
    """Vectorized PCM/IEEE-float WAV decoder matching `decode()` scaling with bounded memory."""
    bits = int(fmt["bits_per_sample"])
    tag = int(fmt["format_tag"])
    sub = str(fmt.get("subformat_guid", ""))
    floating = tag == 3 or sub.startswith("00000003-")
    if floating and bits in (32, 64):
        dt = np.dtype("<f4" if bits == 32 else "<f8")
        if len(raw) % dt.itemsize != 0:
            raise ValueError("WAV 数据不完整")
        return np.frombuffer(raw, dtype=dt).astype(np.float64, copy=False)
    if tag != 1 and not (tag == 65534 and sub.startswith("00000001-")):
        raise ValueError("暂不支持此音频编码")
    if bits == 16:
        if len(raw) % 2 != 0:
            raise ValueError("WAV 数据不完整")
        return np.frombuffer(raw, dtype="<i2").astype(np.float64) / 32768.0
    if bits == 32:
        if len(raw) % 4 != 0:
            raise ValueError("WAV 数据不完整")
        return np.frombuffer(raw, dtype="<i4").astype(np.float64) / 2147483648.0
    if bits == 24:
        if len(raw) % 3 != 0:
            raise ValueError("WAV 数据不完整")
        n_samp = len(raw) // 3
        if n_samp == 0:
            return np.empty(0, dtype=np.float64)
        b = np.frombuffer(raw, dtype=np.uint8).reshape(n_samp, 3)
        u32 = b[:, 0].astype(np.int32) | (b[:, 1].astype(np.int32) << 8) | (b[:, 2].astype(np.int32) << 16)
        s32 = np.where(u32 >= 0x800000, u32 - 0x1000000, u32)
        return s32.astype(np.float64) / 8388608.0
    if bits == 8:
        return (np.frombuffer(raw, dtype=np.uint8).astype(np.float64) - 128.0) / 128.0
    raise ValueError("暂不支持此采样位深")


def _read_wav_envelope_5ms(wav_path: Path) -> Tuple[List[Tuple[float, float]], Dict[str, Any], float]:
    with wav_path.open("rb") as fh:
        fh.seek(0, 2)
        file_size = fh.tell()
        fh.seek(0)
        offset, size, raw_fmt = wave_data(fh)
        fmt = _parse_fmt_chunk(raw_fmt)
        rate = int(fmt["sample_rate"])
        channels = int(fmt["channels"])
        align = int(fmt["block_align"])
        bits = int(fmt["bits_per_sample"])
        if not 8000 <= rate <= 384000 or not 1 <= channels <= 64 or align <= 0 or align != channels * (bits // 8):
            raise ValueError("WAV 采样格式异常")
        if size > file_size - offset:
            raise ValueError("WAV 数据不完整")
        total_frames = size // align
        window = max(1, round(rate * WINDOW_MS / 1000))
        min_win = max(1, window // 2)
        points: List[Tuple[float, float]] = []
        nonfinite = 0
        clipped = 0
        sample_count = 0

        fh.seek(offset)
        chunk_windows = 2000  # ~10s per chunk -> bounded RAM even for hour-long WAVs
        chunk_frames = chunk_windows * window
        frame_pos = 0
        while frame_pos < total_frames:
            n_read = min(chunk_frames, total_frames - frame_pos)
            raw = fh.read(n_read * align)
            if len(raw) != n_read * align:
                raise ValueError("WAV 数据不完整")
            arr = _decode_numpy(raw, fmt).reshape(n_read, channels)

            full_wins = n_read // window
            if full_wins > 0:
                blk = arr[: full_wins * window].reshape(full_wins, window, channels)
                finite_w = np.all(np.isfinite(blk), axis=(1, 2))
                nonfinite += int(full_wins - int(np.sum(finite_w)))
                if np.any(finite_w):
                    good = blk[finite_w]
                    sample_count += int(good.size)
                    clipped += int(np.sum(np.abs(good) >= 0.999))
                    mono = np.mean(good, axis=2) if channels > 1 else good[:, :, 0]
                    rms_arr = np.sqrt(np.mean(mono * mono, axis=1))
                    db_arr = np.maximum(-120.0, 20.0 * np.log10(np.maximum(rms_arr, 1e-6)))
                    good_idxs = np.flatnonzero(finite_w)
                    inv_rate = 1.0 / float(rate)
                    for k_pos, db_val in zip(good_idxs, db_arr):
                        points.append(((frame_pos + int(k_pos) * window) * inv_rate, float(db_val)))

            rem = n_read - full_wins * window
            if rem >= min_win:
                tail = arr[full_wins * window :]
                if not np.all(np.isfinite(tail)):
                    nonfinite += 1
                else:
                    sample_count += int(tail.size)
                    clipped += int(np.sum(np.abs(tail) >= 0.999))
                    mono_t = np.mean(tail, axis=1) if channels > 1 else tail[:, 0]
                    rms_t = float(np.sqrt(np.mean(mono_t * mono_t)))
                    points.append(((frame_pos + full_wins * window) / float(rate), max(-120.0, 20.0 * math.log10(max(rms_t, 1e-6)))))

            frame_pos += n_read

    if not points:
        raise ValueError(f"{wav_path.name} 不包含有效音频帧")
    dur_sec = total_frames / float(rate)
    fmt["clipped_sample_fraction"] = clipped / max(1, sample_count)
    fmt["nonfinite_windows"] = nonfinite
    return points, fmt, dur_sec


def _analyze_dual_wav_folder(folder_p: Path, manifest: Dict[str, Any], result: Dict[str, Any]) -> Dict[str, Any]:
    result.update(
        method="dual_wav_envelope_xcorr",
        limitations="双轨独立 WAV 包络互相关估计（无硬件 QPC 数据包时间戳，假定两路起点对齐且无局部掉帧漂移）。",
    )
    in_pts, in_fmt, dur_in = _read_wav_envelope_5ms(folder_p / "input.wav")
    out_pts, out_fmt, dur_out = _read_wav_envelope_5ms(folder_p / "output.wav")

    result["quality"] = {
        "input": {"nonfinite_windows": in_fmt["nonfinite_windows"], "clipped_sample_fraction": in_fmt["clipped_sample_fraction"]},
        "output": {"nonfinite_windows": out_fmt["nonfinite_windows"], "clipped_sample_fraction": out_fmt["clipped_sample_fraction"]},
    }
    if in_fmt["nonfinite_windows"] or out_fmt["nonfinite_windows"]:
        result["message"] = "WAV 包含非法浮点采样，无法可靠估计。"
        return result

    end = min(in_pts[-1][0], out_pts[-1][0])
    if end < 4.0:
        result["message"] = "两路共同有效时长不足 4 秒，无法进行包络延迟分析。"
        return result

    grid = np.arange(0.0, end, 0.005)
    t_in, l_in = np.array(in_pts).T
    t_out, l_out = np.array(out_pts).T
    env_in = np.interp(grid, t_in, l_in)
    env_out = np.interp(grid, t_out, l_out)

    def _corr(select: Optional[np.ndarray] = None, floor: float = -65.0, min_bins: int = 300) -> Dict[str, Any]:
        x = np.clip(env_in, floor, -10.0)
        y = np.clip(env_out, floor, -10.0)
        mask = select if select is not None else np.ones(len(grid), dtype=bool)
        scores: List[float] = []
        for lag in range(-400, 401):
            left, right = (slice(None, -lag or None), slice(lag, None)) if lag >= 0 else (slice(-lag, None), slice(None, lag))
            valid = mask[left] & mask[right]
            a, b = x[left][valid], y[right][valid]
            if len(a) < min_bins or float(a.std()) < 2.0 or float(b.std()) < 2.0:
                scores.append(-1.0)
                continue
            r_val = float(np.corrcoef(a, b)[0, 1])
            scores.append(r_val if math.isfinite(r_val) else -1.0)
        best = int(np.argmax(scores))
        peak = scores[best]
        ambiguous = any(s >= peak * 0.95 for i, s in enumerate(scores) if abs(i - best) > 30)
        return {"lag_ms": (best - 400) * 5, "correlation": round(peak, 4), "ambiguous": ambiguous}

    min_whole = max(300, int(len(grid) * 0.25))
    min_seg = max(160, int(len(grid) * 0.12))
    whole = _corr(min_bins=min_whole)
    segments = [
        _corr((grid >= i * end / 3.0) & (grid < (i + 1) * end / 3.0), min_bins=min_seg)
        for i in range(3)
    ]
    variants = [_corr(floor=fl, min_bins=min_whole) for fl in (-75.0, -60.0, -50.0)]
    result.update(envelope=whole, segments=segments, envelope_floor_trials=variants)

    envelope_ok = (
        0 <= whole["lag_ms"] < MAX_DELAY * 1000
        and whole["correlation"] >= 0.72
        and not whole["ambiguous"]
        and all(s["correlation"] >= 0.55 and not s["ambiguous"] and abs(s["lag_ms"] - whole["lag_ms"]) <= 45 for s in segments)
        and all(v["correlation"] >= 0.65 and not v["ambiguous"] and abs(v["lag_ms"] - whole["lag_ms"]) <= 25 for v in variants)
    )
    if not envelope_ok:
        result["message"] = "双轨 WAV 包络互相关不足、存在多峰歧义或三段延迟不一致，无法可靠估计。"
        return result

    min_onsets_req = 3 if end < 25.0 else 5
    matches: Dict[int, Optional[Dict[str, Any]]] = {}
    for thr in (15, 20, 25):
        ins, _ = onsets(in_pts, [], thr)
        outs, _ = onsets(out_pts, [], thr)
        matches[thr] = match_onsets(ins, outs)

    supporting = [
        m
        for m in matches.values()
        if m and m["matched_events"] >= min_onsets_req and not m["ambiguous"] and abs(m["median_ms"] - whole["lag_ms"]) <= 45
    ]
    best_match = max(supporting, key=lambda m: m["matched_events"], default=matches[20])
    result["approximate_onset_match"] = best_match

    # Accept when onset cross-check confirms OR when high-confidence 3-segment envelope correlation agrees tightly
    high_conf_env = whole["correlation"] >= 0.85 and all(abs(s["lag_ms"] - whole["lag_ms"]) <= 20 for s in segments)
    if not supporting and not high_conf_env:
        result["message"] = "双轨 WAV 语音起音不足或与包络延迟差异过大，建议每句停顿 1~2 秒后重测。"
        return result

    result.update(
        status="approximate",
        latency_ms=whole["lag_ms"],
        metric_kind="envelope_correlation_peak",
        matched_events=best_match["matched_events"] if best_match else 0,
        coverage=best_match["coverage"] if best_match else 0.0,
        onset_median_ms=best_match["median_ms"] if best_match else None,
        onset_min_ms=best_match["min_ms"] if best_match else None,
        onset_max_ms=best_match["max_ms"] if best_match else None,
        events=best_match["events"] if best_match else [],
        message=(
            f"双轨 WAV 包络互相关估计约 {whole['lag_ms']} ms（r={whole['correlation']:.3f}，三段一致性通过）。"
        ),
    )
    return result


def analyze_dual_wav_pair(
    input_wav_path: str | Path,
    output_wav_path: str | Path,
    out_folder: str | Path,
    condition: Optional[Dict[str, Any]] = None,
) -> Dict[str, Any]:
    """Analyze paired input.wav + output.wav without QPC CSVs, writing reports cleanly to out_folder."""
    in_src = Path(input_wav_path).resolve()
    out_src = Path(output_wav_path).resolve()
    dest = Path(out_folder).resolve()
    dest.mkdir(parents=True, exist_ok=True)

    in_dest = dest / "input.wav"
    out_dest = dest / "output.wav"
    if in_src != in_dest:
        shutil.copy2(in_src, in_dest)
    if out_src != out_dest:
        shutil.copy2(out_src, out_dest)

    _, in_fmt, dur_in = _read_wav_envelope_5ms(in_dest)
    _, out_fmt, dur_out = _read_wav_envelope_5ms(out_dest)

    cond = {
        key: str((condition or {}).get(key, "")).strip()[:160]
        for key in ("computer", "software_version", "voice_settings", "batch")
    }
    if not cond.get("computer"):
        cond["computer"] = "DualWAV-Upload"

    manifest: Dict[str, Any] = {
        "schema_version": 1,
        "status": "complete",
        "created_local": datetime.now().astimezone().isoformat(),
        "mode": "dual_wav_pair",
        "elapsed_wall_seconds": round(min(dur_in, dur_out), 3),
        "test_context": build_context(cond),
        "streams": {
            "input": {
                "device": {"id": "uploaded_input", "name": in_src.name},
                "format": {
                    "sample_rate": in_fmt["sample_rate"],
                    "channels": in_fmt["channels"],
                    "bits_per_sample": in_fmt["bits_per_sample"],
                },
            },
            "output": {
                "device": {"id": "uploaded_output", "name": out_src.name},
                "format": {
                    "sample_rate": out_fmt["sample_rate"],
                    "channels": out_fmt["channels"],
                    "bits_per_sample": out_fmt["bits_per_sample"],
                },
            },
        },
    }
    (dest / "session.json").write_text(json.dumps(manifest, ensure_ascii=False, indent=2), encoding="utf-8")
    return analyze_and_save(dest)


def analyze_and_save(folder: str | Path) -> Dict[str, Any]:
    folder_p = Path(folder)
    try:
        result = analyze(folder_p)
    except (OSError, ValueError, KeyError, struct.error, TypeError, IndexError) as exc:
        result = {
            "version": 2,
            "analyzer_version": ANALYZER_VERSION,
            "status": "error",
            "message": "无法分析记录：" + str(exc),
        }

    try:
        manifest = json.loads((folder_p / "session.json").read_text(encoding="utf-8"))
        if not isinstance(manifest, dict):
            manifest = {}
    except (OSError, ValueError):
        manifest = {}

    conforms = standard_capture(manifest)
    result["protocol_check"] = {
        "eligible": conforms,
        "execution_verified": False,
        "message": (
            "60 秒采集及条件字段完整；人工朗读执行情况未验证"
            if conforms
            else "非完整标准记录（历史数据、双轨导入、提前停止或条件未填全）"
        ),
    }
    write_reports(folder_p, result)
    temporary = folder_p / "latency.json.tmp"
    temporary.write_text(json.dumps(result, ensure_ascii=False, indent=2, allow_nan=False), encoding="utf-8")
    temporary.replace(folder_p / "latency.json")
    return result
