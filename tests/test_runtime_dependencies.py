"""Runtime installation gate regression; mock metadata and public SDK symbol tables."""
import importlib.metadata
from pathlib import Path
import tempfile
import types
import unittest
from unittest.mock import Mock, patch
from scripts import check_runtime_dependencies as gate

# Fixture versions from current declarations, never actual media or user account.
BASE = {"pillow":"13.0.0", "pycryptodome":"3.24.1", "qrcode":"8.2",
        "tzdata":"2026.5", "mcp":"1.30.0"}


def metadata(versions):
    def version(name):
        key = gate.canonicalize_name(name)
        if key not in versions:
            raise importlib.metadata.PackageNotFoundError(name)
        return versions[key]
    return version


def sdk_modules():
    modules = {}
    for name, symbols in (gate.HOSTED_IMPORTS | gate.LOCAL_IMPORTS).items():
        obj = types.SimpleNamespace()
        for symbol in symbols:
            node = obj
            for part in symbol.split("."):
                if not hasattr(node, part):
                    setattr(node, part, types.SimpleNamespace())
                node = getattr(node, part)
        modules[name] = obj
    return modules


class RuntimeDependencyTests(unittest.TestCase):
    def test_hosted_dependency_projection_misses_local_sdk(self):
        # Previous PowerShell preflight read only requirements.txt.
        hosted = {gate.canonicalize_name(r.name) for r in gate.requirements_for(gate.ROOT, "hosted")}
        local = {gate.canonicalize_name(r.name) for r in gate.requirements_for(gate.ROOT, "local")}
        self.assertNotIn("mcp", hosted)
        self.assertIn("mcp", local)
        versions = BASE | {}
        versions.pop("mcp")
        modules = sdk_modules()
        fake_import = Mock(side_effect=modules.__getitem__)
        result = gate.preflight(gate.ROOT, "hosted", get_version=metadata(versions), importer=fake_import)
        self.assertFalse(result["errors"])
        fake_import.reset_mock()
        result = gate.preflight(gate.ROOT, "local", get_version=metadata(versions), importer=fake_import)
        self.assertIn("missing distribution: mcp", result["errors"])
        self.assertFalse(result["api_checked"])
        fake_import.assert_not_called()

    def test_missing_and_incompatible_sdk_versions_fail_before_import(self):
        fake_import = Mock(side_effect=AssertionError("Incomplete runtime should not import"))
        result = gate.preflight(gate.ROOT, "local", get_version=metadata(BASE | {"mcp":"2.3.0"}), importer=fake_import)
        self.assertTrue(any("incompatible distribution: mcp" in e for e in result["errors"]))
        fake_import.assert_not_called()

    def test_sdk_symbols_must_exist_even_with_compatible_metadata(self):
        modules = sdk_modules()
        del modules["mcp.types"].CallToolResult
        result = gate.preflight(gate.ROOT, "local", get_version=metadata(BASE), importer=modules.__getitem__)
        self.assertIn("missing API symbol: mcp.types.CallToolResult", result["errors"])
        self.assertTrue(result["api_checked"])
        self.assertFalse(result["server_started"])

    def test_compatible_fixture_and_lock_contract_pass(self):
        result = gate.preflight(gate.ROOT, "local", get_version=metadata(BASE), importer=sdk_modules().__getitem__)
        self.assertEqual(result["errors"], [])
        self.assertTrue(result["api_checked"])
        self.assertEqual(result["lock_direct_drift"], [])

    def test_lock_contract_rejects_missing_or_unacceptable_direct_pin(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root/"requirements.txt").write_text("Pillow>=13,<14\n")
            (root/"requirements-local.txt").write_text("-r requirements.txt\nmcp>=1.26,<2\n")
            (root/"requirements-local.lock.txt").write_text("Pillow==12.0.0\n")
            _, errors = gate.lock_contract(root, gate.requirements_for(root, "local"))
            self.assertEqual(len(errors), 2)
            self.assertTrue(any("mcp" in e for e in errors))
            self.assertTrue(any("Pillow" in e for e in errors))

    def test_requirement_include_rejects_cycle_and_source_escape(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root/"a.txt").write_text("-r a.txt\n")
            with self.assertRaisesRegex(ValueError, "cycle"):
                gate.read_requirements(root, "a.txt")
            (root/"a.txt").write_text("-r ../other.txt\n")
            with self.assertRaisesRegex(ValueError, "escapes"):
                gate.read_requirements(root, "a.txt")
