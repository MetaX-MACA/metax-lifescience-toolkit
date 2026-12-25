---
name: openmm-mim
description: >
  Use OpenMM MIM for molecular dynamics simulation through a standardized MIM HTTP API or local Docker deployment. Invoke for OpenMM, MD simulation, PDB inputs, built-in or inline XML force fields, integrators, NPT barostat, implicit solvent, restraints, alchemical FEP, energies, trajectories, checkpoints, async jobs, CUDA/MACA platforms, existing MIM API calls, local container tests, or creating/debugging an OpenMM MIM service.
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
  -e MIM_OUTPUT_ROOT=/output \
  -v "${OPENMM_OUTPUT_HOST_ROOT:-/tmp/openmm-runs}:/output:rw" \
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

Use `/data/...` paths in `structure.path` (or the directory configured via
`MIM_DATA_ROOT`). Custom force-field XML is sent inline via `forcefield_xmls`
without a data mount. Mount an output volume (`-e MIM_OUTPUT_ROOT=/output -v ...:/output:rw`;
defaults to `<work_root>/runs`) when persisting trajectories, logs, or
checkpoints. Set `platform_name` in the request or active profile; `precision`
defaults to `"mixed"` in the request schema when omitted.

## Request Pattern

```python
import os
import requests

base_url = os.environ.get(
    "OPENMM_MIM_BASE_URL",
    f"http://localhost:{os.environ.get('MIM_API_PORT', '18007')}",
)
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
  nonperiodic inline PDB smoke tests. Use `"PME"` (or `"CutoffPeriodic"` /
  `"Ewald"`) only for prepared periodic PDB systems containing a valid `CRYST1`
  record.
- Use `platform_name: "CUDA"` for MACA/cu-bridge OpenMM images unless the
  deployment documents a different platform string.
- Use `precision: "mixed"` by default. Use `double` only when the workflow needs
  accuracy over speed and the hardware supports it.
- For long production runs, use the built-in async job API (`POST /biology/openmm/md/submit`,
  `GET /biology/openmm/md/jobs/{job_id}`, `POST /biology/openmm/md/jobs/{job_id}/cancel`,
  `GET /biology/openmm/md/jobs/{job_id}/artifacts/{name}`) rather than blocking
  `/biology/openmm/md/simulate`. Job records are held in-process (restarting
  the server clears job IDs, while persisted run files remain on disk under
  `MIM_OUTPUT_ROOT` keyed by `run_id`).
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

Preserve returned structures, checkpoints, and downloadable artifacts (filter
for `artifact.get("url")` because echoed `structure.name` metadata entries have
`url: null`):

```python
from pathlib import Path
import requests

if data.get("final_structure_pdb"):
    Path("openmm_final.pdb").write_text(data["final_structure_pdb"], encoding="utf-8")

if data.get("final_checkpoint"):
    # For checkpoint_format="chk", base64.b64decode(...) and write bytes to final.chk
    Path("final_state.xml").write_text(data["final_checkpoint"], encoding="utf-8")

for artifact in data.get("artifacts", []):
    if artifact.get("url"):
        r = requests.get(f"{base_url}{artifact['url']}", timeout=120)
        r.raise_for_status()
        Path(artifact["name"]).write_bytes(r.content)
```

For async jobs, poll `GET /biology/openmm/md/jobs/{job_id}` until `status` is
`completed`, `failed`, or `cancelled`, then read inline fields from `job["result"]`
and download files via `job["artifacts"][i]["url"]`.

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
- For long simulations, use the async job endpoints (`/submit`, `/jobs/{job_id}`,
  `/cancel`), periodic checkpoints (`checkpoint_interval`), and a mounted
  `MIM_OUTPUT_ROOT` directory rather than one blocking HTTP request.
