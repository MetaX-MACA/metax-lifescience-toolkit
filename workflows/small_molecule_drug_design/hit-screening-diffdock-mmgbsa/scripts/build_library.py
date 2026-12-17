"""
Build a small screening library: PLBenchmarks actives + DUD-E decoys.

Downloads a curated protein-ligand benchmark target (receptor PDB,
receptor-aligned ligand SDFs, experimental affinities) and DUD-E
property-matched decoys, samples a fixed-seed decoy subset, and writes a
screening library for the hit-screening-diffdock-mmgbsa workflow:

    library.sdf          # all compounds (actives + decoys), named records
    actives/<name>.sdf   # one SDF per active (receptor-aligned, MD-ready)
    labels.csv           # compound_id,label,source,exp_dG_kcal_mol
    receptor.pdb         # PLB receptor (use for BOTH docking and MD)
    dataset_report.json  # provenance: URLs, counts, per-ligand affinities

Labels are for post-hoc evaluation only (see references/evaluation.md).

Usage:
    python build_library.py --target cmet --n_decoys 64 \
        --outdir runs/cmet_2026-12-01/library/

Requirements: rdkit, numpy. Network access to raw.githubusercontent.com and
dude.docking.org (or pre-downloaded files via --plb_dir / --dude_dir).
"""

from __future__ import annotations

import argparse
import csv
import gzip
import json
import math
import shutil
import sys
import urllib.request
from pathlib import Path

import numpy as np

PLB_RAW = "https://raw.githubusercontent.com/openforcefield/protein-ligand-benchmark/main/data"
DUDE_BASE = "https://dude.docking.org/targets"

# PLB target name -> DUD-E target directory name
DUDE_NAMES = {"cmet": "met", "eg5": "kif11", "thrombin": "thrb", "cdk2": "cdk2"}

R_KCAL = 1.9872e-3  # kcal / mol / K
T_REF = 298.15

UNIT_TO_MOLAR = {
    "m": 1.0, "mm": 1e-3, "um": 1e-6, "µm": 1e-6, "nm": 1e-9, "pm": 1e-12,
}


def download(url: str, dest: Path) -> Path:
    dest.parent.mkdir(parents=True, exist_ok=True)
    print(f"  GET {url}")
    try:
        with urllib.request.urlopen(url, timeout=120) as resp, open(dest, "wb") as f:
            shutil.copyfileobj(resp, f)
    except Exception as exc:
        raise RuntimeError(
            f"Failed to download {url}: {exc}. Download it manually and pass "
            "--plb_dir / --dude_dir instead."
        ) from exc
    return dest


def parse_plb_ligands_yml(path: Path) -> dict[str, dict]:
    """Parse a PLBenchmarks ligands.yml without a YAML dependency.

    Schema (one top-level key per ligand):
        lig_x:
          measurement:
            type: ic50
            unit: uM
            value: 6.8
            error: 4.8
          name: lig_x
          smiles: '...'
    """
    ligands: dict[str, dict] = {}
    current = None
    for line in path.read_text().splitlines():
        if not line.strip() or line.lstrip().startswith("#"):
            continue
        if not line.startswith(" ") and line.rstrip().endswith(":"):
            current = line.strip()[:-1]
            ligands[current] = {}
            continue
        if current is None:
            continue
        stripped = line.strip()
        for key in ("value", "unit", "type", "error", "name"):
            if stripped.startswith(f"{key}:"):
                val = stripped.split(":", 1)[1].strip().strip("'\"")
                ligands[current].setdefault("measurement" if key in
                                            ("value", "unit", "type", "error")
                                            else "meta", {})[key] = val
    return ligands


def measurement_to_dg(meas: dict) -> tuple[float | None, str | None]:
    """Convert a PLB measurement to dG (kcal/mol, 298 K). Returns (dG, note)."""
    try:
        value = float(meas["value"])
    except (KeyError, ValueError):
        return None, "no numeric value"
    unit = str(meas.get("unit", "")).strip().lower()
    mtype = str(meas.get("type", "")).lower()
    if mtype in ("dg", "ddg", "delta_g") or unit in ("kcal/mol", "kcalmol-1"):
        return value, "energy as reported"
    if unit in ("kj/mol", "kilojoules", "kjmol-1"):
        return value / 4.184, "kJ/mol converted"
    if unit in UNIT_TO_MOLAR:
        molar = value * UNIT_TO_MOLAR[unit]
        if molar <= 0:
            return None, "non-positive concentration"
        return R_KCAL * T_REF * math.log(molar), f"{mtype or 'affinity'} {unit} -> dG"
    return None, f"unrecognized unit {unit!r}"


def read_sdf_records(path: Path) -> list:
    """Read an SDF (optionally gzipped) into a list of RDKit mols."""
    from rdkit import Chem

    if str(path).endswith(".gz"):
        with gzip.open(path, "rb") as f:
            supplier = Chem.ForwardSDMolSupplier(f)
            return [m for m in supplier if m is not None]
    supplier = Chem.SDMolSupplier(str(path))
    return [m for m in supplier if m is not None]


def split_sdf_records(path: Path, names: list[str], outdir: Path) -> dict[str, Path]:
    """Split a multi-record SDF into one file per record, matched by order."""
    from rdkit import Chem

    mols = read_sdf_records(path)
    if len(mols) != len(names):
        raise RuntimeError(
            f"{path}: {len(mols)} records but {len(names)} names in ligands.yml"
        )
    outdir.mkdir(parents=True, exist_ok=True)
    paths = {}
    for mol, name in zip(mols, names):
        mol.SetProp("_Name", name)
        out = outdir / f"{name}.sdf"
        w = Chem.SDWriter(str(out))
        w.write(mol)
        w.close()
        paths[name] = out
    return paths


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Build a screening library: PLBenchmarks actives + DUD-E decoys."
    )
    parser.add_argument(
        "--target",
        default="cmet",
        choices=sorted(DUDE_NAMES),
        help="PLBenchmarks target (default: cmet).",
    )
    parser.add_argument("--n_decoys", type=int, default=64,
                        help="Decoys to sample (default: 64).")
    parser.add_argument("--include_dude_actives", type=int, default=0,
                        help="Also add N DUD-E actives without exp dG (default: 0).")
    parser.add_argument("--seed", type=int, default=42, help="Sampling seed.")
    parser.add_argument("--plb_dir", default=None,
                        help="Use pre-downloaded PLB files from this directory "
                        "(expects ligands.yml, ligands.sdf, protein.pdb).")
    parser.add_argument("--dude_dir", default=None,
                        help="Use pre-downloaded DUD-E files from this directory "
                        "(expects decoys_final.sdf.gz, actives_final.sdf.gz).")
    parser.add_argument("--outdir", required=True, help="Output directory.")
    args = parser.parse_args()

    outdir = Path(args.outdir)
    outdir.mkdir(parents=True, exist_ok=True)
    raw = outdir / "raw"
    warnings: list[str] = []

    # --- PLB bundle ---
    plb_files = {"ligands.yml": None, "ligands.sdf": None, "protein.pdb": None}
    if args.plb_dir:
        for name in plb_files:
            src = Path(args.plb_dir) / name
            if not src.exists():
                print(f"ERROR: {src} not found", file=sys.stderr)
                sys.exit(1)
            plb_files[name] = src
    else:
        urls = {
            "ligands.yml": f"{PLB_RAW}/{args.target}/00_data/ligands.yml",
            "ligands.sdf": f"{PLB_RAW}/{args.target}/02_ligands/ligands.sdf",
            "protein.pdb": f"{PLB_RAW}/{args.target}/01_protein/crd/protein.pdb",
        }
        for name, url in urls.items():
            plb_files[name] = download(url, raw / "plb" / name)

    receptor_out = outdir / "receptor.pdb"
    shutil.copy(plb_files["protein.pdb"], receptor_out)

    # --- Actives ---
    ligand_meta = parse_plb_ligands_yml(plb_files["ligands.yml"])
    names = sorted(ligand_meta)
    active_paths = split_sdf_records(plb_files["ligands.sdf"], names, outdir / "actives")

    rows = []
    exp_report = {}
    for name in names:
        meas = ligand_meta[name].get("measurement", {})
        dg, note = measurement_to_dg(meas)
        if dg is None:
            warnings.append(f"{name}: no usable experimental value ({note})")
        exp_report[name] = {
            "exp_dG_kcal_mol": round(dg, 3) if dg is not None else None,
            "raw": meas,
            "conversion": note,
        }
        rows.append({
            "compound_id": name,
            "label": 1,
            "source": f"plb_{args.target}",
            "exp_dG_kcal_mol": round(dg, 4) if dg is not None else "",
        })
    print(f"Actives: {len(rows)} from PLB '{args.target}'")

    # --- DUD-E decoys (and optional actives) ---
    dude = DUDE_NAMES[args.target]
    dude_files = {}
    for name in ("decoys_final.sdf.gz", "actives_final.sdf.gz"):
        if args.dude_dir:
            src = Path(args.dude_dir) / name
            if not src.exists():
                print(f"ERROR: {src} not found", file=sys.stderr)
                sys.exit(1)
            dude_files[name] = src
        else:
            dude_files[name] = download(
                f"{DUDE_BASE}/{dude}/{name}", raw / "dude" / name
            )

    rng = np.random.default_rng(args.seed)
    decoys = read_sdf_records(dude_files["decoys_final.sdf.gz"])
    if len(decoys) < args.n_decoys:
        warnings.append(
            f"DUD-E '{dude}' has only {len(decoys)} decoys (< {args.n_decoys})"
        )
    idx = rng.choice(len(decoys), size=min(args.n_decoys, len(decoys)), replace=False)
    extra_mols: dict[str, object] = {}
    n_decoys = 0
    for i in idx:
        mol = decoys[int(i)]
        cid = f"dude_decoy_{n_decoys:04d}"
        mol.SetProp("_Name", cid)
        extra_mols[cid] = mol
        rows.append({"compound_id": cid, "label": 0, "source": f"dude_{dude}",
                     "exp_dG_kcal_mol": ""})
        n_decoys += 1

    n_dude_actives = 0
    if args.include_dude_actives > 0:
        dude_actives = read_sdf_records(dude_files["actives_final.sdf.gz"])
        idx = rng.choice(
            len(dude_actives),
            size=min(args.include_dude_actives, len(dude_actives)),
            replace=False,
        )
        for i in idx:
            mol = dude_actives[int(i)]
            cid = f"dude_active_{n_dude_actives:04d}"
            mol.SetProp("_Name", cid)
            extra_mols[cid] = mol
            rows.append({"compound_id": cid, "label": 1,
                         "source": f"dude_{dude}", "exp_dG_kcal_mol": ""})
            n_dude_actives += 1

    # --- Write library.sdf (one named record per compound) ---
    from rdkit import Chem

    library_path = outdir / "library.sdf"
    writer = Chem.SDWriter(str(library_path))
    for row in rows:
        cid = row["compound_id"]
        if row["source"].startswith("plb_"):
            mol = Chem.SDMolSupplier(str(active_paths[cid]))[0]
        else:
            mol = extra_mols[cid]
        mol.SetProp("_Name", cid)
        mol.SetProp("label", str(row["label"]))
        mol.SetProp("source", row["source"])
        writer.write(mol)
    writer.close()

    labels_path = outdir / "labels.csv"
    with open(labels_path, "w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=["compound_id", "label", "source",
                                          "exp_dG_kcal_mol"])
        w.writeheader()
        w.writerows(rows)

    report = {
        "target": args.target,
        "dude_target": dude,
        "seed": args.seed,
        "n_actives_plb": len(names),
        "n_actives_dude": n_dude_actives,
        "n_decoys": n_decoys,
        "sources": {
            "plb": f"{PLB_RAW}/{args.target}" if not args.plb_dir else args.plb_dir,
            "dude": f"{DUDE_BASE}/{dude}" if not args.dude_dir else args.dude_dir,
        },
        "affinities": exp_report,
        "warnings": warnings,
    }
    with open(outdir / "dataset_report.json", "w") as f:
        json.dump(report, f, indent=4)

    print(f"\nLibrary: {len(rows)} compounds "
          f"({len(names) + n_dude_actives} actives, {n_decoys} decoys)")
    print(f"  {library_path}")
    print(f"  {labels_path}")
    print(f"  {receptor_out}")
    print(f"  {outdir / 'dataset_report.json'}")
    for w in warnings:
        print(f"WARNING: {w}", file=sys.stderr)


if __name__ == "__main__":
    main()
