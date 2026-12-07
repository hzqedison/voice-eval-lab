"""Minimal Google-styled fast (~0.15s) splash screen shown while PyTorch CUDA initializes."""

from __future__ import annotations


def main() -> None:
    try:
        import tkinter as tk
    except Exception:
        return

    root = tk.Tk()
    root.overrideredirect(True)
    root.attributes("-topmost", True)
    w, h = 400, 136
    sw = root.winfo_screenwidth()
    sh = root.winfo_screenheight()
    root.geometry(f"{w}x{h}+{(sw - w) // 2}+{(sh - h) // 2}")
    root.configure(bg="#DADCE0")

    frame = tk.Frame(root, bg="#FFFFFF", bd=0, highlightthickness=1, highlightbackground="#DADCE0")
    frame.pack(fill="both", expand=True)

    tk.Label(
        frame,
        text="Voice Eval Lab",
        font=("Microsoft YaHei UI", 15, "bold"),
        fg="#202124",
        bg="#FFFFFF",
    ).pack(pady=(26, 6))

    tk.Label(
        frame,
        text="正在初始化本地评测引擎，请稍候...",
        font=("Microsoft YaHei UI", 9),
        fg="#5F6368",
        bg="#FFFFFF",
    ).pack(pady=(0, 14))

    dots = ["●  ○  ○", "○  ●  ○", "○  ○  ●"]
    dot_lbl = tk.Label(frame, text=dots[0], font=("Segoe UI", 10), fg="#1A73E8", bg="#FFFFFF")
    dot_lbl.pack()

    state = {"i": 0}

    def _tick() -> None:
        state["i"] += 1
        dot_lbl.config(text=dots[state["i"] % 3])
        if state["i"] >= 60:
            root.destroy()
            return
        root.after(350, _tick)

    root.after(350, _tick)
    root.mainloop()


if __name__ == "__main__":
    main()
