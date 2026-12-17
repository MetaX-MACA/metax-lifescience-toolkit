"""
Pool per-replicate MM-GBSA summaries into a compound ranking.

The single-run SEM in each mmgbsa_summary.json assumes independent frames and
is optimistic; frames from one trajectory are correlated. The honest
uncertainty for a compound is the spread of dG means across independent MD
replicates. This script collects the per-replicate summaries produced by
compute_mmgbsa.py, pools them per compound, and writes a ranked CSV:

    compound, n_replicates, dG_pooled_mean, replicate_sem, replicate_spread,
    trusted

where dG_pooled_mean is the mean of replicate means, replicate_sem is
std(means) / sqrt(n), replicate_spread is max - min of the replicate means,
and trusted is False when the spread exceeds --max_spread (the compound's
rank is then not resolvable at that threshold).

Expected layout under --results_root:

    <results_root>/<compound_id>/rep*/mmgbsa_summary.json

Usage:
    python pool_replicates.py --results_root runs/cdk2_2026-10-10/compounds \
        --output runs/cdk2_2026-10-10/ranking.csv
    python pool_replicates.py --summaries rep1/mmgbsa_summary.json rep2/mmgbsa_summary.json \
        --compound CHEMBL388978
"""

from __future__ import annotations

import argparse
import csv
import json
import sys
from pathlib import Path

import numpy as np


def pool_compound(compound: str, summary_paths: list[Path], max_spread: float) -> dict:
    """Pool one compound's replicate summaries into a ranking row."""
    means = []
    for path in summary_paths:
        with open(path) as f:
            summary = json.load(f)
        if "dG_mean_kcal_mol" not in summary:
            raise ValueError(f"{path} has no dG_mean_kcal_mol field")
        means.append(float(summary["dG_mean_kcal_mol"]))

    means_arr = np.array(means)
    n = len(means_arr)
    pooled = float(np.mean(means_arr))
    # Sample standard deviation (ddof=1): with 2-3 replicates the population
    # std systematically underestimates the uncertainty.
    sem = float(np.std(means_arr, ddof=1) / np.sqrt(n)) if n > 1 else float("nan")
    spread = float(np.max(means_arr) - np.min(means_arr)) if n > 1 else float("nan")

    return {
        "compound": compound,
        "n_replicates": n,
        "dG_pooled_mean_kcal_mol": round(pooled, 2),
        "replicate_sem_kcal_mol": round(sem, 2) if n > 1 else None,
        "replicate_spread_kcal_mol": round(spread, 2) if n > 1 else None,
        "replicate_means_kcal_mol": ";".join(f"{m:.2f}" for m in means),
        # The workflow's replicate contract is >=3; two replicates cannot
        # establish a trustworthy spread.
        "trusted": bool(n >= 3 and spread <= max_spread),
    }


def scan_results_root(results_root: Path) -> dict[str, list[Path]]:
    """Group mmgbsa_summary.json files as <compound>/<rep*>/mmgbsa_summary.json."""
    compounds: dict[str, list[Path]] = {}
    for summary_path in sorted(results_root.glob("*/*/mmgbsa_summary.json")):
        compound = summary_path.parent.parent.name
        compounds.setdefault(compound, []).append(summary_path)
    return compounds


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Pool per-replicate MM-GBSA summaries into a compound ranking."
    )
    parser.add_argument(
        "--results_root",
        default=None,
        help="Root containing <compound>/rep*/mmgbsa_summary.json.",
    )
    parser.add_argument(
        "--summaries",
        nargs="+",
        default=None,
        help="Explicit mmgbsa_summary.json paths for a single compound "
        "(requires --compound).",
    )
    parser.add_argument(
        "--compound",
        default=None,
        help="Compound name when using --summaries.",
    )
    parser.add_argument(
        "--max_spread",
        type=float,
        default=5.0,
        help="Max trusted replicate spread in kcal/mol (default: 5.0). "
        "Compounds above this are flagged untrusted.",
    )
    parser.add_argument(
        "--output",
        default=None,
        help="Output CSV path (default: <results_root>/../ranking.csv, or "
        "ranking.csv in the current directory with --summaries).",
    )
    args = parser.parse_args()

    if args.summaries:
        if not args.compound:
            print("ERROR: --summaries requires --compound", file=sys.stderr)
            sys.exit(1)
        compounds = {args.compound: [Path(p) for p in args.summaries]}
        default_output = Path("ranking.csv")
    elif args.results_root:
        results_root = Path(args.results_root)
        if not results_root.is_dir():
            print(f"ERROR: results root not found: {results_root}", file=sys.stderr)
            sys.exit(1)
        compounds = scan_results_root(results_root)
        default_output = results_root.parent / "ranking.csv"
    else:
        print("ERROR: pass --results_root or --summaries", file=sys.stderr)
        sys.exit(1)

    if not compounds:
        print("ERROR: no mmgbsa_summary.json files found", file=sys.stderr)
        sys.exit(1)

    rows = []
    for compound, paths in compounds.items():
        if len(paths) < 2:
            print(
                f"WARNING: {compound} has {len(paths)} replicate(s); "
                "single-replicate results carry no honest uncertainty estimate",
                file=sys.stderr,
            )
        rows.append(pool_compound(compound, paths, args.max_spread))

    rows.sort(key=lambda r: (not r["trusted"], r["dG_pooled_mean_kcal_mol"]))

    output_path = Path(args.output) if args.output else default_output
    output_path.parent.mkdir(parents=True, exist_ok=True)
    with open(output_path, "w", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=rows[0].keys())
        writer.writeheader()
        writer.writerows(rows)
    print(f"Wrote ranking: {output_path}")

    print("\n--- Pooled MM-GBSA ranking (more negative = stronger) ---")
    for r in rows:
        flag = "" if r["trusted"] else "  [UNTRUSTED: replicate spread too large]"
        sem = r["replicate_sem_kcal_mol"]
        sem_str = f"{sem:+.2f}" if sem is not None else "n/a"
        print(
            f"  {r['compound']}: dG = {r['dG_pooled_mean_kcal_mol']:+.2f} "
            f"+/- {sem_str} kcal/mol over {r['n_replicates']} replicates{flag}"
        )

    n_untrusted = sum(1 for r in rows if not r["trusted"])
    if n_untrusted:
        print(
            f"\n{n_untrusted} compound(s) held back: replicate spread exceeds "
            f"{args.max_spread} kcal/mol. Extend MD or add replicates before "
            "ranking them; see references/validation.md."
        )


if __name__ == "__main__":
    main()
