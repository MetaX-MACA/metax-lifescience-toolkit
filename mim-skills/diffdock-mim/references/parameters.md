# DiffDock Parameter Guidance

## Core Fields

- `protein`: required receptor PDB content. Use non-empty ATOM records only.
- `ligand`: required ligand content. For SMILES, pass one SMILES string per request.
- `ligand_file_type`: required. Use `"txt"` for SMILES, `"sdf"` for SDF, or
  `"mol2"` for MOL2. Do not use `"smiles"`.
- `num_poses`: optional integer, up to `100`. Use `5-20` for quick exploration
  and more poses when screening a difficult target.
- `time_divisions`: optional integer, maximum `20`. Higher values are slower
  and more thorough.
- `steps`: optional integer from `13` to `18`, and must not exceed
  `time_divisions`. Higher values are slower and more thorough.
- `save_trajectory`: optional boolean. Keep `false` for normal pose generation;
  use `true` only when trajectory frames are needed.
- `skip_gen_conformer`: optional boolean. Use only with a suitable SDF/MOL2 3D
  conformer; do not enable it for SMILES.

## Ligand Format Choices

- Use SMILES plus `ligand_file_type="txt"` for simple single-ligand requests.
- Use SDF when the ligand has a known protonation state, stereochemistry, or 3D
  conformer that should be preserved.
- The current engine handles one ligand per request. For multiple ligands, send
  separate requests client-side and keep each request's returned poses and
  confidences together. Do not rely on multi-entry SDF batch processing.

## Practical Tuning

- Start with `num_poses=10`, `time_divisions=20`, and `steps=18`.
- Increase `num_poses` before changing diffusion controls if the issue is pose
  diversity.
- Keep `save_trajectory=false` unless the user explicitly asks for trajectory
  artifacts.
- For reproducible reporting, record all parameter values, receptor source,
  ligand source, MIM image/version, active profile, model artifact source, and
  elapsed time.
