"""Data for the two-part sweep, engaged-only challenge and base mirror images."""
from dbc import DBCError

NAMES = {"A08": ("Mirror Images", "SPELL_MIRROR_IMAGES"),
         "C05": ("Challenge to Battle", "SPELL_CHALLENGE_TO_BATTLE")}
APPEARANCES = {"A05": 1680, "A08": 55342, "C05": 1161}


def bindings(abilities, tuning):
    return [(abilities["A05"]["spell_id"], "spell_blademaster_sweep"),
            (abilities["C05"]["spell_id"], "spell_blademaster_challenge"),
            (abilities["A08"]["spell_id"], "spell_blademaster_image_cast"),
            (abilities["A08"]["spell_id"], "aura_blademaster_active_images"),
            (tuning["images"]["passive_aura_id"], "aura_blademaster_passive_images")]


def populate(row, code, data, refs):
    if refs["spellduration"].by_id(data["duration_id"])[1:] != [data["duration_ms"], 0, data["duration_ms"]]:
        raise DBCError("Changed advanced duration " + code)
    row[40], row[74] = data["duration_id"], 1
    row[80] = 0xFFFFFFFF
    if code == "C05":
        row[4] |= 0x04000000
        row[71:73], row[74:76] = [114, 6], [1, 1]
        row[80:82] = [0xFFFFFFFF, 0xFFFFFFFF]
        row[86:88], row[89:91], row[92:94] = [22, 22], [15, 15], [data["radius_id"]] * 2
        row[96] = 11
    elif code == "A08":
        row[71], row[86], row[95], row[98] = 6, 1, 226, 200
        row[49] = 5
    else:
        raise DBCError("Unimplemented advanced spell " + code)


def append_helpers(spells, base, abilities, tuning):
    images = tuning["images"]
    sweep = spells.by_id(abilities["A05"]["spell_id"])
    sweep[0] = images["sweep_followup_spell_id"]
    sweep[29], sweep[42], sweep[205], sweep[206] = 0, 0, 0, 0
    # Follow-ups have only the explicit original target, never a new area search.
    sweep[86:88], sweep[89:91], sweep[92:94] = [6, 6], [0, 0], [0, 0]
    sweep[46] = 2
    # Keep normal defender/gear procs; class-only resource/stack handlers share
    # the parent CastBudget across both strikes instead of suppressing all procs.
    sweep[7] |= 0x200  # NOT_A_PROC permits native events for a triggered follow-up
    spells.localized(sweep, 136, "Circular Sequence: second hit", "Круговая связка: второй удар")
    spells.append(sweep)
    row = base(images["passive_aura_id"], "Passive Images", "Пассивные образы",
               "Активные пассивные копии. Отмена убирает только эту группу, не отключая талант.")
    row[40], row[49], row[71], row[74], row[80], row[86], row[95], row[98] = 8, 5, 6, 1, 0xFFFFFFFF, 1, 226, 200
    spells.append(row)
    clone = base(images["clone_spell_id"], "Blademaster Appearance", "Облик Мастера клинка", "")
    clone[4], clone[40], clone[71], clone[74], clone[80], clone[86], clone[95] = 0x80, 21, 6, 1, 0xFFFFFFFF, 21, 247
    clone[131:135] = [0] * 4
    spells.append(clone)


def template_sql(abilities, tuning):
    entry = tuning["images"]["creature_entry"]
    return (
        "-- Dedicated, ordinary attackable image; no trigger or avoidance flags.\n"
        "-- Opt-in test database only. A foreign collision is preserved and refused by the summon code.\n"
        "-- Template INSERT intentionally has no DELETE: templates may be referenced by other data.\n"
        "START TRANSACTION;\n\n"
        "INSERT IGNORE INTO `creature_template` (`entry`, `name`, `minlevel`, `maxlevel`, `faction`,\n"
        "    `BaseAttackTime`, `RangeAttackTime`, `unit_class`, `type`, `ExperienceModifier`, `flags_extra`, `ScriptName`) VALUES\n"
        f"({entry}, 'Отражение Мастера клинка', 1, 1, 35, 2000, 2000, 1, 7, 0, 0, 'npc_blademaster_image');\n"
        f"SET @BM_IMAGE_OWNED = (SELECT `entry` FROM `creature_template` WHERE `entry` = {entry} AND `ScriptName` = 'npc_blademaster_image');\n"
        f"DELETE FROM `creature_template_model` WHERE `CreatureID` = {entry} AND @BM_IMAGE_OWNED = {entry};\n"
        "INSERT INTO `creature_template_model` (`CreatureID`, `Idx`, `CreatureDisplayID`, `DisplayScale`, `Probability`)\n"
        f"SELECT {entry}, 0, 49, 1, 1 FROM `creature_template`\n"
        f"WHERE `entry` = {entry} AND `ScriptName` = 'npc_blademaster_image';\n\n"
        "-- A group aura must never resurrect its images from a saved character aura.\n"
        f"DELETE FROM `spell_custom_attr` WHERE `spell_id` = {abilities['A08']['spell_id']} AND `attributes` = 16777216;\n"
        f"DELETE FROM `spell_custom_attr` WHERE `spell_id` = {tuning['images']['passive_aura_id']} AND `attributes` = 16777216;\n"
        "INSERT IGNORE INTO `spell_custom_attr` (`spell_id`, `attributes`) VALUES\n"
        f"({abilities['A08']['spell_id']}, 0),\n({tuning['images']['passive_aura_id']}, 0);\n"
        "UPDATE `spell_custom_attr` SET `attributes` = `attributes` | 16777216\n"
        f"WHERE `spell_id` IN ({abilities['A08']['spell_id']}, {tuning['images']['passive_aura_id']});\n\nCOMMIT;\n"
    )
