"""Tab 3: Double-blind human A/B auditioning + automatic objective-model alignment & weight calibration."""

from __future__ import annotations

import copy
import itertools
import random
from pathlib import Path
from typing import Dict, List, Optional, Tuple

import yaml
from PySide6.QtCore import Qt, Signal
from PySide6.QtWidgets import (
    QFileDialog,
    QFrame,
    QHBoxLayout,
    QHeaderView,
    QLabel,
    QMessageBox,
    QProgressBar,
    QPushButton,
    QTableWidget,
    QTableWidgetItem,
    QTextBrowser,
    QVBoxLayout,
    QWidget,
)

from calibrate import fit_weights_from_votes
from ..engine import ROOT_DIR
from ..human_aligner import suggest_active_blind_pairs
from ..i18n import tr
from ..scoring import SampleEvalResult
from .widgets import AUDIO_EXTS, HoverGuideButton
from .workers import EvalWorker


def build_blind_before_after_rows(
    eval_cache: Dict[str, dict],
    voted_trials: List[dict],
    old_w: Dict[str, float],
    new_w: Dict[str, float],
) -> List[dict]:
    """Preview sample composite scores and rank changes before vs after applying calibrated weights."""
    dims = ("naturalness", "acoustic", "intelligibility", "stability")

    def _weighted_total(rec: dict, weights: Dict[str, float]) -> float:
        parts = []
        for d in dims:
            v = rec.get(f"dim_{d}")
            w = float(weights.get(d, 0.0) or 0.0)
            if v is not None and w > 0:
                parts.append((w, float(v)))
        if not parts:
            return float(rec.get("total_score") or 0.0)
        wsum = sum(w for w, _ in parts)
        return round(sum(w * v for w, v in parts) / max(1e-8, wsum), 3)

    seen_paths: Dict[str, str] = {}
    for t in voted_trials:
        for pk, nk in (("left_path", "left_name"), ("right_path", "right_name")):
            rp = str(Path(t[pk]).resolve())
            if rp not in seen_paths:
                seen_paths[rp] = str(t[nk])

    rows: List[dict] = []
    for rp, disp_name in seen_paths.items():
        rec = eval_cache.get(rp)
        if rec is None:
            continue
        b_sc = _weighted_total(rec, old_w)
        a_sc = _weighted_total(rec, new_w)
        rows.append({
            "path": rp,
            "name": str(rec.get("name") or disp_name),
            "before_score": b_sc,
            "after_score": a_sc,
            "delta": round(a_sc - b_sc, 3),
        })
    if not rows:
        return []

    by_before = sorted(rows, key=lambda x: (-x["before_score"], x["name"]))
    for rank_i, item in enumerate(by_before, start=1):
        item["before_rank"] = rank_i
    by_after = sorted(rows, key=lambda x: (-x["after_score"], x["name"]))
    for rank_i, item in enumerate(by_after, start=1):
        item["after_rank"] = rank_i
        item["rank_shift"] = item["before_rank"] - item["after_rank"]
    return by_after


class BlindCalibrationTab(QWidget):
    play_requested = Signal(str, str)
    toggle_play_requested = Signal()
    weights_calibrated = Signal(dict)

    def __init__(self, cfg: dict, get_compare_items_fn, get_engines_fn, get_language_fn=None, parent=None, get_content_type_fn=None) -> None:
        super().__init__(parent)
        self.cfg = cfg
        self.get_compare_items_fn = get_compare_items_fn
        self.get_engines_fn = get_engines_fn
        self.get_language_fn = get_language_fn or (lambda: "zh")
        self.get_content_type_fn = get_content_type_fn or (lambda: "speech")

        # Each trial: {left_path, left_name, right_path, right_name, vote: None|'A'|'B'|'TIE'}
        self.trials: List[dict] = []
        self.cur_idx: int = 0
        self.eval_cache: Dict[str, dict] = {}
        self.last_fit: Optional[dict] = None
        self.worker: Optional[EvalWorker] = None
        self._active_playing_path: str = ""

        self._build_ui()

    def cache_eval_results(self, results: List[SampleEvalResult]) -> None:
        """Reuse already-computed objective results from Tab 1 / Tab 2 to avoid duplicate GPU runs."""
        for r in results:
            rec = {
                "name": r.name,
                "path": r.path,
                "total_score": r.total_score,
            }
            for k, v in r.dim_scores.items():
                rec[f"dim_{k}"] = v
            for k, v in r.engine_scores.items():
                rec[f"eng_{k}"] = v
            self.eval_cache[str(Path(r.path).resolve())] = rec

    def _build_ui(self) -> None:
        lay = QVBoxLayout(self)
        lay.setContentsMargins(20, 16, 20, 16)
        lay.setSpacing(12)

        # Top Source Import Bar
        top = QFrame()
        top.setObjectName("Card")
        tl = QHBoxLayout(top)
        tl.setContentsMargins(14, 10, 14, 10)
        tl.setSpacing(10)

        lbl = QLabel(tr("blind.import_lbl"))
        lbl.setObjectName("SectionTitle")
        btn_from_cmp = QPushButton(tr("blind.btn_from_cmp"))
        btn_from_cmp.setObjectName("TonalBtn")
        btn_from_cmp.clicked.connect(self._load_from_compare)
        btn_from_dirs = QPushButton(tr("blind.btn_from_dirs"))
        btn_from_dirs.clicked.connect(self._load_from_two_dirs)
        self.btn_active_pick = QPushButton(tr("blind.btn_active_pick"))
        self.btn_active_pick.setObjectName("MiniBtn")
        self.btn_active_pick.clicked.connect(self._load_active_disputed_pairs)
        self.btn_guide = HoverGuideButton("blind")
        tl.addWidget(lbl)
        tl.addWidget(btn_from_cmp)
        tl.addWidget(btn_from_dirs)
        tl.addWidget(self.btn_active_pick)
        tl.addStretch(1)
        tl.addWidget(self.btn_guide)
        lay.addWidget(top)

        # Middle Blind Audition Card
        aud = QFrame()
        aud.setObjectName("SubtleCard")
        al = QVBoxLayout(aud)
        al.setContentsMargins(18, 16, 18, 16)
        al.setSpacing(12)

        nav = QHBoxLayout()
        self.lbl_q = QLabel(tr("blind.empty_q"))
        self.lbl_q.setObjectName("KpiTitle")
        self.btn_prev = QPushButton(tr("blind.btn_prev"))
        self.btn_prev.setEnabled(False)
        self.btn_prev.clicked.connect(lambda: self._goto(self.cur_idx - 1))
        self.btn_next = QPushButton(tr("blind.btn_next"))
        self.btn_next.setEnabled(False)
        self.btn_next.clicked.connect(lambda: self._goto(self.cur_idx + 1))
        nav.addWidget(self.lbl_q, 1)
        nav.addWidget(self.btn_prev)
        nav.addWidget(self.btn_next)
        al.addLayout(nav)

        play_row = QHBoxLayout()
        play_row.setSpacing(12)
        self.btn_play_a = QPushButton(tr("blind.btn_play_a"))
        self.btn_play_a.setObjectName("TonalBtn")
        self.btn_play_a.setFixedHeight(42)
        self.btn_play_a.setEnabled(False)
        self.btn_play_a.clicked.connect(lambda: self.play_or_toggle_side("left"))

        self.btn_play_b = QPushButton(tr("blind.btn_play_b"))
        self.btn_play_b.setObjectName("TonalBtn")
        self.btn_play_b.setFixedHeight(42)
        self.btn_play_b.setEnabled(False)
        self.btn_play_b.clicked.connect(lambda: self.play_or_toggle_side("right"))

        play_row.addWidget(self.btn_play_a)
        play_row.addWidget(self.btn_play_b)
        al.addLayout(play_row)

        vote_row = QHBoxLayout()
        vote_row.setSpacing(12)
        self.btn_vote_a = QPushButton(tr("blind.vote_a"))
        self.btn_vote_a.setObjectName("PrimaryBtn")
        self.btn_vote_a.setFixedHeight(40)
        self.btn_vote_a.setEnabled(False)
        self.btn_vote_a.clicked.connect(lambda: self._vote("A"))

        self.btn_vote_tie = QPushButton(tr("blind.vote_tie"))
        self.btn_vote_tie.setFixedHeight(40)
        self.btn_vote_tie.setEnabled(False)
        self.btn_vote_tie.clicked.connect(lambda: self._vote("TIE"))

        self.btn_vote_b = QPushButton(tr("blind.vote_b"))
        self.btn_vote_b.setObjectName("PrimaryBtn")
        self.btn_vote_b.setFixedHeight(40)
        self.btn_vote_b.setEnabled(False)
        self.btn_vote_b.clicked.connect(lambda: self._vote("B"))

        vote_row.addWidget(self.btn_vote_a)
        vote_row.addWidget(self.btn_vote_tie)
        vote_row.addWidget(self.btn_vote_b)
        al.addLayout(vote_row)
        lay.addWidget(aud)

        # Reveal & Calibrate Action Row
        act = QHBoxLayout()
        act.setSpacing(10)
        self.btn_reveal = QPushButton(tr("blind.btn_reveal"))
        self.btn_reveal.setObjectName("SuccessBtn")
        self.btn_reveal.setFixedHeight(36)
        self.btn_reveal.setEnabled(False)
        self.btn_reveal.clicked.connect(self._start_reveal_and_calibrate)

        self.btn_apply = QPushButton(tr("blind.btn_apply"))
        self.btn_apply.setObjectName("TonalBtn")
        self.btn_apply.setFixedHeight(36)
        self.btn_apply.setEnabled(False)
        self.btn_apply.clicked.connect(self._apply_calibrated_weights)
        act.addWidget(self.btn_reveal)
        act.addWidget(self.btn_apply)
        act.addStretch(1)
        lay.addLayout(act)

        self.progress = QProgressBar()
        self.progress.setVisible(False)
        lay.addWidget(self.progress)

        # Results split: left = revealed trials table, right = model alignment & weight calibration summary
        bot = QHBoxLayout()
        bot.setSpacing(12)
        self.tbl_trials = QTableWidget(0, 4)
        self.tbl_trials.setHorizontalHeaderLabels(tr("blind.tbl_hdrs").split("|"))
        self.tbl_trials.verticalHeader().setVisible(False)
        self.tbl_trials.verticalHeader().setDefaultSectionSize(34)
        self.tbl_trials.setAlternatingRowColors(True)
        self.tbl_trials.setSelectionBehavior(QTableWidget.SelectRows)
        self.tbl_trials.setSelectionMode(QTableWidget.SingleSelection)
        self.tbl_trials.horizontalHeader().setSectionResizeMode(QHeaderView.Stretch)
        self.tbl_trials.horizontalHeader().setSectionResizeMode(0, QHeaderView.Fixed)
        self.tbl_trials.setColumnWidth(0, 62)
        self.tbl_trials.cellClicked.connect(lambda row, _col: self._goto(row))

        self.txt_cal = QTextBrowser()
        self.txt_cal.setHtml(tr("blind.idle_html"))

        bot.addWidget(self.tbl_trials, 1)
        bot.addWidget(self.txt_cal, 1)
        lay.addLayout(bot, 1)

    def _load_active_disputed_pairs(self) -> None:
        if len(self.eval_cache) < 2:
            QMessageBox.information(self, tr("blind.btn_active_pick"), tr("blind.active_none"))
            return
        voted_existing = [(t["left_path"], t["right_path"], t["vote"]) for t in self.trials if t.get("vote")]
        picks = suggest_active_blind_pairs(list(self.eval_cache.values()), existing_votes=voted_existing, top_k=8)
        if not picks:
            QMessageBox.information(self, tr("blind.btn_active_pick"), tr("blind.active_none"))
            return
        pairs = [((pk["left_path"], pk["left_name"]), (pk["right_path"], pk["right_name"])) for pk in picks]
        self._init_trials(pairs)
        self.txt_cal.setHtml(
            f"<p style='color:#137333;font-weight:600;'>{tr('blind.active_picked', n=len(pairs))}</p>"
            + "".join(f"<div style='font-size:12px;color:#5F6368;'>• {pk['left_name']} vs {pk['right_name']} ({pk['reason']})</div>" for pk in picks)
        )

    def _load_from_compare(self) -> None:
        items = self.get_compare_items_fn()
        if len(items) < 2:
            QMessageBox.warning(self, tr("blind.msg_need2_title"), tr("blind.msg_need2_body"))
            return
        pairs = list(itertools.combinations(items, 2))
        self._init_trials(pairs)

    def import_from_compare_and_start(self) -> bool:
        """Import loaded candidate items silently from CompareTab for 1-click guided bridge."""
        items = self.get_compare_items_fn()
        if len(items) < 2:
            return False
        pairs = list(itertools.combinations(items, 2))
        self._init_trials(pairs)
        return True

    def _load_from_two_dirs(self) -> None:
        d1 = QFileDialog.getExistingDirectory(self, tr("blind.dlg_dir1"))
        if not d1:
            return
        d2 = QFileDialog.getExistingDirectory(self, tr("blind.dlg_dir2"))
        if not d2:
            return
        p1, p2 = Path(d1), Path(d2)
        m1 = {f.stem: f for f in p1.iterdir() if f.is_file() and f.suffix.lower() in AUDIO_EXTS}
        m2 = {f.stem: f for f in p2.iterdir() if f.is_file() and f.suffix.lower() in AUDIO_EXTS}
        common = sorted(set(m1.keys()) & set(m2.keys()))
        if not common:
            QMessageBox.warning(self, tr("blind.msg_nomatch_title"), tr("blind.msg_nomatch_body"))
            return
        pairs = [((str(m1[k].resolve()), f"{p1.name}/{m1[k].name}"), (str(m2[k].resolve()), f"{p2.name}/{m2[k].name}")) for k in common]
        self._init_trials(pairs)

    def _init_trials(self, pairs: List[Tuple[Tuple[str, str], Tuple[str, str]]]) -> None:
        self.trials = []
        rng = random.Random()  # True random shuffling for unbiased double-blind presentation
        for a, b in pairs:
            if rng.random() < 0.5:
                left, right = a, b
            else:
                left, right = b, a
            self.trials.append({
                "left_path": left[0],
                "left_name": left[1],
                "right_path": right[0],
                "right_name": right[1],
                "vote": None,
            })
        rng.shuffle(self.trials)
        self.cur_idx = 0
        self.last_fit = None
        self.btn_apply.setEnabled(False)
        self.btn_reveal.setEnabled(False)
        self._refresh_trials_table(revealed=False)
        self._goto(0)

    def _goto(self, idx: int) -> None:
        if not self.trials:
            return
        self.cur_idx = max(0, min(len(self.trials) - 1, idx))
        t = self.trials[self.cur_idx]
        voted_cnt = sum(1 for x in self.trials if x["vote"] is not None)
        cur_v = tr("blind.q_chosen", v=t["vote"]) if t["vote"] else tr("blind.q_pending")
        self.lbl_q.setText(tr("blind.q_status", cur=self.cur_idx + 1, total=len(self.trials), state=cur_v, done=voted_cnt))
        self.btn_prev.setEnabled(self.cur_idx > 0)
        self.btn_next.setEnabled(self.cur_idx < len(self.trials) - 1)
        for btn in (self.btn_play_a, self.btn_play_b, self.btn_vote_a, self.btn_vote_tie, self.btn_vote_b):
            btn.setEnabled(True)
        self.btn_reveal.setEnabled(voted_cnt > 0)
        if 0 <= self.cur_idx < self.tbl_trials.rowCount():
            self.tbl_trials.blockSignals(True)
            self.tbl_trials.selectRow(self.cur_idx)
            self.tbl_trials.blockSignals(False)
        self._sync_play_buttons_visual()

    def on_playback_state_changed(self, path: str, is_playing: bool) -> None:
        if is_playing and path:
            try:
                self._active_playing_path = str(Path(path).resolve())
            except Exception:
                self._active_playing_path = str(path)
        else:
            self._active_playing_path = ""
        self._sync_play_buttons_visual()

    def _sync_play_buttons_visual(self) -> None:
        left_active = False
        right_active = False
        if self.trials and self._active_playing_path and 0 <= self.cur_idx < len(self.trials):
            t = self.trials[self.cur_idx]
            try:
                left_active = str(Path(t["left_path"]).resolve()) == self._active_playing_path
            except Exception:
                left_active = t["left_path"] == self._active_playing_path
            try:
                right_active = str(Path(t["right_path"]).resolve()) == self._active_playing_path
            except Exception:
                right_active = t["right_path"] == self._active_playing_path

        for btn, active, idle_txt, act_txt in (
            (self.btn_play_a, left_active, tr("blind.btn_play_a"), tr("blind.btn_play_a_on")),
            (self.btn_play_b, right_active, tr("blind.btn_play_b"), tr("blind.btn_play_b_on")),
        ):
            target_obj = "BlindPlayActiveBtn" if active else "TonalBtn"
            if btn.objectName() != target_obj:
                btn.setObjectName(target_obj)
                btn.style().polish(btn)
            btn.setText(act_txt if active else idle_txt)

    def play_or_toggle_side(self, side: str) -> None:
        if not self.trials:
            return
        t = self.trials[self.cur_idx]
        target = t["left_path"] if side == "left" else t["right_path"]
        try:
            res = str(Path(target).resolve())
        except Exception:
            res = str(target)
        if self._active_playing_path and res == self._active_playing_path:
            self.toggle_play_requested.emit()
        else:
            self._play_side(side)

    def _play_side(self, side: str) -> None:
        if not self.trials:
            return
        t = self.trials[self.cur_idx]
        if side == "left":
            self.play_requested.emit(t["left_path"], tr("blind.play_a_now", n=self.cur_idx + 1))
        else:
            self.play_requested.emit(t["right_path"], tr("blind.play_b_now", n=self.cur_idx + 1))

    def _vote(self, choice: str) -> None:
        if not self.trials:
            return
        self.trials[self.cur_idx]["vote"] = choice
        self._refresh_trials_table(revealed=False)
        if self.cur_idx < len(self.trials) - 1:
            self._goto(self.cur_idx + 1)
        else:
            self._goto(self.cur_idx)

    def _refresh_trials_table(self, revealed: bool) -> None:
        self.tbl_trials.setRowCount(len(self.trials))
        for i, t in enumerate(self.trials):
            la = t["left_name"] if revealed else tr("blind.hidden_a")
            lb = t["right_name"] if revealed else tr("blind.hidden_b")
            v = t["vote"] or tr("blind.unvoted")
            if revealed and t["vote"] in ("A", "B"):
                v = tr("blind.win_row", name=t["left_name"] if t["vote"] == "A" else t["right_name"])
            for c, txt in enumerate([f"#{i+1}", la, lb, v]):
                it = QTableWidgetItem(txt)
                it.setFlags(it.flags() & ~Qt.ItemIsEditable)
                if c == 0:
                    it.setTextAlignment(Qt.AlignCenter)
                self.tbl_trials.setItem(i, c, it)

    def _start_reveal_and_calibrate(self) -> None:
        voted = [t for t in self.trials if t["vote"] is not None]
        if not voted:
            return
        self._refresh_trials_table(revealed=True)

        # Check which unique audio paths still need objective scoring
        needed: Dict[str, str] = {}
        for t in voted:
            for pk, nk in (("left_path", "left_name"), ("right_path", "right_name")):
                rp = str(Path(t[pk]).resolve())
                if rp not in self.eval_cache:
                    needed[rp] = t[nk]

        if not needed:
            self._finish_calibration()
            return

        # Run objective engines automatically on missing clips
        items = [
            {
                "path": p,
                "name": name,
                "group": name,
                "ref_text": None,
                "hotwords": None,
                "source_path": None,
                "target_path": None,
                "is_source": False,
            }
            for p, name in needed.items()
        ]
        self.btn_reveal.setEnabled(False)
        self.progress.setVisible(True)
        self.progress.setValue(5)
        self.txt_cal.setHtml(f"<p style='color:#1A73E8;'>{tr('blind.running_missing')}</p>")

        lang = self.get_language_fn()
        ctype = self.get_content_type_fn()
        run_cfg = copy.deepcopy(self.cfg)
        run_cfg.setdefault("runtime", {})["language"] = lang
        run_cfg.setdefault("runtime", {})["content_type"] = ctype
        self.worker = EvalWorker(
            run_cfg,
            items,
            selected_engines=self.get_engines_fn(),
            include_source_baseline=False,
            language=lang,
            parent=self,
        )
        self.worker.progress.connect(lambda p, m: self.progress.setValue(p))
        self.worker.finished_ok.connect(self._on_missing_eval_done)
        self.worker.failed.connect(self._on_missing_eval_err)
        self.worker.start()

    def _on_missing_eval_done(self, results: List[SampleEvalResult]) -> None:
        self.cache_eval_results(results)
        self.progress.setVisible(False)
        self.btn_reveal.setEnabled(True)
        self._finish_calibration()

    def _on_missing_eval_err(self, err: str) -> None:
        self.progress.setVisible(False)
        self.btn_reveal.setEnabled(True)
        QMessageBox.critical(self, tr("blind.err_title"), err)

    def _finish_calibration(self) -> None:
        voted = [t for t in self.trials if t["vote"] is not None]
        votes_tuples = [(t["left_path"], t["right_path"], t["vote"]) for t in voted]

        # Human win summary
        win_counts: Dict[str, int] = {}
        ties = 0
        for t in voted:
            if t["vote"] == "TIE":
                ties += 1
            else:
                winner_name = t["left_name"] if t["vote"] == "A" else t["right_name"]
                grp = winner_name.split("/")[0]
                win_counts[grp] = win_counts.get(grp, 0) + 1

        fit = fit_weights_from_votes(
            list(self.eval_cache.values()),
            votes_tuples,
            self.cfg,
            region=str(self.get_language_fn() or "global"),
            persist=True,
        )
        self.last_fit = fit
        self.btn_apply.setEnabled(True)

        win_lines = "".join(tr("blind.res_win_item", k=k, v=v) for k, v in sorted(win_counts.items(), key=lambda x: -x[1]))
        if ties:
            win_lines += tr("blind.res_tie_item", v=ties)

        eng_lines = "".join(
            tr("blind.res_eng_item", k=k, v=v)
            for k, v in sorted(fit["eng_accs"].items(), key=lambda x: -x[1])
        )
        w_lines = "".join(
            f"<li>{tr(f'grp.{k}')}：{fit['old_weights'][k]*100:.1f}% → <b style='color:#137333;'>{fit['new_weights'][k]*100:.1f}%</b></li>"
            for k in fit["new_weights"]
        )
        preview_rows = build_blind_before_after_rows(self.eval_cache, voted, fit["old_weights"], fit["new_weights"])
        preview_html = ""
        if preview_rows:
            p_trs = []
            for pr in preview_rows:
                shift = pr["rank_shift"]
                shift_s = (
                    f" <span style='color:#137333;font-weight:700;'>↑{shift}</span>"
                    if shift > 0
                    else (f" <span style='color:#C5221F;font-weight:700;'>↓{abs(shift)}</span>" if shift < 0 else " →")
                )
                d_val = pr["delta"]
                d_col = "#137333" if d_val > 0.005 else ("#C5221F" if d_val < -0.005 else "#5F6368")
                p_trs.append(
                    f"<tr><td style='padding:4px 6px;border:1px solid #E8EAED;'>{pr['name']}</td>"
                    f"<td style='padding:4px 6px;border:1px solid #E8EAED;text-align:center;'>{pr['before_score']:.3f} (#{pr['before_rank']})</td>"
                    f"<td style='padding:4px 6px;border:1px solid #E8EAED;text-align:center;font-weight:700;'>{pr['after_score']:.3f} (#{pr['after_rank']}){shift_s}</td>"
                    f"<td style='padding:4px 6px;border:1px solid #E8EAED;text-align:center;color:{d_col};font-weight:600;'>{d_val:+.3f}</td></tr>"
                )
            preview_html = (
                f"<h3 style='color:#202124;margin-bottom:4px;'>{tr('blind.res_h4')}</h3>"
                f"<p style='color:#5F6368;font-size:11.5px;margin-top:0;'>{tr('blind.res_h4_note')}</p>"
                "<table style='width:100%;border-collapse:collapse;font-size:12px;border:1px solid #DADCE0;'>"
                f"<tr style='background:#F1F3F4;'><th style='padding:5px 6px;border:1px solid #DADCE0;text-align:left;'>{tr('blind.prev_col_sample')}</th>"
                f"<th style='padding:5px 6px;border:1px solid #DADCE0;'>{tr('blind.prev_col_before')}</th>"
                f"<th style='padding:5px 6px;border:1px solid #DADCE0;'>{tr('blind.prev_col_after')}</th>"
                f"<th style='padding:5px 6px;border:1px solid #DADCE0;'>{tr('blind.prev_col_delta')}</th></tr>"
                + "".join(p_trs)
                + "</table>"
            )

        elo_html = ""
        if fit.get("elo_ranking"):
            e_items = "".join(
                f"<li><b>#{er['rank']} {er['name']}</b> — Elo {er['elo']:.1f} (CI [{er['ci_low']:.0f}, {er['ci_high']:.0f}] · Win {er['win_rate_pct']:.0f}%)</li>"
                for er in fit["elo_ranking"][:8]
            )
            elo_html = f"<h3 style='color:#202124;'>{tr('blind.res_elo_hdr')}</h3><ul>{e_items}</ul>"

        gate_str = "PASS" if fit.get("promoted") else "HOLD"
        cv_line = tr(
            "blind.res_cv_line",
            cv_b=fit.get("cv_before_acc", fit["before_acc"]),
            cv_a=fit.get("cv_after_acc", fit["after_acc"]),
            sb=fit.get("srcc_before", 0.0),
            sa=fit.get("srcc_after", 0.0),
            ka=fit.get("ktau_after", 0.0),
            gate=gate_str,
        )

        html = (
            f"<h3 style='color:#202124;'>{tr('blind.res_h1', n=len(voted))}</h3><ul>{win_lines}</ul>"
            f"{elo_html}"
            f"<h3 style='color:#202124;'>{tr('blind.res_h2')}</h3><ul>{eng_lines}</ul>"
            f"<h3 style='color:#202124;'>{tr('blind.res_h3')}</h3>"
            f"<p>{tr('blind.res_acc', before=fit['before_acc'], after=fit['after_acc'])}<br>{cv_line}</p>"
            f"<ul>{w_lines}</ul>{preview_html}"
        )
        self.txt_cal.setHtml(html)

    def _apply_calibrated_weights(self) -> None:
        if not self.last_fit:
            return
        new_w = dict(self.last_fit["new_weights"])
        out_cfg = copy.deepcopy(self.cfg)
        out_cfg["weights"] = new_w
        out_path = ROOT_DIR / "config_calibrated.yaml"
        with open(out_path, "w", encoding="utf-8") as f:
            yaml.safe_dump(out_cfg, f, allow_unicode=True, sort_keys=False)
        self.weights_calibrated.emit(new_w)
        QMessageBox.information(
            self,
            tr("blind.applied_title"),
            tr("blind.applied_body", path=out_path),
        )
