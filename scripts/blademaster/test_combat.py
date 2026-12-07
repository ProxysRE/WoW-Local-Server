"""Regressions for donor isolation and matching client/server combat data."""
import os
from pathlib import Path
import re
import tempfile
import unittest

from build_dbc import build, REQUIRED, GT_BASE, GT_LEVEL
from combat_data import FEATURE, generated_sources, load_data, WEAPON_MASK
from dbc import DBC


class BindingTests(unittest.TestCase):
    def test_generated_sql_and_header_match_current_registry_and_registered_script_names(self):
        outputs = generated_sources()
        for path, content in outputs.items():
            self.assertEqual(path.read_text(encoding="utf-8"), content, str(path))
        cpp = (FEATURE / "module/src/BlademasterSpells.cpp").read_text()
        registered = set(re.findall(r'RegisterSpellScriptWithArgs\([^,]+, "([^"]+)"', cpp))
        sql = next(content for path, content in outputs.items() if path.suffix == ".sql")
        bound = set(re.findall(r"\(\d+, '([^']+)'\)", sql))
        self.assertEqual(bound, registered)


@unittest.skipUnless(os.environ.get("BLADEMASTER_DBC_INPUT"), "Set BLADEMASTER_DBC_INPUT for combat data checks")
class CombatDataTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.temp = tempfile.TemporaryDirectory()
        cls.source = Path(os.environ["BLADEMASTER_DBC_INPUT"])
        cls.output = Path(cls.temp.name) / "combat"
        cls.manifest = build(cls.source, cls.output, combat=True)
        cls.abilities, cls.tuning = load_data()
        cls.spells = DBC.read(cls.output / "DBFilesClient/spell.dbc")

    @classmethod
    def tearDownClass(cls):
        cls.temp.cleanup()

    def test_existing_game_records_are_unchanged(self):
        for name in REQUIRED:
            if name in (*GT_BASE, *GT_LEVEL, "gtoctclasscombatratingscalar"):
                continue  # foundation tests check the allowed unused-class gt changes
            old = DBC.read(self.source / (name + ".dbc"))
            new = DBC.read(self.output / "DBFilesClient" / (name + ".dbc"))
            self.assertEqual(new.records[:len(old.records)], old.records, name)
            self.assertEqual(new.strings[:len(old.strings)], old.strings, name)

    def test_attacks_use_only_normalized_two_handed_damage_without_donor_mechanics(self):
        for code, data in self.tuning["abilities"].items():
            if code == "B01":
                continue
            row = self.spells.by_id(self.abilities[code]["spell_id"])
            with self.subTest(code=code):
                self.assertEqual(row[71:74], [121, 31, 0])
                self.assertEqual(row[68:71], [2, WEAPON_MASK, 1 << 17])
                self.assertEqual(row[80:82], [0xFFFFFFFF, data["weapon_percent"] - 1])
                self.assertEqual(row[41:43], [3, data["energy"]])
                self.assertEqual(row[29], data["cooldown_ms"])
                self.assertEqual(row[205:207], [133, 1000])
                self.assertEqual(row[12:16], [0] * 4)
                self.assertEqual(row[119:131], [0] * 12)
                self.assertEqual(row[208:212], [0] * 4)
                self.assertEqual(row[213], 2)
                self.assertEqual(row[225:227], [1, 0])
                self.assertEqual(row[50:68], [0] * 18)  # totems/reagents/ammunition not borrowed
                self.assertFalse(row[4] & (0x4 | 0x400 | 0x20000 | 0x2))

    def test_area_targeting_and_thrown_range_are_not_ranged_slot_attacks(self):
        arc = self.spells.by_id(self.abilities["A04"]["spell_id"])
        line = self.spells.by_id(self.abilities["A06"]["spell_id"])
        thrown = self.spells.by_id(self.abilities["A07"]["spell_id"])
        self.assertEqual(arc[86:88], [24, 24])
        self.assertEqual(arc[92:94], [8, 8])
        self.assertEqual(line[86:88], [22, 22])
        self.assertEqual(line[89:91], [15, 15])
        self.assertEqual(line[92:94], [32, 32])
        self.assertEqual(thrown[46], 34)
        self.assertEqual(thrown[47], 0)  # no inherited thrown-weapon missile handling
        self.assertFalse(thrown[4] & 0x2)

    def test_exposure_is_separate_per_owner_and_does_not_reduce_raid_armor(self):
        row = self.spells.by_id(self.tuning["exposure"]["spell_id"])
        self.assertEqual(row[71:74], [6, 0, 0])
        self.assertEqual(row[95:98], [4, 0, 0])  # dummy marker only, not armor reduction
        self.assertTrue(row[4] & 0x04000000)
        self.assertTrue(row[7] & 0x80)
        self.assertEqual(row[40], 31)
        self.assertEqual(row[34:37], [0, 0, 0])

    def test_focus_uses_native_capped_energy_and_high_level_attacks_are_not_auto_granted(self):
        row = self.spells.by_id(self.abilities["B01"]["spell_id"])
        self.assertEqual(row[71:74], [30, 0, 0])
        self.assertEqual(row[110], 3)
        self.assertEqual(row[80], 39)
        self.assertEqual(row[205:207], [0, 0])
        table = DBC.read(self.output / "DBFilesClient/skilllineability.dbc")
        for code in self.tuning["abilities"]:
            if code == "A01":
                continue
            links = [table.words(r) for r in table.records if table.words(r)[2] == self.abilities[code]["spell_id"]]
            self.assertEqual(len(links), 1)
            self.assertEqual(links[0][9], 0)
            self.assertEqual(links[0][3:5], [1, 512])


if __name__ == "__main__":
    unittest.main()
