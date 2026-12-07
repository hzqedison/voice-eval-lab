"""Tab 5: Environment self-check, China mirror toggle, and 8-engine local cache downloader."""

from __future__ import annotations

import gc
import traceback
from pathlib import Path
from typing import Optional

import torch
import yaml
from PySide6.QtCore import Qt, QThread, Signal
from PySide6.QtGui import QColor
from PySide6.QtWidgets import (
    QComboBox,
    QFrame,
    QHBoxLayout,
    QHeaderView,
    QLabel,
    QMessageBox,
    QProgressBar,
    QPushButton,
    QTableWidget,
    QTableWidgetItem,
    QVBoxLayout,
    QWidget,
)

from ..engine import ROOT_DIR, resolve_device
from ..net_env import MODELS_CACHE_DIR, configure_hf_mirror, configure_local_model_cache, get_hardware_summary, inspect_models_status


class ModelWarmupWorker(QThread):
    progress = Signal(int, str)
    done = Signal(str)

    def __init__(self, cfg: dict, mirror_mode: str, parent=None) -> None:
        super().__init__(parent)
        self.cfg = cfg
        self.mirror_mode = mirror_mode

    def run(self) -> None:
        try:
            configure_local_model_cache()
            ep = configure_hf_mirror(self.mirror_mode)
            device = resolve_device(str(self.cfg.get("runtime", {}).get("device", "auto")))
            self.progress.emit(5, f"镜像源已配置：{ep}，检查缺失权重...")
            statuses = {x["key"]: x["ready"] for x in inspect_models_status()}
            errors = []

            steps = [
                ("utmos", 20, "下载/校验 UTMOSv2 (HuggingFace)..."),
                ("audiobox", 40, "下载/校验 Meta Audiobox-Aesthetics (HuggingFace)..."),
                ("squim", 55, "下载/校验 TorchAudio SQUIM..."),
                ("asr", 75, "下载/校验 FunASR Paraformer-zh (ModelScope)..."),
                ("speaker", 90, "下载/校验 FunASR CAM++ (ModelScope)..."),
            ]
            for key, pct, msg in steps:
                if statuses.get(key):
                    self.progress.emit(pct, f"{key} 已本地就绪，跳过下载。")
                    continue
                self.progress.emit(pct, msg)
                try:
                    if key == "utmos":
                        from ..metrics_utmos import UTMOSv2Metric

                        m = UTMOSv2Metric(device="cpu")
                        del m
                    elif key == "audiobox":
                        from ..metrics_audiobox import AudioboxAestheticsMetric

                        m = AudioboxAestheticsMetric(device="cpu")
                        del m
                    elif key == "squim":
                        from ..metrics_squim import SQUIMMetric

                        m = SQUIMMetric(device="cpu")
                        del m
                    elif key == "asr":
                        from ..metrics_asr import FunASRMetric

                        m = FunASRMetric(device="cpu")
                        del m
                    elif key == "speaker":
                        from ..metrics_speaker import SpeakerCAMPP

                        m = SpeakerCAMPP(device="cpu")
                        del m
                except Exception as exc:
                    errors.append(f"{key}: {exc}")
                finally:
                    gc.collect()
                    if torch.cuda.is_available():
                        torch.cuda.empty_cache()

            self.progress.emit(100, "模型校验与下载完成！")
            if errors:
                self.done.emit("部分模型下载遇阻（可切换国内镜像重试）：\n" + "\n".join(errors))
            else:
                self.done.emit("全部 8 个开源引擎权重已本地就绪，后续可完全离线零等待评测！")
        except Exception:
            self.done.emit(f"预下载异常：\n{traceback.format_exc()[-600:]}")


class EnvModelsTab(QWidget):
    models_changed = Signal()

    def __init__(self, cfg: dict, parent=None) -> None:
        super().__init__(parent)
        self.cfg = cfg
        self.worker: Optional[ModelWarmupWorker] = None
        self._build_ui()
        self.refresh()

    def _build_ui(self) -> None:
        lay = QVBoxLayout(self)
        lay.setContentsMargins(20, 16, 20, 16)
        lay.setSpacing(14)

        # Hardware & Mirror Card
        hw_card = QFrame()
        hw_card.setObjectName("SubtleCard")
        hl = QVBoxLayout(hw_card)
        hl.setContentsMargins(16, 14, 16, 14)
        hl.setSpacing(8)

        t = QLabel("本机运行环境与镜像加速")
        t.setObjectName("SectionTitle")
        self.lbl_hw = QLabel("")
        self.lbl_hw.setStyleSheet("color: #5F6368; line-height: 1.5; background: transparent;")
        self.lbl_hw.setWordWrap(True)

        m_row = QHBoxLayout()
        m_row.addWidget(QLabel("HuggingFace 下载源策略："))
        self.cmb_mirror = QComboBox()
        self.cmb_mirror.addItem("自动检测（直连不通自动切换国内 hf-mirror.com，推荐）", "auto")
        self.cmb_mirror.addItem("强制国内镜像（https://hf-mirror.com，无梯子必选）", "mirror")
        self.cmb_mirror.addItem("官方直连（https://huggingface.co）", "official")
        cur_m = str(self.cfg.get("runtime", {}).get("hf_mirror", "auto"))
        for i in range(self.cmb_mirror.count()):
            if self.cmb_mirror.itemData(i) == cur_m:
                self.cmb_mirror.setCurrentIndex(i)
                break
        btn_apply_m = QPushButton("应用并保存镜像策略")
        btn_apply_m.setObjectName("MiniBtn")
        btn_apply_m.clicked.connect(self._save_mirror)
        m_row.addWidget(self.cmb_mirror, 1)
        m_row.addWidget(btn_apply_m)

        hl.addWidget(t)
        hl.addWidget(self.lbl_hw)
        hl.addLayout(m_row)
        lay.addWidget(hw_card)

        # Model Status Table + One-Click Pre-Download
        act = QHBoxLayout()
        lbl_m = QLabel("8 大开源引擎本地缓存（统一存于产品目录 models_cache/，不占用 C 盘）")
        lbl_m.setObjectName("SectionTitle")
        btn_open_cache = QPushButton("打开缓存目录")
        btn_open_cache.setObjectName("MiniBtn")
        btn_open_cache.clicked.connect(self._open_cache_dir)
        btn_ref = QPushButton("刷新")
        btn_ref.setObjectName("MiniBtn")
        btn_ref.clicked.connect(self.refresh)
        self.btn_dl = QPushButton("预下载缺失权重")
        self.btn_dl.setObjectName("TonalBtn")
        self.btn_dl.clicked.connect(self._start_warmup)
        act.addWidget(lbl_m, 1)
        act.addWidget(btn_open_cache)
        act.addWidget(btn_ref)
        act.addWidget(self.btn_dl)
        lay.addLayout(act)

        self.progress = QProgressBar()
        self.progress.setVisible(False)
        self.lbl_prog = QLabel("")
        self.lbl_prog.setObjectName("SubHint")
        lay.addWidget(self.progress)
        lay.addWidget(self.lbl_prog)

        self.table = QTableWidget(0, 5)
        self.table.setHorizontalHeaderLabels(["引擎名称", "来源", "本地状态", "占用体积", "缓存目录"])
        self.table.verticalHeader().setVisible(False)
        self.table.verticalHeader().setDefaultSectionSize(36)
        self.table.setAlternatingRowColors(True)
        self.table.horizontalHeader().setSectionResizeMode(4, QHeaderView.Stretch)
        for c, w in [(0, 175), (1, 240), (2, 82), (3, 88)]:
            self.table.setColumnWidth(c, w)
        lay.addWidget(self.table, 1)

    def refresh(self) -> None:
        hw = get_hardware_summary()
        gpu_txt = f"{hw['gpu']} ({hw['vram_gb']} GB)" if hw["cuda_available"] else hw["gpu"]
        self.lbl_hw.setText(
            f"系统 {hw['os']}  ·  Python {hw['python']}  ·  PyTorch {hw['torch']}  ·  "
            f"加速设备 {gpu_txt}\n统一模型目录：{hw['cache_root']}  ·  HF 源：{hw['hf_endpoint']}"
        )
        items = inspect_models_status()
        self.table.setRowCount(len(items))
        ready_cnt = 0
        for i, it in enumerate(items):
            if it["ready"]:
                ready_cnt += 1
            st_txt = "已就绪" if it["ready"] else "待下载"
            sz_txt = f"{it['size_mb']:.1f} MB" if it["size_mb"] > 0 else "-"
            for c, val in enumerate([it["name"], it["source"], st_txt, sz_txt, it["path"]]):
                cell = QTableWidgetItem(val)
                cell.setFlags(cell.flags() & ~Qt.ItemIsEditable)
                if c in (2, 3):
                    cell.setTextAlignment(Qt.AlignCenter)
                if c == 2:
                    cell.setForeground(QColor("#137333" if it["ready"] else "#B06000"))
                self.table.setItem(i, c, cell)
        self.lbl_prog.setText(f"当前就绪：{ready_cnt} / {len(items)} 个开源引擎已缓存于产品目录 models_cache/。")
        self.models_changed.emit()

    def _open_cache_dir(self) -> None:
        import os
        MODELS_CACHE_DIR.mkdir(parents=True, exist_ok=True)
        try:
            os.startfile(str(MODELS_CACHE_DIR))
        except Exception:
            pass

    def _save_mirror(self) -> None:
        mode = str(self.cmb_mirror.currentData())
        ep = configure_hf_mirror(mode)
        self.cfg.setdefault("runtime", {})["hf_mirror"] = mode
        with open(ROOT_DIR / "config.yaml", "w", encoding="utf-8") as f:
            yaml.safe_dump(self.cfg, f, allow_unicode=True, sort_keys=False)
        self.refresh()
        QMessageBox.information(self, "镜像配置已保存", f"当前 HuggingFace 下载源：{ep}")

    def _start_warmup(self) -> None:
        self.btn_dl.setEnabled(False)
        self.progress.setVisible(True)
        self.progress.setValue(3)
        mode = str(self.cmb_mirror.currentData())
        self.worker = ModelWarmupWorker(self.cfg, mode, parent=self)
        self.worker.progress.connect(lambda p, m: (self.progress.setValue(p), self.lbl_prog.setText(m)))
        self.worker.done.connect(self._on_done)
        self.worker.start()

    def _on_done(self, msg: str) -> None:
        self.btn_dl.setEnabled(True)
        self.progress.setVisible(False)
        self.refresh()
        QMessageBox.information(self, "模型管理", msg)
