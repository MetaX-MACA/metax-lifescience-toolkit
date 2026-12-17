# Hit-Screening Analysis — Final Data Analysis & Validation Protocol

How to close out a screening campaign run with this workflow: the four analysis
steps, the four judgment layers that decide whether the results are
reasonable, and what a defensible final report contains. Metric definitions
and pass bars are in `references/evaluation.md`; this file is the operational
protocol that uses them.

## Part 1 — Analysis steps (run in order)

### Step 1: Join the two signals into the shortlist table

Merge `poses.csv` (DiffDock confidence) with `ranking.csv` (pooled MM/GBSA dG,
replicate SEM, spread, trust flag) on `compound_id`. The master table has one
row per MD'd compound: confidence, pooled dG, n_replicates, spread, trusted,
pose file.

Shortlist rule: trusted compounds only, ranked by pooled dG (more negative
first). Compounds flagged untrusted are reported separately with their spread
— excluding them is a feature, not a loss.

### Step 2: Unblind and evaluate

Only after the shortlist is frozen:

```bash
python scripts/evaluate_screen.py \
  --labels library/labels.csv \
  --scores poses.csv:best_confidence:higher \
           ranking.csv:dG_pooled_mean_kcal_mol:lower \
  --output evaluation.json
```

This gives per-signal ROC-AUC, EF@1%/5%/10%, BEDROC, and Spearman vs
experimental dG for the PLB actives. **Fair-comparison rule:** compute the
confidence-only metrics twice — once on the full library, once on the MD'd
subset only. Only the subset numbers are comparable to the MM/GBSA numbers;
their difference is ΔAUC, the incremental value of the MD stage.

### Step 3: Ranking validation (second, independent evidence chain)

Run the PLB actives (receptor-aligned, no docking needed) through MD +
MM/GBSA and compute Spearman ρ of pooled dG vs experimental ΔG:

```bash
python scripts/evaluate_screen.py \
  --labels library/labels.csv \
  --scores ranking_plb.csv:dG_pooled_mean_kcal_mol:lower
```

This chain answers "can the method rank a congeneric series correctly" and
cross-checks the screening chain's AUC. The two chains failing or passing
together is informative; one passing while the other fails localizes the
problem (screening-chain failure with good ranking → pose/docking issue;
ranking failure → MD/rescoring issue).

### Step 4: Robustness checks

- **Dielectric sensitivity:** rerun rescoring at `--solute_dielectric 2.0`;
  compute Spearman between the 1.0 and 2.0 rankings. A ranking that flips
  with the dielectric is not reportable.
- **Consensus fusion:** rank-fuse confidence and dG (mean of per-signal
  ranks), evaluate the fused ranking, report alongside single signals.
- **Per-compound diagnostics:** inspect `mmgbsa_frames.csv` per-frame dG
  traces for the shortlisted compounds (drift or jumps = unstable pose);
  check replicate spreads.

## Part 2 — Judgment layers (all four must pass or be explained)

### Layer 0: Process integrity (hard assertions; failure invalidates results)

- `runtime.platform_name == "CUDA"` in OpenMM MIM responses (no silent CPU
  fallback on MetaX hardware).
- Expected frame counts per replicate after skip/stride (~30-50 frames);
  no NaN/Inf energies.
- Provenance complete: `dataset_report.json`, `prep_report.json` per
  compound, `mmgbsa_summary.json` per replicate.
- Labels were never used for docking, triage, or MD decisions.

### Layer 1: Statistical gates

| Metric | Reasonable | Suspicious |
|---|---|---|
| ROC-AUC | >= 0.7 | ~0.5 (random → receptor/pose problem, go back to prep/docking) |
| EF@1% | >= 5x | < 2x |
| BEDROC(α=20) | clearly above the library's random baseline (~0.08 at 5% actives) | at baseline |
| Spearman (PLB ranking) | 0.4-0.7 typical | < 0.2 or negative |

Small libraries (~80 compounds, ~16 actives) make all label metrics noisy:
report n alongside every number, and only trust conclusions that hold for
both AUC and EF@1%.

### Layer 2: Convergence and stability

- Shortlisted compounds have replicate spread < 5 kcal/mol (trusted).
- Per-frame dG traces are stationary (no drift/jumps).
- Ranking is stable across solute_dielectric 1.0 vs 2.0.

### Layer 3: Chemical plausibility (manual review)

- Poses sit in the ATP pocket, no severe clashes, hinge interaction
  recovered (c-Met: Met1160 backbone H-bond).
- Shortlist is not dominated by a single scaffold; if it is, state the
  diversity risk.
- Comparisons stay within formal-charge groups.
- dG values are used for relative ranking only. Reporting an absolute
  "predicted affinity" from single-trajectory MM/GBSA is a misuse and must
  not appear in the report.

### Layer 4: Incremental value (the core question of this workflow)

ΔAUC = AUC(confidence + MM/GBSA) − AUC(confidence alone) on the MD'd subset.
Positive → the MD stage earned its compute. ≈ 0 or negative → equally worth
reporting: for this system, docking alone was sufficient. Either answer is a
valid result; an unexamined pipeline is not.

## Part 3 — What a defensible final report contains

1. Funnel figure: compounds per stage with reason codes for every drop.
2. Shortlist table: per compound — pose image, confidence, pooled dG ±
   replicate SEM, spread/trust flag, one-line chemical-plausibility note.
3. evaluation.json summary: both signals, both subsets, ΔAUC, Spearman for
   the PLB ranking chain.
4. Robustness: dielectric sensitivity result, consensus fusion result.
5. Limitations section: small-library noise, no entropy term,
   single-trajectory approximation, charge-state grouping, and the expected
   experimental hit rate (a well-validated SBVS shortlist typically confirms
   1-10% in the primary assay — the shortlist is "candidates worth testing",
   not "validated hits").

The final arbiter is experiment. The analysis protocol above exists to make
sure the shortlist handed to experiment is the best the method can produce,
and that everyone knows exactly how much to trust it.
