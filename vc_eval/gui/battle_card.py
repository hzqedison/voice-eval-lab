"""High-DPI full-length comparison battle card renderer (clipboard + PNG export, zero scrollbars)."""

from __future__ import annotations

import io
import sys
from datetime import datetime
from pathlib import Path
from typing import Dict, List, Optional

import matplotlib
import matplotlib.pyplot as plt
import numpy as np
from PySide6.QtCore import QPointF, QRectF, Qt
from PySide6.QtGui import (
    QBrush,
    QColor,
    QFont,
    QFontMetrics,
    QImage,
    QLinearGradient,
    QPainter,
    QPainterPath,
    QPen,
    QPixmap,
)

from .. import __version__
from ..i18n import get_ui_language, tr
from ..scoring import (
    GROUP_META,
    SampleEvalResult,
    are_results_comparable,
    assign_grade,
    build_actionable_recommendations,
    display_grade,
    display_total_score,
    generate_plain_summary,
    get_result_content_type,
    is_result_rank_eligible,
    sort_results_for_display,
)
from .shell import make_brand_badge_pixmap
from .styles import get_current_theme, get_theme_tokens
from .widgets import GOOGLE_PALETTE

matplotlib.rcParams["font.sans-serif"] = [
    "PingFang SC",
    "Hiragino Sans GB",
    "Microsoft YaHei",
    "Yu Gothic",
    "Meiryo",
    "Malgun Gothic",
    "SimHei",
    "DejaVu Sans",
]
matplotlib.rcParams["axes.unicode_minus"] = False


def _fmt_num(val, digits: int = 2) -> str:
    if val is None:
        return "-"
    try:
        return f"{float(val):.{digits}f}"
    except Exception:
        return "-"


def _render_radar_qimage(
    display_rows: List[SampleEvalResult],
    highlight_name: Optional[str] = None,
    width_px: int = 440,
    height_px: int = 278,
    theme: str = "light",
) -> QImage:
    """Render an independent high-DPI radar chart QImage (side-by-side polar + right vertical legend)."""
    tok = get_theme_tokens(theme)
    is_dark = theme == "dark"
    dpi = 120
    fig = plt.Figure(figsize=(width_px / dpi, height_px / dpi), dpi=dpi, facecolor=tok["surface"])
    ax = fig.add_axes([0.16, 0.23, 0.37, 0.54], polar=True)
    ax.set_facecolor(tok["surface"])
    ax.spines["polar"].set_color(tok["hairline_strong"])
    ax.spines["polar"].set_linewidth(0.85)

    short_labels = {
        "naturalness": tr("radar.naturalness"),
        "acoustic": tr("radar.acoustic"),
        "intelligibility": tr("radar.intelligibility"),
        "stability": tr("radar.stability"),
    }
    keys = [k for k, _, _ in GROUP_META]
    labels = [short_labels.get(k, lbl) for k, lbl, _ in GROUP_META]
    angles = np.linspace(0, 2 * np.pi, len(labels), endpoint=False).tolist()
    angles += angles[:1]

    ax.set_theta_offset(np.pi / 2)
    ax.set_theta_direction(-1)
    ax.set_thetagrids(np.degrees(angles[:-1]), labels, fontsize=7.6, fontweight="bold", color=tok["ink_sub"])
    for lbl in ax.get_xticklabels():
        lbl.set_linespacing(1.18)
    ax.tick_params(axis="x", pad=8)
    ax.set_ylim(1.0, 5.0)
    ax.set_yticks([2.0, 3.0, 4.0, 5.0])
    ax.set_yticklabels(["2", "3", "4", "5"], fontsize=6.8, color=tok["ink_muted"])
    ax.grid(color=tok["hairline"], linestyle="-", linewidth=0.65)

    src_rows = [r for r in display_rows if r.is_source]
    vc_rows = [r for r in display_rows if not r.is_source]
    chosen_vcs: List[tuple[int, SampleEvalResult]] = [(i, r) for i, r in enumerate(vc_rows[:4])]
    if highlight_name:
        for i, r in enumerate(vc_rows[4:], start=4):
            if r.name == highlight_name:
                chosen_vcs.append((i, r))
                break

    for r in src_rows:
        vals = [float(r.dim_scores.get(k) or 1.0) for k in keys]
        vals += vals[:1]
        short_n = r.name if len(r.name) <= 11 else (r.name[:10] + "…")
        ax.plot(angles, vals, linestyle="--", linewidth=1.6, color=tok["ink_muted"], label=short_n)

    dark_pal = ["#F2581B", "#4ADE80", "#60A5FA", "#FDA4AF", "#C4B5FD", "#2DD4BF", "#FCD34D", "#A1A1AA"]
    pal = dark_pal if is_dark else GOOGLE_PALETTE
    for vc_idx, r in chosen_vcs:
        vals = [float(r.dim_scores.get(k) or 1.0) for k in keys]
        vals += vals[:1]
        color = pal[vc_idx % len(pal)]
        lw = 2.4 if (highlight_name and r.name == highlight_name) else 1.85
        short_n = r.name if len(r.name) <= 11 else (r.name[:10] + "…")
        ax.plot(angles, vals, linewidth=lw, color=color, label=short_n)
        ax.fill(angles, vals, color=color, alpha=0.14 if is_dark else 0.09)

    handles, leg_labels = ax.get_legend_handles_labels()
    leg = fig.legend(
        handles,
        leg_labels,
        loc="center left",
        bbox_to_anchor=(0.67, 0.50),
        ncol=1,
        frameon=False,
        fontsize=7.6,
        handlelength=1.4,
        handletextpad=0.45,
        labelspacing=0.68,
    )
    if leg is not None:
        for txt in leg.get_texts():
            txt.set_color(tok["ink"])
    buf = io.BytesIO()
    fig.savefig(buf, format="png", dpi=dpi, facecolor=tok["surface"])
    plt.close(fig)
    img = QImage()
    img.loadFromData(buf.getvalue(), "PNG")
    return img


def render_comparison_card_pixmap(
    results: List[SampleEvalResult],
    cfg: dict,
    weight_pill_text: str = "",
    highlight_name: Optional[str] = None,
    width: int = 1160,
    theme: Optional[str] = None,
) -> QPixmap:
    """Render a full-length HD Laboratory Acoustic Certificate (Light Swiss Ceramic or Dark Obsidian)."""
    t_name = "dark" if str(theme or get_current_theme()).strip().lower() == "dark" else "light"
    tok = get_theme_tokens(t_name)
    is_dark = t_name == "dark"
    dark_pal = ["#F2581B", "#4ADE80", "#60A5FA", "#FDA4AF", "#C4B5FD", "#2DD4BF", "#FCD34D", "#A1A1AA"]
    pal = dark_pal if is_dark else GOOGLE_PALETTE

    src_rows = [r for r in results if r.is_source]
    vc_ranked = sort_results_for_display([r for r in results if not r.is_source], cfg)
    display_rows = src_rows + vc_ranked
    src_by_ct = {get_result_content_type(r, cfg): r for r in src_rows}
    src_ref = src_rows[0] if src_rows else None
    summary = generate_plain_summary(results, cfg)
    is_mixed_dom = bool(summary.get("is_mixed_domains"))
    eligible_vcs = [r for r in vc_ranked if is_result_rank_eligible(r, cfg)]
    top_ref = eligible_vcs[0] if (eligible_vcs and not is_mixed_dom) else (src_ref if (not vc_ranked and src_ref is not None and is_result_rank_eligible(src_ref, cfg)) else None)
    headline = str(summary.get("headline") or "Voice Eval Lab")
    bullets = [b.rstrip("。.") for b in summary.get("bullets", [])[:2] if b]
    end_punc = "。" if get_ui_language() == "zh" else "."
    sub_line = ("  ·  ".join(bullets) + end_punc) if bullets else ""
    fair_warns = [fw for fw in summary.get("fairness_warnings", []) if fw.get("severity") == "warning"]
    fair_line = (f"! {fair_warns[0]['message']} — {fair_warns[0]['advice']}") if fair_warns else ""

    # Target sample for bottom priority R&D summary
    target_r = None
    if highlight_name:
        target_r = next((r for r in vc_ranked if r.name == highlight_name), None)
    if target_r is None:
        target_r = eligible_vcs[0] if eligible_vcs else (vc_ranked[0] if vc_ranked else (display_rows[0] if display_rows else None))
    peer_r = next((r for r in eligible_vcs if target_r is not None and r.name != target_r.name and are_results_comparable(target_r, r, cfg)), None)
    target_src_r = src_by_ct.get(get_result_content_type(target_r, cfg)) if target_r is not None else None
    recs = build_actionable_recommendations(target_r, source=target_src_r, peer=peer_r)[:4] if target_r is not None else []

    pad_x = 28
    inner_w = width - pad_x * 2
    row_h = 34
    hdr_h = 36
    table_h = hdr_h + max(1, len(display_rows)) * row_h + 2
    bottom_h = 286 if display_rows else 0

    font_family = "PingFang SC" if sys.platform == "darwin" else "Microsoft YaHei UI"
    mono_family = "JetBrains Mono" if sys.platform == "darwin" else "Consolas"
    f_brand = QFont(font_family, 13, QFont.Bold)
    f_mono_sm = QFont(mono_family, 8, QFont.DemiBold)
    f_mono_score = QFont(mono_family, 15, QFont.Bold)
    f_pill = QFont(font_family, 9, QFont.DemiBold)
    f_title = QFont(font_family, 14, QFont.Bold)
    f_sub = QFont(font_family, 9)
    f_th = QFont(font_family, 9, QFont.Bold)
    f_td = QFont(font_family, 9)
    f_td_bold = QFont(font_family, 9, QFont.Bold)
    f_small = QFont(font_family, 8)

    # Measure wrapped subtitle & optional fairness notice heights dynamically
    sub_rect = QFontMetrics(f_sub).boundingRect(0, 0, inner_w - 150, 200, Qt.TextWordWrap, sub_line)
    sub_h = max(20, sub_rect.height() + 4) if sub_line else 0
    fair_rect = QFontMetrics(f_small).boundingRect(0, 0, inner_w - 20, 120, Qt.TextWordWrap, fair_line)
    fair_h = max(24, fair_rect.height() + 10) if fair_line else 0

    total_h = (
        6  # top precision trim bar
        + 54  # certificate brand & seal header
        + 32  # headline
        + (sub_h + 8 if sub_h else 4)
        + (fair_h + 8 if fair_h else 0)
        + 12
        + table_h
        + (16 + bottom_h if bottom_h else 0)
        + 34  # footer
    )

    pix = QPixmap(width, total_h)
    pix.fill(QColor(tok["canvas"]))

    p = QPainter(pix)
    p.setRenderHint(QPainter.Antialiasing, True)
    p.setRenderHint(QPainter.TextAntialiasing, True)

    # Outer precision studio sheet background
    sheet_r = QRectF(8, 8, width - 16, total_h - 16)
    p.setPen(QPen(QColor(tok["hairline"]), 1.0))
    p.setBrush(QColor(tok["surface"]))
    p.drawRoundedRect(sheet_r, 12.0, 12.0)

    # 1. Top Precision Acoustic Trim (4px: Cobalt -> Gold -> Emerald)
    trim_clip = QPainterPath()
    trim_clip.addRoundedRect(QRectF(8, 8, width - 16, 16), 12.0, 12.0)
    p.save()
    p.setClipPath(trim_clip)
    grad = QLinearGradient(8.0, 8.0, float(width - 8), 8.0)
    grad.setColorAt(0.0, QColor(tok["accent"]))
    grad.setColorAt(0.50, QColor(tok["gold"]))
    grad.setColorAt(1.0, QColor(tok["emerald"]))
    p.fillRect(QRectF(8, 8, width - 16, 4.5), QBrush(grad))
    p.restore()

    # 2. Certificate Header: Brand Badge + Lab ID + Lead Seal + Weight Pill
    y = 22
    badge_pm = make_brand_badge_pixmap(28, t_name)
    p.drawPixmap(int(pad_x), int(y + 2), 28, 28, badge_pm)

    p.setFont(f_brand)
    p.setPen(QColor(tok["ink"]))
    p.drawText(QRectF(pad_x + 38, y, 360, 20), Qt.AlignVCenter | Qt.AlignLeft, f"Voice Eval Lab  v{__version__}")

    now_dt = datetime.now()
    lab_id = f"{tr('card.cert_badge')}  ·  LAB ID VEL-{now_dt.strftime('%Y%m%d-%H%M')}"
    p.setFont(f_mono_sm)
    p.setPen(QColor(tok["ink_muted"]))
    p.drawText(QRectF(pad_x + 38, y + 19, 520, 14), Qt.AlignVCenter | Qt.AlignLeft, lab_id)

    ts_txt = now_dt.strftime("%Y-%m-%d %H:%M")
    p.setFont(f_small)
    p.setPen(QColor(tok["ink_muted"]))
    ts_w = QFontMetrics(f_small).horizontalAdvance(ts_txt) + 8
    p.drawText(QRectF(width - pad_x - ts_w, y + 6, ts_w, 20), Qt.AlignVCenter | Qt.AlignRight, ts_txt)

    if weight_pill_text:
        p.setFont(f_pill)
        fm_pill = QFontMetrics(f_pill)
        max_pill_w = max(120, int(width - pad_x * 2 - ts_w - 300))
        pill_txt = fm_pill.elidedText(weight_pill_text, Qt.ElideRight, max(20, max_pill_w - 22))
        pw = min(max_pill_w, fm_pill.horizontalAdvance(pill_txt) + 22)
        px = width - pad_x - ts_w - pw - 10
        pill_r = QRectF(px, y + 4, pw, 24)
        p.setPen(QPen(QColor(tok["accent_border"]), 1.0))
        p.setBrush(QColor(tok["accent_soft"]))
        p.drawRoundedRect(pill_r, 8.0, 8.0)
        p.setPen(QColor(tok["accent"]))
        p.drawText(pill_r, Qt.AlignCenter, pill_txt)

    y += 46

    # Lead Sample Double-Ring Seal on top-right of headline block
    grade_pal = {
        "S": (tok["emerald"], tok["emerald_soft"], tok["emerald_border"]),
        "A": (tok["accent"], tok["accent_soft"], tok["accent_border"]),
        "B": (tok["gold"], tok["gold_soft"], tok["gold_border"]),
        "C": (tok["crimson"], tok["crimson_soft"], tok["crimson_border"]),
        "N/A": (tok["ink_muted"], tok["inset"], tok["hairline"]),
    }
    seal_reserve = 0
    top_disp_tot = display_total_score(top_ref, cfg) if top_ref is not None else None
    if top_ref is not None and top_disp_tot is not None:
        tg = display_grade(top_ref, cfg)
        s_fg, s_bg, s_ring = grade_pal.get(tg, (tok["ink_muted"], tok["inset"], tok["hairline_strong"]))
        seal_reserve = 148
        seal_d = 42.0
        scx = float(width - pad_x - seal_d * 0.5)
        scy = float(y + 22.0)
        p.setPen(QPen(QColor(s_ring), 1.4))
        p.setBrush(QColor(s_bg))
        p.drawEllipse(QPointF(scx, scy), seal_d * 0.48, seal_d * 0.48)
        dpen = QPen(QColor(s_fg), 1.0, Qt.DashLine)
        dpen.setDashPattern([2.0, 2.5])
        p.setPen(dpen)
        p.setBrush(Qt.NoBrush)
        p.drawEllipse(QPointF(scx, scy), seal_d * 0.37, seal_d * 0.37)
        f_seal = QFont(mono_family, 14, QFont.Bold)
        p.setFont(f_seal)
        p.setPen(QColor(s_fg))
        p.drawText(QRectF(scx - seal_d * 0.5, scy - seal_d * 0.5, seal_d, seal_d), Qt.AlignCenter, tg)

        p.setFont(f_mono_score)
        p.setPen(QColor(tok["ink"]))
        p.drawText(QRectF(scx - 118, scy - 14, 90, 28), Qt.AlignVCenter | Qt.AlignRight, f"{top_disp_tot:.3f}")

    # 3. Headline + subtitle
    p.setFont(f_title)
    p.setPen(QColor(tok["ink"]))
    hl_elided = QFontMetrics(f_title).elidedText(headline, Qt.ElideRight, int(inner_w - seal_reserve))
    p.drawText(QRectF(pad_x, y, inner_w - seal_reserve, 28), Qt.AlignVCenter | Qt.AlignLeft, hl_elided)
    y += 30

    if sub_line:
        p.setFont(f_sub)
        p.setPen(QColor(tok["ink_sub"]))
        p.drawText(QRectF(pad_x, y, inner_w - seal_reserve, sub_h), Qt.AlignLeft | Qt.AlignTop | Qt.TextWordWrap, sub_line)
        y += sub_h + 8
    else:
        y += 6

    if fair_line:
        f_rect = QRectF(pad_x, y, inner_w, fair_h)
        p.setPen(QPen(QColor(tok["gold_border"]), 1.0))
        p.setBrush(QColor(tok["gold_soft"]))
        p.drawRoundedRect(f_rect, 6.0, 6.0)
        p.setFont(f_small)
        p.setPen(QColor(tok["gold"]))
        p.drawText(QRectF(pad_x + 10, y + 4, inner_w - 20, fair_h - 8), Qt.AlignLeft | Qt.AlignVCenter | Qt.TextWordWrap, fair_line)
        y += fair_h + 8

    # 4. Complete Full-Width Ranking Table (ALL N rows, zero scrollbar!)
    tbl_rect = QRectF(pad_x, y, inner_w, table_h)
    tbl_clip = QPainterPath()
    tbl_clip.addRoundedRect(tbl_rect, 10.0, 10.0)
    p.save()
    p.setClipPath(tbl_clip)

    # Column widths matching CompareTab proportions cleanly across 1104px inner_w
    fixed_cols = {0: 76, 2: 66, 3: 84, 4: 84, 5: 84, 6: 84, 7: 96, 8: 152}
    name_w = inner_w - sum(fixed_cols.values())
    col_ws = [fixed_cols[0], name_w, fixed_cols[2], fixed_cols[3], fixed_cols[4], fixed_cols[5], fixed_cols[6], fixed_cols[7], fixed_cols[8]]
    col_xs = []
    cx = float(pad_x)
    for cw in col_ws:
        col_xs.append(cx)
        cx += cw

    # Table Header
    p.fillRect(QRectF(pad_x, y, inner_w, hdr_h), QColor(tok["surface_alt"]))
    hdrs = tr("cmp.rank_headers").split("|")
    p.setFont(f_th)
    p.setPen(QColor(tok["ink_sub"]))
    for c_i, htxt in enumerate(hdrs[:9]):
        align = Qt.AlignVCenter | (Qt.AlignLeft if c_i == 1 else Qt.AlignCenter)
        pad_l = 12 if c_i == 1 else 0
        p.drawText(QRectF(col_xs[c_i] + pad_l, y, col_ws[c_i] - pad_l, hdr_h), align, htxt)
    p.setPen(QPen(QColor(tok["hairline"]), 1.0))
    p.drawLine(int(pad_x), int(y + hdr_h), int(pad_x + inner_w), int(y + hdr_h))

    ry = y + hdr_h
    vc_color_idx = 0
    dom_rank_bc: Dict[str, int] = {}
    top_by_ct_bc: Dict[str, SampleEvalResult] = {}
    for er in eligible_vcs:
        top_by_ct_bc.setdefault(get_result_content_type(er, cfg), er)
    dim_keys = [None, None, None, "naturalness", "acoustic", "intelligibility", "stability", None, None]
    for row_idx, r in enumerate(display_rows):
        r_ct = get_result_content_type(r, cfg)
        r_elig = is_result_rank_eligible(r, cfg)
        disp_tot = display_total_score(r, cfg)
        grade_letter = display_grade(r, cfg)
        if r.is_source:
            rank_str = tr("cmp.rank_source")
        elif r_elig:
            dom_k = r_ct if is_mixed_dom else "all"
            dom_rank_bc[dom_k] = dom_rank_bc.get(dom_k, 0) + 1
            rank_str = f"#{dom_rank_bc[dom_k]}"
        else:
            rank_str = "—"
        dot_hex = tok["ink_muted"] if r.is_source else pal[vc_color_idx % len(pal)]
        if not r.is_source:
            vc_color_idx += 1

        if r.is_source:
            row_bg = QColor(tok["gold_soft"])
        elif r_elig and r is top_ref:
            row_bg = QColor(tok["accent_soft"])
        elif row_idx % 2 == 1:
            row_bg = QColor(tok["surface_alt"])
        else:
            row_bg = QColor(tok["surface"])
        p.fillRect(QRectF(pad_x, ry, inner_w, row_h), row_bg)

        g_fg, g_bg, _g_ring = grade_pal.get(grade_letter, (tok["ink_muted"], tok["inset"], tok["hairline"]))
        same_src_bc = src_by_ct.get(r_ct)
        same_top_bc = top_by_ct_bc.get(r_ct) if is_mixed_dom else top_ref
        if r.is_source:
            delta_txt = tr("cmp.delta_base_src")
        elif not r_elig or disp_tot is None:
            delta_txt = "—"
        elif same_src_bc is not None and are_results_comparable(r, same_src_bc, cfg):
            dv = disp_tot - float(same_src_bc.total_score)
            pct_v = (disp_tot / max(0.01, float(same_src_bc.total_score))) * 100.0
            delta_txt = f"{dv:+.3f} ({pct_v:.0f}%)"
        elif same_top_bc is not None and are_results_comparable(r, same_top_bc, cfg):
            delta_txt = tr("cmp.delta_base_top") if r is same_top_bc else f"{disp_tot - float(same_top_bc.total_score):+.3f}"
        else:
            delta_txt = "—"

        gate_st = str((r.dsp or {}).get("deid_gate_status") or (r.raw_metrics or {}).get("deid_gate_status") or "")
        is_gated = gate_st in ("G1_MILD", "G2_SEVERE")
        gate_lbl = (tr("cmp.deid_badge_g2") if gate_st == "G2_SEVERE" else tr("cmp.deid_badge_g1")) if is_gated else ""

        vals = [
            rank_str,
            r.name,
            grade_letter,
            _fmt_num(r.dim_scores.get("naturalness"), 2),
            _fmt_num(r.dim_scores.get("acoustic"), 2),
            _fmt_num(r.dim_scores.get("intelligibility"), 2),
            _fmt_num(r.dim_scores.get("stability"), 2),
            _fmt_num(disp_tot, 3),
            delta_txt,
        ]
        for c_i, txt in enumerate(vals):
            cell_r = QRectF(col_xs[c_i], ry, col_ws[c_i], row_h)
            if c_i == 1:
                p.setPen(Qt.NoPen)
                p.setBrush(QColor(dot_hex))
                p.drawEllipse(QRectF(cell_r.left() + 10, ry + (row_h - 9) * 0.5, 9, 9))
                pill_reserve = 0.0
                if is_gated:
                    p.setFont(f_small)
                    pill_w = QFontMetrics(f_small).horizontalAdvance(gate_lbl) + 14.0
                    pill_reserve = pill_w + 8.0
                    gp_rect = QRectF(cell_r.right() - pill_w - 8.0, ry + 7.0, pill_w, row_h - 14.0)
                    p.setPen(QPen(QColor(tok["crimson_border"] if gate_st == "G2_SEVERE" else tok["gold_border"]), 1.0))
                    p.setBrush(QColor(tok["crimson_soft"] if gate_st == "G2_SEVERE" else tok["gold_soft"]))
                    p.drawRoundedRect(gp_rect, 7.0, 7.0)
                    p.setPen(QColor(tok["crimson"] if gate_st == "G2_SEVERE" else tok["gold"]))
                    p.drawText(gp_rect, Qt.AlignCenter, gate_lbl)
                is_top = (r_elig and r is top_ref)
                p.setFont(f_td_bold if (is_top or is_gated) else f_td)
                name_fg = QColor(tok["crimson"]) if gate_st == "G2_SEVERE" else (QColor(tok["gold"]) if gate_st == "G1_MILD" else (QColor(tok["accent"]) if is_top else QColor(tok["ink"])))
                p.setPen(name_fg)
                text_r = QRectF(cell_r.left() + 26, ry, max(40.0, cell_r.width() - 32 - pill_reserve), row_h)
                elided = QFontMetrics(p.font()).elidedText(txt, Qt.ElideRight, int(text_r.width()))
                p.drawText(text_r, Qt.AlignVCenter | Qt.AlignLeft, elided)
            elif c_i == 2:
                badge_r = QRectF(cell_r.center().x() - 18, ry + 6, 36, row_h - 12)
                p.setPen(Qt.NoPen)
                p.setBrush(QColor(g_bg))
                p.drawRoundedRect(badge_r, 8.0, 8.0)
                p.setFont(f_td_bold)
                p.setPen(QColor(g_fg))
                p.drawText(badge_r, Qt.AlignCenter, txt)
            else:
                fg = QColor(tok["ink"])
                fnt = f_td
                if c_i == 7 and is_gated:
                    fg = QColor(tok["crimson"] if gate_st == "G2_SEVERE" else tok["gold"])
                    fnt = f_td_bold
                elif c_i in (0, 7) and (r_elig and r is top_ref):
                    fg = QColor(tok["accent"])
                    fnt = f_td_bold
                elif c_i == 7:
                    fnt = f_td_bold
                elif c_i == 8:
                    fnt = f_td_bold
                    if r.is_source:
                        fg = QColor(tok["gold"])
                    elif same_src_bc is not None and disp_tot is not None and are_results_comparable(r, same_src_bc, cfg):
                        dv = disp_tot - float(same_src_bc.total_score)
                        fg = QColor(tok["emerald"] if dv >= -0.05 else (tok["gold"] if dv >= -0.25 else tok["crimson"]))
                elif dim_keys[c_i] is not None and same_src_bc is not None and not r.is_source:
                    v_d = r.dim_scores.get(dim_keys[c_i])
                    s_d = same_src_bc.dim_scores.get(dim_keys[c_i])
                    if v_d is not None and s_d is not None and (float(v_d) - float(s_d)) <= -0.35:
                        fg = QColor(tok["crimson"])
                        fnt = f_td_bold
                p.setFont(fnt)
                p.setPen(fg)
                p.drawText(cell_r, Qt.AlignCenter, txt)

        p.setPen(QPen(QColor(tok["hairline"]), 1.0))
        p.drawLine(int(pad_x), int(ry + row_h), int(pad_x + inner_w), int(ry + row_h))
        ry += row_h

    p.restore()
    p.setPen(QPen(QColor(tok["hairline_strong"]), 1.0))
    p.setBrush(Qt.NoBrush)
    p.drawRoundedRect(tbl_rect, 10.0, 10.0)

    y += table_h + 16

    # 5. Bottom Visual Row: High-DPI Radar + Numbered Studio R&D Takeaways
    if bottom_h > 0:
        radar_w = 446
        radar_rect = QRectF(pad_x, y, radar_w, bottom_h)
        p.setPen(QPen(QColor(tok["hairline"]), 1.0))
        p.setBrush(QColor(tok["surface"]))
        p.drawRoundedRect(radar_rect, 10.0, 10.0)
        radar_img = _render_radar_qimage(display_rows, highlight_name=highlight_name, width_px=radar_w - 8, height_px=bottom_h - 8, theme=t_name)
        if not radar_img.isNull():
            p.drawImage(QRectF(pad_x + 4, y + 4, radar_w - 8, bottom_h - 8), radar_img)

        ins_x = pad_x + radar_w + 16
        ins_w = inner_w - radar_w - 16
        ins_rect = QRectF(ins_x, y, ins_w, bottom_h)
        p.setPen(QPen(QColor(tok["hairline"]), 1.0))
        p.setBrush(QColor(tok["surface_alt"]))
        p.drawRoundedRect(ins_rect, 10.0, 10.0)

        p.setFont(f_th)
        p.setPen(QColor(tok["ink"]))
        tgt_title = f"{tr('cmp.card_takeaways_hdr')} · {target_r.name}" if target_r else tr("cmp.card_takeaways_hdr")
        tgt_elided = QFontMetrics(f_th).elidedText(tgt_title, Qt.ElideRight, int(ins_w - 28))
        p.drawText(QRectF(ins_x + 14, y + 10, ins_w - 28, 22), Qt.AlignVCenter | Qt.AlignLeft, tgt_elided)

        iy = y + 38
        tag_palette = {
            "high": (tok["crimson_soft"], tok["crimson"], tok["crimson_border"]),
            "medium": (tok["gold_soft"], tok["gold"], tok["gold_border"]),
            "strength": (tok["emerald_soft"], tok["emerald"], tok["emerald_border"]),
        }
        max_iy = y + bottom_h - (28 if len(vc_ranked) > 4 else 10)
        for rec_idx, rec in enumerate(recs, start=1):
            if iy + 42 > max_iy:
                break
            sev = str(rec.get("severity", "medium"))
            bg_c, fg_c, bd_c = tag_palette.get(sev, (tok["accent_soft"], tok["accent"], tok["accent_border"]))
            tag_txt = str(rec.get("tag", ""))
            title_txt = str(rec.get("title", ""))
            act_txt = str(rec.get("action", ""))

            p.setFont(f_mono_sm)
            p.setPen(QColor(tok["ink_muted"]))
            p.drawText(QRectF(ins_x + 14, iy, 20, 18), Qt.AlignVCenter | Qt.AlignLeft, f"{rec_idx:02d}")

            p.setFont(f_small)
            fm_small = QFontMetrics(f_small)
            max_tw = max(92, min(186, int(ins_w * 0.40)))
            tw = min(max_tw, fm_small.horizontalAdvance(tag_txt) + 14)
            tr_box = QRectF(ins_x + 36, iy, tw, 18)
            p.setPen(QPen(QColor(bd_c), 0.9))
            p.setBrush(QColor(bg_c))
            p.drawRoundedRect(tr_box, 5.0, 5.0)
            p.setPen(QColor(fg_c))
            p.drawText(tr_box, Qt.AlignCenter, fm_small.elidedText(tag_txt, Qt.ElideRight, int(tw - 6)))

            p.setFont(f_td_bold)
            p.setPen(QColor(tok["ink"]))
            t_elided = QFontMetrics(f_td_bold).elidedText(title_txt, Qt.ElideRight, int(ins_w - tw - 58))
            p.drawText(QRectF(ins_x + 36 + tw + 8, iy - 1, ins_w - tw - 58, 20), Qt.AlignVCenter | Qt.AlignLeft, t_elided)

            p.setFont(f_small)
            p.setPen(QColor(tok["ink_sub"]))
            a_elided = QFontMetrics(f_small).elidedText(f"→ {act_txt}", Qt.ElideRight, int(ins_w - 50))
            p.drawText(QRectF(ins_x + 36, iy + 20, ins_w - 50, 18), Qt.AlignVCenter | Qt.AlignLeft, a_elided)
            iy += 52

        if len(vc_ranked) > 4:
            shown_n = 4 + (1 if (highlight_name and any(r.name == highlight_name for r in vc_ranked[4:])) else 0)
            p.setFont(f_small)
            p.setPen(QColor(tok["ink_muted"]))
            p.drawText(
                QRectF(ins_x + 14, y + bottom_h - 24, ins_w - 28, 18),
                Qt.AlignVCenter | Qt.AlignLeft,
                tr("radar.top_n_note", shown=shown_n, total=len(vc_ranked)),
            )

        y += bottom_h + 10

    # 6. Subtle Footer
    p.setFont(f_small)
    p.setPen(QColor(tok["ink_muted"]))
    p.drawText(
        QRectF(pad_x, total_h - 32, inner_w, 18),
        Qt.AlignVCenter | Qt.AlignRight,
        tr("cmp.card_footer", ver=__version__, n=len(display_rows)),
    )
    p.end()
    return pix
