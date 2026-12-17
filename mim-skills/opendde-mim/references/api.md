# OpenDDE MIM API Reference

This document defines the target MIM service contract.

## Endpoints

| Mode | Method | URL |
|---|---|---|
| Existing MIM API | POST | `<OPENDDE_MIM_BASE_URL>/biology/aureka/opendde/predict` |
| Local Docker MIM | POST | `http://localhost:${MIM_API_PORT:-18010}/biology/aureka/opendde/predict` |
| Local readiness | GET | `http://localhost:${MIM_API_PORT:-18010}/v1/health/ready` |

The prediction path has no `/v1/` prefix. For an existing deployment,
`OPENDDE_MIM_BASE_URL` may hold the user-provided service base URL. It is optional for
local use, which falls back to `localhost` and `MIM_API_PORT`.

## Request Formats

The prediction endpoint accepts either:

- `application/json` for a job that does not reference an uploaded MSA; or
- `multipart/form-data` for a job with user-supplied precomputed MSA files.

The JSON document has the same strict schema in both forms and is limited to
1 MiB. In a multipart request it is carried by exactly one `request` part with
media type `application/json`; every other part is an A3M file referenced by
`precomputedMsa` in that document. Extra JSON fields are rejected.

```json
{
  "request_id": "optional-client-id",
  "job": {
    "name": "protein_atp",
    "modelSeeds": [101],
    "sequences": [
      {
        "proteinChain": {
          "sequence": "MTEYKLVVVGACGVGKSALTIQLIQNHFVDE",
          "count": 1,
          "id": ["A"]
        }
      },
      {
        "ligand": {
          "ligand": "CCD_ATP",
          "count": 1,
          "id": ["L"]
        }
      }
    ]
  },
  "options": {
    "sample_count": 1,
    "diffusion_steps": 200,
    "recycling_cycles": 10,
    "deterministic": false,
    "return_full_confidence": false
  }
}
```

For example, a protein entity with an uploaded unpaired MSA uses a part name
rather than a path:

```json
{
  "request_id": "protein-msa-001",
  "job": {
    "name": "protein_msa",
    "modelSeeds": [101],
    "sequences": [
      {
        "proteinChain": {
          "sequence": "MTEYKLVVVGACGVGKSALTIQLIQNHFVDE",
          "count": 1,
          "id": ["A"],
          "precomputedMsa": {
            "unpairedPart": "protein_a_unpaired"
          }
        }
      }
    ]
  },
  "options": {"sample_count": 1}
}
```

If this JSON is saved as `request.json`, submit it with the corresponding A3M
files as follows:

```bash
curl --fail-with-body --max-time 1800 \
  -X POST "http://localhost:${MIM_API_PORT:-18010}/biology/aureka/opendde/predict" \
  -F "request=<request.json;type=application/json" \
  -F "protein_a_unpaired=@non_pairing.a3m;type=text/plain"
```

### Multipart Upload Contract

| Part | Required | Media type | Contract |
|---|:---:|---|---|
| `request` | Yes | `application/json` | UTF-8 JSON document; 1 byte to 1 MiB |
| referenced MSA part | When named by `precomputedMsa` | `text/plain` | Precomputed A3M; 1 byte to 64 MiB each |

Multipart requests contain 1-16 MSA file parts and at most 256 MiB plus 1 MiB
of framing overhead (`269484032` bytes) in total. The service enforces
the body limit while streaming, including when `Content-Length` is absent or
incorrect, and does not buffer an uploaded MSA or the complete body in memory.
Multipart reception must finish within 900 seconds, and at most two multipart
uploads are admitted concurrently.

Each part name must match `[A-Za-z0-9][A-Za-z0-9._-]{0,63}`. `request` is
reserved for the JSON part. Each named part appears exactly once, every MSA
part is referenced exactly once by an entity and MSA kind, and every reference
resolves to one uploaded part. Extra form fields, unreferenced files, duplicate
parts, empty parts, and a multipart `Content-Type` without a boundary are
rejected. `application/json` may include only `charset=utf-8`; `text/plain` may
omit `charset` or use `charset=utf-8`.

Client filenames are untrusted display metadata and never select a server
path. The `filename` parameter is optional for every part; part names, media
types, and content determine their meaning. The service streams each accepted
MSA to a request-private directory under a fixed internal basename, computes
its byte count and SHA-256 digest, maps that internal file to OpenDDE's native
MSA field, and removes the temporary directory after the synchronous response.

An A3M file must be non-empty UTF-8 text without NUL bytes. After ignoring blank
lines, it must begin with a `>` header, contain one or more FASTA/A3M records,
give every header a non-empty sequence, and use only ASCII letters plus `-` and
`.` in sequence lines. For the first/query record, remove lowercase insertion
letters and gap characters, uppercase the result, and require an exact match to
the corresponding `proteinChain.sequence` or `rnaSequence.sequence`. After
removing lowercase insertions and `.` characters, every record must have exactly
the query length in aligned uppercase/gap columns. An unpaired file has at most
16,384 records, a paired file has at most 8,192 records, and the paired plus
unpaired record counts for one protein entity total at most 16,384. The service
rejects larger alignments instead of silently cropping them and records the
parsed record count as `sequence_count`.

### Top-Level Fields

| Field | Type | Required | Default | Description |
|---|---|:---:|---|---|
| `request_id` | string | No | generated | Client correlation ID, echoed in the response |
| `job` | object | Yes | - | One upstream-style OpenDDE job |
| `options` | object | No | `{}` | MIM inference controls |

One request contains exactly one job. Batch scheduling belongs outside the
prediction endpoint so one failure cannot be hidden by another job succeeding.

### Job Fields

| Field | Type | Required | Description |
|---|---|:---:|---|
| `name` | string | Yes | Stable input ID; use letters, digits, `.`, `_`, and `-` |
| `sequences` | array | Yes | Non-empty list of entity wrappers |
| `modelSeeds` | array[int] | No | Non-empty unique seeds in `0..4294967295`; no array-length limit; omission generates one random seed in `1..65536` |
| `covalent_bonds` | array | No | Explicit covalent links between entities |

Each `sequences` item contains exactly one of `proteinChain`, `dnaSequence`,
`rnaSequence`, `ligand`, or `ion`. All entity objects accept positive `count`
and an optional `id` array whose length equals `count`.

### Protein Entity

```json
{
  "proteinChain": {
    "sequence": "ACDEFGHIKLMNPQRSTVWY",
    "count": 1,
    "id": ["A"],
    "modifications": [
      {"ptmType": "CCD_MSE", "ptmPosition": 1}
    ],
    "precomputedMsa": {
      "unpairedPart": "protein_a_unpaired",
      "pairedPart": "protein_a_paired"
    }
  }
}
```

- Protein sequence alphabet is the 20 standard amino acids plus `X`.
- `ptmPosition` is 1-based and `ptmType` uses the `CCD_` prefix.
- `precomputedMsa` is optional and contains at least one of `unpairedPart` or
  `pairedPart`; both values name A3M parts in the same multipart request. The
  MSA applies to every copy represented by this entity's `count`.
- `pairedPart` is accepted only when the job contains at least two distinct
  `proteinChain.sequence` values. OpenDDE does not use paired MSA for a monomer
  or a homomer represented by repeated copies of one sequence, so such a
  request is rejected instead of silently ignoring the upload.
- Path fields such as `pairedMsaPath`, `unpairedMsaPath`, and `templatesPath`
  are not accepted by the HTTP contract.

### DNA And RNA Entities

```json
{"dnaSequence": {"sequence": "GATTACA", "count": 1, "id": ["D"]}}
```

```json
{
  "rnaSequence": {
    "sequence": "GUAC",
    "count": 1,
    "id": ["R"],
    "precomputedMsa": {"unpairedPart": "rna_r_unpaired"}
  }
}
```

- DNA supports `A`, `T`, `G`, `C`, `N`, and `X`; RNA supports `A`, `U`, `G`,
  `C`, `N`, and `X`.
- Represent complementary DNA strands as separate entities.
- DNA/RNA modifications use `modificationType` and 1-based `basePosition`.
- RNA `precomputedMsa` accepts exactly one `unpairedPart`; paired RNA MSA is not
  supported. DNA does not accept `precomputedMsa`.
- The HTTP contract does not accept `unpairedMsaPath`.

### Ligand And Ion Entities

```json
{"ligand": {"ligand": "CCD_ATP", "count": 1, "id": ["L"]}}
```

```json
{"ion": {"ion": "MG", "count": 1, "id": ["M"]}}
```

- Ligands accept a `CCD_` value, multiple CCD components joined with
  underscores, or a SMILES string.
- `FILE_...` ligand values are rejected because client-visible container paths
  are not part of the HTTP contract.
- Ion values are CCD component names without the `CCD_` prefix.

### Covalent Bonds

```json
{
  "covalent_bonds": [
    {
      "entity1": "1",
      "copy1": 1,
      "position1": "2",
      "atom1": "SG",
      "entity2": "2",
      "copy2": 1,
      "position2": "1",
      "atom2": "C1"
    }
  ]
}
```

Entity and position references are 1-based. `copy1` and `copy2` are optional
1-based copy indices. The legacy `constraint` field is not accepted.

### Options

| Field | Type | Default | Description |
|---|---|---|---|
| `checkpoint` | `general` or `abag` | `abag` | Stable checkpoint alias; never a path |
| `sample_count` | integer, 1-5 | `5` | Number of ranked structures to return per seed |
| `diffusion_steps` | integer, 1-200 | `200` | Diffusion step count |
| `recycling_cycles` | integer, 1-10 | `10` | Pairformer recycling/cycle count |
| `deterministic` | boolean | `false` | Request deterministic algorithms when supported |
| `return_full_confidence` | boolean | `true` | Include complete atom-confidence data in each result |

The service validates option limits before enqueueing or starting inference and
must return `422 RESOURCE_LIMIT_EXCEEDED` for an out-of-range value without
silently clamping or splitting it. `modelSeeds` has no count limit; the response
contains `len(modelSeeds) * sample_count` predictions. Seed values remain
bounded to `0..4294967295` because OpenDDE seeds NumPy as well as PyTorch. When
`modelSeeds` is omitted, the service preserves native behavior by generating
one random seed in `1..65536`.

`abag` is the service default and maps to the checkpoint optimized for
antibody-antigen complexes. Omitting `options.checkpoint` therefore selects
ABAG. `general` maps to the general-purpose `opendde.pt` checkpoint and may be
selected explicitly for ordinary non-antibody co-folding. The service never
falls back between variants: if the selected checkpoint is unavailable, the
request fails with `503 SERVICE_NOT_READY`.

Precomputed MSA is input data, not an inference option: its presence on a
protein or RNA entity enables the corresponding native MSA features. The resident engine must consume only uploaded A3M content, must not
accept arbitrary client filesystem paths, and must not contact external search
or template services. Template input and template search remain unsupported.

Device, precision, triangle-kernel choice, checkpoint filesystem paths, output
directories, and runtime mode are deployment profile settings, not request
fields.

## Response Body

```json
{
  "request_id": "optional-client-id",
  "input_id": "protein_atp",
  "model": "opendde_v1",
  "checkpoint": "abag",
  "options": {
    "sample_count": 1,
    "diffusion_steps": 200,
    "recycling_cycles": 10,
    "deterministic": false,
    "return_full_confidence": false
  },
  "precomputed_msa": {
    "used": false,
    "files": []
  },
  "predictions": [
    {
      "seed": 101,
      "rank": 0,
      "structure": "<mmCIF text>",
      "format": "cif",
      "summary_confidence": {
        "plddt": 82.0,
        "gpde": 6.2,
        "ptm": 0.71,
        "iptm": 0.64,
        "ranking_score": 0.654,
        "has_clash": false
      },
      "full_confidence": null
    }
  ],
  "warnings": [],
  "runtime_metrics": {}
}
```

- `predictions` contains one item per seed and returned sample.
- `rank` is the OpenDDE ranking order within a seed, starting at `0`.
- `structure` is complete mmCIF text and `format` is always `cif`.
- `summary_confidence` contains the six fields shown above for every standard
  OpenDDE prediction. Their numeric contracts are:

| Field | Type and range | Unit | Direction |
|---|---|---|---|
| `plddt` | number, `0..100` | unitless | higher is better |
| `gpde` | number, `0..32` | angstrom | lower is better |
| `ptm` | number, `0..1` | unitless | higher is better |
| `iptm` | number, `0..1` | unitless | higher is better |
| `ranking_score` | number, `-100..1` | unitless | higher is better |
| `has_clash` | boolean | - | `false` is better |

The `ranking_score` range follows OpenDDE v1's clash penalty: a clashing sample
is reduced by 100. The pLDDT value in this summary is already multiplied by 100;
clients must not multiply `82.0` again or reinterpret it as `0.82`.

- `full_confidence` contains native atom-level confidence by default. It is
  `null` only when the effective `return_full_confidence` value is false.
- `options` reports effective values so clients can reproduce the run.
- `precomputed_msa.used` is true exactly when at least one uploaded MSA was
  consumed. `files` is ordered by `sequence_index` and then `kind`; each item
  contains `sequence_index` (the zero-based index in `job.sequences`),
  `entity_type` (`proteinChain` or `rnaSequence`), `kind` (`paired` or
  `unpaired`), `part_name`, positive `size_bytes`, a lowercase 64-character
  `sha256`, and positive `sequence_count`.
- Consumers must tolerate additional native confidence and runtime metric fields,
  but the service must not rescale native values without documenting that field.

When full confidence is returned, its native `atom_plddt` values remain in
`0..1`; `token_pair_pde` and `token_pair_pae` remain in `0..32` angstrom, and
`contact_probs` remain in `0..1`. Optional native `chain_plddt` and
`chain_pair_plddt` fields also remain in `0..1`. Only the top-level summary
`plddt` field uses the 0-100 presentation scale.

For an MSA-assisted response, the required provenance object has this shape:

```json
{
  "used": true,
  "files": [
    {
      "sequence_index": 0,
      "entity_type": "proteinChain",
      "kind": "unpaired",
      "part_name": "protein_a_unpaired",
      "size_bytes": 12345,
      "sha256": "1f58a10ea50f62489f18f1526ca6ea21fbe9ea7f7ecb1062064127d01d22c0c8",
      "sequence_count": 512
    }
  ]
}
```

## Readiness

`/v1/health/ready` is the only auxiliary endpoint. A successful response is
exactly the following shape (values such as version and device name vary):

```json
{
  "status": "ready",
  "service": "opendde-mim",
  "model_id": "opendde_v1",
  "runtime": "resident-python",
  "ready": true,
  "details": {
    "hardware": {
      "devices": {
        "dev_mxcd": true,
        "dev_dri": true
      },
      "torch": {
        "version": "2.6.0",
        "cuda_available": true,
        "device_count": 1,
        "device_name": "MetaX GPU"
      }
    },
    "engine": {
      "initialized": true,
      "profile": "default",
      "model_root": "/models",
      "required_files": {
        "checkpoint/opendde_abag.pt": true,
        "common/components.cif": true,
        "common/components.cif.rdkit_mol.pkl": true
      },
      "checkpoints": {
        "general": {"available": false, "loaded": false},
        "abag": {"available": true, "loaded": true}
      },
      "last_error": null
    },
    "features": {
      "precomputed_protein_msa": true,
      "precomputed_rna_msa": true,
      "online_msa_search": false,
      "template": false
    },
    "limits": {
      "max_request_json_bytes": 1048576,
      "max_msa_file_bytes": 67108864,
      "max_msa_files": 16,
      "max_multipart_body_bytes": 269484032,
      "max_upload_seconds": 900,
      "max_concurrent_uploads": 2,
      "max_unpaired_msa_sequences": 16384,
      "max_paired_msa_sequences": 8192,
      "max_combined_msa_sequences_per_entity": 16384
    }
  }
}
```

All displayed keys are required and no additional keys are allowed in this
first-version readiness body. `version`, `device_name`, and `profile` are
non-empty strings; `device_count` is a non-negative integer; `last_error` is
always `null` in a `200` response. Feature values and limit values are the exact
deployment contract shown above. The endpoint returns `200` only when:

- both device files exist, CUDA is available, and `device_count >= 1`;
- the resident engine is initialized and the default ABAG checkpoint is loaded;
- every `required_files` value is `true`.

The optional general checkpoint may be unavailable without making the service
unready, but `loaded: true` always implies `available: true`. An unready endpoint
returns `503` using the error schema below, not a partial readiness object.

This minimal contract does not expose separate liveness, model-list, or metrics
endpoints.

## Docker Contract

```bash
: "${MIM_IMAGE:?Set MIM_IMAGE}"
: "${MIM_MODEL_HOST_ROOT:?Set MIM_MODEL_HOST_ROOT}"
MIM_API_PORT="${MIM_API_PORT:-18010}"

docker run --rm \
  --device=/dev/mxcd \
  --device=/dev/dri \
  --group-add video \
  --shm-size=16g \
  -p "${MIM_API_PORT}:8000" \
  -v "${MIM_MODEL_HOST_ROOT}:/models:ro" \
  -e MIM_PORT=8000 \
  -e MIM_MODEL_ROOT=/models \
  -e OPENDDE_ROOT_DIR=/models \
  "${MIM_IMAGE}" \
  python -m mim_service.opendde.runtime_cli serve
```

The image default command should be equivalent to
`python -m mim_service.opendde.runtime_cli serve`. The service listens on fixed
container port `8000`; `MIM_API_PORT` is only the host-side mapping. MSA files
arrive through the prediction API and are staged in service-private temporary
storage.

## Error Contract

Every non-2xx response from readiness or prediction uses exactly this shape:

```json
{
  "request_id": "server-generated-id",
  "error": {
    "code": "RESOURCE_LIMIT_EXCEEDED",
    "message": "options.sample_count must be between 1 and 5",
    "details": [
      {
        "field": "options.sample_count",
        "reason": "out_of_range"
      }
    ]
  }
}
```

`request_id`, `error.code`, and `error.message` are non-empty strings.
`error.details` is always an array and may be empty. Each detail has exactly two
keys: `field` is a JSON-style field path or `null`, and `reason` is a stable,
non-empty snake-case string. No additional fields are allowed at any level.

| Status | `error.code` | Meaning |
|---|---|---|
| `400` | `INVALID_JSON` | JSON body or multipart `request` part is not a parseable JSON object |
| `400` | `INVALID_MULTIPART` | Multipart framing or part cardinality/reference rules are invalid |
| `408` | `UPLOAD_TIMEOUT` | Multipart reception did not finish within 900 seconds |
| `413` | `PAYLOAD_TOO_LARGE` | JSON, MSA file, MSA count, or total-body limit exceeded |
| `415` | `UNSUPPORTED_MEDIA_TYPE` | Top-level or part media type is unsupported |
| `422` | `VALIDATION_ERROR` | Request schema or biological field validation failed |
| `422` | `INVALID_MSA` | A3M syntax, alphabet, query match, or entity/kind compatibility failed |
| `422` | `RESOURCE_LIMIT_EXCEEDED` | Seed-value, sample, diffusion, recycle, or MSA record-count limit exceeded |
| `429` | `UPLOAD_CAPACITY_EXCEEDED` | Both multipart upload-admission slots are occupied |
| `503` | `SERVICE_NOT_READY` | Accelerator, required assets, resident engine, or requested checkpoint is unavailable |
| `500` | `INFERENCE_FAILED` | Inference failed after validation |

Echo a valid client `request_id`; otherwise generate one, including for malformed
JSON and readiness errors. Do not expose host paths, tracebacks, exception text,
or checkpoint internals in `message` or `details`.

## Implementation Invariants

- Load and cache model modules and configured checkpoint variants inside the
  service process; never spawn the native CLI per request.
- Bound concurrent inference and serialize model-critical sections when needed.
- Enforce upload limits, seed-value validity, and inference-option upper bounds
  before enqueueing work; do not impose a seed-array length limit.
- When `modelSeeds` is omitted, generate exactly one seed in `1..65536`. Map the
  effective `sample_count` to native `N_sample` and
  `return_full_confidence` to native `need_atom_confidence`; their defaults are
  5 and `true`, respectively.
- Resolve `general` and `abag` only to files below the configured model root.
- Stream uploaded MSA parts into per-request temporary workspaces, verify their
  size, digest, A3M structure, and query match, and remove them after the
  response; never derive an internal path from a client filename or part name.
- Translate `precomputedMsa` references only to server-created native
  `pairedMsaPath`/`unpairedMsaPath` values. Enable native protein or RNA MSA
  featurization only for supplied data.
- Keep MSA generation, database search, and template preprocessing disabled;
  do not invoke network searches or silently download databases.
- Preserve native defaults unless this contract explicitly defines a MIM
  default, and echo effective options in the response.
