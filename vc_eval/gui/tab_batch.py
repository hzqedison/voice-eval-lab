"""Tab 2: Batch directory benchmarking across multiple products (ours vs competitors)."""

from __future__ import annotations

import copy
import os
from datetime import datetime
from pathlib import Path
from typing import Dict, List, Optional, Tuple

import pandas as pd
from PySide6.QtCore import Qt, Signal
from PySide6.QtGui import QDragEnterEvent, QDropEvent
from PySide6.QtWidgets import (
    QFileDialog,
    QFrame,
    QHBoxLayout,
    QHeaderView,
    QLabel,
    QLineEdit,
    QMessageBox,
    QProgressBar,
    QPushButton,
    QTableWidget,
    QTableWidgetItem,
    QVBoxLayout,
    QWidget,
)

from ..engine import ROOT_DIR
from ..i18n import tr
from ..net_env import open_in_file_manager
from ..report import export_artifacts
from ..scoring import SampleEvalResult
from .widgets import AUDIO_EXTS, HoverGuideButton
from .workers import EvalWorker


class FolderDropList(QFrame):
    """Drop multiple system folders (each folder = one product/version)."""

    def __init__(self, parent=None) -> None:
        super().__init__(parent)
        self.setObjectName("DropZone")
        self.setAcceptDrops(True)

        lay = QVBoxLayout(self)
        lay.setContentsMargins(14, 12, 14, 12)
        lay.setSpacing(8)

        hdr = QHBoxLayout()
        lbl = QLabel(tr("batch.drop_hdr"))
        lbl.setObjectName("SectionTitle")
        btn_add = QPushButton(tr("batch.btn_add_dir"))
        btn_add.setObjectName("TonalBtn")
        btn_add.clicked.connect(self._browse)
        btn_clr = QPushButton(tr("batch.btn_clr"))
        btn_clr.setObjectName("MiniBtn")
        btn_clr.clicked.connect(lambda: self.table.setRowCount(0))
        self.btn_guide = HoverGuideButton("batch")
        hdr.addWidget(lbl, 1)
        hdr.addWidget(btn_add)
        hdr.addWidget(btn_clr)
        hdr.addWidget(self.btn_guide)

        self.table = QTableWidget(0, 4)
        self.table.setHorizontalHeaderLabels(tr("batch.tbl_dirs_hdrs").split("|"))
        self.table.verticalHeader().setVisible(False)
        self.table.verticalHeader().setDefaultSectionSize(34)
        self.table.horizontalHeader().setSectionResizeMode(2, QHeaderView.Stretch)
        self.table.setColumnWidth(0, 210)
        self.table.setColumnWidth(1, 80)
        self.table.setColumnWidth(3, 64)
        self.table.setMinimumHeight(140)

        lay.addLayout(hdr)
        lay.addWidget(self.table)

    def add_folder(self, folder_path: str, display_name: Optional[str] = None) -> None:
        p = Path(folder_path).resolve()
        if not p.is_dir():
            return
        for r in range(self.table.rowCount()):
            if self.table.item(r, 2).text() == str(p):
                return
        count = sum(1 for f in p.rglob("*") if f.is_file() and f.suffix.lower() in AUDIO_EXTS)
        row = self.table.rowCount()
        self.table.insertRow(row)
        self.table.setItem(row, 0, QTableWidgetItem((display_name or p.name).strip() or p.name))
        c_it = QTableWidgetItem(str(count))
        c_it.setTextAlignment(Qt.AlignCenter)
        c_it.setFlags(c_it.flags() & ~Qt.ItemIsEditable)
        self.table.setItem(row, 1, c_it)
        p_it = QTableWidgetItem(str(p))
        p_it.setFlags(p_it.flags() & ~Qt.ItemIsEditable)
        self.table.setItem(row, 2, p_it)
        btn_d = QPushButton("×")
        btn_d.setObjectName("MiniBtn")
        btn_d.clicked.connect(lambda _=False, path_str=str(p): self._remove_path(path_str))
        self.table.setCellWidget(row, 3, btn_d)

    def clear_all(self) -> None:
        self.table.setRowCount(0)

    def _remove_path(self, path_str: str) -> None:
        for r in range(self.table.rowCount()):
            if self.table.item(r, 2).text() == path_str:
                self.table.removeRow(r)
                return

    def get_systems(self) -> List[Tuple[str, str]]:
        out = []
        for r in range(self.table.rowCount()):
            name = self.table.item(r, 0).text().strip()
            path = self.table.item(r, 2).text().strip()
            if name and path:
                out.append((name, path))
        return out

    def _browse(self) -> None:
        d = QFileDialog.getExistingDirectory(self, tr("batch.dlg_pick_sys_dir"))
        if d:
            self.add_folder(d)

    def dragEnterEvent(self, event: QDragEnterEvent) -> None:
        if event.mimeData().hasUrls():
            event.acceptProposedAction()
            self.setProperty("dragActive", True)
            self.style().polish(self)

    def dragLeaveEvent(self, event) -> None:
        self.setProperty("dragActive", False)
        self.style().polish(self)

    def dropEvent(self, event: QDropEvent) -> None:
        self.setProperty("dragActive", False)
        self.style().polish(self)
        for u in event.mimeData().urls():
            p = Path(u.toLocalFile())
            if p.is_dir():
                self.add_folder(str(p))


class BatchTab(QWidget):
    results_updated = Signal(list)

    def __init__(self, cfg: dict, get_engines_fn, get_weights_fn, get_language_fn=None, parent=None, get_content_type_fn=None) -> None:
        super().__init__(parent)
        self.cfg = cfg
        self.get_engines_fn = get_engines_fn
        self.get_weights_fn = get_weights_fn
        self.get_language_fn = get_language_fn or (lambda: "zh")
        self.get_content_type_fn = get_content_type_fn or (lambda: "speech")
        self.worker: Optional[EvalWorker] = None
        self.results: List[SampleEvalResult] = []
        self._build_ui()

    def _build_ui(self) -> None:
        lay = QVBoxLayout(self)
        lay.setContentsMargins(20, 16, 20, 16)
        lay.setSpacing(12)

        self.folder_list = FolderDropList()
        self.btn_guide = self.folder_list.btn_guide
        lay.addWidget(self.folder_list)

        # Optional Source Dir & Texts TSV
        opt_card = QFrame()
        opt_card.setObjectName("Card")
        ol = QVBoxLayout(opt_card)
        ol.setContentsMargins(14, 12, 14, 12)
        ol.setSpacing(8)

        r1 = QHBoxLayout()
        lbl_src = QLabel(tr("batch.lbl_src_dir"))
        lbl_src.setMinimumWidth(88)
        self.inp_src_dir = QLineEdit()
        self.inp_src_dir.setPlaceholderText(tr("batch.ph_src_dir"))
        btn_s = QPushButton(tr("batch.btn_pick_dir"))
        btn_s.setObjectName("MiniBtn")
        btn_s.clicked.connect(self._pick_src_dir)
        r1.addWidget(lbl_src)
        r1.addWidget(self.inp_src_dir, 1)
        r1.addWidget(btn_s)

        r2 = QHBoxLayout()
        lbl_txt = QLabel(tr("batch.lbl_texts"))
        lbl_txt.setMinimumWidth(88)
        self.inp_texts = QLineEdit()
        self.inp_texts.setPlaceholderText(tr("batch.ph_texts"))
        btn_t = QPushButton(tr("batch.btn_pick_file"))
        btn_t.setObjectName("MiniBtn")
        btn_t.clicked.connect(self._pick_texts)
        self.inp_hw = QLineEdit()
        self.inp_hw.setPlaceholderText(tr("batch.ph_hw"))
        self.inp_hw.setFixedWidth(180)
        r2.addWidget(lbl_txt)
        r2.addWidget(self.inp_texts, 1)
        r2.addWidget(btn_t)
        r2.addWidget(self.inp_hw)

        ol.addLayout(r1)
        ol.addLayout(r2)
        lay.addWidget(opt_card)

        act = QHBoxLayout()
        act.setSpacing(10)
        self.btn_run = QPushButton(tr("batch.btn_run"))
        self.btn_run.setObjectName("PrimaryBtn")
        self.btn_run.setFixedHeight(38)
        self.btn_run.clicked.connect(self.start_batch)
        self.btn_cancel = QPushButton(tr("batch.btn_stop"))
        self.btn_cancel.setObjectName("DangerBtn")
        self.btn_cancel.setFixedHeight(36)
        self.btn_cancel.setEnabled(False)
        self.btn_cancel.clicked.connect(self.cancel_batch)
        self.btn_open = QPushButton(tr("batch.btn_open"))
        self.btn_open.setFixedHeight(36)
        self.btn_open.clicked.connect(self._open_dir)
        act.addWidget(self.btn_run)
        act.addWidget(self.btn_cancel)
        act.addStretch(1)
        act.addWidget(self.btn_open)
        lay.addLayout(act)

        self.progress = QProgressBar()
        self.lbl_status = QLabel(tr("batch.status_idle"))
        self.lbl_status.setObjectName("SubHint")
        lay.addWidget(self.progress)
        lay.addWidget(self.lbl_status)

        lbl_sum = QLabel(tr("batch.sec_sum"))
        lbl_sum.setObjectName("SectionTitle")
        self.tbl_sum = QTableWidget(0, 7)
        self.tbl_sum.setHorizontalHeaderLabels(tr("batch.sum_hdrs").split("|"))
        self.tbl_sum.verticalHeader().setVisible(False)
        self.tbl_sum.verticalHeader().setDefaultSectionSize(34)
        self.tbl_sum.horizontalHeader().setSectionResizeMode(QHeaderView.Stretch)
        self.tbl_sum.setAlternatingRowColors(True)

        lay.addWidget(lbl_sum)
        lay.addWidget(self.tbl_sum, 1)

    def _pick_src_dir(self) -> None:
        d = QFileDialog.getExistingDirectory(self, tr("batch.dlg_src_dir"))
        if d:
            self.inp_src_dir.setText(d)

    def _pick_texts(self) -> None:
        f, _ = QFileDialog.getOpenFileName(self, tr("batch.dlg_texts"), "", tr("batch.texts_filter"))
        if f:
            self.inp_texts.setText(f)

    def _load_text_map(self, path: str) -> Dict[str, str]:
        p = Path(path)
        if not p.is_file():
            return {}
        sep = "\t" if p.suffix.lower() == ".tsv" else ","
        df = pd.read_csv(p, sep=sep, header=None)
        m = {}
        for _, row in df.iterrows():
            if len(row) >= 2 and pd.notna(row[0]) and pd.notna(row[1]):
                k, v = str(row[0]).strip(), str(row[1]).strip()
                m[k] = v
                m[Path(k).stem] = v
        return m

    def start_batch(self) -> None:
        systems = self.folder_list.get_systems()
        if not systems:
            QMessageBox.warning(self, tr("cmp.msg_warn_title"), tr("batch.msg_need_dir"))
            return

        src_map: Dict[str, str] = {}
        sd = self.inp_src_dir.text().strip()
        if sd and Path(sd).is_dir():
            sd_root = Path(sd).resolve()
            for f in sorted(sd_root.rglob("*")):
                if f.is_file() and f.suffix.lower() in AUDIO_EXTS:
                    rel = str(f.relative_to(sd_root)).replace("\\", "/")
                    src_map[rel] = str(f.resolve())
                    src_map.setdefault(f.name, str(f.resolve()))
                    src_map.setdefault(f.stem, str(f.resolve()))

        txt_map = self._load_text_map(self.inp_texts.text().strip()) if self.inp_texts.text().strip() else {}
        hw = self.inp_hw.text().strip() or None

        items: List[Dict[str, Optional[str]]] = []
        for sys_name, folder in systems:
            f_root = Path(folder).resolve()
            for f in sorted(f_root.rglob("*")):
                if f.is_file() and f.suffix.lower() in AUDIO_EXTS:
                    rel = str(f.relative_to(f_root)).replace("\\", "/")
                    items.append(
                        {
                            "path": str(f.resolve()),
                            "name": f"{sys_name}/{rel}",
                            "group": sys_name,
                            "ref_text": txt_map.get(rel) or txt_map.get(f.name) or txt_map.get(f.stem),
                            "hotwords": hw,
                            "source_path": src_map.get(rel) or src_map.get(f.name) or src_map.get(f.stem),
                            "target_path": None,
                            "is_source": False,
                        }
                    )

        if not items:
            QMessageBox.warning(self, tr("cmp.msg_warn_title"), tr("batch.msg_no_audio"))
            return

        lang = self.get_language_fn()
        ctype = self.get_content_type_fn()
        run_cfg = copy.deepcopy(self.cfg)
        run_cfg["weights"] = self.get_weights_fn()
        run_cfg.setdefault("runtime", {})["language"] = lang
        run_cfg.setdefault("runtime", {})["content_type"] = ctype
        self.btn_run.setEnabled(False)
        self.btn_cancel.setEnabled(True)
        self.progress.setValue(2)
        self.lbl_status.setText(tr("batch.status_running", n=len(items), lang=lang))

        self.worker = EvalWorker(
            run_cfg,
            items,
            selected_engines=self.get_engines_fn(),
            include_source_baseline=False,
            language=lang,
            parent=self,
        )
        self.worker.progress.connect(lambda p, m: (self.progress.setValue(p), self.lbl_status.setText(m)))
        self.worker.finished_ok.connect(self._on_done)
        self.worker.failed.connect(self._on_err)
        self.worker.start()

    def cancel_batch(self) -> None:
        if self.worker and self.worker.isRunning():
            self.worker.request_cancel()

    def _on_done(self, results: List[SampleEvalResult]) -> None:
        self.results = results
        self.btn_run.setEnabled(True)
        self.btn_cancel.setEnabled(False)
        self.progress.setValue(100)

        run_cfg = copy.deepcopy(self.cfg)
        run_cfg["weights"] = self.get_weights_fn()
        stamp = datetime.now().strftime("%Y%m%d_%H%M%S")
        out = export_artifacts(results, run_cfg, str(ROOT_DIR / "results"), prefix=f"batch_report_{stamp}")

        df = pd.read_csv(out["csv"])
        grp = (
            df.groupby("group")
            .agg(
                count=("name", "count"),
                nat=("dim_naturalness", "mean"),
                aco=("dim_acoustic", "mean"),
                intg=("dim_intelligibility", "mean"),
                tot=("total_score", "mean"),
            )
            .sort_values("tot", ascending=False)
            .reset_index()
        )
        sum_csv = str(ROOT_DIR / "results" / f"批量竞品对标_{stamp}_产品均值汇总.csv")
        grp.to_csv(sum_csv, index=False, encoding="utf-8-sig")

        self.tbl_sum.setRowCount(len(grp))
        for i, row in grp.iterrows():
            vals = [
                tr("batch.rank_fmt", n=i + 1),
                str(row["group"]),
                str(int(row["count"])),
                f"{row['nat']:.3f}" if pd.notna(row["nat"]) else "-",
                f"{row['aco']:.3f}" if pd.notna(row["aco"]) else "-",
                f"{row['intg']:.3f}" if pd.notna(row["intg"]) else "-",
                f"{row['tot']:.4f}",
            ]
            for c, txt in enumerate(vals):
                it = QTableWidgetItem(txt)
                it.setFlags(it.flags() & ~Qt.ItemIsEditable)
                it.setTextAlignment(Qt.AlignCenter)
                self.tbl_sum.setItem(i, c, it)

        self.lbl_status.setText(tr("batch.status_done"))
        self.results_updated.emit(results)

    def _on_err(self, err: str) -> None:
        self.btn_run.setEnabled(True)
        self.btn_cancel.setEnabled(False)
        self.lbl_status.setText(tr("batch.status_aborted", msg=err.splitlines()[0]))
        if "取消" not in err and "cancel" not in err.lower():
            QMessageBox.critical(self, tr("batch.msg_err_title"), err)

    def load_from_wizard(self, systems: List[Tuple[str, str]], source_dir: str = "", texts_csv: str = "") -> None:
        """Populate systems, reference source dir & texts CSV directly from the Step-by-Step Test Wizard."""
        self.folder_list.clear_all()
        for sys_name, folder in systems:
            if Path(folder).is_dir():
                self.folder_list.add_folder(folder, display_name=sys_name)
        if source_dir and Path(source_dir).is_dir():
            self.inp_src_dir.setText(str(Path(source_dir).resolve()))
        if texts_csv and Path(texts_csv).is_file():
            self.inp_texts.setText(str(Path(texts_csv).resolve()))
        self.lbl_status.setText(tr("batch.status_from_wiz", n=len(systems)))

    def _open_dir(self) -> None:
        open_in_file_manager(ROOT_DIR / "results")
