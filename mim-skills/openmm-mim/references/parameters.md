# OpenMM MIM Parameters

## Structure formats

Baseline MIM support should accept inline PDB:

```json
{"structure": {"format": "pdb", "content": "<PDB text>"}}
```

Optional deployment-specific formats may include:

- `pdbx` or `cif` for mmCIF/PDBx.
- `prmtop-inpcrd` for Amber topology and coordinates.
- `gro-top` for Gromacs coordinates and topology.
- `psf-crd` for CHARMM-style inputs.

Do not invent topology or ligand parameter files. If the structure contains
ligands, nonstandard residues, membranes, or cofactors, ask for compatible
parameters or use a documented prepared-system workflow.

## Force fields

Common portable choices:

- Amber14 protein and water: `["amber14-all.xml", "amber14/tip3pfb.xml"]`
- Amber14 TIP3P: `["amber14-all.xml", "amber14/tip3p.xml"]`
- Amber99SB plus TIP3P: `["amber99sb.xml", "tip3p.xml"]`
- CHARMM36, if installed in the image: `["charmm36.xml", "charmm36/water.xml"]`

Force-field XML availability depends on the OpenMM image. If a request fails
while loading force fields, report the exact missing XML and ask for the
deployment-supported list or inspect `/v1/models`.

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
- `Brownian`: overdamped dynamics.

Keep timestep conservative for smoke tests. If energies blow up, reduce
`step_size_ps`, run minimization, validate parameters, and shorten the run.

## Nonbonded methods and constraints

Common nonbonded methods:

- `NoCutoff`: generic tiny or nonperiodic smoke tests.
- `CutoffNonPeriodic`: nonperiodic cutoff.
- `CutoffPeriodic`: periodic cutoff without PME.
- `Ewald`: classic Ewald.
- `PME`: periodic systems with electrostatics; use for prepared solvated systems
  that include box information such as `CRYST1` or explicit box vectors.

Common constraints:

- `HBonds`: default for biomolecular MD.
- `AllBonds`: allows larger timesteps but changes dynamics.
- `HAngles`: constrain hydrogen-involving angles where supported.
- `None`: debug or special workflows.

## Output controls

For synchronous API calls, prefer:

```json
{"output_format": "summary"}
```

Use `output_format: "pdb"` when the user needs the final coordinates. Use
trajectory or checkpoint artifacts only when the service documents mounted output
directories or async job support.

For long production runs, require:

- checkpoint path and interval;
- trajectory interval;
- state-data interval;
- output directory mount;
- async job status or progress endpoint.

Do not run long production MD as a single blocking request unless the deployment
explicitly supports it.
