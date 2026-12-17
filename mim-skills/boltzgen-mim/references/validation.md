# BoltzGen Validation

Validate both the API mechanics and the scientific shape of the result
before declaring a run successful.

## Response Checks

- `output_dir` echoes the logical run name sent in the request, or the
  MIM-generated UUID if the request did not supply one. Save this value
  if you want to keep the caller's bookkeeping label for the run.
- `summary.num_designs_generated` matches the requested `num_designs`
  (the MIM does not cache between requests, so no "reused" cases).
- `final_designs` is a non-empty list of `{name, structure, format}` dicts
  when `budget > 0`; each entry's `structure` is a non-empty string and
  `format` is `"cif"` or `"pdb"`.
- `intermediate_ranked` (when present) follows the same shape as `final_designs`.
- `metrics_csv` is a non-empty string (the per-design metrics CSV text).
- `results_pdf_b64`, if present, decodes to a valid PDF payload.

## Artifact Checks

- Every entry in `final_designs` was saved to disk as `{name}.{format}`
  (typically via `Path(f"final_design_{rank:03d}.{format}").write_text(structure)`).
- `metrics_csv` was written to a `.csv` file.
- If `results_pdf_b64` was present, it was decoded and saved as `.pdf`.
- If `intermediate_archive_b64` was present (only when
  `include_intermediate_archive=true`), it was base64-decoded, saved as
  `.tar.gz`, and extracted.
- For `protein-small_molecule`, the affinity step populated metrics;
  for `peptide-anything` and `nanobody-anything`, `design_folding` and the
  largest hydrophobic patch metric are absent (this is expected).

## Scientific Sanity Checks

- Visualize a few of the saved `final_design_*.cif` files in PyMOL or
  ChimeraX; confirm that designed binders make plausible contacts with the
  target binding site.
- Inspect `all_designs_metrics.csv`: median `filter_rmsd_design` should be
  in a reasonable range (often <3 Å for good designs); ALA/GLY fractions
  should not be excessive unless `filter_biased=false`.
- For designs against a specified binding site, verify the binding-site
  residues have non-zero contacts in the metrics.
- Treat any downstream binding affinity, expression, or stability claim as
  unverified without orthogonal experimental or simulation evidence.

## Cross-Machine Specifics

- For existing MIM API requests, every design is in the JSON body — nothing
  extra to fetch.
- For local Docker, the same payload shape applies; the caller's
  `output_dir` is a logical label, not a directory to inspect.
- If a run fails with HTTP 422 mentioning a missing file, the YAML
  referenced a `path:` that was not in `attachments`, not inline in
  `content:`, and not on the MIM's filesystem. Add the file to one of
  those places and retry.

## Run Hygiene

- The MIM does not cache intermediate designs between requests, so an
  interrupted run must be restarted from scratch. Save the response JSON
  and all returned `.cif` files as soon as a run finishes.
- Save the raw response JSON next to the saved designs; it is the
  authoritative record of which protocol, parameters, and spec were used.
- Do not overwrite previous runs by reusing the same `output_dir` label
  unless you intend to keep them grouped — pick a fresh label (or move
  the prior JSON record out of the way) for a new run.
- When iterating on filter thresholds, run a small `num_designs` (e.g.
  `200`) end-to-end with each new filter setting rather than trying to
  reuse a prior run. Once filters have converged, scale up to
  `10_000`–`60_000` for the final design sweep.
