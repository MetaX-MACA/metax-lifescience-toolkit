# MM/GBSA Pipeline — Orchestration & Handoff Contracts

This is the detailed orchestration for the `mmgbsa-binding-affinity` workflow.
The agent reasons over these steps and delegates each MD call to the
`openmm-mim` skill (or follows the request shapes below directly).
Deterministic glue (system prep, MM/GBSA rescoring, replicate pooling) uses
the bundled `scripts/`.

## 0. Setup

- Decide hosted endpoint vs local MetaX Docker MIM **once** (ask the user) and
  reuse that mode for every MIM call. Default local base URL:
  `http://localhost:18007` (override with `MIM_BASE_URL`).
- The simulation route is `POST <base>/biology/openmm/md/simulate` (no `/v1`
  prefix); only health/model routes use `/v1/...`.
- Send JSON with `Content-Type: application/json`. Local services need no auth
  header; add `Authorization: Bearer $MIM_API_KEY` only when a hosted
  deployment requires it.
- Verify readiness and the accelerator **before** any production MD:

```python
import os, requests
base = os.environ.get("MIM_BASE_URL", "http://localhost:18007")
requests.get(f"{base}/v1/health/ready", timeout=30).raise_for_status()
```

- Create the run directory `runs/<target>_<date>/` with one
  `compounds/<compound_id>/rep<N>/` directory per compound per replicate.

## 1. System prep — `scripts/prepare_complex.py`

Typical starting point per compound: a **raw receptor PDB** (e.g. a crystal
structure) and a **docked ligand SDF** whose 3D coordinates are in the
receptor frame. Prepare the solvated complex locally:

```bash
python scripts/prepare_complex.py \
  --protein_pdb inputs/<target>.pdb \
  --ligand_sdf inputs/<compound>.sdf \
  --ligand_resname UNK \
  --charge_method am1bcc \
  --output_dir runs/<target>_<date>/compounds/<compound_id>/
```

What it does: PDBFixer fixes the receptor (trims terminal gaps, rebuilds
internal missing residues, adds hydrogens at pH 7, removes crystal waters and
original ligands); the ligand SDF is merged at its docked coordinates; the
complex is solvated (default 1.0 nm padding, 0.15 M ionic strength,
neutralized); the ligand is parameterized with the SMIRNOFF force field
(default OpenFF 2.2.0 + AM1-BCC) and exported as `ligand.xml`; a 100-step
minimization smoke test catches severe clashes.

Outputs (all under `--output_dir`):

- `complex_solvated.pdb` — protein + ligand + water + ions, with box vectors
  (feeds the MIM `structure` and later `compute_mmgbsa.py --topology`).
- `ligand.xml` — standalone OpenMM ffxml with the ligand parameters (feeds the
  MIM `forcefield_xmls`; validated by a round-trip system build before writing).
- `ligand.sdf` — copy of the ligand SDF (rescoring input).
- `charged_ligand.json` — the charged OpenFF molecule; rescoring loads this so
  the exact MD charges are reused instead of being recomputed.
- `explicit_system.xml` — serialized explicit-solvent MD system; rescoring
  checks per-atom charge/LJ parity against it before scoring.
- `prep_report.json` — provenance: force fields, charge method, box vectors,
  atom counts, PDBFixer actions, energy check, warnings.

Prep caveats:

- **Nonstandard residues are kept, not replaced** (default): phosphorylated
  residues like TPO/SEP/PTR are parameterized by the bundled
  `software/ff14SB.xml` + `software/phosaa14SB.xml`, and protonation is
  force-field-driven so the phosphate is preserved. If system creation fails
  on an unsupported nonstandard residue, remove or cap it, or rerun with
  `--replace_nonstandard` — but note that converts e.g. TPO back to THR and
  silently loses the phosphate.
- Internal sequence gaps are rejected rather than modeled; rebuild them with
  an external tool before prep.
- The ligand SDF must carry the **docked 3D pose** with correct bond orders
  and protonation; the script refuses SDFs without a conformer.
- If inputs arrive **already prepared** (solvated complex PDB + ligand ffxml
  from another pipeline), skip this stage — but verify the consistency
  contract below and record provenance yourself.
- Optional `cofactor.sdf` (e.g. NADPH bound to the receptor) is handled at
  rescoring time (`compute_mmgbsa.py --cofactor_sdf`); keep the cofactor in
  the receptor PDB during prep if it should be part of the receptor subsystem.

**Consistency contract:** the ligand force field and charge method used for MD
(`ligand.xml` from this stage) must match what `compute_mmgbsa.py` uses at
rescoring. Prep writes `charged_ligand.json` (the charged OpenFF molecule) and
`explicit_system.xml` (the serialized MD system); rescoring reuses the cached
charges verbatim and verifies per-atom charge/LJ parity against the explicit
system before evaluating any frame (`parameter_parity.json`). Pass identical
`--charge_method` / `--ligand_ff` / `--ligand_resname` to both scripts; both
record them in their provenance JSON (`prep_report.json` and
`mmgbsa_summary.json`). A mismatch is a silent systematic error.

## 2. MD on MetaX GPU — `openmm-mim`

Request shape (per replicate; see `mim-skills/openmm-mim/references/api.md` for
the full schema):

```python
payload = {
    "structure": {"format": "pdb", "content": complex_pdb_text},  # or {"path": "/data/..."} with a read-only mount
    # Preferred: inline XML for every force field the system needs, in loading
    # order (protein, phosphorylated residues, water, ligand). Read the water
    # XML (amber14/tip3pfb.xml) from the local OpenMM data directory.
    "forcefield_xmls": [ff14sb_xml, phosaa14sb_xml, tip3pfb_xml, ligand_xml],
    # Alternative, only where the deployment mounts /data:
    # "forcefields": ["/data/ff14SB.xml", "/data/phosaa14SB.xml", "amber14/tip3pfb.xml", "/data/ligand.xml"],
    "precision": "mixed",
    "integrator": "LangevinMiddle",
    "temperature_K": 300.0,
    "friction_coeff_ps": 1.0,
    "step_size_ps": 0.002,          # 2 fs with HBonds; 4 fs only if the system was built with hydrogen mass repartitioning
    "nonbonded_method": "PME",      # prepared periodic system (CRYST1 / box vectors)
    "constraints": "HBonds",
    "minimize_energy": True,
    "set_velocities_to_temperature": True,
    "random_seed": <distinct per replicate>,
    "steps": <equilibration or window steps>,
    "output_format": "pdb",
}
```

Rules:

- Exactly one force-field input per request: `forcefield_xmls` (inline XML
  strings) **or** `forcefields` (installed names / `/data/...` paths). Mixing
  them or omitting both returns `422`. With `forcefield_xmls`, the water model
  XML must also be sent inline.
- The platform defaults to the service profile: `CUDA` on MACA/cu-bridge
  OpenMM images (MACA devices are exposed through the CUDA platform name).
  `platform_name` is optional and honored when sent; use `CPU` only for
  explicit debug runs.
- Confirm `result["runtime"]["platform_name"] == "CUDA"` on the first call.
  A silent CPU fallback on MetaX hardware is a validation failure — stop and
  report it.
- Minimize + equilibrate first (short run), inspect
  `state.potential_energy_kj_mol` and `warnings`, then start production.
- The MIM API schema has no barostat field: treat runs as NVT unless the
  deployment documents pressure control. Note the ensemble in the run record.
- Replicates differ only by `random_seed` (and velocity initialization).

## 3. Production trajectory retrieval

MM/GBSA needs **frames**, so the deployment must give them back. Probe this
before committing to a campaign:

- **Preferred — trajectory artifacts / mounted output.** Deployments that
  support long runs expose an output-directory mount, trajectory interval,
  checkpoints, and async job status (see
  `mim-skills/openmm-mim/references/parameters.md`, "Output controls"). Run
  production as one job per replicate and collect the DCD trajectory artifact.
- **Fallback — chunked windows (sync API, final PDB only).** Split production
  into W windows (e.g. 40 x 0.1 ns). Each window restarts from the previous
  window's `final_structure_pdb` (plus checkpoint, when the deployment returns
  one), and the final PDB of each window becomes **one frame**. Save frames as
  `compounds/<id>/rep<N>/frames/window_*.pdb`. Frames are spaced by the window
  length — equivalent to a large stride — so use many short windows rather than
  few long ones, and respect the service's per-request timeout.

Do not request long production MD as a single blocking call unless the
deployment explicitly documents long timeouts or async jobs.

## 4. MM/GBSA rescoring — `scripts/compute_mmgbsa.py`

Run locally in a Python environment with `openmm`, `openmmforcefields`,
`openff-toolkit`, `rdkit`, `MDAnalysis` (single-point GBn2 evaluations are
cheap; use `--platform CUDA` only when a local MetaX/CUDA OpenMM build exists):

```bash
python scripts/compute_mmgbsa.py \
  --topology compounds/<id>/complex_solvated.pdb \
  --trajectory compounds/<id>/rep<N>/production.dcd \
  --ligand_sdf compounds/<id>/ligand.sdf \
  --ligand_resname UNK \
  --skip_ns <~10% of production> \
  --stride 5 \
  --solute_dielectric 1.0 \
  --charge_method am1bcc \
  --output_dir compounds/<id>/rep<N>/
```

- Write outputs **directly under `rep<N>/`**: `pool_replicates.py` globs
  `compounds/<compound_id>/rep*/mmgbsa_summary.json`, so an extra
  subdirectory (e.g. `rep<N>/mmgbsa/`) makes the summaries invisible to
  pooling.
- `--trajectory` accepts one or more files: pass the DCD artifact, a
  multi-model PDB, or the chunked-fallback window PDBs
  (`--trajectory frames/window_*.pdb`).
- **PDB frames carry no time information.** MDAnalysis falls back to
  dt = 1 ps for PDB inputs, so `--skip_ns` has no effect on window-PDB
  frame lists — skip equilibration by dropping the early window files from
  the `--trajectory` list instead (e.g. pass `window_003..window_020` to
  skip the first 2 x 10 ps), and use `--stride 1` since window spacing is
  already coarse.
- `--charge_method am1bcc` needs AmberTools' `sqm` on `PATH`; `mmff94` /
  `gasteiger` (RDKit) are cruder fallbacks for screening. Use the same method
  the MD system was built with.
- With a cofactor: add `--cofactor_sdf cofactor.sdf --cofactor_resname NDP`.
- Non-standard naming / multi-chain receptors: `--ligand_sel` /
  `--cofactor_sel` take full MDAnalysis selections.

Outputs per replicate: `mmgbsa_frames.csv` (per-frame E_complex, E_receptor,
E_ligand, dG) and `mmgbsa_summary.json` (mean / std / SEM + full provenance).

## 5. Replicates + pooled ranking — `scripts/pool_replicates.py`

Run >= 3 replicates per compound (stages 2-4, distinct seeds), then:

```bash
python scripts/pool_replicates.py \
  --results_root runs/<target>_<date>/compounds \
  --output runs/<target>_<date>/ranking.csv
```

The script pools each compound's replicate means into `ranking.csv`
(pooled dG = mean of replicate means; honest SEM = std of means / sqrt(n);
spread = max - min) and flags compounds with `spread > --max_spread`
(default 5 kcal/mol) as untrusted. Rank by pooled dG among trusted compounds
only. Rationale: `references/validation.md`.

## 6. Report

Write `runs/<target>_<date>/report.md`: target, compounds, prep provenance
(`prep_report.json` per compound), force field / charge method, MD protocol
(length, timestep, ensemble, replicates, MIM mode and endpoint), dielectric
choice, the ranked table with pooled dG and trust flags, held-back compounds
with their replicate spreads, and the absolute-dG / entropy caveats.

## Branching summary

- **Raw PDB + docked SDF** → `scripts/prepare_complex.py` (stage 1).
- **Inputs already prepared elsewhere** → skip stage 1, but verify the
  consistency contract (same ligand FF / charges / resname for MD and
  rescoring) and record provenance.
- **Nonstandard residue without a force-field template** → remove/cap it, or
  `--replace_nonstandard` (loses the modification); never invent parameters.
- **Deployment returns no trajectory** → chunked-window fallback (stage 3).
- **No barostat in the API** → NVT production; record the limitation.
- **Platform is not CUDA on MetaX hardware** → stop; fix the deployment before
  burning MD.
- **Replicate spread too large** → extend MD, add replicates, or hold the
  compound back from the ranking.
- **Charged ligands (|q| >= 2)** → rank within charge states only, never
  across.
