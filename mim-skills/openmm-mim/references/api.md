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


Use JSON:

```http
Content-Type: application/json
```

## Request body schema

### Top-level fields

| Field | Type | Required | Default | Description |
|---|---|---|---|---|
| `structure` | StructureInput | yes | - | Molecular structure, usually PDB content |
| `forcefields` | list[string] | one of the two | — | 1–16 installed force-field names in loading order |
| `forcefield_xmls` | list[string] | one of the two | — | 1–16 complete XML strings in loading order |
| `platform_name` | string | no | service default | `CUDA`, `CPU`, `Reference`, or deployment-supported platform |
| `precision` | string | no | `mixed` | `single`, `mixed`, or `double` |
| `steps` | int | no | `1000` | Integration steps for synchronous requests |
| `temperature_K` | float | no | `300.0` | Integrator temperature |
| `step_size_ps` | float | no | `0.004` | Timestep in picoseconds |
| `friction_coeff_ps` | float | no | `1.0` | Langevin friction coefficient |
| `integrator` | string | no | `LangevinMiddle` | Integrator type |
| `nonbonded_method` | string | no | `NoCutoff` | Nonbonded method; use `PME` only for prepared periodic systems with box information |
| `nonbonded_cutoff_nm` | float | no | `1.0` | Nonbonded cutoff in nanometers |
| `constraints` | string | no | `HBonds` | Constraint mode |
| `minimize_energy` | bool | no | `true` | Run minimization before dynamics |
| `minimize_max_iterations` | int | no | `1000` | Max minimization iterations |
| `set_velocities_to_temperature` | bool | no | `true` | Initialize velocities |
| `random_seed` | int | no | service default | Reproducibility seed |
| `output_format` | string | no | `summary` | `summary`, `pdb`, or deployment-supported artifact mode |

Implementations may add async job endpoints for long simulations, but the
synchronous MIM endpoint should remain bounded and suitable for smoke tests.

### Force-field inputs

Send exactly one of `forcefields` or `forcefield_xmls` as a nonempty list.
Omitting both, providing both, or sending an empty list or null returns 422.

- `forcefields` resolves installed names such as `amber14/tip3pfb.xml`.
- `forcefield_xmls` contains the complete XML for all required force fields,
  including protein, water, and ligand parameters as applicable. Submit the
  file contents. Server XML paths are unsupported.
- Inline XML must have root `ForceField`. DTD/entity declarations,
  `Script`, `InitializationScript`, and `Include` return 422. Use
  self-contained XML definitions.
- Each XML string has no separate size cap.
- XML validation errors identify entries as `forcefield_xmls[index]`, starting at zero.

### StructureInput object

| Field | Type | Required | Description |
|---|---|---|---|
| `format` | string | yes | `pdb` for the portable baseline; deployments may support `pdbx`, `prmtop-inpcrd`, `gro-top`, or `psf-crd` |
| `content` | string | conditional | Inline structure content |
| `path` | string | conditional | Container-readable path under an optional read-only data mount, such as `/data` |
| `name` | string | no | Optional structure name |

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
systems with `CRYST1` records or explicit box vectors, set
`nonbonded_method: "PME"`.

### Response schema

```json
{
  "status": "completed",
  "model_id": "openmm-8.0.0-md",
  "runtime": {
    "engine": "openmm",
    "openmm_version": "8.0.0",
    "platform_name": "CUDA",
    "precision": "mixed"
  },
  "simulation": {
    "steps": 1000,
    "atom_count": 1024,
    "elapsed_seconds": 2.3,
    "ns_per_day": 74.1
  },
  "state": {
    "potential_energy_kj_mol": -12345.6,
    "kinetic_energy_kj_mol": 1234.5,
    "temperature_K": 300.4
  },
  "final_structure_pdb": "MODEL        1\n...",
  "artifacts": [],
  "warnings": []
}
```

The exact artifact shape may vary by deployment. Prefer stable fields for
automation: `status`, `runtime.platform_name`, `simulation.steps`,
`state.potential_energy_kj_mol`, and `warnings`.

## Error semantics

- `400`: malformed JSON or unsupported content type.
- `404`: route or model not found.
- `413`: complete request body exceeds the deployment size limit.
- `422`: request schema/XML validation failure, unsupported inline XML, or inputs that cannot be built into an OpenMM system.
- `500`: runtime failure during minimization or integration.
- `503`: service not ready, missing accelerator, or required runtime files unavailable.

For user-facing answers, include the response body detail and the route called.
