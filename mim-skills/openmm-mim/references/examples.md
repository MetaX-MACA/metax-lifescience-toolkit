# OpenMM MIM Examples

Use the exact endpoint and request contract from `api.md`.

## Existing MIM API: short PDB simulation

```python
import os
from pathlib import Path

import requests

base_url = os.environ["OPENMM_MIM_BASE_URL"]
pdb_text = Path("input.pdb").read_text(encoding="utf-8")

payload = {
    "structure": {"format": "pdb", "content": pdb_text, "name": "input"},
    "forcefields": ["amber14-all.xml", "amber14/tip3pfb.xml"],
    "platform_name": "CUDA",
    "precision": "mixed",
    "steps": 1000,
    "temperature_K": 300.0,
    "step_size_ps": 0.004,
    "friction_coeff_ps": 1.0,
    "nonbonded_method": "NoCutoff",
    "constraints": "HBonds",
    "minimize_energy": True,
    "output_format": "pdb",
}

response = requests.post(
    f"{base_url}/biology/openmm/md/simulate",
    json=payload,
    timeout=600,
)
response.raise_for_status()
result = response.json()

print(result["runtime"]["platform_name"])
print(result["state"]["potential_energy_kj_mol"])

if result.get("final_structure_pdb"):
    Path("openmm_final.pdb").write_text(result["final_structure_pdb"], encoding="utf-8")
```

## Custom ligand XML

Use existing, mutually compatible PDB and ligand XML inputs. This example
assumes a prepared periodic solvated complex containing box information and
compatible, self-contained protein, water, and ligand XML files.
For a nonperiodic system select `NoCutoff` or `CutoffNonPeriodic` instead of `PME`.
No server-side XML upload or data mount is needed.

```python
import math
import os
from pathlib import Path

import requests

base_url = os.environ["OPENMM_MIM_BASE_URL"].rstrip("/")
endpoint = "/biology/openmm/md/simulate"
payload = {
    "structure": {
        "format": "pdb",
        "content": Path("complex_solvated.pdb").read_text(encoding="utf-8"),
    },
    "forcefield_xmls": [
        Path(filename).read_text(encoding="utf-8")
        for filename in ("protein.xml", "water.xml", "ligand.xml")
    ],
    "platform_name": "CUDA",
    "precision": "mixed",
    "steps": 10,
    "nonbonded_method": "PME",
    "nonbonded_cutoff_nm": 1.0,
    "minimize_energy": True,
    "output_format": "pdb",
}
response = requests.post(base_url + endpoint, json=payload, timeout=600)
response.raise_for_status()
result = response.json()
assert result["status"] == "completed"
assert result["runtime"]["platform_name"] == "CUDA"
assert result["simulation"]["steps"] == payload["steps"]
assert math.isfinite(result["state"]["potential_energy_kj_mol"])
Path("openmm_final.pdb").write_text(result["final_structure_pdb"], encoding="utf-8")
print(result["runtime"], result["state"])
```

Supply every required force field in `forcefield_xmls` in the intended loading
order. This request uses `forcefield_xmls` alone.

## Local Docker plus smoke request

```bash
: "${MIM_IMAGE:?Set MIM_IMAGE}"
export MIM_API_PORT="${MIM_API_PORT:-18007}"

docker run -d --rm --name "${MIM_CONTAINER_NAME:-openmm-mim}" \
  --shm-size "${MIM_SHM_SIZE:-8g}" \
  --device "${MIM_ACCELERATOR_DEVICE:-/dev/mxcd}" \
  --device "${MIM_RENDER_DEVICE:-/dev/dri}" \
  --group-add "${MIM_DEVICE_GROUP:-video}" \
  -p "${MIM_API_PORT}:8000" \
  "${MIM_IMAGE}"

curl -f "http://localhost:${MIM_API_PORT}/v1/health/ready"
```

Then submit with `OPENMM_MIM_BASE_URL=http://localhost:${MIM_API_PORT}` using the
Python pattern above.

Default OpenMM MIM requests with inline PDB content do not need a model or data
mount. If using `structure.path` or other supported external inputs, add a read-only mount such as
`-v "${OPENMM_DATA_HOST_ROOT}:/data:ro"` and reference `/data/...` paths in the
payload.

For prepared periodic fixtures, such as the OpenMM examples that include
`CRYST1`, set `nonbonded_method` to `"PME"` and include the appropriate cutoff.

## CPU fallback for debugging

Use CPU only when the user explicitly wants a portable debug run or no
accelerator is available:

```python
payload.update({
    "platform_name": "CPU",
    "precision": "mixed",
    "steps": 10,
})
```

In MACA validation, CPU fallback should be reported as a warning or failure
unless explicitly selected.

## Save returned artifacts

```python
from pathlib import Path

for artifact in result.get("artifacts", []):
    name = artifact.get("name") or artifact.get("type") or "artifact"
    path = artifact.get("path") or artifact.get("url")
    print(name, path)

if result.get("final_structure_pdb"):
    Path("final.pdb").write_text(result["final_structure_pdb"], encoding="utf-8")
```

## Minimal health and models check

```python
import os
import requests

base_url = os.environ.get("OPENMM_MIM_BASE_URL", "http://localhost:18007")
for route in ["/v1/health/live", "/v1/health/ready", "/v1/models"]:
    response = requests.get(base_url + route, timeout=30)
    print(route, response.status_code, response.text[:300])
    response.raise_for_status()
```
