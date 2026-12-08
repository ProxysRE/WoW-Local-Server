"""Native class trainer; progression never grants talent nodes or private helpers."""
import json
from pathlib import Path
from dbc import DBCError

FEATURE = Path(__file__).resolve().parents[2] / 'features/blademaster'


def load():
    data = json.loads((FEATURE / 'progression.json').read_text(encoding="utf-8"))
    if (data['trainer_id'], data['creature_entry'], data['menu_id'], data['text_id']) != (910001,) * 4:
        raise DBCError('Reserved trainer identifiers changed')
    if data['mail_spell_id'] != 8737 or data['mail_level'] != 40:
        raise DBCError('Mail proficiency contract changed')
    if data['rank_policy'] != 'single_rank_scaling':
        raise DBCError('Combat scripts require canonical single-rank ability IDs')
    if not 1 <= data['cost_per_level_squared'] <= 100:
        raise DBCError('Invalid native training price scale')
    return data


def lessons():
    data = load()
    catalog = json.loads((FEATURE / 'class-catalog.json').read_text(encoding="utf-8"))
    tuning = json.loads((FEATURE / 'combat-tuning.json').read_text(encoding="utf-8"))
    result = []
    for ability in catalog['abilities']:
        level = tuning['abilities'][ability['code']]['level']
        result.append({'code': ability['code'], 'spell': ability['spell_id'], 'level': level,
                       'cost': 0 if level == 1 else level * level * data['cost_per_level_squared']})
    result.append({'code': 'MAIL', 'spell': data['mail_spell_id'], 'level': data['mail_level'], 'cost': 22000})
    if len(result) != 28 or len({r['spell'] for r in result}) != 28:
        raise DBCError('Trainer must contain exactly 27 common abilities and mail')
    return sorted(result, key=lambda row: (row['level'], row['spell']))


def append(tables):
    data = load()
    spells = tables['spell']
    mail = spells.by_id(data['mail_spell_id'])
    if mail[71:74] != [60, 0, 0] or mail[68:71] != [4, 8, 0]:  # native armor proficiency
        raise DBCError('Mail proficiency donor differs from the supported client')
    lines = tables['skilllineability']
    lines.append([lines.next_id(), 413, data['mail_spell_id'], 1, 512, 0, 0, 0, 0, 0, 0, 0, 0, 0])


def sources():
    data = load()
    entry, trainer, menu, text = (data[key] for key in ('creature_entry', 'trainer_id', 'menu_id', 'text_id'))
    name = 'Наставник Мастеров клинка'
    greeting = 'Мастерство клинка начинается с тренировки.'
    allowed = ', '.join(str(row['spell']) for row in lessons())
    # Detect foreign collisions before creating any rows. No shared trainer, menu,
    # NPC text or proficiency records are overwritten by this opt-in script.
    sql = f'''-- Generated native training for the opt-in Blademaster test world.
-- No spawn is installed: add the trainer with .npc add {entry} after full installation.
SET `character_set_client` = 'utf8mb4';
SET `character_set_connection` = 'utf8mb4';
SET `character_set_results` = 'utf8mb4';
START TRANSACTION;
SET @BM_TRAINING_OK = NOT EXISTS (SELECT 1 FROM `creature_template` WHERE `entry` = {entry} AND `name` <> '{name}');
SET @BM_TRAINING_OK = @BM_TRAINING_OK AND NOT EXISTS (SELECT 1 FROM `trainer` WHERE `Id` = {trainer} AND (`Type` <> 0 OR `Requirement` <> 10 OR `Greeting` IS NULL OR `Greeting` <> '{greeting}'));
SET @BM_TRAINING_OK = @BM_TRAINING_OK AND NOT EXISTS (SELECT 1 FROM `npc_text` WHERE `ID` = {text} AND (`text0_0` IS NULL OR `text0_0` <> '{greeting}'));
SET @BM_TRAINING_OK = @BM_TRAINING_OK AND NOT EXISTS (SELECT 1 FROM `gossip_menu` WHERE `MenuID` = {menu} AND `TextID` <> {text});
SET @BM_TRAINING_OK = @BM_TRAINING_OK AND NOT EXISTS (SELECT 1 FROM `creature_default_trainer` WHERE `CreatureId` = {entry} AND `TrainerId` <> {trainer});
SET @BM_TRAINING_OK = @BM_TRAINING_OK AND NOT EXISTS (SELECT 1 FROM `gossip_menu_option` WHERE `MenuID` = {menu} AND (`OptionID` NOT IN (0, 1, 2) OR `OptionText` IS NULL OR `OptionText` NOT IN ('Хочу продолжить обучение.', 'Хочу сбросить таланты.', 'Купить вторую специализацию.')));

SET @BM_TRAINING_OK = @BM_TRAINING_OK AND NOT EXISTS (SELECT 1 FROM `trainer_spell` WHERE `TrainerId` = {trainer} AND `SpellId` NOT IN ({allowed}));
SET @BM_TRAINING_OK = @BM_TRAINING_OK AND NOT EXISTS (SELECT 1 FROM `creature_template_model` WHERE `CreatureID` = {entry} AND (`Idx` <> 0 OR `CreatureDisplayID` <> 3280));

-- Template INSERT intentionally preserves referenced templates; no DELETE here.
INSERT IGNORE INTO `creature_template` (`entry`, `name`, `subname`, `gossip_menu_id`, `minlevel`, `maxlevel`, `faction`, `npcflag`, `unit_class`, `type`, `flags_extra`)
SELECT {entry}, '{name}', 'Мастер клинка', {menu}, 80, 80, 35, 49, 1, 7, 0 WHERE @BM_TRAINING_OK = 1;
DELETE FROM `creature_template_model` WHERE `CreatureID` = {entry} AND @BM_TRAINING_OK = 1;
INSERT INTO `creature_template_model` (`CreatureID`, `Idx`, `CreatureDisplayID`, `DisplayScale`, `Probability`)
SELECT {entry}, 0, 3280, 1, 1 WHERE @BM_TRAINING_OK = 1;
DELETE FROM `trainer` WHERE `Id` = {trainer} AND @BM_TRAINING_OK = 1;
INSERT INTO `trainer` (`Id`, `Type`, `Requirement`, `Greeting`)
SELECT {trainer}, 0, 10, '{greeting}' WHERE @BM_TRAINING_OK = 1;
DELETE FROM `creature_default_trainer` WHERE `CreatureId` = {entry} AND @BM_TRAINING_OK = 1;
INSERT INTO `creature_default_trainer` (`CreatureId`, `TrainerId`)
SELECT {entry}, {trainer} WHERE @BM_TRAINING_OK = 1;
DELETE FROM `npc_text` WHERE `ID` = {text} AND @BM_TRAINING_OK = 1;
INSERT INTO `npc_text` (`ID`, `text0_0`, `text0_1`, `Probability0`)
SELECT {text}, '{greeting}', '{greeting}', 1 WHERE @BM_TRAINING_OK = 1;
DELETE FROM `gossip_menu` WHERE `MenuID` = {menu} AND @BM_TRAINING_OK = 1;
INSERT INTO `gossip_menu` (`MenuID`, `TextID`)
SELECT {menu}, {text} WHERE @BM_TRAINING_OK = 1;
DELETE FROM `gossip_menu_option` WHERE `MenuID` = {menu} AND `OptionID` IN (0, 1, 2) AND @BM_TRAINING_OK = 1;
INSERT INTO `gossip_menu_option` (`MenuID`, `OptionID`, `OptionIcon`, `OptionText`, `OptionType`, `OptionNpcFlag`, `ActionMenuID`, `BoxMoney`, `BoxText`)
SELECT {menu}, 0, 3, 'Хочу продолжить обучение.', 5, 16, 0, 0, '' WHERE @BM_TRAINING_OK = 1
UNION ALL SELECT {menu}, 1, 0, 'Хочу сбросить таланты.', 16, 16, 0, 0, '' WHERE @BM_TRAINING_OK = 1
UNION ALL SELECT {menu}, 2, 0, 'Купить вторую специализацию.', 18, 16, {menu}, 10000000, 'Обучиться второй специализации за 1000 золотых?' WHERE @BM_TRAINING_OK = 1;
DELETE FROM `trainer_spell` WHERE `TrainerId` = {trainer} AND @BM_TRAINING_OK = 1;
INSERT INTO `trainer_spell` (`TrainerId`, `SpellId`, `MoneyCost`, `ReqLevel`)
'''
    sql += '\nUNION ALL '.join(f"SELECT {trainer}, {row['spell']}, {row['cost']}, {row['level']} WHERE @BM_TRAINING_OK = 1" for row in lessons()) + ';\n\n'
    sql += "SELECT @BM_TRAINING_OK AS `BlademasterTrainingInstalled`;\nCOMMIT;\n"
    return {FEATURE / 'sql/008_training.sql': sql}
