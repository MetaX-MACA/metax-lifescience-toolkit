---
name: diffdock-mim
description: >
  Run DiffDock molecular docking via MIM to predict small-molecule binding poses against protein targets. Use for explicit DiffDock MIM requests, MIM_API_PORT, integrated MACA images, MetaX deployment, MIM readiness, SMILES or SDF ligands, ranked poses, confidence scores, troubleshooting, or validation. Do not trigger for generic DiffDock/MIM usage or unrelated molecular docking.
license: Apache-2.0 OR CC-BY-4.0
compatibility: "requests>=2.28"
allowed-tools: Bash, Read, Write, AskUserQuestion
---

# DiffDock MIM

Predict protein-ligand binding poses with blind docking. Use this `SKILL.md` for
first-pass MIM API usage; load supplemental files only when needed:

- `references/api.md`: exact hosted/local endpoints, schemas, Docker flags, and model mount.
- `references/science.md`: docking use cases, limits, and handoffs.
- `references/parameters.md`: ligand formats, pose counts, diffusion controls.
- `references/validation.md`: receptor, ligand, pose, confidence, and deployment checks.
- `references/examples.md`: compact request and pose-saving patterns.

## Service Location

For an existing deployment, set `DIFFDOCK_MIM_BASE_URL` to its service base
URL without an inference route. If it is unset, clients use
`http://localhost:${MIM_API_PORT:-18003}`. Send inference to
`<base_url>/molecular-docking/diffdock/generate`.

The container listens on port `8000`; local deployment maps the configured
host API port.

## Local Docker

Use an existing debug or release image with integrated MIM and mount model
artifacts read-only. Verify the six required model files before starting.

```bash
export MIM_IMAGE="<integrated-debug-or-release-image>"
export MIM_MODEL_HOST_ROOT="/path/to/model-artifacts"
export MIM_CONTAINER_NAME="${MIM_CONTAINER_NAME:-diffdock-mim}"
export MIM_API_PORT="${MIM_API_PORT:-18003}"

for path in \
  score_model/model_parameters.yml \
  score_model/best_ema_inference_epoch_model.pt \
  confidence_model/model_parameters.yml \
  confidence_model/best_model_epoch75.pt \
  esm2_t33_650M_UR50D.pt \
  esm2_t33_650M_UR50D-contact-regression.pt; do
  test -r "${MIM_MODEL_HOST_ROOT}/${path}" || { echo "Missing model artifact: ${path}" >&2; exit 1; }
done

if docker container inspect "${MIM_CONTAINER_NAME}" >/dev/null 2>&1; then
  docker start "${MIM_CONTAINER_NAME}" >/dev/null
else
  docker run -d --name "${MIM_CONTAINER_NAME}" \
    --device=/dev/mxcd \
    --device=/dev/dri \
    --group-add video \
    --shm-size=2g \
    --ulimit memlock=-1 \
    --ulimit stack=67108864 \
    -v "${MIM_MODEL_HOST_ROOT}:/models:ro" \
    -p "${MIM_API_PORT}:8000" \
    "${MIM_IMAGE}"
fi
```

Readiness:

```bash
ready_url="http://localhost:${MIM_API_PORT}/v1/health/ready"
ready_deadline=$((SECONDS + 600))
until curl -fsS "${ready_url}"; do
  if (( SECONDS >= ready_deadline )); then
    echo "Timed out waiting for ${ready_url}" >&2
    exit 1
  fi
  sleep 5
done
```

## Prepare Inputs

Protein receptor must be ATOM records only. Strip headers, water, and HETATM.

```python
from pathlib import Path
raw_pdb = Path("protein.pdb").read_text()
protein = "\n".join(line for line in raw_pdb.splitlines() if line.startswith("ATOM"))
if not protein:
    raise ValueError("protein.pdb has no ATOM records")
```

Ligand options:

- SMILES: `ligand = "CC(=O)OC1=CC=CC=C1C(=O)O"`; `ligand_file_type = "txt"`.
- SDF: `ligand = Path("ligand.sdf").read_text()`; `ligand_file_type = "sdf"`.
- MOL2: `ligand_file_type = "mol2"`.

Do not use `"smiles"` as `ligand_file_type`; SMILES is `"txt"`.

## Request Pattern

```python
import os
import requests

MIM_API_PORT = os.environ.get("MIM_API_PORT", "18003")
base_url = (
    os.environ.get("DIFFDOCK_MIM_BASE_URL")
    or f"http://localhost:{MIM_API_PORT}"
).rstrip("/")

payload = {
    "protein": protein,
    "ligand": ligand,
    "ligand_file_type": ligand_file_type,
    "num_poses": 10,
    "time_divisions": 20,
    "steps": 18,
    "save_trajectory": False,
}
response = requests.post(
    f"{base_url}/molecular-docking/diffdock/generate",
    headers={"Content-Type": "application/json"},
    json=payload,
    timeout=600,
)
response.raise_for_status()
result = response.json()
```

## Save And Report Output

`ligand_positions` and `position_confidence` are parallel ranked lists.
`position_confidence[0]` is the rank-1 pose confidence.

```python
poses = result["ligand_positions"]
scores = result["position_confidence"]
for rank, (pose_sdf, score) in enumerate(zip(poses, scores), start=1):
    filename = f"pose_{rank}_conf{score:.3f}.sdf"
    with open(filename, "w", encoding="utf-8") as handle:
        handle.write(pose_sdf)
    print(f"pose {rank}: confidence={score:.4f} saved={filename}")
print(f"best pose confidence: {scores[0]:.4f}")
```

View pose SDF files with the receptor in PyMOL, ChimeraX, or UCSF Chimera. For
pose sanity checks and confidence caveats, read `references/validation.md`.

## Limits And Troubleshooting

- Max `num_poses`: 100. Max `time_divisions`: 20. `steps` must be 13-18 and no greater than `time_divisions`.
- Single MetaX GPU.
- `422`: invalid field or type, invalid SMILES/SDF, no ATOM records, or invalid step schedule.
- `503`: resident runtime is not ready or required `/models` artifacts are missing.
- Empty poses: validate receptor ATOM records and ligand parseability.
- Inference URL 404 usually means an accidental `/v1/` prefix.
