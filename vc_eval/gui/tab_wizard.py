"""Beginner-friendly 4-step guided testing wizard: Dry Audio -> Synced Multi-Mic Capture -> Audition & Compare -> Optional Blind Web."""

from __future__ import annotations

from datetime import datetime
import json
import shutil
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
    QSizePolicy,
    QSpinBox,
    QStackedWidget,
    QTableWidget,
    QTableWidgetItem,
    QTextBrowser,
    QVBoxLayout,
    QWidget,
)

from ..audio_io import AUDIO_EXTS, extract_audio_tracks_to_wav, load_audio_single
from ..blind_web import analyze_blind_responses, export_blind_web_bundle
from ..capture import (
    LiveMultiMicSession,
    ProcessPerfMonitor,
    _negotiate_channels,
    classify_latency_grade,
    list_audio_devices,
    probe_loopback_signal,
    resolve_device_index,
    run_multi_loopback_clip,
)
from ..corpus import GAMING_SCRIPTS, build_gaming_corpus, fetch_fleurs_corpus
from ..engine import ROOT_DIR
from ..i18n import resolve_speech_language, tr
from ..net_env import open_in_file_manager
from .shell import StudioPageHeader
from .styles import get_current_theme, get_theme_tokens
from .widgets import CollapsibleSection, get_audio_filter, get_video_filter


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


class SignalProbeWorker(QThread):
    finished_ok = Signal(list)
    failed = Signal(str)

    def __init__(
        self,
        play_dev: int,
        rec_devices: List[int],
        src_path: Optional[Path] = None,
        parent=None,
    ) -> None:
        super().__init__(parent)
        self.play_dev = play_dev
        self.rec_devices = list(rec_devices)
        self.src_path = src_path

    def run(self) -> None:
        try:
            res = probe_loopback_signal(
                play_dev=self.play_dev,
                rec_devices=self.rec_devices,
                src_path=self.src_path,
                sr=48000,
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
        rec_targets: List[Tuple[str, int, Path]],
        process_kw: Optional[str],
        gap_sec: float = 0.8,
        wire_baseline_ms: float = 0.0,
        parent=None,
    ) -> None:
        super().__init__(parent)
        self.corpus_dir = corpus_dir
        self.play_dev = play_dev
        self.rec_targets = list(rec_targets)
        self.process_kw = process_kw
        self.gap_sec = gap_sec
        self.wire_baseline_ms = float(wire_baseline_ms or 0.0)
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
                raise FileNotFoundError(f"No source audio found in directory: {self.corpus_dir}")
            if not self.rec_targets:
                raise ValueError("No capture targets selected.")

            for _name, _dev, odir in self.rec_targets:
                odir.mkdir(parents=True, exist_ok=True)

            rows_by_slot: List[List[Dict[str, Any]]] = [[] for _ in self.rec_targets]
            rec_devs = [int(dev) for _name, dev, _odir in self.rec_targets]
            mon = ProcessPerfMonitor(process_keyword=self.process_kw) if self.process_kw else None
            if mon is not None:
                mon.start()

            try:
                for idx, fp in enumerate(files, 1):
                    if self._cancel:
                        raise RuntimeError("Capture stopped by user")
                    rel = fp.relative_to(self.corpus_dir)
                    pct = int(((idx - 1) / len(files)) * 95) + 2
                    self.progress.emit(pct, f"[{idx}/{len(files)}] Capturing: {rel} ...")

                    outputs = run_multi_loopback_clip(
                        src_path=fp,
                        play_dev=self.play_dev,
                        rec_devices=rec_devs,
                        sr=48000,
                        lead_pad_sec=0.5,
                        tail_pad_sec=1.5,
                        wire_baseline_ms=self.wire_baseline_ms,
                    )
                    log_bits: List[str] = []
                    for slot, ((trimmed, meta), (sys_name, _dev, odir)) in enumerate(zip(outputs, self.rec_targets)):
                        dest = (odir / rel).with_suffix(".wav")
                        dest.parent.mkdir(parents=True, exist_ok=True)
                        sf.write(str(dest), trimmed, 48000, subtype="PCM_16")
                        meta["system"] = sys_name
                        meta["relative_file"] = str(rel).replace("\\", "/")
                        meta["output_wav"] = str(dest)
                        rows_by_slot[slot].append(meta)
                        warn = f" [!{meta['warning']}]" if meta.get("warning") else ""
                        xrun_n = int(meta.get("xrun_count") or 0)
                        xrun_s = f" [XRUN={xrun_n}]" if xrun_n > 0 else ""
                        log_bits.append(
                            f"{sys_name}: {meta['latency_ms']:.1f}ms [{meta['latency_grade']}] "
                            f"r={meta['envelope_corr']:.2f} {meta['active_rms_db']:.1f}dB{xrun_s}{warn}"
                        )

                    self.progress.emit(
                        int((idx / len(files)) * 95) + 2,
                        f"✓ [{idx}/{len(files)}] {rel} | " + " · ".join(log_bits),
                    )
                    if idx < len(files) and self.gap_sec > 0:
                        time.sleep(self.gap_sec)
            finally:
                perf_summary = mon.stop() if mon is not None else None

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
                "wire_baseline_ms",
                "xrun_count",
                "warning",
                "output_wav",
            ]
            system_summaries: List[Dict[str, Any]] = []
            for (sys_name, _dev, odir), rows in zip(self.rec_targets, rows_by_slot):
                csv_path = odir / "perf_latency.csv"
                with open(csv_path, "w", newline="", encoding="utf-8-sig") as f:
                    w = csv.DictWriter(f, fieldnames=fields)
                    w.writeheader()
                    for r in rows:
                        w.writerow({k: r.get(k) for k in fields})

                valid_lat = [r["latency_ms"] for r in rows if r["envelope_corr"] >= 0.35]
                avg_lat = round(float(np.mean(valid_lat)), 2) if valid_lat else 0.0
                p95_lat = round(float(np.percentile(valid_lat, 95)), 2) if valid_lat else 0.0
                total_xruns = sum(int(r.get("xrun_count") or 0) for r in rows)
                grade, tier = classify_latency_grade(avg_lat)
                summary = {
                    "system": sys_name,
                    "out_dir": str(odir),
                    "clips": len(rows),
                    "valid_clips": len(valid_lat),
                    "avg_latency_ms": avg_lat,
                    "p95_latency_ms": p95_lat,
                    "latency_grade": grade,
                    "latency_tier": tier,
                    "wire_baseline_ms": round(self.wire_baseline_ms, 2),
                    "total_xruns": total_xruns,
                    "process_perf": perf_summary,
                    "perf_csv": str(csv_path),
                }
                (odir / "capture_summary.json").write_text(
                    json.dumps(summary, ensure_ascii=False, indent=2), encoding="utf-8"
                )
                system_summaries.append(summary)

            done_txt = " · ".join(f"{s['system']} ({s['avg_latency_ms']:.1f}ms/{s['latency_grade']})" for s in system_summaries)
            self.progress.emit(100, f"✓ {done_txt}")
            self.finished_ok.emit({"systems": system_summaries})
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
    """Beginner-friendly 4-step wizard with synchronized multi-mic capture, signal probing & 1-click Compare handoff."""

    play_requested = Signal(str, str)
    send_to_compare_requested = Signal(str, str, list, bool)
    send_to_batch_requested = Signal(str, list, str, str, bool)
    audio_capture_starting = Signal()

    def __init__(self, cfg: dict, parent=None) -> None:
        super().__init__(parent)
        self.setProperty("pageRoot", True)
        self.cfg = cfg
        self._cur_step = 0
        self._capture_mode = 0
        self._rec_stream = None
        self._rec_frames: List[np.ndarray] = []
        self._rec_lock = threading.Lock()
        self._rec_start_ts = 0.0
        self._rec_timer = QTimer(self)
        self._rec_timer.timeout.connect(self._tick_rec_timer)

        self._live_session: Optional[LiveMultiMicSession] = None
        self._live_timer = QTimer(self)
        self._live_timer.timeout.connect(self._tick_live_timer)
        self._live_take_seq = 0
        self._live_source_dir: Optional[Path] = None
        self._live_session_root: Optional[Path] = None

        self._fetch_worker: Optional[FetchFleursWorker] = None
        self._build_worker: Optional[BuildCorpusWorker] = None
        self._probe_worker: Optional[SignalProbeWorker] = None
        self._cap_worker: Optional[LoopbackCaptureWorker] = None
        self._blind_worker: Optional[BlindWebExportWorker] = None

        self._captured_systems: List[Dict[str, Any]] = []
        self._last_site_dir: Optional[Path] = None
        self._device_catalog: Dict[str, List[Dict[str, Any]]] = {"inputs": [], "outputs": []}

        self._build_ui()
        self._refresh_step1_table()
        self._refresh_audio_devices()
        self._goto_step(0)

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
        for attr in ("_fetch_worker", "_build_worker", "_probe_worker", "_cap_worker", "_blind_worker"):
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

    def _on_cap_progress(self, pct: int, msg: str) -> None:
        self.cap_prog.setValue(pct)
        self.cap_log.append(msg)

    def stop_live_multimic_safe(self) -> None:
        self._live_timer.stop()
        if self._live_session is not None:
            try:
                self._live_session.abort()
            except Exception:
                pass
            self._live_session = None

    def _build_ui(self) -> None:
        outer_lay = QVBoxLayout(self)
        outer_lay.setContentsMargins(0, 0, 0, 0)
        outer_lay.setSpacing(0)

        self.page_header = StudioPageHeader(tr("wiz.page_title"), tr("wiz.page_sub"))
        outer_lay.addWidget(self.page_header)

        body = QWidget()
        root_lay = QVBoxLayout(body)
        root_lay.setContentsMargins(20, 12, 20, 12)
        root_lay.setSpacing(10)
        outer_lay.addWidget(body, 1)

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
            btn.setMinimumWidth(120)
            btn.setSizePolicy(QSizePolicy.Ignored, QSizePolicy.Fixed)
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
        self.lbl_step_hint.setWordWrap(True)
        self.lbl_step_hint.setAlignment(Qt.AlignCenter)
        self.lbl_step_hint.setSizePolicy(QSizePolicy.Ignored, QSizePolicy.Preferred)
        self.btn_next_step = QPushButton(tr("wiz.next"))
        self.btn_next_step.setObjectName("TonalBtn")
        self.btn_next_step.setFixedHeight(34)
        self.btn_next_step.clicked.connect(lambda: self._goto_step(self._cur_step + 1))
        nav.addWidget(self.btn_prev_step)
        nav.addWidget(self.lbl_step_hint, 1)
        nav.addWidget(self.btn_next_step)
        root_lay.addLayout(nav)

    def _wrap_scroll(self, inner: QWidget) -> QScrollArea:
        sa = QScrollArea()
        sa.setWidgetResizable(True)
        sa.setFrameShape(QFrame.NoFrame)
        sa.setSizeAdjustPolicy(QScrollArea.AdjustIgnored)
        sa.setMinimumWidth(480)
        sa.setWidget(inner)
        return sa

    def apply_theme(self, theme: Optional[str] = None) -> None:
        tok = get_theme_tokens(theme or get_current_theme())
        self._goto_step(self._cur_step)
        if hasattr(self, "btn_mode_live"):
            self._set_capture_mode(self._capture_mode)
        if hasattr(self, "lbl_prompt_meta"):
            self.lbl_prompt_meta.setStyleSheet(f"color:{tok['accent']};font-weight:700;")
        if hasattr(self, "lbl_prompt_text"):
            self.lbl_prompt_text.setStyleSheet(
                f"font-size:15px;font-weight:600;color:{tok['ink']};background:{tok['surface_alt']};padding:12px;border-radius:10px;border:1px solid {tok['hairline']};"
            )
        if hasattr(self, "_lbl_live_guide"):
            self._lbl_live_guide.setStyleSheet(
                f"background:{tok['surface_alt']};border:1px solid {tok['hairline']};border-radius:8px;padding:6px 10px;color:{tok['ink']};"
            )
        if hasattr(self, "_lbl_cable_guide"):
            self._lbl_cable_guide.setStyleSheet(
                f"background:{tok['surface_alt']};border:1px solid {tok['hairline']};border-radius:8px;padding:8px 12px;color:{tok['ink_sub']};"
            )
        if hasattr(self, "cap_log"):
            self.cap_log.setStyleSheet(
                f"background:{tok['surface_alt']};color:{tok['ink']};border:1px solid {tok['hairline']};border-radius:8px;font-size:12px;"
            )
        if hasattr(self, "txt_ana_out"):
            self.txt_ana_out.setStyleSheet(
                f"background:{tok['surface_alt']};color:{tok['ink']};border:1px solid {tok['hairline']};border-radius:8px;padding:6px;"
            )
        self._refresh_step1_table()

    def _goto_step(self, idx: int) -> None:
        self._cur_step = max(0, min(3, idx))
        self.step_stack.setCurrentIndex(self._cur_step)
        tok = get_theme_tokens(get_current_theme())
        for i, btn in enumerate(self.step_btns):
            active = i == self._cur_step
            btn.setChecked(active)
            if active:
                btn.setStyleSheet(
                    f"QPushButton {{ background: {tok['accent_soft']}; color: {tok['accent']}; border: 1.5px solid {tok['accent']}; border-radius: 8px; font-weight: 700; }}"
                )
            else:
                btn.setStyleSheet(
                    f"QPushButton {{ background: {tok['surface_alt']}; color: {tok['ink_sub']}; border: 1px solid {tok['hairline']}; border-radius: 8px; font-weight: 500; }}"
                    f"QPushButton:hover {{ background: {tok['hover_bg']}; color: {tok['ink']}; }}"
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
        if self._cur_step == 1:
            self._sync_default_corpus_path()
        elif self._cur_step == 2:
            self._sync_step3_view()

    # ==================== STEP 1: BEGINNER-FRIENDLY REFERENCE AUDIO ====================
    def _build_step1(self) -> QWidget:
        w = QWidget()
        lay = QVBoxLayout(w)
        lay.setContentsMargins(4, 4, 4, 4)
        lay.setSpacing(10)

        # Top quick-start banner + skip directly to live multi-mic
        banner = QFrame()
        banner.setObjectName("SubtleCard")
        bl = QHBoxLayout(banner)
        bl.setContentsMargins(14, 10, 14, 10)
        bl.setSpacing(12)
        lbl_b = QLabel(tr("wiz.s1_banner_html"))
        lbl_b.setWordWrap(True)
        bl.addWidget(lbl_b, 1)
        self.btn_skip_to_live = QPushButton(tr("wiz.s1_btn_skip_live"))
        self.btn_skip_to_live.setObjectName("PrimaryBtn")
        self.btn_skip_to_live.setFixedHeight(36)
        self.btn_skip_to_live.clicked.connect(self._jump_to_live_multimic)
        bl.addWidget(self.btn_skip_to_live)
        lay.addWidget(banner)

        # Toolbar: language + import existing audio + video extract + ready badge
        top_card = QFrame()
        top_card.setObjectName("Card")
        tl = QHBoxLayout(top_card)
        tl.setContentsMargins(14, 10, 14, 10)
        tl.setSpacing(8)
        tl.addWidget(QLabel(tr("wiz.s1_lang_lbl")))
        self.cmb_wiz_lang = QComboBox()
        self.cmb_wiz_lang.setSizeAdjustPolicy(QComboBox.AdjustToMinimumContentsLengthWithIcon)
        self.cmb_wiz_lang.setMinimumContentsLength(16)
        for code, key in [
            ("zh", "wiz.s1_lang_zh"),
            ("en", "wiz.s1_lang_en"),
            ("ja", "wiz.s1_lang_ja"),
            ("ko", "wiz.s1_lang_ko"),
            ("ru", "wiz.s1_lang_ru"),
            ("pt", "wiz.s1_lang_pt"),
            ("es", "wiz.s1_lang_es"),
            ("fr", "wiz.s1_lang_fr"),
            ("de", "wiz.s1_lang_de"),
            ("id", "wiz.s1_lang_id"),
            ("vi", "wiz.s1_lang_vi"),
            ("th", "wiz.s1_lang_th"),
            ("ar", "wiz.s1_lang_ar"),
        ]:
            self.cmb_wiz_lang.addItem(tr(key), code)
        init_wiz_l = resolve_speech_language(str(self.cfg.get("runtime", {}).get("language", "auto")))
        if init_wiz_l == "global":
            init_wiz_l = "en"
        wiz_idx = self.cmb_wiz_lang.findData(init_wiz_l)
        if wiz_idx >= 0:
            self.cmb_wiz_lang.setCurrentIndex(wiz_idx)
        self.cmb_wiz_lang.currentIndexChanged.connect(self._on_wiz_lang_changed)
        tl.addWidget(self.cmb_wiz_lang)

        self.btn_import_audio_raw = QPushButton(tr("wiz.s1_btn_import_audio"))
        self.btn_import_audio_raw.setObjectName("TonalBtn")
        self.btn_import_audio_raw.clicked.connect(self._import_audio_to_raw)

        self.btn_extract_vid_raw = QPushButton(tr("wiz.s1_btn_vid"))
        self.btn_extract_vid_raw.setObjectName("MiniBtn")
        self.btn_extract_vid_raw.setToolTip(tr("wiz.s1_btn_vid_tip"))
        self.btn_extract_vid_raw.clicked.connect(self._extract_videos_to_raw)

        self.lbl_raw_ready = QLabel(tr("wiz.s1_ready_zero"))
        self.lbl_raw_ready.setAlignment(Qt.AlignCenter)
        self.lbl_raw_ready.setFixedHeight(26)
        self.lbl_raw_ready.setStyleSheet(
            "background:#F1F3F4;color:#5F6368;border:1px solid #DADCE0;border-radius:13px;padding:0px 10px;font-size:11.5px;font-weight:600;"
        )

        tl.addStretch(1)
        tl.addWidget(self.btn_import_audio_raw)
        tl.addWidget(self.btn_extract_vid_raw)
        tl.addWidget(self.lbl_raw_ready)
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
        self.tbl_prompts.setColumnWidth(0, 92)
        self.tbl_prompts.setColumnWidth(2, 96)
        self.tbl_prompts.currentCellChanged.connect(lambda r, *_: self._on_prompt_selected(r))
        ll.addWidget(self.tbl_prompts, 1)
        mid.addWidget(left_card, 4)

        right_card = QFrame()
        right_card.setObjectName("Card")
        rl = QVBoxLayout(right_card)
        rl.setContentsMargins(16, 14, 16, 14)
        rl.setSpacing(10)

        self.lbl_prompt_meta = QLabel(tr("wiz.s1_prompt_idle"))
        tok = get_theme_tokens(get_current_theme())
        self.lbl_prompt_meta.setStyleSheet(f"color:{tok['accent']};font-weight:700;")
        self.lbl_prompt_meta.setWordWrap(True)
        self.lbl_prompt_meta.setSizePolicy(QSizePolicy.Ignored, QSizePolicy.Preferred)
        self.lbl_prompt_text = QLabel("")
        self.lbl_prompt_text.setWordWrap(True)
        self.lbl_prompt_text.setStyleSheet(
            f"font-size:15px;font-weight:600;color:{tok['ink']};background:{tok['surface_alt']};padding:12px;border-radius:10px;border:1px solid {tok['hairline']};"
        )

        mic_row = QHBoxLayout()
        mic_row.addWidget(QLabel(tr("wiz.s1_mic_lbl")))
        self.cmb_rec_mic = QComboBox()
        self.cmb_rec_mic.setProperty("_vc_is_audio_dev", True)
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
        rec_btns.addWidget(btn_open_raw, 1)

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

        # Collapsible Advanced Section: Google FLEURS + 4-condition benchmark corpus synthesis
        self.sec_s1_adv = CollapsibleSection(tr("wiz.s1_adv_title"), expanded=False)
        adv_top = QHBoxLayout()
        adv_top.setSpacing(8)
        self.btn_fetch_fleurs = QPushButton(tr("wiz.s1_btn_fleurs"))
        self.btn_fetch_fleurs.setObjectName("TonalBtn")
        self.btn_fetch_fleurs.clicked.connect(self._start_fetch_fleurs)
        lbl_syn_h = QLabel(tr("wiz.s1_syn_hdr"))
        lbl_syn_h.setWordWrap(True)
        adv_top.addWidget(lbl_syn_h, 1)
        adv_top.addWidget(self.btn_fetch_fleurs)
        self.sec_s1_adv.body_layout.addLayout(adv_top)

        r_syn = QHBoxLayout()
        r_syn.addWidget(QLabel(tr("wiz.s1_syn_lbl")))
        self.cmb_syn_mode = QComboBox()
        self.cmb_syn_mode.setSizeAdjustPolicy(QComboBox.AdjustToMinimumContentsLengthWithIcon)
        self.cmb_syn_mode.setMinimumContentsLength(18)
        self.cmb_syn_mode.addItem(tr("wiz.s1_syn_all"), "all")
        self.cmb_syn_mode.addItem(tr("wiz.s1_syn_ext"), "extended")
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
        self.btn_build_corpus.setFixedHeight(34)
        self.btn_build_corpus.clicked.connect(self._start_build_corpus)
        r_syn.addWidget(self.btn_build_corpus)
        self.sec_s1_adv.body_layout.addLayout(r_syn)

        self.lbl_step1_res = QLabel(tr("wiz.s1_syn_idle"))
        self.lbl_step1_res.setObjectName("SubHint")
        self.lbl_step1_res.setWordWrap(True)
        self.sec_s1_adv.body_layout.addWidget(self.lbl_step1_res)
        lay.addWidget(self.sec_s1_adv)
        return w

    def _jump_to_live_multimic(self) -> None:
        self._goto_step(1)
        self._set_capture_mode(0)

    def _wiz_lang(self) -> str:
        return str(self.cmb_wiz_lang.currentData() or "zh")

    def _raw_dir(self) -> Path:
        p = ROOT_DIR / "sample_audio" / f"raw_{self._wiz_lang()}"
        p.mkdir(parents=True, exist_ok=True)
        return p

    def _corpus_dir(self) -> Path:
        return ROOT_DIR / "sample_audio" / "corpus" / self._wiz_lang()

    def _default_cable_corpus_dir(self) -> Path:
        cdir = self._corpus_dir()
        if cdir.is_dir() and any(f.is_file() and f.suffix.lower() in AUDIO_EXTS for f in cdir.rglob("*")):
            return cdir
        rdir = self._raw_dir()
        if rdir.is_dir() and any(f.is_file() and f.suffix.lower() in AUDIO_EXTS for f in rdir.rglob("*")):
            return rdir
        return cdir

    def _sync_default_corpus_path(self) -> None:
        if not hasattr(self, "inp_cap_corpus"):
            return
        cur = self.inp_cap_corpus.text().strip()
        if not cur or not Path(cur).is_dir() or not any(f.suffix.lower() in AUDIO_EXTS for f in Path(cur).rglob("*") if f.is_file()):
            self.inp_cap_corpus.setText(str(self._default_cable_corpus_dir()))

    def _on_wiz_lang_changed(self) -> None:
        lang = self._wiz_lang()
        self._refresh_step1_table()
        self.cmb_syn_mode.setCurrentIndex(1 if lang != "zh" else 0)
        self.inp_cap_corpus.setText(str(self._default_cable_corpus_dir()))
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
                    tok = get_theme_tokens(get_current_theme())
                    it.setForeground(QColor(tok["emerald"] if done else tok["gold"]))
                self.tbl_prompts.setItem(i, c, it)
        if prompts:
            self.tbl_prompts.selectRow(0)
            self._on_prompt_selected(0)

        n_raw = sum(1 for f in raw_d.iterdir() if f.is_file() and f.suffix.lower() in AUDIO_EXTS and f.stat().st_size > 1000)
        if hasattr(self, "lbl_raw_ready"):
            tok = get_theme_tokens(get_current_theme())
            if n_raw > 0:
                self.lbl_raw_ready.setText(tr("wiz.s1_ready_badge", n=n_raw))
                self.lbl_raw_ready.setStyleSheet(
                    f"background:{tok['emerald_soft']};color:{tok['emerald']};border:1px solid {tok['emerald_border']};border-radius:13px;padding:0px 10px;font-size:11.5px;font-weight:700;"
                )
            else:
                self.lbl_raw_ready.setText(tr("wiz.s1_ready_zero"))
                self.lbl_raw_ready.setStyleSheet(
                    f"background:{tok['inset']};color:{tok['ink_sub']};border:1px solid {tok['hairline_strong']};border-radius:13px;padding:0px 10px;font-size:11.5px;font-weight:600;"
                )

    def _on_prompt_selected(self, row: int) -> None:
        lang = self._wiz_lang()
        prompts = GAMING_SCRIPTS.get(lang, GAMING_SCRIPTS["en"])
        if 0 <= row < len(prompts):
            pr = prompts[row]
            self.lbl_prompt_meta.setText(tr("wiz.s1_prompt_meta", id=pr["id"], cond=pr["cond"], gender=pr["gender"]))
            self.lbl_prompt_text.setText(pr["text"])

    def _import_audio_to_raw(self) -> None:
        fps, _ = QFileDialog.getOpenFileNames(self, tr("wiz.s1_dlg_import"), "", get_audio_filter())
        if not fps:
            return
        raw_d = self._raw_dir()
        imported = 0
        for raw_p in fps:
            src = Path(raw_p)
            if not src.is_file():
                continue
            try:
                wav_48k, _ = load_audio_single(str(src), target_sr=48000)
                dest = raw_d / f"{src.stem}.wav"
                sf.write(str(dest), np.asarray(wav_48k, dtype=np.float32), 48000, subtype="PCM_16")
                imported += 1
            except Exception:
                continue
        if imported:
            msg = tr("wiz.s1_import_done", n=imported, dir=raw_d)
            self.lbl_rec_state.setText(msg)
            self._sync_default_corpus_path()
        self._refresh_step1_table()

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
        self._sync_default_corpus_path()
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
        self._sync_default_corpus_path()

    def _start_fetch_fleurs(self) -> None:
        if self._worker_running(self._fetch_worker):
            return
        lang = self._wiz_lang()
        out_raw = self._raw_dir()
        self.sec_s1_adv.set_expanded(True)
        self.btn_fetch_fleurs.setEnabled(False)
        self.lbl_step1_res.setText(tr("wiz.s1_fleurs_running", lang=lang))
        worker = FetchFleursWorker(
            lang,
            out_raw,
            count=12,
            mirror_mode=str(self.cfg.get("runtime", {}).get("hf_mirror", "auto")),
            parent=self,
        )
        self._bind_worker("_fetch_worker", worker)
        worker.finished_ok.connect(self._on_fetch_done)
        worker.failed.connect(self._on_fetch_err)
        worker.start()

    def _on_fetch_done(self, res: dict) -> None:
        self.btn_fetch_fleurs.setEnabled(True)
        msg = tr("wiz.s1_fleurs_ok", n=res["fetched_clips"], lang=self._wiz_lang(), dir=res["out_dir"])
        self.lbl_step1_res.setText(f"✓ {msg}")
        self._refresh_step1_table()
        self._sync_default_corpus_path()
        QMessageBox.information(self, tr("wiz.s1_btn_fleurs"), msg)

    def _on_fetch_err(self, err: str) -> None:
        self.btn_fetch_fleurs.setEnabled(True)
        self.lbl_step1_res.setText(tr("wiz.s1_fleurs_err"))
        QMessageBox.critical(self, tr("wiz.s1_fleurs_err"), err)

    def _start_build_corpus(self) -> None:
        if self._worker_running(self._build_worker):
            return
        raw_d = self._raw_dir()
        out_c = self._corpus_dir()
        lang = self._wiz_lang()
        mode = str(self.cmb_syn_mode.currentData() or "all")
        snr = float(self.spn_snr.value())
        self.sec_s1_adv.set_expanded(True)
        self.btn_build_corpus.setEnabled(False)
        self.lbl_step1_res.setText(tr("wiz.s1_syn_running"))
        worker = BuildCorpusWorker(raw_d, out_c, lang, mode, snr, parent=self)
        self._bind_worker("_build_worker", worker)
        worker.finished_ok.connect(self._on_build_done)
        worker.failed.connect(self._on_build_err)
        worker.start()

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

    # ==================== STEP 2: DUAL-MODE SYNCED VOICE CAPTURE ====================
    def _build_step2(self) -> QWidget:
        w = QWidget()
        lay = QVBoxLayout(w)
        lay.setContentsMargins(4, 2, 4, 2)
        lay.setSpacing(8)

        # Dual-mode switcher pill bar
        mode_card = QFrame()
        mode_card.setObjectName("Card")
        ml = QHBoxLayout(mode_card)
        ml.setContentsMargins(10, 6, 10, 6)
        ml.setSpacing(8)
        self.btn_mode_live = QPushButton(tr("wiz.s2_mode_live"))
        self.btn_mode_live.setCheckable(True)
        self.btn_mode_live.setFixedHeight(32)
        self.btn_mode_live.setCursor(Qt.PointingHandCursor)
        self.btn_mode_live.clicked.connect(lambda: self._set_capture_mode(0))

        self.btn_mode_cable = QPushButton(tr("wiz.s2_mode_cable"))
        self.btn_mode_cable.setCheckable(True)
        self.btn_mode_cable.setFixedHeight(32)
        self.btn_mode_cable.setCursor(Qt.PointingHandCursor)
        self.btn_mode_cable.clicked.connect(lambda: self._set_capture_mode(1))

        ml.addWidget(self.btn_mode_live, 1)
        ml.addWidget(self.btn_mode_cable, 1)
        lay.addWidget(mode_card)

        self.cap_mode_stack = QStackedWidget()
        self.cap_mode_stack.addWidget(self._build_step2_mode_a())
        self.cap_mode_stack.addWidget(self._build_step2_mode_b())
        lay.addWidget(self.cap_mode_stack)

        # Shared bottom card: Captured / Imported Sample Systems with 1-click Play
        cap_box = QFrame()
        cap_box.setObjectName("Card")
        cl = QVBoxLayout(cap_box)
        cl.setContentsMargins(12, 8, 12, 10)
        cl.setSpacing(6)
        hdr = QHBoxLayout()
        hdr.setSpacing(8)
        lbl_cap_hdr = QLabel(tr("wiz.s2_list_hdr"))
        lbl_cap_hdr.setWordWrap(True)
        lbl_cap_hdr.setSizePolicy(QSizePolicy.Ignored, QSizePolicy.Preferred)
        hdr.addWidget(lbl_cap_hdr, 1)
        btn_add_files = QPushButton(tr("wiz.s2_btn_add_audio"))
        btn_add_files.setObjectName("MiniBtn")
        btn_add_files.clicked.connect(self._add_existing_audio_files_as_system)
        btn_add_existing = QPushButton(tr("wiz.s2_btn_add_dir"))
        btn_add_existing.setObjectName("TonalBtn")
        btn_add_existing.clicked.connect(self._add_existing_captured_dir)
        hdr.addWidget(btn_add_files)
        hdr.addWidget(btn_add_existing)
        cl.addLayout(hdr)

        self.tbl_captured = QTableWidget(0, 6)
        self.tbl_captured.setHorizontalHeaderLabels(tr("wiz.s2_tbl_cols_v2").split("|"))
        self.tbl_captured.verticalHeader().setVisible(False)
        self.tbl_captured.verticalHeader().setDefaultSectionSize(32)
        self.tbl_captured.horizontalHeader().setSectionResizeMode(3, QHeaderView.Stretch)
        self.tbl_captured.setColumnWidth(0, 140)
        self.tbl_captured.setColumnWidth(1, 80)
        self.tbl_captured.setColumnWidth(2, 150)
        self.tbl_captured.setColumnWidth(4, 82)
        self.tbl_captured.setColumnWidth(5, 58)
        self.tbl_captured.setMinimumHeight(138)
        cl.addWidget(self.tbl_captured)
        lay.addWidget(cap_box, 1)

        self._set_capture_mode(0)
        return w

    def _build_step2_mode_a(self) -> QWidget:
        panel = QFrame()
        panel.setObjectName("Card")
        pl = QVBoxLayout(panel)
        pl.setContentsMargins(14, 10, 14, 10)
        pl.setSpacing(6)

        tok = get_theme_tokens(get_current_theme())
        guide = QLabel(tr("wiz.s2_live_guide"))
        guide.setWordWrap(True)
        guide.setStyleSheet(f"background:{tok['surface_alt']};border:1px solid {tok['hairline']};border-radius:8px;padding:6px 10px;color:{tok['ink']};")
        self._lbl_live_guide = guide
        pl.addWidget(guide)

        self.tbl_sim_tracks = QTableWidget(0, 5)
        self.tbl_sim_tracks.setHorizontalHeaderLabels(tr("wiz.s2_live_cols").split("|"))
        self.tbl_sim_tracks.verticalHeader().setVisible(False)
        self.tbl_sim_tracks.verticalHeader().setDefaultSectionSize(36)
        self.tbl_sim_tracks.horizontalHeader().setSectionResizeMode(3, QHeaderView.Stretch)
        self.tbl_sim_tracks.setColumnWidth(0, 56)
        self.tbl_sim_tracks.setColumnWidth(1, 165)
        self.tbl_sim_tracks.setColumnWidth(2, 160)
        self.tbl_sim_tracks.setColumnWidth(4, 58)
        self.tbl_sim_tracks.setMinimumHeight(112)
        self.tbl_sim_tracks.setMaximumHeight(152)
        pl.addWidget(self.tbl_sim_tracks)

        ctl = QHBoxLayout()
        ctl.setSpacing(8)
        btn_add_tr = QPushButton(tr("wiz.s2_btn_add_track"))
        btn_add_tr.setObjectName("MiniBtn")
        btn_add_tr.clicked.connect(lambda: self._add_sim_track_row(checked=True, is_source=False))
        btn_ref = QPushButton(tr("wiz.btn_refresh"))
        btn_ref.setObjectName("MiniBtn")
        btn_ref.clicked.connect(self._refresh_audio_devices)
        self.btn_live_toggle = QPushButton(tr("wiz.s2_btn_live_start"))
        self.btn_live_toggle.setObjectName("PrimaryBtn")
        self.btn_live_toggle.setFixedHeight(38)
        self.btn_live_toggle.clicked.connect(self._toggle_live_multimic)
        ctl.addWidget(btn_add_tr)
        ctl.addWidget(btn_ref)
        ctl.addStretch(1)
        ctl.addWidget(self.btn_live_toggle)
        pl.addLayout(ctl)

        self.lbl_live_state = QLabel(tr("wiz.s2_live_idle"))
        self.lbl_live_state.setObjectName("SubHint")
        self.lbl_live_state.setWordWrap(True)
        pl.addWidget(self.lbl_live_state)
        return panel

    def _build_step2_mode_b(self) -> QWidget:
        panel = QFrame()
        panel.setObjectName("Card")
        fl = QVBoxLayout(panel)
        fl.setContentsMargins(14, 10, 14, 10)
        fl.setSpacing(6)

        # Virtual cable detection status badge + 3-step visual wiring card
        hdr_row = QHBoxLayout()
        self.lbl_vcable_status = QLabel(tr("wiz.s2_vcable_missing"))
        self.lbl_vcable_status.setWordWrap(True)
        self.lbl_vcable_status.setStyleSheet(
            "background:#FEF7E0;color:#B06000;border:1px solid #FAD2A8;border-radius:6px;padding:4px 10px;font-size:12px;font-weight:600;"
        )
        self.btn_signal_check = QPushButton(tr("wiz.s2_btn_probe"))
        self.btn_signal_check.setObjectName("TonalBtn")
        self.btn_signal_check.clicked.connect(self._start_signal_probe)
        hdr_row.addWidget(self.lbl_vcable_status, 1)
        hdr_row.addWidget(self.btn_signal_check)
        fl.addLayout(hdr_row)

        guide_lbl = QLabel(tr("wiz.s2_wiring_html"))
        guide_lbl.setWordWrap(True)
        tok = get_theme_tokens(get_current_theme())
        guide_lbl.setStyleSheet(f"background:{tok['surface_alt']};border:1px solid {tok['hairline']};border-radius:8px;padding:8px 12px;color:{tok['ink_sub']};")
        self._lbl_cable_guide = guide_lbl
        fl.addWidget(guide_lbl)

        self.lbl_probe_result = QLabel("")
        self.lbl_probe_result.setWordWrap(True)
        self.lbl_probe_result.setVisible(False)
        fl.addWidget(self.lbl_probe_result)

        r1a = QHBoxLayout()
        r1a.addWidget(QLabel(tr("wiz.s2_play_dev")))
        self.cmb_play_dev = QComboBox()
        self.cmb_play_dev.setProperty("_vc_is_audio_dev", True)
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
        self.cmb_rec_dev.setProperty("_vc_is_audio_dev", True)
        self.cmb_rec_dev.setSizeAdjustPolicy(QComboBox.AdjustToMinimumContentsLengthWithIcon)
        self.cmb_rec_dev.setMinimumContentsLength(18)
        r1b.addWidget(self.cmb_rec_dev, 1)
        r1b.addWidget(QLabel(tr("wiz.s2_sys_lbl")))
        self.inp_sys_name = QLineEdit("ours")
        self.inp_sys_name.setPlaceholderText(tr("wiz.s2_sys_ph"))
        self.inp_sys_name.setFixedWidth(135)
        r1b.addWidget(self.inp_sys_name)

        # Optional 2nd simultaneous virtual cable track
        r1c = QHBoxLayout()
        r1c.addWidget(QLabel(tr("wiz.s2_extra_rec_lbl")))
        self.cmb_rec_dev_2 = QComboBox()
        self.cmb_rec_dev_2.setProperty("_vc_is_audio_dev", True)
        self.cmb_rec_dev_2.setSizeAdjustPolicy(QComboBox.AdjustToMinimumContentsLengthWithIcon)
        self.cmb_rec_dev_2.setMinimumContentsLength(18)
        self.cmb_rec_dev_2.currentIndexChanged.connect(self._on_extra_rec_changed)
        r1c.addWidget(self.cmb_rec_dev_2, 1)
        self.inp_sys_name_2 = QLineEdit("competitor_a")
        self.inp_sys_name_2.setPlaceholderText(tr("wiz.s2_sys_ph"))
        self.inp_sys_name_2.setFixedWidth(135)
        self.inp_sys_name_2.setEnabled(False)
        r1c.addWidget(self.inp_sys_name_2)

        self.lbl_multi_cpu_note = QLabel(tr("wiz.s2_multi_cpu_note"))
        self.lbl_multi_cpu_note.setObjectName("SubHint")
        self.lbl_multi_cpu_note.setWordWrap(True)
        self.lbl_multi_cpu_note.setVisible(False)

        r2 = QHBoxLayout()
        r2.addWidget(QLabel(tr("wiz.s2_corpus_lbl")))
        self.inp_cap_corpus = QLineEdit(str(self._default_cable_corpus_dir()))
        btn_pick_c = QPushButton(tr("wiz.s2_btn_browse"))
        btn_pick_c.setObjectName("MiniBtn")
        btn_pick_c.clicked.connect(self._pick_cap_corpus)
        r2.addWidget(self.inp_cap_corpus, 1)
        r2.addWidget(btn_pick_c)
        r2.addWidget(QLabel(tr("wiz.s2_proc_lbl")))
        self.inp_proc_kw = QLineEdit("")
        self.inp_proc_kw.setPlaceholderText(tr("wiz.s2_proc_ph"))
        self.inp_proc_kw.setFixedWidth(125)
        r2.addWidget(self.inp_proc_kw)
        r2.addWidget(QLabel(tr("wiz.s2_wire_lbl")))
        self.spn_wire_baseline = QDoubleSpinBox()
        self.spn_wire_baseline.setRange(0.0, 200.0)
        self.spn_wire_baseline.setSingleStep(0.5)
        self.spn_wire_baseline.setDecimals(1)
        self.spn_wire_baseline.setValue(0.0)
        self.spn_wire_baseline.setFixedWidth(78)
        self.spn_wire_baseline.setToolTip(tr("wiz.s2_wire_tip"))
        r2.addWidget(self.spn_wire_baseline)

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
        self.cap_log.setMaximumHeight(64)
        tok = get_theme_tokens(get_current_theme())
        self.cap_log.setStyleSheet(f"background:{tok['surface_alt']};color:{tok['ink']};border:1px solid {tok['hairline']};border-radius:8px;font-size:12px;")

        fl.addLayout(r1a)
        fl.addLayout(r1b)
        fl.addLayout(r1c)
        fl.addWidget(self.lbl_multi_cpu_note)
        fl.addLayout(r2)
        fl.addLayout(r4)
        fl.addWidget(self.cap_prog)
        fl.addWidget(self.cap_log)
        return panel

    def _set_capture_mode(self, mode_idx: int) -> None:
        mode = 0 if mode_idx <= 0 else 1
        self._capture_mode = mode
        self.cap_mode_stack.setCurrentIndex(mode)
        tok = get_theme_tokens(get_current_theme())
        for i, btn in enumerate((self.btn_mode_live, self.btn_mode_cable)):
            active = i == mode
            btn.setChecked(active)
            if active:
                btn.setStyleSheet(
                    f"QPushButton {{ background: {tok['accent_soft']}; color: {tok['accent']}; border: 1.5px solid {tok['accent']}; border-radius: 8px; font-weight: 700; }}"
                )
            else:
                btn.setStyleSheet(
                    f"QPushButton {{ background: {tok['surface_alt']}; color: {tok['ink_sub']}; border: 1px solid {tok['hairline']}; border-radius: 8px; font-weight: 500; }}"
                    f"QPushButton:hover {{ background: {tok['hover_bg']}; color: {tok['ink']}; }}"
                )

    def _on_extra_rec_changed(self) -> None:
        has_extra = self.cmb_rec_dev_2.currentData() is not None
        self.inp_sys_name_2.setEnabled(has_extra)
        self.lbl_multi_cpu_note.setVisible(has_extra)

    def _populate_input_combo(self, cmb: QComboBox, selected_idx: Optional[int] = None) -> None:
        vtag = tr("wiz.s2_virtual_tag")
        ins = self._device_catalog.get("inputs", [])
        cmb.blockSignals(True)
        cmb.clear()
        for d in ins:
            nm = d["name"].replace("\r", "").replace("\n", " ")
            tag = vtag if d["is_virtual"] else ""
            cmb.addItem(f"[{d['index']}] {nm} ({d['hostapi']}){tag}", d["index"])
        if selected_idx is not None:
            pos = cmb.findData(selected_idx)
            if pos >= 0:
                cmb.setCurrentIndex(pos)
        cmb.blockSignals(False)

    def _add_sim_track_row(
        self,
        checked: bool = True,
        is_source: bool = False,
        name: str = "",
        dev_idx: Optional[int] = None,
    ) -> None:
        row = self.tbl_sim_tracks.rowCount()
        self.tbl_sim_tracks.insertRow(row)

        chk_wrap = QWidget()
        cl = QHBoxLayout(chk_wrap)
        cl.setContentsMargins(0, 0, 0, 0)
        cl.setAlignment(Qt.AlignCenter)
        cb = QCheckBox()
        cb.setChecked(bool(checked))
        cl.addWidget(cb)
        self.tbl_sim_tracks.setCellWidget(row, 0, chk_wrap)

        cmb_role = QComboBox()
        cmb_role.setSizeAdjustPolicy(QComboBox.AdjustToMinimumContentsLengthWithIcon)
        cmb_role.setMinimumContentsLength(6)
        cmb_role.addItem(tr("wiz.s2_role_src"), True)
        cmb_role.addItem(tr("wiz.s2_role_vc"), False)
        cmb_role.setCurrentIndex(0 if is_source else 1)
        self.tbl_sim_tracks.setCellWidget(row, 1, cmb_role)

        default_name = name or (tr("wiz.s2_role_src") if is_source else f"changer_{max(1, row)}")
        name_it = QTableWidgetItem(default_name)
        self.tbl_sim_tracks.setItem(row, 2, name_it)

        cmb_dev = QComboBox()
        cmb_dev.setProperty("_vc_is_audio_dev", True)
        cmb_dev.setSizeAdjustPolicy(QComboBox.AdjustToMinimumContentsLengthWithIcon)
        cmb_dev.setMinimumContentsLength(18)
        self._populate_input_combo(cmb_dev, selected_idx=dev_idx)
        self.tbl_sim_tracks.setCellWidget(row, 3, cmb_dev)

        btn_del = QPushButton("×")
        btn_del.setObjectName("MiniBtn")
        btn_del.setFixedHeight(24)
        btn_del.clicked.connect(lambda _=False, w_ref=chk_wrap: self._remove_sim_track_by_widget(w_ref))
        self.tbl_sim_tracks.setCellWidget(row, 4, btn_del)

    def _remove_sim_track_by_widget(self, cell_widget: QWidget) -> None:
        for r in range(self.tbl_sim_tracks.rowCount()):
            if self.tbl_sim_tracks.cellWidget(r, 0) is cell_widget:
                self.tbl_sim_tracks.removeRow(r)
                return

    def _populate_default_sim_tracks(self) -> None:
        self.tbl_sim_tracks.setRowCount(0)
        ins = self._device_catalog.get("inputs", [])
        non_virt = [d for d in ins if not d["is_virtual"]]
        virt_changers = [
            d
            for d in ins
            if d["is_virtual"] and "cable" not in d["name"].lower() and "blackhole" not in d["name"].lower()
        ]
        src_dev = non_virt[0]["index"] if non_virt else (ins[0]["index"] if ins else None)
        self._add_sim_track_row(checked=True, is_source=True, name=tr("wiz.s2_role_src"), dev_idx=src_dev)

        if virt_changers:
            for i, d in enumerate(virt_changers[:2], 1):
                clean_nm = d["name"].split("(")[0].strip()[:24] or f"vc_{i}"
                self._add_sim_track_row(checked=True, is_source=False, name=clean_nm, dev_idx=d["index"])
        else:
            fallback_dev = ins[1]["index"] if len(ins) > 1 else src_dev
            self._add_sim_track_row(checked=False, is_source=False, name="vc_product_1", dev_idx=fallback_dev)

    def _refresh_audio_devices(self) -> None:
        try:
            devs = list_audio_devices()
        except Exception:
            return
        self._device_catalog = devs

        # Step 1 physical mic picker
        self.cmb_rec_mic.clear()
        vtag = tr("wiz.s2_virtual_tag")
        non_virt = [d for d in devs["inputs"] if not d["is_virtual"]]
        for d in (non_virt + [d for d in devs["inputs"] if d["is_virtual"]]):
            nm = d["name"].replace("\r", "").replace("\n", " ")
            tag = vtag if d["is_virtual"] else ""
            self.cmb_rec_mic.addItem(f"[{d['index']}] {nm} ({d['hostapi']}){tag}", d["index"])

        # Step 2 Mode B playback (prefer CABLE Input on WASAPI)
        self.cmb_play_dev.clear()
        outs = sorted(devs["outputs"], key=lambda d: (0 if "cable input" in d["name"].lower() else (1 if d["is_virtual"] else 2), 0 if "wasapi" in d["hostapi"].lower() else 1, d["index"]))
        for d in outs:
            nm = d["name"].replace("\r", "").replace("\n", " ")
            tag = vtag if d["is_virtual"] else ""
            self.cmb_play_dev.addItem(f"[{d['index']}] {nm} ({d['hostapi']}){tag}", d["index"])

        # Step 2 Mode B capture (prefer virtual voice changer mics)
        self.cmb_rec_dev.clear()
        self.cmb_rec_dev_2.blockSignals(True)
        self.cmb_rec_dev_2.clear()
        self.cmb_rec_dev_2.addItem(tr("wiz.s2_extra_rec_none"), None)
        ins = sorted(devs["inputs"], key=lambda d: (0 if d["is_virtual"] and "cable" not in d["name"].lower() else (1 if d["is_virtual"] else 2), 0 if "wasapi" in d["hostapi"].lower() else 1, d["index"]))
        for d in ins:
            nm = d["name"].replace("\r", "").replace("\n", " ")
            tag = vtag if d["is_virtual"] else ""
            item_txt = f"[{d['index']}] {nm} ({d['hostapi']}){tag}"
            self.cmb_rec_dev.addItem(item_txt, d["index"])
            self.cmb_rec_dev_2.addItem(item_txt, d["index"])
        self.cmb_rec_dev_2.blockSignals(False)
        self._on_extra_rec_changed()

        # Virtual cable detection badge in Mode B
        vcable_cnt = sum(
            1
            for d in (devs["inputs"] + devs["outputs"])
            if d["is_virtual"] and any(k in d["name"].lower() for k in ("cable", "blackhole", "vb-audio", "virtual", "loopback"))
        )
        tok = get_theme_tokens(get_current_theme())
        if vcable_cnt > 0:
            self.lbl_vcable_status.setText(tr("wiz.s2_vcable_ok", count=vcable_cnt))
            self.lbl_vcable_status.setStyleSheet(
                f"background:{tok['emerald_soft']};color:{tok['emerald']};border:1px solid {tok['emerald_border']};border-radius:6px;padding:4px 10px;font-size:12px;font-weight:600;"
            )
        else:
            self.lbl_vcable_status.setText(tr("wiz.s2_vcable_missing"))
            self.lbl_vcable_status.setStyleSheet(
                f"background:{tok['gold_soft']};color:{tok['gold']};border:1px solid {tok['gold_border']};border-radius:6px;padding:4px 10px;font-size:12px;font-weight:600;"
            )

        # Populate Mode A live track table if empty, else update device dropdown choices
        if hasattr(self, "tbl_sim_tracks"):
            if self.tbl_sim_tracks.rowCount() == 0:
                self._populate_default_sim_tracks()
            else:
                for r in range(self.tbl_sim_tracks.rowCount()):
                    cmb = self.tbl_sim_tracks.cellWidget(r, 3)
                    if isinstance(cmb, QComboBox):
                        self._populate_input_combo(cmb, selected_idx=cmb.currentData())

    def _collect_live_tracks(self) -> List[Tuple[str, int, bool]]:
        selected: List[Tuple[str, int, bool]] = []
        for r in range(self.tbl_sim_tracks.rowCount()):
            chk_wrap = self.tbl_sim_tracks.cellWidget(r, 0)
            cb = chk_wrap.findChild(QCheckBox) if chk_wrap is not None else None
            if cb is None or not cb.isChecked():
                continue
            cmb_role = self.tbl_sim_tracks.cellWidget(r, 1)
            is_src = bool(cmb_role.currentData()) if isinstance(cmb_role, QComboBox) else False
            it_name = self.tbl_sim_tracks.item(r, 2)
            name = (it_name.text().strip() if it_name else "") or f"track_{r + 1}"
            cmb_dev = self.tbl_sim_tracks.cellWidget(r, 3)
            dev_idx = cmb_dev.currentData() if isinstance(cmb_dev, QComboBox) else None
            if dev_idx is not None:
                selected.append((name, int(dev_idx), is_src))
        return selected

    def _toggle_live_multimic(self) -> None:
        if self._live_session is not None and self._live_session.is_running:
            self._stop_live_multimic()
            return

        tracks = self._collect_live_tracks()
        if not tracks:
            QMessageBox.warning(self, tr("wiz.s1_no_mic_title"), tr("wiz.s2_live_need_track"))
            return

        self.audio_capture_starting.emit()
        try:
            sess = LiveMultiMicSession(tracks=tracks, sr=48000)
            sess.start()
            self._live_session = sess
            self._live_timer.start(200)
            self.btn_live_toggle.setText(tr("wiz.s2_btn_live_stop"))
            self.lbl_live_state.setText(tr("wiz.s2_live_running", n=len(tracks), sec=0.0))
            self.lbl_live_state.setStyleSheet("color:#D93025;font-weight:700;")
        except Exception as exc:
            self._live_session = None
            QMessageBox.critical(self, tr("wiz.s2_cap_err_title"), str(exc))

    def _tick_live_timer(self) -> None:
        if self._live_session is None:
            self._live_timer.stop()
            return
        self.lbl_live_state.setText(
            tr("wiz.s2_live_running", n=len(self._live_session.tracks), sec=self._live_session.elapsed_sec())
        )

    def _stop_live_multimic(self) -> None:
        self._live_timer.stop()
        sess = self._live_session
        self._live_session = None
        self.btn_live_toggle.setText(tr("wiz.s2_btn_live_start"))
        self.lbl_live_state.setStyleSheet("")
        if sess is None:
            return

        if self._live_session_root is None:
            ts = datetime.now().strftime("%Y%m%d_%H%M%S")
            self._live_session_root = ROOT_DIR / "captured_live" / self._wiz_lang() / ts
        self._live_take_seq += 1
        clip_stem = f"take_{self._live_take_seq:02d}"
        try:
            res = sess.stop_and_save(self._live_session_root, clip_stem=clip_stem)
        except Exception as exc:
            QMessageBox.critical(self, tr("wiz.s2_cap_err_title"), str(exc))
            return

        tracks = res.get("tracks", [])
        if not tracks:
            self.lbl_live_state.setText(tr("wiz.s1_rec_empty"))
            return

        if res.get("source_dir"):
            self._live_source_dir = Path(str(res["source_dir"]))

        for vc in res.get("vc_dirs", []):
            vc_dir = Path(vc["dir"])
            cnt = sum(1 for f in vc_dir.rglob("*") if f.is_file() and f.suffix.lower() in AUDIO_EXTS)
            lvl = f"0ms sync · {vc['active_rms_db']:.1f} dBFS"
            if vc.get("silent"):
                lvl += " (!low)"
            self._register_captured_system(vc["name"], str(vc_dir), cnt, lvl)

        silent_names = [t["name"] for t in tracks if t.get("silent")]
        dur_v = float(tracks[0].get("duration_sec", 0.0))
        msg = tr("wiz.s2_live_saved", stem=clip_stem, dur=dur_v, n=len(tracks))
        if silent_names:
            msg += tr("wiz.s2_live_silent_warn", names=", ".join(silent_names))
            self.lbl_live_state.setStyleSheet("color:#B06000;font-weight:600;")
        else:
            self.lbl_live_state.setStyleSheet("color:#137333;font-weight:600;")
        self.lbl_live_state.setText(msg)

    def _start_signal_probe(self) -> None:
        if self._worker_running(self._probe_worker):
            return
        play_d = self.cmb_play_dev.currentData()
        rec_d = self.cmb_rec_dev.currentData()
        if play_d is None or rec_d is None:
            QMessageBox.warning(self, tr("wiz.s2_no_dev_title"), tr("wiz.s2_no_dev_body"))
            return
        recs = [int(rec_d)]
        rec2 = self.cmb_rec_dev_2.currentData()
        if rec2 is not None and int(rec2) != int(rec_d):
            recs.append(int(rec2))

        src_clip: Optional[Path] = None
        cdir = Path(self.inp_cap_corpus.text().strip())
        if cdir.is_dir():
            src_clip = next((p for p in sorted(cdir.rglob("*")) if p.is_file() and p.suffix.lower() in AUDIO_EXTS), None)

        self.audio_capture_starting.emit()
        self.btn_signal_check.setEnabled(False)
        self.lbl_probe_result.setVisible(True)
        self.lbl_probe_result.setStyleSheet(f"color:{get_theme_tokens(get_current_theme())['blue']};font-weight:600;")
        self.lbl_probe_result.setText(tr("wiz.s2_probe_running"))

        worker = SignalProbeWorker(int(play_d), recs, src_path=src_clip, parent=self)
        self._bind_worker("_probe_worker", worker)
        worker.finished_ok.connect(self._on_probe_done)
        worker.failed.connect(self._on_probe_err)
        worker.start()

    def _on_probe_done(self, items: list) -> None:
        self.btn_signal_check.setEnabled(True)
        all_ok = bool(items) and all(bool(x.get("ok")) for x in items)
        detail = " · ".join(
            f"{str(x.get('rec_device', '')).split('] ')[-1][:24]} ({x.get('active_rms_db', -100):.1f} dBFS · {x.get('latency_ms', 0):.0f}ms)"
            for x in items
        )
        if all_ok:
            self.lbl_probe_result.setStyleSheet(
                "background:#E6F4EA;color:#137333;border:1px solid #CEEAD6;border-radius:6px;padding:4px 10px;font-size:12px;font-weight:600;"
            )
            self.lbl_probe_result.setText(tr("wiz.s2_probe_ok", detail=detail))
        else:
            self.lbl_probe_result.setStyleSheet(
                "background:#FCE8E6;color:#C5221F;border:1px solid #F6AEA9;border-radius:6px;padding:4px 10px;font-size:12px;font-weight:600;"
            )
            self.lbl_probe_result.setText(tr("wiz.s2_probe_fail", detail=detail))

    def _on_probe_err(self, err: str) -> None:
        self.btn_signal_check.setEnabled(True)
        self.lbl_probe_result.setStyleSheet(
            "background:#FCE8E6;color:#C5221F;border:1px solid #F6AEA9;border-radius:6px;padding:4px 10px;font-size:12px;font-weight:600;"
        )
        self.lbl_probe_result.setText(tr("wiz.s2_probe_fail", detail=err.splitlines()[-1] if err else ""))

    def _pick_cap_corpus(self) -> None:
        d = QFileDialog.getExistingDirectory(self, tr("wiz.s2_dlg_corpus"), str(ROOT_DIR / "sample_audio"))
        if d:
            self.inp_cap_corpus.setText(d)

    def _start_loopback_capture(self) -> None:
        if self._worker_running(self._cap_worker):
            return
        cdir = Path(self.inp_cap_corpus.text().strip())
        if not cdir.is_dir():
            QMessageBox.warning(self, tr("wiz.s2_bad_dir_title"), tr("wiz.s2_bad_dir_body", dir=cdir))
            return
        play_d = self.cmb_play_dev.currentData()
        rec_d = self.cmb_rec_dev.currentData()
        if play_d is None or rec_d is None:
            QMessageBox.warning(self, tr("wiz.s2_no_dev_title"), tr("wiz.s2_no_dev_body"))
            return

        sys_name = self.inp_sys_name.text().strip() or "system"
        targets: List[Tuple[str, int, Path]] = [
            (sys_name, int(rec_d), ROOT_DIR / "captured" / self._wiz_lang() / sys_name),
        ]
        rec_d2 = self.cmb_rec_dev_2.currentData()
        if rec_d2 is not None and int(rec_d2) != int(rec_d):
            sys_name_2 = self.inp_sys_name_2.text().strip() or "system_2"
            if sys_name_2 == sys_name:
                sys_name_2 = f"{sys_name_2}_2"
            targets.append((sys_name_2, int(rec_d2), ROOT_DIR / "captured" / self._wiz_lang() / sys_name_2))

        proc_kw = self.inp_proc_kw.text().strip() or None
        wire_ms = float(self.spn_wire_baseline.value()) if hasattr(self, "spn_wire_baseline") else 0.0
        self.audio_capture_starting.emit()
        self.btn_cap_run.setEnabled(False)
        self.btn_cap_stop.setEnabled(True)
        self.cap_log.clear()
        self.cap_prog.setValue(1)

        worker = LoopbackCaptureWorker(
            cdir, int(play_d), targets, proc_kw, wire_baseline_ms=wire_ms, parent=self
        )
        self._bind_worker("_cap_worker", worker)
        worker.progress.connect(self._on_cap_progress)
        worker.finished_ok.connect(self._on_cap_done)
        worker.failed.connect(self._on_cap_err)
        worker.start()

    def _on_cap_done(self, payload: dict) -> None:
        self.btn_cap_run.setEnabled(True)
        self.btn_cap_stop.setEnabled(False)
        summaries = payload.get("systems") or ([payload] if "system" in payload else [])
        lines: List[str] = []
        for s in summaries:
            lat_txt = f"{s['avg_latency_ms']:.1f}ms ({s['latency_grade']})"
            self._register_captured_system(s["system"], s["out_dir"], s["clips"], lat_txt)
            lines.append(
                tr("wiz.s2_cap_done_body", sys=s["system"], valid=s["valid_clips"], total=s["clips"], lat=lat_txt)
            )
        if lines:
            QMessageBox.information(self, tr("wiz.s2_cap_done_title"), "\n\n".join(lines[:2]))

    def _on_cap_err(self, err: str) -> None:
        self.btn_cap_run.setEnabled(True)
        self.btn_cap_stop.setEnabled(False)
        self.cap_log.append(f"<span style='color:#D93025;'>{tr('wiz.s2_cap_err_log', err=err)}</span>")
        if "停止" not in err and "cancel" not in err.lower() and "stopped" not in err.lower():
            QMessageBox.critical(self, tr("wiz.s2_cap_err_title"), err)

    def _add_existing_audio_files_as_system(self) -> None:
        fps, _ = QFileDialog.getOpenFileNames(self, tr("wiz.s2_dlg_add_audio"), str(ROOT_DIR), get_audio_filter())
        if not fps:
            return
        valid = [Path(f) for f in fps if Path(f).is_file() and Path(f).suffix.lower() in AUDIO_EXTS]
        if not valid:
            QMessageBox.warning(self, tr("wiz.s2_dlg_add_audio"), tr("wiz.s2_no_audio_found"))
            return
        ts = datetime.now().strftime("%H%M%S")
        folder = ROOT_DIR / "captured_imports" / f"{valid[0].stem}_{ts}"
        folder.mkdir(parents=True, exist_ok=True)
        for p in valid:
            shutil.copy2(str(p), str(folder / p.name))
        self._register_captured_system(valid[0].stem, str(folder), len(valid), "imported")

    def _add_existing_captured_dir(self) -> None:
        d = QFileDialog.getExistingDirectory(self, tr("wiz.s2_dlg_add_dir"), str(ROOT_DIR))
        if not d:
            return
        p = Path(d).resolve()
        cnt = sum(1 for f in p.rglob("*") if f.is_file() and f.suffix.lower() in AUDIO_EXTS)
        if cnt == 0:
            QMessageBox.warning(self, tr("wiz.s2_dlg_add_dir"), tr("wiz.s2_no_audio_found"))
            return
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

    def _first_audio_in_dir(self, folder_str: str) -> Optional[Path]:
        p = Path(folder_str)
        if not p.is_dir():
            return None
        files = sorted(f for f in p.rglob("*") if f.is_file() and f.suffix.lower() in AUDIO_EXTS)
        return files[-1] if files else None

    def _play_captured_system(self, folder_str: str, name: str) -> None:
        fp = self._first_audio_in_dir(folder_str)
        if fp is not None:
            self.play_requested.emit(str(fp), name)

    def _refresh_captured_tables(self) -> None:
        for r in range(self.tbl_captured.rowCount()):
            for c in (4, 5):
                old_w = self.tbl_captured.cellWidget(r, c)
                if old_w is not None:
                    old_w.hide()
                    self.tbl_captured.removeCellWidget(r, c)
                    old_w.setParent(None)
                    old_w.deleteLater()
        self.tbl_captured.clearContents()
        self.tbl_captured.setRowCount(0)
        self.tbl_captured.setRowCount(len(self._captured_systems))
        for i, s in enumerate(self._captured_systems):
            for c, val in enumerate([s["name"], str(s["count"]), s["lat"], s["path"]]):
                it = QTableWidgetItem(val)
                if c != 0:
                    it.setFlags(it.flags() & ~Qt.ItemIsEditable)
                if c in (1, 2):
                    it.setTextAlignment(Qt.AlignCenter)
                self.tbl_captured.setItem(i, c, it)
            btn_play = QPushButton(tr("wiz.s2_btn_play"))
            btn_play.setObjectName("MiniBtn")
            btn_play.setFixedHeight(26)
            btn_play.clicked.connect(lambda _=False, p=s["path"], n=s["name"]: self._play_captured_system(p, n))
            self.tbl_captured.setCellWidget(i, 4, btn_play)

            btn_del = QPushButton("×")
            btn_del.setObjectName("MiniBtn")
            btn_del.setFixedHeight(26)
            btn_del.clicked.connect(lambda _=False, p=s["path"]: self._remove_captured_system(p))
            self.tbl_captured.setCellWidget(i, 5, btn_del)
        self._sync_step3_view()

    def _remove_captured_system(self, path_str: str) -> None:
        self._captured_systems = [s for s in self._captured_systems if s["path"] != path_str]
        self._refresh_captured_tables()

    # ==================== STEP 3: QUICK AUDITION & DUAL EVAL HANDOFF ====================
    def _build_step3(self) -> QWidget:
        w = QWidget()
        lay = QVBoxLayout(w)
        lay.setContentsMargins(4, 4, 4, 4)
        lay.setSpacing(12)

        # Card A: Same-phrase quick audition bar
        aud_card = QFrame()
        aud_card.setObjectName("Card")
        al = QVBoxLayout(aud_card)
        al.setContentsMargins(16, 12, 16, 12)
        al.setSpacing(8)
        lbl_aud = QLabel(tr("wiz.s3_audition_hdr"))
        lbl_aud.setWordWrap(True)
        al.addWidget(lbl_aud)

        aud_row = QHBoxLayout()
        aud_row.setSpacing(8)
        aud_row.addWidget(QLabel(tr("wiz.s3_clip_lbl")))
        self.cmb_cmp_clip = QComboBox()
        self.cmb_cmp_clip.setSizeAdjustPolicy(QComboBox.AdjustToMinimumContentsLengthWithIcon)
        self.cmb_cmp_clip.setMinimumContentsLength(14)
        self.cmb_cmp_clip.currentIndexChanged.connect(self._rebuild_audition_buttons)
        aud_row.addWidget(self.cmb_cmp_clip)

        self._audition_btn_host = QWidget()
        self._audition_btn_lay = QHBoxLayout(self._audition_btn_host)
        self._audition_btn_lay.setContentsMargins(0, 0, 0, 0)
        self._audition_btn_lay.setSpacing(6)
        self._audition_btn_lay.addStretch(1)
        aud_row.addWidget(self._audition_btn_host, 1)
        al.addLayout(aud_row)
        lay.addWidget(aud_card)

        # Card B & C: Recommended 1-click Compare vs Multi-clip Batch
        cards_row = QHBoxLayout()
        cards_row.setSpacing(12)

        cmp_card = QFrame()
        cmp_card.setObjectName("Card")
        cl_l = QVBoxLayout(cmp_card)
        cl_l.setContentsMargins(16, 14, 16, 14)
        cl_l.setSpacing(8)
        t_cmp = QLabel(tr("wiz.s3_card_cmp_title"))
        t_cmp.setObjectName("KpiTitle")
        t_cmp.setWordWrap(True)
        d_cmp = QLabel(tr("wiz.s3_card_cmp_desc"))
        d_cmp.setObjectName("SubHint")
        d_cmp.setWordWrap(True)
        self.btn_go_compare = QPushButton(tr("wiz.s3_btn_go_compare"))
        self.btn_go_compare.setObjectName("PrimaryBtn")
        self.btn_go_compare.setFixedHeight(42)
        self.btn_go_compare.clicked.connect(self._emit_send_to_compare)
        cl_l.addWidget(t_cmp)
        cl_l.addWidget(d_cmp, 1)
        cl_l.addWidget(self.btn_go_compare)
        cards_row.addWidget(cmp_card, 1)

        bat_card = QFrame()
        bat_card.setObjectName("Card")
        bl_l = QVBoxLayout(bat_card)
        bl_l.setContentsMargins(16, 14, 16, 14)
        bl_l.setSpacing(8)
        t_bat = QLabel(tr("wiz.s3_card_batch_title"))
        t_bat.setObjectName("KpiTitle")
        t_bat.setWordWrap(True)
        d_bat = QLabel(tr("wiz.s3_card_batch_desc"))
        d_bat.setObjectName("SubHint")
        d_bat.setWordWrap(True)
        self.btn_go_batch = QPushButton(tr("wiz.s3_btn_go"))
        self.btn_go_batch.setObjectName("TonalBtn")
        self.btn_go_batch.setFixedHeight(42)
        self.btn_go_batch.clicked.connect(self._emit_send_to_batch)
        bl_l.addWidget(t_bat)
        bl_l.addWidget(d_bat, 1)
        bl_l.addWidget(self.btn_go_batch)
        cards_row.addWidget(bat_card, 1)
        lay.addLayout(cards_row)

        # Summary & options card
        sum_card = QFrame()
        sum_card.setObjectName("SubtleCard")
        sl = QVBoxLayout(sum_card)
        sl.setContentsMargins(16, 12, 16, 12)
        sl.setSpacing(8)
        self.chk_auto_start_batch = QCheckBox(tr("wiz.s3_chk_auto_v2"))
        self.chk_auto_start_batch.setChecked(True)
        self.chk_auto_start_batch.setSizePolicy(QSizePolicy.Ignored, QSizePolicy.Fixed)
        sl.addWidget(self.chk_auto_start_batch)

        self.lbl_step3_summary = QLabel("")
        self.lbl_step3_summary.setTextFormat(Qt.RichText)
        self.lbl_step3_summary.setObjectName("SubHint")
        self.lbl_step3_summary.setWordWrap(True)
        sl.addWidget(self.lbl_step3_summary)

        foot_row = QHBoxLayout()
        btn_open_cap = QPushButton(tr("wiz.s3_btn_open"))
        btn_open_cap.setObjectName("MiniBtn")
        btn_open_cap.clicked.connect(
            lambda: open_in_file_manager(self._active_source_dir_for_eval() or (ROOT_DIR / "captured"))
        )
        btn_go_step4 = QPushButton(tr("wiz.s3_btn_go_blind"))
        btn_go_step4.setObjectName("MiniBtn")
        btn_go_step4.clicked.connect(lambda: self._goto_step(3))
        foot_row.addWidget(btn_open_cap)
        foot_row.addStretch(1)
        foot_row.addWidget(btn_go_step4)
        sl.addLayout(foot_row)

        lay.addWidget(sum_card)
        lay.addStretch(1)
        return w

    def _active_source_dir_for_eval(self) -> Optional[Path]:
        if self._live_source_dir is not None and self._live_source_dir.is_dir():
            if any(f.is_file() and f.suffix.lower() in AUDIO_EXTS for f in self._live_source_dir.rglob("*")):
                return self._live_source_dir
        cdir = Path(self.inp_cap_corpus.text().strip())
        if cdir.is_dir() and any(f.is_file() and f.suffix.lower() in AUDIO_EXTS for f in cdir.rglob("*")):
            return cdir
        rdir = self._raw_dir()
        if rdir.is_dir() and any(f.is_file() and f.suffix.lower() in AUDIO_EXTS for f in rdir.rglob("*")):
            return rdir
        return None

    def _collect_clip_stems(self) -> List[str]:
        stems: List[str] = []
        seen = set()
        for s in self._captured_systems:
            p = Path(s["path"])
            if not p.is_dir():
                continue
            for f in sorted(p.rglob("*")):
                if f.is_file() and f.suffix.lower() in AUDIO_EXTS:
                    if f.stem not in seen:
                        seen.add(f.stem)
                        stems.append(f.stem)
        return stems

    def _resolve_clip_pair_for_stem(self, stem: str) -> Tuple[str, List[Tuple[str, str]]]:
        src_path = ""
        src_dir = self._active_source_dir_for_eval()
        if src_dir is not None:
            all_src = sorted(f for f in src_dir.rglob("*") if f.is_file() and f.suffix.lower() in AUDIO_EXTS)
            if stem:
                matched = next((f for f in all_src if f.stem == stem or f.stem.startswith(stem)), None)
                if matched is not None:
                    src_path = str(matched.resolve())
            if not src_path and all_src:
                src_path = str(all_src[0].resolve())

        vc_entries: List[Tuple[str, str]] = []
        for s in self._captured_systems:
            p = Path(s["path"])
            if not p.is_dir():
                continue
            all_vc = sorted(f for f in p.rglob("*") if f.is_file() and f.suffix.lower() in AUDIO_EXTS)
            pick = next((f for f in all_vc if f.stem == stem), None) if stem else None
            if pick is None and all_vc:
                pick = all_vc[0]
            if pick is not None:
                vc_entries.append((s["name"], str(pick.resolve())))
        return src_path, vc_entries

    def _rebuild_audition_buttons(self) -> None:
        while self._audition_btn_lay.count():
            it = self._audition_btn_lay.takeAt(0)
            w = it.widget()
            if w is not None:
                w.hide()
                w.setParent(None)
                w.deleteLater()

        stem = str(self.cmb_cmp_clip.currentData() or "")
        src_path, vc_entries = self._resolve_clip_pair_for_stem(stem)
        if src_path:
            btn_src = QPushButton(tr("wiz.s3_play_src"))
            btn_src.setObjectName("MiniBtn")
            btn_src.clicked.connect(lambda _=False, p=src_path: self.play_requested.emit(p, tr("wiz.s2_role_src")))
            self._audition_btn_lay.addWidget(btn_src)
        for name, p in vc_entries:
            btn = QPushButton(f"▶ {name}")
            btn.setObjectName("TonalBtn")
            btn.clicked.connect(lambda _=False, fp=p, nm=name: self.play_requested.emit(fp, nm))
            self._audition_btn_lay.addWidget(btn)
        self._audition_btn_lay.addStretch(1)

    def _sync_step3_view(self) -> None:
        lang = self._wiz_lang()
        src_dir = self._active_source_dir_for_eval()
        texts_csv = (src_dir / "texts.csv") if src_dir else Path()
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
                cdir=str(src_dir) if src_dir else tr("wiz.s3_not_set"),
                texts=str(texts_csv) if texts_csv.is_file() else tr("wiz.s3_no_texts"),
                n=len(self._captured_systems),
                lines=sys_lines,
            )
        )

        stems = self._collect_clip_stems()
        prev_stem = str(self.cmb_cmp_clip.currentData() or "")
        self.cmb_cmp_clip.blockSignals(True)
        self.cmb_cmp_clip.clear()
        for st in stems:
            self.cmb_cmp_clip.addItem(st, st)
        if prev_stem:
            idx = self.cmb_cmp_clip.findData(prev_stem)
            if idx >= 0:
                self.cmb_cmp_clip.setCurrentIndex(idx)
        self.cmb_cmp_clip.blockSignals(False)
        self._rebuild_audition_buttons()

    def _emit_send_to_compare(self) -> None:
        if not self._captured_systems:
            QMessageBox.warning(self, tr("wiz.s3_need_sys_title"), tr("wiz.s3_need_compare"))
            return
        stem = str(self.cmb_cmp_clip.currentData() or "")
        src_path, vc_entries = self._resolve_clip_pair_for_stem(stem)
        if not vc_entries:
            QMessageBox.warning(self, tr("wiz.s3_need_sys_title"), tr("wiz.s3_need_compare"))
            return
        self.send_to_compare_requested.emit(
            self._wiz_lang(),
            src_path,
            vc_entries,
            self.chk_auto_start_batch.isChecked(),
        )

    def _emit_send_to_batch(self) -> None:
        if not self._captured_systems:
            QMessageBox.warning(self, tr("wiz.s3_need_sys_title"), tr("wiz.s3_need_sys_body"))
            return
        lang = self._wiz_lang()
        systems = [(s["name"], s["path"]) for s in self._captured_systems]
        src_dir = self._active_source_dir_for_eval()
        texts_f = (src_dir / "texts.csv") if src_dir else Path()
        self.send_to_batch_requested.emit(
            lang,
            systems,
            str(src_dir) if src_dir else "",
            str(texts_f) if texts_f.is_file() else "",
            self.chk_auto_start_batch.isChecked(),
        )

    # ==================== STEP 4: OPTIONAL BLIND WEB & ANALYZE ====================
    def _build_step4(self) -> QWidget:
        w = QWidget()
        lay = QVBoxLayout(w)
        lay.setContentsMargins(4, 4, 4, 4)
        lay.setSpacing(12)

        opt_banner = QFrame()
        opt_banner.setObjectName("SubtleCard")
        obl = QVBoxLayout(opt_banner)
        obl.setContentsMargins(14, 8, 14, 8)
        lbl_opt = QLabel(tr("wiz.s4_opt_banner"))
        lbl_opt.setWordWrap(True)
        obl.addWidget(lbl_opt)
        lay.addWidget(opt_banner)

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
        self.cmb_web_lang.setSizeAdjustPolicy(QComboBox.AdjustToMinimumContentsLengthWithIcon)
        self.cmb_web_lang.setMinimumContentsLength(8)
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
        tok = get_theme_tokens(get_current_theme())
        self.txt_ana_out.setStyleSheet(f"background:{tok['surface_alt']};color:{tok['ink']};border:1px solid {tok['hairline']};border-radius:8px;padding:6px;")
        self.txt_ana_out.setHtml(f"<span style='color:{tok['ink_sub']};'>{tr('wiz.s4_ana_idle')}</span>")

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
        if self._worker_running(self._blind_worker):
            return
        if len(self._captured_systems) < 2:
            QMessageBox.warning(self, tr("wiz.s4_need2_title"), tr("wiz.s4_need2_body"))
            return
        out_dir = ROOT_DIR / f"blind_study_{self._wiz_lang()}"
        systems = [(s["name"], s["path"]) for s in self._captured_systems]
        src_dir = self._active_source_dir_for_eval()
        self.btn_exp_web.setEnabled(False)
        self.lbl_web_out.setText(tr("wiz.s4_exp_running"))

        worker = BlindWebExportWorker(
            systems=systems,
            out_dir=out_dir,
            title=self.inp_web_title.text().strip() or "Gaming Voice Blind Test",
            default_lang=str(self.cmb_web_lang.currentData() or "en"),
            source_dir=str(src_dir) if src_dir else None,
            max_pairs=int(self.spn_pairs.value()),
            min_listen_sec=float(self.spn_min_listen.value()),
            submit_url=self.inp_submit_url.text().strip(),
            parent=self,
        )
        self._bind_worker("_blind_worker", worker)
        worker.finished_ok.connect(self._on_web_exp_done)
        worker.failed.connect(self._on_web_exp_err)
        worker.start()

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
                    sig = f"<b style='color:#137333;'>{tr('wiz.s4_ana_sig')}</b>"
                else:
                    sig = f"<span style='color:#B06000;'>{tr('wiz.s4_ana_ns')}</span>"
                rows_html.append(
                    "<li>"
                    + tr(
                        "wiz.s4_ana_row",
                        sys_a=ps["sys_a"],
                        sys_b=ps["sys_b"],
                        a_wins=ps["a_wins"],
                        b_wins=ps["b_wins"],
                        ties=ps["ties"],
                        win_rate=ps["a_win_rate_pct"],
                        pval=ps["p_value"],
                        sig=sig,
                    )
                    + f"<br><span style='color:#5F6368;font-size:12px;'>{ps['sys_a']}={ps['a_flaw_tags']} | {ps['sys_b']}={ps['b_flaw_tags']}</span></li>"
                )
            self.txt_ana_out.setHtml(
                f"<p><b>Valid Responses: {res['valid_participants']} / {res['total_participants']}</b> (filtered spam: {res['filtered_spam']}) · Lang: <code>{res['language_breakdown']}</code></p>"
                f"<ul>{''.join(rows_html)}</ul>"
                f"<p>Report: <code>{res['report_md']}</code> · Calibration CSV: <code>{res['calibrate_csv']}</code></p>"
            )
        except Exception as exc:
            QMessageBox.critical(self, tr("wiz.s4_ana_err"), str(exc))
