---
name: gromacs-mim
description: >
  Run GROMACS molecular-dynamics simulations through MIM from prepared TPR files. Use for GROMACS MIM API calls, local MetaX GPU Docker deployment, standard or FEP GPU simulations, checkpoint continuation, asynchronous job monitoring, and downloading logs, energies, structures, checkpoints, or trajectories.
license: Apache-2.0 OR CC-BY-4.0
allowed-tools: Bash, Read, Write, AskUserQuestion
---

# GROMACS MIM

Run prepared GROMACS TPR files on MetaX GPUs through an existing or local MIM
API. Use this `SKILL.md` for common submission, monitoring, and artifact
retrieval; load supplemental files only when needed:

- `references/api.md`: routes, multipart fields, response schemas, readiness,
  errors, and Docker contract.
- `references/examples.md`: multipart TPR upload, large-file streaming, FEP,
  checkpoint, polling, and artifact-download examples.
- `references/parameters.md`: resource limits, presets, TPR handling,
  continuation, outputs, and unsupported controls.
- `references/science.md`: appropriate use, FEP interpretation,
  reproducibility, performance, and scientific limitations.
- `references/validation.md`: readiness, submission, artifact, accelerator, and
  scientific result checks.

## Choose Mode

Ask which mode the user wants when it is unclear:

> Existing MIM API or local Docker MIM?

- Existing MIM API: call the exact base URL supplied by the user or read it
  from `GROMACS_MIM_BASE_URL`.
- Local Docker MIM: start the container and use
  `http://localhost:${MIM_API_PORT:-18011}`.

## Supported Workflow

The API runs one prepared `.tpr` and an optional matching `.cpt`:

- System preparation remains outside the API. It does not accept `grompp`,
  topology construction, force-field selection,
  arbitrary shell commands, or raw `mdrun` argument strings.
- Submission is asynchronous: a successful upload returns `202`, after which
  clients poll the supplied status URL.
- Each active job uses one GPU. Multi-GPU and multi-node jobs are not supported.
- TPR parameters remain unchanged unless `options.nsteps` explicitly overrides
  the number of steps attempted by the job.

## Local Docker

Users supply TPR/checkpoint files through the API; there
is no input-directory mount. Give the service one writable persistent work root:

```text
MIM_WORK_HOST_ROOT/
└── jobs/
    └── {simulation_id}/           # uploaded inputs, state, and artifacts
```

```bash
set -a
[ -f .env ] && . ./.env
set +a

: "${MIM_IMAGE:?Set MIM_IMAGE to the GROMACS MIM image}"
: "${MIM_WORK_HOST_ROOT:?Set MIM_WORK_HOST_ROOT to a writable job directory}"
MIM_API_PORT="${MIM_API_PORT:-18011}"

docker run -d --rm --name gromacs-mim \
  --device=/dev/mxcd \
  --device=/dev/dri \
  --group-add video \
  --shm-size=16g \
  -p "${MIM_API_PORT}:8000" \
  -v "${MIM_WORK_HOST_ROOT}:/work" \
  -e MIM_PORT=8000 \
  -e MIM_WORK_ROOT=/work \
  "${MIM_IMAGE}" \
  python -m mim_service.gromacs.runtime_cli serve
```

The container API port is fixed at `8000`; `MIM_API_PORT` controls only the
host mapping. Wait at most five minutes for readiness:

```bash
ready_deadline=$((SECONDS + 300))
while ! curl -fsS --max-time 5 \
  "http://localhost:${MIM_API_PORT}/v1/health/ready" >/dev/null; do
  if (( SECONDS >= ready_deadline )); then
    echo "GROMACS MIM did not become ready within 300 seconds" >&2
    docker logs gromacs-mim >&2
    exit 1
  fi
  sleep 5
done
```

## Submit And Monitor

Upload the prepared TPR as multipart field `tpr`. Put metadata and supported
options in the JSON multipart field `request`; add `checkpoint` only when
continuing from a compatible checkpoint. For complete reusable helpers and
streamed artifact downloads, read `references/examples.md`.

```bash
set -euo pipefail

MIM_API_PORT="${MIM_API_PORT:-18011}"
GROMACS_MIM_BASE_URL="${GROMACS_MIM_BASE_URL:-http://localhost:${MIM_API_PORT}}"
GROMACS_MIM_BASE_URL="${GROMACS_MIM_BASE_URL%/}"

request_file=$(mktemp)
response_file=$(mktemp)
cleanup_request_files() {
  rm -f -- "${request_file}" "${response_file}"
}
trap cleanup_request_files EXIT

jq -n '{
  request_id: "water-smoke-001",
  name: "water_smoke",
  options: {
    preset: "standard_gpu",
    nsteps: 100,
    max_walltime_seconds: 300,
    output_artifacts: ["log", "energy", "final_structure", "checkpoint"]
  }
}' >"${request_file}"

http_status=$(curl --silent --show-error --max-time 1900 \
  --output "${response_file}" \
  --write-out '%{http_code}' \
  -X POST "${GROMACS_MIM_BASE_URL}/biology/gromacs/md/simulate" \
  -F "request=@${request_file};type=application/json" \
  -F "tpr=@water.tpr;type=application/octet-stream")
if [[ "${http_status}" != 202 ]]; then
  jq . "${response_file}" >&2
  exit 1
fi

status_path=$(jq -er '.status_url' "${response_file}")
deadline=$((SECONDS + 600))
while (( SECONDS < deadline )); do
  curl --silent --show-error --fail --max-time 30 \
    --output "${response_file}" "${GROMACS_MIM_BASE_URL}${status_path}"
  job_status=$(jq -er '.status' "${response_file}")
  if [[ "${job_status}" =~ ^(completed|failed|timed_out)$ ]]; then
    break
  fi
  sleep 5
done
if [[ ! "${job_status:-}" =~ ^(completed|failed|timed_out)$ ]]; then
  echo "GROMACS MIM job did not become terminal within 600 seconds" >&2
  exit 1
fi

if [[ "${job_status}" != completed ]]; then
  jq '.error' "${response_file}" >&2
  exit 1
fi

jq '{simulation_id, status, runtime, simulation, artifacts, warnings}' \
  "${response_file}"
```

## Input And Option Essentials

- `name` is a safe job label; `request_id` is an optional correlation ID.
- Multipart contains exactly one JSON `request` part, exactly one binary `tpr`
  part, and at most one binary `checkpoint` part. Extra or duplicate parts are
  rejected.
- The JSON part contains only `request_id`, `name`, and `options`; it never
  contains client or server filesystem paths.
- `preset` is `standard_gpu` or `fep_gpu`. The latter enables the repository's
  FEP nonbonded GPU path but does not turn a non-FEP TPR into an FEP simulation.
- Effective steps are limited to `1..1000000000`, wall time to `1..604800`
  seconds, request JSON to 1 MiB, each uploaded file to 8 GiB, the complete
  multipart body to 16 GiB plus 16 MiB overhead, and per-job output to 32 GiB.
- Each upload must finish within 86400 seconds. Upload capacity and the job queue
  are bounded, so a busy service may return `429`.
- Do not send GPU IDs, thread counts, affinity settings, `deffnm`, output
  paths, environment variables, or arbitrary GROMACS flags.

## Save And Report Output

Download requested artifacts through their `download_url` values and verify
their advertised `size_bytes` and SHA-256 digests. Report:

- simulation ID and terminal status;
- GROMACS/gmxapi version, preset, and actual accelerator use;
- requested and completed steps, simulated time, elapsed time, and `ns_per_day`;
- finite energy/temperature/pressure summaries when available, with units;
- artifact names, sizes, digests, and saved paths;
- warnings, timeout reason, or structured failure details.

A completed short job proves API and runtime execution only. It does not prove
equilibration, convergence, stability, or a meaningful free-energy estimate.

## Limits And Troubleshooting

- `400`: multipart framing is malformed or a required part is missing/duplicated.
- `408`: upload did not finish within 86400 seconds.
- `413`: request JSON, an uploaded file, or the complete multipart body exceeds
  its fixed limit; reduce the input rather than retrying unchanged.
- `415`: the request or one of its parts has an unsupported media type.
- `422`: invalid JSON schema, incompatible TPR/checkpoint, invalid preset, or an
  effective resource limit violation.
- `429`: upload capacity or the bounded job queue is full; retry with backoff
  and a finite limit.
- `503`: the GROMACS runtime, GPU devices, required FEP capability, or work
  storage is unavailable.
- `507`: `/work` lacks space for the bounded upload and output; free service
  storage before retrying.
- `failed`: inspect the job's structured error and log artifact; do not claim a
  successful simulation merely because submission returned `202`.
- `timed_out`: keep the checkpoint artifact, reduce the job, or continue in a
  later request. Do not poll forever.
