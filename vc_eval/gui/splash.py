"""Ultra-fast (~0.15s) zero-dependency splash window shown while torch & PySide6 initialize."""

from __future__ import annotations

import sys


def main() -> None:
    try:
        import tkinter as tk
    except Exception:
        return

    root = tk.Tk()
    root.overrideredirect(True)
    root.attributes("-topmost", True)
    w, h = 420, 150
    sw = root.winfo_screenwidth()
    sh = root.winfo_screenheight()
    x = (sw - w) // 2
    y = (sh - h) // 2
    root.geometry(f"{w}x{h}+{x}+{y}")
    root.configure(bg="#1E3A8A")

    frame = tk.Frame(root, bg="#FFFFFF", bd=0, highlightthickness=2, highlightbackground="#2563EB")
    frame.pack(fill="both", expand=True)

    tk.Label(
        frame,
        text="Voice Eval Lab  语音客观评测工作台",
        font=("Microsoft YaHei UI", 14, "bold"),
        fg="#0F172A",
        bg="#FFFFFF",
    ).pack(pady=(26, 8))

    status_lbl = tk.Label(
        frame,
        text="正在初始化 PyTorch GPU 与 8 引擎评测环境，请稍候约 5 秒...",
        font=("Microsoft YaHei UI", 9),
        fg="#475569",
        bg="#FFFFFF",
    )
    status_lbl.pack(pady=(0, 14))

    dots = ["● ○ ○", "○ ● ○", "○ ○ ●"]
    dot_lbl = tk.Label(frame, text=dots[0], font=("Segoe UI", 11), fg="#2563EB", bg="#FFFFFF")
    dot_lbl.pack()

    state = {"i": 0}

    def _tick() -> None:
        state["i"] += 1
        dot_lbl.config(text=dots[state["i"] % 3])
        # Safety auto-close after 25 seconds so it can never linger if main app fails
        if state["i"] >= 60:
            root.destroy()
            return
        root.after(400, _tick)

    root.after(400, _tick)
    root.mainloop()


if __name__ == "__main__":
    main()
