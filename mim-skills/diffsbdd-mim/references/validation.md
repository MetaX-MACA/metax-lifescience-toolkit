# DiffSBDD MIM validation

Do not report success from an HTTP status alone. Validate the response contract, saved artifacts, mode-specific behavior, and scientific plausibility.

## Response checks

1. Require HTTP 200 and body `status == "success"` for inference success.
2. Confirm `mode` and `checkpoint` echo the request; checkpoint must be `crossdocked_fullatom_cond`.
3. Generate/inpaint must use a non-empty `ligands` list and an empty `best_ligands` list.
4. Optimize must use a non-empty `best_ligands` list and an empty `ligands` list.
5. Every ligand must contain `name`, non-empty `sdf`, `format: "sdf"`, and a parseable SDF record ending in `$$$$`.
6. Require `metrics.n_returned` to equal the returned result-list length.
7. Require `0 <= n_valid <= n_total` and `validity == n_valid / n_total` within normal floating-point tolerance.
8. Treat a low validity rate as a quality signal; do not hide it by reporting only successful molecules.

For generate/inpaint, `n_valid` normally equals `n_returned` because all valid results are returned. For optimize, `n_valid` describes the final valid population while `n_returned` is the ranked top-k subset.

## Artifact checks

Save every returned SDF with `Path.write_text()` and preserve the raw response JSON for reproducibility when appropriate. Re-open saved files with RDKit rather than trusting file extension or response status.

```python
from pathlib import Path
from rdkit import Chem

name = ligand["name"]
path = Path(f"{name}.sdf")
path.write_text(ligand["sdf"])
mol = Chem.SDMolSupplier(str(path), sanitize=True)[0]
if mol is None:
    raise ValueError(f"invalid returned SDF: {path}")
```

Confirm names do not overwrite earlier results when multiple requests are saved in one directory.

## Generate checks

- Confirm the requested pocket definition matches the intended site.
- For `resi_list`, verify every residue id exists in the PDB author numbering.
- For `ref_ligand_chain_resi`, verify the selected ligand HETATM remains in the submitted PDB.
- Check that `n_total` reflects `n_samples`, and that `n_returned` matches the ligand list.
- If `num_nodes_lig` was fixed, inspect returned atom counts; sanitization and fragment handling can affect final structures.

## Inpaint checks

- Confirm the request used `fix_atoms_sdf` and a reference-ligand pocket; `resi_list` alone is invalid.
- Use RDKit substructure matching or atom mapping to verify the fixed substructure remains in every output.
- Compare atom counts with the fixed structure and `add_n_nodes`; investigate unexpected loss or growth.
- Inspect whether linking bonds and local geometry are chemically plausible.
- Confirm the generated structure remains positioned in the intended pocket.

## Optimize checks

- Confirm `pocket.ref_ligand_sdf` was used as the starting molecule.
- Require every returned ligand to contain a numeric `objective_score`.
- Require `best_ligands` scores to be in descending order for both QED and normalized SA desirability.
- Require `metrics.best_objective_score == best_ligands[0].objective_score` within tolerance.
- Require `metrics.best_objective_name` to match the request.
- Require `metrics.n_returned == min(top_k, metrics.n_valid)`.
- Require `metrics.final_population_size == metrics.n_valid`.
- Compare against the starting-ligand score, but do not claim binding improvement from QED or SA improvement.
- Inspect chemical diversity; repeated or nearly identical top results may indicate population collapse.

## Scientific sanity checks

- View each ligand together with the receptor and inspect pocket placement and severe clashes.
- Check bond orders, valence, rings, charge states, fragments, and strained geometry.
- Treat QED, logP, validity, and normalized SA as screening indicators, not binding evidence.
- Ligand-only relaxation does not validate receptor compatibility.
- Use independent docking, rescoring, property evaluation, medicinal-chemistry review, and experimental validation as appropriate.

## Failure diagnosis

- HTTP 400: inspect reference-ligand availability, SDF parsing, fixed structure, residue ids, and the returned engine error.
- HTTP 422: inspect exact-one-pocket validation, required ATOM records, inpaint `fix_atoms_sdf`, inpaint reference pocket, optimize `ref_ligand_sdf`, checkpoint, ranges, divisibility, and `top_k <= population_size`.
- HTTP 500: report the returned error and service logs as an unexpected failure.
- HTTP 503: inspect `/v1/health/ready`, `load_error`, `model_files.missing`, GPU visibility, and the mounted checkpoint.
- Embedded-ligand failures often mean required HETATM records were removed.
- Residue-list failures often mean ids are absent from the PDB or use different author numbering.
- Empty output with sanitization enabled means generated molecules were rejected; it is not a successful scientific result.

## Run hygiene

Record the request, response, checkpoint id, mode, pocket definition, parameters, service/image version when available, and saved SDFs. Separate smoke-test settings from scientific sampling settings. Do not compare runs without noting changes in timesteps, sample count, population, sanitization, relaxation, or pocket definition.
