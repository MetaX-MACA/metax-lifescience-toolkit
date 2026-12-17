# BoltzGen Science Notes

BoltzGen designs universal protein binders — proteins, peptides, nanobodies,
antibodies, or small-molecule-targeting proteins — by combining a diffusion
backbone generator with inverse folding, structure validation, and
quality/diversity filtering. It is most useful when the user has a defined
target and wants candidate binder sequences and structures.

## Best-Fit Uses

- Design a protein binder against a target protein, with or without a
  specified binding site.
- Design a cyclic peptide against a protein target.
- Design antibody or nanobody CDRs against a protein antigen.
- Design a protein binder against a small molecule (SMILES or CCD).
- Redesign or optimize residues of an existing protein scaffold.
- Combine with `boltz2-mim` for orthogonal structure validation of designs.

## Scientific Limits

- BoltzGen is a generative design pipeline, not a wet-lab replacement.
  Designs are starting points that need experimental validation.
- The default run produces many candidates — quality varies; filter outputs
  carefully and visually inspect top designs.
- Inverse folding backbones are mapped to sequences, but downstream
  binding/solubility/expression behavior is not guaranteed.
- For very small proteins or peptides, the inverse folding step may not
  produce Cys unless explicitly allowed (default for peptides/nanobodies).
- Affinity prediction is supported only for `protein-small_molecule` designs
  and is a model estimate, not a measured IC50.

## Handoffs

- `boltz2-mim` can re-fold top designs to provide orthogonal confidence
  scores and confidence summaries before experimental follow-up. Designs
  come back inline as strings in `result["final_designs"][i]["structure"]`,
  so a downstream Boltz2 call can hand each one off directly as
  `polymers[].structural_templates[].structure` (see
  `mim-skills/boltz2-mim/references/api.md` lines 53-56) — no intermediate
  file write required. Same multi-step inline-string pattern as
  `meta-skills/msa-structure-prediction-pipeline/SKILL.md` lines 99-115.
- `genmol-mim` can propose candidate small molecules when the user has a
  protein target but no ligand idea (the inverse of the
  `protein-small_molecule` protocol).
- `proteinmpnn-mim` and `rfdiffusion-mim` are related design tools — use
  ProteinMPNN for sequence design given a fixed backbone, RFDiffusion for
  unconditional or motif-conditioned backbone generation without
  binder-specific filtering.