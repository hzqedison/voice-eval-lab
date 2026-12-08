"""Background QThread worker so heavy 8-engine GPU inference never freezes the GUI."""

from __future__ import annotations

import threading
import traceback
from typing import Dict, List, Optional

from PySide6.QtCore import QThread, Signal

from ..engine import SerialMultiEngineEvaluator


class EvalWorker(QThread):
    progress = Signal(int, str)
    stage_event = Signal(dict)
    finished_ok = Signal(list)
    failed = Signal(str)

    def __init__(
        self,
        cfg: dict,
        items: List[Dict[str, Optional[str]]],
        selected_engines: Dict[str, bool],
        include_source_baseline: bool = True,
        language: str = "zh",
        parent=None,
    ) -> None:
        super().__init__(parent)
        self.cfg = cfg
        self.items = items
        self.selected_engines = selected_engines
        self.include_source_baseline = include_source_baseline
        self.language = language
        self.cancel_event = threading.Event()

    def request_cancel(self) -> None:
        self.cancel_event.set()

    def run(self) -> None:
        try:
            evaluator = SerialMultiEngineEvaluator(
                self.cfg,
                selected_engines=self.selected_engines,
                language=self.language,
            )
            results = evaluator.evaluate_items(
                self.items,
                progress_cb=lambda pct, msg: self.progress.emit(pct, msg),
                cancel_event=self.cancel_event,
                include_source_baseline=self.include_source_baseline,
                event_cb=lambda ev: self.stage_event.emit(ev),
            )
            self.finished_ok.emit(results)
        except InterruptedError as exc:
            self.failed.emit(str(exc))
        except Exception as exc:
            tb = traceback.format_exc()
            self.failed.emit(f"{exc}\n\n{tb[-800:]}")
