---
name: diffsbdd-mim
description: Use the DiffSBDD MIM service on MetaX GPUs for pocket-conditioned 3D ligand generation, fragment inpainting, and QED/SA optimization. Invoke for API requests, input preparation, local container deployment, result validation, or parameter guidance.
license: Apache-2.0 OR CC-BY-4.0
allowed-tools: Bash, Read, Write, AskUserQuestion
---

# DiffSBDD MIM

Use the deployed DiffSBDD MIM API to generate, inpaint, or optimize 3D ligands in a protein pocket. The service runs resident in-process inference on a MetaX GPU and accepts PDB/SDF contents inline in JSON.

Read only the reference needed for the request:

- `references/api.md`: exact routes, request/response schema, deployment contract.
- `references/examples.md`: runnable local API and Docker examples.
- `references/parameters.md`: mode and parameter selection.
- `references/validation.md`: response, artifact, and scientific checks.
- `references/science.md`: appropriate uses and scientific limitations.

## Service contract

- Existing MIM API: set `DIFFSBDD_MIM_BASE_URL` and send prediction to
  `<DIFFSBDD_MIM_BASE_URL>/generate`.
- Local MIM: when that variable is unset, use
  `http://localhost:${MIM_API_PORT:-18009}`.
- Health: `/v1/health/live` and `/v1/health/ready`; model list: `/v1/models`; metrics: `/metrics`.
- The only supported checkpoint is `crossdocked_fullatom_cond`, backed by `/models/crossdocked_fullatom_cond.ckpt`.
- Mount weights read-only; do not download them during startup or bake them into the image.

## Modes

| Mode | Use when | Additional requirement |
|---|---|---|
| `generate` | De novo design: sample new 3D ligands inside a defined pocket | One valid pocket specification |
| `inpaint` | Scaffold elaboration or fragment linking around a fixed substructure | Inline `fix_atoms_sdf` and a reference-ligand pocket |
| `optimize` | Evolve a starting ligand toward QED or normalized SA desirability | `pocket.ref_ligand_sdf` is mandatory |

## Pocket rules

Set exactly one pocket field:

- `resi_list`: residue ids such as `A:7`; ATOM records are sufficient.
- `ref_ligand_chain_resi`: ligand id such as `A:330`; preserve that ligand's HETATM records in `pdbfile`.
- `ref_ligand_sdf`: inline reference-ligand SDF.

Never ATOM-filter a PDB used with `ref_ligand_chain_resi`. For `optimize`, always use `ref_ligand_sdf`.

## Request workflow

1. Require `/v1/health/ready` to return HTTP 200 and `status: ready`.
2. Read PDB/SDF inputs with `Path.read_text()` and build the request from `references/api.md`.
3. POST to `/generate` with a long inference timeout.
4. Call `raise_for_status()`, then require body `status == "success"`; business input or engine failures use HTTP 400 with `status: failed`.
5. Save `ligands` for generate/inpaint or `best_ligands` for optimize with `Path.write_text()`.
6. Apply `references/validation.md` before reporting success.

## Input and output invariants

- Send the complete PDB text. ATOM records are required; retain the selected ligand HETATM records when using `ref_ligand_chain_resi`.
- Inline SDF content with `Path.read_text()`; do not pass host file paths in JSON.
- Keep `sanitize: true` for normal candidate generation. `relax` is ligand-only and does not model receptor flexibility.
- Generate/inpaint results are in `ligands`; optimize results are ranked in `best_ligands`. Save each self-contained SDF record with `Path.write_text()`.
- Treat `n_valid` as the valid final population and `n_returned` as the number actually returned. For optimize, require descending `objective_score` and `n_returned == min(top_k, n_valid)`.
- QED and the service normalized SA desirability are both maximized. Neither is evidence of binding.

## Troubleshooting

- HTTP 400: valid JSON reached the engine but the pocket, reference ligand, SDF, or native operation is unusable.
- HTTP 422: the request violates schema, range, exact-one-pocket, checkpoint, or mode constraints.
- HTTP 503: inspect readiness, `load_error`, and `model_files.missing`.
- HTTP 500: report the returned error as an unexpected service failure.

Do not claim support for other CrossDocked or Binding MOAD checkpoints; this service intentionally targets only `crossdocked_fullatom_cond`.
