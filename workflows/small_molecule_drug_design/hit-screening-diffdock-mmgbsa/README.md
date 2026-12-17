# hit-screening-diffdock-mmgbsa (Agent Skill)

Small-library virtual screening as an **Agent Skill**: batch **DiffDock**
docking for coarse ranking, then MD + **MM/GBSA** re-ranking of the top
compounds on MetaX GPUs (via the `mmgbsa-binding-affinity` workflow), with
label-based evaluation to measure whether the MD stage actually improves on
docking confidence alone.

## Layout

```
hit-screening-diffdock-mmgbsa/
├── SKILL.md                    # entry point (agent reads this first)
├── references/
│   ├── pipeline.md             # stage-by-stage orchestration + handoff contracts
│   ├── evaluation.md           # metrics, pass bars, dataset provenance
│   └── analysis.md             # final analysis + validation protocol, report contents
├── scripts/
│   ├── build_library.py        # PLB actives + DUD-E decoys -> library.sdf + labels.csv
│   ├── batch_diffdock.py       # resumable batch docking -> poses.csv
│   └── evaluate_screen.py      # ROC-AUC / EF / BEDROC / Spearman (numpy only)
└── evals/                      # trigger + assertion evals
```

## Prerequisites

- A Skill-aware agent (Claude Code / Cursor / Codex, etc.).
- **DiffDock MIM** (hosted or local Docker with model files mounted; see
  `mim-skills/diffdock-mim`) and **OpenMM MIM** on MetaX GPUs (see
  `mim-skills/openmm-mim`).
- Python >= 3.10 with `numpy` and `requests`; `build_library.py` needs `rdkit`;
  the MD/rescoring stages need the `mmgbsa-binding-affinity` environment
  (openmm, openmmforcefields, openff-toolkit, MDAnalysis, pdbfixer).
- Network access to raw.githubusercontent.com and dude.docking.org for the
  dataset build (or pre-downloaded files).

## Configure

```bash
export DIFFDOCK_MIM_BASE_URL=http://localhost:18003   # DiffDock MIM
export MIM_BASE_URL=http://localhost:18007            # OpenMM MIM
```

Both routes are appended by the workflow and do not include `/v1`. Local
services use no auth by default.

## Run (from an agent)

Open this folder in your agent and prompt, e.g.:

> Screen the c-Met library against the PLB receptor: dock everything with
> DiffDock, take the top 10 by confidence, run MD + MM/GBSA with 3 replicates
> on the MetaX GPU, and evaluate the ranking against the labels.

The agent loads `SKILL.md`, follows `references/pipeline.md`, and writes
results under `runs/<target>_<date>/` (library + poses + per-compound
prep/MD/MM-GBSA outputs + `ranking.csv` + `evaluation.json` + report).

## License

Apache-2.0 (see `LICENSE`). Dataset licenses: PLBenchmarks CC-BY-4.0, DUD-E
free for research — cite both (see `references/evaluation.md`).
