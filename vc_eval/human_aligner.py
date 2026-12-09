"""Self-evolving human perception aligner: Bradley-Terry Elo, CV promotion gate & active learning.

Aligns Voice Eval Lab's multi-engine objective scores with real human ear perception using:
  1. Bradley-Terry / Elo latent strength fitting with bootstrap 95% CIs
  2. Official VoiceMOS correlation suite: Pairwise Agreement, Spearman SRCC, Kendall KTAU, Pearson LCC
  3. Leave-One-Out / K-Fold Cross-Validation + Strict Promotion Gate (anti-overfitting)
  4. Persistent Vote Bank & Evolution History Log (`results/human_alignment/`)
  5. Active Disagreement Miner to prioritize high-information human blind pairs
"""

from __future__ import annotations

import json
import math
from collections import defaultdict
from datetime import datetime
from pathlib import Path
from typing import Any, Dict, Iterable, List, Optional, Tuple

import numpy as np
import pandas as pd
from scipy.optimize import minimize
from scipy.stats import kendalltau, pearsonr, spearmanr

ROOT_DIR = Path(__file__).resolve().parent.parent
HUMAN_ALIGN_DIR = ROOT_DIR / "results" / "human_alignment"
DEFAULT_VOTE_BANK_PATH = HUMAN_ALIGN_DIR / "vote_bank.json"
DEFAULT_EVOLUTION_LOG_PATH = HUMAN_ALIGN_DIR / "evolution_log.json"

DIM_COLS: List[Tuple[str, str, str]] = [
    ("naturalness", "dim_naturalness", "Naturalness & Perceptual"),
    ("acoustic", "dim_acoustic", "Acoustics & Denoise"),
    ("intelligibility", "dim_intelligibility", "Intelligibility & ASR"),
    ("stability", "dim_stability", "Stability & Prosody"),
]


def _alignment(scores_diff: np.ndarray, y: np.ndarray, margin: float = 0.03) -> float:
    preds = np.where(scores_diff > margin, 1, np.where(scores_diff < -margin, -1, 0))
    valid = y != 0
    if not np.any(valid):
        return float(np.mean(preds == y))
    return float(np.mean(preds[valid] == y[valid]))


def compute_rank_correlations(obj_scores: List[float], human_scores: List[float]) -> Dict[str, Any]:
    """Compute Spearman SRCC, Kendall KTAU, and Pearson LCC safely on paired score vectors."""
    pairs = [
        (float(o), float(h))
        for o, h in zip(obj_scores, human_scores)
        if o is not None and h is not None and not (np.isnan(o) or np.isnan(h))
    ]
    n = len(pairs)
    if n < 3:
        return {"srcc": 0.0, "ktau": 0.0, "lcc": 0.0, "n": n}
    a = np.asarray([p[0] for p in pairs], dtype=np.float64)
    b = np.asarray([p[1] for p in pairs], dtype=np.float64)
    if np.std(a) < 1e-9 or np.std(b) < 1e-9:
        return {"srcc": 0.0, "ktau": 0.0, "lcc": 0.0, "n": n}

    sr = spearmanr(a, b)
    kt = kendalltau(a, b)
    pr = pearsonr(a, b)
    return {
        "srcc": round(float(0.0 if np.isnan(sr.statistic) else sr.statistic), 4),
        "ktau": round(float(0.0 if np.isnan(kt.statistic) else kt.statistic), 4),
        "lcc": round(float(0.0 if np.isnan(pr.statistic) else pr.statistic), 4),
        "n": n,
    }


def _solve_bt_thetas(pair_indices: List[Tuple[int, int, str]], n_items: int) -> np.ndarray:
    """Solve ML Bradley-Terry latent strengths theta (zero-sum) for pairwise A/B/TIE outcomes."""
    if n_items <= 1 or not pair_indices:
        return np.zeros(n_items, dtype=np.float64)

    def nll(theta: np.ndarray) -> float:
        # Mild zero-mean Gaussian prior prevents divergence when an item is unbeaten
        loss = 0.02 * float(np.sum(theta * theta))
        for ia, ib, w in pair_indices:
            d = float(np.clip(theta[ia] - theta[ib], -12.0, 12.0))
            log_z = float(np.logaddexp(0.0, d))
            if w == "A":
                loss += log_z - d
            elif w == "B":
                loss += log_z
            else:  # TIE: 0.5 A + 0.5 B
                loss += log_z - 0.5 * d
        return loss

    res = minimize(nll, np.zeros(n_items, dtype=np.float64), method="BFGS")
    th = res.x if res.success or np.all(np.isfinite(res.x)) else np.zeros(n_items, dtype=np.float64)
    th = th - float(np.mean(th))
    return th


def fit_bradley_terry_elo(
    votes: List[Tuple[str, str, str]],
    n_bootstrap: int = 120,
    seed: int = 42,
) -> Dict[str, Any]:
    """Convert pairwise A/B/TIE listening votes into a Bradley-Terry Elo ranking with 95% bootstrap CIs."""
    items: List[str] = []
    idx_map: Dict[str, int] = {}
    stats: Dict[str, Dict[str, int]] = defaultdict(lambda: {"wins": 0, "losses": 0, "ties": 0})
    encoded: List[Tuple[int, int, str]] = []

    for sa, sb, w in votes:
        na, nb = str(sa).strip(), str(sb).strip()
        if not na or not nb or na == nb:
            continue
        for nm in (na, nb):
            if nm not in idx_map:
                idx_map[nm] = len(items)
                items.append(nm)
        ia, ib = idx_map[na], idx_map[nb]
        wu = str(w or "TIE").strip().upper()
        if wu not in ("A", "B", "TIE"):
            wu = "TIE"
        encoded.append((ia, ib, wu))
        if wu == "A":
            stats[na]["wins"] += 1
            stats[nb]["losses"] += 1
        elif wu == "B":
            stats[nb]["wins"] += 1
            stats[na]["losses"] += 1
        else:
            stats[na]["ties"] += 1
            stats[nb]["ties"] += 1

    n_items = len(items)
    if n_items == 0 or not encoded:
        return {"elo_ranking": [], "elo_map": {}, "pair_count": 0}

    elo_scale = 400.0 / math.log(10.0)
    theta = _solve_bt_thetas(encoded, n_items)
    elos = 1500.0 + elo_scale * theta

    # Bootstrap CIs over trials
    boot_elos = np.zeros((max(1, n_bootstrap), n_items), dtype=np.float64)
    if n_bootstrap > 0 and len(encoded) >= 2:
        rng = np.random.default_rng(seed)
        arr_len = len(encoded)
        for b_i in range(n_bootstrap):
            samp_idxs = rng.integers(0, arr_len, size=arr_len)
            sub = [encoded[int(k)] for k in samp_idxs]
            b_th = _solve_bt_thetas(sub, n_items)
            boot_elos[b_i] = 1500.0 + elo_scale * b_th
    else:
        boot_elos[:] = elos

    ranking: List[Dict[str, Any]] = []
    elo_map: Dict[str, float] = {}
    for i, nm in enumerate(items):
        st = stats[nm]
        tot_dec = st["wins"] + st["losses"]
        wr = round(st["wins"] / tot_dec * 100.0, 1) if tot_dec > 0 else 50.0
        elo_v = round(float(elos[i]), 1)
        elo_map[nm] = elo_v
        ci_lo = round(float(np.percentile(boot_elos[:, i], 2.5)), 1)
        ci_hi = round(float(np.percentile(boot_elos[:, i], 97.5)), 1)
        ranking.append({
            "name": nm,
            "elo": elo_v,
            "theta": round(float(theta[i]), 4),
            "ci_low": ci_lo,
            "ci_high": ci_hi,
            "wins": st["wins"],
            "losses": st["losses"],
            "ties": st["ties"],
            "win_rate_pct": wr,
        })

    ranking.sort(key=lambda x: (-x["elo"], x["name"]))
    for rank_i, row in enumerate(ranking, 1):
        row["rank"] = rank_i
    return {"elo_ranking": ranking, "elo_map": elo_map, "pair_count": len(encoded)}


def _build_lookup(eval_records: List[dict]) -> Dict[str, dict]:
    lookup: Dict[str, dict] = {}
    for rec in eval_records:
        nm = str(rec.get("name", ""))
        if nm:
            lookup[nm] = rec
        if rec.get("path"):
            p = Path(str(rec["path"]))
            lookup[str(p.resolve())] = rec
            lookup[p.name] = rec
            lookup[p.stem] = rec
    return lookup


def _fit_weights_simplex(X: np.ndarray, y: np.ndarray, w0: np.ndarray, reg_lambda: float = 0.08) -> np.ndarray:
    non_tie = y != 0
    if np.sum(non_tie) < 2:
        return w0.copy()
    X_fit, y_fit = X[non_tie], y[non_tie]

    def loss_fn(w: np.ndarray) -> float:
        logits = y_fit * (X_fit @ w) * 4.0
        return float(np.mean(np.logaddexp(0.0, -logits)) + reg_lambda * np.sum((w - w0) ** 2))

    res = minimize(
        loss_fn,
        w0,
        method="SLSQP",
        bounds=[(0.05, 0.55)] * len(DIM_COLS),
        constraints={"type": "eq", "fun": lambda w: np.sum(w) - 1.0},
    )
    w_opt = np.round(res.x if np.all(np.isfinite(res.x)) else w0, 3)
    w_opt[-1] = round(max(0.0, 1.0 - float(np.sum(w_opt[:-1]))), 3)
    return w_opt


def _cross_validate_weights(X: np.ndarray, y: np.ndarray, w0: np.ndarray) -> Tuple[float, float, np.ndarray]:
    """Leave-One-Out (N<=25) or 5-Fold CV pairwise agreement on calibrated weights."""
    n = len(y)
    if n < 4 or np.sum(y != 0) < 3:
        acc0 = _alignment(X @ w0, y, margin=0.03) * 100.0
        w_all = _fit_weights_simplex(X, y, w0)
        acc1 = _alignment(X @ w_all, y, margin=0.03) * 100.0
        return round(acc0, 1), round(acc1, 1), np.repeat(w_all[None, :], n, axis=0)

    n_folds = n if n <= 25 else 5
    fold_ids = np.arange(n) % n_folds
    before_hits = 0
    after_hits = 0
    total_dec = 0
    per_row_weights = np.zeros((n, len(w0)), dtype=np.float64)

    for fold in range(n_folds):
        val_m = fold_ids == fold
        trn_m = ~val_m
        w_fold = _fit_weights_simplex(X[trn_m], y[trn_m], w0)
        per_row_weights[val_m] = w_fold
        for i in np.flatnonzero(val_m):
            if y[i] == 0:
                continue
            total_dec += 1
            pred0 = 1 if float(X[i] @ w0) > 0.03 else (-1 if float(X[i] @ w0) < -0.03 else 0)
            pred1 = 1 if float(X[i] @ w_fold) > 0.03 else (-1 if float(X[i] @ w_fold) < -0.03 else 0)
            if pred0 == y[i]:
                before_hits += 1
            if pred1 == y[i]:
                after_hits += 1

    if total_dec == 0:
        return 100.0, 100.0, per_row_weights
    return round(before_hits / total_dec * 100.0, 1), round(after_hits / total_dec * 100.0, 1), per_row_weights


def load_vote_bank(bank_path: Optional[Path] = None) -> List[Dict[str, Any]]:
    p = Path(bank_path or DEFAULT_VOTE_BANK_PATH)
    if not p.is_file():
        return []
    try:
        data = json.loads(p.read_text(encoding="utf-8"))
        return list(data) if isinstance(data, list) else []
    except Exception:
        return []


def append_votes_to_bank(
    eval_records: List[dict],
    votes: List[Tuple[str, str, str]],
    region: str = "global",
    source: str = "blind",
    bank_path: Optional[Path] = None,
) -> int:
    """Persist voted pairs + feature vectors cleanly into `vote_bank.json`, deduplicating exact pairs."""
    p = Path(bank_path or DEFAULT_VOTE_BANK_PATH)
    lookup = _build_lookup(eval_records)
    existing = load_vote_bank(p)
    seen = {
        (str(it.get("a_name")), str(it.get("b_name")), str(it.get("winner")), str(it.get("region", "global")))
        for it in existing
    }
    added = 0
    now_iso = datetime.now().isoformat(timespec="seconds")
    for sa, sb, winner in votes:
        ra = lookup.get(sa) or lookup.get(Path(sa).name)
        rb = lookup.get(sb) or lookup.get(Path(sb).name)
        if ra is None or rb is None:
            continue
        wu = str(winner or "TIE").strip().upper()
        na, nb = str(ra.get("name") or sa), str(rb.get("name") or sb)
        sig = (na, nb, wu, str(region))
        if sig in seen:
            continue
        seen.add(sig)
        existing.append({
            "timestamp": now_iso,
            "region": str(region),
            "source": str(source),
            "a_name": na,
            "b_name": nb,
            "winner": wu,
            "a_dims": {k: ra.get(col) for k, col, _ in DIM_COLS},
            "b_dims": {k: rb.get(col) for k, col, _ in DIM_COLS},
        })
        added += 1
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(json.dumps(existing, ensure_ascii=False, indent=2), encoding="utf-8")
    return added


def load_evolution_history(log_path: Optional[Path] = None) -> List[Dict[str, Any]]:
    p = Path(log_path or DEFAULT_EVOLUTION_LOG_PATH)
    if not p.is_file():
        return []
    try:
        data = json.loads(p.read_text(encoding="utf-8"))
        return list(data) if isinstance(data, list) else []
    except Exception:
        return []


def evolve_alignment_profile(
    eval_records: List[dict],
    votes: List[Tuple[str, str, str]],
    cfg: dict,
    region: str = "global",
    persist: bool = False,
    vote_bank_path: Optional[Path] = None,
    evolution_log_path: Optional[Path] = None,
    inter_rater_kappa: Optional[float] = None,
) -> Dict[str, Any]:
    """Full self-evolving alignment fit: Bradley-Terry Elo + CV Gate + Engine Correlations."""
    lookup = _build_lookup(eval_records)
    from vc_eval.engines import get_score_columns

    engine_cols = [(c.key, f"eng_{c.key}", c.header) for c in get_score_columns()]
    X_diffs: List[List[float]] = []
    ys: List[int] = []
    eng_diffs: Dict[str, List[float]] = {k: [] for k, _, _ in engine_cols}
    matched_votes: List[Tuple[str, str, str]] = []
    matched_recs: Dict[str, dict] = {}

    for sa, sb, winner in votes:
        ra = lookup.get(sa) or lookup.get(Path(sa).name)
        rb = lookup.get(sb) or lookup.get(Path(sb).name)
        if ra is None or rb is None:
            continue
        w_up = str(winner).strip().upper()
        y_val = 1 if w_up == "A" else (-1 if w_up == "B" else 0)
        ys.append(y_val)
        X_diffs.append([
            float(ra.get(col) if ra.get(col) is not None and not pd.isna(ra.get(col)) else 3.0)
            - float(rb.get(col) if rb.get(col) is not None and not pd.isna(rb.get(col)) else 3.0)
            for _, col, _ in DIM_COLS
        ])
        for k, col, _ in engine_cols:
            va, vb = ra.get(col), rb.get(col)
            if va is not None and vb is not None and not pd.isna(va) and not pd.isna(vb):
                eng_diffs[k].append(float(va) - float(vb))
            else:
                eng_diffs[k].append(np.nan)
        na, nb = str(ra.get("name") or sa), str(rb.get("name") or sb)
        matched_votes.append((na, nb, w_up))
        matched_recs[na] = ra
        matched_recs[nb] = rb

    if not X_diffs:
        raise ValueError("未匹配到有效双盲配对记录，请先确保已跑完客观评测且样本名称一致。")

    X = np.array(X_diffs, dtype=np.float64)
    y = np.array(ys, dtype=np.int64)
    w0 = np.array([float(cfg["weights"][k]) for k, _, _ in DIM_COLS], dtype=np.float64)

    dim_accs = {
        label: round(_alignment(X[:, idx], y, margin=0.02) * 100.0, 1)
        for idx, (_k, _col, label) in enumerate(DIM_COLS)
    }
    eng_accs = {}
    for k, _col, label in engine_cols:
        arr = np.array(eng_diffs[k], dtype=np.float64)
        mask = ~np.isnan(arr) & (y != 0)
        if np.any(mask):
            eng_accs[label] = round(_alignment(arr[mask], y[mask], margin=0.02) * 100.0, 1)

    before_acc = round(_alignment(X @ w0, y, margin=0.03) * 100.0, 1)
    w_opt = _fit_weights_simplex(X, y, w0)
    after_acc = round(_alignment(X @ w_opt, y, margin=0.03) * 100.0, 1)
    cv_before_acc, cv_after_acc, _ = _cross_validate_weights(X, y, w0)

    # Bradley-Terry Elo & official SRCC/KTAU correlation vs objective score
    bt = fit_bradley_terry_elo(matched_votes, n_bootstrap=100, seed=42)
    elo_map = bt["elo_map"]
    sample_names = sorted(matched_recs.keys())
    human_vec = [elo_map.get(nm, 1500.0) for nm in sample_names]

    def _score_with_w(rec: dict, wv: np.ndarray) -> float:
        vals = [
            float(rec.get(col) if rec.get(col) is not None and not pd.isna(rec.get(col)) else 3.0)
            for _, col, _ in DIM_COLS
        ]
        return float(np.dot(vals, wv))

    corr_before = compute_rank_correlations([_score_with_w(matched_recs[nm], w0) for nm in sample_names], human_vec)
    corr_after = compute_rank_correlations([_score_with_w(matched_recs[nm], w_opt) for nm in sample_names], human_vec)

    engine_correlations: Dict[str, Dict[str, Any]] = {}
    for k, col, label in engine_cols:
        vals = [matched_recs[nm].get(col) for nm in sample_names]
        valid_pairs = [(float(v), h) for v, h in zip(vals, human_vec) if v is not None and not pd.isna(v)]
        if len(valid_pairs) >= 3:
            c_eng = compute_rank_correlations([p[0] for p in valid_pairs], [p[1] for p in valid_pairs])
            engine_correlations[label] = {
                "key": k,
                "agreement_pct": eng_accs.get(label),
                "srcc": c_eng["srcc"],
                "ktau": c_eng["ktau"],
            }

    # Flag negatively correlated or low-agreement engines so teams know which models conflict with human ears
    flagged_engines: List[Dict[str, Any]] = []
    for label, acc_val in eng_accs.items():
        corr_info = engine_correlations.get(label) or {}
        sr_val = corr_info.get("srcc")
        reasons: List[str] = []
        if sr_val is not None and float(sr_val) < 0.0:
            reasons.append(f"negative SRCC ({float(sr_val):+.3f})")
        if acc_val is not None and float(acc_val) < 55.0:
            reasons.append(f"low agreement ({float(acc_val):.1f}% < 55%)")
        if reasons:
            flagged_engines.append({
                "engine": label,
                "key": corr_info.get("key") or next((k for k, _c, l in engine_cols if l == label), label),
                "agreement_pct": acc_val,
                "srcc": sr_val,
                "reason": "; ".join(reasons),
            })
    flagged_engines.sort(key=lambda x: (x["agreement_pct"] if x["agreement_pct"] is not None else 100.0, x["engine"]))

    # Strict self-evolution promotion gate: only promote weights when CV accuracy or CV SRCC strictly improves
    # AND inter-rater panel agreement (if supplied) is not severely split (Fleiss' Kappa >= 0.21).
    promotion_blocked_reason: Optional[str] = None
    promoted = bool(
        (cv_after_acc > cv_before_acc + 0.5)
        or (cv_after_acc >= cv_before_acc and corr_after["srcc"] > corr_before["srcc"] + 0.015)
    )
    if inter_rater_kappa is not None and float(inter_rater_kappa) < 0.21:
        promoted = False
        promotion_blocked_reason = (
            f"Inter-rater Fleiss' Kappa too low ({float(inter_rater_kappa):.3f} < 0.21, poor_split); auto-promotion blocked"
        )
    old_weights = {k: float(v) for (k, _, _), v in zip(DIM_COLS, w0)}
    new_weights = {k: float(v) for (k, _, _), v in zip(DIM_COLS, w_opt)}

    out = {
        "matched_pairs": int(len(y)),
        "region": region,
        "before_acc": before_acc,
        "after_acc": after_acc,
        "cv_before_acc": cv_before_acc,
        "cv_after_acc": cv_after_acc,
        "srcc_before": corr_before["srcc"],
        "srcc_after": corr_after["srcc"],
        "ktau_before": corr_before["ktau"],
        "ktau_after": corr_after["ktau"],
        "lcc_before": corr_before["lcc"],
        "lcc_after": corr_after["lcc"],
        "dim_accs": dim_accs,
        "eng_accs": eng_accs,
        "engine_correlations": engine_correlations,
        "flagged_engines": flagged_engines,
        "inter_rater_kappa": round(float(inter_rater_kappa), 4) if inter_rater_kappa is not None else None,
        "promotion_blocked_reason": promotion_blocked_reason,
        "elo_ranking": bt["elo_ranking"],
        "promoted": promoted,
        "old_weights": old_weights,
        "new_weights": new_weights,
    }

    if persist:
        added = append_votes_to_bank(eval_records, votes, region=region, source="calibration", bank_path=vote_bank_path)
        log_p = Path(evolution_log_path or DEFAULT_EVOLUTION_LOG_PATH)
        hist = load_evolution_history(log_p)
        hist.append({
            "step": len(hist) + 1,
            "timestamp": datetime.now().isoformat(timespec="seconds"),
            "region": region,
            "matched_pairs": int(len(y)),
            "bank_votes_added": added,
            "cv_before_acc": cv_before_acc,
            "cv_after_acc": cv_after_acc,
            "srcc_before": corr_before["srcc"],
            "srcc_after": corr_after["srcc"],
            "ktau_after": corr_after["ktau"],
            "promoted": promoted,
            "old_weights": old_weights,
            "new_weights": new_weights,
        })
        log_p.parent.mkdir(parents=True, exist_ok=True)
        log_p.write_text(json.dumps(hist, ensure_ascii=False, indent=2), encoding="utf-8")

    return out


def suggest_active_blind_pairs(
    eval_records: List[dict],
    existing_votes: Optional[Iterable[Tuple[str, str, str]]] = None,
    top_k: int = 8,
) -> List[Dict[str, Any]]:
    """Rank unvoted audio pairs by cross-engine disagreement + perceptual artifact tension for active learning."""
    vcs = [r for r in eval_records if not r.get("is_source") and r.get("path")]
    if len(vcs) < 2:
        return []

    seen_pairs = set()
    if existing_votes:
        for a, b, _w in existing_votes:
            seen_pairs.add(tuple(sorted([str(a), str(b)])))
            seen_pairs.add(tuple(sorted([Path(str(a)).name, Path(str(b)).name])))

    eng_keys = [k for k in (vcs[0].keys()) if k.startswith("eng_")]
    candidates: List[Dict[str, Any]] = []
    for i in range(len(vcs)):
        for j in range(i + 1, len(vcs)):
            ra, rb = vcs[i], vcs[j]
            na, nb = str(ra.get("name") or Path(str(ra["path"])).name), str(rb.get("name") or Path(str(rb["path"])).name)
            if tuple(sorted([na, nb])) in seen_pairs or tuple(sorted([str(ra["path"]), str(rb["path"])])) in seen_pairs:
                continue

            # 1. Engine ranking disagreement
            pos_a, pos_b = 0, 0
            for ek in eng_keys:
                va, vb = ra.get(ek), rb.get(ek)
                if va is None or vb is None or pd.isna(va) or pd.isna(vb):
                    continue
                diff = float(va) - float(vb)
                if diff > 0.08:
                    pos_a += 1
                elif diff < -0.08:
                    pos_b += 1
            tot_voted = pos_a + pos_b
            disagreement = (2.0 * min(pos_a, pos_b) / tot_voted) if tot_voted >= 2 else 0.3

            # 2. Composite closeness uncertainty
            ta = float(ra.get("total_score") or 3.0)
            tb = float(rb.get("total_score") or 3.0)
            closeness = math.exp(-abs(ta - tb) / 0.25)

            # 3. Artifact tension (MOS vs metallic/smear/glitch contradiction)
            met_a = float(ra.get("dsp_metallic_harshness_index") or 0.0)
            met_b = float(rb.get("dsp_metallic_harshness_index") or 0.0)
            tension = min(1.0, abs(met_a - met_b) / 45.0) if (ta - tb) * (met_a - met_b) > 0 else 0.0

            info_score = round(0.45 * disagreement + 0.35 * closeness + 0.20 * tension, 4)
            reasons: List[str] = []
            if disagreement >= 0.45:
                reasons.append(f"engine split {pos_a}:{pos_b}")
            if abs(ta - tb) <= 0.15:
                reasons.append(f"tie-zone ({ta:.2f} vs {tb:.2f})")
            if tension >= 0.35:
                reasons.append("MOS vs metallic tension")
            candidates.append({
                "left_path": str(ra["path"]),
                "left_name": na,
                "right_path": str(rb["path"]),
                "right_name": nb,
                "info_score": info_score,
                "disagreement": round(disagreement, 3),
                "reason": ", ".join(reasons) if reasons else "balanced comparison",
            })

    candidates.sort(key=lambda x: (-x["info_score"], x["left_name"], x["right_name"]))
    return candidates[: max(1, int(top_k))]
