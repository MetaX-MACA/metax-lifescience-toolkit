# Small Molecule Drug Design

Skills for small-molecule drug design campaigns.

- **[`mmgbsa-binding-affinity/`](mmgbsa-binding-affinity/SKILL.md)** — relative
  protein-ligand binding free energy ranking with **MM/GBSA**: explicit-solvent
  MD on MetaX GPUs via the **OpenMM MIM**, GBn2 implicit-solvent rescoring, and
  replicate-pooled ranking (MD → rescoring → rank).
- **[`hit-screening-diffdock-mmgbsa/`](hit-screening-diffdock-mmgbsa/SKILL.md)** —
  small-library virtual screening: batch **DiffDock** docking for coarse
  ranking, then MD + **MM/GBSA** re-ranking of the top compounds via the
  mmgbsa-binding-affinity workflow, with label-based evaluation (dock →
  triage → MD/rescore → shortlist).

See each skill's `SKILL.md`, `README.md`, and `references/` for setup (incl.
local-MIM launch) and usage.
