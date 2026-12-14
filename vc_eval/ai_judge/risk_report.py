"""Private sidecar reports. No labels or diagnostics enter the provider."""
import csv
import io
import json
from pathlib import Path

import soundfile as sf

from .protocol import prepare
from .report import cell
from .risk import assess, decode, RATE
from .scheduler import atomic, validate_group

STATUS = {"review": "待复听", "clear": "未命中", "unknown": "无法判断", "deferred": "仅低优先级"}
SCREEN = {"shared_attack": "干声已有起音或两轨差异小", "no_attack": "缺少明显突起", "added_attack": "输出出现额外突起"}
TYPES = {"breath": "气声突起", "tail_burst": "句尾高频余振", "extra_voicing": "疑似新增浊音", "rebound": "衰减反弹"}


def _save_context(out, name, data, start, end):
    buf = io.BytesIO()
    lo, hi = max(0, round((start - 0.45) * RATE)), round((end + 0.45) * RATE)
    sf.write(buf, data[lo:hi], RATE, format="WAV", subtype="PCM_16")
    atomic(out / name, buf.getvalue())
    return name


def freeze_sources(groups):
    # Snapshot before starting any remote work. Never append the local track
    # to a provider task or use an invalid local reference as a fallback.
    refs = {}
    for g in groups:
        path = g.get("local_source") or g.get("source")
        try:
            refs[g["id"]] = prepare(path, "raw") if path else None
        except (ValueError, OSError, RuntimeError, TypeError):
            refs[g["id"]] = b""
    return refs


def offline_tasks(groups, level):
    if not groups:
        raise ValueError("empty manifest")
    tasks, seen = [], set()
    for g in groups:
        validate_group(g, seen)
        for label, path in g["clips"].items():
            try:
                audio = prepare(path, level)
            except (ValueError, OSError, RuntimeError, TypeError):
                audio = None
            tasks.append(
                dict(
                    group=g["id"],
                    kind="single",
                    control="",
                    level=level,
                    labels=[label],
                    audio=[audio],
                )
            )
    return tasks


def screen(tasks, groups, out, refs):
    """Use the frozen listening bytes, ignoring all controls and reference trials."""
    clips = {}
    for task in tasks:
        if not task["control"] and task["kind"] in ("single", "pair"):
            for label, data in zip(task["labels"], task["audio"]):
                clips[task["group"], label] = data, task["level"]

    records = []
    for group in groups:
        gid = group["id"]
        source = refs[gid]
        for label in group["clips"]:
            data, level = clips[gid, label]
            result = assess(source, data)
            row = dict(group=gid, clip=label, level=level, **result)
            records.append(row)
            candidates = (result["events"] or []) + result.get("deferred", [])
            if candidates:
                x, y = decode(source), decode(data)
                for index, ev in enumerate(candidates, 1):
                    stem = f"risk/{len(records)}-{index}"
                    ev["source_wav"] = _save_context(
                        out, stem + "-source.wav", x, ev["source_start"], ev["source_end"]
                    )
                    ev["output_wav"] = _save_context(
                        out, stem + "-output.wav", y, ev["start"], ev["end"]
                    )
    return records


def has_risk_report(out):
    return any((out / name).exists() for name in ("risk", "risk.json", "risk.csv", "risk.md"))


def export_risks(tasks, groups, out, refs=None):
    out = Path(out)
    if has_risk_report(out):
        raise FileExistsError("Risk evidence exists. Use a fresh output directory.")
    (out / "risk").mkdir(parents=True, exist_ok=False)
    records = screen(tasks, groups, out, freeze_sources(groups) if refs is None else refs)
    csvfile = io.StringIO(newline="")
    writer = csv.writer(csvfile)
    fields = (
        "group",
        "clip",
        "level",
        "status",
        "reason",
        "offset_sec",
        "correlation",
        "version",
        "sha256",
        "source_sha256",
        "events",
        "deferred",
    )
    writer.writerow(fields)
    lines = [
        "# 本地双轨复听",
        "",
        "时间相对候选起点，单位为秒。偏移为输出减干声。片段含前后各至多 0.45 秒。" "同一位置可有多个风险标签。未命中不代表无缺陷。只供本地复听，不改分或投票。",
        "",
    ]
    for i, row in enumerate(records, 1):
        item = dict(row)
        for key in ("events", "deferred"):
            item[key] = json.dumps(row.get(key), ensure_ascii=False)
        writer.writerow([cell(item.get(k, "")) if item.get(k) is not None else "" for k in fields])
        lines.extend(
            [
                f"## {i} · {STATUS[row['status']]}",
                "",
                "    "
                + json.dumps(
                    {k: v for k, v in row.items() if k not in ("events", "deferred")},
                    ensure_ascii=False,
                ),
                "",
            ]
        )
        for ev in row["events"] or []:
            lines.append(_event_line(ev))
        if row.get("deferred"):
            lines.extend(["", "低优先级候选（保留复核，未经人工判定）", ""])
            lines.extend(_event_line(ev) for ev in row["deferred"])
        lines.append("")
    atomic(out / "risk.json", json.dumps(records, ensure_ascii=False, indent=2).encode())
    atomic(out / "risk.csv", csvfile.getvalue().encode("utf-8-sig"))
    atomic(out / "risk.md", "\n".join(lines).encode())
    return records


def _event_line(ev):
    evidence = ""
    if "screen" in ev:
        evidence = (
            f" · {SCREEN[ev['screen']]}，高频抬升（干声 → 输出）"
            f"{ev['source_hf_rise_db']} → {ev['hf_rise_db']} dB"
        )
    return (
        f"- {TYPES[ev['kind']]}　[候选 {ev['start']:.2f}–{ev['end']:.2f}]"
        f"({ev['output_wav']}) · [干声 {ev['source_start']:.2f}–{ev['source_end']:.2f}]"
        f"({ev['source_wav']}) · 周期相关 {ev['source_periodicity']} → {ev['periodicity']}，"
        f"高频占比变化 {ev['hf_share_delta_db']:+.1f} dB，谷底抬升 {ev['rise_db']} dB" + evidence
    )
