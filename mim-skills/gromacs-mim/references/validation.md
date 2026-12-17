# GROMACS MIM Validation

Use these checks to confirm that a deployment is ready, a job really ran on a
MetaX GPU, and downloaded artifacts match the reported metadata.

## Before Submission

- Use a prepared TPR that is compatible with the deployment's GROMACS 2026.1
  runtime. The API does not accept MDP, topology, coordinate, or force-field
  preparation files.
- Confirm the TPR represents the intended protocol, has a finite remaining run
  length, uses a supported MD integrator, and contains at most 100,000,000 atoms.
- For continuation, use a checkpoint that belongs to the uploaded TPR.
- Keep each TPR or checkpoint at or below 8 GiB. The JSON `request` part must
  be at or below 1 MiB, and the complete multipart body must be at or below
  16 GiB plus 16 MiB overhead.
- Use only documented request fields and presets. Do not send filesystem paths,
  GPU IDs, thread settings, environment variables, or raw GROMACS flags.

## Deployment And Readiness

For a local deployment, confirm that the host port defaults to `18011`, maps to
container port `8000`, and that the persistent work directory is mounted at
`/work`. GROMACS MIM does not use a model or input-directory mount.

```bash
MIM_API_PORT="${MIM_API_PORT:-18011}"
curl --fail --show-error --max-time 10 \
  "http://localhost:${MIM_API_PORT}/v1/health/ready" | jq .
```

A `200` readiness response should report both MACA device nodes, at least one
visible accelerator, an initialized GPU/FEP-capable GROMACS runtime, writable
work storage, and scheduler limits. A `503 SERVICE_NOT_READY` response means at
least one of those requirements is unavailable; inspect its structured details
and local container logs before submitting work.

## Standard GPU Job

1. Submit a small known-good TPR with `preset: "standard_gpu"`, a short `nsteps`
   value, and the default log, energy, final-structure, and checkpoint artifacts.
2. Require submission status `202`, then poll the returned `status_url` with a
   finite deadline until `completed`, `failed`, or `timed_out`.
3. Treat only `completed` as successful. A submission response or the presence
   of partial artifacts is not proof of successful simulation.
4. Confirm the runtime metadata and GROMACS log show actual MetaX accelerator
   use rather than CPU fallback.
5. Confirm normal GROMACS termination, sensible completed-step accounting, and
   finite timing, performance, and state summaries where present.
6. Stream every requested artifact to disk and verify its advertised basename,
   `size_bytes`, and SHA-256 before accepting it.

## FEP GPU Job

- Use `fep_gpu` only with a TPR that already contains the intended free-energy
  lambda/window setup.
- Confirm the runtime metadata and log show that the FEP nonbonded GPU path was
  used, not merely that a GPU was visible.
- Treat the result as one executed FEP window. Do not report one job's terminal
  energy as delta-G or binding affinity; downstream BAR/MBAR and uncertainty or
  convergence analysis remain separate work.

## Continuation And Timeouts

- A continuation request contains exactly one JSON `request`, one `tpr`, and
  one `checkpoint` multipart field. Confirm the response hashes match both
  uploaded inputs.
- A continuation creates new, non-appending outputs. Keep prior artifacts if a
  combined trajectory or full-history analysis is needed.
- If the status is `timed_out`, do not call the job completed. Download and
  verify the checkpoint when available, then use it in a later request.
- If client-side polling reaches its deadline first, stop polling and report
  that the final server state is unknown; querying the same status URL later is
  safer than resubmitting immediately.

## Scientific Sanity Checks

- Preserve units: time in ps, energies in kJ/mol, temperature in K, pressure in
  bar, and performance in ns/day.
- Treat fatal errors, abnormal termination, LINCS or constraint warnings,
  NaN/infinite values, exploding state variables, and unexpected CPU execution
  as failures or explicit warnings.
- Retain TPR/checkpoint hashes, image and runtime versions, effective steps,
  accelerator outcome, request options, and artifact hashes for reproducibility.
- Never infer equilibration, convergence, stability, free energy, or binding
  affinity merely from HTTP success or a short completed run.
