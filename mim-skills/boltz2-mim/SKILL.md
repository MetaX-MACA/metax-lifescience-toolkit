---
name: boltz2-mim
description: >
  Use Boltz2 MIM for biomolecular structure prediction and binding affinity. Invoke for Boltz2, protein structures, protein-ligand/DNA/RNA complexes, SMILES or CCD ligands, pIC50/IC50 affinity scoring, mmCIF output, existing MIM API calls, or local Docker deployment.
license: Apache-2.0 OR CC-BY-4.0
allowed-tools: Bash, Read, Write, AskUserQuestion
---

# Boltz2 MIM

Predict biomolecular structures and optional ligand affinity. Use this
`SKILL.md` for first-pass local usage; load supplemental files only when
needed:

- `references/api.md`: exact endpoints, schemas, Docker flags, response fields.
- `references/science.md`: purpose, strengths, limitations, and handoffs.
- `references/parameters.md`: prediction, sampling, MSA, template, affinity tuning.
- `references/validation.md`: mmCIF, confidence, affinity, and chemistry checks.
- `references/examples.md`: compact hosted/local payload patterns.

## Choose Mode

Ask only when context is unclear:

> Existing MIM API or local Docker MIM?

- Existing MIM API: call the user-provided base URL.
- Local Docker MIM: start a local container, then call
  `http://localhost:${MIM_API_PORT:-18002}/biology/mit/boltz2/predict`.

## Local Docker

Run a local MIM container when the user wants local inference or testing. Use
environment variables instead of hard-coding image names, model paths, or ports.

```bash
set -a
[ -f .env ] && . ./.env
set +a

: "${MIM_IMAGE:?Set MIM_IMAGE to the Boltz2 MIM image}"
: "${MIM_MODEL_HOST_ROOT:?Set MIM_MODEL_HOST_ROOT to the mounted model directory}"
export MIM_API_PORT="${MIM_API_PORT:-18002}"
export CONTAINER_MODEL_ROOT="${CONTAINER_MODEL_ROOT:-/models}"

docker run -it --rm --name "${MIM_CONTAINER_NAME:-boltz2-mim}" \
  --shm-size "${MIM_SHM_SIZE:-16g}" \
  --device "${MIM_ACCELERATOR_DEVICE:-/dev/mxcd}" \
  --device "${MIM_RENDER_DEVICE:-/dev/dri}" \
  --group-add "${MIM_DEVICE_GROUP:-video}" \
  -p "${MIM_API_PORT}:8000" \
  -v "${MIM_MODEL_HOST_ROOT}:${CONTAINER_MODEL_ROOT}:ro" \
  -e MIM_MODEL_ROOT="${CONTAINER_MODEL_ROOT}" \
  "${MIM_IMAGE}" \
  python -m mim_service.boltz.runtime_cli serve
```

Model files are not baked into the image. `MIM_MODEL_HOST_ROOT` must contain:

- `boltz2_conf.ckpt`
- `boltz2_aff.ckpt`
- `mols/CCD.pkl`

The read-only mount exposes these files below `/models` in the container.

Wait for readiness:

```bash
curl -f "http://localhost:${MIM_API_PORT:-18002}/v1/health/ready"
```

## Request Pattern

```python
import os
import requests

base_url = os.environ.get("BOLTZ2_MIM_BASE_URL", "http://localhost:18002")
url = f"{base_url}/biology/mit/boltz2/predict"

payload = {
    "polymers": [
        {
            "id": "A",
            "molecule_type": "protein",
            "sequence": "MKTAYIAKQRQISFVKSHFSRQDILD",
        }
    ],
    "recycling_steps": 3,
    "sampling_steps": 200,
    "diffusion_samples": 1,
    "step_scale": 1.5,
    "output_format": "mmcif",
}

response = requests.post(url, json=payload, timeout=600)
response.raise_for_status()
data = response.json()
```

Payload essentials:

- `polymers` is required. Include protein, DNA, or RNA chains with `molecule_type`.
- `ligands` is optional. Use exactly one of `smiles` or `ccd` for each ligand.
- Use chain/entity `id` strings consistently with constraints, templates, and affinity.
- Use `output_format: "mmcif"` unless a workflow explicitly needs another supported format.
- For ligand affinity, set `predict_affinity: true` on exactly one ligand and
  `affinity_mw_correction: true` when molecular-weight correction is desired.
- Use `sampling_steps`, `diffusion_samples`, `recycling_steps`, and `step_scale`
  only when the user asks for runtime/quality tradeoffs.

For MSA, provide alignment content directly:

```json
{
  "msa": {
    "msa_search": {
      "a3m": {
        "alignment": ">query\nMKTAYIAKQRQISFVKSHFSRQDILD",
        "format": "a3m",
        "rank": 0
      }
    }
  }
}
```

Do not invent MSAs or templates. If the user asks for MSA-backed prediction but
does not provide alignments, ask whether to run or attach an external MSA result.

## Save And Report Output

Always preserve the main structure artifact:

```python
from pathlib import Path

for i, structure in enumerate(data["structures"], start=1):
    out = Path(f"boltz2_structure_{i}.cif")
    out.write_text(structure["structure"], encoding="utf-8")
    print(out)
```

Report:

- Structure file path.
- Chain IDs and molecule types.
- Confidence metrics present in the response, commonly `confidence_scores` and `metrics`.
- Affinity metrics when requested, including `affinity_pic50`, `affinity_pred_value`, and `affinity_probability_binary`.
- The `pae` matrices when `write_full_pae` was requested.
- Runtime knobs actually used.

## Limits And Troubleshooting

- Boltz2 predicts structures and affinity; it is not a substitute for experimental validation.
- Small sequence or ligand changes can shift confidence and affinity. Avoid overclaiming rank order unless replicates or external validation exist.
- Missing model files, unreadable mounts, or an unready local container usually surface as readiness failures or 5xx errors.
- Schema errors usually mean a molecule wrapper, chain `id`, constraint reference, ligand representation, or MSA/template block does not match the API reference.
- Large complexes may require fewer diffusion samples or more memory.
