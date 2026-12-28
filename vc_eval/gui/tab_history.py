"""Tab 4: Evaluation history archive and cross-version regression diffing (AI-debug ready)."""

from __future__ import annotations

import json
from typing import Any, Dict, List, Optional

import matplotlib
from matplotlib.backends.backend_qtagg import FigureCanvasQTAgg
from matplotlib.figure import Figure
from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QApplication,
    QComboBox,
    QFrame,
    QHBoxLayout,
    QHeaderView,
    QLabel,
    QLineEdit,
    QMessageBox,
    QPushButton,
    QSizePolicy,
    QSplitter,
    QTableWidget,
    QTableWidgetItem,
    QTabWidget,
    QTextBrowser,
    QVBoxLayout,
    QWidget,
)

from ..history import (
    build_cross_version_diff_md,
    build_history_trend_series,
    delete_history_run,
    list_history,
    list_history_sample_names,
    load_history_run,
)
from ..i18n import tr
from .shell import StudioPageHeader
from .styles import get_current_theme, get_theme_tokens
from .widgets import HoverGuideButton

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


def _fmt_opt(val: Any) -> str:
    if val is None:
        return "-"
    try:
        return f"{float(val):.2f}"
    except Exception:
        return "-"


class HistoryTab(QWidget):
    def __init__(self, parent=None) -> None:
        super().__init__(parent)
        self.setProperty("pageRoot", True)
        self._entries: List[Dict[str, Any]] = []
        self._current_md: str = ""
        self._trend_pts: List[Dict[str, Any]] = []
        self._trend_ax = None
        self._hover_vline = None
        self._hover_ring = None
        self._hover_annot = None
        self._hover_idx: Optional[int] = None
        self._build_ui()
        self.refresh()

    def _build_ui(self) -> None:
        outer = QVBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)
        outer.setSpacing(0)

        self.page_header = StudioPageHeader(tr("hist.title"), tr("hist.hint"))
        btn_ref = QPushButton(tr("hist.btn_refresh"))
        btn_ref.setObjectName("MiniBtn")
        btn_ref.setFixedHeight(32)
        btn_ref.clicked.connect(self.refresh)
        btn_copy = QPushButton(tr("hist.btn_copy"))
        btn_copy.setObjectName("MiniBtn")
        btn_copy.setFixedHeight(32)
        btn_copy.clicked.connect(self._copy_md)
        btn_del = QPushButton(tr("hist.btn_del"))
        btn_del.setObjectName("DangerBtn")
        btn_del.setFixedHeight(32)
        btn_del.clicked.connect(self._delete_selected)
        btn_diff = QPushButton(tr("hist.btn_diff"))
        btn_diff.setObjectName("PrimaryBtn")
        btn_diff.setFixedHeight(32)
        btn_diff.clicked.connect(self._compare_selected)
        self.btn_guide = HoverGuideButton("history")

        self.page_header.add_action(btn_ref)
        self.page_header.add_action(btn_copy)
        self.page_header.add_action(btn_del)
        self.page_header.add_action(btn_diff)
        self.page_header.add_action(self.btn_guide)
        outer.addWidget(self.page_header)

        body = QWidget()
        lay = QVBoxLayout(body)
        lay.setContentsMargins(20, 14, 20, 14)
        lay.setSpacing(12)

        splitter = QSplitter(Qt.Horizontal)
        splitter.setHandleWidth(6)
        tbl_card = QFrame()
        tbl_card.setObjectName("Card")
        tcl = QVBoxLayout(tbl_card)
        tcl.setContentsMargins(0, 0, 0, 0)
        self.table = QTableWidget(0, 6)
        self.table.setProperty("frameless", True)
        self.table.setHorizontalHeaderLabels(tr("hist.tbl_hdrs").split("|"))
        self.table.verticalHeader().setVisible(False)
        self.table.verticalHeader().setDefaultSectionSize(34)
        self.table.setSelectionBehavior(QTableWidget.SelectRows)
        self.table.setSelectionMode(QTableWidget.ExtendedSelection)
        self.table.setAlternatingRowColors(True)
        self.table.horizontalHeader().setMinimumSectionSize(50)
        self.table.horizontalHeader().setSectionResizeMode(5, QHeaderView.Stretch)
        for c, w in [(0, 132), (1, 86), (2, 114), (3, 52), (4, 78)]:
            self.table.setColumnWidth(c, w)
        self.table.itemSelectionChanged.connect(self._on_select_single)
        tcl.addWidget(self.table)

        right_card = QFrame()
        right_card.setObjectName("Card")
        rcl = QVBoxLayout(right_card)
        rcl.setContentsMargins(8, 6, 8, 8)
        self.right_tabs = QTabWidget()
        self.right_tabs.setObjectName("SubTabs")
        self.viewer = QTextBrowser()
        self.viewer.setStyleSheet("border: none; background: transparent;")
        self.viewer.setPlainText(tr("hist.viewer_idle"))
        self.right_tabs.addTab(self.viewer, tr("hist.tab_detail"))
        rcl.addWidget(self.right_tabs)

        trend_box = QWidget()
        tl = QVBoxLayout(trend_box)
        tl.setContentsMargins(8, 8, 8, 8)
        tl.setSpacing(6)

        flt_row = QHBoxLayout()
        flt_row.setSpacing(6)
        self.cmb_trend_sample = QComboBox()
        self.cmb_trend_sample.setSizeAdjustPolicy(QComboBox.AdjustToMinimumContentsLengthWithIcon)
        self.cmb_trend_sample.setMinimumContentsLength(10)
        self.cmb_trend_sample.setMinimumWidth(140)
        self.cmb_trend_sample.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Fixed)
        self.cmb_trend_sample.addItem(tr("hist.trend_all_samples"), "")
        self.cmb_trend_sample.currentIndexChanged.connect(lambda _i: self._render_trend_chart())

        self.inp_trend_filter = QLineEdit()
        self.inp_trend_filter.setPlaceholderText(tr("hist.trend_filter_ph"))
        self.inp_trend_filter.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Fixed)
        self.inp_trend_filter.textChanged.connect(lambda _s: self._render_trend_chart())

        flt_row.addWidget(self.cmb_trend_sample, 3)
        flt_row.addWidget(self.inp_trend_filter, 2)
        tl.addLayout(flt_row)

        self.lbl_trend_banner = QLabel("")
        self.lbl_trend_banner.setWordWrap(True)
        self.lbl_trend_banner.setSizePolicy(QSizePolicy.Ignored, QSizePolicy.Preferred)
        self.lbl_trend_banner.setVisible(False)
        tl.addWidget(self.lbl_trend_banner)

        self.lbl_trend_empty = QLabel(tr("hist.trend_empty"))
        self.lbl_trend_empty.setObjectName("SubHint")
        self.lbl_trend_empty.setWordWrap(True)
        self.lbl_trend_empty.setSizePolicy(QSizePolicy.Ignored, QSizePolicy.Preferred)
        self.trend_fig = Figure(figsize=(6.4, 3.8), dpi=100, facecolor="none")
        self.trend_fig.patch.set_alpha(0.0)
        self.trend_canvas = FigureCanvasQTAgg(self.trend_fig)
        self.trend_canvas.setStyleSheet("background: transparent;")
        self.trend_canvas.setMinimumHeight(230)
        self.trend_canvas.mpl_connect("motion_notify_event", self._on_trend_hover)
        self.trend_canvas.mpl_connect("button_press_event", self._on_trend_click)
        tl.addWidget(self.lbl_trend_empty)
        tl.addWidget(self.trend_canvas, 1)
        self.right_tabs.addTab(trend_box, tr("hist.tab_trend"))

        self.table.setMinimumWidth(520)
        splitter.addWidget(tbl_card)
        splitter.addWidget(right_card)
        splitter.setStretchFactor(0, 3)
        splitter.setStretchFactor(1, 2)
        splitter.setSizes([575, 665])
        lay.addWidget(splitter, 1)
        outer.addWidget(body, 1)

    def _populate_sample_combo(self) -> None:
        if not hasattr(self, "cmb_trend_sample"):
            return
        prev_val = str(self.cmb_trend_sample.currentData() or "")
        samples = list_history_sample_names(self._entries)
        self.cmb_trend_sample.blockSignals(True)
        self.cmb_trend_sample.clear()
        self.cmb_trend_sample.addItem(tr("hist.trend_all_samples"), "")
        for s_name, cnt in samples:
            self.cmb_trend_sample.addItem(tr("hist.trend_sample_item", name=s_name, n=cnt), s_name)
        idx = self.cmb_trend_sample.findData(prev_val)
        self.cmb_trend_sample.setCurrentIndex(idx if idx >= 0 else 0)
        self.cmb_trend_sample.blockSignals(False)

    def refresh(self) -> None:
        self._entries = list_history()
        self.table.setRowCount(len(self._entries))
        for i, e in enumerate(self._entries):
            mode_lbl = tr("hist.mode_src") if e.get("mode") == "source_vs_vcs" else tr("hist.mode_pk")
            raw_ts = str(e.get("timestamp", ""))
            disp_ts = raw_ts.replace("T", " ")[:16] if len(raw_ts) >= 16 else raw_ts
            raw_sc = e.get("best_score")
            score_str = f"{float(raw_sc):.3f}" if (raw_sc is not None and float(raw_sc) > 0.0) else "-"
            vals = [
                disp_ts,
                mode_lbl,
                str(e.get("best_name", "")),
                str(e.get("best_grade", "-")),
                score_str,
                str(e.get("label", "")),
            ]
            for c, txt in enumerate(vals):
                it = QTableWidgetItem(txt)
                it.setFlags(it.flags() & ~Qt.ItemIsEditable)
                it.setToolTip(raw_ts if c == 0 else txt)
                it.setData(Qt.UserRole, e.get("run_id"))
                if c in (1, 3, 4):
                    it.setTextAlignment(Qt.AlignCenter)
                self.table.setItem(i, c, it)
        self._populate_sample_combo()
        self._render_trend_chart()

    def apply_theme(self, _theme: Optional[str] = None) -> None:
        self._render_trend_chart()

    def _render_trend_chart(self) -> None:
        if not hasattr(self, "trend_fig"):
            return
        tok = get_theme_tokens(get_current_theme())
        is_dark = get_current_theme() == "dark"
        self.trend_fig.clear()
        self.trend_fig.patch.set_alpha(0.0)
        self._trend_ax = None
        self._hover_vline = None
        self._hover_ring = None
        self._hover_annot = None
        self._hover_idx = None

        ax = self.trend_fig.add_subplot(111)
        ax.set_facecolor(tok["surface"])
        sel_sample = str(self.cmb_trend_sample.currentData() or "") if hasattr(self, "cmb_trend_sample") else ""
        flt = self.inp_trend_filter.text() if hasattr(self, "inp_trend_filter") else ""
        pts = build_history_trend_series(self._entries, limit=25, name_filter=flt, sample_name=sel_sample)
        self._trend_pts = pts

        if len(pts) < 2:
            self.lbl_trend_banner.setVisible(False)
            self.lbl_trend_empty.setVisible(True)
            self.trend_canvas.draw_idle()
            return

        self.lbl_trend_empty.setVisible(False)
        distinct_names = {str(p.get("sample_name") or p.get("best_name") or "-") for p in pts}
        if sel_sample:
            self.lbl_trend_banner.setText(tr("hist.trend_single_info", name=sel_sample, n=len(pts)))
            self.lbl_trend_banner.setStyleSheet(
                f"background:{tok['accent_soft']};color:{tok['accent']};border:1px solid {tok['accent_border']};"
                "border-radius:7px;padding:4px 9px;font-size:11.5px;"
            )
            self.lbl_trend_banner.setVisible(True)
        elif len(distinct_names) > 1:
            self.lbl_trend_banner.setText(tr("hist.trend_mixed_warn", n=len(distinct_names)))
            self.lbl_trend_banner.setStyleSheet(
                f"background:{tok['gold_soft']};color:{tok['gold']};border:1px solid {tok['gold_border']};"
                "border-radius:7px;padding:4px 9px;font-size:11.5px;"
            )
            self.lbl_trend_banner.setVisible(True)
        else:
            only_name = next(iter(distinct_names))
            self.lbl_trend_banner.setText(tr("hist.trend_single_info", name=only_name, n=len(pts)))
            self.lbl_trend_banner.setStyleSheet(
                f"background:{tok['emerald_soft']};color:{tok['emerald']};border:1px solid {tok['emerald_border']};"
                "border-radius:7px;padding:4px 9px;font-size:11.5px;"
            )
            self.lbl_trend_banner.setVisible(True)

        xs = list(range(len(pts)))
        totals = [float(p["total_score"]) for p in pts]

        # Subtle vertical markers where evaluation config (engine count or weights) changed
        for x_i, p in enumerate(pts):
            if p.get("config_changed"):
                ax.axvline(x_i - 0.5, color=tok["gold"], linestyle=":", linewidth=1.2, alpha=0.65)

        ax.plot(
            xs,
            totals,
            marker="o",
            markersize=5.5,
            linewidth=2.3,
            color=tok["accent"],
            label=tr("hist.trend_leg_total"),
            zorder=4,
        )
        dim_cols = (
            ("naturalness", tok["emerald"], "hist.trend_leg_nat"),
            ("acoustic", tok["gold"], "hist.trend_leg_aco"),
            ("intelligibility", "#A5B4FC" if is_dark else "#5B5F8D", "hist.trend_leg_intg"),
            ("stability", tok["crimson"], "hist.trend_leg_stab"),
        )
        for dim, col_hex, leg_key in dim_cols:
            vals = [p.get(dim) for p in pts]
            if any(v is not None for v in vals):
                ax.plot(
                    [x for x, v in zip(xs, vals) if v is not None],
                    [float(v) for v in vals if v is not None],
                    linestyle="--",
                    marker=".",
                    markersize=4.5,
                    alpha=0.85,
                    color=col_hex,
                    label=tr(leg_key),
                    zorder=3,
                )

        # Clean MM-DD HH:MM X-axis ticks (auto-thin labels slightly if very dense)
        step = 1 if len(pts) <= 10 else (2 if len(pts) <= 18 else 3)
        tick_pos = [i for i in xs if i % step == 0 or i == xs[-1]]
        if len(tick_pos) >= 2 and (tick_pos[-1] - tick_pos[-2]) == 1 and step > 1:
            tick_pos.pop(-2)
        ax.set_xticks(tick_pos)
        ax.set_xticklabels([pts[i].get("short_time") or pts[i]["run_id"][-6:] for i in tick_pos], rotation=26, ha="right", fontsize=8, color=tok["ink_sub"])
        ax.set_xlim(-0.4, max(1.0, len(pts) - 0.6))
        ax.set_ylim(1.0, 5.08)
        ax.tick_params(colors=tok["ink_sub"], labelsize=8)
        for sp_k in ("top", "right", "left", "bottom"):
            ax.spines[sp_k].set_color(tok["hairline_strong"])
        ax.set_ylabel(tr("hist.trend_ylabel"), fontsize=9, color=tok["ink_sub"])
        chart_title = (
            tr("hist.trend_title_sample", name=sel_sample)
            if sel_sample
            else tr("hist.trend_title_all")
        )
        ax.set_title(chart_title, fontsize=10.5, fontweight="bold", color=tok["ink"])
        ax.grid(True, linestyle=":", color=tok["hairline"], alpha=0.85)
        leg = ax.legend(loc="lower right", fontsize=8, ncol=3, framealpha=0.92, facecolor=tok["surface"], edgecolor=tok["hairline"])
        if leg is not None:
            for txt in leg.get_texts():
                txt.set_color(tok["ink"])

        # Interactive hover artists (hidden until mouse enters chart)
        self._trend_ax = ax
        self._hover_vline = ax.axvline(0, color=tok["accent"], linestyle="--", linewidth=1.0, alpha=0.50, visible=False, zorder=5)
        (self._hover_ring,) = ax.plot(
            [0],
            [3.0],
            marker="o",
            markersize=10.5,
            markerfacecolor="none",
            markeredgecolor=tok["accent"],
            markeredgewidth=2.0,
            visible=False,
            zorder=6,
        )
        self._hover_annot = ax.annotate(
            "",
            xy=(0, 3.0),
            xytext=(12, 12),
            textcoords="offset points",
            fontsize=8.2,
            color=tok["ink"],
            bbox=dict(boxstyle="round,pad=0.5", fc=tok["surface"], ec=tok["accent"], lw=1.1, alpha=0.96),
            visible=False,
            zorder=10,
        )

        self.trend_fig.tight_layout()
        self.trend_canvas.draw_idle()

    def _format_hover_text(self, pt: Dict[str, Any]) -> str:
        ts_full = str(pt.get("timestamp") or pt.get("short_time") or pt.get("run_id") or "").replace("T", " ")
        s_name = str(pt.get("sample_name") or pt.get("best_name") or "-")
        line1 = f"{ts_full}  ·  {s_name}"
        line2 = tr(
            "hist.trend_tip_score",
            score=float(pt.get("total_score") or 0.0),
            grade=str(pt.get("grade") or "-"),
            rank=int(pt.get("rank") or 1),
            cnt=int(pt.get("sample_count") or 1),
        )
        line3 = tr(
            "hist.trend_tip_dims",
            nat=_fmt_opt(pt.get("naturalness")),
            aco=_fmt_opt(pt.get("acoustic")),
            intg=_fmt_opt(pt.get("intelligibility")),
            stab=_fmt_opt(pt.get("stability")),
        )
        eng_n = int(pt.get("engine_count") or 0)
        w_str = str(pt.get("weights_str") or "-")
        meta = tr("hist.trend_tip_meta", eng=eng_n if eng_n > 0 else "-", w=w_str)
        if pt.get("config_changed"):
            meta += f" · [{tr('hist.trend_tip_cfg_chg')}]"
        return f"{line1}\n{line2}\n{line3}\n{meta}"

    def _show_hover_for_index(self, idx: int) -> None:
        if (
            self._trend_ax is None
            or self._hover_annot is None
            or not (0 <= idx < len(self._trend_pts))
        ):
            return
        pt = self._trend_pts[idx]
        y_val = float(pt.get("total_score") or 0.0)
        self._hover_idx = idx
        self._hover_vline.set_xdata([idx, idx])
        self._hover_vline.set_visible(True)
        self._hover_ring.set_data([idx], [y_val])
        self._hover_ring.set_visible(True)

        self._hover_annot.xy = (idx, y_val)
        self._hover_annot.set_text(self._format_hover_text(pt))
        # Smart quadrant placement so tooltip never clips outside axes bounds
        n_pts = max(1, len(self._trend_pts))
        x_off = -12 if idx > n_pts * 0.55 else 12
        ha = "right" if x_off < 0 else "left"
        y_off = -14 if y_val > 3.7 else 14
        va = "top" if y_off < 0 else "bottom"
        self._hover_annot.set_position((x_off, y_off))
        self._hover_annot.set_ha(ha)
        self._hover_annot.set_va(va)
        self._hover_annot.set_visible(True)
        self.trend_canvas.draw_idle()

    def _hide_hover(self) -> None:
        if self._hover_idx is None:
            return
        self._hover_idx = None
        if self._hover_vline is not None:
            self._hover_vline.set_visible(False)
        if self._hover_ring is not None:
            self._hover_ring.set_visible(False)
        if self._hover_annot is not None:
            self._hover_annot.set_visible(False)
        self.trend_canvas.draw_idle()

    def _on_trend_hover(self, event) -> None:
        if event.inaxes is not self._trend_ax or event.xdata is None or not self._trend_pts:
            self._hide_hover()
            return
        idx = int(round(float(event.xdata)))
        if 0 <= idx < len(self._trend_pts) and abs(float(event.xdata) - idx) <= 0.45:
            if idx != self._hover_idx:
                self._show_hover_for_index(idx)
        else:
            self._hide_hover()

    def _on_trend_click(self, event) -> None:
        if event.inaxes is not self._trend_ax or event.xdata is None or not self._trend_pts:
            return
        idx = int(round(float(event.xdata)))
        if not (0 <= idx < len(self._trend_pts)):
            return
        rid = str(self._trend_pts[idx].get("run_id") or "")
        if not rid:
            return
        for row in range(self.table.rowCount()):
            it = self.table.item(row, 0)
            if it is not None and str(it.data(Qt.UserRole) or "") == rid:
                self.table.selectRow(row)
                self.table.scrollToItem(it)
                break

    def _selected_run_ids(self) -> List[str]:
        rows = sorted({idx.row() for idx in self.table.selectedIndexes()})
        ids = []
        for r in rows:
            it = self.table.item(r, 0)
            if it and it.data(Qt.UserRole):
                ids.append(str(it.data(Qt.UserRole)))
        return ids

    def _on_select_single(self) -> None:
        ids = self._selected_run_ids()
        if len(ids) != 1:
            return
        data = load_history_run(ids[0])
        if not data:
            return
        pretty = json.dumps(data, ensure_ascii=False, indent=2)
        self._current_md = pretty
        self.viewer.setPlainText(pretty)

    def _compare_selected(self) -> None:
        ids = self._selected_run_ids()
        if len(ids) != 2:
            QMessageBox.information(self, tr("cmp.msg_warn_title"), tr("hist.msg_need2"))
            return
        # Older first (list is newest-first)
        new_run = load_history_run(ids[0])
        old_run = load_history_run(ids[1])
        if not old_run or not new_run:
            return
        if old_run.get("generated_at", "") > new_run.get("generated_at", ""):
            old_run, new_run = new_run, old_run
        md = build_cross_version_diff_md(old_run, new_run)
        self._current_md = md
        self.viewer.setMarkdown(md)
        if hasattr(self, "right_tabs"):
            self.right_tabs.setCurrentIndex(0)

    def _copy_md(self) -> None:
        if not self._current_md:
            QMessageBox.information(self, tr("cmp.msg_warn_title"), tr("hist.msg_no_copy"))
            return
        QApplication.clipboard().setText(self._current_md)
        QMessageBox.information(self, tr("cmp.msg_copied_title"), tr("hist.msg_copied"))

    def _delete_selected(self) -> None:
        ids = self._selected_run_ids()
        if not ids:
            return
        if QMessageBox.question(self, tr("hist.btn_del"), tr("hist.msg_del_confirm", n=len(ids))) != QMessageBox.Yes:
            return
        for rid in ids:
            delete_history_run(rid)
        self._current_md = ""
        self.viewer.setPlainText(tr("hist.viewer_idle"))
        self.refresh()
