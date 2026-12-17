# OpenDDE Scientific Guidance

OpenDDE is an all-atom biomolecular structure predictor for assemblies that can
contain proteins, DNA, RNA, ligands, ions, modified residues, and supported
covalent bonds. The MIM API defaults to the ABAG checkpoint; keep that default
for antibody design candidate evaluation and antibody-antigen structure
prediction. Select the optional general checkpoint explicitly when it is
intended for ordinary non-antibody co-folding.

## Best-Fit Uses

- Single-chain and multichain protein structure prediction.
- Protein-protein and antibody-antigen assemblies.
- Protein-ligand and protein-ion co-folding.
- Protein-DNA and protein-RNA complexes.
- Assemblies with known modifications or explicit covalent links.
- Protein or RNA predictions with user-supplied, precomputed evolutionary
  alignments.

OpenDDE predicts structures; it does not return calibrated binding affinity.
Use an affinity-specific model when affinity is the actual requested output.

## Confidence Interpretation

- `plddt`: local structural confidence on a 0-100 scale; higher is generally
  better. The summary value is not a 0-1 fraction.
- `gpde`: global predicted distance error on a 0-32 angstrom scale; lower is
  generally better.
- `ptm`: predicted global topology confidence on a 0-1 scale; higher is
  generally better.
- `iptm`: predicted interface confidence on a 0-1 scale; most relevant for
  complexes.
- `ranking_score`: OpenDDE v1 ranking signal in the range -100 to 1; higher is
  better, and a clash applies a penalty of 100.
- clash fields: warnings about physically implausible contacts.

Confidence fields can vary by assembly. Do not interpret one score in
isolation, compare scores across unrelated systems as calibrated quantities, or
present a co-folded pose as experimentally verified. Inspect interfaces,
stereochemistry, missing atoms, covalent links, and clashes with appropriate
tools.

## Reproducibility

Record the image identifier, OpenDDE version, checkpoint alias, complete API
request, effective options, seeds, accelerator/runtime profile, and complete
response. For MSA-assisted runs, also retain the exact A3M files and compare
their reported SHA-256 digests and record counts. Multiple samples are
alternative structural hypotheses, not independent experimental replicates.
OpenDDE is a preview model, so results may change across releases even when an
input looks equivalent.

## Handoffs

- Use Boltz2 MIM when the task requires Boltz2 or ligand-affinity estimates.
- Use OpenFold3 MIM when the requested contract specifically targets
  OpenFold3.
- Use DiffDock MIM for docking against a supplied receptor structure.
- Use ProteinMPNN after a target backbone exists and sequence design is needed.
- Use RFDiffusion for de novo protein-backbone generation.

Do not silently substitute another model's request schema, response fields, or
confidence interpretation.

## Limits

- The MIM API can consume uploaded precomputed protein paired or
  unpaired A3M and RNA unpaired A3M. It does not generate alignments, search
  sequence databases, accept templates, or run template searches.
- An MSA can add useful evolutionary context, but benefit depends on query
  identity, alignment depth, diversity, coverage, pairing quality, and absence
  of contamination. A large or syntactically valid MSA is not automatically a
  good MSA.
- When no MSA is uploaded, OpenDDE runs without supplied evolutionary context;
  the service must not silently search for one. Systems that depend strongly on
  evolutionary or template context may perform worse than a fully preprocessed
  native workflow.
- Prediction quality depends on sequence, assembly, ligand, MSA, and other
  input quality as well as the model/checkpoint.
- Long or highly multimeric systems can exceed accelerator memory.
- Ligand representations and covalent atom references must match the chemical
  component interpretation used by the service.
- A successful API call proves service execution, not biological correctness.
