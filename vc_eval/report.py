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
from .html_report import build_interactive_html_report
from .i18n import get_ui_language, localize_diagnostics, resolve_speech_language, tr
from .scoring import (
    GROUP_META,
    SampleEvalResult,
    are_results_comparable,
    compare_pair,
    display_grade,
    display_total_score,
    generate_plain_summary,
    get_result_content_type,
    get_result_eval_coverage,
    is_result_rank_eligible,
    resolve_domain_weights,
    sort_results_for_display,
)


def _fmt(v: Any, digits: int = 3) -> str:
    if v is None:
        return "N/A"
    if isinstance(v, float):
        return f"{v:.{digits}f}"
    return str(v)


def _deid_badge_text(r: SampleEvalResult, markdown: bool = False) -> str:
    st = str((r.dsp or {}).get("deid_gate_status") or (r.raw_metrics or {}).get("deid_gate_status") or "")
    if st not in ("G1_MILD", "G2_SEVERE"):
        return ""
    raw_tot = (r.dsp or {}).get("raw_total_score")
    tag = tr("cmp.deid_badge_g2") if st == "G2_SEVERE" else tr("cmp.deid_badge_g1")
    raw_s = f" · raw {float(raw_tot):.3f}" if raw_tot is not None else ""
    return f" `[{tag}{raw_s}]`" if markdown else f" [{tag}{raw_s}]"


def print_console_summary(results: List[SampleEvalResult], cfg: dict) -> None:
    from .engines import get_all_plugins

    console = Console()
    is_zh = get_ui_language() == "zh"
    src_rows = [r for r in results if r.is_source]
    vc_ranked = sort_results_for_display([r for r in results if not r.is_source], cfg)
    summary = generate_plain_summary(results, cfg)
    n_plugins = len(get_all_plugins())

    console.print(f"\n[bold green]{'结论' if is_zh else 'Verdict'}: {summary['headline']}[/bold green]")
    for b in summary.get("bullets", []):
        console.print(f"  • {b}")
    fair_warns = [w for w in summary.get("fairness_warnings", []) if w.get("severity") == "warning"]
    if fair_warns:
        console.print(f"[bold yellow]{'⚠ 输入公平性提示' if is_zh else '⚠ Input Fairness Warning'}:[/bold yellow]")
        for fw in fair_warns:
            console.print(f"  [yellow]! {fw['message']} — {fw['advice']}[/yellow]")

    t_title = f"{n_plugins} {'引擎客观标准化测评汇总（100% 确定性）' if is_zh else 'Engine Objective Benchmark Summary (Deterministic)'}"
    t = Table(title=t_title, show_lines=True)
    t.add_column("排名" if is_zh else "Rank", justify="center", style="bold cyan")
    t.add_column("样本" if is_zh else "Sample", style="bold")
    t.add_column(tr("grp.naturalness"), justify="right")
    t.add_column(tr("grp.acoustic"), justify="right")
    t.add_column(tr("grp.intelligibility"), justify="right")
    t.add_column(tr("grp.stability"), justify="right")
    t.add_column("综合总分" if is_zh else "Total", justify="right", style="bold green")

    for r in src_rows:
        t.add_row(
            tr("diag.src_badge"),
            r.name,
            _fmt(r.dim_scores.get("naturalness")),
            _fmt(r.dim_scores.get("acoustic")),
            _fmt(r.dim_scores.get("intelligibility")),
            _fmt(r.dim_scores.get("stability")),
            _fmt(display_total_score(r, cfg), 4),
        )
    is_mixed_console = bool(summary.get("is_mixed_domains"))
    dom_rank_seq: Dict[str, int] = {}
    for r in vc_ranked:
        if is_result_rank_eligible(r, cfg):
            dom_k = get_result_content_type(r, cfg) if is_mixed_console else "all"
            dom_rank_seq[dom_k] = dom_rank_seq.get(dom_k, 0) + 1
            r_lbl = (
                f"{tr('cmp.type_badge_singing') if dom_k == 'singing' else tr('cmp.type_badge_speech')} #{dom_rank_seq[dom_k]}"
                if is_mixed_console
                else str(dom_rank_seq[dom_k])
            )
        else:
            r_lbl = "-"
        t.add_row(
            r_lbl,
            r.name + _deid_badge_text(r, markdown=False),
            _fmt(r.dim_scores.get("naturalness")),
            _fmt(r.dim_scores.get("acoustic")),
            _fmt(r.dim_scores.get("intelligibility")),
            _fmt(r.dim_scores.get("stability")),
            _fmt(display_total_score(r, cfg), 4),
        )
    console.print(t)

    eligible_vcs = [r for r in vc_ranked if is_result_rank_eligible(r, cfg)]
    if len(eligible_vcs) == 2 and are_results_comparable(eligible_vcs[0], eligible_vcs[1], cfg):
        rows = compare_pair(eligible_vcs[0], eligible_vcs[1], cfg)
        pt = Table(title=f"A/B Matrix ({eligible_vcs[0].name} vs {eligible_vcs[1].name})", show_lines=True)
        pt.add_column(tr("cmp.ab_headers").split("|")[0], style="bold")
        pt.add_column(eligible_vcs[0].name, justify="right")
        pt.add_column(eligible_vcs[1].name, justify="right")
        pt.add_column("差值" if is_zh else "Delta", justify="right")
        pt.add_column("判定" if is_zh else "Winner", justify="center", style="bold yellow")
        for row in rows:
            diff_str = f"{row['diff']:+.4f}" if row["diff"] is not None else "N/A"
            pt.add_row(row["dim"], _fmt(row["a"]), _fmt(row["b"]), diff_str, row["winner"])
        console.print(pt)


def build_markdown_report(
    results: List[SampleEvalResult],
    cfg: dict,
    ref_text: str | None = None,
    source_path: str | None = None,
    title: str | None = None,
    batch_analytics: Dict[str, Any] | None = None,
) -> str:
    from .engines import get_all_plugins, get_score_columns

    is_zh = get_ui_language() == "zh"
    all_plugins = get_all_plugins()
    all_rows = list(results)
    cols = [c for c in get_score_columns() if any(r.engine_scores.get(c.key) is not None for r in all_rows)]
    if not cols:
        cols = get_score_columns()
    active_keys = {c.key for c in cols}
    active_plugins = [p for p in all_plugins if any(c.key in active_keys for c in p.spec.score_columns)] or all_plugins
    n_active = len(active_plugins)
    n_reg = len(all_plugins)
    eff_title = title or (
        f"实时变声 {n_active} 引擎客观标准化测评报告" if is_zh else f"Voice Eval Lab {n_active}-Engine Objective Benchmark Report"
    )
    src_rows = [r for r in results if r.is_source]
    vc_ranked = sort_results_for_display([r for r in results if not r.is_source], cfg)
    summary = generate_plain_summary(results, cfg)
    all_cts = {get_result_content_type(r, cfg) for r in (src_rows + vc_ranked)}
    has_mixed_ct = len(all_cts) > 1
    if has_mixed_ct:
        sp_n = sum(1 for r in vc_ranked if get_result_content_type(r, cfg) != "singing")
        sg_n = sum(1 for r in vc_ranked if get_result_content_type(r, cfg) == "singing")
        ctype = f"mixed ({sp_n} speech + {sg_n} singing)"
        w = resolve_domain_weights(cfg, "speech")
    else:
        ctype = next(iter(all_cts)) if all_cts else str(cfg.get("runtime", {}).get("content_type", "speech")).lower()
        w = resolve_domain_weights(cfg, ctype)
    lang = resolve_speech_language(str(cfg.get("runtime", {}).get("language", "auto")))
    voip = str(cfg.get("runtime", {}).get("voip_profile", "none"))
    if is_zh:
        mode_str = "模式一：原声基准 vs 多变声对比" if (source_path or src_rows) else "模式二：多变声直接 PK"
        eng_names = " + ".join(p.spec.name for p in active_plugins)
    else:
        mode_str = "Mode 1: Source Reference vs Converted Samples" if (source_path or src_rows) else "Mode 2: Direct A/B Comparison"
        eng_names = " + ".join(p.spec.key for p in active_plugins)

    lines: List[str] = [
        f"# {eff_title}",
        "",
        f"- **{'生成时间' if is_zh else 'Generated'}**: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}",
        f"- **{'对比模式' if is_zh else 'Mode'}**: {mode_str} · **{'领域' if is_zh else 'Domain'}**: `{ctype}` · **{'测评语种' if is_zh else 'Language'}**: `{lang}` · **VoIP**: `{voip}`",
        f"- **{'本次启用引擎' if is_zh else 'Active Engines'} ({n_active} Active / {n_reg} Registered)**: {eng_names}",
        f"- **{'参考文本' if is_zh else 'Reference Text'}**: {'Yes' if ref_text else 'Auto ASR / Signal clarity'}",
        "",
        "## " + ("一、一句话结论（易懂摘要）" if is_zh else "1. Executive Verdict"),
        "",
        f"> **{summary['headline']}**",
        "",
    ]
    for b in summary.get("bullets", []):
        lines.append(f"- {b}")

    fair_warns = [fw for fw in summary.get("fairness_warnings", []) if fw.get("severity") == "warning"]
    if fair_warns:
        lines.append("")
        hdr_fw = "⚠️ 输入公平性前置告警" if is_zh else "⚠️ Input Fairness Pre-Check Warning"
        lines.append(f"> **{hdr_fw}**")
        for fw in fair_warns:
            lines.append(f"> - {fw['message']}")
        lines.append(f"> - *{fair_warns[0]['advice']}*")

    lines += [
        "",
        "## " + ("二、4 大能力组综合排名（满分 5.0）" if is_zh else "2. 4-Group Composite Ranking (out of 5.0)"),
        "",
        f"| {'排名' if is_zh else 'Rank'} | {'样本名称' if is_zh else 'Sample'} | {tr('grp.naturalness')} ({int(w.get('naturalness',0.30)*100)}%) | {tr('grp.acoustic')} ({int(w.get('acoustic',0.30)*100)}%) | {tr('grp.intelligibility')} ({int(w.get('intelligibility',0.20)*100)}%) | {tr('grp.stability')} ({int(w.get('stability',0.20)*100)}%) | **{'综合总分' if is_zh else 'Total Score'}** |",
        "| :---: | :--- | :---: | :---: | :---: | :---: | :---: |",
    ]
    for r in src_rows:
        lines.append(
            f"| {tr('diag.src_badge')} | **{r.name}** | {_fmt(r.dim_scores.get('naturalness'))} | "
            f"{_fmt(r.dim_scores.get('acoustic'))} | {_fmt(r.dim_scores.get('intelligibility'))} | "
            f"{_fmt(r.dim_scores.get('stability'))} | **{_fmt(display_total_score(r, cfg), 4)}** |"
        )
    dom_rank_md: Dict[str, int] = {}
    for r in vc_ranked:
        if is_result_rank_eligible(r, cfg):
            dom_k = get_result_content_type(r, cfg) if has_mixed_ct else "all"
            dom_rank_md[dom_k] = dom_rank_md.get(dom_k, 0) + 1
            r_lbl = (
                f"{tr('cmp.type_badge_singing') if dom_k == 'singing' else tr('cmp.type_badge_speech')} #{dom_rank_md[dom_k]}"
                if has_mixed_ct
                else str(dom_rank_md[dom_k])
            )
        else:
            r_lbl = "-"
        lines.append(
            f"| {r_lbl} | **{r.name}**{_deid_badge_text(r, markdown=True)} | {_fmt(r.dim_scores.get('naturalness'))} | "
            f"{_fmt(r.dim_scores.get('acoustic'))} | {_fmt(r.dim_scores.get('intelligibility'))} | "
            f"{_fmt(r.dim_scores.get('stability'))} | **{_fmt(display_total_score(r, cfg), 4)}** |"
        )

    eligible_md_vcs = [r for r in vc_ranked if is_result_rank_eligible(r, cfg)]
    if len(eligible_md_vcs) == 2 and are_results_comparable(eligible_md_vcs[0], eligible_md_vcs[1], cfg):
        rows = compare_pair(eligible_md_vcs[0], eligible_md_vcs[1], cfg)
        lines += [
            "",
            f"## {'三、A/B 胜负矩阵' if is_zh else '3. Pairwise A/B Matrix'} ({eligible_md_vcs[0].name} vs {eligible_md_vcs[1].name})",
            "",
            f"| Dimension | {eligible_md_vcs[0].name} | {eligible_md_vcs[1].name} | Delta | Verdict |",
            "| :--- | :---: | :---: | :---: | :---: |",
        ]
        for row in rows:
            diff_str = f"{row['diff']:+.4f}" if row["diff"] is not None else "N/A"
            lines.append(f"| {row['dim']} | {_fmt(row['a'])} | {_fmt(row['b'])} | {diff_str} | **{row['winner']}** |")

    lines += [
        "",
        f"## {'四、开源引擎归一化得分全景' if is_zh else '4. Per-Engine Normalized Scores'} ({n_active} Active Engines)",
        "",
        "| Sample | " + " | ".join(c.header for c in cols) + " |",
        "| :--- | " + " | ".join(":---:" for _ in cols) + " |",
    ]
    for r in src_rows + vc_ranked:
        e = r.engine_scores
        lines.append(f"| {r.name} | " + " | ".join(_fmt(e.get(c.key)) for c in cols) + " |")

    lines += [
        "",
        "## " + ("五、底层原始客观与声学故障指标明细" if is_zh else "5. Raw Objective & Defect Telemetry"),
        "",
        "| Sample | Dur(s) | UTMOSv2 | DistillMOS | DNSMOSPro | NISQA | DNS_OVR | SQUIM_STOI | WER/CER | SrcSim | MetalIdx | F0Glitch | Clicks |",
        "| :--- | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: |",
    ]
    for r in src_rows + vc_ranked:
        m = r.raw_metrics
        dsp = r.dsp or {}
        err = m.get("asr_cer") if m.get("asr_cer") is not None else (
            m.get("whisper_err") if m.get("whisper_err") is not None else m.get("qwen3_asr_err")
        )
        err_s = f"{float(err)*100:.2f}%" if err is not None else "N/A"
        src_sim_rep = m.get("src_speaker_sim") if m.get("src_speaker_sim") is not None else m.get("redimnet2_src_sim")
        lines.append(
            f"| {r.name} | {dsp.get('duration_sec', 'N/A')} | {_fmt(m.get('utmosv2_mos'),3)} | "
            f"{_fmt(m.get('distillmos_mos'),3)} | {_fmt(m.get('dnsmos_pro_mos'),3)} | "
            f"{_fmt(m.get('nisqa_mos'),3)} | {_fmt(m.get('dns_ovr'),3)} | {_fmt(m.get('squim_stoi'),3)} | "
            f"{err_s} | {_fmt(src_sim_rep,3)} | {_fmt(dsp.get('metallic_harshness_index'),1)} | "
            f"{dsp.get('pitch_glitch_count', 0)} | {dsp.get('chunk_click_count', 0)} |"
        )

    lines += ["", "## " + ("六、逐样本诊断与 ASR 吞字核查" if is_zh else "6. Per-Sample Diagnostics & ASR Diff"), ""]
    for r in src_rows + vc_ranked:
        tag = f"[{tr('diag.src_badge')}] " if r.is_source else ""
        dsp = r.dsp or {}
        gate_st = str(dsp.get("deid_gate_status") or "")
        raw_tot = dsp.get("raw_total_score")
        gate_note = (
            f" · `{gate_st}` (raw `{float(raw_tot):.4f}`)"
            if gate_st in ("G1_MILD", "G2_SEVERE") and raw_tot is not None
            else ""
        )
        lines.append(f"### {tag}{r.name} (`{_fmt(display_total_score(r, cfg), 4)}` · {display_grade(r, cfg)}{gate_note})")
        lines.append(
            f"- **DSP**: `orig_sr={dsp.get('orig_sr')} Hz`, `dur={dsp.get('duration_sec')}s`, "
            f"`RMS={dsp.get('rms_db')} dBFS`, `F0_med={dsp.get('f0_median_hz', 0)} Hz`, "
            f"`Metal={dsp.get('metallic_harshness_index', 0)}`, `ChunkPump={dsp.get('chunk_pumping_index', 0)}`, "
            f"`CPPS={dsp.get('cpps_db', 0)} dB`, `FormantCoherence={dsp.get('formant_coherence_score', '-')}`"
        )
        pb = dsp.get("penalty_breakdown")
        if isinstance(pb, dict) and (pb.get("g1_pen_capped", 0) > 0 or pb.get("g2_pen_capped", 0) > 0 or pb.get("g4_pen_capped", 0) > 0):
            lines.append(
                f"- **Penalty Breakdown**: `G1=-{pb.get('g1_pen_capped', 0):.3f}` (raw `-{pb.get('g1_pen_raw', 0):.3f}`, cap `{pb.get('g1_max_pen', 1.25):.2f}`) · "
                f"`G2=-{pb.get('g2_pen_capped', 0):.3f}` (raw `-{pb.get('g2_pen_raw', 0):.3f}`, cap `{pb.get('g2_max_pen', 1.25):.2f}`) · "
                f"`G4=-{pb.get('g4_pen_capped', 0):.3f}` (raw `-{pb.get('g4_pen_raw', 0):.3f}`, cap `{pb.get('g4_max_pen', 0.90):.2f}`)"
            )
        if r.asr_text:
            lines.append(f"- **ASR**: `{r.asr_text}`")
        if r.asr_diff:
            lines.append(f"- **ASR Diff**: {' ; '.join(r.asr_diff)}")
        if r.diagnostics:
            lines.append(f"- **{'自动检出问题' if is_zh else 'Diagnostic Alerts'}**:")
            for d in localize_diagnostics(r.diagnostics):
                lines.append(f"  - {d}")
        else:
            lines.append(f"- **{'自动检出问题' if is_zh else 'Diagnostic Alerts'}**: None")
        lines.append("")

    if batch_analytics:
        sys_sum = batch_analytics.get("system_summary") or []
        if sys_sum:
            lines += [
                "## " + ("七、批量系统总榜与门控统计（G4 / De-ID / S8）" if is_zh else "7. Batch System Summary & Gate Audit"),
                "",
                "| Rank | System | Clips | Nat (G1) | Aco (G2) | Intg (G3) | Stab (G4) | Total | De-ID (G1/G2) | S8 Halluc % |",
                "| :---: | :--- | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: |",
            ]
            for s in sys_sum:
                s8_s = f"{float(s['s8_hallucination_pct']):.2f}%" if s.get("s8_hallucination_pct") is not None else "-"
                rk_s = f"#{s['rank']}" if s.get("rank") is not None else "-"
                lines.append(
                    f"| {rk_s} | {s['system']} | {s['count']} | {_fmt(s.get('dim_naturalness'))} | "
                    f"{_fmt(s.get('dim_acoustic'))} | {_fmt(s.get('dim_intelligibility'))} | "
                    f"{_fmt(s.get('dim_stability'))} | **{_fmt(s.get('total_score'), 4)}** | "
                    f"{int(s.get('deid_g1_count') or 0)}/{int(s.get('deid_g2_count') or 0)} | {s8_s} |"
                )
            lines.append("")

        pw_sig = batch_analytics.get("pairwise_significance") or []
        if pw_sig:
            lines += [
                "## " + ("八、批量配对显著性检验（Wilcoxon + Holm-Bonferroni + 95% Bootstrap CI）" if is_zh else "8. Paired Statistical Significance (Wilcoxon + Holm-Bonferroni & 95% Bootstrap CI)"),
                "",
                "| System A | System B | Paired N | Mean Diff (A-B) | 95% Bootstrap CI | Raw p | Holm p_adj | Verdict | Win / Tie / Loss |",
                "| :--- | :--- | :---: | :---: | :---: | :---: | :---: | :---: | :---: |",
            ]
            for ps in pw_sig:
                p_adj = float(ps.get("wilcoxon_p_adj", ps.get("wilcoxon_p", 1.0)))
                if ps.get("practical_significant"):
                    sig_lbl = "**YES (Practical)**"
                elif ps.get("significant_p05"):
                    sig_lbl = "**YES**"
                elif ps.get("underpowered_n_lt_6"):
                    sig_lbl = "Low Power (N<6)"
                else:
                    sig_lbl = "No"
                lines.append(
                    f"| {ps['sys_a']} | {ps['sys_b']} | {ps['n_paired']} | {ps['mean_diff']:+.4f} | "
                    f"[{ps['ci95_low']:+.4f}, {ps['ci95_high']:+.4f}] | `{ps['wilcoxon_p']:.4f}` | `{p_adj:.4f}` | {sig_lbl} | "
                    f"{ps['wins_a']}W / {ps['ties']}T / {ps['losses_a']}L |"
                )
            lines.append("")

        s8_sum = batch_analytics.get("noise_hallucination_summary") or []
        if s8_sum:
            lines += [
                "## " + ("九、S8 纯噪防鬼畜误触发汇总" if is_zh else "9. S8 Noise-Only Anti-Hallucination Summary"),
                "",
                "| System | S8 Clips | Hallucination Voiced % | False Trigger Sec | Peak dBFS | Status |",
                "| :--- | :---: | :---: | :---: | :---: | :---: |",
            ]
            for row_s8 in s8_sum:
                st_lbl = "PASS" if row_s8.get("pass_clean") else "TRIGGERED"
                lines.append(
                    f"| {row_s8['system']} | {row_s8['s8_count']} | {row_s8['avg_hallucination_voiced_pct']:.2f}% | "
                    f"{row_s8['avg_false_trigger_sec']:.3f}s | {row_s8['max_false_trigger_peak_db']:.1f} dB | **{st_lbl}** |"
                )
            lines.append("")

    return "\n".join(lines)


def export_artifacts(
    results: List[SampleEvalResult],
    cfg: dict,
    out_dir: str,
    prefix: str = "vc_eval_report",
    ref_text: str | None = None,
    source_path: str | None = None,
    batch_analytics: Dict[str, Any] | None = None,
) -> Dict[str, str]:
    os.makedirs(out_dir, exist_ok=True)
    md_path = os.path.join(out_dir, f"{prefix}.md")
    html_path = os.path.join(out_dir, f"{prefix}.html")
    ai_md_path = os.path.join(out_dir, f"{prefix}_ai_debug.md")
    ai_json_path = os.path.join(out_dir, f"{prefix}_ai_debug.json")
    json_path = os.path.join(out_dir, f"{prefix}.json")
    csv_path = os.path.join(out_dir, f"{prefix}.csv")
    xlsx_path = os.path.join(out_dir, f"{prefix}.xlsx")

    md = build_markdown_report(
        results,
        cfg,
        ref_text=ref_text,
        source_path=source_path,
        batch_analytics=batch_analytics,
    )
    with open(md_path, "w", encoding="utf-8") as f:
        f.write(md)

    html_doc = build_interactive_html_report(
        results,
        cfg,
        ref_text=ref_text,
        source_path=source_path,
        batch_analytics=batch_analytics,
    )
    with open(html_path, "w", encoding="utf-8") as f:
        f.write(html_doc)

    ai_md = build_ai_debug_markdown(results, cfg, ref_text=ref_text, source_path=source_path)
    with open(ai_md_path, "w", encoding="utf-8") as f:
        f.write(ai_md)

    ai_payload = build_ai_debug_payload(results, cfg, ref_text=ref_text, source_path=source_path)
    with open(ai_json_path, "w", encoding="utf-8") as f:
        json.dump(ai_payload, f, ensure_ascii=False, indent=2)

    records = []
    for r in results:
        cov_r = get_result_eval_coverage(r, cfg)
        rec: Dict[str, Any] = {
            "name": r.name,
            "group": r.group,
            "is_source": r.is_source,
            "content_type": get_result_content_type(r, cfg),
            "path": r.path,
            "grade": display_grade(r, cfg),
            "total_score": display_total_score(r, cfg),
            "evidence_status": cov_r["evidence_status"],
            "comparable_scope": cov_r["comparable_scope"],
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
        if isinstance(r.relative_to_source, dict):
            rec["rel_tier"] = r.relative_to_source.get("tier", "")
            rec["delta_vs_source"] = r.relative_to_source.get("delta")
            rec["retention_pct"] = r.relative_to_source.get("retention_pct")
        if isinstance(r.defect_attribution, dict) and r.defect_attribution.get("has_source"):
            rec["model_issues"] = " | ".join(x.get("message", "") for x in (r.defect_attribution.get("model_issues") or []))
            rec["source_inherited_issues"] = " | ".join(x.get("message", "") for x in (r.defect_attribution.get("source_inherited") or []))
            rec["model_improved"] = " | ".join(x.get("message", "") for x in (r.defect_attribution.get("model_improved") or []))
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
        "html": html_path,
        "ai_debug_md": ai_md_path,
        "ai_debug_json": ai_json_path,
        "json": json_path,
        "csv": csv_path,
        "xlsx": xlsx_path,
    }
