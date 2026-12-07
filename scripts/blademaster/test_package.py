"""MPQ guards plus optional real StormLib packaging verification."""
import os
from pathlib import Path
import tempfile
import unittest

from package_client import package, write_mpq


class PackageGuardTests(unittest.TestCase):
    def test_existing_archive_and_ambiguous_names_rejected_before_library_use(self):
        with tempfile.TemporaryDirectory() as temp:
            output = Path(temp) / "patch.MPQ"
            output.write_bytes(b"keep")
            with self.assertRaises(ValueError):
                write_mpq(None, output, {})
            self.assertEqual(output.read_bytes(), b"keep")
            output.unlink()
            for names in ({"A": Path("a"), "a": Path("b")}, {"../outside": Path("a")},
                          {"a/b": Path("a"), "a\\b": Path("b")}):
                with self.subTest(names=names), self.assertRaises(ValueError):
                    write_mpq(None, output, names)
            self.assertFalse(output.exists())


@unittest.skipUnless(all(os.environ.get(key) for key in (
    "BLADEMASTER_DBC_INPUT", "BLADEMASTER_CLIENT_INPUT", "BLADEMASTER_WOWMAPTOOLS", "BLADEMASTER_STORMLIB")),
    "Set all four BLADEMASTER input/library environment variables for packaging checks")
class ActualPackageTests(unittest.TestCase):
    def test_real_archive_contains_matching_ui_and_dbc_without_executable(self):
        with tempfile.TemporaryDirectory() as temp:
            output = Path(temp) / "bundle"
            report = package(Path(os.environ["BLADEMASTER_DBC_INPUT"]),
                             Path(os.environ["BLADEMASTER_CLIENT_INPUT"]),
                             Path(os.environ["BLADEMASTER_WOWMAPTOOLS"]),
                             Path(os.environ["BLADEMASTER_STORMLIB"]), output)
            self.assertEqual(len(report["verified_entries"]), 21)
            self.assertEqual(report["verified_locales"], [0, 1049])
            self.assertEqual((output / report["mpq"]).read_bytes()[:4], b"MPQ\x1a")
            self.assertFalse(list(output.rglob("*.exe")))
            self.assertFalse(report["install_ready"])
            self.assertFalse(report["runtime_verified"])


if __name__ == "__main__":
    unittest.main()
