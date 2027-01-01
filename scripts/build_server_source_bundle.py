"""Build a commit-exact NetEase MCP server SOURCE bundle; never deploy or publish."""
from __future__ import annotations

import argparse
from hashlib import sha256
import io
import json
from pathlib import Path
import re
import stat
import subprocess
import sys
import zipfile

ROOT = Path(__file__).resolve().parents[1]
# Explicit release surface: no worktree state, caches, env files, databases, media or credentials.
FILES = (
    "LICENSE", "LICENSE.upstream", "README.md", "README.en.md", "SECURITY.md",
    "docs/CONNECT_CODEX.md", "docs/DEPLOY_ZEABUR.md", "docs/LOCAL.md",
    "docs/LOCAL_DEVELOPMENT.md", "docs/README.md", "docs/README.upstream.md",
    "local_mcp.py", "server.py", "weekly_releases.py", "release_watch.py",
    "netease_mcp/__init__.py", "netease_mcp/image_safety.py",
    "netease_mcp/library_tools.py", "netease_mcp/netease_session.py",
    "netease_mcp/persistence.py", "netease_mcp/weekly_release_filter.py",
    "netease_song_catalog/__init__.py",
    "requirements.txt", "requirements-local.txt", "requirements-local.lock.txt",
    "pyproject.toml", "zbpack.json",
    "scripts/check_dev_environment.ps1", "scripts/local_session.py",
    "scripts/build_server_source_bundle.py", "scripts/check_runtime_dependencies.py",
    "tests/test_image_safety_policy.py", "tests/test_image_safety_transport.py",
    "tests/test_local_library.py", "tests/test_release_watch.py",
    "tests/test_server.py", "tests/test_weekly_releases.py",
    "tests/test_server_source_bundle.py", "tests/test_runtime_dependencies.py",
)
MANIFEST = "SERVER_SOURCE_BUNDLE.json"
MAX_TOTAL = 16 * 1024 * 1024
MAX_MEMBER = 2 * 1024 * 1024


def read_archive(raw: bytes) -> dict[str, bytes]:
    """Accept exactly regular members from the explicit tracked source surface."""
    result = {}
    expected = set(FILES)
    size = 0
    with zipfile.ZipFile(io.BytesIO(raw)) as archive:
        for entry in archive.infolist():
            if entry.is_dir():
                if not any(name.startswith(entry.filename) for name in expected):
                    raise ValueError("Archival directory outside the source surface")
                continue
            mode = stat.S_IFMT(entry.external_attr >> 16)
            if entry.filename not in expected or entry.filename in result or mode not in (0, stat.S_IFREG):
                raise ValueError("Unexpected, duplicate, or non-regular source member")
            size += entry.file_size
            if entry.file_size > MAX_MEMBER or size > MAX_TOTAL:
                raise ValueError("Source archive exceeds the bounded member/total size")
            result[entry.filename] = archive.read(entry)
    if set(result) != expected:
        raise ValueError("Required tracked source files missing from archive")
    return result


def write_zip(contents: dict[str, bytes]) -> bytes:
    # Stored members avoid platform-dependent DEFLATE output. The archive is
    # small and is intended for byte-for-byte release review across runners.
    output = io.BytesIO()
    with zipfile.ZipFile(output, "w") as archive:
        for name, data in sorted(contents.items()):
            info = zipfile.ZipInfo(name, (1980, 1, 1, 0, 0, 0))
            info.compress_type = zipfile.ZIP_STORED
            info.create_system = 3
            info.external_attr = 0o100644 << 16
            archive.writestr(info, data)
    return output.getvalue()


def make_bundle(raw: bytes, revision: str) -> bytes:
    if not re.fullmatch(r"[0-9a-f]{40}", revision):
        raise ValueError("Use a full commit SHA")
    contents = read_archive(raw)
    manifest = {
        "format": "netease-mcp-server-source-v1",
        "revision": revision,
        "artifact": "source-only MCP server bundle (not catalog wheel or installer)",
        "entrypoints": {"hosted": "server.py", "local": "local_mcp.py"},
        "python": "3.13",
        "dependencies": {"hosted": "requirements.txt", "local": "requirements-local.lock.txt"},
        "files": {name: {"sha256": sha256(data).hexdigest(), "bytes": len(data)}
                  for name, data in sorted(contents.items())},
    }
    contents[MANIFEST] = (json.dumps(manifest, indent=2, sort_keys=True) + "\n").encode()
    return write_zip(contents)

def archived_commit(repo: Path, requested: str) -> tuple[str, bytes]:
    if requested != "HEAD" and not re.fullmatch(r"[0-9a-f]{40}", requested):
        raise ValueError("Commit must be HEAD or a full SHA")
    revision = subprocess.check_output(
        ["git", "-C", str(repo), "rev-parse", "--verify", requested + "^{commit}"],
        text=True, timeout=15,
    ).strip()
    # git archive can apply checkout filters (including CRLF conversion).
    # Enumerate regular blobs in the exact tree and read the raw object bytes.
    listing = subprocess.check_output(
        ["git", "-C", str(repo), "ls-tree", "-r", "-l", "-z", revision, "--", *FILES],
        timeout=15,
    )
    entries = {}
    total = 0
    expected = set(FILES)
    for row in listing.split(b"\0"):
        if not row:
            continue
        header, sep, path = row.partition(b"\t")
        if not sep:
            raise ValueError("Malformed git tree entry")
        mode, kind, oid, length = header.split()
        name = path.decode("utf-8")
        if (name not in expected or name in entries or kind != b"blob"
            or mode not in (b"100644", b"100755")
            or not re.fullmatch(rb"[0-9a-f]{40}", oid)):
            raise ValueError("Unexpected, duplicate, or non-regular tracked source member")
        size = int(length)
        total += size
        if size < 0 or size > MAX_MEMBER or total > MAX_TOTAL:
            raise ValueError("Tracked source exceeds bounded member/total size")
        entries[name] = (oid.decode("ascii"), size)
    if set(entries) != expected:
        raise ValueError("Required tracked source files missing from git tree")
    contents = {}
    for name, (oid, length) in entries.items():
        raw = subprocess.check_output(["git", "-C", str(repo), "cat-file", "blob", oid], timeout=10)
        if len(raw) != length:
            raise ValueError("Tracked blob size differs from tree entry")
        contents[name] = raw
    return revision, write_zip(contents)


def main(argv=None):
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--commit", default="HEAD", help="HEAD or exact 40-character SHA")
    p.add_argument("--output", required=True, type=Path, help="new .zip (never overwrites)")
    args = p.parse_args(argv)
    if args.output.suffix.lower() != ".zip":
        p.error("Output must be a new .zip file")
    try:
        revision, raw = archived_commit(ROOT, args.commit)
        data = make_bundle(raw, revision)
        # Refuse an existing artifact, including a concurrent creation.
        with args.output.open("xb") as artifact:
            artifact.write(data)
        print(json.dumps({"artifact": "source-only", "revision": revision,
                          "files": len(FILES), "bytes": len(data),
                          "sha256": sha256(data).hexdigest()}))
        return 0
    except (OSError, ValueError, zipfile.BadZipFile, subprocess.SubprocessError) as error:
        print(f"Server source bundle failed: {error}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
