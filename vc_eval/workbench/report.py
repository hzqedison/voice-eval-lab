"""Paired comparison over common, valid observations only."""
from math import isfinite
from statistics import mean

from .store import encode


def count(result):
    risk = result.get("risk")
    if not risk or risk["status"] == "unknown":
        return None
    return len(risk["events"]) + len(risk.get("deferred", []))


def diff(a, b):
    return None if a is None or b is None else round(b - a, 4)


def cpps_basis(data):
    # Match compute_scores' clarity weights. Older reports lack this measurement.
    dsp = data.get("dsp") or {}
    if "cpps_db" not in dsp:
        return None
    value = dsp["cpps_db"]
    return value is not None and isfinite(value) and value > 0


def score_basis(data):
    dims = sorted(k for k, v in data.get("dimensions", {}).items() if v is not None)
    return encode([data.get("identity"), data.get("reference"), dims, cpps_basis(data)])


def risk_basis(data):
    identity = data.get("identity", {})
    risk = data.get("risk") or {}
    return encode(
        [identity.get("risk"), identity.get("risk_code", identity.get("code")), risk.get("version")]
    )


def compare(a, b):
    left, right = a or {}, b or {}
    delta = (
        diff(left.get("total"), right.get("total"))
        if score_basis(left) == score_basis(right)
        else None
    )
    risk = diff(count(left), count(right)) if risk_basis(left) == risk_basis(right) else None
    unknown = any((x.get("risk") or {}).get("status") == "unknown" for x in (left, right))
    if not left or not right:
        flag = "incomplete"
    elif delta is not None and risk is not None and delta * risk > 0:
        flag = "conflict"
    elif unknown:
        flag = "unknown"
    elif (
        (delta is None and risk is None)
        or (delta is None and any(x.get("total") is not None for x in (left, right)))
        or (risk is None and (left.get("risk") or right.get("risk")))
    ):
        flag = "incomplete"
    elif (delta or 0) < 0 or (risk or 0) > 0:
        flag = "check"
    else:
        flag = "observed"
    row = dict(delta=delta, risk_delta=risk, flag=flag)
    if (left.get("total") is not None and right.get("total") is not None
            and cpps_basis(left) != cpps_basis(right)):
        row["cpps_mismatch"] = True
    return row


def report(run):
    cfg = run["config"]
    jobs = {(j["idx"], j["version"]): j["result"] for j in run["jobs"]}
    summary = []
    for a, b in cfg["pairs"]:
        rows = [compare(jobs[i, a], jobs[i, b]) for i in range(len(cfg["groups"]))]
        # Never pool separate scoring regimes. Per-row evidence remains available.
        scores = [i for i, r in enumerate(rows) if r["delta"] is not None]
        risks = [i for i, r in enumerate(rows) if r["risk_delta"] is not None]
        mixed_score = len({score_basis(jobs[i, a]) for i in scores}) > 1
        mixed_risk = len({risk_basis(jobs[i, a]) for i in risks}) > 1
        summary.append(
            dict(
                a=a,
                b=b,
                rows=rows,
                n=len(scores),
                risk_n=len(risks),
                mixed_score=mixed_score,
                mixed_risk=mixed_risk,
                delta=round(mean(rows[i]["delta"] for i in scores), 4)
                if scores and not mixed_score
                else None,
                risk_delta=sum(rows[i]["risk_delta"] for i in risks)
                if risks and not mixed_risk
                else None,
            )
        )
    return dict(run, pairs=summary)
