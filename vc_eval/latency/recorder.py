"""Windows WASAPI dual-endpoint QPC capture (guarded safely on non-Windows hosts)."""

from __future__ import annotations

import array
import contextlib
import csv
import ctypes as C
from datetime import datetime
import json
import math
import os
from pathlib import Path
import queue
import struct
import sys
import threading
import time
import uuid
from typing import Any, Callable, Dict, List, Optional

IS_WINDOWS = sys.platform == "win32"

if IS_WINDOWS:
    from ctypes import wintypes as W
else:  # pragma: no cover - non-Windows stub definitions
    W = None  # type: ignore[assignment]


class GUID(C.Structure):
    _fields_ = [
        ("data1", C.c_uint32),
        ("data2", C.c_uint16),
        ("data3", C.c_uint16),
        ("data4", C.c_ubyte * 8),
    ]

    def __init__(self, value: str = "00000000-0000-0000-0000-000000000000") -> None:
        super().__init__()
        C.memmove(C.byref(self), uuid.UUID(value).bytes_le, 16)


class PROPERTYKEY(C.Structure):
    _fields_ = [("fmtid", GUID), ("pid", C.c_uint32)]


class VariantData(C.Union):
    _fields_ = [
        ("pointer", C.c_void_p),
        ("number", C.c_uint64),
        ("storage", C.c_ubyte * 16),
    ]


class PROPVARIANT(C.Structure):
    _fields_ = [
        ("vt", C.c_uint16),
        ("reserved", C.c_uint16 * 3),
        ("data", VariantData),
    ]


class WAVEFORMATEX(C.Structure):
    _pack_ = 1
    _fields_ = [
        ("tag", C.c_uint16),
        ("channels", C.c_uint16),
        ("sample_rate", C.c_uint32),
        ("bytes_per_second", C.c_uint32),
        ("block_align", C.c_uint16),
        ("bits", C.c_uint16),
        ("extra_size", C.c_uint16),
    ]


ENUMERATOR_CLSID = GUID("bcde0395-e52f-467c-8e3d-c4579291692e")
ENUMERATOR_IID = GUID("a95664d2-9614-4f35-a746-de8db63617e6")
AUDIOCLIENT_IID = GUID("1cb9ad4c-dbfa-4c32-b178-c2f568a703b2")
CAPTURE_IID = GUID("c8adbd64-e71e-48a0-a4de-185c395cd317")
FRIENDLY_NAME = PROPERTYKEY(GUID("a45c254e-df1c-4efd-8020-67d146a850e0"), 14)

FIELDS = [
    "packet_index",
    "wav_start_frame",
    "frames",
    "device_position_frames",
    "endpoint_qpc_100ns",
    "api_return_qpc_100ns",
    "flags",
    "silent",
    "discontinuity",
    "timestamp_error",
    "timestamp_usable",
    "device_gap_frames",
]


def is_capture_supported() -> bool:
    return bool(IS_WINDOWS)


def checked(hr: int, operation: str) -> int:
    if hr < 0:
        hints = {
            0x80070005: "Audio access denied. Check Windows microphone permissions or execution sandbox restrictions.",
            0x8889000A: "Device busy / exclusive mode. Disable exclusive access.",
            0x88890004: "Audio device was disconnected or reconfigured.",
            0x88890008: "Audio format is unsupported.",
            0x88890010: "Windows Audio service is not running.",
        }
        code = hr & 0xFFFFFFFF
        raise RuntimeError(f"{operation}: HRESULT 0x{code:08X}. {hints.get(code, '')}")
    return hr


class COM:
    def __init__(self, pointer: Any) -> None:
        self.pointer = pointer

    def call(self, index: int, argtypes: List[Any], *args: Any) -> int:
        table = C.cast(self.pointer, C.POINTER(C.POINTER(C.c_void_p))).contents
        function = C.WINFUNCTYPE(C.c_int32, C.c_void_p, *argtypes)(table[index])
        return int(function(self.pointer, *args))

    def release(self) -> None:
        if self.pointer:
            self.call(2, [])
            self.pointer = None


class WindowsAudio:
    def __init__(self) -> None:
        if not IS_WINDOWS or W is None:
            raise RuntimeError("Windows WASAPI dual-endpoint capture requires Windows")
        self.ole = C.OleDLL("ole32")
        self.kernel = C.WinDLL("kernel32", use_last_error=True)
        self.ole.CoInitializeEx.argtypes = [C.c_void_p, W.DWORD]
        self.ole.CoInitializeEx.restype = C.c_int32
        self.ole.CoCreateInstance.argtypes = [
            C.POINTER(GUID),
            C.c_void_p,
            W.DWORD,
            C.POINTER(GUID),
            C.POINTER(C.c_void_p),
        ]
        self.ole.CoCreateInstance.restype = C.c_int32
        self.ole.CoTaskMemFree.argtypes = [C.c_void_p]
        self.ole.PropVariantClear.argtypes = [C.POINTER(PROPVARIANT)]
        self.ole.PropVariantClear.restype = C.c_int32
        self.kernel.QueryPerformanceCounter.argtypes = [C.POINTER(C.c_int64)]
        self.kernel.QueryPerformanceFrequency.argtypes = [C.POINTER(C.c_int64)]
        self.kernel.CreateEventW.argtypes = [C.c_void_p, W.BOOL, W.BOOL, W.LPCWSTR]
        self.kernel.CreateEventW.restype = W.HANDLE
        self.kernel.CloseHandle.argtypes = [W.HANDLE]
        self.kernel.WaitForMultipleObjects.argtypes = [W.DWORD, C.POINTER(W.HANDLE), W.BOOL, W.DWORD]
        self.kernel.WaitForMultipleObjects.restype = W.DWORD

        checked(self.ole.CoInitializeEx(None, 0), "CoInitializeEx")
        self.enumerator: Optional[COM] = None
        try:
            pointer = C.c_void_p()
            checked(
                self.ole.CoCreateInstance(
                    C.byref(ENUMERATOR_CLSID),
                    None,
                    1,
                    C.byref(ENUMERATOR_IID),
                    C.byref(pointer),
                ),
                "CoCreateInstance(MMDeviceEnumerator)",
            )
            self.enumerator = COM(pointer)
            frequency = C.c_int64()
            if not self.kernel.QueryPerformanceFrequency(C.byref(frequency)):
                raise C.WinError(C.get_last_error())
            self.frequency = int(frequency.value)
        except BaseException:
            self.close()
            raise

    def now(self) -> int:
        value = C.c_int64()
        if not self.kernel.QueryPerformanceCounter(C.byref(value)):
            raise C.WinError(C.get_last_error())
        return int(value.value * 10_000_000 // self.frequency)

    def devices(self) -> List[Dict[str, Any]]:
        assert self.enumerator is not None and W is not None
        pointer = C.c_void_p()
        checked(
            self.enumerator.call(3, [C.c_int, W.DWORD, C.POINTER(C.c_void_p)], 1, 1, C.byref(pointer)),
            "EnumAudioEndpoints",
        )
        collection = COM(pointer)
        devices: List[Dict[str, Any]] = []
        try:
            count = W.UINT()
            checked(collection.call(3, [C.POINTER(W.UINT)], C.byref(count)), "GetCount")
            for i in range(count.value):
                pointer = C.c_void_p()
                checked(collection.call(4, [W.UINT, C.POINTER(C.c_void_p)], i, C.byref(pointer)), "Item")
                device = COM(pointer)
                try:
                    id_pointer = C.c_void_p()
                    checked(device.call(5, [C.POINTER(C.c_void_p)], C.byref(id_pointer)), "GetId")
                    try:
                        device_id = C.wstring_at(id_pointer)
                    finally:
                        self.ole.CoTaskMemFree(id_pointer)
                    name = device_id
                    store_pointer = C.c_void_p()
                    checked(device.call(4, [W.DWORD, C.POINTER(C.c_void_p)], 0, C.byref(store_pointer)), "OpenPropertyStore")
                    store = COM(store_pointer)
                    value = PROPVARIANT()
                    try:
                        checked(
                            store.call(5, [C.POINTER(PROPERTYKEY), C.POINTER(PROPVARIANT)], C.byref(FRIENDLY_NAME), C.byref(value)),
                            "GetValue",
                        )
                        if value.vt == 31 and value.data.pointer:
                            name = C.wstring_at(value.data.pointer)
                    finally:
                        self.ole.PropVariantClear(C.byref(value))
                        store.release()
                    devices.append({"index": i, "name": name, "id": device_id})
                finally:
                    device.release()
        finally:
            collection.release()
        return devices

    def close(self) -> None:
        if self.enumerator:
            self.enumerator.release()
            self.enumerator = None
        self.ole.CoUninitialize()


class Capture:
    def __init__(self, api: WindowsAudio, device_info: Dict[str, Any], label: str) -> None:
        assert api.enumerator is not None and W is not None
        self.api, self.info, self.label = api, device_info, label
        self.device: Optional[COM] = None
        self.client: Optional[COM] = None
        self.capture: Optional[COM] = None
        self.event: Any = None
        self.started = False
        self.start_call_before = 0
        self.start_call_after = 0
        self.previous_end: Optional[int] = None
        self.previous_qpc: Optional[int] = None
        self.stats: Dict[str, int] = {
            "packets": 0,
            "frames": 0,
            "silent_packets": 0,
            "discontinuities": 0,
            "discontinuities_after_first": 0,
            "timestamp_errors": 0,
            "unusable_timestamps": 0,
            "device_gap_events": 0,
            "nonincreasing_qpc_events": 0,
        }
        try:
            pointer = C.c_void_p()
            checked(
                api.enumerator.call(5, [W.LPCWSTR, C.POINTER(C.c_void_p)], device_info["id"], C.byref(pointer)),
                "GetDevice",
            )
            self.device = COM(pointer)
            pointer = C.c_void_p()
            checked(
                self.device.call(
                    3,
                    [C.POINTER(GUID), W.DWORD, C.c_void_p, C.POINTER(C.c_void_p)],
                    C.byref(AUDIOCLIENT_IID),
                    23,
                    None,
                    C.byref(pointer),
                ),
                f"Activate({label})",
            )
            self.client = COM(pointer)
            format_pointer = C.c_void_p()
            checked(self.client.call(8, [C.POINTER(C.c_void_p)], C.byref(format_pointer)), "GetMixFormat")
            try:
                fmt = C.cast(format_pointer, C.POINTER(WAVEFORMATEX)).contents
                self.format_bytes = C.string_at(format_pointer, 18 + fmt.extra_size)
                self.format: Dict[str, Any] = {
                    "format_tag": fmt.tag,
                    "channels": fmt.channels,
                    "sample_rate": fmt.sample_rate,
                    "bits_per_sample": fmt.bits,
                    "block_align": fmt.block_align,
                    "bytes_per_second": fmt.bytes_per_second,
                    "wave_format_hex": self.format_bytes.hex(),
                }
                if fmt.tag == 0xFFFE and fmt.extra_size >= 22:
                    self.format["subformat_guid"] = str(uuid.UUID(bytes_le=self.format_bytes[24:40]))
                    self.format["valid_bits"] = struct.unpack_from("<H", self.format_bytes, 18)[0]
                if not fmt.block_align or not fmt.sample_rate:
                    raise RuntimeError("Invalid endpoint audio format")
                checked(
                    self.client.call(
                        3,
                        [C.c_int, W.DWORD, C.c_int64, C.c_int64, C.c_void_p, C.c_void_p],
                        0,
                        0x00040000,
                        0,
                        0,
                        format_pointer,
                        None,
                    ),
                    f"Initialize({label})",
                )
            finally:
                api.ole.CoTaskMemFree(format_pointer)

            default_period, minimum_period = C.c_int64(), C.c_int64()
            checked(
                self.client.call(9, [C.POINTER(C.c_int64), C.POINTER(C.c_int64)], C.byref(default_period), C.byref(minimum_period)),
                "GetDevicePeriod",
            )
            buffer_frames, latency = W.UINT(), C.c_int64()
            checked(self.client.call(4, [C.POINTER(W.UINT)], C.byref(buffer_frames)), "GetBufferSize")
            checked(self.client.call(5, [C.POINTER(C.c_int64)], C.byref(latency)), "GetStreamLatency")
            self.format.update(
                default_period_100ns=default_period.value,
                minimum_period_100ns=minimum_period.value,
                buffer_frames=buffer_frames.value,
                driver_reported_stream_latency_100ns=latency.value,
            )
            self.event = api.kernel.CreateEventW(None, False, False, None)
            if not self.event:
                raise C.WinError(C.get_last_error())
            checked(self.client.call(13, [W.HANDLE], self.event), "SetEventHandle")
            pointer = C.c_void_p()
            checked(
                self.client.call(14, [C.POINTER(GUID), C.POINTER(C.c_void_p)], C.byref(CAPTURE_IID), C.byref(pointer)),
                "GetService",
            )
            self.capture = COM(pointer)
        except BaseException:
            self.close()
            raise

    def start(self) -> None:
        assert self.client is not None
        self.start_call_before = self.api.now()
        checked(self.client.call(10, []), f"Start({self.label})")
        self.start_call_after = self.api.now()
        self.started = True

    def drain(self, sink: "Sink") -> None:
        assert self.capture is not None and W is not None
        for _ in range(512):
            available = W.UINT()
            checked(self.capture.call(5, [C.POINTER(W.UINT)], C.byref(available)), "GetNextPacketSize")
            if not available.value:
                return
            pointer, frames, flags = C.c_void_p(), W.UINT(), W.DWORD()
            position, qpc = C.c_uint64(), C.c_uint64()
            checked(
                self.capture.call(
                    3,
                    [
                        C.POINTER(C.c_void_p),
                        C.POINTER(W.UINT),
                        C.POINTER(W.DWORD),
                        C.POINTER(C.c_uint64),
                        C.POINTER(C.c_uint64),
                    ],
                    C.byref(pointer),
                    C.byref(frames),
                    C.byref(flags),
                    C.byref(position),
                    C.byref(qpc),
                ),
                "GetBuffer",
            )
            arrival = self.api.now()
            if not frames.value:
                return
            try:
                byte_count = frames.value * self.format["block_align"]
                if flags.value & 2:
                    silence = b"\x80" if self.format["bits_per_sample"] == 8 else b"\0"
                    audio = silence * byte_count
                elif pointer:
                    audio = C.string_at(pointer, byte_count)
                else:
                    raise RuntimeError("Non-silent packet has a NULL data pointer")
            finally:
                checked(self.capture.call(4, [W.UINT], frames.value), "ReleaseBuffer")

            usable = not (flags.value & 4) and qpc.value > 0
            gap: Any = "" if self.previous_end is None else position.value - self.previous_end
            row = [
                self.stats["packets"],
                self.stats["frames"],
                frames.value,
                position.value,
                qpc.value,
                arrival,
                flags.value,
                int(bool(flags.value & 2)),
                int(bool(flags.value & 1)),
                int(bool(flags.value & 4)),
                int(usable),
                gap,
            ]
            sink.put(self.label, row, audio)
            self.stats["silent_packets"] += int(bool(flags.value & 2))
            self.stats["discontinuities"] += int(bool(flags.value & 1))
            self.stats["discontinuities_after_first"] += int(bool(flags.value & 1) and self.stats["packets"] > 0)
            self.stats["timestamp_errors"] += int(bool(flags.value & 4))
            self.stats["unusable_timestamps"] += int(not usable)
            self.stats["device_gap_events"] += int(gap != "" and gap != 0)
            if usable:
                if self.previous_qpc is not None and qpc.value <= self.previous_qpc:
                    self.stats["nonincreasing_qpc_events"] += 1
                self.previous_qpc = qpc.value
            self.previous_end = position.value + frames.value
            self.stats["frames"] += frames.value
            self.stats["packets"] += 1

    def stop(self) -> None:
        if self.started and self.client is not None:
            checked(self.client.call(11, []), f"Stop({self.label})")
            self.started = False

    def close(self) -> None:
        if self.started:
            with contextlib.suppress(Exception):
                self.stop()
        for item in (self.capture, self.client, self.device):
            if item:
                item.release()
        self.capture = self.client = self.device = None
        if self.event:
            self.api.kernel.CloseHandle(self.event)
            self.event = None


class NativeWave:
    """RIFF writer preserving the endpoint's complete WAVEFORMATEX structure."""

    def __init__(self, path: Path, fmt: bytes, align: int) -> None:
        self.file = open(path, "w+b", buffering=1024 * 1024)
        self.align, self.size = align, 0
        self.file.write(b"RIFF\0\0\0\0WAVEfmt " + struct.pack("<I", len(fmt)) + fmt)
        if len(fmt) & 1:
            self.file.write(b"\0")
        self.file.write(b"fact\x04\0\0\0")
        self.fact_offset = self.file.tell()
        self.file.write(b"\0" * 4 + b"data")
        self.data_size_offset = self.file.tell()
        self.file.write(b"\0" * 4)

    def write(self, audio: bytes) -> None:
        if self.size + len(audio) + self.data_size_offset + 8 >= 0xFFFFFFFF:
            raise RuntimeError("WAV is approaching the RIFF 4GB limit; use shorter recordings")
        self.file.write(audio)
        self.size += len(audio)

    def close(self) -> None:
        if self.file.closed:
            return
        try:
            if self.size & 1:
                self.file.write(b"\0")
            end = self.file.tell()
            self.file.seek(4)
            self.file.write(struct.pack("<I", end - 8))
            self.file.seek(self.fact_offset)
            self.file.write(struct.pack("<I", self.size // self.align))
            self.file.seek(self.data_size_offset)
            self.file.write(struct.pack("<I", self.size))
        finally:
            self.file.close()


class Sink:
    def __init__(self, folder: Path, captures: List[Capture], on_packet: Optional[Callable[[str, List[Any], bytes], None]] = None) -> None:
        self.items: queue.Queue[Any] = queue.Queue(maxsize=4096)
        self.error: Optional[BaseException] = None
        self.on_packet = on_packet
        self.files: Dict[str, Any] = {}
        self.stack = contextlib.ExitStack()
        try:
            for capture in captures:
                wav = NativeWave(folder / f"{capture.label}.wav", capture.format_bytes, capture.format["block_align"])
                self.stack.callback(wav.close)
                csv_file = self.stack.enter_context(
                    open(folder / f"{capture.label}_packets.csv", "w", encoding="utf-8", newline="", buffering=1024 * 1024)
                )
                writer = csv.writer(csv_file)
                writer.writerow(FIELDS)
                self.files[capture.label] = (wav, writer)
            self.thread = threading.Thread(target=self._write, name="latency-disk-writer", daemon=True)
            self.thread.start()
        except BaseException:
            self.stack.close()
            raise

    def _write(self) -> None:
        try:
            while True:
                item = self.items.get()
                if item is None:
                    return
                label, row, audio = item
                wav, writer = self.files[label]
                wav.write(audio)
                writer.writerow(row)
        except BaseException as exc:
            self.error = exc

    def put(self, label: str, row: List[Any], audio: bytes) -> None:
        if self.error:
            raise RuntimeError(f"Disk writer failed: {self.error}")
        try:
            self.items.put_nowait((label, row, audio))
        except queue.Full:
            raise RuntimeError("Disk writer queue full; recording stopped instead of dropping data")
        if self.on_packet:
            self.on_packet(label, row, audio)

    def close(self) -> None:
        while self.thread.is_alive():
            try:
                self.items.put(None, timeout=0.1)
                break
            except queue.Full:
                pass
        self.thread.join()
        try:
            self.stack.close()
        finally:
            if self.error:
                raise RuntimeError(f"Disk writer failed: {self.error}")


def choose(
    devices: List[Dict[str, Any]],
    value: Optional[str],
    label: str,
    suggested: Optional[Dict[str, Any]] = None,
) -> Dict[str, Any]:
    if value is not None:
        exact = [d for d in devices if d["id"] == value]
        matches = exact or (
            [d for d in devices if d["index"] == int(value)]
            if str(value).isdigit()
            else [d for d in devices if str(value).casefold() in d["name"].casefold()]
        )
        if len(matches) != 1:
            raise ValueError(f"{label}: selector {value!r} matched {len(matches)} devices")
        return matches[0]
    if suggested is not None:
        return suggested
    raise ValueError(f"{label}: device selector is required")


def list_capture_devices() -> List[Dict[str, Any]]:
    if not is_capture_supported():
        return []
    api = WindowsAudio()
    try:
        return api.devices()
    finally:
        api.close()


def _save_json(path: Path, value: Any) -> None:
    temporary = path.with_suffix(".json.tmp")
    temporary.write_text(json.dumps(value, ensure_ascii=False, indent=2), encoding="utf-8")
    temporary.replace(path)


def peak_db(audio: bytes, fmt: Dict[str, Any]) -> float:
    """Downsampled peak meter for live VU display only; never alters saved audio."""
    if not audio:
        return -90.0
    try:
        tag, bits = int(fmt["format_tag"]), int(fmt["bits_per_sample"])
        floating = tag == 3 or str(fmt.get("subformat_guid", "")).startswith("00000003-")
        if floating and bits in (32, 64):
            values = array.array("f" if bits == 32 else "d", audio)
            peak = max((abs(x) for x in values[::8] if math.isfinite(x)), default=0.0)
        elif bits in (16, 32):
            values = array.array("h" if bits == 16 else "i", audio)
            peak = max((abs(x) for x in values[::8]), default=0.0) / float(2 ** (bits - 1))
        elif bits == 8:
            peak = max((abs(x - 128) for x in audio[::8]), default=0.0) / 128.0
        elif bits == 24:
            peak = max(
                (abs(int.from_bytes(audio[i : i + 3], "little", signed=True)) for i in range(0, len(audio) - 2, 24)),
                default=0.0,
            ) / 8388608.0
        else:
            return -90.0
        return round(max(-90.0, min(0.0, 20.0 * math.log10(max(float(peak), 1e-9)))), 1)
    except (ValueError, OverflowError):
        return -90.0


def run(
    args: Any,
    stop_event: Optional[threading.Event] = None,
    observer: Optional[Callable[[str, Dict[str, Any]], None]] = None,
) -> int:
    def report(event: str, payload: Dict[str, Any]) -> None:
        if observer:
            observer(event, payload)

    if not is_capture_supported() or W is None:
        raise RuntimeError("Windows WASAPI dual-endpoint capture requires Windows")

    api = WindowsAudio()
    captures: List[Capture] = []
    try:
        devices = api.devices()
        if getattr(args, "json_devices", False):
            print(json.dumps(devices, ensure_ascii=False, indent=2))
            return 0
        if getattr(args, "list", False):
            return 0
        if len(devices) < 2 and not getattr(args, "self_check", False):
            raise RuntimeError("Need at least two active capture endpoints (physical mic + virtual VC mic)")
        if not devices:
            raise RuntimeError("No active capture endpoints found")

        virtual = [
            d
            for d in devices
            if any(tok in d["name"].casefold() for tok in ("virtual", "voicemod", "vb-audio", "cable", "baomiao", "暴喵"))
        ]
        physical = choose(devices, getattr(args, "input", None), "INPUT = physical microphone")
        output = (
            physical
            if getattr(args, "self_check", False)
            else choose(
                devices,
                getattr(args, "output", None),
                "OUTPUT = virtual voice-changer microphone",
                virtual[0] if len(virtual) == 1 else None,
            )
        )
        if physical["id"] == output["id"] and not getattr(args, "self_check", False):
            raise ValueError("Input and output endpoints must be distinct")

        for info, label in ((physical, "input"), (output, "output")):
            captures.append(Capture(api, info, label))

        base = Path(args.out).expanduser().resolve()
        base.mkdir(parents=True, exist_ok=True)
        suffix = "_selfcheck" if getattr(args, "self_check", False) else ""
        folder = base / (datetime.now().strftime("%Y%m%d_%H%M%S_%f") + suffix)
        folder.mkdir()

        manifest: Dict[str, Any] = {
            "schema_version": 1,
            "status": "initializing",
            "created_local": datetime.now().astimezone().isoformat(),
            "python": sys.version,
            "platform": sys.platform,
            "mode": "same_endpoint_self_check" if getattr(args, "self_check", False) else "dual_endpoint",
            "requested_seconds": float(args.seconds),
            "label": str(getattr(args, "label", "") or ""),
            "qpc_frequency_hz": api.frequency,
            "clock_unit": "100ns since QPC origin (not Unix/UTC time)",
            "timestamp_formula_seconds": "endpoint_qpc_100ns / 1e7 + offset_in_packet_frames / sample_rate",
            "notes": [
                "WAVs start independently; use CSV QPC timestamps to align.",
                "No silence is inserted for gaps. CSV maps every WAV packet to device time.",
                "Endpoint timestamps depend on driver correctness; no absolute accuracy is guaranteed.",
                "api_return_qpc is observer read time, not the endpoint sample time.",
                "Driver-reported stream latency is metadata metadata only.",
            ],
            "streams": {c.label: {"device": c.info, "format": c.format} for c in captures},
        }
        path = folder / "session.json"
        _save_json(path, manifest)
        report("prepared", {"folder": str(folder), "manifest": manifest})

        sink = Sink(
            folder,
            captures,
            on_packet=lambda label, row, audio: report("packet", {"label": label, "row": row, "audio": audio}),
        )
        error: Optional[str] = None
        interrupted = False
        start = time.monotonic()
        try:
            for capture in captures:
                capture.start()
                manifest["streams"][capture.label]["start_call_qpc_100ns"] = [
                    capture.start_call_before,
                    capture.start_call_after,
                ]
            manifest["status"] = "recording"
            _save_json(path, manifest)
            report("started", {"folder": str(folder)})
            start = time.monotonic()
            deadline = start + float(args.seconds)
            handles = (W.HANDLE * len(captures))(*(c.event for c in captures))
            while time.monotonic() < deadline and not (stop_event and stop_event.is_set()):
                res = api.kernel.WaitForMultipleObjects(len(captures), handles, False, 50)
                if res == 0xFFFFFFFF:
                    raise C.WinError(C.get_last_error())
                for capture in captures:
                    capture.drain(sink)
                if sink.error:
                    raise RuntimeError(f"Disk writer failed: {sink.error}")
            interrupted = bool(stop_event and stop_event.is_set())
        except KeyboardInterrupt:
            interrupted = True
        except Exception as exc:
            error = str(exc)
        finally:
            for capture in captures:
                try:
                    if capture.started:
                        capture.stop()
                        capture.drain(sink)
                except Exception as exc:
                    error = error or f"Final drain: {exc}"
            try:
                sink.close()
            except Exception as exc:
                error = error or str(exc)
            manifest["elapsed_wall_seconds"] = time.monotonic() - start
            manifest["status"] = "failed" if error else "stopped_by_user" if interrupted else "complete"
            manifest["error"] = error
            for capture in captures:
                manifest["streams"][capture.label]["statistics"] = capture.stats
                if not capture.stats["packets"]:
                    manifest["status"] = "failed"
                    manifest["error"] = manifest["error"] or f"{capture.label}: no audio packets received"
            _save_json(path, manifest)
        report("finished", {"folder": str(folder), "manifest": manifest})
        return 1 if manifest["error"] else 0
    finally:
        for capture in reversed(captures):
            capture.close()
        api.close()
