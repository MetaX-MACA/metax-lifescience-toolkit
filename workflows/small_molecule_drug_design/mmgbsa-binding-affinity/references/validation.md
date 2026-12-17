# MM/GBSA Validation — Interpretation, Replicates, Caveats

How to trust (or distrust) the numbers this workflow produces. The rescoring
is single-trajectory MM/GBSA with OpenMM GBn2: solvent is stripped, and each
frame's complex, receptor, and ligand energies are evaluated in GBn2 implicit
solvent (`NoCutoff`), giving `dG = E_complex - E_receptor - E_ligand`. The
entropy term (-TdS) is omitted — standard practice for **relative ranking**,
which is the only thing this workflow claims to deliver.

## Replicates are the uncertainty estimate

`mmgbsa_summary.json` reports `dG_sem_kcal_mol = std / sqrt(n_frames)`. That
SEM **assumes independent frames**; frames from one trajectory are correlated,
so it underestimates the true error (often 2-5x for typical HTVS-length MD).
Worse, a single trajectory can sit in one local minimum and look perfectly
converged while a second replicate of the same compound finds a different
basin.

The honest uncertainty for a compound is the **spread of replicate means**:

- Run >= 3 independent replicates per compound (distinct `random_seed`).
- Pooled dG = mean of replicate means; honest SEM = std(replicate means) /
  sqrt(n_replicates); spread = max - min of replicate means
  (`scripts/pool_replicates.py` computes all three).
- Rank by pooled dG. Hold back any compound whose spread is comparable to or
  larger than the differences being resolved (default flag: spread > 5
  kcal/mol).

### Cautionary case study (CDK2, from the upstream AtomisticSkills example)

Three CDK2 compounds, 3 replicates each, identical settings (31 frames per
replicate). Replicate means in kcal/mol:

| Compound | rep1 | rep2 | rep3 | Spread | Pooled dG | Honest SEM |
|---|---:|---:|---:|---:|---:|---:|
| CHEMBL1087650 | -43.65 | -44.46 | -43.58 | 0.88 | -43.90 | 0.23 |
| CHEMBL388978  | -45.90 | -44.42 | -47.38 | 2.96 | -45.90 | 0.70 |
| CHEMBL3943841 |  -2.26 |  -9.68 | -36.94 | 34.68 | -16.29 | 8.61 |

CHEMBL3943841/rep3 alone looks like a high-confidence strong binder
(-36.94, single-run SEM 0.54 — the tightest in the dataset). Rep1 of the same
compound gives -2.26. A 35 kcal/mol swing from re-running the MD with a
different seed. The single-run SEM cannot see this: within one trajectory the
ligand is stably trapped, but each replicate traps it in a **different**
minimum. Conclusions:

1. Never trust a single replicate.
2. Compare replicate means, not within-trajectory SEMs.
3. Discard (or extend/replicate) compounds whose spread exceeds the
   differences you are trying to resolve.
4. On divergent replicates, inspect the per-frame trace in
   `mmgbsa_frames.csv`: qualitatively different dG traces mean different bound
   conformations — a red flag for the MD, not just the rescoring.

## Tuning the solute dielectric

`--solute_dielectric` (OpenMM `soluteDielectric`) is a major ranking knob and
often the difference between sensible and nonsense results. The default 1.0
adds no implicit electronic polarization — physically pure, and it works well
for **nonpolar pockets**. For polar or charged pockets, raise it:

| Binding site character | Suggested `--solute_dielectric` |
|---|---|
| Mostly hydrophobic, few ionizable residues | 1.0 (default) |
| Mixed polar/nonpolar | 2.0 |
| Many charged residues (Asp/Glu/Lys/Arg clusters, salt bridges) | 4.0 |

Higher dielectrics damp electrostatics and usually improve ranking agreement
with experiment for charged systems, at the cost of sensitivity to directional
electrostatic interactions. If unsure, rescore a small subset with known
rank-order at 1.0 and 2.0 and keep the value that tracks better. The value is
recorded in `mmgbsa_summary.json` for provenance. Never mix dielectrics within
one ranking.

## Caveats (read before reporting numbers)

- **Relative ranking only.** Absolute dG from single-trajectory MM/GBSA
  without entropy is not a binding free energy; do not report it as a
  predicted affinity, and do not compare across chemically distinct scaffolds.
- **Single-trajectory approximation.** Receptor and ligand conformations come
  from the complex trajectory, neglecting the conformational reorganization
  energy between bound and free states. Standard for ranking.
- **Charged ligands are a known weakness.** Charge desolvation penalties are
  approximate; manageable at formal charge ±1, degrading noticeably at ±2 and
  beyond. Rank within charge states, never across them.
- **Electrostatic environment mismatch.** Explicit-solvent MD samples under
  PME at some ionic strength; rescoring re-evaluates under `NoCutoff` in
  continuum solvent with no explicit ions. A real systematic error, worst for
  highly charged systems or surface-exposed sites.
- **Force-field consistency.** MD and rescoring must use the same protein and
  ligand force fields and the same ligand charge method (default: Amber
  ff14SB-class protein XMLs via the MIM, OpenFF 2.2.0 + AM1-BCC at rescoring).
- **Use MM/GBSA as one signal among several**, alongside geometric stability
  (RMSD, contact persistence) from trajectory analysis — not as a standalone
  ranker.
- **When replicates diverge wildly or ranks flip between reasonable protocol
  variants**, you are out of the end-point regime; consider FEP/ABFE instead.

## References

- Genheden, S.; Ryde, U. The MM/PBSA and MM/GBSA Methods to Estimate
  Ligand-Binding Affinities. *Expert Opin. Drug Discov.* **2015**, *10*,
  449-461. doi:10.1517/17460441.2015.1032936
- Genheden, S.; Ryde, U. How to Obtain Statistically Converged MM/GBSA
  Results. *J. Comput. Chem.* **2010**, *31*, 837-846.
  doi:10.1002/jcc.21366 (block averaging; replicate-based error estimation)
- Onufriev, A.; Case, D. A. Generalized Born Implicit Solvent Models for
  Biomolecules. *Annu. Rev. Biophys.* **2019**, *48*, 275-296.
  doi:10.1146/annurev-biophys-052118-115325
- Wang, E.; et al. End-Point Binding Free Energy Calculation with MM/PBSA and
  MM/GBSA: Strategies and Applications in Drug Design. *Chem. Rev.* **2019**,
  *119*, 9478-9508. doi:10.1021/acs.chemrev.9b00055
- Roux, B.; Chipot, C. Guidelines for Computational Studies of Ligand Binding
  Using MM/PBSA and MM/GBSA Approximations Wisely. *J. Phys. Chem. B*
  **2024**, *128*, 12027-12029. doi:10.1021/acs.jpcb.4c06614 (end-point
  methods are not a substitute for rigorous FEP/ABFE)
