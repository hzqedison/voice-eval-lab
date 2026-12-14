"""Bounded trial scheduling and content-addressed local checkpoints."""
import hashlib
import io
import json
import os
import random
import tempfile
import threading
from collections import deque
from concurrent.futures import ThreadPoolExecutor
from itertools import combinations
from pathlib import Path

import soundfile as sf

from .protocol import VERSION, Invalid, prepare, prompt, parse, duration
from .providers.antigravity_acp import RateLimit


def clipped_ending(data):
    x, sr = sf.read(io.BytesIO(data))
    active = (abs(x) > 0.01).nonzero()[0]
    if len(active) < 2:
        raise Invalid("no active audio for cut control")
    x[active[len(active) // 2] :] = 0
    out = io.BytesIO()
    sf.write(out, x, sr, format="WAV", subtype="PCM_16")
    return out.getvalue()


def validate_group(group, seen):
    gid = group["id"]
    files = group["clips"]
    if not isinstance(group.get("scene", ""), str) or not isinstance(files, dict):
        raise ValueError("expected string scene and named clips")
    if not isinstance(gid, str) or not gid or gid in seen or not files:
        raise ValueError("expected unique group id and clips")
    seen.add(gid)
    if any(not isinstance(k, str) or not k.strip() for k in files):
        raise ValueError("empty clip label")


def plan(groups, mode, level, seed, controls=False):
    """Local identities never cross the provider boundary."""
    if mode not in ("single", "pairs", "both", "baseline") or not groups:
        raise ValueError("empty manifest or invalid mode")
    rng = random.Random(seed)
    tasks, refs, seen = [], [], set()
    for group in groups:
        validate_group(group, seen)
        gid, files = group["id"], group["clips"]
        if mode != "single" and len(files) < 2:
            raise ValueError("need two or more candidates")
        clips = {k: prepare(v, level) for k, v in files.items()}
        first = next(iter(clips))
        baseline = group.get("baseline", first)
        if baseline not in clips:
            raise ValueError("unknown baseline")

        def add(kind, labels, audio, control="", parent="", defective=None):
            trial = f"{seed}.{len(tasks)+len(refs)}"
            row = dict(
                trial=trial,
                group=gid,
                scene=group.get("scene", ""),
                level=level,
                kind=kind,
                labels=labels,
                audio=audio,
                control=control,
                parent=parent,
                defective=defective,
            )
            (refs if kind in ("source", "target") else tasks).append(row)
            return trial

        if mode != "pairs":
            for k, data in clips.items():
                trial = add("single", [k], [data])
                if controls and k == first:
                    add("single", [k], [data], "repeat", trial)
        if mode != "single":
            for a, b in combinations(clips, 2):
                if mode == "baseline" and baseline not in (a, b):
                    continue
                if rng.randrange(2):
                    a, b = b, a
                trial = add("pair", [a, b], [clips[a], clips[b]])
                if controls:
                    add("pair", [b, a], [clips[b], clips[a]], "reverse", trial)
            if controls:
                add("pair", [first, first], [clips[first]] * 2, "aa")
                variant = [clips[first], clipped_ending(clips[first])]
                index = rng.randrange(2)
                if index == 0:
                    variant.reverse()
                add("pair", [first, first], variant, "cut", defective=index)
        for role in ("source", "target"):
            if group.get(role):
                ref = prepare(group[role], level)
                for k, data in clips.items():
                    add(role, [k], [ref, data])
    rng.shuffle(tasks)
    rng.shuffle(refs)
    return tasks + refs


def digest(task, model):
    meta = {k: v for k, v in task.items() if k != "audio"}
    meta.update(
        provider="antigravity-acp",
        version=VERSION,
        model=model,
        prompt=prompt(task["kind"]),
        pcm=[hashlib.sha256(x).hexdigest() for x in task["audio"]],
    )
    return hashlib.sha256(json.dumps(meta, sort_keys=True).encode()).hexdigest()


def atomic(path, data):
    path.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.NamedTemporaryFile(dir=path.parent, delete=False) as f:
        f.write(data)
    os.replace(f.name, path)


def execute(rows, client, out, workers=2, retries=1):
    if not 1 <= workers <= 8 or not 0 <= retries <= 3:
        raise ValueError("workers 1..8, retries 0..3")
    out = Path(out)
    out.mkdir(parents=True, exist_ok=True)
    stop = threading.Event()
    results = {}

    def paused():
        return stop.is_set() or (out / "PAUSE").exists()

    def run(row):
        key = digest(row, client.model)
        path = out / "cache" / (key + ".json")
        base = {k: v for k, v in row.items() if k != "audio"}
        base.update(key=key, model=client.model)
        if path.exists():
            try:
                cached = json.loads(path.read_bytes())
                answer = cached["result"].copy()
                if cached == dict(base, result=answer) and answer.pop("model") == client.model:
                    parse(row["kind"], json.dumps(answer), duration(row["audio"][-1]))
                    return cached
            except (ValueError, KeyError, TypeError, AttributeError):
                pass
        for attempt in range(retries + 1):
            if paused():
                return None
            try:
                answer = client.judge(row["kind"], row["audio"])
            except RateLimit:
                stop.set()
                return dict(base, error="quota")
            except (OSError, ValueError, KeyError, TypeError) as exc:
                error = str(exc) if isinstance(exc, Invalid) else type(exc).__name__
                if error in (
                    "NO_AUDIO",
                    "REFUSED",
                    "unexpected agent activity",
                    "client request denied",
                    "unknown model",
                ):
                    break
            else:
                record = dict(base, result=answer)
                atomic(path, json.dumps(record, ensure_ascii=False).encode())
                return record
        return dict(base, error=error)

    for reference in (False, True):
        pending = deque(r for r in rows if (r["kind"] in ("source", "target")) == reference)

        def worker():
            while not paused():
                try:
                    row = pending.popleft()
                except IndexError:
                    return
                record = run(row)
                if record:
                    results[row["trial"]] = record

        with ThreadPoolExecutor(max_workers=workers) as pool:
            futures = [pool.submit(worker) for _ in range(workers)]
            for future in futures:
                future.result()
        if paused():
            break
    return [results[r["trial"]] for r in rows if r["trial"] in results]
