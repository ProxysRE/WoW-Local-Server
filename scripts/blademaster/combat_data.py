"""Implemented combat/utility data, isolated from the unfinished class catalogue.

Generates matching C++ constants/SQL bindings and extends only the new class DBC
records. The ordinary DEV0.2 builder does not enable this internal iteration.
"""
import argparse
import hashlib
import json
from pathlib import Path
import struct

from dbc import DBC, DBCError
from utility_data import UTILITY_NAMES, UTILITY_APPEARANCES
from utility_data import bindings as utility_bindings, describe as describe_utility, populate as populate_utility
import advanced_data
import mastery_data
import deception_data
import defense_data
import spell_families
import progression_data

ROOT = Path(__file__).resolve().parents[2]
FEATURE = ROOT / "features/blademaster"
NAMES = {"A01": ("Precise Cut", "SPELL_PRECISE_CUT"),
         "A02": ("Revealing Lunge", "SPELL_REVEALING_LUNGE"),
         "A03": ("Cross Strike", "SPELL_CROSS_STRIKE"),
         "A04": ("Broad Arc", "SPELL_BROAD_ARC"),
         "A06": ("Piercing Blade", "SPELL_PIERCING_BLADE"),
         "A07": ("Thrown Blade", "SPELL_THROWN_BLADE"),
         "B01": ("Focus", "SPELL_FOCUS")}
NAMES.update(UTILITY_NAMES)
NAMES.update(advanced_data.NAMES)
NAMES["A05"] = ("Circular Sequence", "SPELL_CIRCULAR_SEQUENCE")
WEAPON_MASK = (1 << 1) | (1 << 6) | (1 << 8)
APPEARANCE_DONORS = {"A01": 1752, "A02": 7386, "A03": 1464, "A04": 845,
                     "A06": 46968, "A07": 57755, "B01": 13750}
APPEARANCE_DONORS.update(UTILITY_APPEARANCES)
APPEARANCE_DONORS.update(advanced_data.APPEARANCES)


def load_data():
    catalog = json.loads((FEATURE / "class-catalog.json").read_text(encoding="utf-8"))
    tuning = json.loads((FEATURE / "combat-tuning.json").read_text(encoding="utf-8"))
    abilities = {a["code"]: a for a in catalog["abilities"]}
    if set(tuning["abilities"]) != set(NAMES):
        raise DBCError("Combat implementation and tuning entries differ")
    ids = [abilities[code]["spell_id"] for code in NAMES] + [tuning["exposure"]["spell_id"],
           tuning["images"]["sweep_followup_spell_id"], tuning["images"]["passive_aura_id"],
           tuning["images"]["clone_spell_id"], tuning["movement"]["impact_spell_id"]]
    if len(set(ids)) != len(ids):
        raise DBCError("Combat/helper spell ID collision")
    for data in tuning["abilities"].values():
        if not (1 <= data["level"] <= 80 and 0 <= data["energy"] <= 100 and data["cooldown_ms"] >= 0):
            raise DBCError("Invalid combat tuning")
        if "weapon_percent" in data and not 1 <= data["weapon_percent"] <= 300:
            raise DBCError("Weapon coefficient outside the initial tuning budget")
        if "restore_energy" in data and not 1 <= data["restore_energy"] <= 100:
            raise DBCError("Energy restoration outside the resource budget")
        if "duration_ms" in data and not 0 < data["duration_ms"] <= (600000 if data.get("kind") == "attack_power" else 30000):
            raise DBCError("Utility duration outside the initial budget")
        for field in ("slow_percent", "dodge_percent", "parry_percent", "health_percent",
                      "heal_percent_per_tick", "speed_percent"):
            if field in data and not 0 < data[field] <= 100:
                raise DBCError("Invalid utility percentage: " + field)
        if "tick_ms" in data and not 0 < data["tick_ms"] <= data["duration_ms"]:
            raise DBCError("Invalid recovery tick interval")
    if not 0 < tuning["abilities"]["U01"]["threat_reduction_percent"] < 100:
        raise DBCError("Threat reduction must preserve some accumulated threat")
    if not (1 <= tuning["abilities"]["B03"]["charges"] <= 5
            and 1 <= tuning["abilities"]["B03"]["bonus_percent"] <= 50
            and 1 <= tuning["abilities"]["B02"]["attack_power_per_level"] <= 10
            and 1 <= tuning["abilities"]["M01"]["impact_weapon_percent"] <= 150
            and 1 <= tuning["abilities"]["M03"]["distance"] <= 5):
        raise DBCError("Invalid buff/movement budget")
    movement = tuning["movement"]
    if not (10 <= movement["speed_xy"] <= 80 and 10 <= movement["backstep_speed_xy"] <= 28 and 1 <= movement["speed_z"] <= 6
            and 20 <= movement["landing_poll_ms"] <= 100 and 1 <= movement["landing_max_polls"] <= 100):
        raise DBCError("Invalid landing budget")
    area = tuning["area"]
    if not (1 <= area["max_targets"] <= 10 and 0 < area["max_vertical_delta"] <= 5
            and 0 < area["line_half_width"] <= 3):
        raise DBCError("Invalid area geometry budget")
    if not 0 <= tuning["exposure"]["cross_strike_bonus_percent"] <= 100:
        raise DBCError("Exposure bonus outside the initial tuning budget")
    images = tuning["images"]
    if not (1 <= images["active_count"] <= 5 and 1 <= images["passive_cap"] <= 5
            and 0 < images["health_percent"] <= 100 and 0 < images["damage_percent"] <= 100):
        raise DBCError("Invalid image budget")
    return abilities, tuning


def generated_sources() -> dict[Path, str]:
    abilities, tuning = load_data()
    entries = [f"    {NAMES[code][1]} = {abilities[code]['spell_id']}," for code in NAMES]
    header = (
        "// Generated by scripts/blademaster/combat_data.py; edit combat-tuning.json.\n"
        "// SPDX-License-Identifier: GPL-2.0-or-later\n"
        "#ifndef BLADEMASTER_COMBAT_DATA_H\n#define BLADEMASTER_COMBAT_DATA_H\n\n"
        "#include <cstdint>\n\nnamespace Blademaster\n{\nenum Spells : std::uint32_t\n{\n"
        + "\n".join(entries) + f"\n    SPELL_EXPOSURE = {tuning['exposure']['spell_id']},\n"
        + f"    SPELL_SWEEP_FOLLOWUP = {tuning['images']['sweep_followup_spell_id']},\n"
        + f"    SPELL_PASSIVE_IMAGES = {tuning['images']['passive_aura_id']},\n"
        + f"    SPELL_IMAGE_APPEARANCE = {tuning['images']['clone_spell_id']},\n"
        + f"    SPELL_LEAP_IMPACT = {tuning['movement']['impact_spell_id']}\n}};\n\n"
        + f"inline constexpr std::uint32_t CROSS_STRIKE_BONUS_PERCENT = {tuning['exposure']['cross_strike_bonus_percent']};\n"
        + f"inline constexpr std::uint32_t MAX_AREA_TARGETS = {tuning['area']['max_targets']};\n"
        + f"inline constexpr float MAX_VERTICAL_DELTA = {tuning['area']['max_vertical_delta']}f;\n"
        + f"inline constexpr float LINE_HALF_WIDTH = {tuning['area']['line_half_width']}f;\n"
        + f"inline constexpr std::int32_t THREAT_REDUCTION_PERCENT = {tuning['abilities']['U01']['threat_reduction_percent']};\n"
        + "\n".join(f"inline constexpr std::uint32_t {name} = {value};" for name, value in {
            "NPC_IMAGE": tuning["images"]["creature_entry"], "IMAGE_COUNT": tuning["images"]["active_count"],
            "PASSIVE_IMAGE_CAP": tuning["images"]["passive_cap"], "IMAGE_HEALTH_PERCENT": tuning["images"]["health_percent"],
            "IMAGE_DAMAGE_PERCENT": tuning["images"]["damage_percent"], "IMAGE_SCAN_MS": tuning["images"]["scan_ms"],
            "IMAGE_LIFETIME_MS": tuning["images"]["active_duration_ms"],
            "PASSIVE_IMAGE_LIFETIME_MS": tuning["images"]["passive_duration_ms"],
            "SWEEP_DELAY_MS": tuning["abilities"]["A05"]["second_delay_ms"],
            "LANDING_POLL_MS": tuning["movement"]["landing_poll_ms"],
            "LANDING_MAX_POLLS": tuning["movement"]["landing_max_polls"]}.items()) + "\n"
        + f"inline constexpr float JUMP_SPEED_XY = {tuning['movement']['speed_xy']}f;\n"
        + f"inline constexpr float BACKSTEP_SPEED_XY = {tuning['movement']['backstep_speed_xy']}f;\n"
        + f"inline constexpr float JUMP_SPEED_Z = {tuning['movement']['speed_z']}f;\n"
        + f"inline constexpr float BACKSTEP_DISTANCE = {tuning['abilities']['M03']['distance']}f;\n"
        + "}\n\n#endif\n"
    )
    bindings = [(abilities[c]["spell_id"], f"spell_blademaster_{'focus' if c == 'B01' else 'attack'}")
                for c in NAMES if c not in UTILITY_NAMES and c not in advanced_data.NAMES]
    bindings += utility_bindings(abilities)
    bindings += [(tuning["movement"]["impact_spell_id"], "spell_blademaster_attack")]
    bindings += advanced_data.bindings(abilities, tuning)
    bindings += mastery_data.bindings()
    bindings += deception_data.bindings()
    bindings += defense_data.bindings()
    bindings += [(abilities["A04"]["spell_id"], "spell_blademaster_cone"),
                 (abilities["A06"]["spell_id"], "spell_blademaster_line")]
    deletes = [f"DELETE FROM `spell_script_names` WHERE `spell_id` = {entry} AND `ScriptName` = '{name}';"
               for entry, name in bindings]
    rows = [f"({entry}, '{name}')" for entry, name in bindings]
    sql = (
        "-- Generated bindings for the opt-in Blademaster module, not a live updater.\n"
        "-- Requires matching core patch, combat DBC and module sources.\n"
        "START TRANSACTION;\n\n"
        + "\n".join(deletes) + "\nINSERT INTO `spell_script_names` (`spell_id`, `ScriptName`) VALUES\n"
        + ",\n".join(rows) + ";\n\nCOMMIT;\n"
    )
    group = abilities["B02"]["spell_id"]
    ap_sql = (
        "-- Join the existing Flat AP Buffs exclusive-highest category.\n"
        "-- Do not replace its shared rules or its other member spells.\n"
        f"DELETE FROM `spell_group` WHERE `id` = 1004 AND `spell_id` = {group};\n"
        f"INSERT INTO `spell_group` (`id`, `spell_id`) VALUES (1004, {group});\n"
    )
    return {**progression_data.sources(), **mastery_data.sources(), **deception_data.sources(), **defense_data.sources(), FEATURE / "module/src/BlademasterCombatData.h": header,
            FEATURE / "sql/002_combat_scripts.sql": sql,
            FEATURE / "sql/004_attack_power_group.sql": ap_sql,
            FEATURE / "sql/003_image_template.sql": advanced_data.template_sql(abilities, tuning)}


def float_bits(value: float) -> int:
    return struct.unpack("<I", struct.pack("<f", value))[0]


def append_combat(tables: dict[str, DBC], source: Path) -> dict:
    abilities, tuning = load_data()
    # Verify existing referenced records instead of editing global ranges/durations.
    refs = {name: DBC.read(next(p for p in source.iterdir() if p.name.lower() == name + ".dbc"))
            for name in ("spellduration", "spellradius", "spellrange")}
    if refs["spellduration"].by_id(31)[1:] != [tuning["exposure"]["duration_ms"], 0, 8000]:
        raise DBCError("Exposure duration reference differs from 8 seconds")
    if refs["spellduration"].by_id(deception_data.load()["nodes"]["T2_19"]["duration_id"])[1:] != [10000, 0, 10000]:
        raise DBCError("Prepared Strike duration reference differs from 10 seconds")
    for entry, radius in ((8, 5.0), (32, 12.0)):
        if refs["spellradius"].by_id(entry)[1:] != [float_bits(radius), 0, float_bits(radius)]:
            raise DBCError("Area radius reference differs")
    if refs["spellrange"].by_id(34)[1:6] != [0, 0, float_bits(25.0), float_bits(25.0), 0]:
        raise DBCError("Thrown blade range must be 0-25 yards with no ranged-slot requirement")
    if refs["spellrange"].by_id(4)[1:6] != [0, 0, float_bits(30.0), float_bits(30.0), 0]:
        raise DBCError("Taunt range must remain 0-30 yards")
    if refs["spellradius"].by_id(13)[1:] != [float_bits(10), 0, float_bits(10)]:
        raise DBCError("Mass challenge radius must remain 10 yards")
    if refs["spellradius"].by_id(10)[1:] != [float_bits(30), 0, float_bits(30)]:
        raise DBCError("Raid buff radius must remain 30 yards")
    if refs["spellduration"].by_id(21)[1] != 0xFFFFFFFF:
        raise DBCError("Clone appearance must not expire before its image")
    if refs["spellduration"].by_id(9)[1:] != [30000, 0, 30000]:
        raise DBCError("Rhythm must use the unchanged 30-second duration")
    spells = tables["spell"]
    donor = spells.by_id(1752)

    def base(entry, en, ru, description):
        row = [0] * 234
        row[0], row[28], row[41], row[46], row[49] = entry, 1, 3, 1, 1
        row[68], row[225] = 0xFFFFFFFF, 1  # no equipment requirement, physical school
        row[131:134] = donor[131:134]  # appearance only; no donor mechanics
        spells.localized(row, 136, en, ru)
        spells.localized(row, 170, description, description)
        return row

    for code, data in tuning["abilities"].items():
        entry = abilities[code]["spell_id"]
        if code in advanced_data.NAMES:
            description = ("Призывает 3 уязвимых образа на 15 сек. Отмена баффа убирает группу." if code == "A08"
                           else "Провоцирует на 3 сек. только уже сражающихся с вами или группой врагов в радиусе 10 м.")
        elif code in UTILITY_NAMES:
            description = describe_utility(code, data)
        elif code == "B01":
            description = f"Восстанавливает {data['restore_energy']} ед. энергии, не превышая максимум."
        else:
            description = f"Наносит {data['weapon_percent']}% нормализованного урона двуручным оружием."
            if code == "A02":
                description += " На 8 сек. оставляет собственное Раскрытие для Перекрёстного удара."
            elif code == "A03":
                description += f" Поглощает собственное Раскрытие, повышая урон на {tuning['exposure']['cross_strike_bonus_percent']}%."
            elif code == "A04":
                description += " До 5 врагов в секторе 90 градусов перед вами, в пределах 5 м."
            elif code == "A06":
                description += " До 5 врагов в узкой полосе перед вами, в пределах 12 м."
            elif code == "A07":
                description += " Дальность 25 м. Не требует боеприпасов или метательного оружия."
        row = base(entry, NAMES[code][0], abilities[code]["name_ru"], description)
        appearance = spells.by_id(APPEARANCE_DONORS[code])
        row[131:135] = appearance[131:135]  # visual/icon only, never donor effects or attributes
        if code == "A07":
            # Native missile timing is separate from SpellVisual; without speed
            # the weapon missile has no travel window on the client.
            if tuning["projectile"] != {"speed": 50.0, "appearance_spell_id": 57755}:
                raise DBCError("Unexpected reviewed thrown-weapon projectile contract")
            row[47] = float_bits(tuning["projectile"]["speed"])
        row[4], row[29] = 0x10, data["cooldown_ms"]  # ability, ordinary cooldown
        row[38], row[39], row[42], row[46] = data["level"], data["level"], data["energy"], data["range_id"]
        if code in advanced_data.NAMES:
            advanced_data.populate(row, code, data, refs)
            if code == "A08":
                row[68:71] = [2, WEAPON_MASK, 1 << 17]
                row[7] |= 0x400
        elif code in UTILITY_NAMES:
            populate_utility(row, code, data, refs, WEAPON_MASK, tuning["global_cooldown_ms"])
        elif code == "B01":
            row[71], row[74], row[80], row[86], row[110] = 30, 1, data["restore_energy"] - 1, 1, 3
        else:
            row[4] |= 0x40000  # do not sheath weapons
            row[7], row[19] = 0x400, 1  # require main hand, face explicit target
            row[68:71] = [2, WEAPON_MASK, 1 << 17]
            row[71:73], row[74:76] = [121, 31], [1, 1]
            row[80:82] = [0xFFFFFFFF, data["weapon_percent"] - 1]
            target = {"cone": 24, "line": 22, "enemy": 6, "circle": 22}[data["target"]]
            row[86:88] = [target, target]
            if data["target"] in ("line", "circle"):
                row[89:91] = [15, 15]
            if data["target"] != "enemy":
                row[19] = 0
            row[92:94] = [data.get("radius_id", 0)] * 2
            row[205:207], row[213] = [133, tuning["global_cooldown_ms"]], 2
            row[216:218] = [float_bits(1.0)] * 2
        if code == "A01":
            # Only replace our own freshly appended foundation record.
            matches = [i for i, record in enumerate(spells.records) if spells.words(record)[0] == entry]
            if len(matches) != 1:
                raise DBCError("Missing owned A01 foundation spell")
            spells.records[matches[0]] = spells.pack(row)
        else:
            spells.append(row)

    advanced_data.append_helpers(spells, base, abilities, tuning)
    leap = base(tuning["movement"]["impact_spell_id"], "Blade Leap: impact", "Прыжок клинка: удар",
                "Удар после подтверждённого приземления, без повторной оплаты энергии.")
    leap[4], leap[7], leap[19], leap[46] = 0x40010, 0x600, 1, 2
    leap[68:71] = [2, WEAPON_MASK, 1 << 17]
    leap[71:73], leap[74:76] = [121, 31], [1, 1]
    leap[80:82] = [0xFFFFFFFF, tuning["abilities"]["M01"]["impact_weapon_percent"] - 1]
    leap[86:88], leap[213] = [6, 6], 2
    leap[216:218] = [float_bits(1)] * 2
    spells.append(leap)
    implemented_talents = mastery_data.append(tables, base, WEAPON_MASK, tuning["global_cooldown_ms"], abilities)
    deception_data.append_helpers(tables["spell"], base)
    defense_data.append_helpers(tables["spell"], base, refs)
    progression_data.append(tables)

    exposure = base(tuning["exposure"]["spell_id"], "Exposure", "Раскрытие",
                    "Следующий Перекрёстный удар этого Мастера клинка наносит дополнительный урон.")
    exposure[133] = spells.by_id(7386)[133]
    exposure[4], exposure[7], exposure[40] = 0x04000000, 0x80, 31  # negative, separate per caster, 8 sec
    exposure[71], exposure[74], exposure[80], exposure[86], exposure[95] = 6, 1, 0xFFFFFFFF, 6, 4
    spells.localized(exposure, 187, "Open to the caster's Cross Strike.",
                     "Уязвимость к Перекрёстному удару применившего эффект Мастера клинка.")
    spells.append(exposure)
    spell_families.apply(tables, source, abilities, mastery_data.load()[0])

    lines = tables["skilllineability"]
    next_id = lines.next_id()
    for code in tuning["abilities"]:
        if code == "A01":
            continue
        # AcquireMethod=0: visible class skill, learned through the native class trainer,
        # never grant every high-level spell when the initial skill is created.
        row = [next_id, 59000, abilities[code]["spell_id"], 1, 512, 0, 0, 0, 0, 0, 0, 0, 0, 0]
        lines.append(row)
        next_id += 1
    hashes = {name: hashlib.sha256((FEATURE / name).read_bytes()).hexdigest()
              for name in ("class-catalog.json", "combat-tuning.json", "blade-mastery-tuning.json", "deception-tuning.json", "defense-tuning.json", "progression.json")}
    return {"status": "internal_sources_not_compiled_or_playtested", "implemented_codes": list(tuning["abilities"]),
            "exposure_spell_id": tuning["exposure"]["spell_id"], "design_sha256": hashes,
            "implemented_talents": implemented_talents,
            "helper_input_sha256": {name: hashlib.sha256(table.bytes()).hexdigest() for name, table in refs.items()}}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--write", action="store_true", help="Update generated own C++/SQL source files")
    args = parser.parse_args()
    for path, content in generated_sources().items():
        if args.write:
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(content, encoding="utf-8")
        elif not path.exists() or path.read_text(encoding="utf-8") != content:
            parser.exit(1, f"Stale generated file: {path}\n")
    print("Combat C++ constants and SQL bindings match the tuning registry")
