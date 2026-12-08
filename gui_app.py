"""Google Material 3 style native PySide6 desktop workstation for Voice Eval Lab."""

from __future__ import annotations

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


def _launch_fast_splash() -> subprocess.Popen | None:
    if (
        sys.platform == "darwin"
        or os.environ.get("QT_QPA_PLATFORM") == "offscreen"
        or os.environ.get("VC_EVAL_NO_SPLASH") == "1"
    ):
        return None
    try:
        creationflags = getattr(subprocess, "CREATE_NO_WINDOW", 0)
        return subprocess.Popen(
            [sys.executable, "-m", "vc_eval.gui.splash"],
            cwd=str(ROOT_DIR),
            creationflags=creationflags,
        )
    except Exception:
        return None


_LOG_PATH = _setup_windowless_streams()
_SPLASH_PROC = _launch_fast_splash() if __name__ == "__main__" else None

# CRITICAL on Windows: import torch BEFORE PySide6 to prevent Qt/CUDA DLL loader deadlock
import torch  # noqa: E402, F401
import yaml  # noqa: E402
from PySide6.QtCore import QEvent, Qt, QTimer, QUrl  # noqa: E402
from PySide6.QtGui import QIcon  # noqa: E402
from PySide6.QtNetwork import QLocalServer, QLocalSocket  # noqa: E402
from PySide6.QtWidgets import (  # noqa: E402
    QApplication,
    QComboBox,
    QDialog,
    QFrame,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QMainWindow,
    QMessageBox,
    QPlainTextEdit,
    QPushButton,
    QStackedWidget,
    QTextBrowser,
    QTextEdit,
    QVBoxLayout,
    QWidget,
)

from vc_eval.gui.session import (  # noqa: E402
    AppSessionState,
    DEFAULT_WEIGHTS,
    load_user_ui_language_pref,
    save_ui_language_only,
    save_user_ui_language_pref,
)
from vc_eval.gui.styles import APP_QSS, apply_app_theme  # noqa: E402
from vc_eval.gui.tab_compare import CompareTab  # noqa: E402
from vc_eval.gui.widgets import AudioPlayerBar  # noqa: E402
from vc_eval.i18n import (  # noqa: E402
    UI_LANGUAGES,
    get_ui_language,
    resolve_ui_language,
    set_ui_language,
    tr,
    tr_metric_guide_items,
)

USER_PREFS_PATH = ROOT_DIR / "results" / ".user_prefs.json"
from vc_eval.net_env import configure_hf_mirror, inspect_models_status  # noqa: E402
from vc_eval.scoring import GRADE_BANDS, METRIC_TOOLTIPS  # noqa: E402


def _close_splash() -> None:
    global _SPLASH_PROC
    if _SPLASH_PROC is not None:
        try:
            _SPLASH_PROC.terminate()
        except Exception:
            pass
        _SPLASH_PROC = None


class ScoringGuideDialog(QDialog):
    def __init__(self, parent=None) -> None:
        super().__init__(parent)
        self.setWindowTitle(tr("guide.title"))
        self.resize(660, 500)
        lay = QVBoxLayout(self)
        lay.setContentsMargins(16, 16, 16, 16)

        grade_rows = "".join(
            f"<tr><td><span style='background:{bg};color:{fg};padding:2px 8px;border-radius:10px;font-weight:600;'>{tr('diag.grade_badge', g=g)}</span></td>"
            f"<td><b>≥ {th:.2f}</b></td><td>{tr('grade.' + g)}</td></tr>"
            for g, th, desc, fg, bg in GRADE_BANDS
        )
        tip_rows = "".join(f"<li><b>{k}</b>: {v}</li>" for k, v in tr_metric_guide_items())

        html = f"""
        <h3 style="color:#202124;margin-top:0;">{tr('guide.grades_hdr')}</h3>
        <table border="1" cellspacing="0" cellpadding="6" style="border-collapse:collapse;border-color:#E8EAED;width:100%;">
          <tr style="background:#F8F9FA;"><th>{tr('guide.th_grade')}</th><th>{tr('guide.th_threshold')}</th><th>{tr('guide.th_desc')}</th></tr>
          {grade_rows}
        </table>
        <p style="color:#5F6368;margin-top:10px;">
          {tr('guide.deid_hint')}<br>
          {tr('guide.debug_hint')}
        </p>
        <h3 style="color:#202124;">{tr('guide.engines_hdr')}</h3>
        <ul>{tip_rows}</ul>
        """
        browser = QTextBrowser()
        browser.setStyleSheet("border: none;")
        browser.setHtml(html)
        btn_ok = QPushButton(tr("btn.close"))
        btn_ok.setObjectName("TonalBtn")
        btn_ok.clicked.connect(self.accept)
        lay.addWidget(browser, 1)
        lay.addWidget(btn_ok, alignment=Qt.AlignRight)


class VCEvalMainWindow(QMainWindow):
    def __init__(self, cfg: dict, initial_page: int = 0) -> None:
        super().__init__()
        self.cfg = cfg
        self._single_instance_server = None
        self._closing = False
        raw_pref = str(self.cfg.get("runtime", {}).get("ui_language", "auto")).strip().lower()
        self._ui_lang_pref = raw_pref if raw_pref in ("auto", "en", "zh", "ja", "ko") else "auto"
        set_ui_language(self._ui_lang_pref)
        self.session = AppSessionState(
            active_weights=dict(self.cfg.get("weights", DEFAULT_WEIGHTS)),
        )
        self.setWindowTitle(f"Voice Eval Lab v{__version__}")
        self.resize(1340, 820)
        self.setMinimumSize(1080, 660)
        self._build_all_ui(active_page=initial_page)
        app = QApplication.instance()
        if app is not None:
            if not getattr(app, "_vc_combo_filter", None):
                apply_app_theme(app)
            app.installEventFilter(self)

    def _stop_all_background_activity(self) -> None:
        """Stop all audio streams, mic capture, and background QThreads before UI rebuild or shutdown."""
        if hasattr(self, "player_bar"):
            try:
                self.player_bar.cleanup()
            except Exception:
                pass

        loaded = getattr(self, "_loaded_tabs", {})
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

        for idx_tab, worker_attr, cancel_method in (
            (0, "worker", "request_cancel"),
            (1, "worker", "request_cancel"),
            (2, "worker", "request_cancel"),
            (4, "sync_worker", None),
            (4, "check_worker", None),
            (5, "_cap_worker", "request_cancel"),
            (5, "_fetch_worker", None),
            (5, "_build_worker", None),
            (5, "_probe_worker", None),
            (5, "_blind_worker", None),
        ):
            tab = loaded.get(idx_tab)
            w = getattr(tab, worker_attr, None) if tab is not None else None
            if w is not None and w.isRunning():
                if cancel_method and hasattr(w, cancel_method):
                    try:
                        getattr(w, cancel_method)()
                    except Exception:
                        pass
                w.wait(450)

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

        # ===== Google Workspace / AI Studio Minimal Top App Bar (50px) =====
        topbar = QFrame()
        topbar.setObjectName("TopBar")
        topbar.setFixedHeight(50)
        tl = QHBoxLayout(topbar)
        tl.setContentsMargins(18, 0, 16, 0)
        tl.setSpacing(14)

        brand_wrap = QHBoxLayout()
        brand_wrap.setSpacing(6)
        dot = QLabel("●")
        dot.setStyleSheet("color: #1A73E8; font-size: 13px;")
        title = QLabel("Voice Eval Lab")
        title.setObjectName("AppTitle")
        brand_wrap.addWidget(dot)
        brand_wrap.addWidget(title)
        tl.addLayout(brand_wrap)

        self.nav_btns: list[QPushButton] = []
        nav_labels = [
            tr("nav.compare"),
            tr("nav.batch"),
            tr("nav.blind"),
            tr("nav.history"),
            tr("nav.models"),
            tr("nav.wizard"),
        ]
        nav_row = QHBoxLayout()
        nav_row.setSpacing(2)
        for idx, label in enumerate(nav_labels):
            btn = QPushButton(label)
            btn.setCheckable(True)
            btn.setFixedHeight(48)
            btn.setCursor(Qt.PointingHandCursor)
            btn.clicked.connect(lambda _=False, i=idx: self._switch_page(i))
            self.nav_btns.append(btn)
            nav_row.addWidget(btn)
        tl.addLayout(nav_row)
        tl.addStretch(1)

        # Right status pill + global UI language switcher + guide button
        self.lbl_model_pill = QLabel(tr("env.pill_scanning"))
        self.lbl_model_pill.setFixedHeight(26)
        self.lbl_model_pill.setAlignment(Qt.AlignCenter)
        self.lbl_model_pill.setObjectName("StatusPillWarn")
        self.lbl_model_pill.setCursor(Qt.PointingHandCursor)
        self.lbl_model_pill.mousePressEvent = lambda _e: self._switch_page(4)
        QTimer.singleShot(60, self._refresh_model_pill)

        self.cmb_ui_lang = QComboBox()
        self.cmb_ui_lang.setObjectName("TopLangCombo")
        self.cmb_ui_lang.setFixedHeight(28)
        self.cmb_ui_lang.setFixedWidth(124)
        self.cmb_ui_lang.addItem(tr("top.lang_auto"), "auto")
        for code, lbl in UI_LANGUAGES:
            self.cmb_ui_lang.addItem(lbl, code)
        self._sync_ui_lang_combo()
        self.cmb_ui_lang.currentIndexChanged.connect(self._on_ui_lang_changed)

        btn_guide = QPushButton(tr("top.guide"))
        btn_guide.setObjectName("TextBtn")
        btn_guide.clicked.connect(lambda: ScoringGuideDialog(self).exec())

        tl.addWidget(self.lbl_model_pill)
        tl.addWidget(self.cmb_ui_lang)
        tl.addWidget(btn_guide)
        main_lay.addWidget(topbar)

        # ===== Main Stacked Pages (Lazy-loaded tabs 1..5 for fast startup) =====
        self.stack = QStackedWidget()
        self.tab_compare = CompareTab(self.cfg)
        self._loaded_tabs: dict[int, QWidget] = {0: self.tab_compare}
        self._pending_blind_results: list = []

        self.stack.addWidget(self.tab_compare)
        for _idx in range(1, 6):
            self.stack.addWidget(QWidget())
        main_lay.addWidget(self.stack, 1)

        # ===== Minimal Bottom Audio Audition Bar =====
        self.player_bar = AudioPlayerBar()
        if self.session.output_device_id:
            self.player_bar.set_output_device(self.session.output_device_id)
        main_lay.addWidget(self.player_bar)

        # Always wire Tab 0 (CompareTab) + player bar immediately
        self.tab_compare.play_requested.connect(lambda p, n: self.player_bar.play_file(p, n, 0.0))
        self.tab_compare.seek_play_requested.connect(self.player_bar.play_file)
        self.tab_compare.switch_sample_requested.connect(self.player_bar.switch_sample_in_place)
        self.tab_compare.loop_range_changed.connect(
            lambda rng: self.player_bar.set_loop_range(*(rng if rng else (None, None)))
        )
        self.tab_compare.open_blind_requested.connect(self._on_open_blind_from_weights)
        self.tab_compare.weights_changed.connect(self._on_session_weights_changed)
        self.player_bar.position_updated.connect(self.tab_compare.timeline_widget.set_playhead_position)
        self.player_bar.playback_state_changed.connect(self._on_player_state_for_blind)
        self.tab_compare.results_updated.connect(self._on_eval_results_for_blind_and_player)
        self.tab_compare.history_saved.connect(self._on_history_saved)

        if active_page != 0:
            self._ensure_page_loaded(active_page)
        self._switch_page(active_page)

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

    def _ensure_page_loaded(self, idx: int) -> QWidget:
        if idx in self._loaded_tabs:
            return self._loaded_tabs[idx]

        if idx == 1:
            from vc_eval.gui.tab_batch import BatchTab

            w = BatchTab(
                self.cfg,
                get_engines_fn=self.tab_compare.get_selected_engines,
                get_weights_fn=self.tab_compare.get_current_weights,
                get_language_fn=self.tab_compare.get_language,
                get_content_type_fn=self.tab_compare.get_content_type,
                get_voip_profile_fn=self.tab_compare.get_voip_profile,
                get_whisper_model_fn=self.tab_compare.get_whisper_model,
            )
            w.results_updated.connect(self._on_eval_results_for_blind_and_player)
        elif idx == 2:
            from vc_eval.gui.tab_blind import BlindCalibrationTab

            w = BlindCalibrationTab(
                self.cfg,
                get_compare_items_fn=self.tab_compare.get_loaded_vc_items,
                get_engines_fn=self.tab_compare.get_selected_engines,
                get_language_fn=self.tab_compare.get_language,
                get_content_type_fn=self.tab_compare.get_content_type,
            )
            w.play_requested.connect(lambda p, n: self.player_bar.play_file(p, n, 0.0))
            w.toggle_play_requested.connect(self.player_bar.toggle_play)
            w.weights_calibrated.connect(lambda nw: self.tab_compare.apply_external_weights(nw, source="blind"))
            if self._pending_blind_results:
                w.cache_eval_results(self._pending_blind_results)
        elif idx == 3:
            from vc_eval.gui.tab_history import HistoryTab

            w = HistoryTab()
        elif idx == 4:
            from vc_eval.gui.tab_env import EnvModelsTab

            w = EnvModelsTab(self.cfg)
            w.models_changed.connect(self._refresh_model_pill)
        elif idx == 5:
            from vc_eval.gui.tab_wizard import TestWizardTab

            w = TestWizardTab(self.cfg)
            w.play_requested.connect(lambda p, n: self.player_bar.play_file(p, n, 0.0))
            w.audio_capture_starting.connect(self.player_bar.stop)
            w.send_to_compare_requested.connect(self._on_wizard_send_to_compare)
            w.send_to_batch_requested.connect(self._on_wizard_send_to_batch)
        else:
            return self._loaded_tabs[0]

        placeholder = self.stack.widget(idx)
        self.stack.insertWidget(idx, w)
        if placeholder is not None and placeholder is not w:
            self.stack.removeWidget(placeholder)
            placeholder.deleteLater()
        self._loaded_tabs[idx] = w
        return w

    def _on_eval_results_for_blind_and_player(self, results: list) -> None:
        self._cache_player_loudness(results)
        self._pending_blind_results = list(results or [])
        if 2 in self._loaded_tabs:
            self._loaded_tabs[2].cache_eval_results(results)

    def _on_player_state_for_blind(self, path: str, playing: bool) -> None:
        if 2 in self._loaded_tabs:
            self._loaded_tabs[2].on_playback_state_changed(path, playing)

    def _on_history_saved(self) -> None:
        if 3 in self._loaded_tabs:
            self._loaded_tabs[3].refresh()

    def _on_session_weights_changed(self, weights: dict, source: str) -> None:
        self.session.active_weights = dict(weights)
        self.session.weight_source = str(source)

    def _on_open_blind_from_weights(self, auto_import: bool) -> None:
        if auto_import:
            self.tab_blind.import_from_compare_and_start()
        self._switch_page(2)

    def _on_wizard_send_to_compare(self, lang: str, source_path: str, vc_entries: list, auto_start: bool) -> None:
        self.tab_compare.load_from_wizard(lang, source_path, vc_entries, auto_start=bool(auto_start))
        self._switch_page(0)

    def _on_wizard_send_to_batch(self, lang: str, systems: list, source_dir: str, texts_csv: str, auto_start: bool) -> None:
        idx = self.tab_compare.cmb_lang.findData(lang)
        if idx >= 0:
            self.tab_compare.cmb_lang.setCurrentIndex(idx)
        self.tab_batch.load_from_wizard(systems, source_dir=source_dir, texts_csv=texts_csv)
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

    def _on_ui_lang_changed(self) -> None:
        new_pref = str(self.cmb_ui_lang.currentData() or "auto").strip().lower()
        if new_pref == self._ui_lang_pref:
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

        cur_page = self.stack.currentIndex()
        prev_results = list(self.tab_compare.results)
        prev_src = self.tab_compare.source_card.file_path
        prev_items = [p for p, _ in self.tab_compare.vc_list.get_items()]
        prev_sub = self.tab_compare.res_tabs.currentIndex()
        prev_weights = self.tab_compare.get_current_weights()
        prev_w_src = self.tab_compare.get_weight_source()
        prev_ctype = self.tab_compare.get_content_type()
        prev_speech_lang = self.tab_compare.get_language()
        prev_dev_id = self.player_bar.get_output_device_id()
        prev_blind_loaded = 2 in getattr(self, "_loaded_tabs", {})
        if prev_blind_loaded:
            prev_blind_trials = list(self.tab_blind.trials)
            prev_blind_idx = self.tab_blind.cur_idx
            prev_blind_cache = dict(self.tab_blind.eval_cache)
            prev_blind_fit = self.tab_blind.last_fit
        else:
            prev_blind_trials = []
            prev_blind_idx = 0
            prev_blind_cache = {}
            prev_blind_fit = None

        self.session.active_weights = dict(prev_weights)
        self.session.weight_source = prev_w_src
        self.session.output_device_id = prev_dev_id

        set_ui_language(new_pref)

        self.player_bar.cleanup()
        self._build_all_ui(active_page=cur_page)
        l_idx = self.tab_compare.cmb_lang.findData(prev_speech_lang)
        if l_idx >= 0:
            self.tab_compare.cmb_lang.blockSignals(True)
            self.tab_compare.cmb_lang.setCurrentIndex(l_idx)
            self.tab_compare.cmb_lang.blockSignals(False)
        c_idx = self.tab_compare.cmb_content_type.findData(prev_ctype)
        if c_idx >= 0:
            self.tab_compare.cmb_content_type.blockSignals(True)
            self.tab_compare.cmb_content_type.setCurrentIndex(c_idx)
            self.tab_compare.cmb_content_type.blockSignals(False)
            self.tab_compare._select_preset("singing" if prev_ctype == "singing" else "all")
        self.tab_compare._sync_asr_routing_ui()
        self.tab_compare.apply_external_weights(prev_weights, source=prev_w_src)
        if prev_dev_id:
            self.player_bar.set_output_device(prev_dev_id)
        if prev_blind_cache:
            self.tab_blind.eval_cache.update(prev_blind_cache)
        if prev_blind_trials:
            self.tab_blind.trials = prev_blind_trials
            self.tab_blind.cur_idx = prev_blind_idx
            self.tab_blind._refresh_trials_table(revealed=bool(prev_blind_fit))
            self.tab_blind._goto(prev_blind_idx)
        if prev_blind_fit:
            self.tab_blind.last_fit = prev_blind_fit
            self.tab_blind._finish_calibration()
        if prev_src:
            self.tab_compare.source_card.set_file(prev_src)
        if prev_items:
            self.tab_compare.vc_list.add_paths(prev_items)
        if prev_results:
            self.tab_compare.results = prev_results
            self.tab_compare.btn_copy_ai.setEnabled(True)
            self.tab_compare.btn_export.setEnabled(True)
            self.tab_compare._render_results()
            self._cache_player_loudness(prev_results)
            self.tab_compare.res_tabs.setCurrentIndex(prev_sub)

    def _switch_page(self, index: int) -> None:
        prev_idx = self.stack.currentIndex() if hasattr(self, "stack") else -1
        if prev_idx == 0 and index != 0 and hasattr(self, "player_bar"):
            if getattr(self.player_bar, "_loop_range_ms", None) is not None:
                self.player_bar.clear_loop_range()
            if hasattr(self, "tab_compare") and getattr(self.tab_compare.timeline_widget, "_loop_range", None) is not None:
                self.tab_compare.timeline_widget.clear_loop_range()
        self._ensure_page_loaded(index)
        self.stack.setCurrentIndex(index)
        for i, btn in enumerate(self.nav_btns):
            active = i == index
            btn.setChecked(active)
            if active:
                btn.setStyleSheet(
                    "QPushButton { background: transparent; color: #1A73E8; border: none; "
                    "border-bottom: 2.5px solid #1A73E8; border-radius: 0px; padding: 0 14px; font-weight: 600; }"
                )
            else:
                btn.setStyleSheet(
                    "QPushButton { background: transparent; color: #5F6368; border: none; "
                    "border-bottom: 2.5px solid transparent; border-radius: 0px; padding: 0 14px; font-weight: 500; }"
                    "QPushButton:hover { color: #202124; background: #F1F3F4; }"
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
            items = inspect_models_status()
            ready = sum(1 for x in items if x["ready"])
            total = len(items)
            key = "top.models_ready" if ready == total else "top.models_missing"
            self.lbl_model_pill.setText(tr(key, ready=ready, total=total))
            self.lbl_model_pill.setObjectName("StatusPillReady" if ready == total else "StatusPillWarn")
            self.lbl_model_pill.style().polish(self.lbl_model_pill)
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
        win = VCEvalMainWindow(cfg, initial_page=5 if open_wizard else 0)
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
        _close_splash()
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
