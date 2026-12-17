"""
Batch DiffDock docking through the diffdock-mim service.

Docks every compound in a library SDF against one receptor, saves ranked pose
SDFs per compound, and writes a summary poses.csv with the best-confidence
pose per compound. Resumable: compounds with a successful result.json are
skipped on reruns.

Usage:
    python batch_diffdock.py \
        --receptor library/receptor.pdb \
        --library library/library.sdf \
        --outdir poses/ \
        --num_poses 10

Service: diffdock-mim at DIFFDOCK_MIM_BASE_URL (default
http://localhost:${MIM_API_PORT:-18003}), route
/molecular-docking/diffdock/generate. See mim-skills/diffdock-mim/SKILL.md.

Requirements: requests (no RDKit needed; SDF records are split textually).
"""

from __future__ import annotations

import argparse
import csv
import json
import os
import sys
import time
from pathlib import Path

import requests

ROUTE = "/molecular-docking/diffdock/generate"


def split_sdf_records(text: str) -> list[tuple[str, str]]:
    """Split a multi-record SDF into (name, record_text) pairs.

    Record names come from the first line of each record (the SDF title).
    Unnamed records get a positional fallback name.
    """
    records = []
    for i, chunk in enumerate(text.split("$$$$")):
        # Drop the single separator newline left by the split, so the first
        # line is the record title (empty title = unnamed record).
        if chunk.startswith("\n"):
            chunk = chunk[1:]
        if not chunk.strip():
            continue
        first_line = chunk.splitlines()[0].strip() if chunk.splitlines() else ""
        name = first_line or f"compound_{i:04d}"
        records.append((name, chunk.strip("\n") + "\n$$$$\n"))
    return records


def strip_to_atom_records(pdb_path: Path) -> str:
    """DiffDock requires ATOM records only: strip headers, water, HETATM."""
    lines = [
        line
        for line in pdb_path.read_text().splitlines()
        if line.startswith("ATOM")
    ]
    if not lines:
        raise ValueError(f"{pdb_path} has no ATOM records")
    return "\n".join(lines)


def dock_one(
    base_url: str,
    receptor_text: str,
    ligand_sdf: str,
    num_poses: int,
    timeout: float,
    post=requests.post,
) -> dict:
    """One docking call. `post` is injectable for testing."""
    payload = {
        "protein": receptor_text,
        "ligand": ligand_sdf,
        "ligand_file_type": "sdf",
        "num_poses": num_poses,
        "time_divisions": 20,
        "steps": 18,
        "save_trajectory": False,
    }
    response = post(
        f"{base_url}{ROUTE}",
        json=payload,
        headers={"Content-Type": "application/json"},
        timeout=timeout,
    )
    response.raise_for_status()
    return response.json()


def save_result(outdir: Path, compound_id: str, result: dict) -> dict:
    """Write pose SDFs + result.json; return the poses.csv row."""
    poses = result.get("ligand_positions", [])
    scores = result.get("position_confidence", [])
    if not poses:
        raise RuntimeError("service returned no poses")

    comp_dir = outdir / compound_id
    comp_dir.mkdir(parents=True, exist_ok=True)
    best_conf = None
    best_file = None
    for rank, (pose_sdf, conf) in enumerate(zip(poses, scores), start=1):
        pose_path = comp_dir / f"pose_rank{rank}.sdf"
        pose_path.write_text(pose_sdf, encoding="utf-8")
        if best_conf is None:
            best_conf, best_file = conf, pose_path
    summary = {
        "compound_id": compound_id,
        "n_poses": len(poses),
        "best_confidence": best_conf,
        "best_pose_file": str(best_file),
        "status": "ok",
    }
    with open(comp_dir / "result.json", "w") as f:
        json.dump({"summary": summary, "position_confidence": scores}, f, indent=4)
    return summary


def already_done(outdir: Path, compound_id: str) -> bool:
    result_path = outdir / compound_id / "result.json"
    if not result_path.exists():
        return False
    try:
        with open(result_path) as f:
            return json.load(f)["summary"]["status"] == "ok"
    except (json.JSONDecodeError, KeyError):
        return False


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Batch DiffDock docking through diffdock-mim (resumable)."
    )
    parser.add_argument("--receptor", required=True, help="Receptor PDB.")
    parser.add_argument(
        "--library",
        required=True,
        help="Multi-record library SDF (e.g. from build_library.py).",
    )
    parser.add_argument("--outdir", required=True, help="Output directory for poses.")
    parser.add_argument("--num_poses", type=int, default=10,
                        help="Poses per compound (default: 10, max 100).")
    parser.add_argument("--limit", type=int, default=None,
                        help="Dock only the first N compounds (pilot runs).")
    parser.add_argument("--timeout", type=float, default=600.0,
                        help="Per-request timeout in seconds (default: 600).")
    parser.add_argument("--retries", type=int, default=2,
                        help="Retries per compound on failure (default: 2).")
    args = parser.parse_args()

    base_url = (
        os.environ.get("DIFFDOCK_MIM_BASE_URL")
        or f"http://localhost:{os.environ.get('MIM_API_PORT', '18003')}"
    ).rstrip("/")
    outdir = Path(args.outdir)
    outdir.mkdir(parents=True, exist_ok=True)

    receptor_text = strip_to_atom_records(Path(args.receptor))
    records = split_sdf_records(Path(args.library).read_text())
    if args.limit:
        records = records[: args.limit]
    print(f"Receptor: {args.receptor} (ATOM-only)")
    print(f"Library: {len(records)} compounds; service: {base_url}")

    rows = []
    n_done = n_failed = n_skipped = 0
    for i, (name, sdf_text) in enumerate(records, start=1):
        if already_done(outdir, name):
            n_skipped += 1
            with open(outdir / name / "result.json") as f:
                rows.append(json.load(f)["summary"])
            continue

        last_err = None
        for attempt in range(1, args.retries + 2):
            try:
                t0 = time.time()
                result = dock_one(
                    base_url, receptor_text, sdf_text, args.num_poses, args.timeout
                )
                summary = save_result(outdir, name, result)
                rows.append(summary)
                n_done += 1
                print(
                    f"[{i}/{len(records)}] {name}: best_conf="
                    f"{summary['best_confidence']:.3f} "
                    f"({time.time() - t0:.0f}s)"
                )
                last_err = None
                break
            except Exception as exc:  # noqa: BLE001 - record and move on
                last_err = exc
                print(f"[{i}/{len(records)}] {name}: attempt {attempt} failed: {exc}",
                      file=sys.stderr)
                time.sleep(5 * attempt)
        if last_err is not None:
            n_failed += 1
            rows.append({
                "compound_id": name,
                "n_poses": 0,
                "best_confidence": "",
                "best_pose_file": "",
                "status": f"failed: {last_err}",
            })

    poses_csv = Path(args.outdir).parent / "poses.csv"
    with open(poses_csv, "w", newline="") as f:
        writer = csv.DictWriter(
            f,
            fieldnames=["compound_id", "n_poses", "best_confidence",
                        "best_pose_file", "status"],
        )
        writer.writeheader()
        writer.writerows(rows)

    print(f"\nDone: {n_done} docked, {n_skipped} resumed, {n_failed} failed")
    print(f"Wrote {poses_csv}")
    if n_failed:
        print("Failed compounds are marked in poses.csv; rerun to retry them.",
              file=sys.stderr)
        sys.exit(2)


if __name__ == "__main__":
    main()
