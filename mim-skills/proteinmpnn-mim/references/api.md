# ProteinMPNN MIM API Reference

## Endpoints

| Mode | Method | URL |
|---|---|---|
| Existing MIM endpoint | POST | `<PROTEINMPNN_MIM_BASE_URL>/biology/ipd/proteinmpnn/predict` |
| Local Docker | POST | `http://localhost:18001/biology/ipd/proteinmpnn/predict` |
| Health (local) | GET | `http://localhost:18001/v1/health/ready` |

**IMPORTANT**: Local prediction path has no `/v1/` prefix.

---

## Request Body Schema

All fields are optional (minimum: provide `input_pdb`).

| Field | Type | Default | Range | Notes |
|---|---|---|---|---|
| `input_pdb` | string | null | - | Raw PDB file content as inline string |
| `input_pdb_asset` | string | null | - | Optional local service asset ID for large PDB files; use only when the service supports asset uploads |
| `input_pdb_chains` | array[string] | null | - | Chains to design e.g. `["A", "B"]`; if null, all chains are designed |
| `ca_only` | boolean | false | - | Enable alpha-carbon-only backbone model |
| `use_soluble_model` | boolean | false | - | Use soluble protein model variant |
| `random_seed` | integer | null | - | Set for reproducibility |
| `num_seq_per_target` | integer | 1 | 1-100 | Sequences generated per structure |
| `sampling_temp` | array[number] | null | 0.0-1.0 | Temperature array; recommended 0.1-0.3; controls diversity |
| `pssm_jsonl` | string | null | - | PSSM file content (JSONL); evolutionary information |
| `pssm_multi` | number | 0.0 | 0.0-1.0 | Balance between PSSM and model predictions |
| `pssm_threshold` | number | 0.0 | any | Filter amino acids by PSSM score |
| `pssm_bias_flag` | boolean | false | - | Enable PSSM-based bias |
| `pssm_log_odds_flag` | boolean | false | - | Transform PSSM to log-odds |
| `fixed_positions_jsonl` | string | null | - | JSONL specifying positions that stay unchanged |
| `omit_AAs` | array[string] | null | - | One-letter codes to exclude globally e.g. `["C", "M"]` |
| `omit_AA_jsonl` | string | null | - | Chain-specific amino acid exclusions (JSONL) |
| `bias_AA_jsonl` | string | null | - | Global amino acid composition biasing (JSON) |
| `bias_by_res_jsonl` | string | null | - | Position-specific biasing (JSONL) |
| `tied_positions_jsonl` | string | null | - | Enforce identical residues across positions (JSONL) |

**No string-typed numeric fields** - all numeric parameters use proper types.

---

## Response Schema

| Field | Type | Description |
|---|---|---|
| `mfasta` | string | Multi-FASTA string with all designed sequences |
| `scores` | array[float] | Log-probabilities per designed sequence (higher = more confident) |
| `probs` | array | Per-position amino acid probabilities |

### Example mfasta output

```
>T=0.1, score=1.2345, seq=0
MKTVRQERLKSIVRGPKRAKELMSIQRQAPQTTQNLDLWLQAAQDL
>T=0.1, score=1.1987, seq=1
MKTVRQERLKSIVQGPKRAKELMSIQRQAPQTTQNLDIWLQAAEDL
```

---

## Docker Reference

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

| Flag | Value | Notes |
|---|---|---|
| `--device` | `/dev/mxcd`, `/dev/dri` | Required accelerator devices |
| `--group-add` | `video` | Required device group access |
| Model mount | `${MIM_MODEL_HOST_ROOT}:${CONTAINER_MODEL_ROOT}:ro` | External read-only model artifacts |
| Host port mapping | `${MIM_API_PORT}:8000` | Host port defaults to `18001`; container port stays fixed at `8000` |
| Service port environment | `MIM_PORT=8000` | Configures the container service listen port |

---

## Annotated Example Request

```json
{
  "input_pdb": "<full PDB file content>",
  "num_seq_per_target": 10,
  "sampling_temp": [0.1],
  "use_soluble_model": false,
  "ca_only": false,
  "omit_AAs": ["C"],
  "input_pdb_chains": ["A"]
}
```

---

## Hardware Requirements

| Component | Requirement |
|---|---|
| Minimum GPU VRAM | 3 GB |
| Accelerator devices | `/dev/mxcd` and `/dev/dri` available to the container |
| Device group | `video` |
| CPU | 4 cores |
| RAM | 8 GB |
| Storage | 10 GB plus external model artifacts |
