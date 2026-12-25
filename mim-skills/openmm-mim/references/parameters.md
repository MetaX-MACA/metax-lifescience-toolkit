# OpenMM MIM Parameters

## Structure formats

The current OpenMM MIM API accepts **PDB only** (`structure.format: "pdb"`),
via inline `content` or container-mounted `path`:

```json
{"structure": {"format": "pdb", "content": "<PDB text>"}}
```

Other formats (`mmCIF/PDBx`, Amber `prmtop/inpcrd`, Gromacs `gro/top`, CHARMM
`psf/crd`) are not yet accepted directly by the API and must be converted to a
prepared PDB (with `CRYST1` for periodic systems) before submission.

Do not invent topology or ligand parameter files. If the structure contains
ligands, nonstandard residues, membranes, or cofactors, ask for compatible
parameters or use a documented prepared-system workflow.

## Force fields

Common portable choices:

- Amber14 protein and water: `["amber14-all.xml", "amber14/tip3pfb.xml"]`
- Amber14 TIP3P: `["amber14-all.xml", "amber14/tip3p.xml"]`
- Amber99SB plus TIP3P: `["amber99sb.xml", "tip3p.xml"]`
- CHARMM36, if installed in the image: `["charmm36.xml", "charmm36/water.xml"]`

Force-field XML availability depends on the OpenMM image (`/v1/models` does not
list installed XMLs). If a request fails while loading force fields, report the
exact missing XML or supply self-contained XML via `forcefield_xmls`.

## Platforms and precision

Use `CUDA` by default for MACA/cu-bridge OpenMM images because the adapted build
usually exposes MACA devices through the CUDA platform name. Confirm the actual
platform in the response.

Platform choices:

- `CUDA`: accelerator path for MACA or CUDA builds.
- `CPU`: portable debug path; slower and not a MACA acceptance substitute.
- `Reference`: correctness/debug path; very slow.

Precision choices:

- `mixed`: default balance of speed and stability.
- `single`: fastest but less stable for some systems.
- `double`: more accurate but slower and hardware-dependent.

## Integrators

Default:

```json
{
  "integrator": "LangevinMiddle",
  "temperature_K": 300.0,
  "friction_coeff_ps": 1.0,
  "step_size_ps": 0.004
}
```

Other common integrators:

- `Verlet`: NVE-style deterministic integration.
- `LangevinMiddle`: recommended general-purpose stochastic integrator.
- `Langevin`: standard OpenMM Langevin integrator.
- `NoseHoover`: Nose-Hoover chain thermostat (`nose_hoover_chain_length`).
- `Andersen`: `AndersenThermostat` coupled with `VerletIntegrator` (`andersen_collision_freq_ps`).
- `Brownian`: overdamped dynamics.

Annealing is supported via `temperature_schedule` (1–64 segments of
`{from_K, to_K, steps, ramp_intervals=10}`), forbidding `Verlet` and updating
both thermostat and NPT barostat temperatures across ramp intervals. If `steps`
is omitted, it defaults to the sum of segment steps; otherwise it must equal
that sum.

## Implicit solvent

For non-periodic systems (`NoCutoff` or `CutoffNonPeriodic`), enable implicit solvent
via `implicit_solvent` (`OBC1`, `OBC2`, `GBn`, `GBn2`, `HCT`) with `solute_dielectric`
and `solvent_dielectric`. Do not duplicate `implicit/` / `_obc` / `gbn` XML names in
`forcefields`, and do not combine with active `alchemical` mode. For single-point
energy evaluation (e.g. MM/GBSA rescoring), set `minimize_energy: false` and
`steps: 0` (the response returns single-point potential/total energies).

## Restraints

Supply 1–256 `restraints` entries (`position`, `distance`, `angle`, or `dihedral`):

- `position`: exactly one of 0-based `atoms` or `selection` (e.g. `protein and name CA`,
  `resname HOH and name O`) + `force_constant_kj_mol_nm2`; uses `periodicdistance`
  in periodic systems.
- `distance`: 2 distinct `atoms`, `target_nm` in `[0, 1000]`, `force_constant_kj_mol_nm2`.
- `angle`: 3 distinct `atoms`, `target_deg` in `[0, 180]`, `force_constant_kj_mol_rad2`.
- `dihedral`: 4 distinct `atoms`, `target_deg` in `[-180, 360]`, `force_constant_kj_mol_rad2`
  (periodic harmonic potential wrapping across ±180°).

## Alchemical FEP

Single-window absolute alchemical decoupling (`decoupling`) or annihilation
(`annihilating`) is configured via `alchemical` (mutually exclusive with
`implicit_solvent`):

- Exactly one of `ligand_atoms` or `ligand_selection` (must not cut covalent bonds).
- Independent `lambda_electrostatics` and `lambda_sterics` in `[0, 1]` with Beutler
  soft-core Lennard-Jones (`soft_core_alpha=0.5`, `soft_core_sigma_nm=0.3`).
  Follow the standard two-stage schedule — turn off electrostatics first
  (`lambda_electrostatics`: `1 -> 0` at `lambda_sterics=1.0`), then turn off
  sterics (`lambda_sterics`: `1 -> 0` at `lambda_electrostatics=0.0`) — to avoid
  electrostatic collapse when charged atoms overlap with softened LJ cores.
- Pass `evaluate_lambda_states` (and `energy_eval_interval <= steps` when `steps > 0`;
  optional at `steps == 0`) to write cross-window reduced potentials `u_kn`
  (`alchemical_energies.json`, automatically persisted even if `outputs` is omitted)
  for BAR/MBAR, and `output_dudl: true` for 2nd-order finite-difference TI derivatives.

Keep timestep conservative for smoke tests. If energies blow up, reduce
`step_size_ps`, run minimization, validate parameters, and shorten the run.

## Nonbonded methods and constraints

Common nonbonded methods:

- `NoCutoff`: generic tiny or nonperiodic smoke tests.
- `CutoffNonPeriodic`: nonperiodic cutoff.
- `CutoffPeriodic`: periodic cutoff without PME.
- `Ewald`: classic Ewald.
- `PME`: periodic systems with electrostatics; use for prepared solvated PDBs
  that include a valid `CRYST1` record.

Common constraints:

- `HBonds`: default for biomolecular MD.
- `AllBonds`: allows larger timesteps but changes dynamics.
- `HAngles`: constrain hydrogen-involving angles where supported.
- `None`: debug or special workflows.

## Barostat (NPT)

By default `barostat: "none"` runs NVT (or NVE with `Verlet`). For isotropic NPT:

```json
{
  "barostat": "MonteCarloBarostat",
  "pressure_bar": 1.0,
  "barostat_interval": 25
}
```

Requirements: periodic `nonbonded_method` (`CutoffPeriodic`, `Ewald`, or `PME`),
periodic box vectors (`CRYST1`), and a thermostatted integrator (not `Verlet`).
Final PDB output synchronizes `CRYST1` to the final NPT box vectors, and
`state.volume_nm3` / `state.density_g_cm3` are populated.

## Output controls

For synchronous API calls, prefer:

```json
{"output_format": "summary"}
```

Use `output_format: "pdb"` when the user needs the final coordinates. To persist
DCD trajectories, CSV thermodynamic logs, or final PDB files under `MIM_OUTPUT_ROOT`
and download them via `GET /biology/openmm/md/runs/{run_id}/artifacts/{name}`:

```json
{
  "outputs": ["pdb", "trajectory", "state_data"],
  "trajectory_format": "dcd",
  "trajectory_interval": 250,
  "state_data_interval": 250,
  "run_name": "prod-window-1"
}
```

For long production runs, use:

- `POST /biology/openmm/md/submit` + `GET /biology/openmm/md/jobs/{job_id}` (in-process async queue);
- `outputs: ["trajectory", "state_data", "checkpoint"]` with `trajectory_interval`,
  `state_data_interval`, and `checkpoint_interval`;
- a mounted `MIM_OUTPUT_ROOT` directory (default `<work_root>/runs`);
- inline `checkpoint` (`state_xml` XML text or base64 `chk` bytes, NOT a file path)
  when resuming a subsequent window (downloadable from `final_state.xml` / `final.chk`
  or `final_checkpoint` when `<= 16 MiB`).
