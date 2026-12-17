# mmgbsa-binding-affinity (Agent Skill)

Relative protein-ligand binding free energy ranking as an **Agent Skill**: an
agent prepares solvated protein-ligand complexes from a raw receptor PDB +
docked ligand SDFs, runs explicit-solvent MD on MetaX GPUs through the
**OpenMM MIM**, rescores trajectory frames with **MM/GBSA** (OpenMM GBn2
implicit solvent), and ranks compounds with replicate-pooled statistics.
MM/GBSA only — MM/PBSA is out of scope.

## Layout

```
mmgbsa-binding-affinity/
├── SKILL.md                    # entry point (agent reads this first)
├── references/
│   ├── pipeline.md             # stage-by-stage orchestration + MIM request shapes
│   └── validation.md           # interpretation, replicate methodology, caveats
├── scripts/
│   ├── prepare_complex.py      # system prep: PDB + docked SDF -> solvated complex + ligand.xml
│   ├── compute_mmgbsa.py       # single-trajectory MM/GBSA (OpenMM GBn2)
│   └── pool_replicates.py      # replicate pooling + ranked CSV with trust flags
├── software/                   # bundled force-field assets: ff14SB.xml, phosaa14SB.xml,
│                               # tpo_bonds.xml (phosphorylated-residue support)
└── evals/                      # trigger + assertion evals
```

## Prerequisites

- A Skill-aware agent (Claude Code / Cursor / Codex, etc.).
- Access to an OpenMM MIM (hosted endpoint, or local Docker with a MetaX
  driver/runtime, `/dev/mxcd` and `/dev/dri`, and membership in the `video`
  device group).
- **Inputs per compound**: a receptor PDB and a docked ligand SDF whose 3D
  coordinates are in the receptor frame (`scripts/prepare_complex.py` builds
  the solvated complex and ligand parameters from these). Already-prepared
  systems (solvated complex PDB + ligand ffxml) can enter the pipeline
  directly at the MD stage.
- Python >= 3.10 with `numpy` and `requests`; the prep and rescoring scripts
  additionally need `openmm`, `openmmforcefields`, `openff-toolkit`, `rdkit`,
  `MDAnalysis`, `pdbfixer` (`pip install` or conda; AM1-BCC charges need
  AmberTools `sqm` on `PATH`).

## Configure

Pick a hosted endpoint or local Docker once (see `SKILL.md` -> Configuration).
For the default local port:

```bash
export MIM_BASE_URL=http://localhost:18007
```

The simulation route `/biology/openmm/md/simulate` is appended by the workflow
and does not include `/v1`. Hosted deployments may require `MIM_API_KEY`;
local services use no auth by default.

## Run (from an agent)

Open this folder in your agent and prompt, e.g.:

> Here is the CDK2 crystal structure and docked SDF poses of three inhibitors.
> Rank them by MM/GBSA binding free energy — run the MD on the MetaX GPU with
> 3 replicates per compound.

The agent loads `SKILL.md`, follows `references/pipeline.md`, and writes
results under `runs/<target>_<date>/` (prep reports + per-replicate MM/GBSA
outputs + `ranking.csv` + a short report).

## License

Apache-2.0 (see `LICENSE`).
