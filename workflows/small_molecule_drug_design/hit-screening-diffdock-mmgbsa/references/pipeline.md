# Hit-Screening Pipeline — Orchestration & Handoff Contracts

Detailed orchestration for `hit-screening-diffdock-mmgbsa`. Docking calls go
through the `diffdock-mim` skill; the MD + MM/GBSA stages follow
`../mmgbsa-binding-affinity/references/pipeline.md` (stages 1-5) and are not
re-explained here. Metric definitions and pass bars live in
`references/evaluation.md`.

## 0. Setup

- Choose hosted endpoints or local Docker **once** for both services and reuse:
  - DiffDock MIM: `DIFFDOCK_MIM_BASE_URL` (default
    `http://localhost:18003`), route `/molecular-docking/diffdock/generate`.
  - OpenMM MIM: `MIM_BASE_URL` (default `http://localhost:18007`), route
    `/biology/openmm/md/simulate`.
- Health-check both before any batch work; for OpenMM confirm
  `runtime.platform_name == "CUDA"` on the first real call.
- Create the run directory `runs/<target>_<date>/` with the layout from
  `SKILL.md` → Results.

## 1. Library build — `scripts/build_library.py`

```bash
python scripts/build_library.py \
  --target cmet \
  --n_decoys 64 \
  --outdir runs/cmet_<date>/library/
```

- Downloads the PLBenchmarks target bundle (receptor PDB, aligned ligand SDFs,
  experimental affinities) and DUD-E decoys, samples `--n_decoys` decoys with
  a fixed seed, and writes `library.sdf`, `labels.csv`, `receptor.pdb`,
  `dataset_report.json`.
- Actives come from the PLB target set (curated, single assay series). Add
  `--include_dude_actives N` only if a larger active fraction is wanted.
- **Label hygiene:** `labels.csv` is for evaluation only. Do not use it for
  any docking, triage, or ranking decision — the shortlist must be frozen
  before labels are consulted.

## 2. Receptor prep

`batch_diffdock.py` strips the receptor to ATOM records internally (DiffDock
rejects headers/HETATM). For the MD stage, `prepare_complex.py` does its own
PDBFixer cleanup — feed it the **same** receptor PDB so docking and MD use an
identical receptor.

## 3. Batch docking — `scripts/batch_diffdock.py`

```bash
python scripts/batch_diffdock.py \
  --receptor runs/<target>_<date>/library/receptor.pdb \
  --library runs/<target>_<date>/library/library.sdf \
  --outdir runs/<target>_<date>/poses/ \
  --num_poses 10
```

- One diffdock-mim call per compound; the request shape is the one in
  `mim-skills/diffdock-mim/SKILL.md` (`num_poses: 10`, `time_divisions: 20`,
  `steps: 18`, `save_trajectory: false`).
- Resumable: compounds with an existing successful `result.json` are skipped,
  so interrupted batches continue where they stopped.
- Outputs per compound `poses/<id>/pose_rank<r>.sdf` + `result.json`, plus a
  summary `poses.csv`: `compound_id, n_poses, best_confidence, best_pose_file,
  status`.
- `position_confidence[0]` is the rank-1 pose confidence; higher is better.
  Treat it as a **coarse ranking signal**, not an affinity.
- Pilot: run `--limit 2` first and inspect the poses in a viewer before
  committing to the full library.

## 4. Triage

- Rank compounds by `best_confidence` from `poses.csv`; take the top N
  (default 10; scale to the available MD budget).
- Optional sanity checks before spending MD: pose inside the known pocket,
  no severe clashes, key interaction recovered (for kinases: hinge H-bond).
- Record the triage rule and top-N in the run notes — the same rule must be
  used when comparing ranking signals at evaluation time.

## 5. MD + MM/GBSA per top compound

Follow `../mmgbsa-binding-affinity/references/pipeline.md` stages 1-5 with
these specifics:

- `prepare_complex.py --protein_pdb <same receptor> --ligand_sdf
  poses/<id>/pose_rank1.sdf --output_dir compounds/<id>/` — the docked pose is
  already in the receptor frame, so no alignment is needed.
- Recommended: >= 2 ns production x 3 replicates (distinct `random_seed`) per
  compound for trustworthy pooled statistics; 1 short pilot replicate is fine
  for a pipeline smoke test.
- `compute_mmgbsa.py --skip_ns 0.1 --stride 5` for short runs (scale skip with
  production length, ~10%).
- `pool_replicates.py --results_root compounds/ --output ranking.csv`.

**Fallback:** if MD is blocked (service down, prep failure on an odd
compound), drop that compound with a reason code; if MD is blocked entirely,
shortlist by DiffDock confidence and state the limitation in the report.

## 6. Shortlist + report

- Join `ranking.csv` (pooled dG) back onto `poses.csv` by compound_id.
- Shortlist = top compounds by pooled dG among trusted ones; annotate each
  with confidence, dG, replicate spread, and pose file.
- Report (`report.md`): funnel counts per stage with reason codes, the
  shortlist table, evaluation metrics, and the standard MM/GBSA
  caveats (relative ranking only, no entropy, charge-state grouping).

## 7. Validation + evaluation

- **Ranking validation (no docking needed):** the PLB ligand SDFs are already
  aligned to the receptor frame. Run them through stage 5 directly (skip
  stages 3-4) and compute Spearman ρ of pooled dG vs experimental ΔG with
  `evaluate_screen.py --exp_col`.
- **Screening evaluation:** `evaluate_screen.py` on the full library with
  `labels.csv`, once per ranking signal (DiffDock confidence for all
  compounds; MM/GBSA dG for the MD'd subset). Compare signals side by side.
- **Dielectric sensitivity:** rerun rescoring at `--solute_dielectric 2.0` and
  compare rank orders (report Spearman between the two rankings).
- **Consensus:** rank-fuse confidence and dG (e.g. mean of per-signal ranks)
  and evaluate the fused ranking against labels.

## Branching summary

- **MD stage blocked** → DiffDock-confidence-only shortlist + stated caveat.
- **Odd compound fails prep** (nonstandard chemistry, charge) → drop with
  reason code; never force parameters.
- **Top poses cluster on one scaffold** → note the diversity risk; do not
  re-rank by hand.
- **Platform not CUDA on MetaX** → stop; fix the deployment first.
- **Replicate spread too large** → extend MD or hold the compound back
  (mmgbsa-binding-affinity trust-flag rules).
