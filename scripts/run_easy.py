"""Easy launcher for drag-and-drop or folder-based deterministic VC evaluation."""

from __future__ import annotations

import os
import subprocess
import sys
from datetime import datetime
from pathlib import Path
from typing import List, Optional

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from vc_eval.audio_io import AUDIO_EXTS

INBOX = ROOT / "sample_audio"
RESULTS = ROOT / "results"


def _is_source_file(p: Path) -> bool:
    stem = p.stem.lower()
    return stem in {"原声", "source", "src", "干声"} or stem.startswith("原声")


def _read_optional_text(folder: Path) -> tuple[Optional[str], Optional[str]]:
    text_val = None
    hotwords_val = None
    for name in ("文案.txt", "text.txt"):
        fp = folder / name
        if fp.exists():
            content = fp.read_text(encoding="utf-8-sig", errors="ignore").strip()
            if content:
                text_val = content
            break
    for name in ("热词.txt", "hotwords.txt"):
        fp = folder / name
        if fp.exists():
            content = " ".join(fp.read_text(encoding="utf-8-sig", errors="ignore").split())
            if content:
                hotwords_val = content
            break
    return text_val, hotwords_val


def main() -> None:
    INBOX.mkdir(exist_ok=True)
    RESULTS.mkdir(exist_ok=True)

    raw_args = [Path(a) for a in sys.argv[1:] if Path(a).exists()]
    audio_files: List[Path] = []
    search_dir = INBOX

    if raw_args:
        # Drag-and-drop mode: support files or a dropped folder
        for p in raw_args:
            if p.is_dir():
                search_dir = p
                for f in sorted(p.iterdir()):
                    if f.is_file() and f.suffix.lower() in AUDIO_EXTS:
                        audio_files.append(f)
            elif p.is_file() and p.suffix.lower() in AUDIO_EXTS:
                audio_files.append(p)
                search_dir = p.parent
    else:
        # Double-click mode: read everything inside sample_audio/
        for f in sorted(INBOX.iterdir()):
            if f.is_file() and f.suffix.lower() in AUDIO_EXTS:
                audio_files.append(f)

    source_file: Optional[Path] = None
    vc_files: List[Path] = []
    for f in audio_files:
        if _is_source_file(f) and source_file is None:
            source_file = f
        else:
            vc_files.append(f)

    if len(vc_files) < 1:
        print("=" * 60)
        print("未检测到待测音频文件！")
        print(f"请将要对比的音频（如 方案A.mp3、竞品B.mp3）放入：\n  {INBOX}")
        print("或直接选中 2 个及以上音频文件，拖到根目录 VoiceEvalLab.exe（macOS 用 VoiceEvalLab.app）即可。")
        print("=" * 60)
        return

    ref_text, hotwords = _read_optional_text(search_dir)
    if ref_text is None and search_dir != INBOX:
        ref_text, hotwords = _read_optional_text(INBOX)

    stamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    prefix = f"compare_report_{stamp}"

    cmd = [
        sys.executable,
        str(ROOT / "scripts" / "eval_vc.py"),
        "compare",
        *[str(f) for f in vc_files],
        "--names",
        *[f.stem for f in vc_files],
        "--out-dir",
        str(RESULTS),
        "--prefix",
        prefix,
    ]
    if source_file:
        cmd += ["--source", str(source_file)]
    if ref_text:
        cmd += ["--text", ref_text]
    if hotwords:
        cmd += ["--hotwords", hotwords]

    print("=" * 60)
    print(f"待测变声文件 ({len(vc_files)} 个): {', '.join(f.name for f in vc_files)}")
    print(f"原声对照: {source_file.name if source_file else '未提供（可选，文件名改为 原声.mp3 即可自动识别）'}")
    print(f"标准文案: {'已加载（将精确计算字错率 CER）' if ref_text else '未提供（可选，在目录建 文案.txt 即可）'}")
    print("=" * 60)

    ret = subprocess.run(cmd, cwd=str(ROOT))
    if ret.returncode == 0:
        md_file = RESULTS / f"{prefix}.md"
        xlsx_file = RESULTS / f"{prefix}.xlsx"
        print("\n" + "=" * 60)
        print("评测完成！报告已生成：")
        print(f"  Markdown 报告: {md_file}")
        print(f"  Excel 表格   : {xlsx_file}")
        print("=" * 60)
        from vc_eval.net_env import open_in_file_manager

        open_in_file_manager(RESULTS)
    else:
        print(f"\n评测运行出错，退出码: {ret.returncode}")


if __name__ == "__main__":
    main()
