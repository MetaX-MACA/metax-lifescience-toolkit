# Generative Protein Binder Design

Skill for de novo protein binder design. Each resolves a target +
hotspots, generates binders, then runs an **independent** structure-prediction co-fold
and ranks by interface metrics (ipTM / ipSAE / pLDDT / apo↔holo RMSD):

- **[`protein-binder-design/`](protein-binder-design/SKILL.md)** — **RFdiffusion +
  ProteinMPNN + Boltz2 / OpenFold3** MIM orchestration (backbones → sequences →
  co-fold → filter).

See each skill's `SKILL.md`, `README.md`, and `references/` for setup (incl. local-MIM
launch) and usage.
