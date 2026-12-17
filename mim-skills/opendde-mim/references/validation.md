# OpenDDE MIM Validation

Validate deployment readiness, API behavior, returned artifacts, and scientific
sanity separately.

## Deployment Checks

- `/v1/health/ready` does not return `200` until the runtime profile,
  accelerator, default ABAG checkpoint, `components.cif`, RDKit cache, and
  resident engine are usable.
- A `200` readiness response has the exact required `status`, `service`,
  `model_id`, `runtime`, `ready`, and typed `details` schema from `api.md`,
  including fixed MSA feature flags and upload limits; a `503` uses the common
  error schema instead of a partial readiness body.
- Local readiness polling stops after 300 seconds, reports the timeout, prints
  `docker logs opendde-mim`, and exits nonzero.
- The public HTTP contract contains only readiness and prediction; it does not
  expose separate liveness, model-list, or metrics endpoints.
- The host model directory is mounted at `/models` read-only.
- The host port maps to container port `8000`, and the service uses
  `MIM_PORT=8000`.
- Both `/dev/mxcd` and `/dev/dri` are exposed with `video` group access.

## Request Checks

- Top level contains one `job`, not a native CLI list or an `input.json` path.
- A request without MSA is `application/json`. A request with `precomputedMsa`
  is `multipart/form-data` with exactly one `application/json` `request` part
  and exactly the referenced `text/plain` A3M parts.
- `job.name` is safe and `job.sequences` is non-empty.
- Each sequence item contains exactly one supported entity key.
- Entity `count`, ID cardinality, alphabets, and modification positions validate.
- Covalent references are in range and use `covalent_bonds`, not `constraint`.
- The JSON document contains no `*Path`, `FILE_...`, checkpoint path, device,
  dtype, kernel, output-directory, or native CLI arguments.
- Every MSA part name matches the fixed safe-name pattern, is present exactly
  once, and is referenced exactly once. There are no extra form fields,
  unreferenced files, duplicate parts, empty parts, or client-controlled paths.
- Protein `precomputedMsa` contains paired and/or unpaired A3M part references;
  RNA contains only an unpaired reference; DNA, ligand, and ion entities contain
  none. `precomputedMsa` is invalid in an `application/json` request because no
  uploaded part can resolve it.
- A protein `pairedPart` is accepted only when the job has at least two distinct
  protein sequences; monomer and homomer requests cannot upload data the native
  featurizer would ignore.
- Each MSA is valid UTF-8 A3M without NUL bytes. Its normalized first/query
  record exactly matches the corresponding entity sequence, and its parsed
  record count is positive. Every record has the query's aligned column count
  after lowercase insertions and `.` characters are removed.
- Unpaired A3M depth is at most 16,384, paired A3M depth is at most 8,192, and
  one protein entity's paired plus unpaired depth is at most 16,384; the service
  does not silently crop an oversized upload.
- The JSON is at most 1 MiB, each MSA is at most 64 MiB, at most 16 MSA files
  are supplied, the complete multipart body is at most `269484032` bytes, and
  upload reception stops after 900 seconds. At most two uploads are admitted
  concurrently.
- `options` contains only checkpoint selection, sampling controls,
  determinism, and confidence-return controls; it contains no search-backed
  preprocessing controls.
- `modelSeeds` is a non-empty array of unique unsigned 32-bit values when
  present, with no array-length limit. When omitted, exactly one random seed in
  `1..65536` is generated. `sample_count` is 1-5 and defaults to 5,
  `diffusion_steps` is 1-200 and defaults to 200, and `recycling_cycles` is
  1-10 and defaults to 10. Effective seed count multiplied by sample count
  determines the prediction count. `return_full_confidence` defaults to `true`.
- An omitted checkpoint resolves to the `abag` default. Antibody design
  candidate evaluation and antibody-antigen co-folding retain `abag`; ordinary
  non-antibody co-folding may select `general` explicitly. An unavailable
  selected checkpoint fails instead of falling back to the other variant.
- An out-of-range resource value returns `422 RESOURCE_LIMIT_EXCEEDED` before
  queueing or inference and is never silently clamped.
- Options omitted by the client are not replaced by undocumented behavior
  overrides.
- MSA presence, not a client `use_msa` or `use_rna_msa` option, enables native
  MSA featurization. No request triggers MSA generation or template processing.

## Response Checks

- `request_id` is present and `input_id` matches `job.name`.
- `model`, `checkpoint`, and effective `options` are reported.
- `precomputed_msa.used` and `files` report exactly the MSA inputs consumed. For
  every uploaded file, verify the sequence index, entity type, MSA kind, part
  name, byte count, SHA-256, and parsed record count against the submitted data.
- `predictions` contains the expected number of seeds times samples.
- Every prediction has a seed, rank, non-empty CIF string, and
  `format: "cif"`.
- Every prediction has a summary confidence object. Full confidence is present
  by default and is `null` only when `return_full_confidence` is explicitly
  false.
- Summary `plddt` is in 0-100, `gpde` is in 0-32 angstrom, `ptm` and `iptm` are
  in 0-1, `ranking_score` is in -100 to 1, and `has_clash` is boolean.
- Full-confidence `atom_plddt` and optional native chain pLDDT values remain in
  0-1; they are not confused with the summary pLDDT presentation scale.
- Warnings and runtime metrics are preserved rather than discarded.
- Every non-2xx response has exactly `request_id` and an `error` object with
  `code`, `message`, and an always-present `details` array. Each detail has
  exactly `field` and `reason`.
- Malformed multipart, upload timeout/size/media failures, invalid A3M, invalid
  schemas, exhausted upload admission, and unready services use the status and
  stable error code defined in `api.md` without beginning inference.

## Artifact Checks

- Save every CIF with its seed and rank in the filename.
- Save the matching summary confidence object and the raw response.
- For MSA-assisted predictions, retain the original A3M files and verify their
  hashes against the response provenance.
- Confirm each CIF parses with a trusted structural-biology parser.
- Confirm expected chain/entity counts, ligand identities, modifications, and
  covalent connectivity.
- Do not overwrite structures when multiple seeds or samples are returned.

## Scientific Sanity

- Review confidence and clash fields for every ranked prediction.
- Inspect local confidence at interfaces, not only global averages.
- Compare alternative samples before selecting a representative structure.
- Treat a short toy sequence as a smoke test only.
- For release validation, compare a representative system against an accepted
  reference with the same image, checkpoint, inputs, seeds, and options.

## Implementation Validation

Before considering the future `mim_service` complete, verify in the built image
that:

- the default command is `python -m mim_service.opendde.runtime_cli serve`;
- the resident engine loads or caches checkpoint variants in-process;
- request handling does not spawn `opendde pred` or another inference process;
- inference concurrency is bounded and model-critical work is serialized when
  required;
- request resource limits are validated before inference is enqueued;
- the service accepts any non-empty number of valid unique seed values, does
  not introduce an implementation-only seed-count cap, and generates exactly
  one random seed in `1..65536` when `modelSeeds` is omitted;
- multipart parsing is streaming, enforces byte/time/concurrency limits even
  without a trustworthy `Content-Length`, and does not buffer complete files;
- uploaded A3M files are isolated per request, mapped to fixed server-created
  native paths, and removed after every success or failure;
- client filenames, part names, JSON values, and symlinks cannot choose or
  escape a server path;
- protein paired/unpaired and RNA unpaired A3M content reaches the corresponding
  native OpenDDE MSA featurizer, including mixed jobs where only some entities
  have uploaded MSA;
- model assets are never downloaded silently or written into `/models`;
- the resident engine does not generate protein/RNA MSA, run template
  preprocessing, or make external search requests;
- default container tests include a real MetaX inference and validate the
  returned CIF, confidence objects, and precomputed-MSA provenance.
