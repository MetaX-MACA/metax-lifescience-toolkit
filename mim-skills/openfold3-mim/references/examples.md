# OpenFold3 Examples

## Local Protein Smoke Test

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
        "input_id": "protein_smoke",
        "output_format": "pdb",
        "molecules": [{
            "type": "protein",
            "id": "A",
            "sequence": seq,
            "diffusion_samples": 1,
            "msa": {"main": {"a3m": {"alignment": f">query\n{seq}", "format": "a3m"}}}
        }]
    }]
}

response = requests.post(
    f"{base_url}/biology/openfold/openfold3/predict",
    headers={"Content-Type": "application/json"},
    json=payload,
    timeout=1800,
)
response.raise_for_status()
result = response.json()
```

## Protein Plus CCD Ligand

```python
payload["inputs"][0]["molecules"] = [
    {
        "type": "protein",
        "id": "A",
        "sequence": seq,
        "msa": {"main": {"a3m": {"alignment": f">query\n{seq}", "format": "a3m"}}},
    },
    {"type": "ligand", "id": "L", "ccd_codes": "ATP"},
]
```

## Protein Plus SMILES Ligand

```python
payload["inputs"][0]["molecules"] = [
    {
        "type": "protein",
        "id": "A",
        "sequence": seq,
        "msa": {"main": {"a3m": {"alignment": f">query\n{seq}", "format": "a3m"}}},
    },
    {"type": "ligand", "id": "L", "smiles": "CC(=O)OC1=CC=CC=C1C(=O)O"},
]
```

## Protein-DNA Complex

```python
payload["inputs"][0]["molecules"] = [
    {
        "type": "protein",
        "id": "A",
        "sequence": seq,
        "msa": {"main": {"a3m": {"alignment": f">query\n{seq}", "format": "a3m"}}},
    },
    {"type": "dna", "id": "B", "sequence": "ATCGATCG"},
    {"type": "dna", "id": "C", "sequence": "CGATCGAT"},
]
```

## Save Structures

```python
for idx, sample in enumerate(result["outputs"][0]["structures_with_scores"], start=1):
    path = f"openfold3_structure_{idx}.{sample['format']}"
    with open(path, "w", encoding="utf-8") as handle:
        handle.write(sample["structure"])
```
