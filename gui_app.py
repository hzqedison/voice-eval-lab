"""Google Material 3 style native PySide6 desktop workstation for Voice Eval Lab."""

from __future__ import annotations

import copy
import os
import subprocess
import sys
import threading
import traceback
from pathlib import Path

ROOT_DIR = Path(__file__).resolve().parent
if str(ROOT_DIR) not in sys.path:
    sys.path.insert(0, str(ROOT_DIR))
os.chdir(ROOT_DIR)
if sys.platform == "darwin":
    os.environ.setdefault("QT_MEDIA_BACKEND", "darwin")

# CRITICAL: Force all 8 engine caches into `<project_root>/models_cache/` BEFORE importing torch/hf/ms
from vc_eval import __version__  # noqa: E402
from vc_eval.net_env import configure_local_model_cache  # noqa: E402

configure_local_model_cache()

SINGLE_INSTANCE_KEY = "voice_eval_lab_single_instance_v1"


def _setup_windowless_streams() -> Path:
    log_dir = ROOT_DIR / "results"
    log_dir.mkdir(exist_ok=True)
    log_path = log_dir / "gui_runtime.log"
    if sys.stdout is None or sys.stderr is None:
        log_fp = open(log_path, "a", encoding="utf-8", buffering=1)
        if sys.stdout is None:
            sys.stdout = log_fp
        if sys.stderr is None:
            sys.stderr = log_fp
    return log_path


_SPLASH_STATE_PATH = ROOT_DIR / "results" / ".splash_state.json"


def _update_splash_state(pct: int, stage: str, close: bool = False) -> None:
    if _SPLASH_PROC is None:
        return
    try:
        from vc_eval.gui.splash import write_splash_state

        write_splash_state(_SPLASH_STATE_PATH, pct=pct, stage=stage, close=close)
    except Exception:
        pass


def _launch_fast_splash() -> subprocess.Popen | None:
    if (
        sys.platform == "darwin"
        or os.environ.get("QT_QPA_PLATFORM") == "offscreen"
        or os.environ.get("VC_EVAL_NO_SPLASH") == "1"
    ):
        return None
    try:
        from vc_eval.gui.splash import write_splash_state

        write_splash_state(_SPLASH_STATE_PATH, pct=12, stage="checking_env", close=False)
        creationflags = getattr(subprocess, "CREATE_NO_WINDOW", 0)
        return subprocess.Popen(
            [
                sys.executable,
                "-m",
                "vc_eval.gui.splash",
                "--state",
                str(_SPLASH_STATE_PATH),
                "--version",
                __version__,
            ],
            cwd=str(ROOT_DIR),
            creationflags=creationflags,
        )
    except Exception:
        return None


_LOG_PATH = _setup_windowless_streams()
_SPLASH_PROC = _launch_fast_splash() if __name__ == "__main__" else None
_update_splash_state(30, "loading_torch")

# CRITICAL on Windows: import torch BEFORE PySide6 to prevent Qt/CUDA DLL loader deadlock
import torch  # noqa: E402, F401
_update_splash_state(64, "building_ui")
import yaml  # noqa: E402
from PySide6.QtCore import QEasingCurve, QEvent, QObject, QRectF, QSize, Qt, QThread, QTimer, QUrl, QVariantAnimation, Signal  # noqa: E402
from PySide6.QtGui import QColor, QDesktopServices, QFont, QIcon, QLinearGradient, QPainter, QPainterPath, QPen  # noqa: E402
from PySide6.QtNetwork import QLocalServer, QLocalSocket  # noqa: E402
from PySide6.QtWidgets import (  # noqa: E402
    QApplication,
    QCheckBox,
    QComboBox,
    QDialog,
    QFileDialog,
    QFrame,
    QGridLayout,
    QHBoxLayout,
    QHeaderView,
    QLabel,
    QLineEdit,
    QMainWindow,
    QMessageBox,
    QPlainTextEdit,
    QProgressBar,
    QPushButton,
    QSizePolicy,
    QStackedWidget,
    QTableWidget,
    QTableWidgetItem,
    QTabWidget,
    QTextBrowser,
    QTextEdit,
    QVBoxLayout,
    QWidget,
)

from vc_eval.gui.session import (  # noqa: E402
    AppSessionState,
    DEFAULT_WEIGHTS,
    load_user_theme_pref,
    load_user_ui_language_pref,
    load_user_ui_mode_pref,
    save_ui_language_only,
    save_user_theme_pref,
    save_user_ui_language_pref,
    save_user_ui_mode_pref,
)
from vc_eval.engines import get_all_plugins  # noqa: E402
from vc_eval.gui.shell import make_brand_badge_pixmap, make_engine_logo_icon, make_studio_icon  # noqa: E402
from vc_eval.gui.styles import APP_QSS, apply_app_theme, get_current_theme, get_theme_tokens  # noqa: E402
from vc_eval.gui.tab_compare import CompareTab  # noqa: E402
from vc_eval.gui.widgets import AudioPlayerBar  # noqa: E402
from vc_eval.gui.workflow_pages import (  # noqa: E402
    QualityStepperBar,
    WorkflowEvalCalibPage,
    WorkflowImportPage,
)
from vc_eval.i18n import (  # noqa: E402
    UI_LANGUAGES,
    get_ui_language,
    resolve_ui_language,
    set_ui_language,
    tr,
    tr_metric_guide_entries,
    tr_score_col,
)

USER_PREFS_PATH = ROOT_DIR / "results" / ".user_prefs.json"
from vc_eval.app_updater import (  # noqa: E402
    GITHUB_RELEASES_WEB,
    check_github_release_update,
    detect_install_mode,
    load_updater_prefs,
    perform_app_update,
    save_updater_prefs,
    schedule_app_restart,
)
from vc_eval.human_aligner import load_evolution_history, load_vote_bank  # noqa: E402
from vc_eval.net_env import configure_hf_mirror, inspect_models_status  # noqa: E402
from vc_eval.scoring import (  # noqa: E402
    GRADE_BANDS,
    METRIC_TOOLTIPS,
    PERCEPTUAL_VETO_RULES,
    compute_effective_weight_breakdown,
)


def _close_splash(graceful: bool = False) -> None:
    global _SPLASH_PROC
    if _SPLASH_PROC is not None:
        if graceful:
            _update_splash_state(100, "ready", close=True)
            try:
                _SPLASH_PROC.wait(timeout=0.35)
            except Exception:
                pass
        try:
            if _SPLASH_PROC.poll() is None:
                _SPLASH_PROC.terminate()
        except Exception:
            pass
        _SPLASH_PROC = None
    try:
        if _SPLASH_STATE_PATH.exists():
            _SPLASH_STATE_PATH.unlink()
    except Exception:
        pass


def _weight_source_pill_meta(source: str, content_type: str = "speech") -> tuple[str, str]:
    """Return `(short_label, qss_object_name)` for the global top-right weight pill."""
    src = (source or "default").strip().lower()
    short_map = {
        "default": "top.wpill_default",
        "preset:balanced": "top.wpill_balanced",
        "preset:gaming": "top.wpill_gaming",
        "preset:entertainment": "top.wpill_ent",
        "preset:singing": "top.wpill_singing",
        "preset:us_eu_gaming": "top.wpill_us_eu",
        "preset:jp_kr_vtuber": "top.wpill_jp_kr",
        "preset:cn_voiceroom": "top.wpill_cn_vr",
        "preset:sea_mobile_voip": "top.wpill_sea",
        "blind": "top.wpill_blind",
        "saved": "top.wpill_saved",
        "manual": "top.wpill_manual",
    }
    lbl = tr(short_map.get(src, "top.wpill_manual"))
    if src == "preset:singing" or (content_type == "singing" and src == "default"):
        obj = "WeightPillSinging"
    elif src in ("blind", "saved"):
        obj = "WeightPillCalibrated"
    elif src == "manual":
        obj = "WeightPillCustom"
    else:
        obj = "WeightPillDefault"
    return lbl, obj


class ScoringRulesAndWeightsDialog(QDialog):
    """3-Tab transparent global dashboard: Active Weights & Real Engine Shares, Veto Rules, 21 Engines & Evolution."""

    def __init__(
        self,
        parent=None,
        cfg: dict | None = None,
        get_state_fn=None,
        on_apply_preset=None,
        on_open_sliders=None,
        on_open_blind=None,
        on_rules_changed=None,
        persist_config: bool = True,
    ) -> None:
        super().__init__(parent)
        self.cfg = cfg if cfg is not None else (getattr(parent, "cfg", None) or {})
        self.get_state_fn = get_state_fn
        self.on_apply_preset = on_apply_preset
        self.on_open_sliders = on_open_sliders
        self.on_open_blind = on_open_blind
        self.on_rules_changed = on_rules_changed
        self.persist_config = bool(persist_config)

        self.setWindowTitle(tr("guide.dlg_title"))
        self.resize(780, 600)
        lay = QVBoxLayout(self)
        lay.setContentsMargins(16, 14, 16, 14)
        lay.setSpacing(10)

        self.tabs = QTabWidget()
        lay.addWidget(self.tabs, 1)

        # ---- Tab 1: Active Weights & Real Per-Engine Contribution ----
        t1 = QWidget()
        t1_l = QVBoxLayout(t1)
        t1_l.setContentsMargins(10, 10, 10, 10)
        t1_l.setSpacing(8)

        self.lbl_state = QLabel("")
        self.lbl_state.setTextFormat(Qt.RichText)
        self.lbl_state.setWordWrap(True)
        t1_l.addWidget(self.lbl_state)

        # 4-Dimension visual percentage bars
        bars_card = QFrame()
        bars_card.setObjectName("SubtleCard")
        bl = QGridLayout(bars_card)
        bl.setContentsMargins(12, 8, 12, 8)
        bl.setSpacing(6)
        self._dim_bars: dict[str, tuple[QProgressBar, QLabel]] = {}
        tok_dlg = get_theme_tokens(get_current_theme())
        bar_colors = {
            "naturalness": "#F2581B",
            "acoustic": "#3B82F6",
            "intelligibility": "#16A34A",
            "stability": "#D97706",
        }
        for r_i, gkey in enumerate(("naturalness", "acoustic", "intelligibility", "stability")):
            lbl_g = QLabel(f"<b>{tr('grp.' + gkey)}</b>")
            bar = QProgressBar()
            bar.setRange(0, 100)
            bar.setTextVisible(False)
            bar.setFixedHeight(10)
            col_hex = bar_colors[gkey]
            bar.setStyleSheet(
                f"QProgressBar {{ background:{tok_dlg['inset']}; border:none; border-radius:5px; }}"
                f"QProgressBar::chunk {{ background:{col_hex}; border-radius:5px; }}"
            )
            lbl_v = QLabel("25%")
            lbl_v.setFixedWidth(44)
            lbl_v.setAlignment(Qt.AlignRight | Qt.AlignVCenter)
            lbl_v.setStyleSheet(f"font-weight:700; color:{col_hex};")
            bl.addWidget(lbl_g, r_i, 0)
            bl.addWidget(bar, r_i, 1)
            bl.addWidget(lbl_v, r_i, 2)
            self._dim_bars[gkey] = (bar, lbl_v)
        bl.setColumnStretch(1, 1)
        t1_l.addWidget(bars_card)

        # Quick 1-click preset switcher
        if self.on_apply_preset is not None:
            lbl_qp = QLabel(tr("guide.quick_presets_lbl"))
            lbl_qp.setStyleSheet(f"font-weight:600; color:{tok_dlg['ink_sub']}; font-size:12px;")
            t1_l.addWidget(lbl_qp)
            qp_grid = QGridLayout()
            qp_grid.setSpacing(6)
            presets_spec = [
                ("balanced", "top.wpill_balanced"),
                ("gaming", "top.wpill_gaming"),
                ("entertainment", "top.wpill_ent"),
                ("singing", "top.wpill_singing"),
                ("us_eu_gaming", "top.wpill_us_eu"),
                ("jp_kr_vtuber", "top.wpill_jp_kr"),
                ("cn_voiceroom", "top.wpill_cn_vr"),
                ("sea_mobile_voip", "top.wpill_sea"),
            ]
            for idx_p, (pk, lk) in enumerate(presets_spec):
                bp = QPushButton(tr(lk))
                bp.setObjectName("MiniBtn")
                bp.clicked.connect(lambda _=False, key=pk: self._apply_preset_and_refresh(key))
                qp_grid.addWidget(bp, idx_p // 4, idx_p % 4)
            t1_l.addLayout(qp_grid)

        self.tbl_eff = QTableWidget(0, 5)
        self.tbl_eff.setIconSize(QSize(18, 18))
        self.tbl_eff.setHorizontalHeaderLabels(tr("guide.tbl_eff_hdrs").split("|"))
        self.tbl_eff.verticalHeader().setVisible(False)
        self.tbl_eff.verticalHeader().setDefaultSectionSize(28)
        self.tbl_eff.setAlternatingRowColors(True)
        self.tbl_eff.setEditTriggers(QTableWidget.NoEditTriggers)
        self.tbl_eff.horizontalHeader().setSectionResizeMode(1, QHeaderView.Stretch)
        for c_i, w_px in [(0, 125), (2, 72), (3, 88), (4, 118)]:
            self.tbl_eff.setColumnWidth(c_i, w_px)
        t1_l.addWidget(self.tbl_eff, 1)

        self.lbl_eff_note = QLabel("")
        self.lbl_eff_note.setObjectName("SubHint")
        self.lbl_eff_note.setWordWrap(True)
        t1_l.addWidget(self.lbl_eff_note)
        self.tabs.addTab(t1, tr("guide.tab_weights"))

        # ---- Tab 2: Grade Bands & Perceptual Veto Rules + Live De-ID Hard Cap Gate Control ----
        t2 = QWidget()
        t2_l = QVBoxLayout(t2)
        t2_l.setContentsMargins(10, 10, 10, 10)
        t2_l.setSpacing(8)

        dg_card = QFrame()
        dg_card.setObjectName("SubtleCard")
        dg_row = QHBoxLayout(dg_card)
        dg_row.setContentsMargins(12, 8, 12, 8)
        dg_row.setSpacing(10)
        dg_cfg = self.cfg.setdefault("deid_gate", {})
        self.chk_deid_gate = QCheckBox(tr("guide.deid_gate_chk"))
        self.chk_deid_gate.setChecked(bool(dg_cfg.get("enabled", True)))
        lbl_dgm = QLabel(tr("guide.deid_mode_lbl"))
        lbl_dgm.setStyleSheet(f"font-weight:600; color:{tok_dlg['ink_sub']};")
        self.cmb_deid_mode = QComboBox()
        self.cmb_deid_mode.setSizeAdjustPolicy(QComboBox.AdjustToMinimumContentsLengthWithIcon)
        self.cmb_deid_mode.setMinimumContentsLength(12)
        self.cmb_deid_mode.addItem(tr("guide.deid_mode_std"), "standard")
        self.cmb_deid_mode.addItem(tr("guide.deid_mode_mild"), "mild_beautify")
        cur_dgm = str(dg_cfg.get("mode", "standard") or "standard").strip().lower()
        idx_dgm = self.cmb_deid_mode.findData(cur_dgm)
        self.cmb_deid_mode.setCurrentIndex(idx_dgm if idx_dgm >= 0 else 0)
        self.cmb_deid_mode.setEnabled(self.chk_deid_gate.isChecked())
        self.chk_deid_gate.toggled.connect(self._on_deid_gate_changed)
        self.cmb_deid_mode.currentIndexChanged.connect(self._on_deid_gate_changed)
        dg_row.addWidget(self.chk_deid_gate)
        dg_row.addStretch(1)
        dg_row.addWidget(lbl_dgm)
        dg_row.addWidget(self.cmb_deid_mode)
        t2_l.addWidget(dg_card)

        self.txt_rules = QTextBrowser()
        self.txt_rules.setStyleSheet("border: none;")
        t2_l.addWidget(self.txt_rules, 1)
        self.tabs.addTab(t2, tr("guide.tab_rules"))

        # ---- Tab 3: 18 Engines Encyclopedia & Self-Evolution Status ----
        t3 = QWidget()
        t3_l = QVBoxLayout(t3)
        t3_l.setContentsMargins(10, 10, 10, 10)
        self.txt_engines = QTextBrowser()
        self.txt_engines.setStyleSheet("border: none;")
        t3_l.addWidget(self.txt_engines, 1)
        self.tabs.addTab(t3, tr("guide.tab_engines"))

        # Footer deep links + Close
        foot = QHBoxLayout()
        foot.setSpacing(8)
        if self.on_open_sliders is not None:
            btn_sl = QPushButton(tr("guide.btn_go_sliders"))
            btn_sl.setObjectName("TonalBtn")
            btn_sl.clicked.connect(lambda: (self.accept(), self.on_open_sliders()))
            foot.addWidget(btn_sl)
        if self.on_open_blind is not None:
            btn_bl = QPushButton(tr("guide.btn_go_blind"))
            btn_bl.setObjectName("TonalBtn")
            btn_bl.clicked.connect(lambda: (self.accept(), self.on_open_blind()))
            foot.addWidget(btn_bl)
        foot.addStretch(1)
        btn_ok = QPushButton(tr("btn.close"))
        btn_ok.setObjectName("PrimaryBtn")
        btn_ok.clicked.connect(self.accept)
        foot.addWidget(btn_ok)
        lay.addLayout(foot)

        self.refresh_contents()

    def _current_state(self) -> dict:
        if callable(self.get_state_fn):
            return self.get_state_fn()
        return {
            "weights": dict(self.cfg.get("weights", DEFAULT_WEIGHTS)),
            "source": "default",
            "selected_engines": None,
            "content_type": str(self.cfg.get("runtime", {}).get("content_type", "speech")),
        }

    def _apply_preset_and_refresh(self, preset_key: str) -> None:
        if callable(self.on_apply_preset):
            self.on_apply_preset(preset_key)
        self.refresh_contents()

    def _on_deid_gate_changed(self, *_args) -> None:
        enabled = bool(self.chk_deid_gate.isChecked())
        mode = str(self.cmb_deid_mode.currentData() or "standard")
        self.cmb_deid_mode.setEnabled(enabled)
        dg_cfg = self.cfg.setdefault("deid_gate", {})
        dg_cfg["enabled"] = enabled
        dg_cfg["mode"] = mode
        if self.persist_config and os.environ.get("QT_QPA_PLATFORM") != "offscreen":
            try:
                cfg_p = ROOT_DIR / "config.yaml"
                if cfg_p.is_file():
                    with open(cfg_p, "w", encoding="utf-8") as f:
                        yaml.safe_dump(self.cfg, f, allow_unicode=True, sort_keys=False)
            except Exception:
                pass
        if callable(self.on_rules_changed):
            self.on_rules_changed()
        self.refresh_contents()

    def refresh_contents(self) -> None:
        st = self._current_state()
        bd = compute_effective_weight_breakdown(
            self.cfg,
            selected_engines=st.get("selected_engines"),
            weights_override=st.get("weights"),
            content_type=st.get("content_type", "speech"),
        )
        src_lbl, _ = _weight_source_pill_meta(st.get("source", "default"), st.get("content_type", "speech"))
        ctype_lbl = tr("cmp.content_singing") if bd["content_type"] == "singing" else tr("cmp.content_speech")
        self.lbl_state.setText(
            tr(
                "guide.active_state_line",
                src=src_lbl,
                ctype=ctype_lbl,
                en=bd["active_engine_count"],
                tot=bd["total_engine_count"],
            )
        )

        gw = bd["group_weights"]
        for gkey, (bar, lbl_v) in self._dim_bars.items():
            pct = int(round(float(gw.get(gkey, 0.0)) * 100.0))
            bar.setValue(pct)
            lbl_v.setText(f"{pct}%")

        rows = bd["rows"]
        self.tbl_eff.setRowCount(len(rows))
        theme_name = get_current_theme()
        tok = get_theme_tokens(theme_name)
        for i, row in enumerate(rows):
            grp_txt = tr("grp." + row["group"])
            eng_hdr, eng_tip = tr_score_col(row["col_key"], row["header"], row["tooltip"])
            st_txt = tr("guide.status_on") if row["enabled"] else tr("guide.status_off")
            in_g = f"{row['group_share_pct']:.1f}%" if row["enabled"] else "-"
            tot_s = f"{row['total_share_pct']:.1f}%" if row["enabled"] else "-"
            eng_logo_key = row.get("engine_key") or row.get("col_key", "")
            for c_i, txt in enumerate([grp_txt, eng_hdr, st_txt, in_g, tot_s]):
                it = QTableWidgetItem(txt)
                if c_i == 1:
                    it.setIcon(make_engine_logo_icon(eng_logo_key, size=16, theme=theme_name))
                it.setToolTip(eng_tip)
                if c_i in (2, 3, 4):
                    it.setTextAlignment(Qt.AlignCenter)
                if not row["enabled"]:
                    it.setForeground(QColor(tok["ink_muted"]))
                elif c_i == 2:
                    it.setForeground(QColor(tok["emerald"]))
                    f = QFont()
                    f.setBold(True)
                    it.setFont(f)
                elif c_i == 4:
                    it.setForeground(QColor(tok["accent"]))
                    f = QFont()
                    f.setBold(True)
                    it.setFont(f)
                self.tbl_eff.setItem(i, c_i, it)

        g3_asr_pct = 0 if not bd.get("g3_has_asr") else (35 if bd.get("content_type") == "singing" else 60)
        g3_dsp_pct = 100 - g3_asr_pct
        self.lbl_eff_note.setText(
            tr(
                "guide.eff_note",
                g3_asr=g3_asr_pct,
                g3_dsp_pct=g3_dsp_pct,
                g3_dsp=bd["g3_acoustic_clarity_total_pct"],
            )
        )

        # Tab 2 HTML: Grades + Exact Perceptual Veto Rules
        is_dark_dlg = get_current_theme() == "dark"
        grade_rows = "".join(
            f"<tr><td style='padding:5px 8px;'><span style='background:{tok['inset'] if is_dark_dlg else bg};color:{fg};border:1px solid {tok['hairline']};padding:2px 8px;border-radius:10px;font-weight:600;'>{tr('diag.grade_badge', g=g)}</span></td>"
            f"<td style='padding:5px 8px;color:{tok['ink']};'><b>≥ {th:.2f}</b></td><td style='padding:5px 8px;color:{tok['ink_sub']};'>{tr('grade.' + g)}</td></tr>"
            for g, th, desc, fg, bg in GRADE_BANDS
        )
        v_cols = tr("guide.veto_cols").split("|")
        veto_rows = "".join(
            f"<tr><td style='padding:5px 8px;color:{tok['ink']};'><b>{tr('guide.veto_' + vr['key'])}</b></td>"
            f"<td style='padding:5px 8px;color:{tok['ink_sub']};'><code>{vr['trigger']}</code></td>"
            f"<td style='padding:5px 8px;color:{tok['ink_sub']};'>{' + '.join(tr('grp.' + g) for g in vr['groups'])}</td>"
            f"<td style='padding:5px 8px;color:{tok['crimson']};font-weight:600;'>{vr['max_penalty']}</td></tr>"
            for vr in PERCEPTUAL_VETO_RULES
        )
        pen_cfg = self.cfg.get("penalties", {}) if isinstance(self.cfg, dict) else {}
        pen_on = bool(pen_cfg.get("enabled", True))
        pen_note = tr(
            "guide.pen_cap_line",
            g1=float(pen_cfg.get("g1_max_pen", 1.25)),
            g2=float(pen_cfg.get("g2_max_pen", 1.25)),
            g4=float(pen_cfg.get("g4_max_pen", 0.90)),
            state=tr("guide.status_on") if pen_on else tr("guide.status_off"),
        )
        self.txt_rules.setHtml(
            f"<h3 style='color:{tok['ink']};margin-top:0;'>{tr('guide.grades_hdr')}</h3>"
            f"<table width='100%' border='1' cellspacing='0' style='border-collapse:collapse;border-color:{tok['hairline']};font-size:12.5px;background:{tok['surface']};'>"
            f"<tr style='background:{tok['surface_alt']};color:{tok['ink_sub']};'><th style='padding:6px;width:72px;'>{tr('guide.th_grade')}</th><th style='width:96px;'>{tr('guide.th_threshold')}</th><th style='text-align:left;padding:6px 8px;'>{tr('guide.th_desc')}</th></tr>"
            f"{grade_rows}</table>"
            f"<h3 style='color:{tok['ink']};margin-top:14px;'>{tr('guide.veto_hdr')}</h3>"
            f"<table width='100%' border='1' cellspacing='0' style='border-collapse:collapse;border-color:{tok['hairline']};font-size:12px;background:{tok['surface']};'>"
            f"<tr style='background:{tok['crimson_soft']};color:{tok['crimson']};'><th style='padding:6px;text-align:left;'>{v_cols[0]}</th>"
            f"<th style='padding:6px;text-align:left;'>{v_cols[1]}</th><th style='padding:6px;text-align:left;'>{v_cols[2]}</th>"
            f"<th style='padding:6px;text-align:left;'>{v_cols[3]}</th></tr>{veto_rows}</table>"
            f"<p style='color:{tok['accent']};margin-top:8px;font-size:12px;font-weight:600;'>{pen_note}</p>"
            f"<p style='color:{tok['ink_sub']};margin-top:6px;font-size:12px;'>{tr('guide.deid_hint')}<br>{tr('guide.debug_hint')}</p>"
        )

        # Tab 3 HTML: Self-Evolution Bank + 21 Engines Encyclopedia
        votes_bank = load_vote_bank()
        evo_hist = load_evolution_history()
        if votes_bank or evo_hist:
            last_ev = evo_hist[-1] if evo_hist else {}
            evo_html = tr(
                "guide.evo_summary",
                votes=len(votes_bank),
                runs=len(evo_hist),
                gate=("PASS" if last_ev.get("promoted") else "HOLD"),
                srcc=float(last_ev.get("srcc_after", 0.0) or 0.0),
            )
        else:
            evo_html = tr("guide.evo_empty")

        en_map = {r["col_key"]: r["enabled"] for r in rows}
        tip_rows = []
        for ck, k, v in tr_metric_guide_entries():
            is_on = en_map.get(ck) if ck else None
            if is_on is True:
                b = f"<span style='background:{tok['emerald_soft']};color:{tok['emerald']};border:1px solid {tok['emerald_border']};padding:1px 6px;border-radius:8px;font-size:11px;font-weight:600;'>{tr('guide.status_on')}</span> "
            elif is_on is False:
                b = f"<span style='background:{tok['inset']};color:{tok['ink_muted']};padding:1px 6px;border-radius:8px;font-size:11px;'>{tr('guide.status_off')}</span> "
            else:
                b = ""
            tip_rows.append(f"<li style='margin-bottom:4px;color:{tok['ink_sub']};'>{b}<b style='color:{tok['ink']};'>{k}</b>: {v}</li>")

        self.txt_engines.setHtml(
            f"<div style='background:{tok['surface_alt']};border:1px solid {tok['hairline']};border-radius:8px;padding:10px 12px;margin-bottom:10px;'>"
            f"<div style='font-weight:700;color:{tok['ink']};margin-bottom:4px;'>{tr('guide.evo_hdr')}</div>"
            f"<div style='color:{tok['ink_sub']};font-size:12.5px;'>{evo_html}</div></div>"
            f"<h3 style='color:{tok['ink']};margin-top:4px;'>{tr('guide.engines_hdr')}</h3>"
            f"<ul style='font-size:12.5px;'>{''.join(tip_rows)}</ul>"
        )


ScoringGuideDialog = ScoringRulesAndWeightsDialog


_DETACHED_QTHREADS: list[QThread] = []


def _retire_qthread(worker: QThread | None, wait_ms: int = 450, cancel_method: str | None = None) -> None:
    """Stop or safely detach a QThread so parent widget destruction never triggers Qt qFatal abort."""
    if worker is None:
        return
    try:
        running = bool(worker.isRunning())
    except RuntimeError:
        return
    if not running:
        return
    if cancel_method and hasattr(worker, cancel_method):
        try:
            getattr(worker, cancel_method)()
        except Exception:
            pass
    try:
        worker.requestInterruption()
    except Exception:
        pass
    try:
        if worker.wait(max(50, int(wait_ms))):
            return
    except RuntimeError:
        return
    # Still running after bounded wait: disconnect widget-bound slots and detach from parent
    # so Qt C++ destructor never aborts and late signals never hit destroyed widgets
    try:
        try:
            QObject.disconnect(worker, None, None, None)
        except Exception:
            pass
        worker.setParent(None)
        if worker not in _DETACHED_QTHREADS:
            _DETACHED_QTHREADS.append(worker)

            def _drop(_w=worker) -> None:
                try:
                    _DETACHED_QTHREADS.remove(_w)
                except ValueError:
                    pass
                try:
                    _w.deleteLater()
                except RuntimeError:
                    pass

            worker.finished.connect(_drop)
            if not worker.isRunning():
                _drop()
    except RuntimeError:
        pass


class AppUpdateCheckWorker(QThread):
    checked = Signal(dict)

    def __init__(self, mirror_prefix: str = "", ignore_version: str = "", timeout: float = 4.0, parent=None) -> None:
        super().__init__(parent)
        self.mirror_prefix = mirror_prefix
        self.ignore_version = ignore_version
        self.timeout = timeout

    def run(self) -> None:
        info = check_github_release_update(
            current_version=__version__,
            timeout=self.timeout,
            mirror_prefix=self.mirror_prefix,
            ignore_version=self.ignore_version,
        )
        self.checked.emit(info)


class AppUpdateApplyWorker(QThread):
    progress = Signal(int, str)
    done = Signal(dict)

    def __init__(
        self,
        release_info: dict | None = None,
        local_zip_path: str | None = None,
        mirror_prefix: str = "",
        parent=None,
    ) -> None:
        super().__init__(parent)
        self.release_info = release_info
        self.local_zip_path = local_zip_path
        self.mirror_prefix = mirror_prefix

    def run(self) -> None:
        try:
            res = perform_app_update(
                release_info=self.release_info,
                local_zip_path=self.local_zip_path,
                mirror_prefix=self.mirror_prefix,
                progress_cb=lambda p, m: self.progress.emit(p, m),
            )
            self.done.emit(res)
        except Exception as exc:
            self.done.emit({"ok": False, "message": str(exc)})


class AppUpdateDialog(QDialog):
    """GitHub Releases dual-channel updater dialog (1-Click Update, Local ZIP Import & Manual GitHub Download)."""

    def __init__(self, parent=None, release_info: dict | None = None, auto_check: bool = False) -> None:
        super().__init__(parent)
        self.release_info = dict(release_info) if release_info else None
        self._check_worker: AppUpdateCheckWorker | None = None
        self._apply_worker: AppUpdateApplyWorker | None = None
        self.restarted = False
        self.skipped_version: str | None = None

        self.setWindowTitle(tr("upd.title"))
        self.resize(720, 530)
        self.setMinimumSize(640, 450)

        lay = QVBoxLayout(self)
        lay.setContentsMargins(16, 14, 16, 14)
        lay.setSpacing(10)

        # Header card: current vs latest version + install mode + Check Now button
        hdr_card = QFrame()
        hdr_card.setObjectName("SubtleCard")
        hl = QVBoxLayout(hdr_card)
        hl.setContentsMargins(14, 10, 14, 10)
        hl.setSpacing(6)

        top_r = QHBoxLayout()
        self.lbl_ver = QLabel("")
        self.lbl_ver.setObjectName("SectionTitle")
        self.btn_check_now = QPushButton(tr("upd.btn_check_now"))
        self.btn_check_now.setObjectName("MiniBtn")
        self.btn_check_now.clicked.connect(self.start_check)
        top_r.addWidget(self.lbl_ver, 1)
        top_r.addWidget(self.btn_check_now)

        mode = detect_install_mode(ROOT_DIR)
        self.lbl_mode = QLabel(tr("upd.mode_git" if mode == "git" else "upd.mode_portable"))
        self.lbl_mode.setObjectName("SubHint")
        self.lbl_mode.setWordWrap(True)

        tok = get_theme_tokens(get_current_theme())

        self.lbl_status = QLabel("")
        self.lbl_status.setWordWrap(True)
        self.lbl_status.setStyleSheet(f"font-weight: 600; color: {tok['accent']}; background: transparent;")

        hl.addLayout(top_r)
        hl.addWidget(self.lbl_mode)
        hl.addWidget(self.lbl_status)
        lay.addWidget(hdr_card)

        # Optional GitHub download mirror prefix (saved to untracked results/.user_prefs.json)
        mir_row = QHBoxLayout()
        mir_row.setSpacing(8)
        self._lbl_mir = QLabel(tr("upd.mirror_lbl"))
        self._lbl_mir.setStyleSheet(f"font-weight: 600; color: {tok['ink_sub']}; background: transparent;")
        self.inp_mirror = QLineEdit()
        self.inp_mirror.setPlaceholderText(tr("upd.mirror_ph"))
        prefs = load_updater_prefs(USER_PREFS_PATH)
        self.inp_mirror.setText(prefs.get("mirror_prefix", ""))
        self.inp_mirror.editingFinished.connect(self._save_mirror_pref)
        mir_row.addWidget(self._lbl_mir)
        mir_row.addWidget(self.inp_mirror, 1)
        lay.addLayout(mir_row)

        # Release notes viewer
        lbl_notes = QLabel(tr("upd.notes_hdr"))
        lbl_notes.setObjectName("SectionTitle")
        lay.addWidget(lbl_notes)
        self.txt_notes = QTextBrowser()
        self.txt_notes.setOpenExternalLinks(True)
        self.txt_notes.document().setDefaultStyleSheet(
            f"body {{ color: {tok['ink']}; font-size: 12.5px; line-height: 1.48; }}"
            f"h1 {{ font-size: 16px; font-weight: 700; color: {tok['ink']}; margin: 4px 0 8px 0; }}"
            f"h2 {{ font-size: 14px; font-weight: 700; color: {tok['ink']}; margin: 10px 0 6px 0; }}"
            f"h3 {{ font-size: 13px; font-weight: 600; color: {tok['ink_sub']}; margin: 8px 0 4px 0; }}"
            f"p, ul, ol {{ margin: 4px 0; }}"
            f"li {{ margin: 2px 0; }}"
            f"a {{ color: {tok['accent']}; text-decoration: none; }}"
            f"code {{ background: {tok['inset']}; color: {tok['ink']}; padding: 1px 4px; border-radius: 4px; font-family: Consolas, monospace; }}"
            f"hr {{ border: none; border-top: 1px solid {tok['hairline']}; margin: 8px 0; }}"
        )
        lay.addWidget(self.txt_notes, 1)

        # Screenshot-3 style numbered verification steps card
        step_card = QFrame()
        step_card.setObjectName("StepListCard")
        sc_lay = QHBoxLayout(step_card)
        sc_lay.setContentsMargins(12, 8, 12, 8)
        sc_lay.setSpacing(14)
        for st_idx, st_txt in (
            ("1", tr("upd.btn_check_now")),
            ("2", "SHA-256"),
            ("3", tr("upd.btn_update_now")),
        ):
            badge = QLabel(st_idx)
            badge.setObjectName("StepBadgeActive" if st_idx == "1" else "StepBadgeIdle")
            badge.setFixedSize(22, 22)
            badge.setAlignment(Qt.AlignCenter)
            lbl_st = QLabel(st_txt)
            lbl_st.setObjectName("SubHint")
            sc_lay.addWidget(badge)
            sc_lay.addWidget(lbl_st)
        sc_lay.addStretch(1)
        lay.addWidget(step_card)

        # Progress bar
        self.progress = QProgressBar()
        self.progress.setVisible(False)
        self.lbl_prog = QLabel("")
        self.lbl_prog.setObjectName("SubHint")
        self.lbl_prog.setVisible(False)
        lay.addWidget(self.progress)
        lay.addWidget(self.lbl_prog)

        # Action footer
        foot = QHBoxLayout()
        foot.setSpacing(8)
        self.btn_open_gh = QPushButton(tr("upd.btn_open_github"))
        self.btn_open_gh.setObjectName("MiniBtn")
        self.btn_open_gh.clicked.connect(self._open_github_page)

        self.btn_import_zip = QPushButton(tr("upd.btn_import_zip"))
        self.btn_import_zip.setObjectName("TonalBtn")
        self.btn_import_zip.clicked.connect(self._import_local_zip)

        self.btn_skip = QPushButton(tr("upd.btn_skip_ver"))
        self.btn_skip.setObjectName("MiniBtn")
        self.btn_skip.clicked.connect(self._skip_current_release)

        self.btn_update_now = QPushButton(tr("upd.btn_update_now"))
        self.btn_update_now.setObjectName("PrimaryBtn")
        self.btn_update_now.setFixedHeight(32)
        self.btn_update_now.clicked.connect(self._start_online_update)

        self.btn_close = QPushButton(tr("btn.close"))
        self.btn_close.setObjectName("MiniBtn")
        self.btn_close.clicked.connect(self.reject)

        foot.addWidget(self.btn_open_gh)
        foot.addWidget(self.btn_import_zip)
        foot.addStretch(1)
        foot.addWidget(self.btn_skip)
        foot.addWidget(self.btn_update_now)
        foot.addWidget(self.btn_close)
        lay.addLayout(foot)

        self._render_info(self.release_info)
        QTimer.singleShot(0, self, self._focus_default_button)
        if auto_check and not self.release_info:
            QTimer.singleShot(80, self, self.start_check)

    def closeEvent(self, event) -> None:
        _retire_qthread(getattr(self, "_check_worker", None), wait_ms=350)
        _retire_qthread(getattr(self, "_apply_worker", None), wait_ms=350)
        super().closeEvent(event)

    def _can_update_now(self) -> bool:
        return bool(isinstance(self.release_info, dict) and self.release_info.get("status") == "update_available")

    def _focus_default_button(self) -> None:
        try:
            target = self.btn_update_now if (self._can_update_now() and self.btn_update_now.isEnabled()) else self.btn_close
            target.setFocus()
        except RuntimeError:
            pass

    def _save_mirror_pref(self) -> None:
        try:
            save_updater_prefs(USER_PREFS_PATH, mirror_prefix=self.inp_mirror.text().strip())
        except Exception:
            pass

    def _render_info(self, info: dict | None) -> None:
        self.release_info = info
        tok = get_theme_tokens(get_current_theme())
        if not info:
            self.lbl_ver.setText(tr("upd.ver_line", cur=__version__, latest="-"))
            self.lbl_status.setText("")
            self.txt_notes.setPlainText(tr("upd.notes_empty"))
            self.btn_update_now.setVisible(False)
            self.btn_update_now.setEnabled(False)
            self.btn_skip.setVisible(False)
            return

        st = info.get("status", "offline")
        latest = info.get("latest_version") or __version__
        self.lbl_ver.setText(tr("upd.ver_line", cur=__version__, latest=f"v{latest}"))

        if st == "update_available":
            sz = float(info.get("asset_size_mb") or 0.0)
            sz_txt = f"{sz:.1f} MB" if sz > 0 else "Git / ZIP"
            self.lbl_status.setStyleSheet(f"font-weight: 600; color: {tok['gold']}; background: transparent;")
            self.lbl_status.setText(tr("upd.status_available", ver=latest, size=sz_txt))
            self.btn_update_now.setVisible(True)
            self.btn_update_now.setEnabled(True)
            self.btn_skip.setVisible(True)
        elif st == "up_to_date":
            self.lbl_status.setStyleSheet(f"font-weight: 600; color: {tok['emerald']}; background: transparent;")
            self.lbl_status.setText(tr("upd.status_up_to_date", cur=__version__))
            self.btn_update_now.setVisible(False)
            self.btn_update_now.setEnabled(False)
            self.btn_skip.setVisible(False)
        elif st == "no_release":
            self.lbl_status.setStyleSheet(f"font-weight: 600; color: {tok['ink_sub']}; background: transparent;")
            self.lbl_status.setText(tr("upd.status_no_release"))
            self.btn_update_now.setVisible(False)
            self.btn_update_now.setEnabled(False)
            self.btn_skip.setVisible(False)
        else:
            self.lbl_status.setStyleSheet(f"font-weight: 600; color: {tok['crimson']}; background: transparent;")
            self.lbl_status.setText(tr("upd.status_offline", err=info.get("message", "offline")))
            self.btn_update_now.setVisible(False)
            self.btn_update_now.setEnabled(False)
            self.btn_skip.setVisible(False)

        notes = str(info.get("release_notes") or "").strip()
        if notes:
            self.txt_notes.setMarkdown(notes)
        else:
            self.txt_notes.setPlainText(tr("upd.notes_empty"))

    @staticmethod
    def _worker_running(worker: QThread | None) -> bool:
        if worker is None:
            return False
        try:
            return bool(worker.isRunning())
        except RuntimeError:
            return False

    def _delete_finished_worker(self, w: QThread) -> None:
        try:
            if w.isRunning():
                if not w.wait(250):
                    QTimer.singleShot(50, self, lambda _w=w: self._delete_finished_worker(_w))
                    return
            w.deleteLater()
        except RuntimeError:
            pass

    def _on_worker_finished(self) -> None:
        w = self.sender()
        if not isinstance(w, QThread):
            return
        for attr in ("_check_worker", "_apply_worker"):
            if getattr(self, attr, None) is w:
                setattr(self, attr, None)
                break
        self._delete_finished_worker(w)

    def _bind_worker(self, attr_name: str, worker: QThread) -> None:
        prev = getattr(self, attr_name, None)
        if prev is not None and prev is not worker and not self._worker_running(prev):
            try:
                prev.deleteLater()
            except RuntimeError:
                pass
        setattr(self, attr_name, worker)
        worker.finished.connect(self._on_worker_finished)

    def _on_apply_progress(self, pct: int, msg: str) -> None:
        self.progress.setValue(pct)
        self.lbl_prog.setText(msg)

    def start_check(self) -> None:
        if self._worker_running(self._check_worker):
            return
        tok = get_theme_tokens(get_current_theme())
        self._save_mirror_pref()
        self.btn_check_now.setEnabled(False)
        self.lbl_status.setStyleSheet(f"font-weight: 600; color: {tok['accent']}; background: transparent;")
        self.lbl_status.setText(tr("upd.status_checking"))
        worker = AppUpdateCheckWorker(
            mirror_prefix=self.inp_mirror.text().strip(),
            ignore_version="",
            timeout=6.0,
            parent=self,
        )
        self._bind_worker("_check_worker", worker)
        worker.checked.connect(self._on_check_done)
        worker.start()

    def _on_check_done(self, info: dict) -> None:
        self.btn_check_now.setEnabled(True)
        self._render_info(info)

    def _open_github_page(self) -> None:
        url = str((self.release_info or {}).get("html_url") or GITHUB_RELEASES_WEB)
        QDesktopServices.openUrl(QUrl(url))

    def _skip_current_release(self) -> None:
        ver = str((self.release_info or {}).get("latest_version") or "").strip()
        if ver:
            save_updater_prefs(USER_PREFS_PATH, ignored_version=ver)
            self.skipped_version = ver
        self.accept()

    def _set_busy(self, busy: bool) -> None:
        can_upd = self._can_update_now()
        self.btn_check_now.setEnabled(not busy)
        self.btn_update_now.setVisible(can_upd)
        self.btn_update_now.setEnabled((not busy) and can_upd)
        self.btn_import_zip.setEnabled(not busy)
        self.btn_skip.setEnabled((not busy) and can_upd)
        self.progress.setVisible(busy)
        self.lbl_prog.setVisible(busy)

    def _start_online_update(self) -> None:
        if self._worker_running(self._apply_worker):
            return
        self._save_mirror_pref()
        self._set_busy(True)
        self.progress.setValue(4)
        worker = AppUpdateApplyWorker(
            release_info=self.release_info,
            mirror_prefix=self.inp_mirror.text().strip(),
            parent=self,
        )
        self._bind_worker("_apply_worker", worker)
        worker.progress.connect(self._on_apply_progress)
        worker.done.connect(self._on_apply_done)
        worker.start()

    def _import_local_zip(self) -> None:
        if self._worker_running(self._apply_worker):
            return
        src_zip, _ = QFileDialog.getOpenFileName(
            self,
            tr("upd.dlg_import_zip"),
            str(ROOT_DIR),
            tr("upd.zip_filter"),
        )
        if not src_zip:
            return
        if (
            QMessageBox.question(
                self,
                tr("upd.title"),
                tr("upd.confirm_zip_body", path=src_zip),
            )
            != QMessageBox.Yes
        ):
            return
        self._set_busy(True)
        self.progress.setValue(5)
        worker = AppUpdateApplyWorker(local_zip_path=src_zip, parent=self)
        self._bind_worker("_apply_worker", worker)
        worker.progress.connect(self._on_apply_progress)
        worker.done.connect(self._on_apply_done)
        worker.start()

    def _on_apply_done(self, res: dict) -> None:
        self._set_busy(False)
        if not res.get("ok"):
            QMessageBox.warning(self, tr("upd.fail_title"), str(res.get("message") or "Unknown error"))
            return
        ans = QMessageBox.question(
            self,
            tr("upd.done_restart_title"),
            tr("upd.done_restart_body", msg=res.get("message", "")),
        )
        if ans == QMessageBox.Yes:
            self.restarted = schedule_app_restart(
                root_dir=ROOT_DIR,
                swap_script=res.get("swap_script") or None,
            )
            mw = self.parent()
            if mw is not None:
                try:
                    if hasattr(mw, "_stop_all_background_activity"):
                        mw._stop_all_background_activity()
                    srv = getattr(mw, "_single_instance_server", None)
                    if srv is not None:
                        srv.close()
                        mw._single_instance_server = None
                except Exception:
                    pass
            self.accept()
            app = QApplication.instance()
            if app is not None and self.restarted:
                QTimer.singleShot(120, app, app.quit)
        else:
            self.accept()


class _ModeTransitionVeil(QWidget):
    """Smooth frosted overlay bridging Pro <-> Guided mode switches with zero visual flicker or jump."""

    def __init__(self, parent: QWidget) -> None:
        super().__init__(parent)
        self._alpha: float = 0.0
        self._progress: float = 0.0
        self._target_mode: str = "guided"
        self._midpoint_fired: bool = False
        self._on_midpoint = None
        self._on_finished = None

        self.setAttribute(Qt.WA_TransparentForMouseEvents, False)
        self.setAttribute(Qt.WA_NoSystemBackground, True)
        self.hide()
        parent.installEventFilter(self)

        self._anim = QVariantAnimation(self)
        self._anim.setStartValue(0.0)
        self._anim.setEndValue(1.0)
        self._anim.setEasingCurve(QEasingCurve.Linear)
        self._anim.valueChanged.connect(self._on_tick)
        self._anim.finished.connect(self._on_anim_done)

    def eventFilter(self, obj, event) -> bool:
        if obj is self.parentWidget() and event.type() == QEvent.Resize and self.isVisible():
            self.setGeometry(obj.rect())
        return super().eventFilter(obj, event)

    def play_transition(self, target_mode: str, on_midpoint, on_finished=None, duration_ms: int = 340) -> None:
        self._target_mode = "guided" if str(target_mode).lower() == "guided" else "pro"
        self._on_midpoint = on_midpoint
        self._on_finished = on_finished
        self._midpoint_fired = False
        self._alpha = 0.0
        self._progress = 0.0
        if self.parentWidget() is not None:
            self.setGeometry(self.parentWidget().rect())
        self.raise_()
        self.show()
        self._anim.stop()
        self._anim.setDuration(max(120, int(duration_ms)))
        self._anim.start()

    def _on_tick(self, raw_val) -> None:
        t = float(raw_val)
        self._progress = t
        if t < 0.36:
            # Smooth cubic ease-in cover
            u = t / 0.36
            self._alpha = (1.0 - (1.0 - u) ** 3) * 0.96
        elif t < 0.48:
            self._alpha = 0.96
            if not self._midpoint_fired:
                self._midpoint_fired = True
                if callable(self._on_midpoint):
                    self._on_midpoint()
                self.raise_()
        else:
            # Smooth dissolve reveal
            u = (t - 0.48) / 0.52
            self._alpha = max(0.0, 0.96 * ((1.0 - u) ** 2))
        self.update()

    def _on_anim_done(self) -> None:
        if not self._midpoint_fired and callable(self._on_midpoint):
            self._midpoint_fired = True
            self._on_midpoint()
        self._alpha = 0.0
        self.hide()
        cb = self._on_finished
        self._on_midpoint = None
        self._on_finished = None
        if callable(cb):
            cb()

    def stop(self) -> None:
        if self._anim.state() == QVariantAnimation.Running:
            self._anim.stop()
        self._alpha = 0.0
        self._on_midpoint = None
        self._on_finished = None
        self.hide()

    def paintEvent(self, _event) -> None:
        a = max(0.0, min(1.0, self._alpha))
        if a <= 0.01:
            return
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing, True)
        rect = self.rect()

        # Soft frosted canvas masking the layout swap (Light warm stone / Dark obsidian)
        tok = get_theme_tokens(get_current_theme())
        canvas_c = QColor(tok["canvas"])
        canvas_c.setAlpha(int(238 * a))
        p.fillRect(rect, canvas_c)

        is_guided = self._target_mode == "guided"
        accent = QColor(tok["accent_guided"] if is_guided else tok["accent_pro"])
        accent_soft = QColor(accent.red(), accent.green(), accent.blue(), int(36 * a))
        border_col = QColor(tok["hairline_strong"])
        border_col.setAlpha(int(240 * a))

        cw, ch = min(430, max(300, rect.width() - 60)), 140
        cx = (rect.width() - cw) / 2.0
        cy = (rect.height() - ch) / 2.0 - 12.0
        card_rect = QRectF(cx, cy, cw, ch)

        # Elevated studio card shadow + surface
        p.setPen(Qt.NoPen)
        p.setBrush(QColor(0, 0, 0, int((38 if get_current_theme() == "dark" else 18) * a)))
        p.drawRoundedRect(card_rect.adjusted(0, 4, 0, 6), 14, 14)

        surf_c = QColor(tok["surface"])
        surf_c.setAlpha(int(252 * a))
        p.setBrush(surf_c)
        p.setPen(QPen(border_col, 1.2))
        p.drawRoundedRect(card_rect, 14, 14)

        # Circular emblem badge with crisp studio vector icon
        badge_r = QRectF(cx + 24, cy + 26, 44, 44)
        p.setPen(Qt.NoPen)
        p.setBrush(accent_soft)
        p.drawEllipse(badge_r)
        ico = make_studio_icon("guided" if is_guided else "pro", color=accent.name(), size=20)
        ico_pm = ico.pixmap(20, 20)
        p.setOpacity(a)
        p.drawPixmap(int(cx + 36), int(cy + 38), ico_pm)
        p.setOpacity(1.0)

        # Title & Subtitle
        title_txt = tr("top.trans_to_guided_title") if is_guided else tr("top.trans_to_pro_title")
        sub_txt = tr("top.trans_to_guided_sub") if is_guided else tr("top.trans_to_pro_sub")
        ink_c = QColor(tok["ink"])
        ink_c.setAlpha(int(255 * a))
        p.setPen(ink_c)
        f_title = QFont(self.font())
        f_title.setPixelSize(16)
        f_title.setBold(True)
        p.setFont(f_title)
        p.drawText(QRectF(cx + 82, cy + 26, cw - 104, 24), Qt.AlignVCenter | Qt.AlignLeft, title_txt)

        sub_c = QColor(tok["ink_sub"])
        sub_c.setAlpha(int(255 * a))
        p.setPen(sub_c)
        f_sub = QFont(self.font())
        f_sub.setPixelSize(12)
        p.setFont(f_sub)
        p.drawText(QRectF(cx + 82, cy + 52, cw - 104, 22), Qt.AlignVCenter | Qt.AlignLeft, sub_txt)

        # Animated progress track
        bar_rect = QRectF(cx + 24, cy + ch - 28, cw - 48, 6)
        p.setPen(Qt.NoPen)
        track_c = QColor(tok["inset"])
        track_c.setAlpha(int(220 * a))
        p.setBrush(track_c)
        p.drawRoundedRect(bar_rect, 3, 3)

        fill_w = max(18.0, bar_rect.width() * max(0.08, min(1.0, self._progress)))
        fill_rect = QRectF(bar_rect.left(), bar_rect.top(), fill_w, bar_rect.height())
        grad = QLinearGradient(fill_rect.topLeft(), fill_rect.topRight())
        c1 = QColor(accent.red(), accent.green(), accent.blue(), int(220 * a))
        c2 = QColor(tok["accent"])
        c2.setAlpha(int(255 * a))
        grad.setColorAt(0.0, c1)
        grad.setColorAt(1.0, c2)
        p.setBrush(grad)
        p.drawRoundedRect(fill_rect, 3, 3)
        p.end()


class VCEvalMainWindow(QMainWindow):
    def __init__(
        self,
        cfg: dict,
        initial_page: int | None = None,
        ui_mode: str | None = None,
        ui_theme: str | None = None,
    ) -> None:
        super().__init__()
        self.cfg = cfg
        self._single_instance_server = None
        self._closing = False
        self._latest_release_info: dict | None = None
        self._update_check_worker: AppUpdateCheckWorker | None = None
        self._sidebar_collapsed: bool = False
        self._quality_step: int = 0
        self._quality_max_step: int = 0
        self._quality_report_view: str = ""
        self._wf_entered_from_step1: bool = False
        self._show_report_bar: bool = False
        self._mushra_rating_style_pref: str = "5level"
        self._mode_switching: bool = False
        raw_theme = ui_theme or str(self.cfg.get("runtime", {}).get("ui_theme", "") or get_current_theme())
        self._ui_theme: str = "dark" if str(raw_theme).strip().lower() == "dark" else "light"
        if ui_mode and str(ui_mode).strip().lower() in ("pro", "guided"):
            self._ui_mode: str = str(ui_mode).strip().lower()
        elif initial_page in (6, 7):
            self._ui_mode = "guided"
        else:
            raw_mode = str(self.cfg.get("runtime", {}).get("ui_mode", "pro")).strip().lower()
            self._ui_mode = raw_mode if raw_mode in ("pro", "guided") else "pro"
        eff_page = (6 if self._ui_mode == "guided" else 0) if initial_page is None else int(initial_page)
        raw_pref = str(self.cfg.get("runtime", {}).get("ui_language", "auto")).strip().lower()
        self._ui_lang_pref = raw_pref if raw_pref in ("auto", "en", "zh", "ja", "ko") else "auto"
        set_ui_language(self._ui_lang_pref)
        self.session = AppSessionState(
            active_weights=dict(self.cfg.get("weights", DEFAULT_WEIGHTS)),
        )
        self.setWindowTitle(f"Voice Eval Lab v{__version__}")
        self.resize(1340, 820)
        self.setMinimumSize(1080, 660)
        app = QApplication.instance()
        if app is not None:
            apply_app_theme(app, self._ui_theme)
        self._build_all_ui(active_page=eff_page)
        if app is not None:
            app.installEventFilter(self)
            self.set_ui_theme(self._ui_theme, save_pref=False)
        if (
            "unittest" not in sys.modules
            and os.environ.get("QT_QPA_PLATFORM") != "offscreen"
            and os.environ.get("VC_EVAL_NO_UPDATE_CHECK") != "1"
        ):
            QTimer.singleShot(3500, self, self._start_background_update_check)

    def _stop_all_background_activity(self) -> None:
        """Stop all audio streams, mic capture, and background QThreads before UI rebuild or shutdown."""
        if hasattr(self, "_transition_veil") and self._transition_veil is not None:
            try:
                self._transition_veil.stop()
            except Exception:
                pass
        if hasattr(self, "player_bar"):
            try:
                self.player_bar.cleanup()
            except Exception:
                pass

        loaded = getattr(self, "_loaded_tabs", {})
        cmp_tab = loaded.get(0)
        if cmp_tab is not None and hasattr(cmp_tab, "stop_animations"):
            try:
                cmp_tab.stop_animations()
            except Exception:
                pass
        wiz = loaded.get(5)
        if wiz is not None:
            if getattr(wiz, "_rec_stream", None) is not None:
                try:
                    wiz._stop_mic_record()
                except Exception:
                    pass
            if hasattr(wiz, "stop_live_multimic_safe"):
                try:
                    wiz.stop_live_multimic_safe()
                except Exception:
                    pass

        blind_tab = loaded.get(2)
        if blind_tab is not None and hasattr(blind_tab, "cleanup"):
            try:
                blind_tab.cleanup()
            except Exception:
                pass
        wf_eval_tab = loaded.get(7)
        if wf_eval_tab is not None and hasattr(wf_eval_tab, "stop_animations"):
            try:
                wf_eval_tab.stop_animations()
            except Exception:
                pass

        for idx_tab, worker_attr, cancel_method in (
            (0, "worker", "request_cancel"),
            (1, "worker", "request_cancel"),
            (1, "_badcase_worker", None),
            (2, "worker", "request_cancel"),
            (4, "sync_worker", None),
            (4, "check_worker", None),
            (4, "pack_worker", None),
            (4, "turbo_worker", None),
            (5, "_cap_worker", "request_cancel"),
            (5, "_fetch_worker", None),
            (5, "_build_worker", None),
            (5, "_probe_worker", None),
            (5, "_blind_worker", None),
        ):
            tab = loaded.get(idx_tab)
            w = getattr(tab, worker_attr, None) if tab is not None else None
            _retire_qthread(w, wait_ms=450, cancel_method=cancel_method)
        _retire_qthread(getattr(self, "_update_check_worker", None), wait_ms=350)

    def _has_active_background_workers(self) -> bool:
        loaded = getattr(self, "_loaded_tabs", {})
        wiz = loaded.get(5)
        if wiz is not None:
            live_sess = getattr(wiz, "_live_session", None)
            if (
                getattr(wiz, "_rec_stream", None) is not None
                or bool(getattr(wiz, "_live_running", False))
                or (live_sess is not None and bool(getattr(live_sess, "is_running", False)))
            ):
                return True
        for idx_tab, worker_attr in (
            (0, "worker"),
            (1, "worker"),
            (1, "_badcase_worker"),
            (2, "worker"),
            (4, "sync_worker"),
            (4, "check_worker"),
            (4, "pack_worker"),
            (4, "turbo_worker"),
            (5, "_cap_worker"),
            (5, "_fetch_worker"),
            (5, "_build_worker"),
            (5, "_probe_worker"),
            (5, "_blind_worker"),
        ):
            tab = loaded.get(idx_tab)
            w = getattr(tab, worker_attr, None) if tab is not None else None
            if w is not None:
                try:
                    if w.isRunning():
                        return True
                except RuntimeError:
                    pass
        return False

    def closeEvent(self, event) -> None:
        self._closing = True
        srv = getattr(self, "_single_instance_server", None)
        if srv is not None:
            try:
                srv.close()
            except Exception:
                pass
            try:
                QLocalServer.removeServer(SINGLE_INSTANCE_KEY)
            except Exception:
                pass
            self._single_instance_server = None

        self._stop_all_background_activity()

        app = QApplication.instance()
        if app is not None:
            app.removeEventFilter(self)
        super().closeEvent(event)

    def eventFilter(self, obj, event) -> bool:
        if event.type() == QEvent.KeyPress:
            if (
                hasattr(self, "stack")
                and self.stack.currentIndex() == 0
                and self.tab_compare.right_stack.currentIndex() == 0
                and self.tab_compare.res_tabs.currentWidget() is self.tab_compare.timeline_widget
            ):
                fw = QApplication.focusWidget()
                if fw is None or (fw.window() is self and not isinstance(fw, (QLineEdit, QTextEdit, QPlainTextEdit))):
                    k = event.key()
                    mods = event.modifiers()
                    if mods == Qt.NoModifier:
                        tl = self.tab_compare.timeline_widget
                        if k == Qt.Key_Space:
                            self.player_bar.toggle_play()
                            return True
                        if Qt.Key_1 <= k <= Qt.Key_9:
                            tl.switch_to_sample_index(k - Qt.Key_0)
                            return True
                        if k == Qt.Key_Tab:
                            tl.toggle_ab_sample()
                            return True
                        if k == Qt.Key_BracketLeft:
                            tl.jump_prev_anomaly()
                            return True
                        if k == Qt.Key_BracketRight:
                            tl.jump_next_anomaly()
                            return True
                        if k == Qt.Key_R:
                            self.player_bar.replay_current_segment()
                            return True
                        if k == Qt.Key_Escape:
                            tl.clear_loop_range()
                            return True
            elif hasattr(self, "stack") and self.stack.currentIndex() == 2:
                fw = QApplication.focusWidget()
                if fw is None or (fw.window() is self and not isinstance(fw, (QLineEdit, QTextEdit, QPlainTextEdit))):
                    k = event.key()
                    mods = event.modifiers()
                    if mods == Qt.NoModifier:
                        if k == Qt.Key_Space:
                            self.player_bar.toggle_play()
                            return True
                        if getattr(self.tab_blind, "eval_mode", "ab") == "mushra":
                            if Qt.Key_1 <= k <= Qt.Key_9:
                                self.tab_blind.play_mushra_index(k - Qt.Key_0)
                                return True
                        else:
                            if k in (Qt.Key_A, Qt.Key_1):
                                self.tab_blind.play_or_toggle_side("left")
                                return True
                            if k in (Qt.Key_B, Qt.Key_2):
                                self.tab_blind.play_or_toggle_side("right")
                                return True
                        if k == Qt.Key_Left and self.tab_blind.btn_prev.isEnabled():
                            self.tab_blind._goto(self.tab_blind.cur_idx - 1)
                            return True
                        if k == Qt.Key_Right and self.tab_blind.btn_next.isEnabled():
                            self.tab_blind._goto(self.tab_blind.cur_idx + 1)
                            return True
        return super().eventFilter(obj, event)

    def _build_all_ui(self, active_page: int = 0) -> None:
        central = QWidget()
        self.setCentralWidget(central)
        main_lay = QVBoxLayout(central)
        main_lay.setContentsMargins(0, 0, 0, 0)
        main_lay.setSpacing(0)

        # ===== Swiss Studio Minimal Top App Bar (50px) =====
        topbar = QFrame()
        topbar.setObjectName("TopBar")
        topbar.setFixedHeight(50)
        tl = QHBoxLayout(topbar)
        tl.setContentsMargins(6, 0, 6, 0)
        tl.setSpacing(2)

        brand_wrap = QHBoxLayout()
        brand_wrap.setContentsMargins(0, 0, 0, 0)
        brand_wrap.setSpacing(5)
        self._brand_badge = QLabel()
        self._brand_badge.setFixedSize(22, 22)
        self._brand_badge.setPixmap(make_brand_badge_pixmap(22, self._ui_theme))
        title = QLabel("Voice Eval Lab")
        title.setObjectName("AppTitle")
        brand_wrap.addWidget(self._brand_badge)
        brand_wrap.addWidget(title)
        tl.addLayout(brand_wrap)

        top_div = QFrame()
        top_div.setObjectName("TopBarDivider")
        top_div.setFixedSize(1, 18)
        self._top_div = top_div
        tl.addWidget(top_div)

        self._pro_nav_btns: list[QPushButton] = []
        self._pro_nav_wrap = QWidget()
        self._pro_nav_wrap.setAttribute(Qt.WA_TranslucentBackground, True)
        self._pro_nav_specs = [
            ("waveform", "nav.compare", 0),
            ("certificate", "nav.batch", 1),
            ("ab", "nav.blind", 2),
            ("history", "nav.history", 3),
            ("models", "nav.models", 4),
            ("mic", "nav.wizard", 5),
        ]
        for icon_kind, key, target_idx in self._pro_nav_specs:
            btn = QPushButton(tr(key))
            btn.setObjectName("SideNavBtn")
            btn.setProperty("navTab", True)
            btn.setCheckable(True)
            btn.setFixedHeight(40)
            btn.setIconSize(QSize(15, 15))
            btn.setCursor(Qt.PointingHandCursor)
            btn.clicked.connect(lambda _=False, i=target_idx: self._switch_page(i))
            self._pro_nav_btns.append(btn)
        self._pro_nav_wrap.setVisible(False)
        tl.addWidget(self._pro_nav_wrap)

        self._guided_chip = QLabel(tr("top.guided_badge"))
        self._guided_chip.setObjectName("GuidedModeChip")
        self._guided_chip.setFixedHeight(26)
        self._guided_chip.setAlignment(Qt.AlignCenter)
        tl.addWidget(self._guided_chip)

        self._guided_chip.setVisible(self._ui_mode == "guided")
        self._top_div.setVisible(self._ui_mode == "guided")

        tl.addStretch(1)

        # Low-saturation Morandi Dual-Mode Switcher: Pro <-> Guided
        self._mode_seg_wrap = QFrame()
        self._mode_seg_wrap.setObjectName("ModeSegWrap")
        self._mode_seg_wrap.setFixedHeight(34)
        self._mode_seg_wrap.setToolTip(tr("top.mode_switch_tip"))
        ms_lay = QHBoxLayout(self._mode_seg_wrap)
        ms_lay.setContentsMargins(3, 3, 3, 3)
        ms_lay.setSpacing(3)
        self.btn_mode_pro = QPushButton(tr("top.mode_pro"))
        self.btn_mode_pro.setObjectName("ModeSegBtnPro")
        self.btn_mode_pro.setCheckable(True)
        self.btn_mode_pro.setFixedHeight(26)
        self.btn_mode_pro.setIconSize(QSize(13, 13))
        self.btn_mode_pro.setCursor(Qt.PointingHandCursor)
        self.btn_mode_pro.setToolTip(tr("top.mode_switch_tip"))
        self.btn_mode_pro.clicked.connect(lambda: self.set_ui_mode("pro"))
        self.btn_mode_guided = QPushButton(tr("top.mode_guided"))
        self.btn_mode_guided.setObjectName("ModeSegBtnGuided")
        self.btn_mode_guided.setCheckable(True)
        self.btn_mode_guided.setFixedHeight(26)
        self.btn_mode_guided.setIconSize(QSize(13, 13))
        self.btn_mode_guided.setCursor(Qt.PointingHandCursor)
        self.btn_mode_guided.setToolTip(tr("top.mode_switch_tip"))
        self.btn_mode_guided.clicked.connect(lambda: self.set_ui_mode("guided"))
        ms_lay.addWidget(self.btn_mode_pro)
        ms_lay.addWidget(self.btn_mode_guided)
        self._sync_mode_buttons()

        # Right status pills: Unified 28px ceramic hardware indicators
        self.btn_update_pill = QPushButton("")
        self.btn_update_pill.setFixedHeight(28)
        self.btn_update_pill.setCursor(Qt.PointingHandCursor)
        self.btn_update_pill.setObjectName("UpdatePill")
        self.btn_update_pill.setVisible(False)
        self.btn_update_pill.clicked.connect(self._open_app_update_dialog)

        self.btn_weight_pill = QPushButton("")
        self.btn_weight_pill.setFixedHeight(28)
        self.btn_weight_pill.setIconSize(QSize(13, 13))
        self.btn_weight_pill.setCursor(Qt.PointingHandCursor)
        self.btn_weight_pill.setObjectName("WeightPillDefault")
        self.btn_weight_pill.clicked.connect(self._open_rules_and_weights_dialog)

        self.lbl_model_pill = QLabel(f"● {tr('env.pill_scanning')}")
        self.lbl_model_pill.setFixedHeight(28)
        self.lbl_model_pill.setAlignment(Qt.AlignCenter)
        self.lbl_model_pill.setObjectName("StatusPillWarn")
        self.lbl_model_pill.setCursor(Qt.PointingHandCursor)
        self.lbl_model_pill.mousePressEvent = lambda _e: self._switch_page(4)
        QTimer.singleShot(60, self, self._refresh_model_pill)

        self.cmb_ui_lang = QComboBox()
        self.cmb_ui_lang.setObjectName("TopLangCombo")
        self.cmb_ui_lang.setSizeAdjustPolicy(QComboBox.AdjustToMinimumContentsLengthWithIcon)
        self.cmb_ui_lang.setMinimumContentsLength(6)
        self.cmb_ui_lang.setFixedHeight(28)
        self.cmb_ui_lang.setFixedWidth(104)
        self.cmb_ui_lang.addItem(tr("top.lang_auto"), "auto")
        for code, lbl in UI_LANGUAGES:
            self.cmb_ui_lang.addItem(lbl, code)
        self._sync_ui_lang_combo()
        self.cmb_ui_lang.currentIndexChanged.connect(self._on_ui_lang_changed)

        self.btn_theme_toggle = QPushButton("")
        self.btn_theme_toggle.setObjectName("ThemeToggleBtn")
        self.btn_theme_toggle.setFixedSize(28, 28)
        self.btn_theme_toggle.setIconSize(QSize(14, 14))
        self.btn_theme_toggle.setCursor(Qt.PointingHandCursor)
        self.btn_theme_toggle.clicked.connect(self.toggle_ui_theme)
        self._sync_theme_toggle_btn()

        tl.addWidget(self._mode_seg_wrap)
        tl.addWidget(self.btn_update_pill)
        tl.addWidget(self.btn_weight_pill)
        tl.addWidget(self.lbl_model_pill)
        tl.addWidget(self.btn_theme_toggle)
        tl.addWidget(self.cmb_ui_lang)
        main_lay.addWidget(topbar)
        self._refresh_update_pill()

        # ===== Body: Frameless Kettu Sidebar + Floating Rounded Workspace Sheet =====
        body_w = QWidget()
        body_lay = QHBoxLayout(body_w)
        body_lay.setContentsMargins(4, 0, 4, 2)
        body_lay.setSpacing(6)

        self.nav_sidebar = QFrame()
        self.nav_sidebar.setObjectName("AppNavSidebar")
        sb_lay = QVBoxLayout(self.nav_sidebar)
        sb_lay.setContentsMargins(4, 6, 4, 6)
        sb_lay.setSpacing(3)

        for btn in self._pro_nav_btns:
            sb_lay.addWidget(btn)

        self._guided_nav_btns: list[QPushButton] = []
        self._nav_specs = [
            ("waveform", "nav.quality", self._on_nav_quality_clicked),
            ("history", "nav.history", lambda: self._switch_page(3)),
            ("models", "nav.models", lambda: self._switch_page(4)),
            ("mic", "nav.corpus_gen", lambda: self._switch_page(5)),
        ]
        for icon_kind, key, slot in self._nav_specs:
            btn = QPushButton()
            btn.setObjectName("SideNavBtn")
            btn.setCheckable(True)
            btn.setFixedHeight(40)
            btn.setIconSize(QSize(15, 15))
            btn.setCursor(Qt.PointingHandCursor)
            btn.clicked.connect(lambda _=False, fn=slot: fn())
            self._guided_nav_btns.append(btn)
            sb_lay.addWidget(btn)

        self.nav_btns = self._pro_nav_btns if self._ui_mode == "pro" else self._guided_nav_btns

        sb_lay.addStretch(1)
        self.btn_sidebar_collapse = QPushButton()
        self.btn_sidebar_collapse.setObjectName("SideCollapseBtn")
        self.btn_sidebar_collapse.setFixedHeight(34)
        self.btn_sidebar_collapse.setCursor(Qt.PointingHandCursor)
        self.btn_sidebar_collapse.clicked.connect(self._toggle_app_sidebar)
        sb_lay.addWidget(self.btn_sidebar_collapse)
        self._apply_sidebar_visual_state()
        self.nav_sidebar.setVisible(True)
        body_lay.addWidget(self.nav_sidebar)

        self._workspace_sheet = QFrame()
        self._workspace_sheet.setObjectName("FloatingWorkspaceSheet")
        right_col = self._workspace_sheet
        right_lay = QVBoxLayout(right_col)
        right_lay.setContentsMargins(0, 0, 0, 0)
        right_lay.setSpacing(0)

        self.stepper_bar = QualityStepperBar()
        self.stepper_bar.step_clicked.connect(self._on_quality_step_clicked)
        self.stepper_bar.report_view_requested.connect(self._wf_switch_report_view)
        self.stepper_bar.setVisible(self._ui_mode == "guided")
        right_lay.addWidget(self.stepper_bar)

        # ===== Main Stacked Pages (0..5 Tabs + 6..7 Quality Pipeline Steps) =====
        self.stack = QStackedWidget()
        self.tab_compare = CompareTab(self.cfg)
        self._loaded_tabs: dict[int, QWidget] = {0: self.tab_compare}
        self._pending_blind_results: list = []

        self.stack.addWidget(self.tab_compare)
        for _idx in range(1, 8):
            self.stack.addWidget(QWidget())
        right_lay.addWidget(self.stack, 1)

        # Bottom Step 2 Navigation Bar (Blind Listening -> Eval & Calibrate)
        self._blind_wf_bar = QFrame()
        self._blind_wf_bar.setObjectName("WorkflowActionBar")
        self._blind_wf_bar.setFixedHeight(46)
        bwl = QHBoxLayout(self._blind_wf_bar)
        bwl.setContentsMargins(16, 6, 16, 6)
        bwl.setSpacing(10)
        self.btn_blind_back = QPushButton(tr("wf.btn_back_import"))
        self.btn_blind_back.setObjectName("MiniBtn")
        self.btn_blind_back.setFixedHeight(32)
        self.btn_blind_back.clicked.connect(lambda: self._switch_page(6))
        lbl_bw = QLabel(tr("wf.blind_bar_hint"))
        lbl_bw.setObjectName("SubHint")
        lbl_bw.setWordWrap(True)
        lbl_bw.setSizePolicy(QSizePolicy.Ignored, QSizePolicy.Preferred)
        self.btn_blind_next = QPushButton(tr("wf.btn_to_eval"))
        self.btn_blind_next.setObjectName("PrimaryBtn")
        self.btn_blind_next.setFixedHeight(32)
        self.btn_blind_next.clicked.connect(self._wf_goto_eval_step)
        bwl.addWidget(self.btn_blind_back)
        bwl.addWidget(lbl_bw, 1)
        bwl.addWidget(self.btn_blind_next)
        self._blind_wf_bar.setVisible(False)
        right_lay.addWidget(self._blind_wf_bar)

        # Bottom Step 4 Navigation Bar (Slim 38px)
        self._report_wf_bar = QFrame()
        self._report_wf_bar.setObjectName("WorkflowActionBar")
        self._report_wf_bar.setFixedHeight(38)
        rwl = QHBoxLayout(self._report_wf_bar)
        rwl.setContentsMargins(16, 4, 16, 4)
        rwl.setSpacing(8)
        self.btn_rep_back_eval = QPushButton(tr("wf.btn_back_eval"))
        self.btn_rep_back_eval.setObjectName("MiniBtn")
        self.btn_rep_back_eval.setFixedHeight(28)
        self.btn_rep_back_eval.clicked.connect(self._wf_goto_eval_step)
        self.btn_rep_new = QPushButton(tr("wf.btn_new_eval"))
        self.btn_rep_new.setObjectName("TonalBtn")
        self.btn_rep_new.setFixedHeight(28)
        self.btn_rep_new.clicked.connect(self._wf_start_new_eval)
        rwl.addWidget(self.btn_rep_back_eval)
        rwl.addStretch(1)
        rwl.addWidget(self.btn_rep_new)
        self._report_wf_bar.setVisible(False)
        right_lay.addWidget(self._report_wf_bar)

        body_lay.addWidget(right_col, 1)
        main_lay.addWidget(body_w, 1)

        # ===== Floating Bottom Kettu Audio Transport Capsule =====
        player_wrap = QWidget()
        player_wrap_lay = QHBoxLayout(player_wrap)
        player_wrap_lay.setContentsMargins(4, 0, 4, 2)
        player_wrap_lay.setSpacing(0)
        self.player_bar = AudioPlayerBar()
        if self.session.output_device_id:
            self.player_bar.set_output_device(self.session.output_device_id)
        player_wrap_lay.addWidget(self.player_bar)
        main_lay.addWidget(player_wrap)

        # Always wire Tab 0 (CompareTab) + player bar immediately
        self.tab_compare.play_requested.connect(lambda p, n: self.player_bar.play_file(p, n, 0.0))
        self.tab_compare.seek_play_requested.connect(self.player_bar.play_file)
        self.tab_compare.switch_sample_requested.connect(self.player_bar.switch_sample_in_place)
        self.tab_compare.loop_range_changed.connect(
            lambda rng: self.player_bar.set_loop_range(*(rng if rng else (None, None)))
        )
        self.tab_compare.open_blind_requested.connect(self._on_open_blind_from_weights)
        self.tab_compare.open_blind_pair_requested.connect(self._on_open_blind_pair_from_compare)
        self.tab_compare.weights_changed.connect(self._on_session_weights_changed)
        self.tab_compare.engines_changed.connect(lambda _m: self._refresh_weight_pill())
        self.player_bar.position_updated.connect(self.tab_compare.timeline_widget.set_playhead_position)
        self.player_bar.playback_state_changed.connect(self._on_player_state_for_blind)
        self.tab_compare.results_updated.connect(self._on_eval_results_for_blind_and_player)
        self.tab_compare.history_saved.connect(self._on_history_saved)

        if active_page != 0:
            self._ensure_page_loaded(active_page)
        self._refresh_weight_pill()
        self._switch_page(active_page)
        self._transition_veil = _ModeTransitionVeil(central)

    @property
    def tab_batch(self):
        return self._ensure_page_loaded(1)

    @property
    def tab_blind(self):
        return self._ensure_page_loaded(2)

    @property
    def tab_history(self):
        return self._ensure_page_loaded(3)

    @property
    def tab_env(self):
        return self._ensure_page_loaded(4)

    @property
    def tab_wizard(self):
        return self._ensure_page_loaded(5)

    @property
    def wf_import(self):
        return self._ensure_page_loaded(6)

    @property
    def wf_eval(self):
        return self._ensure_page_loaded(7)

    def _get_batch_tab_for_wf(self, create: bool = True):
        if not create and 1 not in self._loaded_tabs:
            return None
        return self.tab_batch

    def _ensure_page_loaded(self, idx: int) -> QWidget:
        if idx in self._loaded_tabs:
            return self._loaded_tabs[idx]

        if idx == 1:
            from vc_eval.gui.tab_batch import BatchTab

            w = BatchTab(
                self.cfg,
                get_engines_fn=self.tab_compare.get_selected_engines,
                get_weights_fn=self.tab_compare.get_speech_weights,
                get_singing_weights_fn=self.tab_compare.get_singing_weights,
                get_language_fn=self.tab_compare.get_language,
                get_content_type_fn=self.tab_compare.get_content_type,
                get_voip_profile_fn=self.tab_compare.get_voip_profile,
                get_whisper_model_fn=self.tab_compare.get_whisper_model,
                get_voicejudge_mode_fn=self.tab_compare.get_voicejudge_mode,
            )
            w.results_updated.connect(self._on_eval_results_for_blind_and_player)
        elif idx == 2:
            from vc_eval.gui.tab_blind import BlindCalibrationTab

            w = BlindCalibrationTab(
                self.cfg,
                get_compare_items_fn=self.tab_compare.get_loaded_vc_items_with_types,
                get_engines_fn=self.tab_compare.get_selected_engines,
                get_language_fn=self.tab_compare.get_language,
                get_content_type_fn=self.tab_compare.get_content_type,
                get_voip_profile_fn=self.tab_compare.get_voip_profile,
                get_whisper_model_fn=self.tab_compare.get_whisper_model,
                get_voicejudge_mode_fn=self.tab_compare.get_voicejudge_mode,
                get_domain_weights_fn=lambda dom: (
                    self.tab_compare.get_singing_weights()
                    if str(dom or "").strip().lower() == "singing"
                    else self.tab_compare.get_speech_weights()
                ),
                is_compare_running_fn=lambda: bool(getattr(self.tab_compare, "_eval_running", False)),
            )
            w.play_requested.connect(lambda p, n: self.player_bar.play_file(p, n, 0.0))
            w.toggle_play_requested.connect(self.player_bar.toggle_play)
            w.weights_calibrated.connect(
                lambda nw, _w=w: self.tab_compare.apply_external_weights(
                    nw, source="blind", domain=_w.get_last_fit_content_type()
                )
            )
            if hasattr(self.tab_compare, "cmb_content_type") and hasattr(w, "on_content_type_changed"):
                self.tab_compare.cmb_content_type.currentIndexChanged.connect(
                    lambda _idx, _w=w: _w.on_content_type_changed(self.tab_compare.get_content_type())
                )
            w.blind_finished_requested.connect(self._wf_goto_eval_step)
            w.calibration_completed.connect(self._on_wf_calib_done)
            w.calibration_failed.connect(self._on_wf_calib_failed)
            if hasattr(w, "calibration_state_changed"):
                w.calibration_state_changed.connect(self._refresh_wf_eval_context)
            w.set_mushra_rating_style(self._mushra_rating_style_pref)
            if self._pending_blind_results:
                w.cache_eval_results(self._pending_blind_results)
        elif idx == 3:
            from vc_eval.gui.tab_history import HistoryTab

            w = HistoryTab()
        elif idx == 4:
            from vc_eval.gui.tab_env import EnvModelsTab

            w = EnvModelsTab(self.cfg)
            w.models_changed.connect(self._refresh_model_pill)
            w.app_update_requested.connect(self._open_app_update_dialog)
        elif idx == 5:
            from vc_eval.gui.tab_wizard import TestWizardTab

            w = TestWizardTab(self.cfg)
            w.play_requested.connect(lambda p, n: self.player_bar.play_file(p, n, 0.0))
            w.audio_capture_starting.connect(self.player_bar.stop)
            w.send_to_compare_requested.connect(self._on_wizard_send_to_compare)
            w.send_to_batch_requested.connect(self._on_wizard_send_to_batch)
        elif idx == 6:
            w = WorkflowImportPage(lambda: self.tab_compare, self._get_batch_tab_for_wf)
            w.next_blind_requested.connect(self._wf_goto_blind_step)
            w.skip_to_eval_requested.connect(self._wf_goto_eval_step)
            w.materials_changed.connect(self._on_wf_materials_changed)
        elif idx == 7:
            w = WorkflowEvalCalibPage()
            w.back_blind_requested.connect(self._wf_goto_blind_step)
            w.open_report_requested.connect(self._wf_open_final_report)
            w.run_machine_eval_requested.connect(self._wf_start_machine_eval)
            w.cancel_eval_requested.connect(self._wf_cancel_machine_eval)
            w.reveal_blind_requested.connect(self._wf_reveal_blind_calib)
            w.apply_calib_requested.connect(self._wf_apply_blind_calib)
            w.apply_preset_requested.connect(self._wf_apply_weight_preset)
            w.open_weights_dialog_requested.connect(self._open_rules_and_weights_dialog)
        else:
            return self._loaded_tabs[0]

        placeholder = self.stack.widget(idx)
        self.stack.insertWidget(idx, w)
        if placeholder is not None and placeholder is not w:
            placeholder.hide()
            self.stack.removeWidget(placeholder)
            placeholder.setParent(None)
            placeholder.deleteLater()
        self._loaded_tabs[idx] = w
        if hasattr(w, "apply_theme"):
            try:
                w.apply_theme(self._ui_theme)
            except Exception:
                pass
        return w

    def _on_eval_results_for_blind_and_player(self, results: list) -> None:
        self._cache_player_loudness(results)
        self._sync_player_ab_pair(results)
        self._pending_blind_results = list(results or [])
        if 2 in self._loaded_tabs:
            self._loaded_tabs[2].cache_eval_results(results)

    def _sync_player_ab_pair(self, results: list) -> None:
        if not hasattr(self, "player_bar") or not results:
            return
        from vc_eval.scoring import display_total_score, is_result_rank_eligible, sort_results_for_display

        eval_cfg = (
            self.tab_compare._build_eval_cfg()
            if hasattr(self, "tab_compare") and hasattr(self.tab_compare, "_build_eval_cfg")
            else self.cfg
        )
        src = next((r for r in results if getattr(r, "is_source", False) and getattr(r, "path", "")), None)
        vc_raw = [r for r in results if not getattr(r, "is_source", False) and getattr(r, "path", "")]
        vcs_sorted = sort_results_for_display(vc_raw, eval_cfg)
        eligible_vcs = [
            r
            for r in vcs_sorted
            if is_result_rank_eligible(r, eval_cfg) and display_total_score(r, eval_cfg) is not None
        ]
        # Audition-only fallback to vc_raw when no rank-eligible candidates exist (never designates a winner).
        ordered = eligible_vcs if eligible_vcs else []
        if src and ordered:
            self.player_bar.set_ab_pair(src.path, src.name, ordered[0].path, ordered[0].name)
        elif len(ordered) >= 2:
            self.player_bar.set_ab_pair(ordered[0].path, ordered[0].name, ordered[1].path, ordered[1].name)
        elif src and vc_raw:
            self.player_bar.set_ab_pair(src.path, src.name, vc_raw[0].path, vc_raw[0].name)
        elif len(vc_raw) >= 2:
            self.player_bar.set_ab_pair(vc_raw[0].path, vc_raw[0].name, vc_raw[1].path, vc_raw[1].name)
        else:
            self.player_bar.set_ab_pair(None, "", None, "")

    def _on_player_state_for_blind(self, path: str, playing: bool) -> None:
        if 2 in self._loaded_tabs:
            self._loaded_tabs[2].on_playback_state_changed(path, playing)

    def _on_history_saved(self) -> None:
        if 3 in self._loaded_tabs:
            self._loaded_tabs[3].refresh()

    def _on_session_weights_changed(self, weights: dict, source: str) -> None:
        self.session.active_weights = dict(weights)
        self.session.weight_source = str(source)
        self._refresh_weight_pill()

    def _get_live_weight_state(self) -> dict:
        if hasattr(self, "tab_compare"):
            return {
                "weights": self.tab_compare.get_current_weights(),
                "source": self.tab_compare.get_weight_source(),
                "selected_engines": self.tab_compare.get_selected_engines(),
                "content_type": self.tab_compare.get_content_type(),
            }
        return {
            "weights": dict(self.session.active_weights),
            "source": str(self.session.weight_source),
            "selected_engines": None,
            "content_type": str(self.cfg.get("runtime", {}).get("content_type", "speech")),
        }

    def _refresh_weight_pill(self) -> None:
        if getattr(self, "_closing", False) or not hasattr(self, "btn_weight_pill"):
            return
        st = self._get_live_weight_state()
        w = st["weights"]
        n_p = int(round(float(w.get("naturalness", 0.30)) * 100))
        a_p = int(round(float(w.get("acoustic", 0.30)) * 100))
        i_p = int(round(float(w.get("intelligibility", 0.20)) * 100))
        s_p = int(round(float(w.get("stability", 0.20)) * 100))
        lbl_src, obj_name = _weight_source_pill_meta(st["source"], st["content_type"])
        sel = st.get("selected_engines") or {}
        en_cnt = sum(1 for v in sel.values() if v)
        tot_cnt = len(sel) if sel else 21

        tok = get_theme_tokens(self._ui_theme)
        icon_col = {
            "WeightPillCalibrated": tok["emerald"],
            "WeightPillCustom": tok["gold"],
            "WeightPillSinging": tok["crimson"],
        }.get(obj_name, tok["ink_sub"])
        self.btn_weight_pill.setIcon(make_studio_icon("weights", color=icon_col, size=13))
        self.btn_weight_pill.setText(f"{lbl_src} {n_p}/{a_p}/{i_p}/{s_p}")
        if self.btn_weight_pill.objectName() != obj_name:
            self.btn_weight_pill.setObjectName(obj_name)
            self.btn_weight_pill.style().unpolish(self.btn_weight_pill)
            self.btn_weight_pill.style().polish(self.btn_weight_pill)
            self.btn_weight_pill.update()
        self.btn_weight_pill.setToolTip(
            tr("top.wpill_tip", src=lbl_src, n=n_p, a=a_p, i=i_p, s=s_p, en=en_cnt, tot=tot_cnt)
        )

    def _on_bg_update_worker_finished(self) -> None:
        w = self.sender()
        if not isinstance(w, QThread):
            return
        if self._update_check_worker is w:
            self._update_check_worker = None
        try:
            if w.isRunning():
                if not w.wait(250):
                    QTimer.singleShot(50, self, lambda _w=w: self._delete_bg_update_worker(_w))
                    return
            w.deleteLater()
        except RuntimeError:
            pass

    def _delete_bg_update_worker(self, w: QThread) -> None:
        try:
            if w.isRunning():
                if not w.wait(250):
                    QTimer.singleShot(50, self, lambda _w=w: self._delete_bg_update_worker(_w))
                    return
            w.deleteLater()
        except RuntimeError:
            pass

    def _start_background_update_check(self) -> None:
        if getattr(self, "_closing", False):
            return
        cur = self._update_check_worker
        if cur is not None:
            try:
                if cur.isRunning():
                    return
            except RuntimeError:
                self._update_check_worker = None
        prefs = load_updater_prefs(USER_PREFS_PATH)
        worker = AppUpdateCheckWorker(
            mirror_prefix=prefs.get("mirror_prefix", ""),
            ignore_version=prefs.get("ignored_version", ""),
            timeout=3.5,
            parent=self,
        )
        self._update_check_worker = worker
        worker.finished.connect(self._on_bg_update_worker_finished)
        worker.checked.connect(self._on_update_check_finished)
        worker.start()

    def _on_update_check_finished(self, info: dict) -> None:
        if getattr(self, "_closing", False):
            return
        self._latest_release_info = dict(info) if info else None
        self._refresh_update_pill()

    def _refresh_update_pill(self) -> None:
        if getattr(self, "_closing", False) or not hasattr(self, "btn_update_pill"):
            return
        info = self._latest_release_info
        if info and info.get("update_available"):
            ver = str(info.get("latest_version") or "").lstrip("vV")
            self.btn_update_pill.setText(tr("top.update_pill", ver=ver))
            self.btn_update_pill.setToolTip(tr("top.update_pill_tip", ver=ver))
            self.btn_update_pill.setVisible(True)
        else:
            self.btn_update_pill.setVisible(False)

    def _open_app_update_dialog(self) -> None:
        dlg = AppUpdateDialog(
            parent=self,
            release_info=self._latest_release_info,
            auto_check=(self._latest_release_info is None),
        )
        dlg.exec()
        if dlg.release_info:
            self._latest_release_info = dict(dlg.release_info)
        if dlg.skipped_version and self._latest_release_info:
            self._latest_release_info["update_available"] = False
            self._latest_release_info["status"] = "ignored"
        self._refresh_update_pill()

    def _open_rules_and_weights_dialog(self) -> None:
        dlg = ScoringRulesAndWeightsDialog(
            parent=self,
            cfg=self.cfg,
            get_state_fn=self._get_live_weight_state,
            on_apply_preset=lambda pk: self.tab_compare.apply_preset(pk),
            on_open_sliders=lambda: (self._switch_page(0), self.tab_compare.open_weight_tuning_tab()),
            on_open_blind=lambda: self._switch_page(2),
            on_rules_changed=lambda: self.tab_compare.recompute_after_rules_changed(),
        )
        dlg.exec()

    def _on_open_blind_from_weights(self, auto_import: bool) -> None:
        if auto_import:
            self.tab_blind.import_from_compare_and_start()
        self._switch_page(2)

    def _on_open_blind_pair_from_compare(self, pair_items: object) -> None:
        if isinstance(pair_items, (list, tuple)) and len(pair_items) == 2:
            a, b = pair_items[0], pair_items[1]
            self.tab_blind.import_specific_pair_and_start(a, b)
        self._switch_page(2)

    def _on_wizard_send_to_compare(self, lang: str, source_path: str, vc_entries: list, auto_start: bool) -> None:
        self.tab_compare.load_from_wizard(lang, source_path, vc_entries, auto_start=bool(auto_start))
        if self._ui_mode == "guided":
            self.wf_import.load_single_from_external(source_path, [(p, nm) for nm, p in vc_entries])
            self._wf_entered_from_step1 = True
            self._show_report_bar = True
            self._quality_max_step = max(self._quality_max_step, 3)
        self._switch_page(0)

    def _on_wizard_send_to_batch(self, lang: str, systems: list, source_dir: str, texts_csv: str, auto_start: bool) -> None:
        idx = self.tab_compare.cmb_lang.findData(lang)
        if idx >= 0:
            self.tab_compare.cmb_lang.setCurrentIndex(idx)
        self.tab_batch.load_from_wizard(systems, source_dir=source_dir, texts_csv=texts_csv)
        if self._ui_mode == "guided":
            self.wf_import.load_batch_from_external(systems, source_dir=source_dir, texts_csv=texts_csv)
            self._wf_entered_from_step1 = True
            self._show_report_bar = True
            self._quality_max_step = max(self._quality_max_step, 3)
        self._switch_page(1)
        if auto_start:
            self.tab_batch.start_batch()

    def _sync_ui_lang_combo(self) -> None:
        self.cmb_ui_lang.blockSignals(True)
        for i in range(self.cmb_ui_lang.count()):
            if self.cmb_ui_lang.itemData(i) == self._ui_lang_pref:
                self.cmb_ui_lang.setCurrentIndex(i)
                break
        self.cmb_ui_lang.blockSignals(False)
        active_code = get_ui_language()
        active_lbl = dict(UI_LANGUAGES).get(active_code, active_code)
        mode_str = tr("top.lang_mode_auto") if self._ui_lang_pref == "auto" else tr("top.lang_mode_manual")
        self.cmb_ui_lang.setToolTip(tr("top.lang_tip", active=active_lbl, mode=mode_str))

    def _sync_theme_toggle_btn(self) -> None:
        if not hasattr(self, "btn_theme_toggle"):
            return
        tok = get_theme_tokens(self._ui_theme)
        is_dark = self._ui_theme == "dark"
        self.btn_theme_toggle.setIcon(
            make_studio_icon("sun" if is_dark else "moon", color=tok["gold"] if is_dark else tok["ink_sub"], size=14)
        )
        self.btn_theme_toggle.setToolTip(tr("top.theme_to_light") if is_dark else tr("top.theme_to_dark"))

    def toggle_ui_theme(self) -> None:
        self.set_ui_theme("light" if self._ui_theme == "dark" else "dark", save_pref=True)

    def set_ui_theme(self, theme: str, save_pref: bool = True) -> None:
        """Switch instantly between Light ('Swiss Acoustic Gallery') and Dark ('Acoustic Obsidian')."""
        target = "dark" if str(theme or "").strip().lower() == "dark" else "light"
        self._ui_theme = target
        self.cfg.setdefault("runtime", {})["ui_theme"] = target
        if save_pref:
            try:
                save_user_theme_pref(USER_PREFS_PATH, target)
            except Exception:
                pass
        app = QApplication.instance()
        if app is not None:
            apply_app_theme(app, target)
        if hasattr(self, "_brand_badge"):
            self._brand_badge.setPixmap(make_brand_badge_pixmap(22, target))
        self._sync_theme_toggle_btn()
        self._sync_mode_buttons()
        self._refresh_weight_pill()
        self._apply_sidebar_visual_state()
        if hasattr(self, "player_bar") and hasattr(self.player_bar, "apply_theme"):
            self.player_bar.apply_theme(target)
        for tab in getattr(self, "_loaded_tabs", {}).values():
            if hasattr(tab, "apply_theme"):
                try:
                    tab.apply_theme(target)
                except Exception:
                    pass

    def _sync_mode_buttons(self) -> None:
        if not hasattr(self, "btn_mode_pro"):
            return
        is_g = self._ui_mode == "guided"
        tok = get_theme_tokens(self._ui_theme)
        for b, kind, chk in (
            (self.btn_mode_pro, "pro", not is_g),
            (self.btn_mode_guided, "guided", is_g),
        ):
            b.blockSignals(True)
            b.setChecked(chk)
            b.setIcon(make_studio_icon(kind, color=tok["ink"] if chk else tok["ink_sub"], size=13))
            b.blockSignals(False)
            b.style().unpolish(b)
            b.style().polish(b)

    def _snapshot_ui_state(self) -> dict:
        loaded = getattr(self, "_loaded_tabs", {})
        bt = loaded.get(1)
        snap = {
            "cur_page": self.stack.currentIndex(),
            "results": list(self.tab_compare.results),
            "compare_sidebar_collapsed": bool(getattr(self.tab_compare, "_sidebar_collapsed", False)),
            "src": self.tab_compare.source_card.file_path,
            "target": self.tab_compare.target_card.file_path,
            "ref_txt": self.tab_compare.txt_ref.toPlainText(),
            "hotwords": self.tab_compare.inp_hotwords.text(),
            "engines": self.tab_compare.get_selected_engines(),
            "voip": self.tab_compare.get_voip_profile(),
            "whisper": self.tab_compare.get_whisper_model(),
            "vj_mode": self.tab_compare.get_voicejudge_mode(),
            "items": self.tab_compare.vc_list.get_items_with_types(),
            "sub": self.tab_compare.res_tabs.currentIndex(),
            "weights": self.tab_compare.get_current_weights(),
            "w_src": self.tab_compare.get_weight_source(),
            "speech_w_src": getattr(self.tab_compare, "_weight_source", "default"),
            "speech_weights": self.tab_compare.get_speech_weights(),
            "singing_weights": self.tab_compare.get_singing_weights(),
            "singing_w_src": getattr(self.tab_compare, "_singing_weight_source", "preset:singing"),
            "edit_w_dom": getattr(self.tab_compare, "_editing_weight_domain", "speech"),
            "is_retest_result": bool(getattr(self.tab_compare, "_current_is_retest_result", False)),
            "last_ref_text": getattr(self.tab_compare, "_last_ref_text", None),
            "last_source_path": getattr(self.tab_compare, "_last_source_path", None),
            "last_run_cfg": copy.deepcopy(getattr(self.tab_compare, "_last_run_cfg", None)),
            "badcases_enabled": bool(
                hasattr(self.tab_compare, "btn_export_badcases") and self.tab_compare.btn_export_badcases.isEnabled()
            ),
            "ctype": self.tab_compare.get_content_type(),
            "speech_lang": self.tab_compare.get_language(),
            "dev_id": self.player_bar.get_output_device_id(),
            "wf_state": loaded[6].export_state() if 6 in loaded else None,
            "q_step": self._quality_step,
            "q_max": self._quality_max_step,
            "q_rview": self._quality_report_view,
            "wf_entered": self._wf_entered_from_step1,
            "show_rbar": self._show_report_bar,
            "batch_systems": bt.folder_list.get_systems() if bt is not None else [],
            "batch_src_dir": bt.inp_src_dir.text() if bt is not None else "",
            "batch_texts": bt.inp_texts.text() if bt is not None else "",
            "batch_hw": bt.inp_hw.text() if bt is not None else "",
            "batch_results": list(getattr(bt, "results", []) or []) if bt is not None else [],
            "blind_loaded": 2 in loaded,
        }
        if snap["blind_loaded"]:
            snap["blind_mode"] = self.tab_blind.eval_mode
            snap["blind_trials"] = list(self.tab_blind.trials)
            snap["mushra_trials"] = list(self.tab_blind.mushra_trials)
            snap["blind_idx"] = self.tab_blind.cur_idx
            snap["blind_cache"] = dict(self.tab_blind.eval_cache)
            snap["blind_fit"] = self.tab_blind.last_fit
            self._mushra_rating_style_pref = self.tab_blind.mushra_rating_style
        else:
            snap["blind_mode"] = "ab"
            snap["blind_trials"] = []
            snap["mushra_trials"] = []
            snap["blind_idx"] = 0
            snap["blind_cache"] = {}
            snap["blind_fit"] = None
        return snap

    def _restore_ui_state(self, snap: dict) -> None:
        l_idx = self.tab_compare.cmb_lang.findData(snap["speech_lang"])
        if l_idx >= 0:
            self.tab_compare.cmb_lang.blockSignals(True)
            self.tab_compare.cmb_lang.setCurrentIndex(l_idx)
            self.tab_compare.cmb_lang.blockSignals(False)
        c_idx = self.tab_compare.cmb_content_type.findData(snap["ctype"])
        if c_idx >= 0:
            self.tab_compare.cmb_content_type.blockSignals(True)
            self.tab_compare.cmb_content_type.setCurrentIndex(c_idx)
            self.tab_compare.cmb_content_type.blockSignals(False)
        for ek, cb in self.tab_compare.engine_checks.items():
            if ek in snap["engines"]:
                cb.blockSignals(True)
                cb.setChecked(bool(snap["engines"][ek]) and cb.isEnabled())
                cb.blockSignals(False)
        if hasattr(self.tab_compare, "cmb_voip_profile"):
            vi = self.tab_compare.cmb_voip_profile.findData(snap["voip"])
            if vi >= 0:
                self.tab_compare.cmb_voip_profile.setCurrentIndex(vi)
        if hasattr(self.tab_compare, "cmb_whisper_tier"):
            wi = self.tab_compare.cmb_whisper_tier.findData(snap["whisper"])
            if wi >= 0:
                self.tab_compare.cmb_whisper_tier.setCurrentIndex(wi)
        if hasattr(self.tab_compare, "cmb_vj_mode") and snap.get("vj_mode"):
            vji = self.tab_compare.cmb_vj_mode.findData(snap["vj_mode"])
            if vji >= 0:
                self.tab_compare.cmb_vj_mode.setCurrentIndex(vji)
        if snap["ref_txt"]:
            self.tab_compare.txt_ref.setPlainText(snap["ref_txt"])
        if snap["hotwords"]:
            self.tab_compare.inp_hotwords.setText(snap["hotwords"])
        self.tab_compare._sync_asr_routing_ui()
        self.tab_compare._sync_engine_count_label()
        if "speech_weights" in snap and "singing_weights" in snap:
            self.tab_compare._speech_weights = self.tab_compare._normalize_weight_dict(snap["speech_weights"])
            self.tab_compare._weight_source = str(snap.get("speech_w_src") or snap.get("w_src") or "default")
            self.tab_compare._singing_weights = self.tab_compare._normalize_weight_dict(snap["singing_weights"])
            self.tab_compare._singing_weight_source = str(snap.get("singing_w_src") or "preset:singing")
            self.tab_compare.set_weight_edit_domain(str(snap.get("edit_w_dom") or "speech"))
        else:
            self.tab_compare.apply_external_weights(snap["weights"], source=snap["w_src"])
        if dev_id := snap.get("dev_id"):
            self.player_bar.set_output_device(dev_id)
        if snap["blind_cache"]:
            self.tab_blind.eval_cache.update(snap["blind_cache"])
        if snap["blind_mode"] == "mushra" and snap["mushra_trials"]:
            self.tab_blind.mushra_trials = snap["mushra_trials"]
            self.tab_blind.set_eval_mode("mushra")
            self.tab_blind._refresh_mushra_table(revealed=bool(snap["blind_fit"]))
            self.tab_blind._goto(snap["blind_idx"])
        elif snap["blind_trials"]:
            self.tab_blind.trials = snap["blind_trials"]
            self.tab_blind.cur_idx = snap["blind_idx"]
            self.tab_blind._refresh_trials_table(revealed=bool(snap["blind_fit"]))
            self.tab_blind._goto(snap["blind_idx"])
        elif snap["blind_mode"] == "mushra":
            self.tab_blind.set_eval_mode("mushra")
        if snap["blind_fit"]:
            self.tab_blind.last_fit = snap["blind_fit"]
            self.tab_blind._finish_calibration()
        if snap["src"]:
            self.tab_compare.source_card.set_file(snap["src"])
        if snap["target"]:
            self.tab_compare.target_card.set_file(snap["target"])
        if snap["items"]:
            self.tab_compare.vc_list.add_named_items(snap["items"])
        if snap["results"]:
            self.tab_compare._current_is_retest_result = bool(snap.get("is_retest_result", False))
            self.tab_compare._last_ref_text = snap.get("last_ref_text")
            self.tab_compare._last_source_path = snap.get("last_source_path")
            self.tab_compare._last_run_cfg = copy.deepcopy(snap.get("last_run_cfg"))
            self.tab_compare.results = snap["results"]
            self.tab_compare.btn_copy_ai.setEnabled(True)
            self.tab_compare.btn_export.setEnabled(True)
            if hasattr(self.tab_compare, "btn_export_badcases"):
                self.tab_compare.btn_export_badcases.setEnabled(bool(snap.get("badcases_enabled", True)))
            self.tab_compare._render_results()
            self._cache_player_loudness(snap["results"])
            self._sync_player_ab_pair(snap["results"])
            self.tab_compare.res_tabs.setCurrentIndex(snap["sub"])
        if snap["batch_systems"]:
            bt = self.tab_batch
            bt.folder_list.clear_all()
            for sys_name, folder in snap["batch_systems"]:
                if Path(folder).is_dir():
                    bt.folder_list.add_folder(folder, display_name=sys_name)
            if snap["batch_src_dir"]:
                bt.inp_src_dir.setText(snap["batch_src_dir"])
            if snap["batch_texts"]:
                bt.inp_texts.setText(snap["batch_texts"])
            if snap["batch_hw"]:
                bt.inp_hw.setText(snap["batch_hw"])
        if self._ui_mode == "guided" and snap["wf_state"] is not None:
            self.wf_import.restore_state(snap["wf_state"])
            self.stepper_bar.set_mode_summary(self.wf_import.get_summary_badge())

    def set_ui_mode(self, mode: str, animate: bool | None = None) -> None:
        """Zero-jump in-place switch between Pro Mode (classic 6-tab) and Guided Mode (4-step pipeline)."""
        target_mode = "guided" if str(mode or "").strip().lower() == "guided" else "pro"
        if target_mode == self._ui_mode:
            self._sync_mode_buttons()
            return
        if self._has_active_background_workers():
            self._sync_mode_buttons()
            QMessageBox.warning(self, tr("cmp.msg_warn_title"), tr("top.mode_switch_busy"))
            return
        if getattr(self, "_mode_switching", False):
            self._sync_mode_buttons()
            return

        self.cfg.setdefault("runtime", {})["ui_mode"] = target_mode
        try:
            save_user_ui_mode_pref(USER_PREFS_PATH, target_mode)
        except Exception:
            pass

        def _do_inplace_swap() -> None:
            cur_page = self.stack.currentIndex()
            loaded = getattr(self, "_loaded_tabs", {})

            if target_mode == "guided":
                if cur_page == 0:
                    if (
                        self.tab_compare.vc_list.get_items()
                        or self.tab_compare.source_card.file_path
                        or self.tab_compare.target_card.file_path
                        or self.tab_compare.txt_ref.toPlainText()
                        or self.tab_compare.inp_hotwords.text()
                    ):
                        self.wf_import.load_single_from_external(
                            self.tab_compare.source_card.file_path,
                            self.tab_compare.vc_list.get_items_with_types(),
                        )
                        if self.tab_compare.target_card.file_path and Path(self.tab_compare.target_card.file_path).is_file():
                            self.wf_import.single_target.set_file(self.tab_compare.target_card.file_path)
                        self.wf_import.single_ref_txt.setPlainText(self.tab_compare.txt_ref.toPlainText())
                        self.wf_import.single_hotwords.setText(self.tab_compare.inp_hotwords.text())
                        self.wf_import.pull_settings_from_compare()
                    has_res = bool(self.tab_compare.results)
                    next_page = 0 if has_res else 6
                    self._show_report_bar = has_res
                    self._wf_entered_from_step1 = True
                    self._quality_max_step = 3 if has_res else 0
                elif cur_page == 1 and 1 in loaded:
                    bt = loaded[1]
                    if bt.folder_list.get_systems():
                        self.wf_import.load_batch_from_external(
                            bt.folder_list.get_systems(),
                            source_dir=bt.inp_src_dir.text().strip(),
                            texts_csv=bt.inp_texts.text().strip(),
                        )
                        self.wf_import.inp_hw.setText(bt.inp_hw.text())
                        self.wf_import.pull_settings_from_compare()
                    has_res = bool(getattr(bt, "results", []))
                    next_page = 1 if has_res else 6
                    self._show_report_bar = has_res
                    self._wf_entered_from_step1 = True
                    self._quality_max_step = 3 if has_res else 0
                else:
                    next_page = cur_page
                    self._show_report_bar = False

                self._ui_mode = "guided"
                self._pro_nav_wrap.setVisible(False)
                self._guided_chip.setVisible(True)
                self._top_div.setVisible(True)
                self.nav_sidebar.setVisible(True)
                self.nav_btns = self._guided_nav_btns
                self._apply_sidebar_visual_state()
                self._sync_mode_buttons()
                if next_page == 0:
                    self.tab_compare.set_sidebar_collapsed(True)
                elif next_page == 1 and 1 in loaded:
                    loaded[1].set_report_only_mode(True)
                self._switch_page(next_page)
            else:
                if cur_page in (6, 7):
                    wf_is_batch = (6 in loaded) and (loaded[6].material_mode == "batch")
                    if 6 in loaded:
                        loaded[6].sync_materials_to_underlying_tabs()
                    has_batch = (1 in loaded) and bool(loaded[1].folder_list.get_systems())
                    next_page = 1 if (wf_is_batch and has_batch) else 0
                else:
                    next_page = cur_page if cur_page in (0, 1, 2, 3, 4, 5) else 0

                self._ui_mode = "pro"
                self._show_report_bar = False
                self._wf_entered_from_step1 = False
                self._pro_nav_wrap.setVisible(False)
                self._guided_chip.setVisible(False)
                self._top_div.setVisible(False)
                self.nav_sidebar.setVisible(True)
                self.nav_btns = self._pro_nav_btns
                self._apply_sidebar_visual_state()
                self._sync_mode_buttons()
                self.tab_compare.set_sidebar_collapsed(False)
                if 1 in loaded:
                    loaded[1].set_report_only_mode(False)
                if 2 in loaded:
                    loaded[2].set_workflow_mode(False)
                self._switch_page(next_page)

        eff_animate = ("unittest" not in sys.modules) if animate is None else bool(animate)
        if eff_animate and hasattr(self, "_transition_veil") and self._transition_veil is not None:
            self._mode_switching = True
            self._transition_veil.play_transition(
                target_mode,
                _do_inplace_swap,
                on_finished=lambda: setattr(self, "_mode_switching", False),
            )
        else:
            _do_inplace_swap()

    def _on_ui_lang_changed(self) -> None:
        new_pref = str(self.cmb_ui_lang.currentData() or "auto").strip().lower()
        if new_pref == self._ui_lang_pref:
            return
        if self._has_active_background_workers():
            self._sync_ui_lang_combo()
            QMessageBox.warning(self, tr("cmp.msg_warn_title"), tr("top.lang_switch_busy"))
            return
        self._ui_lang_pref = new_pref
        self.cfg.setdefault("runtime", {})["ui_language"] = new_pref
        try:
            save_user_ui_language_pref(USER_PREFS_PATH, new_pref)
        except Exception:
            pass

        resolved = resolve_ui_language(new_pref)
        if resolved == get_ui_language():
            self._sync_ui_lang_combo()
            return

        snap = self._snapshot_ui_state()
        self.session.active_weights = dict(snap["weights"])
        self.session.weight_source = snap["w_src"]
        self.session.output_device_id = snap["dev_id"]

        set_ui_language(new_pref)

        self.player_bar.cleanup()
        self._wf_entered_from_step1 = snap["wf_entered"]
        self._show_report_bar = snap["show_rbar"]
        self._quality_step = snap["q_step"]
        self._quality_max_step = snap["q_max"]
        self._quality_report_view = snap["q_rview"]
        self._build_all_ui(active_page=snap["cur_page"])
        self._restore_ui_state(snap)

    def _apply_sidebar_visual_state(self) -> None:
        if not hasattr(self, "nav_sidebar"):
            return
        w = 52 if self._sidebar_collapsed else 158
        self.nav_sidebar.setFixedWidth(w)
        tok = get_theme_tokens(self._ui_theme)
        is_pro = self._ui_mode == "pro"
        for btn, (icon_kind, key, _idx) in zip(self._pro_nav_btns, self._pro_nav_specs):
            btn.setVisible(is_pro)
            label = tr(key)
            btn.setIcon(make_studio_icon(icon_kind, color=tok["ink"] if btn.isChecked() else tok["ink_sub"], size=15))
            btn.setText("" if self._sidebar_collapsed else f" {label}")
            btn.setToolTip(label)
            btn.setProperty("compact", self._sidebar_collapsed)
            btn.style().unpolish(btn)
            btn.style().polish(btn)
        for btn, (icon_kind, key, _slot) in zip(self._guided_nav_btns, self._nav_specs):
            btn.setVisible(not is_pro)
            label = tr(key)
            btn.setIcon(make_studio_icon(icon_kind, color=tok["ink"] if btn.isChecked() else tok["ink_sub"], size=15))
            btn.setText("" if self._sidebar_collapsed else f" {label}")
            btn.setToolTip(label)
            btn.setProperty("compact", self._sidebar_collapsed)
            btn.style().unpolish(btn)
            btn.style().polish(btn)
        self.btn_sidebar_collapse.setText("»" if self._sidebar_collapsed else f"«  {tr('nav.sidebar_collapse')}")
        self.btn_sidebar_collapse.setToolTip(
            tr("nav.sidebar_expand") if self._sidebar_collapsed else tr("nav.sidebar_collapse")
        )

    def _toggle_app_sidebar(self) -> None:
        self._sidebar_collapsed = not self._sidebar_collapsed
        self._apply_sidebar_visual_state()

    def _on_nav_quality_clicked(self) -> None:
        if self._quality_step == 1:
            self._switch_page(2)
        elif self._quality_step == 2:
            self._switch_page(7)
        elif self._quality_step == 3:
            target = 0 if self._quality_report_view == "single" else 1
            self._switch_page(target)
        else:
            self._switch_page(6)

    def _on_quality_step_clicked(self, step_idx: int) -> None:
        if step_idx == 0:
            self._switch_page(6)
        elif step_idx == 1:
            if 6 in self._loaded_tabs and self.wf_import.has_enough_materials():
                self._wf_goto_blind_step()
            else:
                self._switch_page(2)
        elif step_idx == 2:
            self._wf_goto_eval_step()
        elif step_idx == 3:
            self._wf_open_final_report()

    def _on_wf_materials_changed(self) -> None:
        if hasattr(self, "stepper_bar") and 6 in self._loaded_tabs:
            self.stepper_bar.set_mode_summary(self.wf_import.get_summary_badge())

    def _wf_goto_blind_step(self) -> None:
        if not self.wf_import.has_enough_materials():
            QMessageBox.warning(self, tr("cmp.msg_warn_title"), tr("wf.need_materials"))
            return
        self.wf_import.sync_materials_to_underlying_tabs()
        self._wf_entered_from_step1 = True
        mode = self.wf_import.material_mode
        systems = self.wf_import.folder_box.get_systems()
        single_items = self.wf_import.single_vc_list.get_items()
        src_path = self.wf_import.single_source.file_path
        src_dir = self.wf_import.inp_src_dir.text().strip()
        n_trials = self.tab_blind.load_from_workflow_materials(
            mode=mode,
            systems=systems,
            single_items=single_items,
            source_path=src_path,
            source_dir=src_dir,
        )
        if n_trials <= 0:
            QMessageBox.warning(self, tr("cmp.msg_warn_title"), tr("blind.msg_nomatch_body"))
            return
        self._quality_max_step = max(self._quality_max_step, 1)
        self._switch_page(2)

    def _wf_goto_eval_step(self) -> None:
        if 6 in self._loaded_tabs and self.wf_import.has_enough_materials():
            self.wf_import.sync_materials_to_underlying_tabs()
            self._wf_entered_from_step1 = True
        self._quality_max_step = max(self._quality_max_step, 2)
        self._switch_page(7)

    def _refresh_wf_eval_context(self) -> None:
        if 7 not in self._loaded_tabs:
            return
        mat_sum = self._loaded_tabs[6].get_summary_badge() if 6 in self._loaded_tabs else ""
        rated_cnt = 0
        can_apply = False
        calibrating = False
        calib_html = ""
        if 2 in self._loaded_tabs:
            btab = self._loaded_tabs[2]
            if btab.eval_mode == "mushra":
                rated_cnt = sum(1 for t in btab.mushra_trials if t.get("rated"))
            else:
                rated_cnt = sum(1 for t in btab.trials if t.get("vote") is not None)
            can_apply = bool(btab.can_apply_calibration()) if hasattr(btab, "can_apply_calibration") else bool(btab.last_fit and btab.btn_apply.isEnabled())
            calibrating = bool(btab.is_calibrating()) if hasattr(btab, "is_calibrating") else False
            if btab.last_fit:
                calib_html = btab.txt_cal.toHtml()
        w = self.tab_compare.get_current_weights()
        w_str = "/".join(
            str(int(round(float(w.get(k, 0.25)) * 100)))
            for k in ("naturalness", "acoustic", "intelligibility", "stability")
        )
        self.wf_eval.refresh_context(mat_sum, rated_cnt, w_str, can_apply, calib_html, calibrating=calibrating)

    def _wf_start_machine_eval(self) -> None:
        if 6 in self._loaded_tabs:
            if not self.wf_import.has_enough_materials():
                QMessageBox.warning(self, tr("cmp.msg_warn_title"), tr("wf.need_materials"))
                return
            self.wf_import.sync_materials_to_underlying_tabs()
        mode = self.wf_import.material_mode if 6 in self._loaded_tabs else ("batch" if 1 in self._loaded_tabs and self.tab_batch.folder_list.get_systems() else "single")
        if mode == "batch":
            target_tab = self.tab_batch
            prev_w = getattr(target_tab, "worker", None)
            if prev_w is not None:
                try:
                    if prev_w.isRunning():
                        return
                except RuntimeError:
                    pass
            if not target_tab.folder_list.get_systems():
                QMessageBox.warning(self, tr("cmp.msg_warn_title"), tr("batch.msg_no_audio"))
                return
            target_tab.start_batch()
        else:
            target_tab = self.tab_compare
            prev_w = getattr(target_tab, "worker", None)
            if prev_w is not None:
                try:
                    if prev_w.isRunning():
                        return
                except RuntimeError:
                    pass
            if not target_tab.vc_list.get_items():
                QMessageBox.warning(self, tr("cmp.msg_warn_title"), tr("cmp.msg_need_sample"))
                return
            target_tab.start_eval()
        worker = getattr(target_tab, "worker", None)
        worker_running = False
        if worker is not None:
            try:
                worker_running = bool(worker.isRunning())
            except RuntimeError:
                worker_running = False
        if worker is not None and worker_running:
            sel = self.tab_compare.get_selected_engines()
            active_specs = [
                {"key": p.spec.key, "name": p.spec.name, "desc": p.spec.desc, "cuda": bool(p.spec.supports_cuda)}
                for p in get_all_plugins()
                if sel.get(p.spec.key, False)
            ]
            if mode == "batch":
                sample_cnt = sum(
                    1
                    for _, fld in target_tab.folder_list.get_systems()
                    if Path(fld).is_dir()
                    for _ in Path(fld).iterdir()
                )
                has_prev = bool(getattr(target_tab, "results", []))
            else:
                sample_cnt = len(target_tab.vc_list.get_items()) + (1 if self.tab_compare.source_card.file_path else 0)
                has_prev = bool(self.tab_compare.results)
            self.wf_eval.start_live_stage(active_specs, sample_count=max(1, sample_cnt), has_prev_results=has_prev)
            worker.stage_event.connect(self.wf_eval.handle_stage_event)
            worker.progress.connect(self.wf_eval.set_running)
            worker.finished_ok.connect(self._on_wf_eval_finished)
            worker.failed.connect(self.wf_eval.set_failed)
            self.wf_eval.set_running(5, tr("wf.eval_running"))

    def _wf_cancel_machine_eval(self) -> None:
        for t_idx in (1, 0):
            t = self._loaded_tabs.get(t_idx)
            w = getattr(t, "worker", None) if t is not None else None
            if w is not None:
                try:
                    if w.isRunning() and hasattr(w, "request_cancel"):
                        w.request_cancel()
                except RuntimeError:
                    pass
        if 7 in self._loaded_tabs:
            self.wf_eval.set_failed(tr("wf.eval_cancelled"))

    def _on_wf_eval_finished(self, results: list) -> None:
        self._quality_max_step = max(self._quality_max_step, 3)
        if 7 not in self._loaded_tabs:
            return
        from vc_eval.scoring import display_grade, display_total_score, get_result_content_type, is_result_rank_eligible, sort_results_for_display

        non_src = sort_results_for_display(
            [r for r in (results or []) if not getattr(r, "is_source", False)],
            self.cfg,
        )
        cts = {get_result_content_type(r, self.cfg) for r in non_src}
        is_mixed = len(cts) > 1
        dom_seq: dict[str, int] = {}
        li_parts = []
        for r in non_src[:8]:
            dt = display_total_score(r, self.cfg)
            dg = display_grade(r, self.cfg)
            if is_result_rank_eligible(r, self.cfg) and dt is not None:
                dk = get_result_content_type(r, self.cfg) if is_mixed else "all"
                dom_seq[dk] = dom_seq.get(dk, 0) + 1
                rk_s = f"#{dom_seq[dk]}"
                li_parts.append(f"<li><b>{rk_s} {r.name}</b> — {dt:.3f} ({dg})</li>")
            else:
                li_parts.append(f"<li><b>— {r.name}</b> — N/A</li>")
        rows_html = "".join(li_parts)
        summary_html = f"<h3 style='margin-top:0;'>{tr('wf.eval_done')} ({len(non_src)})</h3><ul>{rows_html}</ul>"
        self.wf_eval.set_done(summary_html)
        self._refresh_wf_eval_context()

    def _wf_reveal_blind_calib(self) -> None:
        if 2 not in self._loaded_tabs:
            return
        self.tab_blind._start_reveal_and_calibrate()
        self._refresh_wf_eval_context()

    def _on_wf_calib_done(self, _fit: dict) -> None:
        self._quality_max_step = max(self._quality_max_step, 3)
        self._refresh_wf_eval_context()

    def _on_wf_calib_failed(self, err: str) -> None:
        if 7 in self._loaded_tabs:
            self.wf_eval.set_failed(err)
            self._refresh_wf_eval_context()

    def _wf_apply_blind_calib(self) -> None:
        if 2 in self._loaded_tabs:
            self.tab_blind._apply_calibrated_weights()
            self._refresh_wf_eval_context()

    def _wf_apply_weight_preset(self, preset_key: str) -> None:
        self.tab_compare.apply_preset(preset_key)
        self._refresh_wf_eval_context()

    def _wf_open_final_report(self) -> None:
        if 6 in self._loaded_tabs and self.wf_import.has_enough_materials():
            self.wf_import.sync_materials_to_underlying_tabs()
        mode = self.wf_import.material_mode if 6 in self._loaded_tabs else (
            "batch" if (1 in self._loaded_tabs and self.tab_batch.results) else "single"
        )
        self._wf_switch_report_view(mode)

    def _wf_switch_report_view(self, view: str) -> None:
        v = "batch" if str(view).lower() == "batch" else "single"
        self._show_report_bar = True
        self._quality_max_step = max(self._quality_max_step, 3)
        if v == "batch":
            self.tab_batch.set_report_only_mode(True)
            self._switch_page(1)
        else:
            self.tab_compare.set_sidebar_collapsed(True)
            self._switch_page(0)

    def _wf_start_new_eval(self) -> None:
        self._quality_step = 0
        self._switch_page(6)

    def _switch_page(self, index: int) -> None:
        prev_idx = self.stack.currentIndex() if hasattr(self, "stack") else -1
        if prev_idx == 0 and index != 0 and hasattr(self, "player_bar"):
            if getattr(self.player_bar, "_loop_range_ms", None) is not None:
                self.player_bar.clear_loop_range()
            if hasattr(self, "tab_compare") and getattr(self.tab_compare.timeline_widget, "_loop_range", None) is not None:
                self.tab_compare.timeline_widget.clear_loop_range()
        self._ensure_page_loaded(index)
        self.stack.setCurrentIndex(index)

        tok = get_theme_tokens(self._ui_theme)
        if self._ui_mode == "pro":
            for i, (btn, (icon_kind, _key, _t)) in enumerate(zip(self.nav_btns, self._pro_nav_specs)):
                active = i == index
                btn.setChecked(active)
                btn.setIcon(make_studio_icon(icon_kind, color=tok["ink"] if active else tok["ink_sub"], size=15))
                btn.style().unpolish(btn)
                btn.style().polish(btn)
            self.stepper_bar.setVisible(False)
            self._blind_wf_bar.setVisible(False)
            self._report_wf_bar.setVisible(False)
            return

        unit = {6: 0, 2: 0, 7: 0, 0: 0, 1: 0, 3: 1, 4: 2, 5: 3}.get(index, 0)
        for i, (btn, (icon_kind, _key, _slot)) in enumerate(zip(self.nav_btns, self._nav_specs)):
            active = i == unit
            btn.setChecked(active)
            btn.setIcon(make_studio_icon(icon_kind, color=tok["ink"] if active else tok["ink_sub"], size=15))
            btn.style().unpolish(btn)
            btn.style().polish(btn)

        is_quality = index in (6, 2, 7, 0, 1)
        self.stepper_bar.setVisible(is_quality)
        if index == 6:
            self._quality_step = 0
        elif index == 2:
            self._quality_step = 1
            self._quality_max_step = max(self._quality_max_step, 1)
            self.tab_blind.set_workflow_mode(self._wf_entered_from_step1)
        elif index == 7:
            self._quality_step = 2
            self._quality_max_step = max(self._quality_max_step, 2)
            self._refresh_wf_eval_context()
        elif index in (0, 1):
            self._quality_step = 3
            self._quality_report_view = "single" if index == 0 else "batch"

        self._blind_wf_bar.setVisible(index == 2)
        self._report_wf_bar.setVisible(index in (0, 1) and self._show_report_bar)

        if is_quality:
            self.stepper_bar.set_step_state(
                self._quality_step,
                self._quality_max_step,
                self._quality_report_view if index in (0, 1) else "",
            )
            self.stepper_bar.set_mode_summary(
                self._loaded_tabs[6].get_summary_badge() if 6 in self._loaded_tabs else ""
            )

    def _cache_player_loudness(self, results: list) -> None:
        for r in results:
            rms_db = (r.dsp or {}).get("active_rms_db")
            if rms_db is not None and r.path:
                self.player_bar.register_loudness(r.path, float(rms_db))

    def _refresh_model_pill(self) -> None:
        if getattr(self, "_closing", False) or not hasattr(self, "lbl_model_pill"):
            return
        try:
            from vc_eval.engines import CORE_ENGINE_KEYS, LEGACY_ENGINE_KEYS, SPECIALTY_ENGINE_KEYS

            items = inspect_models_status()
            core_items = [x for x in items if x["key"] in CORE_ENGINE_KEYS]
            spec_items = [x for x in items if x["key"] in SPECIALTY_ENGINE_KEYS]
            leg_items = [x for x in items if x["key"] in LEGACY_ENGINE_KEYS]
            ready = sum(1 for x in core_items if x["ready"])
            total = len(core_items)
            s_ok = sum(1 for x in spec_items if x["ready"])
            l_ok = sum(1 for x in leg_items if x["ready"])
            key = "top.models_ready" if ready == total else "top.models_missing"
            self.lbl_model_pill.setText(f"● {tr(key, ready=ready, total=total)}")
            self.lbl_model_pill.setToolTip(
                tr(
                    "top.models_tip",
                    core_ok=ready,
                    core_tot=total,
                    spec_ok=s_ok,
                    spec_tot=len(spec_items),
                    leg_ok=l_ok,
                    leg_tot=len(leg_items),
                )
            )
            self.lbl_model_pill.setObjectName("StatusPillReady" if ready == total else "StatusPillWarn")
            self.lbl_model_pill.style().unpolish(self.lbl_model_pill)
            self.lbl_model_pill.style().polish(self.lbl_model_pill)
            self.lbl_model_pill.update()
        except Exception:
            pass

    def bring_to_front(self) -> None:
        self.setWindowState((self.windowState() & ~Qt.WindowMinimized) | Qt.WindowActive)
        self.show()
        self.raise_()
        self.activateWindow()

    def load_external_paths(self, paths: list[str]) -> None:
        valid = [p for p in paths if p and Path(p).exists()]
        if valid:
            self._switch_page(0)
            self.tab_compare.vc_list.add_paths(valid)


def _try_activate_existing_instance(incoming_paths: list[str], open_wizard: bool = False) -> bool:
    if os.environ.get("VC_EVAL_ALLOW_MULTI") == "1" or os.environ.get("QT_QPA_PLATFORM") == "offscreen":
        return False
    sock = QLocalSocket()
    sock.connectToServer(SINGLE_INSTANCE_KEY)
    if sock.waitForConnected(250):
        lines = ["ACTIVATE"]
        if open_wizard:
            lines.append("--wizard")
        lines.extend(incoming_paths)
        sock.write(("\n".join(lines) + "\n").encode("utf-8"))
        sock.flush()
        sock.waitForBytesWritten(250)
        ack = b""
        if sock.waitForReadyRead(600):
            ack = bytes(sock.readAll())
        sock.disconnectFromServer()
        if b"OK" in ack:
            return True
        # Stale/zombie process held the socket without replying OK: reclaim lock so launch succeeds
        try:
            QLocalServer.removeServer(SINGLE_INSTANCE_KEY)
        except Exception:
            pass
    return False


def _set_windows_app_id() -> None:
    if sys.platform == "win32":
        try:
            import ctypes

            ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID("VoiceEvalLab.Desktop.1")
        except Exception:
            pass


def main() -> None:
    _set_windows_app_id()
    QApplication.setHighDpiScaleFactorRoundingPolicy(Qt.HighDpiScaleFactorRoundingPolicy.PassThrough)
    app = QApplication(sys.argv)
    apply_app_theme(app)

    icon_candidates = (
        [ROOT_DIR / "assets" / "voice_eval_lab.icns", ROOT_DIR / "assets" / "voice_eval_lab.png"]
        if sys.platform == "darwin"
        else [ROOT_DIR / "assets" / "voice_eval_lab.ico", ROOT_DIR / "assets" / "voice_eval_lab.png"]
    )
    ico_path = next((p for p in icon_candidates if p.exists()), icon_candidates[0])
    if ico_path.exists():
        app.setWindowIcon(QIcon(str(ico_path)))

    open_wizard = "--wizard" in sys.argv[1:]
    incoming_paths = [a for a in sys.argv[1:] if a and not a.startswith("-")]
    if _try_activate_existing_instance(incoming_paths, open_wizard=open_wizard):
        _close_splash()
        sys.exit(0)

    server = QLocalServer()
    QLocalServer.removeServer(SINGLE_INSTANCE_KEY)
    server.listen(SINGLE_INSTANCE_KEY)

    try:
        cfg_path = ROOT_DIR / "config.yaml"
        with open(cfg_path, "r", encoding="utf-8") as f:
            cfg = yaml.safe_load(f)
        saved_pref = load_user_ui_language_pref(USER_PREFS_PATH)
        if saved_pref:
            cfg.setdefault("runtime", {})["ui_language"] = saved_pref
        saved_mode = load_user_ui_mode_pref(USER_PREFS_PATH) or "pro"
        cfg.setdefault("runtime", {})["ui_mode"] = saved_mode
        saved_theme = load_user_theme_pref(USER_PREFS_PATH)
        cfg.setdefault("runtime", {})["ui_theme"] = saved_theme
        apply_app_theme(app, saved_theme)
        _update_splash_state(82, "building_ui")
        start_pg = 5 if open_wizard else (6 if saved_mode == "guided" else 0)
        win = VCEvalMainWindow(cfg, initial_page=start_pg, ui_mode=saved_mode, ui_theme=saved_theme)
        win._single_instance_server = server
        if ico_path.exists():
            win.setWindowIcon(QIcon(str(ico_path)))
        if incoming_paths:
            win.load_external_paths(incoming_paths)

        def _on_new_conn() -> None:
            conn = server.nextPendingConnection()
            if conn:
                if getattr(win, "_closing", False):
                    conn.close()
                    return
                conn.waitForReadyRead(250)
                raw = bytes(conn.readAll()).decode("utf-8", errors="ignore")
                lines = [ln.strip() for ln in raw.splitlines() if ln.strip() and ln.strip() != "ACTIVATE"]
                if "--wizard" in lines:
                    win._switch_page(5)
                    lines = [ln for ln in lines if ln != "--wizard"]
                if lines:
                    win.load_external_paths(lines)
                win.bring_to_front()
                try:
                    conn.write(b"OK\n")
                    conn.flush()
                    conn.waitForBytesWritten(250)
                except Exception:
                    pass
                conn.close()

        server.newConnection.connect(_on_new_conn)
        _close_splash(graceful=True)
        win.bring_to_front()

        mirror_mode = str(cfg.get("runtime", {}).get("hf_mirror", "auto"))
        threading.Thread(
            target=lambda: configure_hf_mirror(mirror_mode),
            name="hf-mirror-warmup",
            daemon=True,
        ).start()

        sys.exit(app.exec())
    except Exception:
        _close_splash()
        err = traceback.format_exc()
        try:
            with open(_LOG_PATH, "a", encoding="utf-8") as lf:
                lf.write(err + "\n")
        except Exception:
            pass
        QMessageBox.critical(None, tr("err.launch_title"), tr("err.launch_body", log=_LOG_PATH, err=err[-1000:]))
        sys.exit(1)


if __name__ == "__main__":
    main()
