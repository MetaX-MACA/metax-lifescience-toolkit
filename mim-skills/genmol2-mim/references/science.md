# GenMol V2 science notes

GenMol V2 generates molecules from SAFE or SMILES inputs and returns standard
SMILES with QED or LogP scores. It is a molecular design service, not a
structure predictor or experimental activity assay.

## Best-fit uses

- De novo molecule generation with a null or mask-only template.
- Scaffold decoration and masked SAFE template completion.
- Motif extension with masks around an encoded SAFE motif.
- Lead optimization by masking a fragment of an encoded hit molecule.
- Fragment completion from an isotope-numbered `[n*]` attachment point.
- One-step linker design between two attachment fragments.
- Early ideation where QED or LogP ranking helps triage candidates.

## V2 behavior

- Bracket-SAFE attachment points are exposed as isotope-numbered dummy atoms.
- Output decoding follows bracket SAFE to SAFE to SMILES.
- The checkpoint is `model_v2.ckpt`; its tokenizer includes bracket tokens.
- Native v2 sampling deprecates `step_size` and adds `gamma`, `min_add_len`,
  and optional preservation filtering.
- The MetaX service supports the standard null-template contract and optional
  explicit `task` extensions for bracket-SAFE workflows.

## Scientific limits

- QED and LogP are heuristic properties, not direct binding, activity,
  selectivity, toxicity, safety, or synthesizability measurements.
- Invalid, duplicate, or filtered molecules can reduce the returned count.
- `filter=true` cannot guarantee that every intended motif or both linker ends
  are chemically preserved.
- Plain SMILES and SAFE templates can enter different inferred workflows;
  record the exact input and task for reproducibility.
- SAFE conversion can fail for simple ring-only scaffolds; use the documented
  fallback and validate that the generated structures retain the intended core.
- Generated molecules require medicinal chemistry review, synthetic feasibility
  checks, liability screening, and downstream modeling before use.

Use a target-conditioned model for affinity or pose prediction when a protein
target is available. Use RDKit or an equivalent toolkit for parsing,
canonicalization, descriptors, substructure checks, and visualization.
