# GenMol V2 validation

## Service checks

- Wait for `/v1/health/ready` before inference.
- Confirm `/v1/models` contains an OpenAI-style `data` entry with ID
  `genmol-v2`.
- If readiness fails, inspect missing model files, load error, active profile,
  runtime, GPU status, and working directory.
- Confirm the API health checks use the configured host port.

## Contract and response checks

- Send numeric values for `temperature`, `noise`, `gamma`, and `min_add_len`.
- Omit `step_size` in new requests.
- Require HTTP success and response `status: "success"`.
- Require `molecules` to be a list whose items contain `smiles` and `score`.
- Accept fewer outputs than requested after invalid-generation, uniqueness, or
  filtering; report the actual count.

## Chemistry checks

- Parse every returned SMILES and canonicalize before checking uniqueness.
- Check QED scores are normally between 0 and 1.
- Interpret LogP as lipophilicity rather than overall quality.
- For conditioned generation, independently test retained substructures even
  when `filter=true`.
- For scaffold decoration, motif extension, and lead optimization, retain the
  exact SAFE template alongside the original SMILES and verify the intended
  scaffold or motif independently.
- For linker design, verify both endpoint fragments and reject outputs that
  retain attachment dummy atoms or disconnected components unexpectedly.
- Screen reactive groups, salts, PAINS/alerts, extreme molecular size, and
  implausible structures before downstream use.

## Artifact and reproducibility checks

- Save raw response JSON when reproducibility or debugging matters.
- Save ranked `smiles` and `score` columns in `.smi` or `.tsv` form.
- Record model ID, task, exact input, payload parameters, returned count, and
  filtering state.
- Report artifact paths and values derived from the actual response; do not
  describe a prepared but unexecuted script as a successful inference.
