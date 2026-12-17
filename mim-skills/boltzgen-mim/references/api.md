# BoltzGen MIM — Full API Reference

## Endpoints

| Mode | Prediction | Health check |
|------|-----------|--------------|
| Existing MIM API | `POST <BOLTZGEN_MIM_BASE_URL>/biology/mit/boltzgen/predict` | deployment-specific |
| Local Docker MIM | `POST http://localhost:${MIM_API_PORT:-18008}/biology/mit/boltzgen/predict` | `GET http://localhost:${MIM_API_PORT:-18008}/v1/health/ready` |

---


Use JSON:

```http
Content-Type: application/json
```

---

## Request body schema

### Top-level fields

| Field | Type | Required | Default | Description |
|---|---|---|---|---|
| `design_spec` | string | yes | — | YAML design specification (entities + constraints). |
| `attachments` | dict[str, str] | no | `{}` | Map of `filename → file content` for any files referenced by `path:` in the design spec. Use this to ship target CIF/PDB bodies over HTTP when caller and MIM live on different machines. |
| `protocol` | string | no | `protein-anything` | One of the protocols in `parameters.md`. |
| `output_dir` | string | no | MIM-generated UUID | Optional 1–128 character logical run name. The MIM generates a unique ID when absent. |
| `num_designs` | int | no | 10000 | Intermediate candidates (1–60,000). Use a smaller explicit value only for smoke tests. |
| `budget` | int | no | 30 | Final diversity-optimized designs, 0–1,000 (also bounds `final_designs`). |
| `steps` | list[string] | no | all | Optional execution selection. When supplied it must contain every protocol stage needed to produce the complete response; partial-pipeline requests return 422. |
| `recycling_steps` | int | no | 3 | Model recycles (0–20). |
| `diffusion_batch_size` | int | no | auto | Native value: `1` when `num_designs < 100`, otherwise `10`; explicit range 1–10,000. |
| `step_scale` | float | no | schedule | Positive fixed sampling step scale. |
| `noise_scale` | float | no | schedule | Positive fixed sampling noise scale. |
| `alpha` | float | no | native | Quality vs diversity trade-off: `0.001` normally and `0.01` for `peptide-anything` (0.0=quality, 1.0=diversity). |
| `filter_biased` | bool | no | true | Reject amino-acid composition outliers. |
| `refolding_rmsd_threshold` | float | no | — | Positive RMSD cut used by filters (lower is stricter). |
| `additional_filters` | list[string] | no | [] | Hard filters as `feature>threshold` or `feature<threshold`. |
| `metrics_override` | dict | no | {} | Per-metric ranking weights as `metric_name=weight`. |
| `size_buckets` | list[string] | no | [] | Length caps in exact `min-max:count` form. |
| `include_intermediate_archive` | bool | no | false | Whether to include `intermediate_archive_b64` (a tar.gz of all intermediate designs, can be 100–600 MB) in the response. |
| `cache` | string | no | mounted cache | Existing cache directory inside the MIM container. Usually leave unset and rely on mounted model files under `/models`. |

Unknown top-level fields are rejected with HTTP 422. Attachment names and
`output_dir` must be safe relative logical paths; absolute paths, `..`, `.`,
and file/directory-overlapping attachment names are rejected.

---

## YAML design specification

The `design_spec` is a YAML document with two top-level keys: `entities` and
(optional) `constraints`. All residue indices are **1-based** and use the
canonical mmCIF `label_asym_id`, not the author `auth_asym_id`.

### Entity types

**`protein` — a designed or scaffold chain:**

```yaml
- protein:
    id: B
    sequence: 80..140    # random length in [80, 140]
```

`sequence` accepts a literal sequence, a single length (`17`), or a length
range (`80..140`). Insert fixed residues by interspersing literal one-letter
codes:

```yaml
sequence: 3..5C6C3   # 3–5 designed residues, then Cys, then 6 designed, then Cys, then 3 designed
```

**`file` — extract a target from a CIF/PDB file:**

```yaml
- file:
    path: 6m1u.cif            # resolved via attachments, content, or MIM filesystem (see below)
    content: |                 # optional inline file body (cross-machine transfer)
      data_6m1u
      _entity.id A
      ATOM      1  N   ALA A   1 ...
      ...
    format: cif                # required when content is set; 'cif' or 'pdb'
    include:
      - chain:
          id: A
          res_index: 2..50,55..
    binding_types:
      - chain: {id: A, binding: 5..7,13}
      - chain: {id: B, not_binding: all}
    structure_groups:
      - group: {visibility: 1, id: A, res_index: 10..13}
      - group: {visibility: 2, id: B}
      - group: {visibility: 0, id: A, res_index: 13}
    design:
      - chain: {id: A, res_index: 14..19}
    secondary_structure:
      - chain: {id: A, loop: 14, helix: 15..17, sheet: 19}
```

**File resolution order** (the MIM uses the first match):

1. `content:` field on the entity (if present) — uses it directly and ignores `path:`.
2. Request-level `attachments[path]` (if the filename matches) — uses the inline content.
3. An absolute container path in `path:` — only when that file was explicitly
   mounted into the MIM container.

The same inline-content pattern is used by `boltz2-mim` for
`polymers[].structural_templates[].structure`, and should be preferred
whenever caller-local structure files need to cross the API boundary.

**`ligand` — a small molecule by CCD or SMILES:**

```yaml
- ligand:
    id: L1
    ccd: ATP
# or
- ligand:
    id: L1
    smiles: CC(=O)OC1=CC=CC=C1C(=O)O
```

### Constraint types

**Bond constraint** — covalent connection between two atoms:

```yaml
- bond:
    atom1: [R, 4, SG]
    atom2: [Q, 1, CK]
```

---

## Response schema

All design output comes back **inline** as strings — no shared filesystem
required. This mirrors `boltz2-mim`'s `result["structures"][i]["structure"]`
shape and the other mim-skills' inline-content conventions.

```json
{
  "output_dir": "workbench/test_run",
  "summary": {
    "num_designs_generated": 50,
    "num_designs_passed_filter": 12,
    "protocol": "protein-anything"
  },
  "final_designs": [
    {
      "name": "design_001",
      "structure": "data_design_001\n_entity.id B\nATOM      1  N   ...",
      "format": "cif"
    }
  ],
  "intermediate_ranked": [
    {
      "name": "design_001",
      "structure": "data_design_001\n...",
      "format": "cif"
    }
  ],
  "metrics_csv": "design,rmsd,plip_hbonds\n1,1.8,4\n...",
  "results_pdf_b64": "JVBERi0xLjQKJ...",
  "intermediate_archive_b64": "H4sIAAAAAAAAA...",
  "metrics": {
    "elapsed_seconds": 184.2,
    "final_design_count": 30,
    "intermediate_design_count": 100,
    "filter_pass_rate": 0.12,
    "in_process": true
  }
}
```

- `summary`: protocol + counts of generated and filtered designs.
- `final_designs`: list of `{name, structure, format}` for the diversity-optimized set. Size is bounded by `budget` (typically 10–60).
- `intermediate_ranked`: list of `{name, structure, format}` for the top-N designs before diversity selection.
- `metrics_csv`: inline string of the per-design metrics CSV (write directly to `.csv`).
- `results_pdf_b64`: base64 of `results_overview.pdf`. Decode with `base64.b64decode(...)` and write `.pdf`.
- `intermediate_archive_b64`: only present when `include_intermediate_archive: true`. Base64 of a tar.gz of the full `intermediate_designs/` + `intermediate_designs_inverse_folded/` trees. Can be 100–600 MB; decode + untar.
- `output_dir`: echoes the logical run name sent in the request, or the MIM-generated UUID when the request did not supply one. Saved to disk for the caller's own bookkeeping; the MIM does not preserve it across requests.
- `metrics`: execution summary containing exactly `elapsed_seconds`,
  `final_design_count`, `intermediate_design_count`, `filter_pass_rate`, and
  `in_process`. Per-design scientific metrics remain in `metrics_csv`.

Every `structure` field is the raw CIF (or PDB) text — same format as the
corresponding `.cif` / `.pdb` file the README describes in its `Pipeline
output` section. Save it with `Path(f"{name}.{format}").write_text(structure)`.

---

## Pipeline steps

| Step | Purpose |
|------|---------|
| `design` | Generate `num_designs` backbone candidates with the diffusion model. |
| `inverse_folding` | Redesign sequences for each backbone. |
| `design_folding` | Re-fold each binder alone (skipped for peptide/nanobody). |
| `folding` | Re-fold binder+target with the folding model. |
| `affinity` | Predict binder/ligand affinity (only `protein-small_molecule`). |
| `analysis` | Compute per-design metrics (RMSD, contacts, hydrophobic patch, …). |
| `filtering` | Rank and select the final `budget` designs. |

Omit `steps` for the native complete pipeline. If it is supplied, include
`design`, `inverse_folding`, `folding`, `analysis`, and `filtering`; also
include `design_folding` for `protein-anything` and
`protein-small_molecule`, and `affinity` for `protein-small_molecule`.
This API deliberately does not expose incomplete execution because its
response contract always requires ranked designs and metrics CSV output.

---

## Example: full-featured request

```python
import requests
from pathlib import Path

with open("design.yaml", "r", encoding="utf-8") as fh:
    spec_yaml = fh.read()

# Inline any local CIFs the YAML references (cross-machine transfer)
attachments = {
    "6m1u.cif": Path("6m1u.cif").read_text(),
}

payload = {
    "design_spec": spec_yaml,
    "attachments": attachments,
    "protocol": "protein-anything",
    "output_dir": "workbench/6m1u_run",
    "num_designs": 10000,
    "budget": 60,
    "recycling_steps": 3,
    "diffusion_batch_size": 10,
    "step_scale": 1.8,
    "alpha": 0.05,
    "filter_biased": True,
    "refolding_rmsd_threshold": 3.0,
    "additional_filters": ["ALA_fraction<0.3", "filter_rmsd_design<2.5"],
    "metrics_override": {"plip_hbonds_refolded": 4},
    "include_intermediate_archive": False,
}
response = requests.post(url, json=payload, timeout=3600)
```
