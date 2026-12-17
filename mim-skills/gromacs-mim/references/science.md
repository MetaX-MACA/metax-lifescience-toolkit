# GROMACS MIM Scientific Guidance

GROMACS integrates molecular-dynamics equations for an already prepared
molecular system. The MIM service standardizes execution and artifact handling;
it does not replace system preparation or scientific protocol design.

## Best-Fit Uses

- Run a prepared GROMACS 2026.1-compatible TPR on a MetaX GPU.
- Perform a bounded MD smoke test or reproduce a known benchmark.
- Continue a validated simulation from a matching checkpoint.
- Execute a prepared free-energy perturbation window with the repository's
  FEP-on-GPU path.
- Collect GROMACS log, EDR, final coordinates, checkpoint, and requested
  trajectory artifacts through a stable API.

Use OpenMM MIM instead when the intended workflow starts from an inline PDB and
expects the service to construct an OpenMM system from force-field XMLs. Use a
native GROMACS preparation workflow before this API when `.mdp`, coordinates,
topologies, or force-field files still need `grompp`.

## Input Responsibility

The TPR fixes most scientific semantics, including topology, starting state,
integrator, timestep, constraints, cutoffs, coupling, lambda settings, and
output intervals. A readable TPR is not necessarily scientifically valid.

Before submission, verify:

- topology and parameters cover every atom and chemical state;
- protonation, periodic box, solvent, ions, restraints, and starting geometry
  match the intended protocol;
- minimization/equilibration requirements have been satisfied;
- timestep, constraints, thermostat, barostat, cutoffs, and PME settings are
  appropriate;
- the requested step override does not invalidate the protocol.

The API does not silently alter these values to make a job run.

## Result Interpretation

- `start_time_ps` and `end_time_ps` are simulation time in picoseconds.
- Energy fields are in kJ/mol, temperature is kelvin, and pressure is bar.
- `ns_per_day` is a wall-clock throughput estimate. It is not elapsed simulation
  time, convergence, accuracy, or a cross-system scientific score.
- A finite final energy and normal GROMACS completion establish runtime success,
  not equilibrium or biological validity.
- Temperature and pressure fluctuate. Interpret them against the ensemble,
  coupling constants, system size, equilibration phase, and time series rather
  than a single terminal value.
- A checkpoint is restart state, not a portable trajectory substitute. Continue
  it only with a compatible TPR and GROMACS build.

## FEP-On-GPU

`preset: "fep_gpu"` accelerates nonbonded free-energy work already described by
the TPR. It does not calculate a final binding free energy on its own.

A meaningful free-energy workflow normally requires a planned set of lambda
states/windows, adequate sampling, equilibration, overlap checks, replicate or
uncertainty analysis, and a suitable estimator such as BAR/MBAR. Do not report
the energy or performance of one MIM job as ΔG or binding affinity.

Record whether `fep_gpu` was actually used and retain the TPR, checkpoint, EDR,
log, and downstream analysis provenance for every window.

## Reproducibility

Retain:

- exact TPR SHA-256 and optional checkpoint SHA-256;
- MIM image identifier, GROMACS/gmxapi version, build flavor, and
  preset;
- request JSON, effective steps, wall-time limit, and terminal response;
- hardware model/count, thread and task mapping from the server log;
- every published artifact and its SHA-256.

GPU reductions and parallel scheduling may prevent bitwise-identical results
across builds, devices, thread layouts, or execution modes. Compare conserved
quantities, distributions, and scientifically chosen tolerances instead of
requiring byte-identical trajectories unless the exact deployment guarantees it.

## Failure And Instability Signals

- GROMACS fatal errors, constraint failures, LINCS warnings, NaN/infinite
  energy, or abnormal termination.
- Exploding energy, temperature, pressure, density, or box dimensions.
- Unexpected CPU execution or missing GPU task assignment.
- A large gap between effective and completed steps without a documented
  wall-time safety stop.
- Missing checkpoint after an interrupted job when continuation is required.
- EDR/log values that disagree with the intended ensemble or input protocol.

Treat these as execution or input/protocol failures. Do not relabel a failed or
timed-out job as completed because some artifacts exist.
