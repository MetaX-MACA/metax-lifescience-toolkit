# OpenMM MD Notes

OpenMM performs molecular mechanics simulations for prepared systems. It is
appropriate for:

- short API smoke tests from a known-good PDB and force field;
- energy minimization and local relaxation;
- equilibrium or production MD when the system is prepared and parameterized;
- performance checks on a fixed benchmark input;
- comparing runtime stability across platforms.

OpenMM does not automatically solve:

- missing atoms, residues, protonation states, or biologically correct starting
  states;
- ligand, metal, cofactor, or nonstandard residue parameterization;
- membrane building or complex solvation protocols unless the workflow includes
  those preparation steps;
- proof that a simulation is scientifically converged.

## Reporting discipline

When presenting results, distinguish:

- runtime success from scientific validity;
- a short smoke test from production MD;
- energy minimization from equilibrated dynamics;
- accelerator execution from CPU fallback.

Never infer binding affinity, docking quality, conformational convergence, or
biological mechanism from a short OpenMM MIM smoke test alone.

## Common instability signals

- NaN or infinite potential energy.
- Extremely high temperature after a few steps.
- Exploding box volume or density.
- Constraint failures.
- Immediate failure during force-field template matching.

Treat these as input or setup problems first: structure geometry, hydrogens,
missing templates, ligand parameters, timestep, or force-field compatibility.
