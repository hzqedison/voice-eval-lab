"""Native PySide6 desktop GUI entrypoint for vc-eval 8-engine voice conversion workbench.

Includes:
  - 0.15s ultra-fast splash window while PyTorch CUDA initializes
  - Single-instance guard (prevents accidental duplicate launches on double-click)
  - Strict Windows import ordering (torch BEFORE PySide6)
  - 5-tab workstation: Single PK + Batch + Double-Blind Calibration + History Regression + Env/Models
"""

from __future__ import annotations

import os
import subprocess
import sys
import traceback
from pathlib import Path

ROOT_DIR = Path(__file__).resolve().parent
if str(ROOT_DIR) not in sys.path:
    sys.path.insert(0, str(ROOT_DIR))
os.chdir(ROOT_DIR)

SINGLE_INSTANCE_KEY = "vc_eval_desktop_single_instance_v1"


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
    if os.environ.get("QT_QPA_PLATFORM") == "offscreen" or os.environ.get("VC_EVAL_NO_SPLASH") == "1":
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
from PySide6.QtCore import Qt  # noqa: E402
from PySide6.QtNetwork import QLocalServer, QLocalSocket  # noqa: E402
from PySide6.QtWidgets import (  # noqa: E402
    QApplication,
    QDialog,
    QHBoxLayout,
    QLabel,
    QMainWindow,
    QMessageBox,
    QPushButton,
    QTabWidget,
    QTextBrowser,
    QVBoxLayout,
    QWidget,
)

from vc_eval.gui.styles import APP_QSS  # noqa: E402
from vc_eval.gui.tab_batch import BatchTab  # noqa: E402
from vc_eval.gui.tab_blind import BlindCalibrationTab  # noqa: E402
from vc_eval.gui.tab_compare import CompareTab  # noqa: E402
from vc_eval.gui.tab_env import EnvModelsTab  # noqa: E402
from vc_eval.gui.tab_history import HistoryTab  # noqa: E402
from vc_eval.gui.widgets import AudioPlayerBar  # noqa: E402
from vc_eval.net_env import configure_hf_mirror  # noqa: E402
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
    """Beginner-friendly reference modal explaining S/A/B/C grading bands and all 8 open-source metrics."""

    def __init__(self, parent=None) -> None:
        super().__init__(parent)
        self.setWindowTitle("Voice Eval Lab — 指标与分档说明")
        self.resize(680, 520)
        lay = QVBoxLayout(self)
        lay.setContentsMargins(14, 14, 14, 14)

        grade_rows = "".join(
            f"<tr><td><span style='background:{bg};color:{fg};padding:2px 8px;border-radius:4px;font-weight:700;'>{g} 级</span></td>"
            f"<td><b>≥ {th:.2f}</b></td><td>{desc}</td></tr>"
            for g, th, desc, fg, bg in GRADE_BANDS
        )
        tip_rows = "".join(f"<li><b>{k}</b>：{v}</li>" for k, v in METRIC_TOOLTIPS.items())

        html = f"""
        <h2 style="color:#0F172A;margin-top:0;">一、综合技术分档标准（满分 5.0）</h2>
        <table border="1" cellspacing="0" cellpadding="6" style="border-collapse:collapse;border-color:#CBD5E1;width:100%;">
          <tr style="background:#F1F5F9;"><th>评级</th><th>分数线</th><th>业务含义参考</th></tr>
          {grade_rows}
        </table>
        <p style="color:#475569;margin-top:8px;">
          <b>原声去特征参考线（仅模式一）：</b>原声声纹相似度 <code>&lt; 0.25</code> 表示彻底剥离原声；<code>0.25 ~ 0.50</code> 较彻底；<code>&gt; 0.55</code> 存在漏原声风险。<br>
          <b>研发调优建议：</b>结合【秒级波动排障】点击低谷跳秒试听，并用【复制完整日志给 AI 排障】将完整结构化数据直接发给 AI 助手定位问题模块。
        </p>
        <h2 style="color:#0F172A;">二、全部维度与 8 大开源项目大白话解释</h2>
        <ul>{tip_rows}</ul>
        """
        browser = QTextBrowser()
        browser.setHtml(html)
        btn_ok = QPushButton("我知道了")
        btn_ok.setObjectName("PrimaryBtn")
        btn_ok.clicked.connect(self.accept)
        lay.addWidget(browser, 1)
        lay.addWidget(btn_ok, alignment=Qt.AlignRight)


class VCEvalMainWindow(QMainWindow):
    def __init__(self, cfg: dict) -> None:
        super().__init__()
        self.cfg = cfg
        self.setWindowTitle("Voice Eval Lab — 多引擎语音客观标准化评测工作台 (100% 确定性)")
        self.resize(1380, 880)
        self.setMinimumSize(1140, 720)

        central = QWidget()
        self.setCentralWidget(central)
        main_lay = QVBoxLayout(central)
        main_lay.setContentsMargins(12, 10, 12, 10)
        main_lay.setSpacing(8)

        # Header banner + beginner guide button
        hdr_row = QHBoxLayout()
        hdr = QLabel(
            "Voice Eval Lab 语音客观评测工作台  ·  8 引擎零漂移对比 + 秒级研发排障 + AI 诊断日志"
        )
        hdr.setStyleSheet("font-size: 14px; font-weight: 700; color: #0F172A; padding: 2px 4px;")
        btn_guide = QPushButton("指标与分档说明")
        btn_guide.setObjectName("MiniBtn")
        btn_guide.clicked.connect(lambda: ScoringGuideDialog(self).exec())
        hdr_row.addWidget(hdr, 1)
        hdr_row.addWidget(btn_guide)
        main_lay.addLayout(hdr_row)

        # 5-Tab Workstation
        self.tabs = QTabWidget()
        self.tab_compare = CompareTab(self.cfg)
        self.tab_batch = BatchTab(
            self.cfg,
            get_engines_fn=self.tab_compare.get_selected_engines,
            get_weights_fn=self.tab_compare.get_current_weights,
        )
        self.tab_blind = BlindCalibrationTab(
            self.cfg,
            get_compare_items_fn=self.tab_compare.get_loaded_vc_items,
            get_engines_fn=self.tab_compare.get_selected_engines,
        )
        self.tab_history = HistoryTab()
        self.tab_env = EnvModelsTab(self.cfg)

        self.tabs.addTab(self.tab_compare, "单组声音对比 PK（拖拽即测）")
        self.tabs.addTab(self.tab_batch, "批量目录竞品对标")
        self.tabs.addTab(self.tab_blind, "人工双盲盲听与权重校准")
        self.tabs.addTab(self.tab_history, "历史记录与版本对比")
        self.tabs.addTab(self.tab_env, "环境与模型管理")
        main_lay.addWidget(self.tabs, 1)

        self.player_bar = AudioPlayerBar()
        main_lay.addWidget(self.player_bar)

        # Cross-tab signal wiring
        self.tab_compare.play_requested.connect(lambda p, n: self.player_bar.play_file(p, n, 0.0))
        self.tab_compare.seek_play_requested.connect(self.player_bar.play_file)
        self.tab_blind.play_requested.connect(lambda p, n: self.player_bar.play_file(p, n, 0.0))
        self.tab_compare.results_updated.connect(self.tab_blind.cache_eval_results)
        self.tab_compare.history_saved.connect(self.tab_history.refresh)
        self.tab_batch.results_updated.connect(self.tab_blind.cache_eval_results)
        self.tab_blind.weights_calibrated.connect(self.tab_compare.apply_external_weights)

    def bring_to_front(self) -> None:
        self.setWindowState((self.windowState() & ~Qt.WindowMinimized) | Qt.WindowActive)
        self.show()
        self.raise_()
        self.activateWindow()


def _try_activate_existing_instance() -> bool:
    if os.environ.get("VC_EVAL_ALLOW_MULTI") == "1" or os.environ.get("QT_QPA_PLATFORM") == "offscreen":
        return False
    sock = QLocalSocket()
    sock.connectToServer(SINGLE_INSTANCE_KEY)
    if sock.waitForConnected(250):
        sock.write(b"ACTIVATE")
        sock.waitForBytesWritten(250)
        sock.disconnectFromServer()
        return True
    return False


def main() -> None:
    QApplication.setHighDpiScaleFactorRoundingPolicy(Qt.HighDpiScaleFactorRoundingPolicy.PassThrough)
    app = QApplication(sys.argv)
    app.setStyleSheet(APP_QSS)

    if _try_activate_existing_instance():
        _close_splash()
        sys.exit(0)

    server = QLocalServer()
    QLocalServer.removeServer(SINGLE_INSTANCE_KEY)
    server.listen(SINGLE_INSTANCE_KEY)

    try:
        cfg_path = ROOT_DIR / "config.yaml"
        with open(cfg_path, "r", encoding="utf-8") as f:
            cfg = yaml.safe_load(f)
        configure_hf_mirror(str(cfg.get("runtime", {}).get("hf_mirror", "auto")))
        win = VCEvalMainWindow(cfg)

        def _on_new_conn() -> None:
            conn = server.nextPendingConnection()
            if conn:
                conn.waitForReadyRead(200)
                conn.close()
                win.bring_to_front()

        server.newConnection.connect(_on_new_conn)
        _close_splash()
        win.bring_to_front()
        sys.exit(app.exec())
    except Exception:
        _close_splash()
        err = traceback.format_exc()
        try:
            with open(_LOG_PATH, "a", encoding="utf-8") as lf:
                lf.write(err + "\n")
        except Exception:
            pass
        QMessageBox.critical(None, "VC-Eval 启动失败", f"启动遇到错误（日志已保存至 {_LOG_PATH}）：\n\n{err[-1000:]}")
        sys.exit(1)


if __name__ == "__main__":
    main()
