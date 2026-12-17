---
name: genmol-mim
description: >
  Generate novel drug-like molecules using the GenMol MIM container on MetaX GPU. Use for de novo generation, scaffold decoration, motif extension, lead optimization, SAFE notation, QED or LogP ranking, or local Docker deployment on maca.
license: Apache-2.0 OR CC-BY-4.0
allowed-tools: Bash, Read, Write, AskUserQuestion
---

# GenMol MIM

Generate drug-like molecules with the GenMol MIM API. Use this `SKILL.md` for
first-pass API requests or local deployment on MetaX GPU; load supplemental
files only when needed:

- `references/api.md`: exact hosted/local endpoints, schema, Docker flags, response fields.
- `references/science.md`: purpose, strengths, limitations, and handoffs.
- `references/parameters.md`: SAFE patterns and tuning effects.
- `references/validation.md`: chemical and artifact checks.
- `references/examples.md`: compact request patterns.

## Service Location

For an existing deployment, set `GENMOL_MIM_BASE_URL` to its service base URL
without a route. When it is unset, clients use the local service.

- Existing MIM API: `POST <GENMOL_MIM_BASE_URL>/generate`
- Local MIM: `POST http://localhost:${MIM_API_PORT:-18004}/generate`
- Health checks: `GET /v1/health/live`, `GET /v1/health/ready`

## Local Docker

For local setup answers, copy the preflight below before `docker compose up` or
`docker run`, readiness loop, and local request. Do not invent a model directory
or drop the MetaX device flags.

Required host assets under `${MIM_MODEL_HOST_ROOT}`:

- `model.ckpt` — GenMol model weights
- `safe-gpt/config.json` — tokenizer/model configuration
- `safe-gpt/tokenizer.json` — SAFE tokenizer data
- `safe-gpt/model.safetensors` or `safe-gpt/pytorch_model.bin` — tokenizer model weights

### Compose (API)

```bash
set -a
[ -f .env ] && . ./.env
set +a

: "${MIM_IMAGE:?Set MIM_IMAGE to the built MIM image}"
: "${MIM_MODEL_HOST_ROOT:?Set MIM_MODEL_HOST_ROOT to the host model directory}"

export MIM_IMAGE
export MIM_MODEL_HOST_ROOT
export MIM_API_PORT="${MIM_API_PORT:-18004}"

docker compose -f mim_service/genmol_v1/deploy/docker-compose.yml up -d api

until curl -sf "http://localhost:${MIM_API_PORT}/v1/health/ready"; do sleep 5; done
```

Stop:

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

The image default command is equivalent to
`python -m mim_service.genmol_v1.runtime_cli serve`.

Readiness:

```bash
until curl -sf "http://localhost:${MIM_API_PORT:-18004}/v1/health/ready"; do sleep 5; done
```

## SAFE Input

The API field is named `smiles`, but GenMol expects SAFE notation. Masked
positions use `[*{min-max}]`.

- De novo: `safe_input = "[*{20-30}]"`
- Scaffold decoration: `safe_input = scaffold_to_safe("C1CC(=O)NC1", 10, 15)`
- Motif extension: `safe_input = f"[*{{5-10}}].{motif_safe}.[*{{5-10}}]"`
- Lead optimization: encode the hit, then replace a fragment with `.[*{5-12}]`

Use `safe-mol` for conditioned generation. Simple ring scaffolds may raise
`SAFEFragmentationError`; fall back to the original SMILES plus a SAFE mask.

```python
import safe as sf
from safe._exception import SAFEFragmentationError

def scaffold_to_safe(smiles: str, frag_min: int, frag_max: int) -> str:
    try:
        safe_str = sf.encode(smiles)
    except SAFEFragmentationError:
        safe_str = smiles
    return f"{safe_str}.[*{{{frag_min}-{frag_max}}}]"
```

Wider masks increase diversity; tight masks keep analog size more predictable.

## Request Pattern

Use `requests==2.32.3` for the Python client and `safe-mol==0.1.13` when SAFE
conversion is required.

```python
import os
import requests

MIM_API_PORT = os.getenv("MIM_API_PORT", "18004")
base_url = (
    os.getenv("GENMOL_MIM_BASE_URL")
    or f"http://localhost:{MIM_API_PORT}"
).rstrip("/")
url = f"{base_url}/generate"
headers = {"Content-Type": "application/json"}

payload = {
    "smiles": "[*{20-30}]",  # SAFE notation
    "num_molecules": 30,
    "temperature": "1.0",    # string, not float
    "noise": "1.0",          # string, not float
    "step_size": 1,
    "scoring": "QED",        # or "LogP"
    "unique": False,
}

response = requests.post(url, headers=headers, json=payload, timeout=180)
response.raise_for_status()
result = response.json()
```

Gotchas:

- `temperature` and `noise` are strings.
- `num_molecules` is 1-1000; invalid/duplicate molecules may be filtered, so
  request extra when the user needs a minimum count.
- `scoring` is `"QED"` for drug-likeness or `"LogP"` for lipophilicity.
- Set `unique=True` for deduplicated analog lists.

## Save And Report Output

```python
if result.get("status") != "success":
    raise RuntimeError(result.get("error", "GenMol MIM failed"))

molecules = sorted(result["molecules"], key=lambda m: m["score"], reverse=True)
for rank, mol in enumerate(molecules[:30], start=1):
    print(f"{rank:3d} {mol['score']:8.4f} {mol['smiles']}")

with open("generated_molecules.smi", "w", encoding="utf-8") as handle:
    handle.write("smiles\tscore\n")
    for mol in molecules:
        handle.write(f"{mol['smiles']}\t{mol['score']:.4f}\n")
```

For chemical validity, uniqueness, PAINS/alerts, and visualization with RDKit,
read `references/validation.md`.

## Limits And Troubleshooting

- Fewer molecules than requested is expected after filtering.
- Invalid SAFE strings cause `status: "failed"` or validation errors.
- Install `safe-mol` only for scaffold, motif, or lead-optimization workflows;
  de novo masks work without conversion.
- Container must see MetaX devices (`/dev/mxcd`, `/dev/dri`) and the video group.
- Model weights and tokenizer are mounted read-only from `${MIM_MODEL_HOST_ROOT}`;
  do not bake them into the image.
- If `ready` returns 503, check `model_files.missing` and `load_error` in the
  ready response; the most common cause is a missing or misnamed model mount.
- Use `python -m mim_service.genmol_v1.runtime_cli dry-run` to inspect the
  selected profile, hardware, and resolved model files before serving.
- Use `python -m mim_service.genmol_v1.runtime_cli profile-show` and
  `python -m mim_service.genmol_v1.runtime_cli hw-detect` for focused runtime
  diagnostics. The default profile must report resident in-process inference.
- Check `/v1/models` after readiness and confirm that the advertised model ID is
  `genmol` before sending generation requests.
