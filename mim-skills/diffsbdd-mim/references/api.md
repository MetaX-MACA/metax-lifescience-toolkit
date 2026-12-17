# DiffSBDD MIM API

## Routes

| Method | Route | Purpose |
|---|---|---|
| GET | `/v1/health/live` | Process liveness |
| GET | `/v1/health/ready` | Model, hardware, profile, and file readiness |
| GET | `/v1/models` | Available model ids |
| GET | `/metrics` | Text service metrics |
| POST | `/generate` | Generate, inpaint, or optimize ligands |

For an existing deployment, set `DIFFSBDD_MIM_BASE_URL` to its service base
URL. When it is unset, clients use the local compose base URL
`http://localhost:${MIM_API_PORT:-18009}`. Append the relative routes above
after removing any trailing slash.

## Request body schema

Unknown fields are rejected. `pdbfile` must contain at least one ATOM record. `pocket` must contain exactly one non-null option.

### Common fields

| Field | Type | Required | Default and constraint | Meaning |
|---|---|---|---|---|
| `mode` | string | no | `generate`; one of `generate`, `inpaint`, `optimize` | Selects the native workflow and response list |
| `pdbfile` | string | yes | non-empty and contains ATOM | Complete inline PDB text |
| `pocket` | object | yes | exactly one option | Defines the protein pocket |
| `checkpoint` | string | no | only `crossdocked_fullatom_cond` | Deployed model id |
| `n_samples` | int | no | 20; 1-1000 | Requested samples for generate/inpaint |
| `batch_size` | int/null | no | null; 1-1000 and divides `n_samples` | Splits generation into GPU batches |
| `num_nodes_lig` | int/null | no | null; 1-256 | Fixed ligand atom count; null samples size |
| `sanitize` | bool | no | true | Drops molecules that cannot be sanitized |
| `relax` | bool | no | false | Applies ligand-only force-field relaxation |
| `all_frags` | bool | no | false | Keeps all disconnected fragments when true |
| `resamplings` | int | no | 10; 1-100 | Inpainting resampling passes |
| `jump_length` | int | no | 1; 1-100 | Generate-mode repaint jump length; must remain 1 for inpaint/optimize |
| `timesteps` | int/null | no | null; 1-500 | Denoising steps; mode defaults apply when null |

### Pocket object

Set exactly one:

| Field | Type | Use |
|---|---|---|
| `resi_list` | list[string] | Known pocket residues such as `A:7`; every id must exist in the PDB |
| `ref_ligand_chain_resi` | string | Co-crystallized ligand such as `A:330`; its HETATM records must remain in `pdbfile` |
| `ref_ligand_sdf` | string | Inline SDF of a separate reference ligand |

Do not ATOM-filter a PDB used with `ref_ligand_chain_resi`. Inpaint requires a reference-ligand pocket and rejects `resi_list`. Optimize specifically requires `pocket.ref_ligand_sdf` because that molecule seeds the population.

### Inpaint fields

| Field | Type | Required | Default and constraint | Meaning |
|---|---|---|---|---|
| `fix_atoms_sdf` | string | yes | non-empty | Inline SDF containing the fixed substructure |
| `add_n_nodes` | int/null | no | null; 0-256 | Number of atoms added around the fixed structure |
| `center` | string | no | `ligand`; `ligand` or `pocket` | Center used for inpainting noise |

`resamplings`, `timesteps`, `sanitize`, `relax`, and `all_frags` also affect inpaint. The native conditional inpaint path does not expose `jump_length`; non-default values are rejected outside generate mode.

### Optimize fields

| Field | Type | Required | Default and constraint | Meaning |
|---|---|---|---|---|
| `objective` | string | no | `qed`; `qed` or `sa` | Property optimized by the evolutionary loop |
| `population_size` | int | no | 20; 1-200 | Molecules generated per evolution step |
| `evolution_steps` | int | no | 10; 1-100 | Number of evolution generations |
| `top_k` | int | no | 10; 1-200 and no greater than population | Elite count and maximum returned results |
| `timesteps` | int/null | no | null; engine uses 100 when null | Noising/denoising steps per diversification |

QED and the normalized SA desirability returned by this service are both maximized. SA here is not the raw 1-10 synthetic-accessibility score.

## Response schema

Every response contains `mode`, `checkpoint`, `status`, `metrics`, and optional `error`. Generate/inpaint place results in `ligands`; optimize places ranked results in `best_ligands`. The unused list remains empty.

Each ligand contains:

| Field | Meaning |
|---|---|
| `name` | Stable response-local name such as `sample_001` or `best_001` |
| `sdf` | Self-contained SDF record ending in `$$$$` |
| `format` | Always `sdf` |
| `smiles` | RDKit SMILES when serialization succeeds |
| `objective_score` | QED or normalized SA score for optimize; null otherwise |

Generate/inpaint example:

```json
{
  "mode": "generate",
  "checkpoint": "crossdocked_fullatom_cond",
  "ligands": [{"name": "sample_001", "sdf": "<SDF record>", "format": "sdf", "smiles": "CCO", "objective_score": null}],
  "best_ligands": [],
  "metrics": {"n_total": 20, "n_valid": 18, "n_returned": 18, "validity": 0.9, "qed_mean": 0.55, "logp_mean": 2.1},
  "status": "success",
  "error": null
}
```

Optimize example:

```json
{
  "mode": "optimize",
  "checkpoint": "crossdocked_fullatom_cond",
  "ligands": [],
  "best_ligands": [{"name": "best_001", "sdf": "<SDF record>", "format": "sdf", "smiles": "CCO", "objective_score": 0.72}],
  "metrics": {"n_total": 20, "n_valid": 18, "n_returned": 10, "validity": 0.9, "qed_mean": 0.6, "logp_mean": 2.0, "best_objective_score": 0.72, "best_objective_name": "qed", "n_generations": 10, "final_population_size": 18},
  "status": "success",
  "error": null
}
```

For optimize, `best_ligands` is sorted by descending `objective_score`, `n_returned == min(top_k, n_valid)`, and `final_population_size == n_valid`.

## HTTP behavior

- HTTP 200: successful inference or successful health/model/metrics request.
- HTTP 400: the request passed schema validation but the engine rejected the pocket, SDF, reference ligand, or native operation; body `status` is `failed`.
- HTTP 422: schema, enum, range, exact-one-pocket, checkpoint, or cross-field validation failure.
- HTTP 500: unexpected inference/service exception; body `status` is `failed`.
- HTTP 503: model is loading, missing, or unavailable. Inspect readiness, `load_error`, and `model_files`.

## Input preparation

Read complete text instead of sending host paths:

```python
from pathlib import Path
pdbfile = Path("protein.pdb").read_text()
reference_sdf = Path("reference.sdf").read_text()
```

ATOM records are mandatory. Headers, multiple chains, water, and unrelated HETATM records may be retained unless they cause a model-specific problem. The selected co-crystallized ligand HETATM must be retained for `ref_ligand_chain_resi`.

## Container contract

- Command: `python -m mim_service.diffsbdd.runtime_cli serve`.
- Devices: `/dev/mxcd`, `/dev/dri`, and group `video`.
- Shared memory: 16 GiB.
- Model mount: `${MIM_MODEL_HOST_ROOT}:/models:ro`.
- Required file: `/models/crossdocked_fullatom_cond.ckpt`.
- Environment: `MIM_MODEL_ROOT=/models`, `MIM_PROFILE=default`.
- Startup does not download weights.
