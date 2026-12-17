---
name: openfold3-mim
description: >
  Run, deploy, troubleshoot, and validate the OpenFold3 MIM biomolecular structure prediction service for MetaX GPUs. Use when requests explicitly mention OpenFold3 MIM, the local MACA MIM image, /biology/openfold/openfold3/predict, accelerator deployment, MIM readiness, external OpenFold3 model mounts, or the runtime CLI. Covers protein, protein-ligand, protein-DNA/RNA, and multi-chain predictions. Do not trigger for hosted third-party API usage or generic OpenFold3 development that does not involve MIM.
license: Apache-2.0 OR CC-BY-4.0
compatibility: "requests>=2.28"
allowed-tools: Bash, Read, Write, AskUserQuestion
---

# OpenFold3 MIM

Predict biomolecular structures with OpenFold3. It supports proteins, DNA, RNA,
small-molecule ligands, and multi-entity assemblies. Use this `SKILL.md` for
basic MIM API use; load supplemental files only when the task needs deeper
context:

- `references/api.md`: exact hosted/local endpoints, schemas, Docker flags, response fields.
- `references/science.md`: purpose, strengths, limitations, and model handoffs.
- `references/parameters.md`: molecule fields, MSAs, templates, samples, tuning.
- `references/validation.md`: artifact checks and scientific sanity checks.
- `references/examples.md`: compact request patterns.

## Service Endpoint

For an existing deployment, set `OPENFOLD3_MIM_BASE_URL` to its service base
URL without the prediction route. If it is unset, clients use the local host API
port:

```bash
export MIM_API_PORT="${MIM_API_PORT:-18006}"
```

- Existing prediction: `<OPENFOLD3_MIM_BASE_URL>/biology/openfold/openfold3/predict`
- Local prediction: `http://localhost:${MIM_API_PORT}/biology/openfold/openfold3/predict`
- Readiness: `http://localhost:${MIM_API_PORT}/v1/health/ready`
- Liveness: `http://localhost:${MIM_API_PORT}/v1/health/live`

The container listens on `8000`. The prediction path has no `/v1/` prefix.

## Local Docker

Use an already-built `dbg` or `release` image. Keep model artifacts outside the
image, set `MIM_MODEL_HOST_ROOT`, and mount it read-only at `/models`:

```text
MIM_MODEL_HOST_ROOT/
├── models/
│   └── of3-p2-155k.pt
└── cache/
    └── components.bcif
```

`of3-p2-145k.pt` is also supported. Do not copy weights into the image or assume
that startup downloads them.

Preserve an existing container unless the user explicitly wants it recreated:

```bash
export MIM_IMAGE="${MIM_IMAGE:-openfold3-maca-mim:release}"
export MIM_MODEL_HOST_ROOT="${MIM_MODEL_HOST_ROOT:?Set MIM_MODEL_HOST_ROOT}"
export MIM_CONTAINER_NAME="${MIM_CONTAINER_NAME:-openfold3-mim}"
export MIM_API_PORT="${MIM_API_PORT:-18006}"

for name in of3-p2-155k.pt of3-p2-145k.pt; do
  find "${MIM_MODEL_HOST_ROOT}" -type f -name "${name}" -print -quit
done | grep -q . || { echo "Missing OpenFold3 checkpoint" >&2; exit 1; }
find "${MIM_MODEL_HOST_ROOT}" -type f -name components.bcif -print -quit |
  grep -q . || { echo "Missing components.bcif" >&2; exit 1; }

if docker container inspect "${MIM_CONTAINER_NAME}" >/dev/null 2>&1; then
  docker start "${MIM_CONTAINER_NAME}" >/dev/null
else
  docker run -d --name "${MIM_CONTAINER_NAME}" \
    --device=/dev/mxcd \
    --device=/dev/dri \
    --group-add video \
    --shm-size=16g \
    -v "${MIM_MODEL_HOST_ROOT}:/models:ro" \
    -p "${MIM_API_PORT}:8000" \
    "${MIM_IMAGE}"
fi

until curl -fsS "http://localhost:${MIM_API_PORT}/v1/health/ready"; do sleep 5; done
```

Run exactly one API worker because every worker would allocate another resident
model. Recreate a container only when its image, mount, port, or device settings
must change.

To start only the API service with Compose from the current OpenFold3 repo:

```bash
docker compose -f mim_service/openfold3/deploy/docker-compose.yml up -d api
```

Readiness check:

```bash
until curl -sf "http://localhost:${MIM_API_PORT}/v1/health/ready"; do sleep 5; done
```

## Request Pattern

Use `requests.post(..., json=payload, timeout=1800)` after readiness passes.

```python
import os
import requests

MIM_API_PORT = os.environ.get("MIM_API_PORT", "18006")
base_url = (
    os.environ.get("OPENFOLD3_MIM_BASE_URL")
    or f"http://localhost:{MIM_API_PORT}"
).rstrip("/")

seq = "MKTVRQERLKSIVR"
payload = {
    "inputs": [{
        "input_id": "prediction_1",
        "output_format": "pdb",
        "molecules": [{
            "type": "protein",
            "id": "A",
            "sequence": seq,
            "diffusion_samples": 1,
            "msa": {
                "main": {
                    "a3m": {
                        "alignment": f">query\n{seq}",
                        "format": "a3m"
                    }
                }
            }
        }]
    }]
}

response = requests.post(
    f"{base_url}/biology/openfold/openfold3/predict",
    json=payload,
    timeout=1800,
)
response.raise_for_status()
result = response.json()
```

Payload gotchas:

- Top level is `{"inputs": [...]}` and OpenFold3 accepts exactly one input.
- `molecules` can contain 1-32 objects with `type`: `protein`, `dna`, `rna`,
  or `ligand`.
- Protein/RNA MSAs are optional but, when supplied, `alignment` must start with
  a FASTA header such as `>query\nSEQUENCE`.
- Ligands use either `smiles` or `ccd_codes`, for example
  `{"type": "ligand", "id": "L", "ccd_codes": "ATP"}`.
- DNA/RNA entities use `sequence`, for example
  `{"type": "dna", "id": "B", "sequence": "ATCGATCG"}`.
- `diffusion_samples` is 1-5. `output_format` is `pdb` or `cif`.

## Save And Interpret Output

Save every returned structure as a scientific artifact. Main response path:
`result["outputs"][0]["structures_with_scores"]`.

```python
output = result["outputs"][0]
for i, sample in enumerate(output["structures_with_scores"], start=1):
    fmt = sample["format"]
    with open(f"openfold3_structure_{i}.{fmt}", "w", encoding="utf-8") as fh:
        fh.write(sample["structure"])
    print("confidence_score", sample.get("confidence_score"))
    print("complex_plddt_score", sample.get("complex_plddt_score"))
    print("ptm_score", sample.get("ptm_score"))
    print("iptm_score", sample.get("iptm_score"))
    print("complex_pde_score", sample.get("complex_pde_score"))
```

Higher `confidence_score`, `complex_plddt_score`, `ptm_score`, and `iptm_score`
are generally better; lower `complex_pde_score` is generally better. Treat toy
or very short sequences as API smoke tests, not meaningful structural biology.
For why and when OpenFold3 is scientifically appropriate, read
`references/science.md`.

## Common Limits

- Inputs per request: 1.
- Molecules per input: 1-32, with at most 32 expanded chain IDs.
- Diffusion samples: 1-5.
- Request body: 8 MiB.
- Sequence length: 2-4096 characters; long inputs require much more device
  memory.
- Run one resident API worker and one inference request at a time.

## Troubleshooting

- `413`: request body exceeds 8 MiB.
- `422`: invalid or unknown fields, sequence alphabet, MSA shape, chain IDs, or
  `diffusion_samples` outside 1-5.
- `503`: the resident runtime is still loading or failed readiness; inspect
  `/v1/health/ready` and container logs.
- `500`: inference failed after validation; inspect the active profile, model
  files, and MetaX device state.
- Model errors: run `config-check`; require one supported checkpoint and
  `components.bcif` under the read-only `/models` mount.
- Hardware errors: run `hardware`; expose `/dev/mxcd`, `/dev/dri`, and the
  `video` group.
- PDB validation errors: use single-character chain IDs or request CIF.
- A3M errors: begin with `>query\n`; CSV needs a `key,sequence` header and at
  least one valid data row.
