"""Local-only aggregation after listening. Control trials never enter rankings."""
import csv
import hashlib
import io
import json
from statistics import mean

from .protocol import WEIGHTS, score
from .scheduler import atomic


def preference(row):
    choice = row.get("result", {}).get("choice", "unknown")
    if choice in ("A", "B"):
        return ("pick", row["labels"][choice == "B"])
    return (choice, None)


def summarize(rows):
    values = {k: dict(hits=0, n=0) for k in ("aa", "reverse", "cut")}
    primary = {r["trial"]: r for r in rows if not r["control"]}
    diffs = []
    counts = {k: dict(failed=0, unknown=0, no_audio=0, refused=0) for k in ("primary", "controls")}
    scenes = {}
    major = 0
    groups = {}
    for row in rows:
        bucket = counts["controls" if row["control"] else "primary"]
        scene = None
        if not row["control"] and row["kind"] == "pair":
            scene = scenes.setdefault(row["scene"], dict(wins={}, tie=0, unknown=0, failed=0))
        if row.get("error") == "REFUSED":
            bucket["refused"] += 1
        if "error" in row:
            bucket["failed"] += 1
            bucket["no_audio"] += int(row["error"] == "NO_AUDIO")
            if scene is not None:
                scene["failed"] += 1
            continue
        result = row["result"]
        choice = result.get("choice")
        control = row["control"]
        orig = primary.get(row["parent"], {})
        if choice == "unknown" or (not choice and all(x is None for x in result["scores"].values())):
            bucket["unknown"] += 1
        if scene is not None:
            pick, label = preference(row)
            if pick == "pick":
                scene["wins"][label] = scene["wins"].get(label, 0) + 1
            else:
                scene[pick] += 1
        if control == "repeat":
            prior = orig.get("result", {}).get("scores", {})
            diffs.extend(
                abs(v - prior[k])
                for k, v in result["scores"].items()
                if v is not None and prior.get(k) is not None
            )
        elif control in values:
            if control == "reverse" and (preference(orig)[0] == "unknown" or choice == "unknown"):
                continue
            ok = (
                (control == "aa" and choice == "tie")
                or (control == "reverse" and preference(orig) == preference(row))
                or (control == "cut" and choice == ("B" if row["defective"] == 0 else "A"))
            )
            values[control]["n"] += 1
            values[control]["hits"] += int(ok)
        elif not control:
            major += sum(d["severity"] != "minor" for d in result.get("defects", []))
            if row["kind"] == "single":
                groups.setdefault(row["group"], []).append(row)
    comparison = []
    for group, items in groups.items():
        visible = {k for k in WEIGHTS if all(r["result"]["scores"][k] is not None for r in items)}
        for r in items:
            total, coverage = score(r["result"]["scores"], visible)
            comparison.append(
                dict(group=group, scene=r["scene"], clip=r["labels"][0], score=total, coverage=coverage)
            )
    return dict(
        values,
        repeat_mae=round(mean(diffs), 3) if diffs else None,
        repeat_dimensions=len(diffs),
        **counts["primary"],
        controls=counts["controls"],
        scenes=scenes,
        major_events=major,
        common=comparison,
    )


def cell(value):
    s = str(value)
    return "'" + s if s.lstrip().startswith(("=", "+", "-", "@")) else s


def export(rows, out, tasks=None):
    if tasks is not None:
        hashes = {t["trial"]: [hashlib.sha256(w).hexdigest() for w in t["audio"]] for t in tasks}
        rows = [dict(r, audio_sha256=hashes[r["trial"]]) for r in rows]
    stats = summarize(rows)
    atomic(
        out / "report.json",
        json.dumps(dict(stats=stats, rows=rows), ensure_ascii=False, indent=2).encode(),
    )
    csvfile = io.StringIO(newline="")
    writer = csv.writer(csvfile)
    common = {(x["group"], x["clip"]): x for x in stats["common"]}
    writer.writerow(
        [
            "trial",
            "group",
            "scene",
            "kind",
            "control",
            "labels",
            "model",
            "choice",
            "common_score",
            "common_coverage",
            "individual_score",
            "individual_coverage",
            *WEIGHTS,
            "R1",
            "R2",
            "reason",
            "defects",
            "error",
        ]
    )
    lines = [
        "# 独立盲听报告",
        "",
        "CLI 批次另见同目录 risk.md。先复核局部风险，未命中或无法判断均不保证无缺陷。",
        "",
        "## 可靠性与共同维度分数",
        "",
        "```json",
        json.dumps(stats, indent=2, ensure_ascii=False),
        "```",
        "",
        "## 试次详情",
        "",
        "控制试次不参加候选比较。时间为复听线索，分数仅供探索。",
    ]
    for r in rows:
        res = r.get("result", {})
        scores = res.get("scores", {})
        total, coverage = score(scores)
        joint = (
            common.get((r["group"], r["labels"][0]), {})
            if r["kind"] == "single" and not r["control"]
            else {}
        )
        values = [r[k] for k in ("trial", "group", "scene", "kind", "control")]
        values += [
            json.dumps(r["labels"], ensure_ascii=False),
            r["model"],
            res.get("choice", ""),
            joint.get("score"),
            joint.get("coverage"),
            total,
            coverage,
            *[scores.get(k) for k in (*WEIGHTS, "R1", "R2")],
            res.get("reason", ""),
            json.dumps(res.get("defects", []), ensure_ascii=False),
            r.get("error", ""),
        ]
        writer.writerow([cell(x) if x is not None else "" for x in values])
        lines.extend(
            [
                "",
                f"### {r['trial']} · {r['kind']} {r['control']}",
                "",
                "    "
                + json.dumps(
                    dict(
                        group=r["group"],
                        scene=r["scene"],
                        clips=r["labels"],
                        individual_score=total,
                        coverage=coverage,
                        common=joint,
                        result=res,
                        error=r.get("error"),
                    ),
                    ensure_ascii=False,
                ),
            ]
        )
    atomic(out / "report.csv", csvfile.getvalue().encode("utf-8-sig"))
    atomic(out / "report.md", "\n".join(lines).encode())
