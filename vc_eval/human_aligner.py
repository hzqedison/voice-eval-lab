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

# Minimum out-of-fold evidence required before auto-promoting 4-group weights (prevents tiny-sample overfitting)
MIN_PROMOTION_DECISIVE_PAIRS = 6
MIN_PROMOTION_GROUPS = 4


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


def _find_connected_components(n_items: int, pair_indices: List[Tuple[int, int, str]]) -> List[List[int]]:
    """Find connected components of the pairwise comparison graph."""
    if n_items <= 0:
        return []
    adj: List[List[int]] = [[] for _ in range(n_items)]
    for ia, ib, _ in pair_indices:
        if 0 <= ia < n_items and 0 <= ib < n_items and ia != ib:
            adj[ia].append(ib)
            adj[ib].append(ia)
    visited = [False] * n_items
    comps: List[List[int]] = []
    for st in range(n_items):
        if visited[st]:
            continue
        stack = [st]
        visited[st] = True
        comp: List[int] = []
        while stack:
            u = stack.pop()
            comp.append(u)
            for v in adj[u]:
                if not visited[v]:
                    visited[v] = True
                    stack.append(v)
        comps.append(sorted(comp))
    return comps


def _solve_bt_thetas(
    pair_indices: List[Tuple[int, int, str]],
    n_items: int,
    components: Optional[List[List[int]]] = None,
    pair_weights: Optional[Sequence[float]] = None,
) -> np.ndarray:
    """Solve ML Davidson Bradley-Terry latent strengths theta (component zero-centered) with tie parameter nu."""
    if n_items <= 1 or not pair_indices:
        return np.zeros(n_items, dtype=np.float64)

    has_ties = any(w == "TIE" for _, _, w in pair_indices)
    comps = components if components is not None else _find_connected_components(n_items, pair_indices)
    pw_arr = (
        np.asarray(pair_weights, dtype=np.float64)
        if (pair_weights is not None and len(pair_weights) == len(pair_indices))
        else np.ones(len(pair_indices), dtype=np.float64)
    )

    def nll(params: np.ndarray) -> float:
        theta = params[:n_items]
        eta = float(np.clip(params[n_items], -4.0, 3.0)) if has_ties else -30.0
        # Mild zero-mean Gaussian prior prevents divergence when an item is unbeaten
        loss = 0.02 * float(np.sum(theta * theta))
        if has_ties:
            loss += 0.01 * eta * eta
        for p_i, (ia, ib, w) in enumerate(pair_indices):
            wt = float(pw_arr[p_i])
            if wt <= 0.0:
                continue
            d = float(np.clip(theta[ia] - theta[ib], -12.0, 12.0))
            half_d = 0.5 * d
            if has_ties:
                log_z = float(np.logaddexp(np.logaddexp(half_d, -half_d), eta))
                if w == "A":
                    loss += wt * (log_z - half_d)
                elif w == "B":
                    loss += wt * (log_z + half_d)
                else:  # Davidson tie likelihood P(TIE) = exp(eta) / Z
                    loss += wt * (log_z - eta)
            else:
                log_z = float(np.logaddexp(0.0, d))
                if w == "A":
                    loss += wt * (log_z - d)
                else:
                    loss += wt * log_z
        return loss

    x0 = np.zeros(n_items + (1 if has_ties else 0), dtype=np.float64)
    res = minimize(nll, x0, method="BFGS")
    raw = res.x if res.success or np.all(np.isfinite(res.x)) else x0
    th = np.array(raw[:n_items], dtype=np.float64)
    # Zero-center within each connected component so disconnected utterance graphs cannot drift arbitrarily
    for comp in comps:
        if comp:
            th[comp] = th[comp] - float(np.mean(th[comp]))
    return th


def fit_bradley_terry_elo(
    votes: List[Tuple[str, str, str]],
    n_bootstrap: int = 120,
    seed: int = 42,
    cluster_ids: Optional[List[str]] = None,
    pair_weights: Optional[Sequence[float]] = None,
) -> Dict[str, Any]:
    """Convert pairwise A/B/TIE listening votes into a Davidson Bradley-Terry Elo ranking with cluster-aware 95% CIs."""
    items: List[str] = []
    idx_map: Dict[str, int] = {}
    stats: Dict[str, Dict[str, int]] = defaultdict(lambda: {"wins": 0, "losses": 0, "ties": 0})
    encoded: List[Tuple[int, int, str]] = []
    enc_clusters: List[str] = []
    enc_weights: List[float] = []

    for v_idx, (sa, sb, w) in enumerate(votes):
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
        enc_weights.append(
            float(pair_weights[v_idx])
            if (pair_weights is not None and v_idx < len(pair_weights) and np.isfinite(float(pair_weights[v_idx])))
            else 1.0
        )
        if cluster_ids is not None and v_idx < len(cluster_ids):
            enc_clusters.append(str(cluster_ids[v_idx]))
        else:
            enc_clusters.append(f"{min(ia, ib)}|{max(ia, ib)}")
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
        return {"elo_ranking": [], "elo_map": {}, "pair_count": 0, "connected_components": 0, "is_connected": False}

    comps = _find_connected_components(n_items, encoded)
    is_connected = len(comps) == 1
    elo_scale = 400.0 / math.log(10.0)
    theta = _solve_bt_thetas(encoded, n_items, components=comps, pair_weights=enc_weights)
    elos = 1500.0 + elo_scale * theta

    # Cluster-aware Bootstrap CIs (prevents multi-rater/multi-pair correlation underestimating SE)
    cluster_buckets: Dict[str, List[int]] = defaultdict(list)
    for idx_e, cid in enumerate(enc_clusters):
        cluster_buckets[cid].append(idx_e)
    unique_clusters = list(cluster_buckets.keys())

    boot_elos = np.zeros((max(1, n_bootstrap), n_items), dtype=np.float64)
    if n_bootstrap > 0 and len(unique_clusters) >= 2:
        rng = np.random.default_rng(seed)
        n_cl = len(unique_clusters)
        for b_i in range(n_bootstrap):
            picked_cl = rng.integers(0, n_cl, size=n_cl)
            sub: List[Tuple[int, int, str]] = []
            sub_w: List[float] = []
            for cl_i in picked_cl:
                for e_pos in cluster_buckets[unique_clusters[int(cl_i)]]:
                    sub.append(encoded[e_pos])
                    sub_w.append(enc_weights[e_pos])
            sub_comps = _find_connected_components(n_items, sub)
            b_th = _solve_bt_thetas(sub, n_items, components=sub_comps, pair_weights=sub_w)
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
    return {
        "elo_ranking": ranking,
        "elo_map": elo_map,
        "pair_count": len(encoded),
        "connected_components": len(comps),
        "is_connected": bool(is_connected),
    }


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


def _project_simplex_bounded(
    w_raw: np.ndarray,
    lo: float = 0.05,
    hi: float = 0.55,
    decimals: int = 3,
) -> np.ndarray:
    """Project weight vector onto {lo <= w_i <= hi, sum(w) == 1.0} with exact rounded sum."""
    n = len(w_raw)
    if n == 0:
        return np.zeros(0, dtype=np.float64)
    w = np.asarray(w_raw, dtype=np.float64).copy()
    if not np.all(np.isfinite(w)):
        w = np.full(n, 1.0 / n, dtype=np.float64)
    # Bisection for exact Euclidean projection onto bounded simplex
    lam_lo = float(np.min(w - hi)) - 1.0
    lam_hi = float(np.max(w - lo)) + 1.0
    for _ in range(60):
        mid = 0.5 * (lam_lo + lam_hi)
        s = float(np.sum(np.clip(w - mid, lo, hi)))
        if s > 1.0:
            lam_lo = mid
        else:
            lam_hi = mid
    proj = np.clip(w - 0.5 * (lam_lo + lam_hi), lo, hi)

    scale = 10 ** int(decimals)
    lo_i = int(math.ceil(lo * scale - 1e-9))
    hi_i = int(math.floor(hi * scale + 1e-9))
    scaled = proj * scale
    ints = np.clip(np.floor(scaled + 0.5).astype(np.int64), lo_i, hi_i)
    rem = int(scale - int(np.sum(ints)))
    if rem != 0:
        fracs = scaled - ints
        if rem > 0:
            order = np.argsort(-fracs)
            for idx in order:
                if rem <= 0:
                    break
                room = hi_i - int(ints[idx])
                if room > 0:
                    add = min(rem, room)
                    ints[idx] += add
                    rem -= add
        else:
            order = np.argsort(fracs)
            for idx in order:
                if rem >= 0:
                    break
                room = int(ints[idx]) - lo_i
                if room > 0:
                    sub = min(-rem, room)
                    ints[idx] -= sub
                    rem += sub
    return np.round(ints.astype(np.float64) / float(scale), int(decimals))


def _symmetrized_oof_rank_correlations(
    oof_diffs: Iterable[float],
    oof_ys: Iterable[float],
) -> Dict[str, Any]:
    """Compute sign-symmetric OOF rank correlations immune to all-A / position-biased vote encodings."""
    xs: List[float] = []
    ys_out: List[float] = []
    for d, yv in zip(oof_diffs, oof_ys):
        fd, fy = float(d), float(yv)
        if not (math.isfinite(fd) and math.isfinite(fy)) or fy == 0.0:
            continue
        xs.append(fd)
        ys_out.append(fy)
        xs.append(-fd)
        ys_out.append(-fy)
    if len(xs) < 6:
        return {"srcc": 0.0, "ktau": 0.0, "lcc": 0.0, "n": len(xs) // 2}
    res = compute_rank_correlations(xs, ys_out)
    res["n"] = len(xs) // 2
    return res


def _fit_weights_simplex(
    X: np.ndarray,
    y: np.ndarray,
    w0: np.ndarray,
    reg_lambda: float = 0.08,
    sample_weights: Optional[np.ndarray] = None,
) -> np.ndarray:
    non_tie = y != 0
    if np.sum(non_tie) < 2:
        return w0.copy()
    X_fit, y_fit = X[non_tie], y[non_tie]
    tie_mask = y == 0
    X_tie = X[tie_mask] if np.any(tie_mask) else None
    sw_all = (
        np.asarray(sample_weights, dtype=np.float64)
        if (sample_weights is not None and len(sample_weights) == len(y))
        else np.ones(len(y), dtype=np.float64)
    )
    sw_nt = np.maximum(1e-6, sw_all[non_tie])
    sw_nt_sum = float(np.sum(sw_nt))
    sw_tie = np.maximum(1e-6, sw_all[tie_mask]) if np.any(tie_mask) else None
    sw_tie_sum = float(np.sum(sw_tie)) if sw_tie is not None else 1.0

    def loss_fn(w: np.ndarray) -> float:
        logits = y_fit * (X_fit @ w) * 4.0
        loss = float(np.sum(sw_nt * np.logaddexp(0.0, -logits)) / sw_nt_sum)
        if X_tie is not None and len(X_tie) > 0 and sw_tie is not None:
            # Ordinal/Davidson tie margin loss encourages TIE pairs to stay near score parity
            tie_diffs = np.abs(X_tie @ w) * 4.0
            loss += 0.35 * float(np.sum(sw_tie * np.logaddexp(0.0, tie_diffs - 0.5)) / sw_tie_sum)
        return loss + reg_lambda * float(np.sum((w - w0) ** 2))

    res = minimize(
        loss_fn,
        w0,
        method="SLSQP",
        bounds=[(0.05, 0.55)] * len(DIM_COLS),
        constraints={"type": "eq", "fun": lambda w: np.sum(w) - 1.0},
    )
    return _project_simplex_bounded(res.x if np.all(np.isfinite(res.x)) else w0, lo=0.05, hi=0.55, decimals=3)


def _compute_group_macro_acc(hits: Sequence[bool], groups: Sequence[str]) -> float:
    buckets: Dict[str, List[float]] = defaultdict(list)
    for h, g in zip(hits, groups):
        buckets[str(g)].append(100.0 if h else 0.0)
    if not buckets:
        return 100.0
    return round(float(np.mean([float(np.mean(v)) for v in buckets.values()])), 1)


def _cross_validate_weights(
    X: np.ndarray,
    y: np.ndarray,
    w0: np.ndarray,
    groups: Optional[List[str]] = None,
    sample_weights: Optional[np.ndarray] = None,
    is_intra_flags: Optional[Sequence[bool]] = None,
) -> Tuple[float, float, float, float]:
    """Group-aware Leave-One-Group-Out / K-Fold CV returning `(cv_before_acc, cv_after_acc, oof_srcc_before, oof_srcc_after)`."""
    details = _cross_validate_weights_detailed(
        X, y, w0, groups=groups, sample_weights=sample_weights, is_intra_flags=is_intra_flags
    )
    return (
        details["cv_before_acc"],
        details["cv_after_acc"],
        details["oof_srcc_before"],
        details["oof_srcc_after"],
    )


def _cross_validate_weights_detailed(
    X: np.ndarray,
    y: np.ndarray,
    w0: np.ndarray,
    groups: Optional[List[str]] = None,
    sample_weights: Optional[np.ndarray] = None,
    is_intra_flags: Optional[Sequence[bool]] = None,
) -> Dict[str, Any]:
    """Detailed group-aware CV with `inter/intra` split and equal-group Macro accuracy."""
    n = len(y)
    sw_all = (
        np.asarray(sample_weights, dtype=np.float64)
        if (sample_weights is not None and len(sample_weights) == n)
        else np.ones(n, dtype=np.float64)
    )
    if n < 4 or np.sum(y != 0) < 3:
        acc0 = round(_alignment(X @ w0, y, margin=0.03) * 100.0, 1)
        w_all = _fit_weights_simplex(X, y, w0, sample_weights=sw_all)
        acc1 = round(_alignment(X @ w_all, y, margin=0.03) * 100.0, 1)
        return {
            "cv_before_acc": acc0,
            "cv_after_acc": acc1,
            "oof_srcc_before": 0.0,
            "oof_srcc_after": 0.0,
            "macro_cv_before_acc": acc0,
            "macro_cv_after_acc": acc1,
            "intra_cv_before_acc": None,
            "intra_cv_after_acc": None,
            "inter_cv_before_acc": None,
            "inter_cv_after_acc": None,
        }

    if groups is not None and len(groups) == n:
        uniq_g = sorted(set(groups))
    else:
        uniq_g = [str(i) for i in range(n)]

    n_groups = len(uniq_g)
    if n_groups < 2:
        acc0 = round(_alignment(X @ w0, y, margin=0.03) * 100.0, 1)
        w_all = _fit_weights_simplex(X, y, w0, sample_weights=sw_all)
        acc1 = round(_alignment(X @ w_all, y, margin=0.03) * 100.0, 1)
        return {
            "cv_before_acc": acc0,
            "cv_after_acc": acc1,
            "oof_srcc_before": 0.0,
            "oof_srcc_after": 0.0,
            "macro_cv_before_acc": acc0,
            "macro_cv_after_acc": acc1,
            "intra_cv_before_acc": None,
            "intra_cv_after_acc": None,
            "inter_cv_before_acc": None,
            "inter_cv_after_acc": None,
        }

    n_folds = n_groups if n_groups <= 25 else 5
    grp_to_fold = {g: (gi % n_folds) for gi, g in enumerate(uniq_g)}
    if groups is not None and len(groups) == n:
        fold_ids = np.array([grp_to_fold[g] for g in groups], dtype=np.int64)
        eff_groups = [str(g) for g in groups]
    else:
        fold_ids = np.arange(n) % n_folds
        eff_groups = [str(i) for i in range(n)]

    before_hits_list: List[bool] = []
    after_hits_list: List[bool] = []
    hit_groups: List[str] = []
    intra_b: List[bool] = []
    intra_a: List[bool] = []
    inter_b: List[bool] = []
    inter_a: List[bool] = []
    oof_b = np.zeros(n, dtype=np.float64)
    oof_a = np.zeros(n, dtype=np.float64)

    for fold in range(n_folds):
        val_m = fold_ids == fold
        trn_m = ~val_m
        if not np.any(val_m) or not np.any(trn_m):
            continue
        w_fold = _fit_weights_simplex(X[trn_m], y[trn_m], w0, sample_weights=sw_all[trn_m])
        for i in np.flatnonzero(val_m):
            s0 = float(X[i] @ w0)
            s1 = float(X[i] @ w_fold)
            oof_b[i] = s0
            oof_a[i] = s1
            if y[i] == 0:
                continue
            pred0 = 1 if s0 > 0.03 else (-1 if s0 < -0.03 else 0)
            pred1 = 1 if s1 > 0.03 else (-1 if s1 < -0.03 else 0)
            h0 = bool(pred0 == y[i])
            h1 = bool(pred1 == y[i])
            before_hits_list.append(h0)
            after_hits_list.append(h1)
            hit_groups.append(eff_groups[i])
            if is_intra_flags is not None and i < len(is_intra_flags):
                if is_intra_flags[i]:
                    intra_b.append(h0)
                    intra_a.append(h1)
                else:
                    inter_b.append(h0)
                    inter_a.append(h1)

    if not before_hits_list:
        return {
            "cv_before_acc": 100.0,
            "cv_after_acc": 100.0,
            "oof_srcc_before": 0.0,
            "oof_srcc_after": 0.0,
            "macro_cv_before_acc": 100.0,
            "macro_cv_after_acc": 100.0,
            "intra_cv_before_acc": None,
            "intra_cv_after_acc": None,
            "inter_cv_before_acc": None,
            "inter_cv_after_acc": None,
        }
    total_dec = len(before_hits_list)
    oof_sr_b = _symmetrized_oof_rank_correlations(oof_b[y != 0], y[y != 0].astype(float))["srcc"] if np.sum(y != 0) >= 3 else 0.0
    oof_sr_a = _symmetrized_oof_rank_correlations(oof_a[y != 0], y[y != 0].astype(float))["srcc"] if np.sum(y != 0) >= 3 else 0.0
    return {
        "cv_before_acc": round(sum(before_hits_list) / total_dec * 100.0, 1),
        "cv_after_acc": round(sum(after_hits_list) / total_dec * 100.0, 1),
        "oof_srcc_before": round(float(oof_sr_b), 4),
        "oof_srcc_after": round(float(oof_sr_a), 4),
        "macro_cv_before_acc": _compute_group_macro_acc(before_hits_list, hit_groups),
        "macro_cv_after_acc": _compute_group_macro_acc(after_hits_list, hit_groups),
        "intra_cv_before_acc": round(sum(intra_b) / len(intra_b) * 100.0, 1) if intra_b else None,
        "intra_cv_after_acc": round(sum(intra_a) / len(intra_a) * 100.0, 1) if intra_a else None,
        "inter_cv_before_acc": round(sum(inter_b) / len(inter_b) * 100.0, 1) if inter_b else None,
        "inter_cv_after_acc": round(sum(inter_a) / len(inter_a) * 100.0, 1) if inter_a else None,
    }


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
    votes: Iterable[Any],
    region: str = "global",
    source: str = "blind",
    bank_path: Optional[Path] = None,
    rater_id: str = "",
) -> int:
    """Persist voted pairs + feature vectors cleanly into `vote_bank.json`, deduplicating canonical pair signatures."""
    p = Path(bank_path or DEFAULT_VOTE_BANK_PATH)
    lookup = _build_lookup(eval_records)
    existing = load_vote_bank(p)
    seen = {
        (
            str(it.get("a_name")),
            str(it.get("b_name")),
            str(it.get("winner")),
            str(it.get("region", "global")),
            str(it.get("rater_id", "")),
        )
        for it in existing
    }
    added = 0
    now_iso = datetime.now().isoformat(timespec="seconds")
    for vd in parse_rich_votes(votes):
        sa, sb, winner = vd["a"], vd["b"], vd["winner"]
        ra = lookup.get(sa) or lookup.get(Path(sa).name)
        rb = lookup.get(sb) or lookup.get(Path(sb).name)
        if ra is None or rb is None:
            continue
        wu = str(winner or "TIE").strip().upper()
        na, nb = str(ra.get("name") or sa), str(rb.get("name") or sb)
        # Canonical lexicographical ordering preserves directional win/loss accurately without A/B swap duplicates
        if na > nb:
            na, nb = nb, na
            ra, rb = rb, ra
            if wu == "A":
                wu = "B"
            elif wu == "B":
                wu = "A"
        sig = (na, nb, wu, str(region), str(rater_id))
        if sig in seen:
            continue
        seen.add(sig)
        existing.append({
            "timestamp": now_iso,
            "region": str(region),
            "source": str(source),
            "rater_id": str(rater_id),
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
    votes: Iterable[Any],
    cfg: dict,
    region: str = "global",
    persist: bool = False,
    vote_bank_path: Optional[Path] = None,
    evolution_log_path: Optional[Path] = None,
    inter_rater_kappa: Optional[float] = None,
    inter_rater_ac2: Optional[float] = None,
    margin_scale: float = 25.0,
) -> Dict[str, Any]:
    """Full self-evolving alignment fit: Davidson BT Elo + Group-CV OOF Gate + Engine Correlations."""
    lookup = _build_lookup(eval_records)
    from vc_eval.engines import get_score_columns

    rich_votes = parse_rich_votes(votes)
    engine_cols = [(c.key, f"eng_{c.key}", c.header) for c in get_score_columns()]
    X_diffs: List[List[float]] = []
    ys: List[int] = []
    cv_groups: List[str] = []
    cv_explicit_flags: List[bool] = []
    cv_intra_flags: List[bool] = []
    margins: List[Optional[float]] = []
    base_weights: List[float] = []
    eng_diffs: Dict[str, List[float]] = {k: [] for k, _, _ in engine_cols}
    matched_votes: List[Tuple[str, str, str]] = []
    matched_recs: Dict[str, dict] = {}

    for vd in rich_votes:
        sa, sb, w_up = vd["a"], vd["b"], vd["winner"]
        ra = lookup.get(sa) or lookup.get(Path(sa).name)
        rb = lookup.get(sb) or lookup.get(Path(sb).name)
        if ra is None or rb is None:
            continue
        y_val = 1 if w_up == "A" else (-1 if w_up == "B" else 0)
        ys.append(y_val)
        val_a = []
        for _, col, _ in DIM_COLS:
            va_r, vb_r = ra.get(col), rb.get(col)
            if va_r is not None and not pd.isna(va_r) and vb_r is not None and not pd.isna(vb_r):
                val_a.append(float(va_r) - float(vb_r))
            else:
                val_a.append(0.0)
        X_diffs.append(val_a)
        for k, col, _ in engine_cols:
            va, vb = ra.get(col), rb.get(col)
            if va is not None and vb is not None and not pd.isna(va) and not pd.isna(vb):
                eng_diffs[k].append(float(va) - float(vb))
            else:
                eng_diffs[k].append(np.nan)
        na, nb = str(ra.get("name") or sa), str(rb.get("name") or sb)
        matched_votes.append((na, nb, w_up))
        gk, is_exp, is_intra = _infer_pair_group(vd, ra, rb, na, nb)
        cv_groups.append(gk)
        cv_explicit_flags.append(is_exp)
        cv_intra_flags.append(is_intra)
        margins.append(vd.get("margin"))
        base_weights.append(float(vd.get("weight", 1.0)))
        matched_recs[na] = ra
        matched_recs[nb] = rb

    if not X_diffs:
        raise ValueError("未匹配到有效双盲配对记录，请先确保已跑完客观评测且样本名称一致。")

    X = np.array(X_diffs, dtype=np.float64)
    y = np.array(ys, dtype=np.int64)
    sample_weights = compute_pair_confidence_weights(margins, base_weights=base_weights, margin_scale=margin_scale)
    margin_weighted = any(m is not None for m in margins)
    cv_split_mode = "prompt_speaker_group" if any(cv_explicit_flags) else "pair_disjoint"
    is_singing = str((cfg.get("runtime", {}) if isinstance(cfg, dict) else {}).get("content_type", "speech")).lower() == "singing"
    w_src = (
        {"naturalness": 0.35, "acoustic": 0.25, "intelligibility": 0.10, "stability": 0.30}
        if (is_singing and cfg.get("weights") == {"naturalness": 0.30, "acoustic": 0.30, "intelligibility": 0.20, "stability": 0.20})
        else cfg["weights"]
    )
    w0 = np.array([float(w_src[k]) for k, _, _ in DIM_COLS], dtype=np.float64)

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
    w_opt = _fit_weights_simplex(X, y, w0, sample_weights=sample_weights)
    after_acc = round(_alignment(X @ w_opt, y, margin=0.03) * 100.0, 1)
    cv_det = _cross_validate_weights_detailed(
        X, y, w0, groups=cv_groups, sample_weights=sample_weights, is_intra_flags=cv_intra_flags if any(cv_explicit_flags) else None
    )
    cv_before_acc = cv_det["cv_before_acc"]
    cv_after_acc = cv_det["cv_after_acc"]
    oof_srcc_before = cv_det["oof_srcc_before"]
    oof_srcc_after = cv_det["oof_srcc_after"]

    # Davidson Bradley-Terry Elo & correlation vs objective score
    bt = fit_bradley_terry_elo(matched_votes, n_bootstrap=100, seed=42, pair_weights=sample_weights.tolist())
    elo_map = bt["elo_map"]
    bt_connected = bool(bt.get("is_connected", True))
    sample_names = sorted(matched_recs.keys())
    human_vec = [elo_map.get(nm, 1500.0) for nm in sample_names]

    def _score_with_w(rec: dict, wv: np.ndarray) -> float:
        parts = [
            (float(wv[idx]), float(rec.get(col)))
            for idx, (_, col, _) in enumerate(DIM_COLS)
            if rec.get(col) is not None and not pd.isna(rec.get(col))
        ]
        w_tot = sum(w for w, _ in parts)
        raw = (sum(w * v for w, v in parts) / w_tot) if w_tot > 0 else 3.0
        cap = rec.get("dsp_deid_gate_cap")
        if cap is not None and not pd.isna(cap):
            raw = min(raw, float(cap))
        return float(raw)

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

    # Flag negatively correlated or low-agreement engines (robust even when comparison graph has multiple components)
    flagged_engines: List[Dict[str, Any]] = []
    for label, acc_val in eng_accs.items():
        corr_info = engine_correlations.get(label) or {}
        sr_val = corr_info.get("srcc") if bt_connected else None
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
                "srcc": corr_info.get("srcc"),
                "reason": "; ".join(reasons),
            })
    flagged_engines.sort(key=lambda x: (x["agreement_pct"] if x["agreement_pct"] is not None else 100.0, x["engine"]))

    # Strict out-of-fold self-evolution promotion gate + tiny-sample guard + Gwet's AC2 reliability gate
    promotion_blocked_reason: Optional[str] = None
    n_decisive = int(np.sum(y != 0))
    n_dec_groups = len({g for g, yv in zip(cv_groups, y) if yv != 0})
    has_oof_srcc = abs(oof_srcc_after) > 1e-6 or abs(oof_srcc_before) > 1e-6
    if n_decisive < MIN_PROMOTION_DECISIVE_PAIRS or n_dec_groups < MIN_PROMOTION_GROUPS:
        promoted = False
        promotion_blocked_reason = (
            f"Insufficient decisive pairs/groups for auto-promotion "
            f"(decisive={n_decisive} < {MIN_PROMOTION_DECISIVE_PAIRS} or groups={n_dec_groups} < {MIN_PROMOTION_GROUPS}); "
            f"minimum {MIN_PROMOTION_DECISIVE_PAIRS} decisive votes across >={MIN_PROMOTION_GROUPS} distinct pairs required"
        )
    else:
        promoted = bool(
            (cv_after_acc > cv_before_acc + 0.5)
            or (cv_after_acc >= cv_before_acc and has_oof_srcc and oof_srcc_after > oof_srcc_before + 0.015)
        )
        if (
            promoted
            and cv_split_mode == "prompt_speaker_group"
            and cv_det["macro_cv_after_acc"] < cv_det["macro_cv_before_acc"] - 0.5
        ):
            promoted = False
            promotion_blocked_reason = (
                f"Macro group CV regressed ({cv_det['macro_cv_before_acc']:.1f}% -> {cv_det['macro_cv_after_acc']:.1f}%)"
            )
    rel_metric = inter_rater_ac2 if inter_rater_ac2 is not None else inter_rater_kappa
    rel_name = "Gwet's AC2" if inter_rater_ac2 is not None else "Fleiss' Kappa"
    if rel_metric is not None and float(rel_metric) < 0.21:
        promoted = False
        promotion_blocked_reason = (
            f"Inter-rater {rel_name} too low ({float(rel_metric):.3f} < 0.21, poor_split); auto-promotion blocked"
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
        "cv_srcc_before": oof_srcc_before,
        "cv_srcc_after": oof_srcc_after,
        "cv_split_mode": cv_split_mode,
        "macro_cv_before_acc": cv_det["macro_cv_before_acc"],
        "macro_cv_after_acc": cv_det["macro_cv_after_acc"],
        "intra_cv_before_acc": cv_det["intra_cv_before_acc"],
        "intra_cv_after_acc": cv_det["intra_cv_after_acc"],
        "inter_cv_before_acc": cv_det["inter_cv_before_acc"],
        "inter_cv_after_acc": cv_det["inter_cv_after_acc"],
        "margin_weighted": margin_weighted,
        "srcc_before": corr_before["srcc"],
        "srcc_after": corr_after["srcc"],
        "ktau_before": corr_before["ktau"],
        "ktau_after": corr_after["ktau"],
        "lcc_before": corr_before["lcc"],
        "lcc_after": corr_after["lcc"],
        "bt_is_connected": bt_connected,
        "bt_connected_components": int(bt.get("connected_components", 1)),
        "dim_accs": dim_accs,
        "eng_accs": eng_accs,
        "engine_correlations": engine_correlations,
        "flagged_engines": flagged_engines,
        "inter_rater_kappa": round(float(inter_rater_kappa), 4) if inter_rater_kappa is not None else None,
        "inter_rater_ac2": round(float(inter_rater_ac2), 4) if inter_rater_ac2 is not None else None,
        "promotion_blocked_reason": promotion_blocked_reason,
        "elo_ranking": bt["elo_ranking"],
        "promoted": promoted,
        "old_weights": old_weights,
        "new_weights": new_weights,
    }

    if persist:
        added = append_votes_to_bank(eval_records, matched_votes, region=region, source="calibration", bank_path=vote_bank_path)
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
    existing_votes: Optional[Iterable[Any]] = None,
    top_k: int = 8,
) -> List[Dict[str, Any]]:
    """Rank unvoted audio pairs by G1-G4 group-balanced disagreement, Fisher information (non-zero delta) & artifact tension."""
    vcs = [r for r in eval_records if not r.get("is_source") and r.get("path")]
    if len(vcs) < 2:
        return []

    seen_pairs = set()
    if existing_votes:
        for vd in parse_rich_votes(existing_votes):
            a, b = vd["a"], vd["b"]
            seen_pairs.add(tuple(sorted([str(a), str(b)])))
            seen_pairs.add(tuple(sorted([Path(str(a)).name, Path(str(b)).name])))

    eng_keys = sorted({k for r in vcs for k in r.keys() if k.startswith("eng_")})
    dim_cols = [col for _, col, _ in DIM_COLS]
    candidates: List[Dict[str, Any]] = []
    for i in range(len(vcs)):
        for j in range(i + 1, len(vcs)):
            ra, rb = vcs[i], vcs[j]
            na, nb = str(ra.get("name") or Path(str(ra["path"])).name), str(rb.get("name") or Path(str(rb["path"])).name)
            if tuple(sorted([na, nb])) in seen_pairs or tuple(sorted([str(ra["path"]), str(rb["path"])])) in seen_pairs:
                continue

            # 1. Group-balanced split across G1-G4 dimensions + engine ranking split
            d_diffs = [abs(float(ra.get(c) or 3.0) - float(rb.get(c) or 3.0)) for c in dim_cols]
            dim_norm = float(np.linalg.norm(d_diffs))
            # Zero feature difference across all 4 capability groups gives zero Fisher information
            fisher_factor = min(1.0, dim_norm / 0.35)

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
            eng_split = (2.0 * min(pos_a, pos_b) / tot_voted) if tot_voted >= 2 else 0.3
            # Also reward directional split across the 4 macro capability groups directly
            signed_d = [float(ra.get(c) or 3.0) - float(rb.get(c) or 3.0) for c in dim_cols]
            g_pos = sum(1 for v in signed_d if v > 0.08)
            g_neg = sum(1 for v in signed_d if v < -0.08)
            group_split = (2.0 * min(g_pos, g_neg) / (g_pos + g_neg)) if (g_pos + g_neg) >= 2 else 0.0
            disagreement = 0.5 * eng_split + 0.5 * group_split

            # 2. Composite closeness uncertainty (highest info when near decision boundary AND features differ)
            ta = float(ra.get("total_score") or 3.0)
            tb = float(rb.get("total_score") or 3.0)
            closeness = math.exp(-abs(ta - tb) / 0.25) * fisher_factor

            # 3. Same-stem preference & artifact tension
            stem_a = Path(str(ra["path"])).stem.lower()
            stem_b = Path(str(rb["path"])).stem.lower()
            same_utt_bonus = 0.12 if stem_a == stem_b else 0.0
            met_a = float(ra.get("dsp_metallic_harshness_index") or 0.0)
            met_b = float(rb.get("dsp_metallic_harshness_index") or 0.0)
            tension = min(1.0, abs(met_a - met_b) / 45.0) if (ta - tb) * (met_a - met_b) > 0 else 0.0

            info_score = round(0.45 * disagreement + 0.35 * closeness + 0.20 * tension + same_utt_bonus, 4)
            reasons: List[str] = []
            if disagreement >= 0.45:
                reasons.append(f"engine split {pos_a}:{pos_b}")
            if abs(ta - tb) <= 0.15 and fisher_factor >= 0.4:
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
                "fisher_norm": round(dim_norm, 3),
                "reason": ", ".join(reasons) if reasons else "balanced comparison",
            })

    candidates.sort(key=lambda x: (-x["info_score"], x["left_name"], x["right_name"]))
    return candidates[: max(1, int(top_k))]


def fit_weights_from_votes(
    eval_records: List[dict],
    votes: List[Tuple[str, str, str]],
    cfg: dict,
    region: str = "global",
    persist: bool = False,
    inter_rater_kappa: float | None = None,
    inter_rater_ac2: float | None = None,
) -> dict:
    """Pure-Python callable shared by CLI (`scripts/calibrate.py`) and PySide6 GUI blind-calibration tab."""
    return evolve_alignment_profile(
        eval_records=eval_records,
        votes=votes,
        cfg=cfg,
        region=region,
        persist=persist,
        inter_rater_kappa=inter_rater_kappa,
        inter_rater_ac2=inter_rater_ac2,
    )


def _normalize_eval_record(rec: Any) -> dict:
    """Convert either a dict record or SampleEvalResult into a canonical flat dict."""
    if isinstance(rec, dict):
        return dict(rec)
    out: Dict[str, Any] = {
        "name": getattr(rec, "name", ""),
        "path": getattr(rec, "path", ""),
        "group": getattr(rec, "group", "default"),
        "is_source": bool(getattr(rec, "is_source", False)),
        "total_score": getattr(rec, "total_score", None),
    }
    for k, v in (getattr(rec, "dim_scores", None) or {}).items():
        out[f"dim_{k}"] = v
    for k, v in (getattr(rec, "engine_scores", None) or {}).items():
        out[f"eng_{k}"] = v
    for k, v in (getattr(rec, "raw_metrics", None) or {}).items():
        out[k] = v
    for k, v in (getattr(rec, "dsp", None) or {}).items():
        if k != "edge_flags":
            out[f"dsp_{k}"] = v
    return out


def parse_rich_votes(votes: Iterable[Any]) -> List[Dict[str, Any]]:
    """Parse legacy 3-tuple `(a, b, winner)` OR rich vote dicts with optional `margin`, `weight`, and `group_id`."""
    out: List[Dict[str, Any]] = []
    for item in votes or []:
        margin: Optional[float] = None
        weight: float = 1.0
        group_id: str = ""
        if isinstance(item, dict):
            sa = str(
                item.get("a")
                or item.get("a_name")
                or item.get("sample_a")
                or item.get("left")
                or item.get("audio_a")
                or ""
            ).strip()
            sb = str(
                item.get("b")
                or item.get("b_name")
                or item.get("sample_b")
                or item.get("right")
                or item.get("audio_b")
                or ""
            ).strip()
            w = str(
                item.get("winner")
                or item.get("human_winner")
                or item.get("vote")
                or item.get("label")
                or "TIE"
            ).strip().upper()
            for mk in ("margin", "score_diff", "mushra_diff"):
                mv = item.get(mk)
                if mv is not None and str(mv).strip() != "":
                    try:
                        fv = float(mv)
                        if math.isfinite(fv):
                            margin = fv
                            break
                    except (TypeError, ValueError):
                        pass
            for wk in ("weight", "confidence_weight", "confidence"):
                wv = item.get(wk)
                if wv is not None and str(wv).strip() != "":
                    try:
                        fv = float(wv)
                        if math.isfinite(fv) and fv > 0.0:
                            weight = fv
                            break
                    except (TypeError, ValueError):
                        pass
            for gk in ("group_id", "prompt_id", "speaker_id", "clip_id", "utterance_id", "stem", "round_id"):
                gv = item.get(gk)
                if gv is not None and str(gv).strip() != "":
                    group_id = str(gv).strip()
                    break
        elif isinstance(item, (list, tuple)) and len(item) >= 3:
            sa = str(item[0]).strip()
            sb = str(item[1]).strip()
            w = str(item[2] or "TIE").strip().upper()
        else:
            continue
        if w in ("L", "LEFT"):
            w = "A"
        elif w in ("R", "RIGHT"):
            w = "B"
        elif w not in ("A", "B", "TIE"):
            w = "TIE"
        if sa and sb and sa != sb:
            out.append({
                "a": sa,
                "b": sb,
                "winner": w,
                "margin": margin,
                "weight": float(weight),
                "group_id": group_id,
            })
    return out


def compute_pair_confidence_weights(
    margins: Sequence[Optional[float]],
    base_weights: Optional[Sequence[float]] = None,
    margin_scale: float = 25.0,
) -> np.ndarray:
    """Compute bounded confidence weights `[0.25, 2.5]` from optional MUSHRA/continuous margins.

    Legacy binary votes (`margin is None`) keep exact base weight `1.0` for bit-exact compatibility.
    """
    n = len(margins)
    out = np.ones(n, dtype=np.float64)
    scale = max(float(margin_scale), 1e-6)
    for i, m in enumerate(margins):
        bw = float(base_weights[i]) if (base_weights is not None and i < len(base_weights)) else 1.0
        if not math.isfinite(bw) or bw <= 0.0:
            bw = 1.0
        if m is None:
            out[i] = float(np.clip(bw, 0.25, 2.5))
        else:
            mv = abs(float(m)) if math.isfinite(float(m)) else 0.0
            conf = 0.5 + 1.5 * min(1.0, mv / scale)
            out[i] = float(np.clip(bw * conf, 0.25, 2.5))
    return out


def load_blind_qc_votes_csv(csv_path: Path) -> List[Dict[str, Any]]:
    """Load `blind_votes_train_cleaned.csv` or `blind_votes_gold_eval.csv` into rich vote dicts."""
    p = Path(csv_path)
    if not p.is_file():
        raise FileNotFoundError(f"Blind QC CSV not found: {p}")
    df = pd.read_csv(p, encoding="utf-8-sig")
    raw_rows = df.where(pd.notna(df), None).to_dict(orient="records")
    return parse_rich_votes(raw_rows)


def _infer_pair_group(
    vote_dict: Dict[str, Any],
    ra: dict,
    rb: dict,
    na: str,
    nb: str,
) -> Tuple[str, bool, bool]:
    """Return `(cv_group_key, is_explicit_group, is_intra_group)`."""
    explicit_g = str(vote_dict.get("group_id") or "").strip()
    if explicit_g:
        return f"grp::{explicit_g}", True, True
    for k in ("prompt_id", "speaker_id", "clip_id", "group"):
        ga = str(ra.get(k) or "").strip()
        gb = str(rb.get(k) or "").strip()
        if ga and gb and k != "group":
            if ga == gb:
                return f"{k}::{ga}", True, True
            return f"{k}::{min(ga, gb)}||{max(ga, gb)}", True, False
    return f"{min(na, nb)}||{max(na, nb)}", False, False


def _normalize_votes(votes: Iterable[Any]) -> List[Tuple[str, str, str]]:
    """Accept `(a, b, winner)` tuples or dict records `{a, b, winner}`."""
    return [(v["a"], v["b"], v["winner"]) for v in parse_rich_votes(votes)]


def _resolve_base_weights(cfg: Optional[dict]) -> Tuple[np.ndarray, Dict[str, float], bool]:
    """Resolve 4-group base weights vector `(w0, w_dict, is_singing)` from config."""
    c = cfg if isinstance(cfg, dict) else {}
    is_singing = str(c.get("runtime", {}).get("content_type", "speech")).lower() == "singing"
    cfg_w = c.get("weights") or {"naturalness": 0.30, "acoustic": 0.30, "intelligibility": 0.20, "stability": 0.20}
    if is_singing and cfg_w == {"naturalness": 0.30, "acoustic": 0.30, "intelligibility": 0.20, "stability": 0.20}:
        w_src = {"naturalness": 0.35, "acoustic": 0.25, "intelligibility": 0.10, "stability": 0.30}
    else:
        w_src = {k: float(cfg_w.get(k, 0.25)) for k, _, _ in DIM_COLS}
    s = sum(max(0.0, v) for v in w_src.values()) or 1.0
    w_norm = {k: round(max(0.0, v) / s, 4) for k, v in w_src.items()}
    w0 = np.array([w_norm[k] for k, _, _ in DIM_COLS], dtype=np.float64)
    return w0, w_norm, is_singing


def _resolve_bottleneck_max(cfg: Optional[dict], rec: Optional[dict] = None) -> float:
    """Resolve effective non-compensatory bottleneck drag cap matching vc_eval.scoring.compute_scores."""
    c = cfg if isinstance(cfg, dict) else {}
    ra_cfg = c.get("rank_alignment", {}) if isinstance(c.get("rank_alignment"), dict) else {}
    pen_cfg = c.get("penalties", {}) if isinstance(c.get("penalties"), dict) else {}
    if not bool(ra_cfg.get("enabled", True)) or not bool(pen_cfg.get("enabled", True)):
        return 0.0
    if isinstance(rec, dict):
        pb = rec.get("dsp_penalty_breakdown")
        if isinstance(pb, dict) and pb.get("enabled") is False:
            return 0.0
    return max(0.0, float(ra_cfg.get("bottleneck_pull_max", 0.28)))


def _compute_record_total(
    rec: dict,
    wv: np.ndarray,
    dim_overrides: Optional[Dict[str, Optional[float]]] = None,
    cfg: Optional[dict] = None,
) -> float:
    """Compute record total score from DIM_COLS + optional overrides, bottleneck drag & De-ID gate cap."""
    parts: List[Tuple[float, float]] = []
    for idx, (k, col, _) in enumerate(DIM_COLS):
        val = dim_overrides.get(k) if (dim_overrides is not None and k in dim_overrides) else rec.get(col)
        if val is not None and not pd.isna(val):
            parts.append((float(wv[idx]), float(val)))
    w_tot = sum(w for w, _ in parts)
    raw = (sum(w * v for w, v in parts) / w_tot) if w_tot > 0 else float(rec.get("total_score") or 3.0)
    raw = round(raw, 4)

    # Mirror vc_eval.scoring.compute_scores() non-compensatory bottleneck drag
    b_max = _resolve_bottleneck_max(cfg, rec)
    if b_max > 0.0 and not bool(rec.get("is_source", False)) and len(parts) >= 2:
        active_vals = [v for w, v in parts if w > 0.0]
        if len(active_vals) >= 2:
            b_val = min(active_vals)
            b_gap = raw - b_val
            if b_val < 2.45 and b_gap >= 0.85:
                sev_floor = min(1.0, (2.45 - b_val) / 1.45 * 1.15)
                sev_gap = min(1.0, (b_gap - 0.55) / 0.95)
                b_drag = round(min(b_max, b_max * sev_floor * sev_gap), 4)
                raw = round(max(1.0, raw - b_drag), 4)

    cap = rec.get("dsp_deid_gate_cap")
    if cap is not None and not pd.isna(cap):
        raw = min(raw, float(cap))
    return round(float(np.clip(raw, 1.0, 5.0)), 4)


def _group_aggregate(
    parts: List[Tuple[float, Optional[float]]],
    group_key: str,
    cfg: Optional[dict],
) -> Optional[float]:
    from vc_eval.scoring import _robust_weighted_avg, _weighted_avg

    ra_cfg = (cfg or {}).get("rank_alignment", {}) if isinstance(cfg, dict) else {}
    if bool(ra_cfg.get("enabled", True)) and group_key in ("naturalness", "acoustic"):
        return _robust_weighted_avg(
            parts,
            outlier_dampen_threshold=float(ra_cfg.get("outlier_dampen_threshold", 0.85)),
            outlier_peer_spread=float(ra_cfg.get("outlier_peer_spread", 0.45)),
            outlier_weight_scale=float(ra_cfg.get("outlier_weight_scale", 0.35)),
        )
    return _weighted_avg(parts)


def diagnose_rank_disagreements(
    votes: Iterable[Any],
    eval_records: List[Any],
    cfg: Optional[dict] = None,
) -> Dict[str, Any]:
    """Pinpoint human-vs-machine rank inversions, attribute dimensions/engines/penalties, and run LOEO ablation."""
    from vc_eval.engines import get_score_columns
    from vc_eval.scoring import _merge_singing_subweights

    norm_votes = _normalize_votes(votes)
    norm_recs = [_normalize_eval_record(r) for r in (eval_records or [])]
    lookup = _build_lookup(norm_recs)
    w0, w0_dict, is_singing = _resolve_base_weights(cfg)
    c = cfg if isinstance(cfg, dict) else {}
    tot_margin = float(c.get("pairwise", {}).get("total_tie_margin", 0.04))

    matched_votes: List[Tuple[str, str, str]] = []
    matched_recs: Dict[str, dict] = {}
    for sa, sb, w_up in norm_votes:
        ra = lookup.get(sa) or lookup.get(Path(sa).name)
        rb = lookup.get(sb) or lookup.get(Path(sb).name)
        if ra is None or rb is None:
            continue
        na = str(ra.get("name") or sa)
        nb = str(rb.get("name") or sb)
        matched_votes.append((na, nb, w_up))
        matched_recs[na] = ra
        matched_recs[nb] = rb

    if not matched_votes:
        return {
            "ok": True,
            "matched_pairs": 0,
            "sample_count": 0,
            "baseline_kendall_tau": 0.0,
            "baseline_spearman_rho": 0.0,
            "baseline_pairwise_agreement_pct": 0.0,
            "inversion_count": 0,
            "inversions": [],
            "dimension_attribution_summary": {},
            "penalty_attribution_summary": {},
            "leave_one_engine_out": [],
            "harmful_engines": [],
        }

    bt = fit_bradley_terry_elo(matched_votes, n_bootstrap=0, seed=42)
    elo_map = bt["elo_map"]
    sample_names = sorted(matched_recs.keys())
    human_vec = [elo_map.get(nm, 1500.0) for nm in sample_names]

    machine_scores: Dict[str, float] = {}
    for nm in sample_names:
        rec = matched_recs[nm]
        ts = rec.get("total_score")
        machine_scores[nm] = round(float(ts), 4) if (ts is not None and not pd.isna(ts)) else _compute_record_total(rec, w0, cfg=c)

    def _pairwise_acc(scores_map: Dict[str, float]) -> float:
        hits = 0
        dec = 0
        for na, nb, wu in matched_votes:
            if wu == "TIE":
                continue
            dec += 1
            diff = scores_map[na] - scores_map[nb]
            if (wu == "A" and diff > 0.0) or (wu == "B" and diff < 0.0):
                hits += 1
        return round((hits / dec * 100.0) if dec > 0 else 100.0, 2)

    base_pairwise_acc = _pairwise_acc(machine_scores)
    base_corr = compute_rank_correlations([machine_scores[nm] for nm in sample_names], human_vec)
    base_ktau = float(base_corr["ktau"])
    base_srcc = float(base_corr["srcc"])

    score_cols = get_score_columns()
    dim_inversion_counts: Dict[str, int] = defaultdict(int)
    pen_inversion_counts: Dict[str, int] = defaultdict(int)
    inversions: List[Dict[str, Any]] = []

    pen_keys_check = (
        "bw_pen", "mud_pen", "wet_pen", "boom_pen", "f0_pen", "bak_pen",
        "peak_pen", "clip_pen", "pump_pen", "cpps_pen", "edge_pen",
        "local_pen", "sing_pen", "metal_pen", "pitch_break_pen",
        "formant_pen", "click_pen", "coincidence_penalty", "bottleneck_drag",
    )

    for na, nb, wu in matched_votes:
        if wu == "TIE":
            continue
        win_nm, lose_nm = (na, nb) if wu == "A" else (nb, na)
        s_win, s_lose = machine_scores[win_nm], machine_scores[lose_nm]
        if s_win > s_lose:
            continue

        r_win, r_lose = matched_recs[win_nm], matched_recs[lose_nm]
        # Attribute dimensions pushing loser >= winner
        dim_contribs: List[Tuple[float, str, float, float]] = []
        dim_deltas: Dict[str, float] = {}
        for idx, (dk, dcol, _dlbl) in enumerate(DIM_COLS):
            vw, vl = r_win.get(dcol), r_lose.get(dcol)
            if vw is not None and vl is not None and not pd.isna(vw) and not pd.isna(vl):
                delta = round(float(vl) - float(vw), 4)  # positive = favors human loser
                dim_deltas[dk] = delta
                if delta > 0:
                    dim_contribs.append((float(w0[idx]) * delta, dk, float(vw), float(vl)))
        dim_contribs.sort(key=lambda x: (-x[0], x[1]))
        resp_dim = dim_contribs[0][1] if dim_contribs else None
        if resp_dim:
            dim_inversion_counts[resp_dim] += 1

        # Attribute sub-engines pushing loser > winner
        eng_contribs: List[Dict[str, Any]] = []
        for col in score_cols:
            ek = f"eng_{col.key}"
            vw, vl = r_win.get(ek), r_lose.get(ek)
            if vw is not None and vl is not None and not pd.isna(vw) and not pd.isna(vl):
                ed = round(float(vl) - float(vw), 4)
                if ed > 0.05:
                    eng_contribs.append({
                        "engine": col.key,
                        "header": col.header,
                        "group": col.group,
                        "human_winner_score": round(float(vw), 4),
                        "human_loser_score": round(float(vl), 4),
                        "loser_advantage": ed,
                    })
        eng_contribs.sort(key=lambda x: (-x["loser_advantage"], x["engine"]))

        # Attribute penalties / De-ID gate that hit human winner harder than loser
        resp_pens: List[Dict[str, Any]] = []
        pb_win = r_win.get("dsp_penalty_breakdown") if isinstance(r_win.get("dsp_penalty_breakdown"), dict) else {}
        pb_lose = r_lose.get("dsp_penalty_breakdown") if isinstance(r_lose.get("dsp_penalty_breakdown"), dict) else {}
        for pk in pen_keys_check:
            pw = float(pb_win.get(pk) or 0.0)
            pl = float(pb_lose.get(pk) or 0.0)
            if pw - pl > 0.02:
                resp_pens.append({"penalty": pk, "winner_pen": round(pw, 4), "loser_pen": round(pl, 4), "delta": round(pw - pl, 4)})
                pen_inversion_counts[pk] += 1
        cap_win = r_win.get("dsp_deid_gate_cap")
        cap_lose = r_lose.get("dsp_deid_gate_cap")
        if cap_win is not None and (cap_lose is None or float(cap_win) < float(cap_lose)):
            resp_pens.append({"penalty": "deid_gate_cap", "winner_cap": float(cap_win), "loser_cap": cap_lose, "delta": 1.0})
            pen_inversion_counts["deid_gate_cap"] += 1
        resp_pens.sort(key=lambda x: (-x["delta"], x["penalty"]))

        inversions.append({
            "human_winner": win_nm,
            "human_loser": lose_nm,
            "winner_score": s_win,
            "loser_score": s_lose,
            "score_gap": round(s_lose - s_win, 4),
            "severe_inversion": bool((s_lose - s_win) > tot_margin),
            "responsible_dimension": resp_dim,
            "dimension_deltas": dim_deltas,
            "responsible_engines": eng_contribs[:5],
            "responsible_penalties": resp_pens[:5],
        })

    inversions.sort(key=lambda x: (-x["score_gap"], x["human_winner"], x["human_loser"]))

    # Leave-One-Engine-Out (LOEO) ablation for Kendall tau & pairwise agreement deltas
    sw = dict(c.get("sub_weights", {}))
    if is_singing:
        _merge_singing_subweights(sw, c)

    cols_by_group: Dict[str, List[Any]] = defaultdict(list)
    for col in score_cols:
        cols_by_group[col.group].append(col)

    present_cols = [
        col for col in score_cols
        if sum(
            1 for nm in sample_names
            if matched_recs[nm].get(f"eng_{col.key}") is not None and not pd.isna(matched_recs[nm].get(f"eng_{col.key}"))
        ) >= 2
    ]

    def _raw_group_for_rec(rec: dict, grp: str, skip_key: Optional[str] = None) -> Optional[float]:
        parts: List[Tuple[float, Optional[float]]] = []
        for col in cols_by_group.get(grp, []):
            if skip_key is not None and col.key == skip_key:
                continue
            val = rec.get(f"eng_{col.key}")
            if val is None or pd.isna(val):
                continue
            sub_w = float(sw.get(col.sub_weight_key, col.default_sub_weight))
            parts.append((sub_w, float(val)))
        return _group_aggregate(parts, grp, c)

    loo_rows: List[Dict[str, Any]] = []
    for drop_col in present_cols:
        grp = drop_col.group
        g3_asr_w = 0.35 if is_singing else 0.60
        loo_scores: Dict[str, float] = {}
        for nm in sample_names:
            rec = matched_recs[nm]
            if rec.get(f"eng_{drop_col.key}") is None or pd.isna(rec.get(f"eng_{drop_col.key}")):
                loo_scores[nm] = machine_scores[nm]
                continue
            full_raw = _raw_group_for_rec(rec, grp, skip_key=None)
            drop_raw = _raw_group_for_rec(rec, grp, skip_key=drop_col.key)
            base_dim = rec.get(f"dim_{grp}")
            if drop_raw is None:
                # No remaining engines in this group -> omit group from weighted total
                loo_scores[nm] = _compute_record_total(rec, w0, dim_overrides={grp: None}, cfg=c)
            elif base_dim is not None and not pd.isna(base_dim) and full_raw is not None:
                scale_f = g3_asr_w if grp == "intelligibility" else 1.0
                new_dim = float(np.clip(float(base_dim) + scale_f * (drop_raw - full_raw), 1.0, 5.0))
                loo_scores[nm] = _compute_record_total(rec, w0, dim_overrides={grp: new_dim}, cfg=c)
            else:
                loo_scores[nm] = _compute_record_total(rec, w0, dim_overrides={grp: drop_raw}, cfg=c)

        loo_acc = _pairwise_acc(loo_scores)
        loo_corr = compute_rank_correlations([loo_scores[nm] for nm in sample_names], human_vec)
        loo_rows.append({
            "engine": drop_col.key,
            "header": drop_col.header,
            "group": grp,
            "loo_kendall_tau": loo_corr["ktau"],
            "ktau_delta": round(float(loo_corr["ktau"]) - base_ktau, 4),
            "loo_spearman_rho": loo_corr["srcc"],
            "loo_pairwise_agreement_pct": loo_acc,
            "pairwise_delta_pct": round(loo_acc - base_pairwise_acc, 2),
        })

    loo_rows.sort(key=lambda x: (-x["pairwise_delta_pct"], -x["ktau_delta"], x["engine"]))
    harmful = [r for r in loo_rows if r["pairwise_delta_pct"] > 0.0 or r["ktau_delta"] > 0.01]

    return {
        "ok": True,
        "matched_pairs": len(matched_votes),
        "sample_count": len(sample_names),
        "weights_used": w0_dict,
        "baseline_kendall_tau": base_ktau,
        "baseline_spearman_rho": base_srcc,
        "baseline_pairwise_agreement_pct": base_pairwise_acc,
        "inversion_count": len(inversions),
        "inversions": inversions,
        "dimension_attribution_summary": dict(sorted(dim_inversion_counts.items())),
        "penalty_attribution_summary": dict(sorted(pen_inversion_counts.items())),
        "leave_one_engine_out": loo_rows,
        "harmful_engines": harmful,
    }


def _fit_perceptual_weights_with_rank_loss(
    X: np.ndarray,
    y: np.ndarray,
    w0: np.ndarray,
    D_samples: Optional[np.ndarray] = None,
    M_samples: Optional[np.ndarray] = None,
    caps_samples: Optional[np.ndarray] = None,
    human_elo: Optional[np.ndarray] = None,
    reg_lambda: float = 0.08,
    pair_indices: Optional[List[Tuple[int, int]]] = None,
    rank_sample_idxs: Optional[List[int]] = None,
    bottleneck_max_samples: Optional[np.ndarray] = None,
    sample_weights: Optional[np.ndarray] = None,
) -> np.ndarray:
    """Optimize 4-group simplex weights with pairwise margin + smooth rank-correlation + L2 shrinkage."""
    non_tie = y != 0
    if np.sum(non_tie) < 2:
        return w0.copy()
    X_fit, y_fit = X[non_tie], y[non_tie]
    tie_mask = y == 0
    X_tie = X[tie_mask] if np.any(tie_mask) else None
    sw_all = (
        np.asarray(sample_weights, dtype=np.float64)
        if (sample_weights is not None and len(sample_weights) == len(y))
        else np.ones(len(y), dtype=np.float64)
    )
    sw_nt = np.maximum(1e-6, sw_all[non_tie])
    sw_nt_sum = float(np.sum(sw_nt))
    sw_tie = np.maximum(1e-6, sw_all[tie_mask]) if np.any(tie_mask) else None
    sw_tie_sum = float(np.sum(sw_tie)) if sw_tie is not None else 1.0

    use_prod_pairs = (
        pair_indices is not None
        and len(pair_indices) == len(y)
        and D_samples is not None
        and M_samples is not None
    )
    pair_a_nt = np.array([pair_indices[i][0] for i in np.flatnonzero(non_tie)], dtype=np.int64) if use_prod_pairs else None
    pair_b_nt = np.array([pair_indices[i][1] for i in np.flatnonzero(non_tie)], dtype=np.int64) if use_prod_pairs else None
    pair_a_t = np.array([pair_indices[i][0] for i in np.flatnonzero(tie_mask)], dtype=np.int64) if (use_prod_pairs and np.any(tie_mask)) else None
    pair_b_t = np.array([pair_indices[i][1] for i in np.flatnonzero(tie_mask)], dtype=np.int64) if (use_prod_pairs and np.any(tie_mask)) else None
    rank_idx_arr = np.array(rank_sample_idxs, dtype=np.int64) if rank_sample_idxs is not None else None

    rank_pairs: List[Tuple[int, int]] = []
    use_rank = (
        D_samples is not None
        and M_samples is not None
        and human_elo is not None
        and len(human_elo) >= 3
        and float(np.std(human_elo)) > 1e-9
    )
    if use_rank and human_elo is not None:
        for i in range(len(human_elo)):
            for j in range(i + 1, len(human_elo)):
                if human_elo[i] > human_elo[j] + 1e-6:
                    rank_pairs.append((i, j))
                elif human_elo[j] > human_elo[i] + 1e-6:
                    rank_pairs.append((j, i))
        h_centered = human_elo - float(np.mean(human_elo))
        h_norm = float(np.linalg.norm(h_centered)) + 1e-9
    else:
        h_centered = np.zeros(0, dtype=np.float64)
        h_norm = 1.0

    def _sample_scores(w: np.ndarray) -> np.ndarray:
        assert D_samples is not None and M_samples is not None
        num = (D_samples * M_samples) @ w
        den = np.maximum(1e-6, M_samples @ w)
        s = num / den
        if bottleneck_max_samples is not None and np.any(bottleneck_max_samples > 0.0):
            active_mask = (M_samples > 0.5) & (w[None, :] > 0.0)
            active_cnt = np.sum(active_mask, axis=1)
            masked_d = np.where(active_mask, D_samples, np.inf)
            b_val = np.min(masked_d, axis=1)
            b_gap = s - b_val
            elig = (bottleneck_max_samples > 0.0) & (active_cnt >= 2) & (b_val < 2.45) & (b_gap >= 0.85)
            if np.any(elig):
                sev_floor = np.clip((2.45 - b_val) / 1.45 * 1.15, 0.0, 1.0)
                sev_gap = np.clip((b_gap - 0.55) / 0.95, 0.0, 1.0)
                drag = np.where(elig, np.minimum(bottleneck_max_samples, bottleneck_max_samples * sev_floor * sev_gap), 0.0)
                s = np.maximum(1.0, s - drag)
        if caps_samples is not None:
            s = np.minimum(s, caps_samples)
        return s

    def loss_fn(w: np.ndarray) -> float:
        s_all = _sample_scores(w) if (use_prod_pairs or (use_rank and rank_pairs)) else None

        # 1. Pairwise margin logistic loss (uses full production scoring with missing-dim renorm & De-ID caps)
        if use_prod_pairs and s_all is not None and pair_a_nt is not None and pair_b_nt is not None:
            diffs_nt = s_all[pair_a_nt] - s_all[pair_b_nt]
            logits = (y_fit * diffs_nt - 0.04) * 5.0
            loss = float(np.sum(sw_nt * np.logaddexp(0.0, -logits)) / sw_nt_sum)
            if pair_a_t is not None and pair_b_t is not None and len(pair_a_t) > 0 and sw_tie is not None:
                tie_diffs = np.abs(s_all[pair_a_t] - s_all[pair_b_t]) * 4.0
                loss += 0.35 * float(np.sum(sw_tie * np.logaddexp(0.0, tie_diffs - 0.5)) / sw_tie_sum)
        else:
            logits = (y_fit * (X_fit @ w) - 0.04) * 5.0
            loss = float(np.sum(sw_nt * np.logaddexp(0.0, -logits)) / sw_nt_sum)
            if X_tie is not None and len(X_tie) > 0 and sw_tie is not None:
                tie_diffs = np.abs(X_tie @ w) * 4.0
                loss += 0.35 * float(np.sum(sw_tie * np.logaddexp(0.0, tie_diffs - 0.5)) / sw_tie_sum)

        # 2. Smooth rank-concordance + correlation loss against human Elo
        if use_rank and rank_pairs and s_all is not None:
            s = s_all[rank_idx_arr] if rank_idx_arr is not None else s_all
            diffs_r = np.array([s[i] - s[j] for i, j in rank_pairs], dtype=np.float64)
            loss += 0.55 * float(np.mean(np.logaddexp(0.0, -(diffs_r - 0.03) * 4.5)))
            s_c = s - float(np.mean(s))
            s_norm = float(np.linalg.norm(s_c)) + 1e-9
            corr = float(np.dot(s_c, h_centered) / (s_norm * h_norm))
            loss += 0.35 * (1.0 - corr)

        # 3. L2 shrinkage toward prior w0
        loss += float(reg_lambda) * float(np.sum((w - w0) ** 2))
        return loss

    res = minimize(
        loss_fn,
        w0,
        method="SLSQP",
        bounds=[(0.05, 0.55)] * len(DIM_COLS),
        constraints={"type": "eq", "fun": lambda w: np.sum(w) - 1.0},
    )
    return _project_simplex_bounded(res.x if np.all(np.isfinite(res.x)) else w0, lo=0.05, hi=0.55, decimals=3)


def optimize_perceptual_rank_profile(
    votes: Iterable[Any],
    eval_records: List[Any],
    cfg: Optional[dict] = None,
    l2_lambda: float = 0.08,
    margin_scale: float = 25.0,
) -> Dict[str, Any]:
    """Optimize 4-group weights with pairwise margin + Kendall/Spearman rank loss, L2 shrinkage & Group-CV gate."""
    rich_votes = parse_rich_votes(votes)
    norm_recs = [_normalize_eval_record(r) for r in (eval_records or [])]
    lookup = _build_lookup(norm_recs)
    w0, old_weights, is_singing = _resolve_base_weights(cfg)

    X_rows: List[List[float]] = []
    ys: List[int] = []
    cv_groups: List[str] = []
    cv_explicit_flags: List[bool] = []
    cv_intra_flags: List[bool] = []
    margins: List[Optional[float]] = []
    base_weights: List[float] = []
    matched_votes: List[Tuple[str, str, str]] = []
    matched_recs: Dict[str, dict] = {}

    for vd in rich_votes:
        sa, sb, w_up = vd["a"], vd["b"], vd["winner"]
        ra = lookup.get(sa) or lookup.get(Path(sa).name)
        rb = lookup.get(sb) or lookup.get(Path(sb).name)
        if ra is None or rb is None:
            continue
        na = str(ra.get("name") or sa)
        nb = str(rb.get("name") or sb)
        ys.append(1 if w_up == "A" else (-1 if w_up == "B" else 0))
        row_d: List[float] = []
        for _, col, _ in DIM_COLS:
            va_r, vb_r = ra.get(col), rb.get(col)
            if va_r is not None and not pd.isna(va_r) and vb_r is not None and not pd.isna(vb_r):
                row_d.append(float(va_r) - float(vb_r))
            else:
                row_d.append(0.0)
        X_rows.append(row_d)
        matched_votes.append((na, nb, w_up))
        gk, is_exp, is_intra = _infer_pair_group(vd, ra, rb, na, nb)
        cv_groups.append(gk)
        cv_explicit_flags.append(is_exp)
        cv_intra_flags.append(is_intra)
        margins.append(vd.get("margin"))
        base_weights.append(float(vd.get("weight", 1.0)))
        matched_recs[na] = ra
        matched_recs[nb] = rb

    if not X_rows:
        raise ValueError("No matched vote/evaluation pairs found for perceptual rank optimization.")

    X = np.array(X_rows, dtype=np.float64)
    y = np.array(ys, dtype=np.int64)
    sample_weights = compute_pair_confidence_weights(margins, base_weights=base_weights, margin_scale=margin_scale)
    margin_weighted = any(m is not None for m in margins)
    cv_split_mode = "prompt_speaker_group" if any(cv_explicit_flags) else "pair_disjoint"
    bt = fit_bradley_terry_elo(matched_votes, n_bootstrap=0, seed=42, pair_weights=sample_weights.tolist())
    elo_map = bt["elo_map"]
    sample_names = sorted(matched_recs.keys())
    human_elo = np.array([elo_map.get(nm, 1500.0) for nm in sample_names], dtype=np.float64)

    D_samples = np.zeros((len(sample_names), len(DIM_COLS)), dtype=np.float64)
    M_samples = np.zeros((len(sample_names), len(DIM_COLS)), dtype=np.float64)
    caps_samples = np.full(len(sample_names), 5.0, dtype=np.float64)
    bmax_samples = np.zeros(len(sample_names), dtype=np.float64)
    for si, nm in enumerate(sample_names):
        rec = matched_recs[nm]
        for di, (_k, col, _lbl) in enumerate(DIM_COLS):
            v = rec.get(col)
            if v is not None and not pd.isna(v):
                D_samples[si, di] = float(v)
                M_samples[si, di] = 1.0
        cap = rec.get("dsp_deid_gate_cap")
        if cap is not None and not pd.isna(cap):
            caps_samples[si] = float(cap)
        if not bool(rec.get("is_source", False)):
            bmax_samples[si] = _resolve_bottleneck_max(cfg, rec)

    sample_idx_map = {nm: si for si, nm in enumerate(sample_names)}
    all_pair_indices = [(sample_idx_map[na], sample_idx_map[nb]) for na, nb, _wu in matched_votes]

    w_opt = _fit_perceptual_weights_with_rank_loss(
        X, y, w0,
        D_samples=D_samples, M_samples=M_samples, caps_samples=caps_samples,
        human_elo=human_elo, reg_lambda=float(l2_lambda),
        pair_indices=all_pair_indices,
        bottleneck_max_samples=bmax_samples,
        sample_weights=sample_weights,
    )

    def _eval_profile(wv: np.ndarray) -> Dict[str, Any]:
        scores = [_compute_record_total(matched_recs[nm], wv, cfg=cfg) for nm in sample_names]
        s_map = {nm: sc for nm, sc in zip(sample_names, scores)}
        dec_margins = [
            (s_map[na] - s_map[nb]) if wu == "A" else (s_map[nb] - s_map[na])
            for na, nb, wu in matched_votes
            if wu != "TIE"
        ]
        dec_hits = sum(1 for m in dec_margins if m > 0.0)
        pair_acc = round((dec_hits / len(dec_margins) * 100.0) if dec_margins else 100.0, 2)
        corr = compute_rank_correlations(scores, list(human_elo))
        return {
            "pairwise_agreement_pct": pair_acc,
            "kendall_tau": corr["ktau"],
            "spearman_rho": corr["srcc"],
            "pearson_lcc": corr["lcc"],
            "mean_pairwise_margin": round(float(np.mean(dec_margins)) if dec_margins else 0.0, 4),
        }

    before_stats = _eval_profile(w0)
    after_stats = _eval_profile(w_opt)

    # Group-CV anti-overfitting gate (strictly out-of-fold; requires >=6 decisive votes across >=4 distinct pairs)
    uniq_g = sorted(set(cv_groups))
    n_groups = len(uniq_g)
    n_decisive = int(np.sum(y != 0))
    n_dec_groups = len({g for g, yv in zip(cv_groups, y) if yv != 0})
    n_folds = n_groups if n_groups <= 25 else 5
    cv_blocked_reason: Optional[str] = None
    if len(y) < 3 or n_decisive < 2 or n_groups < 2:
        cv_before_acc = before_stats["pairwise_agreement_pct"]
        cv_after_acc = after_stats["pairwise_agreement_pct"]
        macro_cv_before_acc = cv_before_acc
        macro_cv_after_acc = cv_after_acc
        intra_cv_before_acc = None
        intra_cv_after_acc = None
        inter_cv_before_acc = None
        inter_cv_after_acc = None
        cv_ktau_before = before_stats["kendall_tau"]
        cv_ktau_after = after_stats["kendall_tau"]
        cv_srcc_before = before_stats["spearman_rho"]
        cv_srcc_after = after_stats["spearman_rho"]
        promoted = False
        cv_blocked_reason = "Insufficient distinct comparison groups for Group-CV gate"
    else:
        grp_to_fold = {g: (gi % n_folds) for gi, g in enumerate(uniq_g)}
        fold_ids = np.array([grp_to_fold[g] for g in cv_groups], dtype=np.int64)
        before_hits_list: List[bool] = []
        after_hits_list: List[bool] = []
        hit_groups: List[str] = []
        intra_b: List[bool] = []
        intra_a: List[bool] = []
        inter_b: List[bool] = []
        inter_a: List[bool] = []
        oof_b: List[float] = []
        oof_a: List[float] = []
        oof_y: List[float] = []

        for fold in range(n_folds):
            val_m = fold_ids == fold
            trn_m = ~val_m
            if not np.any(val_m) or not np.any(trn_m):
                continue
            trn_idxs = np.flatnonzero(trn_m)
            trn_votes = [matched_votes[idx] for idx in trn_idxs]
            trn_pair_indices = [all_pair_indices[idx] for idx in trn_idxs]
            trn_weights = sample_weights[trn_m]
            bt_f = fit_bradley_terry_elo(trn_votes, n_bootstrap=0, seed=42, pair_weights=trn_weights.tolist())
            # Only include samples actually observed in training fold votes so unseen validation
            # samples are never assigned a bogus Elo=1500 anchor in rank loss.
            trn_elo_map = bt_f["elo_map"]
            trn_sample_idxs = [si for si, nm in enumerate(sample_names) if nm in trn_elo_map]
            if len(trn_sample_idxs) >= 3:
                h_trn = np.array([trn_elo_map[sample_names[si]] for si in trn_sample_idxs], dtype=np.float64)
                rank_idxs_trn: Optional[List[int]] = trn_sample_idxs
            else:
                h_trn = None
                rank_idxs_trn = None
            w_fold = _fit_perceptual_weights_with_rank_loss(
                X[trn_m], y[trn_m], w0,
                D_samples=D_samples, M_samples=M_samples, caps_samples=caps_samples,
                human_elo=h_trn, reg_lambda=float(l2_lambda),
                pair_indices=trn_pair_indices,
                rank_sample_idxs=rank_idxs_trn,
                bottleneck_max_samples=bmax_samples,
                sample_weights=trn_weights,
            )
            for idx in np.flatnonzero(val_m):
                if y[idx] == 0:
                    continue
                na, nb, _wu = matched_votes[idx]
                ra_v, rb_v = matched_recs[na], matched_recs[nb]
                # Use full production scoring (with missing-dim renormalization, bottleneck drag & De-ID gate cap)
                s0 = _compute_record_total(ra_v, w0, cfg=cfg) - _compute_record_total(rb_v, w0, cfg=cfg)
                s1 = _compute_record_total(ra_v, w_fold, cfg=cfg) - _compute_record_total(rb_v, w_fold, cfg=cfg)
                oof_b.append(s0)
                oof_a.append(s1)
                oof_y.append(float(y[idx]))
                h0 = bool((s0 > 0.0 and y[idx] > 0) or (s0 < 0.0 and y[idx] < 0))
                h1 = bool((s1 > 0.0 and y[idx] > 0) or (s1 < 0.0 and y[idx] < 0))
                before_hits_list.append(h0)
                after_hits_list.append(h1)
                hit_groups.append(cv_groups[idx])
                if any(cv_explicit_flags):
                    if cv_intra_flags[idx]:
                        intra_b.append(h0)
                        intra_a.append(h1)
                    else:
                        inter_b.append(h0)
                        inter_a.append(h1)

        total_dec = len(before_hits_list)
        cv_before_acc = round((sum(before_hits_list) / total_dec * 100.0) if total_dec > 0 else 100.0, 2)
        cv_after_acc = round((sum(after_hits_list) / total_dec * 100.0) if total_dec > 0 else 100.0, 2)
        macro_cv_before_acc = _compute_group_macro_acc(before_hits_list, hit_groups)
        macro_cv_after_acc = _compute_group_macro_acc(after_hits_list, hit_groups)
        intra_cv_before_acc = round(sum(intra_b) / len(intra_b) * 100.0, 1) if intra_b else None
        intra_cv_after_acc = round(sum(intra_a) / len(intra_a) * 100.0, 1) if intra_a else None
        inter_cv_before_acc = round(sum(inter_b) / len(inter_b) * 100.0, 1) if inter_b else None
        inter_cv_after_acc = round(sum(inter_a) / len(inter_a) * 100.0, 1) if inter_a else None
        c_oof_b = _symmetrized_oof_rank_correlations(oof_b, oof_y)
        c_oof_a = _symmetrized_oof_rank_correlations(oof_a, oof_y)
        cv_ktau_before, cv_ktau_after = c_oof_b["ktau"], c_oof_a["ktau"]
        cv_srcc_before, cv_srcc_after = c_oof_b["srcc"], c_oof_a["srcc"]
        oof_margin_before = float(np.mean([d * yv for d, yv in zip(oof_b, oof_y)])) if oof_b else 0.0
        oof_margin_after = float(np.mean([d * yv for d, yv in zip(oof_a, oof_y)])) if oof_a else 0.0

        oof_corr_gain = (cv_ktau_after + cv_srcc_after) - (cv_ktau_before + cv_srcc_before)
        if n_decisive < MIN_PROMOTION_DECISIVE_PAIRS or n_dec_groups < MIN_PROMOTION_GROUPS:
            promoted = False
            cv_blocked_reason = (
                f"Insufficient decisive pairs/groups for auto-promotion "
                f"(decisive={n_decisive} < {MIN_PROMOTION_DECISIVE_PAIRS} or groups={n_dec_groups} < {MIN_PROMOTION_GROUPS})"
            )
        elif cv_after_acc < cv_before_acc:
            promoted = False
            cv_blocked_reason = f"Group-CV agreement regressed ({cv_before_acc:.1f}% -> {cv_after_acc:.1f}%)"
        elif cv_split_mode == "prompt_speaker_group" and macro_cv_after_acc < macro_cv_before_acc - 0.5:
            promoted = False
            cv_blocked_reason = f"Macro group CV regressed ({macro_cv_before_acc:.1f}% -> {macro_cv_after_acc:.1f}%)"
        elif (cv_after_acc > cv_before_acc + 0.5) or (
            cv_after_acc >= cv_before_acc
            and (
                oof_corr_gain > 0.015
                or (oof_margin_after > oof_margin_before + 0.015 and oof_corr_gain >= -0.005)
            )
        ):
            promoted = True
        else:
            promoted = False
            cv_blocked_reason = "No significant Group-CV perceptual rank improvement over current weights"

    new_weights = {k: round(float(v), 4) for (k, _, _), v in zip(DIM_COLS, w_opt)}
    weight_deltas = {k: round(new_weights[k] - old_weights[k], 4) for k, _, _ in DIM_COLS}

    top_shift_k = max(weight_deltas.keys(), key=lambda k: abs(weight_deltas[k]))
    explanation = (
        f"Mode={'singing' if is_singing else 'speech'}, L2={l2_lambda:.2f}, Group-CV({n_folds} folds): "
        f"pairwise {before_stats['pairwise_agreement_pct']:.1f}%->{after_stats['pairwise_agreement_pct']:.1f}%, "
        f"tau {before_stats['kendall_tau']:.3f}->{after_stats['kendall_tau']:.3f}, "
        f"rho {before_stats['spearman_rho']:.3f}->{after_stats['spearman_rho']:.3f}; "
        f"largest weight shift {top_shift_k} ({weight_deltas[top_shift_k]:+.3f}); "
        f"promoted={promoted}" + (f" ({cv_blocked_reason})" if cv_blocked_reason else "")
    )

    return {
        "ok": True,
        "matched_pairs": int(len(y)),
        "sample_count": len(sample_names),
        "old_weights": old_weights,
        "new_weights": new_weights,
        "weight_deltas": weight_deltas,
        "before": before_stats,
        "after": after_stats,
        "cv_gate": {
            "n_folds": n_folds,
            "cv_split_mode": cv_split_mode,
            "cv_before_acc": cv_before_acc,
            "cv_after_acc": cv_after_acc,
            "macro_cv_before_acc": macro_cv_before_acc,
            "macro_cv_after_acc": macro_cv_after_acc,
            "intra_cv_before_acc": intra_cv_before_acc,
            "intra_cv_after_acc": intra_cv_after_acc,
            "inter_cv_before_acc": inter_cv_before_acc,
            "inter_cv_after_acc": inter_cv_after_acc,
            "margin_weighted": margin_weighted,
            "cv_ktau_before": cv_ktau_before,
            "cv_ktau_after": cv_ktau_after,
            "cv_srcc_before": cv_srcc_before,
            "cv_srcc_after": cv_srcc_after,
            "l2_lambda": float(l2_lambda),
            "promoted": promoted,
            "blocked_reason": cv_blocked_reason,
        },
        "promoted": promoted,
        "explanation": explanation,
    }
