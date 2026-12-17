---
name: openmm-mim
description: >
  Use OpenMM MIM for molecular dynamics simulation through a standardized MIM HTTP API or local Docker deployment. Invoke for OpenMM, MD simulation, PDB/Amber/Gromacs/CHARMM inputs, force fields, integrators, energies, trajectories, checkpoints, CUDA/MACA platforms, existing MIM API calls, local container tests, or creating/debugging an OpenMM MIM service.
license: Apache-2.0 OR CC-BY-4.0
---

# OpenMM MIM

Run OpenMM molecular dynamics through a MIM service. Use this `SKILL.md` for
first-pass existing/local MIM usage; load supplemental files only when needed:

- `references/api.md`: endpoints and request and response schemas.
- `references/examples.md`: compact API, local Docker, and output handling examples.
- `references/parameters.md`: OpenMM force fields, integrators, platforms, and output knobs.
- `references/science.md`: when OpenMM MD is appropriate and scientific limitations.
- `references/validation.md`: readiness, energy, trajectory, and container validation checks.

## Choose Mode

Ask which mode they want if not obvious:

> Existing MIM API or local Docker MIM?

- Existing MIM API: call the user-provided base URL.
- Local Docker MIM: start a local container, then call
  `http://localhost:${MIM_API_PORT:-18007}/biology/openmm/md/simulate`.
- For service adaptation work, keep the default API path in-process with OpenMM
  Python objects; do not spawn an external CLI per request.

## Local Docker

Run a local MIM container when the user wants local inference, API smoke tests,
or container validation. Use environment variables instead of hard-coding image
names, ports, or accelerator devices. Default OpenMM MIM usage does not require
a model directory mount.

```bash
set -a
[ -f .env ] && . ./.env
set +a

: "${MIM_IMAGE:?Set MIM_IMAGE to the OpenMM MIM image}"
export MIM_API_PORT="${MIM_API_PORT:-18007}"

docker run -d --rm --name "${MIM_CONTAINER_NAME:-openmm-mim}" \
  --shm-size "${MIM_SHM_SIZE:-8g}" \
  --device "${MIM_ACCELERATOR_DEVICE:-/dev/mxcd}" \
  --device "${MIM_RENDER_DEVICE:-/dev/dri}" \
  --group-add "${MIM_DEVICE_GROUP:-video}" \
  -p "${MIM_API_PORT}:8000" \
  "${MIM_IMAGE}"
```

Wait for readiness before submitting simulations:

```bash
curl -f "http://localhost:${MIM_API_PORT:-18007}/v1/health/ready"
```

A data mount is needed only for `structure.path`, which references a prepared
structure file inside the container:

```bash
-v "${OPENMM_DATA_HOST_ROOT}:/data:ro"
```

Use `/data/...` paths in `structure.path`. Custom force-field XML can be
sent in the request without a data mount. Set `platform_name` and `precision`
in the API request or selected profile.

## Request Pattern

```python
import os
import requests

base_url = os.environ.get("OPENMM_MIM_BASE_URL", "http://localhost:18007")
url = f"{base_url}/biology/openmm/md/simulate"

payload = {
    "structure": {
        "format": "pdb",
        "content": pdb_text,
    },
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
    "output_format": "summary",
}

response = requests.post(url, json=payload, timeout=600)
response.raise_for_status()
data = response.json()
```

Payload essentials:

- `structure` is required. Prefer inline PDB content for portable API calls.
- Provide exactly one of `forcefields` (built-in names) or
  `forcefield_xmls` (complete XML text).

- Keep short API requests bounded: minimize, run a small number of steps, and
  return summary metrics or a final PDB.
- Use `nonbonded_method: "NoCutoff"` or `"CutoffNonPeriodic"` for generic
  nonperiodic inline PDB smoke tests. Use `"PME"` only for prepared periodic
  systems that provide box information such as `CRYST1` or explicit box vectors.
- Use `platform_name: "CUDA"` for MACA/cu-bridge OpenMM images unless the
  deployment documents a different platform string.
- Use `precision: "mixed"` by default. Use `double` only when the workflow needs
  accuracy over speed and the hardware supports it.
- Do not request long production MD as a synchronous API call unless the service
  explicitly documents long timeouts or async job endpoints.
- Do not invent force-field XMLs, ligand parameters, topology files, or
  equilibrated starting states. Ask for missing artifacts or use a documented
  fixture.

## Custom force-field XML

For XML input, use `forcefield_xmls` as the only force-field field. Supply the
complete XML contents for every force field the prepared structure needs.

```python
from pathlib import Path

# Adapt the request payload above for a prepared protein-ligand system.
payload.pop("forcefields")
payload["forcefield_xmls"] = [
    Path(filename).read_text(encoding="utf-8")
    for filename in ("protein.xml", "water.xml", "ligand.xml")
]
```

The selected list takes 1–16 entries in loading order. See
`references/api.md` for XML restrictions and `references/examples.md` for a
full request.

## Save And Report Output

Preserve returned structure or trajectory artifacts when present:

```python
from pathlib import Path

if data.get("final_structure_pdb"):
    out = Path("openmm_final.pdb")
    out.write_text(data["final_structure_pdb"], encoding="utf-8")
    print(out)

for artifact in data.get("artifacts", []):
    print(artifact.get("name"), artifact.get("path") or artifact.get("url"))
```

Report:

- Service endpoint and model/runtime ID.
- Platform actually used, step count, precision, and force fields.
- Potential/kinetic/total energy values and units.
- Temperature, atom count, elapsed time, and ns/day if returned.
- Structure, trajectory, checkpoint, or log artifact paths.
- Any warnings about missing GPU devices, fallback platforms, or unstable energy.

## Limits And Troubleshooting

- OpenMM simulates dynamics from a prepared molecular system; it does not infer
  missing chemistry, assign ligand parameters, or validate biological realism by
  itself.
- Bad input structures, missing hydrogens, incompatible force fields, or missing
  ligand parameters usually fail during system creation.
- NaN or infinite energies usually indicate bad geometry, bad parameters, too
  large a timestep, or an unstable starting state.
- Missing `/dev/mxcd` or `/dev/dri` should make local MACA readiness fail instead
  of silently falling back to CPU, unless CPU fallback is explicitly selected.
- For long simulations, prefer an async job API, checkpointing, and mounted output
  directories rather than one blocking HTTP request.
