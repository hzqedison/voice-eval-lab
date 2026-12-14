"""Build separate offline listening and revealed reports from a locked run."""
import base64
import hashlib
import secrets
import json
from pathlib import Path

from .protocol import score
from .scheduler import atomic

TEMPLATE = Path(__file__).parents[1] / "web" / "static" / "listening.html"


def binding(batch, uid, record):
    data = json.dumps([batch, uid, record], sort_keys=True, allow_nan=False)
    return hashlib.sha256(data.encode()).hexdigest()


def bundles(tasks, rows):
    by_id = {r["trial"]: r for r in rows}
    if len(tasks) != len(rows) or len(by_id) != len(rows):
        raise ValueError("incomplete run")
    batch = secrets.token_hex(16)
    blind, reveal = [], []
    for task in tasks:
        r = by_id[task["trial"]]
        if r["control"]:
            continue
        uid = secrets.token_hex(12)
        audio = [base64.b64encode(x).decode("ascii") for x in task["audio"]]
        item = dict(id=uid, audio=audio)
        if r["kind"] == "pair":
            blind.append(item)
        total, coverage = score(r.get("result", {}).get("scores", {}))
        reveal.append(
            dict(item, record=r, binding=binding(batch, uid, r), score=total, coverage=coverage)
        )
    return dict(batch=batch, items=blind), dict(
        batch=batch, items=reveal, inventory=binding(batch, "inventory", [x["binding"] for x in reveal])
    )


def compare(reveal, submission):
    if not isinstance(reveal, dict) or not isinstance(submission, dict):
        raise ValueError("invalid submission")
    if not isinstance(reveal.get("batch"), str) or not reveal["batch"].strip():
        raise ValueError("invalid batch id")
    ids = [x["id"] for x in reveal["items"]]
    if len(set(ids)) != len(ids) or not all(isinstance(x, str) and x for x in ids):
        raise ValueError("duplicate or invalid trial id")
    if reveal.get("inventory") != binding(
        reveal["batch"], "inventory", [x.get("binding") for x in reveal["items"]]
    ):
        raise ValueError("incomplete mapping")
    votes = submission.get("votes")
    trials = set()
    for x in reveal["items"]:
        record = x["record"]
        if x.get("binding") != binding(reveal["batch"], x["id"], record) or record["trial"] in trials:
            raise ValueError("damaged mapping")
        trials.add(record["trial"])
    pairs = {x["id"]: x["record"] for x in reveal["items"] if x["record"]["kind"] == "pair"}
    if (
        submission.get("batch") != reveal["batch"]
        or not isinstance(votes, dict)
        or not pairs
        or set(votes) != set(pairs)
    ):
        raise ValueError("wrong or incomplete ballot")
    details = []
    for uid, r in pairs.items():
        human = votes[uid]
        if human not in ("A", "B", "tie", "unknown"):
            raise ValueError("invalid vote")
        if r.get("result", {}).get("status") != "heard":
            raise ValueError("unavailable pair")
        ai = r["result"].get("choice")
        labels = r.get("labels")
        if (
            r.get("control") != ""
            or not isinstance(labels, list)
            or len(labels) != 2
            or not all(isinstance(x, str) and x.strip() for x in labels)
            or labels[0] == labels[1]
            or ai not in ("A", "B", "tie", "unknown")
        ):
            raise ValueError("invalid pair mapping")
        same = None if "unknown" in (human, ai) else human == ai
        details.append(dict(id=uid, group=r["group"], labels=r["labels"], human=human, ai=ai, same=same))
    return dict(
        batch=reveal["batch"],
        n=sum(d["same"] is not None for d in details),
        agree=sum(d["same"] is True for d in details),
        pairs=details,
    )


def write_pages(tasks, rows, out):
    if sum(len(data) for r in tasks if not r["control"] for data in r["audio"]) > 64 * 1024**2:
        raise ValueError("split listening packs over 64 MiB into smaller manifests")
    blind, reveal = bundles(tasks, rows)
    if (out / "mapping.json").exists() or (out / "comparison.json").exists():
        raise FileExistsError("Listening pack already issued. Use a fresh output directory.")
    template = TEMPLATE.read_text(encoding="utf8")
    for name, pack in [("reveal", reveal), ("blind", blind)]:
        if not pack["items"]:
            continue
        payload = json.dumps(pack, ensure_ascii=False).replace("<", "\\u003c")
        page = template.replace('id="pack">null', 'id="pack">' + payload)
        atomic(out / (name + ".html"), page.encode())
    mapping = {
        **reveal,
        "items": [dict(id=x["id"], record=x["record"], binding=x["binding"]) for x in reveal["items"]],
    }
    atomic(out / "mapping.json", json.dumps(mapping, ensure_ascii=False).encode())
