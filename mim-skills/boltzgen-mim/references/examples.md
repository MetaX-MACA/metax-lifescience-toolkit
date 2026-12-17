# BoltzGen Examples

These examples are compact patterns to adapt inside answers. Use the exact
endpoint and request contract from `api.md`.

The caller and the MIM live on different machines; all file content travels
over HTTP as inline strings. Use `Path("file.cif").read_text()` to load
files on the caller and `Path(f"...{i}.{fmt}").write_text(structure)` to
save returned designs.

## Protein Binder Request

```python
import os
import requests
from pathlib import Path

base_url = os.environ.get("BOLTZGEN_MIM_BASE_URL", "http://localhost:18008")
url = f"{base_url}/biology/mit/boltzgen/predict"
with open("protein_binder.yaml", "r", encoding="utf-8") as fh:
    spec_yaml = fh.read()

# Inline any CIFs the YAML references via path:
attachments = {
    "6m1u.cif": Path("6m1u.cif").read_text(),
}

payload = {
    "design_spec": spec_yaml,
    "attachments": attachments,
    "protocol": "protein-anything",
    "output_dir": "workbench/protein_run",
    "num_designs": 50,        # bump to 10_000–60_000 for production
    "budget": 5,
    "include_intermediate_archive": False,
}
response = requests.post(url, json=payload, timeout=3600)
```

## Cyclic Peptide Binder

```python
with open("peptide.yaml", "r", encoding="utf-8") as fh:
    spec_yaml = fh.read()

payload = {
    "design_spec": spec_yaml,
    "attachments": {"target.cif": Path("target.cif").read_text()},
    "protocol": "peptide-anything",
    "output_dir": "workbench/peptide_run",
    "num_designs": 200,
    "budget": 20,
    "include_intermediate_archive": False,
}
```

## Protein Binder Against A Small Molecule

```python
with open("small_molecule_binder.yaml", "r", encoding="utf-8") as fh:
    spec_yaml = fh.read()

payload = {
    "design_spec": spec_yaml,
    "attachments": {"scaffold.cif": Path("scaffold.cif").read_text()},
    "protocol": "protein-small_molecule",
    "output_dir": "workbench/smallmol_run",
    "num_designs": 1000,
    "budget": 30,
    "include_intermediate_archive": False,
}
```

## Tighten Filters In A Fresh Request

Without `reuse`, each filter adjustment is a fresh end-to-end request —
the MIM does not cache intermediates between calls. Iterate with small
`num_designs` and tight filter thresholds, then scale up once the
filters have converged:

```python
payload = {
    "design_spec": spec_yaml,
    "attachments": attachments,
    "protocol": "protein-anything",
    "output_dir": "workbench/iter_filters",
    "num_designs": 200,           # small while iterating
    "budget": 30,
    "alpha": 0.05,
    "refolding_rmsd_threshold": 3.0,
    "filter_biased": False,
    "additional_filters": ["ALA_fraction<0.3", "filter_rmsd_design<2.5"],
    "metrics_override": {"plip_hbonds_refolded": 4},
    "include_intermediate_archive": False,
}
```

## Save Top Designs From The Response

Every design comes back as an inline string — write each one to disk. This is
the same `Path(...).write_text(...)` idiom used by the MIM skills that return
structure artifacts inline.

```python
import base64
import tarfile
from pathlib import Path

result = response.json()

# Final diversity-optimized set
for rank, design in enumerate(result.get("final_designs", []), start=1):
    path = Path(f"final_design_{rank:03d}.{design['format']}")
    path.write_text(design["structure"])
    print(f"rank {rank}: {path}")

# Per-design metrics
metrics_path = Path("all_designs_metrics.csv")
metrics_path.write_text(result["metrics_csv"])
print("metrics csv:", metrics_path)

# Results overview PDF (base64)
if result.get("results_pdf_b64"):
    pdf_path = Path("results_overview.pdf")
    pdf_path.write_bytes(base64.b64decode(result["results_pdf_b64"]))
    print("results pdf:", pdf_path)
```

## Cross-Machine Design Spec

Two equivalent ways to ship target CIF content over HTTP. Pick one per
request — the MIM resolves `path:` in this order: the entity's own
`content:`, then the request-level `attachments` map, then the MIM's own
filesystem.

**Form 1 — inline `content:` inside the YAML entity.** The YAML carries the
file body as a string:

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
        ATOM      1  N   ALA A   1   ...
        ...
      format: cif
      include:
        - chain: {id: A}
      binding_types:
        - chain: {id: A, binding: 5..7,13}
```

When `content:` is set, the MIM uses it directly and ignores `path:`.
`format:` is required when `content:` is set; both `"cif"` and `"pdb"` are
accepted (the README says either works).

**Form 2 — top-level `attachments` map.** Keep the YAML's `path:`
unchanged; pass the file bodies as a request-level map:

```python
attachments = {
    "6m1u.cif": Path("6m1u.cif").read_text(),
}
payload = {
    "design_spec": spec_yaml,    # YAML still has path: 6m1u.cif
    "attachments": attachments,
    ...
}
```

## Helper: Inline Local CIFs Into a Design Spec

If you have a design spec YAML on disk and want to ship it over HTTP without
hand-editing every `path:` reference, use this helper. It walks
`entities[*].file`, reads each `path:` from disk on the caller, and injects
`content:` + `format:` into the YAML. Same-host local callers don't need it.

```python
from pathlib import Path
import yaml

def inline_local_cifs(spec_yaml: str, yaml_dir: str | Path) -> str:
    spec = yaml.safe_load(spec_yaml)
    for entity in spec.get("entities", []):
        if "file" in entity and "path" in entity["file"]:
            file_path = Path(yaml_dir) / entity["file"]["path"]
            if file_path.exists():
                entity["file"]["content"] = file_path.read_text()
                entity["file"]["format"] = "cif" if file_path.suffix == ".cif" else "pdb"
    return yaml.safe_dump(spec, sort_keys=False)

# Usage
spec_text = Path("design.yaml").read_text()
spec_text = inline_local_cifs(spec_text, yaml_dir=".")

payload = {"design_spec": spec_text, ...}
```

## Full Intermediate Archive (Opt-In)

For production-scale runs where you need every intermediate CIF, request
the tar.gz archive explicitly. The archive is base64-encoded in the response
and can be 100–600 MB — only opt in when you actually need it.

```python
payload = {
    "design_spec": spec_yaml,
    "attachments": attachments,
    "protocol": "protein-anything",
    "output_dir": "workbench/full_archive_run",
    "num_designs": 10000,
    "budget": 60,
    "include_intermediate_archive": True,
}
response = requests.post(url, json=payload, timeout=7200)
result = response.json()
```

Decode and extract the archive on the caller:

```python
import base64
import tarfile
from pathlib import Path

if "intermediate_archive_b64" in result:
    archive_bytes = base64.b64decode(result["intermediate_archive_b64"])
    Path("intermediates.tar.gz").write_bytes(archive_bytes)
    with tarfile.open("intermediates.tar.gz") as tar:
        tar.extractall("intermediates/")
    print("extracted to intermediates/")
```
