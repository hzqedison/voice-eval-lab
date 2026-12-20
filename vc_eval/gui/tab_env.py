"""Tab 5: Environment self-check, local models_cache/ management, and upstream version update center."""

from __future__ import annotations

import concurrent.futures
import gc
import os
import threading
import time
import traceback
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

import torch
import yaml
from PySide6.QtCore import QSize, Qt, QThread, QTimer, Signal
from PySide6.QtGui import QColor
from PySide6.QtWidgets import (
    QApplication,
    QCheckBox,
    QComboBox,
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
    QTableWidget,
    QTableWidgetItem,
    QVBoxLayout,
    QWidget,
)

from ..accelerator import (
    PRECISION_FAST,
    PRECISION_STRICT,
    enable_fast_math_backends,
    get_precision_mode,
    is_qwen3_asr_supported,
)
from ..download_diag import SyncDiagRecorder, read_or_generate_diag_report
from ..engine import ROOT_DIR
from ..engines import CORE_ENGINE_KEYS, LEGACY_ENGINE_KEYS, SPECIALTY_ENGINE_KEYS, get_engine_tier
from ..i18n import get_ui_language, resolve_speech_language, tr, tr_engine_meta
from .shell import StudioPageHeader, make_engine_logo_icon
from .styles import get_current_theme, get_theme_tokens
from .widgets import HoverGuideButton
from ..model_updater import (
    _build_registry,
    check_all_updates,
    download_optional_whisper_turbo,
    export_models_cache_pack,
    filter_core_sync_targets,
    filter_targets_for_language,
    get_local_model_manifest,
    get_optional_whisper_turbo_status,
    import_models_cache_pack,
    inspect_legacy_cache_reclaimable,
    pull_repo_update,
    purge_legacy_model_caches,
    sync_engine_update,
)
from ..net_env import (
    MODELS_CACHE_DIR,
    check_models_cache_writable,
    configure_hf_mirror,
    configure_local_model_cache,
    get_hardware_summary,
    inspect_models_status,
    invalidate_models_status_cache,
    open_in_file_manager,
    sanitize_dead_local_proxies,
)


class CheckUpdatesWorker(QThread):
    progress = Signal(int, str)
    finished_data = Signal(dict)
    failed = Signal(str)

    def __init__(self, mirror_mode: str, parent=None) -> None:
        super().__init__(parent)
        self.mirror_mode = mirror_mode

    def run(self) -> None:
        try:
            sanitize_dead_local_proxies()
            configure_local_model_cache()
            configure_hf_mirror(self.mirror_mode)
            data = check_all_updates(progress_cb=lambda p, m: self.progress.emit(p, m))
            self.finished_data.emit(data)
        except Exception:
            self.failed.emit(traceback.format_exc()[-600:])


def _cache_bytes_total(root: Path) -> int:
    total = 0
    if not root.exists():
        return 0
    seen_real: set = set()
    for f in root.rglob("*"):
        if f.is_file() and ".locks" not in f.parts:
            try:
                rp = f.resolve()
            except OSError:
                rp = f
            if rp in seen_real:
                continue
            seen_real.add(rp)
            try:
                total += rp.stat().st_size
            except OSError:
                pass
    return total


def _lane_bytes(lane_name: str) -> int:
    if lane_name == "huggingface":
        return _cache_bytes_total(MODELS_CACHE_DIR / "huggingface")
    if lane_name == "modelscope":
        return _cache_bytes_total(MODELS_CACHE_DIR / "modelscope")
    return (
        _cache_bytes_total(MODELS_CACHE_DIR / "dnsmos")
        + _cache_bytes_total(MODELS_CACHE_DIR / "dnsmos_pro")
        + _cache_bytes_total(MODELS_CACHE_DIR / "nisqa")
        + _cache_bytes_total(MODELS_CACHE_DIR / "singmos")
        + _cache_bytes_total(MODELS_CACHE_DIR / "torch")
    )


class ModelSyncWorker(QThread):
    progress = Signal(int, str)
    done = Signal(str)

    def __init__(self, mirror_mode: str, target_keys: List[str], parent=None) -> None:
        super().__init__(parent)
        self.mirror_mode = mirror_mode
        self.target_keys = target_keys

    def run(self) -> None:
        try:
            proxy_note = sanitize_dead_local_proxies()
            ok_write, write_msg = check_models_cache_writable()
            if not ok_write:
                self.progress.emit(100, "模型缓存目录不可写，请按提示处理权限。")
                self.done.emit(write_msg)
                return

            ep = configure_hf_mirror(self.mirror_mode)
            if not self.target_keys:
                self.progress.emit(100, "全部所需模型均已本地就绪，无需重复下载。")
                self.done.emit("所选范围内的评测引擎均已本地就绪！")
                return

            reg = _build_registry()
            recorder = SyncDiagRecorder(self.mirror_mode, self.target_keys, proxy_note=proxy_note, endpoint_desc=ep)

            lanes: Dict[str, List[str]] = {"huggingface": [], "modelscope": [], "other": []}
            for k in self.target_keys:
                st = (reg.get(k) or {}).get("source_type", "other")
                if st in ("huggingface", "modelscope"):
                    lanes[st].append(k)
                else:
                    lanes["other"].append(k)
            active_lanes = [(name, ks) for name, ks in lanes.items() if ks]

            lead_note = f"{proxy_note} · " if proxy_note else ""
            self.progress.emit(5, f"{lead_note}下载源：{ep}，开启 {len(active_lanes)} 路并发同步 {len(self.target_keys)} 个引擎...")

            allow_fb = self.mirror_mode != "official"
            ok_msgs: List[str] = []
            errors: List[str] = []
            state_lock = threading.Lock()
            active_keys: List[str] = []
            done_cnt = 0
            total_cnt = len(self.target_keys)
            t_all_start = time.perf_counter()
            base_total_bytes = _cache_bytes_total(MODELS_CACHE_DIR)
            stop_evt = threading.Event()

            def _watch_download() -> None:
                prev_b = base_total_bytes
                prev_t = time.perf_counter()
                stall_started_at: Optional[float] = None
                stall_warned = False
                while not stop_evt.wait(1.5):
                    now_b = _cache_bytes_total(MODELS_CACHE_DIR)
                    now_t = time.perf_counter()
                    dt = max(now_t - prev_t, 0.1)
                    step_mb = max(0.0, (now_b - prev_b) / (1024 * 1024))
                    speed_mbs = step_mb / dt
                    delta_mb = max(0.0, (now_b - base_total_bytes) / (1024 * 1024))

                    if step_mb < 0.05:
                        if stall_started_at is None:
                            stall_started_at = now_t
                        elif (now_t - stall_started_at) >= 20.0 and not stall_warned:
                            with state_lock:
                                cur_snap = ", ".join(active_keys) or "-"
                            recorder.record_warning(f"低速阻塞告警（>20s 新增 <0.05MB），当前队列：[{cur_snap}]，源：{os.environ.get('HF_ENDPOINT') or 'official'}")
                            stall_warned = True
                    else:
                        stall_started_at = None
                        stall_warned = False

                    prev_b, prev_t = now_b, now_t
                    with state_lock:
                        cur_list = ", ".join(active_keys) or "..."
                        finished = done_cnt
                    pct = 10 + int((finished / max(1, total_cnt)) * 84)
                    cur_host = (os.environ.get("HF_ENDPOINT") or "https://huggingface.co").replace("https://", "")
                    self.progress.emit(
                        pct,
                        f"并发同步 ({finished}/{total_cnt}) [{cur_list}] · 已写入 +{delta_mb:.1f} MB · 速率 {speed_mbs:.2f} MB/s · HF源: {cur_host}",
                    )

            def _run_lane(lane_name: str, keys: List[str]) -> None:
                nonlocal done_cnt
                for key in keys:
                    spec = reg.get(key) or {}
                    stype = spec.get("source_type", "other")
                    with state_lock:
                        active_keys.append(key)
                    b0 = _lane_bytes(lane_name)
                    t0 = time.perf_counter()
                    try:
                        msg = sync_engine_update(key, allow_mirror_fallback=allow_fb)
                        dt_s = time.perf_counter() - t0
                        d_mb = max(0.0, (_lane_bytes(lane_name) - b0) / (1024 * 1024))
                        used_ep = (
                            (os.environ.get("HF_ENDPOINT") or "https://huggingface.co")
                            if stype == "huggingface"
                            else ("https://modelscope.cn" if stype == "modelscope" else stype)
                        )
                        recorder.record_engine(key, stype, used_ep, dt_s, d_mb, "ok", msg)
                        with state_lock:
                            ok_msgs.append(msg)
                    except Exception as exc:
                        dt_s = time.perf_counter() - t0
                        d_mb = max(0.0, (_lane_bytes(lane_name) - b0) / (1024 * 1024))
                        used_ep = (
                            (os.environ.get("HF_ENDPOINT") or "https://huggingface.co")
                            if stype == "huggingface"
                            else ("https://modelscope.cn" if stype == "modelscope" else stype)
                        )
                        recorder.record_engine(key, stype, used_ep, dt_s, d_mb, "error", str(exc))
                        with state_lock:
                            errors.append(f"{key}: {exc}")
                    finally:
                        with state_lock:
                            if key in active_keys:
                                active_keys.remove(key)
                            done_cnt += 1

            watcher = threading.Thread(target=_watch_download, daemon=True)
            watcher.start()
            try:
                with concurrent.futures.ThreadPoolExecutor(max_workers=min(3, max(1, len(active_lanes)))) as ex:
                    futs = [ex.submit(_run_lane, name, ks) for name, ks in active_lanes]
                    for f in futs:
                        f.result()
            finally:
                stop_evt.set()
                watcher.join(timeout=0.5)
                gc.collect()
                if torch.cuda.is_available():
                    torch.cuda.empty_cache()

            total_elapsed = time.perf_counter() - t_all_start
            total_delta_mb = max(0.0, (_cache_bytes_total(MODELS_CACHE_DIR) - base_total_bytes) / (1024 * 1024))
            diag_path = recorder.finish_and_save(total_elapsed, total_delta_mb)
            diag_rel = f"results/{diag_path.name}"

            self.progress.emit(100, tr("env.sync_done_prog", sec=total_elapsed, mb=total_delta_mb))
            summary = "\n".join(ok_msgs)
            if errors:
                self.done.emit(
                    tr("env.sync_partial", sec=total_elapsed, ok=summary, err="\n".join(errors), diag=diag_rel)
                )
            else:
                self.done.emit(
                    tr("env.sync_full_ok", sec=total_elapsed, mb=total_delta_mb, ok=summary, diag=diag_rel)
                )
        except Exception:
            self.done.emit(tr("env.sync_err", err=traceback.format_exc()[-600:]))


class PackTransferWorker(QThread):
    progress = Signal(int, str)
    done = Signal(bool, str)

    def __init__(self, mode: str, zip_path: str, parent=None) -> None:
        super().__init__(parent)
        self.mode = mode
        self.zip_path = zip_path

    def run(self) -> None:
        try:
            if self.mode == "export":
                res = export_models_cache_pack(
                    self.zip_path,
                    progress_cb=lambda p, m: self.progress.emit(p, m),
                )
                self.done.emit(
                    True,
                    tr(
                        "env.pack_export_done",
                        zip_path=res["zip_path"],
                        files=res["file_count"],
                        mb=res["total_mb"],
                        sec=res["elapsed_sec"],
                    ),
                )
            else:
                res = import_models_cache_pack(
                    self.zip_path,
                    progress_cb=lambda p, m: self.progress.emit(p, m),
                )
                self.done.emit(
                    True,
                    tr(
                        "env.pack_import_done",
                        files=res["file_count"],
                        mb=res["total_mb"],
                        sec=res["elapsed_sec"],
                        ready=res["ready_count"],
                        total=res["total_engines"],
                    ),
                )
        except Exception as exc:
            self.done.emit(False, f"离线模型包操作失败：\n{exc}")


class EnvModelsTab(QWidget):
    models_changed = Signal()
    app_update_requested = Signal()

    def __init__(self, cfg: dict, parent=None) -> None:
        super().__init__(parent)
        self.setProperty("pageRoot", True)
        self.cfg = cfg
        self.sync_worker: Optional[ModelSyncWorker] = None
        self.check_worker: Optional[CheckUpdatesWorker] = None
        self.pack_worker: Optional[PackTransferWorker] = None
        self.turbo_worker: Optional[QThread] = None
        self._last_check: Optional[Dict[str, Any]] = None
        self._build_ui()
        self.refresh()

    def _build_ui(self) -> None:
        outer = QVBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)
        outer.setSpacing(0)

        self.page_header = StudioPageHeader(tr("env.page_title"), tr("env.page_sub"))
        self.btn_app_update = QPushButton(tr("env.btn_app_update"))
        self.btn_app_update.setObjectName("MiniBtn")
        self.btn_app_update.setFixedHeight(32)
        self.btn_app_update.clicked.connect(self.app_update_requested.emit)
        self.btn_guide = HoverGuideButton("models")
        self.page_header.add_action(self.btn_app_update)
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

        # Top Environment, Mirror & Repo Update Card (compacted for 720p viewports)
        hw_card = QFrame()
        hw_card.setObjectName("Card")
        hw_card.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Maximum)
        hl = QVBoxLayout(hw_card)
        hl.setContentsMargins(16, 12, 16, 12)
        hl.setSpacing(8)

        top_hdr = QHBoxLayout()
        top_hdr.setSpacing(8)
        t = QLabel(tr("env.card_title"))
        t.setObjectName("SectionTitle")
        self.lbl_repo = QLabel(tr("env.repo_idle"))
        self.lbl_repo.setObjectName("SubHint")
        self.lbl_repo.setWordWrap(False)
        self.lbl_repo.setAlignment(Qt.AlignRight | Qt.AlignVCenter)
        self.lbl_repo.setSizePolicy(QSizePolicy.Ignored, QSizePolicy.Fixed)
        self.btn_pull_repo = QPushButton(tr("env.btn_pull"))
        self.btn_pull_repo.setObjectName("TonalBtn")
        self.btn_pull_repo.setVisible(False)
        self.btn_pull_repo.clicked.connect(self._pull_repo)
        top_hdr.addWidget(t)
        top_hdr.addWidget(self.lbl_repo, 1)
        top_hdr.addWidget(self.btn_pull_repo)

        self.lbl_hw = QLabel("")
        self.lbl_hw.setObjectName("SubHint")
        self.lbl_hw.setWordWrap(True)
        self.lbl_hw.setSizePolicy(QSizePolicy.Ignored, QSizePolicy.Preferred)

        # Mirror + Whisper Turbo (compact grid so EN 1280x720 has zero horizontal overflow)
        m_row = QHBoxLayout()
        m_row.setSpacing(8)
        m_row.addWidget(QLabel(tr("env.mirror_label")))
        self.cmb_mirror = QComboBox()
        self.cmb_mirror.setSizeAdjustPolicy(QComboBox.AdjustToMinimumContentsLengthWithIcon)
        self.cmb_mirror.setMinimumContentsLength(10)
        self.cmb_mirror.addItem(tr("env.mirror_auto"), "auto")
        self.cmb_mirror.addItem(tr("env.mirror_cn"), "mirror")
        self.cmb_mirror.addItem(tr("env.mirror_official"), "official")
        cur_m = str(self.cfg.get("runtime", {}).get("hf_mirror", "auto"))
        for i in range(self.cmb_mirror.count()):
            if self.cmb_mirror.itemData(i) == cur_m:
                self.cmb_mirror.setCurrentIndex(i)
                break
        btn_apply_m = QPushButton(tr("env.btn_apply"))
        btn_apply_m.setObjectName("MiniBtn")
        btn_apply_m.clicked.connect(self._save_mirror)
        m_row.addWidget(self.cmb_mirror, 1)
        m_row.addWidget(btn_apply_m)

        prec_row = QHBoxLayout()
        prec_row.setSpacing(8)
        prec_row.addWidget(QLabel(tr("env.precision_label")))
        self.cmb_precision = QComboBox()
        self.cmb_precision.setSizeAdjustPolicy(QComboBox.AdjustToMinimumContentsLengthWithIcon)
        self.cmb_precision.setMinimumContentsLength(12)
        self.cmb_precision.addItem(tr("env.prec_fast"), PRECISION_FAST)
        self.cmb_precision.addItem(tr("env.prec_strict"), PRECISION_STRICT)
        cur_pm = get_precision_mode(self.cfg)
        for i in range(self.cmb_precision.count()):
            if self.cmb_precision.itemData(i) == cur_pm:
                self.cmb_precision.setCurrentIndex(i)
                break
        self.cmb_precision.currentIndexChanged.connect(self._on_precision_changed)
        prec_row.addWidget(self.cmb_precision, 1)

        self._turbo_host = QWidget()
        self._turbo_host.setStyleSheet("background: transparent;")
        turbo_row = QHBoxLayout(self._turbo_host)
        turbo_row.setContentsMargins(0, 0, 0, 0)
        turbo_row.setSpacing(8)
        lbl_t = QLabel(tr("env.turbo_lbl"))
        lbl_t.setObjectName("SectionTitle")
        self.lbl_turbo_status = QLabel(tr("env.turbo_missing"))
        self.lbl_turbo_status.setObjectName("SubHint")
        self.lbl_turbo_status.setWordWrap(True)
        self.lbl_turbo_status.setSizePolicy(QSizePolicy.Ignored, QSizePolicy.Preferred)
        self.btn_dl_turbo = QPushButton(tr("env.btn_turbo_dl"))
        self.btn_dl_turbo.setObjectName("MiniBtn")
        self.btn_dl_turbo.clicked.connect(self._start_download_turbo)
        turbo_row.addWidget(lbl_t)
        turbo_row.addWidget(self.lbl_turbo_status, 1)
        turbo_row.addWidget(self.btn_dl_turbo)
        # Hide retired Whisper Turbo optional row on default view; auto-shown under Archived Legacy filter or if already cached
        self._turbo_host.setVisible(False)

        util_row = QHBoxLayout()
        util_row.setSpacing(8)
        self.chk_lang_only = QCheckBox(tr("env.chk_lang_only"))
        self.chk_lang_only.setChecked(False)
        self.chk_lang_only.setMinimumWidth(140)
        self.chk_lang_only.setSizePolicy(QSizePolicy.Ignored, QSizePolicy.Fixed)
        # Hidden on default Active view (Qwen3-ASR unifies 30+ langs); shown when browsing Archived Legacy
        self.chk_lang_only.setVisible(False)
        self.btn_export_pack = QPushButton(tr("env.btn_export_pack"))
        self.btn_export_pack.setObjectName("MiniBtn")
        self.btn_export_pack.clicked.connect(self._export_pack)
        self.btn_import_pack = QPushButton(tr("env.btn_import_pack"))
        self.btn_import_pack.setObjectName("MiniBtn")
        self.btn_import_pack.clicked.connect(self._import_pack)
        self.btn_copy_diag = QPushButton(tr("env.btn_copy_diag"))
        self.btn_copy_diag.setObjectName("TonalBtn")
        self.btn_copy_diag.clicked.connect(self._copy_diag_log)

        util_row.addWidget(self.chk_lang_only, 1)
        util_row.addStretch(1)
        util_row.addWidget(self.btn_export_pack)
        util_row.addWidget(self.btn_import_pack)
        util_row.addWidget(self.btn_copy_diag)

        hl.addLayout(top_hdr)
        hl.addWidget(self.lbl_hw)
        hl.addLayout(m_row)
        hl.addLayout(prec_row)
        hl.addWidget(self._turbo_host)
        hl.addLayout(util_row)
        lay.addWidget(hw_card)

        # Model Status Table Toolbar + Category Filter Pills
        self._env_filter = "all"
        act = QHBoxLayout()
        act.setSpacing(8)
        lbl_m = QLabel(tr("env.sec_models"))
        lbl_m.setObjectName("SectionTitle")
        lbl_m.setWordWrap(True)
        lbl_m.setSizePolicy(QSizePolicy.Ignored, QSizePolicy.Preferred)

        btn_open_cache = QPushButton(tr("env.btn_open_cache"))
        btn_open_cache.setObjectName("MiniBtn")
        btn_open_cache.clicked.connect(self._open_cache_dir)

        btn_ref = QPushButton(tr("env.btn_refresh"))
        btn_ref.setObjectName("MiniBtn")
        btn_ref.clicked.connect(self.refresh)

        self.btn_check = QPushButton(tr("env.btn_check"))
        self.btn_check.setObjectName("TonalBtn")
        self.btn_check.clicked.connect(self._start_check_updates)

        self.btn_sync = QPushButton(tr("env.btn_sync"))
        self.btn_sync.setObjectName("PrimaryBtn")
        self.btn_sync.setFixedHeight(32)
        self.btn_sync.clicked.connect(self._start_sync)

        act.addWidget(lbl_m, 1)
        act.addWidget(btn_open_cache)
        act.addWidget(btn_ref)
        act.addWidget(self.btn_check)
        act.addWidget(self.btn_sync)
        lay.addLayout(act)

        flt_row = QHBoxLayout()
        flt_row.setSpacing(6)
        self._flt_btns: Dict[str, QPushButton] = {}
        for fk, f_i18n in (
            ("all", "env.flt_all"),
            ("core", "env.flt_core"),
            ("flagship", "env.flt_flagship"),
            ("missing", "env.flt_missing"),
            ("legacy", "env.flt_legacy"),
        ):
            fb = QPushButton(tr(f_i18n, n=0))
            fb.setCheckable(True)
            fb.setChecked(fk == "all")
            fb.setObjectName("TonalBtn" if fk == "all" else "MiniBtn")
            fb.clicked.connect(lambda _=False, key=fk: self._set_model_filter(key))
            self._flt_btns[fk] = fb
            flt_row.addWidget(fb)
        flt_row.addStretch(1)
        self.btn_purge_legacy = QPushButton(tr("env.btn_purge_clean"))
        self.btn_purge_legacy.setObjectName("MiniBtn")
        self.btn_purge_legacy.setVisible(False)
        self.btn_purge_legacy.clicked.connect(self._on_purge_legacy)
        flt_row.addWidget(self.btn_purge_legacy)
        lay.addLayout(flt_row)

        self.progress = QProgressBar()
        self.progress.setVisible(False)
        self.lbl_prog = QLabel("")
        self.lbl_prog.setObjectName("SubHint")
        self.lbl_prog.setWordWrap(True)
        self.lbl_prog.setSizePolicy(QSizePolicy.Ignored, QSizePolicy.Preferred)
        lay.addWidget(self.progress)
        lay.addWidget(self.lbl_prog)

        tbl_card = QFrame()
        tbl_card.setObjectName("Card")
        tcl = QVBoxLayout(tbl_card)
        tcl.setContentsMargins(0, 0, 0, 0)
        self.table = QTableWidget(0, 8)
        self.table.setProperty("frameless", True)
        self.table.setHorizontalHeaderLabels(tr("env.headers").split("|"))
        self.table.verticalHeader().setVisible(False)
        self.table.verticalHeader().setDefaultSectionSize(36)
        self.table.setAlternatingRowColors(True)
        self.table.setSelectionBehavior(QTableWidget.SelectRows)
        self.table.setSelectionMode(QTableWidget.SingleSelection)
        self.table.setMinimumHeight(280)
        self.table.setIconSize(QSize(20, 20))
        self.table.horizontalHeader().setSectionResizeMode(7, QHeaderView.Stretch)
        for c, w in [(0, 176), (1, 156), (2, 162), (3, 104), (4, 120), (5, 122), (6, 106)]:
            self.table.setColumnWidth(c, w)
        tcl.addWidget(self.table)
        lay.addWidget(tbl_card, 1)
        self._page_scroll.setWidget(page_host)

    def refresh(self, theme: Optional[str] = None) -> None:
        invalidate_models_status_cache()
        hw = get_hardware_summary()
        self.lbl_hw.setText(
            tr("env.hw_line1", os=hw["os"], py=hw["python"], torch=hw["torch"], accel=hw["accel_label"])
            + "\n"
            + tr("env.hw_line2", cache=hw["cache_root"], hf=hw["hf_endpoint"])
        )

        raw_items = inspect_models_status()
        tier_order = {"core": 0, "specialty": 1, "legacy": 2}
        items = sorted(raw_items, key=lambda x: tier_order.get(get_engine_tier(x["key"]), 9))
        manifest = get_local_model_manifest()
        checked_eng = (self._last_check or {}).get("engines", {})

        if hasattr(self, "lbl_turbo_status"):
            tst = get_optional_whisper_turbo_status()
            self._turbo_ready = bool(tst["ready"])
            if tst["ready"]:
                self.lbl_turbo_status.setText(tr("env.turbo_ready", mb=tst["size_mb"], ver=tst["local_version"]))
                self.btn_dl_turbo.setEnabled(False)
            else:
                self.lbl_turbo_status.setText(tr("env.turbo_missing"))
                self.btn_dl_turbo.setEnabled(True)
            if hasattr(self, "_turbo_host"):
                self._turbo_host.setVisible(self._turbo_ready or getattr(self, "_env_filter", "all") == "legacy")

        self.table.setRowCount(len(items))
        self._model_row_meta: List[Tuple[str, str, bool]] = []  # (key, tier, ready)
        core_ok = 0
        core_cnt = 0
        spec_ok = 0
        spec_cnt = 0
        leg_cnt = 0
        miss_cnt = 0
        updatable_cnt = 0

        for i, it in enumerate(items):
            key = it["key"]
            tier = get_engine_tier(key)
            is_ready = bool(it["ready"])
            if tier == "core":
                core_cnt += 1
                if is_ready:
                    core_ok += 1
                else:
                    miss_cnt += 1
            elif tier == "specialty":
                spec_cnt += 1
                if is_ready:
                    spec_ok += 1
                else:
                    miss_cnt += 1
            else:
                leg_cnt += 1
            self._model_row_meta.append((key, tier, is_ready))

            e_name, lang_badge, e_source = tr_engine_meta(key, it["name"], it.get("language_badge", "全球通用"), it["source"])
            rep_key = f"env.rep_{key}"
            rep_tip = tr(rep_key) if tier == "legacy" and tr(rep_key) != rep_key else ""

            if tier == "legacy":
                st_txt = tr("env.st_legacy_cached") if is_ready else tr("env.st_legacy_off")
                loc_ver = manifest.get(key, {}).get("local_version", "-") if is_ready else "-"
                if loc_ver == "未下载":
                    loc_ver = "-"
                upd_txt = tr("env.upd_can_clean") if is_ready else tr("env.upd_superseded")
                upd_st = "deprecated"
            else:
                st_txt = tr("env.st_ready") if is_ready else tr("env.st_missing")
                loc_ver = manifest.get(key, {}).get("local_version", "-")
                if loc_ver == "内置确定性引擎" and get_ui_language() != "zh":
                    loc_ver = {"en": "Built-in", "ja": "内蔵", "ko": "내장"}.get(
                        get_ui_language(), "Built-in"
                    )
                elif loc_ver == "未下载" and get_ui_language() != "zh":
                    loc_ver = "-"

                chk = checked_eng.get(key)
                if chk:
                    upd_txt = chk.get("status_text", "-")
                    upd_st = chk.get("status", "unknown")
                    if chk.get("update_available"):
                        updatable_cnt += 1
                else:
                    upd_txt = tr("env.upd_pinned") if is_ready else tr("env.st_missing")
                    upd_st = "idle"

            sz_txt = f"{it['size_mb']:.1f} MB" if it["size_mb"] > 0 else "-"
            raw_path = str(it["path"] or "")
            disp_path = raw_path
            if "models_cache" in raw_path:
                rel_tail = raw_path.split("models_cache", 1)[1].lstrip("\\/")
                disp_path = f"models_cache\\{rel_tail}" if rel_tail else "models_cache\\"
            elif raw_path:
                try:
                    disp_path = str(Path(raw_path).resolve().relative_to(ROOT_DIR.resolve()))
                except Exception:
                    pass
            vals = [e_name, lang_badge, e_source, st_txt, loc_ver, upd_txt, sz_txt, disp_path]
            theme_name = theme or get_current_theme()
            tok = get_theme_tokens(theme_name)
            for c, val in enumerate(vals):
                cell = QTableWidgetItem(val)
                cell.setFlags(cell.flags() & ~Qt.ItemIsEditable)
                if c == 0:
                    cell.setIcon(make_engine_logo_icon(key, size=18, theme=theme_name))
                if c == 7:
                    cell.setToolTip(raw_path)
                elif tier == "legacy" and rep_tip and c in (0, 3, 5):
                    cell.setToolTip(rep_tip)
                else:
                    cell.setToolTip(val)
                if c in (1, 3, 4, 5, 6):
                    cell.setTextAlignment(Qt.AlignCenter)
                if tier == "legacy":
                    if c == 3:
                        cell.setForeground(QColor(tok["ink_sub"] if is_ready else tok["ink_muted"]))
                    else:
                        cell.setForeground(QColor(tok["ink_sub"] if c in (0, 2) else tok["ink_muted"]))
                elif c == 1:
                    is_zh_only = ("仅中文" in lang_badge) or ("Chinese Only" in lang_badge)
                    cell.setForeground(QColor(tok["gold"] if is_zh_only else tok["accent"]))
                elif c == 3:
                    cell.setForeground(QColor(tok["emerald"] if is_ready else tok["gold"]))
                elif c == 5:
                    if upd_st == "up_to_date":
                        cell.setForeground(QColor(tok["emerald"]))
                    elif upd_st in ("update_available", "not_installed"):
                        cell.setForeground(QColor(tok["gold"]))
                    else:
                        cell.setForeground(QColor(tok["ink_sub"]))
                self.table.setItem(i, c, cell)

        extra = ""
        if self._last_check:
            extra = f" · {self._last_check.get('checked_at', '')}"
            if updatable_cnt:
                extra += f" · +{updatable_cnt} updates"
        self.lbl_prog.setText(
            tr(
                "env.prog_summary_v2",
                core_ok=core_ok,
                core_tot=core_cnt,
                spec_ok=spec_ok,
                spec_tot=spec_cnt,
                leg_tot=leg_cnt,
                extra=extra,
            )
        )
        if hasattr(self, "_flt_btns"):
            self._flt_btns["all"].setText(tr("env.flt_all", n=core_cnt + spec_cnt))
            self._flt_btns["core"].setText(tr("env.flt_core", n=core_cnt))
            self._flt_btns["flagship"].setText(tr("env.flt_flagship", n=spec_cnt))
            self._flt_btns["legacy"].setText(tr("env.flt_legacy", n=leg_cnt))
            self._flt_btns["missing"].setText(tr("env.flt_missing", n=miss_cnt))
            self._apply_model_filter()
        if hasattr(self, "btn_purge_legacy"):
            reclaim = inspect_legacy_cache_reclaimable()
            tot_mb = float(reclaim.get("total_mb") or 0.0)
            if tot_mb > 0.1 and reclaim.get("entries"):
                mb_label = f"{tot_mb / 1024.0:.2f} GB" if tot_mb >= 1024.0 else f"{tot_mb:.0f} MB"
                self.btn_purge_legacy.setText(tr("env.btn_purge_legacy", mb=mb_label))
                self.btn_purge_legacy.setEnabled(True)
                self.btn_purge_legacy.setVisible(True)
            else:
                self.btn_purge_legacy.setText(tr("env.btn_purge_clean"))
                self.btn_purge_legacy.setEnabled(False)
                self.btn_purge_legacy.setVisible(False)
        self.models_changed.emit()

    def _set_model_filter(self, key: str) -> None:
        self._env_filter = key
        for fk, fb in self._flt_btns.items():
            fb.setChecked(fk == key)
            fb.setObjectName("TonalBtn" if fk == key else "MiniBtn")
            fb.style().unpolish(fb)
            fb.style().polish(fb)
            fb.update()
        self._apply_model_filter()

    def _apply_model_filter(self) -> None:
        flt = getattr(self, "_env_filter", "all")
        if hasattr(self, "_turbo_host"):
            self._turbo_host.setVisible(bool(getattr(self, "_turbo_ready", False)) or flt == "legacy")
        if hasattr(self, "chk_lang_only"):
            self.chk_lang_only.setVisible(flt == "legacy")
        for row_idx, (_k, tier, is_ready) in enumerate(getattr(self, "_model_row_meta", [])):
            if flt == "all":
                # Default Active view: show only Core Elite (11) + Specialty (3) = 14 active models
                show = tier != "legacy"
            elif flt == "core":
                show = tier == "core"
            elif flt == "flagship":
                show = tier == "specialty"
            elif flt == "legacy":
                show = tier == "legacy"
            elif flt == "missing":
                # Archived legacy models never count as missing
                show = (tier != "legacy") and (not is_ready)
            else:
                show = True
            self.table.setRowHidden(row_idx, not show)

    def _on_purge_legacy(self) -> None:
        reclaim = inspect_legacy_cache_reclaimable()
        entries = reclaim.get("entries") or []
        tot_mb = float(reclaim.get("total_mb") or 0.0)
        if not entries or tot_mb <= 0.1:
            self.refresh()
            return
        mb_label = f"{tot_mb / 1024.0:.2f} GB" if tot_mb >= 1024.0 else f"{tot_mb:.1f} MB"
        item_lines = []
        for e in entries:
            disp_e = (
                tr("env.orphan_blobs")
                if e["key"] == "hf_orphan_blobs"
                else tr_engine_meta(e["key"], e["name"], "", "")[0]
            )
            item_lines.append(f"• {disp_e} ({e['size_mb']:.1f} MB)")
        lines = "\n".join(item_lines)
        if (
            QMessageBox.question(
                self,
                tr("env.purge_confirm_title"),
                tr("env.purge_confirm_body", mb=mb_label, items=lines),
            )
            != QMessageBox.Yes
        ):
            return
        res = purge_legacy_model_caches()
        freed_mb = float(res.get("freed_mb") or 0.0)
        freed_lbl = f"{freed_mb / 1024.0:.2f} GB" if freed_mb >= 1024.0 else f"{freed_mb:.1f} MB"
        self.refresh()
        QMessageBox.information(
            self,
            tr("env.purge_done_title"),
            tr("env.purge_done_body", mb=freed_lbl, n=len(res.get("removed_keys") or [])),
        )

    def _open_cache_dir(self) -> None:
        open_in_file_manager(MODELS_CACHE_DIR)

    def _on_precision_changed(self) -> None:
        pm = str(self.cmb_precision.currentData() or PRECISION_FAST)
        self.cfg.setdefault("runtime", {})["precision_mode"] = pm
        enable_fast_math_backends(pm)
        try:
            with open(ROOT_DIR / "config.yaml", "w", encoding="utf-8") as f:
                yaml.safe_dump(self.cfg, f, allow_unicode=True, sort_keys=False)
        except Exception:
            pass

    def _save_mirror(self) -> None:
        mode = str(self.cmb_mirror.currentData())
        ep = configure_hf_mirror(mode)
        self.cfg.setdefault("runtime", {})["hf_mirror"] = mode
        with open(ROOT_DIR / "config.yaml", "w", encoding="utf-8") as f:
            yaml.safe_dump(self.cfg, f, allow_unicode=True, sort_keys=False)
        self.refresh()
        QMessageBox.information(self, tr("env.msg_mirror_saved_title"), tr("env.msg_mirror_saved_body", ep=ep))

    @staticmethod
    def _worker_running(worker: Optional[QThread]) -> bool:
        if worker is None:
            return False
        try:
            return bool(worker.isRunning())
        except RuntimeError:
            return False

    def _on_worker_progress(self, pct: int, msg: str) -> None:
        self.progress.setValue(pct)
        self.lbl_prog.setText(msg)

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
        for attr in ("check_worker", "sync_worker", "pack_worker", "turbo_worker"):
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

    def _start_check_updates(self) -> None:
        if self._worker_running(self.check_worker):
            return
        self.btn_check.setEnabled(False)
        self.btn_sync.setEnabled(False)
        self.progress.setVisible(True)
        self.progress.setValue(4)
        mode = str(self.cmb_mirror.currentData())
        worker = CheckUpdatesWorker(mode, parent=self)
        self._bind_worker("check_worker", worker)
        worker.progress.connect(self._on_worker_progress)
        worker.finished_data.connect(self._on_check_done)
        worker.failed.connect(self._on_check_err)
        worker.start()

    def _on_check_done(self, data: Dict[str, Any]) -> None:
        self._last_check = data
        self.btn_check.setEnabled(True)
        self.btn_sync.setEnabled(True)
        self.progress.setVisible(False)

        repo = data.get("repo", {})
        self.lbl_repo.setText(tr("env.repo_status", msg=repo.get("message", "-")))
        tok = get_theme_tokens(get_current_theme())
        if repo.get("can_pull"):
            self.lbl_repo.setStyleSheet(f"color: {tok['gold']}; font-weight: 600; background: transparent;")
            self.btn_pull_repo.setVisible(True)
        else:
            color = tok["emerald"] if repo.get("status") == "up_to_date" else tok["ink_sub"]
            self.lbl_repo.setStyleSheet(f"color: {color}; font-weight: 500; background: transparent;")
            self.btn_pull_repo.setVisible(False)

        self.refresh()

    def apply_theme(self, theme: Optional[str] = None) -> None:
        self.refresh(theme=theme)

    def _on_check_err(self, err: str) -> None:
        self.btn_check.setEnabled(True)
        self.btn_sync.setEnabled(True)
        self.progress.setVisible(False)
        QMessageBox.warning(self, tr("env.msg_check_err_title"), tr("env.msg_check_err_body", err=err))

    def _pull_repo(self) -> None:
        if (
            QMessageBox.question(
                self,
                tr("env.msg_pull_title"),
                tr("env.msg_pull_body"),
            )
            != QMessageBox.Yes
        ):
            return
        res = pull_repo_update()
        if res["ok"]:
            QMessageBox.information(self, tr("env.msg_pull_ok"), res["message"])
            self._start_check_updates()
        else:
            QMessageBox.warning(self, tr("env.msg_pull_fail"), res["message"])

    def _start_sync(self) -> None:
        if self._worker_running(self.sync_worker):
            return
        items = inspect_models_status()
        missing = [x["key"] for x in items if not x["ready"]]
        updatable = [
            k
            for k, v in ((self._last_check or {}).get("engines", {})).items()
            if v.get("update_available")
        ]
        targets = list(dict.fromkeys(missing + updatable))
        # Slim Core Sync: default downloads only the 11 Core Elite engines (~4.96 GB);
        # switching filter tab to Specialty or Archived Legacy opts in to syncing those tiers too.
        cur_flt = getattr(self, "_env_filter", "all")
        targets = filter_core_sync_targets(
            targets,
            include_specialty=(cur_flt in {"flagship", "missing"}),
            include_legacy=(cur_flt == "legacy"),
        )
        if self.chk_lang_only.isChecked() and targets and (cur_flt == "legacy" or not is_qwen3_asr_supported()):
            from ..engines import get_plugin

            speech_lang = resolve_speech_language(str(self.cfg.get("runtime", {}).get("language", "auto")))
            if not is_qwen3_asr_supported():
                targets = filter_targets_for_language(targets, speech_lang)
            else:
                targets = [
                    k
                    for k in targets
                    if (get_plugin(k) is None or get_plugin(k).spec.supports_language(speech_lang))
                ]

        if not targets:
            QMessageBox.information(
                self,
                tr("env.msg_up_to_date_title"),
                tr("env.msg_up_to_date_body"),
            )
            return

        actual_updatable = [k for k in targets if k in set(updatable)]
        if actual_updatable and (
            QMessageBox.question(
                self,
                tr("env.msg_sync_upd_title"),
                tr("env.msg_sync_upd_body", n=len(targets), upd=len(actual_updatable)),
            )
            != QMessageBox.Yes
        ):
            return

        self._set_busy_controls(True)
        self.progress.setVisible(True)
        self.progress.setValue(3)
        mode = str(self.cmb_mirror.currentData())
        worker = ModelSyncWorker(mode, targets, parent=self)
        self._bind_worker("sync_worker", worker)
        worker.progress.connect(self._on_worker_progress)
        worker.done.connect(self._on_sync_done)
        worker.start()

    def _set_busy_controls(self, busy: bool) -> None:
        self.btn_sync.setEnabled(not busy)
        self.btn_check.setEnabled(not busy)
        self.btn_export_pack.setEnabled(not busy)
        self.btn_import_pack.setEnabled(not busy)
        if hasattr(self, "btn_purge_legacy") and busy:
            self.btn_purge_legacy.setEnabled(False)

    def _on_sync_done(self, msg: str) -> None:
        self._set_busy_controls(False)
        self.progress.setVisible(False)
        self._last_check = None
        self.refresh()
        QMessageBox.information(self, tr("env.msg_sync_done_title"), msg)

    def _export_pack(self) -> None:
        if self._worker_running(self.pack_worker):
            return
        default_path = str(ROOT_DIR / "voice_eval_models_cache.zip")
        dst_path, _ = QFileDialog.getSaveFileName(
            self,
            tr("env.dlg_export_pack"),
            default_path,
            tr("env.pack_filter"),
        )
        if not dst_path:
            return
        self._set_busy_controls(True)
        self.progress.setVisible(True)
        self.progress.setValue(1)
        worker = PackTransferWorker("export", dst_path, parent=self)
        self._bind_worker("pack_worker", worker)
        worker.progress.connect(self._on_worker_progress)
        worker.done.connect(self._on_pack_done)
        worker.start()

    def _import_pack(self) -> None:
        if self._worker_running(self.pack_worker):
            return
        src_path, _ = QFileDialog.getOpenFileName(
            self,
            tr("env.dlg_import_pack"),
            str(ROOT_DIR),
            tr("env.pack_filter"),
        )
        if not src_path:
            return
        self._set_busy_controls(True)
        self.progress.setVisible(True)
        self.progress.setValue(1)
        worker = PackTransferWorker("import", src_path, parent=self)
        self._bind_worker("pack_worker", worker)
        worker.progress.connect(self._on_worker_progress)
        worker.done.connect(self._on_pack_done)
        worker.start()

    def _on_pack_done(self, ok: bool, msg: str) -> None:
        self._set_busy_controls(False)
        self.progress.setVisible(False)
        self.refresh()
        if ok:
            QMessageBox.information(self, tr("env.msg_pack_ok"), msg)
        else:
            QMessageBox.warning(self, tr("env.msg_pack_err"), msg)

    def _copy_diag_log(self) -> None:
        self.btn_copy_diag.setEnabled(False)
        self.lbl_prog.setText(tr("env.diag_probing"))
        QApplication.processEvents()
        try:
            report = read_or_generate_diag_report(run_probe=True)
            cb = QApplication.clipboard()
            if cb is not None:
                cb.setText(report)
            self.lbl_prog.setText(tr("env.diag_copied_prog"))
            preview = report if len(report) <= 1400 else (report[:1400] + tr("env.diag_trunc"))
            QMessageBox.information(
                self,
                tr("env.diag_copied_title"),
                tr("env.diag_copied_body", preview=preview),
            )
        except Exception as exc:
            QMessageBox.warning(self, tr("env.diag_fail_title"), tr("env.diag_fail_body", err=exc))
        finally:
            self.btn_copy_diag.setEnabled(True)

    def _start_download_turbo(self) -> None:
        if self._worker_running(self.turbo_worker):
            return

        class _TurboDLWorker(QThread):
            progress = Signal(int, str)
            finished_msg = Signal(bool, str)

            def run(self) -> None:
                try:
                    msg = download_optional_whisper_turbo(progress_cb=lambda p, m: self.progress.emit(p, m))
                    self.finished_msg.emit(True, msg)
                except Exception as exc:
                    self.finished_msg.emit(False, str(exc))

        self.btn_dl_turbo.setEnabled(False)
        self.progress.setVisible(True)
        self.progress.setValue(5)
        worker = _TurboDLWorker(parent=self)
        self._bind_worker("turbo_worker", worker)
        worker.progress.connect(self._on_worker_progress)
        worker.finished_msg.connect(self._on_turbo_done)
        worker.start()

    def _on_turbo_done(self, ok: bool, msg: str) -> None:
        self.progress.setVisible(False)
        self.refresh()
        if ok:
            self.lbl_prog.setText(msg)
        else:
            QMessageBox.warning(self, tr("env.turbo_lbl"), msg)
