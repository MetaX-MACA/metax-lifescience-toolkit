---
name: protein-binder-design
description: >
  Orchestrate an end-to-end de novo protein binder design campaign against a protein target by composing MIM skills. Use for binder design, minibinder design, de novo binders, RFdiffusion + ProteinMPNN + Boltz2/OpenFold3 pipelines, epitope/hotspot-targeted design, in-silico binder validation, and ranking designs by interface confidence.
license: Apache-2.0
compatibility: "numpy>=1.24; requests>=2.28"
allowed-tools: Bash, Read, Write, AskUserQuestion
---

# Protein Binder Design (workflow)

Run a de novo binder design campaign by composing atomic MIM skills. This skill
owns orchestration, handoff contracts, filtering, validation, and the run
manifest. It does NOT duplicate per-MIM API details — defer those to each
atomic skill's `SKILL.md`.

## Composed skills

| Step | Skill | Owns |
|---|---|---|
| Backbones | `rfdiffusion-mim` | binder backbone PDBs (contigs + hotspots) |
| Sequences | `proteinmpnn-mim` | sequences for each backbone |
| Co-fold / score | `boltz2-mim` or `openfold3-mim` | binder–target complex + confidence / ipTM |

The atomic MIM skills are recommended companions (one per MIM, from the MetaX LifeScience Toolkit
MIM skill set). They are **not required**: `references/pipeline.md` carries the
concrete request shape for every MIM call, so an agent with MIM access can follow
this skill standalone. For endpoints and deployment modes, see **Configuration** below.

## Pipeline

1. **Target prep** — get the target PDB + epitope; map epitope/hotspot author
   residue numbers to RFdiffusion `hotspot_res` strings; optionally attach
   user-provided target MSA content.
2. **Backbones** (`rfdiffusion-mim`) — binder contig + `hotspot_res`; N backbones.
3. **Sequences** (`proteinmpnn-mim`) — k sequences per backbone; drop the
   native/WT row from `mfasta`.
4. **Co-fold + score** (`boltz2-mim` / `openfold3-mim`) — co-fold binder+target;
   collect interface confidence (ipTM) and binder pLDDT.
5. **Self-consistency** — CA-RMSD between the RFdiffusion backbone and the
   predicted binder (`scripts/metrics.py`).
6. **Filter + rank** — apply thresholds; rank survivors; write manifest + CSV.

Full handoff contracts, branching, and the cost funnel: `references/pipeline.md`.

## Handoff contracts (the fragile glue)

- RFdiffusion `output_pdb` → ProteinMPNN `input_pdb` (inline PDB text).
- ProteinMPNN `mfasta` → Boltz2 binder polymer `sequence` (exclude the
  native/WT row; pair scores only with designed rows).
- Epitope author residue numbers → 1-based sequence indices: remap with
  `scripts/pdb_utils.py:remap_to_seq_index`. RFdiffusion `hotspot_res` uses
  chain+author strings like `"A50"`; Boltz2 pocket/contacts use 1-based indices.
- Boltz2 complex `.cif` → binder chain → self-consistency RMSD vs the backbone.

## Run manifest (reproducibility backbone)

Every campaign writes `manifest.json` (+ `candidates.csv`) under a run dir via
`scripts/manifest.py`. It records lineage, params, scores, artifacts, filter
status, and controls — enabling ranking, resumability, validation, and the
final report. Schema and usage: `references/manifest.md`.

## Filters (defaults)

- ipTM ≥ 0.8, binder pLDDT ≥ 80, self-consistency RMSD ≤ 2.0 Å.
- Optional inter-chain PAE (`ipae_max`, Å; PXDesign AF2-IG-easy: ≤ 10.85). Off by
  default; enable per-target via `assets/targets.json → manifest_filters.ipae_max`
  and populate `candidate.scores["ipae"]` with
  `scripts/pae_utils.py:ipae_from_complex(complex_cif, binder_chain, target_chain)`.
- Override per campaign and record overrides in the manifest `filters`.

## Validation

Always run controls and report a **success rate**, not just top scores.
Negative controls via `scripts/controls.py` (scrambled sequences); positive
controls = published binders re-scored through the same pipeline. Benchmark
targets live in `assets/targets.json` (`scripts/registry.py`). Methodology and
metric definitions: `references/validation.md`.

## Human-in-the-loop + cost

- Confirm target, epitope/hotspots, binder length range, and hosted-vs-local
  with the user before generating backbones (AskUserQuestion).
- Confirm the input parameters of all three AI models (RFdiffusion, ProteinMPNN and Boltz2)
  with the user. User confirmation is required before starting the pipeline
  (AskUserQuestion).
- Co-folding is the expensive stage: co-fold a capped shortlist, review, then
  expand. State hosted endpoint vs local Docker once and reuse it across all MIM calls.

## Responsible use

De novo binder design is dual-use. Decline requests aimed at enhancing pathogen
fitness, toxin potency, or bioweapon function; keep designs to legitimate
research and therapeutic intent.

## Configuration (MIM access)

Each composed MIM is reached over HTTP. Choose **hosted endpoint** or **local
MetaX Docker MIM** once and reuse that mode throughout the campaign:

- **Hosted endpoint**: obtain each service base URL from the user or deployment
  configuration.
- **Local MetaX Docker MIM**: expose `/dev/mxcd` and `/dev/dri`, add the `video`
  group, mount external model artifacts read-only, and wait for
  `/v1/health/ready`. See **`references/local-mim-setup.md`** for the per-service
  ports and launch commands.

Inference routes do **not** use a `/v1` prefix:

- RFdiffusion: `/biology/ipd/rfdiffusion/generate`
- ProteinMPNN: `/biology/ipd/proteinmpnn/predict`
- Boltz2: `/biology/mit/boltz2/predict`

Only health and model-discovery routes use `/v1/...`.

Per-MIM paths, request/response schemas, and worked `curl`/Python examples live in
`references/pipeline.md`.

## Scripts

- `scripts/manifest.py` — campaign manifest (create / load / score / filter / rank / CSV).
- `scripts/pdb_utils.py` — PDB parse, chain extract, sequence, residue remap, CA coords.
- `scripts/metrics.py` — Kabsch CA-RMSD for self-consistency.
- `scripts/pae_utils.py` — PAE matrix parsing (`_ma_qa_metric_local` / JSON / npy) and inter-chain PAE (ipAE) computation.
- `scripts/controls.py` — scrambled negative controls.
- `scripts/registry.py` + `assets/targets.json` — **example** benchmark target
  registry (illustrative epitopes — verify against the cited structure before a
  real campaign). Replace with your own targets.

## Results
Write results under `runs/<target>_<date>/` (manifest + `candidates.csv` + a short report + structure files for passed candidates)
