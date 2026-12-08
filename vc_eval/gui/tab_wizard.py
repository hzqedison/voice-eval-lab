"""Beginner-friendly 4-step guided testing wizard: Dry Corpus -> Loopback Capture -> 11-Engine Eval -> Overseas Blind Test."""

from __future__ import annotations

import json
import threading
import time
import traceback
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

import numpy as np
import soundfile as sf
from PySide6.QtCore import Qt, QThread, QTimer, Signal
from PySide6.QtGui import QColor
from PySide6.QtWidgets import (
    QCheckBox,
    QComboBox,
    QDoubleSpinBox,
    QFileDialog,
    QFrame,
    QHBoxLayout,
    QHeaderView,
    QLabel,
    QLineEdit,
    QMessageBox,
    QProgressBar,
    QPushButton,
    QScrollArea,
    QSpinBox,
    QStackedWidget,
    QTableWidget,
    QTableWidgetItem,
    QTextBrowser,
    QVBoxLayout,
    QWidget,
)

from ..audio_io import AUDIO_EXTS, extract_audio_tracks_to_wav
from ..blind_web import analyze_blind_responses, export_blind_web_bundle
from ..capture import (
    ProcessPerfMonitor,
    _negotiate_channels,
    classify_latency_grade,
    list_audio_devices,
    resolve_device_index,
    run_loopback_clip,
)
from ..corpus import GAMING_SCRIPTS, build_gaming_corpus, fetch_fleurs_corpus
from ..engine import ROOT_DIR
from ..i18n import get_ui_language, resolve_speech_language, tr
from ..net_env import open_in_file_manager
from .widgets import VIDEO_FILTER, get_video_filter


class FetchFleursWorker(QThread):
    finished_ok = Signal(dict)
    failed = Signal(str)

    def __init__(self, lang: str, out_dir: Path, count: int = 12, mirror_mode: str = "auto", parent=None) -> None:
        super().__init__(parent)
        self.lang = lang
        self.out_dir = out_dir
        self.count = count
        self.mirror_mode = mirror_mode

    def run(self) -> None:
        try:
            res = fetch_fleurs_corpus(
                language=self.lang,
                out_dir=self.out_dir,
                count=self.count,
                mirror_mode=self.mirror_mode,
            )
            self.finished_ok.emit(res)
        except Exception:
            self.failed.emit(traceback.format_exc()[-800:])


class BuildCorpusWorker(QThread):
    finished_ok = Signal(dict)
    failed = Signal(str)

    def __init__(self, in_dir: Path, out_dir: Path, lang: str, mode: str, snr_db: float, parent=None) -> None:
        super().__init__(parent)
        self.in_dir = in_dir
        self.out_dir = out_dir
        self.lang = lang
        self.mode = mode
        self.snr_db = snr_db

    def run(self) -> None:
        try:
            res = build_gaming_corpus(
                input_dir=self.in_dir,
                out_dir=self.out_dir,
                language=self.lang,
                sr=48000,
                snr_db=self.snr_db,
                mode=self.mode,
            )
            self.finished_ok.emit(res)
        except Exception:
            self.failed.emit(traceback.format_exc()[-800:])


class LoopbackCaptureWorker(QThread):
    progress = Signal(int, str)
    finished_ok = Signal(dict)
    failed = Signal(str)

    def __init__(
        self,
        corpus_dir: Path,
        play_dev: int,
        rec_dev: int,
        out_dir: Path,
        sys_name: str,
        process_kw: Optional[str],
        gap_sec: float = 0.8,
        parent=None,
    ) -> None:
        super().__init__(parent)
        self.corpus_dir = corpus_dir
        self.play_dev = play_dev
        self.rec_dev = rec_dev
        self.out_dir = out_dir
        self.sys_name = sys_name
        self.process_kw = process_kw
        self.gap_sec = gap_sec
        self._cancel = False

    def request_cancel(self) -> None:
        self._cancel = True

    def run(self) -> None:
        try:
            import csv

            files = sorted(
                p for p in self.corpus_dir.rglob("*") if p.is_file() and p.suffix.lower() in AUDIO_EXTS
            )
            if not files:
                raise FileNotFoundError(f"未在目录中找到干音文件：{self.corpus_dir}")

            self.out_dir.mkdir(parents=True, exist_ok=True)
            rows: List[Dict[str, Any]] = []
            mon = ProcessPerfMonitor(process_keyword=self.process_kw) if self.process_kw else None
            if mon is not None:
                mon.start()

            try:
                for idx, fp in enumerate(files, 1):
                    if self._cancel:
                        raise RuntimeError("用户已手动停止采集")
                    rel = fp.relative_to(self.corpus_dir)
                    dest = (self.out_dir / rel).with_suffix(".wav")
                    dest.parent.mkdir(parents=True, exist_ok=True)

                    pct = int(((idx - 1) / len(files)) * 95) + 2
                    self.progress.emit(pct, f"[{idx}/{len(files)}] 正在播录：{rel} ...")

                    trimmed, meta = run_loopback_clip(
                        src_path=fp,
                        play_dev=self.play_dev,
                        rec_dev=self.rec_dev,
                        sr=48000,
                        lead_pad_sec=0.5,
                        tail_pad_sec=1.5,
                    )
                    sf.write(str(dest), trimmed, 48000, subtype="PCM_16")
                    meta["system"] = self.sys_name
                    meta["relative_file"] = str(rel).replace("\\", "/")
                    meta["output_wav"] = str(dest)
                    rows.append(meta)

                    warn = f" [注意] {meta['warning']}" if meta.get("warning") else ""
                    self.progress.emit(
                        int((idx / len(files)) * 95) + 2,
                        f"✓ [{idx}/{len(files)}] {rel} | 延迟 {meta['latency_ms']:.1f}ms [{meta['latency_grade']}] | 相关度 {meta['envelope_corr']:.3f} | 响度 {meta['active_rms_db']:.1f} dBFS{warn}",
                    )
                    if idx < len(files) and self.gap_sec > 0:
                        time.sleep(self.gap_sec)
            finally:
                perf_summary = mon.stop() if mon is not None else None

            csv_path = self.out_dir / "perf_latency.csv"
            fields = [
                "system",
                "relative_file",
                "latency_ms",
                "latency_grade",
                "latency_tier",
                "envelope_corr",
                "active_rms_db",
                "peak_amp",
                "clipped",
                "source_duration_sec",
                "captured_duration_sec",
                "sample_rate",
                "warning",
                "output_wav",
            ]
            with open(csv_path, "w", newline="", encoding="utf-8-sig") as f:
                w = csv.DictWriter(f, fieldnames=fields)
                w.writeheader()
                for r in rows:
                    w.writerow({k: r.get(k) for k in fields})

            valid_lat = [r["latency_ms"] for r in rows if r["envelope_corr"] >= 0.35]
            avg_lat = round(float(np.mean(valid_lat)), 2) if valid_lat else 0.0
            p95_lat = round(float(np.percentile(valid_lat, 95)), 2) if valid_lat else 0.0
            grade, tier = classify_latency_grade(avg_lat)

            summary = {
                "system": self.sys_name,
                "out_dir": str(self.out_dir),
                "clips": len(rows),
                "valid_clips": len(valid_lat),
                "avg_latency_ms": avg_lat,
                "p95_latency_ms": p95_lat,
                "latency_grade": grade,
                "latency_tier": tier,
                "process_perf": perf_summary,
                "perf_csv": str(csv_path),
            }
            (self.out_dir / "capture_summary.json").write_text(
                json.dumps(summary, ensure_ascii=False, indent=2), encoding="utf-8"
            )
            self.progress.emit(100, f"采集完成：{self.sys_name}（均值延迟 {avg_lat:.1f} ms · {grade} 级）")
            self.finished_ok.emit(summary)
        except Exception:
            self.failed.emit(traceback.format_exc()[-800:])


class BlindWebExportWorker(QThread):
    finished_ok = Signal(dict)
    failed = Signal(str)

    def __init__(
        self,
        systems: List[Tuple[str, str]],
        out_dir: Path,
        title: str,
        default_lang: str,
        source_dir: Optional[str],
        max_pairs: int,
        min_listen_sec: float,
        submit_url: str,
        parent=None,
    ) -> None:
        super().__init__(parent)
        self.systems = systems
        self.out_dir = out_dir
        self.title = title
        self.default_lang = default_lang
        self.source_dir = source_dir
        self.max_pairs = max_pairs
        self.min_listen_sec = min_listen_sec
        self.submit_url = submit_url

    def run(self) -> None:
        try:
            res = export_blind_web_bundle(
                systems=self.systems,
                out_dir=self.out_dir,
                title=self.title,
                default_lang=self.default_lang,
                source_dir=self.source_dir or None,
                max_pairs=self.max_pairs,
                min_listen_sec=self.min_listen_sec,
                submit_url=self.submit_url,
            )
            self.finished_ok.emit(res)
        except Exception:
            self.failed.emit(traceback.format_exc()[-800:])


class TestWizardTab(QWidget):
    """Beginner-friendly 4-step wizard covering the complete competitor benchmark & blind-test loop."""

    play_requested = Signal(str, str)
    send_to_batch_requested = Signal(str, list, str, str, bool)
    audio_capture_starting = Signal()

    def __init__(self, cfg: dict, parent=None) -> None:
        super().__init__(parent)
        self.cfg = cfg
        self._cur_step = 0
        self._rec_stream = None
        self._rec_frames: List[np.ndarray] = []
        self._rec_lock = threading.Lock()
        self._rec_start_ts = 0.0
        self._rec_timer = QTimer(self)
        self._rec_timer.timeout.connect(self._tick_rec_timer)

        self._fetch_worker: Optional[FetchFleursWorker] = None
        self._build_worker: Optional[BuildCorpusWorker] = None
        self._cap_worker: Optional[LoopbackCaptureWorker] = None
        self._blind_worker: Optional[BlindWebExportWorker] = None

        self._captured_systems: List[Dict[str, Any]] = []
        self._last_site_dir: Optional[Path] = None

        self._build_ui()
        self._refresh_step1_table()
        self._refresh_audio_devices()
        self._goto_step(0)

    def _build_ui(self) -> None:
        root_lay = QVBoxLayout(self)
        root_lay.setContentsMargins(20, 14, 20, 12)
        root_lay.setSpacing(12)

        # Top 4-Step Stepper Navigation
        stepper = QFrame()
        stepper.setObjectName("Card")
        sl = QHBoxLayout(stepper)
        sl.setContentsMargins(12, 8, 12, 8)
        sl.setSpacing(8)
        self.step_btns: List[QPushButton] = []
        step_titles = [
            tr("wiz.step1"),
            tr("wiz.step2"),
            tr("wiz.step3"),
            tr("wiz.step4"),
        ]
        for idx, title in enumerate(step_titles):
            btn = QPushButton(title)
            btn.setCheckable(True)
            btn.setFixedHeight(34)
            btn.setCursor(Qt.PointingHandCursor)
            btn.clicked.connect(lambda _=False, i=idx: self._goto_step(i))
            self.step_btns.append(btn)
            sl.addWidget(btn, 1)
        root_lay.addWidget(stepper)

        # Main Step Pages
        self.step_stack = QStackedWidget()
        self.step_stack.addWidget(self._wrap_scroll(self._build_step1()))
        self.step_stack.addWidget(self._wrap_scroll(self._build_step2()))
        self.step_stack.addWidget(self._wrap_scroll(self._build_step3()))
        self.step_stack.addWidget(self._wrap_scroll(self._build_step4()))
        root_lay.addWidget(self.step_stack, 1)

        # Sticky Bottom Prev/Next Navigation
        nav = QHBoxLayout()
        self.btn_prev_step = QPushButton(tr("wiz.prev"))
        self.btn_prev_step.setFixedHeight(34)
        self.btn_prev_step.clicked.connect(lambda: self._goto_step(self._cur_step - 1))
        self.lbl_step_hint = QLabel("")
        self.lbl_step_hint.setObjectName("SubHint")
        self.btn_next_step = QPushButton(tr("wiz.next"))
        self.btn_next_step.setObjectName("TonalBtn")
        self.btn_next_step.setFixedHeight(34)
        self.btn_next_step.clicked.connect(lambda: self._goto_step(self._cur_step + 1))
        nav.addWidget(self.btn_prev_step)
        nav.addStretch(1)
        nav.addWidget(self.lbl_step_hint)
        nav.addStretch(1)
        nav.addWidget(self.btn_next_step)
        root_lay.addLayout(nav)

    def _wrap_scroll(self, inner: QWidget) -> QScrollArea:
        sa = QScrollArea()
        sa.setWidgetResizable(True)
        sa.setFrameShape(QFrame.NoFrame)
        sa.setWidget(inner)
        return sa

    def _goto_step(self, idx: int) -> None:
        self._cur_step = max(0, min(3, idx))
        self.step_stack.setCurrentIndex(self._cur_step)
        for i, btn in enumerate(self.step_btns):
            active = i == self._cur_step
            btn.setChecked(active)
            if active:
                btn.setStyleSheet(
                    "QPushButton { background: #E8F0FE; color: #1A73E8; border: 1.5px solid #1A73E8; border-radius: 8px; font-weight: 700; }"
                )
            else:
                btn.setStyleSheet(
                    "QPushButton { background: #F8F9FA; color: #5F6368; border: 1px solid #E0E3E7; border-radius: 8px; font-weight: 500; }"
                    "QPushButton:hover { background: #F1F3F4; color: #202124; }"
                )
        self.btn_prev_step.setEnabled(self._cur_step > 0)
        self.btn_next_step.setEnabled(self._cur_step < 3)
        hints = [
            tr("wiz.hint1"),
            tr("wiz.hint2"),
            tr("wiz.hint3"),
            tr("wiz.hint4"),
        ]
        self.lbl_step_hint.setText(hints[self._cur_step])
        if self._cur_step == 2:
            self._sync_step3_view()

    # ==================== STEP 1: DRY CORPUS ====================
    def _build_step1(self) -> QWidget:
        w = QWidget()
        lay = QVBoxLayout(w)
        lay.setContentsMargins(4, 4, 4, 4)
        lay.setSpacing(12)

        # Top language & raw dir row
        top_card = QFrame()
        top_card.setObjectName("SubtleCard")
        tl = QHBoxLayout(top_card)
        tl.setContentsMargins(14, 10, 14, 10)
        tl.setSpacing(10)
        tl.addWidget(QLabel(tr("wiz.s1_lang_lbl")))
        self.cmb_wiz_lang = QComboBox()
        self.cmb_wiz_lang.setSizeAdjustPolicy(QComboBox.AdjustToMinimumContentsLengthWithIcon)
        self.cmb_wiz_lang.setMinimumContentsLength(18)
        for code, key in [
            ("zh", "wiz.s1_lang_zh"),
            ("en", "wiz.s1_lang_en"),
            ("ru", "wiz.s1_lang_ru"),
            ("pt", "wiz.s1_lang_pt"),
            ("es", "wiz.s1_lang_es"),
        ]:
            self.cmb_wiz_lang.addItem(tr(key), code)
        init_wiz_l = resolve_speech_language(str(self.cfg.get("runtime", {}).get("language", "auto")))
        if init_wiz_l not in ("zh", "en", "ru", "pt", "es"):
            init_wiz_l = "en"
        wiz_idx = self.cmb_wiz_lang.findData(init_wiz_l)
        if wiz_idx >= 0:
            self.cmb_wiz_lang.setCurrentIndex(wiz_idx)
        self.cmb_wiz_lang.currentIndexChanged.connect(self._on_wiz_lang_changed)
        tl.addWidget(self.cmb_wiz_lang)

        self.btn_extract_vid_raw = QPushButton(tr("wiz.s1_btn_vid"))
        self.btn_extract_vid_raw.setObjectName("TonalBtn")
        self.btn_extract_vid_raw.setToolTip(tr("wiz.s1_btn_vid_tip"))
        self.btn_extract_vid_raw.clicked.connect(self._extract_videos_to_raw)

        self.btn_fetch_fleurs = QPushButton(tr("wiz.s1_btn_fleurs"))
        self.btn_fetch_fleurs.setObjectName("TonalBtn")
        self.btn_fetch_fleurs.clicked.connect(self._start_fetch_fleurs)
        tl.addStretch(1)
        tl.addWidget(self.btn_extract_vid_raw)
        tl.addWidget(self.btn_fetch_fleurs)
        lay.addWidget(top_card)

        # Middle split: Left prompt table + Right interactive microphone recorder
        mid = QHBoxLayout()
        mid.setSpacing(12)

        left_card = QFrame()
        left_card.setObjectName("Card")
        ll = QVBoxLayout(left_card)
        ll.setContentsMargins(12, 10, 12, 10)
        lbl_tbl_p = QLabel(tr("wiz.s1_tbl_hdr"))
        lbl_tbl_p.setWordWrap(True)
        ll.addWidget(lbl_tbl_p)
        self.tbl_prompts = QTableWidget(0, 3)
        self.tbl_prompts.setHorizontalHeaderLabels(tr("wiz.s1_tbl_cols").split("|"))
        self.tbl_prompts.verticalHeader().setVisible(False)
        self.tbl_prompts.verticalHeader().setDefaultSectionSize(30)
        self.tbl_prompts.setSelectionBehavior(QTableWidget.SelectRows)
        self.tbl_prompts.setSelectionMode(QTableWidget.SingleSelection)
        self.tbl_prompts.horizontalHeader().setSectionResizeMode(1, QHeaderView.Stretch)
        self.tbl_prompts.setColumnWidth(0, 82)
        self.tbl_prompts.setColumnWidth(2, 92)
        self.tbl_prompts.currentCellChanged.connect(lambda r, *_: self._on_prompt_selected(r))
        ll.addWidget(self.tbl_prompts, 1)
        mid.addWidget(left_card, 4)

        right_card = QFrame()
        right_card.setObjectName("Card")
        rl = QVBoxLayout(right_card)
        rl.setContentsMargins(16, 14, 16, 14)
        rl.setSpacing(10)

        self.lbl_prompt_meta = QLabel(tr("wiz.s1_prompt_idle"))
        self.lbl_prompt_meta.setStyleSheet("color:#1A73E8;font-weight:700;")
        self.lbl_prompt_text = QLabel("")
        self.lbl_prompt_text.setWordWrap(True)
        self.lbl_prompt_text.setStyleSheet(
            "font-size:15px;font-weight:600;color:#202124;background:#F8F9FA;padding:12px;border-radius:10px;border:1px solid #E8EAED;"
        )

        mic_row = QHBoxLayout()
        mic_row.addWidget(QLabel(tr("wiz.s1_mic_lbl")))
        self.cmb_rec_mic = QComboBox()
        self.cmb_rec_mic.setSizeAdjustPolicy(QComboBox.AdjustToMinimumContentsLengthWithIcon)
        self.cmb_rec_mic.setMinimumContentsLength(18)
        btn_ref_mic = QPushButton(tr("wiz.btn_refresh"))
        btn_ref_mic.setObjectName("MiniBtn")
        btn_ref_mic.clicked.connect(self._refresh_audio_devices)
        mic_row.addWidget(self.cmb_rec_mic, 1)
        mic_row.addWidget(btn_ref_mic)

        rec_btns = QHBoxLayout()
        self.btn_rec_toggle = QPushButton(tr("wiz.s1_btn_rec"))
        self.btn_rec_toggle.setObjectName("PrimaryBtn")
        self.btn_rec_toggle.setFixedHeight(38)
        self.btn_rec_toggle.clicked.connect(self._toggle_mic_record)

        self.btn_play_dry = QPushButton(tr("wiz.s1_btn_play"))
        self.btn_play_dry.setObjectName("TonalBtn")
        self.btn_play_dry.setFixedHeight(38)
        self.btn_play_dry.clicked.connect(self._play_selected_dry)

        btn_open_raw = QPushButton(tr("wiz.s1_btn_open"))
        btn_open_raw.setFixedHeight(38)
        btn_open_raw.clicked.connect(lambda: open_in_file_manager(self._raw_dir()))

        rec_btns.addWidget(self.btn_rec_toggle, 2)
        rec_btns.addWidget(self.btn_play_dry, 1)
        rec_btns.addWidget(btn_open_raw)

        self.lbl_rec_state = QLabel(tr("wiz.s1_rec_idle"))
        self.lbl_rec_state.setObjectName("SubHint")
        self.lbl_rec_state.setWordWrap(True)

        rl.addWidget(self.lbl_prompt_meta)
        rl.addWidget(self.lbl_prompt_text)
        rl.addLayout(mic_row)
        rl.addLayout(rec_btns)
        rl.addWidget(self.lbl_rec_state)
        rl.addStretch(1)
        mid.addWidget(right_card, 5)
        lay.addLayout(mid, 1)

        # Bottom Step 1 Card: One-click synthesize 4-condition benchmark corpus
        syn_card = QFrame()
        syn_card.setObjectName("Card")
        syl = QVBoxLayout(syn_card)
        syl.setContentsMargins(14, 12, 14, 12)
        syl.setSpacing(8)
        lbl_syn_h = QLabel(tr("wiz.s1_syn_hdr"))
        lbl_syn_h.setWordWrap(True)
        syl.addWidget(lbl_syn_h)

        r_syn = QHBoxLayout()
        r_syn.addWidget(QLabel(tr("wiz.s1_syn_lbl")))
        self.cmb_syn_mode = QComboBox()
        self.cmb_syn_mode.setSizeAdjustPolicy(QComboBox.AdjustToMinimumContentsLengthWithIcon)
        self.cmb_syn_mode.setMinimumContentsLength(18)
        self.cmb_syn_mode.addItem(tr("wiz.s1_syn_all"), "all")
        self.cmb_syn_mode.addItem(tr("wiz.s1_syn_split"), "split")
        r_syn.addWidget(self.cmb_syn_mode, 1)
        r_syn.addWidget(QLabel(tr("wiz.s1_snr_lbl")))
        self.spn_snr = QDoubleSpinBox()
        self.spn_snr.setRange(4.0, 25.0)
        self.spn_snr.setValue(12.0)
        self.spn_snr.setSingleStep(1.0)
        r_syn.addWidget(self.spn_snr)

        self.btn_build_corpus = QPushButton(tr("wiz.s1_btn_gen"))
        self.btn_build_corpus.setObjectName("PrimaryBtn")
        self.btn_build_corpus.setFixedHeight(36)
        self.btn_build_corpus.clicked.connect(self._start_build_corpus)
        r_syn.addWidget(self.btn_build_corpus)
        syl.addLayout(r_syn)

        self.lbl_step1_res = QLabel(tr("wiz.s1_syn_idle"))
        self.lbl_step1_res.setObjectName("SubHint")
        self.lbl_step1_res.setWordWrap(True)
        syl.addWidget(self.lbl_step1_res)
        lay.addWidget(syn_card)
        return w

    def _wiz_lang(self) -> str:
        return str(self.cmb_wiz_lang.currentData() or "zh")

    def _raw_dir(self) -> Path:
        p = ROOT_DIR / "sample_audio" / f"raw_{self._wiz_lang()}"
        p.mkdir(parents=True, exist_ok=True)
        return p

    def _corpus_dir(self) -> Path:
        return ROOT_DIR / "sample_audio" / "corpus" / self._wiz_lang()

    def _on_wiz_lang_changed(self) -> None:
        lang = self._wiz_lang()
        self._refresh_step1_table()
        # Default to 'split' for overseas FLEURS 12-clip sets, 'all' if few custom clips
        self.cmb_syn_mode.setCurrentIndex(1 if lang != "zh" else 0)
        self.inp_cap_corpus.setText(str(self._corpus_dir()))
        # Sync Step 4 default web language
        idx_w = self.cmb_web_lang.findData("en" if lang not in ("en", "ru", "pt", "zh") else lang)
        if idx_w >= 0:
            self.cmb_web_lang.setCurrentIndex(idx_w)

    def _refresh_step1_table(self) -> None:
        lang = self._wiz_lang()
        prompts = GAMING_SCRIPTS.get(lang, GAMING_SCRIPTS["en"])
        raw_d = self._raw_dir()
        self.tbl_prompts.setRowCount(len(prompts))
        for i, pr in enumerate(prompts):
            fp = raw_d / f"{pr['id']}.wav"
            done = fp.is_file() and fp.stat().st_size > 1000
            for c, val in enumerate([pr["id"], f"{pr['cond']} ({pr['gender']})", tr("wiz.s1_st_done") if done else tr("wiz.s1_st_todo")]):
                it = QTableWidgetItem(val)
                it.setFlags(it.flags() & ~Qt.ItemIsEditable)
                it.setTextAlignment(Qt.AlignCenter if c != 1 else Qt.AlignLeft | Qt.AlignVCenter)
                if c == 2:
                    it.setForeground(QColor("#137333" if done else "#B06000"))
                self.tbl_prompts.setItem(i, c, it)
        if prompts:
            self.tbl_prompts.selectRow(0)
            self._on_prompt_selected(0)

    def _on_prompt_selected(self, row: int) -> None:
        lang = self._wiz_lang()
        prompts = GAMING_SCRIPTS.get(lang, GAMING_SCRIPTS["en"])
        if 0 <= row < len(prompts):
            pr = prompts[row]
            self.lbl_prompt_meta.setText(tr("wiz.s1_prompt_meta", id=pr["id"], cond=pr["cond"], gender=pr["gender"]))
            self.lbl_prompt_text.setText(pr["text"])

    def _toggle_mic_record(self) -> None:
        if self._rec_stream is not None:
            self._stop_mic_record()
            return

        dev_data = self.cmb_rec_mic.currentData()
        if dev_data is None:
            QMessageBox.warning(self, tr("wiz.s1_no_mic_title"), tr("wiz.s1_no_mic_body"))
            return
        dev_idx = int(dev_data)
        self.audio_capture_starting.emit()
        try:
            import sounddevice as sd

            _, dev_info = resolve_device_index(dev_idx, "input")
            in_ch = _negotiate_channels(dev_idx, int(dev_info["channels"]), 48000, is_output=False)
            self._rec_frames = []

            def _cb(indata, frames, time_info, status) -> None:
                mono = indata[:, 0].copy() if in_ch == 1 else np.mean(indata[:, : min(2, in_ch)], axis=1)
                with self._rec_lock:
                    self._rec_frames.append(mono.astype(np.float32))

            self._rec_stream = sd.InputStream(device=dev_idx, samplerate=48000, channels=in_ch, dtype="float32", callback=_cb)
            self._rec_stream.start()
            self._rec_start_ts = time.monotonic()
            self._rec_timer.start(200)
            self.btn_rec_toggle.setText(tr("wiz.s1_btn_stop_rec"))
            self.lbl_rec_state.setText(tr("wiz.s1_rec_running", name=f"{self._wiz_lang()}_...", sec=0.0))
            self.lbl_rec_state.setStyleSheet("color:#D93025;font-weight:700;")
        except Exception as exc:
            self._rec_stream = None
            QMessageBox.critical(self, tr("wiz.s1_no_mic_title"), str(exc))

    def _tick_rec_timer(self) -> None:
        el = max(0.0, time.monotonic() - self._rec_start_ts)
        self.lbl_rec_state.setText(tr("wiz.s1_rec_running", name="", sec=el))

    def _stop_mic_record(self) -> None:
        self._rec_timer.stop()
        try:
            self._rec_stream.stop()
            self._rec_stream.close()
        except Exception:
            pass
        self._rec_stream = None
        self.btn_rec_toggle.setText(tr("wiz.s1_btn_rec"))
        self.lbl_rec_state.setStyleSheet("")

        with self._rec_lock:
            wav = np.concatenate(self._rec_frames) if self._rec_frames else np.zeros(0, dtype=np.float32)
        if len(wav) < 4800:
            self.lbl_rec_state.setText(tr("wiz.s1_rec_empty"))
            return

        row = max(0, self.tbl_prompts.currentRow())
        lang = self._wiz_lang()
        prompts = GAMING_SCRIPTS.get(lang, GAMING_SCRIPTS["en"])
        pid = prompts[row]["id"] if row < len(prompts) else f"{lang}_{int(time.time())}"
        fp = self._raw_dir() / f"{pid}.wav"
        sf.write(str(fp), wav, 48000, subtype="PCM_16")
        peak_v = float(np.max(np.abs(wav))) if len(wav) else 0.0
        warn_s = tr("wiz.s1_rec_clip_warn") if peak_v >= 0.95 else ""
        self.lbl_rec_state.setText(tr("wiz.s1_rec_saved", name=fp.name, dur=len(wav) / 48000.0, peak=peak_v, warn=warn_s))
        self._refresh_step1_table()
        if row + 1 < len(prompts):
            self.tbl_prompts.selectRow(row + 1)

    def _play_selected_dry(self) -> None:
        row = max(0, self.tbl_prompts.currentRow())
        lang = self._wiz_lang()
        prompts = GAMING_SCRIPTS.get(lang, GAMING_SCRIPTS["en"])
        if 0 <= row < len(prompts):
            fp = self._raw_dir() / f"{prompts[row]['id']}.wav"
            if fp.is_file():
                self.play_requested.emit(str(fp), fp.name)
            else:
                QMessageBox.information(self, tr("wiz.s1_need_take_title"), tr("wiz.s1_need_take_body", id=prompts[row]["id"]))

    def _extract_videos_to_raw(self) -> None:
        fps, _ = QFileDialog.getOpenFileNames(self, tr("wiz.s1_vid_title"), "", get_video_filter())
        if not fps:
            return
        raw_d = self._raw_dir()
        summary = extract_audio_tracks_to_wav(fps, raw_d, target_sr=48000)
        ext = summary["extracted"]
        fail = summary["failed"]
        notes = summary["multi_track_notes"]
        msg_lines = [tr("wiz.s1_vid_done", n=len(ext), dir=raw_d)]
        if notes:
            msg_lines.append(tr("drop.vid_multitrack", notes="; ".join(notes[:3])))
        if fail:
            msg_lines.append(tr("drop.vid_skipped", n=len(fail), name=Path(fail[0]["path"]).name))
        if ext:
            self.lbl_step1_res.setText(f"✓ {msg_lines[0]}")
            QMessageBox.information(self, tr("drop.vid_done_title"), "\n".join(msg_lines))
        else:
            QMessageBox.warning(self, tr("drop.vid_none_title"), "\n".join(msg_lines))
        self._refresh_step1_table()

    def _start_fetch_fleurs(self) -> None:
        lang = self._wiz_lang()
        out_raw = self._raw_dir()
        self.btn_fetch_fleurs.setEnabled(False)
        self.lbl_step1_res.setText(tr("wiz.s1_fleurs_running", lang=lang))
        self._fetch_worker = FetchFleursWorker(lang, out_raw, count=12, mirror_mode=str(self.cfg.get("runtime", {}).get("hf_mirror", "auto")), parent=self)
        self._fetch_worker.finished_ok.connect(self._on_fetch_done)
        self._fetch_worker.failed.connect(self._on_fetch_err)
        self._fetch_worker.start()

    def _on_fetch_done(self, res: dict) -> None:
        self.btn_fetch_fleurs.setEnabled(True)
        msg = tr("wiz.s1_fleurs_ok", n=res["fetched_clips"], lang=self._wiz_lang(), dir=res["out_dir"])
        self.lbl_step1_res.setText(f"✓ {msg}")
        QMessageBox.information(self, tr("wiz.s1_btn_fleurs"), msg)

    def _on_fetch_err(self, err: str) -> None:
        self.btn_fetch_fleurs.setEnabled(True)
        self.lbl_step1_res.setText(tr("wiz.s1_fleurs_err"))
        QMessageBox.critical(self, tr("wiz.s1_fleurs_err"), err)

    def _start_build_corpus(self) -> None:
        raw_d = self._raw_dir()
        out_c = self._corpus_dir()
        lang = self._wiz_lang()
        mode = str(self.cmb_syn_mode.currentData() or "all")
        snr = float(self.spn_snr.value())
        self.btn_build_corpus.setEnabled(False)
        self.lbl_step1_res.setText(tr("wiz.s1_syn_running"))
        self._build_worker = BuildCorpusWorker(raw_d, out_c, lang, mode, snr, parent=self)
        self._build_worker.finished_ok.connect(self._on_build_done)
        self._build_worker.failed.connect(self._on_build_err)
        self._build_worker.start()

    def _on_build_done(self, res: dict) -> None:
        self.btn_build_corpus.setEnabled(True)
        self.inp_cap_corpus.setText(res["out_dir"])
        self.lbl_step1_res.setText(
            tr("wiz.s1_syn_done", files=res["input_files"], clips=res["generated_clips"], dir=res["out_dir"])
        )
        QMessageBox.information(self, tr("wiz.s1_syn_done_title"), tr("wiz.s1_syn_done_body", clips=res["generated_clips"]))

    def _on_build_err(self, err: str) -> None:
        self.btn_build_corpus.setEnabled(True)
        self.lbl_step1_res.setText(tr("wiz.s1_syn_err"))
        QMessageBox.critical(self, tr("wiz.s1_syn_err"), err)

    # ==================== STEP 2: VIRTUAL CABLE LOOPBACK CAPTURE ====================
    def _build_step2(self) -> QWidget:
        w = QWidget()
        lay = QVBoxLayout(w)
        lay.setContentsMargins(4, 4, 4, 4)
        lay.setSpacing(12)

        guide = QFrame()
        guide.setObjectName("SubtleCard")
        gl = QVBoxLayout(guide)
        gl.setContentsMargins(14, 10, 14, 10)
        guide_lbl = QLabel(tr("wiz.s2_guide_html"))
        guide_lbl.setWordWrap(True)
        gl.addWidget(guide_lbl)
        lay.addWidget(guide)

        form = QFrame()
        form.setObjectName("Card")
        fl = QVBoxLayout(form)
        fl.setContentsMargins(14, 12, 14, 12)
        fl.setSpacing(8)

        r1a = QHBoxLayout()
        r1a.addWidget(QLabel(tr("wiz.s2_play_dev")))
        self.cmb_play_dev = QComboBox()
        self.cmb_play_dev.setSizeAdjustPolicy(QComboBox.AdjustToMinimumContentsLengthWithIcon)
        self.cmb_play_dev.setMinimumContentsLength(20)
        r1a.addWidget(self.cmb_play_dev, 1)
        btn_ref_dev = QPushButton(tr("wiz.s2_btn_ref"))
        btn_ref_dev.setObjectName("MiniBtn")
        btn_ref_dev.clicked.connect(self._refresh_audio_devices)
        r1a.addWidget(btn_ref_dev)

        r1b = QHBoxLayout()
        r1b.addWidget(QLabel(tr("wiz.s2_rec_dev")))
        self.cmb_rec_dev = QComboBox()
        self.cmb_rec_dev.setSizeAdjustPolicy(QComboBox.AdjustToMinimumContentsLengthWithIcon)
        self.cmb_rec_dev.setMinimumContentsLength(20)
        r1b.addWidget(self.cmb_rec_dev, 1)

        r2 = QHBoxLayout()
        r2.addWidget(QLabel(tr("wiz.s2_corpus_lbl")))
        self.inp_cap_corpus = QLineEdit(str(self._corpus_dir()))
        btn_pick_c = QPushButton(tr("wiz.s2_btn_browse"))
        btn_pick_c.setObjectName("MiniBtn")
        btn_pick_c.clicked.connect(self._pick_cap_corpus)
        r2.addWidget(self.inp_cap_corpus, 1)
        r2.addWidget(btn_pick_c)

        r3 = QHBoxLayout()
        r3.addWidget(QLabel(tr("wiz.s2_sys_lbl")))
        self.inp_sys_name = QLineEdit("ours")
        self.inp_sys_name.setPlaceholderText(tr("wiz.s2_sys_ph"))
        self.inp_sys_name.setFixedWidth(180)
        r3.addWidget(self.inp_sys_name)
        r3.addWidget(QLabel(tr("wiz.s2_proc_lbl")))
        self.inp_proc_kw = QLineEdit("")
        self.inp_proc_kw.setPlaceholderText(tr("wiz.s2_proc_ph"))
        r3.addWidget(self.inp_proc_kw, 1)

        r4 = QHBoxLayout()
        self.btn_cap_run = QPushButton(tr("wiz.s2_btn_cap"))
        self.btn_cap_run.setObjectName("PrimaryBtn")
        self.btn_cap_run.setFixedHeight(38)
        self.btn_cap_run.clicked.connect(self._start_loopback_capture)

        self.btn_cap_stop = QPushButton(tr("wiz.s2_btn_stop"))
        self.btn_cap_stop.setObjectName("DangerBtn")
        self.btn_cap_stop.setFixedHeight(38)
        self.btn_cap_stop.setEnabled(False)
        self.btn_cap_stop.clicked.connect(lambda: self._cap_worker and self._cap_worker.request_cancel())

        r4.addWidget(self.btn_cap_run, 3)
        r4.addWidget(self.btn_cap_stop, 1)

        self.cap_prog = QProgressBar()
        self.cap_log = QTextBrowser()
        self.cap_log.setMaximumHeight(105)
        self.cap_log.setStyleSheet("background:#F8F9FA;border:1px solid #E8EAED;border-radius:8px;font-size:12px;")

        fl.addLayout(r1a)
        fl.addLayout(r1b)
        fl.addLayout(r2)
        fl.addLayout(r3)
        fl.addLayout(r4)
        fl.addWidget(self.cap_prog)
        fl.addWidget(self.cap_log)
        lay.addWidget(form)

        # Captured systems list
        cap_box = QFrame()
        cap_box.setObjectName("Card")
        cl = QVBoxLayout(cap_box)
        cl.setContentsMargins(14, 10, 14, 12)
        hdr = QHBoxLayout()
        hdr.addWidget(QLabel(tr("wiz.s2_list_hdr")))
        hdr.addStretch(1)
        btn_add_existing = QPushButton(tr("wiz.s2_btn_add_dir"))
        btn_add_existing.setObjectName("TonalBtn")
        btn_add_existing.clicked.connect(self._add_existing_captured_dir)
        hdr.addWidget(btn_add_existing)
        cl.addLayout(hdr)

        self.tbl_captured = QTableWidget(0, 5)
        self.tbl_captured.setHorizontalHeaderLabels(tr("wiz.s2_tbl_cols").split("|"))
        self.tbl_captured.verticalHeader().setVisible(False)
        self.tbl_captured.verticalHeader().setDefaultSectionSize(32)
        self.tbl_captured.horizontalHeader().setSectionResizeMode(3, QHeaderView.Stretch)
        self.tbl_captured.setColumnWidth(0, 125)
        self.tbl_captured.setColumnWidth(1, 80)
        self.tbl_captured.setColumnWidth(2, 130)
        self.tbl_captured.setColumnWidth(4, 64)
        self.tbl_captured.setMinimumHeight(110)
        cl.addWidget(self.tbl_captured)
        lay.addWidget(cap_box, 1)
        return w

    def _refresh_audio_devices(self) -> None:
        try:
            devs = list_audio_devices()
        except Exception:
            return

        # Step 1 physical mic picker
        self.cmb_rec_mic.clear()
        vtag = tr("wiz.s2_virtual_tag")
        non_virt = [d for d in devs["inputs"] if not d["is_virtual"]]
        for d in (non_virt + [d for d in devs["inputs"] if d["is_virtual"]]):
            nm = d["name"].replace("\r", "").replace("\n", " ")
            tag = vtag if d["is_virtual"] else ""
            self.cmb_rec_mic.addItem(f"[{d['index']}] {nm} ({d['hostapi']}){tag}", d["index"])

        # Step 2 playback (prefer CABLE Input on WASAPI)
        self.cmb_play_dev.clear()
        outs = sorted(devs["outputs"], key=lambda d: (0 if "cable input" in d["name"].lower() else (1 if d["is_virtual"] else 2), 0 if "wasapi" in d["hostapi"].lower() else 1, d["index"]))
        for d in outs:
            nm = d["name"].replace("\r", "").replace("\n", " ")
            tag = vtag if d["is_virtual"] else ""
            self.cmb_play_dev.addItem(f"[{d['index']}] {nm} ({d['hostapi']}){tag}", d["index"])

        # Step 2 capture (prefer virtual voice changer mics)
        self.cmb_rec_dev.clear()
        ins = sorted(devs["inputs"], key=lambda d: (0 if d["is_virtual"] and "cable" not in d["name"].lower() else (1 if d["is_virtual"] else 2), 0 if "wasapi" in d["hostapi"].lower() else 1, d["index"]))
        for d in ins:
            nm = d["name"].replace("\r", "").replace("\n", " ")
            tag = vtag if d["is_virtual"] else ""
            self.cmb_rec_dev.addItem(f"[{d['index']}] {nm} ({d['hostapi']}){tag}", d["index"])

    def _pick_cap_corpus(self) -> None:
        d = QFileDialog.getExistingDirectory(self, tr("wiz.s2_dlg_corpus"), str(ROOT_DIR / "sample_audio"))
        if d:
            self.inp_cap_corpus.setText(d)

    def _start_loopback_capture(self) -> None:
        cdir = Path(self.inp_cap_corpus.text().strip())
        if not cdir.is_dir():
            QMessageBox.warning(self, tr("wiz.s2_bad_dir_title"), tr("wiz.s2_bad_dir_body", dir=cdir))
            return
        sys_name = self.inp_sys_name.text().strip() or "system"
        play_d = self.cmb_play_dev.currentData()
        rec_d = self.cmb_rec_dev.currentData()
        if play_d is None or rec_d is None:
            QMessageBox.warning(self, tr("wiz.s2_no_dev_title"), tr("wiz.s2_no_dev_body"))
            return

        out_dir = ROOT_DIR / "captured" / self._wiz_lang() / sys_name
        proc_kw = self.inp_proc_kw.text().strip() or None
        self.audio_capture_starting.emit()
        self.btn_cap_run.setEnabled(False)
        self.btn_cap_stop.setEnabled(True)
        self.cap_log.clear()
        self.cap_prog.setValue(1)

        self._cap_worker = LoopbackCaptureWorker(cdir, int(play_d), int(rec_d), out_dir, sys_name, proc_kw, parent=self)
        self._cap_worker.progress.connect(lambda p, m: (self.cap_prog.setValue(p), self.cap_log.append(m)))
        self._cap_worker.finished_ok.connect(self._on_cap_done)
        self._cap_worker.failed.connect(self._on_cap_err)
        self._cap_worker.start()

    def _on_cap_done(self, summary: dict) -> None:
        self.btn_cap_run.setEnabled(True)
        self.btn_cap_stop.setEnabled(False)
        lat_txt = f"{summary['avg_latency_ms']:.1f}ms ({summary['latency_grade']})"
        self._register_captured_system(summary["system"], summary["out_dir"], summary["clips"], lat_txt)
        QMessageBox.information(
            self,
            tr("wiz.s2_cap_done_title"),
            tr("wiz.s2_cap_done_body", sys=summary["system"], valid=summary["valid_clips"], total=summary["clips"], lat=lat_txt),
        )

    def _on_cap_err(self, err: str) -> None:
        self.btn_cap_run.setEnabled(True)
        self.btn_cap_stop.setEnabled(False)
        self.cap_log.append(f"<span style='color:#D93025;'>{tr('wiz.s2_cap_err_log', err=err)}</span>")
        if "停止" not in err and "cancel" not in err.lower():
            QMessageBox.critical(self, tr("wiz.s2_cap_err_title"), err)

    def _add_existing_captured_dir(self) -> None:
        d = QFileDialog.getExistingDirectory(self, tr("wiz.s2_dlg_add_dir"), str(ROOT_DIR))
        if not d:
            return
        p = Path(d).resolve()
        cnt = sum(1 for f in p.rglob("*") if f.is_file() and f.suffix.lower() in AUDIO_EXTS)
        lat_txt = "-"
        sum_f = p / "capture_summary.json"
        if sum_f.is_file():
            try:
                js = json.loads(sum_f.read_text(encoding="utf-8"))
                lat_txt = f"{js.get('avg_latency_ms', 0):.1f}ms ({js.get('latency_grade', '-')})"
            except Exception:
                pass
        self._register_captured_system(p.name, str(p), cnt, lat_txt)

    def _register_captured_system(self, name: str, folder: str, count: int, lat_txt: str) -> None:
        self._captured_systems = [s for s in self._captured_systems if s["path"] != folder]
        self._captured_systems.append({"name": name, "path": folder, "count": count, "lat": lat_txt})
        self._refresh_captured_tables()

    def _refresh_captured_tables(self) -> None:
        self.tbl_captured.setRowCount(len(self._captured_systems))
        for i, s in enumerate(self._captured_systems):
            for c, val in enumerate([s["name"], str(s["count"]), s["lat"], s["path"]]):
                it = QTableWidgetItem(val)
                if c != 0:
                    it.setFlags(it.flags() & ~Qt.ItemIsEditable)
                if c in (1, 2):
                    it.setTextAlignment(Qt.AlignCenter)
                self.tbl_captured.setItem(i, c, it)
            btn = QPushButton("×")
            btn.setObjectName("MiniBtn")
            btn.clicked.connect(lambda _=False, p=s["path"]: self._remove_captured_system(p))
            self.tbl_captured.setCellWidget(i, 4, btn)
        self._sync_step3_view()

    def _remove_captured_system(self, path_str: str) -> None:
        self._captured_systems = [s for s in self._captured_systems if s["path"] != path_str]
        self._refresh_captured_tables()

    # ==================== STEP 3: ONE-CLICK 11-ENGINE EVAL ====================
    def _build_step3(self) -> QWidget:
        w = QWidget()
        lay = QVBoxLayout(w)
        lay.setContentsMargins(4, 4, 4, 4)
        lay.setSpacing(14)

        card = QFrame()
        card.setObjectName("Card")
        cl = QVBoxLayout(card)
        cl.setContentsMargins(20, 18, 20, 18)
        cl.setSpacing(12)

        t = QLabel(tr("wiz.s3_title"))
        t.setObjectName("KpiTitle")
        t.setWordWrap(True)
        cl.addWidget(t)

        self.lbl_step3_summary = QLabel("")
        self.lbl_step3_summary.setTextFormat(Qt.RichText)
        self.lbl_step3_summary.setStyleSheet("color:#3C4043;")
        self.lbl_step3_summary.setWordWrap(True)
        cl.addWidget(self.lbl_step3_summary)

        self.chk_auto_start_batch = QCheckBox(tr("wiz.s3_chk_auto"))
        self.chk_auto_start_batch.setChecked(True)
        cl.addWidget(self.chk_auto_start_batch)

        row = QHBoxLayout()
        self.btn_go_batch = QPushButton(tr("wiz.s3_btn_go"))
        self.btn_go_batch.setObjectName("PrimaryBtn")
        self.btn_go_batch.setFixedHeight(42)
        self.btn_go_batch.clicked.connect(self._emit_send_to_batch)

        btn_open_cap = QPushButton(tr("wiz.s3_btn_open"))
        btn_open_cap.setFixedHeight(42)
        btn_open_cap.clicked.connect(lambda: open_in_file_manager(ROOT_DIR / "captured"))
        row.addWidget(self.btn_go_batch, 2)
        row.addWidget(btn_open_cap, 1)
        cl.addLayout(row)

        lay.addWidget(card)
        lay.addStretch(1)
        return w

    def _sync_step3_view(self) -> None:
        lang = self._wiz_lang()
        cdir = Path(self.inp_cap_corpus.text().strip())
        texts_csv = cdir / "texts.csv"
        sys_lines = "<br>".join(
            tr("wiz.s3_line_item", name=s["name"], count=s["count"], lat=s["lat"], path=s["path"])
            for s in self._captured_systems
        )
        if not sys_lines:
            sys_lines = tr("wiz.s3_empty_lines")
        self.lbl_step3_summary.setText(
            tr(
                "wiz.s3_sum_html",
                lang=lang,
                cdir=str(cdir) if cdir.is_dir() else tr("wiz.s3_not_set"),
                texts=str(texts_csv) if texts_csv.is_file() else tr("wiz.s3_no_texts"),
                n=len(self._captured_systems),
                lines=sys_lines,
            )
        )

    def _emit_send_to_batch(self) -> None:
        if not self._captured_systems:
            QMessageBox.warning(self, tr("wiz.s3_need_sys_title"), tr("wiz.s3_need_sys_body"))
            return
        lang = self._wiz_lang()
        systems = [(s["name"], s["path"]) for s in self._captured_systems]
        cdir = self.inp_cap_corpus.text().strip()
        texts_f = Path(cdir) / "texts.csv"
        self.send_to_batch_requested.emit(
            lang,
            systems,
            cdir if Path(cdir).is_dir() else "",
            str(texts_f) if texts_f.is_file() else "",
            self.chk_auto_start_batch.isChecked(),
        )

    # ==================== STEP 4: OVERSEAS BLIND WEB & ANALYZE ====================
    def _build_step4(self) -> QWidget:
        w = QWidget()
        lay = QVBoxLayout(w)
        lay.setContentsMargins(4, 4, 4, 4)
        lay.setSpacing(12)

        # Card A: Export static blind test website
        exp_card = QFrame()
        exp_card.setObjectName("Card")
        el = QVBoxLayout(exp_card)
        el.setContentsMargins(16, 12, 16, 12)
        el.setSpacing(8)
        lbl_e_h = QLabel(tr("wiz.s4_exp_hdr"))
        lbl_e_h.setWordWrap(True)
        el.addWidget(lbl_e_h)

        r1 = QHBoxLayout()
        r1.addWidget(QLabel(tr("wiz.s4_title_lbl")))
        self.inp_web_title = QLineEdit("Gaming Voice Quality Blind Test")
        r1.addWidget(self.inp_web_title, 2)
        r1.addWidget(QLabel(tr("wiz.s4_lang_lbl")))
        self.cmb_web_lang = QComboBox()
        for c, lbl in [("en", "English"), ("ru", "Русский"), ("pt", "Português (BR)"), ("zh", "简体中文")]:
            self.cmb_web_lang.addItem(lbl, c)
        r1.addWidget(self.cmb_web_lang)

        r2 = QHBoxLayout()
        r2.addWidget(QLabel(tr("wiz.s4_pairs_lbl")))
        self.spn_pairs = QSpinBox()
        self.spn_pairs.setRange(1, 30)
        self.spn_pairs.setValue(8)
        r2.addWidget(self.spn_pairs)
        r2.addWidget(QLabel(tr("wiz.s4_min_lbl")))
        self.spn_min_listen = QDoubleSpinBox()
        self.spn_min_listen.setRange(0.0, 15.0)
        self.spn_min_listen.setValue(3.0)
        r2.addWidget(self.spn_min_listen)
        r2.addWidget(QLabel(tr("wiz.s4_hook_lbl")))
        self.inp_submit_url = QLineEdit()
        self.inp_submit_url.setPlaceholderText(tr("wiz.s4_hook_ph"))
        r2.addWidget(self.inp_submit_url, 1)

        r3 = QHBoxLayout()
        self.btn_exp_web = QPushButton(tr("wiz.s4_btn_exp"))
        self.btn_exp_web.setObjectName("PrimaryBtn")
        self.btn_exp_web.setFixedHeight(36)
        self.btn_exp_web.clicked.connect(self._start_export_blind_web)
        self.btn_open_site = QPushButton(tr("wiz.s4_btn_open_site"))
        self.btn_open_site.setFixedHeight(36)
        self.btn_open_site.setEnabled(False)
        self.btn_open_site.clicked.connect(lambda: self._last_site_dir and open_in_file_manager(self._last_site_dir))
        r3.addWidget(self.btn_exp_web, 2)
        r3.addWidget(self.btn_open_site, 1)

        self.lbl_web_out = QLabel(tr("wiz.s4_web_hint"))
        self.lbl_web_out.setObjectName("SubHint")
        self.lbl_web_out.setWordWrap(True)

        el.addLayout(r1)
        el.addLayout(r2)
        el.addLayout(r3)
        el.addWidget(self.lbl_web_out)
        lay.addWidget(exp_card)

        # Card B: Analyze votes & compute p-value
        ana_card = QFrame()
        ana_card.setObjectName("Card")
        al = QVBoxLayout(ana_card)
        al.setContentsMargins(16, 12, 16, 12)
        al.setSpacing(8)
        lbl_a_h = QLabel(tr("wiz.s4_ana_hdr"))
        lbl_a_h.setWordWrap(True)
        al.addWidget(lbl_a_h)

        a1 = QHBoxLayout()
        self.inp_key_path = QLineEdit(str(ROOT_DIR / "blind_study" / "answer_key.json"))
        btn_pk = QPushButton(tr("wiz.s4_btn_key"))
        btn_pk.setObjectName("MiniBtn")
        btn_pk.clicked.connect(lambda: self._pick_file_into(self.inp_key_path, "JSON (*.json)"))
        a1.addWidget(QLabel(tr("wiz.s4_key_lbl")))
        a1.addWidget(self.inp_key_path, 1)
        a1.addWidget(btn_pk)

        a2 = QHBoxLayout()
        self.inp_votes_dir = QLineEdit(str(ROOT_DIR / "blind_study" / "votes"))
        btn_pv = QPushButton(tr("wiz.s4_btn_votes"))
        btn_pv.setObjectName("MiniBtn")
        btn_pv.clicked.connect(lambda: self._pick_dir_into(self.inp_votes_dir))
        btn_run_ana = QPushButton(tr("wiz.s4_btn_ana"))
        btn_run_ana.setObjectName("TonalBtn")
        btn_run_ana.setFixedHeight(34)
        btn_run_ana.clicked.connect(self._run_analyze_votes)
        a2.addWidget(QLabel(tr("wiz.s4_votes_lbl")))
        a2.addWidget(self.inp_votes_dir, 1)
        a2.addWidget(btn_pv)
        a2.addWidget(btn_run_ana)

        self.txt_ana_out = QTextBrowser()
        self.txt_ana_out.setMinimumHeight(130)
        self.txt_ana_out.setStyleSheet("background:#F8F9FA;border:1px solid #E8EAED;border-radius:8px;padding:6px;")
        self.txt_ana_out.setHtml(f"<span style='color:#5F6368;'>{tr('wiz.s4_ana_idle')}</span>")

        al.addLayout(a1)
        al.addLayout(a2)
        al.addWidget(self.txt_ana_out, 1)
        lay.addWidget(ana_card, 1)
        return w

    def _pick_file_into(self, edit: QLineEdit, flt: str) -> None:
        fp, _ = QFileDialog.getOpenFileName(self, tr("wiz.dlg_pick_file"), str(ROOT_DIR), flt)
        if fp:
            edit.setText(fp)

    def _pick_dir_into(self, edit: QLineEdit) -> None:
        dp = QFileDialog.getExistingDirectory(self, tr("wiz.dlg_pick_dir"), str(ROOT_DIR))
        if dp:
            edit.setText(dp)

    def _start_export_blind_web(self) -> None:
        if len(self._captured_systems) < 2:
            QMessageBox.warning(self, tr("wiz.s4_need2_title"), tr("wiz.s4_need2_body"))
            return
        out_dir = ROOT_DIR / f"blind_study_{self._wiz_lang()}"
        systems = [(s["name"], s["path"]) for s in self._captured_systems]
        src_dir = self.inp_cap_corpus.text().strip()
        self.btn_exp_web.setEnabled(False)
        self.lbl_web_out.setText(tr("wiz.s4_exp_running"))

        self._blind_worker = BlindWebExportWorker(
            systems=systems,
            out_dir=out_dir,
            title=self.inp_web_title.text().strip() or "Gaming Voice Blind Test",
            default_lang=str(self.cmb_web_lang.currentData() or "en"),
            source_dir=src_dir if Path(src_dir).is_dir() else None,
            max_pairs=int(self.spn_pairs.value()),
            min_listen_sec=float(self.spn_min_listen.value()),
            submit_url=self.inp_submit_url.text().strip(),
            parent=self,
        )
        self._blind_worker.finished_ok.connect(self._on_web_exp_done)
        self._blind_worker.failed.connect(self._on_web_exp_err)
        self._blind_worker.start()

    def _on_web_exp_done(self, res: dict) -> None:
        self.btn_exp_web.setEnabled(True)
        self._last_site_dir = Path(res["site_dir"])
        self.btn_open_site.setEnabled(True)
        self.inp_key_path.setText(res["answer_key_json"])
        self.inp_votes_dir.setText(str(Path(res["answer_key_json"]).parent / "votes"))
        self.lbl_web_out.setText(
            tr("wiz.s4_exp_done", trials=res["real_trials"], site=res["site_dir"])
        )
        self.lbl_web_out.setStyleSheet("color:#137333;font-weight:600;")

    def _on_web_exp_err(self, err: str) -> None:
        self.btn_exp_web.setEnabled(True)
        self.lbl_web_out.setText(tr("wiz.s4_exp_err"))
        QMessageBox.critical(self, tr("wiz.s4_exp_err"), err)

    def _run_analyze_votes(self) -> None:
        kp = Path(self.inp_key_path.text().strip())
        vp = Path(self.inp_votes_dir.text().strip())
        if not kp.is_file():
            QMessageBox.warning(self, tr("wiz.s4_bad_key_title"), tr("wiz.s4_bad_key_body", path=kp))
            return
        if not vp.exists():
            QMessageBox.warning(self, tr("wiz.s4_bad_key_title"), tr("wiz.s4_bad_key_body", path=vp))
            return
        try:
            res = analyze_blind_responses(kp, vp)
            rows_html = []
            for ps in res["pair_summaries"]:
                if ps["significant_p05"]:
                    sig = "<b style='color:#137333;'>✓ p &lt; 0.05</b>"
                else:
                    sig = "<span style='color:#B06000;'>n.s. (need more samples)</span>"
                rows_html.append(
                    f"<li><b>{ps['sys_a']} vs {ps['sys_b']}</b>: {ps['a_wins']} W / {ps['b_wins']} L / {ps['ties']} T | "
                    f"{ps['sys_a']} net win rate <b>{ps['a_win_rate_pct']:.1f}%</b> · <code>p={ps['p_value']:.4f}</code> · {sig}<br>"
                    f"<span style='color:#5F6368;font-size:12px;'>{ps['sys_a']}={ps['a_flaw_tags']} | {ps['sys_b']}={ps['b_flaw_tags']}</span></li>"
                )
            self.txt_ana_out.setHtml(
                f"<p><b>Valid Responses: {res['valid_participants']} / {res['total_participants']}</b> (filtered spam: {res['filtered_spam']}) · Lang: <code>{res['language_breakdown']}</code></p>"
                f"<ul>{''.join(rows_html)}</ul>"
                f"<p>Report: <code>{res['report_md']}</code> · Calibration CSV: <code>{res['calibrate_csv']}</code></p>"
            )
        except Exception as exc:
            QMessageBox.critical(self, tr("wiz.s4_ana_err"), str(exc))
