# GenMol MIM — Full API Reference

## Endpoints

| Mode | Method | URL |
|---|---|---|
| Existing MIM API | POST | `<GENMOL_MIM_BASE_URL>/generate` |
| Local generate | POST | `http://localhost:${MIM_API_PORT:-18004}/generate` |
| Health check (live) | GET | `http://localhost:${MIM_API_PORT:-18004}/v1/health/live` |
| Health check (ready) | GET | `http://localhost:${MIM_API_PORT:-18004}/v1/health/ready` |
| List models | GET | `http://localhost:${MIM_API_PORT:-18004}/v1/models` |
| Metrics | GET | `http://localhost:${MIM_API_PORT:-18004}/v1/metrics` |

Set `GENMOL_MIM_BASE_URL` to the service base URL for an existing deployment.
When it is unset, clients fall back to
`http://localhost:${MIM_API_PORT:-18004}`. Remove any trailing slash before
appending a route.

---

## Request body schema

| Field | Type | Required | Default | Range / Values | Notes |
|---|---|---|---|---|---|
| `smiles` | string | yes | — | Valid SAFE notation | Despite the name, accepts SAFE notation with `[*{min-max}]` masked fragments |
| `num_molecules` | integer | no | 30 | 1–1000 | Actual output count may be lower — invalid molecules are filtered post-generation |
| `temperature` | **string** | no | `"1"` | `"0.01"`–`"10"` | **Must be a string**, not a float — API convention |
| `noise` | **string** | no | `"1"` | `"0"`–`"2"` | **Must be a string**, not a float — API convention |
| `step_size` | integer | no | 1 | 1–10 | Diffusion step size; larger values may reduce quality |
| `scoring` | string | no | `"QED"` | `"QED"` or `"LogP"` | QED = drug-likeness (0–1, higher better); LogP = lipophilicity |
| `unique` | boolean | no | false | true / false | When true, deduplicate output before returning |

---

## SAFE input format

GenMol uses **SAFE (Sequential Attachment-based Fragment Embedding)** notation. SAFE represents
molecules as fragments connected by `.` (period), where ring closures encode attachment points.
Masked (unknown) fragments use `[*{min-max}]` where min and max are atom count bounds.

### Pattern examples by use case

**De novo generation** (no scaffold):
```
[*{20-30}]
```
Generates a molecule of approximately 20–30 heavy atoms from scratch.

**Scaffold decoration** (extend a known scaffold):
```python
import safe as sf
from safe._exception import SAFEFragmentationError

try:
    safe_str = sf.encode("C1CC(=O)NC1")   # pyrrolidinone scaffold
except SAFEFragmentationError:
    safe_str = "C1CC(=O)NC1"              # ring-only fallback
masked = f"{safe_str}.[*{{10-15}}]"       # append 10–15 atom fragment
```

**Motif extension** (grow from both ends):
```
[*{5-10}].<core_in_safe>.[*{5-10}]
```

**Lead optimization** (vary one fragment):
```python
import safe as sf
safe_str = sf.encode("CC1=CC=C(C=C1)NC(=O)C")  # encode hit molecule
# Replace last fragment with masked position
masked = safe_str.rsplit(".", 1)[0] + ".[*{5-12}]"
```

### safe-mol package

```bash
pip install safe-mol==0.1.13
```

```python
import safe as sf

sf.encode("C1CC(=O)NC1")   # SMILES → SAFE string
sf.decode(safe_str)         # SAFE string → SMILES
```

Required for conditioned generation and lead optimization. Not needed for pure de novo.

---

## Response schema

```json
{
  "status": "success",
  "molecules": [
    {
      "smiles": "OC[C@@H]1O[CH][C@@H](O)[C@H]1O",
      "score": 0.397
    }
  ],
  "error": null
}
```

On failure:
```json
{
  "status": "failed",
  "molecules": null,
  "error": "<error message string>"
}
```

| Field | Type | Present when | Description |
|---|---|---|---|
| `status` | string | always | `"success"` or `"failed"` |
| `molecules` | list or null | always | Generated molecules on success; `null` on failure |
| `molecules[].smiles` | string | success | Standard SMILES (converted from SAFE internally) |
| `molecules[].score` | float | success | QED or LogP score depending on `scoring` param |
| `error` | string or null | always | Error description on failure; `null` on success |

**Note:** `molecules` may have fewer entries than `num_molecules` — invalid or (if `unique: true`) duplicate molecules are silently removed after generation.

---

## Docker / Compose reference

### Compose (API)

```bash
set -a
[ -f .env ] && . ./.env
set +a

: "${MIM_IMAGE:?Set MIM_IMAGE}"
: "${MIM_MODEL_HOST_ROOT:?Set MIM_MODEL_HOST_ROOT}"

export MIM_IMAGE MIM_MODEL_HOST_ROOT
export MIM_API_PORT="${MIM_API_PORT:-18004}"

docker compose -f mim_service/genmol_v1/deploy/docker-compose.yml up -d api

until curl -sf "http://localhost:${MIM_API_PORT}/v1/health/ready"; do sleep 5; done
```

| Service | Port | Notes |
|---|---|---|
| API | `${MIM_API_PORT:-18004}` | MetaX devices, read-only model mount |

After the readiness check succeeds, use:

- API: `http://localhost:${MIM_API_PORT:-18004}`
- Generate: `http://localhost:${MIM_API_PORT:-18004}/generate`

Stop the deployment after verification:

```bash
docker compose -f mim_service/genmol_v1/deploy/docker-compose.yml down
```

### Standalone API container

```bash
set -a
[ -f .env ] && . ./.env
set +a

: "${MIM_IMAGE:?Set MIM_IMAGE}"
: "${MIM_MODEL_HOST_ROOT:?Set MIM_MODEL_HOST_ROOT}"

MIM_API_PORT="${MIM_API_PORT:-18004}"

docker run --rm --name genmol-mim \
  --device=/dev/mxcd --device=/dev/dri --group-add video \
  --shm-size=2g \
  -p "${MIM_API_PORT}:8000" \
  -v "${MIM_MODEL_HOST_ROOT}:/models:ro" \
  -e MIM_MODEL_ROOT=/models \
  "${MIM_IMAGE}"
```

| Flag / Var | Value | Purpose |
|---|---|---|
| `--device=/dev/mxcd` | — | MetaX GPU compute device |
| `--device=/dev/dri` | — | MetaX GPU graphics/DRI device |
| `--group-add video` | — | Grants access to GPU devices |
| `--shm-size=2g` | 2 GB | Shared memory for model inference |
| `-v ...:/models:ro` | host model root | Read-only model weights + tokenizer |
| `-e MIM_MODEL_ROOT=/models` | `/models` | Model root inside container |
| `-p ...:8000` | host:container | Expose HTTP API on localhost |

GenMol inference uses one MetaX GPU per service instance. Exposing `/dev/mxcd`
and `/dev/dri` grants device access but does not define a portable GPU index.
On multi-GPU hosts, select the device through the mechanism supported by the
installed MetaX container runtime or deployment platform; this API contract does
not define a vendor-specific device-index environment variable.

The documented MIM runtime requires 2 GB of shared memory. Additional
`memlock` or stack `ulimit` overrides are not part of the portable MIM contract.
If a target deployment requires them, add them only after container-level health
and real-inference tests demonstrate the need, and document them in that
deployment's Compose configuration.

### Environment variables

| Variable | Default | Purpose |
|---|---|---|
| `MIM_IMAGE` | — | Required. Tag of the built GenMol MIM image |
| `MIM_MODEL_HOST_ROOT` | — | Required. Host directory containing `model.ckpt`, `safe-gpt/config.json`, `safe-gpt/tokenizer.json`, and one of `safe-gpt/model.safetensors` or `safe-gpt/pytorch_model.bin` |
| `MIM_API_PORT` | `18004` | Host port for the API service |
| `GENMOL_MIM_BASE_URL` | local URL from `MIM_API_PORT` | Optional client-side base URL for an existing deployment |
| `MIM_PROFILE` | `default` | Runtime profile; `default` uses resident in-process inference |
| `MIM_LOG_LEVEL` | `info` | Service log verbosity |

### Runtime diagnostics

Run these commands in the built image with the model root mounted at `/models`:

```bash
python -m mim_service.genmol_v1.runtime_cli dry-run
python -m mim_service.genmol_v1.runtime_cli profile-show
python -m mim_service.genmol_v1.runtime_cli hw-detect
```

The default profile must use resident in-process inference. After readiness,
verify that `GET /v1/models` advertises the model ID `genmol` before submitting
generation requests.

---

## Hardware and storage requirements

- **Supported accelerator**: MetaX GPU with the required maca runtime support
- **Minimum GPU memory**: 16 GB
- **Model assets**: model weights ~1.4 GB + tokenizer ~0.7 GB
- **Available disk**: must cover the MIM image, approximately 2.1 GB of model
  assets, Docker storage overhead, logs, temporary files, and generated outputs;
  no fixed total is claimed because image size and runtime overhead vary by build
- **Software**: Docker, MetaX container runtime access to `/dev/mxcd` and `/dev/dri`
