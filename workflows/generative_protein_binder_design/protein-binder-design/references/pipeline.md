# Binder Design Pipeline — Orchestration & Handoff Contracts

This is the detailed orchestration for the `protein-binder-design` workflow.
The agent reasons over these steps and delegates each MIM call to the atomic
skill. Deterministic glue (parsing, remapping, RMSD, manifest) uses the bundled
`scripts/`.

## 0. Setup

- Decide hosted endpoints vs local MetaX Docker MIMs **once** (ask the user)
  and reuse that mode for every MIM call.
- Configure one base URL per service. The default local values are
  `http://localhost:18000` (RFdiffusion), `http://localhost:18001`
  (ProteinMPNN), and `http://localhost:18002` (Boltz2).
- Prediction routes do not use `/v1`; only readiness and liveness routes do.
- Send JSON with `Content-Type: application/json`.
- Create a run directory and manifest:

```python
import sys; sys.path.insert(0, "scripts")
from manifest import Manifest
m = Manifest.create(
    run_dir="runs/<target>_<date>",
    target={"name": "<target>", "pdb_id": "<PDBID>", "chain": "<C>"},
    mode="hosted",
    params={"n_backbones": 100, "seqs_per_backbone": 8, "binder_len": "60-90"},
)
```

## 1. Target prep

- Obtain the target structure (experimental PDB, or predict with `openfold2-mim`
  / `openfold3-mim` / `boltz2-mim` if none exists).
- Identify epitope/hotspot residues (from literature, the registry, or the user)
  in **PDB author numbering**.
- Remap to 1-based sequence indices for tools that need them:

```python
from pdb_utils import remap_to_seq_index
target_pdb = open("<target>.pdb").read()
seq_idx = remap_to_seq_index(target_pdb, chain="<C>", author_resnums=[<epitope author resnums>])
```

- RFdiffusion `hotspot_res` instead uses chain+author strings, e.g.
  `["E453", "E455", "E456", "E486"]` (no remap needed there).
- Optional: if the user supplies a validated target A3M/MSA, attach its content
  directly to the co-folding target polymer. Do not assume an MSA service exists.

### Human-in-the-loop gate
Before generating backbones, confirm with the user: target chain, epitope/
hotspot set, binder length range, number of backbones, sequences per backbone.

## 2. Backbones — `rfdiffusion-mim`

Binder design mode: pass the target `input_pdb`, a contig combining the target
segment and a generated binder segment, and `hotspot_res`.

```python
# delegate the actual request to the rfdiffusion-mim skill
payload = {
    "input_pdb": target_pdb,
    "contigs": "E1-200/0 60-90",        # keep target E1-200, chain break, generate 60-90 aa binder
    "hotspot_res": ["E453", "E455", "E456", "E486", "E489", "E493", "E501"],
    "diffusion_steps": 50,              # Set diffusion_steps to 50 for better performance
}
# -> result["output_pdb"] is one backbone
```

Generate N backbones (loop with distinct seeds / repeated calls). Save each and
register it:

```python
m.upsert_candidate("bb003", backbone_id="bb003")
m.add_artifact("bb003", "backbone_pdb", "runs/.../backbones/bb003.pdb")
```

## 3. Sequences — `proteinmpnn-mim`

For each backbone, design k sequences. Redesign the **binder chain only**
(`input_pdb_chains=[binder_chain]`) so the target chain stays fixed. RFdiffusion
may renumber/rename chains, so re-read the backbone PDB to get the binder chain
ID and length first (`pdb_utils.py`). **Drop the native/WT row** from `mfasta`
and pair scores only with designed rows.

```python
payload = {
    "input_pdb": backbone_pdb,
    "input_pdb_chains": [binder_chain],   # redesign binder, keep target fixed
    "num_seq_per_target": 8,
    "sampling_temp": [0.1, 0.2],
    "use_soluble_model": True,            # for soluble binders
}
# parse result["mfasta"]: keep headers without 'native'/'wt'; zip with result["scores"]
m.upsert_candidate("bb003_seq02", backbone_id="bb003", sequence=designed_seq)
m.set_scores("bb003_seq02", proteinmpnn_nll=score)
```

## 4. Co-fold + score — `boltz2-mim` or `openfold3-mim`

Co-fold each designed binder **with the target** as a 2-chain complex. Use the
binder sequence + target sequence (and target MSA if built).

- `openfold3-mim` returns an explicit `iptm_score` (interface) and pLDDT.
- `boltz2-mim` returns `confidence_scores`; use it as the complex confidence.
  **For ipAE**, request the full PAE matrix: pass `write_full_pae=True` to the
  Boltz2 MIM so the mmCIF carries a `_ma_qa_metric_local.pae_matrix` block
  (otherwise ipAE cannot be computed from the structure alone).
- `openfold3-mim` currently exposes only aggregate scores (`complex_pde_score`
  is the closest single-number proxy); fall back to that when no full PAE is
  available, or skip the ipAE filter.

```python
# delegate to boltz2-mim / openfold3-mim
polymers = [
    {"id": "A", "molecule_type": "protein", "sequence": designed_seq},     # binder (single-seq MSA is standard for de novo)
    {"id": "B", "molecule_type": "protein", "sequence": target_seq},        # target (+ MSA)
]
m.set_scores("bb003_seq02", iptm=iptm, binder_plddt=plddt, boltz2_confidence=conf)
m.add_artifact("bb003_seq02", "complex_cif", "runs/.../complexes/bb003_seq02.cif")

# Optional: compute ipAE from the Boltz2 mmCIF (requires write_full_pae=True)
from pae_utils import ipae_from_complex
ipae = ipae_from_complex("runs/.../complexes/bb003_seq02.cif", binder_chain="A", target_chain="B")
m.set_scores("bb003_seq02", ipae=ipae)
```

### Cost funnel
Co-folding is the expensive stage. Co-fold a **capped shortlist** first (e.g.
best ProteinMPNN NLL per backbone), review, then expand. Reserve high
`diffusion_samples` / `recycling_steps` for the final survivors.

## 5. Self-consistency RMSD

Compare the RFdiffusion backbone to the predicted binder chain (from the
co-folded complex). Low RMSD = the sequence is predicted to fold back into the
designed backbone.

```python
from metrics import ca_rmsd_from_pdb
# extract the binder chain from the predicted complex, then:
rmsd = ca_rmsd_from_pdb(predicted_binder_pdb, backbone_pdb)
m.set_scores("bb003_seq02", self_consistency_rmsd=rmsd)
```

(Convert mmCIF→PDB or parse CA atoms from the binder chain; `pdb_utils` reads
PDB ATOM records.)

## 6. Filter + rank + report

```python
m.apply_filters()                       # uses manifest filters (ipTM/pLDDT/RMSD)
top = m.rank(by="iptm", descending=True, passed_only=True)[:20]
m.to_csv()                              # candidates.csv next to manifest.json
print(m.summary())                      # {n_candidates, n_passed, n_controls}
```

Produce a short report: target + epitope, params, success rate, the top
designs with their scores and artifact paths, and how they compare to controls
(`references/validation.md`).

## Branching summary

- **No target structure** → predict it first (`openfold2/3-mim` or `boltz2-mim`).
- **Target needs evolutionary context** → attach a user-provided, validated
  A3M/MSA to the target polymer before co-folding.
- **Interface metric** → prefer OpenFold3 `iptm_score`; Boltz2 `confidence_scores`
  is the fallback complex-confidence signal.
- **Binder MSA** → keep single-sequence for de novo binders (standard); do not
  fabricate a binder MSA.
