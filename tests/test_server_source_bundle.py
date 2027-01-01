"""Package-contract tests: deterministic in-memory source-only archives, no network."""
from hashlib import sha256
import io
import json
import stat
import unittest
import zipfile
from unittest.mock import patch
from scripts import build_server_source_bundle as bundle

SHA = "1" * 40


def synthetic_archive(exclude=None, injected=None, link=None):
    out = io.BytesIO()
    with zipfile.ZipFile(out, "w") as z:
        for name in bundle.FILES:
            if name != exclude:
                m = zipfile.ZipInfo(name)
                m.create_system = 3
                m.external_attr = ((stat.S_IFLNK if name == link else stat.S_IFREG) | 0o644) << 16
                z.writestr(m, ("synthetic:" + name).encode())
        if injected:
            z.writestr(injected, b"synthetic unexpected value")
    return out.getvalue()


class SourceBundleTests(unittest.TestCase):
    def test_manifest_exact_coverage_and_deterministic_output(self):
        raw = synthetic_archive()
        output = bundle.make_bundle(raw, SHA)
        self.assertEqual(output, bundle.make_bundle(raw, SHA))
        with zipfile.ZipFile(io.BytesIO(output)) as archive:
            self.assertIsNone(archive.testzip())
            self.assertEqual(set(archive.namelist()), set(bundle.FILES) | {bundle.MANIFEST})
            manifest = json.loads(archive.read(bundle.MANIFEST))
            self.assertEqual(manifest["revision"], SHA)
            self.assertEqual(manifest["entrypoints"], {"hosted":"server.py","local":"local_mcp.py"})
            self.assertIn("not catalog wheel", manifest["artifact"])
            for path, evidence in manifest["files"].items():
                self.assertEqual(evidence["sha256"],sha256(archive.read(path)).hexdigest())
                self.assertEqual(evidence["bytes"],len(archive.read(path)))
            self.assertEqual(set(manifest["files"]), set(bundle.FILES))

    def test_missing_required_server_module_is_rejected(self):
        for name in ("server.py","local_mcp.py","netease_mcp/image_safety.py","requirements.txt"):
            with self.subTest(missing=name):
                with self.assertRaisesRegex(ValueError, "missing"):
                    bundle.make_bundle(synthetic_archive(exclude=name), SHA)

    def test_rejects_untracked_or_unsafe_source_surface(self):
        for path in (".env", "session.sqlite3", "../server.py", "fixture.wav"):
            with self.subTest(extra=path):
                with self.assertRaisesRegex(ValueError, "Unexpected"):
                    bundle.make_bundle(synthetic_archive(injected=path), SHA)
        with self.assertRaisesRegex(ValueError, "non-regular"):
            bundle.make_bundle(synthetic_archive(link="server.py"), SHA)

    def test_requires_fixed_commit_sha(self):
        with self.assertRaisesRegex(ValueError, "commit SHA"):
            bundle.make_bundle(synthetic_archive(), "short-sha")

    def test_raw_blob_bytes_and_storage_are_platform_invariant(self):
        # Simulate exact committed LF blobs, independent of checkout filters.
        payloads = {name: (name + "\nsecond line\n").encode() for name in bundle.FILES}
        ids = {name: sha256(name.encode()).hexdigest()[:40] for name in payloads}
        lookup = {ids[name]: data for name, data in payloads.items()}
        rows = b"".join(("100644 blob %s %d\t%s\0" % (ids[name], len(data), name)).encode()
                        for name, data in payloads.items())

        def git(args, **kwargs):
            if "rev-parse" in args:
                return SHA + "\n"
            if "ls-tree" in args:
                return rows
            if "cat-file" in args:
                return lookup[args[-1]]
            raise AssertionError("Checkout-filtering archive command must not be used")

        with patch.object(bundle.subprocess, "check_output", side_effect=git) as command:
            revision, raw = bundle.archived_commit(bundle.ROOT, "HEAD")
        self.assertEqual(revision, SHA)
        self.assertEqual(command.call_count, 2 + len(bundle.FILES))
        with zipfile.ZipFile(io.BytesIO(bundle.make_bundle(raw, revision))) as artifact:
            for name, source in payloads.items():
                self.assertEqual(artifact.read(name), source)
                self.assertNotIn(b"\r\n", artifact.read(name))
                self.assertEqual(artifact.getinfo(name).compress_type, zipfile.ZIP_STORED)

    def test_rejects_symlink_mode_in_tracked_tree_before_reading_blobs(self):
        entry = ("120000 blob %s 8\tserver.py\0" % SHA).encode()
        with patch.object(bundle.subprocess, "check_output", side_effect=[SHA+"\n", entry]) as command:
            with self.assertRaisesRegex(ValueError, "non-regular"):
                bundle.archived_commit(bundle.ROOT, SHA)
        self.assertEqual(command.call_count, 2)
