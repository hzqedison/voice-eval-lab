"""AI Aurora acoustic-wave fast (~0.15s) splash screen shown while PyTorch/CUDA initializes.

Uses Python standard-library tkinter only (zero torch/PySide6 imports) so the window appears
almost instantaneously on app launch, while reading real initialization milestones pushed
by gui_app.py via a lightweight JSON state file.
"""

from __future__ import annotations

import json
import locale
import math
import os
import sys
import time
from pathlib import Path
from typing import Dict, List, Optional, Tuple


SPLASH_COPY: Dict[str, Dict[str, object]] = {
    "zh": {
        "subtitle": "AI 变声声学评测实验室",
        "stages": [
            ("checking_env", "环境缓存", "正在校验本地模型缓存与配置..."),
            ("loading_torch", "PyTorch 引擎", "正在唤醒 PyTorch / CUDA 声学推理内核..."),
            ("building_ui", "桌面工作台", "正在构建可视化声学评测工作台..."),
            ("ready", "准备就绪", "一切就绪，正在进入工作台..."),
        ],
    },
    "en": {
        "subtitle": "AI Voice Conversion Acoustic Lab",
        "stages": [
            ("checking_env", "Cache", "Checking local model cache & config..."),
            ("loading_torch", "PyTorch", "Initializing PyTorch / CUDA inference runtime..."),
            ("building_ui", "Workspace", "Building desktop acoustic workstation..."),
            ("ready", "Ready", "Ready — opening workstation..."),
        ],
    },
    "ja": {
        "subtitle": "AI ボイスチェンジャー音響評価ラボ",
        "stages": [
            ("checking_env", "キャッシュ", "ローカルモデルキャッシュと設定を確認中..."),
            ("loading_torch", "PyTorch", "PyTorch / CUDA 音響推論エンジンを初期化中..."),
            ("building_ui", "UI 構築", "デスクトップ評価ワークベンチを構築中..."),
            ("ready", "準備完了", "準備完了 — ワークベンチを開いています..."),
        ],
    },
    "ko": {
        "subtitle": "AI 음성변조 음향 평가 연구실",
        "stages": [
            ("checking_env", "캐시", "로컬 모델 캐시 및 설정 확인 중..."),
            ("loading_torch", "PyTorch", "PyTorch / CUDA 음향 추론 엔진 초기화 중..."),
            ("building_ui", "워크스페이스", "데스크톱 평가 워크벤치 구성 중..."),
            ("ready", "준비 완료", "준비 완료 — 워크스페이스를 여는 중..."),
        ],
    },
}


def detect_splash_language(prefs_path: Optional[Path] = None, explicit_lang: str = "") -> str:
    """Resolve splash UI language quickly without importing heavy modules."""
    cand = (explicit_lang or "").strip().lower()
    if cand in SPLASH_COPY:
        return cand
    if prefs_path is not None and prefs_path.is_file():
        try:
            data = json.loads(prefs_path.read_text(encoding="utf-8"))
            pref = str(data.get("ui_language", "")).strip().lower()
            if pref in SPLASH_COPY:
                return pref
        except Exception:
            pass
    try:
        loc = (locale.getlocale()[0] or os.environ.get("LANG") or "").lower()
    except Exception:
        loc = ""
    if loc.startswith("zh") or "chinese" in loc:
        return "zh"
    if loc.startswith("ja") or "japanese" in loc:
        return "ja"
    if loc.startswith("ko") or "korean" in loc:
        return "ko"
    return "en"


def build_splash_stage_spec(lang: str) -> Dict[str, object]:
    """Return localized splash copy & ordered 4-stage milestone descriptors."""
    code = lang if lang in SPLASH_COPY else "en"
    return SPLASH_COPY[code]


def write_splash_state(state_path: Path, pct: int, stage: str, close: bool = False) -> None:
    """Atomically write current startup milestone for the child splash process."""
    try:
        state_path.parent.mkdir(parents=True, exist_ok=True)
        payload = {
            "pct": max(0, min(100, int(pct))),
            "stage": str(stage or "checking_env"),
            "close": bool(close),
            "ts": time.time(),
        }
        tmp = state_path.with_suffix(".tmp")
        tmp.write_text(json.dumps(payload, ensure_ascii=False), encoding="utf-8")
        os.replace(tmp, state_path)
    except Exception:
        pass


def read_splash_state(state_path: Optional[Path]) -> Optional[Dict[str, object]]:
    """Read latest startup milestone written by gui_app.py (tolerates concurrent writes)."""
    if state_path is None or not state_path.is_file():
        return None
    try:
        return json.loads(state_path.read_text(encoding="utf-8"))
    except Exception:
        return None


def _lerp_color(c1: Tuple[int, int, int], c2: Tuple[int, int, int], t: float) -> str:
    t = max(0.0, min(1.0, t))
    r = int(round(c1[0] + (c2[0] - c1[0]) * t))
    g = int(round(c1[1] + (c2[1] - c1[1]) * t))
    b = int(round(c1[2] + (c2[2] - c1[2]) * t))
    return f"#{r:02x}{g:02x}{b:02x}"


def _aurora_color(t: float, done: bool = False) -> str:
    if done:
        return _lerp_color((19, 115, 51), (52, 168, 83), t)
    if t < 0.5:
        return _lerp_color((26, 115, 232), (99, 102, 241), t * 2.0)
    return _lerp_color((99, 102, 241), (0, 172, 193), (t - 0.5) * 2.0)


def _parse_cli_args(argv: List[str]) -> Tuple[Optional[Path], str, str]:
    state_path: Optional[Path] = None
    lang = ""
    version = ""
    i = 0
    while i < len(argv):
        a = argv[i]
        if a == "--state" and i + 1 < len(argv):
            state_path = Path(argv[i + 1])
            i += 2
        elif a == "--lang" and i + 1 < len(argv):
            lang = argv[i + 1]
            i += 2
        elif a == "--version" and i + 1 < len(argv):
            version = argv[i + 1]
            i += 2
        else:
            i += 1
    return state_path, lang, version


def main() -> None:
    try:
        import tkinter as tk
    except Exception:
        return

    state_path, explicit_lang, version = _parse_cli_args(sys.argv[1:])
    prefs_guess = Path.cwd() / "results" / ".user_prefs.json"
    lang = detect_splash_language(prefs_path=prefs_guess, explicit_lang=explicit_lang)
    spec = build_splash_stage_spec(lang)
    stages: List[Tuple[str, str, str]] = list(spec["stages"])  # type: ignore[arg-type]
    stage_idx_map = {k: idx for idx, (k, _, _) in enumerate(stages)}
    stage_msg_map = {k: msg for k, _, msg in stages}

    # Soft ceilings so the bar continues gliding smoothly while PyTorch/CUDA imports
    stage_ceilings = {
        "checking_env": 26.0,
        "loading_torch": 62.0,
        "building_ui": 93.0,
        "ready": 100.0,
    }

    root = tk.Tk()
    root.overrideredirect(True)
    root.attributes("-topmost", True)
    w, h = 480, 248
    sw = root.winfo_screenwidth()
    sh = root.winfo_screenheight()
    root.geometry(f"{w}x{h}+{(sw - w) // 2}+{(sh - h) // 2}")
    root.configure(bg="#DADCE0")

    canvas = tk.Canvas(root, width=w, height=h, bg="#FFFFFF", highlightthickness=1, highlightbackground="#DADCE0")
    canvas.pack(fill="both", expand=True)

    # Top Aurora accent gradient stripe (4px)
    stripe_segs = 24
    seg_w = w / stripe_segs
    for i_s in range(stripe_segs):
        col = _aurora_color(i_s / max(1, stripe_segs - 1))
        canvas.create_rectangle(i_s * seg_w, 0, (i_s + 1) * seg_w + 1, 4, fill=col, outline="")

    # Header: Brand dot, Title, Version pill & Subtitle
    font_family = "Microsoft YaHei UI" if sys.platform == "win32" else "Helvetica"
    canvas.create_oval(22, 22, 34, 34, fill="#1A73E8", outline="")
    canvas.create_text(42, 28, text="Voice Eval Lab", anchor="w", font=(font_family, 14, "bold"), fill="#202124")
    if version:
        ver_txt = f"v{version}" if not version.startswith("v") else version
        canvas.create_rectangle(w - 86, 18, w - 22, 38, fill="#E8F0FE", outline="#D2E3FC")
        canvas.create_text(w - 54, 28, text=ver_txt, anchor="center", font=(font_family, 8, "bold"), fill="#1967D2")
    canvas.create_text(42, 49, text=str(spec["subtitle"]), anchor="w", font=(font_family, 9), fill="#5F6368")

    # Live Acoustic Wave Canvas Band (Light Aurora tint)
    wx1, wy1, wx2, wy2 = 22, 66, w - 22, 146
    w_mid = (wy1 + wy2) / 2.0
    canvas.create_rectangle(wx1, wy1, wx2, wy2, fill="#F8FAFF", outline="#E3ECFA")
    canvas.create_line(wx1 + 10, w_mid, wx2 - 10, w_mid, fill="#E8EEF8", width=1)

    # Equalizer bars + 3 layered sine waves
    n_bars = 28
    bar_ids: List[int] = []
    bar_span = (wx2 - wx1 - 28) / n_bars
    for bi in range(n_bars):
        bx = wx1 + 14 + bi * bar_span + bar_span * 0.25
        bar_ids.append(
            canvas.create_rectangle(bx, w_mid - 2, bx + max(3.0, bar_span * 0.45), w_mid + 2, fill="#D2E3FC", outline="")
        )

    wave_colors = ("#93C5FD", "#6366F1", "#1A73E8")
    wave_widths = (1.6, 2.0, 2.5)
    wave_ids: List[int] = []
    for wc, ww in zip(wave_colors, wave_widths):
        wave_ids.append(canvas.create_line(wx1 + 8, w_mid, wx2 - 8, w_mid, fill=wc, width=ww, smooth=True))

    # Progress Track (Aurora gradient segments + moving shimmer overlay)
    px1, py1, px2, py2 = 22, 162, w - 22, 174
    pw = px2 - px1
    canvas.create_rectangle(px1, py1, px2, py2, fill="#E8EEF8", outline="")
    prog_segs = 28
    prog_ids: List[int] = []
    for i_p in range(prog_segs):
        prog_ids.append(canvas.create_rectangle(px1, py1, px1, py2, fill="#1A73E8", outline=""))
    shimmer_id = canvas.create_rectangle(px1, py1 + 1, px1, py2 - 1, fill="#B3E5FC", outline="")

    # Status Line + Elapsed & Percentage
    lbl_msg_id = canvas.create_text(
        22, 189, text=stages[0][2], anchor="w", font=(font_family, 9), fill="#3C4043"
    )
    lbl_pct_id = canvas.create_text(
        w - 22, 189, text="10% · 0.0s", anchor="e", font=(font_family, 9, "bold"), fill="#1A73E8"
    )

    # 4-Stage Milestone Strip
    stage_dot_ids: List[int] = []
    stage_txt_ids: List[int] = []
    col_step = (w - 44) / len(stages)
    for idx, (_sk, slbl, _smsg) in enumerate(stages):
        sx = 22 + idx * col_step
        did = canvas.create_oval(sx, 214, sx + 10, 224, fill="#DADCE0", outline="")
        tid = canvas.create_text(sx + 15, 219, text=slbl, anchor="w", font=(font_family, 8), fill="#80868B")
        stage_dot_ids.append(did)
        stage_txt_ids.append(tid)

    t_start = time.perf_counter()
    st = {
        "phase": 0.0,
        "target_pct": 12.0,
        "display_pct": 6.0,
        "stage": "checking_env",
        "closing_at": None,
        "frame": 0,
    }

    def _tick() -> None:
        st["frame"] += 1
        st["phase"] += 0.19
        elapsed = time.perf_counter() - t_start

        # Poll real startup state from gui_app.py every 3 frames (~100ms)
        if state_path is not None and st["frame"] % 3 == 0:
            ipc = read_splash_state(state_path)
            if ipc is not None:
                st["stage"] = str(ipc.get("stage", st["stage"]))
                st["target_pct"] = max(float(st["target_pct"]), float(ipc.get("pct", st["target_pct"])))
                if ipc.get("close") and st["closing_at"] is None:
                    st["target_pct"] = 100.0
                    st["closing_at"] = elapsed + 0.16

        # Gentle asymptotic creep inside active stage so users never feel frozen
        ceil_val = stage_ceilings.get(str(st["stage"]), 90.0)
        if st["target_pct"] < ceil_val:
            st["target_pct"] = min(ceil_val, float(st["target_pct"]) + 0.24)

        st["display_pct"] += (float(st["target_pct"]) - float(st["display_pct"])) * 0.18
        pct_now = max(0.0, min(100.0, float(st["display_pct"])))
        is_done = pct_now >= 99.2 or str(st["stage"]) == "ready"
        ph = float(st["phase"])

        # Animate equalizer bars
        for bi, bid in enumerate(bar_ids):
            u = bi / max(1, n_bars - 1)
            env = math.sin(u * math.pi)
            amp = (0.35 + 0.65 * abs(math.sin(ph * 1.15 + bi * 0.42))) * env * 23.0
            bx = wx1 + 14 + bi * bar_span + bar_span * 0.25
            canvas.coords(bid, bx, w_mid - amp, bx + max(3.0, bar_span * 0.45), w_mid + amp)
            canvas.itemconfig(bid, fill="#CEEAD6" if is_done else ("#C7D2FE" if bi % 2 == 0 else "#D2E3FC"))

        # Animate 3 layered sine waves
        n_pts = 44
        span_x = (wx2 - wx1 - 16)
        wave_params = [
            (0.95, 2.2, 16.0, 0.0),
            (1.30, 3.1, 13.0, 1.4),
            (1.65, 2.6, 18.0, 2.8),
        ]
        for wid, (spd, freq, amp_max, off) in zip(wave_ids, wave_params):
            pts: List[float] = []
            for pi in range(n_pts):
                u = pi / (n_pts - 1)
                x = wx1 + 8 + u * span_x
                env = math.sin(u * math.pi) ** 1.35
                y = w_mid + math.sin(u * math.pi * freq + ph * spd + off) * amp_max * env
                pts.extend((x, y))
            canvas.coords(wid, *pts)

        # Animate segmented aurora progress bar + sliding shimmer highlight
        fill_w = pw * (pct_now / 100.0)
        seg_px = pw / prog_segs
        for i_p, pid in enumerate(prog_ids):
            sx1 = px1 + i_p * seg_px
            sx2 = min(px1 + fill_w, sx1 + seg_px + 0.8)
            if sx2 > sx1:
                canvas.coords(pid, sx1, py1, sx2, py2)
                canvas.itemconfig(pid, fill=_aurora_color(i_p / max(1, prog_segs - 1), done=is_done))
            else:
                canvas.coords(pid, px1, py1, px1, py1)

        if fill_w > 24 and not is_done:
            sh_w = min(56.0, fill_w * 0.45)
            cycle = ((ph * 9.5) % (fill_w + sh_w)) - sh_w
            sx1 = max(px1, px1 + cycle)
            sx2 = min(px1 + fill_w, px1 + cycle + sh_w)
            if sx2 > sx1:
                canvas.coords(shimmer_id, sx1, py1 + 2, sx2, py2 - 2)
            else:
                canvas.coords(shimmer_id, px1, py1, px1, py1)
        else:
            canvas.coords(shimmer_id, px1, py1, px1, py1)

        # Update status text, percentage & 4-stage milestone strip
        cur_stage = str(st["stage"])
        cur_idx = stage_idx_map.get(cur_stage, 0)
        canvas.itemconfig(lbl_msg_id, text=stage_msg_map.get(cur_stage, stages[0][2]))
        canvas.itemconfig(
            lbl_pct_id,
            text=f"{int(round(pct_now))}% · {elapsed:.1f}s",
            fill="#137333" if is_done else "#1A73E8",
        )
        for idx, (did, tid) in enumerate(zip(stage_dot_ids, stage_txt_ids)):
            if idx < cur_idx or is_done:
                canvas.itemconfig(did, fill="#137333")
                canvas.itemconfig(tid, fill="#137333")
            elif idx == cur_idx:
                pulse_col = "#1A73E8" if (st["frame"] // 6) % 2 == 0 else "#6366F1"
                canvas.itemconfig(did, fill=pulse_col)
                canvas.itemconfig(tid, fill="#1967D2")
            else:
                canvas.itemconfig(did, fill="#DADCE0")
                canvas.itemconfig(tid, fill="#80868B")

        # Hard timeout failsafe (25s) or graceful close after ready
        if elapsed >= 25.0 or (st["closing_at"] is not None and elapsed >= float(st["closing_at"])):
            root.destroy()
            return
        root.after(33, _tick)

    root.after(20, _tick)
    root.mainloop()


if __name__ == "__main__":
    main()
