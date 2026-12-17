# GROMACS MIM API Reference

This document describes the public HTTP interface used by GROMACS MIM clients.

## Endpoints

| Method | Path | Success | Purpose |
|---|---|---|---|
| `GET` | `/v1/health/ready` | `200` | GROMACS runtime, accelerator, storage, and scheduler readiness |
| `POST` | `/biology/gromacs/md/simulate` | `202` | Validate and enqueue one prepared TPR simulation |
| `GET` | `/biology/gromacs/md/simulations/{simulation_id}` | `200` | Read job state, summary, and artifact metadata |
| `GET` | `/biology/gromacs/md/simulations/{simulation_id}/artifacts/{artifact_name}` | `200` | Download one published artifact from a terminal job |

For local Docker, the base URL is
`http://localhost:${MIM_API_PORT:-18011}`. For an existing deployment,
`GROMACS_MIM_BASE_URL` may contain its supplied base URL.

## Submission Request

`POST /biology/gromacs/md/simulate` accepts only `multipart/form-data` with
these named parts:

| Part | Required | Media type | Contract |
|---|:---:|---|---|
| `request` | Yes | `application/json` | UTF-8 JSON metadata and options; 1 byte to 1 MiB |
| `tpr` | Yes | `application/octet-stream` | Prepared GROMACS TPR; 1 byte to 8 GiB |
| `checkpoint` | No | `application/octet-stream` | Matching continuation checkpoint; 1 byte to 8 GiB |

All parts, including `request`, must be file parts with a `filename` parameter
in `Content-Disposition`. Use curl `request=@request.json`, not
`request=<request.json` (the latter omits the filename).
Each named part may appear at most once. Extra form fields, extra files, empty
parts, duplicate parts, and a `Content-Type` without a multipart boundary are
rejected. Client filenames are untrusted display metadata: they never select a
server path, and the service always stores fixed internal basenames.
`application/json` may include only the optional `charset=utf-8` parameter;
binary parts use `application/octet-stream` without semantic parameters.

The `request` part contains this strict JSON object:

```json
{
  "request_id": "water-smoke-001",
  "name": "water_smoke",
  "options": {
    "preset": "standard_gpu",
    "nsteps": 100,
    "max_walltime_seconds": 300,
    "output_artifacts": [
      "log",
      "energy",
      "final_structure",
      "checkpoint"
    ]
  }
}
```

For example, with the JSON above saved as `request.json`:

```bash
curl --fail-with-body --max-time 1900 \
  -X POST "http://localhost:${MIM_API_PORT:-18011}/biology/gromacs/md/simulate" \
  -F "request=@request.json;type=application/json" \
  -F "tpr=@water.tpr;type=application/octet-stream"
```

Add `-F "checkpoint=@water.cpt;type=application/octet-stream"` only for a
continuation request.

### Top-Level Fields

| Field | Type | Required | Default | Contract |
|---|---|:---:|---|---|
| `request_id` | string | No | generated | 1-128 characters when provided; echoed by every JSON response |
| `name` | string | Yes | - | Must match `[A-Za-z0-9][A-Za-z0-9._-]{0,63}` |
| `options` | object | No | `{}` | Only the controls defined below; extra fields are rejected |

The complete multipart body is limited to 16 GiB plus 16 MiB of framing overhead
(`17196646400` bytes). The service enforces the limit while streaming even when
`Content-Length` is absent or false. It does not buffer an uploaded file or the
whole request in memory. All JSON objects use strict schemas with extra fields
rejected.

`request_id` is a correlation value, not an idempotency key. Submitting the same
value twice creates two simulation resources with different `simulation_id`
values.

The service streams file parts into a newly generated private job directory,
computing byte counts and SHA-256 digests as it writes. Before enqueueing and
returning `202`, it checks:

- the multipart transfer completed and each stored digest matches the streamed
  bytes;
- the file is a compatible, complete TPR;
- it contains 1 to 100,000,000 atoms;
- it uses a supported molecular-dynamics integrator rather than minimization,
  normal-mode, rerun, or test-particle insertion mode;
- the effective run length is finite and within the limits below;
- a supplied checkpoint is readable and compatible with the TPR.

### Options Object

| Field | Type | Default | Contract |
|---|---|---|---|
| `preset` | enum | `standard_gpu` | `standard_gpu` or `fep_gpu` |
| `nsteps` | integer or null | `null` | New integration steps for this job in `1..1000000000`; `null` uses the TPR/checkpoint remaining run length |
| `max_walltime_seconds` | integer | `3600` | Hard job wall-time limit in `1..604800` |
| `output_artifacts` | array[enum] | `log`, `energy`, `final_structure`, `checkpoint` | 1-6 unique requested artifact types |

Artifact enum values are `log`, `energy`, `final_structure`, `checkpoint`,
`compressed_trajectory`, and `full_precision_trajectory`.

If `nsteps` is omitted, the remaining TPR step count becomes the effective step
count; for continuation this is measured from the supplied checkpoint state to
the TPR target. It must still be in `1..1000000000`; an unlimited, completed, or
larger input is rejected. An explicit `nsteps` always means new steps attempted
by this job, not an absolute final step number. The service never clamps,
splits, or silently shortens the effective step count. The wall-time and
output-quota safety stops are separate and may end a valid job before all
effective steps finish.

`standard_gpu` requires actual accelerator execution and targets nonbonded work
to the GPU while leaving compatibility-sensitive PME, bonded, and update choices
to the service's fixed validated runtime configuration. `fep_gpu` adds the repository-supported
nonbonded free-energy GPU path equivalent to `-nbfe gpu`. It does not add free
energy settings to the TPR. Both presets use `-update auto`: GROMACS selects GPU
update when compatible and CPU update otherwise (for example, for `md-vv`).
This does not permit an all-CPU run: nonbonded work remains forced to the GPU.

The following are fixed server runtime settings and are never request fields:

- GPU IDs, thread-MPI ranks, OpenMP threads, CPU affinity, NUMA binding, and PME
  rank layout;
- `-nb`, `-pme`, `-bonded`, `-update`, `-gpu_id`, `-gputasks`, `-ntmpi`,
  `-ntomp`, `-pin`, `-pinoffset`, `-deffnm`, `-maxh`, or raw flags;
- output paths, working directories, environment variables, MPS/VF controls,
  or shell command fragments.

## Accepted Response

A valid submission returns `202` only after multipart reception, input hashing,
TPR/checkpoint validation, resource validation, and queue admission:

```json
{
  "request_id": "water-smoke-001",
  "simulation_id": "8bd2a532-05d8-4a81-a4b4-8847e6e3e774",
  "status": "queued",
  "name": "water_smoke",
  "submitted_at": "2026-09-01T08:00:00Z",
  "status_url": "/biology/gromacs/md/simulations/8bd2a532-05d8-4a81-a4b4-8847e6e3e774"
}
```

All six fields are required and no additional fields are allowed. A `202`
response is not evidence that MD completed.

## Job Status Response

`GET /biology/gromacs/md/simulations/{simulation_id}` always returns the same
shape for an existing job:

```json
{
  "request_id": "water-smoke-001",
  "simulation_id": "8bd2a532-05d8-4a81-a4b4-8847e6e3e774",
  "status": "completed",
  "name": "water_smoke",
  "inputs": {
    "tpr": {
      "size_bytes": 1048576,
      "sha256": "97f0ea6f8db2f0552b3b17b7089f95bb00d8d80ec9d26484a45d1f86137f1575"
    },
    "checkpoint": null
  },
  "timestamps": {
    "submitted_at": "2026-09-01T08:00:00Z",
    "started_at": "2026-09-01T08:00:02Z",
    "finished_at": "2026-09-01T08:00:12Z"
  },
  "runtime": {
    "engine": "gmxapi",
    "gromacs_version": "2026.1",
    "gmxapi_version": "0.4.1",
    "preset": "standard_gpu",
    "accelerator": "metax",
    "gpu_device_count": 1
  },
  "simulation": {
    "requested_nsteps": 100,
    "effective_nsteps": 100,
    "completed_steps": 100,
    "start_step": 0,
    "end_step": 100,
    "start_time_ps": 0.0,
    "end_time_ps": 0.2,
    "elapsed_seconds": 10.0,
    "ns_per_day": 1.728,
    "termination_reason": "completed"
  },
  "state": {
    "potential_energy_kj_mol": -12345.6,
    "kinetic_energy_kj_mol": 1234.5,
    "total_energy_kj_mol": -11111.1,
    "temperature_K": 300.4,
    "pressure_bar": 1.2
  },
  "artifacts": [
    {
      "name": "md.log",
      "type": "log",
      "media_type": "text/plain",
      "size_bytes": 48120,
      "sha256": "cd1f1f04f95af90b5a3432f3ed76e25fd6c22a1f30326bcacb045d0c78af5d5a",
      "download_url": "/biology/gromacs/md/simulations/8bd2a532-05d8-4a81-a4b4-8847e6e3e774/artifacts/md.log"
    }
  ],
  "warnings": [],
  "error": null
}
```

### Status Rules

- `status` is one of `queued`, `running`, `completed`, `failed`, or
  `timed_out`; the last three are terminal.
- Every displayed key is required and no additional top-level keys are allowed.
- `inputs.tpr` contains exactly `size_bytes` and a 64-character lowercase
  SHA-256 digest. `inputs.checkpoint` has the same shape or is null when no
  checkpoint was uploaded; client filenames and server paths are never echoed.
- `started_at` is null while queued; `finished_at` is null until terminal.
- `requested_nsteps` is null when the API did not override the TPR.
- `completed_steps` is a non-negative integer no greater than
  `effective_nsteps`.
- `start_step` and `end_step` are non-negative integers or null until known;
  for normal dynamics, `end_step - start_step` equals `completed_steps`.
- Time, rate, energy, temperature, and pressure values are finite numbers or
  null when not yet available or not emitted by the TPR.
- Terminal `state` values come from the instantaneous md.log energy block at
  the final checkpoint step, at log precision. Run averages and older samples
  are not substituted; absent, malformed, or non-finite fields remain null.
  Use the energy artifact for full-precision analysis. Runtime version strings
  are reported verbatim and can include a development suffix such as `-dev`.
- `ns_per_day` is non-negative and is a performance rate, not simulated time.
- `termination_reason` is null before terminal, `completed` for normal
  completion, `max_walltime` for `timed_out`, or `runtime_error` for `failed`.
- `artifacts` is empty until files are publishable. Each object contains exactly
  the six fields shown, uses a basename-only `name`, and has a 64-character
  lowercase SHA-256 hex digest.
- `error` is null except for `failed` and `timed_out`, where it is the exact
  `code`/`message`/`details` object defined under Error Contract.

If a requested artifact was not generated because the TPR disabled that output,
the job may still complete, but the artifact is omitted and a warning names the
missing type. The service does not rewrite the TPR merely to force trajectory
output.

## Artifact Download

The artifact route returns raw bytes rather than a JSON wrapper. A successful response
sets `Content-Type`, `Content-Length`, `Content-Disposition`, and an `ETag`
derived from the advertised SHA-256. Only artifacts listed by a terminal job are
downloadable; this may include diagnostics or a checkpoint from a `failed` or
`timed_out` job. The route must not serve directory listings, symlinks, partial
work files, or arbitrary filenames.

## Readiness

A `200` readiness response uses exactly this shape:

```json
{
  "status": "ready",
  "service": "gromacs-mim",
  "model_id": "gromacs-2026.1",
  "runtime": "resident-gmxapi",
  "ready": true,
  "details": {
    "hardware": {
      "devices": {"dev_mxcd": true, "dev_dri": true},
      "accelerator": {"available": true, "device_count": 1}
    },
    "engine": {
      "initialized": true,
      "gromacs_version": "2026.1",
      "gmxapi_version": "0.4.1",
      "gpu_support": true,
      "fep_gpu_support": true,
      "work_root": "/work"
    },
    "storage": {
      "work_writable": true,
      "free_bytes": 107374182400,
      "min_free_bytes": 68719476736
    },
    "scheduler": {
      "accepting_jobs": true,
      "active_jobs": 0,
      "max_concurrent_jobs": 1,
      "queued_jobs": 0,
      "max_queued_jobs": 8
    },
    "limits": {
      "max_request_json_bytes": 1048576,
      "max_upload_file_bytes": 8589934592,
      "max_upload_files": 2,
      "max_multipart_body_bytes": 17196646400,
      "max_upload_seconds": 86400,
      "max_concurrent_uploads": 4,
      "max_atoms": 100000000,
      "max_steps": 1000000000,
      "max_walltime_seconds": 604800,
      "max_output_bytes": 34359738368
    }
  }
}
```

All keys are required and no additional keys are allowed in the current
readiness body. Versions are non-empty strings; counts and byte
limits are non-negative integers. A `200` requires both device files, at least
one visible accelerator, initialized gmxapi with GPU and FEP support,
writable `/work` with `free_bytes >= min_free_bytes`, and an initialized
scheduler that is not administratively draining. Queue saturation alone does
not make readiness fail: it keeps the service ready while submission returns
`429 QUEUE_FULL`; `accepting_jobs` describes administrative scheduler state
rather than instantaneous free queue slots. Otherwise readiness returns `503`
using the Error Contract. The current API defines no separate
liveness, model-list, or metrics endpoint.

## Error Contract

Every non-2xx JSON response uses exactly this shape:

```json
{
  "request_id": "server-generated-id",
  "error": {
    "code": "RESOURCE_LIMIT_EXCEEDED",
    "message": "effective nsteps must be between 1 and 1000000000",
    "details": [
      {
        "field": "options.nsteps",
        "reason": "out_of_range"
      }
    ]
  }
}
```

`request_id`, `code`, and `message` are non-empty strings. `details` is always
an array and may be empty. Each detail contains exactly `field` (a JSON-style
path or null) and `reason` (a non-empty stable snake-case string). No additional
fields are allowed.

| Status | Code | Meaning |
|---|---|---|
| `400` | `INVALID_MULTIPART` | Multipart framing is malformed or a required part is missing/duplicated |
| `400` | `INVALID_JSON` | The `request` part is not a parseable JSON object |
| `408` | `UPLOAD_TIMEOUT` | Multipart reception did not complete within 86400 seconds |
| `404` | `SIMULATION_NOT_FOUND` or `ARTIFACT_NOT_FOUND` | Requested resource does not exist or has expired |
| `409` | `ARTIFACT_NOT_READY` | Job exists but the artifact is not publishable yet |
| `413` | `PAYLOAD_TOO_LARGE` | JSON part, file part, or total multipart body exceeds its fixed limit |
| `415` | `UNSUPPORTED_MEDIA_TYPE` | Request or named part has an unsupported media type |
| `422` | `VALIDATION_ERROR` | JSON schema, name, part count, or empty upload is invalid |
| `422` | `INPUT_INCOMPATIBLE` | TPR or checkpoint cannot be used by this GROMACS build |
| `422` | `RESOURCE_LIMIT_EXCEEDED` | A preflight atom, step, or wall-time limit is violated |
| `429` | `UPLOAD_CAPACITY_FULL` | Four multipart uploads are already active |
| `429` | `QUEUE_FULL` | Eight validated jobs are already queued |
| `503` | `SERVICE_NOT_READY` | GROMACS runtime, accelerator, storage, or scheduler is unavailable |
| `503` | `CAPABILITY_UNAVAILABLE` | Requested FEP GPU capability is not available |
| `507` | `INSUFFICIENT_STORAGE` | Work storage cannot safely retain the upload and bounded output |
| `500` | `INTERNAL_ERROR` | Failure occurred before a job resource could report its own status |

After `202`, execution failures are recorded in the job response instead of
turning status polling into an HTTP 500. A failed job uses `SIMULATION_FAILED`;
a wall-time stop uses `WALLTIME_EXCEEDED`; an output-quota stop uses
`OUTPUT_LIMIT_EXCEEDED`. Do not expose host paths, tracebacks, raw exception
text, environment values, or command strings.

## Docker Contract

```bash
: "${MIM_IMAGE:?Set MIM_IMAGE}"
: "${MIM_WORK_HOST_ROOT:?Set MIM_WORK_HOST_ROOT}"
MIM_API_PORT="${MIM_API_PORT:-18011}"

docker run --rm \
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

`MIM_PORT=8000` is the container listen contract; the host-only
`MIM_API_PORT` defaults to `18011`. `/work` is writable service-owned upload,
job-state, and artifact storage. There is no input or model mount, and GROMACS
does not require `MIM_MODEL_HOST_ROOT`.

The image default command should be equivalent to
`python -m mim_service.gromacs.runtime_cli serve`.
