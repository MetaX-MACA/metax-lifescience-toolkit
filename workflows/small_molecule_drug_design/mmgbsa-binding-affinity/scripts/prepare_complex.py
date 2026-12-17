"""
Prepare a solvated protein-ligand complex for openmm-mim MD + MM/GBSA rescoring.

Takes a raw receptor PDB and a docked ligand SDF (3D coordinates in the
receptor frame), fixes the protein, merges the ligand, solvates/ionizes,
parameterizes the ligand, and writes everything the downstream stages need:

    complex_solvated.pdb   # protein + ligand + water + ions, with box vectors
    ligand.xml             # OpenMM ffxml with ligand parameters (mount into the MIM)
    ligand.sdf             # copy of the ligand SDF (rescoring input)
    prep_report.json       # provenance: force fields, charges, box, warnings

The same ligand force field and charge method are used for MD (via ligand.xml)
and MM/GBSA rescoring (compute_mmgbsa.py re-derives them from the SDF),
keeping the consistency contract intact.

Usage:
    python prepare_complex.py \
        --protein_pdb 1H1S.pdb \
        --ligand_sdf CHEMBL388978.sdf \
        --ligand_resname UNK \
        --output_dir compounds/CHEMBL388978/

Requirements:
    - openmm, openmmforcefields, openff-toolkit, rdkit, pdbfixer
    - --charge_method am1bcc additionally needs AmberTools' sqm on PATH
"""

from __future__ import annotations

import argparse
import json
import shutil
import sys
from pathlib import Path

import numpy as np

import openmm
import openmm.app as app
import openmm.unit as unit

# Bundled force-field/bond-definition assets: ff14SB + phosaa14SB cover
# standard residues plus common phosphorylated residues (TPO/SEP/PTR), which
# amber14-all.xml alone does not parameterize correctly in this pipeline.
SOFTWARE_DIR = Path(__file__).resolve().parents[1] / "software"
PROTEIN_FF_FILES = (SOFTWARE_DIR / "ff14SB.xml", SOFTWARE_DIR / "phosaa14SB.xml")
app.Topology.loadBondDefinitions(str(SOFTWARE_DIR / "tpo_bonds.xml"))

CHARGE_METHODS = ("am1bcc", "mmff94", "gasteiger")


def assign_ligand_charges(molecule, method: str = "am1bcc") -> None:
    """Assign partial charges to an OpenFF Molecule, in place."""
    if method not in CHARGE_METHODS:
        raise ValueError(
            f"unknown charge method {method!r}; choose from {CHARGE_METHODS}"
        )
    if method == "am1bcc" and shutil.which("sqm") is None:
        raise RuntimeError(
            "AM1-BCC charges need AmberTools (sqm) on PATH, and AmberTools has "
            "no PyPI distribution: install it (conda-forge 'ambertools', or a "
            "source build) and put its bin/ on PATH, or use --charge_method "
            "mmff94 or gasteiger (RDKit charges: cruder, for screening and "
            "tests)."
        )
    molecule.assign_partial_charges(method)


STANDARD_RESIDUES = frozenset(
    "ALA ARG ASN ASP CYS GLN GLU GLY HID HIE HIP HIE HIS ILE LEU LYN LYS "
    "MET PHE PRO SER THR TRP TYR VAL".split()
)


def fix_protein(protein_pdb: Path, ph: float, replace_nonstandard: bool):
    """Fix the receptor. Returns (topology, positions, report).

    Uses force-field-driven hydrogen addition (ff14SB + phosaa14SB) instead of
    PDBFixer's addMissingHydrogens so that phosphorylated residues (TPO/SEP/
    PTR) keep their phosphate and correct protonation. Internal sequence gaps
    and heavy-atom-truncated residues fail loudly (force-field template
    mismatch) rather than being silently rebuilt.
    """
    from pdbfixer import PDBFixer

    fixer = PDBFixer(str(protein_pdb))

    # Drop missing residues at chain termini (they would otherwise be built
    # as long dangling loops); internal gaps are rejected below.
    fixer.findMissingResidues()
    chains = list(fixer.topology.chains())
    trimmed = []
    for key in list(fixer.missingResidues):
        if key[1] in (0, len(list(chains[key[0]].residues()))):
            trimmed.append(str(key))
            del fixer.missingResidues[key]
    if fixer.missingResidues:
        raise ValueError(
            f"Unexpected internal gaps: {fixer.missingResidues}. Rebuild them "
            "with an external tool first; this stage does not model loops."
        )

    # Do NOT replace nonstandard residues by default: phosphothreonine (TPO)
    # would be converted back to THR, silently losing a phosphate that may be
    # functionally important. --replace_nonstandard remains an explicit opt-in.
    fixer.findNonstandardResidues()
    nonstandard = [
        f"{res.name} {res.chain.id}:{res.id}->{replacement}"
        for res, replacement in fixer.nonstandardResidues
    ]
    if replace_nonstandard and nonstandard:
        fixer.replaceNonstandardResidues()

    # Remove only crystallographic solvent; keep caps/cofactors and let the
    # force-field template check below decide whether they are supported.
    modeller = app.Modeller(fixer.topology, fixer.positions)
    modeller.delete(
        [r for r in modeller.topology.residues() if r.name in ("HOH", "WAT")]
    )

    atoms_before = {}
    for r in modeller.topology.residues():
        if r.name not in STANDARD_RESIDUES:
            atoms_before[f"{r.name} {r.chain.id}:{r.id}"] = sorted(
                a.name for a in r.atoms()
            )

    ff = app.ForceField(*(str(p) for p in PROTEIN_FF_FILES))
    # Existing hydrogens on nonstandard residues are retained; standard
    # residues are protonated at the requested pH.
    modeller.addHydrogens(
        ff, pH=ph, platform=openmm.Platform.getPlatformByName("CPU")
    )
    # Fails here if any residue (standard or not) lacks a template or atoms.
    ff.createSystem(modeller.topology, nonbondedMethod=app.NoCutoff)

    atoms_after = {}
    for r in modeller.topology.residues():
        if r.name not in STANDARD_RESIDUES:
            atoms_after[f"{r.name} {r.chain.id}:{r.id}"] = sorted(
                a.name for a in r.atoms()
            )
    hydrogens_added = {
        k: sorted(set(atoms_after.get(k, [])) - set(atoms_before.get(k, [])))
        for k in set(atoms_before) | set(atoms_after)
    }
    hydrogens_added = {k: v for k, v in hydrogens_added.items() if v}

    report = {
        "ph": ph,
        "terminal_gaps_trimmed": trimmed,
        "internal_gaps_rebuilt": {},
        "nonstandard_residues": nonstandard,
        "nonstandard_replaced": bool(replace_nonstandard and nonstandard),
        "preserved_residues": atoms_after,
        "nonstandard_hydrogens_added": hydrogens_added,
        "protein_forcefields": [p.name for p in PROTEIN_FF_FILES],
    }
    return modeller.topology, modeller.positions, report


def load_ligand(ligand_sdf: Path, charge_method: str, ligand_resname: str):
    """Load the docked ligand SDF; return (OpenFF Molecule, openmm topology, positions)."""
    from openff.toolkit import Molecule
    from openff.units import unit as off_unit

    mol = Molecule.from_file(str(ligand_sdf), allow_undefined_stereo=True)
    if isinstance(mol, list):
        mol = mol[0]
    if not mol.conformers:
        raise ValueError(
            f"Ligand SDF has no 3D conformer: {ligand_sdf}. The ligand pose must "
            "carry docked coordinates in the receptor frame."
        )
    assign_ligand_charges(mol, charge_method)

    lig_top = mol.to_topology().to_openmm()
    for res in lig_top.residues():
        res.name = ligand_resname
    lig_pos = mol.conformers[0].m_as(off_unit.nanometers)
    return mol, lig_top, lig_pos * unit.nanometer


def write_ligand_ffxml(generator, ligand_mol, ligand_xml: Path, ff, topology) -> str:
    """Serialize the ligand residue template as a standalone ffxml for the MIM.

    Preferred path: let the template generator write the ffxml while serving a
    real createSystem() call, so the residue name matches the actual topology
    (openmmforcefields >= 0.15, `debug_ffxml_filename`). Fallback for older
    versions: serialize via generate_residue_template() and round-trip
    validate. Either way the produced XML is validated by rebuilding a
    ForceField from protein + water + ligand.xml and creating a System.
    """
    method = "debug_ffxml_filename"
    if hasattr(generator, "debug_ffxml_filename"):
        generator.debug_ffxml_filename = str(ligand_xml)
        ff.createSystem(
            topology,
            nonbondedMethod=app.PME,
            nonbondedCutoff=1.0 * unit.nanometer,
            constraints=app.HBonds,
        )
    if not ligand_xml.exists():
        method = "generate_residue_template"
        ffxml_text = generator.generate_residue_template(ligand_mol)
        ligand_xml.write_text(ffxml_text)

    # Validate: the XML must load standalone and parameterize this topology.
    ff_check = app.ForceField(
        *(str(p) for p in PROTEIN_FF_FILES), "amber14/tip3pfb.xml", str(ligand_xml)
    )
    ff_check.createSystem(
        topology,
        nonbondedMethod=app.PME,
        nonbondedCutoff=1.0 * unit.nanometer,
        constraints=app.HBonds,
    )
    return method


def prepare_complex(
    protein_pdb: Path,
    ligand_sdf: Path,
    ligand_resname: str,
    output_dir: Path,
    charge_method: str = "am1bcc",
    ligand_ff: str = "openff-2.2.0",
    water_ff: str = "amber14/tip3pfb.xml",
    water_model: str = "tip3p",
    padding_nm: float = 1.0,
    ionic_strength_molar: float = 0.15,
    ph: float = 7.0,
    replace_nonstandard: bool = False,
) -> dict:
    output_dir.mkdir(parents=True, exist_ok=True)
    warnings = []

    print("--- Fixing receptor with PDBFixer ---")
    protein_top, protein_pos, fixer_report = fix_protein(
        protein_pdb, ph, replace_nonstandard
    )
    if fixer_report["nonstandard_residues"] and not replace_nonstandard:
        warnings.append(
            "Nonstandard residues kept: "
            + ", ".join(fixer_report["nonstandard_residues"])
            + ". Preserved and parameterized with ff14SB + phosaa14SB "
            "(nonstandard_replaced=False); common phosphorylated residues "
            "(TPO/SEP/PTR) are covered, other PTMs may need extra templates."
        )
    print(f"  {fixer_report}")

    print("--- Loading and charging ligand ---")
    ligand_mol, lig_top, lig_pos = load_ligand(ligand_sdf, charge_method, ligand_resname)
    print(f"  {ligand_mol.n_atoms} atoms, resname {ligand_resname}, charges: {charge_method}")

    print("--- Merging receptor + ligand ---")
    modeller = app.Modeller(protein_top, protein_pos)
    modeller.add(lig_top, lig_pos)

    print("--- Solvating ---")
    ff = app.ForceField(*(str(p) for p in PROTEIN_FF_FILES), water_ff)
    from openmmforcefields.generators import SMIRNOFFTemplateGenerator

    # Register the ligand template before solvation so every later
    # createSystem() call sees the full template set.
    generator = SMIRNOFFTemplateGenerator(
        molecules=[ligand_mol], forcefield=ligand_ff
    )
    ff.registerTemplateGenerator(generator.generator)
    modeller.addSolvent(
        ff,
        model=water_model,
        padding=padding_nm * unit.nanometer,
        ionicStrength=ionic_strength_molar * unit.molar,
        neutralize=True,
    )
    n_atoms = modeller.topology.getNumAtoms()
    print(f"  Solvated system: {n_atoms} atoms")

    print("--- Parameterizing ligand and validating system ---")

    ligand_xml = output_dir / "ligand.xml"
    try:
        ffxml_method = write_ligand_ffxml(
            generator, ligand_mol, ligand_xml, ff, modeller.topology
        )
    except Exception as exc:
        raise RuntimeError(
            f"Failed to parameterize the system: {exc}. If the error names a "
            "nonstandard residue, the force field has no template for it; "
            "remove or cap it, or rerun with --replace_nonstandard."
        ) from exc
    print(f"  Wrote ligand ffxml via {ffxml_method}: {ligand_xml}")

    # Final system for the energy smoke test (template generator still registered)
    system = ff.createSystem(
        modeller.topology,
        nonbondedMethod=app.PME,
        nonbondedCutoff=1.0 * unit.nanometer,
        constraints=app.HBonds,
    )
    # Persisted for the rescoring stage's charge/LJ parity check.
    (output_dir / "explicit_system.xml").write_text(
        openmm.XmlSerializer.serialize(system)
    )

    print("--- Energy smoke test (100-step minimization) ---")
    integrator = openmm.VerletIntegrator(0.001 * unit.femtoseconds)
    ctx = openmm.Context(
        system, integrator, openmm.Platform.getPlatformByName("CPU")
    )
    ctx.setPositions(modeller.positions)
    e0 = ctx.getState(getEnergy=True).getPotentialEnergy()
    openmm.LocalEnergyMinimizer.minimize(
        ctx, tolerance=100 * unit.kilojoule_per_mole / unit.nanometer,
        maxIterations=100,
    )
    e1 = ctx.getState(getEnergy=True).getPotentialEnergy()
    print(
        f"  E_initial = {e0.value_in_unit(unit.kilocalorie_per_mole):.1f}, "
        f"E_min100 = {e1.value_in_unit(unit.kilocalorie_per_mole):.1f} kcal/mol"
    )
    if not np.isfinite(e0.value_in_unit(unit.kilocalorie_per_mole)):
        warnings.append(
            "Initial energy is NaN/Inf: severe clashes or bad parameters. "
            "Inspect the complex before running MD."
        )
    # Write the minimized coordinates, not the pre-minimization ones.
    modeller.positions = ctx.getState(getPositions=True).getPositions()
    del ctx

    print("--- Writing outputs ---")
    complex_pdb = output_dir / "complex_solvated.pdb"
    with open(complex_pdb, "w") as f:
        app.PDBFile.writeFile(modeller.topology, modeller.positions, f, keepIds=True)
    # Charged ligand for the rescoring stage: guarantees the MD charges are
    # reused verbatim instead of being recomputed from the SDF.
    (output_dir / "charged_ligand.json").write_text(ligand_mol.to_json())
    ligand_sdf_out = output_dir / "ligand.sdf"
    shutil.copy(ligand_sdf, ligand_sdf_out)

    box = modeller.topology.getPeriodicBoxVectors()
    report = {
        "protein_pdb": str(protein_pdb),
        "ligand_sdf": str(ligand_sdf),
        "ligand_resname": ligand_resname,
        "protein_ff": "ff14SB.xml + phosaa14SB.xml",
        "water_ff": water_ff,
        "water_model": water_model,
        "ligand_ff": ligand_ff,
        "charge_method": charge_method,
        "padding_nm": padding_nm,
        "ionic_strength_molar": ionic_strength_molar,
        "n_atoms": n_atoms,
        "box_vectors_nm": [
            [round(x, 4) for x in vec.value_in_unit(unit.nanometer)] for vec in box
        ] if box is not None else None,
        "pdbfixer": fixer_report,
        "energy_check_kcal_mol": {
            "initial": round(e0.value_in_unit(unit.kilocalorie_per_mole), 1),
            "minimized_100": round(e1.value_in_unit(unit.kilocalorie_per_mole), 1),
        },
        "mim_forcefields": [
            "ff14SB.xml",
            "phosaa14SB.xml",
            water_ff,
            "ligand.xml",
        ],
        "warnings": warnings,
    }
    report_path = output_dir / "prep_report.json"
    with open(report_path, "w") as f:
        json.dump(report, f, indent=4)

    print(f"  complex_solvated.pdb: {complex_pdb}")
    print(f"  ligand.xml: {ligand_xml}")
    print(f"  ligand.sdf: {ligand_sdf_out}")
    print(f"  prep_report.json: {report_path}")
    for w in warnings:
        print(f"WARNING: {w}", file=sys.stderr)
    return report


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Prepare a solvated protein-ligand complex for openmm-mim MD "
        "and MM/GBSA rescoring."
    )
    parser.add_argument("--protein_pdb", required=True, help="Raw receptor PDB.")
    parser.add_argument(
        "--ligand_sdf",
        required=True,
        help="Docked ligand SDF with 3D coordinates in the receptor frame.",
    )
    parser.add_argument(
        "--ligand_resname",
        default="UNL",
        help="Residue name assigned to the ligand (default: UNL). Pass the same "
        "value to compute_mmgbsa.py --ligand_resname.",
    )
    parser.add_argument(
        "--charge_method",
        default="am1bcc",
        choices=list(CHARGE_METHODS),
        help="Ligand partial charges (default: am1bcc, needs AmberTools' sqm on "
        "PATH). Must match compute_mmgbsa.py --charge_method.",
    )
    parser.add_argument(
        "--ligand_ff",
        default="openff-2.2.0",
        help="Small-molecule SMIRNOFF force field (default: openff-2.2.0). Must "
        "match the rescoring stage.",
    )
    parser.add_argument(
        "--water_ff", default="amber14/tip3pfb.xml", help="Water force field XML."
    )
    parser.add_argument(
        "--water_model",
        default="tip3p",
        help="Water box geometry for solvation (default: tip3p).",
    )
    parser.add_argument(
        "--padding_nm",
        type=float,
        default=1.0,
        help="Solvent padding around the solute in nm (default: 1.0).",
    )
    parser.add_argument(
        "--ionic_strength_molar",
        type=float,
        default=0.15,
        help="Ionic strength for solvation in M (default: 0.15).",
    )
    parser.add_argument(
        "--ph",
        type=float,
        default=7.0,
        help="pH for protonation states (default: 7.0).",
    )
    parser.add_argument(
        "--replace_nonstandard",
        action="store_true",
        help="Replace nonstandard residues with their standard counterparts "
        "(e.g. TPO -> THR). Default: keep them.",
    )
    parser.add_argument("--output_dir", required=True, help="Output directory.")
    args = parser.parse_args()

    protein_pdb = Path(args.protein_pdb)
    ligand_sdf = Path(args.ligand_sdf)
    for label, path in [("Protein PDB", protein_pdb), ("Ligand SDF", ligand_sdf)]:
        if not path.exists():
            print(f"ERROR: {label} not found: {path}", file=sys.stderr)
            sys.exit(1)

    prepare_complex(
        protein_pdb=protein_pdb,
        ligand_sdf=ligand_sdf,
        ligand_resname=args.ligand_resname,
        output_dir=Path(args.output_dir),
        charge_method=args.charge_method,
        ligand_ff=args.ligand_ff,
        water_ff=args.water_ff,
        water_model=args.water_model,
        padding_nm=args.padding_nm,
        ionic_strength_molar=args.ionic_strength_molar,
        ph=args.ph,
        replace_nonstandard=args.replace_nonstandard,
    )


if __name__ == "__main__":
    main()
