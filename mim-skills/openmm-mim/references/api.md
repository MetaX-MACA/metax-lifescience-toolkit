# OpenMM MIM - Full API Reference

## Endpoints

| Mode | Simulation | Health check |
|------|------------|--------------|
| Existing MIM API | `POST <OPENMM_MIM_BASE_URL>/biology/openmm/md/simulate` | deployment-specific |
| Local Docker MIM | `POST http://localhost:${MIM_API_PORT:-18007}/biology/openmm/md/simulate` | `GET http://localhost:${MIM_API_PORT:-18007}/v1/health/ready` |

Base service endpoints:

- `GET /v1/health/live`
- `GET /v1/health/ready`
- `GET /v1/models`
- `GET /v1/metrics`
- `POST /biology/openmm/md/simulate`
- `GET /biology/openmm/md/runs/{run_id}/artifacts/{name}`
- `POST /biology/openmm/md/submit`
- `GET /biology/openmm/md/jobs`
- `GET /biology/openmm/md/jobs/{job_id}`
- `POST /biology/openmm/md/jobs/{job_id}/cancel`
- `GET /biology/openmm/md/jobs/{job_id}/artifacts/{name}`


Use JSON on `POST /biology/openmm/md/simulate` and `POST /biology/openmm/md/submit`
(`application/json` or `application/*+json`; missing/unsupported media type returns
`400 unsupported_content_type`). `POST /biology/openmm/md/jobs/{job_id}/cancel`
requires no request body. Request bodies are capped at **1 GiB (1,073,741,824 bytes)**
across both declared `Content-Length` and streamed bytes (`413 request_too_large`).

## Request body schema

### Top-level fields

| Field | Type | Required | Default | Description |
|---|---|---|---|---|
| `structure` | StructureInput | yes | - | Molecular structure (`format: "pdb"` only) |
| `forcefields` | list[string] | one of the two | — | 1–16 installed force-field names in loading order (must not coexist with `forcefield_xmls`, even as `null`) |
| `forcefield_xmls` | list[string] | one of the two | — | 1–16 complete XML strings in loading order (must not coexist with `forcefields`, even as `null`) |
| `platform_name` | string or null | no | service default | `CUDA`, `CPU`, or `Reference`; null selects the active profile default |
| `precision` | string | no | `mixed` | `single`, `mixed`, or `double` |
| `steps` | int | no | `1000` | Nonnegative integration steps; choose short synchronous smoke runs |
| `temperature_K` | float | no | `300.0` | Integrator temperature; >0 to 5000 |
| `step_size_ps` | float | no | `0.004` | Timestep in picoseconds; >0 to 0.02 |
| `friction_coeff_ps` | float | no | `1.0` | Langevin/Brownian friction coefficient; >0 to 1000 |
| `integrator` | string | no | `LangevinMiddle` | `LangevinMiddle`, `Langevin`, `NoseHoover`, `Andersen`, `Verlet`, or `Brownian` |
| `nonbonded_method` | string | no | `NoCutoff` | `NoCutoff`, `CutoffNonPeriodic`, `CutoffPeriodic`, `Ewald`, or `PME`; periodic methods require box information |
| `nonbonded_cutoff_nm` | float | no | `1.0` | Nonbonded cutoff in nanometers; >0 to 10 |
| `constraints` | string | no | `HBonds` | `None`, `HBonds`, `AllBonds`, or `HAngles` |
| `minimize_energy` | bool | no | `true` | Run minimization before dynamics |
| `minimize_max_iterations` | int | no | `1000` | Max minimization iterations; 0 to 100000 |
| `set_velocities_to_temperature` | bool | no | `true` | Initialize velocities |
| `random_seed` | int or null | no | service default | Reproducibility seed; null uses OpenMM default, otherwise 1 to 2147483647 |
| `output_format` | string | no | `summary` | `summary` or `pdb` |
| `barostat` | string | no | `none` | `none` or `MonteCarloBarostat` (isotropic NPT; requires periodic `nonbonded_method`, box vectors, and thermostatted integrator) |
| `pressure_bar` | float | no | `1.0` | Target pressure in bar for NPT; >0 to 100000 |
| `barostat_interval` | int | no | `25` | Step interval between MonteCarloBarostat volume moves; 1 to 10000 |
| `outputs` | list[string] or null | no | `null` | Optional 1–8 artifact kinds (`pdb`, `trajectory`, `state_data`, `checkpoint`) written under `MIM_OUTPUT_ROOT` (default `<work_root>/runs`). Omitting `outputs` implicitly enables `trajectory`/`state_data` when their intervals are set; explicit `outputs` requires matching intervals for requested kinds. |
| `trajectory_format` | string | no | `dcd` | Trajectory format (`dcd`) |
| `trajectory_interval` | int or null | no | `null` | Step interval for DCD trajectory output; when trajectory output is enabled, must satisfy `1 <= trajectory_interval <= steps` (`steps > 0`) |
| `state_data_interval` | int or null | no | `null` | Step interval for CSV thermodynamic log output; when state-data output is enabled, must satisfy `1 <= state_data_interval <= steps` (`steps > 0`) |
| `run_name` | string or null | no | `null` | Optional label prefix for the generated `run_id` directory (max 128 chars) |
| `checkpoint` | string or null | no | `null` | Inline resume state (`state_xml` XML containing `<State` or valid base64 `chk` bytes; not a file path). Defaults `minimize_energy` and `set_velocities_to_temperature` to `false` when omitted. |
| `checkpoint_format` | string | no | `state_xml` | `state_xml` (portable XML format) or `chk` (binary, platform/precision-specific) |
| `checkpoint_interval` | int or null | no | `null` | Periodic checkpoint interval; whenever set, must satisfy `1 <= checkpoint_interval <= steps` (`steps > 0`) and enables checkpoint output |
| `parent_run_id` | string or null | no | `null` | Optional lineage label (max 128 chars) recorded in `checkpoint_meta.json` |
| `implicit_solvent` | string | no | `none` | `none`, `OBC1`, `OBC2`, `GBn`, `GBn2`, or `HCT` (requires non-periodic `nonbonded_method`; mutually exclusive with active `alchemical` mode and `implicit/`/`_obc`/`gbn` names in `forcefields`) |
| `solute_dielectric` | float | no | `1.0` | Solute dielectric constant for implicit solvent; >0 to 1000 |
| `solvent_dielectric` | float | no | `78.5` | Solvent dielectric constant for implicit solvent; >0 to 1000 |
| `nose_hoover_chain_length` | int | no | `3` | Chain length for `NoseHoover` integrator; 1 to 20 |
| `andersen_collision_freq_ps` | float or null | no | `null` | Collision frequency (1/ps) for `Andersen` thermostat (>0 to 1000); defaults to `friction_coeff_ps` |
| `temperature_schedule` | list[TemperatureSegment] or null | no | `null` | 1–64 segments `{from_K, to_K, steps, ramp_intervals=10}`; forbids `Verlet`; if `steps` is omitted it defaults to the sum of segment steps, otherwise must match exactly |
| `restraints` | list[RestraintSpec] or null | no | `null` | 1–256 harmonic restraints (`position`, `distance`, `angle`, `dihedral`); see nested schema below |
| `alchemical` | AlchemicalConfig or null | no | `null` | Single-window absolute alchemical decoupling/annihilation; see nested schema below |

### Nested schemas (`RestraintSpec`, `AlchemicalConfig`, Async Jobs)

- **`RestraintSpec`**:
  - `position`: exactly one of `atoms` (1–100,000 0-based indices) or non-blank `selection` (max 512 chars), plus `force_constant_kj_mol_nm2` in `(0, 1e8]`.
  - `distance`: 2 distinct `atoms`, `target_nm` in `[0, 1000]`, `force_constant_kj_mol_nm2` in `(0, 1e8]`.
  - `angle`: 3 distinct `atoms`, `target_deg` in `[0, 180]`, `force_constant_kj_mol_rad2` in `(0, 1e8]`.
  - `dihedral`: 4 distinct `atoms`, `target_deg` in `[-180, 360]`, `force_constant_kj_mol_rad2` in `(0, 1e8]`.
- **`AlchemicalConfig`**: `mode` (`none` | `decoupling` | `annihilating`), active mode requires exactly one of `ligand_atoms` (1–10,000) or non-blank `ligand_selection` (max 512 chars); `lambda_electrostatics`/`lambda_sterics` in `[0, 1]` (default `1.0`); `soft_core_alpha` in `(0, 5]` (default `0.5`); `soft_core_sigma_nm` in `(0, 2]` (default `0.3`); `evaluate_lambda_states` (1–64 `{lambda_electrostatics, lambda_sterics}`); `output_dudl` (default `false`); `energy_eval_interval` (`>= 1`, required and `<= steps` when `steps > 0` and evaluation/TI is enabled; optional for `steps == 0` single-point evaluation).
- **Async jobs (`POST /biology/openmm/md/submit`)**: accepts `SimulateRequest` plus optional `name` (max 128 chars), returns `202` with `{job_id, status: "queued", name, created_at}`. Queue capacity defaults to 32 pending jobs (`MIM_MAX_QUEUED_JOBS`, full -> `429 queue_full`), retaining up to 256 records in memory. `GET /biology/openmm/md/jobs/{job_id}` and `POST /biology/openmm/md/jobs/{job_id}/cancel` return `{job_id, name, status, created_at, started_at, finished_at, run_id, progress: {steps_done, total_steps, elapsed_seconds, ns_per_day}, result, artifacts, error}` with `status` in `queued | running | cancelling | cancelled | completed | failed`. Job records are **in-process only** (restarting the service clears job IDs; persisted run files remain under `MIM_OUTPUT_ROOT` keyed by `run_id`).

### Force-field inputs

Send exactly one of `forcefields` or `forcefield_xmls` as a nonempty list (do
not include the other key even with value `null`). Omitting both, providing
both, or sending an empty list or null returns 422.

- `forcefields` resolves installed names such as `amber14/tip3pfb.xml`.
- `forcefield_xmls` contains the complete XML for all required force fields,
  including protein, water, and ligand parameters as applicable. Submit the
  file contents. Server XML paths are unsupported.
- Inline XML must have root `ForceField`. Raw case-insensitive `<!DOCTYPE` /
  `<!ENTITY` declarations (even inside XML comments) and `Script`,
  `InitializationScript`, or `Include` elements return 422.
- Each XML string has no separate size cap beyond the 1 GiB HTTP body limit.
- XML validation errors identify entries as `forcefield_xmls[index]`, starting at zero.

### StructureInput object

| Field | Type | Required | Description |
|---|---|---|---|
| `format` | string | yes | `pdb` |
| `content` | string | conditional | Inline structure content |
| `path` | string | conditional | Container-readable path under an optional read-only data mount, such as `/data` |
| `name` | string | no | Optional structure name, max 128 characters; echoed in response artifacts as a structure identifier |

Provide exactly one of `content` or `path`.

Generic inline PDB smoke request:

```json
{
  "structure": {
    "format": "pdb",
    "content": "ATOM      1  N   ALA A   1 ..."
  },
  "forcefields": ["amber14-all.xml", "amber14/tip3pfb.xml"],
  "platform_name": "CUDA",
  "precision": "mixed",
  "steps": 1000,
  "nonbonded_method": "NoCutoff",
  "minimize_energy": true,
  "output_format": "summary"
}
```

Treat the short `ATOM ...` content above as a schema placeholder, not a
scientifically meaningful or guaranteed runnable structure. Use a known-good
prepared PDB fixture for tests. For prepared periodic fixtures, such as solvated
systems with a valid `CRYST1` record, set `nonbonded_method: "PME"`.

### Response schema

```json
{
  "status": "completed",
  "model_id": "openmm-8.0.0-md",
  "run_id": null,
  "runtime": {
    "engine": "openmm",
    "openmm_version": "8.0",
    "platform_name": "CUDA",
    "precision": "mixed"
  },
  "simulation": {
    "steps": 1000,
    "atom_count": 1024,
    "elapsed_seconds": 2.3,
    "ns_per_day": 74.1,
    "ensemble": "NVT"
  },
  "state": {
    "potential_energy_kj_mol": -12345.6,
    "kinetic_energy_kj_mol": 1234.5,
    "total_energy_kj_mol": -11111.1,
    "temperature_K": 300.4,
    "volume_nm3": null,
    "density_g_cm3": null
  },
  "final_structure_pdb": "MODEL        1\n...",
  "final_checkpoint": null,
  "alchemical": null,
  "artifacts": [],
  "warnings": []
}
```

Each entry in `artifacts` has `{name, type, path, url, size_bytes}` (with
`path`, `url`, `size_bytes` nullable for echoed structure names; filter for
`artifact.get("url")` before downloading). On completed async jobs, top-level
`artifacts` rewrites downloadable URLs to
`/biology/openmm/md/jobs/{job_id}/artifacts/{name}`. Periodic runs (NVT or NPT
with `CutoffPeriodic`/`Ewald`/`PME`) populate `state.volume_nm3` and
`state.density_g_cm3` (null for non-periodic runs). When `alchemical` is active,
`alchemical` returns `{mode, ligand_atom_count, lambda_electrostatics,
lambda_sterics, n_samples, mean_dudl_electrostatics_kj_mol,
mean_dudl_sterics_kj_mol}`, and enabling `evaluate_lambda_states` or
`output_dudl` automatically writes `alchemical_energies.json` to `artifacts`
even when `outputs` is omitted. When `outputs` includes `"checkpoint"`,
`final_checkpoint` is inlined up to 16 MiB and otherwise omitted with a warning
(download via `artifacts`).

## Error semantics

Custom JSON errors use `{"detail": "...", "error_type": "..."}`; schema and
engine input errors (`422`) use FastAPI's `{"detail": [...]}` list shape.

- `400`: `malformed_json`, `unsupported_content_type`, or `invalid_artifact_path`.
- `404`: `job_not_found`, `artifact_not_found` (also returned for unknown `job_id` on the job-artifact download route), or unknown route.
- `413`: `request_too_large` (body exceeds 1 GiB).
- `422`: request schema/XML validation failure, unsupported inline XML, or inputs that cannot be built into an OpenMM system.
- `429`: `queue_full` on `POST /biology/openmm/md/submit` when pending jobs reach `MIM_MAX_QUEUED_JOBS`.
- `500`: `runtime_error` (simulation or artifact write failure) or `internal_error`.
- `503`: `not_ready` (engine uninitialized or missing accelerator) or `engine_busy` (sync `/simulate` timed out waiting for the GPU lock; default 5s via `MIM_SYNC_LOCK_TIMEOUT_SECONDS`).

Health/discovery note: `GET /v1/health/ready` returns a bare JSON boolean
(`true` or `false`, HTTP 503 when not ready); `GET /v1/models` returns the
service model metadata (`openmm-8.0.0-md`) and does not enumerate installed
force-field XMLs.

For user-facing answers, include the response body detail and the route called.
