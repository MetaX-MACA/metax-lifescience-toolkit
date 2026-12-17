---
name: mmgbsa-binding-affinity
description: >
  Estimate relative protein-ligand binding free energies with single-trajectory
  MM/GBSA: run explicit-solvent MD of prepared protein-ligand complexes on MetaX
  GPUs through the openmm-mim skill, rescore trajectory frames with OpenMM GBn2
  implicit solvent, and rank compounds with replicate-pooled statistics. Use for
  MM/GBSA (MM-GBSA) rescoring, end-point binding free energy estimates, MD-based
  affinity ranking, docking pose re-ranking, and hit triage after MD refinement.
license: Apache-2.0
compatibility: "python>=3.10; numpy>=1.24; requests>=2.28; scripts/prepare_complex.py and scripts/compute_mmgbsa.py additionally need openmm, openmmforcefields, openff-toolkit, rdkit, MDAnalysis, pdbfixer"
allowed-tools: Bash, Read, Write, AskUserQuestion
---

# MM/GBSA Binding Affinity (workflow)

Rank protein-ligand complexes by MM/GBSA binding free energy. This skill owns
orchestration, handoff contracts, system preparation, the GBn2 rescoring
script, and replicate-pooled ranking. It does NOT duplicate OpenMM MIM API
details — defer those to `mim-skills/openmm-mim/SKILL.md`.

Scope: **MM/GBSA only** (OpenMM GBn2 implicit solvent). MM/PBSA
(Poisson-Boltzmann, e.g. AmberTools MMPBSA.py) is out of scope.

## Composed skills

| Step | Skill | Owns |
|---|---|---|
| MD simulation | `openmm-mim` | explicit-solvent MD of the solvated complex on MetaX GPU (platform defaults to `CUDA`; confirm via `runtime.platform_name`) |

The `openmm-mim` skill is a recommended companion, **not required**:
`references/pipeline.md` carries the concrete request shape for every MIM
call, so an agent with MIM access can follow this skill standalone.

## Pipeline

1. **System prep** (`scripts/prepare_complex.py`) — raw receptor PDB + docked
   ligand SDF (3D pose in the receptor frame) → fixed/protonated protein,
   merged complex, solvated + ionized box, ligand parameters exported as
   `ligand.xml` for the MIM. Skip this stage only if the inputs arrive already
   prepared (solvated complex PDB with box vectors + ligand force-field XML).
2. **MD on MetaX GPU** (`openmm-mim`) — minimize + equilibrate + production in
   explicit solvent (`PME`, `HBonds`, `LangevinMiddle`; the platform defaults
   to CUDA on MetaX deployments). Collect one trajectory per replicate.
3. **MM/GBSA rescoring** (`scripts/compute_mmgbsa.py`) — strip solvent, rebuild
   complex / receptor / ligand subsystems under GBn2 implicit solvent, evaluate
   `dG = E_complex - E_receptor - E_ligand` per frame.
4. **Replicates + rank** (`scripts/pool_replicates.py`) — run >= 3 independent
   MD replicates per compound; rank by replicate-pooled mean; hold back
   compounds whose replicate spread exceeds the differences being resolved.

Full handoff contracts, request shapes, and the trajectory-retrieval fallback:
`references/pipeline.md`.

## Handoff contracts (the fragile glue)

- `prepare_complex.py` outputs (`complex_solvated.pdb` + `ligand.xml`) →
  openmm-mim `structure` + `forcefield_xmls`: send every force field inline in
  loading order (ff14SB.xml, phosaa14SB.xml when phosphorylated residues are
  present, the water XML, then `ligand.xml`). Where a `/data` mount exists,
  `forcefields` with `/data/...` paths works instead — the two fields are
  mutually exclusive (exactly one per request).
- `prepare_complex.py` `--ligand_resname` must match
  `compute_mmgbsa.py --ligand_resname`; `--charge_method` / `--ligand_ff` must
  match between prep (MD parameters) and rescoring — both stages record them
  in their provenance JSON.
- MD trajectory (DCD artifact, or per-window final PDBs in the chunked
  fallback) → `compute_mmgbsa.py --trajectory`; solvated complex PDB →
  `--topology`.
- Per-replicate `mmgbsa_summary.json` files → `pool_replicates.py
  --results_root` (expects `compounds/<compound_id>/rep*/mmgbsa_summary.json`).

## Interpretation (defaults)

- Skip ~10% of production as equilibration (`--skip_ns`); evaluate ~30-50
  frames per replicate (`--stride`).
- `--solute_dielectric` is a major ranking knob: 1.0 (default; mostly
  hydrophobic sites), 2.0 (mixed polar/nonpolar), 4.0 (many charged residues).
  Record the choice and never mix values within one ranking.
- Only **relative ranking within a congeneric series** is interpretable.
  Absolute dG without an entropy term is not a predicted affinity; group
  comparisons by formal charge state.
- **Compare replicate means, not single-run SEMs.** Methodology, caveats, and
  the cautionary case study: `references/validation.md`.

## Human-in-the-loop + cost

- Confirm before any MD (AskUserQuestion): prep settings (charge method,
  protonation pH, box padding, ionic strength) or — if inputs arrive already
  prepared — who prepared the complex and with which force field and ligand
  charges; hosted endpoint vs local Docker MIM; production length per
  replicate; number of replicates (default 3).
- MD is the expensive stage: pilot one short run per compound first, verify
  the trajectory comes back and energies are stable, then launch full
  production. State hosted endpoint vs local Docker once and reuse it across
  all MIM calls.

## Configuration (MIM access)

The OpenMM MIM is reached over HTTP. Choose **hosted endpoint** or **local
MetaX Docker MIM** once and reuse that mode throughout the campaign:

- **Hosted endpoint**: obtain the service base URL from the user or deployment
  configuration; add `Authorization: Bearer $MIM_API_KEY` only when the
  endpoint requires authentication.
- **Local MetaX Docker MIM**: expose `/dev/mxcd` and `/dev/dri`, add the
  `video` group, mount external inputs read-only, and wait for
  `/v1/health/ready`. No auth by default. Launch commands:
  `mim-skills/openmm-mim/SKILL.md` (Local Docker).
- Simulation route (no `/v1` prefix): `/biology/openmm/md/simulate`.
- The platform defaults to the service profile: `CUDA` on MACA/cu-bridge
  OpenMM images (MACA devices are exposed through the CUDA platform name).
  `platform_name` is optional and honored when sent (`CUDA`, `CPU`,
  `Reference`); use `CPU` only for explicit debug runs. Confirm the platform
  actually used from the response `runtime.platform_name`. A silent
  CPU fallback on MetaX hardware is a validation failure, not a result.

## Scripts

- `scripts/prepare_complex.py` — system prep: raw receptor PDB + docked ligand
  SDF → `complex_solvated.pdb` + `ligand.xml` + `prep_report.json` (PDBFixer +
  OpenMM Modeller + OpenFF/GAFF ligand parameters for the MIM).
- `scripts/compute_mmgbsa.py` — single-trajectory MM/GBSA (OpenMM GBn2):
  per-frame `mmgbsa_frames.csv` + `mmgbsa_summary.json` per replicate.
- `scripts/pool_replicates.py` — pool per-replicate summaries into a ranked
  CSV with replicate SEM, spread, and a trust flag per compound.

## Results

Write results under `runs/<target>_<date>/`:

```
runs/<target>_<date>/
  compounds/<compound_id>/rep{1..N}/   # MD inputs, trajectory, MM/GBSA outputs
  ranking.csv                          # pooled ranking across compounds
  report.md                            # short report: protocol, ranking, caveats
```
