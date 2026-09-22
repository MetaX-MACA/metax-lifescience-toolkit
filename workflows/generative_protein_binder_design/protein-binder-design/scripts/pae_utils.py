# SPDX-FileCopyrightText: Copyright (c) 2026 MetaX Integrated Circuits (Shanghai) Co., Ltd. All rights reserved.
# SPDX-License-Identifier: Apache-2.0 OR CC-BY-4.0

"""PAE matrix parsing and inter-chain (ipAE) computation.

Inter-chain PAE (ipAE) is the mean Predicted Aligned Error over the
binder↔target residue pairs. Lower = more confident that the binder docks
to the intended target epitope (PXDesign AF2-IG-easy threshold: ipAE < 10.85 Å).

Supported input formats
- mmCIF (Boltz2 with ``write_full_pae=True``; AlphaFold3 / ModelCIF format)
- JSON sidecar (e.g. ``{"pae": [[...]]}``; or a bare 2D list)
- NumPy ``.npy`` / ``.npz`` file

The PAE matrix is indexed in chain-appearance order. For a binder of length
``L_b`` followed by a target of length ``L_t``, the inter-chain blocks are
``pae[:L_b, L_b:]`` (binder→target) and ``pae[L_b:, :L_b]`` (target→binder);
ipAE is the mean of both.

This module depends only on numpy (already required by ``scripts/metrics.py``).
"""
from __future__ import annotations

import json
from pathlib import Path

import numpy as np

_PAE_CATEGORY = "_ma_qa_metric_local"
_PAE_FIELD = "pae_matrix"
_PAE_LABEL_ASYM = "label_asym_id"


def parse_pae_matrix(path: str | Path) -> np.ndarray:
    """Load a PAE matrix from a ``.cif`` / ``.json`` / ``.npy`` file.

    Returns
    -------
    numpy.ndarray of shape ``(N, N)`` where ``N`` is the total residue count.
    """
    p = Path(path)
    suffix = p.suffix.lower()
    if suffix in (".npy",):
        return np.asarray(np.load(p), dtype=float)
    if suffix in (".npz",):
        z = np.load(p)
        for k in ("pae", "pae_matrix", "predicted_aligned_error"):
            if k in z:
                return np.asarray(z[k], dtype=float)
        # fall back to the first array
        return np.asarray(z[z.files[0]], dtype=float)
    if suffix == ".json":
        data = json.loads(p.read_text())
        if isinstance(data, dict):
            for k in ("pae", "pae_matrix", "predicted_aligned_error"):
                if k in data:
                    return np.asarray(data[k], dtype=float)
        return np.asarray(data, dtype=float)
    if suffix in (".cif", ".mmcif"):
        pae, _chain_starts = _parse_cif_pae(p.read_text())
        return pae
    raise ValueError(
        f"unrecognized PAE file extension {suffix!r}; expected .cif/.mmcif/.json/.npy/.npz"
    )


def _parse_cif_pae(cif_text: str) -> tuple[np.ndarray, dict[str, int]]:
    """Extract the PAE matrix and per-chain start indices from a mmCIF string.

    Parses a ``_ma_qa_metric_local`` ``loop_`` block whose
    ``pae_matrix`` column stores each row as a comma-separated list of floats.
    Chain start indices come from the first ``label_asym_id`` occurrence per
    chain in the loop body.

    Returns
    -------
    pae : numpy.ndarray, shape ``(N, N)``
    chain_starts : dict mapping ``label_asym_id`` → 0-based row index
    """
    lines = cif_text.splitlines()
    block_start = None
    block_columns: list[str] = []
    for i, line in enumerate(lines):
        if line.strip() != "loop_":
            continue
        # collect the column names that follow
        cols: list[str] = []
        j = i + 1
        while j < len(lines):
            stripped = lines[j].strip()
            if not stripped or stripped.startswith("#"):
                j += 1
                continue
            if stripped.startswith("_"):
                cols.append(stripped)
                j += 1
            else:
                break
        if any(c == f"{_PAE_CATEGORY}.{_PAE_FIELD}" for c in cols):
            block_start = i + 1 + len(cols)
            block_columns = cols
            break
    if block_start is None:
        raise ValueError(
            f"mmCIF does not contain a {_PAE_CATEGORY}.{_PAE_FIELD} loop_ block; "
            "for Boltz2, set write_full_pae=True; for OpenFold3, PAE may not be "
            "exposed — fall back to complex_pde_score as an aggregate proxy."
        )
    pae_col = block_columns.index(f"{_PAE_CATEGORY}.{_PAE_FIELD}")
    try:
        asym_col = block_columns.index(f"{_PAE_CATEGORY}.{_PAE_LABEL_ASYM}")
    except ValueError:
        asym_col = None

    rows: list[list[float]] = []
    asym_per_row: list[str | None] = []
    for k in range(block_start, len(lines)):
        s = lines[k].strip()
        if not s or s.startswith("#"):
            continue
        if s == "loop_" or s.startswith("stop_"):
            break
        if s.startswith("data_") or s.startswith("save_"):
            break
        # If we hit another category, this loop_ block has ended.
        if s.startswith("_"):
            break
        # Handle multi-line values wrapped with leading semicolons (e.g. Boltz2
        # may wrap long PAE rows). Accumulate until we have a complete row.
        if s.startswith(";"):
            buf = []
            j = k + 1
            while j < len(lines):
                inner = lines[j].strip()
                if inner == ";":
                    break
                buf.append(inner)
                j += 1
            pae_str = ",".join(buf)
            row_values = [float(x.strip()) for x in pae_str.split(",") if x.strip()]
            rows.append(row_values)
            asym_per_row.append(None)
            k = j
            continue
        tokens = s.split()
        if len(tokens) <= pae_col:
            continue
        try:
            row_values = [float(x) for x in tokens[pae_col].split(",")]
        except ValueError as exc:
            raise ValueError(
                f"could not parse PAE row at line {k + 1}: {tokens[pae_col][:60]!r} "
                f"(note: standard mmCIF requires no whitespace inside the comma list)"
            ) from exc
        rows.append(row_values)
        asym_per_row.append(
            tokens[asym_col]
            if (asym_col is not None and asym_col < len(tokens) and asym_col < pae_col)
            else None
        )

    if not rows:
        raise ValueError("no data rows found in _ma_qa_metric_local loop")
    n = len(rows)
    for idx, r in enumerate(rows):
        if len(r) != n:
            raise ValueError(
                f"PAE row {idx} has {len(r)} entries; expected {n} (square matrix)"
            )
    pae = np.asarray(rows, dtype=float)
    chain_starts: dict[str, int] = {}
    for i_row, asym in enumerate(asym_per_row):
        if asym and asym not in chain_starts:
            chain_starts[asym] = i_row
    return pae, chain_starts


def inter_chain_mean_pae(pae: np.ndarray, n_binder: int) -> float:
    """Mean PAE over the binder↔target inter-chain blocks.

    Parameters
    ----------
    pae : (N, N) PAE matrix with binder rows first (indices ``0..n_binder-1``).
    n_binder : number of binder residues. Must satisfy ``0 < n_binder < N``.

    Returns
    -------
    float
        Mean of the binder→target and target→binder blocks, in Å.
    """
    pae = np.asarray(pae, dtype=float)
    if pae.ndim != 2 or pae.shape[0] != pae.shape[1]:
        raise ValueError(f"PAE matrix must be square; got shape {pae.shape}")
    n = pae.shape[0]
    if n == 0:
        raise ValueError("PAE matrix is empty")
    if not (0 < n_binder < n):
        raise ValueError(f"n_binder must be in (0, {n}); got {n_binder}")
    binder_to_target = pae[:n_binder, n_binder:]
    target_to_binder = pae[n_binder:, :n_binder]
    return float(0.5 * (binder_to_target.mean() + target_to_binder.mean()))


def ipae_from_complex(
    complex_path: str | Path,
    binder_chain: str,
    target_chain: str | None = None,
    n_binder: int | None = None,
) -> float:
    """Compute ipAE from a co-folded complex artifact.

    Parameters
    ----------
    complex_path : path to a ``.cif`` / ``.json`` / ``.npy`` containing the PAE matrix.
    binder_chain : ``label_asym_id`` of the binder (e.g. ``"A"``). Used only when
        chain start indices can be read from a mmCIF ``_ma_qa_metric_local`` block.
    target_chain : ``label_asym_id`` of the target. Same caveats as ``binder_chain``.
        If ``None``, all residues after the binder block are treated as target.
    n_binder : explicit binder residue count. Overrides chain-based inference.
        Required for ``.json`` / ``.npy`` files that don't carry chain metadata.

    Returns
    -------
    float
        ipAE in Å.
    """
    p = Path(complex_path)
    inferred_n_binder = n_binder
    if p.suffix.lower() in (".cif", ".mmcif"):
        pae, chain_starts = _parse_cif_pae(p.read_text())
        if inferred_n_binder is None and binder_chain in chain_starts:
            b_start = chain_starts[binder_chain]
            # binder length = (next chain's start) - (binder's start)
            sorted_starts = sorted(chain_starts.values())
            b_idx = sorted_starts.index(b_start)
            if b_idx + 1 < len(sorted_starts):
                inferred_n_binder = sorted_starts[b_idx + 1] - b_start
            else:
                inferred_n_binder = pae.shape[0] - b_start
    else:
        pae = parse_pae_matrix(p)

    if inferred_n_binder is None:
        raise ValueError(
            "could not infer binder residue count from this file; "
            "pass n_binder=<binder_length> explicitly"
        )
    return inter_chain_mean_pae(pae, inferred_n_binder)