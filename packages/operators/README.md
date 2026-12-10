# Operators

This package contains the ground-truth operator definitions for the TOP Assist application.
The package uses only the Python standard library; it does not introduce any dependencies and does not rely on any libraries that are currently used in `backend` in case those libraries are ever removed from it and then needlessly kept in deployed applications through this package.

## Versioning

The package follows [Semantic Versioning](https://semver.org/).
Every change to the package's contents (`src/`), including the data in `data.csv`, requires a version bump in `pyproject.toml`, so that a version number always identifies one exact set of operators.
Bump the version once per pull request, not once per commit.

Choose the part of the version to increment by the most significant change:

- **Major** (`1.4.2` → `2.0.0`): changes that can break code or stored results that rely on the operators, e.g. removing or renaming an operator, renaming or removing a column, or changing what `load_operators` returns.
- **Minor** (`1.4.2` → `1.5.0`): changes that keep existing operators usable but can change analysis results, e.g. adding an operator or changing the meaning of an existing operator's definition or evidence.
- **Patch** (`1.4.2` → `1.4.3`): changes that do not affect meaning, e.g. fixing typos, rewording without changing the meaning, or correcting the formatting of a source.
