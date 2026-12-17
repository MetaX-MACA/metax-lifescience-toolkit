# OpenMM MIM Validation

## Service readiness

Check:

- `GET /v1/health/live` returns a successful liveness status; obtain model IDs
  from `/v1/models` and schema capabilities from `/openapi.json`.
- `GET /v1/health/ready` returns HTTP 200 and readiness true. Some deployments expose diagnostic objects; use container
  logs/runtime hardware inspection when details are absent. A true value alone
  does not prove that an optional custom data file is mounted.
- `GET /v1/models` includes an OpenMM MD model such as `openmm-8.0.0-md`.
- `GET /v1/metrics` returns Prometheus-formatted metrics.

For MACA containers, missing `/dev/mxcd` or `/dev/dri` should make readiness
fail or clearly report unavailable accelerator status.

## API contract checks

Validate:

- `structure.format`, `structure.content` or `structure.path`, `forcefields`,
  `platform_name`, `precision`, and `steps` types.
- enums for platform, precision, integrator, nonbonded method, constraints, and
  output format.
- nonnegative step counts and short synchronous smoke requests; inspect the
  deployed schema for any additional step limit.
- error responses for malformed PDB, missing force-field XML, and unsupported
  platform.

## Custom force-field checks

- Provide either `forcefields` for installed names or `forcefield_xmls` for
  complete XML text. Check that each accepts 1–16 entries and that supplying
  both, neither, or an empty list returns 422.
- Inline XML must be well formed with root `ForceField`; XML declarations,
  comments, and a BOM before the root are accepted. DTD/entity declarations,
  `Script`, `InitializationScript`, and `Include` are not supported for inline
  content. Invalid content returns 422 with the affected list index.
- Custom server XML paths return 422 even if the files exist. Built-in resource
  names such as `amber14/tip3pfb.xml` remain valid.
- For a protein-ligand check, use a prepared complex with its compatible ligand
  XML and protein/water parameters. Minimize and run 10 steps, then verify
  `completed`, CUDA, finite energies, the requested step count, and a final PDB
  when requested. A small water simulation verifies basic execution; validation
  of a ligand system requires that system's actual prepared inputs.

## Real simulation checks

Default container tests should include one real OpenMM run:

1. Start the built image.
2. Wait for `/v1/health/ready`.
3. Submit a tiny known-good PDB request with minimization and 10-100 steps.
4. Assert the response status is `completed`.
5. Assert `runtime.platform_name` is `CUDA` for MACA acceptance unless CPU was
   explicitly requested.
6. Assert potential energy is finite.
7. Assert returned step count matches the request.
8. Assert final PDB or artifact metadata is present when `output_format` requests it.

Smoke tests may use CPU in source-only environments, but container acceptance on
MACA should prove accelerator visibility and real dynamics.

## Troubleshooting map

| Symptom | Likely cause | Next step |
|---|---|---|
| `422` during system creation | bad PDB, missing hydrogens, unsupported residue, missing force field | Report the exact OpenMM message and ask for prepared input |
| readiness not ready | missing device, OpenMM import failure, bad profile | Inspect ready JSON and container logs |
| CPU platform returned unexpectedly | CUDA/MACA device unavailable or fallback allowed | Check `/dev/mxcd`, `/dev/dri`, platform list, and profile |
| NaN energy | unstable geometry, bad parameters, large timestep | minimize, reduce timestep, validate input parameters |
| timeout | too many steps or large system | reduce steps or use async job API |
