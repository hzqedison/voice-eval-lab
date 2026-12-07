"""Tab 5: Environment self-check, local models_cache/ management, and upstream version update center."""

from __future__ import annotations

import gc
import os
import traceback
from typing import Any, Dict, List, Optional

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

from ..engine import ROOT_DIR
from ..model_updater import (
    check_all_updates,
    get_local_model_manifest,
    pull_repo_update,
    sync_engine_update,
)
from ..net_env import (
    MODELS_CACHE_DIR,
    configure_hf_mirror,
    configure_local_model_cache,
    get_hardware_summary,
    inspect_models_status,
    open_in_file_manager,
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
            configure_local_model_cache()
            configure_hf_mirror(self.mirror_mode)
            data = check_all_updates(progress_cb=lambda p, m: self.progress.emit(p, m))
            self.finished_data.emit(data)
        except Exception:
            self.failed.emit(traceback.format_exc()[-600:])


class ModelSyncWorker(QThread):
    progress = Signal(int, str)
    done = Signal(str)

    def __init__(self, mirror_mode: str, target_keys: List[str], parent=None) -> None:
        super().__init__(parent)
        self.mirror_mode = mirror_mode
        self.target_keys = target_keys

    def run(self) -> None:
        try:
            configure_local_model_cache()
            ep = configure_hf_mirror(self.mirror_mode)
            if not self.target_keys:
                self.progress.emit(100, "全部模型均已本地就绪且为最新，无需重复下载。")
                self.done.emit("全部 8 个引擎均已本地就绪且为最新版本！")
                return

            self.progress.emit(5, f"下载源：{ep}，准备同步 {len(self.target_keys)} 个引擎...")
            ok_msgs: List[str] = []
            errors: List[str] = []

            for idx, key in enumerate(self.target_keys):
                pct = 10 + int((idx / len(self.target_keys)) * 85)
                self.progress.emit(pct, f"[{idx + 1}/{len(self.target_keys)}] 正在同步 {key} 到 models_cache/...")
                try:
                    msg = sync_engine_update(key)
                    ok_msgs.append(msg)
                except Exception as exc:
                    errors.append(f"{key}: {exc}")
                finally:
                    gc.collect()
                    if torch.cuda.is_available():
                        torch.cuda.empty_cache()

            self.progress.emit(100, "模型同步完成。")
            summary = "\n".join(ok_msgs)
            if errors:
                self.done.emit(f"已完成部分同步：\n{summary}\n\n以下引擎遇阻（可切换国内镜像重试）：\n" + "\n".join(errors))
            else:
                self.done.emit(f"同步完成！所有权重已存入产品目录 models_cache/：\n\n{summary}")
        except Exception:
            self.done.emit(f"同步异常：\n{traceback.format_exc()[-600:]}")


class EnvModelsTab(QWidget):
    models_changed = Signal()

    def __init__(self, cfg: dict, parent=None) -> None:
        super().__init__(parent)
        self.cfg = cfg
        self.sync_worker: Optional[ModelSyncWorker] = None
        self.check_worker: Optional[CheckUpdatesWorker] = None
        self._last_check: Optional[Dict[str, Any]] = None
        self._build_ui()
        self.refresh()

    def _build_ui(self) -> None:
        lay = QVBoxLayout(self)
        lay.setContentsMargins(20, 16, 20, 16)
        lay.setSpacing(14)

        # Top Environment, Mirror & Repo Update Card
        hw_card = QFrame()
        hw_card.setObjectName("SubtleCard")
        hl = QVBoxLayout(hw_card)
        hl.setContentsMargins(16, 14, 16, 14)
        hl.setSpacing(8)

        top_hdr = QHBoxLayout()
        t = QLabel("本机运行环境、镜像源与版本控制")
        t.setObjectName("SectionTitle")
        self.lbl_repo = QLabel("仓库代码与新引擎：默认版本锁定（点击下方【检查全部更新】联机比对）")
        self.lbl_repo.setObjectName("SubHint")
        self.btn_pull_repo = QPushButton("拉取最新代码与新引擎")
        self.btn_pull_repo.setObjectName("TonalBtn")
        self.btn_pull_repo.setVisible(False)
        self.btn_pull_repo.clicked.connect(self._pull_repo)
        top_hdr.addWidget(t)
        top_hdr.addStretch(1)
        top_hdr.addWidget(self.lbl_repo)
        top_hdr.addWidget(self.btn_pull_repo)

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
        btn_apply_m = QPushButton("应用并保存")
        btn_apply_m.setObjectName("MiniBtn")
        btn_apply_m.clicked.connect(self._save_mirror)
        m_row.addWidget(self.cmb_mirror, 1)
        m_row.addWidget(btn_apply_m)

        hl.addLayout(top_hdr)
        hl.addWidget(self.lbl_hw)
        hl.addLayout(m_row)
        lay.addWidget(hw_card)

        # Model Status Table Toolbar
        act = QHBoxLayout()
        act.setSpacing(8)
        lbl_m = QLabel("已注册开源引擎本地缓存与版本状态（默认锁版本保复现，支持手动检更与多语种切换）")
        lbl_m.setObjectName("SectionTitle")

        btn_open_cache = QPushButton("打开缓存目录")
        btn_open_cache.setObjectName("MiniBtn")
        btn_open_cache.clicked.connect(self._open_cache_dir)

        btn_ref = QPushButton("刷新")
        btn_ref.setObjectName("MiniBtn")
        btn_ref.clicked.connect(self.refresh)

        self.btn_check = QPushButton("检查全部更新")
        self.btn_check.setObjectName("TonalBtn")
        self.btn_check.clicked.connect(self._start_check_updates)

        self.btn_sync = QPushButton("补齐 / 同步最新模型")
        self.btn_sync.setObjectName("PrimaryBtn")
        self.btn_sync.setFixedHeight(34)
        self.btn_sync.clicked.connect(self._start_sync)

        act.addWidget(lbl_m, 1)
        act.addWidget(btn_open_cache)
        act.addWidget(btn_ref)
        act.addWidget(self.btn_check)
        act.addWidget(self.btn_sync)
        lay.addLayout(act)

        self.progress = QProgressBar()
        self.progress.setVisible(False)
        self.lbl_prog = QLabel("")
        self.lbl_prog.setObjectName("SubHint")
        lay.addWidget(self.progress)
        lay.addWidget(self.lbl_prog)

        self.table = QTableWidget(0, 8)
        self.table.setHorizontalHeaderLabels(
            ["引擎名称", "适用语种", "来源", "本地状态", "本地版本", "远端更新状态", "占用体积", "缓存目录"]
        )
        self.table.verticalHeader().setVisible(False)
        self.table.verticalHeader().setDefaultSectionSize(36)
        self.table.setAlternatingRowColors(True)
        self.table.horizontalHeader().setSectionResizeMode(7, QHeaderView.Stretch)
        for c, w in [(0, 148), (1, 124), (2, 168), (3, 64), (4, 122), (5, 142), (6, 94)]:
            self.table.setColumnWidth(c, w)
        lay.addWidget(self.table, 1)

    def refresh(self) -> None:
        hw = get_hardware_summary()
        self.lbl_hw.setText(
            f"系统 {hw['os']}  ·  Python {hw['python']}  ·  PyTorch {hw['torch']}  ·  "
            f"加速设备 {hw['accel_label']}\n统一模型目录：{hw['cache_root']}  ·  HF 源：{hw['hf_endpoint']}"
        )

        items = inspect_models_status()
        manifest = get_local_model_manifest()
        checked_eng = (self._last_check or {}).get("engines", {})

        self.table.setRowCount(len(items))
        ready_cnt = 0
        updatable_cnt = 0

        for i, it in enumerate(items):
            key = it["key"]
            if it["ready"]:
                ready_cnt += 1
            st_txt = "已就绪" if it["ready"] else "待下载"
            loc_ver = manifest.get(key, {}).get("local_version", "-")
            lang_badge = it.get("language_badge", "全球通用")

            chk = checked_eng.get(key)
            if chk:
                upd_txt = chk.get("status_text", "-")
                upd_st = chk.get("status", "unknown")
                if chk.get("update_available"):
                    updatable_cnt += 1
            else:
                upd_txt = "未检查（已锁定本地）" if it["ready"] else "待下载"
                upd_st = "idle"

            sz_txt = f"{it['size_mb']:.1f} MB" if it["size_mb"] > 0 else "-"
            vals = [it["name"], lang_badge, it["source"], st_txt, loc_ver, upd_txt, sz_txt, it["path"]]
            for c, val in enumerate(vals):
                cell = QTableWidgetItem(val)
                cell.setFlags(cell.flags() & ~Qt.ItemIsEditable)
                if c in (1, 3, 4, 5, 6):
                    cell.setTextAlignment(Qt.AlignCenter)
                if c == 1:
                    cell.setForeground(QColor("#B06000" if "仅中文" in lang_badge else "#1A73E8"))
                elif c == 3:
                    cell.setForeground(QColor("#137333" if it["ready"] else "#B06000"))
                elif c == 5:
                    if upd_st == "up_to_date":
                        cell.setForeground(QColor("#137333"))
                    elif upd_st in ("update_available", "not_installed"):
                        cell.setForeground(QColor("#B06000"))
                    else:
                        cell.setForeground(QColor("#5F6368"))
                self.table.setItem(i, c, cell)

        extra = ""
        if self._last_check:
            extra = f" · 上次检更：{self._last_check.get('checked_at', '')}"
            if updatable_cnt:
                extra += f" · 发现 {updatable_cnt} 个模型可更新"
        self.lbl_prog.setText(
            f"当前就绪：{ready_cnt} / {len(items)} 个开源引擎已缓存于 models_cache/{extra}"
        )
        self.models_changed.emit()

    def _open_cache_dir(self) -> None:
        open_in_file_manager(MODELS_CACHE_DIR)

    def _save_mirror(self) -> None:
        mode = str(self.cmb_mirror.currentData())
        ep = configure_hf_mirror(mode)
        self.cfg.setdefault("runtime", {})["hf_mirror"] = mode
        with open(ROOT_DIR / "config.yaml", "w", encoding="utf-8") as f:
            yaml.safe_dump(self.cfg, f, allow_unicode=True, sort_keys=False)
        self.refresh()
        QMessageBox.information(self, "镜像配置已保存", f"当前 HuggingFace 下载源：{ep}")

    def _start_check_updates(self) -> None:
        self.btn_check.setEnabled(False)
        self.btn_sync.setEnabled(False)
        self.progress.setVisible(True)
        self.progress.setValue(4)
        mode = str(self.cmb_mirror.currentData())
        self.check_worker = CheckUpdatesWorker(mode, parent=self)
        self.check_worker.progress.connect(lambda p, m: (self.progress.setValue(p), self.lbl_prog.setText(m)))
        self.check_worker.finished_data.connect(self._on_check_done)
        self.check_worker.failed.connect(self._on_check_err)
        self.check_worker.start()

    def _on_check_done(self, data: Dict[str, Any]) -> None:
        self._last_check = data
        self.btn_check.setEnabled(True)
        self.btn_sync.setEnabled(True)
        self.progress.setVisible(False)

        repo = data.get("repo", {})
        self.lbl_repo.setText(f"仓库代码与新引擎：{repo.get('message', '-')}")
        if repo.get("can_pull"):
            self.lbl_repo.setStyleSheet("color: #B06000; font-weight: 600; background: transparent;")
            self.btn_pull_repo.setVisible(True)
        else:
            color = "#137333" if repo.get("status") == "up_to_date" else "#5F6368"
            self.lbl_repo.setStyleSheet(f"color: {color}; font-weight: 500; background: transparent;")
            self.btn_pull_repo.setVisible(False)

        self.refresh()

    def _on_check_err(self, err: str) -> None:
        self.btn_check.setEnabled(True)
        self.btn_sync.setEnabled(True)
        self.progress.setVisible(False)
        QMessageBox.warning(self, "检查更新遇阻", f"无法完成远端版本检查（离线时不影响本地评测）：\n\n{err}")

    def _pull_repo(self) -> None:
        if (
            QMessageBox.question(
                self,
                "拉取仓库最新更新",
                "即将从 GitHub origin/main 拉取最新代码与新增引擎配置（模型权重仍保留在本地 models_cache/）。确认继续？",
            )
            != QMessageBox.Yes
        ):
            return
        res = pull_repo_update()
        if res["ok"]:
            QMessageBox.information(self, "代码更新完成", res["message"])
            self._start_check_updates()
        else:
            QMessageBox.warning(self, "代码更新未完成", res["message"])

    def _start_sync(self) -> None:
        items = inspect_models_status()
        missing = [x["key"] for x in items if not x["ready"]]
        updatable = [
            k
            for k, v in ((self._last_check or {}).get("engines", {})).items()
            if v.get("update_available")
        ]
        targets = list(dict.fromkeys(missing + updatable))

        if not targets:
            ans = QMessageBox.information(
                self,
                "模型状态提示",
                "当前 8 个引擎均已本地就绪，且未检测到待更新项。\n如需确认上游是否有新版本，请先点击【检查全部更新】。",
            )
            return

        if updatable and (
            QMessageBox.question(
                self,
                "确认更新评测模型权重",
                f"即将同步 {len(targets)} 个引擎权重到 models_cache/（含 {len(updatable)} 个版本升级）。\n"
                "提示：升级评测模型后，新旧历史分数会有轻微口径变化（系统会自动在日志中记录版本指纹）。是否继续？",
            )
            != QMessageBox.Yes
        ):
            return

        self.btn_sync.setEnabled(False)
        self.btn_check.setEnabled(False)
        self.progress.setVisible(True)
        self.progress.setValue(3)
        mode = str(self.cmb_mirror.currentData())
        self.sync_worker = ModelSyncWorker(mode, targets, parent=self)
        self.sync_worker.progress.connect(lambda p, m: (self.progress.setValue(p), self.lbl_prog.setText(m)))
        self.sync_worker.done.connect(self._on_sync_done)
        self.sync_worker.start()

    def _on_sync_done(self, msg: str) -> None:
        self.btn_sync.setEnabled(True)
        self.btn_check.setEnabled(True)
        self.progress.setVisible(False)
        self._last_check = None
        self.refresh()
        QMessageBox.information(self, "模型同步结果", msg)
