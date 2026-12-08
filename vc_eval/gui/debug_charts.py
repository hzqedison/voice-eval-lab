"""R&D debugging visualizers: clickable timeline quality curves & side-by-side Mel-spectrogram comparison."""

from __future__ import annotations

from pathlib import Path
from typing import Any, Dict, List, Optional

import librosa
import librosa.display
import matplotlib
import numpy as np
from PySide6.QtCore import Qt, QTimer, Signal
from PySide6.QtWidgets import QComboBox, QFrame, QHBoxLayout, QLabel, QPushButton, QScrollArea, QVBoxLayout, QWidget

matplotlib.use("QtAgg")
import matplotlib.pyplot as plt
from matplotlib.backends.backend_qtagg import FigureCanvasQTAgg as FigureCanvas

from ..audio_io import load_audio_multi
from ..i18n import get_ui_language, tr
from ..scoring import SampleEvalResult

plt.rcParams["font.sans-serif"] = ["PingFang SC", "Hiragino Sans GB", "Microsoft YaHei", "SimHei", "DejaVu Sans"]
plt.rcParams["axes.unicode_minus"] = False


def _fmt_tl_sec(sec: float) -> str:
    ms_tot = max(0, int(round(float(sec) * 1000.0)))
    s = ms_tot // 1000
    rem = ms_tot % 1000
    return f"{s // 60:02d}:{s % 60:02d}.{rem:03d}"


class _SamplePill(QPushButton):
    """Interactive colored sample pill: hover=focus, click=toggle visibility, double-click=solo."""

    hovered = Signal(str)
    unhovered = Signal(str)
    toggled_visibility = Signal(str)
    solo_requested = Signal(str)

    def __init__(self, sample_name: str, color: str, is_source: bool = False, parent=None) -> None:
        super().__init__(parent)
        self.sample_name = sample_name
        self.color = color
        self.is_source = is_source
        self._visible = True
        self._focused = False
        self._suppress_next_click = False

        self._click_timer = QTimer(self)
        self._click_timer.setSingleShot(True)
        self._click_timer.setInterval(190)
        self._click_timer.timeout.connect(lambda: self.toggled_visibility.emit(self.sample_name))

        prefix = "● "
        self.setText(f"{prefix}{sample_name}")
        self.setCursor(Qt.PointingHandCursor)
        self.setToolTip(tr("tl.pill_tip"))
        self.setFixedHeight(26)
        self.clicked.connect(self._on_clicked)
        self.set_state(visible=True, focused=False)

    def set_state(self, visible: bool, focused: bool) -> None:
        self._visible = bool(visible)
        self._focused = bool(focused) and self._visible
        if not self._visible:
            self.setStyleSheet(
                "QPushButton{background:#F1F3F4;color:#9AA0A6;border:1px dashed #DADCE0;"
                "border-radius:13px;padding:2px 10px;font-size:11.5px;text-decoration:line-through;}"
            )
        elif self._focused:
            self.setStyleSheet(
                f"QPushButton{{background:#EEF4FF;color:#202124;border:2.2px solid {self.color};"
                "border-radius:13px;padding:2px 10px;font-size:11.5px;font-weight:700;}}"
            )
        else:
            self.setStyleSheet(
                f"QPushButton{{background:#FFFFFF;color:#202124;border:1.2px solid {self.color};"
                "border-radius:13px;padding:2px 10px;font-size:11.5px;font-weight:600;}}"
                f"QPushButton:hover{{background:#F8F9FA;}}"
            )

    def _on_clicked(self) -> None:
        if self._suppress_next_click:
            self._suppress_next_click = False
            return
        self._click_timer.start()

    def mouseDoubleClickEvent(self, event) -> None:
        self._click_timer.stop()
        self._suppress_next_click = True
        self.solo_requested.emit(self.sample_name)
        event.accept()

    def enterEvent(self, event) -> None:
        super().enterEvent(event)
        self.hovered.emit(self.sample_name)

    def leaveEvent(self, event) -> None:
        super().leaveEvent(event)
        self.unhovered.emit(self.sample_name)


class TimelineChartWidget(QWidget):
    """Interactive 3-track timeline (UTMOSv2, 0.5s MidHNR clarity, CAM++) with pills, crosshair & click-to-seek."""

    seek_play_requested = Signal(str, str, float)

    def __init__(self, parent=None) -> None:
        super().__init__(parent)
        self._results: List[SampleEvalResult] = []
        self._axes: tuple = ()
        self._series_artists: Dict[str, Dict[str, Any]] = {}
        self._pills: Dict[str, _SamplePill] = {}
        self._crosshairs: List[Any] = []
        self._play_markers: List[Any] = []
        self._pill_hovered_name: Optional[str] = None
        self._chart_hovered_name: Optional[str] = None
        self._last_hover_sec: Optional[float] = None
        self._playhead_sec: Optional[float] = None
        self._playhead_dur_sec: Optional[float] = None
        self._playhead_name: Optional[str] = None

        lay = QVBoxLayout(self)
        lay.setContentsMargins(4, 4, 4, 4)
        lay.setSpacing(5)

        bar = QHBoxLayout()
        bar.setSpacing(8)
        bar.addWidget(QLabel(tr("tl.hint")))
        self.cmb_play_target = QComboBox()
        self.cmb_play_target.setMinimumWidth(180)
        bar.addWidget(self.cmb_play_target)
        bar.addStretch(1)
        self.btn_show_all = QPushButton(tr("tl.show_all"))
        self.btn_show_all.setObjectName("MiniBtn")
        self.btn_show_all.clicked.connect(self.show_all_samples)
        bar.addWidget(self.btn_show_all)
        lay.addLayout(bar)

        # Interactive colored sample pills bar (hover focus / click hide / dblclick solo)
        self.pill_scroll = QScrollArea()
        self.pill_scroll.setWidgetResizable(True)
        self.pill_scroll.setFixedHeight(34)
        self.pill_scroll.setVerticalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self.pill_scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarAsNeeded)
        self.pill_scroll.setStyleSheet("QScrollArea{border:none;background:transparent;}")
        self._pill_host = QWidget()
        self._pill_lay = QHBoxLayout(self._pill_host)
        self._pill_lay.setContentsMargins(0, 2, 0, 2)
        self._pill_lay.setSpacing(6)
        self._pill_lay.addStretch(1)
        self.pill_scroll.setWidget(self._pill_host)
        lay.addWidget(self.pill_scroll)

        # Compact live numeric hover readout bar
        self.lbl_hover_info = QLabel(tr("tl.hover_idle"))
        self.lbl_hover_info.setFixedHeight(24)
        self.lbl_hover_info.setStyleSheet(
            "background:#F8F9FA;color:#5F6368;border:1px solid #E8EAED;border-radius:6px;"
            "padding:0px 10px;font-size:11.5px;"
        )
        lay.addWidget(self.lbl_hover_info)

        self.fig = plt.Figure(figsize=(7.2, 4.9), dpi=100, facecolor="#FFFFFF")
        self.canvas = FigureCanvas(self.fig)
        self.canvas.setMouseTracking(True)
        self.canvas.mpl_connect("button_press_event", self._on_click)
        self.canvas.mpl_connect("motion_notify_event", self._on_mouse_move)
        self.canvas.mpl_connect("figure_leave_event", self._on_mouse_leave)
        lay.addWidget(self.canvas, 1)
        self.show_empty()

    def _clear_pills(self) -> None:
        self._pills.clear()
        while self._pill_lay.count():
            it = self._pill_lay.takeAt(0)
            w = it.widget()
            if w is not None:
                w.deleteLater()
        self._pill_lay.addStretch(1)

    def show_empty(self) -> None:
        self._axes = ()
        self._series_artists.clear()
        self._crosshairs.clear()
        self._play_markers.clear()
        self._pill_hovered_name = None
        self._chart_hovered_name = None
        self._last_hover_sec = None
        self._playhead_sec = None
        self._playhead_dur_sec = None
        self._playhead_name = None
        self._clear_pills()
        self.lbl_hover_info.setText(tr("tl.hover_idle"))
        self.fig.clear()
        ax = self.fig.add_subplot(111)
        ax.axis("off")
        ax.text(0.5, 0.5, tr("tl.empty"), ha="center", va="center", color="#94A3B8", fontsize=10.5)
        self.canvas.draw()

    def plot_timelines(self, results: List[SampleEvalResult]) -> None:
        self._results = results
        self._series_artists.clear()
        self._crosshairs.clear()
        self._play_markers.clear()
        self._pill_hovered_name = None
        self._chart_hovered_name = None
        self._last_hover_sec = None
        self._playhead_sec = None
        self._playhead_dur_sec = None
        self._playhead_name = None
        self._clear_pills()
        self.lbl_hover_info.setText(tr("tl.hover_idle"))

        self.cmb_play_target.clear()
        for r in results:
            self.cmb_play_target.addItem(r.name, r.path)
        for idx, r in enumerate(results):
            if not r.is_source:
                self.cmb_play_target.setCurrentIndex(idx)
                break

        self.fig.clear()
        ax1 = self.fig.add_subplot(311)
        ax_cl = self.fig.add_subplot(312, sharex=ax1)
        ax2 = self.fig.add_subplot(313, sharex=ax1)
        self._axes = (ax1, ax_cl, ax2)

        palette = ["#1A73E8", "#1E8E3E", "#F9AB00", "#9334E6", "#D93025", "#00897B"]
        vc_i = 0
        has_ut = False
        has_cl = False
        has_spk = False

        # Remove trailing stretch from pill layout before inserting pills
        if self._pill_lay.count() > 0:
            self._pill_lay.takeAt(self._pill_lay.count() - 1)

        for r in results:
            color = "#5F6368" if r.is_source else palette[vc_i % len(palette)]
            ls = "--" if r.is_source else "-"
            if not r.is_source:
                vc_i += 1

            pill = _SamplePill(r.name, color=color, is_source=r.is_source)
            pill.hovered.connect(self._on_pill_hover)
            pill.unhovered.connect(self._on_pill_unhover)
            pill.toggled_visibility.connect(self._on_pill_toggle)
            pill.solo_requested.connect(self._on_pill_solo)
            self._pill_lay.addWidget(pill)
            self._pills[r.name] = pill

            s_lines: List[Any] = []
            s_scats: List[Any] = []
            base_lws: List[float] = []

            ut = r.timelines.get("utmos") or []
            ut_pts = [((p["start"] + p["end"]) / 2.0, float(p["score"]), p) for p in ut]
            if ut_pts:
                has_ut = True
                xs = [pt[0] for pt in ut_pts]
                ys = [pt[1] for pt in ut_pts]
                (ln,) = ax1.plot(xs, ys, linestyle=ls, marker="o", markersize=3.5, linewidth=1.7, color=color)
                s_lines.append(ln)
                base_lws.append(1.7)
                mean_y = float(np.mean(ys))
                bad_pts = [(x, y) for x, y in zip(xs, ys) if y < 2.2 or (y - mean_y) <= -0.45]
                if bad_pts:
                    sc = ax1.scatter([p[0] for p in bad_pts], [p[1] for p in bad_pts], color="#D93025", marker="x", s=46, zorder=5)
                    s_scats.append(sc)

            cl = r.timelines.get("clarity") or []
            cl_pts = [((p["start"] + p["end"]) / 2.0, float(p["score"]), p) for p in cl]
            if cl_pts:
                has_cl = True
                xs = [pt[0] for pt in cl_pts]
                ys = [pt[1] for pt in cl_pts]
                (ln,) = ax_cl.plot(xs, ys, linestyle=ls, linewidth=1.4, color=color)
                s_lines.append(ln)
                base_lws.append(1.4)
                bad_pts = [
                    (x, y)
                    for (_, _, raw_p), x, y in zip(cl_pts, xs, ys)
                    if y < 2.2 or float(raw_p.get("smear_pct") or 0.0) >= 25.0
                ]
                if bad_pts:
                    sc = ax_cl.scatter([p[0] for p in bad_pts], [p[1] for p in bad_pts], color="#D93025", marker="x", s=42, zorder=5)
                    s_scats.append(sc)

            sp = r.timelines.get("timbre") or []
            sp_pts = [((p["start"] + p["end"]) / 2.0, float(p["sim"]), p) for p in sp]
            if sp_pts:
                has_spk = True
                xs = [pt[0] for pt in sp_pts]
                ys = [pt[1] for pt in sp_pts]
                (ln,) = ax2.plot(xs, ys, linestyle=ls, marker="s", markersize=3.0, linewidth=1.7, color=color)
                s_lines.append(ln)
                base_lws.append(1.7)
                bad_pts = [(x, y) for x, y in zip(xs, ys) if y < 0.72]
                if bad_pts:
                    sc = ax2.scatter([p[0] for p in bad_pts], [p[1] for p in bad_pts], color="#D93025", marker="x", s=46, zorder=5)
                    s_scats.append(sc)

            self._series_artists[r.name] = {
                "path": r.path,
                "lines": s_lines,
                "scatters": s_scats,
                "base_lws": base_lws,
                "visible": True,
                "color": color,
                "ut_pts": ut_pts,
                "cl_pts": cl_pts,
                "sp_pts": sp_pts,
            }

        self._pill_lay.addStretch(1)

        for ax in (ax1, ax_cl, ax2):
            ax.spines["top"].set_visible(False)
            ax.spines["right"].set_visible(False)
            ax.spines["left"].set_color("#DADCE0")
            ax.spines["bottom"].set_color("#DADCE0")
            ax.tick_params(colors="#5F6368", labelsize=8)
            ax.grid(True, axis="y", color="#F1F3F4", linestyle="-", linewidth=0.9)
            ch = ax.axvline(0.0, color="#5F6368", linestyle="--", linewidth=0.95, alpha=0.75, visible=False, zorder=8)
            pm = ax.axvline(0.0, color="#1A73E8", linestyle="-", linewidth=1.35, alpha=0.85, visible=False, zorder=9)
            self._crosshairs.append(ch)
            self._play_markers.append(pm)

        ax1.set_title(tr("tl.utmos_title"), fontsize=9.1, fontweight="bold", color="#202124", loc="left")
        ax1.set_ylabel(tr("tl.utmos_ylabel"), fontsize=8.5, color="#5F6368")
        ax1.set_ylim(1.0, 5.0)
        if not has_ut:
            ax1.text(0.5, 0.5, tr("tl.utmos_disabled"), ha="center", va="center", transform=ax1.transAxes, color="#80868B")

        max_pt_end = 0.0
        for r in results:
            max_pt_end = max(max_pt_end, float((r.dsp or {}).get("duration_sec") or 0.0))
            for tl_key in ("utmos", "clarity", "timbre"):
                pts = r.timelines.get(tl_key) or []
                if pts:
                    max_pt_end = max(max_pt_end, float(pts[-1].get("end", 0.0)))
        ax1.set_xlim(0.0, max(1.0, max_pt_end))

        ax_cl.set_title(tr("tl.clarity_title"), fontsize=9.1, fontweight="bold", color="#202124", loc="left")
        ax_cl.set_ylabel(tr("tl.clarity_ylabel"), fontsize=8.5, color="#5F6368")
        ax_cl.set_ylim(0.9, 5.1)
        ax_cl.axhline(2.2, color="#D93025", linestyle=":", linewidth=1.0, alpha=0.65)
        if not has_cl:
            ax_cl.text(0.5, 0.5, tr("tl.clarity_disabled"), ha="center", va="center", transform=ax_cl.transAxes, color="#80868B")

        ax2.set_title(tr("tl.timbre_title"), fontsize=9.1, fontweight="bold", color="#202124", loc="left")
        ax2.set_xlabel(tr("tl.xlabel"), fontsize=8.5, color="#5F6368")
        ax2.set_ylabel(tr("tl.timbre_ylabel"), fontsize=8.5, color="#5F6368")
        ax2.set_ylim(0.45, 1.02)
        ax2.axhline(0.72, color="#D93025", linestyle=":", linewidth=1.0, alpha=0.65)
        if not has_spk:
            ax2.text(0.5, 0.5, tr("tl.timbre_disabled"), ha="center", va="center", transform=ax2.transAxes, color="#80868B")

        self.fig.tight_layout(pad=0.9)
        self._apply_visual_state()

    def _active_focus_name(self) -> Optional[str]:
        cand = self._pill_hovered_name or self._chart_hovered_name
        if cand and self._series_artists.get(cand, {}).get("visible"):
            return cand
        return None

    def _apply_visual_state(self) -> None:
        focus = self._active_focus_name()
        for name, info in self._series_artists.items():
            vis = bool(info["visible"])
            is_foc = bool(focus == name and vis)
            dimmed = bool(focus is not None and focus != name)
            alpha = (1.0 if is_foc else (0.16 if dimmed else 0.90)) if vis else 0.0
            z_line = 10 if is_foc else (2 if dimmed else 4)
            z_scat = 11 if is_foc else (3 if dimmed else 5)
            for ln, blw in zip(info["lines"], info["base_lws"]):
                ln.set_visible(vis)
                ln.set_alpha(alpha)
                ln.set_linewidth(blw + (1.3 if is_foc else 0.0))
                ln.set_zorder(z_line)
            for sc in info["scatters"]:
                sc.set_visible(vis)
                sc.set_alpha(alpha)
                sc.set_zorder(z_scat)
            pill = self._pills.get(name)
            if pill is not None:
                pill.set_state(visible=vis, focused=is_foc)

        if self._last_hover_sec is not None:
            self._update_hover_readout(self._last_hover_sec, focus_name=focus)
        self.canvas.draw_idle()

    def _select_play_target_by_name(self, name: str) -> None:
        idx = self.cmb_play_target.findText(name)
        if idx >= 0:
            self.cmb_play_target.setCurrentIndex(idx)

    def _on_pill_hover(self, name: str) -> None:
        self._pill_hovered_name = name
        self._apply_visual_state()

    def _on_pill_unhover(self, name: str) -> None:
        if self._pill_hovered_name == name:
            self._pill_hovered_name = None
        self._apply_visual_state()

    def _on_pill_toggle(self, name: str) -> None:
        info = self._series_artists.get(name)
        if not info:
            return
        info["visible"] = not info["visible"]
        if not info["visible"] and self._pill_hovered_name == name:
            self._pill_hovered_name = None
        vis_names = [n for n, d in self._series_artists.items() if d["visible"]]
        if len(vis_names) == 1:
            self._select_play_target_by_name(vis_names[0])
        self._apply_visual_state()

    def _on_pill_solo(self, name: str) -> None:
        vis_names = [n for n, d in self._series_artists.items() if d["visible"]]
        already_solo = (len(vis_names) == 1 and vis_names[0] == name)
        if already_solo:
            self.show_all_samples()
            return
        for n, d in self._series_artists.items():
            d["visible"] = (n == name)
        self._select_play_target_by_name(name)
        self._apply_visual_state()

    def show_all_samples(self) -> None:
        for d in self._series_artists.values():
            d["visible"] = True
        self._pill_hovered_name = None
        self._chart_hovered_name = None
        self._apply_visual_state()

    def _nearest_pt(self, pts: List[tuple], x_sec: float) -> Optional[tuple]:
        if not pts:
            return None
        return min(pts, key=lambda p: abs(float(p[0]) - x_sec))

    def _update_hover_readout(self, x_sec: float, focus_name: Optional[str] = None) -> None:
        target = focus_name
        if not target:
            vis = [n for n, d in self._series_artists.items() if d["visible"]]
            cur = self.cmb_play_target.currentText()
            target = cur if cur in vis else (vis[0] if vis else None)
        if not target or target not in self._series_artists:
            self.lbl_hover_info.setText(f"{_fmt_tl_sec(x_sec)} | —")
            return

        info = self._series_artists[target]
        is_zh = get_ui_language() == "zh"
        parts: List[str] = []

        cl_p = self._nearest_pt(info["cl_pts"], x_sec)
        if cl_p is not None and abs(cl_p[0] - x_sec) <= 1.2:
            raw = cl_p[2]
            mh = raw.get("mid_hnr")
            sm = float(raw.get("smear_pct") or 0.0)
            ex = []
            if mh is not None:
                ex.append(f"MidHNR {float(mh):+.1f} dB")
            if sm >= 15.0:
                ex.append(f"{'湿糊' if is_zh else 'Smear'} {sm:.0f}%")
            tail = f" ({' · '.join(ex)})" if ex else ""
            parts.append(f"{'清脆度' if is_zh else 'Clarity'} {cl_p[1]:.2f}{tail}")

        ut_p = self._nearest_pt(info["ut_pts"], x_sec)
        if ut_p is not None and abs(ut_p[0] - x_sec) <= 3.0:
            parts.append(f"UTMOS {ut_p[1]:.2f}")

        sp_p = self._nearest_pt(info["sp_pts"], x_sec)
        if sp_p is not None and abs(sp_p[0] - x_sec) <= 3.0:
            parts.append(f"{'音色' if is_zh else 'Timbre'} {sp_p[1]:.3f}")

        detail = " · ".join(parts) if parts else ("暂无数据点" if is_zh else "No sample point")
        if self._playhead_sec is not None and abs(x_sec - self._playhead_sec) < 1e-4:
            dur_str = f" / {_fmt_tl_sec(self._playhead_dur_sec)}" if (self._playhead_dur_sec and self._playhead_dur_sec > 0) else ""
            prefix = f"▶ {_fmt_tl_sec(x_sec)}{dur_str}"
        else:
            prefix = _fmt_tl_sec(x_sec)
        self.lbl_hover_info.setText(f"{prefix}  |  {target}:  {detail}")
        self.lbl_hover_info.setStyleSheet(
            f"background:#EEF4FF;color:#202124;border:1px solid {info['color']};"
            "border-radius:6px;padding:0px 10px;font-size:11.5px;font-weight:600;"
            "font-family:Consolas, Menlo, 'Microsoft YaHei', sans-serif;"
        )

    def set_playhead_position(self, path: str, pos_ms: int, dur_ms: int) -> None:
        """Synchronize the 3-track blue playhead line and readout directly from AudioPlayerBar at ms granularity."""
        if not self._axes or not self._series_artists:
            return
        sec = max(0.0, float(pos_ms) / 1000.0)
        dur_sec = max(0.0, float(dur_ms) / 1000.0) if dur_ms > 0 else None
        self._playhead_sec = sec
        self._playhead_dur_sec = dur_sec

        res_p = ""
        try:
            res_p = str(Path(path).resolve()) if path else ""
        except Exception:
            res_p = str(path or "")

        matched_name: Optional[str] = None
        for name, info in self._series_artists.items():
            try:
                cand_p = str(Path(str(info["path"])).resolve())
            except Exception:
                cand_p = str(info["path"])
            if res_p and cand_p == res_p:
                matched_name = name
                break
        if matched_name:
            self._playhead_name = matched_name
            if self.cmb_play_target.currentText() != matched_name:
                self._select_play_target_by_name(matched_name)

        for pm in self._play_markers:
            pm.set_xdata([sec, sec])
            pm.set_visible(True)

        if self._last_hover_sec is None:
            self._update_hover_readout(sec, focus_name=self._active_focus_name() or self._playhead_name)

        if self.isVisible():
            self.canvas.draw_idle()

    def _on_mouse_move(self, event) -> None:
        if not self._axes or event.inaxes not in self._axes or event.xdata is None:
            if self._crosshairs and any(ch.get_visible() for ch in self._crosshairs):
                self._on_mouse_leave(event)
            return
        x = max(0.0, float(event.xdata))
        self._last_hover_sec = x
        for ch in self._crosshairs:
            ch.set_xdata([x, x])
            ch.set_visible(True)

        # Find nearest visible curve on the hovered subplot for subtle chart hover highlight
        ax = event.inaxes
        ax_idx = self._axes.index(ax)
        pt_key = ("ut_pts", "cl_pts", "sp_pts")[ax_idx]
        xmin, xmax = ax.get_xlim()
        ymin, ymax = ax.get_ylim()
        xr = max(1e-6, abs(xmax - xmin))
        yr = max(1e-6, abs(ymax - ymin))
        best_name = None
        best_dist = 0.14
        if event.ydata is not None:
            yd = float(event.ydata)
            for name, info in self._series_artists.items():
                if not info["visible"]:
                    continue
                pts = info[pt_key]
                if len(pts) < 1:
                    continue
                xs = np.array([p[0] for p in pts], dtype=np.float64)
                ys = np.array([p[1] for p in pts], dtype=np.float64)
                y_interp = float(np.interp(x, xs, ys))
                dist = abs(y_interp - yd) / yr
                # Only trigger when x is close to the curve x span
                if x < xs[0] - 0.03 * xr or x > xs[-1] + 0.03 * xr:
                    continue
                if dist < best_dist:
                    best_dist = dist
                    best_name = name

        changed_focus = best_name != self._chart_hovered_name
        self._chart_hovered_name = best_name
        if changed_focus:
            self._apply_visual_state()
        else:
            self._update_hover_readout(x, focus_name=self._active_focus_name())
            self.canvas.draw_idle()

    def _on_mouse_leave(self, event) -> None:
        self._last_hover_sec = None
        self._chart_hovered_name = None
        for ch in self._crosshairs:
            ch.set_visible(False)
        if self._playhead_sec is not None:
            self._update_hover_readout(self._playhead_sec, focus_name=self._playhead_name)
        else:
            self.lbl_hover_info.setText(tr("tl.hover_idle"))
            self.lbl_hover_info.setStyleSheet(
                "background:#F8F9FA;color:#5F6368;border:1px solid #E8EAED;border-radius:6px;"
                "padding:0px 10px;font-size:11.5px;"
            )
        self._apply_visual_state()

    def _on_click(self, event) -> None:
        if event.xdata is None or not self._results or event.inaxes not in self._axes:
            return
        click_sec = max(0.0, float(event.xdata))
        self._playhead_sec = click_sec
        for pm in self._play_markers:
            pm.set_xdata([click_sec, click_sec])
            pm.set_visible(True)

        # Prefer focused sample when clicking a highlighted curve
        foc = self._active_focus_name()
        if foc:
            self._select_play_target_by_name(foc)
        self.canvas.draw_idle()

        idx = self.cmb_play_target.currentIndex()
        if idx < 0:
            return
        path = self.cmb_play_target.itemData(idx)
        name = self.cmb_play_target.itemText(idx)
        if path:
            self.seek_play_requested.emit(str(path), str(name), click_sec)


class SpectrogramCompareWidget(QWidget):
    """Side-by-side Mel-Spectrogram comparison (0~8kHz) to inspect muffling, noise floor, or vocoder banding."""

    def __init__(self, parent=None) -> None:
        super().__init__(parent)
        self._results: List[SampleEvalResult] = []

        lay = QVBoxLayout(self)
        lay.setContentsMargins(4, 4, 4, 4)
        lay.setSpacing(6)

        bar = QHBoxLayout()
        bar.addWidget(QLabel(tr("mel.sample_a")))
        self.cmb_a = QComboBox()
        self.cmb_a.setMinimumWidth(150)
        bar.addWidget(self.cmb_a)
        bar.addWidget(QLabel(tr("mel.sample_b")))
        self.cmb_b = QComboBox()
        self.cmb_b.setMinimumWidth(150)
        bar.addWidget(self.cmb_b)
        btn_draw = QPushButton(tr("mel.refresh"))
        btn_draw.setObjectName("MiniBtn")
        btn_draw.clicked.connect(self.render_selected)
        bar.addWidget(btn_draw)
        bar.addStretch(1)
        lay.addLayout(bar)

        self.fig = plt.Figure(figsize=(7.2, 5.2), dpi=100, facecolor="#FFFFFF")
        self.canvas = FigureCanvas(self.fig)
        lay.addWidget(self.canvas, 1)
        self.show_empty()

    def show_empty(self) -> None:
        self.fig.clear()
        ax = self.fig.add_subplot(111)
        ax.axis("off")
        ax.text(
            0.5,
            0.5,
            tr("mel.empty"),
            ha="center",
            va="center",
            color="#94A3B8",
            fontsize=10.5,
        )
        self.canvas.draw()

    def set_results(self, results: List[SampleEvalResult]) -> None:
        self._results = results
        self.cmb_a.clear()
        self.cmb_b.clear()
        for r in results:
            self.cmb_a.addItem(r.name, r.path)
            self.cmb_b.addItem(r.name, r.path)
        if len(results) >= 2:
            self.cmb_a.setCurrentIndex(0)
            self.cmb_b.setCurrentIndex(1)
        self.show_empty()

    def render_selected(self) -> None:
        if not self._results:
            return
        ia = self.cmb_a.currentIndex()
        ib = self.cmb_b.currentIndex()
        pairs = []
        if ia >= 0:
            pairs.append((self.cmb_a.itemText(ia), self.cmb_a.itemData(ia)))
        if ib >= 0 and ib != ia:
            pairs.append((self.cmb_b.itemText(ib), self.cmb_b.itemData(ib)))
        if not pairs:
            return

        self.fig.clear()
        n = len(pairs)
        for idx, (name, path) in enumerate(pairs, 1):
            ax = self.fig.add_subplot(n, 1, idx)
            try:
                _, wav_16k, _, _ = load_audio_multi(str(path))
                S = librosa.feature.melspectrogram(y=wav_16k, sr=16000, n_fft=1024, hop_length=256, n_mels=80, fmax=8000)
                S_db = librosa.power_to_db(S, ref=np.max)
                librosa.display.specshow(S_db, sr=16000, hop_length=256, x_axis="time", y_axis="mel", fmax=8000, ax=ax, cmap="magma")
                ax.set_title(tr("mel.plot_title", name=name), fontsize=9, fontweight="bold")
                ax.set_ylabel("Hz", fontsize=8)
                if idx < n:
                    ax.set_xlabel("")
                else:
                    ax.set_xlabel(tr("mel.xlabel"), fontsize=8.5)
            except Exception as exc:
                ax.axis("off")
                ax.text(0.5, 0.5, f"频谱渲染失败: {exc}", ha="center", va="center", color="#DC2626")

        self.fig.tight_layout(pad=1.1)
        self.canvas.draw()
