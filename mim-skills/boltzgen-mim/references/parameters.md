# BoltzGen Parameter Guidance

Use conservative defaults for examples unless the user explicitly asks to
tune runtime or filtering.

## Protocol Selection

Pick the protocol from the design-target pair; it controls which steps run
and which inverse-folding defaults apply.

| Protocol | When to use |
|----------|-------------|
| `protein-anything` | Designing a protein binder against a protein or peptide target (default). |
| `peptide-anything` | Designing a (cyclic) peptide against a protein. |
| `protein-small_molecule` | Designing a protein binder against a small molecule. |
| `antibody-anything` | Designing antibody CDRs. |
| `nanobody-anything` | Designing nanobody CDRs. |

## Sampling Knobs

- `num_designs`: native and API default `10_000`; use a smaller explicit
  value for smoke tests. Production runs commonly use `10_000`–`60_000`.
  More candidates raise the chance of finding good
  binders at the cost of GPU time.
- `diffusion_batch_size`: native automatic default: `1` below 100 designs,
  otherwise `10`. Override it only when needed. Larger batches are faster, but
  designs generated in the same batch share the same sampled binder length
  (and other random choices), so a very large batch with few total designs
  will not evenly sample length space.
- `step_scale`, `noise_scale`: leave on the default schedule for typical
  use. Set a fixed value (e.g. `step_scale=1.8`) when reproducing a known
  result.
- `recycling_steps`: default `3`. Increase for difficult targets at the
  cost of runtime.

## Filtering Knobs

- `budget`: size of the final diversity-optimized set. Native and API default
  `30`. After
  a first run, change this freely without rerunning the expensive steps.
- `alpha`: trade-off between quality (`0.0`) and diversity (`1.0`) in the
  final selection. Default `0.001` for most protocols, `0.01` for
  `peptide-anything`.
- `filter_biased`: when `true` (default), caps amino-acid composition
  outliers (ALA, GLY, GLU, LEU, VAL). Set `false` to inspect raw
  compositions.
- `refolding_rmsd_threshold`: RMSD cutoff used by filters; lower is
  stricter. Typical values `2.0`–`3.0`.
- `additional_filters`: hard filters as `feature>threshold` or
  `feature<threshold`. Single-quote strings in shell commands so `<` and
  `>` are not interpreted.
- `metrics_override`: per-metric inverse-importance weights as
  `metric_name=weight`. Larger weight down-ranks that metric. Use
  `metric_name=none` to remove a metric entirely.
- `size_buckets`: optional `min-max:count` cap on designs in each length
  range.

### Filter pass semantics

- The final selection is a quality+diversity ranking, **not** a hard gate:
  designs that fail one or more filters are penalized in ranking but still
  fill `final_designs` up to `budget` when fewer designs pass. Always check
  the per-design `pass_<feature>_filter` columns in `all_designs_metrics.csv`
  instead of assuming every returned final design passed all filters.
- `summary.num_designs_passed_filter` counts designs passing **all**
  registered filters (the native `pass_filters` column in the metrics CSV).
  It can be much lower than `len(final_designs)` — with strict thresholds
  (or the default `designfolding-filter_rmsd` filter) it is often `0` for
  small runs, even though `final_designs` is full.
- `metrics.filter_pass_rate` follows the same definition
  (`num_designs_passed_filter / num_designs`).

## Design Specification Tips

- All residue indices in the YAML are **1-based** and use the canonical
  mmCIF `label_asym_id`, not the author `auth_asym_id`. Verify indices in
  mol* viewer before submitting a full run.
- File paths in the YAML are relative to the YAML file's own directory on
  the MIM. When the caller and MIM live on different machines, the MIM
  resolves `path:` references in this order: the entity's own `content:`
  field, then the request-level `attachments` map, then an explicitly mounted
  absolute container path.
- Run `check` (or the equivalent MIM preflight) before a full run to verify
  the binding site colors correctly in the output mmCIF.

## Response Controls

- `include_intermediate_archive`: default `false`. When `true`, the response
  carries `intermediate_archive_b64` — a base64 tar.gz of the full
  intermediate design tree. Can be 100–600 MB for production runs.
  Leave `false` unless you need every intermediate CIF.
- `final_designs` size is bounded by `budget` (typically 10–60 entries).
  `intermediate_ranked` carries the top-N designs before diversity selection;
  it can be larger than `final_designs` but still well within typical HTTP
  payload limits.
