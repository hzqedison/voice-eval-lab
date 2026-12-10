"""Background QThread worker so heavy 8-engine GPU inference never freezes the GUI."""

from __future__ import annotations

import threading
import traceback
from typing import Dict, List, Optional

from PySide6.QtCore import QThread, Signal

from ..batch_analytics import BatchCheckpointStore, batch_item_key, compute_batch_config_sig
from ..engine import SerialMultiEngineEvaluator


class EvalWorker(QThread):
    progress = Signal(int, str)
    stage_event = Signal(dict)
    finished_ok = Signal(list)
    finished_summary = Signal(dict)
    failed = Signal(str)

    def __init__(
        self,
        cfg: dict,
        items: List[Dict[str, Optional[str]]],
        selected_engines: Dict[str, bool],
        include_source_baseline: bool = True,
        language: str = "zh",
        parent=None,
        checkpoint_path: Optional[str] = None,
        resume: bool = False,
        retry_failed: bool = True,
    ) -> None:
        super().__init__(parent)
        self.cfg = cfg
        self.items = items
        self.selected_engines = selected_engines
        self.include_source_baseline = include_source_baseline
        self.language = language
        self.checkpoint_path = checkpoint_path
        self.resume = bool(resume)
        self.retry_failed = bool(retry_failed)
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
            if not self.checkpoint_path:
                results = evaluator.evaluate_items(
                    self.items,
                    progress_cb=lambda pct, msg: self.progress.emit(pct, msg),
                    cancel_event=self.cancel_event,
                    include_source_baseline=self.include_source_baseline,
                    event_cb=lambda ev: self.stage_event.emit(ev),
                )
                self.finished_summary.emit({"ok_count": len(results), "error_count": 0, "errors": {}})
                self.finished_ok.emit(results)
                return

            sig = compute_batch_config_sig(self.cfg, self.selected_engines)
            store = BatchCheckpointStore(self.checkpoint_path, config_sig=sig)
            if not self.resume:
                store.clear()

            done_results, pending_items = store.split_pending(self.items, retry_failed=self.retry_failed)
            total_n = max(1, len(self.items))
            done_n = len(done_results)
            if done_n and pending_items:
                self.progress.emit(int(done_n * 100 / total_n), f"Resumed checkpoint ({done_n}/{total_n})...")

            all_results = list(done_results)
            for idx_p, item in enumerate(pending_items, start=done_n + 1):
                if self.cancel_event.is_set():
                    raise InterruptedError("Evaluation cancelled by user (checkpoint saved).")
                item_label = str(item.get("name") or item.get("path") or idx_p)
                base_pct = int(((idx_p - 1) / total_n) * 95) + 2
                try:
                    sub_res = evaluator.evaluate_items(
                        [item],
                        progress_cb=lambda sub_p, sub_m, bp=base_pct, tn=total_n, lbl=item_label, i=idx_p: self.progress.emit(
                            min(98, bp + int(sub_p / tn * 0.95)),
                            f"[{i}/{tn}] {lbl} · {sub_m}",
                        ),
                        cancel_event=self.cancel_event,
                        include_source_baseline=False,
                        event_cb=lambda ev: self.stage_event.emit(ev),
                    )
                    if sub_res:
                        store.record_ok(batch_item_key(item), sub_res[0])
                        all_results.append(sub_res[0])
                except InterruptedError:
                    raise
                except Exception as exc_item:
                    store.record_error(batch_item_key(item), str(exc_item))

            errs = store.get_errors()
            if not errs and len(all_results) >= len(self.items):
                store.clear()
            self.finished_summary.emit(
                {"ok_count": len(all_results), "error_count": len(errs), "errors": errs}
            )
            self.finished_ok.emit(all_results)
        except InterruptedError as exc:
            self.failed.emit(str(exc))
        except Exception as exc:
            tb = traceback.format_exc()
            self.failed.emit(f"{exc}\n\n{tb[-800:]}")
