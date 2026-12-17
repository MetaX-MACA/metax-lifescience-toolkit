# GenMol V2 MIM examples

## Complete request

Replace only `payload` for the task-specific examples below.

```python
import json
import os
from pathlib import Path

import requests

port = os.getenv("MIM_API_PORT", "18005")
base_url = (
    os.getenv("GENMOL2_MIM_BASE_URL")
    or f"http://localhost:{port}"
).rstrip("/")

ready = requests.get(f"{base_url}/v1/health/ready", timeout=10)
ready.raise_for_status()
models = requests.get(f"{base_url}/v1/models", timeout=10)
models.raise_for_status()
if not any(item.get("id") == "genmol-v2" for item in models.json().get("data", [])):
    raise RuntimeError("GenMol V2 model is not active")

payload = {
    "num_molecules": 30,
    "temperature": 1.0,
    "noise": 1.0,
    "gamma": 0.0,
    "min_add_len": 24,
    "scoring": "QED",
    "unique": True,
    "filter": False,
}

response = requests.post(f"{base_url}/generate", json=payload, timeout=300)
response.raise_for_status()
result = response.json()
if result.get("status") != "success":
    raise RuntimeError(result.get("error", "GenMol V2 MIM failed"))

molecules = sorted(result.get("molecules", []), key=lambda item: item["score"], reverse=True)
Path("genmol_v2_result.json").write_text(
    json.dumps(result, indent=2), encoding="utf-8"
)
with Path("generated_molecules.smi").open("w", encoding="utf-8") as handle:
    handle.write("smiles\tscore\n")
    for molecule in molecules:
        handle.write(f"{molecule['smiles']}\t{molecule['score']:.4f}\n")
```

## De novo

```python
payload = {
    "num_molecules": 30,
    "temperature": 1.0,
    "noise": 1.0,
    "gamma": 0.0,
    "min_add_len": 24,
    "scoring": "QED",
    "unique": True,
    "filter": False,
}
```

## Masked SAFE template

Convert ordinary SMILES before constructing a masked SAFE decoration request.
Simple ring-only scaffolds may not expose useful fragmentation points, so keep
the documented fallback:

```python
import safe as sf
from safe._exception import SAFEFragmentationError

def scaffold_to_safe(smiles: str, frag_min: int, frag_max: int) -> str:
    try:
        safe_str = sf.encode(smiles)
    except SAFEFragmentationError:
        safe_str = smiles
    return f"{safe_str}.[*{{{frag_min}-{frag_max}}}]"

safe_input = scaffold_to_safe("C1CC(=O)NC1", 10, 15)
```

```python
payload = {
    "smiles": "CCS2(=O)(=O).C134CN2C1.C3C#N.[*{15-15}]",
    "num_molecules": 20,
    "temperature": 1.0,
    "noise": 1.0,
    "gamma": 0.0,
    "min_add_len": 24,
    "scoring": "QED",
    "unique": True,
    "filter": True,
}
```

For motif extension, place masks on both sides of an encoded SAFE motif:

```python
motif_safe = sf.encode("c1ncc[nH]1")
safe_input = f"[*{{5-10}}].{motif_safe}.[*{{5-10}}]"
```

## Plain SMILES conditioned input

This local v2 service routes a valid ordinary SMILES without a mask to fragment
completion/superstructure generation. It is distinct from masked SAFE scaffold
decoration.

```python
payload = {
    "smiles": "CC1=CC=C(C=C1)NC(=O)C",
    "num_molecules": 30,
    "temperature": 1.0,
    "noise": 1.0,
    "gamma": 0.0,
    "min_add_len": 24,
    "scoring": "QED",
    "unique": True,
    "filter": True,
}
```

## Lead optimization ranked by LogP

```python
hit_smiles = "CC1=CC=C(C=C1)NC(=O)C"
safe_hit = sf.encode(hit_smiles)
safe_input = safe_hit.rsplit(".", 1)[0] + ".[*{5-12}]"

payload = {
    "smiles": safe_input,
    "num_molecules": 30,
    "temperature": 1.0,
    "noise": 1.0,
    "gamma": 0.0,
    "min_add_len": 24,
    "scoring": "LogP",
    "unique": True,
    "filter": True,
}
```

## Native fragment completion

```python
payload = {
    "smiles": "[11*]C1(CC#N)CN(S(=O)(=O)CC)C1",
    "task": "fragment_completion",
    "num_molecules": 10,
    "temperature": 1.2,
    "noise": 1.0,
    "gamma": 0.0,
    "min_add_len": 24,
    "scoring": "QED",
    "unique": True,
    "filter": True,
}
```

## Native one-step linker

```python
payload = {
    "smiles": "[2*]C#C.[14*]OCCOC",
    "task": "linker_design_onestep",
    "num_molecules": 10,
    "temperature": 1.2,
    "noise": 3.0,
    "gamma": 0.0,
    "min_add_len": 30,
    "scoring": "QED",
    "unique": True,
    "filter": True,
}
```
