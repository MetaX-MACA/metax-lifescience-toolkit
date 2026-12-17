# GROMACS MIM Parameter Guidance

The current API runs one prepared GROMACS TPR. Preparation and scientific
choices stay outside the service boundary; the API exposes only controls that
can be validated without accepting arbitrary GROMACS commands.

## Prepared TPR Upload

A TPR already contains topology, coordinates, integrator, timestep, run length,
thermostat/barostat, constraints, free-energy settings, output intervals, and
other simulation semantics. Build and validate it with a GROMACS version
compatible with the service's installed 2026.1 runtime. Upload it as the
required binary `tpr` part of `multipart/form-data`; place `name`, `request_id`,
and `options` in the separate JSON `request` part.

- A TPR upload is limited to 8 GiB. The service streams it into the private
  job directory while computing its size and SHA-256; it does not load the
  entire file into memory.
- The complete multipart body is limited to 16 GiB plus 16 MiB overhead so it can
  contain one maximum-size TPR and one maximum-size checkpoint.
- At most four uploads may be active, and each must finish within 86400 seconds.
- Client filenames are never interpreted as paths. The service stores the TPR
  as the fixed private basename `input.tpr`.
- The service validates TPR readability, finite run length, atom count, and
  installed-build compatibility before queue admission.
- The TPR must use a supported molecular-dynamics integrator. The current API
  does not accept minimization, normal-mode, rerun, or test-particle insertion
  jobs through this endpoint.
- The API does not accept `.mdp`, `.gro`, `.top`, `.itp`, force-field trees, or
  `grompp` flags.

## Presets

### `standard_gpu`

Use for ordinary prepared MD. It requires actual GPU execution. The service
targets nonbonded work to the accelerator and uses its fixed configuration for
compatible PME, bonded, update, threads, affinity, and device assignment.
Update uses native `auto` selection: integrators or coupling configurations
incompatible with GPU update use CPU update while nonbonded work stays on GPU.

### `fep_gpu`

Use only when the TPR already defines a free-energy perturbation calculation.
This preset activates the repository's nonbonded FEP-on-GPU path corresponding
to `-nbfe gpu`. It does not create lambda states, topology A/B parameters,
windows, replicas, or a free-energy estimator.

Clients choose only these presets; separate booleans such as `nb_gpu`,
`pme_gpu`, or `nbfe_gpu` are not accepted.

## Effective Steps And Wall Time

```json
{
  "options": {
    "nsteps": 1000,
    "max_walltime_seconds": 600
  }
}
```

- `nsteps: null` or omission uses the remaining TPR run length. With a
  checkpoint, remaining steps are measured from checkpoint state to the TPR
  target. The service rejects unlimited, already-completed, zero, negative, or
  more than 1,000,000,000 effective steps.
- An explicit `nsteps` in `1..1000000000` means new integration steps attempted by
  this job, including for continuation. It overrides runtime behavior only; the
  uploaded TPR is never modified.
- `max_walltime_seconds` is a service safety limit in `1..604800`, default 3600.
  It does not promise that the job will finish within that time.
- When wall time is reached, request a safe GROMACS stop, retain the checkpoint
  when written, and set job status to `timed_out` rather than `completed`.
- Never silently clamp or split the requested/effective steps.

The current deployment also limits a TPR to 100,000,000 atoms, one active
job, eight queued jobs, and 32 GiB of service-owned output per job.

## Checkpoint Continuation

Provide the optional binary `checkpoint` multipart part alongside the required
`tpr` and JSON `request` parts. The checkpoint is limited to 8 GiB and is
stored as the fixed private basename `input.cpt`.

- Validate that the checkpoint can continue the supplied TPR before admission.
- Keep it in the new service-owned job directory; never modify the uploaded
  TPR or checkpoint.
- Produce non-appending output in the new workspace. A continuation does not
  require old trajectory/log/energy files and cannot overwrite them.
- Record the new job's start/end times and completed steps. Do not present them
  as the full history unless prior artifacts are also analyzed separately.

## Output Artifacts

The request may select 1-6 unique types:

| Type | Typical file | Media type | Meaning |
|---|---|---|---|
| `log` | `md.log` | `text/plain` | GROMACS configuration, progress, warnings, and performance |
| `energy` | `ener.edr` | `application/octet-stream` | Binary energy frames |
| `final_structure` | `confout.gro` | `chemical/x-gromacs-gro` | Final coordinates when GROMACS writes them |
| `checkpoint` | `state.cpt` | `application/octet-stream` | Continuation state |
| `compressed_trajectory` | `traj_comp.xtc` | `chemical/x-xtc` | Compressed coordinate trajectory |
| `full_precision_trajectory` | `traj.trr` | `chemical/x-trr` | Full-precision trajectory/velocity/force data as encoded by the TPR |

The default is `log`, `energy`, `final_structure`, and `checkpoint`. Selecting an
artifact publishes it if the TPR generated it; selection does not rewrite TPR
output intervals. Missing requested artifacts become warnings, not fabricated
empty files.

Download artifacts through their returned URLs. Verify `size_bytes` and
`sha256`; never use or expose `/work` paths in client code.

## Server-Owned Runtime Settings

The service has one built-in validated runtime configuration that
owns:

- selected GPU and visible device set;
- thread-MPI/OpenMP counts, CPU pinning, NUMA policy, PME ranks, and task mapping;
- MPS/VF/direct-GPU-communication and PME-decomposition configuration;
- gmxapi/libgromacs build flavor and FEP capability;
- queue concurrency, work storage, retention, and scheduler behavior.

The API reports the actual accelerator outcome but cannot change these fields
per request. There is no runtime-configuration selector in the current API.

## Unsupported By The Current API

- Online `grompp`, force-field/topology preparation, solvation, ion placement,
  or ligand parameterization.
- Multiple TPR members, replica exchange, ensembles, multi-simulation (`-multidir`),
  multi-GPU, external MPI, or multi-node launch.
- Arbitrary `gmx` analysis tools, stdin selections, shell pipelines, environment
  variables, native command strings, output basenames, or filesystem paths.
- All-CPU fallback. A GPU preset fails when accelerator execution is unavailable;
  CPU update selected by `-update auto` is supported alongside GPU nonbonded work.
- Inferring equilibrium, convergence, binding affinity, or free energy from a
  short job or a single FEP window.
