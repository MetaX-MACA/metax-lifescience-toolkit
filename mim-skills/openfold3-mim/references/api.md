# OpenFold3 API Reference

## Endpoints

| Mode | Method | URL |
|---|---|---|
| Existing MIM API | POST | `<OPENFOLD3_MIM_BASE_URL>/biology/openfold/openfold3/predict` |
| Local Docker | POST | `http://localhost:${MIM_API_PORT:-18006}/biology/openfold/openfold3/predict` |
| Health (local) | GET | `http://localhost:${MIM_API_PORT:-18006}/v1/health/ready` |
| Liveness (local) | GET | `http://localhost:${MIM_API_PORT:-18006}/v1/health/live` |

Set `OPENFOLD3_MIM_BASE_URL` to the service base URL for an existing
deployment. When it is unset, clients fall back to
`http://localhost:${MIM_API_PORT:-18006}`. Remove any trailing slash before
appending a route.

**IMPORTANT**: The prediction path has no `/v1/` prefix.

---

## Request Body Schema

```json
{
  "request_id": "<string, optional, max 128 chars>",
  "inputs": [ <InputObject> ]
}
```

`inputs` is required, must contain exactly 1 item.

### InputObject

| Field | Type | Required | Default | Notes |
|---|---|---|---|---|
| `input_id` | string | No | — | Echoed in response; max 128 chars |
| `output_format` | string | No | `"cif"` | `"cif"` or `"pdb"` |
| `molecules` | array | Yes | — | 1–32 molecule objects |

### MoleculeObject

| Field | Type | Required | Condition | Notes |
|---|---|---|---|---|
| `type` | string | Yes | — | `"protein"`, `"rna"`, `"dna"`, `"ligand"` |
| `id` | string or array | No | — | Unique 1–4 character alphanumeric chain ID; use one character for PDB |
| `sequence` | string | Conditional | protein/dna/rna | Amino acids (protein), ATCG (DNA), AUCG (RNA); 2–4096 chars |
| `smiles` | string | Conditional | ligand | SMILES string; mutually exclusive with `ccd_codes` |
| `ccd_codes` | string | Conditional | ligand | CCD code e.g. `"ATP"`, `"NAG"`; 1–5 chars |
| `msa` | object | No | protein/rna | MSA alignment data (see below) |
| `paired_msa` | object | No | protein | Paired MSA for complex predictions |
| `diffusion_samples` | integer | No | 1 | 1–5 structure samples for the complete assembly |
| `structural_templates` | array | No | protein | 1–16 template CIFs for guided prediction |


### MSA Object (nested 3 levels)

```json
"msa": {
  "<database_name>": {
    "<format_name>": {
      "alignment": ">query\n<SEQUENCE>",
      "format": "a3m",
      "rank": -1
    }
  }
}
```

- `database_name`: arbitrary string key (e.g. `"main"`, `"uniref30"`)
- `format_name`: arbitrary string key (e.g. `"a3m"`)
- `alignment`: A3M or CSV string; A3M must start with FASTA header `>query\n`
- `format`: `"a3m"` or `"csv"`
- `rank`: integer, default `-1`


### StructuralTemplate Object

| Field | Type | Required | Notes |
|---|---|---|---|
| `structure` | string | Yes | Full CIF file content; max 5,242,880 chars |
| `format` | string | Yes | Always `"cif"` |
| `name` | string | No | Identifier |
| `chain_id` | string | No | 1–10 alphanumeric chars |

---

## Response Schema

```json
{
  "request_id": "<echoed>",
  "outputs": [
    {
      "input_id": "<echoed>",
      "structures_with_scores": [
        {
          "structure": "<PDB or CIF file content>",
          "format": "cif | pdb",
          "confidence_score": 0.5095,
          "complex_plddt_score": 76.65,
          "complex_pde_score": 0.817,
          "ptm_score": 0.0471,
          "iptm_score": 0.0
        }
      ],
      "runtime_metrics": {}
    }
  ]
}
```


### Score Meanings

| Score | Description |
|---|---|
| `confidence_score` | Overall ranking score for this sample |
| `complex_plddt_score` | Average predicted local distance difference test (commonly 0–100; higher = better) |
| `complex_pde_score` | Global predicted distance error (lower = better) |
| `ptm_score` | Predicted global fold quality (higher = better) |
| `iptm_score` | Predicted interface TM-score (0–1; relevant for complexes) |

---

## Docker Reference

```bash
export MIM_IMAGE="${MIM_IMAGE:-openfold3-maca-mim:release}"
export MIM_MODEL_HOST_ROOT="${MIM_MODEL_HOST_ROOT:?Set MIM_MODEL_HOST_ROOT}"

docker run -d --name openfold3-mim \
  --device=/dev/mxcd \
  --device=/dev/dri \
  --group-add video \
  --shm-size=16g \
  -v "${MIM_MODEL_HOST_ROOT}:/models:ro" \
  -p "${MIM_API_PORT:-18006}:8000" \
  "${MIM_IMAGE}"
```

| Flag | Value | Notes |
|---|---|---|
| Devices | `/dev/mxcd`, `/dev/dri` | Both required |
| Supplemental group | `video` | Required for device access |
| `--shm-size` | `16g` | Deployment default |
| Model mount | `/models:ro` | External checkpoint and `components.bcif` |
| API workers | `1` | Resident model; maximum supported concurrency is one |
| Image command | `python -m mim_service.openfold3.runtime_cli serve` | Default `CMD`; image has no entrypoint |


---

## Annotated Example Request

```json
{
  "inputs": [{
    "input_id": "my_prediction",
    "output_format": "pdb",
    "molecules": [
      {
        "type": "protein",
        "id": "A",
        "sequence": "MKTVRQERLKSIVR",
        "diffusion_samples": 1,
        "msa": {
          "main": {
            "a3m": {
              "alignment": ">query\nMKTVRQERLKSIVR",
              "format": "a3m"
            }
          }
        }
      },
      {
        "type": "ligand",
        "id": "L",
        "smiles": "CC(=O)OC1=CC=CC=C1C(=O)O"
      }
    ]
  }]
}
```
