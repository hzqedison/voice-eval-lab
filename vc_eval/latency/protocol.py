"""Versioned latency protocol, machine metadata, and portable result exports."""

from __future__ import annotations

import csv
import ctypes
import hashlib
import html
import io
import json
import os
import platform
import uuid
from datetime import datetime
from pathlib import Path
from typing import Any, Dict, List, Optional

from vc_eval import __version__

APP_VERSION = __version__
ANALYZER_VERSION = "2.0.2"
PROTOCOL_ID = "VEL-MIC-60-v1"
COMPAT_PROTOCOL_IDS = frozenset({"VEL-MIC-60-v1", "BM-MIC-60-v1"})

PHRASES = [
    (3, "今天的天气很好"),
    (7, "请帮我打开窗户"),
    (12, "我正在测试声音"),
    (16, "桌上放着一本书"),
    (22, "明天一起去公园"),
    (27, "这杯水有一点凉"),
    (33, "小猫躲在椅子下面"),
    (38, "现在开始下一句话"),
    (44, "远处传来了脚步声"),
    (50, "最后一次确认声音"),
]

PROTOCOL: Dict[str, Any] = {
    "id": PROTOCOL_ID,
    "seconds": 60,
    "initial_silence_seconds": 3,
    "phrases": [{"at": t, "text": text} for t, text in PHRASES],
    "instructions": (
        "先静音 3 秒，按提示正常朗读，每句在 2.5 秒内说完，其余时间保持安静；"
        "关闭耳返；同一音色和参数至少测试 3 次。"
    ),
}

VALID_STATUSES: Dict[str, str] = {
    "estimated": "QPC 起音估计（未校准）",
    "approximate": "近似估计（采集时刻对齐）",
    "insufficient": "无有效结果",
    "unstable": "结果不稳定",
    "error": "分析失败",
}


def result_label(result: Dict[str, Any], fallback: str = "") -> str:
    if result.get("status") == "approximate":
        method = str(result.get("method") or "")
        if method.startswith("corrected_qpc_"):
            return "近似估计（端点时钟校正）"
        if method == "dual_wav_envelope_xcorr":
            return "近似估计（双轨包络估计）"
    return VALID_STATUSES.get(str(result.get("status") or ""), fallback)


def protocol_text() -> str:
    lines = [
        "Voice Eval Lab · 端到端语音延迟标准测试文案",
        f"协议：{PROTOCOL_ID}",
        "时长：60 秒",
        "",
        "测试前：选择相同的真实麦克风，开启变声并固定音色和参数，关闭耳返。等待音色加载稳定后开始。",
        "填写主机标签、软件版本、音色与参数；同一轮对比填写相同批次。",
        "保持安静环境、正常音量、相近语速和固定嘴到麦克风距离。不要播放音乐或敲击键盘。",
        "0～3 秒：保持安静。下列时刻开始朗读，每句话在 2.5 秒内读完，其他时间保持安静。",
        "",
    ]
    lines += [f"{t:02d} 秒　{text}" for t, text in PHRASES]
    lines += [
        "",
        "最后一句读完后保持安静，到 60 秒自动结束。不要提前停止。",
        "每台主机、每个音色和参数组合至少完成 3 次，保留全部记录，勿只挑最快一次。",
        "跨设备对比时使用相同工具与协议版本，保持软件版本、音色参数、耳返状态和测试内容一致。",
        "结果类型和算法必须分别比较；近似估计含未校准采集偏差，不能用于宣称毫秒级绝对准确度。",
        "界面只能提示文案，无法证明是否按时朗读，报告会明确标为人工执行未验证。",
    ]
    return "\n".join(lines) + "\n"


def protocol_html() -> str:
    return (
        '<!doctype html><html lang="zh-CN"><meta charset="utf-8">'
        '<meta name="viewport" content="width=device-width, initial-scale=1">'
        "<title>标准测试文案</title>"
        '<style>body{max-width:850px;margin:32px auto;padding:0 20px;'
        'font:16px/1.8 "Microsoft YaHei",sans-serif;color:#23322b}'
        "pre{white-space:pre-wrap;font:inherit}button{padding:10px 16px}"
        "@media print{button{display:none}}</style>"
        '<button onclick="window.print()">打印 / 保存 PDF</button><pre>'
        + html.escape(protocol_text())
        + "</pre></html>"
    )


def system_info() -> Dict[str, Any]:
    info: Dict[str, Any] = {
        "os": platform.platform(),
        "architecture": platform.machine(),
        "cpu": platform.processor(),
        "logical_processors": os.cpu_count(),
    }
    if platform.system() == "Windows":
        try:
            import winreg

            with winreg.OpenKey(
                winreg.HKEY_LOCAL_MACHINE,
                r"HARDWARE\DESCRIPTION\System\CentralProcessor\0",
            ) as key:
                info["cpu"] = str(winreg.QueryValueEx(key, "ProcessorNameString")[0]).strip()
        except OSError:
            pass
        try:
            class _MemoryStatusEx(ctypes.Structure):
                _fields_ = [
                    ("length", ctypes.c_ulong),
                    ("load", ctypes.c_ulong),
                ] + [
                    (n, ctypes.c_ulonglong)
                    for n in ("total", "avail", "page", "avail_page", "virtual", "avail_virtual", "extended")
                ]

            memory = _MemoryStatusEx()
            memory.length = ctypes.sizeof(memory)
            if ctypes.windll.kernel32.GlobalMemoryStatusEx(ctypes.byref(memory)):
                info["memory_gib"] = round(memory.total / (2 ** 30), 1)
        except Exception:
            pass
    return info


def load_settings(path: Path) -> Dict[str, str]:
    try:
        settings = json.loads(path.read_text(encoding="utf-8"))
        if not isinstance(settings, dict):
            settings = {}
    except (OSError, ValueError):
        settings = {}
    if not settings.get("computer"):
        settings["computer"] = "PC-" + uuid.uuid4().hex[:6].upper()
    return {
        key: str(settings.get(key, "")).strip()[:160]
        for key in ("computer", "software_version", "voice_settings", "batch")
    }


def save_settings(path: Path, payload: Dict[str, Any]) -> Dict[str, str]:
    current = load_settings(path)
    for key in ("computer", "software_version", "voice_settings", "batch"):
        if key in payload and payload[key] is not None:
            current[key] = str(payload[key]).strip()[:160]
    if not current.get("computer"):
        current["computer"] = "PC-" + uuid.uuid4().hex[:6].upper()
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(".json.tmp")
    tmp.write_text(json.dumps(current, ensure_ascii=False, indent=2), encoding="utf-8")
    tmp.replace(path)
    return current


def context(settings: Dict[str, Any]) -> Dict[str, Any]:
    return {
        "app_version": APP_VERSION,
        "protocol_id": PROTOCOL_ID,
        "condition": {
            key: str(settings.get(key, "")).strip()[:160]
            for key in ("computer", "software_version", "voice_settings", "batch")
        },
        "machine": system_info(),
        "protocol": PROTOCOL,
        "protocol_execution": "manual_guided_unverified",
    }


def attach(folder: Path, test_context: Dict[str, Any]) -> None:
    path = folder / "session.json"
    manifest = json.loads(path.read_text(encoding="utf-8"))
    manifest["test_context"] = test_context
    temporary = path.with_suffix(".json.tmp")
    temporary.write_text(json.dumps(manifest, ensure_ascii=False, indent=2), encoding="utf-8")
    temporary.replace(path)


def safe_cell(value: Any) -> str:
    text = str(value if value is not None else "")
    return "'" + text if text.lstrip().startswith(("=", "+", "-", "@")) else text


def file_sha256(path: Path) -> str:
    with path.open("rb") as handle:
        if hasattr(hashlib, "file_digest"):
            return hashlib.file_digest(handle, "sha256").hexdigest()
        h = hashlib.sha256()
        for chunk in iter(lambda: handle.read(65536), b""):
            h.update(chunk)
        return h.hexdigest()


def csv_bytes(items: List[Dict[str, Any]]) -> bytes:
    handle = io.StringIO(newline="")
    writer = csv.writer(handle)
    writer.writerow([
        "记录ID", "时间", "主机标签", "批次", "软件版本", "音色与参数", "协议版本",
        "工具版本", "分析版本", "采集状态", "结果类型", "方法", "延迟估计_ms", "包络相关系数",
        "匹配起点数", "匹配覆盖率", "已匹配起点P95_ms", "标准流程状态", "输入设备", "输出设备", "原因或限制",
    ])
    for item in items:
        result = item.get("analysis") or {}
        ctx = result.get("test_context") or item.get("test_context") or {}
        cond = ctx.get("condition", {})
        writer.writerow([
            safe_cell(x)
            for x in [
                item["id"],
                item.get("created", ""),
                cond.get("computer"),
                cond.get("batch"),
                cond.get("software_version"),
                cond.get("voice_settings"),
                ctx.get("protocol_id", "历史记录 / 未记录"),
                ctx.get("app_version"),
                result.get("analyzer_version"),
                item.get("status"),
                result_label(result, "尚未分析"),
                result.get("method"),
                result.get("latency_ms", result.get("median_ms")),
                result.get("envelope", {}).get("correlation"),
                result.get("matched_events"),
                result.get("coverage"),
                result.get("p95_ms"),
                result.get("protocol_check", {}).get("message", "历史记录 / 未记录"),
                item.get("input"),
                item.get("output"),
                f"{result.get('message', '')} {result.get('limitations', '')}".strip(),
            ]
        ])
    return ("\ufeff" + handle.getvalue()).encode("utf-8")


def write_reports(folder: Path, result: Dict[str, Any]) -> None:
    try:
        manifest = json.loads((folder / "session.json").read_text(encoding="utf-8"))
        if not isinstance(manifest, dict):
            manifest = {}
    except (OSError, ValueError):
        manifest = {}

    ctx = manifest.get("test_context", {})
    result["test_context"] = ctx
    result["generated_local"] = datetime.now().astimezone().isoformat()
    result["source_sha256"] = {}
    for name in ("input.wav", "output.wav", "input_packets.csv", "output_packets.csv", "session.json"):
        p = folder / name
        if p.is_file():
            result["source_sha256"][name] = file_sha256(p)

    streams = manifest.get("streams", {})
    item = {
        "id": folder.name,
        "created": manifest.get("created_local"),
        "status": manifest.get("status"),
        "analysis": result,
        "input": streams.get("input", {}).get("device", {}).get("name", ""),
        "output": streams.get("output", {}).get("device", {}).get("name", ""),
    }
    (folder / "result.csv").write_bytes(csv_bytes([item]))

    e = lambda text: html.escape(str(text if text is not None else "未记录"))
    condition, machine = ctx.get("condition", {}), ctx.get("machine", {})
    if result.get("status") == "approximate" and result.get("latency_ms") is not None:
        number = f"约 {round(float(result['latency_ms']))} ms"
    elif result.get("status") == "estimated" and result.get("median_ms") is not None:
        number = f"{float(result['median_ms']):.1f} ms"
    else:
        number = "—"

    fields = [
        ("结果类型", result_label(result, str(result.get("status") or ""))),
        ("记录时间", manifest.get("created_local")),
        ("主机标签", condition.get("computer")),
        ("批次", condition.get("batch")),
        ("软件版本", condition.get("software_version")),
        ("音色与参数", condition.get("voice_settings")),
        (
            "协议 / 工具 / 分析版本",
            f"{ctx.get('protocol_id', '历史记录')} / {ctx.get('app_version', '未记录')} / {result.get('analyzer_version')}",
        ),
        ("标准流程", result.get("protocol_check", {}).get("message", "未记录")),
        ("系统", machine.get("os")),
        ("CPU / 内存", f"{machine.get('cpu', '未记录')} / {machine.get('memory_gib', '未记录')} GiB"),
        ("输入设备", item["input"]),
        ("输出设备", item["output"]),
    ]
    for label in ("input", "output"):
        fmt = streams.get(label, {}).get("format", {})
        fields.append((
            "输入格式" if label == "input" else "输出格式",
            f"{fmt.get('sample_rate')} Hz / {fmt.get('channels')} 声道 / {fmt.get('bits_per_sample')} bit",
        ))
    prompt_check = result.get("prompt_window_check")
    if prompt_check:
        fields.append(("通过核对的提示时段", f"{prompt_check['matched']} / {prompt_check['total']}"))
    if result.get("matched_events") is not None:
        fields.append(("匹配起点数 / 覆盖率", f"{result['matched_events']} / {result['coverage']}"))
    fields += [
        ("算法", result.get("method")),
        ("包络互相关", result.get("envelope", {}).get("correlation", "不适用")),
    ]

    rows = "".join(f"<tr><th>{e(k)}</th><td>{e(v)}</td></tr>" for k, v in fields)
    event_rows = "".join(
        f"<tr><td>{i + 1}</td><td>{e(v.get('delay_ms'))}</td></tr>"
        for i, v in enumerate(result.get("events", []))
    )
    if prompt_check and prompt_check.get("confirmed"):
        event_rows = "".join(
            f"<tr><td>{v['prompt_seconds']} 秒</td><td>{v['lag_ms']}</td></tr>"
            for v in prompt_check.get("trials", [])
            if v.get("accepted")
        )
        evidence = (
            "<h2>逐句核对</h2><table><tr><th>提示时间</th><th>延迟 ms</th></tr>"
            + event_rows
            + "</table>"
        )
    elif event_rows:
        evidence = (
            "<h2>已匹配起点差值（ms）</h2><p>P95 如有，仅针对这些匹配起点。</p>"
            "<table><tr><th>序号</th><th>差值 ms</th></tr>"
            + event_rows
            + "</table>"
        )
    else:
        evidence = ""

    checksums = "\n".join(f"{digest}  {name}" for name, digest in result["source_sha256"].items())
    document = f"""<!doctype html><html lang="zh-CN"><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1"><title>延迟测试报告 {e(folder.name)}</title>
<style>body{{font:15px/1.7 "Microsoft YaHei",sans-serif;color:#18181b;max-width:960px;margin:36px auto;padding:0 20px}}h1{{font-size:26px}}h2{{font-size:18px;margin-top:28px}}table{{border-collapse:collapse;width:100%;font-size:13px}}th,td{{text-align:left;padding:9px;border-bottom:1px solid #e2e8f0;overflow-wrap:anywhere}}th{{width:29%;font-weight:500}}p{{max-width:75ch}}.result{{font-size:22px;font-weight:700}}pre{{white-space:pre-wrap;overflow-wrap:anywhere;font-size:11px}}button{{padding:8px 15px}}@media print{{button{{display:none}}body{{margin:0}}}}</style>
<h1>Voice Eval Lab · 端到端语音延迟报告</h1><p>{e(folder.name)}</p><p class="result">{e(number)} · {e(result_label(result, '无有效结果'))}</p>
<p>{e(result.get('message'))}</p><p>{e(result.get('limitations'))}</p>
<button onclick="window.print()">打印 / 保存为 PDF</button><h2>测试条件与结果</h2><table>{rows}</table>
<h2>解释与比较条件</h2><p>采样窗口或显示小数位不代表绝对准确度。近似结果包含未校准的采集缓冲偏差。仅比较协议、算法、结果类型、音色和参数一致的记录；同一配置建议至少测 3 次，并保留各次报告。人工朗读是否按提示执行未经自动验证。</p>
{evidence}
<h2>原始文件 SHA-256</h2><pre>{e(checksums)}</pre><p>本报告可离线打开；使用上方按钮保存 PDF。数据仅保存在本机。</p></html>"""
    (folder / "report.html").write_text(document, encoding="utf-8")
    if ctx.get("protocol_id") in COMPAT_PROTOCOL_IDS:
        (folder / "protocol.txt").write_text(protocol_text(), encoding="utf-8-sig")
