# CDK2 ranking benchmark (PLBenchmarks / Schrödinger JACS set)

Curated CDK2 set from the
[openforcefield/protein-ligand-benchmark](https://github.com/openforcefield/protein-ligand-benchmark)
repository (data license CC-BY-4.0), which repackages the CDK2 target of the
Schrödinger JACS FEP benchmark
([Wang et al., JACS 2015, 10.1021/ja512751q](https://doi.org/10.1021/ja512751q)).
The 10 ligands here are the subset retained in the current `main` branch of the
benchmark. Experimental affinities are CDK2 IC50 values measured in a single
assay series (Hardcastle et al.,
[J. Med. Chem. 2004, 10.1021/jm0311442](https://doi.org/10.1021/jm0311442)).

## What's in the folder

```
inputs/
  receptor_cdk2_chainA.pdb   # CDK2 chain (300 res, phospho-Thr160) from 1H1Q, 2.5 Å
  protein_1h1q.pdb           # full 1H1Q asymmetric unit (CDK2 chain A + cyclin A chain B)
  ligands.sdf                # all 10 ligands, one record each
  ligands/lig_*.sdf          # one SDF per ligand, coordinates in the receptor frame
  affinities.csv             # experimental IC50 (µM) and ΔG (kcal/mol, RT·ln(IC50), 298 K)
  ligands.yml, target.yml    # original PLBenchmarks metadata (incl. measurement errors)
```

Ligand names follow the benchmark: `lig_1h1q`, `lig_1h1r`, `lig_1oi9`,
`lig_1oiu`, `lig_1oiy` are named after the CDK2 complex PDB they were taken
from; `lig_17`, `lig_20`, `lig_21`, `lig_22`, `lig_26` refer to entry numbers
in Table 2 of the JACS paper.

## Experimental affinities

| Ligand | IC50 (µM) | ΔG_exp (kcal/mol) |
|---|---:|---:|
| lig_1oiy | 0.064 | -9.81 |
| lig_1oi9 | 0.069 | -9.77 |
| lig_1oiu | 0.21 | -9.11 |
| lig_20   | 0.40 | -8.73 |
| lig_26   | 0.65 | -8.44 |
| lig_1h1q | 0.97 | -8.20 |
| lig_22   | 1.7  | -7.87 |
| lig_21   | 1.8  | -7.84 |
| lig_1h1r | 2.3  | -7.69 |
| lig_17   | 6.8  | -7.05 |

~100× potency span (~2.8 kcal/mol), congeneric purine/oxazole series binding
the CDK2 ATP pocket — a standard MM/PB(GB)SA ranking validation set.

## Notes for use with this skill

- Ligand coordinates are already aligned to the receptor frame (verified: all
  centroids within 7.2–7.5 Å of the Leu83 hinge Cα), so the SDFs can go
  straight into `scripts/prepare_complex.py` without docking.
- Use `receptor_cdk2_chainA.pdb` as the receptor. The full `protein_1h1q.pdb`
  is kept for provenance; the cyclin A chain is not needed for ATP-pocket
  scoring and roughly doubles system size.
- Success criterion: Spearman rank correlation between the replicate-pooled
  MM/GBSA `ranking.csv` and the ΔG_exp order above. Note the top two ligands
  differ by only 0.04 kcal/mol experimentally — treat them as tied.
