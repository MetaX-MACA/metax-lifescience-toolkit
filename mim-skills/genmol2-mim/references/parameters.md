# GenMol V2 MIM parameters

## Request conventions

- Null or absent `smiles` performs de novo generation.
- Send `temperature`, `noise`, `gamma`, and `min_add_len` as JSON numbers.
- Omit deprecated `step_size`; compatibility value `1` has no tuning effect.
- Use optional `gamma` in the range 0.0–1.0.
- Use `min_add_len` in the range 1–128.
- Use optional `filter`, then validate fragment preservation independently.
- Mount `model_v2.ckpt` under the configured model root.
- Use host API port 18005 by default and verify model ID `genmol-v2` through
  `/v1/models`.

## Workflow inference

Without `task`, the MIM infers:

- null or mask-only input: de novo;
- SAFE containing `[*{min-max}]`: masked-template completion;
- two dot-separated attachment fragments: one-step linker design;
- other SMILES or SAFE: fragment/superstructure completion.

Use explicit `task` only for native bracket-SAFE paths. An explicit
`fragment_completion` or `linker_design_onestep` request defaults to filtering
when `filter` is omitted.

## SAFE patterns inherited from the GenMol workflow

- De novo compatibility input: `[*{20-30}]`; v2 also accepts null/absent input.
- Scaffold decoration: `<scaffold_safe>.[*{10-15}]`.
- Motif extension: `[*{5-10}].<motif_safe>.[*{5-10}]`.
- Lead optimization: encode the hit, then replace a fragment with `[*{5-12}]`.

Use `safe-mol` to convert ordinary SMILES when constructing these masked SAFE
templates. A simple ring scaffold may require falling back to the original
SMILES before appending the mask. Wider mask ranges increase diversity; tighter
ranges constrain the approximate generated region.

## Tuning

- Increase `temperature` for broader sampling; keep it within 0.01–10.0.
- Keep `noise` within 0.0–2.0 for standard requests. Explicit native tasks can
  use up to 5.0 when their workflow requires the extended sampling range.
- Use `gamma` for v2 guidance; zero disables it.
- Use `min_add_len` to control the minimum inserted MASK-token count.
- Enable `filter` when fragment preservation matters, expecting fewer results.
- Omit `step_size` from new requests.
- Use `QED` for heuristic drug-likeness ranking and `LogP` for lipophilicity,
  not as direct evidence of molecular quality.

Maintain separate regression fixtures for de novo, masked-template, fragment,
and linker workflows when changing defaults.
