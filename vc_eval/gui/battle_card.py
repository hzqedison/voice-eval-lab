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
from PySide6.QtCore import QRectF, Qt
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
    assign_grade,
    build_actionable_recommendations,
    generate_plain_summary,
)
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
) -> QImage:
    """Render an independent high-DPI radar chart QImage (side-by-side polar + right vertical legend)."""
    dpi = 120
    fig = plt.Figure(figsize=(width_px / dpi, height_px / dpi), dpi=dpi, facecolor="#FFFFFF")
    ax = fig.add_axes([0.16, 0.23, 0.37, 0.54], polar=True)
    ax.spines["polar"].set_color("#DADCE0")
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
    ax.set_thetagrids(np.degrees(angles[:-1]), labels, fontsize=7.6, fontweight="bold", color="#3C4043")
    for lbl in ax.get_xticklabels():
        lbl.set_linespacing(1.18)
    ax.tick_params(axis="x", pad=6)
    ax.set_ylim(1.0, 5.0)
    ax.set_yticks([2.0, 3.0, 4.0, 5.0])
    ax.set_yticklabels(["2", "3", "4", "5"], fontsize=6.8, color="#80868B")
    ax.grid(color="#E8EAED", linestyle="-", linewidth=0.65)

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
        ax.plot(angles, vals, linestyle="--", linewidth=1.6, color="#80868B", label=short_n)

    for vc_idx, r in chosen_vcs:
        vals = [float(r.dim_scores.get(k) or 1.0) for k in keys]
        vals += vals[:1]
        color = GOOGLE_PALETTE[vc_idx % len(GOOGLE_PALETTE)]
        lw = 2.3 if (highlight_name and r.name == highlight_name) else 1.8
        short_n = r.name if len(r.name) <= 11 else (r.name[:10] + "…")
        ax.plot(angles, vals, linewidth=lw, color=color, label=short_n)
        ax.fill(angles, vals, color=color, alpha=0.09)

    handles, leg_labels = ax.get_legend_handles_labels()
    fig.legend(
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
    buf = io.BytesIO()
    fig.savefig(buf, format="png", dpi=dpi, facecolor="#FFFFFF")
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
) -> QPixmap:
    """Render a clean, full-length HD comparison card showing ALL samples without scrollbars."""
    src_rows = [r for r in results if r.is_source]
    vc_ranked = sorted([r for r in results if not r.is_source], key=lambda x: x.total_score, reverse=True)
    display_rows = src_rows + vc_ranked
    src_ref = src_rows[0] if src_rows else None
    top_ref = vc_ranked[0] if vc_ranked else None

    summary = generate_plain_summary(results, cfg)
    headline = str(summary.get("headline") or "Voice Eval Lab")
    bullets = [b.rstrip("。.") for b in summary.get("bullets", [])[:2] if b]
    end_punc = "。" if get_ui_language() == "zh" else "."
    sub_line = ("  ·  ".join(bullets) + end_punc) if bullets else ""
    fair_warns = [fw for fw in summary.get("fairness_warnings", []) if fw.get("severity") == "warning"]
    fair_line = (f"⚠ {fair_warns[0]['message']} — {fair_warns[0]['advice']}") if fair_warns else ""

    # Target sample for bottom priority R&D summary
    target_r = None
    if highlight_name:
        target_r = next((r for r in vc_ranked if r.name == highlight_name), None)
    if target_r is None:
        target_r = vc_ranked[0] if vc_ranked else (display_rows[0] if display_rows else None)
    peer_r = next((r for r in vc_ranked if target_r is not None and r.name != target_r.name), None)
    recs = build_actionable_recommendations(target_r, source=src_ref, peer=peer_r)[:4] if target_r is not None else []

    pad_x = 28
    inner_w = width - pad_x * 2
    row_h = 34
    hdr_h = 36
    table_h = hdr_h + max(1, len(display_rows)) * row_h + 2
    bottom_h = 286 if display_rows else 0

    font_family = "PingFang SC" if sys.platform == "darwin" else "Microsoft YaHei UI"
    f_brand = QFont(font_family, 13, QFont.Bold)
    f_pill = QFont(font_family, 9, QFont.DemiBold)
    f_title = QFont(font_family, 14, QFont.Bold)
    f_sub = QFont(font_family, 9)
    f_th = QFont(font_family, 9, QFont.Bold)
    f_td = QFont(font_family, 9)
    f_td_bold = QFont(font_family, 9, QFont.Bold)
    f_small = QFont(font_family, 8)

    # Measure wrapped subtitle & optional fairness notice heights dynamically
    sub_rect = QFontMetrics(f_sub).boundingRect(0, 0, inner_w, 200, Qt.TextWordWrap, sub_line)
    sub_h = max(20, sub_rect.height() + 4) if sub_line else 0
    fair_rect = QFontMetrics(f_small).boundingRect(0, 0, inner_w - 20, 120, Qt.TextWordWrap, fair_line)
    fair_h = max(24, fair_rect.height() + 10) if fair_line else 0

    total_h = (
        6  # top aurora bar
        + 44  # brand header
        + 32  # headline
        + (sub_h + 8 if sub_h else 4)
        + (fair_h + 8 if fair_h else 0)
        + 10
        + table_h
        + (16 + bottom_h if bottom_h else 0)
        + 34  # footer
    )

    pix = QPixmap(width, total_h)
    pix.fill(QColor("#FFFFFF"))

    p = QPainter(pix)
    p.setRenderHint(QPainter.Antialiasing, True)
    p.setRenderHint(QPainter.TextAntialiasing, True)

    # 1. Top Aurora gradient bar (5px)
    grad = QLinearGradient(0.0, 0.0, float(width), 0.0)
    grad.setColorAt(0.0, QColor("#1A73E8"))
    grad.setColorAt(0.55, QColor("#6366F1"))
    grad.setColorAt(1.0, QColor("#00ACC1"))
    p.fillRect(QRectF(0, 0, width, 5), QBrush(grad))

    # 2. Brand header row
    y = 18
    p.setPen(Qt.NoPen)
    p.setBrush(QColor("#1A73E8"))
    p.drawEllipse(QRectF(pad_x, y + 6, 10, 10))

    p.setFont(f_brand)
    p.setPen(QColor("#202124"))
    p.drawText(QRectF(pad_x + 18, y, 360, 24), Qt.AlignVCenter | Qt.AlignLeft, f"Voice Eval Lab  v{__version__}")

    ts_txt = datetime.now().strftime("%Y-%m-%d %H:%M")
    p.setFont(f_small)
    p.setPen(QColor("#80868B"))
    ts_w = QFontMetrics(f_small).horizontalAdvance(ts_txt) + 8
    p.drawText(QRectF(width - pad_x - ts_w, y + 2, ts_w, 20), Qt.AlignVCenter | Qt.AlignRight, ts_txt)

    if weight_pill_text:
        p.setFont(f_pill)
        pw = QFontMetrics(f_pill).horizontalAdvance(weight_pill_text) + 22
        px = width - pad_x - ts_w - pw - 10
        pill_r = QRectF(px, y, pw, 24)
        p.setPen(QPen(QColor("#D2E3FC"), 1.0))
        p.setBrush(QColor("#E8F0FE"))
        p.drawRoundedRect(pill_r, 12.0, 12.0)
        p.setPen(QColor("#1967D2"))
        p.drawText(pill_r, Qt.AlignCenter, weight_pill_text)

    y += 34

    # 3. Headline + subtitle
    p.setFont(f_title)
    p.setPen(QColor("#202124"))
    hl_elided = QFontMetrics(f_title).elidedText(headline, Qt.ElideRight, int(inner_w))
    p.drawText(QRectF(pad_x, y, inner_w, 28), Qt.AlignVCenter | Qt.AlignLeft, hl_elided)
    y += 30

    if sub_line:
        p.setFont(f_sub)
        p.setPen(QColor("#5F6368"))
        p.drawText(QRectF(pad_x, y, inner_w, sub_h), Qt.AlignLeft | Qt.AlignTop | Qt.TextWordWrap, sub_line)
        y += sub_h + 8
    else:
        y += 6

    if fair_line:
        f_rect = QRectF(pad_x, y, inner_w, fair_h)
        p.setPen(QPen(QColor("#FDD663"), 1.0))
        p.setBrush(QColor("#FEF7E0"))
        p.drawRoundedRect(f_rect, 6.0, 6.0)
        p.setFont(f_small)
        p.setPen(QColor("#8A4B00"))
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
    p.fillRect(QRectF(pad_x, y, inner_w, hdr_h), QColor("#F8F9FA"))
    hdrs = tr("cmp.rank_headers").split("|")
    p.setFont(f_th)
    p.setPen(QColor("#3C4043"))
    for c_i, htxt in enumerate(hdrs[:9]):
        align = Qt.AlignVCenter | (Qt.AlignLeft if c_i == 1 else Qt.AlignCenter)
        pad_l = 12 if c_i == 1 else 0
        p.drawText(QRectF(col_xs[c_i] + pad_l, y, col_ws[c_i] - pad_l, hdr_h), align, htxt)
    p.setPen(QPen(QColor("#E8EAED"), 1.0))
    p.drawLine(int(pad_x), int(y + hdr_h), int(pad_x + inner_w), int(y + hdr_h))

    ry = y + hdr_h
    vc_color_idx = 0
    dim_keys = [None, None, None, "naturalness", "acoustic", "intelligibility", "stability", None, None]
    for row_idx, r in enumerate(display_rows):
        rank_num = row_idx - len(src_rows) + 1
        rank_str = tr("cmp.rank_source") if r.is_source else f"#{rank_num}"
        dot_hex = "#80868B" if r.is_source else GOOGLE_PALETTE[vc_color_idx % len(GOOGLE_PALETTE)]
        if not r.is_source:
            vc_color_idx += 1

        if r.is_source:
            row_bg = QColor("#FEF7E0")
        elif row_idx == len(src_rows):
            row_bg = QColor("#F0F6FF")
        elif row_idx % 2 == 1:
            row_bg = QColor("#FAFBFD")
        else:
            row_bg = QColor("#FFFFFF")
        p.fillRect(QRectF(pad_x, ry, inner_w, row_h), row_bg)

        grade_letter, _gdesc, g_fg, g_bg = assign_grade(r.total_score)
        if src_ref is not None:
            if r.is_source:
                delta_txt = tr("cmp.delta_base_src")
            else:
                dv = r.total_score - src_ref.total_score
                pct_v = (r.total_score / max(0.01, src_ref.total_score)) * 100.0
                delta_txt = f"{dv:+.3f} ({pct_v:.0f}%)"
        elif top_ref is not None:
            delta_txt = tr("cmp.delta_base_top") if r is top_ref else f"{r.total_score - top_ref.total_score:+.3f}"
        else:
            delta_txt = "-"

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
            _fmt_num(r.total_score, 3),
            delta_txt,
        ]
        for c_i, txt in enumerate(vals):
            cell_r = QRectF(col_xs[c_i], ry, col_ws[c_i], row_h)
            if c_i == 1:
                # Colored dot + elided sample name + optional G1/G2 De-ID cap pill
                p.setPen(Qt.NoPen)
                p.setBrush(QColor(dot_hex))
                p.drawEllipse(QRectF(cell_r.left() + 10, ry + (row_h - 9) * 0.5, 9, 9))
                pill_reserve = 0.0
                if is_gated:
                    p.setFont(f_small)
                    pill_w = QFontMetrics(f_small).horizontalAdvance(gate_lbl) + 14.0
                    pill_reserve = pill_w + 8.0
                    gp_rect = QRectF(cell_r.right() - pill_w - 8.0, ry + 7.0, pill_w, row_h - 14.0)
                    p.setPen(QPen(QColor("#F6AEA9" if gate_st == "G2_SEVERE" else "#FDD663"), 1.0))
                    p.setBrush(QColor("#FCE8E6" if gate_st == "G2_SEVERE" else "#FEF7E0"))
                    p.drawRoundedRect(gp_rect, 7.0, 7.0)
                    p.setPen(QColor("#C5221F" if gate_st == "G2_SEVERE" else "#B06000"))
                    p.drawText(gp_rect, Qt.AlignCenter, gate_lbl)
                is_top = (not r.is_source and row_idx == len(src_rows))
                p.setFont(f_td_bold if (is_top or is_gated) else f_td)
                name_fg = QColor("#C5221F") if gate_st == "G2_SEVERE" else (QColor("#B06000") if gate_st == "G1_MILD" else (QColor("#1A73E8") if is_top else QColor("#202124")))
                p.setPen(name_fg)
                text_r = QRectF(cell_r.left() + 26, ry, max(40.0, cell_r.width() - 32 - pill_reserve), row_h)
                elided = QFontMetrics(p.font()).elidedText(txt, Qt.ElideRight, int(text_r.width()))
                p.drawText(text_r, Qt.AlignVCenter | Qt.AlignLeft, elided)
            elif c_i == 2:
                # Grade badge pill
                badge_r = QRectF(cell_r.center().x() - 18, ry + 6, 36, row_h - 12)
                p.setPen(Qt.NoPen)
                p.setBrush(QColor(g_bg))
                p.drawRoundedRect(badge_r, 8.0, 8.0)
                p.setFont(f_td_bold)
                p.setPen(QColor(g_fg))
                p.drawText(badge_r, Qt.AlignCenter, txt)
            else:
                fg = QColor("#202124")
                fnt = f_td
                if c_i == 7 and is_gated:
                    fg = QColor("#C5221F" if gate_st == "G2_SEVERE" else "#B06000")
                    fnt = f_td_bold
                elif c_i in (0, 7) and (not r.is_source and row_idx == len(src_rows)):
                    fg = QColor("#1A73E8")
                    fnt = f_td_bold
                elif c_i == 7:
                    fnt = f_td_bold
                elif c_i == 8:
                    fnt = f_td_bold
                    if r.is_source:
                        fg = QColor("#B06000")
                    elif src_ref is not None:
                        dv = r.total_score - src_ref.total_score
                        fg = QColor("#137333" if dv >= -0.05 else ("#B06000" if dv >= -0.25 else "#C5221F"))
                elif dim_keys[c_i] is not None and src_ref is not None and not r.is_source:
                    v_d = r.dim_scores.get(dim_keys[c_i])
                    s_d = src_ref.dim_scores.get(dim_keys[c_i])
                    if v_d is not None and s_d is not None and (float(v_d) - float(s_d)) <= -0.35:
                        fg = QColor("#C5221F")
                        fnt = f_td_bold
                p.setFont(fnt)
                p.setPen(fg)
                p.drawText(cell_r, Qt.AlignCenter, txt)

        p.setPen(QPen(QColor("#ECEFF3"), 1.0))
        p.drawLine(int(pad_x), int(ry + row_h), int(pad_x + inner_w), int(ry + row_h))
        ry += row_h

    p.restore()
    p.setPen(QPen(QColor("#DADCE0"), 1.0))
    p.setBrush(Qt.NoBrush)
    p.drawRoundedRect(tbl_rect, 10.0, 10.0)

    y += table_h + 16

    # 5. Bottom Visual Row: High-DPI Radar + Key R&D Takeaways
    if bottom_h > 0:
        radar_w = 446
        radar_rect = QRectF(pad_x, y, radar_w, bottom_h)
        p.setPen(QPen(QColor("#E8EAED"), 1.0))
        p.setBrush(QColor("#FFFFFF"))
        p.drawRoundedRect(radar_rect, 10.0, 10.0)
        radar_img = _render_radar_qimage(display_rows, highlight_name=highlight_name, width_px=radar_w - 8, height_px=bottom_h - 8)
        if not radar_img.isNull():
            p.drawImage(QRectF(pad_x + 4, y + 4, radar_w - 8, bottom_h - 8), radar_img)

        ins_x = pad_x + radar_w + 16
        ins_w = inner_w - radar_w - 16
        ins_rect = QRectF(ins_x, y, ins_w, bottom_h)
        p.setPen(QPen(QColor("#E8EAED"), 1.0))
        p.setBrush(QColor("#F8F9FA"))
        p.drawRoundedRect(ins_rect, 10.0, 10.0)

        p.setFont(f_th)
        p.setPen(QColor("#202124"))
        tgt_title = f"{tr('cmp.card_takeaways_hdr')} · {target_r.name}" if target_r else tr("cmp.card_takeaways_hdr")
        tgt_elided = QFontMetrics(f_th).elidedText(tgt_title, Qt.ElideRight, int(ins_w - 28))
        p.drawText(QRectF(ins_x + 14, y + 10, ins_w - 28, 22), Qt.AlignVCenter | Qt.AlignLeft, tgt_elided)

        iy = y + 38
        tag_palette = {
            "high": ("#FCE8E6", "#C5221F"),
            "medium": ("#FEF7E0", "#B06000"),
            "strength": ("#E6F4EA", "#137333"),
        }
        max_iy = y + bottom_h - (28 if len(vc_ranked) > 4 else 10)
        for rec in recs:
            if iy + 42 > max_iy:
                break
            sev = str(rec.get("severity", "medium"))
            bg_c, fg_c = tag_palette.get(sev, ("#E8F0FE", "#1967D2"))
            tag_txt = str(rec.get("tag", ""))
            title_txt = str(rec.get("title", ""))
            act_txt = str(rec.get("action", ""))

            p.setFont(f_small)
            fm_small = QFontMetrics(f_small)
            max_tw = max(92, min(190, int(ins_w * 0.42)))
            tw = min(max_tw, fm_small.horizontalAdvance(tag_txt) + 14)
            tr_box = QRectF(ins_x + 14, iy, tw, 18)
            p.setPen(Qt.NoPen)
            p.setBrush(QColor(bg_c))
            p.drawRoundedRect(tr_box, 5.0, 5.0)
            p.setPen(QColor(fg_c))
            p.drawText(tr_box, Qt.AlignCenter, fm_small.elidedText(tag_txt, Qt.ElideRight, int(tw - 6)))

            p.setFont(f_td_bold)
            p.setPen(QColor("#202124"))
            t_elided = QFontMetrics(f_td_bold).elidedText(title_txt, Qt.ElideRight, int(ins_w - tw - 36))
            p.drawText(QRectF(ins_x + 14 + tw + 8, iy - 1, ins_w - tw - 36, 20), Qt.AlignVCenter | Qt.AlignLeft, t_elided)

            p.setFont(f_small)
            p.setPen(QColor("#5F6368"))
            a_elided = QFontMetrics(f_small).elidedText(f"→ {act_txt}", Qt.ElideRight, int(ins_w - 28))
            p.drawText(QRectF(ins_x + 14, iy + 20, ins_w - 28, 18), Qt.AlignVCenter | Qt.AlignLeft, a_elided)
            iy += 52

        if len(vc_ranked) > 4:
            shown_n = 4 + (1 if (highlight_name and any(r.name == highlight_name for r in vc_ranked[4:])) else 0)
            p.setFont(f_small)
            p.setPen(QColor("#80868B"))
            p.drawText(
                QRectF(ins_x + 14, y + bottom_h - 24, ins_w - 28, 18),
                Qt.AlignVCenter | Qt.AlignLeft,
                tr("radar.top_n_note", shown=shown_n, total=len(vc_ranked)),
            )

        y += bottom_h + 10

    # 6. Subtle Footer
    p.setFont(f_small)
    p.setPen(QColor("#80868B"))
    p.drawText(
        QRectF(pad_x, total_h - 26, inner_w, 18),
        Qt.AlignVCenter | Qt.AlignRight,
        tr("cmp.card_footer", ver=__version__, n=len(display_rows)),
    )
    p.end()
    return pix
