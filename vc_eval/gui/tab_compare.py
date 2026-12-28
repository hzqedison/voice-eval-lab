"""Tab 1: Google AI Studio inspired Voice Comparison view with Sticky Footer & Collapsible Controls."""

from __future__ import annotations

import copy
import html as html_lib
import os
from datetime import datetime
from pathlib import Path
from typing import Dict, List, Optional, Tuple

import yaml
from PySide6.QtCore import QBuffer, QIODevice, QMimeData, QSize, Qt, QThread, QTimer, Signal
from PySide6.QtGui import QColor, QFont
from PySide6.QtWidgets import (
    QApplication,
    QButtonGroup,
    QCheckBox,
    QComboBox,
    QDialog,
    QFrame,
    QGridLayout,
    QHBoxLayout,
    QHeaderView,
    QLabel,
    QLineEdit,
    QMessageBox,
    QProgressBar,
    QPushButton,
    QScrollArea,
    QSizePolicy,
    QSlider,
    QSplitter,
    QStackedWidget,
    QTableWidget,
    QTableWidgetItem,
    QTabWidget,
    QTextBrowser,
    QTextEdit,
    QVBoxLayout,
    QWidget,
)

from ..accelerator import is_qwen3_asr_supported
from ..badcase_miner import export_badcase_bundle
from ..diagnostics_ai import build_ai_debug_markdown, detect_timeline_anomalies
from ..engine import ROOT_DIR
from ..engines import (
    LANGUAGE_PROFILES,
    LEGACY_ENGINE_KEYS,
    get_all_plugins,
    get_default_engines_for_language,
    get_score_columns,
)
from ..history import save_run_to_history
from ..i18n import (
    get_ui_language,
    localize_diagnostics,
    resolve_speech_language,
    tr,
    tr_engine_meta,
    tr_score_col,
)
from ..net_env import open_in_file_manager
from ..report import export_artifacts
from ..scoring import (
    GROUP_META,
    METRIC_TOOLTIPS,
    SampleEvalResult,
    are_results_comparable,
    assign_grade,
    build_actionable_recommendations,
    build_listening_evidence_summary,
    classify_relative_to_source,
    compare_pair,
    display_grade,
    display_total_score,
    ensure_canonical_sample_uids,
    find_closest_comparable_peer,
    format_disambiguated_sample_labels,
    generate_plain_summary,
    get_result_content_type,
    get_result_eval_coverage,
    get_sample_uid,
    is_result_rank_eligible,
    recompute_all,
    sort_results_for_display,
)
from .battle_card import render_comparison_card_pixmap
from .debug_charts import SpectrogramCompareWidget, TimelineChartWidget
from .eval_stage import FluidWaveProgressBar, LiveEvalStageWidget
from .session import DEFAULT_SINGING_WEIGHTS, DEFAULT_WEIGHTS, WEIGHT_PRESET_MAP
from .shell import AcousticScoreSeal, make_engine_logo_icon, make_studio_icon
from .styles import get_current_theme, get_theme_tokens
from .widgets import (
    GOOGLE_PALETTE,
    CollapsibleSection,
    HoverGuideButton,
    MultiAudioDropList,
    RadarChartWidget,
    SingleAudioDropCard,
    make_rank_badge_icon,
)
from .workers import EvalWorker


def _fmt(v, digits: int = 3) -> str:
    if v is None:
        return "-"
    if isinstance(v, float):
        return f"{v:.{digits}f}"
    return str(v)


def _apply_header_tooltips(table: QTableWidget) -> None:
    for c in range(table.columnCount()):
        hi = table.horizontalHeaderItem(c)
        if hi and hi.text() in METRIC_TOOLTIPS:
            hi.setToolTip(METRIC_TOOLTIPS[hi.text()])


class CompareTab(QWidget):
    play_requested = Signal(str, str)
    seek_play_requested = Signal(str, str, float)
    switch_sample_requested = Signal(str, str)
    loop_range_changed = Signal(object)
    results_updated = Signal(list)
    history_saved = Signal()
    weights_saved = Signal(dict)
    weights_changed = Signal(dict, str)
    engines_changed = Signal(dict)
    open_blind_requested = Signal(bool)
    open_blind_pair_requested = Signal(object)

    def __init__(self, cfg: dict, parent=None) -> None:
        super().__init__(parent)
        self.setProperty("pageRoot", True)
        self.cfg = cfg
        self.results: List[SampleEvalResult] = []
        self.worker: Optional[EvalWorker] = None
        self._last_ref_text: Optional[str] = None
        self._last_source_path: Optional[str] = None
        self._updating_sliders = False
        self._sidebar_collapsed = False
        self._syncing_selection = False
        self._rank_display_rows: List[SampleEvalResult] = []
        self._weight_source: str = self._infer_initial_weight_source(self.cfg.get("weights", {}))
        self._speech_weights: Dict[str, float] = self._normalize_weight_dict(
            self.cfg.get("weights") or DEFAULT_WEIGHTS
        )
        self._singing_weights: Dict[str, float] = self._normalize_weight_dict(
            self.cfg.get("singing_weights") or DEFAULT_SINGING_WEIGHTS
        )
        self._singing_weight_source: str = (
            "saved"
            if any(abs(self._singing_weights.get(k, v) - v) > 1e-3 for k, v in DEFAULT_SINGING_WEIGHTS.items())
            else "preset:singing"
        )
        self._editing_weight_domain: str = "speech"
        self._pending_run_snapshot: Optional[dict] = None
        self._last_run_cfg: Optional[dict] = None
        self._current_is_retest_result: bool = False
        self._active_evidence: Optional[dict] = None
        self._active_evidence_target: Optional[SampleEvalResult] = None
        self._uid_to_result: Dict[str, SampleEvalResult] = {}

        self._build_ui()
        self._set_mode(1)
        self._sync_run_button_label()

    @staticmethod
    def _normalize_weight_dict(weights: dict) -> Dict[str, float]:
        keys = ("naturalness", "acoustic", "intelligibility", "stability")
        raw = {k: max(0.0, float(weights.get(k, 0.25))) for k in keys}
        tot = sum(raw.values())
        if tot <= 0:
            return {k: 0.25 for k in keys}
        return {k: round(v / tot, 4) for k, v in raw.items()}

    @staticmethod
    def _infer_initial_weight_source(weights: dict) -> str:
        for k, v in DEFAULT_WEIGHTS.items():
            if abs(float(weights.get(k, v)) - v) > 1e-3:
                return "saved"
        return "default"

    def _build_ui(self) -> None:
        root = QHBoxLayout(self)
        root.setContentsMargins(0, 0, 0, 0)
        root.setSpacing(0)

        splitter = QSplitter(Qt.Horizontal)
        splitter.setHandleWidth(1)
        root.addWidget(splitter)
        self._splitter = splitter

        # ================= LEFT SIDEBAR (Scrollable Controls + Permanent Sticky Footer) =================
        sidebar = QFrame()
        sidebar.setObjectName("Sidebar")
        sidebar.setMinimumWidth(336)
        sidebar.setMaximumWidth(392)
        self._sidebar = sidebar
        side_root = QVBoxLayout(sidebar)
        side_root.setContentsMargins(0, 0, 0, 0)
        side_root.setSpacing(0)

        left_scroll = QScrollArea()
        left_scroll.setWidgetResizable(True)
        left_scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self._left_scroll = left_scroll

        ctrl_box = QWidget()
        ctrl_box.setObjectName("SidebarInner")
        ctrl_lay = QVBoxLayout(ctrl_box)
        ctrl_lay.setContentsMargins(10, 12, 10, 10)
        ctrl_lay.setSpacing(8)

        # 1. Material 3 Segmented Pill Mode Toggle
        seg_wrap = QFrame()
        seg_wrap.setObjectName("SegmentedWrap")
        seg_wrap.setFixedHeight(34)
        seg_lay = QHBoxLayout(seg_wrap)
        seg_lay.setContentsMargins(3, 3, 3, 3)
        seg_lay.setSpacing(2)

        self.btn_mode1 = QPushButton(tr("cmp.mode1"))
        self.btn_mode1.setObjectName("ModeBtn")
        self.btn_mode1.setFixedHeight(28)
        self.btn_mode1.setMinimumWidth(0)
        self.btn_mode1.setStyleSheet("padding: 2px 6px;")
        self.btn_mode1.setCheckable(True)
        self.btn_mode2 = QPushButton(tr("cmp.mode2"))
        self.btn_mode2.setObjectName("ModeBtn")
        self.btn_mode2.setFixedHeight(28)
        self.btn_mode2.setMinimumWidth(0)
        self.btn_mode2.setStyleSheet("padding: 2px 6px;")
        self.btn_mode2.setCheckable(True)
        self.mode_group = QButtonGroup(self)
        self.mode_group.addButton(self.btn_mode1, 1)
        self.mode_group.addButton(self.btn_mode2, 2)
        self.btn_mode1.clicked.connect(lambda: self._set_mode(1))
        self.btn_mode2.clicked.connect(lambda: self._set_mode(2))
        seg_lay.addWidget(self.btn_mode1, 1)
        seg_lay.addWidget(self.btn_mode2, 1)
        ctrl_lay.addWidget(seg_wrap)

        # 1b. Compact Language Profile & Eval Domain (Speech vs Singing) Selectors
        lang_row = QHBoxLayout()
        lang_row.setSpacing(6)
        lbl_lang = QLabel(tr("cmp.lang_label"))
        lbl_lang.setObjectName("SectionTitle")
        self._lbl_lang = lbl_lang
        self.cmb_lang = QComboBox()
        self.cmb_lang.setSizeAdjustPolicy(QComboBox.AdjustToMinimumContentsLengthWithIcon)
        self.cmb_lang.setMinimumContentsLength(4)
        for code, label, tip in LANGUAGE_PROFILES:
            loc_label = tr(f"lang.{code}") if tr(f"lang.{code}") != f"lang.{code}" else label
            self.cmb_lang.addItem(loc_label, code)
            self.cmb_lang.setItemData(self.cmb_lang.count() - 1, tip, Qt.ToolTipRole)
        init_lang = resolve_speech_language(str(self.cfg.get("runtime", {}).get("language", "auto")))
        for i in range(self.cmb_lang.count()):
            if self.cmb_lang.itemData(i) == init_lang:
                self.cmb_lang.setCurrentIndex(i)
                break
        self.cmb_lang.currentIndexChanged.connect(self._on_language_changed)

        self.cmb_content_type = QComboBox()
        self.cmb_content_type.setSizeAdjustPolicy(QComboBox.AdjustToMinimumContentsLengthWithIcon)
        self.cmb_content_type.setMinimumContentsLength(4)
        self.cmb_content_type.addItem(tr("cmp.content_speech"), "speech")
        self.cmb_content_type.addItem(tr("cmp.content_singing"), "singing")
        init_ctype = str(self.cfg.get("runtime", {}).get("content_type", "speech")).lower()
        for i in range(self.cmb_content_type.count()):
            if self.cmb_content_type.itemData(i) == init_ctype:
                self.cmb_content_type.setCurrentIndex(i)
                break
        self.cmb_content_type.setToolTip(tr("cmp.content_tip"))
        self.cmb_content_type.currentIndexChanged.connect(self._on_content_type_changed)

        lang_row.addWidget(lbl_lang)
        lang_row.addWidget(self.cmb_lang, 1)
        lang_row.addWidget(self.cmb_content_type, 1)
        ctrl_lay.addLayout(lang_row)

        # 2. Compact Source Audio Drop Slot (Mode 1 only)
        self.source_card = SingleAudioDropCard()
        self.source_card.play_requested.connect(self.play_requested.emit)
        ctrl_lay.addWidget(self.source_card)

        # 3. Multi Audio Drop List (content-fitted table height + stretch below)
        self.vc_list = MultiAudioDropList()
        self.vc_list.set_default_content_type(init_ctype)
        self.vc_list.play_requested.connect(self.play_requested.emit)
        self.vc_list.sample_selected.connect(self._on_sidebar_sample_selected)
        self.vc_list.changed.connect(self._sync_blind_bridge_card)
        self.vc_list.changed.connect(self._sync_run_button_label)
        ctrl_lay.addWidget(self.vc_list, 0)

        # 4. Collapsible Drawer: Optional Target Reference Voice (Mode 1 & Mode 2)
        self.sec_target_ref = CollapsibleSection(tr("cmp.sec_target_ref"), expanded=False)
        self.target_card = SingleAudioDropCard(
            title_key="drop.target_ref_title",
            hint_key="drop.target_ref_hint",
            card_object_name="TargetRefCard",
            browse_title=tr("drop.target_ref_browse"),
            play_prefix=tr("drop.target_ref_play_prefix"),
            loaded_color="#1E6F50",
        )
        self.target_card.play_requested.connect(self.play_requested.emit)
        self.target_card.changed.connect(self._sync_target_ref_header)
        self.sec_target_ref.body_layout.addWidget(self.target_card)
        ctrl_lay.addWidget(self.sec_target_ref)

        # 5. Collapsible Drawer: Optional Reference Text & Hotwords
        self.sec_text = CollapsibleSection(tr("cmp.sec_text"), expanded=False)
        self.txt_ref = QTextEdit()
        self.txt_ref.setPlaceholderText(
            tr("cmp.ref_zh") if init_lang == "zh" else (tr("cmp.ref_en") if init_lang == "en" else tr("cmp.ref_other"))
        )
        self.txt_ref.setFixedHeight(58)
        self.inp_hotwords = QLineEdit()
        self.inp_hotwords.setPlaceholderText(tr("cmp.hotwords_ph"))
        self.sec_text.body_layout.addWidget(self.txt_ref)
        self.sec_text.body_layout.addWidget(self.inp_hotwords)
        ctrl_lay.addWidget(self.sec_text)

        # 5. Compact Collapsible Drawer: Presets + Categorized 18-Engine Picker Dialog + VoIP/Whisper
        plugins = get_all_plugins()
        self.sec_engines = CollapsibleSection(tr("cmp.sec_engines", checked=0, total=len(plugins)), expanded=False)

        preset_grid = QGridLayout()
        preset_grid.setSpacing(6)
        btn_all = QPushButton(tr("cmp.preset_rec14"))
        btn_all.setObjectName("MiniBtn")
        btn_all.clicked.connect(lambda: self._select_preset("all"))
        btn_flagship = QPushButton(tr("cmp.preset_flg15"))
        btn_flagship.setObjectName("TonalBtn")
        btn_flagship.clicked.connect(lambda: self._select_preset("flagship"))
        btn_fast = QPushButton(tr("cmp.preset_fast5"))
        btn_fast.setObjectName("MiniBtn")
        btn_fast.clicked.connect(lambda: self._select_preset("fast"))
        btn_std = QPushButton(tr("cmp.preset_std8"))
        btn_std.setObjectName("MiniBtn")
        btn_std.clicked.connect(lambda: self._select_preset("standard"))
        preset_grid.addWidget(btn_all, 0, 0)
        preset_grid.addWidget(btn_flagship, 0, 1)
        preset_grid.addWidget(btn_fast, 1, 0)
        preset_grid.addWidget(btn_std, 1, 1)
        preset_grid.setColumnStretch(0, 1)
        preset_grid.setColumnStretch(1, 1)
        self.sec_engines.body_layout.addLayout(preset_grid)

        self.btn_config_engines = QPushButton(tr("cmp.btn_config_engines", n=len(plugins), checked=0))
        self.btn_config_engines.setObjectName("TonalBtn")
        self.btn_config_engines.setFixedHeight(32)
        self.btn_config_engines.clicked.connect(self._open_engine_picker_dialog)
        self.sec_engines.body_layout.addWidget(self.btn_config_engines)

        # Build Categorized EnginePickerDialog holding live QCheckBox references
        self.engine_picker_dlg = QDialog(self)
        self.engine_picker_dlg.setWindowTitle(tr("cmp.eng_dlg_title"))
        self.engine_picker_dlg.resize(760, 560)
        dlg_root = QVBoxLayout(self.engine_picker_dlg)
        dlg_root.setContentsMargins(16, 14, 16, 14)
        dlg_root.setSpacing(10)

        lbl_eng_hint = QLabel(tr("cmp.eng_dlg_hint"))
        lbl_eng_hint.setObjectName("SubHint")
        lbl_eng_hint.setWordWrap(True)
        dlg_root.addWidget(lbl_eng_hint)

        dlg_scroll = QScrollArea()
        dlg_scroll.setWidgetResizable(True)
        dlg_scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        dlg_inner = QWidget()
        dlg_lay = QVBoxLayout(dlg_inner)
        dlg_lay.setContentsMargins(2, 2, 6, 2)
        dlg_lay.setSpacing(10)

        self.engine_checks: Dict[str, QCheckBox] = {}
        self._engine_base_names: Dict[str, str] = {}
        init_defaults = get_default_engines_for_language(init_lang, preset="all", content_type=init_ctype)

        # Group active (Core Elite + Specialty) plugins by dimension; collapse superseded legacy engines neatly
        cat_buckets: Dict[str, list] = {
            "naturalness": [],
            "acoustic": [],
            "intelligibility": [],
            "stability": [],
            "singing": [],
            "legacy": [],
        }
        for plugin in plugins:
            s = plugin.spec
            if s.key in LEGACY_ENGINE_KEYS:
                cat = "legacy"
            elif s.presets == ("singing",):
                cat = "singing"
            elif s.score_columns:
                cat = s.score_columns[0].group
            else:
                cat = "stability"
            cat_buckets.setdefault(cat, []).append(plugin)

        for cat_key, hdr_i18n in (
            ("naturalness", "cmp.eng_cat_nat"),
            ("acoustic", "cmp.eng_cat_aco"),
            ("intelligibility", "cmp.eng_cat_intg"),
            ("stability", "cmp.eng_cat_stab"),
            ("singing", "cmp.eng_cat_sing"),
        ):
            plist = cat_buckets.get(cat_key) or []
            if not plist:
                continue
            card = QFrame()
            card.setObjectName("SubtleCard")
            cl = QVBoxLayout(card)
            cl.setContentsMargins(12, 10, 12, 10)
            cl.setSpacing(6)
            lbl_cat = QLabel(tr(hdr_i18n))
            lbl_cat.setObjectName("SectionTitle")
            cl.addWidget(lbl_cat)
            cgrid = QGridLayout()
            cgrid.setSpacing(6)
            for idx_p, plugin in enumerate(plist):
                s = plugin.spec
                e_name, e_badge, e_src = tr_engine_meta(s.key, s.name, s.language_badge, s.desc)
                self._engine_base_names[s.key] = e_name
                cb = QCheckBox(f"{e_name}  [{e_badge}]")
                cb.setIconSize(QSize(18, 18))
                cb.setIcon(make_engine_logo_icon(s.key, size=18))
                cb.setToolTip(f"[{e_badge}] {e_src}\nRepo: {s.upstream_repo}")
                cb.setChecked(bool(init_defaults.get(s.key, s.default_enabled)))
                cb.stateChanged.connect(self._sync_engine_count_label)
                self.engine_checks[s.key] = cb
                cgrid.addWidget(cb, idx_p // 2, idx_p % 2)
            cgrid.setColumnStretch(0, 1)
            cgrid.setColumnStretch(1, 1)
            cl.addLayout(cgrid)
            dlg_lay.addWidget(card)

        leg_list = cat_buckets.get("legacy") or []
        if leg_list:
            self.sec_legacy_engines = CollapsibleSection(
                tr("cmp.eng_cat_legacy", n=len(leg_list)),
                expanded=False,
            )
            lgrid = QGridLayout()
            lgrid.setSpacing(6)
            for idx_p, plugin in enumerate(leg_list):
                s = plugin.spec
                e_name, e_badge, e_src = tr_engine_meta(s.key, s.name, s.language_badge, s.desc)
                self._engine_base_names[s.key] = e_name
                cb = QCheckBox(f"{e_name}  [{e_badge}]" if s.key not in {"asr", "whisper"} else e_name)
                cb.setIconSize(QSize(18, 18))
                cb.setIcon(make_engine_logo_icon(s.key, size=18))
                cb.setToolTip(f"[{e_badge}] {e_src}\nRepo: {s.upstream_repo}")
                cb.setChecked(bool(init_defaults.get(s.key, False)))
                cb.stateChanged.connect(self._sync_engine_count_label)
                self.engine_checks[s.key] = cb
                lgrid.addWidget(cb, idx_p // 2, idx_p % 2)
            lgrid.setColumnStretch(0, 1)
            lgrid.setColumnStretch(1, 1)
            self.sec_legacy_engines.body_layout.addLayout(lgrid)
            dlg_lay.addWidget(self.sec_legacy_engines)
        dlg_lay.addStretch(1)
        dlg_scroll.setWidget(dlg_inner)
        dlg_root.addWidget(dlg_scroll, 1)

        dlg_foot = QHBoxLayout()
        lbl_vj_m = QLabel(tr("cmp.vj_mode_label"))
        lbl_vj_m.setObjectName("SubHint")
        lbl_vj_m.setStyleSheet("font-size:11.5px;")
        self.cmb_vj_mode = QComboBox()
        self.cmb_vj_mode.setSizeAdjustPolicy(QComboBox.AdjustToContents)
        self.cmb_vj_mode.setMinimumWidth(240)
        self.cmb_vj_mode.addItem(tr("cmp.vj_mode_win6s"), "win6s")
        self.cmb_vj_mode.addItem(tr("cmp.vj_mode_full"), "full")
        cur_vjm = str(self.cfg.get("runtime", {}).get("voicejudge_mode", "win6s")).strip().lower()
        for vji in range(self.cmb_vj_mode.count()):
            if self.cmb_vj_mode.itemData(vji) == cur_vjm:
                self.cmb_vj_mode.setCurrentIndex(vji)
                break
        self.cmb_vj_mode.currentIndexChanged.connect(self._on_vj_mode_changed)
        dlg_foot.addWidget(lbl_vj_m)
        dlg_foot.addWidget(self.cmb_vj_mode)
        dlg_foot.addStretch(1)
        btn_dlg_ok = QPushButton(tr("btn.close"))
        btn_dlg_ok.setObjectName("PrimaryBtn")
        btn_dlg_ok.clicked.connect(self.engine_picker_dlg.accept)
        dlg_foot.addWidget(btn_dlg_ok)
        dlg_root.addLayout(dlg_foot)

        self._sync_asr_routing_ui()
        self._sync_engine_count_label()

        # Compact Whisper Tier + VoIP Link Sim inside collapsible Engines drawer (0 sidebar width bloat)
        self._whisper_tier_host = QWidget()
        tier_row = QHBoxLayout(self._whisper_tier_host)
        tier_row.setContentsMargins(0, 0, 0, 0)
        tier_row.setSpacing(6)
        lbl_wt = QLabel(tr("cmp.whisper_tier_lbl"))
        lbl_wt.setObjectName("SubHint")
        lbl_wt.setStyleSheet("font-size:11.5px;")
        self.cmb_whisper_tier = QComboBox()
        self.cmb_whisper_tier.setSizeAdjustPolicy(QComboBox.AdjustToMinimumContentsLengthWithIcon)
        self.cmb_whisper_tier.setMinimumContentsLength(6)
        self.cmb_whisper_tier.addItem(tr("cmp.whisper_small"), "small")
        self.cmb_whisper_tier.addItem(tr("cmp.whisper_turbo"), "large-v3-turbo")
        cur_wt = str(self.cfg.get("runtime", {}).get("whisper_model", "small")).strip().lower()
        for wi in range(self.cmb_whisper_tier.count()):
            if self.cmb_whisper_tier.itemData(wi) == cur_wt:
                self.cmb_whisper_tier.setCurrentIndex(wi)
                break
        tier_row.addWidget(lbl_wt)
        tier_row.addWidget(self.cmb_whisper_tier, 1)
        self.sec_engines.body_layout.addWidget(self._whisper_tier_host)
        cb_wh0 = self.engine_checks.get("whisper")
        self._whisper_tier_host.setVisible(bool(cb_wh0 and cb_wh0.isChecked() and cb_wh0.isEnabled()))

        voip_row = QHBoxLayout()
        voip_row.setSpacing(6)
        lbl_vp = QLabel(tr("cmp.voip_lbl"))
        lbl_vp.setObjectName("SubHint")
        lbl_vp.setStyleSheet("font-size:11.5px;")
        self.cmb_voip_profile = QComboBox()
        self.cmb_voip_profile.setSizeAdjustPolicy(QComboBox.AdjustToMinimumContentsLengthWithIcon)
        self.cmb_voip_profile.setMinimumContentsLength(6)
        for v_code, v_key in (
            ("none", "cmp.voip_none"),
            ("discord_32k", "cmp.voip_discord32"),
            ("discord_32k_loss5", "cmp.voip_discord32_loss5"),
            ("discord_64k", "cmp.voip_discord64"),
            ("game_voip_24k", "cmp.voip_game24"),
            ("game_voip_24k_loss10", "cmp.voip_game24_loss10"),
            ("tiktok_live_48k", "cmp.voip_live48"),
        ):
            self.cmb_voip_profile.addItem(tr(v_key), v_code)
        cur_vp = str(self.cfg.get("runtime", {}).get("voip_profile", "none")).strip().lower()
        for vi in range(self.cmb_voip_profile.count()):
            if self.cmb_voip_profile.itemData(vi) == cur_vp:
                self.cmb_voip_profile.setCurrentIndex(vi)
                break
        voip_row.addWidget(lbl_vp)
        voip_row.addWidget(self.cmb_voip_profile, 1)
        self.sec_engines.body_layout.addLayout(voip_row)

        ctrl_lay.addWidget(self.sec_engines)
        ctrl_lay.addStretch(1)

        left_scroll.setWidget(ctrl_box)
        side_root.addWidget(left_scroll, 1)

        # Permanent Sticky Footer (ALWAYS visible even on 720p screens!)
        footer = QFrame()
        footer.setObjectName("SidebarFooter")
        fl = QVBoxLayout(footer)
        fl.setContentsMargins(14, 10, 14, 12)
        fl.setSpacing(8)

        self.progress = FluidWaveProgressBar(height=12, show_eq=True)
        self.progress.setRange(0, 100)
        self.progress.setValue(0)
        self.lbl_status = QLabel(tr("cmp.status_ready"))
        self.lbl_status.setObjectName("SubHint")
        self.lbl_status.setWordWrap(True)

        act_row = QHBoxLayout()
        act_row.setSpacing(8)
        self.btn_run = QPushButton(tr("cmp.btn_run"))
        self.btn_run.setObjectName("PrimaryBtn")
        self.btn_run.setFixedHeight(38)
        self.btn_run.clicked.connect(self.start_eval)
        self.btn_cancel = QPushButton(tr("cmp.btn_stop"))
        self.btn_cancel.setObjectName("DangerBtn")
        self.btn_cancel.setFixedSize(64, 38)
        self.btn_cancel.setEnabled(False)
        self.btn_cancel.clicked.connect(self.cancel_eval)
        act_row.addWidget(self.btn_run, 1)
        act_row.addWidget(self.btn_cancel)

        fl.addWidget(self.progress)
        fl.addWidget(self.lbl_status)
        fl.addLayout(act_row)
        side_root.addWidget(footer)

        splitter.addWidget(sidebar)

        # ================= RIGHT WHITE WORKSPACE CANVAS =================
        right_box = QWidget()
        right_lay = QVBoxLayout(right_box)
        right_lay.setContentsMargins(0, 0, 0, 0)
        right_lay.setSpacing(0)

        # Precision Studio Hero Summary Header + Compact Single-Row Action Bar
        kpi_bar = QFrame()
        kpi_bar.setObjectName("HeroKpiCard")
        self._kpi_bar = kpi_bar
        kl = QHBoxLayout(kpi_bar)
        kl.setContentsMargins(14, 3, 14, 3)
        kl.setSpacing(10)

        self.hero_seal = AcousticScoreSeal(size=40)
        self.hero_seal.setVisible(False)
        kl.addWidget(self.hero_seal, 0, Qt.AlignVCenter)

        self.lbl_hero_score = QLabel("")
        self.lbl_hero_score.setObjectName("HeroMonoScore")
        self.lbl_hero_score.setAlignment(Qt.AlignLeft | Qt.AlignVCenter)
        self.lbl_hero_score.setSizePolicy(QSizePolicy.Fixed, QSizePolicy.Fixed)
        self.lbl_hero_score.setVisible(False)
        kl.addWidget(self.lbl_hero_score, 0, Qt.AlignVCenter)

        kpi_left = QVBoxLayout()
        kpi_left.setSpacing(2)
        self.lbl_headline = QLabel(tr("cmp.kpi_idle_title"))
        self.lbl_headline.setObjectName("KpiTitle")
        self.lbl_headline.setWordWrap(True)
        self.lbl_headline.setSizePolicy(QSizePolicy.Ignored, QSizePolicy.Preferred)
        self.lbl_bullets = QLabel(tr("cmp.kpi_idle_sub"))
        self.lbl_bullets.setObjectName("SubHint")
        self.lbl_bullets.setWordWrap(True)
        self.lbl_bullets.setSizePolicy(QSizePolicy.Ignored, QSizePolicy.Preferred)
        self.lbl_fairness_banner = QLabel("")
        self.lbl_fairness_banner.setWordWrap(True)
        self.lbl_fairness_banner.setSizePolicy(QSizePolicy.Ignored, QSizePolicy.Preferred)
        self.lbl_fairness_banner.setVisible(False)
        kpi_left.addWidget(self.lbl_headline)
        kpi_left.addWidget(self.lbl_bullets)
        kpi_left.addWidget(self.lbl_fairness_banner)

        kpi_actions = QGridLayout()
        kpi_actions.setHorizontalSpacing(5)
        kpi_actions.setVerticalSpacing(4)
        self.btn_global_sidebar = QPushButton(tr("cmp.sidebar_collapse"))
        self.btn_global_sidebar.setObjectName("MiniBtn")
        self.btn_global_sidebar.setFixedHeight(26)
        self.btn_global_sidebar.setStyleSheet("padding: 2px 8px; font-size: 11.5px;")
        self.btn_global_sidebar.clicked.connect(self.toggle_sidebar)

        self.btn_copy_ai = QPushButton(tr("cmp.btn_copy_ai"))
        self.btn_copy_ai.setObjectName("TonalBtn")
        self.btn_copy_ai.setFixedHeight(26)
        self.btn_copy_ai.setStyleSheet("padding: 2px 8px; font-size: 11.5px;")
        self.btn_copy_ai.setEnabled(False)
        self.btn_copy_ai.clicked.connect(self.copy_ai_debug_log)

        self.btn_export = QPushButton(tr("cmp.btn_export"))
        self.btn_export.setObjectName("MiniBtn")
        self.btn_export.setFixedHeight(26)
        self.btn_export.setStyleSheet("padding: 2px 8px; font-size: 11.5px;")
        self.btn_export.setEnabled(False)
        self.btn_export.clicked.connect(self.export_current)

        self.btn_open_dir = QPushButton(tr("cmp.btn_open_dir"))
        self.btn_open_dir.setObjectName("MiniBtn")
        self.btn_open_dir.setFixedHeight(26)
        self.btn_open_dir.setStyleSheet("padding: 2px 8px; font-size: 11.5px;")
        self.btn_open_dir.clicked.connect(self._open_results_dir)

        kpi_actions.addWidget(self.btn_global_sidebar, 0, 0)
        kpi_actions.addWidget(self.btn_copy_ai, 0, 1)
        kpi_actions.addWidget(self.btn_export, 1, 0)
        kpi_actions.addWidget(self.btn_open_dir, 1, 1)

        self.btn_back_to_stage = QPushButton(tr("stage.btn_back_live"))
        self.btn_back_to_stage.setObjectName("WeightPillDefault")
        self.btn_back_to_stage.setFixedHeight(28)
        self.btn_back_to_stage.setCursor(Qt.PointingHandCursor)
        self.btn_back_to_stage.setVisible(False)
        self.btn_back_to_stage.clicked.connect(self._on_return_to_stage)

        kl.addLayout(kpi_left, 1)
        kl.addWidget(self.btn_back_to_stage)
        kl.addLayout(kpi_actions)
        right_lay.addWidget(kpi_bar)

        # Right Canvas Stack: Page 0 = Normal Results Sub-Tabs, Page 1 = Live Eval Stage Console
        self.right_stack = QStackedWidget()
        self._eval_running = False

        # Clean Google Underline Sub-Tabs
        self.res_tabs = QTabWidget()
        self.res_tabs.setObjectName("SubTabs")
        self.res_tabs.setUsesScrollButtons(True)
        self._spec_rendered = False
        self.res_tabs.currentChanged.connect(self._on_res_tab_changed)
        self.right_stack.addWidget(self.res_tabs)

        self.eval_stage = LiveEvalStageWidget()
        self.eval_stage.peek_results_requested.connect(self._on_peek_results_from_stage)
        self.right_stack.addWidget(self.eval_stage)
        self.right_stack.currentChanged.connect(lambda idx: self._kpi_bar.setVisible(idx == 0))
        self.right_stack.setCurrentIndex(0)
        right_lay.addWidget(self.right_stack, 1)

        # --- Sub-tab 1: Empty Stage Card (Idle) <-> Resizable Vertical Splitter (Results) ---
        tab_ov = QWidget()
        ov_root = QVBoxLayout(tab_ov)
        ov_root.setContentsMargins(14, 2, 14, 2)
        ov_root.setSpacing(4)

        self._rank_expanded = False
        self._saved_ov_splitter_sizes: Optional[List[int]] = None
        self._last_radar_highlight: Optional[str] = None

        self.ov_state_stack = QStackedWidget()
        self.empty_stage = QFrame()
        self.empty_stage.setObjectName("EmptyStageCard")
        es_lay = QVBoxLayout(self.empty_stage)
        es_lay.setContentsMargins(32, 36, 32, 36)
        es_lay.setSpacing(12)
        es_lay.addStretch(1)
        es_icon = QLabel()
        es_icon.setAlignment(Qt.AlignCenter)
        self._es_icon = es_icon
        es_title = QLabel(tr("cmp.empty_stage_title"))
        es_title.setAlignment(Qt.AlignCenter)
        es_title.setStyleSheet("font-size: 17px; font-weight: 700;")
        self._es_title = es_title
        es_sub = QLabel(tr("cmp.empty_stage_sub"))
        es_sub.setAlignment(Qt.AlignCenter)
        es_sub.setObjectName("SubHint")
        es_sub.setWordWrap(True)
        es_sub.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Preferred)
        btn_es_add = QPushButton(tr("cmp.empty_stage_btn"))
        btn_es_add.setObjectName("PrimaryBtn")
        btn_es_add.setFixedHeight(36)
        btn_es_add.clicked.connect(self.vc_list._browse)
        es_btn_row = QHBoxLayout()
        es_btn_row.addStretch(1)
        es_btn_row.addWidget(btn_es_add)
        es_btn_row.addStretch(1)
        es_lay.addWidget(es_icon)
        es_lay.addWidget(es_title)
        es_lay.addWidget(es_sub)
        es_lay.addSpacing(4)
        es_lay.addLayout(es_btn_row)
        es_lay.addStretch(1)
        self.ov_state_stack.addWidget(self.empty_stage)

        # Persistent listener-first Evidence Banner ABOVE ov_splitter (stays visible even when rank table is expanded!)
        self.ov_results_wrap = QWidget()
        ovr_lay = QVBoxLayout(self.ov_results_wrap)
        ovr_lay.setContentsMargins(0, 0, 0, 0)
        ovr_lay.setSpacing(6)

        self.evidence_banner_card = QFrame()
        self.evidence_banner_card.setObjectName("Card")
        self.evidence_banner_card.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Maximum)
        ev_lay = QVBoxLayout(self.evidence_banner_card)
        ev_lay.setContentsMargins(10, 5, 10, 5)
        ev_lay.setSpacing(3)

        ev_top = QHBoxLayout()
        ev_top.setSpacing(6)
        self.lbl_ev_sample = QLabel("")
        self.lbl_ev_sample.setObjectName("SectionTitle")
        self.lbl_ev_sample.setWordWrap(False)
        self.lbl_ev_sample.setSizePolicy(QSizePolicy.Fixed, QSizePolicy.Fixed)
        self.lbl_ev_sample.setStyleSheet("font-size: 12px; font-weight: 700; padding: 1px 6px;")

        self.lbl_ev_verdict = QLabel("")
        self.lbl_ev_verdict.setWordWrap(False)
        self.lbl_ev_verdict.setSizePolicy(QSizePolicy.Ignored, QSizePolicy.Fixed)
        self.lbl_ev_verdict.setMinimumHeight(20)
        self.lbl_ev_verdict.setStyleSheet("font-size: 12.5px; font-weight: 600;")

        self.lbl_ev_chip_vc = QLabel("")
        self.lbl_ev_chip_vc.setFixedHeight(20)
        self.lbl_ev_chip_src = QLabel("")
        self.lbl_ev_chip_src.setFixedHeight(20)
        self.lbl_ev_chip_unk = QLabel("")
        self.lbl_ev_chip_unk.setFixedHeight(20)

        ev_top.addWidget(self.lbl_ev_sample)
        ev_top.addWidget(self.lbl_ev_verdict, 1)
        ev_top.addWidget(self.lbl_ev_chip_vc)
        ev_top.addWidget(self.lbl_ev_chip_src)
        ev_top.addWidget(self.lbl_ev_chip_unk)
        ev_lay.addLayout(ev_top)

        ev_bot = QHBoxLayout()
        ev_bot.setSpacing(6)
        self.lbl_ev_seg = QLabel("")
        self.lbl_ev_seg.setObjectName("SubHint")
        self.lbl_ev_seg.setWordWrap(False)
        self.lbl_ev_seg.setSizePolicy(QSizePolicy.Ignored, QSizePolicy.Fixed)
        self.lbl_ev_seg.setMinimumHeight(20)
        self.lbl_ev_seg.setStyleSheet("font-size: 11px;")

        self.btn_replay_segment = QPushButton(tr("cmp.ev_btn_replay_full"))
        self.btn_replay_segment.setObjectName("TonalBtn")
        self.btn_replay_segment.setFixedHeight(23)
        self.btn_replay_segment.setStyleSheet("padding: 1px 10px; font-size: 11.5px;")
        self.btn_replay_segment.setEnabled(False)
        self.btn_replay_segment.clicked.connect(self._replay_evidence_segment)

        self.btn_ev_jump_tl = QPushButton(tr("cmp.insights_jump_tl"))
        self.btn_ev_jump_tl.setObjectName("MiniBtn")
        self.btn_ev_jump_tl.setFixedHeight(23)
        self.btn_ev_jump_tl.setStyleSheet("padding: 1px 9px; font-size: 11.5px;")
        self.btn_ev_jump_tl.setEnabled(False)
        self.btn_ev_jump_tl.clicked.connect(self._jump_to_timeline_for_insight)

        self.btn_retest_clip = QPushButton(tr("cmp.ev_btn_retest"))
        self.btn_retest_clip.setObjectName("MiniBtn")
        self.btn_retest_clip.setFixedHeight(23)
        self.btn_retest_clip.setStyleSheet("padding: 1px 9px; font-size: 11.5px;")
        self.btn_retest_clip.setEnabled(False)
        self.btn_retest_clip.clicked.connect(self._retest_selected_clip)

        self.btn_open_blind_pair = QPushButton(tr("cmp.ev_btn_blind_pair"))
        self.btn_open_blind_pair.setObjectName("PrimaryBtn")
        self.btn_open_blind_pair.setFixedHeight(23)
        self.btn_open_blind_pair.setStyleSheet("min-height: 0px; padding: 1px 10px; font-size: 11.5px;")
        self.btn_open_blind_pair.setVisible(False)
        self.btn_open_blind_pair.clicked.connect(self._open_blind_for_close_pair)

        ev_bot.addWidget(self.lbl_ev_seg, 1)
        ev_bot.addWidget(self.btn_replay_segment)
        ev_bot.addWidget(self.btn_ev_jump_tl)
        ev_bot.addWidget(self.btn_retest_clip)
        ev_bot.addWidget(self.btn_open_blind_pair)
        ev_lay.addLayout(ev_bot)

        self.lbl_retest_notice = QLabel("")
        self.lbl_retest_notice.setWordWrap(False)
        self.lbl_retest_notice.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Fixed)
        self.lbl_retest_notice.setFixedHeight(22)
        self.lbl_retest_notice.setVisible(False)
        ev_lay.addWidget(self.lbl_retest_notice)

        ovr_lay.addWidget(self.evidence_banner_card)

        self.ov_splitter = QSplitter(Qt.Vertical)
        self.ov_splitter.setObjectName("OvSplitter")
        self.ov_splitter.setChildrenCollapsible(False)
        self.ov_splitter.setHandleWidth(5)

        self.ov_top_wrap = QFrame()
        self.ov_top_wrap.setObjectName("Card")
        ov_top_lay = QVBoxLayout(self.ov_top_wrap)
        ov_top_lay.setContentsMargins(0, 0, 0, 2)
        ov_top_lay.setSpacing(1)

        self.tbl_rank = QTableWidget(0, 9)
        self.tbl_rank.setProperty("frameless", True)
        self.tbl_rank.setHorizontalHeaderLabels(tr("cmp.rank_headers").split("|"))
        _apply_header_tooltips(self.tbl_rank)
        self.tbl_rank.verticalHeader().setVisible(False)
        self.tbl_rank.verticalHeader().setDefaultSectionSize(38)
        self.tbl_rank.setAlternatingRowColors(True)
        self.tbl_rank.setSelectionBehavior(QTableWidget.SelectRows)
        self.tbl_rank.setSelectionMode(QTableWidget.SingleSelection)
        self.tbl_rank.setEditTriggers(QTableWidget.NoEditTriggers)
        self.tbl_rank.setIconSize(QSize(14, 14))
        self.tbl_rank.setMinimumHeight(102)
        self.tbl_rank.setHorizontalScrollBarPolicy(Qt.ScrollBarAsNeeded)
        self.tbl_rank.setHorizontalScrollMode(QTableWidget.ScrollPerPixel)
        self._adjust_rank_table_columns()
        self.tbl_rank.itemSelectionChanged.connect(self._on_rank_row_selected)
        self.tbl_rank.cellDoubleClicked.connect(self._on_rank_row_double_clicked)

        rank_bar = QHBoxLayout()
        rank_bar.setContentsMargins(12, 1, 10, 0)
        rank_bar.setSpacing(8)

        lbl_rank_hint = QLabel(tr("cmp.rank_table_hint"))
        lbl_rank_hint.setObjectName("SubHint")
        lbl_rank_hint.setWordWrap(False)
        lbl_rank_hint.setSizePolicy(QSizePolicy.Ignored, QSizePolicy.Fixed)
        lbl_rank_hint.setMinimumHeight(20)
        lbl_rank_hint.setToolTip(tr("cmp.rank_table_hint"))
        lbl_rank_hint.setStyleSheet("font-size: 11px;")

        self.btn_expand_rank = QPushButton(tr("cmp.btn_expand_rank"))
        self.btn_expand_rank.setObjectName("MiniBtn")
        self.btn_expand_rank.setCheckable(True)
        self.btn_expand_rank.setFixedHeight(22)
        self.btn_expand_rank.clicked.connect(lambda checked: self.toggle_expand_rank(checked))

        self.btn_copy_card = QPushButton(tr("cmp.btn_copy_card"))
        self.btn_copy_card.setObjectName("TonalBtn")
        self.btn_copy_card.setFixedHeight(22)
        self.btn_copy_card.setStyleSheet("padding: 1px 10px; font-size: 11.5px;")
        self.btn_copy_card.setEnabled(False)
        self.btn_copy_card.clicked.connect(lambda: self.copy_comparison_card(save_file=True))

        rank_bar.addWidget(lbl_rank_hint, 1)
        rank_bar.addWidget(self.btn_expand_rank)
        rank_bar.addWidget(self.btn_copy_card)

        ov_top_lay.addWidget(self.tbl_rank, 1)
        ov_top_lay.addLayout(rank_bar)

        self.ov_bottom_wrap = QWidget()
        self.ov_bottom_wrap.setMinimumHeight(200)
        ov_bottom = QHBoxLayout(self.ov_bottom_wrap)
        ov_bottom.setContentsMargins(0, 2, 0, 0)
        ov_bottom.setSpacing(12)

        radar_card = QFrame()
        radar_card.setObjectName("Card")
        radar_card.setMinimumWidth(330)
        radar_card.setMaximumWidth(425)
        radar_card.setMinimumHeight(184)
        rc_lay = QVBoxLayout(radar_card)
        rc_lay.setContentsMargins(8, 8, 8, 8)
        self.radar = RadarChartWidget()
        rc_lay.addWidget(self.radar)

        self.insights_card = QFrame()
        self.insights_card.setObjectName("Card")
        self.insights_card.setMinimumHeight(184)
        ic_lay = QVBoxLayout(self.insights_card)
        ic_lay.setContentsMargins(14, 10, 14, 10)
        ic_lay.setSpacing(8)

        ic_hdr = QHBoxLayout()
        ic_hdr.setSpacing(6)
        full_ic_title = tr("cmp.insights_title")
        short_ic_title = full_ic_title.split("（")[0].split("(")[0].strip() or full_ic_title
        lbl_ic = QLabel(short_ic_title)
        lbl_ic.setObjectName("SectionTitle")
        lbl_ic.setToolTip(full_ic_title)
        lbl_ic.setWordWrap(False)
        lbl_ic.setSizePolicy(QSizePolicy.Ignored, QSizePolicy.Fixed)
        self.cmb_insight_target = QComboBox()
        self.cmb_insight_target.setMinimumWidth(115)
        self.cmb_insight_target.setMaximumWidth(165)
        self.cmb_insight_target.currentIndexChanged.connect(lambda _i: self._render_insights_for_selected())
        self.btn_jump_tl = QPushButton(tr("cmp.insights_jump_tl"))
        self.btn_jump_tl.setObjectName("TonalBtn")
        self.btn_jump_tl.setFixedHeight(28)
        self.btn_jump_tl.setStyleSheet("padding: 2px 9px; font-size: 11.5px;")
        self.btn_jump_tl.setEnabled(False)
        self.btn_jump_tl.clicked.connect(self._jump_to_timeline_for_insight)
        ic_hdr.addWidget(lbl_ic, 1)
        ic_hdr.addWidget(self.cmb_insight_target)
        ic_hdr.addWidget(self.btn_jump_tl)

        self.txt_insights = QTextBrowser()
        self.txt_insights.setStyleSheet("border: none; background: transparent;")
        self.txt_insights.setHtml("")

        ic_lay.addLayout(ic_hdr)
        ic_lay.addWidget(self.txt_insights, 1)
        ov_bottom.addWidget(radar_card, 2)
        ov_bottom.addWidget(self.insights_card, 3)

        self.ov_splitter.addWidget(self.ov_top_wrap)
        self.ov_splitter.addWidget(self.ov_bottom_wrap)
        self.ov_splitter.setStretchFactor(0, 2)
        self.ov_splitter.setStretchFactor(1, 3)
        self.ov_splitter.setSizes([182, 310])

        ovr_lay.addWidget(self.ov_splitter, 1)
        self.ov_state_stack.addWidget(self.ov_results_wrap)
        self.ov_state_stack.setCurrentIndex(0)
        ov_root.addWidget(self.ov_state_stack, 1)
        self.res_tabs.addTab(tab_ov, tr("cmp.sub_overview"))

        # --- Sub-tab 2: A/B Matrix & N-Engine Raw Scores (Scrollable on 720p so 18-engine matrix never squishes) ---
        tab_det_scroll = QScrollArea()
        tab_det_scroll.setWidgetResizable(True)
        tab_det_scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        tab_det_scroll.setFrameShape(QFrame.NoFrame)
        tab_det = QWidget()
        tab_det_scroll.setWidget(tab_det)
        det_lay = QVBoxLayout(tab_det)
        det_lay.setContentsMargins(16, 12, 16, 12)
        det_lay.setSpacing(8)

        lbl_ab = QLabel(tr("cmp.ab_title"))
        lbl_ab.setObjectName("SectionTitle")
        self.tbl_ab = QTableWidget(0, 5)
        self.tbl_ab.setHorizontalHeaderLabels(tr("cmp.ab_headers").split("|"))
        self.tbl_ab.verticalHeader().setVisible(False)
        self.tbl_ab.verticalHeader().setDefaultSectionSize(28)
        self.tbl_ab.horizontalHeader().setSectionResizeMode(QHeaderView.Stretch)
        self.tbl_ab.setFixedHeight(184)

        self._score_columns = get_score_columns()
        self._eng_matrix_vertical = True
        self._eng_filter_key = "all"

        eng_hdr_row = QHBoxLayout()
        eng_hdr_row.setSpacing(6)
        lbl_eng = QLabel(tr("cmp.eng_title", n=len(get_all_plugins())))
        lbl_eng.setObjectName("SectionTitle")
        lbl_eng.setWordWrap(True)
        lbl_eng.setSizePolicy(QSizePolicy.Ignored, QSizePolicy.Preferred)
        self.btn_eng_view_toggle = QPushButton(tr("cmp.eng_view_matrix"))
        self.btn_eng_view_toggle.setObjectName("MiniBtn")
        self.btn_eng_view_toggle.clicked.connect(self._toggle_eng_matrix_orientation)
        eng_hdr_row.addWidget(lbl_eng, 1)
        eng_hdr_row.addWidget(self.btn_eng_view_toggle)

        eng_flt_row = QGridLayout()
        eng_flt_row.setSpacing(6)
        self._eng_flt_btns: Dict[str, QPushButton] = {}
        for idx_f, (fkey, flbl_key) in enumerate((
            ("all", "cmp.eng_flt_all"),
            ("naturalness", "grp.naturalness"),
            ("acoustic", "grp.acoustic"),
            ("intelligibility", "grp.intelligibility"),
            ("stability", "grp.stability"),
            ("diff", "cmp.eng_flt_diff"),
        )):
            bf = QPushButton(tr(flbl_key))
            bf.setCheckable(True)
            bf.setChecked(fkey == "all")
            bf.setObjectName("TonalBtn" if fkey == "all" else "MiniBtn")
            bf.clicked.connect(lambda _=False, fk=fkey: self._set_eng_filter(fk))
            self._eng_flt_btns[fkey] = bf
            eng_flt_row.addWidget(bf, idx_f // 3, idx_f % 3)
        for col_f in range(3):
            eng_flt_row.setColumnStretch(col_f, 1)

        self.tbl_eng = QTableWidget(0, 1 + len(self._score_columns))
        self.tbl_eng.setIconSize(QSize(18, 18))
        loc_cols = [tr_score_col(c.key, c.header, c.tooltip) for c in self._score_columns]
        self.tbl_eng.setHorizontalHeaderLabels([tr("cmp.eng_sample_col")] + [hdr for hdr, _ in loc_cols])
        self.tbl_eng.verticalHeader().setVisible(False)
        self.tbl_eng.verticalHeader().setDefaultSectionSize(32)
        self.tbl_eng.setAlternatingRowColors(True)
        self.tbl_eng.setMinimumHeight(280)

        det_lay.addLayout(eng_hdr_row)
        det_lay.addLayout(eng_flt_row)
        det_lay.addWidget(lbl_ab)
        det_lay.addWidget(self.tbl_ab)
        det_lay.addWidget(self.tbl_eng, 1)
        self.res_tabs.addTab(tab_det_scroll, tr("cmp.sub_engines"))

        # --- Sub-tab 3: R&D Timeline Curves ---
        self.timeline_widget = TimelineChartWidget()
        self.timeline_widget.seek_play_requested.connect(self.seek_play_requested.emit)
        self.timeline_widget.switch_sample_requested.connect(self.switch_sample_requested.emit)
        self.timeline_widget.loop_range_changed.connect(self.loop_range_changed.emit)
        self.timeline_widget.toggle_sidebar_requested.connect(self.toggle_sidebar)
        self.res_tabs.addTab(self.timeline_widget, tr("cmp.sub_timeline"))

        # --- Sub-tab 4: R&D Mel-Spectrogram Comparison ---
        self.spec_widget = SpectrogramCompareWidget()
        self.spec_widget.seek_play_requested.connect(self.seek_play_requested.emit)
        self.res_tabs.addTab(self.spec_widget, tr("cmp.sub_mel"))

        # --- Sub-tab 5: Diagnostics & ASR Diff + 1-Click Badcase Slicer ---
        tab_diag = QWidget()
        dg_lay = QVBoxLayout(tab_diag)
        dg_lay.setContentsMargins(16, 12, 16, 14)
        dg_lay.setSpacing(8)
        dg_bar = QHBoxLayout()
        dg_bar.addStretch(1)
        self.btn_export_badcases = QPushButton(tr("cmp.btn_badcases"))
        self.btn_export_badcases.setObjectName("TonalBtn")
        self.btn_export_badcases.setEnabled(False)
        self.btn_export_badcases.clicked.connect(self._export_badcases)
        dg_bar.addWidget(self.btn_export_badcases)
        dg_lay.addLayout(dg_bar)
        self.txt_diag = QTextBrowser()
        self.txt_diag.setStyleSheet("border: none; background: transparent;")
        self.txt_diag.setHtml("")
        dg_lay.addWidget(self.txt_diag, 1)
        self.res_tabs.addTab(tab_diag, tr("cmp.sub_diag"))

        # --- Sub-tab 6: Real-Time Weight Sliders (Scrollable on 720p) ---
        tab_w_scroll = QScrollArea()
        tab_w_scroll.setWidgetResizable(True)
        tab_w_scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        tab_w_scroll.setFrameShape(QFrame.NoFrame)
        tab_w = QWidget()
        tab_w_scroll.setWidget(tab_w)
        wl = QVBoxLayout(tab_w)
        wl.setContentsMargins(18, 12, 18, 14)
        wl.setSpacing(10)
        wh_row = QHBoxLayout()
        wh_row.setSpacing(8)
        wh = QLabel(tr("cmp.weights_title"))
        wh.setObjectName("SectionTitle")
        wh.setWordWrap(True)
        self.lbl_weight_source = QLabel("")
        self.btn_weights_guide = HoverGuideButton("weights")
        wh_row.addWidget(wh, 1)
        wh_row.addWidget(self.lbl_weight_source)
        wh_row.addWidget(self.btn_weights_guide)
        wl.addLayout(wh_row)

        # Dual-Domain Weight Editor Switcher (Speech Weights vs Singing Weights)
        wdom_wrap = QFrame()
        wdom_wrap.setObjectName("SegmentedWrap")
        wdom_wrap.setFixedHeight(34)
        wdom_lay = QHBoxLayout(wdom_wrap)
        wdom_lay.setContentsMargins(3, 3, 3, 3)
        wdom_lay.setSpacing(2)
        self.btn_w_dom_speech = QPushButton(tr("cmp.w_dom_speech"))
        self.btn_w_dom_speech.setObjectName("ModeBtn")
        self.btn_w_dom_speech.setFixedHeight(28)
        self.btn_w_dom_speech.setCheckable(True)
        self.btn_w_dom_speech.setChecked(True)
        self.btn_w_dom_singing = QPushButton(tr("cmp.w_dom_singing"))
        self.btn_w_dom_singing.setObjectName("ModeBtn")
        self.btn_w_dom_singing.setFixedHeight(28)
        self.btn_w_dom_singing.setCheckable(True)
        self.w_dom_group = QButtonGroup(self)
        self.w_dom_group.addButton(self.btn_w_dom_speech, 0)
        self.w_dom_group.addButton(self.btn_w_dom_singing, 1)
        self.btn_w_dom_speech.clicked.connect(lambda: self.set_weight_edit_domain("speech"))
        self.btn_w_dom_singing.clicked.connect(lambda: self.set_weight_edit_domain("singing"))
        wdom_lay.addWidget(self.btn_w_dom_speech, 1)
        wdom_lay.addWidget(self.btn_w_dom_singing, 1)
        wl.addWidget(wdom_wrap)

        lbl_wdom_hint = QLabel(tr("cmp.w_dom_hint"))
        lbl_wdom_hint.setObjectName("SubHint")
        lbl_wdom_hint.setWordWrap(True)
        wl.addWidget(lbl_wdom_hint)

        lbl_presets = QLabel(tr("cmp.w_presets_lbl"))
        lbl_presets.setObjectName("SectionTitle")
        wl.addWidget(lbl_presets)

        preset_grid = QGridLayout()
        preset_grid.setSpacing(8)
        self.btn_preset_balanced = QPushButton(tr("cmp.w_preset_balanced"))
        self.btn_preset_balanced.setObjectName("MiniBtn")
        self.btn_preset_balanced.clicked.connect(lambda: self.apply_preset("balanced"))
        self.btn_preset_entertainment = QPushButton(tr("cmp.w_preset_ent"))
        self.btn_preset_entertainment.setObjectName("MiniBtn")
        self.btn_preset_entertainment.clicked.connect(lambda: self.apply_preset("entertainment"))
        self.btn_preset_gaming = QPushButton(tr("cmp.w_preset_gaming"))
        self.btn_preset_gaming.setObjectName("MiniBtn")
        self.btn_preset_gaming.clicked.connect(lambda: self.apply_preset("gaming"))
        self.btn_preset_singing = QPushButton(tr("cmp.w_preset_singing"))
        self.btn_preset_singing.setObjectName("MiniBtn")
        self.btn_preset_singing.clicked.connect(lambda: self.apply_preset("singing"))
        preset_grid.addWidget(self.btn_preset_balanced, 0, 0)
        preset_grid.addWidget(self.btn_preset_entertainment, 0, 1)
        preset_grid.addWidget(self.btn_preset_gaming, 1, 0)
        preset_grid.addWidget(self.btn_preset_singing, 1, 1)
        preset_grid.setColumnStretch(0, 1)
        preset_grid.setColumnStretch(1, 1)
        wl.addLayout(preset_grid)

        lbl_reg_p = QLabel(tr("cmp.w_regional_lbl"))
        lbl_reg_p.setObjectName("SectionTitle")
        lbl_reg_p.setStyleSheet("margin-top: 2px;")
        wl.addWidget(lbl_reg_p)
        reg_grid = QGridLayout()
        reg_grid.setSpacing(8)
        reg_buttons = []
        for idx_r, (p_key, i18n_k) in enumerate((
            ("us_eu_gaming", "cmp.w_preset_us_eu"),
            ("jp_kr_vtuber", "cmp.w_preset_jp_kr"),
            ("cn_voiceroom", "cmp.w_preset_cn_vr"),
            ("sea_mobile_voip", "cmp.w_preset_sea"),
        )):
            btn_reg = QPushButton(tr(i18n_k))
            btn_reg.setObjectName("MiniBtn")
            btn_reg.clicked.connect(lambda _=False, pk=p_key: self.apply_preset(pk))
            reg_grid.addWidget(btn_reg, idx_r // 2, idx_r % 2)
            reg_buttons.append(btn_reg)
        self._preset_buttons = [
            self.btn_preset_balanced,
            self.btn_preset_entertainment,
            self.btn_preset_gaming,
            self.btn_preset_singing,
            *reg_buttons,
        ]
        reg_grid.setColumnStretch(0, 1)
        reg_grid.setColumnStretch(1, 1)
        wl.addLayout(reg_grid)

        lbl_prior = QLabel(tr("cmp.w_prior_note"))
        lbl_prior.setObjectName("SubHint")
        lbl_prior.setWordWrap(True)
        wl.addWidget(lbl_prior)

        self.weight_sliders: Dict[str, QSlider] = {}
        self.weight_labels: Dict[str, QLabel] = {}
        self._weight_desc_labels: Dict[str, tuple[QLabel, str, str]] = {}
        cur_w = self._speech_weights
        for key, label, desc in GROUP_META:
            row = QHBoxLayout()
            g_lbl = tr(f"grp.{key}")
            g_desc = tr(f"grp_desc.{key}")
            lbl = QLabel("")
            lbl.setFixedWidth(308)
            lbl.setWordWrap(True)
            self._weight_desc_labels[key] = (lbl, g_lbl, g_desc)
            sl_w = QSlider(Qt.Horizontal)
            sl_w.setRange(0, 100)
            sl_w.setValue(int(round(float(cur_w.get(key, 0.25)) * 100)))
            sl_w.valueChanged.connect(self._on_weight_slider_changed)
            val_lbl = QLabel(f"{sl_w.value()}%")
            val_lbl.setFixedWidth(48)
            val_lbl.setAlignment(Qt.AlignRight | Qt.AlignVCenter)
            row.addWidget(lbl)
            row.addWidget(sl_w, 1)
            row.addWidget(val_lbl)
            wl.addLayout(row)
            self.weight_sliders[key] = sl_w
            self.weight_labels[key] = val_lbl

        w_btns = QHBoxLayout()
        btn_save_w = QPushButton(tr("cmp.btn_save_w"))
        btn_save_w.setObjectName("TonalBtn")
        btn_save_w.clicked.connect(self._save_weights_to_config)
        btn_reset_w = QPushButton(tr("cmp.btn_reset_w"))
        btn_reset_w.clicked.connect(self._reset_default_weights)
        self.btn_save_weights = btn_save_w
        self.btn_reset_weights = btn_reset_w
        w_btns.addWidget(btn_save_w)
        w_btns.addWidget(btn_reset_w)
        w_btns.addStretch(1)
        wl.addLayout(w_btns)

        self.blind_guide_card = QFrame()
        self.blind_guide_card.setObjectName("SubtleCard")
        bgl = QVBoxLayout(self.blind_guide_card)
        bgl.setContentsMargins(14, 10, 14, 10)
        bgl.setSpacing(6)
        lbl_bg_title = QLabel(tr("cmp.w_blind_title"))
        lbl_bg_title.setObjectName("SectionTitle")
        lbl_bg_desc = QLabel(tr("cmp.w_blind_desc"))
        lbl_bg_desc.setObjectName("SubHint")
        lbl_bg_desc.setWordWrap(True)
        lbl_bg_desc.setSizePolicy(QSizePolicy.Ignored, QSizePolicy.Preferred)
        bg_row = QHBoxLayout()
        bg_row.setSpacing(10)
        self.lbl_blind_ready = QLabel("")
        self.lbl_blind_ready.setWordWrap(True)
        self.btn_go_blind = QPushButton(tr("cmp.w_blind_btn_open"))
        self.btn_go_blind.setObjectName("PrimaryBtn")
        self.btn_go_blind.setFixedHeight(32)
        self.btn_go_blind.clicked.connect(self._on_go_blind_clicked)
        bg_row.addWidget(self.lbl_blind_ready, 1)
        bg_row.addWidget(self.btn_go_blind)
        bgl.addWidget(lbl_bg_title)
        bgl.addWidget(lbl_bg_desc)
        bgl.addLayout(bg_row)
        wl.addWidget(self.blind_guide_card)

        self._refresh_weight_source_badge()
        self._sync_blind_bridge_card()
        wl.addStretch(1)
        self.res_tabs.addTab(tab_w_scroll, tr("cmp.sub_weights"))

        splitter.addWidget(right_box)
        splitter.setStretchFactor(0, 0)
        splitter.setStretchFactor(1, 1)
        self.apply_theme(get_current_theme())

    def apply_theme(self, theme: Optional[str] = None) -> None:
        t_name = theme or get_current_theme()
        tok = get_theme_tokens(t_name)
        if hasattr(self, "_es_icon"):
            self._es_icon.setPixmap(make_studio_icon("waveform", color=tok["accent"], size=44).pixmap(44, 44))
        if hasattr(self, "_es_title"):
            self._es_title.setStyleSheet(f"font-size: 17px; font-weight: 700; color: {tok['ink']};")
        if hasattr(self, "hero_seal"):
            self.hero_seal.set_theme(t_name)
        if hasattr(self, "lbl_fairness_banner"):
            self.lbl_fairness_banner.setStyleSheet(
                f"background:{tok['gold_soft']}; color:{tok['gold']}; border:1px solid {tok['gold_border']}; "
                "border-radius:10px; padding:3px 10px; font-size:11px; font-weight:600;"
            )
        for _k, (lbl, g_lbl, g_desc) in getattr(self, "_weight_desc_labels", {}).items():
            lbl.setText(f"<b style='color:{tok['ink']};'>{g_lbl}</b><br><span style='color:{tok['ink_sub']};font-size:11.5px;'>{g_desc}</span>")
        for _k, vl in getattr(self, "weight_labels", {}).items():
            vl.setStyleSheet(f"font-weight: 700; color: {tok['accent']};")
        self._refresh_weight_source_badge()
        self._sync_blind_bridge_card()
        if hasattr(self, "radar"):
            self.radar.apply_theme(t_name)
        if hasattr(self, "eval_stage"):
            self.eval_stage.apply_theme(t_name)
        if hasattr(self, "timeline_widget") and hasattr(self.timeline_widget, "apply_theme"):
            self.timeline_widget.apply_theme(t_name)
        if hasattr(self, "spec_widget") and hasattr(self.spec_widget, "apply_theme"):
            self.spec_widget.apply_theme(t_name)
        for eng_k, cb in getattr(self, "engine_checks", {}).items():
            cb.setIcon(make_engine_logo_icon(eng_k, size=18, theme=t_name))
        if self.results:
            self._render_results()
        else:
            self.txt_insights.setHtml(
                f"<div style='color:{tok['ink_muted']};padding:8px 2px;'>{html_lib.escape(tr('cmp.insights_idle'))}</div>"
            )
            self.txt_diag.setHtml(f"<p style='color:{tok['ink_sub']};'>{tr('cmp.diag_empty')}</p>")

    def _sync_asr_routing_ui(self) -> None:
        """Disable incompatible Chinese ASR on overseas languages and clarify recommended ASR per language."""
        lang = self.get_language()
        is_zh = lang == "zh"
        qwen3_ok = is_qwen3_asr_supported()
        cb_asr = self.engine_checks.get("asr")
        cb_wh = self.engine_checks.get("whisper")
        cb_qwen = self.engine_checks.get("qwen3_asr")
        had_qwen = bool(cb_qwen is not None and cb_qwen.isChecked())
        had_asr = bool(cb_asr is not None and cb_asr.isChecked())
        had_wh = bool(cb_wh is not None and cb_wh.isChecked())
        if cb_qwen is not None:
            base_qw = self._engine_base_names.get("qwen3_asr", cb_qwen.text())
            cb_qwen.blockSignals(True)
            if qwen3_ok:
                cb_qwen.setEnabled(True)
                cb_qwen.setText(f"{base_qw}{tr('cmp.asr_rec_tag')}")
            else:
                cb_qwen.setChecked(False)
                cb_qwen.setEnabled(False)
                cb_qwen.setText(f"{base_qw}{tr('cmp.asr_intel_mac_unavail_tag')}")
            cb_qwen.blockSignals(False)
        if cb_asr is not None:
            base_asr = self._engine_base_names.get("asr", cb_asr.text())
            cb_asr.blockSignals(True)
            if is_zh:
                cb_asr.setEnabled(True)
                if not qwen3_ok and (had_qwen or had_wh):
                    cb_asr.setChecked(True)
                cb_asr.setText(base_asr if qwen3_ok else f"{base_asr}{tr('cmp.asr_rec_tag')}")
            else:
                cb_asr.setChecked(False)
                cb_asr.setEnabled(False)
                cb_asr.setText(f"{base_asr}{tr('cmp.asr_zh_only_tag')}")
            cb_asr.blockSignals(False)
        if cb_wh is not None:
            base_wh = self._engine_base_names.get("whisper", cb_wh.text())
            cb_wh.blockSignals(True)
            cb_wh.setEnabled(True)
            if not qwen3_ok:
                if not is_zh and (had_asr or had_qwen):
                    cb_wh.setChecked(True)
                elif is_zh and had_wh and (cb_asr is not None and cb_asr.isChecked()):
                    cb_wh.setChecked(False)
            cb_wh.setText(f"{base_wh}{tr('cmp.asr_rec_tag')}" if (not qwen3_ok and not is_zh) else base_wh)
            cb_wh.blockSignals(False)

    def _open_engine_picker_dialog(self) -> None:
        if hasattr(self, "engine_picker_dlg"):
            self.engine_picker_dlg.exec()

    def _toggle_eng_matrix_orientation(self) -> None:
        self._eng_matrix_vertical = not self._eng_matrix_vertical
        self.btn_eng_view_toggle.setText(
            tr("cmp.eng_view_matrix") if self._eng_matrix_vertical else tr("cmp.eng_view_table")
        )
        self._render_engine_breakdown_table()

    def _set_eng_filter(self, flt_key: str) -> None:
        self._eng_filter_key = flt_key
        for k, b in self._eng_flt_btns.items():
            b.setChecked(k == flt_key)
            b.setObjectName("TonalBtn" if k == flt_key else "MiniBtn")
            b.style().unpolish(b)
            b.style().polish(b)
            b.update()
        self._render_engine_breakdown_table()

    def _sync_engine_count_label(self) -> None:
        rec_map = get_default_engines_for_language(self.get_language(), preset="all", content_type=self.get_content_type())
        rec_total = max(1, sum(1 for v in rec_map.values() if v))
        checked = sum(1 for cb in self.engine_checks.values() if cb.isChecked() and cb.isEnabled())
        non_rec_checked = any(
            (cb.isChecked() and cb.isEnabled()) and not bool(rec_map.get(k, False))
            for k, cb in self.engine_checks.items()
        )
        disp_total = len(self.engine_checks) if (checked > rec_total or non_rec_checked) else rec_total
        is_optimal = all(
            (cb.isChecked() and cb.isEnabled()) == bool(rec_map.get(k, False))
            for k, cb in self.engine_checks.items()
        )
        key = "cmp.sec_engines_full" if is_optimal else "cmp.sec_engines"
        self.sec_engines.set_title(tr(key, checked=checked, total=disp_total))
        if hasattr(self, "_whisper_tier_host"):
            cb_wh = self.engine_checks.get("whisper")
            self._whisper_tier_host.setVisible(bool(cb_wh and cb_wh.isChecked() and cb_wh.isEnabled()))
        if hasattr(self, "btn_config_engines"):
            self.btn_config_engines.setText(tr("cmp.btn_config_engines", n=len(self.engine_checks), checked=checked))
        self.engines_changed.emit(self.get_selected_engines())

    def open_weight_tuning_tab(self) -> None:
        if hasattr(self, "res_tabs") and self.res_tabs.count() >= 6:
            self.res_tabs.setCurrentIndex(5)

    def _sync_target_ref_header(self) -> None:
        tp = self.target_card.file_path
        if tp:
            from pathlib import Path

            self.sec_target_ref.set_title(tr("cmp.sec_target_ref_loaded", name=Path(tp).name))
        else:
            self.sec_target_ref.set_title(tr("cmp.sec_target_ref"))

    def _set_mode(self, mode: int) -> None:
        self.current_mode = mode
        if mode == 1:
            self.btn_mode1.setChecked(True)
            self.source_card.setVisible(True)
        else:
            self.btn_mode2.setChecked(True)
            self.source_card.setVisible(False)

    def get_language(self) -> str:
        return str(self.cmb_lang.currentData() or "zh")

    def get_content_type(self) -> str:
        return str(self.cmb_content_type.currentData() or "speech") if hasattr(self, "cmb_content_type") else "speech"

    def _on_content_type_changed(self) -> None:
        ctype = self.get_content_type()
        self.cfg.setdefault("runtime", {})["content_type"] = ctype
        if hasattr(self, "vc_list"):
            self.vc_list.set_default_content_type(ctype)
        self._select_preset("singing" if ctype == "singing" else "all")
        if hasattr(self, "btn_w_dom_speech"):
            self.set_weight_edit_domain(ctype)
        self.weights_changed.emit(self.get_current_weights(), self.get_weight_source())

    def _on_language_changed(self) -> None:
        lang = self.get_language()
        self.cfg.setdefault("runtime", {})["language"] = lang
        self._sync_asr_routing_ui()
        self._sync_engine_count_label()
        # Update reference text placeholder hint
        if lang == "zh":
            self.txt_ref.setPlaceholderText(tr("cmp.ref_zh"))
        elif lang == "en":
            self.txt_ref.setPlaceholderText(tr("cmp.ref_en"))
        else:
            self.txt_ref.setPlaceholderText(tr("cmp.ref_other"))

    def _select_preset(self, mode: str) -> None:
        defaults = get_default_engines_for_language(self.get_language(), preset=mode, content_type=self.get_content_type())
        for key, cb in self.engine_checks.items():
            cb.blockSignals(True)
            cb.setChecked(bool(defaults.get(key, False)) and cb.isEnabled())
            cb.blockSignals(False)
        self._sync_asr_routing_ui()
        self._sync_engine_count_label()

    def set_weight_edit_domain(self, domain: str) -> None:
        dom = "singing" if str(domain or "").strip().lower() == "singing" else "speech"
        self._editing_weight_domain = dom
        if hasattr(self, "btn_w_dom_speech") and hasattr(self, "btn_w_dom_singing"):
            self.btn_w_dom_speech.setChecked(dom == "speech")
            self.btn_w_dom_singing.setChecked(dom == "singing")
        active_w = self._singing_weights if dom == "singing" else self._speech_weights
        self._updating_sliders = True
        try:
            for k, sl in self.weight_sliders.items():
                val = int(round(float(active_w.get(k, 0.25)) * 100))
                sl.setValue(val)
                if k in self.weight_labels:
                    self.weight_labels[k].setText(f"{float(active_w.get(k, 0.25))*100:.0f}%")
        finally:
            self._updating_sliders = False
        self._refresh_weight_source_badge()

    def get_speech_weights(self) -> Dict[str, float]:
        if hasattr(self, "_speech_weights"):
            return dict(self._speech_weights)
        return dict(self.get_current_weights())

    def get_singing_weights(self) -> Dict[str, float]:
        if hasattr(self, "_singing_weights"):
            return dict(self._singing_weights)
        return dict(self.get_current_weights())

    def get_current_weights(self) -> Dict[str, float]:
        return dict(self._singing_weights) if self._editing_weight_domain == "singing" else dict(self._speech_weights)

    def _read_sliders_normalized(self) -> Dict[str, float]:
        raw = {k: max(0, sl.value()) for k, sl in self.weight_sliders.items()}
        total = sum(raw.values())
        if total <= 0:
            return {k: 0.25 for k in raw}
        return {k: round(v / total, 4) for k, v in raw.items()}

    def apply_external_weights(self, new_weights: Dict[str, float], source: str = "blind", domain: Optional[str] = None) -> None:
        if getattr(self, "_eval_running", False):
            return
        dom = (
            ("singing" if str(domain).strip().lower() == "singing" else "speech")
            if domain is not None
            else ("singing" if source == "preset:singing" else self._editing_weight_domain)
        )
        norm_in = self._normalize_weight_dict(new_weights)
        if dom == "singing":
            self._singing_weights = norm_in
            self._singing_weight_source = source
        else:
            self._speech_weights = norm_in
            self._weight_source = source
        self.set_weight_edit_domain(dom)
        self._on_weight_slider_changed(from_external=True)

    def apply_preset(self, preset_key: str) -> None:
        if getattr(self, "_eval_running", False):
            return
        weights = WEIGHT_PRESET_MAP.get(preset_key)
        if weights is not None:
            dom = "singing" if preset_key == "singing" else "speech"
            self.apply_external_weights(weights, source=f"preset:{preset_key}", domain=dom)

    def get_weight_source(self) -> str:
        return self._singing_weight_source if self._editing_weight_domain == "singing" else self._weight_source

    def _refresh_weight_source_badge(self) -> None:
        src = self.get_weight_source()
        tok = get_theme_tokens(get_current_theme())
        key_map = {
            "default": ("cmp.w_src_default", tok["inset"], tok["ink_sub"]),
            "preset:balanced": ("cmp.w_src_preset_balanced", tok["accent_soft"], tok["accent"]),
            "preset:entertainment": ("cmp.w_src_preset_entertainment", tok["accent_soft"], tok["accent"]),
            "preset:gaming": ("cmp.w_src_preset_gaming", tok["accent_soft"], tok["accent"]),
            "preset:singing": ("cmp.w_src_preset_singing", tok["crimson_soft"], tok["crimson"]),
            "preset:us_eu_gaming": ("cmp.w_src_preset_us_eu_gaming", tok["accent_soft"], tok["accent"]),
            "preset:jp_kr_vtuber": ("cmp.w_src_preset_jp_kr_vtuber", tok["crimson_soft"], tok["crimson"]),
            "preset:cn_voiceroom": ("cmp.w_src_preset_cn_voiceroom", tok["accent_soft"], tok["accent"]),
            "preset:sea_mobile_voip": ("cmp.w_src_preset_sea_mobile_voip", tok["gold_soft"], tok["gold"]),
            "manual": ("cmp.w_src_manual", tok["gold_soft"], tok["gold"]),
            "blind": ("cmp.w_src_blind", tok["emerald_soft"], tok["emerald"]),
            "saved": ("cmp.w_src_saved", tok["emerald_soft"], tok["emerald"]),
        }
        t_key, bg, fg = key_map.get(src, ("cmp.w_src_manual", tok["inset"], tok["ink_sub"]))
        self.lbl_weight_source.setText(tr(t_key))
        self.lbl_weight_source.setStyleSheet(
            f"background:{bg};color:{fg};border-radius:10px;padding:3px 10px;font-size:11.5px;font-weight:600;"
        )

    def _sync_blind_bridge_card(self) -> None:
        n = len(self.vc_list.get_items())
        tok = get_theme_tokens(get_current_theme())
        if n >= 2:
            pairs = n * (n - 1) // 2
            self.lbl_blind_ready.setText(tr("cmp.w_blind_ready_n", n=n, pairs=pairs))
            self.lbl_blind_ready.setStyleSheet(f"font-size: 12px; color: {tok['emerald']}; font-weight: 600;")
            self.btn_go_blind.setText(tr("cmp.w_blind_btn_import"))
        else:
            self.lbl_blind_ready.setText(tr("cmp.w_blind_need_more"))
            self.lbl_blind_ready.setStyleSheet(f"font-size: 12px; color: {tok['ink_sub']};")
            self.btn_go_blind.setText(tr("cmp.w_blind_btn_open"))

    def _on_go_blind_clicked(self) -> None:
        self.open_blind_requested.emit(len(self.vc_list.get_items()) >= 2)

    def _set_weight_controls_enabled(self, enabled: bool) -> None:
        for sl in (getattr(self, "weight_sliders", None) or {}).values():
            sl.setEnabled(enabled)
        for attr in (
            "btn_w_dom_speech",
            "btn_w_dom_singing",
            "btn_save_weights",
            "btn_reset_weights",
        ):
            w = getattr(self, attr, None)
            if w is not None:
                w.setEnabled(enabled)
        for btn in (getattr(self, "_preset_buttons", None) or ()):
            if btn is not None:
                btn.setEnabled(enabled)

    def _on_weight_slider_changed(self, *_args, from_external: bool = False) -> None:
        if self._updating_sliders or getattr(self, "_eval_running", False):
            return
        norm = self._read_sliders_normalized()
        if getattr(self, "_editing_weight_domain", "speech") == "singing":
            self._singing_weights = dict(norm)
            if not from_external:
                self._singing_weight_source = "manual"
        else:
            self._speech_weights = dict(norm)
            if not from_external:
                self._weight_source = "manual"
        self._refresh_weight_source_badge()
        for k, lbl in self.weight_labels.items():
            lbl.setText(f"{norm[k]*100:.0f}%")
        if self.results:
            recompute_all(
                self.results,
                self.cfg,
                weights_override=self._speech_weights,
                singing_weights_override=self._singing_weights,
            )
            if self._last_run_cfg is not None:
                self._last_run_cfg["weights"] = self.get_speech_weights()
                self._last_run_cfg["singing_weights"] = self.get_singing_weights()
            self._render_results()
        self.weights_changed.emit(self.get_current_weights(), self.get_weight_source())

    def _save_weights_to_config(self) -> None:
        if getattr(self, "_eval_running", False):
            return
        norm_sp = self.get_speech_weights()
        norm_sg = self.get_singing_weights()
        self.cfg["weights"] = norm_sp
        self.cfg["singing_weights"] = norm_sg
        cfg_path = ROOT_DIR / "config.yaml"
        with open(cfg_path, "w", encoding="utf-8") as f:
            yaml.safe_dump(self.cfg, f, allow_unicode=True, sort_keys=False)
        self._weight_source = "saved"
        self._singing_weight_source = "saved"
        self._refresh_weight_source_badge()
        self.weights_saved.emit(norm_sp)
        self.weights_changed.emit(self.get_current_weights(), self.get_weight_source())
        QMessageBox.information(self, tr("cmp.msg_saved_title"), tr("cmp.msg_saved_body", name=cfg_path.name))

    def _reset_default_weights(self) -> None:
        if getattr(self, "_eval_running", False):
            return
        if getattr(self, "_editing_weight_domain", "speech") == "singing":
            self.apply_external_weights(dict(DEFAULT_SINGING_WEIGHTS), source="preset:singing", domain="singing")
        else:
            self.apply_external_weights(dict(DEFAULT_WEIGHTS), source="default", domain="speech")

    def recompute_after_rules_changed(self) -> None:
        """Recompute & re-render immediately when De-ID Gate or penalty rules change in Rules Dialog."""
        if getattr(self, "_eval_running", False):
            return
        if self.results:
            recompute_all(
                self.results,
                self.cfg,
                weights_override=self.get_speech_weights(),
                singing_weights_override=self.get_singing_weights(),
            )
            if self._last_run_cfg is not None:
                self._last_run_cfg["weights"] = self.get_speech_weights()
                self._last_run_cfg["singing_weights"] = self.get_singing_weights()
                for k_rt in ("deid_mode", "deid_gate_g1", "deid_gate_g2"):
                    if k_rt in (self.cfg.get("runtime") or {}):
                        self._last_run_cfg.setdefault("runtime", {})[k_rt] = self.cfg["runtime"][k_rt]
            self._render_results()

    def get_selected_engines(self) -> Dict[str, bool]:
        return {k: (cb.isChecked() and cb.isEnabled()) for k, cb in self.engine_checks.items()}

    def get_loaded_vc_items(self) -> List[tuple]:
        return self.vc_list.get_items()

    def get_loaded_vc_items_with_types(self) -> List[tuple]:
        return self.vc_list.get_items_with_types()

    def get_voip_profile(self) -> str:
        return str(self.cmb_voip_profile.currentData() or "none") if hasattr(self, "cmb_voip_profile") else "none"

    def get_whisper_model(self) -> str:
        return str(self.cmb_whisper_tier.currentData() or "small") if hasattr(self, "cmb_whisper_tier") else "small"

    def get_voicejudge_mode(self) -> str:
        if hasattr(self, "cmb_vj_mode"):
            val = str(self.cmb_vj_mode.currentData() or "win6s").strip().lower()
            return "full" if val == "full" else "win6s"
        return str(self.cfg.get("runtime", {}).get("voicejudge_mode", "win6s")).strip().lower() or "win6s"

    def _on_vj_mode_changed(self, _idx: int = 0) -> None:
        self.cfg.setdefault("runtime", {})["voicejudge_mode"] = self.get_voicejudge_mode()

    @staticmethod
    def _worker_running(worker: Optional[QThread]) -> bool:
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
        if self.worker is w:
            self.worker = None
        self._delete_finished_worker(w)

    def _bind_worker(self, worker: EvalWorker) -> None:
        prev = self.worker
        if prev is not None and prev is not worker and not self._worker_running(prev):
            try:
                prev.deleteLater()
            except RuntimeError:
                pass
        self.worker = worker
        worker.finished.connect(self._on_worker_finished)

    def _build_eval_cfg(self) -> dict:
        """Single source of truth carrying BOTH speech & singing weights plus current runtime options."""
        run_cfg = copy.deepcopy(self.cfg)
        run_cfg["weights"] = self.get_speech_weights()
        run_cfg["singing_weights"] = self.get_singing_weights()
        run_cfg.setdefault("runtime", {})["language"] = self.get_language()
        run_cfg.setdefault("runtime", {})["voip_profile"] = self.get_voip_profile()
        run_cfg.setdefault("runtime", {})["whisper_model"] = self.get_whisper_model()
        run_cfg.setdefault("runtime", {})["voicejudge_mode"] = self.get_voicejudge_mode()
        return run_cfg

    def _sync_run_button_label(self) -> None:
        if not hasattr(self, "btn_run") or not hasattr(self, "vc_list"):
            return
        n = len(self.vc_list.get_items())
        self.btn_run.setText(tr("cmp.btn_run_single") if n <= 1 else tr("cmp.btn_run"))

    def start_eval(self) -> None:
        self._start_eval_for_items(self.vc_list.get_items_with_types(), is_retest=False)

    def _start_eval_for_items(self, vc_items_typed: List[tuple], is_retest: bool = False) -> None:
        if self._worker_running(self.worker):
            return
        if not vc_items_typed:
            QMessageBox.warning(self, tr("cmp.msg_warn_title"), tr("cmp.msg_need_sample"))
            return
        # D-1=B + P1-3: Never block Mode 1 users with a modal dialog when source is optional/empty!
        src_path = self.source_card.file_path if (self.current_mode == 1 and self.source_card.file_path) else None

        selected = self.get_selected_engines()
        if not any(selected.values()):
            QMessageBox.warning(self, tr("cmp.msg_warn_title"), tr("cmp.msg_need_engine"))
            return

        ref_text = self.txt_ref.toPlainText().strip() or None
        hotwords = self.inp_hotwords.text().strip() or None
        target_ref_path = self.target_card.file_path

        has_singing = any(ct == "singing" for _, _, ct in vc_items_typed)
        has_speech = any(ct != "singing" for _, _, ct in vc_items_typed)
        eff_run_ct = "mixed" if (has_singing and has_speech) else ("singing" if has_singing else "speech")

        run_cfg = self._build_eval_cfg()
        run_cfg.setdefault("runtime", {})["content_type"] = eff_run_ct

        # Snapshot previous results & full config context so cancel / error / all-failed re-test rolls back atomically.
        self._pending_run_snapshot = {
            "results": copy.deepcopy(self.results),
            "last_ref_text": self._last_ref_text,
            "last_source_path": self._last_source_path,
            "last_run_cfg": copy.deepcopy(self._last_run_cfg),
            "speech_weights": self.get_speech_weights(),
            "singing_weights": self.get_singing_weights(),
            "speech_w_src": getattr(self, "_weight_source", "default"),
            "singing_w_src": getattr(self, "_singing_weight_source", "preset:singing"),
            "is_retest": bool(is_retest),
            "pending_ref_text": ref_text,
            "pending_source_path": src_path,
            "pending_run_cfg": copy.deepcopy(run_cfg),
            "was_retest_result": bool(self._current_is_retest_result),
        }

        items = [
            {
                "path": p,
                "name": name,
                "group": name,
                "ref_text": ref_text,
                "hotwords": hotwords,
                "source_path": src_path,
                "target_path": target_ref_path,
                "is_source": False,
                "content_type": ctype,
            }
            for p, name, ctype in vc_items_typed
        ]

        self.btn_run.setEnabled(False)
        self.btn_cancel.setEnabled(True)
        self.btn_export.setEnabled(False)
        self.btn_copy_ai.setEnabled(False)
        if hasattr(self, "btn_copy_card"):
            self.btn_copy_card.setEnabled(False)
        if hasattr(self, "btn_export_badcases"):
            self.btn_export_badcases.setEnabled(False)
        if hasattr(self, "btn_replay_segment"):
            self.btn_replay_segment.setEnabled(False)
        if hasattr(self, "btn_retest_clip"):
            self.btn_retest_clip.setEnabled(False)
        if hasattr(self, "btn_ev_jump_tl"):
            self.btn_ev_jump_tl.setEnabled(False)
        if hasattr(self, "btn_open_blind_pair"):
            self.btn_open_blind_pair.setEnabled(False)
        self._eval_running = True
        self._set_weight_controls_enabled(False)
        self.progress.set_state("running")
        self.progress.setValue(4)
        self.lbl_status.setText(tr("cmp.status_init", lang=self.get_language()))

        active_specs = [
            {"key": p.spec.key, "name": p.spec.name, "desc": p.spec.desc, "cuda": bool(p.spec.supports_cuda)}
            for p in get_all_plugins()
            if (p.spec.key in {"singmos", "sing_pitch"} and (has_singing or selected.get(p.spec.key, False)))
            or (p.spec.key not in {"singmos", "sing_pitch"} and selected.get(p.spec.key, False))
        ]
        sample_cnt = len(items) + (1 if src_path else 0)
        self.eval_stage.start_run(active_specs, sample_count=sample_cnt, has_prev_results=bool(self.results))
        self.btn_back_to_stage.setVisible(False)
        self.right_stack.setCurrentIndex(1)

        worker = EvalWorker(
            run_cfg,
            items,
            selected_engines=selected,
            include_source_baseline=bool(src_path),
            language=self.get_language(),
            parent=self,
        )
        self._bind_worker(worker)
        worker.progress.connect(self._on_progress)
        worker.stage_event.connect(self._on_stage_event)
        worker.finished_ok.connect(self._on_finished)
        worker.failed.connect(self._on_failed)
        worker.start()

    def _on_peek_results_from_stage(self) -> None:
        self.right_stack.setCurrentIndex(0)
        if self._eval_running:
            self.btn_back_to_stage.setVisible(True)

    def _on_return_to_stage(self) -> None:
        if self._eval_running:
            self.btn_back_to_stage.setVisible(False)
            self.right_stack.setCurrentIndex(1)

    def _on_stage_event(self, ev: dict) -> None:
        if str(ev.get("type", "")) == "engine_done" and str(ev.get("status", "")) == "cached":
            self.progress.flash_cache_hit()
        self.eval_stage.handle_stage_event(ev)

    def stop_animations(self) -> None:
        self._eval_running = False
        if hasattr(self, "progress") and hasattr(self.progress, "stop"):
            self.progress.stop()
        if hasattr(self, "eval_stage"):
            self.eval_stage.stop_animations()

    def cancel_eval(self) -> None:
        if self._worker_running(self.worker) and self.worker is not None:
            self.worker.request_cancel()
            self.lbl_status.setText(tr("cmp.status_stopping"))

    def _on_progress(self, pct: int, msg: str) -> None:
        self.progress.setValue(pct)
        self.lbl_status.setText(msg)
        if self._eval_running:
            self.eval_stage.update_progress(pct, msg)

    def _restore_after_aborted_or_failed_run(self, reason_msg: str, is_error: bool = True) -> None:
        """Unified rollback for cancel, worker exception, or all-failed re-test (restores export buttons & context)."""
        snap = self._pending_run_snapshot
        self._pending_run_snapshot = None
        if snap is not None:
            self.results = list(snap.get("results") or [])
            self._last_ref_text = snap.get("last_ref_text")
            self._last_source_path = snap.get("last_source_path")
            self._last_run_cfg = copy.deepcopy(snap.get("last_run_cfg"))
            self._current_is_retest_result = bool(snap.get("was_retest_result", False))
            if "speech_weights" in snap:
                self._speech_weights = self._normalize_weight_dict(snap["speech_weights"])
                self._weight_source = str(snap.get("speech_w_src") or "default")
            if "singing_weights" in snap:
                self._singing_weights = self._normalize_weight_dict(snap["singing_weights"])
                self._singing_weight_source = str(snap.get("singing_w_src") or "preset:singing")
            if hasattr(self, "weight_sliders") and self.weight_sliders:
                self.set_weight_edit_domain(getattr(self, "_editing_weight_domain", "speech"))

        has_old = bool(self.results)
        self._eval_running = False
        self._set_weight_controls_enabled(True)
        self.btn_run.setEnabled(True)
        self.btn_cancel.setEnabled(False)
        self.btn_export.setEnabled(has_old)
        self.btn_copy_ai.setEnabled(has_old)
        if hasattr(self, "btn_copy_card"):
            self.btn_copy_card.setEnabled(has_old)
        if hasattr(self, "btn_export_badcases"):
            self.btn_export_badcases.setEnabled(has_old)
        if hasattr(self, "btn_jump_tl"):
            self.btn_jump_tl.setEnabled(has_old)
        if has_old:
            self._render_insights_for_selected()
        else:
            if hasattr(self, "btn_ev_jump_tl"):
                self.btn_ev_jump_tl.setEnabled(False)
            if hasattr(self, "btn_replay_segment"):
                self.btn_replay_segment.setEnabled(False)
            if hasattr(self, "btn_retest_clip"):
                self.btn_retest_clip.setEnabled(False)
            if hasattr(self, "btn_open_blind_pair"):
                self.btn_open_blind_pair.setVisible(False)
                self.btn_open_blind_pair.setEnabled(False)
        self.btn_back_to_stage.setVisible(False)
        self.progress.set_state("error" if is_error else "idle")
        self.eval_stage.finish_run(ok=False)
        self.right_stack.setCurrentIndex(0)
        short_msg = str(reason_msg or "").splitlines()[0] if reason_msg else ""
        self.lbl_status.setText(tr("cmp.status_aborted", msg=short_msg))
        if has_old and hasattr(self, "lbl_retest_notice"):
            tok = get_theme_tokens(get_current_theme())
            self.lbl_retest_notice.setText(tr("cmp.ev_retest_failed_keep", msg=short_msg))
            self.lbl_retest_notice.setStyleSheet(
                f"color:{tok['crimson']};background:{tok['crimson_soft']};border:1px solid {tok['crimson_border']};"
                "padding:1px 8px;font-size:11px;font-weight:600;"
            )
            self.lbl_retest_notice.setVisible(True)

    def _on_finished(self, results: List[SampleEvalResult], save_history: bool = True) -> None:
        snap = self._pending_run_snapshot
        is_retest = bool(snap and snap.get("is_retest"))
        eval_cfg = copy.deepcopy(snap["pending_run_cfg"]) if (snap and snap.get("pending_run_cfg")) else self._build_eval_cfg()

        # For single-clip re-test (D-3=A), never overwrite previous valid results if worker returned finished_ok
        # with zero valid candidate evidence (e.g. source OK, candidate all-failed).
        if is_retest:
            cand_rows = [r for r in (results or []) if not getattr(r, "is_source", False)]
            has_usable = any(
                (is_result_rank_eligible(r, eval_cfg) or get_result_eval_coverage(r, eval_cfg)["dim_count"] > 0)
                for r in cand_rows
            )
            if not cand_rows or not has_usable:
                self._restore_after_aborted_or_failed_run(tr("cmp.no_evidence_badge"), is_error=True)
                return

        self._pending_run_snapshot = None
        if snap is not None:
            self._last_ref_text = snap.get("pending_ref_text")
            self._last_source_path = snap.get("pending_source_path")
        self._last_run_cfg = copy.deepcopy(eval_cfg)
        self._current_is_retest_result = is_retest
        self.results = results
        self._eval_running = False
        self._set_weight_controls_enabled(True)
        self.btn_run.setEnabled(True)
        self.btn_cancel.setEnabled(False)
        self.btn_export.setEnabled(bool(results))
        self.btn_copy_ai.setEnabled(bool(results))
        if hasattr(self, "btn_copy_card"):
            self.btn_copy_card.setEnabled(bool(results))
        self.btn_back_to_stage.setVisible(False)
        if hasattr(self, "btn_export_badcases"):
            self.btn_export_badcases.setEnabled(bool(results))
        self.progress.set_state("done")
        self.progress.setValue(100)
        self.eval_stage.finish_run(ok=True)
        self.right_stack.setCurrentIndex(0)
        self.lbl_status.setText(tr("cmp.status_done", ts=datetime.now().strftime("%H:%M:%S")))
        self._render_results()
        if save_history and results:
            try:
                save_run_to_history(
                    results,
                    eval_cfg,
                    ref_text=self._last_ref_text,
                    source_path=self._last_source_path,
                )
                self.history_saved.emit()
            except Exception:
                pass
        self.results_updated.emit(results)

    def _on_failed(self, err: str) -> None:
        is_cancel = ("取消" in err) or ("cancel" in err.lower())
        self._restore_after_aborted_or_failed_run(err, is_error=not is_cancel)
        if not is_cancel:
            QMessageBox.critical(self, tr("cmp.msg_eval_err_title"), err)

    def _render_results(self) -> None:
        if not self.results:
            if hasattr(self, "ov_state_stack"):
                self.ov_state_stack.setCurrentIndex(0)
            if hasattr(self, "hero_seal"):
                self.hero_seal.set_grade("")
                self.hero_seal.setVisible(False)
            if hasattr(self, "lbl_hero_score"):
                self.lbl_hero_score.setText("")
                self.lbl_hero_score.setVisible(False)
            return
        if hasattr(self, "ov_state_stack"):
            self.ov_state_stack.setCurrentIndex(1)
        ensure_canonical_sample_uids(self.results)
        run_cfg = copy.deepcopy(self._last_run_cfg) if self._last_run_cfg else self._build_eval_cfg()
        if hasattr(self, "lbl_retest_notice"):
            if self._current_is_retest_result:
                tok_rn = get_theme_tokens(get_current_theme())
                self.lbl_retest_notice.setText(tr("cmp.ev_retest_banner"))
                self.lbl_retest_notice.setStyleSheet(
                    f"color:{tok_rn['accent']};background:{tok_rn['accent_soft']};border:1px solid {tok_rn['hairline_strong']};"
                    "padding:1px 8px;font-size:11px;font-weight:600;"
                )
                self.lbl_retest_notice.setVisible(True)
            else:
                self.lbl_retest_notice.setVisible(False)

        summary = generate_plain_summary(self.results, run_cfg)
        self.lbl_headline.setText(summary["headline"])
        self.lbl_headline.setToolTip(summary["headline"])
        bullets_all = [b.rstrip("。.") for b in summary.get("bullets", [])[:2] if b]
        bullets_clean = bullets_all[:1]
        end_punc = "。" if get_ui_language() == "zh" else "."
        bullets_str = (bullets_clean[0] + end_punc) if bullets_clean else ""
        self.lbl_bullets.setText(bullets_str)
        self.lbl_bullets.setToolTip(("  ·  ".join(bullets_all) + end_punc) if bullets_all else "")

        fair_warns = [fw for fw in summary.get("fairness_warnings", []) if fw.get("severity") == "warning"]
        low_src_note = summary.get("source_quality_note")
        if fair_warns:
            extra_n = f" (+{len(fair_warns) - 1})" if len(fair_warns) > 1 else ""
            self.lbl_fairness_banner.setText(f"! {fair_warns[0]['message']}{extra_n}")
            self.lbl_fairness_banner.setToolTip("\n".join(fw["message"] for fw in fair_warns) + "\n→ " + fair_warns[0]["advice"])
            self.lbl_fairness_banner.setVisible(True)
        elif low_src_note:
            self.lbl_fairness_banner.setText(f"ℹ {low_src_note}")
            self.lbl_fairness_banner.setToolTip(str(low_src_note))
            self.lbl_fairness_banner.setVisible(True)
        else:
            self.lbl_fairness_banner.setVisible(False)

        src_rows = [r for r in self.results if r.is_source]
        vc_ranked = sort_results_for_display([r for r in self.results if not r.is_source], run_cfg)
        display_rows = src_rows + vc_ranked
        self._rank_display_rows = display_rows
        src_by_ct = {get_result_content_type(r, run_cfg): r for r in src_rows}
        eligible_vcs = [r for r in vc_ranked if is_result_rank_eligible(r, run_cfg)]
        is_mixed_dom = bool(summary.get("is_mixed_domains"))
        top_ref = eligible_vcs[0] if (eligible_vcs and not is_mixed_dom) else (src_rows[0] if (len(src_rows) == 1 and not vc_ranked and is_result_rank_eligible(src_rows[0], run_cfg)) else None)
        if top_ref is not None and display_total_score(top_ref, run_cfg) is not None:
            top_tot = float(display_total_score(top_ref, run_cfg))
            top_g = display_grade(top_ref, run_cfg)
            self.hero_seal.set_grade(top_g)
            self.hero_seal.setVisible(True)
            self.lbl_hero_score.setText(f"{top_tot:.3f}")
            self.lbl_hero_score.setVisible(True)
        else:
            self.hero_seal.set_grade("")
            self.hero_seal.setVisible(False)
            self.lbl_hero_score.setText("")
            self.lbl_hero_score.setVisible(False)

        t_theme = get_current_theme()
        tok = get_theme_tokens(t_theme)
        is_dark = t_theme == "dark"
        grade_colors = {
            "S": (tok["emerald"], tok["emerald_soft"]),
            "A": (tok["accent"], tok["accent_soft"]),
            "B": (tok["gold"], tok["gold_soft"]),
            "C": (tok["crimson"], tok["crimson_soft"]),
            "N/A": (tok["ink_muted"], tok["inset"]),
        }

        self.tbl_rank.blockSignals(True)
        self.tbl_rank.setRowCount(len(display_rows))
        vc_color_idx = 0
        sidebar_rank_map = {}
        dark_pal = ["#F2581B", "#4ADE80", "#60A5FA", "#FDA4AF", "#C4B5FD", "#2DD4BF", "#FCD34D", "#A1A1AA"]
        pal = dark_pal if is_dark else GOOGLE_PALETTE
        all_cts_disp = {get_result_content_type(r, run_cfg) for r in display_rows if not r.is_source}
        show_ct_badge = len(all_cts_disp) > 1 or ("singing" in all_cts_disp)
        is_single_vc = len(vc_ranked) == 1
        disambig_labels = format_disambiguated_sample_labels(display_rows)
        self._uid_to_result = {}
        for ru in display_rows:
            self._uid_to_result[get_sample_uid(ru)] = ru
        dom_rank_counters: Dict[str, int] = {}
        top_by_ct: Dict[str, SampleEvalResult] = {}
        for er in eligible_vcs:
            top_by_ct.setdefault(get_result_content_type(er, run_cfg), er)
        for row_idx, r in enumerate(display_rows):
            r_uid = get_sample_uid(r)
            r_ct = get_result_content_type(r, run_cfg)
            cov_r = get_result_eval_coverage(r, run_cfg)
            r_elig = bool(cov_r["rank_eligible"])
            disp_tot = display_total_score(r, run_cfg)
            grade_letter = display_grade(r, run_cfg)
            g_fg, g_bg = grade_colors.get(grade_letter, (tok["ink_muted"], tok["inset"]))

            if r.is_source:
                rank_str = tr("cmp.rank_source")
                rank_num = 0
            elif r_elig:
                if is_single_vc:
                    rank_num = 0
                    rank_str = tr("cmp.rank_single")
                else:
                    dom_k = r_ct if is_mixed_dom else "all"
                    dom_rank_counters[dom_k] = dom_rank_counters.get(dom_k, 0) + 1
                    rank_num = dom_rank_counters[dom_k]
                    rank_str = f"#{rank_num}"
            else:
                rank_num = 0
                rank_str = "—"

            color_hex = tok["ink_muted"] if r.is_source else pal[vc_color_idx % len(pal)]
            if not r.is_source:
                vc_color_idx += 1
                if r_elig and not is_single_vc:
                    sidebar_rank_map[str(Path(r.path).resolve())] = (rank_num, rank_str, color_hex)

            same_src_ref = src_by_ct.get(r_ct)
            same_top_ref = top_by_ct.get(r_ct) if is_mixed_dom else top_ref
            rel_info = None
            has_any_src_row = bool(src_rows)
            has_src_input_flag = bool((r.dsp or {}).get("has_source_input")) if "has_source_input" in (r.dsp or {}) else has_any_src_row
            if r.is_source:
                delta_txt = tr("cmp.delta_base_src")
            elif not r_elig or disp_tot is None:
                delta_txt = tr("cmp.delta_no_evidence")
            elif same_src_ref is not None:
                if are_results_comparable(r, same_src_ref, run_cfg):
                    rel_info = r.relative_to_source or classify_relative_to_source(disp_tot, float(same_src_ref.total_score))
                    delta_txt = f"{tr(rel_info['label_key'])} ({rel_info['delta']:+.3f} / {rel_info['retention_pct']:.0f}%)"
                else:
                    delta_txt = tr("cmp.delta_src_incomplete")
            elif has_any_src_row:
                delta_txt = tr("cmp.delta_cross_domain")
            elif has_src_input_flag:
                delta_txt = tr("cmp.delta_src_incomplete")
            elif is_single_vc:
                delta_txt = tr("cmp.delta_no_src")
            elif same_top_ref is not None and are_results_comparable(r, same_top_ref, run_cfg):
                if r is same_top_ref:
                    delta_txt = tr("cmp.delta_base_top")
                else:
                    delta_txt = f"{disp_tot - float(same_top_ref.total_score):+.3f}"
            else:
                delta_txt = tr("cmp.delta_no_src")

            gate_st = str((r.dsp or {}).get("deid_gate_status") or (r.raw_metrics or {}).get("deid_gate_status") or "")
            raw_tot = (r.dsp or {}).get("raw_total_score")
            is_gated = gate_st in ("G1_MILD", "G2_SEVERE")
            gate_badge = (
                tr("cmp.deid_badge_g2") if gate_st == "G2_SEVERE" else tr("cmp.deid_badge_g1")
            ) if is_gated else ""
            ct_prefix = (
                f"[{tr('cmp.type_badge_singing') if r_ct == 'singing' else tr('cmp.type_badge_speech')}] "
                if (show_ct_badge and not r.is_source)
                else ""
            )
            cov_badge = ""
            if not r_elig:
                if cov_r["has_failed_engines"]:
                    cov_badge = tr("cmp.engine_failed_badge")
                elif cov_r["dim_count"] == 0:
                    cov_badge = tr("cmp.no_evidence_badge")
                else:
                    cov_badge = tr("cmp.partial_badge", n=cov_r["dim_count"], m=cov_r["expected_dim_count"])
            badge_tail = f"  [{gate_badge}]" if is_gated else (f"  [{cov_badge}]" if cov_badge else "")
            disp_name = f"{ct_prefix}{r.name}{badge_tail}"

            vals = [
                rank_str,
                disp_name,
                grade_letter,
                _fmt(r.dim_scores.get("naturalness"), 2),
                _fmt(r.dim_scores.get("acoustic"), 2),
                _fmt(r.dim_scores.get("intelligibility"), 2),
                _fmt(r.dim_scores.get("stability"), 2),
                _fmt(disp_tot, 3) if disp_tot is not None else "—",
                delta_txt,
            ]
            dim_keys = [None, None, None, "naturalness", "acoustic", "intelligibility", "stability", None, None]
            for c, val in enumerate(vals):
                item = QTableWidgetItem(val)
                item.setFlags(item.flags() & ~Qt.ItemIsEditable)
                if c != 1:
                    item.setTextAlignment(Qt.AlignCenter)
                if c == 0:
                    item.setData(Qt.UserRole, r_uid)
                if c == 1:
                    item.setIcon(make_rank_badge_icon(color_hex))
                    item.setData(Qt.UserRole, str(r.path))
                    item.setData(Qt.UserRole + 1, r_uid)
                    tip_s = f"{r.name}\n{r.path}"
                    if is_gated and raw_tot is not None:
                        tip_s = tr("cmp.deid_cap_tip", code=gate_st[:2], cap=r.total_score, raw=float(raw_tot)) + "\n" + tip_s
                    item.setToolTip(tip_s)
                    if is_gated:
                        f_g = QFont()
                        f_g.setBold(True)
                        item.setFont(f_g)
                        item.setForeground(QColor(tok["crimson"] if gate_st == "G2_SEVERE" else tok["gold"]))
                if c == 2:
                    f = QFont()
                    f.setBold(True)
                    item.setFont(f)
                    if (
                        rel_info is not None
                        and rel_info.get("source_low_quality")
                        and rel_info.get("tier") in ("enhanced", "preserved", "mild_loss")
                        and grade_letter == "C"
                    ):
                        if rel_info.get("tier") == "mild_loss":
                            item.setForeground(QColor(tok["gold"]))
                            item.setBackground(QColor(tok["gold_soft"]))
                        else:
                            item.setForeground(QColor(tok["ink_sub"]))
                            item.setBackground(QColor(tok["inset"]))
                        gtip = tr(
                            "rel.low_src_grade_tip",
                            src=rel_info["source_score"],
                            tier=tr(rel_info["label_key"]),
                            delta=rel_info["delta"],
                        )
                    else:
                        item.setForeground(QColor(g_fg))
                        item.setBackground(QColor(g_bg))
                        gtip = tr("cmp.grade_tip", g=grade_letter, desc=tr(f"grade.{grade_letter}"))
                    if is_gated and raw_tot is not None:
                        gtip += "\n" + tr("cmp.deid_cap_tip", code=gate_st[:2], cap=r.total_score, raw=float(raw_tot))
                    item.setToolTip(gtip)
                elif c == 7 and is_gated:
                    f = QFont()
                    f.setBold(True)
                    item.setFont(f)
                    item.setForeground(QColor(tok["crimson"] if gate_st == "G2_SEVERE" else tok["gold"]))
                    item.setBackground(QColor(tok["crimson_soft"] if gate_st == "G2_SEVERE" else tok["gold_soft"]))
                    if raw_tot is not None:
                        item.setToolTip(tr("cmp.deid_cap_tip", code=gate_st[:2], cap=r.total_score, raw=float(raw_tot)))
                elif c == 8:
                    f = QFont()
                    f.setBold(True)
                    item.setFont(f)
                    if r.is_source:
                        item.setForeground(QColor(tok["gold"]))
                        item.setBackground(QColor(tok["gold_soft"]))
                        item.setToolTip(tr("cmp.src_tip"))
                    elif rel_info is not None:
                        col_key = str(rel_info.get("color") or "accent")
                        item.setForeground(QColor(tok.get(col_key, tok["accent"])))
                        item.setToolTip(
                            tr(
                                "rel.tip_fmt",
                                src=rel_info["source_score"],
                                tier=tr(rel_info["label_key"]),
                                delta=rel_info["delta"],
                                pct=rel_info["retention_pct"],
                            )
                        )
                elif r.is_source:
                    item.setBackground(QColor(tok["gold_soft"]))
                elif dim_keys[c] is not None and same_src_ref is not None:
                    v_dim = r.dim_scores.get(dim_keys[c])
                    s_dim = same_src_ref.dim_scores.get(dim_keys[c])
                    if v_dim is not None and s_dim is not None:
                        dd = float(v_dim) - float(s_dim)
                        item.setToolTip(tr("cmp.delta_dim_tip", dd=dd))
                        if dd <= -0.35:
                            f = QFont()
                            f.setBold(True)
                            item.setFont(f)
                            item.setForeground(QColor(tok["crimson"]))
                elif r_elig and r is top_ref and c in (0, 1, 7) and not (is_gated and c in (1, 7)):
                    f = QFont()
                    f.setBold(True)
                    item.setFont(f)
                    item.setForeground(QColor(tok["accent"]))
                self.tbl_rank.setItem(row_idx, c, item)
        self.tbl_rank.blockSignals(False)
        self._adjust_rank_table_columns()
        self.vc_list.set_rank_badges(sidebar_rank_map)
        self._apply_smart_rank_layout(len(display_rows))
        if hasattr(self, "btn_copy_card"):
            self.btn_copy_card.setEnabled(bool(display_rows))

        self.cmb_insight_target.blockSignals(True)
        self.cmb_insight_target.clear()
        for r in (vc_ranked if vc_ranked else display_rows):
            ru_id = get_sample_uid(r)
            self.cmb_insight_target.addItem(disambig_labels.get(ru_id, r.name), ru_id)
        self.cmb_insight_target.blockSignals(False)
        self.btn_jump_tl.setEnabled(bool(display_rows))
        if hasattr(self, "btn_ev_jump_tl"):
            self.btn_ev_jump_tl.setEnabled(bool(display_rows))
        self._render_insights_for_selected()

        self._last_radar_highlight = None
        self.radar.plot_results(display_rows)
        self.timeline_widget.plot_timelines(display_rows)
        self.spec_widget.set_results(display_rows)
        self._spec_rendered = False
        if self.res_tabs.currentWidget() is self.spec_widget:
            self.spec_widget.render_selected()
            self._spec_rendered = True

        self.tbl_ab.setRowCount(0)
        ab_pair: Optional[Tuple[SampleEvalResult, SampleEvalResult]] = None
        if len(eligible_vcs) >= 2 and are_results_comparable(eligible_vcs[0], eligible_vcs[1], run_cfg):
            ab_pair = (eligible_vcs[0], eligible_vcs[1])
        elif len(vc_ranked) >= 2:
            ab_pair = (vc_ranked[0], vc_ranked[1])
        if ab_pair is not None:
            ab_rows = compare_pair(ab_pair[0], ab_pair[1], run_cfg)
            self.tbl_ab.setHorizontalHeaderLabels(
                [tr("cmp.ab_col_dim"), ab_pair[0].name, ab_pair[1].name, tr("cmp.ab_col_diff"), tr("cmp.ab_col_verdict")]
            )
            self.tbl_ab.setRowCount(len(ab_rows))
            for i, row in enumerate(ab_rows):
                diff_s = f"{row['diff']:+.3f}" if row["diff"] is not None else "-"
                for c, txt in enumerate([row["dim"], _fmt(row["a"], 3), _fmt(row["b"], 3), diff_s, row["winner"]]):
                    it = QTableWidgetItem(txt)
                    it.setFlags(it.flags() & ~Qt.ItemIsEditable)
                    if c > 0:
                        it.setTextAlignment(Qt.AlignCenter)
                    if c == 4 and row.get("is_win"):
                        it.setForeground(QColor(tok["emerald"]))
                        f = QFont()
                        f.setBold(True)
                        it.setFont(f)
                    self.tbl_ab.setItem(i, c, it)

        self._last_display_rows = list(display_rows)
        self._render_engine_breakdown_table()

        html_parts = []
        for r in display_rows:
            g_l = display_grade(r, run_cfg)
            disp_tot_d = display_total_score(r, run_cfg)
            g_fg_d, g_bg_d = grade_colors.get(g_l, (tok["ink_muted"], tok["inset"]))
            badge = f"<span style='background:{tok['gold_soft']};color:{tok['gold']};border:1px solid {tok['gold_border']};padding:2px 7px;border-radius:10px;font-size:12px;'>{tr('diag.src_badge')}</span> " if r.is_source else ""
            g_badge = f"<span style='background:{g_bg_d};color:{g_fg_d};padding:2px 8px;border-radius:10px;font-size:12px;font-weight:600;'>{tr('diag.grade_badge', g=g_l)}</span>"
            gate_st_d = str((r.dsp or {}).get("deid_gate_status") or "")
            raw_tot_d = (r.dsp or {}).get("raw_total_score")
            gate_pill_d = ""
            if gate_st_d in ("G1_MILD", "G2_SEVERE"):
                gb_bg = tok["crimson_soft"] if gate_st_d == "G2_SEVERE" else tok["gold_soft"]
                gb_fg = tok["crimson"] if gate_st_d == "G2_SEVERE" else tok["gold"]
                gb_lbl = tr("cmp.deid_badge_g2") if gate_st_d == "G2_SEVERE" else tr("cmp.deid_badge_g1")
                raw_part = f" (raw {float(raw_tot_d):.3f})" if raw_tot_d is not None else ""
                gate_pill_d = f" &nbsp;<span style='background:{gb_bg};color:{gb_fg};padding:2px 8px;border-radius:10px;font-size:11.5px;font-weight:700;'>{html_lib.escape(gb_lbl + raw_part)}</span>"
            rel_pill_d = ""
            same_src_d = src_by_ct.get(get_result_content_type(r, run_cfg))
            if not r.is_source and same_src_d is not None and disp_tot_d is not None and are_results_comparable(r, same_src_d, run_cfg):
                rel_d = r.relative_to_source or classify_relative_to_source(disp_tot_d, float(same_src_d.total_score))
                rc_k = str(rel_d.get("color") or "accent")
                rc_fg = tok.get(rc_k, tok["accent"])
                rc_bg = tok.get(f"{rc_k}_soft", tok["accent_soft"])
                rel_pill_d = (
                    f" &nbsp;<span style='background:{rc_bg};color:{rc_fg};padding:2px 8px;"
                    f"border-radius:10px;font-size:11.5px;font-weight:600;'>"
                    f"{html_lib.escape(tr('rel.pill_fmt', tier=tr(rel_d['label_key']), delta=rel_d['delta']))}</span>"
                )
            tot_txt_d = f"{disp_tot_d:.4f}" if disp_tot_d is not None else "N/A"
            html_parts.append(f"<h3 style='color:{tok['ink']};margin-bottom:4px;'>{badge}{html_lib.escape(str(r.name))} &nbsp;{g_badge}{rel_pill_d}{gate_pill_d} &nbsp;<span style='color:{tok['accent']};font-family:Consolas,monospace;'>{tot_txt_d}</span></h3>")
            m = r.raw_metrics
            dsp = r.dsp
            meta_items = [
                tr("diag.meta_dur", v=_fmt(dsp.get("duration_sec"), 1)),
                tr("diag.meta_rms", v=_fmt(dsp.get("active_rms_db", dsp.get("rms_db")), 1)),
                tr("diag.meta_noise", v=_fmt(dsp.get("noise_floor_db"), 1)),
            ]
            if dsp.get("effective_bw98_hz"):
                meta_items.append(tr("diag.meta_bw", v=int(dsp["effective_bw98_hz"])))
            if dsp.get("mid_hnr_db") is not None:
                meta_items.append(tr("diag.meta_midhnr", v=float(dsp["mid_hnr_db"])))
            if dsp.get("wet_smear_pct") is not None:
                meta_items.append(tr("diag.meta_smear", p=float(dsp["wet_smear_pct"]), s=float(dsp.get("wet_smear_sec") or 0.0)))
            if dsp.get("chunk_pumping_index") is not None and float(dsp["chunk_pumping_index"]) > 0:
                meta_items.append(tr("diag.meta_pumping", v=float(dsp["chunk_pumping_index"])))
            if dsp.get("cpps_db") is not None and float(dsp["cpps_db"]) > 0:
                meta_items.append(tr("diag.meta_cpps", v=float(dsp["cpps_db"])))
            rd = m.get("rank_diagnostics") or {}
            if isinstance(rd, dict):
                if float(rd.get("coincidence_penalty") or 0.0) > 0.0:
                    meta_items.append(tr("diag.meta_coincidence", v=float(rd["coincidence_penalty"])))
                if float(rd.get("bottleneck_drag") or 0.0) > 0.0:
                    bdim_key = str(rd.get("bottleneck_dim") or "")
                    bdim_lbl = tr(f"grp.{bdim_key}") if bdim_key in ("naturalness", "acoustic", "intelligibility", "stability") else bdim_key
                    meta_items.append(
                        tr("diag.meta_bottleneck", dim=html_lib.escape(bdim_lbl), v=float(rd["bottleneck_drag"]))
                    )
                if rd.get("outlier_engines"):
                    out_s = html_lib.escape(", ".join(str(x) for x in rd["outlier_engines"]))
                    meta_items.append(tr("diag.meta_outlier", eng=out_s))
            if dsp.get("source_is_video"):
                meta_items.append(
                    tr(
                        "diag.meta_video",
                        c=html_lib.escape(str(dsp.get("source_container") or "VIDEO")),
                        codec=html_lib.escape(str(dsp.get("source_codec") or "")),
                    )
                )
            if dsp.get("f0_dynamic_std_st"):
                meta_items.append(tr("diag.meta_f0d", v=float(dsp["f0_dynamic_std_st"])))
            if m.get("src_speaker_sim") is not None:
                meta_items.append(tr("diag.meta_srcsim", v=float(m["src_speaker_sim"])))
            if m.get("tgt_speaker_sim") is not None:
                meta_items.append(tr("diag.meta_tgtsim", v=float(m["tgt_speaker_sim"])))
            if m.get("wavlm_src_sim") is not None:
                meta_items.append(tr("diag.meta_wavlm_src", v=float(m["wavlm_src_sim"])))
            if m.get("wavlm_tgt_sim") is not None:
                meta_items.append(tr("diag.meta_wavlm_tgt", v=float(m["wavlm_tgt_sim"])))
            if m.get("redimnet2_src_sim") is not None:
                meta_items.append(tr("diag.meta_redimnet2_src", v=float(m["redimnet2_src_sim"])))
            if m.get("redimnet2_tgt_sim") is not None:
                meta_items.append(tr("diag.meta_redimnet2_tgt", v=float(m["redimnet2_tgt_sim"])))
            if m.get("auth_real_prob") is not None:
                meta_items.append(tr("diag.meta_auth", v=float(m["auth_real_prob"]) * 100.0))
            if m.get("aasist3_bonafide_prob") is not None:
                meta_items.append(tr("diag.meta_aasist3", v=float(m["aasist3_bonafide_prob"]) * 100.0))
            if m.get("vj_avg5") is not None:
                vj_mode_s = str(m.get("vj_mode") or "win6s")
                meta_items.append(tr("diag.meta_voicejudge", v=float(m["vj_avg5"]), mode=vj_mode_s))
            if m.get("singmos_mos") is not None:
                meta_items.append(f"SingMOS <b>{float(m['singmos_mos']):.2f}</b>")
            if m.get("sing_rpa_50c") is not None:
                srpa = float(m["sing_rpa_50c"])
                s_rmse = m.get("sing_f0_rmse_st")
                s_brk = m.get("sing_break_pct")
                s_shift = m.get("sing_octave_shift_st")
                sp_parts = [f"RPA±50c <b>{srpa:.1f}%</b>"]
                if s_rmse is not None:
                    sp_parts.append(f"F0-RMSE {float(s_rmse):.2f}st")
                if s_brk is not None:
                    sp_parts.append(f"Break {float(s_brk):.1f}%")
                if s_shift is not None:
                    sp_parts.append(f"Key {float(s_shift):+.0f}st")
                meta_items.append(" · ".join(sp_parts))
            if m.get("prosody_f0_corr") is not None:
                meta_items.append(tr("diag.meta_f0corr", v=float(m["prosody_f0_corr"])))
            if m.get("emotion_label"):
                emo_v = str(m["emotion_label"])
                if get_ui_language() != "zh" and "/" in emo_v:
                    emo_v = emo_v.split("/", 1)[1]
                e_str = tr("diag.meta_emo", v=html_lib.escape(emo_v))
                if m.get("emotion_src_sim") is not None:
                    e_str += tr("diag.meta_emosim", v=float(m["emotion_src_sim"]))
                meta_items.append(e_str)
            if dsp.get("band_low_60_300_pct") is not None:
                meta_items.append(tr("diag.meta_bands", l=dsp.get("band_low_60_300_pct"), m=dsp.get("band_mid_300_3k_pct"), h=dsp.get("band_high_3k_7k5_pct")))
            html_parts.append(f"<p style='color:{tok['ink_sub']};margin-top:0;font-size:12px;'>{' · '.join(meta_items)}</p>")
            if m.get("vj_avg5") is not None:
                _ui_l = get_ui_language()
                _vj_dim_lbls = {
                    "zh": ("自然度", "清晰度", "表现力", "标点停顿", "句内停顿", "专属头"),
                    "ja": ("自然度", "明瞭度", "表現力", "句読点間", "文内間", "専用頭"),
                    "ko": ("자연도", "명료도", "표현력", "문장부호휴지", "문장내휴지", "전용헤드"),
                }.get(_ui_l, ("Nat", "Int", "Exp", "Punct", "InSent", "CustomVC"))
                _vj_dims = list(
                    zip(
                        (
                            "naturalness",
                            "intelligibility",
                            "expressiveness",
                            "punctuation_pause",
                            "in_sentence_pause",
                            "custom_vc",
                        ),
                        _vj_dim_lbls,
                    )
                )
                _vj_pills = []
                for _dk, _dl in _vj_dims:
                    _dv = m.get(f"vj_{_dk}")
                    if _dv is not None:
                        _dd = m.get(f"vj_delta_{_dk}")
                        _ds = f" (Δ{float(_dd):+.2f})" if _dd is not None else ""
                        _vj_pills.append(
                            f"<span style='background:{tok['inset']};color:{tok['ink']};padding:2px 6px;"
                            f"border-radius:6px;font-size:11px;margin-right:4px;'>"
                            f"{_dl} <b>{float(_dv):+.2f}</b>{_ds}</span>"
                        )
                if m.get("vj_delta_vs_ref") is not None:
                    _ref_l = html_lib.escape(str(m.get("vj_ref_label") or "ref"))
                    _vj_pills.append(
                        f"<span style='background:{tok['inset']};color:{tok['accent']};padding:2px 6px;"
                        f"border-radius:6px;font-size:11px;margin-right:4px;'>"
                        f"Δ vs {_ref_l} <b>{float(m['vj_delta_vs_ref']):+.2f}</b> ({html_lib.escape(str(m.get('vj_winner_vs_ref') or ''))})</span>"
                    )
                if m.get("vj_group_vote") is not None:
                    _vj_pills.append(
                        f"<span style='background:{tok['inset']};color:{tok['gold']};padding:2px 6px;"
                        f"border-radius:6px;font-size:11px;'>"
                        f"GRPO <b>{float(m['vj_group_vote']):+.3f}</b></span>"
                    )
                if _vj_pills:
                    html_parts.append(
                        f"<p style='margin-top:-2px;margin-bottom:6px;font-size:11.5px;color:{tok['ink_sub']};'>"
                        f"<b>VoiceJudge ({html_lib.escape(str(m.get('vj_mode') or 'win6s'))})</b>: {' '.join(_vj_pills)}</p>"
                    )
            if dsp.get("multi_track_note"):
                html_parts.append(f"<p style='color:{tok['gold']};margin-top:0;font-size:12px;'>{html_lib.escape(tr('cmp.track_note', note=str(dsp['multi_track_note'])))}</p>")

            if r.asr_text:
                html_parts.append(f"<p style='color:{tok['ink']};'><b>{tr('diag.asr_label')}</b> <code style='background:{tok['inset']};color:{tok['ink']};padding:2px 5px;border-radius:4px;'>{html_lib.escape(str(r.asr_text))}</code></p>")
            if r.asr_diff:
                diff_html = " &nbsp; ".join(
                    f"<span style='background:{tok['crimson_soft']};color:{tok['crimson']};padding:2px 7px;border-radius:10px;font-weight:600;'>{html_lib.escape(str(d))}</span>"
                    for d in r.asr_diff
                )
                html_parts.append(f"<p style='color:{tok['ink']};'><b>{tr('diag.diff_label')}</b> {diff_html}</p>")

            r_ct_d = get_result_content_type(r, self.cfg)
            anoms = detect_timeline_anomalies(
                r,
                content_type=r_ct_d,
                source_ref=None if r.is_source else same_src_d,
            )
            attr_d = r.defect_attribution if (not r.is_source and isinstance(r.defect_attribution, dict)) else None
            has_any_alert = False
            if attr_d is not None:
                m_iss = attr_d.get("model_issues") or []
                u_iss = attr_d.get("unattributed_or_unknown") or []
                m_imp = attr_d.get("model_improved") or []
                s_inh = attr_d.get("source_inherited") or []
                if m_iss:
                    has_any_alert = True
                    m_msgs = localize_diagnostics([str(x.get("message", "")) for x in m_iss])
                    d_li = "".join(f"<li style='color:{tok['crimson']};'>{html_lib.escape(str(d))}</li>" for d in m_msgs)
                    html_parts.append(f"<p style='color:{tok['crimson']};margin-bottom:2px;'><b>{tr('diag.model_issues_label')}</b></p><ul style='margin-top:2px;'>{d_li}</ul>")
                if u_iss:
                    has_any_alert = True
                    u_msgs = localize_diagnostics([str(x.get("message", "")) for x in u_iss])
                    u_li = "".join(f"<li style='color:{tok['gold']};'>{html_lib.escape(str(d))}</li>" for d in u_msgs)
                    html_parts.append(f"<p style='color:{tok['gold']};margin-bottom:2px;'><b>{tr('diag.unattributed_label')}</b></p><ul style='margin-top:2px;'>{u_li}</ul>")
                if m_imp:
                    p_msgs = localize_diagnostics([str(x.get("message", "")) for x in m_imp])
                    p_li = "".join(f"<li style='color:{tok['emerald']};'>{html_lib.escape(str(d))}</li>" for d in p_msgs)
                    html_parts.append(f"<p style='color:{tok['emerald']};margin-bottom:2px;'><b>{tr('diag.model_improved_label')}</b></p><ul style='margin-top:2px;'>{p_li}</ul>")
                if s_inh:
                    has_any_alert = True
                    s_msgs = localize_diagnostics([str(x.get("message", "")) for x in s_inh])
                    s_li = "".join(f"<li style='color:{tok['ink_sub']};'>{html_lib.escape(str(d))}</li>" for d in s_msgs)
                    html_parts.append(f"<p style='color:{tok['ink_sub']};margin-bottom:2px;'><b>{tr('diag.source_inherited_label')}</b></p><ul style='margin-top:2px;'>{s_li}</ul>")
            else:
                loc_diags = localize_diagnostics(r.diagnostics) if r.diagnostics else []
                if loc_diags:
                    has_any_alert = True
                    d_li = "".join(f"<li style='color:{tok['crimson']};'>{html_lib.escape(str(d))}</li>" for d in loc_diags)
                    html_parts.append(f"<p style='color:{tok['ink']};'><b>{tr('diag.alerts_label')}</b></p><ul style='margin-top:2px;'>{d_li}</ul>")
            if anoms:
                li_items = []
                for a in anoms:
                    is_src_anom = a.get("origin") == "source_inherited"
                    a_col = tok["ink_sub"] if is_src_anom else tok["gold"]
                    a_tag = (
                        f" <span style='background:{tok['inset']};color:{tok['ink_sub']};padding:1px 6px;border-radius:6px;font-size:11px;'>"
                        f"{html_lib.escape(tr('diag.anom_src_tag'))}</span>"
                        if is_src_anom
                        else ""
                    )
                    li_items.append(
                        f"<li style='color:{a_col};'><code>{html_lib.escape(str(a['time_range']))}</code> "
                        f"<b>{html_lib.escape(str(a['type']))}</b>{a_tag} ({html_lib.escape(str(a['value']))}) — {html_lib.escape(str(a['hint']))}</li>"
                    )
                html_parts.append(f"<p style='color:{tok['ink']};'><b>{tr('diag.anoms_label')}</b></p><ul style='margin-top:2px;'>{''.join(li_items)}</ul>")
            if not has_any_alert and not anoms:
                html_parts.append(f"<p style='color:{tok['emerald']};'>{tr('diag.clean')}</p>")
            html_parts.append(f"<hr style='border:none;border-top:1px solid {tok['hairline']};'>")
        self.txt_diag.setHtml("".join(html_parts))

    def copy_ai_debug_log(self) -> None:
        if not self.results:
            return
        run_cfg = copy.deepcopy(self._last_run_cfg) if self._last_run_cfg else self._build_eval_cfg()
        md = build_ai_debug_markdown(
            self.results,
            run_cfg,
            ref_text=self._last_ref_text,
            source_path=self._last_source_path,
        )
        QApplication.clipboard().setText(md)
        QMessageBox.information(
            self,
            tr("cmp.msg_copied_title"),
            tr("cmp.msg_copied_body"),
        )

    def _export_badcases(self) -> None:
        if not self.results:
            return
        stamp = datetime.now().strftime("%Y%m%d_%H%M%S")
        out_dir = ROOT_DIR / "results" / f"badcases_{stamp}"
        try:
            res = export_badcase_bundle(self.results, out_dir, top_k=5)
            open_in_file_manager(out_dir)
            QMessageBox.information(
                self,
                tr("cmp.badcases_done_title"),
                tr("cmp.badcases_done_body", n=res["exported_count"], out_dir=res["out_dir"]),
            )
        except Exception as exc:
            QMessageBox.critical(self, tr("cmp.msg_warn_title"), str(exc))

    def export_current(self) -> None:
        if not self.results:
            return
        run_cfg = copy.deepcopy(self._last_run_cfg) if self._last_run_cfg else self._build_eval_cfg()
        stamp = datetime.now().strftime("%Y%m%d_%H%M%S")
        out = export_artifacts(
            self.results,
            run_cfg,
            out_dir=str(ROOT_DIR / "results"),
            prefix=f"eval_report_{stamp}",
            ref_text=self._last_ref_text,
            source_path=self._last_source_path,
        )
        QMessageBox.information(
            self,
            tr("cmp.msg_export_title"),
            tr("cmp.msg_export_body", md=out["md"], xlsx=out["xlsx"], ai=out["ai_debug_md"])
            + "\n"
            + tr("cmp.msg_export_html_line", html=out.get("html", "")),
        )

    def _on_res_tab_changed(self, idx: int) -> None:
        if self.results and not self._spec_rendered and self.res_tabs.widget(idx) is self.spec_widget:
            self.spec_widget.render_selected()
            self._spec_rendered = True

    def _render_engine_breakdown_table(self) -> None:
        display_rows = getattr(self, "_last_display_rows", None) or []
        cols = list(self._score_columns)
        flt = getattr(self, "_eng_filter_key", "all")
        if flt in {"naturalness", "acoustic", "intelligibility", "stability"}:
            cols = [c for c in cols if c.group == flt]

        if not display_rows:
            self.tbl_eng.setRowCount(0)
            return

        theme_name = get_current_theme()
        self.tbl_eng.setIconSize(QSize(18, 18))

        if not getattr(self, "_eng_matrix_vertical", True):
            # Horizontal fallback table
            if display_rows:
                cols = [c for c in cols if any(r.engine_scores.get(c.key) is not None for r in display_rows)] or cols
            loc_cols = [tr_score_col(c.key, c.header, c.tooltip) for c in cols]
            self.tbl_eng.setColumnCount(1 + len(cols))
            self.tbl_eng.setHorizontalHeaderLabels([tr("cmp.eng_sample_col")] + [h for h, _ in loc_cols])
            for idx, (col, (_h, tip)) in enumerate(zip(cols, loc_cols), 1):
                hi = self.tbl_eng.horizontalHeaderItem(idx)
                if hi:
                    hi.setIcon(make_engine_logo_icon(col.key, size=18, theme=theme_name))
                    hi.setToolTip(tip)
            self.tbl_eng.horizontalHeader().setSectionResizeMode(0, QHeaderView.Interactive)
            self.tbl_eng.setColumnWidth(0, 140)
            for c_i in range(1, 1 + len(cols)):
                self.tbl_eng.horizontalHeader().setSectionResizeMode(c_i, QHeaderView.ResizeToContents)
                hdr_item = self.tbl_eng.horizontalHeaderItem(c_i)
                if hdr_item is not None:
                    min_w = max(108, self.tbl_eng.fontMetrics().horizontalAdvance(hdr_item.text()) + 50)
                    if self.tbl_eng.columnWidth(c_i) < min_w:
                        self.tbl_eng.horizontalHeader().setMinimumSectionSize(84)
                        self.tbl_eng.setColumnWidth(c_i, min_w)
            self.tbl_eng.setRowCount(len(display_rows))
            for i, r in enumerate(display_rows):
                it0 = QTableWidgetItem(r.name)
                it0.setFlags(it0.flags() & ~Qt.ItemIsEditable)
                self.tbl_eng.setItem(i, 0, it0)
                for c_i, col in enumerate(cols, 1):
                    it = QTableWidgetItem(_fmt(r.engine_scores.get(col.key), 3))
                    it.setFlags(it.flags() & ~Qt.ItemIsEditable)
                    it.setTextAlignment(Qt.AlignCenter)
                    self.tbl_eng.setItem(i, c_i, it)
            return

        # Transposed Vertical Comparison Matrix: Rows = Grouped Metrics, Cols = [Metric, Sample 1..K, Spread Δ]
        headers = [tr("cmp.eng_col_metric")] + [r.name for r in display_rows] + [tr("cmp.eng_col_delta")]
        self.tbl_eng.setColumnCount(len(headers))
        self.tbl_eng.setHorizontalHeaderLabels(headers)
        self.tbl_eng.horizontalHeader().setSectionResizeMode(0, QHeaderView.Stretch)
        for c_i in range(1, len(headers)):
            self.tbl_eng.horizontalHeader().setSectionResizeMode(c_i, QHeaderView.ResizeToContents)

        # Build rows grouped by dimension category
        rows_spec: List[tuple] = []  # ("hdr", group_key) or ("metric", col_obj, vals, spread)
        last_grp = None
        ordered_cols = sorted(cols, key=lambda c: (["naturalness", "acoustic", "intelligibility", "stability"].index(c.group) if c.group in ["naturalness", "acoustic", "intelligibility", "stability"] else 9))
        for col in ordered_cols:
            vals = [r.engine_scores.get(col.key) for r in display_rows]
            valid_f = [float(v) for v in vals if v is not None]
            if not valid_f:
                continue
            spread = (max(valid_f) - min(valid_f)) if len(valid_f) >= 2 else 0.0
            if flt == "diff" and spread < 0.15:
                continue
            if col.group != last_grp:
                rows_spec.append(("hdr", col.group))
                last_grp = col.group
            rows_spec.append(("metric", col, vals, spread))

        self.tbl_eng.setRowCount(len(rows_spec))
        tok = get_theme_tokens(get_current_theme())
        for row_idx, item in enumerate(rows_spec):
            if item[0] == "hdr":
                grp_lbl = tr(f"grp.{item[1]}")
                it_h = QTableWidgetItem(f"▸ {grp_lbl}")
                f_h = QFont()
                f_h.setBold(True)
                it_h.setFont(f_h)
                it_h.setFlags(it_h.flags() & ~Qt.ItemIsEditable)
                it_h.setBackground(QColor(tok["inset"]))
                it_h.setForeground(QColor(tok["accent"]))
                self.tbl_eng.setItem(row_idx, 0, it_h)
                for c_i in range(1, len(headers)):
                    blank = QTableWidgetItem("")
                    blank.setFlags(blank.flags() & ~Qt.ItemIsEditable)
                    blank.setBackground(QColor(tok["inset"]))
                    self.tbl_eng.setItem(row_idx, c_i, blank)
                continue

            _, col, vals, spread = item
            hdr_name, tip = tr_score_col(col.key, col.header, col.tooltip)
            it_m = QTableWidgetItem(hdr_name)
            it_m.setIcon(make_engine_logo_icon(col.key, size=18, theme=theme_name))
            it_m.setToolTip(tip)
            it_m.setFlags(it_m.flags() & ~Qt.ItemIsEditable)
            self.tbl_eng.setItem(row_idx, 0, it_m)

            valid_f = [float(v) for v in vals if v is not None]
            hi_v = max(valid_f) if len(valid_f) >= 2 else None
            lo_v = min(valid_f) if len(valid_f) >= 2 and spread >= 0.05 else None
            for s_i, val in enumerate(vals, start=1):
                it_v = QTableWidgetItem(_fmt(val, 3))
                it_v.setFlags(it_v.flags() & ~Qt.ItemIsEditable)
                it_v.setTextAlignment(Qt.AlignCenter)
                if val is not None and hi_v is not None and abs(float(val) - hi_v) < 1e-4 and spread >= 0.05:
                    it_v.setBackground(QColor(tok["emerald_soft"]))
                    it_v.setForeground(QColor(tok["emerald"]))
                    f_b = QFont()
                    f_b.setBold(True)
                    it_v.setFont(f_b)
                elif val is not None and lo_v is not None and abs(float(val) - lo_v) < 1e-4:
                    it_v.setBackground(QColor(tok["crimson_soft"]))
                    it_v.setForeground(QColor(tok["crimson"]))
                self.tbl_eng.setItem(row_idx, s_i, it_v)

            it_d = QTableWidgetItem(f"{spread:.3f}" if len(valid_f) >= 2 else "-")
            it_d.setFlags(it_d.flags() & ~Qt.ItemIsEditable)
            it_d.setTextAlignment(Qt.AlignCenter)
            if spread >= 0.30:
                it_d.setForeground(QColor(tok["accent"]))
                f_d = QFont()
                f_d.setBold(True)
                it_d.setFont(f_d)
            self.tbl_eng.setItem(row_idx, len(headers) - 1, it_d)

    def _get_selected_insight_sample(self) -> Optional[SampleEvalResult]:
        if not self.results:
            return None
        uid = str(self.cmb_insight_target.currentData() or "")
        if uid and uid in self._uid_to_result:
            return self._uid_to_result[uid]
        for r in self.results:
            if uid and get_sample_uid(r) == uid:
                return r
        target_name = self.cmb_insight_target.currentText()
        return next((r for r in self.results if r.name == target_name), self.results[0])

    def _render_insights_for_selected(self) -> None:
        if not self.results:
            return
        eval_cfg = self._build_eval_cfg()
        target = self._get_selected_insight_sample()
        if target is None:
            return
        target_ct = get_result_content_type(target, eval_cfg)
        srcs = [r for r in self.results if r.is_source]
        src_by_ct = {get_result_content_type(r, eval_cfg): r for r in srcs}
        vcs = [r for r in self.results if not r.is_source]
        peer = find_closest_comparable_peer(target, vcs, eval_cfg) if not target.is_source else None
        same_src = None if target.is_source else src_by_ct.get(target_ct)

        # Build & populate persistent top Evidence Banner Card (P1-1 / P1-2 / P1-3 / P1-4)
        ev = build_listening_evidence_summary(
            target,
            source=same_src if same_src is not None else (srcs[0] if srcs else None),
            peer=peer,
            cfg=eval_cfg,
            all_candidates=vcs,
        )
        self._active_evidence = ev
        self._active_evidence_target = target
        tok = get_theme_tokens(get_current_theme())
        b_vc = ev["attribution_buckets"]["new_in_vc"]
        b_src = ev["attribution_buckets"]["inherited_from_source"]
        b_unk = ev["attribution_buckets"]["unknown_or_unmeasured"]

        if hasattr(self, "lbl_ev_sample"):
            self.lbl_ev_sample.setText(target.name)
            self.lbl_ev_sample.setStyleSheet(
                f"background:{tok['inset']};color:{tok['ink']};border:1px solid {tok['hairline']};"
                "padding:1px 7px;font-size:11.5px;font-weight:700;"
            )
            self.lbl_ev_verdict.setText(ev["verdict_line"])
            self.lbl_ev_verdict.setToolTip(ev["verdict_line"] + "\n" + ev["next_action"])
            self.lbl_ev_chip_vc.setText(tr("cmp.ev_chip_vc", n=len(b_vc)))
            self.lbl_ev_chip_vc.setStyleSheet(
                f"background:{tok['crimson_soft'] if b_vc else tok['inset']};"
                f"color:{tok['crimson'] if b_vc else tok['ink_muted']};"
                f"border:1px solid {tok['crimson_border'] if b_vc else tok['hairline']};"
                "padding:0px 7px;font-size:10.5px;font-weight:600;"
            )
            self.lbl_ev_chip_src.setText(tr("cmp.ev_chip_src", n=len(b_src)))
            self.lbl_ev_chip_src.setStyleSheet(
                f"background:{tok['inset']};color:{tok['ink_sub']};border:1px solid {tok['hairline']};"
                "padding:0px 7px;font-size:10.5px;font-weight:600;"
            )
            self.lbl_ev_chip_unk.setText(tr("cmp.ev_chip_unk", n=len(b_unk)))
            self.lbl_ev_chip_unk.setStyleSheet(
                f"background:{tok['gold_soft'] if b_unk else tok['inset']};"
                f"color:{tok['gold'] if b_unk else tok['ink_muted']};"
                f"border:1px solid {tok['gold_border'] if b_unk else tok['hairline']};"
                "padding:0px 7px;font-size:10.5px;font-weight:600;"
            )
            seg = ev.get("audition_segment")
            if seg is not None:
                s_lo, s_hi = float(seg["raw_start_sec"]), float(seg["raw_end_sec"])
                self.lbl_ev_seg.setText(tr("cmp.ev_seg_at", s=s_lo, e=s_hi, label=seg["label"]))
                self.lbl_ev_seg.setToolTip(ev["next_action"])
                self.btn_replay_segment.setText(tr("cmp.ev_btn_replay_seg", s=s_lo, e=s_hi))
            else:
                self.lbl_ev_seg.setText(tr("cmp.ev_seg_whole"))
                self.lbl_ev_seg.setToolTip(ev["next_action"])
                self.btn_replay_segment.setText(tr("cmp.ev_btn_replay_full"))
            has_path = bool(target.path)
            self.btn_replay_segment.setEnabled(has_path and not self._eval_running)
            self.btn_ev_jump_tl.setEnabled(has_path and not self._eval_running)
            self.btn_retest_clip.setEnabled((not target.is_source) and has_path and not self._eval_running)
            self.btn_open_blind_pair.setVisible(bool(ev.get("close_peer")))
            self.btn_open_blind_pair.setEnabled(bool(ev.get("close_peer")) and not self._eval_running)

        recs = build_actionable_recommendations(target, source=same_src, peer=peer)

        sev_style = {
            "high": (tok["crimson_soft"], tok["crimson"], tok["crimson_border"]),
            "medium": (tok["gold_soft"], tok["gold"], tok["gold_border"]),
            "strength": (tok["emerald_soft"], tok["emerald"], tok["emerald_border"]),
        }
        cards_html: List[str] = []
        card_bg = tok["inset"] if get_current_theme() == "dark" else tok["surface_alt"]

        # Compact 3-bucket attribution details right above detailed tuning cards
        for b_title, b_list, b_fg in (
            (tr("cmp.ev_chip_vc", n=len(b_vc)), b_vc, tok["crimson"]),
            (tr("cmp.ev_chip_unk", n=len(b_unk)), b_unk, tok["gold"]),
            (tr("cmp.ev_chip_src", n=len(b_src)), b_src, tok["ink_sub"]),
        ):
            if not b_list:
                continue
            loc_list = localize_diagnostics(b_list)
            items_s = "".join(f"<li>{html_lib.escape(str(x))}</li>" for x in loc_list[:4])
            cards_html.append(
                f"<div style='margin-bottom:6px;padding:5px 8px;background:{card_bg};border-left:3px solid {b_fg};'>"
                f"<b style='color:{b_fg};font-size:11px;'>{html_lib.escape(b_title)}</b>"
                f"<ul style='margin:2px 0 0 16px;padding:0;font-size:11px;color:{tok['ink_sub']};'>{items_s}</ul></div>"
            )

        for idx_r, rec in enumerate(recs, start=1):
            bg, fg, bd = sev_style.get(rec.get("severity", "medium"), (tok["surface_alt"], tok["ink_sub"], tok["hairline"]))
            cards_html.append(
                f"<table width='100%' cellspacing='0' cellpadding='0' "
                f"style='margin-bottom:7px;background:{card_bg};border:1px solid {tok['hairline']};'>"
                f"<tr>"
                f"<td width='3' style='background:{fg};'></td>"
                f"<td style='padding:7px 10px;line-height:1.42;'>"
                f"<span style='font-family:Consolas,monospace;color:{tok['ink_muted']};font-size:10.5px;font-weight:700;'>{idx_r:02d}</span>&nbsp; "
                f"<span style='background:{bg};color:{fg};border:1px solid {bd};padding:1px 6px;"
                f"font-size:10.5px;font-weight:600;'>{html_lib.escape(str(rec.get('tag', '')))}</span>"
                f"&nbsp; <b style='color:{tok['ink']};font-size:12px;'>{html_lib.escape(str(rec.get('title', '')))}</b>"
                f" &nbsp;<span style='color:{tok['ink_sub']};font-size:11px;'>({html_lib.escape(str(rec.get('evidence', '')))})</span>"
                f"<br/><span style='color:{tok['ink_sub']};font-size:11.5px;'>→ {html_lib.escape(str(rec.get('action', '')))}</span>"
                f"</td></tr></table>"
            )
        self.txt_insights.setHtml("".join(cards_html))

    def _replay_evidence_segment(self) -> None:
        target = self._active_evidence_target or self._get_selected_insight_sample()
        ev = self._active_evidence
        if target is None or not target.path:
            return
        seg = ev.get("audition_segment") if isinstance(ev, dict) else None
        if isinstance(seg, dict) and (float(seg["raw_end_sec"]) - float(seg["raw_start_sec"])) >= 0.15:
            lo = float(seg["raw_start_sec"])
            hi = float(seg["raw_end_sec"])
            self.loop_range_changed.emit((lo, hi))
            self.seek_play_requested.emit(str(target.path), str(target.name), lo)
        else:
            self.loop_range_changed.emit(None)
            self.seek_play_requested.emit(str(target.path), str(target.name), 0.0)

    def _retest_selected_clip(self) -> None:
        target = self._active_evidence_target or self._get_selected_insight_sample()
        if target is None or target.is_source or not target.path:
            return
        ctype = get_result_content_type(target, self._build_eval_cfg())
        self._start_eval_for_items([(str(target.path), str(target.name), ctype)], is_retest=True)

    def _open_blind_for_close_pair(self) -> None:
        target = self._active_evidence_target or self._get_selected_insight_sample()
        ev = self._active_evidence or {}
        cp = ev.get("close_peer") if isinstance(ev, dict) else None
        if target is None or not isinstance(cp, dict) or not target.path or not cp.get("path"):
            return
        t_ct = str(getattr(target, "content_type", "") or self.get_content_type() or "speech").strip().lower()
        cp_ct = str(cp.get("content_type") or "").strip().lower()
        if not cp_ct:
            cp_path_str = str(cp["path"])
            for r in self.results:
                if str(r.path) == cp_path_str:
                    cp_ct = str(getattr(r, "content_type", "") or "").strip().lower()
                    break
        if cp_ct not in ("speech", "singing"):
            cp_ct = t_ct
        self.open_blind_pair_requested.emit(
            [
                (str(target.path), str(target.name), t_ct),
                (str(cp["path"]), str(cp["name"]), cp_ct),
            ]
        )

    def _jump_to_timeline_for_insight(self) -> None:
        target = self._active_evidence_target or self._get_selected_insight_sample()
        if target is None:
            return
        t_uid = get_sample_uid(target)
        ev = self._active_evidence if (isinstance(self._active_evidence, dict) and self._active_evidence.get("sample_uid") == t_uid) else None
        seg = ev.get("audition_segment") if ev else None
        self.res_tabs.setCurrentWidget(self.timeline_widget)
        if isinstance(seg, dict):
            self.timeline_widget.focus_raw_segment(
                t_uid,
                raw_start_sec=float(seg["raw_start_sec"]),
                raw_end_sec=float(seg["raw_end_sec"]),
                raw_focus_sec=float(seg["raw_focus_sec"]),
                auto_play=True,
            )
        else:
            self.timeline_widget.focus_raw_segment(t_uid, None, None, None, auto_play=True)

    def _on_rank_row_selected(self) -> None:
        if self._syncing_selection or not self._rank_display_rows:
            return
        rows = self.tbl_rank.selectionModel().selectedRows() if self.tbl_rank.selectionModel() else []
        if not rows:
            return
        idx = rows[0].row()
        if not (0 <= idx < len(self._rank_display_rows)):
            return
        r = self._rank_display_rows[idx]
        r_uid = get_sample_uid(r)
        self._syncing_selection = True
        try:
            self.vc_list.select_by_path("" if r.is_source else r.path)
            c_idx = self.cmb_insight_target.findData(r_uid)
            if c_idx >= 0 and self.cmb_insight_target.currentIndex() != c_idx:
                self.cmb_insight_target.setCurrentIndex(c_idx)
        finally:
            self._syncing_selection = False
        vc_cnt = sum(1 for x in self._rank_display_rows if not x.is_source)
        if vc_cnt > 4:
            hl = None if r.is_source else r.name
            if hl != self._last_radar_highlight:
                self._last_radar_highlight = hl
                self.radar.plot_results(self._rank_display_rows, highlight_name=hl)

    def _apply_smart_rank_layout(self, row_count: int) -> None:
        """Compact row density & auto-grow top ranking pane when comparing many samples."""
        row_h = 28 if row_count >= 6 else 34
        self.tbl_rank.verticalHeader().setDefaultSectionSize(row_h)
        if self._rank_expanded:
            return
        avail_h = max(448, self.ov_splitter.height())
        hdr_h = max(30, self.tbl_rank.horizontalHeader().height())
        ideal_top = hdr_h + max(2, row_count) * row_h + 36
        handle_w = self.ov_splitter.handleWidth()
        if row_count >= 6:
            max_top = max(258, min(int(avail_h * 0.65), avail_h - 165 - handle_w))
        else:
            max_top = max(210, min(int(avail_h * 0.52), avail_h - 205))
        top_h = max(142, min(ideal_top, max_top))
        bot_h = max(165 if row_count >= 6 else 200, avail_h - top_h - handle_w)
        self.ov_splitter.setSizes([top_h, bot_h])

    def toggle_expand_rank(self, expanded: Optional[bool] = None) -> None:
        """Toggle 1-click full-height leaderboard mode (hiding bottom radar/insights cleanly)."""
        target = (not self._rank_expanded) if expanded is None else bool(expanded)
        if target == self._rank_expanded:
            return
        self._rank_expanded = target
        self.btn_expand_rank.blockSignals(True)
        self.btn_expand_rank.setChecked(target)
        self.btn_expand_rank.blockSignals(False)
        if target:
            self._saved_ov_splitter_sizes = list(self.ov_splitter.sizes())
            self.ov_bottom_wrap.setVisible(False)
            self.btn_expand_rank.setText(tr("cmp.btn_restore_rank"))
        else:
            self.ov_bottom_wrap.setVisible(True)
            self.btn_expand_rank.setText(tr("cmp.btn_expand_rank"))
            if self._saved_ov_splitter_sizes and sum(self._saved_ov_splitter_sizes) > 0:
                self.ov_splitter.setSizes(self._saved_ov_splitter_sizes)
            else:
                self._apply_smart_rank_layout(len(self._rank_display_rows))
        self._adjust_rank_table_columns()

    def _get_weight_pill_summary(self, results: Optional[List[SampleEvalResult]] = None) -> str:
        src_map = {
            "default": "top.wpill_default",
            "preset:balanced": "top.wpill_balanced",
            "preset:gaming": "top.wpill_gaming",
            "preset:entertainment": "top.wpill_ent",
            "preset:singing": "top.wpill_singing",
            "preset:us_eu_gaming": "top.wpill_us_eu",
            "preset:jp_kr_vtuber": "top.wpill_jp_kr",
            "preset:jp_kr_streaming": "top.wpill_jp_kr",
            "preset:cn_voiceroom": "top.wpill_cn_vr",
            "preset:cn_voice_room": "top.wpill_cn_vr",
            "preset:sea_mobile_voip": "top.wpill_sea",
            "preset:sea_voip": "top.wpill_sea",
            "blind": "top.wpill_blind",
            "saved": "top.wpill_saved",
        }

        def _fmt_dom(w: dict, src_key: str) -> str:
            n = int(round(w.get("naturalness", 0.3) * 100))
            a = int(round(w.get("acoustic", 0.3) * 100))
            i = int(round(w.get("intelligibility", 0.2) * 100))
            s = int(round(w.get("stability", 0.2) * 100))
            lbl = tr(src_map.get(src_key, "top.wpill_manual"))
            return f"{lbl} {n}/{a}/{i}/{s}"

        res_list = results if results is not None else (getattr(self, "results", None) or [])
        if res_list:
            pool = [r for r in res_list if not r.is_source] or list(res_list)
            cts = {get_result_content_type(r, self.cfg) for r in pool}
            if cts == {"singing"}:
                return _fmt_dom(self.get_singing_weights(), getattr(self, "_singing_weight_source", "preset:singing"))
            if cts == {"speech"}:
                return _fmt_dom(self.get_speech_weights(), getattr(self, "_weight_source", "default"))
            if len(cts) > 1:
                sp_s = _fmt_dom(self.get_speech_weights(), getattr(self, "_weight_source", "default"))
                sg_s = _fmt_dom(self.get_singing_weights(), getattr(self, "_singing_weight_source", "preset:singing"))
                return f"{tr('cmp.type_badge_speech')}: {sp_s} | {tr('cmp.type_badge_singing')}: {sg_s}"

        if getattr(self, "_editing_weight_domain", "speech") == "singing":
            return _fmt_dom(self.get_singing_weights(), getattr(self, "_singing_weight_source", "preset:singing"))
        return _fmt_dom(self.get_speech_weights(), getattr(self, "_weight_source", "default"))

    def copy_comparison_card(self, save_file: bool = True):
        """Render a full-length HD comparison image (ALL rows, zero scrollbar), copy to clipboard & optionally save PNG."""
        if not self.results:
            return None, None
        run_cfg = copy.deepcopy(self._last_run_cfg) if self._last_run_cfg else self._build_eval_cfg()
        hl_target = self._get_selected_insight_sample()
        hl_name = hl_target.name if hl_target is not None else (self.cmb_insight_target.currentText() if hasattr(self, "cmb_insight_target") else None)
        pix = render_comparison_card_pixmap(
            self.results,
            run_cfg,
            weight_pill_text=self._get_weight_pill_summary(self.results),
            highlight_name=hl_name or None,
            theme=get_current_theme(),
        )
        cb = QApplication.clipboard()
        if cb is not None:
            mime = QMimeData()
            mime.setImageData(pix.toImage())
            buf = QBuffer()
            buf.open(QIODevice.WriteOnly)
            pix.save(buf, "PNG")
            mime.setData("image/png", buf.data())
            cb.setMimeData(mime)
        saved_path: Optional[Path] = None
        if save_file:
            out_dir = ROOT_DIR / "results"
            out_dir.mkdir(parents=True, exist_ok=True)
            stamp = datetime.now().strftime("%Y%m%d_%H%M%S")
            saved_path = out_dir / f"comparison_card_{stamp}.png"
            pix.save(str(saved_path), "PNG")
        n_rows = len(self._rank_display_rows) or len(self.results)
        self.lbl_status.setText(
            tr("cmp.card_copied_status", n=n_rows, path=saved_path.name if saved_path else "clipboard")
        )
        self.btn_copy_card.setText(tr("cmp.btn_card_copied"))
        QTimer.singleShot(2200, self, lambda: self.btn_copy_card.setText(tr("cmp.btn_copy_card")))
        return pix, saved_path

    def _on_rank_row_double_clicked(self, row: int, _col: int) -> None:
        if 0 <= row < len(self._rank_display_rows):
            r = self._rank_display_rows[row]
            self.play_requested.emit(r.path, r.name)

    def _on_sidebar_sample_selected(self, path: str, _name: str) -> None:
        if self._syncing_selection or not self._rank_display_rows:
            return
        target_res = str(Path(path).resolve()) if path else ""
        self._syncing_selection = True
        selected_r = None
        try:
            for row_idx, r in enumerate(self._rank_display_rows):
                if str(Path(r.path).resolve()) == target_res:
                    selected_r = r
                    self.tbl_rank.blockSignals(True)
                    self.tbl_rank.selectRow(row_idx)
                    self.tbl_rank.blockSignals(False)
                    r_uid = get_sample_uid(r)
                    c_idx = self.cmb_insight_target.findData(r_uid)
                    if c_idx >= 0 and self.cmb_insight_target.currentIndex() != c_idx:
                        self.cmb_insight_target.setCurrentIndex(c_idx)
                    break
        finally:
            self._syncing_selection = False
        if selected_r is not None:
            vc_cnt = sum(1 for x in self._rank_display_rows if not x.is_source)
            if vc_cnt > 4:
                hl = None if selected_r.is_source else selected_r.name
                if hl != self._last_radar_highlight:
                    self._last_radar_highlight = hl
                    self.radar.plot_results(self._rank_display_rows, highlight_name=hl)

    def toggle_sidebar(self) -> None:
        self.set_sidebar_collapsed(not self._sidebar_collapsed)

    def _adjust_rank_table_columns(self) -> None:
        """Size leaderboard columns to localized content while protecting sample name readability on narrow windows."""
        tbl = getattr(self, "tbl_rank", None)
        if tbl is None:
            return
        hdr = tbl.horizontalHeader()
        fm = tbl.fontMetrics()
        row_cnt = tbl.rowCount()

        def _col_text_w(col: int) -> tuple[int, int]:
            from PySide6.QtGui import QFont, QFontMetrics

            hi = tbl.horizontalHeaderItem(col)
            hw = 0
            if hi is not None:
                h_txt = hi.text()
                hf_semi = QFont(hdr.font())
                hf_semi.setWeight(QFont.DemiBold)
                hf_bold = QFont(hdr.font())
                hf_bold.setWeight(QFont.Bold)
                hw = max(
                    QFontMetrics(hf_semi).horizontalAdvance(h_txt),
                    QFontMetrics(hf_bold).horizontalAdvance(h_txt),
                )
            cw = 0
            for r_i in range(row_cnt):
                it = tbl.item(r_i, col)
                if it is not None:
                    cf = it.font() if it.font().family() else tbl.font()
                    cw = max(cw, QFontMetrics(cf).horizontalAdvance(it.text()))
            # Account for QSS bold cell text (col 0 / col 8) when item.font() isn't explicitly bolded.
            if col in (0, 8) and cw > 0:
                bf = QFont(tbl.font())
                bf.setBold(True)
                cw = max(cw, QFontMetrics(bf).horizontalAdvance(max(
                    (tbl.item(r_i, col).text() for r_i in range(row_cnt) if tbl.item(r_i, col) is not None),
                    key=len,
                    default="",
                )))
            return hw, cw

        hw0, cw0 = _col_text_w(0)
        hw2, _ = _col_text_w(2)
        hw7, _ = _col_text_w(7)
        hw8, cw8 = _col_text_w(8)

        # QHeaderView::section uses font-weight: 600; padding: 9px 8px; (+8px margin -> +24px total).
        col_widths = {
            0: max(64, hw0 + 22, cw0 + 26),
            2: max(50, min(68, hw2 + 22)),
            7: max(62, min(78, hw7 + 22)),
            8: max(180, min(252, max(hw8 + 22, cw8 + 26))),
        }
        for c_i in (3, 4, 5, 6):
            hw_c, _ = _col_text_w(c_i)
            col_widths[c_i] = max(62, min(84, hw_c + 22))

        for col, w in col_widths.items():
            hdr.setSectionResizeMode(col, QHeaderView.Fixed)
            tbl.setColumnWidth(col, w)

        _, cw1 = _col_text_w(1)
        min_name_w = max(148, min(200, cw1 + 42))
        fixed_sum = sum(col_widths.values())
        avail = tbl.viewport().width()
        if avail <= 100 or (avail - fixed_sum) >= min_name_w:
            hdr.setSectionResizeMode(1, QHeaderView.Stretch)
        else:
            hdr.setSectionResizeMode(1, QHeaderView.Interactive)
            tbl.setColumnWidth(1, min_name_w)

    def resizeEvent(self, event) -> None:
        super().resizeEvent(event)
        self._adjust_rank_table_columns()

    def showEvent(self, event) -> None:
        super().showEvent(event)
        self._adjust_rank_table_columns()

    def set_sidebar_collapsed(self, collapsed: bool) -> None:
        """Explicitly collapse or expand CompareTab's left parameter sidebar."""
        self._sidebar_collapsed = bool(collapsed)
        self._sidebar.setVisible(not self._sidebar_collapsed)
        self.btn_global_sidebar.setText(tr("cmp.sidebar_expand") if self._sidebar_collapsed else tr("cmp.sidebar_collapse"))
        self.timeline_widget.set_sidebar_collapsed_state(self._sidebar_collapsed)
        self._adjust_rank_table_columns()
        QTimer.singleShot(0, self, self._adjust_rank_table_columns)

    def _open_results_dir(self) -> None:
        open_in_file_manager(ROOT_DIR / "results")

    def load_from_wizard(
        self,
        lang: str,
        source_path: str,
        vc_entries: List[Tuple[str, str]],
        auto_start: bool = False,
    ) -> None:
        """Populate CompareTab directly from Test Wizard with paired source + named VC samples."""
        idx = self.cmb_lang.findData(lang)
        if idx >= 0:
            self.cmb_lang.setCurrentIndex(idx)

        if source_path and Path(source_path).is_file():
            self._set_mode(1)
            self.source_card.set_file(source_path)
        else:
            self._set_mode(2)
            self.source_card.clear()

        self.vc_list.clear()
        self.vc_list.add_named_items([(p, name) for name, p in vc_entries])

        if auto_start and self.vc_list.get_items():
            QTimer.singleShot(120, self, self.start_eval)
