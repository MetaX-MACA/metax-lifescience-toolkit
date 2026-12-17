# DiffSBDD parameter guidance

The deployed API intentionally exposes only `crossdocked_fullatom_cond`, a CrossDocked full-atom conditional checkpoint. Do not offer checkpoint selection or imply support for joint, C-alpha, or Binding MOAD variants.

## Mode selection

| Mode | Choose it for | Core inputs |
|---|---|---|
| `generate` | De novo 3D ligand sampling in a known pocket | PDB plus one pocket specification |
| `inpaint` | Scaffold elaboration or fragment linking while preserving a substructure | PDB, reference-ligand pocket, and `fix_atoms_sdf` |
| `optimize` | Evolutionary QED or normalized-SA improvement of a starting ligand | PDB and `pocket.ref_ligand_sdf` |

Use generate when there is no starting chemistry to preserve. Use inpaint when fixed atoms must survive. Use optimize when the starting ligand itself should seed every generation.

## Sampling controls

### `n_samples`

Default 20, range 1-1000. More samples improve candidate coverage but increase runtime approximately linearly. Values of 1-5 are useful smoke tests; 20 is a practical interactive default. Choose larger runs only when the user accepts the additional cost and plans to screen the output.

### `batch_size`

Leave null to process the request as one batch. Set it to reduce peak memory or tune throughput. It must divide `n_samples`. Fixed-size generation with `num_nodes_lig` is supported across multiple batches.

### `num_nodes_lig`

Leave null to sample ligand size from the model distribution. Set 1-256 to request the same atom count for each generated ligand. This is a structural constraint, not a molecular-weight guarantee, and sanitization may reduce the number of returned molecules.

### `timesteps`

Leave null for the mode default. Fewer denoising steps reduce runtime but can reduce structural quality or diversity. Generate/inpaint accept 1-500; optimize uses 100 when null. Do not present a low-step smoke test as a production-quality sampling result.

### `sanitize`

Keep true for normal use. Molecules that RDKit cannot sanitize are omitted, so `n_valid` and `n_returned` may be lower than the requested count. Setting false is for specialized inspection and does not make invalid chemistry acceptable.

### `relax`

Leave false unless ligand-only force-field relaxation is explicitly wanted. Relaxation does not include protein flexibility or full receptor interactions and can introduce receptor clashes; inspect relaxed ligands in the pocket.

### `all_frags`

Leave false for ordinary single-ligand candidates. The engine keeps the largest fragment when false and retains disconnected fragments when true. Enable it only when disconnected or multi-fragment output is intentional.

## Pocket specification

### `resi_list`

Use when the binding residues are known independently of a ligand. Every `chain:resi` id must exist in the PDB author numbering. ATOM records are sufficient. It is supported for generate but rejected for inpaint.

### `ref_ligand_chain_resi`

Use when a co-crystallized ligand is embedded in the PDB. Preserve the selected ligand HETATM records; ATOM-only filtering makes this pocket unusable. This is suitable for generate and can define the reference pocket for inpaint when the fixed substructure corresponds to that ligand.

### `ref_ligand_sdf`

Use when the reference ligand is stored separately. Send inline SDF text, not a host path. It is the clearest inpaint form and is mandatory for optimize because the same molecule defines the pocket and seeds the population.

Set exactly one pocket option. Supplying multiple options or an empty residue list is a schema error.

## Inpainting controls

### `fix_atoms_sdf`

Required. It contains the atoms that remain fixed during scaffold elaboration or fragment linking. Validate that the SDF has coordinates and uses atom types understood by the checkpoint.

### `add_n_nodes`

Null samples the final size conditionally. A value from 0-256 adds that many nodes beyond the fixed substructure. Larger values increase the difficulty of producing a connected, sanitizable molecule.

### `center`

`ligand` is the default and anchors sampling around the fixed structure. `pocket` centers on the protein pocket. Prefer `ligand` for scaffold elaboration; use `pocket` only when that spatial behavior is intended.

### `resamplings` and `jump_length`

`resamplings` defaults to 10 with range 1-100 and controls the native resampling schedule for generate and inpaint. `jump_length` defaults to 1 with range 1-100 but is exposed only by the native generate path; inpaint and optimize must leave it at 1. Increasing resampling work can raise runtime substantially, so change these settings only for targeted quality experiments.

## Optimization controls

### `objective`

- `qed`: RDKit drug-likeness score in 0-1, higher is better.
- `sa`: normalized synthetic-accessibility desirability in 0-1, higher is better.

The service SA value is transformed from the raw synthetic-accessibility score. Do not interpret it as the raw 1-10 scale and do not sort it ascending.

### `population_size`

Default 20, range 1-200. It controls the number of candidates diversified per generation. Larger populations broaden exploration and increase runtime and memory use.

### `evolution_steps`

Default 10, range 1-100. More generations deepen optimization but do not guarantee monotonic scientific improvement or binding. Runtime grows with both population size and evolution steps.

### `top_k`

Default 10, range 1-200, and no greater than population size. It defines the elite set used to seed subsequent generations and the maximum number of ranked `best_ligands` returned. The actual return count is `min(top_k, n_valid)`.

## Practical starting points

- Fast smoke test: small `n_samples` or population, 1 evolution step, and reduced timesteps; report it as a functionality check only.
- Routine generation: `n_samples: 20`, sampled size, sanitize true, relax false.
- Routine inpaint: ligand-centered, sanitize true, default resampling, and an explicit fixed-substructure check afterward.
- Routine optimize: population 20, 10 generations, top 10, and objective chosen explicitly. Compare the returned objective with the starting molecule but do not infer binding improvement.
