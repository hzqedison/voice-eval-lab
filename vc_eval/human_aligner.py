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
) -> np.ndarray:
    """Solve ML Davidson Bradley-Terry latent strengths theta (component zero-centered) with tie parameter nu."""
    if n_items <= 1 or not pair_indices:
        return np.zeros(n_items, dtype=np.float64)

    has_ties = any(w == "TIE" for _, _, w in pair_indices)
    comps = components if components is not None else _find_connected_components(n_items, pair_indices)

    def nll(params: np.ndarray) -> float:
        theta = params[:n_items]
        eta = float(np.clip(params[n_items], -4.0, 3.0)) if has_ties else -30.0
        # Mild zero-mean Gaussian prior prevents divergence when an item is unbeaten
        loss = 0.02 * float(np.sum(theta * theta))
        if has_ties:
            loss += 0.01 * eta * eta
        for ia, ib, w in pair_indices:
            d = float(np.clip(theta[ia] - theta[ib], -12.0, 12.0))
            half_d = 0.5 * d
            if has_ties:
                log_z = float(np.logaddexp(np.logaddexp(half_d, -half_d), eta))
                if w == "A":
                    loss += log_z - half_d
                elif w == "B":
                    loss += log_z + half_d
                else:  # Davidson tie likelihood P(TIE) = exp(eta) / Z
                    loss += log_z - eta
            else:
                log_z = float(np.logaddexp(0.0, d))
                if w == "A":
                    loss += log_z - d
                else:
                    loss += log_z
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
) -> Dict[str, Any]:
    """Convert pairwise A/B/TIE listening votes into a Davidson Bradley-Terry Elo ranking with cluster-aware 95% CIs."""
    items: List[str] = []
    idx_map: Dict[str, int] = {}
    stats: Dict[str, Dict[str, int]] = defaultdict(lambda: {"wins": 0, "losses": 0, "ties": 0})
    encoded: List[Tuple[int, int, str]] = []
    enc_clusters: List[str] = []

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
    theta = _solve_bt_thetas(encoded, n_items, components=comps)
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
            for cl_i in picked_cl:
                for e_pos in cluster_buckets[unique_clusters[int(cl_i)]]:
                    sub.append(encoded[e_pos])
            sub_comps = _find_connected_components(n_items, sub)
            b_th = _solve_bt_thetas(sub, n_items, components=sub_comps)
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


def _fit_weights_simplex(X: np.ndarray, y: np.ndarray, w0: np.ndarray, reg_lambda: float = 0.08) -> np.ndarray:
    non_tie = y != 0
    if np.sum(non_tie) < 2:
        return w0.copy()
    X_fit, y_fit = X[non_tie], y[non_tie]
    tie_mask = y == 0
    X_tie = X[tie_mask] if np.any(tie_mask) else None

    def loss_fn(w: np.ndarray) -> float:
        logits = y_fit * (X_fit @ w) * 4.0
        loss = float(np.mean(np.logaddexp(0.0, -logits)))
        if X_tie is not None and len(X_tie) > 0:
            # Ordinal/Davidson tie margin loss encourages TIE pairs to stay near score parity
            tie_diffs = np.abs(X_tie @ w) * 4.0
            loss += 0.35 * float(np.mean(np.logaddexp(0.0, tie_diffs - 0.5)))
        return loss + reg_lambda * float(np.sum((w - w0) ** 2))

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


def _cross_validate_weights(
    X: np.ndarray,
    y: np.ndarray,
    w0: np.ndarray,
    groups: Optional[List[str]] = None,
) -> Tuple[float, float, float, float]:
    """Group-aware Leave-One-Group-Out / K-Fold CV returning `(cv_before_acc, cv_after_acc, oof_srcc_before, oof_srcc_after)`."""
    n = len(y)
    if n < 4 or np.sum(y != 0) < 3:
        acc0 = _alignment(X @ w0, y, margin=0.03) * 100.0
        w_all = _fit_weights_simplex(X, y, w0)
        acc1 = _alignment(X @ w_all, y, margin=0.03) * 100.0
        return round(acc0, 1), round(acc1, 1), 0.0, 0.0

    if groups is not None and len(groups) == n:
        uniq_g = sorted(set(groups))
    else:
        uniq_g = [str(i) for i in range(n)]

    n_groups = len(uniq_g)
    if n_groups < 2:
        acc0 = _alignment(X @ w0, y, margin=0.03) * 100.0
        w_all = _fit_weights_simplex(X, y, w0)
        acc1 = _alignment(X @ w_all, y, margin=0.03) * 100.0
        return round(acc0, 1), round(acc1, 1), 0.0, 0.0

    n_folds = n_groups if n_groups <= 25 else 5
    grp_to_fold = {g: (gi % n_folds) for gi, g in enumerate(uniq_g)}
    if groups is not None and len(groups) == n:
        fold_ids = np.array([grp_to_fold[g] for g in groups], dtype=np.int64)
    else:
        fold_ids = np.arange(n) % n_folds

    before_hits = 0
    after_hits = 0
    total_dec = 0
    oof_b = np.zeros(n, dtype=np.float64)
    oof_a = np.zeros(n, dtype=np.float64)

    for fold in range(n_folds):
        val_m = fold_ids == fold
        trn_m = ~val_m
        if not np.any(val_m) or not np.any(trn_m):
            continue
        w_fold = _fit_weights_simplex(X[trn_m], y[trn_m], w0)
        for i in np.flatnonzero(val_m):
            s0 = float(X[i] @ w0)
            s1 = float(X[i] @ w_fold)
            oof_b[i] = s0
            oof_a[i] = s1
            if y[i] == 0:
                continue
            total_dec += 1
            pred0 = 1 if s0 > 0.03 else (-1 if s0 < -0.03 else 0)
            pred1 = 1 if s1 > 0.03 else (-1 if s1 < -0.03 else 0)
            if pred0 == y[i]:
                before_hits += 1
            if pred1 == y[i]:
                after_hits += 1

    if total_dec == 0:
        return 100.0, 100.0, 0.0, 0.0
    oof_sr_b = compute_rank_correlations(list(oof_b[y != 0]), list(y[y != 0].astype(float)))["srcc"] if np.sum(y != 0) >= 3 else 0.0
    oof_sr_a = compute_rank_correlations(list(oof_a[y != 0]), list(y[y != 0].astype(float)))["srcc"] if np.sum(y != 0) >= 3 else 0.0
    return (
        round(before_hits / total_dec * 100.0, 1),
        round(after_hits / total_dec * 100.0, 1),
        round(float(oof_sr_b), 4),
        round(float(oof_sr_a), 4),
    )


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
    for sa, sb, winner in votes:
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
    votes: List[Tuple[str, str, str]],
    cfg: dict,
    region: str = "global",
    persist: bool = False,
    vote_bank_path: Optional[Path] = None,
    evolution_log_path: Optional[Path] = None,
    inter_rater_kappa: Optional[float] = None,
    inter_rater_ac2: Optional[float] = None,
) -> Dict[str, Any]:
    """Full self-evolving alignment fit: Davidson BT Elo + Group-CV OOF Gate + Engine Correlations."""
    lookup = _build_lookup(eval_records)
    from vc_eval.engines import get_score_columns

    engine_cols = [(c.key, f"eng_{c.key}", c.header) for c in get_score_columns()]
    X_diffs: List[List[float]] = []
    ys: List[int] = []
    cv_groups: List[str] = []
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
        val_a = []
        val_b = []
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
        cv_groups.append(f"{min(na, nb)}||{max(na, nb)}")
        matched_recs[na] = ra
        matched_recs[nb] = rb

    if not X_diffs:
        raise ValueError("未匹配到有效双盲配对记录，请先确保已跑完客观评测且样本名称一致。")

    X = np.array(X_diffs, dtype=np.float64)
    y = np.array(ys, dtype=np.int64)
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
    w_opt = _fit_weights_simplex(X, y, w0)
    after_acc = round(_alignment(X @ w_opt, y, margin=0.03) * 100.0, 1)
    cv_before_acc, cv_after_acc, oof_srcc_before, oof_srcc_after = _cross_validate_weights(
        X, y, w0, groups=cv_groups
    )

    # Davidson Bradley-Terry Elo & correlation vs objective score
    bt = fit_bradley_terry_elo(matched_votes, n_bootstrap=100, seed=42)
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

    # Strict out-of-fold self-evolution promotion gate + immunity to Kappa prevalence paradox via Gwet's AC2
    promotion_blocked_reason: Optional[str] = None
    has_oof_srcc = abs(oof_srcc_after) > 1e-6 or abs(oof_srcc_before) > 1e-6
    srcc_cmp_before = oof_srcc_before if has_oof_srcc else corr_before["srcc"]
    srcc_cmp_after = oof_srcc_after if has_oof_srcc else corr_after["srcc"]
    promoted = bool(
        (cv_after_acc > cv_before_acc + 0.5)
        or (cv_after_acc >= cv_before_acc and srcc_cmp_after > srcc_cmp_before + 0.015)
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
    """Rank unvoted audio pairs by G1-G4 group-balanced disagreement, Fisher information (non-zero delta) & artifact tension."""
    vcs = [r for r in eval_records if not r.get("is_source") and r.get("path")]
    if len(vcs) < 2:
        return []

    seen_pairs = set()
    if existing_votes:
        for a, b, _w in existing_votes:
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
