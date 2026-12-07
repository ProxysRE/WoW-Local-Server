"""Unit checks plus optional integration checks against supplied 12340 DBC files."""
import hashlib
import os
from pathlib import Path
import struct
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import patch
from zipfile import ZipFile

from build_dbc import build, REQUIRED, GT_BASE, GT_LEVEL, SPELL, WEAPON_MASK
from dbc import DBC, DBCError
from collect_client import archive_key, collect, INTERFACE_FILES


class WDBCTests(unittest.TestCase):
    def test_patch_order_includes_locale_and_letter_custom_patches(self):
        data = Path("Data")
        paths = [data / "patch-F.MPQ", data / "patch-2.MPQ", data / "patch-3.MPQ",
                 data / "ruRU/patch-ruRU-3.MPQ", data / "common.MPQ"]
        ordered = sorted(paths, key=lambda p: archive_key(p, data))
        self.assertEqual(ordered, [paths[4], paths[1], paths[2], paths[3], paths[0]])

    def test_round_trip_preserves_unknown_fields_and_strings(self):
        data = struct.pack("<4s4I4I", b"WDBC", 2, 2, 8, 8, 9, 0xDEADBEEF, 11, 1) + b"\0opaque\0"
        self.assertEqual(DBC(data).bytes(), data)

    def test_packed_char_base_info_round_trip(self):
        data = struct.pack("<4s4I", b"WDBC", 2, 2, 2, 1) + b"\x01\x01\x02\x01\0"
        self.assertEqual(DBC(data).bytes(), data)

    def test_truncation_and_trailing_data_rejected(self):
        data = struct.pack("<4s4II", b"WDBC", 1, 1, 4, 1, 5) + b"\0"
        for invalid in (b"", data[:-1], data + b"x", b"WDB2" + data[4:]):
            with self.subTest(length=len(invalid)), self.assertRaises(DBCError):
                DBC(invalid)

    def test_record_collision_rejected(self):
        table = DBC(struct.pack("<4s4II", b"WDBC", 1, 1, 4, 1, 5) + b"\0")
        with self.assertRaises(DBCError):
            table.append([5])

    def test_localized_utf8_offsets(self):
        table = DBC(struct.pack("<4s4I", b"WDBC", 0, 17, 68, 1) + b"\0")
        row = [0] * 17
        table.localized(row, 1, "Blade", "Клинок")
        self.assertEqual(bytes(table.strings[row[9]:]).split(b"\0")[0].decode(), "Клинок")


class CollectorTests(unittest.TestCase):
    def run_collection(self, folder, delta=False):
        root = Path(folder)
        client, tools = root / "client", root / "tools"
        (client / "Data").mkdir(parents=True)
        (tools / "wowmap").mkdir(parents=True)
        (tools / "wowmap/mpq.py").write_text("# fixture")
        (client / "WoW.exe").write_bytes(b"MZfixture-not-executed")
        for name in ("common.MPQ", "patch-F.MPQ"):
            (client / "Data" / name).write_bytes(b"fixture")
        calls = []

        class Archive:
            def __init__(self, path):
                self.path = path

            def __enter__(self):
                return self

            def __exit__(self, *args):
                return False

            def read(self, name, **kwargs):
                calls.append(kwargs["locale"])
                if self.path.name == "patch-F.MPQ" and name.endswith("CharacterCreate.lua"):
                    return b"PTCHdelta" if delta else b"new interface"
                if self.path.name == "common.MPQ":
                    return b"base interface"
                raise OSError("Missing (StormLib error 2)")

        module = SimpleNamespace(Storm=lambda _: SimpleNamespace(open=Archive))
        spec = SimpleNamespace(loader=SimpleNamespace(exec_module=lambda _: None))
        with patch("collect_client.importlib.util.spec_from_file_location", return_value=spec), \
                patch("collect_client.importlib.util.module_from_spec", return_value=module):
            result = collect(client, tools, root / "bundle.zip")
        return root, result, calls

    def test_collection_selects_patch_and_does_not_change_client(self):
        with tempfile.TemporaryDirectory() as folder:
            root, result, calls = self.run_collection(folder)
            self.assertFalse(result["missing"])
            self.assertTrue(all(value == 1049 for value in calls))
            self.assertEqual((root / "client/WoW.exe").read_bytes(), b"MZfixture-not-executed")
            with ZipFile(root / "bundle.zip") as bundle:
                self.assertEqual(bundle.read(INTERFACE_FILES[0]), b"new interface")
                self.assertEqual(bundle.read("WoW.exe"), b"MZfixture-not-executed")

    def test_delta_patch_requires_real_chain_instead_of_silently_using_old_file(self):
        with tempfile.TemporaryDirectory() as folder:
            with self.assertRaisesRegex(ValueError, "Delta-patched"):
                self.run_collection(folder, delta=True)
            self.assertFalse((Path(folder) / "bundle.zip").exists())


@unittest.skipUnless(os.environ.get("BLADEMASTER_DBC_INPUT"), "Set BLADEMASTER_DBC_INPUT to run client-data checks")
class ActualClientTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.temp = tempfile.TemporaryDirectory()
        cls.root = Path(cls.temp.name)
        cls.source = Path(os.environ["BLADEMASTER_DBC_INPUT"])
        cls.output = cls.root / "first"
        cls.hashes = {n: hashlib.sha256((cls.source / (n + ".dbc")).read_bytes()).hexdigest()
                      for n in REQUIRED}
        cls.manifest = build(cls.source, cls.output)

    @classmethod
    def tearDownClass(cls):
        cls.temp.cleanup()

    def table(self, name):
        return DBC.read(self.output / "DBFilesClient" / (name + ".dbc"))

    def test_new_class_energy_and_identity(self):
        row = self.table("chrclasses").by_id(10)
        self.assertEqual(row[2], 3)
        self.assertEqual(row[56], 0)
        self.assertEqual(len(self.table("chrclasses").records), 11)

    def test_attack_has_no_combo_points_or_rogue_family(self):
        row = self.table("spell").by_id(SPELL)
        self.assertEqual(row[71:74], [121, 0, 0])
        self.assertEqual(row[208:212], [0, 0, 0, 0])
        self.assertEqual(row[68:71], [2, WEAPON_MASK, 1 << 17])
        self.assertEqual(row[41:43], [3, 40])

    def test_gt_curves_match_donor_only_for_unused_class(self):
        for name in (*GT_BASE, *GT_LEVEL):
            old = DBC.read(self.source / (name + ".dbc"))
            new = self.table(name)
            size = 1 if name in GT_BASE else 100
            self.assertEqual(new.records[:9 * size], old.records[:9 * size])
            self.assertEqual(new.records[10 * size:], old.records[10 * size:])
            self.assertEqual(new.records[9 * size:10 * size], old.records[3 * size:4 * size])

    def test_original_class_records_untouched(self):
        for name in ("chrclasses", "charbaseinfo", "charstartoutfit", "spell", "skillline",
                     "skilllineability", "skillraceclassinfo", "talenttab"):
            old = DBC.read(self.source / (name + ".dbc"))
            new = self.table(name)
            self.assertEqual(new.records[:len(old.records)], old.records, name)
            self.assertEqual(new.strings[:len(old.strings)], old.strings, name)

    def test_starter_outfits_are_two_handed_and_have_preview_models(self):
        table = self.table("charstartoutfit")
        rows = [table.words(r) for r in table.records if r[5] == 10]
        self.assertEqual(len(rows), 2)
        for row in rows:
            self.assertEqual(row[2:7], [38, 39, 40, 49778, 6948])
            self.assertNotEqual(row[29], 0)  # display of the 2H sword, item slot 3
            self.assertEqual(row[53], 17)  # inventory type: 2H weapon

    def test_deterministic_and_input_unchanged(self):
        second = self.root / "second"
        other = build(self.source, second)
        self.assertEqual(other, self.manifest)
        for name in REQUIRED:
            current = hashlib.sha256((self.source / (name + ".dbc")).read_bytes()).hexdigest()
            self.assertEqual(current, self.hashes[name])

    def test_existing_output_and_occupied_class_refused(self):
        with self.assertRaises(DBCError):
            build(self.source, self.output)
        destination = self.root / "occupied"
        with self.assertRaises(DBCError):
            build(self.output / "DBFilesClient", destination)
        self.assertFalse(destination.exists())


if __name__ == "__main__":
    unittest.main()
