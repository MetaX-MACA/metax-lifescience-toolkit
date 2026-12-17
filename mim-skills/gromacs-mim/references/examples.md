# GROMACS MIM Examples

Use these examples with the exact multipart schema and limits in `api.md`. They
use `curl`, `jq`, `stat`, and `sha256sum` so large uploads and downloads remain
streamed without an additional HTTP client library.

## Reusable streaming helpers

```bash
set -euo pipefail

MIM_API_PORT="${MIM_API_PORT:-18011}"
GROMACS_MIM_BASE_URL="${GROMACS_MIM_BASE_URL:-http://localhost:${MIM_API_PORT}}"
GROMACS_MIM_BASE_URL="${GROMACS_MIM_BASE_URL%/}"
MAX_REQUEST_JSON_BYTES=1048576
MAX_UPLOAD_FILE_BYTES=8589934592

check_upload_file() {
  local path=$1
  local size
  [[ -f "${path}" && ! -L "${path}" ]] || {
    echo "not a regular upload file: ${path}" >&2
    return 1
  }
  size=$(stat -c '%s' -- "${path}")
  (( size > 0 && size <= MAX_UPLOAD_FILE_BYTES )) || {
    echo "upload must be between 1 byte and 8 GiB: ${path}" >&2
    return 1
  }
}

submit_job() {
  local request_path=$1
  local tpr_path=$2
  local accepted_path=$3
  local checkpoint_path=${4:-}
  local request_size
  local http_status
  local checkpoint_form=()

  jq -e 'type == "object"' "${request_path}" >/dev/null
  request_size=$(stat -c '%s' -- "${request_path}")
  (( request_size > 0 && request_size <= MAX_REQUEST_JSON_BYTES )) || {
    echo "request JSON must be between 1 byte and 1 MiB" >&2
    return 1
  }
  check_upload_file "${tpr_path}"
  if [[ -n "${checkpoint_path}" ]]; then
    check_upload_file "${checkpoint_path}"
    checkpoint_form=(
      -F "checkpoint=@${checkpoint_path};type=application/octet-stream"
    )
  fi

  if ! http_status=$(curl --silent --show-error --max-time 87000 \
    --output "${accepted_path}" \
    --write-out '%{http_code}' \
    -X POST "${GROMACS_MIM_BASE_URL}/biology/gromacs/md/simulate" \
    -F "request=@${request_path};type=application/json" \
    -F "tpr=@${tpr_path};type=application/octet-stream" \
    "${checkpoint_form[@]}"); then
    return 1
  fi
  if [[ "${http_status}" != 202 ]]; then
    jq . "${accepted_path}" >&2
    return 1
  fi
}

wait_for_job() {
  local accepted_path=$1
  local result_path=$2
  local timeout_seconds=$3
  local deadline=$((SECONDS + timeout_seconds))
  local status_path
  local job_status=""

  status_path=$(jq -er '.status_url' "${accepted_path}")
  [[ "${status_path}" == /biology/gromacs/md/simulations/* ]] || {
    echo "unexpected status URL" >&2
    return 1
  }
  while (( SECONDS < deadline )); do
    curl --silent --show-error --fail --max-time 30 \
      --output "${result_path}" "${GROMACS_MIM_BASE_URL}${status_path}"
    job_status=$(jq -er '.status' "${result_path}")
    if [[ "${job_status}" =~ ^(completed|failed|timed_out)$ ]]; then
      return 0
    fi
    sleep 5
  done
  echo "job did not become terminal within ${timeout_seconds} seconds" >&2
  return 1
}

download_artifacts() {
  local result_path=$1
  local output_dir=$2
  local job_status
  local name
  local size
  local expected_sha
  local download_path
  local destination
  local temporary
  local actual_size
  local actual_sha

  job_status=$(jq -er '.status' "${result_path}")
  [[ "${job_status}" =~ ^(completed|failed|timed_out)$ ]]
  mkdir -p -- "${output_dir}"
  while IFS=$'\t' read -r name size expected_sha download_path; do
    [[ -n "${name}" && "${name}" != */* && "${name}" != . && "${name}" != .. ]]
    destination="${output_dir}/${name}"
    temporary="${output_dir}/.${name}.part"
    [[ ! -e "${destination}" && ! -L "${destination}" ]]
    [[ ! -e "${temporary}" && ! -L "${temporary}" ]]
    if ! curl --silent --show-error --fail --max-time 87000 \
      --output "${temporary}" "${GROMACS_MIM_BASE_URL}${download_path}"; then
      rm -f -- "${temporary}"
      return 1
    fi
    actual_size=$(stat -c '%s' -- "${temporary}")
    read -r actual_sha _ < <(sha256sum -- "${temporary}")
    if [[ "${actual_size}" != "${size}" || "${actual_sha}" != "${expected_sha}" ]]; then
      rm -f -- "${temporary}"
      echo "artifact integrity check failed: ${name}" >&2
      return 1
    fi
    mv -- "${temporary}" "${destination}"
    printf '%s\n' "${destination}"
  done < <(jq -r '.artifacts[] | [.name, .size_bytes, .sha256, .download_url] | @tsv' "${result_path}")
}
```

The server stops multipart reception at 86400 seconds; the client uses a finite
87000-second total transfer deadline to leave time for the final response. Set
the polling deadline longer than job wall-time plus expected queue allowance.

## Prepared TPR smoke test

```bash
jq -n '{
  request_id: "water-upload-001",
  name: "water_upload",
  options: {
    preset: "standard_gpu",
    nsteps: 100,
    max_walltime_seconds: 300,
    output_artifacts: ["log", "energy", "final_structure", "checkpoint"]
  }
}' >water-request.json

submit_job water-request.json water.tpr water-accepted.json
wait_for_job water-accepted.json water-result.json 600
download_artifacts water-result.json outputs/water_upload

if [[ $(jq -r '.status' water-result.json) != completed ]]; then
  jq '.error' water-result.json >&2
  exit 1
fi
jq '{inputs, runtime, simulation}' water-result.json
```

## Large TPR upload

The same API accepts a local `PEP.tpr` without any shared filesystem. `curl -F`
streams the file, while both client and server enforce the 8 GiB limit.

```bash
jq -n '{
  request_id: "pep-upload-001",
  name: "pep_upload",
  options: {
    preset: "standard_gpu",
    nsteps: 2000,
    max_walltime_seconds: 900,
    output_artifacts: ["log", "energy", "checkpoint"]
  }
}' >pep-request.json

submit_job pep-request.json PEP.tpr pep-accepted.json
wait_for_job pep-accepted.json pep-result.json 1200
download_artifacts pep-result.json outputs/pep_upload
[[ $(jq -r '.status' pep-result.json) == completed ]]
```

Do not put a client path, URL, file content, upload token, GPU ID, or native
GROMACS argument in the JSON `request` part.

## Prepared FEP window

The TPR must already contain the free-energy settings for one planned window.
The preset only enables the supported nonbonded FEP GPU execution path.

```bash
jq -n '{
  request_id: "ligand-fep-001",
  name: "ligand_fep_window",
  options: {
    preset: "fep_gpu",
    nsteps: 200000,
    max_walltime_seconds: 3600,
    output_artifacts: ["log", "energy", "checkpoint"]
  }
}' >ligand-fep-request.json

submit_job ligand-fep-request.json ligand.tpr ligand-fep-accepted.json
wait_for_job ligand-fep-accepted.json ligand-fep-result.json 3900
download_artifacts ligand-fep-result.json outputs/ligand_fep_window
jq '{status, inputs, runtime, simulation, error}' ligand-fep-result.json
```

One completed window is not a binding free energy or a converged delta-G
estimate. Preserve it for downstream multi-window estimation and uncertainty
analysis.

## Continue from a checkpoint

The uploaded checkpoint and TPR must be compatible. Continuation writes to a
new service-owned job directory and produces non-appending output.

```bash
jq -n '{
  request_id: "ligand-continue-001",
  name: "ligand_continue",
  options: {
    preset: "fep_gpu",
    nsteps: 50000,
    max_walltime_seconds: 1800,
    output_artifacts: ["log", "energy", "checkpoint"]
  }
}' >ligand-continue-request.json

submit_job \
  ligand-continue-request.json \
  ligand.tpr \
  ligand-continue-accepted.json \
  ligand.cpt
wait_for_job ligand-continue-accepted.json ligand-continue-result.json 2100
download_artifacts ligand-continue-result.json outputs/ligand_continue

case $(jq -r '.status' ligand-continue-result.json) in
  completed) jq '{inputs, simulation}' ligand-continue-result.json ;;
  timed_out) jq '.error' ligand-continue-result.json >&2 ;;
  failed) jq '.error' ligand-continue-result.json >&2; exit 1 ;;
esac
```

## Diagnose a rejected upload

`submit_job` preserves the structured response in its accepted-output argument
even when the HTTP status is not `202`:

```bash
if ! submit_job broken-request.json broken.tpr rejected.json; then
  jq '{request_id, error}' rejected.json >&2
fi
```

Do not retry validation errors unchanged. Retry `UPLOAD_CAPACITY_FULL` or
`QUEUE_FULL` only with bounded backoff, and retry `SERVICE_NOT_READY` only after
readiness recovers.
