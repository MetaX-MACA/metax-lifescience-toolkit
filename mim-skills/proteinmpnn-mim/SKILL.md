---
name: proteinmpnn-mim
description: >
  Run ProteinMPNN inverse folding via MIM to design protein sequences for a target backbone. Use for ProteinMPNN, inverse folding, sequence design, backbone redesign, fixed chains/residues, omit_AAs, sampling temperature, soluble model, local MIM API calls, local Docker deployment, PDB input, and multi-FASTA output.
license: Apache-2.0 OR CC-BY-4.0
compatibility: "requests>=2.28"
allowed-tools: Bash, Read, Write, AskUserQuestion
---

# ProteinMPNN MIM

Design protein sequences for a supplied backbone PDB. Use this `SKILL.md` for
first-pass local usage; load supplemental files only when needed:

- `references/api.md`: exact endpoints, schemas, Docker flags, response fields.
- `references/science.md`: inverse-folding uses, limits, and validation.
- `references/parameters.md`: design controls, fixed positions, sampling.
- `references/validation.md`: FASTA, score, and structure checks.
- `references/examples.md`: compact local request patterns.

## Choose Mode

Ask only when context is unclear:

> Existing MIM endpoint or local Docker MIM?

- Existing: `<PROTEINMPNN_MIM_BASE_URL>/biology/ipd/proteinmpnn/predict`
- Local: `http://localhost:18001/biology/ipd/proteinmpnn/predict`

Local inference paths do not include `/v1/`. Health and readiness endpoints use
`/v1/health/live` and `/v1/health/ready`.

## Local Docker

Keep local deployment values configurable. In generic examples, use shell
variables such as `MIM_IMAGE`, `MIM_MODEL_HOST_ROOT`, and `MIM_API_PORT`; when
the user provides concrete values, use them directly. Mount model artifacts
read-only. `MIM_API_PORT` controls the host-side API port and defaults to
`18001`; the container service port is fixed at `8000` through `MIM_PORT`.

```bash
: "${MIM_IMAGE:?Set MIM_IMAGE}"
: "${MIM_MODEL_HOST_ROOT:?Set MIM_MODEL_HOST_ROOT}"
MIM_API_PORT="${MIM_API_PORT:-18001}"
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
  python -m mim_service.proteinmpnn.runtime_cli serve
```

Readiness:

```bash
until curl -sf "http://localhost:${MIM_API_PORT}/v1/health/ready"; do sleep 5; done
```

## Request Pattern

Read PDB content inline; do not send only a file path.

```python
import os
from pathlib import Path
import requests

base_url = os.environ["PROTEINMPNN_MIM_BASE_URL"].rstrip("/")
pdb_content = Path("1R42.pdb").read_text()
url = f"{base_url}/biology/ipd/proteinmpnn/predict"
headers = {"Content-Type": "application/json"}

payload = {
    "input_pdb": pdb_content,
    "num_seq_per_target": 10,
    "sampling_temp": [0.1],
    "use_soluble_model": False,
    "ca_only": False,
}
response = requests.post(url, headers=headers, json=payload, timeout=300)
response.raise_for_status()
result = response.json()
```

Common controls:

- Redesign only chain A: `"input_pdb_chains": ["A"]`.
- Exclude amino acids: `"omit_AAs": ["C"]` or `"omit_AAs": ["M"]`.
- Diversity: `"sampling_temp": [0.1, 0.3, 0.5]` (always a list).
- Solubility bias: `"use_soluble_model": True`.
- Candidate count: `num_seq_per_target` is 1-100.

## Save And Report Output

```python
mfasta = result["mfasta"]
Path("designed_sequences.fa").write_text(mfasta)

# Scores correspond to designed sequences. The mfasta may include a native/WT
# row; do not pair that row with generated-sequence scores.
headers = [line for line in mfasta.splitlines() if line.startswith(">")]
designed_headers = [
    h for h in headers if "native" not in h.lower() and "wt" not in h.lower()
]
for header, score in zip(designed_headers, result.get("scores", [])):
    print(f"{header} score: {score:.4f}")
```

Validate promising designs by predicting structures with Boltz2 or OpenFold3
and comparing them to the target backbone. For FASTA/score sanity checks, read
`references/validation.md`.

## Limits And Troubleshooting

- Minimum GPU VRAM: about 3 GB.
- `sampling_temp` must be a list, even for one value.
- Empty `mfasta`: check non-empty `input_pdb` and `num_seq_per_target >= 1`.
- PDB parse errors: use valid PDB ATOM records.
- Local URL 404 usually means an accidental `/v1/` prefix.
