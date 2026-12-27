"""Self-contained zero-CDN Interactive HTML Battle Report (radar + matrix + Pareto + embedded A/B player)."""

from __future__ import annotations

import base64
import html as html_lib
import io
import json
import math
from datetime import datetime
from pathlib import Path
from typing import Any, Dict, List, Optional

import numpy as np
import soundfile as sf

from .audio_io import load_audio_single, resample_deterministic
from .diagnostics_ai import detect_timeline_anomalies
from .engines import get_all_plugins, get_score_columns
from .i18n import get_ui_language, localize_diagnostics, resolve_speech_language, tr, tr_score_col
from .scoring import (
    GROUP_META,
    SampleEvalResult,
    display_grade,
    display_total_score,
    generate_plain_summary,
    get_result_content_type,
    is_result_rank_eligible,
    sort_results_for_display,
)


def _encode_audio_data_uri(path_str: str, max_sec: float = 12.0) -> Optional[str]:
    p = Path(path_str)
    if not p.is_file():
        return None
    try:
        wav_24k, _ = load_audio_single(str(p), target_sr=24000)
        max_len = int(max(1.0, float(max_sec)) * 24000)
        if len(wav_24k) > max_len:
            wav_24k = wav_24k[:max_len]

        # Prefer lightweight MP3 via PyAV to keep standalone HTML file compact
        try:
            import av

            buf = io.BytesIO()
            with av.open(buf, mode="w", format="mp3") as container:
                stream = container.add_stream("libmp3lame", rate=24000)
                stream.layout = "mono"
                stream.bit_rate = 96000
                pcm16 = (np.clip(wav_24k, -1.0, 1.0) * 32767.0).astype(np.int16)[None, :]
                frame = av.AudioFrame.from_ndarray(pcm16, format="s16", layout="mono")
                frame.sample_rate = 24000
                for pkt in stream.encode(frame):
                    container.mux(pkt)
                for pkt in stream.encode(None):
                    container.mux(pkt)
            raw = buf.getvalue()
            if len(raw) > 256:
                return "data:audio/mpeg;base64," + base64.b64encode(raw).decode("ascii")
        except Exception:
            pass

        wav_16k = resample_deterministic(wav_24k, 24000, 16000)
        buf_w = io.BytesIO()
        sf.write(buf_w, wav_16k, 16000, format="WAV", subtype="PCM_16")
        return "data:audio/wav;base64," + base64.b64encode(buf_w.getvalue()).decode("ascii")
    except Exception:
        return None


def _build_radar_svg(samples: List[SampleEvalResult]) -> str:
    colors = ["#1A73E8", "#0F9D58", "#F4B400", "#EA4335", "#9334E6"]
    cx, cy, rad = 165.0, 155.0, 108.0
    axes = [
        (tr("grp.naturalness"), "naturalness", -math.pi / 2),
        (tr("grp.acoustic"), "acoustic", 0.0),
        (tr("grp.intelligibility"), "intelligibility", math.pi / 2),
        (tr("grp.stability"), "stability", math.pi),
    ]
    parts = [f'<svg viewBox="0 0 330 315" width="330" height="315" style="max-width:100%;">']
    for lvl in (1, 2, 3, 4, 5):
        r = rad * lvl / 5.0
        pts = " ".join(f"{cx + r * math.cos(a):.1f},{cy + r * math.sin(a):.1f}" for _, _, a in axes)
        parts.append(f'<polygon points="{pts}" fill="none" stroke="#DADCE0" stroke-width="1"/>')
    for lbl, _, a in axes:
        x2, y2 = cx + rad * math.cos(a), cy + rad * math.sin(a)
        lx, ly = cx + (rad + 18) * math.cos(a), cy + (rad + 18) * math.sin(a)
        parts.append(f'<line x1="{cx}" y1="{cy}" x2="{x2:.1f}" y2="{y2:.1f}" stroke="#DADCE0" stroke-width="1"/>')
        anc = "middle" if abs(math.cos(a)) < 0.2 else ("start" if math.cos(a) > 0 else "end")
        parts.append(
            f'<text x="{lx:.1f}" y="{ly + 4:.1f}" text-anchor="{anc}" font-size="11" fill="#3C4043" font-weight="600">{html_lib.escape(lbl)}</text>'
        )

    for idx, r_item in enumerate(samples[:5]):
        c = "#80868B" if r_item.is_source else colors[idx % len(colors)]
        dash = ' stroke-dasharray="4 3"' if r_item.is_source else ""
        pts = []
        for _, key, a in axes:
            val = float(r_item.dim_scores.get(key) or 0.0)
            rr = rad * max(0.0, min(5.0, val)) / 5.0
            pts.append(f"{cx + rr * math.cos(a):.1f},{cy + rr * math.sin(a):.1f}")
        parts.append(
            f'<polygon points="{" ".join(pts)}" fill="{c}" fill-opacity="0.14" stroke="{c}" stroke-width="2.2"{dash}/>'
        )
    parts.append("</svg>")
    return "".join(parts)


def _cell_bg(val: Optional[float]) -> str:
    if val is None:
        return "#F8F9FA"
    v = float(val)
    if v >= 4.20:
        return "#D1FAE5"
    if v >= 3.70:
        return "#E8F0FE"
    if v >= 3.20:
        return "#FEF7E0"
    return "#FCE8E6"


def build_interactive_html_report(
    results: List[SampleEvalResult],
    cfg: dict,
    ref_text: Optional[str] = None,
    source_path: Optional[str] = None,
    batch_analytics: Optional[Dict[str, Any]] = None,
    embed_audio: bool = True,
    max_embed_sec: float = 12.0,
) -> str:
    """Build standalone interactive HTML battle report usable offline by global teams."""
    ui_lang = get_ui_language()
    lang_eval = resolve_speech_language(str(cfg.get("runtime", {}).get("language", "auto")))
    voip = str(cfg.get("runtime", {}).get("voip_profile", "none"))
    src_rows = [r for r in results if r.is_source]
    vc_ranked = sort_results_for_display([r for r in results if not r.is_source], cfg)

    all_cts = {get_result_content_type(r, cfg) for r in (src_rows + vc_ranked)}
    has_mixed_ct = len(all_cts) > 1
    if has_mixed_ct:
        sp_n = sum(1 for r in vc_ranked if get_result_content_type(r, cfg) != "singing")
        sg_n = sum(1 for r in vc_ranked if get_result_content_type(r, cfg) == "singing")
        ctype = f"mixed ({sp_n} speech + {sg_n} singing)"
    else:
        ctype = next(iter(all_cts)) if all_cts else str(cfg.get("runtime", {}).get("content_type", "speech")).lower()
    summary = generate_plain_summary(results, cfg)
    all_plugins = get_all_plugins()
    all_rows = src_rows + vc_ranked
    cols = [c for c in get_score_columns() if any(r.engine_scores.get(c.key) is not None for r in all_rows)]
    if not cols:
        cols = get_score_columns()
    active_keys = {c.key for c in cols}
    n_active = len([p for p in all_plugins if any(c.key in active_keys for c in p.spec.score_columns)]) or len(all_plugins)
    n_plugins = len(all_plugins)

    t_title = f"Voice Eval Lab Battle Report ({n_active} Active / {n_plugins} Registered)"
    t_sub = (
        f"Generated: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')} · Domain: {ctype} · Speech Lang: {lang_eval} · VoIP Link: {voip}"
        + (f" · Ref Text: {html_lib.escape(ref_text[:60])}" if ref_text else "")
    )

    radar_svg = _build_radar_svg(src_rows[:1] + vc_ranked[:4])

    score_rows_html = []
    dom_rank_html: Dict[str, int] = {}
    for r in src_rows + vc_ranked:
        if r.is_source:
            rank_lbl = tr("diag.src_badge")
        elif is_result_rank_eligible(r, cfg):
            dom_k = get_result_content_type(r, cfg) if has_mixed_ct else "all"
            dom_rank_html[dom_k] = dom_rank_html.get(dom_k, 0) + 1
            rank_lbl = (
                f"{tr('cmp.type_badge_singing') if dom_k == 'singing' else tr('cmp.type_badge_speech')} #{dom_rank_html[dom_k]}"
                if has_mixed_ct
                else f"#{dom_rank_html[dom_k]}"
            )
        else:
            rank_lbl = "—"
        dsp = r.dsp or {}
        gate_st = str(dsp.get("deid_gate_status") or "")
        raw_tot = dsp.get("raw_total_score")
        gate_html = ""
        disp_tot = display_total_score(r, cfg)
        disp_grd = display_grade(r, cfg)
        tot_cell = f"<b>{disp_tot:.4f}</b>" if disp_tot is not None else "<span class='muted'>N/A</span>"
        if gate_st in ("G1_MILD", "G2_SEVERE"):
            g_cls = "gate-g2" if gate_st == "G2_SEVERE" else "gate-g1"
            g_lbl = tr("cmp.deid_badge_g2") if gate_st == "G2_SEVERE" else tr("cmp.deid_badge_g1")
            raw_tip = f"Pre-cap raw score: {float(raw_tot):.4f}" if raw_tot is not None else gate_st
            gate_html = f" <span class='gate-pill {g_cls}' title='{html_lib.escape(raw_tip)}'>{html_lib.escape(g_lbl)}</span>"
            if raw_tot is not None and disp_tot is not None:
                tot_cell = f"<b style='color:#C5221F;' title='{html_lib.escape(raw_tip)}'>{disp_tot:.4f}</b> <span class='muted'>({float(raw_tot):.2f})</span>"
        score_rows_html.append(
            "<tr>"
            f"<td><b>{html_lib.escape(rank_lbl)}</b></td>"
            f"<td>{html_lib.escape(r.name)}{gate_html}</td>"
            f"<td><span class='pill'>{html_lib.escape(disp_grd)}</span></td>"
            f"<td>{r.dim_scores.get('naturalness', '-')}</td>"
            f"<td>{r.dim_scores.get('acoustic', '-')}</td>"
            f"<td>{r.dim_scores.get('intelligibility', '-')}</td>"
            f"<td>{r.dim_scores.get('stability', '-')}</td>"
            f"<td>{tot_cell}</td>"
            f"<td>{float(dsp.get('metallic_harshness_index') or 0.0):.1f}</td>"
            f"<td>{float(dsp.get('chunk_pumping_index') or 0.0):.1f}</td>"
            f"<td>{float(dsp.get('cpps_db') or 0.0):.1f}</td>"
            f"<td>{int(dsp.get('pitch_glitch_count') or 0)}</td>"
            f"<td>{int(dsp.get('chunk_click_count') or 0)}</td>"
            "</tr>"
        )

    eng_headers = "".join(
        f"<th>{html_lib.escape(tr_score_col(c.key, c.header, c.tooltip)[0])}</th>" for c in cols
    )
    eng_rows_html = []
    for r in (src_rows + vc_ranked)[:24]:
        cells = []
        for c in cols:
            val = r.engine_scores.get(c.key)
            txt = f"{val:.2f}" if val is not None else "-"
            cells.append(f"<td style='background:{_cell_bg(val)};'>{txt}</td>")
        eng_rows_html.append(f"<tr><td><b>{html_lib.escape(r.name)}</b></td>{''.join(cells)}</tr>")

    # Optional Batch Breakdown Matrix & Pareto section
    batch_html = ""
    if batch_analytics and batch_analytics.get("condition_matrix"):
        sys_names = [s["system"] for s in batch_analytics.get("system_summary", [])]
        mat_rows = []
        for cond, mp in batch_analytics["condition_matrix"].items():
            cs = "".join(
                f"<td style='background:{_cell_bg(mp.get(sn))};'>{mp[sn]:.3f}</td>" if mp.get(sn) is not None else "<td>-</td>"
                for sn in sys_names
            )
            mat_rows.append(f"<tr><td><b>{html_lib.escape(cond)}</b></td>{cs}</tr>")
        for lng, mp in batch_analytics.get("language_matrix", {}).items():
            if lng == "unknown":
                continue
            cs = "".join(
                f"<td style='background:{_cell_bg(mp.get(sn))};'>{mp[sn]:.3f}</td>" if mp.get(sn) is not None else "<td>-</td>"
                for sn in sys_names
            )
            mat_rows.append(f"<tr><td><i>Lang:{html_lib.escape(lng)}</i></td>{cs}</tr>")
        for bkt, mp in batch_analytics.get("bucket_matrix", {}).items():
            if bkt == "Unspecified":
                continue
            cs = "".join(
                f"<td style='background:{_cell_bg(mp.get(sn))};'>{mp[sn]:.3f}</td>" if mp.get(sn) is not None else "<td>-</td>"
                for sn in sys_names
            )
            mat_rows.append(f"<tr><td><i>Bucket:{html_lib.escape(bkt)}</i></td>{cs}</tr>")
        has_mixed_dom = bool(batch_analytics.get("has_mixed_domains"))
        has_src_base = bool(batch_analytics.get("has_source_baseline"))
        pareto_rows = []
        for s in batch_analytics.get("system_summary", []):
            lat_s = f"{s['avg_latency_ms']:.1f}ms ({s['latency_grade']})" if s.get("avg_latency_ms") is not None else "-"
            cpu_s = f"{s['cpu_avg_pct']:.1f}%" if s.get("cpu_avg_pct") is not None else "-"
            star = " ★ Pareto" if s.get("is_pareto") else ""
            g4_s = f"{float(s['dim_stability']):.3f}" if s.get("dim_stability") is not None else "-"
            g1c = int(s.get("deid_g1_count") or 0)
            g2c = int(s.get("deid_g2_count") or 0)
            deid_s = f"<span class='gate-pill {'gate-g2' if g2c else ('gate-g1' if g1c else 'gate-pass')}'>{g1c} G1 / {g2c} G2</span>"
            s8_p = s.get("s8_hallucination_pct")
            s8_s = f"{float(s8_p):.1f}%" if s8_p is not None else "-"
            dom_cells = ""
            if has_mixed_dom:
                sp_m = f"{float(s['speech_mean_score']):.3f}" if s.get("speech_mean_score") is not None else "-"
                sg_m = f"{float(s['singing_mean_score']):.3f}" if s.get("singing_mean_score") is not None else "-"
                dom_cells = f"<td>{sp_m}</td><td>{sg_m}</td>"
            rel_cell = ""
            if has_src_base:
                if s.get("avg_retention_pct") is not None and s.get("rel_tier"):
                    t_lbl = html_lib.escape(tr(f"rel.tier_{s['rel_tier']}"))
                    rel_cell = f"<td>{t_lbl} {float(s['avg_retention_pct']):.0f}% ({float(s['avg_delta_vs_source']):+.2f})</td>"
                else:
                    rel_cell = "<td>-</td>"
            rk_disp = f"#{s['rank']}" if s.get("rank") is not None else "—"
            tot_disp = f"<b>{float(s['total_score']):.4f}</b>" if s.get("total_score") is not None else "<span class='muted'>N/A</span>"
            pareto_rows.append(
                f"<tr><td>{rk_disp}</td><td><b>{html_lib.escape(s['system'])}</b>{star}</td>"
                f"<td>{s['count']}</td><td>{g4_s}</td>{dom_cells}<td>{tot_disp}</td>{rel_cell}"
                f"<td>{deid_s}</td><td>{s8_s}</td><td>{lat_s}</td><td>{cpu_s}</td></tr>"
            )
        sig_html = ""
        pw_sig = batch_analytics.get("pairwise_significance") or []
        if pw_sig:
            sig_rows = []
            for ps in pw_sig:
                p_adj = float(ps.get("wilcoxon_p_adj", ps.get("wilcoxon_p", 1.0)))
                is_prac = bool(ps.get("practical_significant"))
                is_sig = bool(ps.get("significant_p05"))
                is_low_p = bool(ps.get("underpowered_n_lt_6"))
                if is_prac:
                    verdict_badge = "<span class='gate-pill gate-pass'>SIG · PRACTICAL</span>"
                elif is_sig:
                    verdict_badge = "<span class='pill'>p_adj &lt; 0.05</span>"
                elif is_low_p:
                    verdict_badge = "<span class='gate-pill gate-g1'>Low Power (N&lt;6)</span>"
                else:
                    verdict_badge = "<span class='muted'>n.s.</span>"
                sig_rows.append(
                    f"<tr><td><b>{html_lib.escape(ps['sys_a'])}</b> vs <b>{html_lib.escape(ps['sys_b'])}</b></td>"
                    f"<td>{ps['n_paired']}</td><td>{ps['mean_diff']:+.4f}</td>"
                    f"<td>[{ps['ci95_low']:+.4f}, {ps['ci95_high']:+.4f}]</td>"
                    f"<td><code>{ps['wilcoxon_p']:.4f}</code></td>"
                    f"<td><code>{p_adj:.4f}</code></td>"
                    f"<td>{verdict_badge}</td>"
                    f"<td>{ps['wins_a']}W / {ps['ties']}T / {ps['losses_a']}L</td></tr>"
                )
            sig_html = (
                "<h3 style='margin-top:14px;'>Paired Wilcoxon Significance (Holm-Bonferroni) &amp; 95% Bootstrap CI</h3>"
                "<table><thead><tr><th>Pair</th><th>N</th><th>Mean Δ</th><th>95% CI</th><th>Raw p</th><th>Holm p_adj</th><th>Verdict</th><th>W / T / L</th></tr></thead>"
                f"<tbody>{''.join(sig_rows)}</tbody></table>"
            )
        s8_html = ""
        s8_rows_data = batch_analytics.get("noise_hallucination_summary") or []
        if s8_rows_data:
            s8_rows = "".join(
                f"<tr><td><b>{html_lib.escape(row['system'])}</b></td><td>{row['s8_count']}</td>"
                f"<td>{row['avg_hallucination_voiced_pct']:.2f}%</td><td>{row['avg_false_trigger_sec']:.3f}s</td>"
                f"<td>{row['max_false_trigger_peak_db']:.1f} dB</td>"
                f"<td><span class='gate-pill {'gate-pass' if row.get('pass_clean') else 'gate-g2'}'>{'PASS' if row.get('pass_clean') else 'TRIGGERED'}</span></td></tr>"
                for row in s8_rows_data
            )
            s8_html = (
                "<h3 style='margin-top:14px;'>S8 Noise-Only Anti-Hallucination</h3>"
                "<table><thead><tr><th>System</th><th>S8 Clips</th><th>Voiced Halluc %</th><th>False Trigger</th><th>Peak dBFS</th><th>Status</th></tr></thead>"
                f"<tbody>{s8_rows}</tbody></table>"
            )
        dom_hdrs = "<th>Speech Mean</th><th>Singing Mean</th>" if has_mixed_dom else ""
        rel_hdr = "<th>vs Source</th>" if has_src_base else ""
        batch_html = f"""
        <div class="card">
          <h2>Batch Matrix, Gate Audit &amp; Pareto Perf</h2>
          <table><thead><tr><th>Rank</th><th>System</th><th>Clips</th><th>G4 Stab</th>{dom_hdrs}<th>Total</th>{rel_hdr}<th>De-ID Gate</th><th>S8 Halluc</th><th>Latency</th><th>CPU</th></tr></thead>
          <tbody>{''.join(pareto_rows)}</tbody></table>
          <h3 style="margin-top:14px;">Condition / Language / Bucket Breakdown</h3>
          <table><thead><tr><th>Slice</th>{''.join(f'<th>{html_lib.escape(sn)}</th>' for sn in sys_names)}</tr></thead>
          <tbody>{''.join(mat_rows)}</tbody></table>
          {sig_html}
          {s8_html}
        </div>
        """

    # Diagnostic attribution cards (always rendered) + optional embedded A/B audio deck
    audition_cards: List[str] = []
    if results:
        src_by_ct_html: Dict[str, SampleEvalResult] = {get_result_content_type(s, cfg): s for s in src_rows}
        for idx, r in enumerate((src_rows[:1] + vc_ranked[:5])):
            uri = (_encode_audio_data_uri(r.path, max_sec=max_embed_sec) if (embed_audio and r.path) else None)
            r_ct = get_result_content_type(r, cfg)
            aid = f"aud_{idx}"
            if embed_audio:
                anoms = detect_timeline_anomalies(
                    r,
                    content_type=r_ct,
                    source_ref=None if r.is_source else src_by_ct_html.get(r_ct),
                )[:6]
                pills = "".join(
                    f"<button class='anom-btn' onclick=\"seekPlay('{aid}', {float(a.get('start_sec', 0.0)):.2f})\">"
                    f"{'ℹ' if a.get('origin') == 'source_inherited' else '⚠'} {float(a.get('start_sec', 0.0)):.1f}s · {html_lib.escape(str(a.get('type', ''))[:24])}</button>"
                    for a in anoms
                )
            else:
                pills = ""
            audio_tag = (
                f"<audio id='{aid}' controls preload='none' src='{uri}'></audio>"
                if uri
                else ("<em>Audio file not embedded</em>" if embed_audio else "")
            )
            attr_h = r.defect_attribution if (not r.is_source and isinstance(r.defect_attribution, dict)) else None
            if attr_h is not None:
                lbl_m = "模型" if ui_lang == "zh" else "Model"
                lbl_u = "未归因" if ui_lang == "zh" else "Unattributed"
                lbl_s = "原声" if ui_lang == "zh" else "Source"
                m_msgs = localize_diagnostics([str(x.get("message", "")) for x in (attr_h.get("model_issues") or [])[:4]])
                u_msgs = localize_diagnostics([str(x.get("message", "")) for x in (attr_h.get("unattributed_or_unknown") or [])[:4]])
                s_msgs = localize_diagnostics([str(x.get("message", "")) for x in (attr_h.get("source_inherited") or [])[:3]])
                m_li = "".join(f"<li><b>[{lbl_m}]</b> {html_lib.escape(m)}</li>" for m in m_msgs)
                u_li = "".join(f"<li class='muted'><b>[{lbl_u}]</b> {html_lib.escape(m)}</li>" for m in u_msgs)
                s_li = "".join(f"<li class='muted'>[{lbl_s}] {html_lib.escape(m)}</li>" for m in s_msgs)
                diags = m_li + u_li + s_li
            else:
                loc_d = localize_diagnostics([str(d) for d in (r.diagnostics or [])[:4]])
                diags = "".join(f"<li>{html_lib.escape(d)}</li>" for d in loc_d)
            rel_h = r.relative_to_source if isinstance(r.relative_to_source, dict) else None
            rel_badge_h = (
                f" <span class='pill'>{html_lib.escape(tr(rel_h['label_key']))} ({rel_h['delta']:+.3f})</span>"
                if rel_h
                else ""
            )
            disp_tot_a = display_total_score(r, cfg)
            disp_grd_a = display_grade(r, cfg)
            score_pill_a = f"{disp_grd_a} · {disp_tot_a:.3f}" if disp_tot_a is not None else disp_grd_a
            audition_cards.append(
                f"<div class='aud-card'>"
                f"<div class='aud-head'><b>{html_lib.escape(r.name)}</b> <span class='pill'>{html_lib.escape(score_pill_a)}</span>{rel_badge_h}</div>"
                f"{audio_tag}"
                f"<div class='anom-row'>{pills}</div>"
                + (f"<ul class='diag-list'>{diags}</ul>" if diags else "")
                + "</div>"
            )

    recs_html = "".join(
        f"<div class='rec'><b>[{html_lib.escape(str(rc.get('tag', '')))}] {html_lib.escape(str(rc.get('title', '')))}</b>"
        f" — <span class='muted'>{html_lib.escape(str(rc.get('evidence', '')))}</span>"
        f"<div>→ {html_lib.escape(str(rc.get('action', '')))}</div></div>"
        for rc in summary.get("recommendations", [])
    )

    fair_warns = [fw for fw in summary.get("fairness_warnings", []) if fw.get("severity") == "warning"]
    fair_banner_html = ""
    if fair_warns:
        fw_lines = "".join(f"<div>⚠ {html_lib.escape(fw['message'])}</div>" for fw in fair_warns)
        fair_banner_html = (
            f"<div class='fair-banner'>{fw_lines}"
            f"<div class='muted' style='color:#7C4A03;margin-top:4px;'>{html_lib.escape(fair_warns[0]['advice'])}</div></div>"
        )

    return f"""<!DOCTYPE html>
<html lang="{html_lib.escape(ui_lang)}">
<head>
<meta charset="utf-8"/>
<meta name="viewport" content="width=device-width, initial-scale=1.0"/>
<title>{html_lib.escape(t_title)}</title>
<style>
  body {{ font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, sans-serif; background:#F8F9FA; color:#202124; margin:0; padding:20px; }}
  .wrap {{ max-width: 1220px; margin: 0 auto; }}
  .hero {{ background:#fff; border:1px solid #DADCE0; border-radius:14px; padding:18px 22px; margin-bottom:16px; }}
  .hero h1 {{ margin:0 0 6px; font-size:20px; color:#1A73E8; }}
  .headline {{ font-size:16px; font-weight:700; margin:8px 0 4px; }}
  .muted {{ color:#5F6368; font-size:12.5px; }}
  .grid2 {{ display:grid; grid-template-columns: 350px 1fr; gap:16px; margin-bottom:16px; }}
  @media (max-width: 900px) {{ .grid2 {{ grid-template-columns: 1fr; }} }}
  .card {{ background:#fff; border:1px solid #DADCE0; border-radius:12px; padding:16px; margin-bottom:16px; overflow-x:auto; }}
  .card h2 {{ margin:0 0 12px; font-size:15px; color:#202124; }}
  table {{ width:100%; border-collapse:collapse; font-size:12.5px; }}
  th, td {{ border-bottom:1px solid #E8EAED; padding:7px 8px; text-align:center; white-space:nowrap; }}
  th {{ background:#F8F9FA; color:#3C4043; font-weight:600; }}
  td:first-child, th:first-child {{ text-align:left; }}
  .pill {{ background:#E8F0FE; color:#1967D2; border-radius:999px; padding:2px 8px; font-weight:700; font-size:11.5px; }}
  .gate-pill {{ border-radius:999px; padding:2px 7px; font-weight:700; font-size:11px; margin-left:4px; }}
  .gate-g2 {{ background:#FCE8E6; color:#C5221F; border:1px solid #F6AEA9; }}
  .gate-g1 {{ background:#FEF7E0; color:#B06000; border:1px solid #FDD663; }}
  .gate-pass {{ background:#E6F4EA; color:#137333; border:1px solid #A8DAB5; }}
  .fair-banner {{ margin-top:10px; padding:10px 12px; border-radius:8px; background:#FEF7E0; border:1px solid #FDD663; color:#8A4B00; font-size:12.5px; font-weight:600; }}
  .aud-card {{ border:1px solid #E8EAED; border-radius:10px; padding:12px; margin-bottom:10px; background:#FCFDFE; }}
  .aud-head {{ display:flex; justify-content:space-between; align-items:center; margin-bottom:8px; }}
  audio {{ width:100%; height:36px; }}
  .anom-row {{ display:flex; flex-wrap:wrap; gap:6px; margin-top:8px; }}
  .anom-btn {{ background:#FEF7E0; color:#B06000; border:1px solid #FDD663; border-radius:999px; padding:3px 10px; font-size:11.5px; cursor:pointer; }}
  .anom-btn:hover {{ background:#FCE8E6; color:#C5221F; }}
  .rec {{ border-left:3px solid #1A73E8; background:#F8F9FA; padding:8px 12px; border-radius:6px; margin-bottom:8px; font-size:13px; }}
  .diag-list {{ margin:6px 0 0; padding-left:18px; color:#C5221F; font-size:12px; }}
</style>
</head>
<body>
<div class="wrap">
  <div class="hero">
    <h1>{html_lib.escape(t_title)}</h1>
    <div class="muted">{html_lib.escape(t_sub)}</div>
    <div class="headline">{html_lib.escape(summary['headline'])}</div>
    <div class="muted">{' · '.join(html_lib.escape(b) for b in summary.get('bullets', []))}</div>
    {fair_banner_html}
  </div>
  <div class="grid2">
    <div class="card" style="display:flex;align-items:center;justify-content:center;">{radar_svg}</div>
    <div class="card">
      <h2>4-Group Scoreboard &amp; Defect Telemetry</h2>
      <table>
        <thead><tr><th>Rank</th><th>Sample</th><th>Grade</th><th>Nat</th><th>Aco</th><th>Intg</th><th>Stab</th><th>Total</th><th>Metal</th><th>Pump</th><th>CPPS</th><th>F0-Jump</th><th>Clicks</th></tr></thead>
        <tbody>{''.join(score_rows_html)}</tbody>
      </table>
    </div>
  </div>
  <div class="card">
    <h2>{n_active}-Engine Normalized Heatmap (1.0 - 5.0)</h2>
    <table>
      <thead><tr><th>Sample</th>{eng_headers}</tr></thead>
      <tbody>{''.join(eng_rows_html)}</tbody>
    </table>
  </div>
  {batch_html}
  {f'<div class="card"><h2>{"Interactive A/B Audition &amp; Click-to-Seek Anomalies" if embed_audio else ("诊断与问题归因" if ui_lang == "zh" else "Diagnostics &amp; Defect Attribution")}</h2>{"".join(audition_cards)}</div>' if audition_cards else ''}
  <div class="card">
    <h2>R&amp;D Recommendations</h2>
    {recs_html or '<div class="muted">No critical alerts.</div>'}
  </div>
</div>
<script>
function seekPlay(id, t) {{
  var el = document.getElementById(id);
  if (!el) return;
  document.querySelectorAll('audio').forEach(function(a) {{ if (a !== el) a.pause(); }});
  el.currentTime = Math.max(0, t);
  el.play();
}}
</script>
</body>
</html>
"""
