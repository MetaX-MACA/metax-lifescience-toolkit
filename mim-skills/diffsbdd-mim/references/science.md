# DiffSBDD scientific scope

DiffSBDD is an equivariant diffusion model for structure-based drug design. Given a defined protein pocket, it samples 3D ligand atom types and coordinates. The deployed service uses the single `crossdocked_fullatom_cond` checkpoint: full-atom protein-pocket conditioning with ligand generation only. It does not expose other upstream datasets, C-alpha representations, or joint protein-ligand generation checkpoints.

## Best-fit uses

- De novo design of small-molecule candidates inside a known protein pocket.
- Pocket-conditioned exploration when the user knows binding-site residues but has no starting ligand.
- Sampling around a co-crystallized ligand-defined pocket.
- Scaffold elaboration and fragment linking while preserving a fixed substructure through inpainting.
- Evolutionary optimization of an SDF starting ligand for QED or normalized synthetic-accessibility desirability.
- Producing 3D SDF candidates for later visual inspection, docking, rescoring, medicinal-chemistry review, or experimental work.

Generate is appropriate for broad pocket-conditioned exploration. Inpaint is appropriate when some chemistry and coordinates must remain fixed. Optimize is appropriate when an existing ligand should seed a property-directed search. These modes answer different design questions and should not be treated as interchangeable.

## What the model does not establish

- It does not directly predict binding affinity, selectivity, potency, efficacy, ADMET, toxicity, or clinical suitability.
- A generated 3D structure is not automatically a validated binding pose.
- High QED or normalized SA desirability does not imply target binding or biological activity.
- Optimization can improve the requested scalar objective while degrading unmeasured properties.
- The checkpoint reflects its training distribution and may be unreliable for unusual elements, cofactors, covalent mechanisms, metal coordination, very large ligands, or pockets unlike its training data.
- A valid RDKit molecule can still contain strained geometry, receptor clashes, undesirable functional groups, or unrealistic chemistry.

## Output and chemistry limitations

`sanitize: true` filters molecules that RDKit cannot sanitize; it is a basic validity gate, not a full chemistry assessment. A low validity rate is meaningful and should be reported rather than hidden by returning only successful structures.

`all_frags: false` keeps the largest generated fragment. This is appropriate for ordinary single-component ligands but can discard intentionally disconnected components. `all_frags: true` preserves disconnected fragments and requires additional interpretation.

`relax: true` performs ligand-only force-field relaxation. It does not model receptor flexibility or a fully interacting protein-ligand complex. Always inspect relaxed output against the receptor because relaxation can move ligand atoms into clashes.

Inpainting preserves the supplied fixed substructure in the native sampling setup, but returned molecules should still be checked for substructure containment, expected atom growth, bonding, and 3D placement. Fragment linking success requires more than producing a connected sanitized molecule.

Optimization uses QED or normalized SA desirability as the selection score. Both are maximized by the service. The normalized SA value is not the raw 1-10 synthetic-accessibility score, and neither objective captures binding.

## Recommended downstream checks

1. Parse every returned SDF with RDKit and confirm the response counts are consistent.
2. View receptor and ligand together in PyMOL, ChimeraX, or an equivalent molecular viewer.
3. Inspect pocket placement, severe steric clashes, broken geometry, disconnected fragments, and implausible functional groups.
4. For inpaint, confirm the fixed substructure and requested growth are present.
5. For optimize, compare the starting and returned objective values and inspect whether diversity collapsed.
6. Apply an independent docking or pose-scoring method when binding geometry matters.
7. Evaluate physicochemical properties, structural alerts, synthetic feasibility, selectivity, and ADMET using appropriate tools.
8. Treat computational candidates as hypotheses requiring medicinal-chemistry review and experimental validation.

## Reporting

Report the deployed checkpoint, mode, pocket definition, major sampling parameters, requested and valid counts, returned count, objective when applicable, and any sanitization failures. Distinguish model output from downstream inference: a candidate may be generated successfully without being a predicted binder.
