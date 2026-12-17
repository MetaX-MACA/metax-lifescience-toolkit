# DiffSBDD MIM examples

## Start the API

```bash
: "${MIM_IMAGE:?set MIM_IMAGE}"
: "${MIM_MODEL_HOST_ROOT:?set MIM_MODEL_HOST_ROOT}"
test -f "${MIM_MODEL_HOST_ROOT}/crossdocked_fullatom_cond.ckpt"

docker run --rm --name diffsbdd-mim \
  --device=/dev/mxcd --device=/dev/dri --group-add video \
  --shm-size=16g \
  -p "${MIM_API_PORT:-18009}:8000" \
  -v "${MIM_MODEL_HOST_ROOT}:/models:ro" \
  -e MIM_MODEL_ROOT=/models -e MIM_PROFILE=default \
  "${MIM_IMAGE}"
```

```bash
until curl -sf "http://localhost:${MIM_API_PORT:-18009}/v1/health/ready"; do sleep 5; done
```

## Python helper

```python
import os
from pathlib import Path
import requests

MIM_API_PORT = os.getenv("MIM_API_PORT", "18009")
base_url = (
    os.getenv("DIFFSBDD_MIM_BASE_URL")
    or f"http://localhost:{MIM_API_PORT}"
).rstrip("/")

def infer(payload):
    response = requests.post(f"{base_url}/generate", json=payload, timeout=1800)
    try:
        result = response.json()
    except ValueError:
        response.raise_for_status()
        raise
    if not response.ok:
        raise RuntimeError(result.get("error") or f"DiffSBDD HTTP {response.status_code}")
    if result.get("status") != "success":
        raise RuntimeError(result.get("error") or "DiffSBDD inference failed")
    key = "best_ligands" if payload.get("mode") == "optimize" else "ligands"
    for ligand in result[key]:
        Path(f"{ligand['name']}.sdf").write_text(ligand["sdf"])
    return result
```

Generate by residue list:

```python
result = infer({
    "mode": "generate",
    "pdbfile": Path("protein.pdb").read_text(),
    "pocket": {"resi_list": ["A:7", "A:8", "A:9", "A:10", "A:11"]},
    "checkpoint": "crossdocked_fullatom_cond",
    "n_samples": 20,
})
```

Generate from a ligand embedded in the PDB; do not strip HETATM:

```python
result = infer({
    "mode": "generate",
    "pdbfile": Path("3rfm.pdb").read_text(),
    "pocket": {"ref_ligand_chain_resi": "A:330"},
    "checkpoint": "crossdocked_fullatom_cond",
    "n_samples": 20,
})
```

Inpaint:

```python
result = infer({
    "mode": "inpaint",
    "pdbfile": Path("protein.pdb").read_text(),
    "pocket": {"ref_ligand_sdf": Path("reference.sdf").read_text()},
    "checkpoint": "crossdocked_fullatom_cond",
    "fix_atoms_sdf": Path("fragments.sdf").read_text(),
    "add_n_nodes": 10,
    "center": "ligand",
    "n_samples": 20,
})
```

Optimize:

```python
result = infer({
    "mode": "optimize",
    "pdbfile": Path("protein.pdb").read_text(),
    "pocket": {"ref_ligand_sdf": Path("starting_ligand.sdf").read_text()},
    "checkpoint": "crossdocked_fullatom_cond",
    "objective": "qed",
    "population_size": 50,
    "evolution_steps": 5,
    "top_k": 5,
    "timesteps": 100,
})
```

Optimize normalized SA desirability by changing `objective` to `sa`; both supported objectives are maximized:

```python
sa_result = infer({
    "mode": "optimize",
    "pdbfile": Path("protein.pdb").read_text(),
    "pocket": {"ref_ligand_sdf": Path("starting_ligand.sdf").read_text()},
    "checkpoint": "crossdocked_fullatom_cond",
    "objective": "sa",
    "population_size": 50,
    "evolution_steps": 5,
    "top_k": 5,
    "timesteps": 100,
})
```

## Save and validate outputs

The helper writes every returned SDF record. Also preserve the raw response when reproducibility matters:

```python
import json
Path("diffsbdd-response.json").write_text(json.dumps(result, indent=2))
```

For generate/inpaint, require `metrics.n_returned == len(ligands)`. For optimize, require `metrics.n_returned == len(best_ligands)`, descending `objective_score`, and `metrics.best_objective_score == best_ligands[0].objective_score`. Parse saved SDFs with RDKit and inspect them with the receptor for pocket placement and clashes.

## Cross-machine requests

PDB and SDF inputs travel inline in JSON, so client and service do not need a shared input filesystem. Only the checkpoint mount is local to the service host. Do not place client file paths such as `/path/to/reference.sdf` in the payload; send `Path(...).read_text()` instead.
