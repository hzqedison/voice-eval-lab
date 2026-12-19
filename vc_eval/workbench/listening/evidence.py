"""A single saved annotation, with sample-accurate original-level audio."""
import io
import json
import zipfile

import numpy as np
import soundfile as sf

from ..store import digest, encode
from .analysis import analyze, decode
from .reviews import PAIR
from .service import identifier, require


def project(segments, track, span):
    axis = int(track == "dry")  # server anchors are [output, dry]
    for segment in segments:
        if segment[0][axis] <= span[0] <= span[1] <= segment[-1][axis]:
            anchors = np.asarray(segment)
            return np.rint(np.interp(span, anchors[:, axis], anchors[:, 1-axis])).astype(int).tolist()
    return None


def capture_basis(service, pair, body, data, prior):
    """Freeze a native annotation's trusted projection before its first write."""
    mappings = {}
    for m in data.get("marks", []):
        old = prior.get(m["id"])
        if old and all(m[k] == old[k] for k in ("track", "start", "end")) and "basis" in old:
            m["basis"] = old["basis"]
            m["captured"] = old["basis"]["settings"]
            continue
        captured = m.get("captured", body["settings"])
        mode = captured["alignment"]
        if mode not in mappings:
            segments = []
            if mode in ("global", "dynamic"):
                part = "base" if mode == "global" else "dynamic"
                key = digest(encode([service.version, part, body["dry_sha"], body["output_sha"], None]).encode())
                rows = service.db.query("SELECT payload FROM listening_cache WHERE key=?", key)
                result = json.loads(rows[0]["payload"]) if rows else analyze(pair, part)
                segments = result["mapping"]["segments"]
            mappings[mode] = segments
        segments = mappings[mode]
        native = [m["start"], m["end"] if m["end"] is not None else m["start"]]
        other = project(segments, m["track"], native)
        axis = int(m["track"] == "dry")
        bounds = next(([s[0], s[-1]] for s in segments if s[0][axis] <= native[0]
                       <= native[1] <= s[-1][axis]), None)
        if m["end"] is not None and other and other[0] == other[1]:
            other = None
        m["basis"] = dict(alignment=mode, version=service.version, projected=other,
                          trusted_bounds=bounds, settings=captured)


def add_track(package, files, data, track, span, context):
    samples, rate = decode(data, track == "output")
    a, b = span
    require(0 <= a <= b <= round(1000*len(samples)/rate), "证据时间超出原件")
    windows = {"-context": [a-context, b+context]}
    if a != b:
        windows[""] = span
    for suffix, (left, right) in windows.items():
        start = max(0, round(left*rate/1000))
        end = min(len(samples), round(right*rate/1000))
        require(start < end, "单点请增加上下文")
        clip = io.BytesIO()
        sf.write(clip, samples[start:end], rate, format="WAV", subtype="FLOAT")
        name = track + suffix + ".wav"
        raw = clip.getvalue()
        package.writestr(name, raw)
        files[name] = dict(rate=rate, first_frame=start, end_exclusive=end, sha256=digest(raw))


def evidence(service, body):
    require(set(body) == set(PAIR) | {"mode", "author", "id", "revision", "mark", "context", "audio", "dry"})
    require(identifier(body["id"]) and identifier(body["mark"]))
    require(type(body["revision"]) is int and body["revision"] > 0)
    require(type(body["audio"]) is bool and type(body["dry"]) is bool)
    pad = body["context"]
    require(type(pad) is int and 0 <= pad <= 30000)
    review = service.reviews.request(dict(body, op="read"))
    require(review["revision"] == body["revision"], "评价版本已更新，请重新读取")
    mark = next((m for m in review["data"].get("marks", []) if m["id"] == body["mark"]), None)
    require(mark, "找不到此标注")
    track = mark["track"]
    a, b = mark["start"], mark["end"]
    native = [a, a if b is None else b]
    settings = review["settings"]
    sources = {k: body[k] for k in PAIR}
    with service.preview_lock:
        pair = service.pair(sources)
        mapping = mark.get("basis", {})
        other = mapping.get("projected")
        spans = {track: native, "dry" if track == "output" else "output": other}
        files = {}
        manifest = dict(schema=1, sources=sources, mark=mark, spans_ms=spans, context_ms=pad,
                        mapping=mapping, algorithm=mapping.get("version"), files=files, settings=settings,
                        author=body["author"], round=body["id"], revision=review["history"][0],
                        exposures=review["exposures"])
        out = io.BytesIO()
        with zipfile.ZipFile(out, "w") as package:
            if body["audio"]:
                for key in (["output", "dry"] if body["dry"] else ["output"]):
                    require(spans[key], "没有可靠的双轨映射，可取消干声或仅导出数据")
                    add_track(package, files, pair[int(key == "output")], key, spans[key], pad)
            package.writestr("manifest.json", encode(manifest).encode())
        service.check_job(sources)
        return out.getvalue()
