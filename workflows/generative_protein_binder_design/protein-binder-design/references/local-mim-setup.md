# Running the MIMs locally on MetaX GPUs

Use local Docker MIMs to keep RFdiffusion, ProteinMPNN, and the selected
co-folder (Boltz2) on a MetaX node. Model artifacts stay outside
the images and are mounted read-only.

## Prerequisites

- Docker with a MetaX-compatible driver and container runtime.
- MetaX accelerator device nodes `/dev/mxcd` and `/dev/dri`.
- Permission to add the container process to the `video` group.
- A built or otherwise available MIM image for each service.
- The required model artifacts on the host; do not assume startup downloads
  weights.

## Ports and routes

| MIM | Host port | Prediction route | Container listener |
|---|---:|---|---:|
| RFdiffusion | `18000` | `/biology/ipd/rfdiffusion/generate` | `8000` |
| ProteinMPNN | `18001` | `/biology/ipd/proteinmpnn/predict` | `8000` |
| Boltz2 | `18002` | `/biology/mit/boltz2/predict` | `8000` |

Prediction routes have no `/v1` prefix. Readiness is always
`GET <base-url>/v1/health/ready`.

## Configure images and model mounts

Export values for only the services used by the campaign. Before launching,
validate that the required variables are set; for example:

```bash
: "${RFDIFFUSION_MIM_IMAGE:?Set RFDIFFUSION_MIM_IMAGE}"
: "${RFDIFFUSION_MODEL_HOST_ROOT:?Set RFDIFFUSION_MODEL_HOST_ROOT}"
: "${PROTEINMPNN_MIM_IMAGE:?Set PROTEINMPNN_MIM_IMAGE}"
: "${PROTEINMPNN_MODEL_HOST_ROOT:?Set PROTEINMPNN_MODEL_HOST_ROOT}"
```

Each host model root is mounted at `/models:ro` and exposed to the service as
`MIM_MODEL_ROOT=/models` where supported. Validate `BOLTZ2_*` the same way
before launching the co-folder.

## Launch RFdiffusion

```bash
: "${RFDIFFUSION_MIM_IMAGE:?Set RFDIFFUSION_MIM_IMAGE}"
: "${RFDIFFUSION_MODEL_HOST_ROOT:?Set RFDIFFUSION_MODEL_HOST_ROOT}"
RFDIFFUSION_MIM_API_PORT="${RFDIFFUSION_MIM_API_PORT:-18000}"
docker run -d --name rfdiffusion-mim \
  --device=/dev/mxcd \
  --device=/dev/dri \
  --group-add video \
  --shm-size=16g \
  -p "${RFDIFFUSION_MIM_API_PORT}:8000" \
  -v "${RFDIFFUSION_MODEL_HOST_ROOT}:/models:ro" \
  -e MIM_PORT=8000 \
  -e MIM_MODEL_ROOT=/models \
  "${RFDIFFUSION_MIM_IMAGE}" \
  python -m mim_service.rfdiffusion.runtime_cli serve
```

## Launch ProteinMPNN

```bash
: "${PROTEINMPNN_MIM_IMAGE:?Set PROTEINMPNN_MIM_IMAGE}"
: "${PROTEINMPNN_MODEL_HOST_ROOT:?Set PROTEINMPNN_MODEL_HOST_ROOT}"
PROTEINMPNN_MIM_API_PORT="${PROTEINMPNN_MIM_API_PORT:-18001}"
docker run -d --name proteinmpnn-mim \
  --device=/dev/mxcd \
  --device=/dev/dri \
  --group-add video \
  --shm-size=8g \
  -p "${PROTEINMPNN_MIM_API_PORT}:8000" \
  -v "${PROTEINMPNN_MODEL_HOST_ROOT}:/models:ro" \
  -e MIM_PORT=8000 \
  -e MIM_MODEL_ROOT=/models \
  "${PROTEINMPNN_MIM_IMAGE}" \
  python -m mim_service.proteinmpnn.runtime_cli serve
```

## Launch Boltz2

The Boltz2 image's default command starts its resident MIM service on port
`8000`:

```bash
: "${BOLTZ2_MIM_IMAGE:?Set BOLTZ2_MIM_IMAGE}"
: "${BOLTZ2_MODEL_HOST_ROOT:?Set BOLTZ2_MODEL_HOST_ROOT}"
BOLTZ2_MIM_API_PORT="${BOLTZ2_MIM_API_PORT:-18002}"
docker run -d --name boltz2-mim \
  --device=/dev/mxcd \
  --device=/dev/dri \
  --group-add video \
  --shm-size=16g \
  -p "${BOLTZ2_MIM_API_PORT}:8000" \
  -v "${BOLTZ2_MODEL_HOST_ROOT}:/models:ro" \
  -e MIM_MODEL_ROOT=/models \
  "${BOLTZ2_MIM_IMAGE}"
```

## Wait for readiness

Do not submit inference until every selected service is ready:

```bash
until curl -fsS "http://localhost:${RFDIFFUSION_MIM_API_PORT}/v1/health/ready"; do sleep 5; done
until curl -fsS "http://localhost:${PROTEINMPNN_MIM_API_PORT}/v1/health/ready"; do sleep 5; done
until curl -fsS "http://localhost:${BOLTZ2_MIM_API_PORT}/v1/health/ready"; do sleep 5; done
```

For RFdiffusion and ProteinMPNN, run the corresponding `runtime_cli dry-run`
command before `serve` when model paths are uncertain. A readiness failure
usually means missing or unreadable model artifacts, an incorrect mount, or a
MetaX device/runtime initialization problem; inspect the container logs.

## Point the workflow at local MIMs

```bash
export RFDIFFUSION_MIM_BASE_URL="http://localhost:${RFDIFFUSION_MIM_API_PORT}"
export PROTEINMPNN_MIM_BASE_URL="http://localhost:${PROTEINMPNN_MIM_API_PORT}"
export BOLTZ2_MIM_BASE_URL="http://localhost:${BOLTZ2_MIM_API_PORT}"
```

If the client shares a user-defined Docker network with the MIM containers,
use container DNS names and container ports instead. Request and response
shapes remain those in `references/pipeline.md` and the atomic MIM skills.
