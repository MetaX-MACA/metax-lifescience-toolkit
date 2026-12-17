# Hit-Screening Evaluation — Metrics, Pass Bars, Datasets

How to judge a screening campaign run with this workflow. All metrics are
computed by `scripts/evaluate_screen.py` from a ranking (score per compound)
plus `labels.csv` (post-hoc only).

## Metrics

**Screening metrics** (need active/decoy labels):

- **ROC-AUC** — probability that a random active ranks above a random decoy.
  0.5 = random, 1.0 = perfect. Computed rank-based (Mann-Whitney), tie-aware.
- **EF@k%** (enrichment factor) — active fraction in the top k% of the ranking
  divided by the active fraction in the full library. EF@1% is the classic
  early-recognition number for VS.
- **BEDROC(α=20)** — Boltzmann-enhanced discrimination of ROC (Truchon &
  Bayly, *J. Chem. Inf. Model.* 2007, 47, 488-502). Like AUC but emphasizes
  early ranks; range [0, 1] with 1 = perfect. The random baseline is not 0.5 —
  it shrinks with the active fraction (≈ 0.08 for 5% actives at α = 20), so
  judge values against the library's own random baseline.

**Ranking metrics** (need experimental affinities, PLB ligands):

- **Spearman ρ** — rank correlation between predicted (pooled MM/GBSA dG,
  more negative = stronger) and experimental ΔG. Reported with n; treat the
  top of the PLB series with experimental gaps < ~0.5 kcal/mol as effectively
  tied when interpreting.

**Incremental-value metric** (the core question of this workflow):

- ΔAUC = AUC(DiffDock confidence + MM/GBSA re-ranking) − AUC(DiffDock
  confidence alone), computed on the same labeled library. Positive ΔAUC means
  the MD stage added discriminative signal; ≈ 0 or negative means it did not
  (equally valuable to learn).

## Pass bars (guidance, not universal truths)

| Dimension | Metric | Bar |
|---|---|---|
| Screening | ROC-AUC | >= 0.7 (protocol gate; below this, revisit receptor prep / poses) |
| Screening | EF@1% | >= 5x (target); BEDROC(α=20) reported |
| Ranking (PLB set) | Spearman ρ | report; MM/GBSA on a congeneric series typically lands 0.4-0.7 |
| Incremental value | ΔAUC | report; positive = MD stage earned its cost |
| Robustness | platform=CUDA; >= 3 replicates; trust flags behave | hard assertions |
| Reporting | funnel counts + reason codes per stage | required |

Interpretation rules:

- Compare ranking signals **on the same compound subset**. MM/GBSA covers only
  the MD'd top-N, so compute confidence-only AUC on that same subset for a
  fair ΔAUC, alongside the full-library confidence AUC.
- Small libraries make all label-based metrics noisy: an 80-compound library
  with ~16 actives has wide confidence intervals. Report metrics with n, and
  prefer conclusions that are stable across both EF@1% and AUC.
- A failed gate is a finding, not a disaster: it usually localizes to receptor
  prep, protonation, or pose quality. Document and iterate rather than tuning
  until the metric passes.

## Datasets

**Actives + affinities — PLBenchmarks** ([openforcefield/protein-ligand-benchmark](https://github.com/openforcefield/protein-ligand-benchmark),
data license CC-BY-4.0). Curated congeneric series with experimental
affinities from a single assay series, receptor PDB, and receptor-aligned
ligand SDFs. The default target for this workflow is **c-Met (`cmet`)**
(receptor tyrosine kinase, clean ATP pocket, no metals/covalent chemistry);
`eg5` and `thrombin` are drop-in alternatives — all three exist in both
PLBenchmarks and DUD-E. (CDK2 is deliberately not used here: it already ships
as the `mmgbsa-binding-affinity` example.) Affinities are converted to
ΔG_exp = R·T·ln(IC50) at 298 K by `build_library.py`; per-ligand measurement
errors are preserved in `dataset_report.json`.

**Decoys — DUD-E** ([dude.docking.org](https://dude.docking.org/), Mysinger et
al., *J. Med. Chem.* 2012, 55, 6582-6594). Property-matched decoys (matched on
MW, logP, HBD/HBA, rotatable bonds, charge; topologically dissimilar to the
actives). `build_library.py` samples a fixed-seed subset of `decoys_final` so
the screening library stays small (~80 compounds). Pre-built decoy sets can
inflate enrichment metrics through residual property biases — interpret
absolute EF/AUC values cautiously and focus on **relative** comparisons
between ranking signals.

**Receptor:** use the PLB receptor PDB for both docking and MD so every stage
shares one receptor. The DUD-E receptor is a different structure of the same
target; do not mix frames.

## References

- Wang, L.; et al. Accurate and Reliable Prediction of Relative Ligand Binding
  Potency in Prospective Drug Discovery by way of a Modern Free-Energy
  Calculation Protocol and Force Field. *J. Am. Chem. Soc.* **2015**, *137*,
  2695-2703. doi:10.1021/ja512751q (PLB JACS-series affinities)
- Mysinger, M. M.; Carchia, M.; Irwin, J. J.; Shoichet, B. K. Directory of
  Useful Decoys, Enhanced (DUD-E). *J. Med. Chem.* **2012**, *55*, 6582-6594.
  doi:10.1021/jm300687e
- Truchon, J.-F.; Bayly, C. I. Evaluating Virtual Screening Methods: Good and
  Bad Metrics for the "Early Recognition" Problem. *J. Chem. Inf. Model.*
  **2007**, *47*, 488-508. doi:10.1021/ci600426e
- Genheden, S.; Ryde, U. The MM/PBSA and MM/GBSA Methods to Estimate
  Ligand-Binding Affinities. *Expert Opin. Drug Discov.* **2015**, *10*,
  449-461. doi:10.1517/17460441.2015.1032936
