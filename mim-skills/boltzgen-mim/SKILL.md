---
name: boltzgen-mim
description: >
  Use BoltzGen MIM for universal protein binder design. Invoke for BoltzGen, protein/peptide/nanobody/antibody binder design, design specification YAML, inverse folding, design filtering, inline CIF/PDB transfer across machines, existing MIM API calls, or local Docker deployment.
license: Apache-2.0 OR CC-BY-4.0
allowed-tools: Bash, Read, Write, AskUserQuestion
---

# BoltzGen MIM

Design protein binders (proteins, peptides, nanobodies, antibodies, or
small-molecule binders) against a user-specified target. Use this `SKILL.md`
for first-pass existing/local MIM usage; load supplemental files only when needed:

- `references/api.md`: exact endpoints, request/response schemas, Docker flags.
- `references/science.md`: purpose, protocols, strengths, limitations, handoffs.
- `references/parameters.md`: protocol selection, sampling, filtering tuning.
- `references/validation.md`: design spec checks, output artifacts, metric sanity.
- `references/examples.md`: compact existing/local payload patterns.

## Choose Mode

Ask only when context is unclear:

> Existing MIM API or local Docker MIM?

- Existing MIM API: call the user-provided base URL.
- Local Docker MIM: start a local container, then call
  `http://localhost:${MIM_API_PORT:-18008}/biology/mit/boltzgen/predict`.


## Local Docker

For local setup answers, copy the preflight below before `docker run`,
readiness, and the local request. Do not invent image names, host model
paths, or ports; use environment variables.

```bash
set -a
[ -f .env ] && . ./.env
set +a

: "${MIM_IMAGE:?Set MIM_IMAGE to the BoltzGen MIM image}"
: "${MIM_MODEL_HOST_ROOT:?Set MIM_MODEL_HOST_ROOT to the mounted model directory}"
export MIM_API_PORT="${MIM_API_PORT:-18008}"
export CONTAINER_MODEL_ROOT="${CONTAINER_MODEL_ROOT:-/models}"

docker run -it --rm --name "${MIM_CONTAINER_NAME:-boltzgen-mim}" \
  --shm-size "${MIM_SHM_SIZE:-8g}" \
  --device "${MIM_ACCELERATOR_DEVICE:-/dev/mxcd}" \
  --device "${MIM_RENDER_DEVICE:-/dev/dri}" \
  --group-add "${MIM_DEVICE_GROUP:-video}" \
  -p "${MIM_API_PORT}:8000" \
  -v "${MIM_MODEL_HOST_ROOT}:${CONTAINER_MODEL_ROOT}:ro" \
  -e MIM_MODEL_ROOT="${CONTAINER_MODEL_ROOT}" \
  "${MIM_IMAGE}" \
  python -m mim_service.boltzgen.runtime_cli serve
```

Readiness:

```bash
until curl -sf "http://localhost:${MIM_API_PORT:-18008}/v1/health/ready"; do sleep 5; done
```

Model files are not baked into the image. Mount a host model root containing
the BoltzGen cache under `/models`; use the API `cache` field only when a
request must point to an existing writable cache path inside the container.
`MIM_PORT` is the fixed container API port `8000`; do not ask users to set it
as a host port.

## Choose A Protocol

Pick the protocol that matches the design-target pair. The protocol controls
default settings and which pipeline steps run.

| Protocol | Use when |
|----------|----------|
| `protein-anything` | Design proteins to bind proteins or peptides (default). |
| `peptide-anything` | Design (cyclic) peptides against a protein target. |
| `protein-small_molecule` | Design proteins to bind a small molecule. |
| `antibody-anything` | Design antibody CDRs. |
| `nanobody-anything` | Design nanobody CDRs. |

## Write A Design Specification

BoltzGen is driven by a YAML design specification that lists the entities
(targets, designed chains, ligands) and any constraints. File references in
the YAML are relative to the YAML's own directory **on the MIM's filesystem**.

When the caller and the MIM live on different machines, target structure
files must travel over HTTP — see
[Cross-Machine: Embed File Content Inline](#cross-machine-embed-file-content-inline)
below for the two supported shipping forms.

A small `protein-anything` example (designs an 80–140 residue binder against
chain A of a target CIF):

```yaml
entities:
  - protein:
      id: B
      sequence: 80..140   # random length sampled in [80, 140]

  - file:
      path: 6m1u.cif
      include:
        - chain:
            id: A
      binding_types:
        - chain:
            id: A
            binding: 5..7,13
```

A small `peptide-anything` example (designs a 17-residue peptide against a
target):

```yaml
entities:
  - protein:
      id: H
      sequence: 17

  - file:
      path: target.cif
      include:
        - chain:
            id: A
```

A `protein-small_molecule` example (designs a binder around a CCD ligand):

```yaml
entities:
  - protein:
      id: B
      sequence: 100..160

  - ligand:
      id: L
      ccd: HEM

  - file:
      path: scaffold.cif
      include:
        - chain:
            id: A
```

An `antibody-anything` example (designs the CDRs of a Fab-style antibody
against a target antigen). The heavy (H) and light (L) chains are loaded
from a CIF/PDB file and only the CDR residues are marked for design; the
framework stays fixed. The antigen target is extracted from a separate
file:

```yaml
entities:
  # Target antigen (kept fixed)
  - file:
      path: antigen.cif
      include:
        - chain:
            id: A

  # Antibody — heavy + light chains loaded from a file
  - file:
      path: antibody.pdb
      include:
        - chain: {id: H}    # heavy chain
        - chain: {id: L}    # light chain
      # Mark the CDR residues for design (framework stays fixed).
      # All residue indices are 1-based and use canonical mmCIF label_asym_id.
      design:
        - chain: {id: H, res_index: 31..35}    # CDR-H1
        - chain: {id: H, res_index: 50..65}    # CDR-H2
        - chain: {id: H, res_index: 95..102}   # CDR-H3
        - chain: {id: L, res_index: 24..34}    # CDR-L1
        - chain: {id: L, res_index: 50..56}    # CDR-L2
        - chain: {id: L, res_index: 89..97}    # CDR-L3
      binding_types:
        - chain: {id: A, binding: 50..80}      # epitope on the antigen
```

A `nanobody-anything` example (single-domain VHH; only the three CDRs are
designed). The heavy-chain-only scaffold is loaded once and the CDR
residue ranges are marked for design:

```yaml
entities:
  # Target antigen (kept fixed)
  - file:
      path: antigen.cif
      include:
        - chain: {id: A}

  # Nanobody — single VHH domain loaded from a file
  - file:
      path: nanobody.pdb
      include:
        - chain: {id: H}
      design:
        - chain: {id: H, res_index: 26..32}    # CDR1
        - chain: {id: H, res_index: 52..57}    # CDR2
        - chain: {id: H, res_index: 96..111}   # CDR3
      binding_types:
        - chain: {id: A, binding: 40..60}
```

A protein redesign example (optimizes a contiguous region of an existing
protein while keeping the rest fixed) uses the `protein-anything` protocol.
Use the `design` field on the
`file:` entity to mark which residues are redesigned:

```yaml
entities:
  - file:
      path: scaffold.pdb
      include:
        - chain: {id: A, res_index: 1..150}    # scaffold to redesign within
      design:
        - chain: {id: A, res_index: 60..90}    # only this region is redesigned
      # Optional secondary-structure hints for the redesigned region
      secondary_structure:
        - chain: {id: A, helix: 60..75, loop: 76..80, helix: 81..90}
```

Validate the spec before a full run with the `check` command — it writes a
single mmCIF that highlights the binding site in a different color when
visualized (PyMOL, ChimeraX, https://molstar.org/viewer/).

### Cross-Machine: Embed File Content Inline

The MIM service and the caller often live in different runtimes, such as an
existing remote API or a local Docker container on a separate host. Target CIF/PDB files
cannot simply sit on a shared filesystem; the MIM must receive their
contents over HTTP. Two equivalent forms are supported.

**Form 1 — inline `content:` in the `file:` entity.** The YAML carries the
file body as a string alongside (or instead of) `path:`:

```yaml
entities:
  - protein:
      id: B
      sequence: 80..140

  - file:
      path: 6m1u.cif
      content: |
        data_6m1u
        _entity.id A
        ATOM      1  N   ALA A   1 ...
        ...
      format: cif
      include:
        - chain: {id: A}
      binding_types:
        - chain: {id: A, binding: 5..7,13}
```

When `content:` is set, the MIM uses it directly and ignores `path:`. `format:`
is required when `content:` is set; both `"cif"` and `"pdb"` are accepted
(the README says either works).

**Form 2 — top-level `attachments` map.** Keep the YAML's `path:` unchanged
and pass the file contents as a request-level map:

```python
import requests, os
from pathlib import Path

payload = {
    "design_spec": Path("design.yaml").read_text(),
    "attachments": {
        "6m1u.cif": Path("6m1u.cif").read_text(),
    },
    "protocol": "protein-anything",
    # ...
}
```

The MIM resolves `path:` references in this order: the entity's own
`content:` (Form 1), then the request-level `attachments` map (Form 2),
then the MIM's own filesystem. Same-host local callers can keep using
`path:` alone and rely on the filesystem fallback.

A 6-line helper that walks the YAML and injects `content:` for every
`file:` entity with a `path:` is shown in `references/examples.md`.

## Request Pattern

The MIM accepts a design specification, a protocol, and the standard
sampling/filtering knobs. Submit a job, then read the inline response —
designed CIFs come back as strings, not as paths on a shared filesystem.

```python
import os
import requests
from pathlib import Path

base_url = os.environ.get("BOLTZGEN_MIM_BASE_URL", "http://localhost:18008")
url = f"{base_url}/biology/mit/boltzgen/predict"
# Inline CIF content for cross-machine transfer (Form 2)
attachments = {
    "6m1u.cif": Path("6m1u.cif").read_text(),
}

with open("design.yaml", "r", encoding="utf-8") as fh:
    spec_yaml = fh.read()

payload = {
    "design_spec": spec_yaml,
    "attachments": attachments,
    "protocol": "protein-anything",
    "num_designs": 50,        # explicit small smoke override; native default: 10_000
    "budget": 5,              # final diversity-optimized designs
    "output_dir": "workbench/test_run",   # optional logical run name; MIM generates a UUID if absent
    "recycling_steps": 3,
    "diffusion_batch_size": 1,
    "step_scale": 1.0,
    "include_intermediate_archive": False,  # set True to receive a tar.gz of all intermediates
}
response = requests.post(url, json=payload, timeout=3600)
response.raise_for_status()
result = response.json()
```

Payload essentials:

- `design_spec`: YAML string describing entities and constraints (see above).
- `attachments`: optional `dict[str, str]` mapping filenames referenced by
  `path:` in the YAML to their inline file contents. Use this when the
  caller and MIM live on different machines; same-host local callers can
  omit it and rely on the MIM's filesystem.
- `protocol`: one of the protocol strings in the table above.
- `num_designs`: number of intermediate candidates; a small value (e.g. `50`)
  is enough for a smoke test, production runs want `10_000`–`60_000`.
- `budget`: size of the final diversity-optimized output set.
- `output_dir`: optional logical run name. The MIM generates a unique ID
  if you don't supply one and returns it in `result["output_dir"]`. Not
  a filesystem path on the caller.
- `steps`: omit it for the complete native pipeline. The API rejects partial
  selections that cannot produce ranked designs and the required metrics CSV.
- `step_scale`, `diffusion_batch_size`, `recycling_steps`: diffusion controls.
- `include_intermediate_archive`: optional `bool`, default `false`. When
  `true`, the response includes `intermediate_archive_b64` — a base64
  tar.gz of the full intermediate design tree (can be 100–600 MB for
  production runs).
- `cache`: optional directory override for downloaded model weights.

## Save And Report Output

The MIM returns designed structures as inline strings — no shared filesystem
required. Every final design, the metrics CSV, and the results PDF come back
in the JSON body. Save each one to disk with the same `Path(...).write_text(...)`
idiom used by every other mim-skill.

```python
import base64
import json
import tarfile
from pathlib import Path

result = response.json()
print(json.dumps(result.get("summary", {}), indent=2))

# Top-N quality designs (inline strings)
for rank, design in enumerate(result.get("intermediate_ranked", []), start=1):
    path = Path(f"intermediate_design_{rank:03d}.{design['format']}")
    path.write_text(design["structure"])
    print(f"intermediate {rank}: {path}")

# Final diversity-optimized set (inline strings)
for rank, design in enumerate(result.get("final_designs", []), start=1):
    path = Path(f"final_design_{rank:03d}.{design['format']}")
    path.write_text(design["structure"])
    print(f"final {rank}: {path}")

# Per-design metrics CSV (inline string)
metrics_path = Path("all_designs_metrics.csv")
metrics_path.write_text(result["metrics_csv"])
print(f"metrics csv: {metrics_path}")

# Results overview PDF (base64)
if result.get("results_pdf_b64"):
    pdf_path = Path("results_overview.pdf")
    pdf_path.write_bytes(base64.b64decode(result["results_pdf_b64"]))
    print(f"results pdf: {pdf_path}")

# Full intermediate archive (base64, only if requested)
if result.get("intermediate_archive_b64"):
    archive_bytes = base64.b64decode(result["intermediate_archive_b64"])
    Path("intermediates.tar.gz").write_bytes(archive_bytes)
    with tarfile.open("intermediates.tar.gz") as tar:
        tar.extractall("intermediates/")
    print("intermediate archive extracted to intermediates/")
```

Each `design` dict carries `{name, structure, format}`. `structure` is the
CIF (or PDB) text and `format` is `"cif"` or `"pdb"`. The size of the
inline `final_designs` list is bounded by `budget` (typically 10–60
entries); only the opt-in `intermediate_archive_b64` carries the full
production-scale output.

Visualize the `.cif` files in PyMOL, ChimeraX, or UCSF Chimera. For metric
sanity checks (RMSD, composition filters, affinity), read
`references/validation.md`.

## Adjust Filter Parameters

Filtering is the knob you will want to turn most often. Without `reuse`,
each filter adjustment requires a fresh end-to-end request — the MIM does
not cache intermediates between calls. For tight iteration loops, keep
`num_designs` small and use a single small-budget request as you sweep
filter thresholds; for production runs, scale up `num_designs` to
`10_000`–`60_000` once the filter settings have converged.

```python
import requests

payload = {
    "design_spec": spec_yaml,
    "attachments": attachments,
    "protocol": "protein-anything",
    "num_designs": 200,           # small while iterating on filters
    "budget": 30,
    "alpha": 0.05,
    "refolding_rmsd_threshold": 3.0,
    "filter_biased": False,
    "additional_filters": ["ALA_fraction<0.3", "filter_rmsd_design<2.5"],
    "metrics_override": {"plip_hbonds_refolded": 4},
    "include_intermediate_archive": False,
}
response = requests.post(url, json=payload, timeout=3600)
response.raise_for_status()
```

## Limits And Troubleshooting

- `num_designs` should be at least `50` for a meaningful smoke test; for
  production runs plan for `10_000`–`60_000`; runtime depends on model size,
  requested protocol, sampling settings, and available accelerator capacity.
- Missing or unreadable mounted model files usually surface as readiness
  failures or 5xx errors. Check the `/v1/health/ready` response before posting.
- **No resume across requests**: the MIM does not cache intermediate
  designs between calls. An interrupted request must be restarted from
  scratch. Save the response JSON (and saved `.cif` files) as soon as a
  run finishes.
- **Payload size**: `final_designs` is bounded by `budget` (typically
  10–60 CIFs, ~1–10 MB total). The full `intermediate_archive_b64` is
  opt-in because it can be 100–600 MB for production runs — only request
  it when you need every intermediate CIF.
- **Cross-machine transfer**: if the MIM returns `422` with a missing-file
  error, the YAML referenced a `path:` that was not found in `attachments`
  nor on the MIM's filesystem. Either add the file to `attachments` (Form
  2) or inject `content:` into the `file:` entity (Form 1).
- `422`: malformed design spec, invalid protocol name, or invalid residue
  indices. All residue indices in the YAML are **1-based** and use the
  canonical mmCIF `label_asym_id`, not the author `auth_asym_id`.
- Local endpoint: wait on `/v1/health/ready` before posting.
- Local startup: use the mounted model root, `--device=/dev/mxcd`,
  `--device=/dev/dri`, `--group-add video`, and a container API port mapped
  from `${MIM_API_PORT:-18008}` to `8000`.
