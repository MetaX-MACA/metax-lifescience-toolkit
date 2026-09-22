# RFDiffusion MIM API Reference

## Endpoints

| Mode | Method | URL |
|---|---|---|
| Existing endpoint | POST | `<RFDIFFUSION_MIM_BASE_URL>/biology/ipd/rfdiffusion/generate` |
| Local container | POST | `http://localhost:18000/biology/ipd/rfdiffusion/generate` |
| Health ready | GET | `http://localhost:18000/v1/health/ready` |
| Health live | GET | `http://localhost:18000/v1/health/live` |
| Models | GET | `http://localhost:18000/v1/models` |
| Metrics | GET | `http://localhost:18000/metrics` |

**IMPORTANT**: Prediction paths have no `/v1/` prefix. Health and model-list
paths do use `/v1/`.

---

## Request Body Schema

| Field | Type | Required | Default | Range | Notes |
|---|---|---|---|---|---|
| `contigs` | string | Yes | - | - | Design specification DSL; see Contigs Language below |
| `input_pdb` | string | Conditional | null | - | PDB file content as inline string. For de novo inline requests, pass a minimal dummy PDB when the implementation expects non-empty structure content. |
| `input_pdb_asset` | string | Conditional | null | - | Asset reference resolved by the implementation against its configured asset root. Use for large or reusable PDB inputs. |
| `hotspot_res` | array[string] | No | null | - | Residues the binder must contact; format: `["A50", "A51"]` |
| `diffusion_steps` | integer | No | 200 | 1-200 | Denoising iterations; more = better quality |
| `random_seed` | integer | No | null | >=0 | Fixed seed for reproducibility |

**No string-typed numeric fields**: all numeric parameters use proper integer
types.

---

## Response Schema

| Field | Type | Description |
|---|---|---|
| `output_pdb` | string | Generated protein backbone in PDB format |
| `elapsed_ms` | integer | Server-side processing time in milliseconds |
| `protein` | string or null | Input protein content echoed by implementations that expose it |

---

## Contigs Language Reference

The `contigs` field is a DSL defining what to preserve and what to generate:

| Pattern | Meaning |
|---|---|
| `"100"` | Generate exactly 100 new residues |
| `"50-150"` | Generate 50-150 new residues; length sampled from range |
| `"A20-60"` | Keep chain A residues 20-60 from `input_pdb` |
| `"A20-60/0 50-100"` | Keep A20-60, chain break, then generate 50-100 residues |
| `"A1-100/0 B1-100"` | Keep chains A and B from input as a complex target |

### Design mode examples

**De novo inline request:**

```json
{
  "input_pdb": "CRYST1    1.000    1.000    1.000  90.00  90.00  90.00 P 1           1\nATOM      1  CA  ALA A   1       0.000   0.000   0.000  1.00  0.00           C\nEND\n",
  "contigs": "80-120",
  "diffusion_steps": 200
}
```

**Motif scaffolding:**

```json
{
  "input_pdb": "<pdb content>",
  "contigs": "A25-35/0 40-80",
  "diffusion_steps": 200
}
```

**Binder design:**

```json
{
  "input_pdb": "<target pdb content>",
  "contigs": "A1-100/0 50-100",
  "hotspot_res": ["A50", "A51", "A52", "A53"],
  "diffusion_steps": 200
}
```

---

## Docker Reference

```bash
: "${MIM_IMAGE:?Set MIM_IMAGE}"
: "${MIM_MODEL_HOST_ROOT:?Set MIM_MODEL_HOST_ROOT}"
MIM_API_PORT="${MIM_API_PORT:-18000}"
CONTAINER_MODEL_ROOT="${CONTAINER_MODEL_ROOT:-/models}"

docker run --rm \
  --device=/dev/mxcd \
  --device=/dev/dri \
  --group-add video \
  -p "${MIM_API_PORT}:8000" \
  -v "${MIM_MODEL_HOST_ROOT}:${CONTAINER_MODEL_ROOT}:ro" \
  -e MIM_PORT=8000 \
  -e MIM_MODEL_ROOT="${CONTAINER_MODEL_ROOT}" \
  "${MIM_IMAGE}" \
  python -m mim_service.rfdiffusion.runtime_cli serve
```

| Flag or env | Value | Notes |
|---|---|---|
| `--device` | `/dev/mxcd`, `/dev/dri` | Required Muxi device access |
| `--group-add` | `video` | Required for device group access |
| Model mount | `${MIM_MODEL_HOST_ROOT}:${CONTAINER_MODEL_ROOT}:ro` | Set `MIM_MODEL_ROOT` to the container path |
| Host API port | `18000` default | Override with `MIM_API_PORT` |
| Container API port | `8000` fixed | Set `MIM_PORT=8000` and map `${MIM_API_PORT}:8000` |
| Command | `python -m mim_service.rfdiffusion.runtime_cli serve` | Use implementation command when it differs |

---

## Model Files

Generic RFDiffusion MIM containers should keep model artifacts outside the
image and mount them read-only. Implementations may support explicit checkpoint
overrides, but the default model root layout commonly includes:

```text
${MIM_MODEL_ROOT}/rfd3_latest.ckpt
```

Use `dry-run` or `/v1/health/ready` details to report the exact checked paths.

---

## Hardware Requirements

| Component | Requirement |
|---|---|
| Accelerator | MetaX GPU exposed through `/dev/mxcd` and `/dev/dri` |
| Runtime | Framework build with GPU availability visible to `torch` |
| Model storage | External read-only model root mounted into the container |
| API process | Resident in-process engine for default inference path |
