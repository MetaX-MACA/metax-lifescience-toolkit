---
name: rfdiffusion-mim
description: >
  Run RFDiffusion protein backbone design via MIM. Use for de novo protein backbones, motif scaffolding, binder design, hotspot residues, contigs syntax, diffusion steps, local MIM API calls, local Docker deployment, and PDB backbone outputs for ProteinMPNN sequence design.
license: Apache-2.0 OR CC-BY-4.0
compatibility: "requests>=2.28"
allowed-tools: Bash, Read, Write, AskUserQuestion
---

# RFDiffusion MIM

Design protein backbone PDBs for de novo proteins, motif scaffolds, and binders.
Use this `SKILL.md` for first-pass local usage; load supplemental files only
when needed:

- `references/api.md`: exact endpoints, schemas, Docker flags, response fields.
- `references/science.md`: design modes, strengths, limits, and handoffs.
- `references/parameters.md`: contigs, hotspots, steps, and seeds.
- `references/validation.md`: PDB, contig, and artifact sanity checks.
- `references/examples.md`: compact local request patterns.

## Choose Mode

Ask only when context is unclear:

> Existing MIM endpoint or local Docker MIM?

- Existing: `<RFDIFFUSION_MIM_BASE_URL>/biology/ipd/rfdiffusion/generate`
- Local: `http://localhost:18000/biology/ipd/rfdiffusion/generate`

Local inference paths do not include `/v1/`. Health and readiness endpoints use
`/v1/health/live` and `/v1/health/ready`.

## Local Docker

Keep local deployment values configurable. In generic examples, use shell
variables such as `MIM_IMAGE`, `MIM_MODEL_HOST_ROOT`, and `MIM_API_PORT`; when
the user provides concrete values, use them directly. Mount model artifacts
read-only. `MIM_API_PORT` is the configurable host port and defaults to
`18000`; the container API port is fixed at `8000` through `MIM_PORT=8000`.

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

Readiness:

```bash
until curl -sf "http://localhost:${MIM_API_PORT}/v1/health/ready"; do sleep 5; done
```

Optional preflight:

```bash
docker run --rm \
  --device=/dev/mxcd \
  --device=/dev/dri \
  --group-add video \
  -v "${MIM_MODEL_HOST_ROOT}:${CONTAINER_MODEL_ROOT}:ro" \
  -e MIM_MODEL_ROOT="${CONTAINER_MODEL_ROOT}" \
  "${MIM_IMAGE}" \
  python -m mim_service.rfdiffusion.runtime_cli dry-run
```

## Contigs DSL

`contigs` defines what to keep and what to generate.

- `"100"`: generate exactly 100 residues.
- `"80-120"`: generate 80-120 residues.
- `"A25-35"`: keep chain A residues 25-35 from `input_pdb`.
- `"A25-35/0 50-80"`: keep A25-35, insert chain break `/0`, generate 50-80.

Design modes:

- De novo: `contigs="80-120"`; inline requests should include the dummy PDB
  below when the service expects a non-empty `input_pdb` or `input_pdb_asset`.
- Motif scaffolding: read `target.pdb`, pass `input_pdb`, use a contig like
  `"A25-35/0 50-80"`.
- Binder design: pass target `input_pdb`, contig with target and binder segment,
  and `hotspot_res=["A50", "A51", ...]` in ChainResidue string format.

```python
DUMMY_PDB = (
    "CRYST1    1.000    1.000    1.000  90.00  90.00  90.00 P 1           1\n"
    "ATOM      1  CA  ALA A   1       0.000   0.000   0.000  1.00  0.00           C\n"
    "END\n"
)
```

## Request Pattern

```python
import os
from pathlib import Path
import requests

base_url = os.environ["RFDIFFUSION_MIM_BASE_URL"].rstrip("/")
url = f"{base_url}/biology/ipd/rfdiffusion/generate"
headers = {"Content-Type": "application/json"}

payload = {
    "input_pdb": DUMMY_PDB,
    "contigs": "80-120",
    "diffusion_steps": 200,
}
response = requests.post(url, headers=headers, json=payload, timeout=1800)
response.raise_for_status()
result = response.json()
Path("designed_backbone.pdb").write_text(result["output_pdb"])
```

Motif scaffold:

```python
payload = {
    "input_pdb": Path("target.pdb").read_text(),
    "contigs": "A25-35/0 50-80",
    "diffusion_steps": 200,
}
```

Binder design:

```python
payload = {
    "input_pdb": Path("target.pdb").read_text(),
    "contigs": "A1-100/0 50-100",
    "hotspot_res": ["A50", "A51", "A52", "A53", "A54"],
    "diffusion_steps": 200,
}
```

## Save And Interpret Output

Save `result["output_pdb"]` as a PDB artifact and report `elapsed_ms` when
present. Generated backbones are not final proteins; feed them to ProteinMPNN
for sequence design, then validate sequences/structures with Boltz2 or
OpenFold3. For PDB and contig checks, read `references/validation.md`.

## Limits And Troubleshooting

- `diffusion_steps`: 1-200; defaults to `200`, and fewer steps are faster.
- Required model files must be mounted under `MIM_MODEL_ROOT`; use `dry-run` to
  list checked paths and missing files.
- Required Docker device flags are `--device=/dev/mxcd --device=/dev/dri --group-add video`.
- `hotspot_res` uses strings like `"A50"`, not tuples.
- `422` usually means chain IDs in `contigs`/`hotspot_res` do not match
  `input_pdb`, a malformed contig, or omitted input data for de novo requests.
- Local URL 404 usually means an accidental `/v1/` prefix.
- Readiness failures usually indicate missing artifacts, wrong model root,
  profile mismatch, or GPU/runtime initialization failure.
