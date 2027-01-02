<!--
SPDX-FileCopyrightText: 2026 Deutsche Telekom Technik GmbH
SPDX-License-Identifier: CC-BY-4.0
-->

# QGIS Python development in VS Code

## One-time setup

Requirements:

- Windows: QGIS installed through the standalone installer or OSGeo4W, and Git
  Bash
- Linux: QGIS installed with Python bindings available to `python3`
- the VS Code extensions recommended by this workspace

From a terminal in the plugin root, run:

```bash
bash scripts/setup-qgis-dev.sh
```

The argument takes precedence over `QGIS_ROOT`. On Windows, run the script from
Git Bash, not WSL. Without an argument, the script uses `QGIS_ROOT` when set;
otherwise, it finds the newest installation below `C:\Program Files\QGIS*`.
For a particular standalone or OSGeo4W installation, pass its root directory:

```bash
bash scripts/setup-qgis-dev.sh 'C:\Program Files\QGIS 3.40.7'
```

For an OSGeo4W installation, pass the OSGeo4W root rather than its QGIS app
directory. For example, a debug build at `C:\OSGeo4W\apps\qgis-ltr-dev` is
selected from this command:

```bash
bash scripts/setup-qgis-dev.sh 'C:\OSGeo4W'
```

When a root contains multiple QGIS environments, the script selects the first
available environment in this order: `qgis-ltr-dev`, `qgis-dev`, `qgis-ltr`,
then `qgis`.

On Linux, the script uses `QGIS_ROOT` or the supplied directory if provided;
otherwise, it detects the QGIS installation from the `qgis` command on `PATH`.
For example, `/usr/share/qgis` is a valid explicit installation directory. The
script uses `python3` and requires that it can import `qgis.core`; distro
installations typically provide the bindings as system Python packages.

Then reload the VS Code window. The shared workspace settings point to `.venv`
so VS Code can discover the platform-specific interpreter. If VS Code has
cached a previously selected interpreter, run **Python: Select Interpreter**
once and choose the interpreter in `.venv`.

The setup script also initializes the repository's Git submodules, including
nested submodules. It does not create virtual environments or install
development requirements inside submodules. Existing submodule environments
are left unchanged.

It installs the pinned development packages from `requirements-dev.txt` into
the local environment. This guarantees that pytest, QGIS stubs, and PyQt5 stubs
are available even when the QGIS installation does not include them. The stub
packages provide completion, type information, and navigation for the native
QGIS and Qt APIs.

For a Git checkout, the setup script installs the root repository's
pre-commit configuration in the root and every initialized submodule, using
the root `.venv`. The root hook is skipped when the plugin is not a Git
checkout. After installing each hook, setup deletes `pre-commit.legacy`,
including custom hooks that pre-commit moved there. Checks configured only in
those hooks will not run. Back up any hook logic you want to keep before
running setup. A `pre-commit.legacy.disabled` file is deleted only if it
contains just `#!/bin/bash`.

Every run deletes an existing `.venv` and creates it from scratch, then
reinstalls the development packages and pre-commit hooks. Packages installed
into `.venv` manually are therefore lost. Rerun the script after a QGIS or
Python upgrade. On Windows, close VS Code first if `.venv` cannot be deleted
because its interpreter is in use. The generated `.venv`, including
`.venv/qgis-dev.env`, is machine-local and ignored. The VS Code settings and
setup script are shared by the repository.

## Why the batch file is not selected as the interpreter

`python-qgis-ltr.bat` is an environment launcher, not a Python executable. VS
Code's Python extension, Pylance, test discovery, formatters, and debuggers need
a real `python.exe` and start it directly in subprocesses.

Starting all of VS Code through the QGIS batch file is also unsafe. The batch
file sets `PYTHONHOME` and replaces much of `PATH`; those process-wide values are
inherited by unrelated Python tools and can prevent linters or virtual
environments from starting.

On Windows, the setup uses QGIS's real executable under `apps\Python3*\python.exe`
to create a project-local virtual environment that can access QGIS's bundled
packages. A `.pth` file adds the selected environment's Python package directory.
The `qgis` package then reads QGIS's own environment file and registers the
native DLL directories when it is imported. On Linux, the setup uses `python3`
with system site packages for the distro-provided QGIS bindings and adds the
QGIS Python directory to the venv. This exposes QGIS modules such as
`pyplugin_installer` and `processing` to pytest and VS Code without applying
QGIS's process-wide environment to VS Code itself.

A virtual environment made with a separately installed Python is not compatible
with the native QGIS bindings unless its Python major/minor version and ABI match
QGIS exactly. The setup script avoids that mismatch.

## Linting and formatting

- The pre-commit hook sorts imports and formats staged Python files with Ruff
  and runs Gitleaks on staged changes; it does not run other lint checks or
  report their warnings and errors. If Ruff modifies a file, the commit stops;
  stage the file again and repeat the commit. If an import must keep its
  position, for example because of a circular import, mark it with
  `# isort: skip`. Gitleaks must be on `PATH` or, on Windows, installed as
  `Git\gitleaks.exe` under `Program Files`. If it is unavailable, the hook
  fails. `pre-commit run --all-files` sorts imports and formats all tracked
  files, but Gitleaks still scans only staged changes.
- Pylance uses the QGIS-derived `.venv` for imports and type analysis.
- Pylance is selected explicitly because the optional ty extension otherwise
  changes VS Code's default Python language server to `None`.
- The plugin directory's parent is added as an analysis import root so files in
  the QGIS plugin package retain their relative-import context.
- Ruff runs as its own native language server, so linting and PEP 8 checks do not
  depend on launching QGIS Python.
- Ruff is the default formatter with a line length of 120. It also formats code
  examples in docstrings.
- If the Pylint extension is installed, its workspace configuration uses the
  same interpreter and suppresses false `no-name-in-module` reports for members
  exported dynamically by QGIS's SIP-generated modules.
- ty is disabled for this workspace because it currently reports false import
  and member errors for the plugin package and QGIS compatibility modules.

VS Code discovers pytest tests from the parent QGIS plugins directory so the
plugin keeps its package context and relative imports work.

The generated `.venv/qgis-dev.env` records the selected QGIS installation and environment
name and disables user-site packages so undeclared personal installations cannot
hide missing dependencies. It does not set `PYTHONHOME`; the setup script also
removes an inherited `PYTHONHOME` before invoking Python.
The Windows user-site ordering test is skipped when user-site packages are
disabled; when enabled, it checks their precedence over base Python packages,
not over the virtual environment's packages.

## Troubleshooting

- If `qgis` cannot be imported on Linux, install the QGIS Python bindings for
  the selected `python3` version. Passing a different `QGIS_ROOT` does not
  change which Python interpreter is used.
- If `qgis` cannot be imported on Windows, rerun the setup script with the exact
  QGIS installation directory and reload VS Code.
- If QGIS was upgraded in place and imports fail, rerun the script.
- If Ruff is missing, accept the workspace's recommended extensions.
- If QGIS or Qt completion is missing, accept the Pylance recommendation and run
  **Developer: Reload Window** after rerunning the setup script.
- Do not add QGIS directories globally to the user or system `PATH`,
  `PYTHONPATH`, or `PYTHONHOME`.