# OpenDDE MIM Examples

Use the endpoint and response shape from `api.md`. These examples send one job
per request and never rely on client-visible container paths. A job without MSA
uses JSON; a job with precomputed MSA uploads the A3M files in the same HTTP
request. Native-aligned omitted defaults are five samples, one random seed in
`1..65536`, and full confidence enabled. Examples that provide `modelSeeds` or
`sample_count` do so as explicit reproducibility or runtime-cost overrides.

## Reusable Client

```python
import json
import os
from pathlib import Path

import requests

base_url = os.environ.get("OPENDDE_MIM_BASE_URL")
if not base_url:
    base_url = f"http://localhost:{os.environ.get('MIM_API_PORT', '18010')}"

headers = {"Content-Type": "application/json"}


def check_ready():
    response = requests.get(
        f"{base_url.rstrip('/')}/v1/health/ready",
        headers=headers,
        timeout=30,
    )
    response.raise_for_status()
    return response.json()


def predict(payload):
    response = requests.post(
        f"{base_url.rstrip('/')}/biology/aureka/opendde/predict",
        json=payload,
        headers=headers,
        timeout=1800,
    )
    response.raise_for_status()
    return response.json()


def predict_with_msa(payload, msa_files):
    """msa_files maps each precomputedMsa part name to a local A3M path."""
    opened = []
    files = {
        "request": (
            "request.json",
            json.dumps(payload),
            "application/json",
        )
    }
    try:
        for part_name, path_value in msa_files.items():
            path = Path(path_value)
            handle = path.open("rb")
            opened.append(handle)
            files[part_name] = (path.name, handle, "text/plain")
        response = requests.post(
            f"{base_url.rstrip('/')}/biology/aureka/opendde/predict",
            files=files,
            timeout=1800,
        )
        response.raise_for_status()
        return response.json()
    finally:
        for handle in opened:
            handle.close()
```

## Protein Smoke Test

```python
payload = {
    "request_id": "protein-smoke-001",
    "job": {
        "name": "protein_smoke",
        "modelSeeds": [101],
        "sequences": [{
            "proteinChain": {
                "sequence": "MKTVRQERLKSIVRGPKRAKELMSI",
                "count": 1,
                "id": ["A"],
            }
        }],
    },
    "options": {"sample_count": 1},
}

result = predict(payload)
```

The short sequence is useful for API smoke testing, not biological validation.
It explicitly reduces `sample_count` from the default of 5 to 1.

## Protein With Precomputed MSA

Upload an unpaired protein A3M file with the request. The JSON names a multipart
part; it does not contain a local or container path.

```python
protein_sequence = "MTEYKLVVVGACGVGKSALTIQLIQNHFVDE"

payload = {
    "request_id": "protein-msa-001",
    "job": {
        "name": "protein_msa",
        "modelSeeds": [101],
        "sequences": [{
            "proteinChain": {
                "sequence": protein_sequence,
                "count": 1,
                "id": ["A"],
                "precomputedMsa": {
                    "unpairedPart": "protein_a_unpaired",
                },
            }
        }],
    },
    "options": {"sample_count": 1},
}

result = predict_with_msa(
    payload,
    {
        "protein_a_unpaired": "non_pairing.a3m",
    },
)
print(result["precomputed_msa"])
```

The first/query record must normalize exactly to `protein_sequence`. For a
complex containing at least two distinct protein sequences, each protein entity
may also reference its own `pairedPart`; paired MSA is rejected for monomers and
homomers because OpenDDE would not use it. The presence of valid uploaded
content is what enables MSA features; do not add a `use_msa` option.

## RNA With Precomputed MSA

RNA accepts one unpaired A3M part:

```python
rna_sequence = "ACCAGGAUGGCCGAGUGGUUAAGGCGUUGGACUUA"

payload = {
    "request_id": "rna-msa-001",
    "job": {
        "name": "rna_msa",
        "modelSeeds": [101],
        "sequences": [{
            "rnaSequence": {
                "sequence": rna_sequence,
                "count": 1,
                "id": ["R"],
                "precomputedMsa": {"unpairedPart": "rna_r_unpaired"},
            }
        }],
    },
    "options": {"sample_count": 1},
}

result = predict_with_msa(
    payload,
    {"rna_r_unpaired": "rna_msa.a3m"},
)
```

OpenDDE MIM consumes these supplied alignments but does not generate them or
contact an external MSA service.

## Protein And ATP

```python
payload = {
    "request_id": "protein-atp-001",
    "job": {
        "name": "protein_atp",
        "modelSeeds": [101],
        "sequences": [
            {
                "proteinChain": {
                    "sequence": "MTEYKLVVVGACGVGKSALTIQLIQNHFVDEYDPTIEDSYRKQVVID",
                    "count": 1,
                    "id": ["A"],
                }
            },
            {
                "ligand": {
                    "ligand": "CCD_ATP",
                    "count": 1,
                    "id": ["L"],
                }
            },
        ],
    },
    "options": {"sample_count": 1},
}

result = predict(payload)
```

Use OpenDDE's `CCD_ATP` representation. Do not substitute another model's
`ccd`, `ccd_codes`, or ligand wrapper.

## Protein, DNA, And RNA Assembly

```python
payload = {
    "job": {
        "name": "protein_dna_rna",
        "modelSeeds": [101],
        "sequences": [
            {
                "proteinChain": {
                    "sequence": "MTEYKLVVVGACGVGKSALTIQLIQNHFVDE",
                    "count": 1,
                    "id": ["A"],
                }
            },
            {
                "dnaSequence": {
                    "sequence": "ATCGATCGATCG",
                    "count": 1,
                    "id": ["B"],
                }
            },
            {
                "rnaSequence": {
                    "sequence": "AUCGAUCGAUCG",
                    "count": 1,
                    "id": ["R"],
                }
            },
        ],
    },
    "options": {"sample_count": 2},
}

result = predict(payload)
```

Represent a double-stranded DNA molecule with two separate `dnaSequence`
entities and distinct chain IDs.

## Antibody-Antigen Variant

The service-managed `abag` checkpoint is the default. For antibody design
candidate evaluation or antibody-antigen co-folding, verify it is available and
omit `options.checkpoint` to use that default:

```python
ready = check_ready()
abag_status = ready["details"]["engine"]["checkpoints"]["abag"]
if not abag_status["available"]:
    raise RuntimeError("OpenDDE ABAG checkpoint is unavailable")

payload = {
    "request_id": "abag-001",
    "job": {
        "name": "antibody_antigen",
        "modelSeeds": [101],
        "sequences": [
            {
                "proteinChain": {
                    "sequence": heavy_chain_sequence,
                    "count": 1,
                    "id": ["H"],
                }
            },
            {
                "proteinChain": {
                    "sequence": light_chain_sequence,
                    "count": 1,
                    "id": ["L"],
                }
            },
            {
                "proteinChain": {
                    "sequence": antigen_sequence,
                    "count": 1,
                    "id": ["A"],
                }
            },
        ],
    },
    "options": {
        "sample_count": 1,
    },
}

result = predict(payload)
```

An omitted checkpoint resolves to `abag`; clients never send
`/models/checkpoint/opendde_abag.pt`. If the default asset is unavailable,
prediction fails with a structured `503` response; do not silently retry the
antibody task with `general`. The optional general checkpoint may be selected
explicitly for non-antibody co-folding.

## Save Results

```python
import json
from pathlib import Path

input_id = result["input_id"]
for prediction in result["predictions"]:
    stem = f"{input_id}_seed_{prediction['seed']}_rank_{prediction['rank']}"
    Path(f"{stem}.cif").write_text(prediction["structure"], encoding="utf-8")
    Path(f"{stem}_summary.json").write_text(
        json.dumps(prediction["summary_confidence"], indent=2),
        encoding="utf-8",
    )
    if prediction.get("full_confidence") is not None:
        Path(f"{stem}_full.json").write_text(
            json.dumps(prediction["full_confidence"]),
            encoding="utf-8",
        )

Path(f"{input_id}_response.json").write_text(
    json.dumps(result, indent=2),
    encoding="utf-8",
)
```

Keep the raw response when reproducibility or downstream metric inspection
matters.
