---
name: opendde-mim
description: >
  Use OpenDDE MIM for all-atom biomolecular structure prediction on proteins, DNA, RNA, ligands, ions, antibody-antigen complexes, and supported covalent assemblies, including user-uploaded precomputed protein or RNA MSAs. Invoke for the OpenDDE MIM API, local MetaX Docker deployment, external OpenDDE model mounts, confidence artifacts, MSA-assisted prediction, or the general and ABAG checkpoint variants. Do not trigger for generic upstream OpenDDE development or standalone MSA generation that does not involve MIM.
license: Apache-2.0 OR CC-BY-4.0
allowed-tools: Bash, Read, Write, AskUserQuestion
---

# OpenDDE MIM

Predict all-atom biomolecular structures with the OpenDDE MIM service. Treat
this skill as the target service contract. A missing deployment is a deployment
gap, not a reason to replace the API workflow with per-request `opendde pred`
subprocesses.

Use this file for the common workflow and load details only when needed:

- `references/api.md`: endpoints, complete request and response schemas, Docker contract, and errors.
- `references/examples.md`: compact protein, MSA upload, ligand, nucleic-acid, ABAG, and result-saving examples.
- `references/parameters.md`: entity fields, precomputed MSA uploads, inference options, defaults, and unsupported inputs.
- `references/science.md`: appropriate uses, confidence interpretation, and model handoffs.
- `references/validation.md`: API, artifact, deployment, and scientific checks.

## Choose Mode

Ask which mode the user wants when it is not clear:

> Existing MIM API or local Docker MIM?

- Existing MIM API: call the exact service address supplied by the user. It may
  be provided through `OPENDDE_MIM_BASE_URL`; ask for the address when neither is
  available.
- Local Docker MIM: start the container and call
  `http://localhost:${MIM_API_PORT:-18010}/biology/aureka/opendde/predict`.

## Local Docker

Keep model assets outside the image. The minimum model directory is:

```text
MIM_MODEL_HOST_ROOT/
├── checkpoint/
│   ├── opendde_abag.pt                  # required default checkpoint
│   └── opendde.pt                       # optional general variant
└── common/
    ├── components.cif
    └── components.cif.rdkit_mol.pkl
```

The service accepts uploaded precomputed A3M files but needs no
search or template databases. It must not download model assets at startup or
bake them into the image.

```bash
set -a
[ -f .env ] && . ./.env
set +a

: "${MIM_IMAGE:?Set MIM_IMAGE to the OpenDDE MIM image}"
: "${MIM_MODEL_HOST_ROOT:?Set MIM_MODEL_HOST_ROOT to the OpenDDE model directory}"
MIM_API_PORT="${MIM_API_PORT:-18010}"

docker run -d --rm --name opendde-mim \
  --device=/dev/mxcd \
  --device=/dev/dri \
  --group-add video \
  --shm-size=16g \
  -p "${MIM_API_PORT:-18010}:8000" \
  -v "${MIM_MODEL_HOST_ROOT}:/models:ro" \
  -e MIM_PORT=8000 \
  -e MIM_MODEL_ROOT=/models \
  -e OPENDDE_ROOT_DIR=/models \
  "${MIM_IMAGE}" \
  python -m mim_service.opendde.runtime_cli serve
```

The container API port is always `8000`; `MIM_API_PORT` controls only the host
mapping.

Wait for readiness before prediction:

```bash
ready_deadline=$((SECONDS + 300))
while ! curl -fsS --max-time 5 \
  "http://localhost:${MIM_API_PORT}/v1/health/ready" >/dev/null; do
  if (( SECONDS >= ready_deadline )); then
    echo "OpenDDE MIM did not become ready within 300 seconds" >&2
    docker logs opendde-mim >&2
    exit 1
  fi
  sleep 5
done
```

## Request Pattern

One HTTP request represents one OpenDDE job. Keep the upstream-style job
document under `job` and MIM-controlled inference settings under `options`:

```python
import json
import os
from pathlib import Path

import requests

base_url = os.environ.get("OPENDDE_MIM_BASE_URL")
if not base_url:
    port = os.environ.get("MIM_API_PORT", "18010")
    base_url = f"http://localhost:{port}"

headers = {"Content-Type": "application/json"}

payload = {
    "request_id": "protein-smoke-001",
    "job": {
        "name": "protein_smoke",
        "modelSeeds": [101],
        "sequences": [
            {
                "proteinChain": {
                    "sequence": "MKTVRQERLKSIVRGPKRAKELMSI",
                    "count": 1,
                    "id": ["A"],
                }
            }
        ],
    },
    "options": {
        "sample_count": 5,
    },
}

response = requests.post(
    f"{base_url.rstrip('/')}/biology/aureka/opendde/predict",
    json=payload,
    headers=headers,
    timeout=1800,
)
response.raise_for_status()
result = response.json()

for prediction in result["predictions"]:
    path = Path(
        f"{result['input_id']}_seed_{prediction['seed']}_rank_{prediction['rank']}.cif"
    )
    path.write_text(prediction["structure"], encoding="utf-8")
    full_confidence = prediction.get("full_confidence")
    if full_confidence is not None:
        full_path = path.with_name(f"{path.stem}_full_confidence.json")
        full_path.write_text(json.dumps(full_confidence), encoding="utf-8")
    print(path, prediction["summary_confidence"])
```

Payload essentials:

- `job.name` and `job.sequences` are required; one request contains one job.
- Each `job.sequences` item contains exactly one of `proteinChain`,
  `dnaSequence`, `rnaSequence`, `ligand`, or `ion`.
- `job.modelSeeds` is optional. It accepts any non-empty number of unique
  integers in `0..4294967295`; omission follows native OpenDDE behavior and
  generates one random seed in `1..65536`. Set explicit seeds for reproducible
  comparisons. The API does not impose a seed-count limit.
- `job.covalent_bonds` is optional; do not use the legacy `constraint` field.
- `options.checkpoint` is `general` or `abag`; clients never send checkpoint
  paths. Omission selects the `abag` default. Keep `abag` for antibody design
  candidate evaluation and antibody-antigen co-folding; select `general`
  explicitly when the general-purpose checkpoint is intended. Never silently
  fall back between checkpoint variants.
- Resource controls are bounded: `sample_count` is 1-5 and defaults to 5,
  `diffusion_steps` is 1-200 and defaults to 200, and `recycling_cycles` is
  1-10 and defaults to 10. `return_full_confidence` defaults to `true`, matching
  native atom-confidence output.
- Requests without MSA use `application/json`. To supply a precomputed MSA, use
  `multipart/form-data` with one JSON `request` part plus the referenced A3M
  parts. Protein entities accept paired and/or unpaired MSA; RNA entities accept
  unpaired MSA.
- The service enables native MSA features from uploaded files only. It does not
  generate MSAs, search databases, contact an external MSA service, or process
  templates.
- Do not send container file paths such as `pairedMsaPath`, `unpairedMsaPath`,
  `templatesPath`, or `FILE_...` ligand values through the HTTP API. Use the
  `precomputedMsa` part-name references defined in `references/api.md`.

## Save And Report Output

Save every item in `predictions` as a `.cif` file and retain its matching
`summary_confidence`. Preserve the default `full_confidence` output; it is
`null` only when the request explicitly sets `return_full_confidence` to
`false`.
Report:

- saved structure paths, seeds, and ranks;
- entity and chain IDs;
- checkpoint and inference options actually used;
- available `plddt`, `gpde`, `ptm`, `iptm`, `ranking_score`, and clash fields;
- warnings and runtime metrics returned by the service.

`plddt` uses a 0-100 scale, `gpde` uses a 0-32 angstrom scale, and `ptm` and
`iptm` use a 0-1 scale. Higher is generally better except for `gpde`, where
lower is better. Do not treat confidence as experimental validation or a
binding-affinity measurement.

## Limits And Troubleshooting

- `400`: malformed JSON or multipart framing, missing/duplicate parts, or an
  uploaded MSA part that is not referenced exactly once.
- `408`: the multipart upload did not finish within 900 seconds.
- `413`: the JSON part, an MSA file, MSA file count, or total multipart body
  exceeds the fixed API limits.
- `415`: unsupported top-level or multipart-part media type.
- `422`: invalid entity wrapper, alphabet, count/ID mapping, modification,
  covalent reference, unsafe MSA part reference, malformed/query-mismatched A3M,
  unsupported path-based input, or a resource option beyond the fixed limits.
- `429`: both upload-admission slots are occupied; retry later.
- `503`: readiness failed because the accelerator, active checkpoint, common
  assets, or runtime profile is unavailable.
- `500`: inference failed; inspect service logs and the response request ID.
- Missing model files: verify the read-only `/models` layout and readiness details.
- Device failures: expose `/dev/mxcd`, `/dev/dri`, and the `video` group.
- Long or highly multimeric assemblies and multiple samples may require much
  more memory and runtime.
- OpenDDE is a preview model; record the image, checkpoint, request, and
  options when comparing results across deployments.
