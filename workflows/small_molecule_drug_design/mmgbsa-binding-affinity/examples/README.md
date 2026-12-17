# Examples

## `cdk2-benchmark/` — CDK2 ranking validation set

Ten congeneric CDK2 inhibitors with experimental IC50 values from the
[openforcefield/protein-ligand-benchmark](https://github.com/openforcefield/protein-ligand-benchmark)
(the Schrödinger JACS set, Wang et al. 2015), packaged as ready-to-run inputs
for this workflow:

```
cdk2-benchmark/inputs/
  receptor_cdk2_chainA.pdb   # CDK2 chain from 1H1Q (phospho-Thr160)
  ligands/lig_*.sdf          # one SDF per ligand, coordinates in the receptor frame
  affinities.csv             # experimental IC50 (µM) and ΔG (kcal/mol)
```

Ligand coordinates are pre-aligned to the receptor frame, so the SDFs feed
straight into `scripts/prepare_complex.py` without docking. Intended use: run
the full pipeline (prep → 3 MD replicates per ligand → MM/GBSA rescoring →
`pool_replicates.py`), then score the pooled `ranking.csv` against the
experimental order in `affinities.csv` with a Spearman rank correlation.

Dataset details, affinity table, and interpretation notes:
[`cdk2-benchmark/README.md`](cdk2-benchmark/README.md).

For replicate methodology and the divergent-replicate cautionary case study
(previously hosted here as the `cdk2-htvs` example), see
[`../references/validation.md`](../references/validation.md).
