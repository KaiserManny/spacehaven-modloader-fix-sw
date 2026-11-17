# Developers Setup

## Purpose

This document explains how to set up a development environment for this project to run the program from the source and
to facilitate development.


## Prerequisites

- git — to clone the repository
- uv — Python package and project manager
- Temurin JDK 25 — to compile DateFix. Make sure `javac` is on your PATH.


## Install uv
`uv` is a project and package manager for Python.
If you don't have uv installed, follow the official instructions for your platform at
https://docs.astral.sh/uv/getting-started/installation/


## Cloning the repository

`git clone` the repository into your Projects folder.

For the remainder of this document, we'll assume the working directory is the root of the repository.


## Installing pyenv

If you don't have pyenv installed, follow the official instructions for your platform at https://github.com/pyenv/pyenv.

pyenv is an optional tool that lets you switch between multiple versions of Python.


## Installing Python

This repository contains a `.python-version` file pinning Python to a specific version.
`uv` should automatically install the declared version.

Alternatively, you can manually install python with the uv command:
```shell
uv python install 3.11.9
```


## Set up Virtual Environment

`uv` will create a virtual environment to isolate the project's dependencies from your system Python installation.

Install Python dependencies:
```shell
uv sync --locked
```


## Building DateFix

Build the aspect before running the loader or the tests from a fresh checkout:
```shell
uv run --locked python tools/date_text_fix/build_patch.py
```

The script checks the generated JAR against the SHA-256 digest in `ui/date_text_fix.py`.
If you change the aspect or its descriptors, rebuild with `--update-hash` and run the weaving tests on both JVMs.
The generated JAR is ignored by Git.


## Running the loader

Run the loader with the command:
```
uv run --locked python spacehaven-modloader.py
```

You can also run the loader with the Python interpreter in the virtual environment,
e.g. `.venv/bin/python` on Linux and macOS or `.venv/Scripts/python.exe` on Windows.


## Running the tests

```shell
uv run --locked ruff check loader ui tests generate_nsis_filelist.py spacehaven-modloader.py tools
uv run --locked python -m unittest discover -s tests -v
```

The Windows CI runs the DateFix weaving tests on Temurin 25 and 27. To run them locally, set
`SHL_TEST_JAVA25` and `SHL_TEST_JAVA27` to the corresponding Java executables and `SHL_TEST_WEAVER`
to the AspectJ 1.9.27 weaver JAR. The tests are skipped when the required paths are missing.


## Building the loader

```shell
uv run --locked python tools/build_frozen.py
```

This builds and verifies DateFix before packaging the loader in `build/spacehaven-modloader`.
End users do not need a JDK.

To build the Windows installer, create the `dist/` directory and run:
```shell
uv run --locked python generate_nsis_filelist.py
makensis installer.nsi
```


## Testing a release build

Use an isolated copy of Space Haven. Launch once with the bundled Java runtime and no mods.
Repeat with Temurin 25 and 27, open **Load Game**, and check the timestamps before the AM/PM marker.
Try both an XML mod and a JAR mod. Include the loader version, game build, runtime, mods and steps
to reproduce in bug reports. Check exported logs for personal paths or account identifiers before sharing them.
