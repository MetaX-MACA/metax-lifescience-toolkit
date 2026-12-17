# GenMol V2 MIM API

## Endpoints

| Mode | Method | URL | Purpose |
|---|---|---|---|
| Existing MIM API | POST | `<GENMOL2_MIM_BASE_URL>/generate` | Molecule generation |
| Local MIM | POST | `http://localhost:${MIM_API_PORT:-18005}/generate` | Molecule generation |
| Local MIM | GET | `http://localhost:${MIM_API_PORT:-18005}/v1/health/live` | Process liveness |
| Local MIM | GET | `http://localhost:${MIM_API_PORT:-18005}/v1/health/ready` | Model, profile, file, and GPU readiness |
| Local MIM | GET | `http://localhost:${MIM_API_PORT:-18005}/v1/models` | Model metadata |
| Local MIM | GET | `http://localhost:${MIM_API_PORT:-18005}/metrics` | Service counters |
| Local MIM | GET | `http://localhost:${MIM_API_PORT:-18005}/docs` | OpenAPI documentation |

Set `GENMOL2_MIM_BASE_URL` to the service base URL for an existing
deployment. When it is unset, clients fall back to
`http://localhost:${MIM_API_PORT:-18005}`. Remove any trailing slash before
appending a route.

`/v1/models` returns an OpenAI-style list containing model ID `genmol-v2`; its
`created` value is the service start timestamp and is not stable across runs.

## Request schema

| Field | Type | Required | Default | Range or values |
|---|---|---:|---:|---|
| `smiles` | string or null | no | null | SAFE or SMILES template |
| `task` | string or null | no | null | `denovo`, `fragment_completion`, `linker_design_onestep` |
| `num_molecules` | integer | no | 30 | 1–1000 |
| `temperature` | float | no | 1.0 | 0.01–10.0 |
| `noise` | float | no | 1.0 | 0.0–2.0 normally; up to 5.0 for explicit native tasks |
| `gamma` | float | no | 0.0 | 0.0–1.0 |
| `min_add_len` | integer | no | 24 | 1–128 |
| `scoring` | string | no | `QED` | `QED`, `LogP` |
| `unique` | boolean | no | false | true or false |
| `filter` | boolean or null | no | null | Standard requests default false; explicit fragment/linker tasks default true |

Send numeric JSON values in requests. The compatibility layer normalizes
numeric strings, but clients should not emit them.

Without `task`, the service infers the workflow:

- null or a mask-only template: de novo;
- SAFE containing `[*{min-max}]`: masked-template completion;
- two dot-separated attachment fragments: one-step linker design;
- other SMILES or SAFE: fragment/superstructure completion.

Set `task` only to select a native bracket-SAFE path explicitly. Use isotope-
numbered attachment dummies such as `[11*]`; join linker fragments with `.`.

## Response and error semantics

```json
{
  "status": "success",
  "molecules": [{"smiles": "CCO", "score": 0.4068}],
  "error": null
}
```

Business-input or inference failures can return HTTP 200 with
`status: "failed"`. Field type/range failures use HTTP 422, unavailable model
readiness uses HTTP 503, and unexpected failures use HTTP 500. Output count may
be lower than requested after invalid-output, uniqueness, or substructure
filtering.

## Compose deployment

```bash
set -a
[ -f .env ] && . ./.env
set +a

: "${MIM_IMAGE:?Set MIM_IMAGE}"
: "${MIM_MODEL_HOST_ROOT:?Set MIM_MODEL_HOST_ROOT}"

export MIM_IMAGE MIM_MODEL_HOST_ROOT
export MIM_API_PORT="${MIM_API_PORT:-18005}"

docker compose -f mim_service/genmol_v2/deploy/docker-compose.yml up -d api
until curl -sf "http://localhost:${MIM_API_PORT}/v1/health/ready"; do sleep 5; done
curl -sf "http://localhost:${MIM_API_PORT}/v1/models"
```

Stop with:

```bash
docker compose -f mim_service/genmol_v2/deploy/docker-compose.yml down
```

## Standalone API container

```bash
: "${MIM_IMAGE:?Set MIM_IMAGE}"
: "${MIM_MODEL_HOST_ROOT:?Set MIM_MODEL_HOST_ROOT}"
MIM_API_PORT="${MIM_API_PORT:-18005}"

docker run --rm --name genmol2-mim \
  --device=/dev/mxcd --device=/dev/dri --group-add video \
  --shm-size=2g \
  -p "${MIM_API_PORT}:8000" \
  -v "${MIM_MODEL_HOST_ROOT}:/models:ro" \
  -e MIM_MODEL_ROOT=/models \
  "${MIM_IMAGE}"
```

| Flag or variable | Purpose |
|---|---|
| `/dev/mxcd`, `/dev/dri` | Expose MetaX compute and DRI devices |
| `--group-add video` | Grant access to device nodes |
| `--shm-size=2g` | Provide shared memory for inference |
| `${MIM_MODEL_HOST_ROOT}:/models:ro` | Mount weights and tokenizer read-only |
| `MIM_MODEL_ROOT=/models` | Select the container model root |
| `${MIM_API_PORT}:8000` | Map the host API port to fixed container port 8000 |

Required model-root contents are:

- `model_v2.ckpt`
- `safe-gpt/config.json`
- `safe-gpt/tokenizer.json`
- either `safe-gpt/model.safetensors` or `safe-gpt/pytorch_model.bin`

Do not bake them into the image or silently download them during service
startup.

## Environment and runtime

| Variable | Default | Purpose |
|---|---|---|
| `MIM_IMAGE` | none | Required built image tag |
| `MIM_MODEL_HOST_ROOT` | none | Required host model directory |
| `MIM_API_PORT` | `18005` | Host API port |
| `GENMOL2_MIM_BASE_URL` | local URL from `MIM_API_PORT` | Optional client-side base URL for an existing deployment |
| `MIM_PROFILE` | `default` | Resident in-process inference profile |
| `MIM_LOG_LEVEL` | `info` | Service log level |

The default API path performs resident in-process inference and serializes the
non-concurrent model section. It must not launch a new inference subprocess per
request. On multi-GPU hosts, use the selection mechanism supported by the
installed MetaX container runtime; this API contract does not define a portable
device-index variable.

## Runtime diagnostics

Run diagnostics with the model directory mounted at `/models`:

```bash
docker run --rm \
  --device=/dev/mxcd --device=/dev/dri --group-add video \
  -v "${MIM_MODEL_HOST_ROOT}:/models:ro" \
  "${MIM_IMAGE}" \
  python -m mim_service.genmol_v2.runtime_cli dry-run
```

Use `profile-show` to inspect the selected profile and `hw-detect` to report
runtime-visible devices. The default image command remains
`python -m mim_service.genmol_v2.runtime_cli serve`; no `ENTRYPOINT` blocks
explicit diagnostic or test commands.
