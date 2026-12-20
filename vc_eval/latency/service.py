"""Thread-safe Latency Lab session manager: WASAPI capture, history, ZIP/Dual-WAV import & export."""

from __future__ import annotations

import argparse
import contextlib
import io
import json
import re
import statistics
import tempfile
import threading
import time
import zipfile
from collections import defaultdict
from datetime import datetime
from pathlib import Path
from typing import Any, Dict, List, Optional

from . import analyzer, protocol, recorder

ALLOWED_FILES = frozenset({
    "input.wav",
    "output.wav",
    "input_packets.csv",
    "output_packets.csv",
    "session.json",
    "latency.json",
    "report.html",
    "result.csv",
    "protocol.txt",
})
REQUIRED_CAPTURE_FILES = frozenset({
    "input.wav",
    "output.wav",
    "input_packets.csv",
    "output_packets.csv",
    "session.json",
})
REQUIRED_DUAL_WAV_FILES = frozenset({
    "input.wav",
    "output.wav",
    "session.json",
})
MAX_ZIP_BYTES = 160 * 1024 * 1024
MAX_UNCOMPRESSED_BYTES = 256 * 1024 * 1024
_SAFE_SESSION_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._-]{0,127}$")


def _friendly_error(message: str) -> str:
    if "80070005" in message:
        return "无法访问麦克风。请在系统隐私设置中开启桌面应用麦克风访问权限。"
    if "8889000A" in message:
        return "麦克风正在被独占。请关闭其他录音程序的独占模式后重试。"
    if "88890004" in message:
        return "录音设备已断开或设置发生变化。请重新连接设备并刷新列表。"
    return "记录未完成：" + str(message)[:500]


def _is_safe_session_name(name: str) -> bool:
    if not name or name in (".", ".."):
        return False
    if any(tok in name for tok in ("/", "\\", "\x00", "..")):
        return False
    return bool(_SAFE_SESSION_RE.match(name))


def _active_phrase_index(elapsed_sec: float, duration_sec: float) -> int:
    if elapsed_sec < protocol.PROTOCOL["initial_silence_seconds"]:
        return -1
    if elapsed_sec >= duration_sec:
        return len(protocol.PHRASES) - 1
    active = -1
    for idx, (at_s, _) in enumerate(protocol.PHRASES):
        if elapsed_sec >= at_s:
            active = idx
    return active


class LatencySessionManager:
    """Manages End-to-End Voice Latency capture, dual-WAV/ZIP import, analysis, and history."""

    def __init__(self, root_dir: Path) -> None:
        self.root_dir = Path(root_dir).resolve()
        self.root_dir.mkdir(parents=True, exist_ok=True)
        self.settings_path = self.root_dir.parent / "latency_settings.json"
        self._lock = threading.RLock()
        self._operation = threading.Lock()
        self._thread: Optional[threading.Thread] = None
        self._stop_event = threading.Event()
        self._formats: Dict[str, Dict[str, Any]] = {}
        self._last_meter: Dict[str, float] = {}
        self._started_mono = 0.0
        self._context: Dict[str, Any] = {}
        self._settings = protocol.load_settings(self.settings_path)
        self._state: Dict[str, Any] = {
            "status": "idle",
            "message": "设备就绪后即可开始测速，或导入双轨 WAV / 记录 ZIP。",
            "elapsed_sec": 0.0,
            "duration_sec": 60,
            "active_session": None,
            "input_db": -90.0,
            "output_db": -90.0,
            "input_packets": 0,
            "output_packets": 0,
            "last_error": None,
        }

    def is_capture_supported(self) -> bool:
        return recorder.is_capture_supported()

    def get_state(self) -> Dict[str, Any]:
        with self._lock:
            st = dict(self._state)
            if st["status"] == "recording":
                st["elapsed_sec"] = round(min(float(st["duration_sec"]), time.monotonic() - self._started_mono), 2)
                st["active_phrase_index"] = _active_phrase_index(float(st["elapsed_sec"]), float(st["duration_sec"]))
            else:
                st["active_phrase_index"] = -1
            st["ok"] = True
            st["capture_supported"] = self.is_capture_supported()
            st["settings"] = dict(self._settings)
            st["protocol"] = protocol.PROTOCOL
            return st

    def list_devices(self) -> Dict[str, Any]:
        supported = self.is_capture_supported()
        if not supported:
            return {
                "ok": True,
                "capture_supported": False,
                "devices": [],
                "suggested_input_id": None,
                "suggested_output_id": None,
            }
        devices = recorder.list_capture_devices()
        virtual = [
            d
            for d in devices
            if any(tok in d["name"].casefold() for tok in ("virtual", "voicemod", "vb-audio", "cable", "baomiao", "暴喵"))
        ]
        physical = [d for d in devices if d not in virtual]
        return {
            "ok": True,
            "capture_supported": True,
            "devices": devices,
            "suggested_input_id": physical[0]["id"] if physical else (devices[0]["id"] if devices else None),
            "suggested_output_id": virtual[0]["id"] if virtual else (devices[1]["id"] if len(devices) > 1 else None),
        }

    def _observe(self, event: str, payload: Dict[str, Any]) -> None:
        with self._lock:
            if event == "prepared":
                self._state["active_session"] = Path(payload["folder"]).name
                payload["manifest"]["test_context"] = self._context
                protocol.attach(Path(payload["folder"]), self._context)
                self._formats = {
                    label: stream["format"] for label, stream in payload["manifest"]["streams"].items()
                }
            elif event == "started":
                self._started_mono = time.monotonic()
                self._state.update(
                    status="recording",
                    message="正在采集双路音频，请按 60 秒文案提示平稳朗读。",
                    last_error=None,
                )
            elif event == "packet":
                label = str(payload["label"])
                self._state[f"{label}_packets"] = int(payload["row"][0]) + 1
                now = time.monotonic()
                if now - self._last_meter.get(label, 0.0) >= 0.1:
                    self._last_meter[label] = now
                    self._state[f"{label}_db"] = recorder.peak_db(payload["audio"], self._formats[label])
            elif event == "finished":
                manifest = payload["manifest"]
                self._state["elapsed_sec"] = round(
                    min(float(self._state["duration_sec"]), float(manifest.get("elapsed_wall_seconds") or 0.0)), 2
                )
                if manifest.get("status") == "failed":
                    err_txt = _friendly_error(str(manifest.get("error") or "未收到音频"))
                    self._state.update(status="error", last_error=err_txt, message="采集未完成，已收数据仍已保存。")
                else:
                    self._state.update(status="analyzing", message="采集完成，正在分析延迟与包络互相关...", last_error=None)

    def start_recording(self, payload: Dict[str, Any]) -> Dict[str, Any]:
        if not self.is_capture_supported():
            raise ValueError("Windows WASAPI 双路采集仅支持 Windows 主机；请使用「双轨 WAV 测速」或「导入 ZIP」。")

        with self._lock:
            if self._thread and self._thread.is_alive():
                raise ValueError("当前已有测速任务正在进行中。")
            try:
                duration = int(payload.get("seconds", payload.get("duration_sec", 60)))
            except (TypeError, ValueError):
                raise ValueError("录制时长必须为整数秒。")
            if not (10 <= duration <= 120):
                raise ValueError("录制时长需在 10~120 秒之间（标准协议为 60 秒）。")

            input_id = str(payload.get("input") or payload.get("input_id") or "").strip()
            output_id = str(payload.get("output") or payload.get("output_id") or "").strip()
            if not input_id or not output_id or input_id == output_id:
                raise ValueError("请选择两个不同的采集设备：物理麦克风与变声虚拟麦克风。")

            if not self._operation.acquire(blocking=False):
                raise ValueError("当前已有测速任务正在进行中。")
            try:
                cond_in = payload.get("condition") if isinstance(payload.get("condition"), dict) else {}
                merged_cond = dict(self._settings)
                for k in ("computer", "software_version", "voice_settings", "batch"):
                    if k in cond_in and cond_in[k] is not None:
                        merged_cond[k] = str(cond_in[k]).strip()[:160]
                self._settings = protocol.save_settings(self.settings_path, merged_cond)
                self._context = protocol.context(self._settings)

                self._stop_event.clear()
                self._formats, self._last_meter = {}, {}
                self._state.update(
                    status="starting",
                    message="正在连接两路 WASAPI 音频端点...",
                    elapsed_sec=0.0,
                    duration_sec=duration,
                    active_session=None,
                    input_db=-90.0,
                    output_db=-90.0,
                    input_packets=0,
                    output_packets=0,
                    last_error=None,
                )
                self._thread = threading.Thread(
                    target=self._record_worker,
                    args=(input_id, output_id, duration),
                    name="vel-latency-capture",
                    daemon=True,
                )
                self._thread.start()
            except Exception:
                self._operation.release()
                raise
        return self.get_state()

    def _record_worker(self, input_id: str, output_id: str, duration: int) -> None:
        args = argparse.Namespace(
            input=input_id,
            output=output_id,
            seconds=duration,
            out=str(self.root_dir),
            label="Web Studio Latency Capture",
            yes=True,
            self_check=False,
            list=False,
            json_devices=False,
        )
        try:
            code = recorder.run(args, stop_event=self._stop_event, observer=self._observe)
            snap_session = self.get_state().get("active_session")
            if code and self.get_state().get("status") != "error":
                raise RuntimeError("WASAPI 采集进程异常退出")
            if not code and snap_session:
                folder = self.root_dir / str(snap_session)
                protocol.attach(folder, self._context)
                with self._lock:
                    self._state.update(status="analyzing", message="正在执行 QPC 起音与包络互相关分析...")
                res = analyzer.analyze_and_save(folder)
                with self._lock:
                    self._state.update(status="idle", message=str(res.get("message") or "分析完成"), last_error=None)
        except Exception as exc:
            with self._lock:
                self._state.update(
                    status="error",
                    last_error=_friendly_error(str(exc)),
                    message="采集失败，请检查麦克风权限及独占模式后重试。",
                )
        finally:
            self._operation.release()

    def stop_recording(self) -> Dict[str, Any]:
        self._stop_event.set()
        with self._lock:
            if self._state["status"] in ("recording", "starting"):
                if self._state["status"] == "recording":
                    self._state["elapsed_sec"] = round(
                        min(float(self._state["duration_sec"]), time.monotonic() - self._started_mono), 2
                    )
                self._state.update(status="stopping", message="正在保存音频与 QPC 时间戳...")
        return self.get_state()

    def close(self) -> None:
        self._stop_event.set()
        with self._lock:
            t = self._thread
        if t is not None and t.is_alive():
            t.join(timeout=3.0)

    def reset_state(self) -> Dict[str, Any]:
        with self._lock:
            if not (self._thread and self._thread.is_alive()):
                self._state.update(
                    status="idle",
                    last_error=None,
                    message="设备就绪后即可开始测速，或导入双轨 WAV / 记录 ZIP。",
                    elapsed_sec=0.0,
                )
        return self.get_state()

    def _session_folder(self, name: str) -> Path:
        if not _is_safe_session_name(name):
            raise ValueError("无效的记录目录名称。")
        folder = (self.root_dir / name).resolve()
        if folder.parent != self.root_dir or not folder.is_dir():
            raise FileNotFoundError(f"找不到延迟记录：{name}")
        return folder

    def list_history(self, limit: Optional[int] = 200) -> Dict[str, Any]:
        sessions: List[Dict[str, Any]] = []
        batch_buckets: Dict[str, List[float]] = defaultdict(list)
        batch_total: Dict[str, int] = defaultdict(int)

        if self.root_dir.is_dir():
            for folder in sorted(self.root_dir.iterdir(), reverse=True):
                sess_p = folder / "session.json"
                if not folder.is_dir() or not sess_p.is_file():
                    continue
                try:
                    manifest = json.loads(sess_p.read_text(encoding="utf-8"))
                    if not isinstance(manifest, dict):
                        continue
                    streams = manifest.get("streams", {})
                    lat_p = folder / "latency.json"
                    analysis = json.loads(lat_p.read_text(encoding="utf-8")) if lat_p.is_file() else None
                    ctx = (analysis or {}).get("test_context") or manifest.get("test_context") or {}
                    cond = ctx.get("condition") or {}
                    batch_name = str(cond.get("batch") or "未分组").strip() or "未分组"
                    batch_total[batch_name] += 1
                    if isinstance(analysis, dict) and analysis.get("status") in ("estimated", "approximate"):
                        val = analysis.get("latency_ms", analysis.get("median_ms"))
                        if val is not None:
                            batch_buckets[batch_name].append(float(val))
                    sessions.append({
                        "id": folder.name,
                        "created": manifest.get("created_local", folder.name),
                        "seconds": round(float(manifest.get("elapsed_wall_seconds") or 0.0), 2),
                        "status": manifest.get("status", "unknown"),
                        "mode": manifest.get("mode", "dual_endpoint"),
                        "input": streams.get("input", {}).get("device", {}).get("name", ""),
                        "output": streams.get("output", {}).get("device", {}).get("name", ""),
                        "test_context": ctx,
                        "result_label": protocol.result_label(analysis or {}, "尚未分析") if analysis else "尚未分析",
                        "analysis": analysis,
                        "files": [fn for fn in sorted(ALLOWED_FILES) if (folder / fn).is_file()],
                    })
                except (OSError, ValueError):
                    continue
                if limit is not None and len(sessions) >= int(limit):
                    break

        batch_summary: List[Dict[str, Any]] = []
        for bname in sorted(batch_total.keys()):
            vals = batch_buckets.get(bname, [])
            batch_summary.append({
                "batch": bname,
                "count": batch_total[bname],
                "valid_count": len(vals),
                "median_ms": round(float(statistics.median(vals)), 1) if vals else None,
                "min_ms": round(min(vals), 1) if vals else None,
                "max_ms": round(max(vals), 1) if vals else None,
            })

        return {"ok": True, "sessions": sessions, "batch_summary": batch_summary}

    def get_session(self, name: str) -> Dict[str, Any]:
        folder = self._session_folder(name)
        manifest = json.loads((folder / "session.json").read_text(encoding="utf-8"))
        lat_p = folder / "latency.json"
        analysis = json.loads(lat_p.read_text(encoding="utf-8")) if lat_p.is_file() else {}
        return {
            "ok": True,
            "id": folder.name,
            "session": manifest,
            "latency": analysis,
            "result_label": protocol.result_label(analysis, "尚未分析") if analysis else "尚未分析",
            "input_audio_url": f"/api/latency/session/{folder.name}/media/input.wav" if (folder / "input.wav").is_file() else None,
            "output_audio_url": f"/api/latency/session/{folder.name}/media/output.wav" if (folder / "output.wav").is_file() else None,
            "files": [fn for fn in sorted(ALLOWED_FILES) if (folder / fn).is_file()],
        }

    def get_session_file(self, name: str, filename: str) -> Path:
        folder = self._session_folder(name)
        if filename not in ALLOWED_FILES:
            raise PermissionError(f"不允许访问文件：{filename}")
        target = (folder / filename).resolve()
        if target.parent != folder or not target.is_file():
            raise FileNotFoundError(f"文件不存在：{filename}")
        return target

    def reanalyze(self, name: str) -> Dict[str, Any]:
        folder = self._session_folder(name)
        with self._operation:
            result = analyzer.analyze_and_save(folder)
        out = self.get_session(name)
        out["latency"] = result
        out["result_label"] = protocol.result_label(result, "无有效结果")
        return out

    def import_recording_zip(self, blob: bytes) -> Dict[str, Any]:
        if not blob or len(blob) > MAX_ZIP_BYTES:
            raise ValueError("记录 ZIP 不能为空且不超过 160 MB。")
        try:
            archive_cm = zipfile.ZipFile(io.BytesIO(blob))
        except zipfile.BadZipFile as exc:
            raise ValueError(f"无法解析 ZIP 文件：{exc}") from exc

        with archive_cm as archive:
            entries = [v for v in archive.infolist() if not v.is_dir()]
            if len(entries) > 30 or sum(v.file_size for v in entries) > MAX_UNCOMPRESSED_BYTES:
                raise ValueError("ZIP 内文件数过多或解压体积超过 256 MB 安全上限。")

            selected: Dict[str, zipfile.ZipInfo] = {}
            parents = set()
            for entry in entries:
                norm_name = entry.filename.replace("\\", "/")
                if norm_name.startswith("/"):
                    raise ValueError("ZIP 包含非法绝对路径。")
                pieces = norm_name.split("/")
                if any(p in ("", ".", "..") or ":" in p for p in pieces) or len(pieces) > 2:
                    raise ValueError("ZIP 路径非法或存在目录穿越风险，已拒绝导入。")
                fname = pieces[-1]
                if fname in REQUIRED_CAPTURE_FILES:
                    if fname in selected:
                        raise ValueError("ZIP 包含重复的录音核心文件。")
                    selected[fname] = entry
                    parents.add("/".join(pieces[:-1]))

            if len(parents) != 1:
                raise ValueError("ZIP 必须仅包含一套单目录录音记录。")
            keys = set(selected.keys())
            is_full_capture = keys == REQUIRED_CAPTURE_FILES
            is_dual_wav_zip = keys == REQUIRED_DUAL_WAV_FILES
            if not (is_full_capture or is_dual_wav_zip):
                raise ValueError("ZIP 必须包含且仅包含一套完整的 input.wav、output.wav、*_packets.csv 与 session.json。")

            name = "imported_" + datetime.now().strftime("%Y%m%d_%H%M%S_%f")
            with tempfile.TemporaryDirectory(dir=self.root_dir.parent) as tmp_dir:
                folder = Path(tmp_dir) / name
                folder.mkdir(parents=True, exist_ok=True)
                total_written = 0
                for fname, entry in selected.items():
                    dst_file = folder / fname
                    with archive.open(entry, "r") as src_f, open(dst_file, "wb") as out_f:
                        while True:
                            chunk = src_f.read(65536)
                            if not chunk:
                                break
                            total_written += len(chunk)
                            if total_written > MAX_UNCOMPRESSED_BYTES:
                                raise ValueError("ZIP 解压后的实际体积超过 256 MB 安全上限。")
                            out_f.write(chunk)
                manifest = json.loads((folder / "session.json").read_text(encoding="utf-8"))
                if not isinstance(manifest, dict) or not isinstance(manifest.get("streams"), dict):
                    raise ValueError("session.json 缺少流元数据。")
                if is_dual_wav_zip and manifest.get("mode") != "dual_wav_pair":
                    raise ValueError("WASAPI 录音 ZIP 缺少 input_packets.csv 或 output_packets.csv。")
                with self._operation:
                    analyzer.analyze_and_save(folder)
                folder.replace(self.root_dir / name)
        return self.get_session(name)

    def import_dual_wav(
        self,
        in_bytes: bytes,
        in_name: str,
        out_bytes: bytes,
        out_name: str,
        condition: Optional[Dict[str, Any]] = None,
    ) -> Dict[str, Any]:
        if not in_bytes or not out_bytes:
            raise ValueError("必须同时上传 input.wav 与 output.wav。")
        name = "dualwav_" + datetime.now().strftime("%Y%m%d_%H%M%S_%f")
        with tempfile.TemporaryDirectory(dir=self.root_dir.parent) as tmp_dir:
            tmp_p = Path(tmp_dir)
            in_p = tmp_p / (Path(in_name).name or "input.wav")
            out_p = tmp_p / (Path(out_name).name or "output.wav")
            if in_p == out_p:
                in_p = tmp_p / "input.wav"
                out_p = tmp_p / "output.wav"
            in_p.write_bytes(in_bytes)
            out_p.write_bytes(out_bytes)
            sess_dir = tmp_p / name
            with self._operation:
                analyzer.analyze_dual_wav_pair(in_p, out_p, sess_dir, condition=condition)
            sess_dir.replace(self.root_dir / name)
        return self.get_session(name)

    def export_recording_zip(self, name: str) -> bytes:
        folder = self._session_folder(name)
        buf = io.BytesIO()
        with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as zf:
            for fname in sorted(ALLOWED_FILES):
                p = folder / fname
                if p.is_file():
                    zf.write(p, f"{folder.name}/{fname}")
        return buf.getvalue()

    def export_summary_csv(self) -> bytes:
        hist = self.list_history(limit=None)
        return protocol.csv_bytes(hist["sessions"])
