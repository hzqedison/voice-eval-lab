"""Background QThread worker so heavy 8-engine GPU inference never freezes the GUI."""

from __future__ import annotations

import threading
import traceback
from typing import Dict, List, Optional

from PySide6.QtCore import QThread, Signal

from ..batch_analytics import BatchCheckpointStore, batch_item_key, compute_batch_config_sig
from ..engine import SerialMultiEngineEvaluator
from ..scoring import get_result_eval_coverage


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
                eng_errs: Dict[str, str] = {}
                for r in results:
                    cov = (r.dsp or {}).get("eval_coverage")
                    if isinstance(cov, dict) and isinstance(cov.get("failed_engines"), dict):
                        for ek, emsg in cov["failed_engines"].items():
                            eng_errs.setdefault(str(ek), str(emsg))
                ok_cnt = sum(
                    1
                    for r in results
                    if not ((r.dsp or {}).get("eval_coverage") or {}).get("has_failed_engines")
                )
                self.finished_summary.emit(
                    {"ok_count": ok_cnt, "error_count": len(eng_errs), "errors": eng_errs}
                )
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

            from pathlib import Path

            # Pre-evaluate unique paired source files ONCE (cached across runs) so every batch clip
            # gets full relative-to-source retention % + complete neural/DSP 3-bucket defect attribution.
            precomputed_src_refs = {}
            src_keys_order = []
            src_items_to_eval = []
            for it_p in pending_items:
                sp_raw = it_p.get("source_path")
                if not sp_raw:
                    continue
                sp_res = str(Path(str(sp_raw)).resolve())
                if not Path(sp_res).is_file():
                    continue
                it_ct = str(it_p.get("content_type") or "speech").strip().lower() or "speech"
                key_ct = f"{sp_res}::{it_ct}"
                if key_ct not in src_keys_order:
                    src_keys_order.append(key_ct)
                    src_items_to_eval.append(
                        {
                            "path": sp_res,
                            "name": f"原声基准 ({Path(sp_res).stem})",
                            "group": "原声基准",
                            "ref_text": it_p.get("ref_text"),
                            "hotwords": it_p.get("hotwords"),
                            "source_path": None,
                            "target_path": None,
                            "is_source": True,
                            "content_type": it_ct,
                        }
                    )
            if src_items_to_eval:
                self.progress.emit(3, f"评估 {len(src_items_to_eval)} 条配对原声基准（用于计算保持率与缺陷归因）...")
                try:
                    src_results = evaluator.evaluate_items(
                        src_items_to_eval,
                        progress_cb=lambda sp_pct, sp_msg: self.progress.emit(
                            min(12, 3 + int(sp_pct * 0.09)),
                            f"[原声基准] {sp_msg}",
                        ),
                        cancel_event=self.cancel_event,
                        include_source_baseline=False,
                        event_cb=lambda ev: self.stage_event.emit(ev),
                    )
                    for key_ct, sr_obj in zip(src_keys_order, src_results):
                        precomputed_src_refs[key_ct] = sr_obj
                        sp_only = key_ct.split("::", 1)[0]
                        precomputed_src_refs.setdefault(sp_only, sr_obj)
                except InterruptedError:
                    raise
                except Exception as exc:
                    precomputed_src_refs = {}
                    self.progress.emit(12, f"[原声基准] 预评测失败，已回退无保持率模式: {exc}")

            all_results = list(done_results)
            base_start_pct = 12 if precomputed_src_refs else 2
            pct_span = 98 - base_start_pct
            for idx_p, item in enumerate(pending_items, start=done_n + 1):
                if self.cancel_event.is_set():
                    raise InterruptedError("Evaluation cancelled by user (checkpoint saved).")
                item_label = str(item.get("name") or item.get("path") or idx_p)
                base_pct = base_start_pct + int(((idx_p - 1) / total_n) * pct_span)
                try:
                    sub_res = evaluator.evaluate_items(
                        [item],
                        progress_cb=lambda sub_p, sub_m, bp=base_pct, tn=total_n, span=pct_span, lbl=item_label, i=idx_p: self.progress.emit(
                            min(98, bp + int(sub_p / tn * (span / 100.0))),
                            f"[{i}/{tn}] {lbl} · {sub_m}",
                        ),
                        cancel_event=self.cancel_event,
                        include_source_baseline=False,
                        event_cb=lambda ev: self.stage_event.emit(ev),
                        precomputed_source_refs=precomputed_src_refs or None,
                    )
                    if sub_res:
                        res0 = sub_res[0]
                        cov0 = get_result_eval_coverage(res0, self.cfg)
                        if cov0.get("has_failed_engines") or cov0.get("evidence_status") == "engine_failed":
                            failed_map = cov0.get("failed_engines") or {}
                            if isinstance(failed_map, dict) and failed_map:
                                fail_desc = "; ".join(f"{k}: {v}" for k, v in sorted(failed_map.items()))
                            else:
                                fail_desc = str(cov0.get("evidence_status") or "engine_failed")
                            store.record_error(batch_item_key(item), f"Engine failed ({fail_desc})")
                        else:
                            store.record_ok(batch_item_key(item), res0)
                            all_results.append(res0)
                except InterruptedError:
                    raise
                except Exception as exc_item:
                    store.record_error(batch_item_key(item), str(exc_item))

            active_keys = {batch_item_key(it) for it in self.items}
            errs = {k: v for k, v in store.get_errors().items() if k in active_keys}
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
