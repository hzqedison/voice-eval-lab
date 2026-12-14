"""One empty directory, one child process and one ACP session per trial."""
import base64
from contextlib import contextmanager
import io
import json
import queue
import shutil
import subprocess
import tempfile
import threading
import time
import logging
from dataclasses import dataclass
from pathlib import Path

from ..protocol import Invalid, duration, parse, prompt, prepare, unique_keys


class RateLimit(RuntimeError):
    pass


def collect(msg, session, parts):
    if "id" in msg:
        raise Invalid("client request denied")
    if msg.get("method") != "session/update":
        return
    params = msg["params"]
    if session and params.get("sessionId") != session:
        raise Invalid("foreign session")
    update = params["update"]
    kind = update.get("sessionUpdate", "")
    if "tool" in kind or kind == "current_mode_update":
        raise Invalid("unexpected agent activity")
    if kind == "agent_message_chunk":
        content = update["content"]
        if not session or content["type"] != "text" or not isinstance(content.get("text"), str):
            raise Invalid("unexpected output")
        parts.append(content["text"])


def exchange(process, folder, model, kind, audio, deadline):
    if kind not in ("single", "source", "target", "pair") or len(audio) != (
        1 if kind == "single" else 2
    ):
        raise Invalid("invalid attachments")
    try:
        audio = [prepare(io.BytesIO(data), "raw") for data in audio]
    except (TypeError, ValueError, RuntimeError, OSError):
        raise Invalid("invalid attachments") from None
    events = queue.Queue()
    started = threading.Event()
    pieces = []
    session = None

    def reader():
        try:
            for line in process.stdout:
                arrived = started.is_set()
                events.put((arrived, json.loads(line, object_pairs_hook=unique_keys)))
        except (OSError, ValueError):
            pass
        finally:
            events.put(None)

    threading.Thread(target=reader, daemon=True).start()

    def rpc(index, method, **params):
        if time.monotonic() >= deadline:
            raise TimeoutError("ACP timeout")
        request = dict(jsonrpc="2.0", id=index, method=method, params=params)
        payload = json.dumps(request).encode() + b"\n"
        process.stdin.write(payload)
        if method == "session/prompt":
            started.set()
        process.stdin.flush()
        while True:
            try:
                event = events.get(timeout=max(0, deadline - time.monotonic()))
            except queue.Empty:
                raise TimeoutError("ACP timeout") from None
            if time.monotonic() >= deadline:
                raise TimeoutError("ACP timeout")
            if event is None:
                raise Invalid("ACP disconnected")
            arrived, msg = event
            if not isinstance(msg, dict):
                raise Invalid("ACP disconnected")
            if "method" in msg:
                collect(msg, session if arrived and method == "session/prompt" else None, pieces)
                continue
            if msg.get("id") != index:
                raise Invalid("unexpected response id")
            if "error" in msg:
                detail = str(msg["error"]).lower()
                if any(x in detail for x in ("429", "quota", "resource_exhausted", "rate limit")):
                    raise RateLimit("quota")
                raise Invalid("ACP error during " + method)
            return msg["result"]

    caps = rpc(1, "initialize", protocolVersion=1, clientCapabilities={})
    if caps["agentCapabilities"].get("promptCapabilities", {}).get("audio") is not True:
        raise Invalid("audio unavailable")
    info = rpc(2, "session/new", cwd=folder, mcpServers=[])
    session = info["sessionId"]
    if not isinstance(session, str) or not session.strip():
        raise Invalid("invalid session id")
    models = info["models"]
    if models["currentModelId"] != model:
        if not any(x["modelId"] == model for x in models["availableModels"]):
            raise Invalid("unknown model")
        rpc(3, "session/set_model", sessionId=session, modelId=model)
    blocks = [{"type": "text", "text": prompt(kind)}]
    for i, data in enumerate(audio):
        blocks.extend(
            [
                {"type": "text", "text": f"Audio {i+1}"},
                {
                    "type": "audio",
                    "mimeType": "audio/wav",
                    "data": base64.b64encode(data).decode("ascii"),
                },
            ]
        )
    done = rpc(4, "session/prompt", sessionId=session, prompt=blocks)
    if done.get("stopReason") != "end_turn":
        raise Invalid("incomplete response")
    result = parse(kind, "".join(pieces), duration(audio[-1]))
    return dict(result, model=model)


@contextmanager
def trial_directory():
    # Windows can retain a handle to the child cwd briefly after ACP exits.
    # Cleanup is local. Never resend audio because the directory is busy.
    directory = tempfile.TemporaryDirectory(prefix="vel-")
    try:
        yield directory.name
    finally:
        for delay in (0, 0.05, 0.2, 0.5, 1):
            if delay:
                time.sleep(delay)
            try:
                directory.cleanup()
                break
            except OSError:
                continue
        else:
            logging.getLogger(__name__).warning("ACP temporary directory could not be removed")


@dataclass(frozen=True)
class ACP:
    executable: str
    model: str
    allow_upload: bool = False
    timeout: float = 120

    def judge(self, kind, audio):
        if self.allow_upload is not True:
            raise PermissionError("explicit upload consent required")
        if len(audio) != (1 if kind == "single" else 2) or not 0 < self.timeout <= 900:
            raise Invalid("invalid request")
        path = shutil.which(self.executable)
        if not path:
            raise FileNotFoundError("agy")
        args = [
            str(Path(path).resolve()),
            "acp",
            "--disable-telemetry",
            "--include-default-customizations=false",
        ]
        with trial_directory() as folder:
            with subprocess.Popen(
                args,
                cwd=folder,
                stdin=subprocess.PIPE,
                stdout=subprocess.PIPE,
                stderr=subprocess.DEVNULL,
            ) as proc:
                # Include blocked writes of inline audio in the wall-clock timeout.
                timer = threading.Timer(self.timeout, proc.kill)
                timer.start()
                try:
                    return exchange(
                        proc, folder, self.model, kind, audio, time.monotonic() + self.timeout
                    )
                except (TypeError, KeyError, AttributeError, OverflowError, RecursionError) as exc:
                    raise Invalid("invalid ACP response") from exc
                finally:
                    timer.cancel()
                    if proc.poll() is None:
                        proc.kill()
                    proc.wait()
