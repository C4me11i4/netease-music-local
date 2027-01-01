# Windows local development

## Prerequisites

- Git for Windows
- Python 3.13, 64-bit

Python 3.14 may coexist on the same computer. This project currently uses a Python 3.13 virtual environment so local development and test results remain consistent.

Run these commands from the repository root. A path such as C:\path\to\netease-music-mcp-safe is only an example; never write a user-specific absolute path into project files.

## Create and use the virtual environment

    py -V:3.13 -m venv .venv

Activation is optional. Calling the virtual-environment interpreter directly avoids PowerShell execution-policy issues:

    .\.venv\Scripts\python.exe --version
    .\.venv\Scripts\python.exe -m pip install -r requirements-local.lock.txt
    .\.venv\Scripts\python.exe -m pip check
    .\.venv\Scripts\python.exe -m unittest discover -s tests -v

## Protect local and sensitive data

Never commit real environment files, NetEase cookies, access or refresh tokens, passwords, OAuth credentials, SQLite databases, logs, or temporary files. Keep real values outside Git and review git status before every commit.

The repository may keep .env.example as a safe template. Never replace its placeholders with real credentials.

## Server source bundle and catalog wheel are different products

The declared `netease-song-catalog` wheel contains the read-only song-catalog library only. It does not include the local or hosted MCP server or its image-safety module. Do not identify a catalog wheel as a complete MCP server build.

The code-only deployment bundle is built from a committed revision with the following command (choose a new output ZIP):

    python -B scripts/build_server_source_bundle.py --commit HEAD --output netease-mcp-server-source.zip

Specify an exact 40-character commit SHA instead of HEAD for release review. The output ZIP uses an explicit tracked-source allowlist and reads raw commit blobs (bypassing checkout line-ending filters), stores members deterministically, never reads working-tree configuration, excludes .env, local databases, user media, credentials and caches, includes the licenses, deployment/dependency files and both server entrypoints, and contains SHA-256 evidence for every file in SERVER_SOURCE_BUNDLE.json. This is not a wheel, executable or dependency installer; the existing Python 3.13 and requirements/deployment instructions still apply. The builder never uploads or publishes an artifact.

The CI workflow extracts the actual source ZIP into a temporary directory, syntax-compiles the two entrypoints without executing them, and reruns the mocked image-safety regressions from the extracted source. No real account/service operation is performed by this artifact gate. The existing full suite remains in CI. The source-bundle format has its own no-network manifest/allowlist tests.

## Installation readiness and the Windows lock

Run the same dependency/API readiness gate that CI uses after dependency installation:

    python -B scripts/check_runtime_dependencies.py --mode local

The local mode follows requirements-local.txt and its included hosted requirements, checks installed
distribution version constraints, and verifies that the documented Windows lock includes compatible
direct pins. It also imports only the declared libraries' required public API symbols, including the
MCP SDK client/stdio/low-level server types, without calling them or importing/starting either application.
For the hosted-only deployment, use --mode hosted instead.

On Windows, if the documented exact lock file was used, add --expect-lock to verify all pinned versions.
The existing check_dev_environment.ps1 includes the local readiness gate; pass -Locked when reviewing
the exact Windows installation. CI intentionally uses requirements-local.txt on Linux and reports direct
pin drift; passing the Linux CI is not proof that all Windows lock versions have been installed or tested.
