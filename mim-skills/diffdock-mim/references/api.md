# DiffDock MIM — API Reference

## Endpoints

Set `DIFFDOCK_MIM_BASE_URL` to the service base URL for an existing
deployment. When it is unset, clients use
`http://localhost:${MIM_API_PORT:-18003}`.

| Mode | Method | URL |
|---|---|---|
| Existing MIM API | POST | `<DIFFDOCK_MIM_BASE_URL>/molecular-docking/diffdock/generate` |
| Local MIM | POST | `http://localhost:${MIM_API_PORT:-18003}/molecular-docking/diffdock/generate` |
| Health (local) | GET | `http://localhost:${MIM_API_PORT:-18003}/v1/health/ready` |

**IMPORTANT**: Inference uses `/molecular-docking/diffdock/generate`
(no `/v1/` prefix).

---

## Request Body Schema

| Field | Type | Required | Default | Constraints | Notes |
|---|---|---|---|---|---|
| `protein` | string | Yes | — | — | PDB file content, **ATOM records only** |
| `ligand` | string | Yes | — | — | Ligand file content with `\n` line endings |
| `ligand_file_type` | string | Yes | — | `"mol2"`, `"sdf"`, `"txt"` | Use `"txt"` for SMILES — NOT `"smiles"` |
| `num_poses` | integer | No | 10 | ≤100 | Number of docking poses to generate |
| `time_divisions` | integer | No | 20 | ≤20 | Diffusion time divisions |
| `steps` | integer | No | 18 | 13-18 and ≤ `time_divisions` | Diffusion steps |
| `save_trajectory` | boolean | No | false | — | Include trajectory frames in response |
| `skip_gen_conformer` | boolean | No | false | — | Skip 3D conformer generation; invalid for SMILES |

**No string-typed numeric fields** — all numeric fields use proper integer
types. The MIM schema is strict: boolean strings and unknown fields also produce
HTTP 422.

---

## Response Schema

| Field | Type | Description |
|---|---|---|
| `status` | string | Result status |
| `details` | string | Human-readable result details |
| `protein` | string | Input protein (echoed back) |
| `ligand` | string | Input ligand (echoed back) |
| `ligand_positions` | list[string] | Ranked SDF-format docking poses; `[0]` is rank 1 (best) |
| `position_confidence` | list[float] | Numeric confidence scores; higher values rank better within a response and stay parallel to `ligand_positions` |
| `trajectory` | list[string] | Only present if `save_trajectory=true` |

### Accessing poses

```python
for i, (pose, conf) in enumerate(zip(result["ligand_positions"], result["position_confidence"])):
    print(f"Pose {i+1}: confidence={conf:.4f}")
    # pose is a complete SDF string — save directly to .sdf file
```

---

## Input Preparation

### Protein: ATOM records only

```python
raw_pdb = Path("protein.pdb").read_text()
protein = "\n".join(line for line in raw_pdb.splitlines() if line.startswith("ATOM"))
```

Bash equivalent:

```bash
grep -E '^ATOM' protein.pdb | sed -z 's/\n/\\n/g'
```

### Ligand as SMILES (`ligand_file_type: "txt"`)

```python
# One ligand per request:
ligand = "CC(=O)OC1=CC=CC=C1C(=O)O"   # no escaping needed in Python
ligand_file_type = "txt"
```

### Ligand as SDF

```python
ligand = Path("ligand.sdf").read_text()
ligand_file_type = "sdf"
```

---

## Docker Reference

```bash
: "${MIM_IMAGE:?Set MIM_IMAGE to an integrated debug or release image}"
: "${MIM_MODEL_HOST_ROOT:?Set MIM_MODEL_HOST_ROOT}"
export MIM_CONTAINER_NAME="${MIM_CONTAINER_NAME:-diffdock-mim}"
export MIM_API_PORT="${MIM_API_PORT:-18003}"

if docker container inspect "${MIM_CONTAINER_NAME}" >/dev/null 2>&1; then
  docker start "${MIM_CONTAINER_NAME}"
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

| Flag | Value | Notes |
|---|---|---|
| MetaX devices | `/dev/mxcd`, `/dev/dri` | Both required |
| `--group-add` | `video` | Required |
| `--shm-size` | `2g` | Deployment default |
| `--ulimit memlock` | `-1` | Required |
| `--ulimit stack` | `67108864` | Required |
| Model mount | `/models:ro` | Checkpoints remain outside the image |
| Image | `$MIM_IMAGE` | Existing debug or release image with integrated MIM |

---

## Annotated Example Request

```json
{
  "protein": "ATOM      1  N   ALA A   1 ...\nATOM      2  CA  ALA A   1 ...",
  "ligand": "CC(=O)OC1=CC=CC=C1C(=O)O",
  "ligand_file_type": "txt",
  "num_poses": 10,
  "time_divisions": 20,
  "steps": 18,
  "save_trajectory": false
}
```

---

## Hardware Requirements

| Component | Requirement |
|---|---|
| GPU | One supported MetaX GPU |
| Device nodes | `/dev/mxcd`, `/dev/dri` |
| Supplemental group | `video` |
| Model storage | Six required artifacts mounted under `/models` |
| Shared memory | `2g` |
