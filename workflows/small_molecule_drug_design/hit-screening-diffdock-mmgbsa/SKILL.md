---
name: hit-screening-diffdock-mmgbsa
description: >
  Screen a small compound library against a protein target and shortlist
  candidates for experimental follow-up: batch DiffDock docking via the
  diffdock-mim skill for coarse ranking, then MD + MM/GBSA re-ranking of the
  top compounds through the mmgbsa-binding-affinity workflow on MetaX GPUs,
  with label-based evaluation (ROC-AUC, enrichment factor, BEDROC, Spearman).
  Use for virtual screening campaigns, hit finding, docking + MM/GBSA funnels,
  library triage, and retrospective screening benchmarks.
license: Apache-2.0
compatibility: "python>=3.10; numpy>=1.24; requests>=2.28; scripts/build_library.py needs rdkit; MD/rescoring stages reuse mmgbsa-binding-affinity scripts (openmm, openmmforcefields, openff-toolkit, MDAnalysis, pdbfixer)"
allowed-tools: Bash, Read, Write, AskUserQuestion
---

# Hit Screening: DiffDock + MM/GBSA (workflow)

Screen a small compound library (~50-200 compounds) against a protein target
and produce a ranked shortlist for experimental follow-up. This skill owns the
funnel orchestration, library construction, batch docking, and evaluation. It
does NOT duplicate per-service API details — defer those to
`mim-skills/diffdock-mim/SKILL.md` and the composed workflow below.

Terminology: the re-ranking stage is **MM/GBSA** (OpenMM GBn2). MM/PBSA
(Poisson-Boltzmann) is out of scope.

## Composed skills

| Step | Skill | Owns |
|---|---|---|
| Coarse docking | `diffdock-mim` | blind docking poses + confidence per compound |
| Prep → MD → rescoring → pooling | `mmgbsa-binding-affinity` | `prepare_complex.py`, openmm-mim MD on MetaX GPU, `compute_mmgbsa.py`, `pool_replicates.py` |

Scripts from `mmgbsa-binding-affinity` are invoked at
`../mmgbsa-binding-affinity/scripts/` — reuse, never copy.

## Pipeline

1. **Library build** (`scripts/build_library.py`) — actives with experimental
   affinities (PLBenchmarks target set) + property-matched decoys (DUD-E),
   sampled to a small screening library; receptor PDB from the same target.
2. **Receptor prep** — strip to ATOM records for DiffDock (handled inside
   `scripts/batch_diffdock.py`).
3. **Batch docking** (`scripts/batch_diffdock.py`) — one diffdock-mim call per
   compound, keep the best-confidence pose; resumable.
4. **Triage** — rank by DiffDock confidence, take top N (default 10).
5. **MD + MM/GBSA** — per top compound, follow the
   `mmgbsa-binding-affinity` pipeline: `prepare_complex.py` (docked pose SDF
   goes straight in) → openmm-mim MD on MetaX GPU → `compute_mmgbsa.py` →
   `pool_replicates.py`. Run >= 3 replicates (distinct seeds) per compound for
   trustworthy pooled statistics.
6. **Shortlist + report** — ranked candidates with provenance.

**Evaluation and validation:**

- **Screening evaluation** (`scripts/evaluate_screen.py`): ROC-AUC, EF@1%/5%,
  BEDROC against the library labels; compare "DiffDock confidence only" vs
  "confidence + MM/GBSA re-ranking" to measure the incremental value of MD.
- **Ranking validation**: run the PLB benchmark ligands (poses already aligned
  to the receptor frame — no docking needed) through MD + MM/GBSA and compute
  Spearman ρ against experimental ΔG.
- Optional robustness analyses: dielectric sensitivity (solute_dielectric 1.0
  vs 2.0) and consensus rank-fusion of the two signals.

**Fallback:** if the MD stage is blocked, shortlist by DiffDock confidence
alone and state the limitation. The screening task still completes.

Full stage-by-stage orchestration, request shapes, and cost estimates:
`references/pipeline.md`. Metric definitions, pass bars, and dataset
provenance: `references/evaluation.md`. Final data-analysis and validation
protocol (steps, judgment layers, report contents): `references/analysis.md`.

## Handoff contracts (the fragile glue)

- Receptor PDB → ATOM-only text → diffdock-mim `protein`; one library SDF
  record → `ligand` with `ligand_file_type: "sdf"` (never `"smiles"`).
- Best-confidence pose SDF (already in the receptor frame) →
  `prepare_complex.py --ligand_sdf`; its `--ligand_resname` /
  `--charge_method` must match `compute_mmgbsa.py` downstream (the
  mmgbsa-binding-affinity consistency contract).
- `poses.csv` (compound_id, best_confidence) and `ranking.csv` (pooled dG)
  join on compound_id → `evaluate_screen.py --labels labels.csv`.
- Labels are for **post-hoc evaluation only** — never let them influence
  docking, triage, or MD decisions.

## Human-in-the-loop + cost

- Confirm before starting (AskUserQuestion): target + receptor PDB, library
  source and size, top-N for MD, replicates, hosted endpoint vs local Docker
  for both MIMs.
- Cost funnel: docking is cheap (all compounds); MD is expensive (top 10-16
  only). Pilot one compound end-to-end before the batch.
- Both MIMs must run on MetaX GPUs: confirm `runtime.platform_name == "CUDA"`
  in the first OpenMM response; DiffDock is single-MetaX-GPU by deployment.

## Configuration (MIM access)

Two services, each hosted or local Docker, chosen once and reused:

- **DiffDock MIM**: base URL in `DIFFDOCK_MIM_BASE_URL` (default
  `http://localhost:${MIM_API_PORT:-18003}`); route
  `/molecular-docking/diffdock/generate` (no `/v1` prefix). Local container
  needs the six model files mounted at `/models:ro` — see
  `mim-skills/diffdock-mim/SKILL.md`.
- **OpenMM MIM** (used by the mmgbsa stage): `MIM_BASE_URL` (default
  `http://localhost:18007`); route `/biology/openmm/md/simulate`.
- Local containers: `--device=/dev/mxcd --device=/dev/dri --group-add video`;
  wait for `/v1/health/ready`.

## Scripts

- `scripts/build_library.py` — build the screening library: PLBenchmarks
  actives (with experimental ΔG) + sampled DUD-E decoys → `library.sdf`,
  `labels.csv`, `receptor.pdb`, `dataset_report.json`.
- `scripts/batch_diffdock.py` — resumable batch docking through diffdock-mim;
  per-compound pose SDFs + `poses.csv` (best-confidence pose per compound).
- `scripts/evaluate_screen.py` — label-based metrics: ROC-AUC, EF@k%, BEDROC,
  Spearman; compares multiple rankings side by side (numpy only).

## Results

Write results under `runs/<target>_<date>/`:

```
runs/<target>_<date>/
  library/                 # library.sdf, labels.csv, receptor.pdb, dataset_report.json
  poses/                   # per-compound pose SDFs + result.json
  poses.csv                # best-confidence pose per compound
  compounds/<id>/rep*/     # prep + MD + MM/GBSA outputs (mmgbsa skill layout)
  ranking.csv              # pooled MM/GBSA ranking
  evaluation.json          # metrics for each ranking signal
  report.md                # funnel, shortlist, evaluation, caveats
```
