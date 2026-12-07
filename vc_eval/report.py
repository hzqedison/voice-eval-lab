"""Console, Markdown, JSON, and CSV/Excel report generators for the 8-engine VC benchmark."""

from __future__ import annotations

import json
import os
from datetime import datetime
from typing import Any, Dict, List

import pandas as pd
from rich.console import Console
from rich.table import Table

from .diagnostics_ai import build_ai_debug_markdown, build_ai_debug_payload
from .scoring import GROUP_META, SampleEvalResult, compare_pair, generate_plain_summary


def _fmt(v: Any, digits: int = 3) -> str:
    if v is None:
        return "N/A"
    if isinstance(v, float):
        return f"{v:.{digits}f}"
    return str(v)


def print_console_summary(results: List[SampleEvalResult], cfg: dict) -> None:
    console = Console()
    src_rows = [r for r in results if r.is_source]
    vc_ranked = sorted([r for r in results if not r.is_source], key=lambda r: r.total_score, reverse=True)
    summary = generate_plain_summary(results, cfg)

    console.print(f"\n[bold green]结论：{summary['headline']}[/bold green]")
    for b in summary.get("bullets", []):
        console.print(f"  • {b}")

    t = Table(title="8 引擎客观标准化测评汇总（100% 确定性）", show_lines=True)
    t.add_column("排名", justify="center", style="bold cyan")
    t.add_column("样本", style="bold")
    t.add_column("自然度与听感", justify="right")
    t.add_column("声学与抗噪", justify="right")
    t.add_column("清晰不吞字", justify="right")
    t.add_column("稳定/去原声/韵律", justify="right")
    t.add_column("综合总分", justify="right", style="bold green")

    for r in src_rows:
        t.add_row(
            "原声",
            r.name,
            _fmt(r.dim_scores.get("naturalness")),
            _fmt(r.dim_scores.get("acoustic")),
            _fmt(r.dim_scores.get("intelligibility")),
            _fmt(r.dim_scores.get("stability")),
            _fmt(r.total_score, 4),
        )
    for idx, r in enumerate(vc_ranked, 1):
        t.add_row(
            str(idx),
            r.name,
            _fmt(r.dim_scores.get("naturalness")),
            _fmt(r.dim_scores.get("acoustic")),
            _fmt(r.dim_scores.get("intelligibility")),
            _fmt(r.dim_scores.get("stability")),
            _fmt(r.total_score, 4),
        )
    console.print(t)

    if len(vc_ranked) == 2:
        rows = compare_pair(vc_ranked[0], vc_ranked[1], cfg)
        pt = Table(title=f"A/B 胜负矩阵（{vc_ranked[0].name} vs {vc_ranked[1].name}）", show_lines=True)
        pt.add_column("能力维度", style="bold")
        pt.add_column(vc_ranked[0].name, justify="right")
        pt.add_column(vc_ranked[1].name, justify="right")
        pt.add_column("差值", justify="right")
        pt.add_column("判定", justify="center", style="bold yellow")
        for row in rows:
            diff_str = f"{row['diff']:+.4f}" if row["diff"] is not None else "N/A"
            pt.add_row(row["dim"], _fmt(row["a"]), _fmt(row["b"]), diff_str, row["winner"])
        console.print(pt)


def build_markdown_report(
    results: List[SampleEvalResult],
    cfg: dict,
    ref_text: str | None = None,
    source_path: str | None = None,
    title: str = "实时变声 8 引擎客观标准化测评报告",
) -> str:
    src_rows = [r for r in results if r.is_source]
    vc_ranked = sorted([r for r in results if not r.is_source], key=lambda r: r.total_score, reverse=True)
    summary = generate_plain_summary(results, cfg)
    w = cfg.get("weights", {})
    mode_str = "模式一：原声基准 vs 多变声对比" if (source_path or src_rows) else "模式二：多变声直接 PK"

    lines: List[str] = [
        f"# {title}",
        "",
        f"- **生成时间**：{datetime.now().strftime('%Y-%m-%d %H:%M:%S')}",
        f"- **对比模式**：{mode_str}",
        f"- **评测引擎**：UTMOSv2 + NISQA v2 + NISQA-TTS + Meta Audiobox + 微软 DNSMOS + TorchAudio SQUIM + FunASR + CAM++/F0 韵律",
        f"- **参考文本**：{'已提供（精确 CER 吞字模式）' if ref_text else '未提供（信号清晰度模式 + 自动转写对照）'}",
        "",
        "## 一、一句话结论（易懂摘要）",
        "",
        f"> **{summary['headline']}**",
        "",
    ]
    for b in summary.get("bullets", []):
        lines.append(f"- {b}")

    lines += [
        "",
        "## 二、4 大能力组综合排名（满分 5.0）",
        "",
        f"| 排名 | 样本名称 | 自然度与听感 ({int(w.get('naturalness',0.30)*100)}%) | 声学与抗噪 ({int(w.get('acoustic',0.30)*100)}%) | 清晰不吞字 ({int(w.get('intelligibility',0.20)*100)}%) | 稳定/去原声/韵律 ({int(w.get('stability',0.20)*100)}%) | **综合技术总分** |",
        "| :---: | :--- | :---: | :---: | :---: | :---: | :---: |",
    ]
    for r in src_rows:
        lines.append(
            f"| 原声基准 | **{r.name}** | {_fmt(r.dim_scores.get('naturalness'))} | "
            f"{_fmt(r.dim_scores.get('acoustic'))} | {_fmt(r.dim_scores.get('intelligibility'))} | "
            f"{_fmt(r.dim_scores.get('stability'))} | **{_fmt(r.total_score, 4)}** |"
        )
    for idx, r in enumerate(vc_ranked, 1):
        lines.append(
            f"| {idx} | **{r.name}** | {_fmt(r.dim_scores.get('naturalness'))} | "
            f"{_fmt(r.dim_scores.get('acoustic'))} | {_fmt(r.dim_scores.get('intelligibility'))} | "
            f"{_fmt(r.dim_scores.get('stability'))} | **{_fmt(r.total_score, 4)}** |"
        )

    if len(vc_ranked) == 2:
        rows = compare_pair(vc_ranked[0], vc_ranked[1], cfg)
        lines += [
            "",
            f"## 三、A/B 胜负矩阵（{vc_ranked[0].name} vs {vc_ranked[1].name}）",
            "",
            f"| 能力维度 | {vc_ranked[0].name} | {vc_ranked[1].name} | 差值 | 客观判定 |",
            "| :--- | :---: | :---: | :---: | :---: |",
        ]
        for row in rows:
            diff_str = f"{row['diff']:+.4f}" if row["diff"] is not None else "N/A"
            lines.append(f"| {row['dim']} | {_fmt(row['a'])} | {_fmt(row['b'])} | {diff_str} | **{row['winner']}** |")

    lines += [
        "",
        "## 四、8 大开源项目归一化得分全景（各自折算 1~5 分）",
        "",
        "| 样本 | UTMOSv2 | NISQA-TTS | Meta Audiobox | NISQA v2 | 微软 DNSMOS | SQUIM | FunASR CER | CAM++ 声纹 | F0/能量韵律 |",
        "| :--- | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: |",
    ]
    for r in src_rows + vc_ranked:
        e = r.engine_scores
        lines.append(
            f"| {r.name} | {_fmt(e.get('utmos'))} | {_fmt(e.get('nisqa_tts'))} | {_fmt(e.get('audiobox'))} | "
            f"{_fmt(e.get('nisqa'))} | {_fmt(e.get('dnsmos'))} | {_fmt(e.get('squim'))} | "
            f"{_fmt(e.get('asr'))} | {_fmt(e.get('campp'))} | {_fmt(e.get('prosody'))} |"
        )

    lines += [
        "",
        "## 五、底层原始客观指标明细（100% 确定性零漂移）",
        "",
        "| 样本 | 时长(s) | UTMOSv2 | NISQA_TTS | AES_PQ | AES_CE | NISQA_MOS | NISQA_COL | NISQA_NOI | DNS_OVR | SQUIM_PESQ | SQUIM_STOI | CER(%) | 原声相似度 | 段内一致性 | F0韵律 |",
        "| :--- | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: |",
    ]
    for r in src_rows + vc_ranked:
        m = r.raw_metrics
        cer_s = f"{m['asr_cer']*100:.2f}%" if m.get("asr_cer") is not None else "N/A"
        lines.append(
            f"| {r.name} | {r.dsp.get('duration_sec', 'N/A')} | {_fmt(m.get('utmosv2_mos'),4)} | "
            f"{_fmt(m.get('nisqa_tts_mos'),4)} | {_fmt(m.get('aes_pq'),3)} | {_fmt(m.get('aes_ce'),3)} | "
            f"{_fmt(m.get('nisqa_mos'),3)} | {_fmt(m.get('nisqa_col'),3)} | {_fmt(m.get('nisqa_noi'),3)} | "
            f"{_fmt(m.get('dns_ovr'),3)} | {_fmt(m.get('squim_pesq'),3)} | {_fmt(m.get('squim_stoi'),3)} | "
            f"{cer_s} | {_fmt(m.get('src_speaker_sim'),3)} | {_fmt(m.get('timbre_consistency_mean'),3)} | {_fmt(m.get('prosody_f0_corr'),3)} |"
        )

    lines += ["", "## 六、逐样本诊断与 ASR 吞字核查", ""]
    for r in src_rows + vc_ranked:
        tag = "【原声基准】" if r.is_source else ""
        lines.append(f"### {tag}{r.name}（综合总分 `{r.total_score:.4f}`）")
        lines.append(
            f"- **基础声学**：原采样率 `{r.dsp.get('orig_sr')} Hz`，时长 `{r.dsp.get('duration_sec')} s`，"
            f"RMS `{r.dsp.get('rms_db')} dBFS`，底噪 `{r.dsp.get('noise_floor_db')} dBFS`"
        )
        if r.asr_text:
            lines.append(f"- **ASR 转写**：`{r.asr_text}`")
        if r.asr_diff:
            lines.append(f"- **逐字吞错明细**：{' ； '.join(r.asr_diff)}")
        if r.diagnostics:
            lines.append("- **自动检出问题**：")
            for d in r.diagnostics:
                lines.append(f"  - {d}")
        else:
            lines.append("- **自动检出问题**：未触发告警。")
        lines.append("")

    return "\n".join(lines)


def export_artifacts(
    results: List[SampleEvalResult],
    cfg: dict,
    out_dir: str,
    prefix: str = "vc_eval_report",
    ref_text: str | None = None,
    source_path: str | None = None,
) -> Dict[str, str]:
    os.makedirs(out_dir, exist_ok=True)
    md_path = os.path.join(out_dir, f"{prefix}.md")
    ai_md_path = os.path.join(out_dir, f"{prefix}_ai_debug.md")
    ai_json_path = os.path.join(out_dir, f"{prefix}_ai_debug.json")
    json_path = os.path.join(out_dir, f"{prefix}.json")
    csv_path = os.path.join(out_dir, f"{prefix}.csv")
    xlsx_path = os.path.join(out_dir, f"{prefix}.xlsx")

    md = build_markdown_report(results, cfg, ref_text=ref_text, source_path=source_path)
    with open(md_path, "w", encoding="utf-8") as f:
        f.write(md)

    ai_md = build_ai_debug_markdown(results, cfg, ref_text=ref_text, source_path=source_path)
    with open(ai_md_path, "w", encoding="utf-8") as f:
        f.write(ai_md)

    ai_payload = build_ai_debug_payload(results, cfg, ref_text=ref_text, source_path=source_path)
    with open(ai_json_path, "w", encoding="utf-8") as f:
        json.dump(ai_payload, f, ensure_ascii=False, indent=2)

    records = []
    for r in results:
        rec: Dict[str, Any] = {
            "name": r.name,
            "group": r.group,
            "is_source": r.is_source,
            "path": r.path,
            "total_score": r.total_score,
        }
        for k, v in r.dim_scores.items():
            rec[f"dim_{k}"] = v
        for k, v in r.engine_scores.items():
            rec[f"eng_{k}"] = v
        for k, v in r.raw_metrics.items():
            rec[k] = v
        for k, v in r.dsp.items():
            if k != "edge_flags":
                rec[f"dsp_{k}"] = v
        rec["asr_text"] = r.asr_text
        rec["asr_diff"] = " | ".join(r.asr_diff)
        rec["diagnostics"] = " | ".join(r.diagnostics)
        records.append(rec)

    with open(json_path, "w", encoding="utf-8") as f:
        json.dump(records, f, ensure_ascii=False, indent=2)

    df = pd.DataFrame(records)
    df.to_csv(csv_path, index=False, encoding="utf-8-sig")
    try:
        df.to_excel(xlsx_path, index=False)
    except Exception:
        xlsx_path = ""

    return {
        "md": md_path,
        "ai_debug_md": ai_md_path,
        "ai_debug_json": ai_json_path,
        "json": json_path,
        "csv": csv_path,
        "xlsx": xlsx_path,
    }
