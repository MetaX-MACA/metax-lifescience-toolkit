---
name: genmol2-mim
description: >
  Generate and rank molecules with the GenMol V2 MIM container on MetaX GPU.
  Use for local MetaX Docker or Compose deployment, de novo generation, SAFE or
  SMILES conditioned generation, scaffold decoration, fragment completion,
  one-step linker design, QED or LogP ranking, and fragment filtering.
license: Apache-2.0 OR CC-BY-4.0
---

# GenMol V2 MIM

Call an existing GenMol V2 MIM API or run it locally on MetaX GPU. The API
process loads `model_v2.ckpt` once and serializes inference in-process.

Read only the reference needed for the task:

- `references/api.md`: endpoints, request contract, Docker flags, and errors.
- `references/examples.md`: complete request and task-specific payloads.
- `references/parameters.md`: request parameters and workflow selection.
- `references/science.md`: intended uses and scientific limits.
- `references/validation.md`: service, response, artifact, and chemistry checks.

## Service location

- Existing MIM API: set `GENMOL2_MIM_BASE_URL` and send requests to
  `<GENMOL2_MIM_BASE_URL>/generate`.
- Local MIM: when that variable is unset, use
  `http://localhost:${MIM_API_PORT:-18005}`.

## Deploy locally

Require these assets under `${MIM_MODEL_HOST_ROOT}`:

- `model_v2.ckpt`
- `safe-gpt/config.json`
- `safe-gpt/tokenizer.json`
- `safe-gpt/model.safetensors` or `safe-gpt/pytorch_model.bin`

Load an optional repository-root `.env`, then require explicit image and
model-root values:

```bash
set -a
[ -f .env ] && . ./.env
set +a

: "${MIM_IMAGE:?Set MIM_IMAGE to the built MIM image}"
: "${MIM_MODEL_HOST_ROOT:?Set MIM_MODEL_HOST_ROOT to the host model directory}"

export MIM_IMAGE MIM_MODEL_HOST_ROOT
export MIM_API_PORT="${MIM_API_PORT:-18005}"

docker compose -f mim_service/genmol_v2/deploy/docker-compose.yml up -d api

until curl -sf "http://localhost:${MIM_API_PORT}/v1/health/ready"; do sleep 5; done
curl -sf "http://localhost:${MIM_API_PORT}/v1/models"
```

Expect an OpenAI-style model list containing `id: "genmol-v2"`.

Stop the deployment after use:

```bash
docker compose -f mim_service/genmol_v2/deploy/docker-compose.yml down
```

For a standalone API container:

```bash
set -a
[ -f .env ] && . ./.env
set +a

: "${MIM_IMAGE:?Set MIM_IMAGE}"
: "${MIM_MODEL_HOST_ROOT:?Set MIM_MODEL_HOST_ROOT}"
MIM_API_PORT="${MIM_API_PORT:-18005}"

docker run --rm --name genmol2-mim \
  --device=/dev/mxcd --device=/dev/dri --group-add video \
  --shm-size=2g \
  -p "${MIM_API_PORT}:8000" \
  -v "${MIM_MODEL_HOST_ROOT}:/models:ro" \
  -e MIM_MODEL_ROOT=/models \
  "${MIM_IMAGE}"
```

The image default command is equivalent to
`python -m mim_service.genmol_v2.runtime_cli serve`.

## Choose the v2 workflow

Prefer the standard v2 request contract and omit `task` unless an explicit
bracket-SAFE workflow is required:

- Omit `smiles` or set it to `null` for de novo generation.
- Use a SAFE mask such as `[*{15-20}]` for template completion.
- Convert a scaffold or hit SMILES with `safe-mol` before appending or replacing
  a SAFE mask when the user asks for scaffold decoration, motif extension, or
  lead optimization.
- Use ordinary SMILES for fragment or superstructure completion.
- Set `task: "fragment_completion"` for an `[n*]` fragment.
- Set `task: "linker_design_onestep"` for two dot-separated `[n*]` fragments.

Use numeric JSON values for v2 parameters. Omit deprecated `step_size`; the
MetaX compatibility layer accepts only `1` and does not use it for tuning.
Keep `noise` within 0.0–2.0 unless an explicit native fragment/linker workflow
requires the supported extended range up to 5.0.

For conditioned SAFE construction and ring-scaffold fallback, use the helper in
`references/examples.md`; do not confuse the v2 plain-SMILES completion path
with explicit masked SAFE decoration.

## Execute and deliver results

Use the complete client in `references/examples.md`. For every inference task:

1. Wait for readiness and verify model ID `genmol-v2`.
2. Send the request to the selected base URL plus `/generate`.
3. Require HTTP success and response `status: "success"`.
4. Sort actual returned molecules by score.
5. Save raw JSON and a tabular `.smi` or `.tsv` artifact when requested.
6. Report actual response-derived values; never present an unexecuted example
   as an inference result.

## Guardrails and troubleshooting

- Request extra molecules when invalid-output, uniqueness, or filtering may
  reduce the returned count.
- Treat `filter=true` as a mitigation, not proof of fragment preservation.
- Do not infer potency, selectivity, binding, safety, or synthesizability from
  QED or LogP.
- If readiness returns 503, inspect `model_files.missing`, `load_error`, active
  profile, runtime, and GPU state in the response.
- Run `python -m mim_service.genmol_v2.runtime_cli dry-run` to validate the
  profile, exact model files, and visible hardware without starting the API.
- Do not invent model paths, bake model assets into the image, or omit MetaX
  devices.
