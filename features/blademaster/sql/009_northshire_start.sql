-- Cloth proficiency and the human Blademaster introduction in Northshire.
-- Native core learns new default skills on login, including existing characters.
SET NAMES utf8mb4;
START TRANSACTION;
SET @BM_START_OK = EXISTS (SELECT 1 FROM `creature_template` WHERE `entry` = 910001 AND `name` = 'Наставник Мастеров клинка');
SET @BM_START_OK = @BM_START_OK AND EXISTS (SELECT 1 FROM `trainer` WHERE `Id` = 910001 AND `Type` = 0 AND `Requirement` = 10);
SET @BM_START_OK = @BM_START_OK AND EXISTS (SELECT 1 FROM `creature_template` WHERE `entry` = 197);
SET @BM_START_OK = @BM_START_OK AND EXISTS (SELECT 1 FROM `quest_template` WHERE `ID` = 3100);
SET @BM_START_OK = @BM_START_OK AND EXISTS (SELECT 1 FROM `quest_template_addon` WHERE `ID` = 3100);
SET @BM_START_OK = @BM_START_OK AND EXISTS (SELECT 1 FROM `creature` WHERE `id1` = 911 AND `map` = 0);
SET @BM_START_OK = @BM_START_OK AND NOT EXISTS (SELECT 1 FROM `quest_template` WHERE `ID` = 910100 AND (`LogTitle` IS NULL OR `LogTitle` <> 'The Way of the Blade'));
SET @BM_START_OK = @BM_START_OK AND NOT EXISTS (SELECT 1 FROM `quest_template_addon` WHERE `ID` = 910100 AND `AllowableClasses` <> 512);
SET @BM_START_OK = @BM_START_OK AND NOT EXISTS (SELECT 1 FROM `quest_template_locale` WHERE `ID` = 910100 AND (`locale` <> 'ruRU' OR `Title` IS NULL OR `Title` <> 'Путь клинка'));
SET @BM_START_OK = @BM_START_OK AND NOT EXISTS (SELECT 1 FROM `creature_queststarter` WHERE `quest` = 910100 AND `id` <> 197);
SET @BM_START_OK = @BM_START_OK AND NOT EXISTS (SELECT 1 FROM `creature_questender` WHERE `quest` = 910100 AND `id` <> 910001);
-- Fail before persistent writes if identifiers/anchors do not match. The temporary
-- primary-key guard works on MySQL 8.0 without a stored routine or changed sql_mode.
DROP TEMPORARY TABLE IF EXISTS `bm_startup_requires_owned_trainer_and_northshire`;
CREATE TEMPORARY TABLE `bm_startup_requires_owned_trainer_and_northshire` (`ok` INT PRIMARY KEY);
INSERT INTO `bm_startup_requires_owned_trainer_and_northshire` VALUES (1);
INSERT INTO `bm_startup_requires_owned_trainer_and_northshire` SELECT 1 WHERE NOT @BM_START_OK;

INSERT IGNORE INTO `playercreateinfo_skills` (`raceMask`, `classMask`, `skill`, `rank`, `comment`)
VALUES (1, 512, 415, 0, 'Blademaster - Cloth'),
(1, 512, 162, 0, 'Blademaster - Unarmed'),
(1, 512, 98, 0, 'Blademaster - Common language');
INSERT IGNORE INTO `playercreateinfo_spell_custom` (`racemask`, `classmask`, `Spell`, `Note`)
VALUES (1, 512, 9078, 'Blademaster - Cloth'),
(1, 512, 203, 'Blademaster - Unarmed'),
(1, 512, 668, 'Blademaster - Common language');
UPDATE `creature_template` SET `npcflag` = `npcflag` | 2 WHERE `entry` = 910001;

-- Allocate a free spawn GUID; keep manually placed trainers and every other NPC.
-- The Northshire warrior trainer provides the installed world's position/height.
INSERT INTO `creature` (`id1`, `map`, `zoneId`, `areaId`, `spawnMask`, `phaseMask`,
    `position_x`, `position_y`, `position_z`, `orientation`, `spawntimesecs`,
    `wander_distance`, `MovementType`, `Comment`)
SELECT 910001, anchor.`map`, 12, 9, anchor.`spawnMask`, anchor.`phaseMask`,
    anchor.`position_x` + 1.5 * COS(anchor.`orientation` + PI()/2),
    anchor.`position_y` + 1.5 * SIN(anchor.`orientation` + PI()/2),
    anchor.`position_z`, anchor.`orientation`, 120, 0, 0, 'Blademaster: Northshire trainer'
FROM `creature` anchor
WHERE anchor.`id1` = 911 AND anchor.`map` = 0
AND NOT EXISTS (SELECT 1 FROM `creature` WHERE `id1` = 910001 AND `map` = 0 AND `Comment` = 'Blademaster: Northshire trainer')
ORDER BY anchor.`guid` LIMIT 1;

DELETE FROM `quest_template` WHERE `ID` = 910100;
INSERT INTO `quest_template` (`ID`, `QuestType`, `QuestLevel`, `MinLevel`, `QuestSortID`,
    `QuestInfoID`, `RewardXPDifficulty`, `AllowableRaces`, `LogTitle`, `LogDescription`,
    `QuestDescription`, `QuestCompletionLog`)
SELECT 910100, `QuestType`, `QuestLevel`, `MinLevel`, 12, `QuestInfoID`,
    `RewardXPDifficulty`, 1, 'The Way of the Blade',
    'Speak with the Blademaster trainer beside Llane Beshere in Northshire.',
    'A sharp blade is only a beginning, $N. Our Blademaster trainer is waiting beside Llane Beshere, the warrior trainer. Speak with him and begin your training.',
    'Speak with the Blademaster trainer in Northshire.'
FROM `quest_template` WHERE `ID` = 3100;
DELETE FROM `quest_template_addon` WHERE `ID` = 910100;
INSERT INTO `quest_template_addon` (`ID`, `AllowableClasses`, `PrevQuestID`, `SpecialFlags`)
SELECT 910100, 512, `PrevQuestID`, 0 FROM `quest_template_addon` WHERE `ID` = 3100;
DELETE FROM `quest_template_locale` WHERE `ID` = 910100;
INSERT INTO `quest_template_locale` (`ID`, `locale`, `Title`, `Details`, `Objectives`, `CompletedText`)
VALUES (910100, 'ruRU', 'Путь клинка',
'Острого клинка мало, $N. Нужно научиться владеть им.$B$BРядом с Лланом Бишером, наставником воинов, тебя ждёт наставник Мастеров клинка. Поговори с ним: он поможет тебе сделать первые шаги и будет обучать новым приёмам по мере твоего роста.',
'Поговорите с наставником Мастеров клинка рядом с Лланом Бишером в Североземье.',
'Поговорите с наставником Мастеров клинка в Североземье.');
DELETE FROM `quest_offer_reward` WHERE `ID` = 910100;
INSERT INTO `quest_offer_reward` (`ID`, `RewardText`)
VALUES (910100, 'Значит, Макбрайд направил тебя ко мне? Хорошо. Начнём с основ: стой уверенно, следи за противником и не трать силы на лишние движения.$B$BОбращайся ко мне за новыми приёмами, когда станешь опытнее.');
DELETE FROM `creature_queststarter` WHERE `quest` = 910100;
INSERT INTO `creature_queststarter` (`id`, `quest`) VALUES (197, 910100);
DELETE FROM `creature_questender` WHERE `quest` = 910100;
INSERT INTO `creature_questender` (`id`, `quest`) VALUES (910001, 910100);

DROP TEMPORARY TABLE `bm_startup_requires_owned_trainer_and_northshire`;
COMMIT;
