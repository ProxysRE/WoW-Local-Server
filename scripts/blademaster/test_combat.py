"""Regressions for donor isolation and matching client/server combat data."""
import os
import json
from pathlib import Path
import re
import tempfile
import unittest

from build_dbc import build, REQUIRED, GT_BASE, GT_LEVEL
from combat_data import FEATURE, generated_sources, load_data, WEAPON_MASK, float_bits
from dbc import DBC
import mastery_data
import deception_data
import defense_data
import progression_data
from spell_families import FAMILY, BITS, mask


class BindingTests(unittest.TestCase):
    def test_generated_sql_and_header_match_current_registry_and_registered_script_names(self):
        outputs = generated_sources()
        for path, content in outputs.items():
            self.assertEqual(path.read_text(encoding="utf-8"), content, str(path))
        cpp = "\n".join(p.read_text() for p in (FEATURE / "module/src").glob("*.cpp"))
        registered = set(re.findall(r'RegisterSpellScriptWithArgs\([^,]+, "([^"]+)"', cpp))
        sql = next(content for path, content in outputs.items() if path.name == "002_combat_scripts.sql")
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

    def test_throw_has_native_weapon_missile_timing_and_leap_is_four_times_faster(self):
        import struct
        shot=self.spells.by_id(self.abilities['A07']['spell_id'])
        donor=self.spells.by_id(57755)
        speed=struct.unpack('<f',struct.pack('<I',shot[47]))[0]
        self.assertEqual(speed,50.0)
        self.assertEqual(shot[131:133],donor[131:133])
        self.assertEqual(self.tuning['movement']['speed_xy'],80.0)
        self.assertEqual(self.tuning['movement']['backstep_speed_xy'],20.0)
        self.assertEqual(self.tuning['movement']['speed_z'],4.0)

    def test_existing_game_records_are_unchanged(self):
        for name in REQUIRED:
            if name in (*GT_BASE, *GT_LEVEL, "gtoctclasscombatratingscalar"):
                continue  # foundation tests check the allowed unused-class gt changes
            old = DBC.read(self.source / (name + ".dbc"))
            new = DBC.read(self.output / "DBFilesClient" / (name + ".dbc"))
            self.assertEqual(new.records[:len(old.records)], old.records, name)
            self.assertEqual(new.strings[:len(old.strings)], old.strings, name)

    def test_native_training_teaches_exactly_common_abilities_and_mail_at_matching_levels(self):
        lessons = progression_data.lessons()
        self.assertEqual(len(lessons), 28)
        common = {ability['spell_id'] for ability in self.abilities.values()}
        self.assertEqual({row['spell'] for row in lessons}, common | {8737})
        sql = (FEATURE / 'sql/008_training.sql').read_text()
        emitted = {(int(spell), int(cost), int(level)) for spell, cost, level in
                   re.findall(r'SELECT 910001, (\d+), (\d+), (\d+) WHERE @BM_TRAINING_OK = 1', sql)}
        self.assertEqual(emitted, {(row['spell'], row['cost'], row['level']) for row in lessons})
        for row in lessons:
            if row['code'] == 'MAIL':
                self.assertEqual((row['level'], row['cost']), (40, 22000))
            else:
                self.assertEqual(self.spells.by_id(row['spell'])[38:40], [row['level']] * 2)
        self.assertIn('progression.json', self.manifest['combat']['design_sha256'])

    def test_mail_is_an_explicit_level_40_proficiency_without_automatic_skill_grant(self):
        lines = DBC.read(self.output / 'DBFilesClient/skilllineability.dbc')
        links = [lines.words(r) for r in lines.records
                 if lines.words(r)[2] == 8737 and lines.words(r)[4] == 512]
        self.assertEqual(len(links), 1)
        self.assertEqual(links[0][1:5], [413, 8737, 1, 512])
        self.assertEqual(links[0][9], 0)
        race = DBC.read(self.output / 'DBFilesClient/skillraceclassinfo.dbc')
        matching = [race.words(r) for r in race.records if race.words(r)[1:4] == [413, 1, 512]]
        self.assertEqual(len(matching), 1)
        self.assertEqual(matching[0][5], 40)
        self.assertEqual(self.spells.by_id(8737)[71:74], [60, 0, 0])
        self.assertEqual(self.spells.by_id(8737)[68:71], [4, 8, 0])

    def test_trainer_uses_native_class_gating_reset_and_paid_dual_spec(self):
        sql = (FEATURE / 'sql/008_training.sql').read_text()
        self.assertIn("SELECT 910001, 0, 10,", sql)  # class trainer, class10
        self.assertIn("'Хочу сбросить таланты.', 16, 16,", sql)
        self.assertIn("'Купить вторую специализацию.', 18, 16, 910001, 10000000", sql)
        self.assertNotIn('INSERT INTO `creature`', sql)  # no unreviewed world spawn
        self.assertIn('NOT EXISTS', sql)
        self.assertIn('BlademasterTrainingInstalled', sql)
        self.assertEqual(progression_data.load()['rank_policy'], 'single_rank_scaling')

    def test_attacks_use_only_normalized_two_handed_damage_without_donor_mechanics(self):
        for code, data in self.tuning["abilities"].items():
            if "weapon_percent" not in data:
                continue
            row = self.spells.by_id(self.abilities[code]["spell_id"])
            with self.subTest(code=code):
                self.assertEqual(row[71:74], [121, 31, 0])
                self.assertEqual(row[68:71], [2, WEAPON_MASK, 1 << 17])
                self.assertEqual(row[80:82], [0xFFFFFFFF, data["weapon_percent"] - 1])
                self.assertEqual(row[41:43], [3, 34 if code == "A03" else data["energy"]])
                self.assertEqual(row[29], data["cooldown_ms"])
                self.assertEqual(row[205:207], [133, 1000])
                self.assertEqual(row[12:16], [0] * 4)
                self.assertEqual(row[119:131], [0] * 12)
                self.assertEqual(row[208:212], [FAMILY, BITS[code], 0, 0])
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
        self.assertEqual(thrown[47], float_bits(50.0))  # explicit native weapon-missile travel speed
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

    def row(self, code):
        return self.spells.by_id(self.abilities[code]["spell_id"])

    def test_control_uses_separate_native_mechanics_without_donor_damage_or_immunities(self):
        interrupt, slow, disarm = (self.row(c) for c in ("C01", "C02", "C03"))
        self.assertEqual(interrupt[71:74], [68, 0, 0])
        self.assertEqual(interrupt[3], 26)
        self.assertEqual(interrupt[40], 35)  # 4-second school lockout
        self.assertEqual(slow[71:74], [6, 0, 0])
        self.assertEqual(slow[95:98], [33, 0, 0])
        self.assertEqual(slow[80], (-51) & 0xFFFFFFFF)
        self.assertEqual(disarm[95:98], [67, 0, 0])  # no immunity/ranged disarm from the donor
        self.assertEqual(disarm[3], 3)
        for code, row in zip(("C01", "C02", "C03"), (interrupt, slow, disarm)):
            self.assertEqual(row[208:212], [FAMILY, BITS.get(code, 0), 0, 0])
            self.assertEqual(row[12:16], [0, 0, 0, 0])
            self.assertFalse(row[4] & 0x20000000)  # never pierce invulnerability
            self.assertEqual(row[34:37], [0, 0, 0])

    def test_taunt_and_root_preserve_native_immunity_and_diminishing_semantics(self):
        taunt, root = self.row("C04"), self.row("C06")
        self.assertEqual(taunt[71:74], [114, 6, 0])
        self.assertEqual(taunt[95:98], [0, 11, 0])
        self.assertEqual(taunt[86:88], [6, 6])
        self.assertEqual(taunt[68], 0xFFFFFFFF)  # taunt usable without an equipped weapon
        self.assertEqual(root[95:98], [26, 0, 0])
        self.assertEqual(root[3], 7)
        self.assertEqual(root[83], 7)
        self.assertTrue(root[32] & 0x2)  # damage breaks, not merely timed/chance-based root

    def test_dodge_and_parry_do_not_borrow_spell_deflection_or_immunity(self):
        dodge, parry = self.row("D01"), self.row("D02")
        self.assertEqual(dodge[95:98], [49, 0, 0])
        self.assertEqual(parry[95:98], [47, 0, 0])
        self.assertEqual(dodge[80], 29)
        self.assertEqual(parry[80], 39)
        self.assertEqual(parry[68:71], [2, WEAPON_MASK, 1 << 17])
        self.assertEqual(parry[40], 27)

    def test_courage_breaks_only_fear_and_does_not_grant_universal_control_escape(self):
        courage = self.row("D03")
        self.assertEqual(courage[71:74], [6, 0, 0])
        self.assertEqual(courage[95:98], [77, 0, 0])
        self.assertEqual(courage[110:113], [5, 0, 0])
        self.assertTrue(courage[5] & 0x8000)  # purge existing matching mechanic
        self.assertEqual(courage[9], 0x20000)  # fleeing allowed; stun/confusion not allowed

    def test_reserve_uses_native_flat_health_return_instead_of_percentage_preservation(self):
        reserve = self.row("D05")
        self.assertEqual(reserve[95:98], [34, 0, 0])
        self.assertEqual(reserve[80], 29)  # initial percent, converted once by the aura script
        self.assertEqual(reserve[40], 8)
        sql = (FEATURE / "sql/002_combat_scripts.sql").read_text()
        self.assertIn(f"({reserve[0]}, 'aura_blademaster_reserve')", sql)
        self.assertEqual(reserve[71:74], [6, 0, 0])  # no instant heal effect to re-trigger

    def test_out_of_combat_tools_cannot_inherit_sanctuary_or_corpse_requirements(self):
        recovery, wind = self.row("H01"), self.row("M02")
        for row in (recovery, wind):
            self.assertTrue(row[4] & 0x10000000)
            self.assertEqual(row[17:19], [0, 0])  # no corpse/creature/focus requirement
        self.assertTrue(recovery[5] & 0x40)
        self.assertEqual(recovery[95:98], [20, 0, 0])
        self.assertEqual(recovery[98], 1000)
        self.assertTrue(recovery[33] & 0x8)  # movement interrupts
        self.assertTrue(recovery[33] & 0x2)  # damage interrupts
        self.assertEqual(wind[95:98], [18, 31, 0])
        self.assertEqual(wind[71:74], [6, 6, 0])  # no sanctuary effect 79
        self.assertFalse(wind[32] & 0x8)  # walking preserves windwalk
        self.assertEqual(wind[32] & 0x3006, 0x3006)

    def test_threat_drop_is_scripted_without_feign_death_or_permanent_threat_immunity(self):
        threat = self.row("U01")
        self.assertEqual(threat[71:74], [3, 0, 0])
        self.assertEqual(threat[95:98], [0, 0, 0])
        self.assertEqual(threat[86], 1)
        self.assertEqual(threat[40], 0)
        self.assertTrue(threat[5] & 0x400)  # helper itself cannot add threat or initiate combat
        self.assertEqual(self.tuning["abilities"]["U01"]["threat_reduction_percent"], 30)
        sql = (FEATURE / "sql/002_combat_scripts.sql").read_text()
        self.assertIn(f"({threat[0]}, 'spell_blademaster_threat_drop')", sql)

    def test_sweep_followup_is_free_single_target_and_preserves_native_defender_procs(self):
        first = self.row("A05")
        follow = self.spells.by_id(self.tuning["images"]["sweep_followup_spell_id"])
        self.assertEqual(first[86:88], [22, 22])
        self.assertEqual(first[89:91], [15, 15])
        self.assertEqual(follow[86:88], [6, 6])
        self.assertEqual(follow[89:94], [0, 0, 0, 0, 0])
        self.assertEqual(follow[29], 0)
        self.assertEqual(follow[42], 0)
        self.assertEqual(follow[205:207], [0, 0])
        self.assertEqual(follow[7] & 0x30000, 0)
        self.assertTrue(follow[7] & 0x200)

    def test_challenge_is_native_area_taunt_without_a_damage_effect(self):
        row = self.row("C05")
        self.assertEqual(row[71:74], [114, 6, 0])
        self.assertEqual(row[95:98], [0, 11, 0])
        self.assertEqual(row[89:91], [15, 15])
        self.assertEqual(row[92:94], [13, 13])
        self.assertFalse(row[4] & 0x20000000)

    def test_image_group_buffs_are_distinct_positive_cancelable_auras_not_talent_passives(self):
        active = self.row("A08")
        passive = self.spells.by_id(self.tuning["images"]["passive_aura_id"])
        self.assertNotEqual(active[0], passive[0])
        for row in (active, passive):
            self.assertEqual(row[71:74], [6, 0, 0])
            self.assertEqual(row[95:98], [226, 0, 0])
            self.assertFalse(row[4] & (0x40 | 0x04000000 | 0x80000000))
            self.assertGreaterEqual(row[49], self.tuning["images"]["active_count"])
            self.assertEqual(row[98], 200)
        clone = self.spells.by_id(self.tuning["images"]["clone_spell_id"])
        self.assertEqual(clone[95:98], [247, 0, 0])
        self.assertEqual(clone[40], 21)
        sql = (FEATURE / "sql/003_image_template.sql").read_text()
        for row in (active, passive):
            self.assertIn(f"({row[0]}, 0)", sql)
        self.assertIn("`attributes` = `attributes` | 16777216", sql)

    def test_group_power_buff_uses_native_raid_ap_without_replacing_shared_stack_rules(self):
        row = self.row("B02")
        self.assertEqual(row[71:74], [6, 0, 0])
        self.assertEqual(row[95:98], [99, 0, 0])
        self.assertEqual(row[86:89], [56, 0, 0])  # raid, including the caster
        self.assertEqual(row[92], 10)  # 30 yards
        self.assertEqual(row[40], 6)  # 10 minutes
        sql = (FEATURE / "sql/004_attack_power_group.sql").read_text()
        self.assertIn(f"`id` = 1004 AND `spell_id` = {row[0]}", sql)
        self.assertIn(f"VALUES (1004, {row[0]})", sql)
        self.assertNotIn("UPDATE", sql)
        self.assertNotIn("spell_group_stack_rules", sql)

    def test_weapon_advantage_is_a_charged_marker_not_a_global_physical_damage_aura(self):
        row = self.row("B03")
        self.assertEqual(row[71:74], [6, 0, 0])
        self.assertEqual(row[95:98], [4, 0, 0])
        self.assertEqual(row[36], 3)
        self.assertEqual(row[37], 0)  # no accidental max-level restriction
        self.assertEqual(row[34:36], [0, 0])  # no native per-target proc charge use
        self.assertEqual(row[68:71], [2, WEAPON_MASK, 1 << 17])
        self.assertEqual(row[40], 8)

    def test_cover_transfers_only_damage_without_native_spell_or_attack_redirection(self):
        row = self.row("D04")
        self.assertEqual(row[71:74], [6, 0, 0])
        self.assertEqual(row[95:98], [81, 0, 0])  # split, not hit redirect aura 111
        self.assertEqual(row[110:113], [1, 0, 0])  # physical only
        self.assertEqual(row[80], 99)  # remaining damage, 100%
        self.assertEqual(row[86:89], [21, 0, 0])
        self.assertEqual(row[34:37], [0, 0, 0])
        self.assertEqual(row[40], 32)

    def test_movement_casts_do_not_inherit_teleport_stun_immunity_or_damage(self):
        for code in ("M01", "M03"):
            with self.subTest(code=code):
                row = self.row(code)
                self.assertEqual(row[71:74], [3, 0, 0])
                self.assertEqual(row[95:98], [0, 0, 0])
                self.assertEqual(row[3], 0)  # no stun mechanic
                self.assertEqual(row[12:16], [0, 0, 0, 0])
                self.assertEqual(row[205:207], [133, 1000])
                self.assertEqual(row[208:212], [FAMILY, BITS.get(code, 0), 0, 0])
                self.assertFalse(row[4] & 0x20000000)  # no immunity bypass

    def test_leap_damage_is_separate_free_normalized_impact_without_its_own_jump(self):
        row = self.spells.by_id(self.tuning["movement"]["impact_spell_id"])
        self.assertEqual(row[71:74], [121, 31, 0])
        self.assertEqual(row[80:82], [0xFFFFFFFF, 74])
        self.assertEqual(row[86:88], [6, 6])
        self.assertEqual(row[68:71], [2, WEAPON_MASK, 1 << 17])
        self.assertEqual(row[29], 0)
        self.assertEqual(row[42], 0)
        self.assertEqual(row[205:207], [0, 0])
        self.assertTrue(row[7] & 0x200)  # preserve native defender/gear procs

    def test_talent_table_preserves_all_existing_records_and_emits_only_implemented_nodes(self):
        original = DBC.read(self.source / "talent.dbc")
        current = DBC.read(self.output / "DBFilesClient/talent.dbc")
        self.assertEqual(current.records[:len(original.records)], original.records)
        self.assertEqual(current.strings, original.strings)
        nodes, tuning = mastery_data.load()
        self.assertEqual(len(current.records) - len(original.records), len(tuning["nodes"]))
        added = {current.words(r)[0] for r in current.records[len(original.records):]}
        self.assertEqual(added, {nodes[k]["talent_id"] for k in tuning["nodes"]})
        self.assertEqual(set(self.manifest["combat"]["implemented_talents"]), set(tuning["nodes"]))

    def test_talent_layout_rank_links_and_prerequisites_are_native_not_automatic_learning(self):
        talents = DBC.read(self.output / "DBFilesClient/talent.dbc")
        nodes, tuning = mastery_data.load()
        for key, data in tuning["nodes"].items():
            node = nodes[key]
            row = talents.by_id(node["talent_id"])
            self.assertEqual(row[1:4], [node["tab"], node["tier"] - 1, node["column"]])
            self.assertEqual(row[4:9], node["rank_spell_ids"] + [0] * (5 - node["ranks"]))
            self.assertEqual(row[19], int(data.get("active", False)))
            if "requires" in data:
                prior = nodes[data["requires"]]
                self.assertEqual([row[13], row[16]], [prior["talent_id"], prior["ranks"] - 1])
            for entry in node["rank_spell_ids"]:
                self.assertEqual(self.spells.by_id(entry)[208:212], [FAMILY, BITS.get(key, 0), 0, 0])

    def test_critical_choices_share_one_native_five_second_aura_requirement(self):
        nodes, tuning = mastery_data.load()
        lines = DBC.read(self.output / "DBFilesClient/skilllineability.dbc")
        for code in ("T1_07", "T1_13"):
            entry = nodes[code]["rank_spell_ids"][0]
            row = self.spells.by_id(entry)
            self.assertEqual(row[24], tuning["window_spell_id"])
            self.assertEqual(row[71:74], [121, 31, 0])
            self.assertEqual(row[68:71], [2, WEAPON_MASK, 1 << 17])
            self.assertEqual(row[37], 0)
            self.assertEqual(row[205:207], [133, 1000])
            self.assertEqual(row[34:37], [0, 0, 0])
            links = [lines.words(r) for r in lines.records if lines.words(r)[2] == entry]
            self.assertEqual(len(links), 1)
            self.assertEqual(links[0][9], 0)
        row = self.spells.by_id(tuning["window_spell_id"])
        self.assertEqual(row[40], 28)
        self.assertEqual(row[49], 1)  # refresh only, no stacking windows
        self.assertFalse(row[4] & (0x40 | 0x04000000))

    def test_one_observer_handles_energy_ranks_without_each_rank_getting_proc_flags(self):
        nodes, tuning = mastery_data.load()
        for code in ("T1_04", "T1_08"):
            for entry in nodes[code]["rank_spell_ids"]:
                row = self.spells.by_id(entry)
                self.assertEqual(row[34:37], [0, 0, 0])
                self.assertTrue(row[4] & 0x40)
        observer = self.spells.by_id(tuning["observer_spell_id"])
        self.assertEqual(observer[34:37], [20, 100, 0])
        energy = self.spells.by_id(tuning["energy_spell_id"])
        self.assertEqual(energy[71:74], [30, 0, 0])
        self.assertEqual(energy[110], 3)
        self.assertEqual(energy[34:37], [0, 0, 0])

    def test_rhythm_is_a_cancelable_paid_talent_buff_with_bounded_extension_data(self):
        nodes, tuning = mastery_data.load()
        row = self.spells.by_id(nodes["T1_19"]["rank_spell_ids"][0])
        self.assertEqual(row[71:74], [6, 0, 0])
        self.assertEqual(row[95:98], [4, 0, 0])  # no global aura 79 inherited by copies
        self.assertEqual(row[86:89], [1, 0, 0])
        self.assertEqual(row[24], 0)  # usable without a critical opening
        self.assertEqual(row[29], 120000)
        self.assertEqual(row[40], 9)  # unchanged native 30-second reference
        self.assertEqual(row[42], 15)
        self.assertFalse(row[4] & (0x40 | 0x80000000 | 0x04000000))
        self.assertEqual(row[34:37], [0, 0, 0])
        self.assertEqual(tuning["nodes"]["T1_25"]["values"], [5000, 10000])
        self.assertEqual(tuning["rhythm_extension_step_ms"], 500)
        sql = (FEATURE / "sql/005_mastery_procs.sql").read_text()
        self.assertIn(f"`spell_id` = {row[0]} AND `attributes` = 0", sql)
        self.assertIn(f"`attributes` | 16777216 WHERE `spell_id` = {row[0]}", sql)

    def test_perfect_cut_is_a_normal_talent_weapon_attack_without_execute_or_crit_gate(self):
        nodes, tuning = mastery_data.load()
        row = self.spells.by_id(nodes["T1_27"]["rank_spell_ids"][0])
        self.assertEqual(row[71:74], [121, 31, 0])
        self.assertEqual(row[80:82], [0xFFFFFFFF, 199])
        self.assertEqual(row[24], 0)
        self.assertEqual(row[20:24], [0, 0, 0, 0])  # no target-low-health aura state
        self.assertEqual(row[29], 12000)
        self.assertEqual(row[42], 45)
        self.assertEqual(row[208:212], [FAMILY, BITS["T1_27"], 0, 0])
        self.assertEqual(tuning["perfect_exposure_bonus_percent"], 25)

    def test_scripted_personal_damage_talents_do_not_create_independent_proc_auras(self):
        nodes, tuning = mastery_data.load()
        for key in ("T1_10", "T1_15", "T1_17", "T1_20", "T1_25", "T1_26"):
            for entry in nodes[key]["rank_spell_ids"]:
                row = self.spells.by_id(entry)
                self.assertEqual(row[95:98], [4, 0, 0], key)
                self.assertEqual(row[34:37], [0, 0, 0], key)
                self.assertTrue(row[4] & 0x40, key)
        for entry in nodes["T1_22"]["rank_spell_ids"]:
            row = self.spells.by_id(entry)
            self.assertEqual(row[95:98], [47, 0, 0])
            self.assertEqual(row[68:71], [2, WEAPON_MASK, 1 << 17])

    def test_passive_image_threshold_helpers_are_isolated_and_not_learned(self):
        data = deception_data.load()
        charge = self.spells.by_id(data["charge_spell_id"])
        replay = self.spells.by_id(data["replay_spell_id"])
        self.assertEqual(charge[49], data["threshold"])
        self.assertEqual(charge[40], 21)
        self.assertFalse(charge[4] & (0x40 | 0x80000000))  # visible, cancellable ordinary buff
        self.assertEqual(charge[71:74], [6, 0, 0])
        self.assertEqual(charge[95:98], [4, 0, 0])
        self.assertEqual(replay[71:74], [2, 0, 0])
        self.assertEqual(replay[74], 1)  # fixed-damage reference, no random dice
        self.assertEqual(replay[213], 2)  # physical melee mitigation/avoidance
        self.assertTrue(replay[6] & 0x20000000)  # no second crit multiplication
        self.assertFalse(replay[8] & 0x100)  # do not bypass armor
        self.assertEqual(replay[42], 0)
        self.assertEqual(replay[205:207], [0, 0])
        lines = DBC.read(self.output / "DBFilesClient/skilllineability.dbc")
        learned = {lines.words(r)[2] for r in lines.records}
        sql = (FEATURE / "sql/002_combat_scripts.sql").read_text()
        for entry in (data["charge_spell_id"], data["replay_spell_id"]):
            self.assertNotIn(entry, learned)
            self.assertEqual(self.spells.by_id(entry)[208:212], [FAMILY, 0, 0, 0])
        self.assertIn(f"({data['replay_spell_id']}, 'spell_blademaster_image_replay')", sql)
        self.assertIn(str(data["charge_spell_id"]), (FEATURE / "sql/006_deception_charges.sql").read_text())

    def test_deception_layout_budget_and_manifest_include_only_implemented_nodes(self):
        data = deception_data.load()
        catalog = json.loads((FEATURE / "class-catalog.json").read_text())
        tree = catalog["talent_trees"][1]
        implemented = {n["key"] for n in tree["nodes"] if n["implementation"] == "source_added_uncompiled"}
        self.assertEqual(implemented, set(data["nodes"]))
        self.assertEqual(len(implemented), 27)
        talents = DBC.read(self.output / "DBFilesClient/talent.dbc")
        added = {talents.words(r)[0] for r in talents.records}
        for node in tree["nodes"]:
            if node["key"] in implemented:
                self.assertEqual(talents.by_id(node["talent_id"])[1], tree["talent_tab_id"])
            else:
                self.assertNotIn(node["talent_id"], added)
        self.assertEqual(data["out_of_combat_ms"], 10000)
        self.assertLessEqual(data["nodes"]["T2_04"]["values"][-1] + data["nodes"]["T2_08"]["values"][-1], 60)
        self.assertIn("deception-tuning.json", self.manifest["combat"]["design_sha256"])

    def test_deception_active_attacks_have_own_family_bits_and_native_learning_categories(self):
        nodes, tuning = mastery_data.load()
        lines = DBC.read(self.output / "DBFilesClient/skilllineability.dbc")
        for code in ("T2_07", "T2_13"):
            entry = nodes[code]["rank_spell_ids"][0]
            row = self.spells.by_id(entry)
            self.assertEqual(row[71:74], [121, 31, 0])
            self.assertEqual(row[80:82], [0xFFFFFFFF, tuning["nodes"][code]["values"][0] - 1])
            self.assertEqual(row[24], 0)  # no critical-window prerequisite
            self.assertEqual(row[208:212], [FAMILY, BITS[code], 0, 0])
            learned = [lines.words(r) for r in lines.records if lines.words(r)[2] == entry]
            self.assertEqual(len(learned), 1)
            self.assertEqual(learned[0][1], 59001)
            self.assertEqual(learned[0][8], 0)  # no automatic talent learning
        self.assertEqual(BITS["T2_07"], 1 << 10)
        self.assertEqual(BITS["T2_13"], 1 << 11)

    def test_twin_followup_is_single_target_free_and_separate_from_original_aoe_sweep(self):
        data = deception_data.load()
        row = self.spells.by_id(data["twin_followup_spell_id"])
        parent = self.spells.by_id(901160)
        self.assertEqual(row[71:74], parent[71:74])
        self.assertEqual(row[80:83], parent[80:83])
        self.assertEqual(row[86:88], [6, 6])
        self.assertEqual(row[89:94], [0] * 5)
        self.assertEqual(row[42], 0)
        self.assertEqual(row[29], 0)
        self.assertEqual(row[205:207], [0, 0])
        self.assertEqual(row[208:212], [FAMILY, 0, 0, 0])
        self.assertTrue(row[7] & 0x200)
        original = self.spells.by_id(self.tuning["images"]["sweep_followup_spell_id"])
        self.assertNotEqual(row[0], original[0])
        cost = self.spells.by_id(901167)
        self.assertEqual(cost[122:125], [BITS["T2_13"], 0, 0])
        lines = DBC.read(self.output / "DBFilesClient/skilllineability.dbc")
        self.assertNotIn(data["twin_followup_spell_id"], {lines.words(r)[2] for r in lines.records})

    def test_prepared_strike_is_one_bounded_temporary_buff_not_another_summon(self):
        data = deception_data.load()
        row = self.spells.by_id(901190)
        self.assertEqual(row[71:74], [6, 0, 0])
        self.assertEqual(row[95:98], [4, 0, 0])
        self.assertEqual(row[86], 1)
        self.assertEqual(row[29], 30000)
        self.assertEqual(row[40], 1)
        self.assertEqual(row[42], 10)
        self.assertEqual(row[49], 1)
        duration = DBC.read(self.source / "spellduration.dbc").by_id(row[40])
        self.assertEqual(duration[1:], [10000, 0, 10000])
        self.assertEqual(row[208:212], [FAMILY, 0, 0, 0])
        self.assertIn('901190', (FEATURE / "sql/006_deception_charges.sql").read_text())
        strongest = (data["nodes"]["T2_04"]["values"][-1] + data["nodes"]["T2_08"]["values"][-1]
                     + data["nodes"]["T2_19"]["values"][-1] + data["finisher_echo_bonus"])
        self.assertLessEqual(strongest, data["passive_repeat_cap"])
        self.assertLessEqual(data["nodes"]["T2_16"]["values"][-1] + data["nodes"]["T2_19"]["values"][-1],
                             data["active_repeat_cap"])

    def test_deception_native_cooldowns_and_private_movement_flags_are_exact(self):
        nodes, tuning = mastery_data.load()
        for key, code in (("T2_09", "M02"), ("T2_22", "M03")):
            for entry, value in zip(nodes[key]["rank_spell_ids"], tuning["nodes"][key]["values"]):
                row = self.spells.by_id(entry)
                self.assertEqual(row[95], 107)
                self.assertEqual(row[110], 11)
                self.assertEqual(row[122:125], [BITS[code], 0, 0])
                self.assertEqual(row[80], (-value - 1) & 0xFFFFFFFF)
            self.assertEqual(self.spells.by_id(self.abilities[code]["spell_id"])[209], BITS[code])
        self.assertEqual(BITS["M02"], 1 << 12)
        self.assertEqual(BITS["M03"], 1 << 13)

    def test_agility_talents_keep_native_stat_auras_for_immediate_stat_recalculation(self):
        nodes, tuning = mastery_data.load()
        for key in ("T1_06", "T2_03"):
            for entry, amount in zip(nodes[key]["rank_spell_ids"], tuning["nodes"][key]["values"]):
                row = self.spells.by_id(entry)
                self.assertEqual(row[95], 268)
                self.assertEqual(row[110], 1)
                self.assertEqual(row[80], amount - 1)
        self.assertEqual(tuning["nodes"]["T2_03"]["values"], [10, 20, 30, 40, 50])

    def test_image_modifier_helpers_are_native_hidden_isolated_and_unlearned(self):
        data = deception_data.load()
        lines = DBC.read(self.output / "DBFilesClient/skilllineability.dbc")
        learned = {lines.words(r)[2] for r in lines.records}
        for key, aura, misc in (("image_accuracy_spell_id", 54, 0), ("image_threat_spell_id", 10, 1)):
            row = self.spells.by_id(data[key])
            self.assertEqual(row[71:74], [6, 0, 0])
            self.assertEqual(row[95:98], [aura, 0, 0])
            self.assertEqual(row[110], misc)
            self.assertTrue(row[4] & 0x80)
            self.assertEqual(row[208:212], [FAMILY, 0, 0, 0])
            self.assertNotIn(row[0], learned)

    def test_active_window_discount_matches_cost_probes_and_preserves_energy_floor(self):
        data = deception_data.load()
        row = self.spells.by_id(data["window_cost_spell_id"])
        attacks = [key for key in BITS if key not in ("M02", "M03", "C04", "C02", "D04")]
        self.assertEqual(row[95], 107)
        self.assertEqual(row[110], 14)
        self.assertEqual(row[122:125], [mask(attacks), 0, 0])
        self.assertEqual(row[36], 0)  # continuous window, never one charge per target
        self.assertEqual(row[209:212], [0, 0, 0])
        self.assertTrue(row[122] & self.spells.by_id(903010)[209])
        self.assertTrue(row[122] & self.spells.by_id(903011)[209])
        self.assertFalse(row[122] & BITS["M02"])
        self.assertFalse(row[122] & BITS["M03"])
        self.assertIn(str(row[0]), (FEATURE / "sql/006_deception_charges.sql").read_text())
        minimums = deception_data.minimum_class_costs(data)
        self.assertEqual(min(minimums.values()), 9)
        self.assertGreaterEqual(min(minimums.values()), 5)

    def test_final_deception_multipliers_have_bounded_count_duration_and_damage(self):
        data = deception_data.load()
        nodes = data["nodes"]
        passive = sum(max(nodes[k]["values"]) for k in ("T2_04", "T2_08", "T2_19", "T2_24")) + data["finisher_echo_bonus"]
        active = sum(max(nodes[k]["values"]) for k in ("T2_16", "T2_19", "T2_24", "T2_27"))
        self.assertEqual(passive, 90)
        self.assertEqual(active, 45)
        self.assertEqual(data["passive_repeat_cap"], passive)
        self.assertEqual(data["active_repeat_cap"], active)
        self.assertEqual(self.tuning["images"]["active_count"], 3)
        self.assertEqual(self.tuning["images"]["passive_cap"], 3)
        self.assertEqual(self.tuning["images"]["active_duration_ms"] + max(nodes["T2_23"]["values"]), 18000)
        self.assertLessEqual(max(nodes["T2_21"]["values"]), 20)

    def test_defense_passives_use_native_stamina_armor_dodge_and_weapon_parry(self):
        nodes, tuning = mastery_data.load()
        for key, aura, misc in (("T3_01", 137, 2), ("T3_02", 101, 1), ("T3_04", 49, 0), ("T3_05", 47, 0)):
            for entry, value in zip(nodes[key]["rank_spell_ids"], tuning["nodes"][key]["values"]):
                row = self.spells.by_id(entry)
                self.assertEqual(row[95:98], [aura, 0, 0])
                self.assertEqual(row[110], misc)
                self.assertEqual(row[80], value - 1)
                if key == "T3_05":
                    self.assertEqual(row[68:71], [2, WEAPON_MASK, 1 << 17])
        self.assertEqual(self.spells.by_id(902111)[95], 4)  # script scopes personal weapon threat
        self.assertEqual(self.spells.by_id(902156)[95], 4)

    def test_counter_has_its_own_native_window_cost_cooldown_and_single_target(self):
        data = defense_data.load()
        row = self.spells.by_id(902130)
        self.assertEqual(row[24], data["window_spell_id"])
        self.assertNotEqual(row[24], mastery_data.load()[1]["window_spell_id"])
        self.assertEqual(row[42], 25)
        self.assertEqual(row[29], 6000)
        self.assertEqual(row[71:74], [121, 31, 0])
        self.assertEqual(row[80:82], [0xFFFFFFFF, 149])
        self.assertEqual(row[86:88], [6, 6])
        self.assertEqual(row[92:94], [0, 0])
        self.assertEqual(row[209:212], [BITS["T3_07"], 0, 0])
        self.assertEqual(BITS["T3_07"], 1 << 14)
        sql = (FEATURE / "sql/002_combat_scripts.sql").read_text()
        self.assertIn("(902130, 'spell_blademaster_attack')", sql)
        self.assertIn("(902130, 'spell_blademaster_counter')", sql)
        lines = DBC.read(self.output / "DBFilesClient/skilllineability.dbc")
        self.assertEqual([lines.words(r)[1] for r in lines.records if lines.words(r)[2] == 902130], [59002])

    def test_counter_guard_is_finite_charges_without_automatic_proc_consumption(self):
        data = defense_data.load()
        row = self.spells.by_id(data["guard_spell_id"])
        self.assertEqual(row[36], 1)
        self.assertEqual(row[34], 0)  # script consumes actual absorbs, never an extra native proc
        self.assertEqual(row[71:74], [6, 0, 0])
        self.assertEqual(row[95:98], [69, 0, 0])
        self.assertEqual(row[110], 127)  # physical and magic schools
        self.assertEqual(row[40], 32)
        self.assertEqual(row[49], 1)  # no accumulated aura stacks on refresh
        self.assertEqual(data["guard_percent"] + max(data["nodes"]["T3_11"]["values"]), 35)
        self.assertEqual(1 + max(data["nodes"]["T3_14"]["values"]), 3)
        self.assertEqual(data["guard_duration_ms"] + max(data["nodes"]["T3_16"]["values"]), 9000)

    def test_defense_observer_allows_zero_damage_dodge_parry_and_helpers_are_unlearned(self):
        data = defense_data.load()
        sql = (FEATURE / "sql/007_defense_procs.sql").read_text()
        self.assertIn(f"({data['observer_spell_id']}, 40, 0, 2, 48, 2, 100)", sql)
        observer = self.spells.by_id(data["observer_spell_id"])
        self.assertEqual(observer[34:36], [40, 100])
        self.assertTrue(observer[4] & 0x40)
        window = self.spells.by_id(data["window_spell_id"])
        self.assertEqual(window[40], 28)
        self.assertEqual(window[36], 0)
        self.assertEqual(data["energy_cooldown_ms"], 1000)
        lines = DBC.read(self.output / "DBFilesClient/skilllineability.dbc")
        learned = {lines.words(r)[2] for r in lines.records}
        for key in ("observer_spell_id", "window_spell_id", "guard_spell_id", "energy_spell_id"):
            entry = data[key]
            self.assertNotIn(entry, learned)
            self.assertEqual(self.spells.by_id(entry)[208:212], [FAMILY, 0, 0, 0])
        for key in ("window_spell_id", "guard_spell_id"):
            self.assertIn(str(data[key]), sql)

    def test_area_replay_preserves_area_category_without_new_target_search(self):
        data = deception_data.load()
        row = self.spells.by_id(data["area_replay_spell_id"])
        solo = self.spells.by_id(data["replay_spell_id"])
        self.assertEqual(row[71:74], [2, 0, 0])
        self.assertEqual(row[86:89], [6, 0, 0])  # only explicit original recipient
        self.assertEqual(row[89:95], [0] * 6)  # no secondary target/area radius
        self.assertEqual(row[212], 5)
        self.assertEqual(row[213], solo[213])
        self.assertEqual(row[6], solo[6])
        self.assertEqual(row[209:212], [0, 0, 0])
        sql = (FEATURE / "sql/002_combat_scripts.sql").read_text()
        self.assertIn(f"({row[0]}, 'spell_blademaster_image_replay')", sql)
        lines = DBC.read(self.output / "DBFilesClient/skilllineability.dbc")
        self.assertNotIn(row[0], {lines.words(r)[2] for r in lines.records})

    def test_defense_catalog_emits_all_twenty_seven_source_nodes(self):
        data = defense_data.load()
        catalog = json.loads((FEATURE / "class-catalog.json").read_text())
        tree = catalog["talent_trees"][2]
        active = {n["key"] for n in tree["nodes"] if n["implementation"] == "source_added_uncompiled"}
        self.assertEqual(active, set(data["nodes"]))
        self.assertEqual(len(active), 27)
        talents = DBC.read(self.output / "DBFilesClient/talent.dbc")
        ids = {talents.words(r)[0] for r in talents.records}
        for node in tree["nodes"]:
            if node["key"] in active:
                self.assertEqual(talents.by_id(node["talent_id"])[1], 9402)
            else:
                self.assertNotIn(node["talent_id"], ids)
        self.assertIn("defense-tuning.json", self.manifest["combat"]["design_sha256"])

    def test_reply_circle_is_a_separate_area_attack_without_guard_or_counter_window(self):
        row = self.spells.by_id(902160)
        self.assertEqual(row[71:74], [121, 31, 0])
        self.assertEqual(row[80:82], [0xFFFFFFFF, 109])
        self.assertEqual(row[86:88], [22, 22])
        self.assertEqual(row[89:91], [15, 15])
        self.assertEqual(row[92:94], [8, 8])
        self.assertEqual(row[19], 0)  # source-centred circle, no explicit facing target
        self.assertEqual(row[24], 0)  # never consumes the counter opportunity
        self.assertEqual(row[42], 40)
        self.assertEqual(row[29], 8000)
        self.assertEqual(row[209:212], [BITS["T3_13"], 0, 0])
        self.assertEqual(BITS["T3_13"], 1 << 15)
        sql = (FEATURE / "sql/002_combat_scripts.sql").read_text()
        self.assertIn("(902160, 'spell_blademaster_circle')", sql)
        self.assertIn("(902160, 'spell_blademaster_attack')", sql)
        self.assertNotIn("(902160, 'spell_blademaster_counter')", sql)

    def test_defensive_image_talents_are_passive_and_require_the_full_core_mechanic(self):
        nodes, tuning = mastery_data.load()
        talents = DBC.read(self.output / "DBFilesClient/talent.dbc")
        sql = (FEATURE / "sql/002_combat_scripts.sql").read_text()
        for key in ("T3_18", "T3_21", "T3_26", "T3_27"):
            node = nodes[key]
            record = talents.by_id(node["talent_id"])
            self.assertEqual(record[19], 0)  # no second summon button
            if key != "T3_18":
                self.assertEqual(record[13], nodes["T3_18"]["talent_id"])
                self.assertEqual(record[16], 2)  # all three prerequisite ranks
            for entry in node["rank_spell_ids"]:
                row = self.spells.by_id(entry)
                self.assertEqual(row[71:74], [6, 0, 0])
                self.assertEqual(row[95:98], [4, 0, 0])
                self.assertEqual(row[34:37], [0, 0, 0])
                self.assertEqual(row[42], 0)
                self.assertNotIn(f"({entry}, '", sql)
        self.assertEqual(tuning["nodes"]["T3_26"]["values"], [25, 50])

    def test_defensive_images_have_short_bounded_distraction_and_separate_health_budget(self):
        data = defense_data.load()
        self.assertEqual(data["nodes"]["T3_18"]["values"], [3000, 4000, 5000])
        self.assertLess(max(data["nodes"]["T3_18"]["values"]), self.tuning["images"]["active_duration_ms"])
        self.assertEqual(data["defensive_image_radius"], 20)
        self.assertEqual(data["defensive_image_target_cap"], 20)
        self.assertEqual(data["defensive_image_damage_percent"], 1)
        self.assertEqual(data["defensive_image_health_percent"]
                         * (100 + max(data["nodes"]["T3_21"]["values"])
                            + max(data["nodes"]["T3_27"]["values"])), 9250)
        self.assertEqual(self.tuning["images"]["health_percent"], 15)
        self.assertEqual(self.tuning["images"]["damage_percent"], 15)

    def test_defensive_mode_preserves_existing_cancelable_group_auras_and_single_summon(self):
        active = self.row("A08")
        passive = self.spells.by_id(self.tuning["images"]["passive_aura_id"])
        for row in (active, passive):
            self.assertEqual(row[95], 226)  # existing periodic dummy group maintenance
            self.assertFalse(row[4] & 0x80000000)  # no CANT_CANCEL flag
            self.assertEqual(row[34:37], [0, 0, 0])
        self.assertEqual(self.tuning["images"]["active_count"], 3)
        self.assertEqual(self.tuning["images"]["passive_cap"], 3)
        self.assertEqual(self.row("A08")[0], 900007)

    def test_catch_strike_is_one_short_preparation_without_stat_or_magic_immunity(self):
        row = self.spells.by_id(902190)
        self.assertEqual(row[71:74], [6, 0, 0])
        self.assertEqual(row[95:98], [4, 0, 0])  # script handles eligible parry rolls
        self.assertEqual(row[36], 1)
        self.assertEqual(row[34], 0)  # notification consumes it, never generic proc charges
        self.assertEqual(row[40], 27)
        self.assertEqual(row[29], 90000)
        self.assertEqual(row[42], 15)
        self.assertEqual(row[68:71], [2, WEAPON_MASK, 1 << 17])
        self.assertEqual(row[209:212], [0, 0, 0])
        self.assertIn('902190', (FEATURE / "sql/007_defense_procs.sql").read_text())
        self.assertIn("(902190, 'spell_blademaster_catch_strike')",
                      (FEATURE / "sql/002_combat_scripts.sql").read_text())

    def test_tank_cooldown_slow_and_counter_cost_modifiers_have_exact_native_masks(self):
        nodes, tuning = mastery_data.load()
        for key, op, code in (("T3_09", 11, "C04"), ("T3_17", 3, "C02"),
                              ("T3_20", 11, "D04"), ("T3_23", 14, "T3_07")):
            for entry, amount in zip(nodes[key]["rank_spell_ids"], tuning["nodes"][key]["values"]):
                row = self.spells.by_id(entry)
                self.assertEqual(row[95], 107)
                self.assertEqual(row[110], op)
                self.assertEqual(row[80], (-amount - 1) & 0xFFFFFFFF)
                self.assertEqual(row[122:125], [BITS[code], 0, 0])
        self.assertEqual([BITS[c] for c in ("C04", "C02", "D04")], [1 << 16, 1 << 17, 1 << 18])
        self.assertEqual(self.spells.by_id(902126)[122], mask(["A04", "A05", "T3_13"]))
        self.assertEqual(deception_data.minimum_class_costs(deception_data.load())["T3_07"], 9)
        self.assertEqual(deception_data.minimum_class_costs(deception_data.load())["T3_13"], 30)

    def test_npc_crit_and_steel_tradeoff_are_scoped_script_talents_not_global_aura197(self):
        nodes, tuning = mastery_data.load()
        for key in ("T3_10", "T3_24"):
            for entry in nodes[key]["rank_spell_ids"]:
                self.assertEqual(self.spells.by_id(entry)[95:98], [4, 0, 0])
        self.assertEqual(tuning["nodes"]["T3_10"]["values"], [2, 4, 6])
        self.assertEqual(tuning["nodes"]["T3_24"]["values"], [50, 100])
        self.assertEqual(tuning["nodes"]["T3_24"]["penalty_divisor"], 10)
        for entry, loss in zip(nodes["T3_24"]["rank_spell_ids"], [5, 10]):
            row = self.spells.by_id(entry)
            offset = row[178]  # ruRU description
            end = self.spells.strings.index(0, offset)
            self.assertIn(f"{loss}%", self.spells.strings[offset:end].decode("utf-8"))

    def test_ally_cover_and_reserve_budget_preserve_original_native_effects(self):
        data = defense_data.load()
        self.assertEqual(data["cover_absorb_per_rank"] * 3, 15)
        self.assertEqual(self.tuning["abilities"]["D05"]["health_percent"]
                         + max(data["nodes"]["T3_22"]["values"]), 40)
        cover = self.spells.by_id(self.abilities["D04"]["spell_id"])
        reserve = self.spells.by_id(self.abilities["D05"]["spell_id"])
        self.assertEqual(cover[95:98], [81, 0, 0])
        self.assertEqual(cover[80], 99)  # split stays 100%; reduction is separately absorbed
        self.assertEqual(reserve[95:98], [34, 0, 0])
        self.assertEqual(reserve[80], 29)

    def test_first_tree_has_all_27_implemented_nodes(self):
        catalog = json.loads((FEATURE / "class-catalog.json").read_text())
        talents = DBC.read(self.output / "DBFilesClient/talent.dbc")
        ids = {talents.words(r)[0] for r in talents.records}
        pending = [node for node in catalog["talent_trees"][0]["nodes"] if node["implementation"] == "pending"]
        self.assertEqual(pending, [])
        self.assertEqual(len(catalog["talent_trees"][0]["nodes"]), 27)
        for node in pending:
            self.assertNotIn(node["talent_id"], ids)

    def test_native_modifiers_have_an_isolated_family_and_matching_client_class_set(self):
        classes = DBC.read(self.output / "DBFilesClient/chrclasses.dbc")
        self.assertEqual(classes.by_id(10)[56], FAMILY)
        original = DBC.read(self.source / "chrclasses.dbc")
        self.assertEqual(classes.by_id(10)[3], original.by_id(4)[3])
        self.assertEqual(FAMILY, 18)
        self.assertEqual(len(set(BITS.values())), len(BITS))
        for value in BITS.values():
            self.assertEqual(value.bit_count(), 1)
        # Delayed hits and mirror helpers must not consume the owner's charges.
        for entry in (903001, 903002, 903003, 903004, 903005):
            self.assertEqual(self.spells.by_id(entry)[208:212], [FAMILY, 0, 0, 0])

    def test_cost_cooldown_and_crit_mods_use_exact_native_operations_and_masks(self):
        nodes, tuning = mastery_data.load()
        expected = {"T1_02": (107, 14, -6, ["A01"]), "T1_12": (107, 11, -1500, ["A03"]),
                    "T1_14": (107, 14, -6, ["T1_07", "T1_13"]),
                    "T1_16": (108, 15, 30, ["T1_07", "T1_13"]),
                    "T1_23": (107, 7, 3, ["A01", "A03", "T1_07", "T1_13", "T1_27"])}
        for key, (aura, operation, value, affected) in expected.items():
            row = self.spells.by_id(nodes[key]["rank_spell_ids"][-1])
            self.assertEqual(row[95], aura)
            self.assertEqual(row[110], operation)
            self.assertEqual(row[80], (value - 1) & 0xFFFFFFFF)
            self.assertEqual(row[122:125], [mask(affected), 0, 0])
            self.assertEqual(row[208], FAMILY)
            self.assertEqual(row[34:37], [0, 0, 0])
            self.assertTrue(row[4] & 0x40)

    def test_discount_helpers_are_single_charged_native_cost_mods_not_energy_refunds(self):
        _, tuning = mastery_data.load()
        for key, affected in (("tempo_discount_spell_id", ["A01"]),
                              ("leap_discount_spell_id", ["A01", "A02", "A03", "T1_07", "T1_27", "T2_07", "T2_13", "T3_07"])):
            row = self.spells.by_id(tuning[key])
            self.assertEqual(row[71:74], [6, 0, 0])
            self.assertEqual(row[95:98], [107, 0, 0])
            self.assertEqual(row[110], 14)
            self.assertEqual(row[36], 1)
            self.assertEqual(row[37], 0)
            self.assertEqual(row[40], 28)
            self.assertEqual(row[34:36], [0, 0])
            self.assertEqual(row[122:125], [mask(affected), 0, 0])
            self.assertEqual(row[208:212], [FAMILY, 0, 0, 0])
            self.assertFalse(row[4] & (0x40 | 0x04000000))

    def test_initial_discount_combinations_remain_paid_and_cross_strike_keeps_a_cooldown(self):
        nodes, tuning = mastery_data.load()
        precise = self.row("A01")[42]
        basic = tuning["nodes"]["T1_02"]["values"][-1]
        tempo = tuning["nodes"]["T1_11"]["values"][-1]
        leap = tuning["nodes"]["T1_18"]["values"][-1]
        self.assertEqual(precise - basic - tempo - leap, 22)
        self.assertEqual(self.row("A03")[29] - tuning["nodes"]["T1_12"]["values"][-1], 6500)
        for code in ("T1_07", "T1_13"):
            row = self.spells.by_id(nodes[code]["rank_spell_ids"][0])
            remaining = row[42] - tuning["nodes"]["T1_14"]["values"][-1]
            if code == "T1_07":
                remaining -= leap
            self.assertGreaterEqual(remaining, 18)

    def test_target_cost_references_are_nonlearned_blocked_metadata_with_exact_cost_masks(self):
        nodes, tuning = mastery_data.load()
        lines = DBC.read(self.output / "DBFilesClient/skilllineability.dbc")
        for key, amount in (("cost_probe_full_spell_id", 40), ("cost_probe_mid_spell_id", 37)):
            row = self.spells.by_id(tuning[key])
            self.assertEqual(row[42], amount)
            self.assertEqual(row[71:74], [3, 0, 0])
            self.assertEqual(row[208:212], [FAMILY, BITS["A03"], 0, 0])
            self.assertEqual(row[34:37], [0, 0, 0])
            self.assertFalse(any(lines.words(r)[2] == row[0] for r in lines.records))
            sql = (FEATURE / "sql/002_combat_scripts.sql").read_text()
            self.assertIn(f"({row[0]}, 'spell_blademaster_cost_probe')", sql)
        for key in ("T1_21", "T1_24"):
            for entry in nodes[key]["rank_spell_ids"]:
                row = self.spells.by_id(entry)
                self.assertEqual(row[95:98], [4, 0, 0])
                self.assertEqual(row[110], 0)  # not a misleading RESIST_MISS modifier
        self.assertEqual(self.row("A03")[42], 34)
        self.assertEqual(tuning["cross_strike_base_cost"], 40)

    def test_combat_output_stages_the_matching_required_cost_addon(self):
        folder = self.output / "Interface/AddOns/ACBlademaster"
        import hashlib
        for name, digest in self.manifest["combat"]["required_client_addon"].items():
            self.assertEqual(hashlib.sha256((folder / name).read_bytes()).hexdigest(), digest)
        self.assertEqual(set(self.manifest["combat"]["required_client_addon"]),
                         {"ACBlademaster.toc", "Data.lua", "Cost.lua"})


if __name__ == "__main__":
    unittest.main()
