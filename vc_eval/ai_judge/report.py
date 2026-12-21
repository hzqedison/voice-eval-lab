"""Local-only aggregation after listening. Control trials never enter rankings."""
import csv
import hashlib
import io
import json
from itertools import combinations
from statistics import mean

from .protocol import WEIGHTS, score
from .scheduler import atomic


def preference(row):
    choice = row.get("result", {}).get("choice", "unknown")
    if choice in ("A", "B"):
        return ("pick", row["labels"][choice == "B"])
    return (choice, None)


def summarize(rows, *, single_tie_tau: float = 6.25):
    # 6.25 on 0-100 protocol.score() scale == 0.25 raw 1-5 MAE
    tau = max(0.0, float(single_tie_tau))
    values = {k: dict(hits=0, n=0) for k in ("aa", "reverse", "cut")}
    primary = {r["trial"]: r for r in rows if not r["control"]}
    reverse_by_parent = {
        r["parent"]: r for r in rows if r.get("control") == "reverse" and "error" not in r
    }
    reverse_failed_parents = {
        r["parent"] for r in rows if r.get("control") == "reverse" and "error" in r
    }
    diffs = []
    counts = {k: dict(failed=0, unknown=0, no_audio=0, refused=0) for k in ("primary", "controls")}
    scenes = {}
    bidirectional_scenes = {}
    verified_pair_verdicts = {}
    pos_counts = dict(raw_a=0, raw_b=0, raw_tie=0, raw_unknown=0, total=0)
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
                bi_scene = bidirectional_scenes.setdefault(
                    row["scene"],
                    dict(wins={}, tie=0, order_inconsistent=0, unknown=0, unverified=0, failed=0),
                )
                bi_scene["failed"] += 1
            continue
        result = row["result"]
        choice = result.get("choice")
        control = row["control"]
        orig = primary.get(row["parent"], {})
        if choice == "unknown" or (not choice and all(x is None for x in result["scores"].values())):
            bucket["unknown"] += 1
        if row["kind"] == "pair" and control in ("", "reverse"):
            pos_counts["total"] += 1
            if choice == "A":
                pos_counts["raw_a"] += 1
            elif choice == "B":
                pos_counts["raw_b"] += 1
            elif choice == "tie":
                pos_counts["raw_tie"] += 1
            else:
                pos_counts["raw_unknown"] += 1
        if scene is not None:
            pick, label = preference(row)
            if pick == "pick":
                scene["wins"][label] = scene["wins"].get(label, 0) + 1
            else:
                scene[pick] += 1
            bi_scene = bidirectional_scenes.setdefault(
                row["scene"],
                dict(wins={}, tie=0, order_inconsistent=0, unknown=0, unverified=0, failed=0),
            )
            if row["trial"] in reverse_failed_parents or row["trial"] not in reverse_by_parent:
                bi_scene["unverified"] += 1
            else:
                orig_pref = (pick, label)
                rev_pref = preference(reverse_by_parent[row["trial"]])
                if orig_pref[0] == "unknown" or rev_pref[0] == "unknown":
                    bi_scene["unknown"] += 1
                elif orig_pref == rev_pref:
                    pair_key = (row["group"], row["scene"], tuple(sorted(row["labels"])))
                    if orig_pref[0] == "pick":
                        bi_scene["wins"][orig_pref[1]] = bi_scene["wins"].get(orig_pref[1], 0) + 1
                        verified_pair_verdicts[pair_key] = orig_pref[1]
                    else:
                        bi_scene["tie"] += 1
                        verified_pair_verdicts[pair_key] = "tie"
                else:
                    bi_scene["order_inconsistent"] += 1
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
                groups.setdefault((row["group"], row["scene"]), []).append(row)
    comparison = []
    for (group, scene_name), items in groups.items():
        visible = {k for k in WEIGHTS if all(r["result"]["scores"][k] is not None for r in items)}
        for r in items:
            total, coverage = score(r["result"]["scores"], visible)
            comparison.append(
                dict(group=group, scene=scene_name, clip=r["labels"][0], score=total, coverage=coverage)
            )
    decisive_pos = pos_counts["raw_a"] + pos_counts["raw_b"]
    position_bias = dict(
        pos_counts,
        b_preference_rate=round(pos_counts["raw_b"] / decisive_pos, 4) if decisive_pos else None,
        tie_collapse_rate=round(pos_counts["raw_tie"] / pos_counts["total"], 4) if pos_counts["total"] else None,
    )
    verified_wins = sum(sum(s["wins"].values()) for s in bidirectional_scenes.values())
    verified_ties = sum(s["tie"] for s in bidirectional_scenes.values())
    order_inconsistent = sum(s["order_inconsistent"] for s in bidirectional_scenes.values())
    unknown_bi = sum(s["unknown"] for s in bidirectional_scenes.values())
    unverified_bi = sum(s["unverified"] for s in bidirectional_scenes.values())
    failed_bi = sum(s["failed"] for s in bidirectional_scenes.values())
    bi_denom = verified_wins + verified_ties + order_inconsistent
    bidirectional_summary = dict(
        verified_wins=verified_wins,
        verified_ties=verified_ties,
        order_inconsistent=order_inconsistent,
        unknown=unknown_bi,
        unverified=unverified_bi,
        failed=failed_bi,
        consistency_rate=round((verified_wins + verified_ties) / bi_denom, 4) if bi_denom else None,
    )
    single_diff = []
    single_diff_scenes = {}
    single_verdicts = {}
    grouped_common = {}
    for item in comparison:
        grouped_common.setdefault((item["group"], item["scene"]), []).append(item)
    for (group, scene_name), items in grouped_common.items():
        ordered = sorted(items, key=lambda x: x["clip"])
        for a, b in combinations(ordered, 2):
            if a["score"] is None or b["score"] is None:
                continue
            delta = round(float(a["score"]) - float(b["score"]), 4)
            winner = a["clip"] if delta > tau else (b["clip"] if delta < -tau else "tie")
            single_diff.append(
                dict(
                    group=group,
                    scene=scene_name,
                    clip_a=a["clip"],
                    clip_b=b["clip"],
                    score_a=a["score"],
                    score_b=b["score"],
                    delta=delta,
                    winner=winner,
                )
            )
            sd_scene = single_diff_scenes.setdefault(scene_name, dict(wins={}, tie=0))
            if winner == "tie":
                sd_scene["tie"] += 1
            else:
                sd_scene["wins"][winner] = sd_scene["wins"].get(winner, 0) + 1
            single_verdicts[(group, scene_name, tuple(sorted((a["clip"], b["clip"]))))] = winner
    pv_compared = 0
    pv_agreed = 0
    pv_dec_compared = 0
    pv_dec_agreed = 0
    for pair_key, pair_verdict in verified_pair_verdicts.items():
        if pair_key not in single_verdicts:
            continue
        single_verdict = single_verdicts[pair_key]
        pv_compared += 1
        if pair_verdict == single_verdict:
            pv_agreed += 1
        if pair_verdict != "tie" and single_verdict != "tie":
            pv_dec_compared += 1
            if pair_verdict == single_verdict:
                pv_dec_agreed += 1
    pair_vs_single_agreement = dict(
        compared=pv_compared,
        agreed=pv_agreed,
        disagreed=pv_compared - pv_agreed,
        decisive_compared=pv_dec_compared,
        decisive_agreed=pv_dec_agreed,
        agreement_rate=round(pv_agreed / pv_compared, 4) if pv_compared else None,
        decisive_agreement_rate=round(pv_dec_agreed / pv_dec_compared, 4) if pv_dec_compared else None,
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
        position_bias=position_bias,
        bidirectional_scenes=bidirectional_scenes,
        bidirectional_summary=bidirectional_summary,
        single_diff_tie_tau=tau,
        single_diff=single_diff,
        single_diff_scenes=single_diff_scenes,
        pair_vs_single_agreement=pair_vs_single_agreement,
    )


def cell(value):
    s = str(value)
    return "'" + s if s.lstrip().startswith(("=", "+", "-", "@")) else s


def export(rows, out, tasks=None, *, single_tie_tau: float = 6.25):
    if tasks is not None:
        hashes = {t["trial"]: [hashlib.sha256(w).hexdigest() for w in t["audio"]] for t in tasks}
        rows = [dict(r, audio_sha256=hashes[r["trial"]]) for r in rows]
    stats = summarize(rows, single_tie_tau=single_tie_tau)
    atomic(
        out / "report.json",
        json.dumps(dict(stats=stats, rows=rows), ensure_ascii=False, indent=2).encode(),
    )
    csvfile = io.StringIO(newline="")
    writer = csv.writer(csvfile)
    common = {(x["group"], x["scene"], x["clip"]): x for x in stats["common"]}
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
            common.get((r["group"], r["scene"], r["labels"][0]), {})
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
