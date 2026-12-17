"""
Evaluate screening rankings against labels and experimental affinities.

Computes label-based screening metrics (ROC-AUC, enrichment factor at top
fractions, BEDROC) and, when experimental affinities are available,
rank-correlation metrics (Spearman rho) between a predicted score and the
experimental dG. Multiple score files can be evaluated side by side, e.g.
DiffDock confidence vs pooled MM/GBSA dG, to measure the incremental value of
the MD stage.

Scores CSV format: compound_id,<score_col>  (one row per compound; compounds
missing from a score file are excluded from that evaluation).
Labels CSV format: compound_id,label[,exp_dG_kcal_mol]  (label 1 = active,
0 = decoy; exp column optional, used for Spearman).

Usage:
    python evaluate_screen.py \
        --labels library/labels.csv \
        --scores poses.csv:best_confidence:higher \
        --scores ranking.csv:dG_pooled_mean_kcal_mol:lower \
        --output evaluation.json

Requirements: numpy (no sklearn/scipy).
"""

from __future__ import annotations

import argparse
import csv
import json
import sys
from pathlib import Path

import numpy as np


def roc_auc(labels: np.ndarray, scores: np.ndarray) -> float:
    """Mann-Whitney ROC-AUC with tie handling. Higher score = predicted active."""
    # Average ranks, rank 1 = lowest score
    _, inverse, counts = np.unique(scores, return_inverse=True, return_counts=True)
    cum = np.cumsum(counts)
    avg = (cum - counts + 1 + cum) / 2.0
    ranks = avg[inverse]
    pos = labels == 1
    n_pos, n_neg = int(pos.sum()), int((~pos).sum())
    if n_pos == 0 or n_neg == 0:
        return float("nan")
    return float((ranks[pos].sum() - n_pos * (n_pos + 1) / 2) / (n_pos * n_neg))


def enrichment_factor(
    labels: np.ndarray, scores: np.ndarray, fractions: list[float]
) -> dict[str, float]:
    """EF@k%: active fraction in top k% divided by active fraction overall."""
    order = np.argsort(-scores, kind="mergesort")
    sorted_labels = labels[order]
    total_active_frac = labels.mean()
    out = {}
    for frac in fractions:
        k = max(1, int(round(len(labels) * frac)))
        ef = sorted_labels[:k].mean() / total_active_frac
        out[f"ef_{frac:g}"] = round(float(ef), 3)
    return out


def bedroc(labels: np.ndarray, scores: np.ndarray, alpha: float = 20.0) -> float:
    """BEDROC (Truchon & Bayly, J. Chem. Inf. Model. 2007, 47, 488-508).

    Ported from the enrichvs R implementation. Higher score = predicted active.
    Range [0, 1]; emphasizes early ranks. The random baseline depends on the
    active fraction and alpha (e.g. ~0.08 for 5% actives at alpha=20), not 0.5.
    """
    n = int(labels.sum())
    n_total = len(labels)
    if n == 0:
        return float("nan")
    order = np.argsort(-scores, kind="mergesort")
    active_ranks = np.nonzero(labels[order] == 1)[0] + 1  # 1-based
    s = np.exp(-alpha * active_ranks / n_total).sum()
    ra = n / n_total
    ri = (n_total - n) / n_total
    random_sum = ra * np.exp(-alpha / n_total) * (1.0 - np.exp(-alpha)) / (
        1.0 - np.exp(-alpha / n_total)
    )
    fac = ra * np.sinh(alpha / 2.0) / (
        np.cosh(alpha / 2.0) - np.cosh(alpha / 2.0 - alpha * ra)
    )
    cte = 1.0 / (1.0 - np.exp(alpha * ri))
    return float(s / random_sum * fac + cte)


def spearman(x: np.ndarray, y: np.ndarray) -> float:
    """Spearman rank correlation with tie-averaged ranks."""

    def rankdata(v):
        _, inverse, counts = np.unique(v, return_inverse=True, return_counts=True)
        cum = np.cumsum(counts)
        avg = (cum - counts + 1 + cum) / 2.0
        return avg[inverse]

    rx, ry = rankdata(x), rankdata(y)
    rx, ry = rx - rx.mean(), ry - ry.mean()
    denom = np.sqrt((rx**2).sum() * (ry**2).sum())
    if denom == 0:
        return float("nan")
    return float((rx * ry).sum() / denom)


def load_scores(path: Path, score_col: str) -> dict[str, float]:
    scores = {}
    with open(path) as f:
        reader = csv.DictReader(f)
        if score_col not in (reader.fieldnames or []):
            raise ValueError(
                f"{path}: column {score_col!r} not found; "
                f"available: {reader.fieldnames}"
            )
        for row in reader:
            try:
                scores[row["compound_id"]] = float(row[score_col])
            except (ValueError, KeyError):
                continue
    return scores


def load_labels(path: Path, exp_col: str | None) -> tuple[dict[str, int], dict[str, float]]:
    labels, exp = {}, {}
    with open(path) as f:
        reader = csv.DictReader(f)
        for row in reader:
            labels[row["compound_id"]] = int(row["label"])
            if exp_col and row.get(exp_col):
                try:
                    exp[row["compound_id"]] = float(row[exp_col])
                except ValueError:
                    pass
    return labels, exp


def evaluate_one(
    name: str,
    score_map: dict[str, float],
    label_map: dict[str, int],
    exp_map: dict[str, float],
    direction: str,
    ef_fractions: list[float],
    bedroc_alpha: float,
    exp_col: str | None,
) -> dict:
    common = sorted(set(score_map) & set(label_map))
    if len(common) < 2:
        return {"signal": name, "error": f"only {len(common)} labeled compounds scored"}
    labels = np.array([label_map[c] for c in common])
    # Normalize so that higher score always means "predicted active"
    sign = 1.0 if direction == "higher" else -1.0
    scores = np.array([sign * score_map[c] for c in common])

    result = {
        "signal": name,
        "n_compounds": len(common),
        "n_active": int(labels.sum()),
        "direction": direction,
        "roc_auc": round(roc_auc(labels, scores), 4),
        "bedroc_alpha": bedroc_alpha,
        "bedroc": round(bedroc(labels, scores, bedroc_alpha), 4),
    }
    result.update(
        {k: v for k, v in enrichment_factor(labels, scores, ef_fractions).items()}
    )

    if exp_col:
        common_exp = [c for c in common if c in exp_map]
        if len(common_exp) >= 3:
            pred = np.array([score_map[c] for c in common_exp])
            exp = np.array([exp_map[c] for c in common_exp])
            result["spearman_vs_exp"] = round(spearman(pred, exp), 4)
            result["n_exp"] = len(common_exp)
    return result


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Evaluate screening rankings against labels "
        "(ROC-AUC, EF, BEDROC, Spearman)."
    )
    parser.add_argument("--labels", required=True, help="labels.csv from build_library.py")
    parser.add_argument(
        "--scores",
        required=True,
        nargs="+",
        help="One or more score specs: path:score_col:direction, where "
        "direction is 'higher' (e.g. DiffDock confidence) or 'lower' "
        "(e.g. MM/GBSA dG).",
    )
    parser.add_argument(
        "--exp_col",
        default="exp_dG_kcal_mol",
        help="Experimental dG column in labels.csv for Spearman (default: "
        "exp_dG_kcal_mol; set to '' to disable).",
    )
    parser.add_argument(
        "--ef_fractions",
        nargs="+",
        type=float,
        default=[0.01, 0.05, 0.10],
        help="Top fractions for enrichment factors (default: 0.01 0.05 0.10).",
    )
    parser.add_argument(
        "--bedroc_alpha", type=float, default=20.0, help="BEDROC alpha (default: 20)."
    )
    parser.add_argument("--output", default=None, help="Write metrics JSON here.")
    args = parser.parse_args()

    exp_col = args.exp_col or None
    label_map, exp_map = load_labels(Path(args.labels), exp_col)
    n_act = sum(label_map.values())
    print(f"Labels: {len(label_map)} compounds, {n_act} active")

    results = []
    for spec in args.scores:
        parts = spec.split(":")
        if len(parts) != 3:
            print(f"ERROR: bad --scores spec {spec!r}; expected path:col:direction",
                  file=sys.stderr)
            sys.exit(1)
        path, col, direction = parts
        if direction not in ("higher", "lower"):
            print(f"ERROR: direction must be higher/lower in {spec!r}", file=sys.stderr)
            sys.exit(1)
        score_map = load_scores(Path(path), col)
        res = evaluate_one(
            Path(path).name + ":" + col,
            score_map,
            label_map,
            exp_map,
            direction,
            args.ef_fractions,
            args.bedroc_alpha,
            exp_col,
        )
        results.append(res)

    print("\n--- Screening evaluation ---")
    for r in results:
        if "error" in r:
            print(f"  {r['signal']}: {r['error']}")
            continue
        ef_str = "  ".join(
            f"EF@{k.split('_')[1]}={v}" for k, v in r.items() if k.startswith("ef_")
        )
        line = (
            f"  {r['signal']}: AUC={r['roc_auc']}  BEDROC={r['bedroc']}  "
            f"{ef_str}  (n={r['n_compounds']}, actives={r['n_active']})"
        )
        if "spearman_vs_exp" in r:
            line += f"  Spearman={r['spearman_vs_exp']} (n_exp={r['n_exp']})"
        print(line)

    if args.output:
        with open(args.output, "w") as f:
            json.dump({"labels": args.labels, "results": results}, f, indent=4)
        print(f"\nWrote {args.output}")


if __name__ == "__main__":
    main()
