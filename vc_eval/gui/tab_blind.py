"""Tab 3: Double-blind human A/B auditioning + automatic objective-model alignment & weight calibration."""

from __future__ import annotations

import copy
import itertools
import json
import random
import tempfile
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

import yaml
from PySide6.QtCore import Qt, QThread, QTimer, Signal, QUrl
from PySide6.QtGui import QDesktopServices
from PySide6.QtWidgets import (
    QButtonGroup,
    QCheckBox,
    QFileDialog,
    QFrame,
    QHBoxLayout,
    QHeaderView,
    QLabel,
    QMessageBox,
    QProgressBar,
    QPushButton,
    QScrollArea,
    QSizePolicy,
    QSlider,
    QStackedWidget,
    QTableWidget,
    QTableWidgetItem,
    QTextBrowser,
    QVBoxLayout,
    QWidget,
)

from ..blind_web import export_mushra_web_pack
from ..engine import ROOT_DIR
from ..human_aligner import fit_weights_from_votes, suggest_active_blind_pairs
from ..i18n import get_ui_language, tr
from ..mushra import (
    build_mushra_trial,
    import_real_competitor_pack,
    mushra_to_votes_and_mos,
    screen_mushra_assessor,
)
from ..scoring import SampleEvalResult
from .shell import StudioPageHeader
from .styles import get_current_theme, get_theme_tokens
from .widgets import AUDIO_EXTS, HoverGuideButton
from .workers import EvalWorker


def build_blind_before_after_rows(
    eval_cache: Dict[str, dict],
    voted_trials: List[dict],
    old_w: Dict[str, float],
    new_w: Dict[str, float],
) -> List[dict]:
    """Preview sample composite scores and rank changes before vs after applying calibrated weights."""
    dims = ("naturalness", "acoustic", "intelligibility", "stability")

    def _weighted_total(rec: dict, weights: Dict[str, float]) -> float:
        parts = []
        for d in dims:
            v = rec.get(f"dim_{d}")
            w = float(weights.get(d, 0.0) or 0.0)
            if v is not None and w > 0:
                parts.append((w, float(v)))
        if not parts:
            return float(rec.get("total_score") or 0.0)
        wsum = sum(w for w, _ in parts)
        return round(sum(w * v for w, v in parts) / max(1e-8, wsum), 3)

    seen_paths: Dict[str, str] = {}
    for t in voted_trials:
        for pk, nk in (("left_path", "left_name"), ("right_path", "right_name")):
            rp = str(Path(t[pk]).resolve())
            if rp not in seen_paths:
                seen_paths[rp] = str(t[nk])

    rows: List[dict] = []
    for rp, disp_name in seen_paths.items():
        rec = eval_cache.get(rp)
        if rec is None:
            continue
        b_sc = _weighted_total(rec, old_w)
        a_sc = _weighted_total(rec, new_w)
        rows.append({
            "path": rp,
            "name": str(rec.get("name") or disp_name),
            "before_score": b_sc,
            "after_score": a_sc,
            "delta": round(a_sc - b_sc, 3),
        })
    if not rows:
        return []

    by_before = sorted(rows, key=lambda x: (-x["before_score"], x["name"]))
    for rank_i, item in enumerate(by_before, start=1):
        item["before_rank"] = rank_i
    by_after = sorted(rows, key=lambda x: (-x["after_score"], x["name"]))
    for rank_i, item in enumerate(by_after, start=1):
        item["after_rank"] = rank_i
        item["rank_shift"] = item["before_rank"] - item["after_rank"]
    return by_after


class BlindCalibrationTab(QWidget):
    play_requested = Signal(str, str)
    toggle_play_requested = Signal()
    weights_calibrated = Signal(dict)
    blind_finished_requested = Signal()
    calibration_completed = Signal(dict)
    calibration_failed = Signal(str)
    calibration_state_changed = Signal()

    def __init__(
        self,
        cfg: dict,
        get_compare_items_fn,
        get_engines_fn,
        get_language_fn=None,
        parent=None,
        get_content_type_fn=None,
        get_voip_profile_fn=None,
        get_whisper_model_fn=None,
        get_voicejudge_mode_fn=None,
        get_domain_weights_fn=None,
        is_compare_running_fn=None,
    ) -> None:
        super().__init__(parent)
        self.setProperty("pageRoot", True)
        self.cfg = cfg
        self.get_compare_items_fn = get_compare_items_fn
        self.get_engines_fn = get_engines_fn
        self.get_language_fn = get_language_fn or (lambda: "zh")
        self.get_content_type_fn = get_content_type_fn or (lambda: "speech")
        self.get_voip_profile_fn = get_voip_profile_fn or (lambda: "off")
        self.get_whisper_model_fn = get_whisper_model_fn or (lambda: "small")
        self.get_voicejudge_mode_fn = get_voicejudge_mode_fn or (
            lambda: str(self.cfg.get("runtime", {}).get("voicejudge_mode", "win6s")).strip().lower() or "win6s"
        )
        self.get_domain_weights_fn = get_domain_weights_fn
        self.is_compare_running_fn = is_compare_running_fn or (lambda: False)

        # Each trial: {left_path, left_name, right_path, right_name, vote: None|'A'|'B'|'TIE'}
        self.eval_mode: str = "ab"  # 'ab' | 'mushra'
        self.mushra_rating_style: str = "5level"  # '5level' | 'slider100'
        self.mushra_orthogonal_2d: bool = False
        self._workflow_mode: bool = False
        self.trials: List[dict] = []
        self.mushra_trials: List[dict] = []
        self._mushra_sliders: Dict[str, Tuple[object, QLabel]] = {}
        self._mushra_tmp_dir: Optional[tempfile.TemporaryDirectory] = None
        self.cur_idx: int = 0
        self.eval_cache: Dict[str, dict] = {}
        self._eval_cache_by_domain: Dict[str, Dict[str, dict]] = {"speech": {}, "singing": {}}
        self.last_fit: Optional[dict] = None
        self._last_fit_mode: Optional[str] = None
        self._last_fit_eligible: bool = False
        self._last_fit_content_type: str = "speech"
        self._calibrating: bool = False
        self._calib_seq: int = 0
        self._active_calib_seq: int = 0
        self._active_calib_mode: Optional[str] = None
        self._active_calib_ctype: Optional[str] = None
        self._last_reliability_stats: Optional[Dict[str, Any]] = None
        self.worker: Optional[EvalWorker] = None
        self._active_playing_path: str = ""

        self._build_ui()

    @staticmethod
    def _norm_content_type(val: Any) -> Optional[str]:
        s = str(val or "").strip().lower()
        return s if s in ("speech", "singing") else None

    def _get_cached_record_for_domain(self, resolved_path: str, ctype: str) -> Optional[dict]:
        ct = self._norm_content_type(ctype) or "speech"
        dom_hit = self._eval_cache_by_domain.get(ct, {}).get(resolved_path)
        if dom_hit is not None:
            return dom_hit
        legacy = self.eval_cache.get(resolved_path)
        if isinstance(legacy, dict):
            leg_ct = self._norm_content_type(legacy.get("content_type"))
            if leg_ct is None or leg_ct == ct:
                return legacy
        return None

    def _get_domain_eval_cache_map(self, ctype: str) -> Dict[str, dict]:
        ct = self._norm_content_type(ctype) or "speech"
        merged: Dict[str, dict] = {}
        for k, rec in self.eval_cache.items():
            if not isinstance(rec, dict):
                continue
            leg_ct = self._norm_content_type(rec.get("content_type"))
            if leg_ct is None or leg_ct == ct:
                merged[k] = rec
        merged.update(self._eval_cache_by_domain.get(ct, {}))
        return merged

    def _resolve_active_blind_content_type(self) -> str:
        """Resolve canonical content_type ('speech' | 'singing' | 'mixed') for active blind trials."""
        explicit: set[str] = set()
        if self.eval_mode == "mushra":
            for mt in self.mushra_trials:
                for st in mt.get("stimuli") or []:
                    if st.get("is_anchor") or st.get("is_reference"):
                        continue
                    ct = self._norm_content_type(st.get("content_type"))
                    if ct:
                        explicit.add(ct)
        else:
            voted = [t for t in self.trials if t.get("vote") is not None]
            pool = voted if voted else self.trials
            for t in pool:
                for ck in ("left_content_type", "right_content_type"):
                    ct = self._norm_content_type(t.get(ck))
                    if ct:
                        explicit.add(ct)
        if len(explicit) > 1:
            return "mixed"
        if len(explicit) == 1:
            return next(iter(explicit))
        return self._norm_content_type(self.get_content_type_fn()) or "speech"

    def get_last_fit_content_type(self) -> str:
        return self._norm_content_type(self._last_fit_content_type) or "speech"

    def on_content_type_changed(self, _ctype: Optional[str] = None) -> None:
        """Invalidate domain-dependent calibration and any stale in-flight worker when top content type changes."""
        active_ct = self._resolve_active_blind_content_type()
        if self._calibrating and self._active_calib_ctype and active_ct != self._active_calib_ctype:
            self._calib_seq += 1
            self._calibrating = False
            self._active_calib_seq = 0
            self._active_calib_mode = None
            self._active_calib_ctype = None
            if hasattr(self, "progress"):
                self.progress.setVisible(False)
            if hasattr(self, "btn_reveal"):
                self.btn_reveal.setEnabled(self._has_current_mode_ratings())
            self.calibration_state_changed.emit()
        if self.last_fit and active_ct != self._last_fit_content_type:
            self._invalidate_calibration()

    def cache_eval_results(self, results: List[SampleEvalResult], content_type: Optional[str] = None) -> None:
        """Reuse already-computed objective results from Tab 1 / Tab 2 while isolating speech vs singing."""
        fallback_ct = self._norm_content_type(content_type) or self._norm_content_type(self.get_content_type_fn()) or "speech"
        for r in results:
            ct = self._norm_content_type(getattr(r, "content_type", None)) or fallback_ct
            rec = {
                "name": r.name,
                "path": r.path,
                "content_type": ct,
                "total_score": r.total_score,
                "is_source": r.is_source,
                "dsp_metallic_harshness_index": r.dsp.get("metallic_harshness_index"),
                "dsp_deid_gate_cap": r.dsp.get("deid_gate_cap"),
            }
            for k, v in r.dim_scores.items():
                rec[f"dim_{k}"] = v
            for k, v in r.engine_scores.items():
                rec[f"eng_{k}"] = v
            rp = str(Path(r.path).resolve())
            self._eval_cache_by_domain.setdefault(ct, {})[rp] = rec
            self.eval_cache[rp] = rec

    def _build_ui(self) -> None:
        outer = QVBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)
        outer.setSpacing(0)

        self.page_header = StudioPageHeader(tr("blind.title"), tr("blind.page_sub"))
        self.btn_guide = HoverGuideButton("blind")
        self.btn_ai_pack = QPushButton(tr("blind.ai_pack"))
        self.btn_ai_pack.setObjectName("MiniBtn")
        self.btn_ai_pack.setFixedHeight(30)
        self.btn_ai_pack.clicked.connect(self._open_ai_pack)
        self.page_header.add_action(self.btn_ai_pack)
        self.page_header.add_action(self.btn_guide)
        outer.addWidget(self.page_header)

        self._page_scroll = QScrollArea()
        self._page_scroll.setWidgetResizable(True)
        self._page_scroll.setFrameShape(QFrame.NoFrame)
        self._page_scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        outer.addWidget(self._page_scroll, 1)

        page_host = QWidget()
        lay = QVBoxLayout(page_host)
        lay.setContentsMargins(20, 14, 20, 14)
        lay.setSpacing(12)

        # Top Source Import & Mode Bar (2 compact rows so 1280x720 fits cleanly across 4 langs)
        top = QFrame()
        top.setObjectName("Card")
        top.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Maximum)
        top_v = QVBoxLayout(top)
        top_v.setContentsMargins(12, 8, 12, 8)
        top_v.setSpacing(6)

        tl1 = QHBoxLayout()
        tl1.setSpacing(8)
        seg = QFrame()
        seg.setObjectName("SegmentedWrap")
        seg.setFixedHeight(32)
        sgl = QHBoxLayout(seg)
        sgl.setContentsMargins(2, 2, 2, 2)
        sgl.setSpacing(2)
        self.btn_mode_ab = QPushButton(tr("blind.mode_ab"))
        self.btn_mode_ab.setObjectName("ModeBtn")
        self.btn_mode_ab.setCheckable(True)
        self.btn_mode_ab.setChecked(True)
        self.btn_mode_ab.setFixedHeight(26)
        self.btn_mode_ab.clicked.connect(lambda: self.set_eval_mode("ab"))
        self.btn_mode_mushra = QPushButton(tr("blind.mode_mushra"))
        self.btn_mode_mushra.setObjectName("ModeBtn")
        self.btn_mode_mushra.setCheckable(True)
        self.btn_mode_mushra.setFixedHeight(26)
        self.btn_mode_mushra.clicked.connect(lambda: self.set_eval_mode("mushra"))
        mgrp = QButtonGroup(self)
        mgrp.addButton(self.btn_mode_ab, 0)
        mgrp.addButton(self.btn_mode_mushra, 1)
        sgl.addWidget(self.btn_mode_ab)
        sgl.addWidget(self.btn_mode_mushra)

        self.btn_from_cmp = QPushButton(tr("blind.btn_from_cmp"))
        self.btn_from_cmp.setObjectName("TonalBtn")
        self.btn_from_cmp.clicked.connect(self._load_from_compare)
        self.btn_active_pick = QPushButton(tr("blind.btn_active_pick"))
        self.btn_active_pick.setObjectName("MiniBtn")
        self.btn_active_pick.clicked.connect(self._load_active_disputed_pairs)
        tl1.addWidget(seg)
        tl1.addWidget(self.btn_from_cmp)
        tl1.addWidget(self.btn_active_pick)
        tl1.addStretch(1)

        tl2 = QHBoxLayout()
        tl2.setSpacing(8)
        self._lbl_import_row = QLabel(tr("blind.import_lbl"))
        self._lbl_import_row.setObjectName("SectionTitle")
        self.btn_from_dirs = QPushButton(tr("blind.btn_from_dirs"))
        self.btn_from_dirs.clicked.connect(self._load_from_two_dirs)
        self.btn_import_pack = QPushButton(tr("blind.btn_import_pack"))
        self.btn_import_pack.setObjectName("MiniBtn")
        self.btn_import_pack.clicked.connect(self._import_competitor_pack_dialog)
        self.btn_export_web_mushra = QPushButton(tr("blind.mushra_export_web"))
        self.btn_export_web_mushra.setObjectName("MiniBtn")
        self.btn_export_web_mushra.clicked.connect(self._export_web_mushra_dialog)
        self.chk_mid_anchor = QCheckBox(tr("blind.chk_mid_anchor"))
        self.chk_mid_anchor.setChecked(False)
        tl2.addWidget(self._lbl_import_row)
        tl2.addWidget(self.btn_from_dirs)
        tl2.addWidget(self.btn_import_pack)
        tl2.addWidget(self.btn_export_web_mushra)
        tl2.addWidget(self.chk_mid_anchor)
        tl2.addStretch(1)

        top_v.addLayout(tl1)
        top_v.addLayout(tl2)
        lay.addWidget(top)

        # Middle Blind / MUSHRA Audition Card
        aud = QFrame()
        aud.setObjectName("Card")
        aud.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Maximum)
        al = QVBoxLayout(aud)
        al.setContentsMargins(16, 10, 16, 10)
        al.setSpacing(8)

        nav = QHBoxLayout()
        self.lbl_q = QLabel(tr("blind.empty_q"))
        self.lbl_q.setObjectName("KpiTitle")
        self.lbl_q.setWordWrap(True)
        self.lbl_q.setSizePolicy(QSizePolicy.Ignored, QSizePolicy.Preferred)
        self.btn_prev = QPushButton(tr("blind.btn_prev"))
        self.btn_prev.setEnabled(False)
        self.btn_prev.clicked.connect(lambda: self._goto(self.cur_idx - 1))
        self.btn_next = QPushButton(tr("blind.btn_next"))
        self.btn_next.setEnabled(False)
        self.btn_next.clicked.connect(lambda: self._goto(self.cur_idx + 1))
        nav.addWidget(self.lbl_q, 1)
        nav.addWidget(self.btn_prev)
        nav.addWidget(self.btn_next)
        al.addLayout(nav)

        self.aud_stack = QStackedWidget()

        # Page 0: Classic A/B Blind Audition
        ab_page = QWidget()
        ab_l = QVBoxLayout(ab_page)
        ab_l.setContentsMargins(0, 0, 0, 0)
        ab_l.setSpacing(10)
        play_row = QHBoxLayout()
        play_row.setSpacing(12)
        self.btn_play_a = QPushButton(tr("blind.btn_play_a"))
        self.btn_play_a.setObjectName("TonalBtn")
        self.btn_play_a.setFixedHeight(40)
        self.btn_play_a.setEnabled(False)
        self.btn_play_a.clicked.connect(lambda: self.play_or_toggle_side("left"))

        self.btn_play_b = QPushButton(tr("blind.btn_play_b"))
        self.btn_play_b.setObjectName("TonalBtn")
        self.btn_play_b.setFixedHeight(40)
        self.btn_play_b.setEnabled(False)
        self.btn_play_b.clicked.connect(lambda: self.play_or_toggle_side("right"))

        play_row.addWidget(self.btn_play_a)
        play_row.addWidget(self.btn_play_b)
        ab_l.addLayout(play_row)

        vote_row = QHBoxLayout()
        vote_row.setSpacing(12)
        self.btn_vote_a = QPushButton(tr("blind.vote_a"))
        self.btn_vote_a.setObjectName("PrimaryBtn")
        self.btn_vote_a.setFixedHeight(38)
        self.btn_vote_a.setEnabled(False)
        self.btn_vote_a.clicked.connect(lambda: self._vote("A"))

        self.btn_vote_tie = QPushButton(tr("blind.vote_tie"))
        self.btn_vote_tie.setFixedHeight(38)
        self.btn_vote_tie.setEnabled(False)
        self.btn_vote_tie.clicked.connect(lambda: self._vote("TIE"))

        self.btn_vote_b = QPushButton(tr("blind.vote_b"))
        self.btn_vote_b.setObjectName("PrimaryBtn")
        self.btn_vote_b.setFixedHeight(38)
        self.btn_vote_b.setEnabled(False)
        self.btn_vote_b.clicked.connect(lambda: self._vote("B"))

        vote_row.addWidget(self.btn_vote_a)
        vote_row.addWidget(self.btn_vote_tie)
        vote_row.addWidget(self.btn_vote_b)
        ab_l.addLayout(vote_row)
        self.aud_stack.addWidget(ab_page)

        # Page 1: ITU-R BS.1534 MUSHRA 0-100 Multi-Stimulus Slider Panel
        mu_page = QWidget()
        mu_l = QVBoxLayout(mu_page)
        mu_l.setContentsMargins(0, 0, 0, 0)
        mu_l.setSpacing(6)
        mu_hdr = QHBoxLayout()
        self.mushra_scale_lbl = QLabel(tr("blind.mushra_scale_5"))
        self.mushra_scale_lbl.setObjectName("SubHint")
        self.mushra_scale_lbl.setWordWrap(True)
        self.mushra_scale_lbl.setSizePolicy(QSizePolicy.Ignored, QSizePolicy.Preferred)
        self.btn_mushra_style_5 = QPushButton(tr("blind.mushra_style_5"))
        self.btn_mushra_style_5.setObjectName("MiniBtn")
        self.btn_mushra_style_5.setCheckable(True)
        self.btn_mushra_style_5.setChecked(True)
        self.btn_mushra_style_5.setMinimumWidth(118)
        self.btn_mushra_style_5.clicked.connect(lambda: self.set_mushra_rating_style("5level"))
        self.btn_mushra_style_100 = QPushButton(tr("blind.mushra_style_100"))
        self.btn_mushra_style_100.setObjectName("MiniBtn")
        self.btn_mushra_style_100.setCheckable(True)
        self.btn_mushra_style_100.setMinimumWidth(112)
        self._mushra_style_grp = QButtonGroup(self)
        self._mushra_style_grp.setExclusive(True)
        self._mushra_style_grp.addButton(self.btn_mushra_style_5)
        self._mushra_style_grp.addButton(self.btn_mushra_style_100)
        self.btn_mushra_style_100.clicked.connect(lambda: self.set_mushra_rating_style("slider100"))
        self.btn_mushra_2d = QPushButton(tr("blind.mushra_2d_btn"))
        self.btn_mushra_2d.setObjectName("MiniBtn")
        self.btn_mushra_2d.setCheckable(True)
        self.btn_mushra_2d.setChecked(False)
        self.btn_mushra_2d.setMinimumWidth(168)
        self.btn_mushra_2d.toggled.connect(self.set_mushra_orthogonal_2d)
        self.btn_mushra_ref = QPushButton(tr("blind.mushra_play_ref"))
        self.btn_mushra_ref.setObjectName("MiniBtn")
        self.btn_mushra_ref.setVisible(False)
        self.btn_mushra_ref.clicked.connect(self._play_mushra_reference)
        mu_hdr.addWidget(self.mushra_scale_lbl, 1)
        mu_hdr.addWidget(self.btn_mushra_2d)
        mu_hdr.addWidget(self.btn_mushra_style_5)
        mu_hdr.addWidget(self.btn_mushra_style_100)
        mu_hdr.addWidget(self.btn_mushra_ref)
        mu_l.addLayout(mu_hdr)

        self.mushra_scroll = QScrollArea()
        self.mushra_scroll.setWidgetResizable(True)
        self.mushra_scroll.setFrameShape(QFrame.NoFrame)
        self.mushra_scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self.mushra_scroll.setFixedHeight(196)
        self.mushra_rows_host = QWidget()
        self.mushra_rows_lay = QVBoxLayout(self.mushra_rows_host)
        self.mushra_rows_lay.setContentsMargins(4, 4, 4, 4)
        self.mushra_rows_lay.setSpacing(6)
        self.mushra_scroll.setWidget(self.mushra_rows_host)
        mu_l.addWidget(self.mushra_scroll)

        mu_foot = QHBoxLayout()
        self.lbl_mh = QLabel(tr("blind.mushra_hint_5"))
        self.lbl_mh.setObjectName("SubHint")
        self.lbl_mh.setWordWrap(True)
        self.lbl_mh.setSizePolicy(QSizePolicy.Ignored, QSizePolicy.Preferred)
        self.btn_mushra_save_next = QPushButton(tr("blind.mushra_save_next"))
        self.btn_mushra_save_next.setObjectName("PrimaryBtn")
        self.btn_mushra_save_next.setFixedHeight(32)
        self.btn_mushra_save_next.setEnabled(False)
        self.btn_mushra_save_next.clicked.connect(self._save_mushra_and_next)
        mu_foot.addWidget(self.lbl_mh, 1)
        mu_foot.addWidget(self.btn_mushra_save_next)
        mu_l.addLayout(mu_foot)
        self.aud_stack.addWidget(mu_page)

        al.addWidget(self.aud_stack)
        self.aud_stack.setMaximumHeight(104)
        lay.addWidget(aud)

        # Reveal & Calibrate Action Row
        self._reveal_bar = QWidget()
        act = QHBoxLayout(self._reveal_bar)
        act.setContentsMargins(0, 0, 0, 0)
        act.setSpacing(10)
        self.btn_reveal = QPushButton(tr("blind.btn_reveal"))
        self.btn_reveal.setObjectName("SuccessBtn")
        self.btn_reveal.setFixedHeight(36)
        self.btn_reveal.setEnabled(False)
        self.btn_reveal.clicked.connect(self._start_reveal_and_calibrate)

        self.btn_apply = QPushButton(tr("blind.btn_apply"))
        self.btn_apply.setObjectName("TonalBtn")
        self.btn_apply.setFixedHeight(36)
        self.btn_apply.setEnabled(False)
        self.btn_apply.clicked.connect(self._apply_calibrated_weights)
        act.addWidget(self.btn_reveal)
        act.addWidget(self.btn_apply)
        act.addStretch(1)
        lay.addWidget(self._reveal_bar)

        self.progress = QProgressBar()
        self.progress.setVisible(False)
        lay.addWidget(self.progress)

        # Results split: left = revealed trials card, right = model alignment & calibration card
        bot = QHBoxLayout()
        bot.setSpacing(12)
        tbl_card = QFrame()
        tbl_card.setObjectName("Card")
        tcl = QVBoxLayout(tbl_card)
        tcl.setContentsMargins(0, 0, 0, 0)
        self.tbl_trials = QTableWidget(0, 4)
        self.tbl_trials.setProperty("frameless", True)
        self.tbl_trials.setHorizontalHeaderLabels(tr("blind.tbl_hdrs").split("|"))
        self.tbl_trials.verticalHeader().setVisible(False)
        self.tbl_trials.verticalHeader().setDefaultSectionSize(34)
        self.tbl_trials.setAlternatingRowColors(True)
        self.tbl_trials.setMinimumHeight(224)
        self.tbl_trials.setSelectionBehavior(QTableWidget.SelectRows)
        self.tbl_trials.setSelectionMode(QTableWidget.SingleSelection)
        self.tbl_trials.horizontalHeader().setSectionResizeMode(QHeaderView.Stretch)
        self.tbl_trials.horizontalHeader().setSectionResizeMode(0, QHeaderView.Fixed)
        self.tbl_trials.setColumnWidth(0, 62)
        self.tbl_trials.cellClicked.connect(lambda row, _col: self._goto(row))
        tcl.addWidget(self.tbl_trials)

        cal_card = QFrame()
        cal_card.setObjectName("Card")
        ccl = QVBoxLayout(cal_card)
        ccl.setContentsMargins(10, 8, 10, 8)
        self.txt_cal = QTextBrowser()
        self.txt_cal.setStyleSheet("border: none; background: transparent;")
        self.txt_cal.setMinimumHeight(224)
        self.txt_cal.setHtml(tr("blind.idle_html"))
        ccl.addWidget(self.txt_cal)

        bot.addWidget(tbl_card, 1)
        bot.addWidget(cal_card, 1)
        lay.addLayout(bot, 1)
        self._page_scroll.setWidget(page_host)

    def _open_ai_pack(self) -> None:
        from ..ai_judge.listening import TEMPLATE
        if not TEMPLATE.exists() or not QDesktopServices.openUrl(QUrl.fromLocalFile(str(TEMPLATE))):
            QMessageBox.warning(self, "Voice Eval Lab", str(TEMPLATE))

    def _load_active_disputed_pairs(self) -> None:
        cur_ct = self._norm_content_type(self.get_content_type_fn()) or "speech"
        dom_map = self._get_domain_eval_cache_map(cur_ct)
        if len(dom_map) < 2:
            QMessageBox.information(self, tr("blind.btn_active_pick"), tr("blind.active_none"))
            return
        voted_existing = [(t["left_path"], t["right_path"], t["vote"]) for t in self.trials if t.get("vote")]
        picks = suggest_active_blind_pairs(list(dom_map.values()), existing_votes=voted_existing, top_k=8)
        if not picks:
            QMessageBox.information(self, tr("blind.btn_active_pick"), tr("blind.active_none"))
            return
        pairs = [((pk["left_path"], pk["left_name"], cur_ct), (pk["right_path"], pk["right_name"], cur_ct)) for pk in picks]
        self._init_trials(pairs)
        tok = get_theme_tokens(get_current_theme())
        self.txt_cal.setHtml(
            f"<p style='color:{tok['emerald']};font-weight:600;'>{tr('blind.active_picked', n=len(pairs))}</p>"
            + "".join(
                f"<div style='font-size:12px;color:{tok['ink_sub']};'>• #{i+1} ({pk['reason']})</div>"
                for i, pk in enumerate(picks)
            )
        )

    def apply_theme(self, _theme: Optional[str] = None) -> None:
        if self.eval_mode == "mushra" and self.mushra_trials:
            self._render_current_mushra_sliders()
        if self.last_fit:
            self._finish_calibration()
        elif not self.trials and not self.mushra_trials:
            tok = get_theme_tokens(get_current_theme())
            self.txt_cal.setHtml(f"<div style='color:{tok['ink_sub']};'>{tr('blind.idle_html')}</div>")

    def set_workflow_mode(self, enabled: bool) -> None:
        """Streamline BlindCalibrationTab when embedded inside Step 2 of the Quality pipeline."""
        self._workflow_mode = bool(enabled)
        if hasattr(self, "page_header"):
            self.page_header.setVisible(not enabled)
        self.btn_from_cmp.setVisible(not enabled)
        self._lbl_import_row.setVisible(not enabled)
        self.btn_from_dirs.setVisible(not enabled)
        self._reveal_bar.setVisible(not enabled)

    def can_apply_calibration(self) -> bool:
        """Return True only when the active mode has a current, gate-approved calibration fit."""
        return bool(
            self.last_fit
            and self._last_fit_eligible
            and self._last_fit_mode == self.eval_mode
            and not self._calibrating
        )

    def is_calibrating(self) -> bool:
        return bool(self._calibrating)

    def _has_current_mode_ratings(self) -> bool:
        if self.eval_mode == "mushra":
            return any(bool(x.get("rated")) for x in self.mushra_trials)
        return any(x.get("vote") is not None for x in self.trials)

    def _invalidate_calibration(self) -> None:
        self._calib_seq += 1
        had_state = bool(self.last_fit or self._last_fit_eligible or self._last_fit_mode or self._calibrating)
        self.last_fit = None
        self._last_fit_mode = None
        self._last_fit_eligible = False
        if self._calibrating:
            self._calibrating = False
            self._active_calib_seq = 0
            self._active_calib_mode = None
            self._active_calib_ctype = None
            if hasattr(self, "progress"):
                self.progress.setVisible(False)
            if hasattr(self, "btn_reveal"):
                self.btn_reveal.setEnabled(self._has_current_mode_ratings())
        if hasattr(self, "btn_apply"):
            self.btn_apply.setEnabled(False)
        if had_state and hasattr(self, "txt_cal"):
            tok = get_theme_tokens(get_current_theme())
            self.txt_cal.setHtml(f"<div style='color:{tok['ink_sub']};'>{tr('blind.idle_html')}</div>")
        if had_state:
            self.calibration_state_changed.emit()

    def set_mushra_rating_style(self, style: str) -> None:
        """Toggle between 5-Level Quick Buttons ('5level') and 0-100 Precision Slider ('slider100')."""
        s = "slider100" if str(style).strip().lower() == "slider100" else "5level"
        changed = s != self.mushra_rating_style
        self.mushra_rating_style = s
        if changed:
            self._invalidate_calibration()
        self.btn_mushra_style_5.blockSignals(True)
        self.btn_mushra_style_100.blockSignals(True)
        self.btn_mushra_style_5.setChecked(s == "5level")
        self.btn_mushra_style_100.setChecked(s == "slider100")
        self.btn_mushra_style_5.blockSignals(False)
        self.btn_mushra_style_100.blockSignals(False)
        for b in (self.btn_mushra_style_5, self.btn_mushra_style_100):
            b.style().unpolish(b)
            b.style().polish(b)
        self.mushra_scale_lbl.setText(tr("blind.mushra_scale_5") if s == "5level" else tr("blind.mushra_scale_lbl"))
        self.lbl_mh.setText(tr("blind.mushra_hint_5") if s == "5level" else tr("blind.mushra_hint"))
        if hasattr(self, "mushra_scroll"):
            self.mushra_scroll.setFixedHeight(248 if self.mushra_orthogonal_2d else 196)
        if self.eval_mode == "mushra":
            self._render_current_mushra_sliders()

    def set_mushra_orthogonal_2d(self, enabled: bool) -> None:
        """Toggle orthogonal 2D MUSHRA rating (Naturalness/Cleanliness vs Target Timbre Fit)."""
        nxt = bool(enabled)
        changed = nxt != self.mushra_orthogonal_2d
        self.mushra_orthogonal_2d = nxt
        if changed:
            self._invalidate_calibration()
        if hasattr(self, "btn_mushra_2d"):
            self.btn_mushra_2d.blockSignals(True)
            self.btn_mushra_2d.setChecked(self.mushra_orthogonal_2d)
            self.btn_mushra_2d.blockSignals(False)
            self.btn_mushra_2d.style().unpolish(self.btn_mushra_2d)
            self.btn_mushra_2d.style().polish(self.btn_mushra_2d)
        if hasattr(self, "mushra_scroll"):
            self.mushra_scroll.setFixedHeight(248 if self.mushra_orthogonal_2d else 196)
        if self.eval_mode == "mushra":
            self._render_current_mushra_sliders()

    def set_reliability_stats(self, stats: Optional[Dict[str, Any]]) -> None:
        """Attach optional multi-rater Gwet AC2 / Krippendorff alpha stats for display on calibration summary."""
        self._last_reliability_stats = dict(stats) if isinstance(stats, dict) else None

    def _reliability_html_banner(self) -> str:
        rel = self._last_reliability_stats
        if not isinstance(rel, dict):
            return ""
        ac2 = rel.get("gwet_ac2")
        alpha = rel.get("krippendorff_alpha")
        if ac2 is None and alpha is None:
            return ""
        ac2_s = f"{float(ac2):.3f}" if ac2 is not None else "N/A"
        alpha_s = f"{float(alpha):.3f}" if alpha is not None else "N/A"
        raters = int(rel.get("raters") or rel.get("valid_participants") or 0) or "-"
        tok = get_theme_tokens(get_current_theme())
        return (
            f"<p style='background:{tok['accent_soft']};color:{tok['accent']};border:1px solid {tok['accent_border']};padding:6px 10px;border-radius:8px;font-size:12px;'>"
            + tr("blind.reliability_card", ac2=ac2_s, alpha=alpha_s, raters=raters)
            + "</p>"
        )

    def set_eval_mode(self, mode: str) -> None:
        m = "mushra" if str(mode).strip().lower() == "mushra" else "ab"
        mode_changed = m != self.eval_mode
        self.eval_mode = m
        if mode_changed:
            self._calib_seq += 1
            if self._calibrating and self._active_calib_mode and self._active_calib_mode != m:
                self._calibrating = False
                self._active_calib_seq = 0
                self._active_calib_mode = None
                self._active_calib_ctype = None
                if hasattr(self, "progress"):
                    self.progress.setVisible(False)
        self.btn_mode_ab.setChecked(m == "ab")
        self.btn_mode_mushra.setChecked(m == "mushra")
        self.aud_stack.setCurrentIndex(1 if m == "mushra" else 0)
        self.aud_stack.setMaximumHeight(16777215 if m == "mushra" else 104)
        revealed_now = bool(self.last_fit and self._last_fit_mode == m)
        if m == "mushra":
            self._refresh_mushra_table(revealed=revealed_now)
            if self.mushra_trials:
                self._goto(min(self.cur_idx, len(self.mushra_trials) - 1))
            else:
                self.lbl_q.setText(tr("blind.empty_q"))
                self.btn_prev.setEnabled(False)
                self.btn_next.setEnabled(False)
                self.btn_mushra_save_next.setEnabled(False)
                self.btn_reveal.setEnabled(False)
                self._render_current_mushra_sliders()
        else:
            self._refresh_trials_table(revealed=revealed_now)
            if self.trials:
                self._goto(min(self.cur_idx, len(self.trials) - 1))
            else:
                self.lbl_q.setText(tr("blind.empty_q"))
                self.btn_prev.setEnabled(False)
                self.btn_next.setEnabled(False)
                for btn in (self.btn_play_a, self.btn_play_b, self.btn_vote_a, self.btn_vote_tie, self.btn_vote_b):
                    btn.setEnabled(False)
                self.btn_reveal.setEnabled(False)
                self._sync_play_buttons_visual()
        self.btn_apply.setEnabled(self.can_apply_calibration())
        self.calibration_state_changed.emit()

    def _load_from_compare(self) -> None:
        items = self.get_compare_items_fn()
        if len(items) < 2:
            QMessageBox.warning(self, tr("blind.msg_need2_title"), tr("blind.msg_need2_body"))
            return
        if self.eval_mode == "mushra":
            mt = build_mushra_trial(
                items,
                work_dir=self._ensure_mushra_tmp_dir(),
                seed=None,
                trial_id="CMP01",
                include_mid_anchor=self.chk_mid_anchor.isChecked(),
            )
            self._init_mushra_trials([mt])
        else:
            pairs = list(itertools.combinations(items, 2))
            self._init_trials(pairs)

    def _init_mushra_trials(self, trials_list: List[dict]) -> None:
        self.mushra_trials = []
        for tr_obj in trials_list:
            copy_t = dict(tr_obj)
            copy_t.setdefault("scores", {st["id"]: 50.0 for st in copy_t.get("stimuli", [])})
            copy_t["rated"] = bool(tr_obj.get("rated", False))
            self.mushra_trials.append(copy_t)
        self.cur_idx = 0
        self._invalidate_calibration()
        self.btn_reveal.setEnabled(False)
        self.set_eval_mode("mushra")
        self._refresh_mushra_table(revealed=False)
        self._goto(0)

    def _refresh_mushra_table(self, revealed: bool) -> None:
        self.tbl_trials.setRowCount(len(self.mushra_trials))
        for i, mt in enumerate(self.mushra_trials):
            n_st = len(mt.get("stimuli") or [])
            scores = mt.get("scores") or {}
            if revealed:
                best_st = max(
                    [s for s in mt.get("stimuli", []) if not s.get("is_anchor")],
                    key=lambda s: float(scores.get(s["id"], 0)),
                    default=None,
                )
                a_txt = tr("blind.mushra_stimuli_cnt", n=n_st)
                b_txt = best_st["system"] if best_st else "-"
                v_txt = f"{float(scores.get(best_st['id'], 0)):.0f}/100" if best_st else "-"
            else:
                a_txt = f"MUSHRA ({n_st})"
                b_txt = mt.get("trial_id", f"T{i+1}")
                v_txt = tr("blind.q_done") if mt.get("rated") else tr("blind.unvoted")
            for c, txt in enumerate([f"#{i+1}", a_txt, b_txt, v_txt]):
                it = QTableWidgetItem(txt)
                it.setFlags(it.flags() & ~Qt.ItemIsEditable)
                if c == 0:
                    it.setTextAlignment(Qt.AlignCenter)
                self.tbl_trials.setItem(i, c, it)

    def _build_axis_controls(
        self,
        parent_w: QWidget,
        target_lay: QHBoxLayout,
        sid: str,
        mt: dict,
        score_field: str,
        five_tiers: tuple,
        init_v: int,
        accent_color: str = "#F2581B",
    ) -> Tuple[object, QLabel]:
        score_map = mt.setdefault(score_field, {})
        score_map.setdefault(sid, float(init_v))
        touched = mt.setdefault("_touched_ids", set())
        if self.mushra_rating_style == "5level":
            btn_grp = QButtonGroup(parent_w)
            btn_grp.setExclusive(True)
            val_lbl = QLabel(str(init_v) if (mt.get("rated") or sid in touched) else "—")
            val_lbl.setFixedSize(36, 26)
            val_lbl.setAlignment(Qt.AlignRight | Qt.AlignVCenter)
            val_lbl.setStyleSheet(f"font-weight: 700; color: {accent_color};")
            nearest_val = min((t[0] for t in five_tiers), key=lambda x: abs(x - init_v))
            row_btns: List[QPushButton] = []
            for t_val, t_key in five_tiers:
                tb = QPushButton(tr(t_key))
                tb.setObjectName("MiniBtn")
                tb.setCheckable(True)
                tb.setFixedHeight(25)
                tb.setMinimumWidth(60)
                tb.setCursor(Qt.PointingHandCursor)
                if (mt.get("rated") or sid in touched) and t_val == nearest_val:
                    tb.setChecked(True)
                btn_grp.addButton(tb, t_val)
                row_btns.append(tb)
                target_lay.addWidget(tb, 1)

            def _on_tier(
                btn_obj,
                s_id: str = sid,
                v_lbl: QLabel = val_lbl,
                trial_dict: dict = mt,
                s_field: str = score_field,
                grp: QButtonGroup = btn_grp,
                r_btns: List[QPushButton] = row_btns,
            ) -> None:
                val = grp.id(btn_obj)
                if val < 0:
                    return
                v_lbl.setText(str(val))
                trial_dict.setdefault(s_field, {})[s_id] = float(val)
                trial_dict.setdefault("_touched_ids", set()).add(s_id)
                trial_dict["rated"] = True
                self._invalidate_calibration()
                self.btn_reveal.setEnabled(not self._calibrating)
                for rb in r_btns:
                    rb.style().unpolish(rb)
                    rb.style().polish(rb)

            btn_grp.buttonClicked.connect(_on_tier)
            target_lay.addWidget(val_lbl)
            return btn_grp, val_lbl

        sl = QSlider(Qt.Horizontal)
        sl.setRange(0, 100)
        sl.setValue(init_v)
        val_lbl = QLabel(f"{init_v}")
        val_lbl.setFixedSize(36, 26)
        val_lbl.setAlignment(Qt.AlignRight | Qt.AlignVCenter)
        val_lbl.setStyleSheet(f"font-weight: 700; color: {accent_color};")

        def _on_val(
            val: int,
            s_id: str = sid,
            v_lbl: QLabel = val_lbl,
            trial_dict: dict = mt,
            s_field: str = score_field,
        ) -> None:
            v_lbl.setText(str(val))
            trial_dict.setdefault(s_field, {})[s_id] = float(val)
            trial_dict.setdefault("_touched_ids", set()).add(s_id)
            trial_dict["rated"] = True
            self._invalidate_calibration()
            self.btn_reveal.setEnabled(not self._calibrating)

        sl.valueChanged.connect(_on_val)
        target_lay.addWidget(sl, 1)
        target_lay.addWidget(val_lbl)
        return sl, val_lbl

    def _render_current_mushra_sliders(self) -> None:
        while self.mushra_rows_lay.count():
            ch = self.mushra_rows_lay.takeAt(0)
            w = ch.widget()
            if w is not None:
                w.hide()
                w.setParent(None)
                w.deleteLater()
        self._mushra_sliders.clear()
        if not self.mushra_trials or not (0 <= self.cur_idx < len(self.mushra_trials)):
            self.btn_mushra_ref.setVisible(False)
            return

        mt = self.mushra_trials[self.cur_idx]
        self.btn_mushra_ref.setVisible(bool(mt.get("source_path")))
        scores = mt.setdefault("scores", {})
        timbre_scores = mt.setdefault("timbre_scores", {}) if self.mushra_orthogonal_2d else mt.get("timbre_scores") or {}
        five_tiers = (
            (10, "blind.lvl_1"),
            (30, "blind.lvl_2"),
            (50, "blind.lvl_3"),
            (70, "blind.lvl_4"),
            (90, "blind.lvl_5"),
        )
        for idx_s, st in enumerate(mt.get("stimuli") or [], start=1):
            row_w = QWidget()
            row_w.setFixedHeight(74 if self.mushra_orthogonal_2d else 36)
            row_w.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Fixed)
            rl = QHBoxLayout(row_w)
            rl.setContentsMargins(2, 2, 2, 2)
            rl.setSpacing(6)
            sid = st["id"]
            lbl_tag = st.get("blind_label") or f"S{idx_s}"
            btn_p = QPushButton(f"▶ [{idx_s}] {lbl_tag}")
            btn_p.setObjectName("TonalBtn")
            btn_p.setFixedSize(104, 28)
            btn_p.clicked.connect(lambda _=False, p=st["path"], n=lbl_tag: self.play_requested.emit(p, n))
            rl.addWidget(btn_p)

            init_v = int(round(float(scores.get(sid, 50.0))))
            tok = get_theme_tokens(get_current_theme())
            if self.mushra_orthogonal_2d:
                init_tv = int(round(float(timbre_scores.get(sid, 50.0))))
                ax_col = QVBoxLayout()
                ax_col.setContentsMargins(0, 0, 0, 0)
                ax_col.setSpacing(4)

                ax1_row = QHBoxLayout()
                ax1_row.setContentsMargins(0, 0, 0, 0)
                ax1_row.setSpacing(6)
                lbl_a1 = QLabel(tr("blind.mushra_axis_nat"))
                lbl_a1.setFixedWidth(132)
                lbl_a1.setStyleSheet(f"font-size:11px;color:{tok['ink_sub']};")
                ax1_row.addWidget(lbl_a1)
                ctrl_obj, v_lbl = self._build_axis_controls(
                    row_w, ax1_row, sid, mt, "scores", five_tiers, init_v, accent_color=tok["accent"]
                )

                ax2_row = QHBoxLayout()
                ax2_row.setContentsMargins(0, 0, 0, 0)
                ax2_row.setSpacing(6)
                lbl_a2 = QLabel(tr("blind.mushra_axis_timbre"))
                lbl_a2.setFixedWidth(132)
                lbl_a2.setStyleSheet(f"font-size:11px;color:{tok['emerald']};font-weight:600;")
                ax2_row.addWidget(lbl_a2)
                self._build_axis_controls(
                    row_w, ax2_row, sid, mt, "timbre_scores", five_tiers, init_tv, accent_color=tok["emerald"]
                )

                ax_col.addLayout(ax1_row)
                ax_col.addLayout(ax2_row)
                rl.addLayout(ax_col, 1)
                self.mushra_rows_lay.addWidget(row_w)
                self._mushra_sliders[sid] = (ctrl_obj, v_lbl)
            else:
                ctrl_obj, v_lbl = self._build_axis_controls(
                    row_w, rl, sid, mt, "scores", five_tiers, init_v, accent_color=tok["accent"]
                )
                self.mushra_rows_lay.addWidget(row_w)
                self._mushra_sliders[sid] = (ctrl_obj, v_lbl)
        self.mushra_rows_lay.addStretch(1)

    def _play_mushra_reference(self) -> None:
        if not self.mushra_trials or not (0 <= self.cur_idx < len(self.mushra_trials)):
            return
        sp = self.mushra_trials[self.cur_idx].get("source_path")
        if sp:
            self.play_requested.emit(str(sp), "Open Reference")

    def _save_mushra_and_next(self) -> None:
        if not self.mushra_trials or not (0 <= self.cur_idx < len(self.mushra_trials)):
            return
        self.mushra_trials[self.cur_idx]["rated"] = True
        self._invalidate_calibration()
        self._refresh_mushra_table(revealed=False)
        if self.cur_idx < len(self.mushra_trials) - 1:
            self._goto(self.cur_idx + 1)
        else:
            self._goto(self.cur_idx)
            self.blind_finished_requested.emit()

    def _import_competitor_pack_dialog(self) -> None:
        ans = QMessageBox.question(
            self,
            tr("blind.btn_import_pack"),
            tr("blind.dlg_import_pack_prompt"),
            QMessageBox.Yes | QMessageBox.No | QMessageBox.Cancel,
        )
        if ans == QMessageBox.Cancel:
            return
        if ans == QMessageBox.Yes:
            p = QFileDialog.getExistingDirectory(self, tr("blind.dlg_import_pack"))
        else:
            p, _ = QFileDialog.getOpenFileName(self, tr("blind.dlg_import_pack"), "", "Data (*.json *.csv);;All (*.*)")
        if p:
            self.import_competitor_pack_path(p)

    def import_competitor_pack_path(self, path_str: str) -> dict:
        """Load either a real competitor audio pack dir (MUSHRA) OR a voted MUSHRA/blind file."""
        pk = import_real_competitor_pack(path_str)
        kind = pk.get("kind")
        if kind == "audio_pack_dir":
            aligned = pk.get("aligned_trials") or []
            if not aligned:
                QMessageBox.warning(self, tr("blind.btn_import_pack"), tr("blind.msg_nomatch_body"))
                return pk
            aligned_list = list(aligned)
            random.Random().shuffle(aligned_list)
            built_trials = []
            for idx_u, utt in enumerate(aligned_list[:15], start=1):
                cands = [(p, sn) for sn, p in sorted((utt.get("systems") or {}).items())]
                tr_built = build_mushra_trial(
                    cands,
                    source_path=utt.get("source_path"),
                    work_dir=self._ensure_mushra_tmp_dir(),
                    seed=None,
                    trial_id=f"PK{idx_u:02d}",
                    include_mid_anchor=self.chk_mid_anchor.isChecked(),
                )
                if utt.get("utterance_id"):
                    tr_built["utterance_id"] = str(utt["utterance_id"])
                built_trials.append(tr_built)
            self._init_mushra_trials(built_trials)
            self.txt_cal.setHtml(
                f"<p style='color:#137333;font-weight:600;'>{tr('blind.pack_imported_dirs', n=len(built_trials), sys=len(pk.get('system_names') or []))}</p>"
            )
            return pk

        if kind == "mushra_json":
            mt_list = []
            for idx_t, tr_obj in enumerate(pk.get("trials") or [], start=1):
                c_obj = dict(tr_obj)
                c_obj.setdefault("trial_id", f"M{idx_t:02d}")
                c_obj["rated"] = True
                mt_list.append(c_obj)
            if mt_list:
                self._init_mushra_trials(mt_list)
                self.btn_reveal.setEnabled(True)
            self.txt_cal.setHtml(
                f"<p style='color:#137333;font-weight:600;'>{tr('blind.pack_imported_votes', n=len(pk.get('votes') or []))}</p>"
            )
            return pk

        # A/B votes CSV/JSON (preserve rich margin / confidence_weight / prompt group_id when present)
        rich_votes = pk.get("rich_votes") or []
        if rich_votes:
            self.trials = [
                {
                    "left_path": rv["a"],
                    "left_name": Path(rv["a"]).name,
                    "right_path": rv["b"],
                    "right_name": Path(rv["b"]).name,
                    "vote": rv["winner"],
                    "margin": rv.get("margin"),
                    "weight": float(rv.get("weight", 1.0)),
                    "group_id": str(rv.get("group_id") or ""),
                }
                for rv in rich_votes
            ]
        else:
            raw_votes = pk.get("votes") or []
            self.trials = [
                {
                    "left_path": a,
                    "left_name": Path(a).name,
                    "right_path": b,
                    "right_name": Path(b).name,
                    "vote": w,
                }
                for a, b, w in raw_votes
            ]
        self.cur_idx = 0
        self._invalidate_calibration()
        self.set_eval_mode("ab")
        self._refresh_trials_table(revealed=False)
        self.btn_reveal.setEnabled(bool(self.trials) and not self._calibrating)
        self.txt_cal.setHtml(
            f"<p style='color:#137333;font-weight:600;'>{tr('blind.pack_imported_votes', n=len(self.trials))}</p>"
        )
        return pk

    def _export_web_mushra_dialog(self) -> None:
        pack_dir = QFileDialog.getExistingDirectory(self, tr("blind.dlg_import_pack"))
        if not pack_dir:
            return
        pk = import_real_competitor_pack(pack_dir)
        sys_dirs = pk.get("system_dirs") or {}
        if len(sys_dirs) < 2:
            QMessageBox.warning(self, tr("blind.mushra_export_web"), tr("blind.msg_nomatch_body"))
            return
        out_dir = ROOT_DIR / "results" / "mushra_web_pack"
        res = export_mushra_web_pack(
            system_dirs=sys_dirs,
            out_dir=str(out_dir),
            source_dir=pk.get("source_dir"),
            ui_lang=get_ui_language(),
            seed=None,
            rating_style=self.mushra_rating_style,
            include_mid_anchor=self.chk_mid_anchor.isChecked(),
            orthogonal_2d=self.mushra_orthogonal_2d,
        )
        QMessageBox.information(
            self,
            tr("blind.mushra_export_web"),
            tr("blind.mushra_web_done", n=res["trial_count"], path=res["html_path"]),
        )

    def import_from_compare_and_start(self) -> bool:
        """Import loaded candidate items silently from CompareTab for 1-click guided bridge."""
        items = self.get_compare_items_fn()
        if len(items) < 2:
            return False
        pairs = list(itertools.combinations(items, 2))
        self._init_trials(pairs)
        return True

    def import_specific_pair_and_start(self, item_a: Tuple[str, str], item_b: Tuple[str, str]) -> bool:
        """Switch explicitly to A/B blind mode and start a session containing only the given pair."""
        if not item_a or not item_b or len(item_a) < 2 or len(item_b) < 2:
            return False
        self.set_eval_mode("ab")
        self._init_trials([(item_a, item_b)])
        return True

    def load_from_workflow_materials(
        self,
        mode: str,
        systems: List[Tuple[str, str]],
        single_items: List[Tuple[str, str]],
        source_path: str = "",
        source_dir: str = "",
    ) -> int:
        """Populate true-randomized double-blind trials directly from Step 1 WorkflowImportPage."""
        if mode == "batch" and len(systems) >= 2:
            src_map: Dict[str, str] = {}
            if source_dir and Path(source_dir).is_dir():
                for f in Path(source_dir).iterdir():
                    if f.is_file() and f.suffix.lower() in AUDIO_EXTS:
                        src_map[f.stem] = str(f.resolve())
            sys_maps: Dict[str, Dict[str, str]] = {}
            for s_name, s_dir in systems:
                p_dir = Path(s_dir)
                if not p_dir.is_dir():
                    continue
                sys_maps[s_name] = {
                    f.stem: str(f.resolve())
                    for f in p_dir.iterdir()
                    if f.is_file() and f.suffix.lower() in AUDIO_EXTS
                }
            stem_counts: Dict[str, int] = {}
            for sm in sys_maps.values():
                for st in sm:
                    stem_counts[st] = stem_counts.get(st, 0) + 1
            common_stems = [st for st, cnt in stem_counts.items() if cnt >= 2]
            if common_stems:
                random.Random().shuffle(common_stems)
                built_trials = []
                for idx_u, stem in enumerate(common_stems[:15], start=1):
                    cands = [
                        (sm[stem], s_name)
                        for s_name, sm in sorted(sys_maps.items())
                        if stem in sm
                    ]
                    built_trials.append(
                        build_mushra_trial(
                            cands,
                            source_path=src_map.get(stem),
                            work_dir=self._ensure_mushra_tmp_dir(),
                            seed=None,
                            trial_id=f"WF{idx_u:02d}",
                            include_mid_anchor=self.chk_mid_anchor.isChecked(),
                        )
                    )
                self.set_eval_mode("mushra")
                self._init_mushra_trials(built_trials)
                return len(built_trials)
            # Fallback if filenames differ across folders: 1st file per folder
            fallback_cands = []
            for s_name, sm in sys_maps.items():
                if sm:
                    first_k = sorted(sm.keys())[0]
                    fallback_cands.append((sm[first_k], s_name))
            if len(fallback_cands) >= 2:
                mt = build_mushra_trial(
                    fallback_cands,
                    work_dir=self._ensure_mushra_tmp_dir(),
                    seed=None,
                    trial_id="WF01",
                    include_mid_anchor=self.chk_mid_anchor.isChecked(),
                )
                self.set_eval_mode("mushra")
                self._init_mushra_trials([mt])
                return 1
            return 0

        if len(single_items) >= 3:
            mt = build_mushra_trial(
                single_items,
                source_path=(source_path if source_path and Path(source_path).is_file() else None),
                work_dir=self._ensure_mushra_tmp_dir(),
                seed=None,
                trial_id="WF01",
                include_mid_anchor=self.chk_mid_anchor.isChecked(),
            )
            self.set_eval_mode("mushra")
            self._init_mushra_trials([mt])
            return 1
        if len(single_items) == 2:
            pairs = list(itertools.combinations(single_items, 2))
            self.set_eval_mode("ab")
            self._init_trials(pairs)
            return len(pairs)
        return 0

    def _load_from_two_dirs(self) -> None:
        d1 = QFileDialog.getExistingDirectory(self, tr("blind.dlg_dir1"))
        if not d1:
            return
        d2 = QFileDialog.getExistingDirectory(self, tr("blind.dlg_dir2"))
        if not d2:
            return
        p1, p2 = Path(d1), Path(d2)
        m1 = {f.stem: f for f in p1.iterdir() if f.is_file() and f.suffix.lower() in AUDIO_EXTS}
        m2 = {f.stem: f for f in p2.iterdir() if f.is_file() and f.suffix.lower() in AUDIO_EXTS}
        common = sorted(set(m1.keys()) & set(m2.keys()))
        if not common:
            QMessageBox.warning(self, tr("blind.msg_nomatch_title"), tr("blind.msg_nomatch_body"))
            return
        pairs = [((str(m1[k].resolve()), f"{p1.name}/{m1[k].name}"), (str(m2[k].resolve()), f"{p2.name}/{m2[k].name}")) for k in common]
        self._init_trials(pairs)

    def _init_trials(self, pairs: List[Tuple[tuple, tuple]]) -> None:
        self.trials = []
        rng = random.Random()  # True random shuffling for unbiased double-blind presentation
        for a, b in pairs:
            if rng.random() < 0.5:
                left, right = a, b
            else:
                left, right = b, a
            rec = {
                "left_path": left[0],
                "left_name": left[1],
                "right_path": right[0],
                "right_name": right[1],
                "vote": None,
            }
            l_ct = self._norm_content_type(left[2]) if len(left) >= 3 else None
            r_ct = self._norm_content_type(right[2]) if len(right) >= 3 else None
            if l_ct:
                rec["left_content_type"] = l_ct
            if r_ct:
                rec["right_content_type"] = r_ct
            self.trials.append(rec)
        rng.shuffle(self.trials)
        self.cur_idx = 0
        self._invalidate_calibration()
        self.btn_reveal.setEnabled(False)
        self._refresh_trials_table(revealed=False)
        self._goto(0)

    def _goto(self, idx: int) -> None:
        if self.eval_mode == "mushra":
            if not self.mushra_trials:
                return
            self.cur_idx = max(0, min(len(self.mushra_trials) - 1, idx))
            mt = self.mushra_trials[self.cur_idx]
            done_cnt = sum(1 for x in self.mushra_trials if x.get("rated"))
            self.lbl_q.setText(
                tr(
                    "blind.q_status",
                    cur=self.cur_idx + 1,
                    total=len(self.mushra_trials),
                    state=(tr("blind.q_done") if mt.get("rated") else tr("blind.q_pending")),
                    done=done_cnt,
                )
            )
            self.btn_prev.setEnabled(self.cur_idx > 0)
            self.btn_next.setEnabled(self.cur_idx < len(self.mushra_trials) - 1)
            self.btn_mushra_save_next.setEnabled(True)
            self.btn_mushra_save_next.setText(
                tr("blind.mushra_finish_next") if self.cur_idx >= len(self.mushra_trials) - 1 else tr("blind.mushra_save_next")
            )
            self.btn_reveal.setEnabled(done_cnt > 0 and not self._calibrating)
            if 0 <= self.cur_idx < self.tbl_trials.rowCount():
                self.tbl_trials.blockSignals(True)
                self.tbl_trials.selectRow(self.cur_idx)
                self.tbl_trials.blockSignals(False)
            self._render_current_mushra_sliders()
            return

        if not self.trials:
            return
        self.cur_idx = max(0, min(len(self.trials) - 1, idx))
        t = self.trials[self.cur_idx]
        voted_cnt = sum(1 for x in self.trials if x["vote"] is not None)
        cur_v = tr("blind.q_chosen", v=t["vote"]) if t["vote"] else tr("blind.q_pending")
        self.lbl_q.setText(tr("blind.q_status", cur=self.cur_idx + 1, total=len(self.trials), state=cur_v, done=voted_cnt))
        self.btn_prev.setEnabled(self.cur_idx > 0)
        self.btn_next.setEnabled(self.cur_idx < len(self.trials) - 1)
        for btn in (self.btn_play_a, self.btn_play_b, self.btn_vote_a, self.btn_vote_tie, self.btn_vote_b):
            btn.setEnabled(True)
        self.btn_reveal.setEnabled(voted_cnt > 0 and not self._calibrating)
        if 0 <= self.cur_idx < self.tbl_trials.rowCount():
            self.tbl_trials.blockSignals(True)
            self.tbl_trials.selectRow(self.cur_idx)
            self.tbl_trials.blockSignals(False)
        self._sync_play_buttons_visual()

    def on_playback_state_changed(self, path: str, is_playing: bool) -> None:
        if is_playing and path:
            try:
                self._active_playing_path = str(Path(path).resolve())
            except Exception:
                self._active_playing_path = str(path)
        else:
            self._active_playing_path = ""
        self._sync_play_buttons_visual()

    def _sync_play_buttons_visual(self) -> None:
        left_active = False
        right_active = False
        if self.trials and self._active_playing_path and 0 <= self.cur_idx < len(self.trials):
            t = self.trials[self.cur_idx]
            try:
                left_active = str(Path(t["left_path"]).resolve()) == self._active_playing_path
            except Exception:
                left_active = t["left_path"] == self._active_playing_path
            try:
                right_active = str(Path(t["right_path"]).resolve()) == self._active_playing_path
            except Exception:
                right_active = t["right_path"] == self._active_playing_path

        for btn, active, idle_txt, act_txt in (
            (self.btn_play_a, left_active, tr("blind.btn_play_a"), tr("blind.btn_play_a_on")),
            (self.btn_play_b, right_active, tr("blind.btn_play_b"), tr("blind.btn_play_b_on")),
        ):
            target_obj = "BlindPlayActiveBtn" if active else "TonalBtn"
            if btn.objectName() != target_obj:
                btn.setObjectName(target_obj)
                btn.style().unpolish(btn)
                btn.style().polish(btn)
                btn.update()
            btn.setText(act_txt if active else idle_txt)

    def play_mushra_index(self, idx_1based: int) -> None:
        if self.eval_mode != "mushra" or not self.mushra_trials:
            return
        if not (0 <= self.cur_idx < len(self.mushra_trials)):
            return
        mt = self.mushra_trials[self.cur_idx]
        stimuli = mt.get("stimuli") or []
        pos = idx_1based - 1
        if 0 <= pos < len(stimuli):
            st = stimuli[pos]
            lbl = st.get("blind_label") or f"S{idx_1based}"
            self.play_requested.emit(st["path"], lbl)

    def _ensure_mushra_tmp_dir(self) -> str:
        if self._mushra_tmp_dir is None:
            tmp = tempfile.TemporaryDirectory(prefix="vc_mushra_gui_")
            self._mushra_tmp_dir = tmp
            try:
                self.destroyed.connect(lambda *_a, _t=tmp: _t.cleanup())
            except Exception:
                pass
        return self._mushra_tmp_dir.name

    def cleanup(self) -> None:
        tmp = getattr(self, "_mushra_tmp_dir", None)
        self._mushra_tmp_dir = None
        if tmp is not None:
            try:
                tmp.cleanup()
            except Exception:
                pass

    def closeEvent(self, event) -> None:
        self.cleanup()
        super().closeEvent(event)

    def play_or_toggle_side(self, side: str) -> None:
        if not self.trials:
            return
        t = self.trials[self.cur_idx]
        target = t["left_path"] if side == "left" else t["right_path"]
        try:
            res = str(Path(target).resolve())
        except Exception:
            res = str(target)
        if self._active_playing_path and res == self._active_playing_path:
            self.toggle_play_requested.emit()
        else:
            self._play_side(side)

    def _play_side(self, side: str) -> None:
        if not self.trials:
            return
        t = self.trials[self.cur_idx]
        if side == "left":
            self.play_requested.emit(t["left_path"], tr("blind.play_a_now", n=self.cur_idx + 1))
        else:
            self.play_requested.emit(t["right_path"], tr("blind.play_b_now", n=self.cur_idx + 1))

    def _vote(self, choice: str) -> None:
        if not self.trials:
            return
        self.trials[self.cur_idx]["vote"] = choice
        self._invalidate_calibration()
        self._refresh_trials_table(revealed=False)
        if self.cur_idx < len(self.trials) - 1:
            self._goto(self.cur_idx + 1)
        else:
            self._goto(self.cur_idx)
            if all(tr_x.get("vote") is not None for tr_x in self.trials):
                self.blind_finished_requested.emit()

    def _refresh_trials_table(self, revealed: bool) -> None:
        self.tbl_trials.setRowCount(len(self.trials))
        for i, t in enumerate(self.trials):
            la = t["left_name"] if revealed else tr("blind.hidden_a")
            lb = t["right_name"] if revealed else tr("blind.hidden_b")
            v = t["vote"] or tr("blind.unvoted")
            if revealed and t["vote"] in ("A", "B"):
                v = tr("blind.win_row", name=t["left_name"] if t["vote"] == "A" else t["right_name"])
            for c, txt in enumerate([f"#{i+1}", la, lb, v]):
                it = QTableWidgetItem(txt)
                it.setFlags(it.flags() & ~Qt.ItemIsEditable)
                if c == 0:
                    it.setTextAlignment(Qt.AlignCenter)
                self.tbl_trials.setItem(i, c, it)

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
            if self._calibrating and getattr(w, "_calib_seq", None) == self._active_calib_seq:
                self._calibrating = False
                self._active_calib_seq = 0
                self._active_calib_mode = None
                self._active_calib_ctype = None
                self.btn_reveal.setEnabled(self._has_current_mode_ratings())
                self.calibration_state_changed.emit()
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

    def _on_worker_progress(self, pct: int, _msg: str) -> None:
        w = self.sender()
        if w is not None and getattr(w, "_calib_seq", None) not in (None, self._active_calib_seq):
            return
        self.progress.setValue(pct)

    def _start_reveal_and_calibrate(self) -> None:
        if self._calibrating or self._worker_running(self.worker):
            return
        my_ctype = self._resolve_active_blind_content_type()
        if my_ctype == "mixed":
            err_msg = "Mixed speech and singing samples cannot be calibrated together; please split by content type."
            tok = get_theme_tokens(get_current_theme())
            self._invalidate_calibration()
            self.txt_cal.setHtml(f"<p style='color:{tok['crimson']};'><b>[Blocked]</b> {err_msg}</p>")
            self.calibration_failed.emit(err_msg)
            return
        my_mode = self.eval_mode
        if my_mode == "mushra":
            if not self.mushra_trials:
                return
            self._refresh_mushra_table(revealed=True)
            needed: Dict[str, str] = {}
            for mt in self.mushra_trials:
                for st in mt.get("stimuli") or []:
                    if st.get("is_anchor") or st.get("is_reference"):
                        continue
                    rp = str(Path(st["path"]).resolve())
                    if self._get_cached_record_for_domain(rp, my_ctype) is None:
                        needed[rp] = str(st.get("system") or st.get("true_name") or Path(rp).stem)
            if not needed:
                self._finish_calibration(ctype=my_ctype)
                return
            items = [
                {
                    "path": p,
                    "name": name,
                    "group": name,
                    "ref_text": None,
                    "hotwords": None,
                    "source_path": None,
                    "target_path": None,
                    "is_source": False,
                    "content_type": my_ctype,
                }
                for p, name in needed.items()
            ]
            self._calib_seq += 1
            my_seq = self._calib_seq
            self._active_calib_seq = my_seq
            self._active_calib_mode = my_mode
            self._active_calib_ctype = my_ctype
            self._calibrating = True
            self.btn_reveal.setEnabled(False)
            self.btn_apply.setEnabled(False)
            self.calibration_state_changed.emit()
            self.progress.setVisible(True)
            self.progress.setValue(5)
            self.txt_cal.setHtml(f"<p style='color:{get_theme_tokens(get_current_theme())['blue']};'>{tr('blind.running_missing')}</p>")
            lang = self.get_language_fn()
            run_cfg = copy.deepcopy(self.cfg)
            run_cfg.setdefault("runtime", {})["language"] = lang
            run_cfg.setdefault("runtime", {})["content_type"] = my_ctype
            run_cfg.setdefault("runtime", {})["voip_profile"] = self.get_voip_profile_fn()
            run_cfg.setdefault("runtime", {})["whisper_model"] = self.get_whisper_model_fn()
            run_cfg.setdefault("runtime", {})["voicejudge_mode"] = self.get_voicejudge_mode_fn()
            worker = EvalWorker(
                run_cfg,
                items,
                selected_engines=self.get_engines_fn(),
                include_source_baseline=False,
                language=lang,
                parent=self,
            )
            worker._calib_seq = my_seq
            worker._calib_mode = my_mode
            worker._calib_ctype = my_ctype
            self._bind_worker(worker)
            worker.progress.connect(self._on_worker_progress)
            worker.finished_ok.connect(self._on_missing_eval_done)
            worker.failed.connect(self._on_missing_eval_err)
            worker.start()
            return

        voted = [t for t in self.trials if t["vote"] is not None]
        if not voted:
            return
        self._refresh_trials_table(revealed=True)

        # Check which unique audio paths still need objective scoring for my_ctype
        needed: Dict[str, str] = {}
        for t in voted:
            for pk, nk in (("left_path", "left_name"), ("right_path", "right_name")):
                rp = str(Path(t[pk]).resolve())
                if self._get_cached_record_for_domain(rp, my_ctype) is None:
                    needed[rp] = t[nk]

        if not needed:
            self._finish_calibration(ctype=my_ctype)
            return

        # Run objective engines automatically on missing clips
        items = [
            {
                "path": p,
                "name": name,
                "group": name,
                "ref_text": None,
                "hotwords": None,
                "source_path": None,
                "target_path": None,
                "is_source": False,
                "content_type": my_ctype,
            }
            for p, name in needed.items()
        ]
        self._calib_seq += 1
        my_seq = self._calib_seq
        self._active_calib_seq = my_seq
        self._active_calib_mode = my_mode
        self._active_calib_ctype = my_ctype
        self._calibrating = True
        self.btn_reveal.setEnabled(False)
        self.btn_apply.setEnabled(False)
        self.calibration_state_changed.emit()
        self.progress.setVisible(True)
        self.progress.setValue(5)
        self.txt_cal.setHtml(f"<p style='color:{get_theme_tokens(get_current_theme())['blue']};'>{tr('blind.running_missing')}</p>")

        lang = self.get_language_fn()
        run_cfg = copy.deepcopy(self.cfg)
        run_cfg.setdefault("runtime", {})["language"] = lang
        run_cfg.setdefault("runtime", {})["content_type"] = my_ctype
        run_cfg.setdefault("runtime", {})["voip_profile"] = self.get_voip_profile_fn()
        run_cfg.setdefault("runtime", {})["whisper_model"] = self.get_whisper_model_fn()
        run_cfg.setdefault("runtime", {})["voicejudge_mode"] = self.get_voicejudge_mode_fn()
        worker = EvalWorker(
            run_cfg,
            items,
            selected_engines=self.get_engines_fn(),
            include_source_baseline=False,
            language=lang,
            parent=self,
        )
        worker._calib_seq = my_seq
        worker._calib_mode = my_mode
        worker._calib_ctype = my_ctype
        self._bind_worker(worker)
        worker.progress.connect(self._on_worker_progress)
        worker.finished_ok.connect(self._on_missing_eval_done)
        worker.failed.connect(self._on_missing_eval_err)
        worker.start()

    def _on_missing_eval_done(self, results: List[SampleEvalResult]) -> None:
        w = self.sender()
        w_seq = getattr(w, "_calib_seq", None) if w is not None else (self._active_calib_seq or None)
        w_mode = getattr(w, "_calib_mode", None) if w is not None else self._active_calib_mode
        w_ctype = getattr(w, "_calib_ctype", None) if w is not None else self._active_calib_ctype
        eff_ct = self._norm_content_type(w_ctype) or self._resolve_active_blind_content_type()
        self.cache_eval_results(results, content_type=eff_ct)
        if w_seq is not None and (
            w_seq != self._calib_seq
            or (w_mode and w_mode != self.eval_mode)
            or (w_ctype and w_ctype != self._resolve_active_blind_content_type())
        ):
            return
        self._calibrating = False
        self._active_calib_seq = 0
        self._active_calib_mode = None
        self._active_calib_ctype = None
        self.progress.setVisible(False)
        self.btn_reveal.setEnabled(self._has_current_mode_ratings())
        self.calibration_state_changed.emit()
        self._finish_calibration(ctype=eff_ct)

    def _on_missing_eval_err(self, err: str) -> None:
        w = self.sender()
        w_seq = getattr(w, "_calib_seq", None) if w is not None else (self._active_calib_seq or None)
        if w_seq is not None and w_seq != self._calib_seq:
            return
        self._calibrating = False
        self._active_calib_seq = 0
        self._active_calib_mode = None
        self._active_calib_ctype = None
        self.progress.setVisible(False)
        self.btn_reveal.setEnabled(self._has_current_mode_ratings())
        self.btn_apply.setEnabled(self.can_apply_calibration())
        self.calibration_state_changed.emit()
        self.calibration_failed.emit(err)
        QMessageBox.critical(self, tr("blind.err_title"), err)

    def _build_domain_fit_cfg(self, ctype: str) -> dict:
        ct = self._norm_content_type(ctype) or "speech"
        fit_cfg = copy.deepcopy(self.cfg)
        fit_cfg.setdefault("runtime", {})["content_type"] = ct
        base_w = None
        if callable(self.get_domain_weights_fn):
            try:
                base_w = self.get_domain_weights_fn(ct)
            except Exception:
                base_w = None
        if not isinstance(base_w, dict) or not base_w:
            base_w = fit_cfg.get("singing_weights") if ct == "singing" else fit_cfg.get("weights")
        if isinstance(base_w, dict) and base_w:
            fit_cfg["weights"] = copy.deepcopy(base_w)
            if ct == "singing":
                fit_cfg["singing_weights"] = copy.deepcopy(base_w)
        return fit_cfg

    def _finish_calibration(self, ctype: Optional[str] = None) -> None:
        eff_ct = self._norm_content_type(ctype) or self._resolve_active_blind_content_type()
        if eff_ct == "mixed":
            err_msg = "Mixed speech and singing samples cannot be calibrated together; please split by content type."
            tok = get_theme_tokens(get_current_theme())
            self._invalidate_calibration()
            self.txt_cal.setHtml(f"<p style='color:{tok['crimson']};'><b>[Blocked]</b> {err_msg}</p>")
            self.calibration_failed.emit(err_msg)
            return
        dom_cache_map = self._get_domain_eval_cache_map(eff_ct)
        fit_cfg = self._build_domain_fit_cfg(eff_ct)
        if self.eval_mode == "mushra":
            if not self.mushra_trials:
                return
            scr = screen_mushra_assessor(
                self.mushra_trials,
                five_level_mode=(self.mushra_rating_style == "5level"),
            )
            conv = mushra_to_votes_and_mos(self.mushra_trials, tie_margin=5.0)
            votes_tuples = conv.get("rich_votes") or conv["votes"]
            is_scr_ok = bool(scr.get("accepted"))
            fit = fit_weights_from_votes(
                list(dom_cache_map.values()),
                votes_tuples,
                fit_cfg,
                region=str(self.get_language_fn() or "global"),
                persist=is_scr_ok,
            )
            fit["content_type"] = eff_ct
            self.last_fit = fit
            self._last_fit_mode = "mushra"
            self._last_fit_content_type = eff_ct
            self._last_fit_eligible = bool(is_scr_ok and fit.get("promoted"))
            self.btn_apply.setEnabled(self.can_apply_calibration())
            scr_msg = (
                tr("blind.mushra_screen_pass", acc=1, tot=1, am=scr.get("anchor_mean") or 0.0)
                if is_scr_ok
                else tr("blind.mushra_screen_fail", reasons=", ".join(scr.get("reasons") or []))
            )
            mos_lines = "".join(
                f"<li><b>#{row['rank']} {row['name']}</b> — MUSHRA <b>{row['mushra_mean']:.1f}/100</b> (±{row['ci95']:.1f} · MOS {row['mos_5pt']:.2f})</li>"
                for row in (conv.get("leaderboard") or [])
            )
            eng_lines = "".join(
                tr("blind.res_eng_item", k=k, v=v)
                for k, v in sorted(fit["eng_accs"].items(), key=lambda x: -x[1])
            )
            tok = get_theme_tokens(get_current_theme())
            w_lines = "".join(
                f"<li>{tr(f'grp.{k}')}：{fit['old_weights'][k]*100:.1f}% → <b style='color:{tok['emerald']};'>{fit['new_weights'][k]*100:.1f}%</b></li>"
                for k in fit["new_weights"]
            )
            gate_str = "PASS" if fit.get("promoted") else "HOLD"
            cv_line = tr(
                "blind.res_cv_line",
                cv_b=fit.get("cv_before_acc", fit["before_acc"]),
                cv_a=fit.get("cv_after_acc", fit["after_acc"]),
                sb=fit.get("srcc_before", 0.0),
                sa=fit.get("srcc_after", 0.0),
                ka=fit.get("ktau_after", 0.0),
                gate=gate_str,
            )
            diag_warn = ""
            if fit.get("promotion_blocked_reason"):
                diag_warn += f"<p style='color:{tok['crimson']};'><b>[HOLD]</b> {fit['promotion_blocked_reason']}</p>"
            if fit.get("flagged_engines"):
                f_items = ", ".join(f"{fe['engine']} ({fe['reason']})" for fe in fit["flagged_engines"])
                diag_warn += f"<p style='color:{tok['gold']};'><b>[Flagged]</b> {f_items}</p>"
            rel_html = self._reliability_html_banner()
            timbre_html = ""
            if conv.get("has_orthogonal_2d") and conv.get("timbre_leaderboard"):
                t_lines = "".join(
                    f"<li><b>#{tr_row['rank']} {tr_row['name']}</b> — Timbre Fit <b>{tr_row['mushra_mean']:.1f}/100</b> (±{tr_row['ci95']:.1f})</li>"
                    for tr_row in conv["timbre_leaderboard"]
                )
                timbre_html = f"<h3 style='color:{tok['accent']};'>{tr('blind.mushra_timbre_lb_hdr')}</h3><ul>{t_lines}</ul>"
                biased = [
                    f"{row['name']} ({float(row['timbre_bias_delta']):+.1f})"
                    for row in (conv.get("leaderboard") or [])
                    if row.get("timbre_bias_delta") is not None and abs(float(row["timbre_bias_delta"])) >= 12.0
                ]
                if biased:
                    diag_warn += (
                        f"<p style='color:{tok['gold']};background:{tok['gold_soft']};border:1px solid {tok['gold_border']};padding:5px 8px;border-radius:6px;'>"
                        + tr("blind.mushra_bias_warn", items=", ".join(biased))
                        + "</p>"
                    )
            self.txt_cal.setHtml(
                f"{rel_html}<p><b>{scr_msg}</b></p>{diag_warn}"
                f"<h3 style='color:{tok['ink']};'>{tr('blind.mushra_lb_hdr')}</h3><ul>{mos_lines}</ul>"
                f"{timbre_html}"
                f"<h3 style='color:{tok['ink']};'>{tr('blind.res_h2')}</h3><ul>{eng_lines}</ul>"
                f"<h3 style='color:{tok['ink']};'>{tr('blind.res_h3')}</h3>"
                f"<p>{tr('blind.res_acc', before=fit['before_acc'], after=fit['after_acc'])}<br>{cv_line}</p>"
                f"<ul>{w_lines}</ul>"
            )
            self.calibration_state_changed.emit()
            self.calibration_completed.emit(fit)
            return

        voted = [t for t in self.trials if t["vote"] is not None]
        has_rich_meta = any(
            t.get("margin") is not None
            or str(t.get("group_id") or "").strip()
            or abs(float(t.get("weight", 1.0)) - 1.0) > 1e-6
            for t in voted
        )
        if has_rich_meta:
            votes_tuples: List[Any] = [
                {
                    "a": t["left_path"],
                    "b": t["right_path"],
                    "winner": t["vote"],
                    "margin": t.get("margin"),
                    "weight": float(t.get("weight", 1.0)),
                    "group_id": str(t.get("group_id") or ""),
                }
                for t in voted
            ]
        else:
            votes_tuples = [(t["left_path"], t["right_path"], t["vote"]) for t in voted]

        # Human win summary
        win_counts: Dict[str, int] = {}
        ties = 0
        for t in voted:
            if t["vote"] == "TIE":
                ties += 1
            else:
                winner_name = t["left_name"] if t["vote"] == "A" else t["right_name"]
                grp = winner_name.split("/")[0]
                win_counts[grp] = win_counts.get(grp, 0) + 1

        fit = fit_weights_from_votes(
            list(dom_cache_map.values()),
            votes_tuples,
            fit_cfg,
            region=str(self.get_language_fn() or "global"),
            persist=True,
        )
        fit["content_type"] = eff_ct
        self.last_fit = fit
        self._last_fit_mode = "ab"
        self._last_fit_content_type = eff_ct
        self._last_fit_eligible = bool(fit.get("promoted"))
        self.btn_apply.setEnabled(self.can_apply_calibration())

        win_lines = "".join(tr("blind.res_win_item", k=k, v=v) for k, v in sorted(win_counts.items(), key=lambda x: -x[1]))
        if ties:
            win_lines += tr("blind.res_tie_item", v=ties)

        eng_lines = "".join(
            tr("blind.res_eng_item", k=k, v=v)
            for k, v in sorted(fit["eng_accs"].items(), key=lambda x: -x[1])
        )
        tok = get_theme_tokens(get_current_theme())
        w_lines = "".join(
            f"<li>{tr(f'grp.{k}')}：{fit['old_weights'][k]*100:.1f}% → <b style='color:{tok['emerald']};'>{fit['new_weights'][k]*100:.1f}%</b></li>"
            for k in fit["new_weights"]
        )
        preview_rows = build_blind_before_after_rows(dom_cache_map, voted, fit["old_weights"], fit["new_weights"])
        preview_html = ""
        if preview_rows:
            p_trs = []
            for pr in preview_rows:
                shift = pr["rank_shift"]
                shift_s = (
                    f" <span style='color:{tok['emerald']};font-weight:700;'>↑{shift}</span>"
                    if shift > 0
                    else (f" <span style='color:{tok['crimson']};font-weight:700;'>↓{abs(shift)}</span>" if shift < 0 else " →")
                )
                d_val = pr["delta"]
                d_col = tok["emerald"] if d_val > 0.005 else (tok["crimson"] if d_val < -0.005 else tok["ink_sub"])
                p_trs.append(
                    f"<tr><td style='padding:4px 6px;border:1px solid {tok['hairline']};color:{tok['ink']};'>{pr['name']}</td>"
                    f"<td style='padding:4px 6px;border:1px solid {tok['hairline']};text-align:center;color:{tok['ink_sub']};'>{pr['before_score']:.3f} (#{pr['before_rank']})</td>"
                    f"<td style='padding:4px 6px;border:1px solid {tok['hairline']};text-align:center;font-weight:700;color:{tok['ink']};'>{pr['after_score']:.3f} (#{pr['after_rank']}){shift_s}</td>"
                    f"<td style='padding:4px 6px;border:1px solid {tok['hairline']};text-align:center;color:{d_col};font-weight:600;'>{d_val:+.3f}</td></tr>"
                )
            preview_html = (
                f"<h3 style='color:{tok['ink']};margin-bottom:4px;'>{tr('blind.res_h4')}</h3>"
                f"<p style='color:{tok['ink_sub']};font-size:11.5px;margin-top:0;'>{tr('blind.res_h4_note')}</p>"
                f"<table style='width:100%;border-collapse:collapse;font-size:12px;border:1px solid {tok['hairline_strong']};background:{tok['surface']};'>"
                f"<tr style='background:{tok['surface_alt']};color:{tok['ink_sub']};'><th style='padding:5px 6px;border:1px solid {tok['hairline']};text-align:left;'>{tr('blind.prev_col_sample')}</th>"
                f"<th style='padding:5px 6px;border:1px solid {tok['hairline']};'>{tr('blind.prev_col_before')}</th>"
                f"<th style='padding:5px 6px;border:1px solid {tok['hairline']};'>{tr('blind.prev_col_after')}</th>"
                f"<th style='padding:5px 6px;border:1px solid {tok['hairline']};'>{tr('blind.prev_col_delta')}</th></tr>"
                + "".join(p_trs)
                + "</table>"
            )

        elo_html = ""
        if fit.get("elo_ranking"):
            e_items = "".join(
                f"<li><b>#{er['rank']} {er['name']}</b> — Elo {er['elo']:.1f} (CI [{er['ci_low']:.0f}, {er['ci_high']:.0f}] · Win {er['win_rate_pct']:.0f}%)</li>"
                for er in fit["elo_ranking"][:8]
            )
            elo_html = f"<h3 style='color:{tok['ink']};'>{tr('blind.res_elo_hdr')}</h3><ul>{e_items}</ul>"

        gate_str = "PASS" if fit.get("promoted") else "HOLD"
        cv_line = tr(
            "blind.res_cv_line",
            cv_b=fit.get("cv_before_acc", fit["before_acc"]),
            cv_a=fit.get("cv_after_acc", fit["after_acc"]),
            sb=fit.get("srcc_before", 0.0),
            sa=fit.get("srcc_after", 0.0),
            ka=fit.get("ktau_after", 0.0),
            gate=gate_str,
        )
        diag_warn = ""
        if fit.get("promotion_blocked_reason"):
            diag_warn += f"<p style='color:{tok['crimson']};'><b>[HOLD]</b> {fit['promotion_blocked_reason']}</p>"
        if fit.get("flagged_engines"):
            f_items = ", ".join(f"{fe['engine']} ({fe['reason']})" for fe in fit["flagged_engines"])
            diag_warn += f"<p style='color:{tok['gold']};'><b>[Flagged]</b> {f_items}</p>"
        rel_html = self._reliability_html_banner()

        html = (
            f"{rel_html}{diag_warn}"
            f"<h3 style='color:{tok['ink']};'>{tr('blind.res_h1', n=len(voted))}</h3><ul>{win_lines}</ul>"
            f"{elo_html}"
            f"<h3 style='color:{tok['ink']};'>{tr('blind.res_h2')}</h3><ul>{eng_lines}</ul>"
            f"<h3 style='color:{tok['ink']};'>{tr('blind.res_h3')}</h3>"
            f"<p>{tr('blind.res_acc', before=fit['before_acc'], after=fit['after_acc'])}<br>{cv_line}</p>"
            f"<ul>{w_lines}</ul>{preview_html}"
        )
        self.txt_cal.setHtml(html)
        self.calibration_state_changed.emit()
        self.calibration_completed.emit(fit)

    def _apply_calibrated_weights(self) -> None:
        if not self.can_apply_calibration():
            return
        if callable(self.is_compare_running_fn) and self.is_compare_running_fn():
            return
        new_w = dict(self.last_fit["new_weights"])
        fit_ct = self.get_last_fit_content_type()
        out_cfg = copy.deepcopy(self.cfg)
        if fit_ct == "singing":
            out_cfg["singing_weights"] = new_w
        else:
            out_cfg["weights"] = new_w
        out_path = ROOT_DIR / "config_calibrated.yaml"
        with open(out_path, "w", encoding="utf-8") as f:
            yaml.safe_dump(out_cfg, f, allow_unicode=True, sort_keys=False)
        self.weights_calibrated.emit(new_w)
        QMessageBox.information(
            self,
            tr("blind.applied_title"),
            tr("blind.applied_body", path=out_path),
        )
