# OpenDDE MIM Parameter Guidance

Keep biological inputs under `job` and service-supported inference controls
under `options`. Precomputed MSA references belong to protein or RNA entities
and resolve to files uploaded in the same multipart request. Do not pass native
CLI flags or container paths through the HTTP request.

## Job Document

One request contains one job:

```json
{
  "job": {
    "name": "example_job",
    "modelSeeds": [101],
    "sequences": [
      {
        "proteinChain": {
          "sequence": "ACDEFGHIKLMNPQRSTVWY",
          "count": 1,
          "id": ["A"]
        }
      }
    ]
  }
}
```

- Use a filename-safe `name` even though the HTTP response is inline.
- Use `modelSeeds` when runs need to be compared or reproduced. It accepts any
  non-empty number of unique integers, each from `0` through `4294967295`;
  omission follows native OpenDDE behavior and generates one random seed from
  `1` through `65536`. The API does not impose a seed-count limit.
- Every `sequences` item has exactly one entity key.
- `count` is positive. If `id` is supplied, it contains one unique chain ID per
  copy.

## Entity Guidance

### Protein

- Use `proteinChain.sequence` with the standard amino-acid alphabet plus `X`.
- Modifications use `ptmType: "CCD_<code>"` and 1-based `ptmPosition`.
- To use precomputed MSA, add `precomputedMsa` with `unpairedPart`,
  `pairedPart`, or both. The values are multipart part names, not filenames or
  paths.
- Do not use `pairedMsaPath`, `unpairedMsaPath`, or `templatesPath` in an API
  request. The service does not perform MSA or template searches.

### DNA And RNA

- Use `dnaSequence` for DNA and `rnaSequence` for RNA.
- Model two DNA strands as two entities with distinct IDs.
- Nucleic-acid modifications use `modificationType` and 1-based
  `basePosition`.
- RNA may add `precomputedMsa: {"unpairedPart": "<part-name>"}`. DNA and RNA
  paired MSA are not supported.
- Do not send `unpairedMsaPath` through the API.

### Ligands And Ions

- Use `CCD_ATP`-style values for known CCD ligands or a valid SMILES string.
- Use an unprefixed CCD component name such as `MG` for an ion.
- Do not use `FILE_` ligand references in HTTP requests. The service contract
  intentionally has no client-visible filesystem namespace.

### Covalent Bonds

- Use `covalent_bonds`, never the legacy `constraint` field.
- Entity, copy, and position references are 1-based.
- Verify atom names against the corresponding residue or ligand representation.

## Precomputed MSA Uploads

Use `application/json` when no entity has `precomputedMsa`. When at least one
entity references an MSA, send `multipart/form-data` containing exactly one
`application/json` part named `request` and one `text/plain` A3M part for every
reference.

```json
{
  "proteinChain": {
    "sequence": "ACDEFGHIKLMNPQRSTVWY",
    "count": 1,
    "id": ["A"],
    "precomputedMsa": {
      "unpairedPart": "protein_a_unpaired",
      "pairedPart": "protein_a_paired"
    }
  }
}
```

- Part names match `[A-Za-z0-9][A-Za-z0-9._-]{0,63}`; `request` is reserved.
- Every MSA part name is referenced exactly once and appears exactly once.
  Reusing a part for another entity or kind, sending an unreferenced part, or
  naming a missing part is invalid.
- `precomputedMsa` contains at least one allowed key and no extra keys. Protein
  accepts `unpairedPart` and `pairedPart`; RNA accepts only `unpairedPart`.
- `pairedPart` is valid only when the job contains at least two distinct protein
  sequences. It is rejected for a monomer or a homomer because OpenDDE's native
  featurizer does not consume paired MSA in those cases.
- Each A3M is 1 byte to 64 MiB; a request has at most 16 A3M files. The complete
  multipart body is at most `269484032` bytes and must finish uploading within
  900 seconds. The JSON document is at most 1 MiB.
- The first A3M record is the query. After removing lowercase insertions and
  `-`/`.` gaps and uppercasing, it must exactly match the entity sequence.
- After removing lowercase insertions and `.` characters, every A3M record has
  exactly the query length in aligned uppercase/gap columns.
- An unpaired A3M has at most 16,384 records and a paired A3M at most 8,192. For
  one protein entity, paired plus unpaired records total at most 16,384; larger
  inputs are rejected instead of silently cropped.
- The uploaded MSA applies to all copies declared by that entity's `count`.
- Do not add `use_msa` or `use_rna_msa`: valid uploaded data enables the
  corresponding OpenDDE featurizer automatically.
- The service stages uploads in a private temporary directory and reports their
  byte size, SHA-256, and record count in `precomputed_msa`. Client filenames
  and part names never become server paths.

Uploaded A3M files must already exist. This API does not search for homologs,
generate alignments, fetch databases, accept templates, or call a remote MSA
service.

## Inference Options

```json
{
  "options": {
    "checkpoint": "abag",
    "sample_count": 5,
    "diffusion_steps": 200,
    "recycling_cycles": 10,
    "deterministic": false,
    "return_full_confidence": true
  }
}
```

- `sample_count` defaults to the native value of 5 and is limited to 1-5. Use
  one sample only as an explicit runtime-saving override, such as for a smoke
  test.
- `diffusion_steps` is limited to 1-200 and `recycling_cycles` to 1-10. Keep the
  defaults of 200 and 10 unless the user asks for a deliberate runtime/quality
  tradeoff.
- A request returns one prediction set for every seed, so the total is
  `len(modelSeeds) * sample_count` when seeds are supplied. There is no
  seed-count limit, although runtime and response size grow linearly. Values
  outside the sample, diffusion, recycle, seed-value, or MSA limits fail before
  inference with `422 RESOURCE_LIMIT_EXCEEDED`; the service does not clamp them
  silently.
- Precomputed protein and RNA MSA uploads are supported. MSA generation,
  database-backed search, and all template input/preprocessing remain outside
  the first-version API contract and must not be enabled by hidden defaults.
- `deterministic` requests deterministic algorithms but does not guarantee
  identical results across image, checkpoint, framework, or hardware changes.
- `return_full_confidence` defaults to `true`, matching native atom-confidence
  output. Set it to `false` explicitly when summary confidence is sufficient;
  this can materially reduce response size.

## Checkpoint Selection

- `checkpoint: "abag"` maps to `opendde_abag.pt`, which is optimized for
  antibody-antigen assemblies.
- `abag` is the API default. Omitting `options.checkpoint` selects it.
- Keep `abag` for antibody design candidate evaluation and antibody-antigen
  co-folding. It may also be sent explicitly when recording the complete
  effective request is useful.
- `checkpoint: "general"` maps to the optional service-managed `opendde.pt`
  checkpoint. Select it explicitly when the general-purpose checkpoint is
  intended for ordinary non-antibody co-folding.
- Checkpoint aliases are stable API values. Clients never send
  `--load_checkpoint_path` or a filesystem path.
- Readiness requires the default ABAG asset and reports availability for both
  aliases. An unsupported alias or unavailable selected checkpoint must fail
  prediction with a structured `422` or `503` response; the service never falls
  back between variants.

## Profile-Owned Settings

Do not expose these as request fields:

- accelerator device and framework backend;
- precision and triangle-kernel selection;
- model/checkpoint filesystem paths;
- temporary input and output directories, including staged MSA paths;
- runtime mode, worker count, or concurrency implementation;
- native `opendde pred` command-line strings.

These belong to the deployment profile. Only fields declared in the API schema
may change prediction behavior; omitted request fields must not be replaced by
extra hidden sampling or preprocessing overrides.
