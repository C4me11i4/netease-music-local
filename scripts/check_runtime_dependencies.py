"""Preflight declared runtime dependencies and SDK API surface, without starting MCP."""
from __future__ import annotations

import argparse
import importlib
import importlib.metadata
import json
from pathlib import Path
import sys

try:
    from packaging.requirements import Requirement
    from packaging.utils import canonicalize_name
except ImportError:
    # Developer preflight already requires pip; do not fetch extra tooling.
    from pip._vendor.packaging.requirements import Requirement
    from pip._vendor.packaging.utils import canonicalize_name

ROOT = Path(__file__).resolve().parents[1]
HOSTED_IMPORTS = {
    "PIL.Image": ("open", "Image"),
    "Crypto.Cipher.AES": ("new", "MODE_CBC"),
    "Crypto.PublicKey.RSA": ("import_key",),
    "qrcode": ("QRCode", "constants.ERROR_CORRECT_M"),
    "tzdata": (),
}
LOCAL_IMPORTS = {
    "mcp": ("ClientSession", "StdioServerParameters"),
    "mcp.types": ("Tool", "TextContent", "CallToolResult"),
    "mcp.server.lowlevel": ("Server", "Server.list_tools", "Server.call_tool",
                            "Server.create_initialization_options", "Server.run"),
    "mcp.server.stdio": ("stdio_server",),
    "mcp.client.stdio": ("stdio_client",),
}


def read_requirements(root: Path, filename: str, active=None):
    """Follow relative -r includes, never outside the source directory."""
    root = root.resolve()
    path = (root / filename).resolve()
    if not path.is_relative_to(root):
        raise ValueError("Requirement include escapes the source directory")
    trail = set() if active is None else set(active)
    if path in trail:
        raise ValueError("Requirement include cycle")
    trail.add(path)
    result = []
    for raw in path.read_text(encoding="utf-8").splitlines():
        line = raw.split("#", 1)[0].strip()
        if not line:
            continue
        if line.startswith("-r "):
            included = (path.parent / line[3:].strip()).resolve()
            if not included.is_relative_to(root):
                raise ValueError("Requirement include escapes the source directory")
            result.extend(read_requirements(root, str(included.relative_to(root)), trail))
        elif line.startswith("-"):
            raise ValueError("Unsupported requirement-file option")
        else:
            result.append(Requirement(line))
    return result


def requirements_for(root: Path, mode: str):
    if mode not in ("hosted", "local"):
        raise ValueError("Unsupported runtime mode")
    return read_requirements(root, "requirements-local.txt" if mode == "local" else "requirements.txt")


def lock_contract(root: Path, required):
    """Ensure the documented Windows lock actually pins and satisfies local direct requirements."""
    pins = {}
    for req in read_requirements(root, "requirements-local.lock.txt"):
        items = list(req.specifier)
        name = canonicalize_name(req.name)
        if len(items) != 1 or items[0].operator != "==" or "*" in items[0].version or name in pins:
            raise ValueError("Expected unique exact pins in the Windows lock")
        pins[name] = items[0].version
    errors = []
    for req in required:
        name = canonicalize_name(req.name)
        version = pins.get(name)
        if version is None or not req.specifier.contains(version, prereleases=True):
            errors.append(f"lock does not satisfy {req.name}{req.specifier}")
    return pins, errors


def check_versions(requirements, get_version=importlib.metadata.version):
    errors, installed = [], {}
    for req in requirements:
        if req.marker and not req.marker.evaluate():
            continue
        try:
            version = get_version(req.name)
        except importlib.metadata.PackageNotFoundError:
            errors.append(f"missing distribution: {req.name}")
            continue
        installed[canonicalize_name(req.name)] = version
        if not req.specifier.contains(version, prereleases=True):
            errors.append(f"incompatible distribution: {req.name} {version}; expected {req.specifier}")
    return installed, errors


def check_api(mode: str, importer=importlib.import_module):
    required = HOSTED_IMPORTS | (LOCAL_IMPORTS if mode == "local" else {})
    errors = []
    for module, symbols in required.items():
        try:
            value = importer(module)
        except (ImportError, OSError):
            errors.append(f"cannot import API module: {module}")
            continue
        for symbol in symbols:
            obj = value
            try:
                for part in symbol.split("."):
                    obj = getattr(obj, part)
            except AttributeError:
                errors.append(f"missing API symbol: {module}.{symbol}")
    return errors


def preflight(root: Path, mode: str, *, expect_lock=False,
              get_version=importlib.metadata.version, importer=importlib.import_module):
    reqs = requirements_for(root, mode)
    installed, errors = check_versions(reqs, get_version)
    lock_drift = None
    if mode == "local":
        pins, lock_errors = lock_contract(root, reqs)
        errors.extend(lock_errors)
        lock_drift = sorted(name for name, version in installed.items() if pins.get(name) != version)
        if expect_lock:
            if sys.platform != "win32":
                errors.append("Exact Windows lock verification requires Windows")
            else:
                for name, wanted in pins.items():
                    try:
                        observed = get_version(name)
                    except importlib.metadata.PackageNotFoundError:
                        errors.append(f"missing locked distribution: {name}")
                        continue
                    if observed != wanted:
                        errors.append(f"locked distribution differs: {name} {observed}; expected {wanted}")
    elif expect_lock:
        errors.append("The Windows lock covers the local mode only")
    # Avoid importing a dependency graph already known to be incomplete.
    api_checked = not errors
    if api_checked:
        errors.extend(check_api(mode, importer))
    return {"mode": mode, "installed": installed, "lock_direct_drift": lock_drift,
            "exact_windows_lock": expect_lock, "api_checked": api_checked,
            "server_started": False, "errors": errors}


def main(argv=None):
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--mode", choices=("local", "hosted"), default="local")
    p.add_argument("--expect-lock", action="store_true",
                   help="verify all exact pins in the documented Windows local lock")
    args = p.parse_args(argv)
    try:
        result = preflight(ROOT, args.mode, expect_lock=args.expect_lock)
    except (OSError, ValueError) as error:
        print(json.dumps({"status": "FAIL", "error": type(error).__name__}))
        return 1
    # Names/version/API identifiers only. No endpoint, account, env values or app imports.
    print(json.dumps(result, ensure_ascii=True, sort_keys=True))
    return int(bool(result["errors"]))


if __name__ == "__main__":
    raise SystemExit(main())
