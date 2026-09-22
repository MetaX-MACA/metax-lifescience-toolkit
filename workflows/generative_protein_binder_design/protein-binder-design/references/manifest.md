# Run Manifest & Directory Convention

A campaign writes one `manifest.json` (machine state) and one `candidates.csv`
(human/spreadsheet view) under a run directory. The manifest is the backbone for
ranking, resumability, validation, and the final report.

## Directory layout

```text
runs/<campaign>_<date>/
├── manifest.json          # campaign state (see schema below)
├── candidates.csv         # flat table, regenerated from the manifest
├── backbones/             # RFdiffusion output PDBs
├── sequences/             # ProteinMPNN mfasta files
└── complexes/             # Boltz2/OpenFold3 co-folded .cif files
```

## Schema (`manifest.json`)

```json
{
  "schema_version": "1.0",
  "campaign": "protein-binder-design",
  "created": "2026-06-12T18:00:00+00:00",
  "run_dir": "runs/<target>_<date>",
  "target": { "name": "<target>", "pdb_id": "<PDBID>", "chain": "<C>" },
  "mode": "hosted",
  "params": { "n_backbones": 100, "seqs_per_backbone": 8, "binder_len": "60-90" },
  "filters": {
    "iptm_min": 0.8,
    "binder_plddt_min": 80.0,
    "self_consistency_rmsd_max": 2.0,
    "ipae_max": 10.85
  },
  "stages": [ { "stage": "rfdiffusion", "ts": "...", "n": 100 } ],
  "candidates": [
    {
      "id": "bb003_seq02",
      "backbone_id": "bb003",
      "sequence": "....",
      "scores": {
        "proteinmpnn_nll": 1.02,
        "iptm": 0.84,
        "binder_plddt": 86.2,
        "self_consistency_rmsd": 1.4,
        "ipae": 8.3
      },
      "artifacts": { "backbone_pdb": "backbones/bb003.pdb", "complex_cif": "complexes/bb003_seq02.cif" },
      "passed_filter": true,
      "is_control": false,
      "control_type": null,
      "created": "..."
    }
  ]
}
```

**Filters** — `apply_filters()` evaluates each candidate against these thresholds; all that apply must pass. Set a filter to `null` to skip that check.

| Key | Score | Threshold direction | Source |
|---|---|---|---|
| `iptm_min` | `iptm` | `>=` | co-fold MIM (`confidence_score` / `iptm_score`) |
| `binder_plddt_min` | `binder_plddt` | `>=` (0–100 scale) | co-fold MIM (binder chain pLDDT) |
| `self_consistency_rmsd_max` | `self_consistency_rmsd` | `<=` (Å) | `scripts/metrics.py:ca_rmsd_from_pdb` |
| `ipae_max` | `ipae` | `<=` (Å) | `scripts/pae_utils.py:ipae_from_complex` from co-fold mmCIF (`_ma_qa_metric_local` block; needs Boltz2 `write_full_pae=True`) or a JSON/npy sidecar |

## Usage (`scripts/manifest.py`)

```python
import sys; sys.path.insert(0, "scripts")
from manifest import Manifest

m = Manifest.create(run_dir="runs/demo", target={"name": "X", "chain": "A"}, mode="hosted")
m.log_stage("rfdiffusion", n=100)
m.upsert_candidate("bb003_seq02", backbone_id="bb003", sequence="MKT...")
m.set_scores("bb003_seq02", iptm=0.84, binder_plddt=86.2, self_consistency_rmsd=1.4)
m.add_artifact("bb003_seq02", "complex_cif", "complexes/bb003_seq02.cif")
m.apply_filters()
top = m.rank(by="iptm", passed_only=True)
m.to_csv()

# resume a campaign later
m2 = Manifest.load("runs/demo")
```

## Resumability

Because state lives in `manifest.json`, an interrupted campaign resumes by
loading the manifest and skipping candidates that already have the needed
scores/artifacts. Long campaigns should checkpoint after each expensive stage
(`m.save()` is called automatically by the mutation helpers).
