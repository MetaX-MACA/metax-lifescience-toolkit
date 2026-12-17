# DiffDock Validation

## Input Checks

- Confirm the receptor string contains at least one ATOM record.
- Strip non-ATOM lines from user-provided receptor PDB files unless the task
  explicitly requires retaining a supported record type.
- Confirm `ligand_file_type` matches the ligand representation:
  - `"txt"` for SMILES;
  - `"sdf"` for SDF;
  - `"mol2"` for MOL2.
- Reject empty ligand strings before calling the endpoint.
- For SMILES, optionally validate with RDKit when available, but do not make
  RDKit a hard requirement for the skill.

## Response Checks

- `ligand_positions` exists, is non-empty, and contains SDF-format strings.
- `position_confidence` exists and has the same length as `ligand_positions`.
- Confidence values are numeric and finite.
- Save each pose to a separate `.sdf` file with rank and confidence in the
  filename.
- Save request metadata and response metadata for reproducibility.

## Scientific Checks

- Treat the top-ranked pose as a hypothesis, not proof of binding.
- Inspect poses in PyMOL, ChimeraX, or a similar viewer with the receptor.
- Look for obvious clashes, disconnected fragments, pose outside plausible
  pockets, and missing expected interactions.
- Do not convert confidence directly into binding affinity.
- For decision-making, combine docking with orthogonal evidence such as
  experimental data, affinity prediction, physics-based refinement, or medicinal
  chemistry review.

## Local Deployment Checks

- Docker startup uses the repository's existing debug/release image with
  `/dev/mxcd`, `/dev/dri`, group `video`, and all six artifacts mounted under
  `/models:ro`; do not create a standalone MIM target or delete the old image
  first.
- Set `MIM_API_PORT` to the host API port, using `18003` when it is unset, and
  access the service through `localhost`.
- Before GPU inference, run
  `python -m mim_service.diffdock.runtime_cli inspect --model-root /models --dry-run`,
  then poll `http://localhost:${MIM_API_PORT}/v1/health/ready` with a 600-second
  deadline;
  readiness must return HTTP 200 and report the expected `active_profile`, GPU,
  runtime, and artifact statuses.
- Local inference uses `/molecular-docking/diffdock/generate` with no `/v1/`
  prefix.
- Run `mim_service/diffdock/tests/run_container_tests.sh "$MIM_IMAGE"` for
  unit/contract and live API/GPU coverage.
- Starting an existing container preserves its image, mount, port, and device
  configuration. After a successful rebuild or configuration change, recreate
  it only with explicit authorization; on exit 137, inspect `.State.OOMKilled`
  and host OOM logs.
