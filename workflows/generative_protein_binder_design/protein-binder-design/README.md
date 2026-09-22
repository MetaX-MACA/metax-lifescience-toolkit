# protein-binder-design (Agent Skill)

De novo protein binder design as an **Agent Skill**: an agent composes MIMs — **RFdiffusion → ProteinMPNN → Boltz2 / OpenFold3** — to diffuse binder
backbones, design sequences, co-fold each binder with the target, validate, and
rank, writing a reproducible run manifest.

## Layout

```
protein-binder-design/
├── SKILL.md                 # entry point (agent reads this first)
├── LICENSE                  # Apache-2.0 full text for source code
├── NOTICE                   # upstream and MetaX attribution
├── references/
│   ├── pipeline.md          # stage-by-stage orchestration + per-MIM request shapes
│   ├── validation.md        # controls, success-rate methodology, metric defs
│   ├── manifest.md          # run-manifest schema
│   └── local-mim-setup.md   # local MetaX Docker deployment
├── scripts/
│   ├── manifest.py          # campaign manifest (create/score/filter/rank/CSV)
│   ├── pdb_utils.py         # PDB parse, chain extract, residue remap
│   ├── metrics.py           # Kabsch CA-RMSD (self-consistency)
│   ├── pae_utils.py         # PAE parsing and inter-chain PAE
│   ├── controls.py          # scrambled negative controls
│   └── registry.py          # target-registry loader
├── assets/targets.json      # EXAMPLE target registry (verify before real use)
└── evals/
    ├── evals.json           # workflow assertion evals
    └── trigger_evals.json   # trigger and near-neighbor evals
```

## Prerequisites

- A Skill-aware agent (Claude Code / Cursor / Codex, etc.).
- Access to the MIMs you intend to use (RFdiffusion, ProteinMPNN, Boltz2
  and/or OpenFold3). For local deployment: Docker, a compatible MetaX
  driver/runtime, access to `/dev/mxcd` and `/dev/dri`, and membership in the
  `video` device group.
- Python ≥ 3.10 with `numpy` (`pip install numpy`). Scripts are otherwise stdlib.

## Configure

Pick hosted endpoints or local Docker once (see `SKILL.md` → Configuration).
For the default local ports:

```bash
export RFDIFFUSION_MIM_BASE_URL=http://localhost:18000
export PROTEINMPNN_MIM_BASE_URL=http://localhost:18001
export BOLTZ2_MIM_BASE_URL=http://localhost:18002
```

Inference paths are appended by the workflow and do not include `/v1`.

## Run (from an agent)

Open this folder in your agent and prompt, e.g.:

> Design 10 binders against `<your target>` (give a name, UniProt accession, or PDB +
> chain, and the epitope/hotspots); validate with Boltz2 and give me a ranked table.

The agent loads `SKILL.md`, follows `references/pipeline.md`, and writes results
under `runs/<target>_<date>/` (manifest + `candidates.csv` + a short report).

## License

Apache-2.0 (see `LICENSE`).
