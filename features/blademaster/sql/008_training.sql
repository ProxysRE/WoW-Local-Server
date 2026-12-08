-- Generated native training for the opt-in Blademaster test world.
-- No spawn is installed: add the trainer with .npc add 910001 after full installation.
SET `character_set_client` = 'utf8mb4';
SET `character_set_connection` = 'utf8mb4';
SET `character_set_results` = 'utf8mb4';
START TRANSACTION;
SET @BM_TRAINING_OK = NOT EXISTS (SELECT 1 FROM `creature_template` WHERE `entry` = 910001 AND `name` <> 'Наставник Мастеров клинка');
SET @BM_TRAINING_OK = @BM_TRAINING_OK AND NOT EXISTS (SELECT 1 FROM `trainer` WHERE `Id` = 910001 AND (`Type` <> 0 OR `Requirement` <> 10 OR `Greeting` IS NULL OR `Greeting` <> 'Мастерство клинка начинается с тренировки.'));
SET @BM_TRAINING_OK = @BM_TRAINING_OK AND NOT EXISTS (SELECT 1 FROM `npc_text` WHERE `ID` = 910001 AND (`text0_0` IS NULL OR `text0_0` <> 'Мастерство клинка начинается с тренировки.'));
SET @BM_TRAINING_OK = @BM_TRAINING_OK AND NOT EXISTS (SELECT 1 FROM `gossip_menu` WHERE `MenuID` = 910001 AND `TextID` <> 910001);
SET @BM_TRAINING_OK = @BM_TRAINING_OK AND NOT EXISTS (SELECT 1 FROM `creature_default_trainer` WHERE `CreatureId` = 910001 AND `TrainerId` <> 910001);
SET @BM_TRAINING_OK = @BM_TRAINING_OK AND NOT EXISTS (SELECT 1 FROM `gossip_menu_option` WHERE `MenuID` = 910001 AND (`OptionID` NOT IN (0, 1, 2) OR `OptionText` IS NULL OR `OptionText` NOT IN ('Хочу продолжить обучение.', 'Хочу сбросить таланты.', 'Купить вторую специализацию.')));

SET @BM_TRAINING_OK = @BM_TRAINING_OK AND NOT EXISTS (SELECT 1 FROM `trainer_spell` WHERE `TrainerId` = 910001 AND `SpellId` NOT IN (900000, 900001, 900023, 900006, 900022, 900002, 900009, 900011, 900019, 900003, 900020, 900014, 900008, 900015, 900025, 900004, 900024, 900010, 900005, 900026, 900016, 900013, 900021, 900007, 900017, 900012, 900018, 8737));
SET @BM_TRAINING_OK = @BM_TRAINING_OK AND NOT EXISTS (SELECT 1 FROM `creature_template_model` WHERE `CreatureID` = 910001 AND (`Idx` <> 0 OR `CreatureDisplayID` <> 3280));

-- Template INSERT intentionally preserves referenced templates; no DELETE here.
INSERT IGNORE INTO `creature_template` (`entry`, `name`, `subname`, `gossip_menu_id`, `minlevel`, `maxlevel`, `faction`, `npcflag`, `unit_class`, `type`, `flags_extra`)
SELECT 910001, 'Наставник Мастеров клинка', 'Мастер клинка', 910001, 80, 80, 35, 49, 1, 7, 0 WHERE @BM_TRAINING_OK = 1;
DELETE FROM `creature_template_model` WHERE `CreatureID` = 910001 AND @BM_TRAINING_OK = 1;
INSERT INTO `creature_template_model` (`CreatureID`, `Idx`, `CreatureDisplayID`, `DisplayScale`, `Probability`)
SELECT 910001, 0, 3280, 1, 1 WHERE @BM_TRAINING_OK = 1;
DELETE FROM `trainer` WHERE `Id` = 910001 AND @BM_TRAINING_OK = 1;
INSERT INTO `trainer` (`Id`, `Type`, `Requirement`, `Greeting`)
SELECT 910001, 0, 10, 'Мастерство клинка начинается с тренировки.' WHERE @BM_TRAINING_OK = 1;
DELETE FROM `creature_default_trainer` WHERE `CreatureId` = 910001 AND @BM_TRAINING_OK = 1;
INSERT INTO `creature_default_trainer` (`CreatureId`, `TrainerId`)
SELECT 910001, 910001 WHERE @BM_TRAINING_OK = 1;
DELETE FROM `npc_text` WHERE `ID` = 910001 AND @BM_TRAINING_OK = 1;
INSERT INTO `npc_text` (`ID`, `text0_0`, `text0_1`, `Probability0`)
SELECT 910001, 'Мастерство клинка начинается с тренировки.', 'Мастерство клинка начинается с тренировки.', 1 WHERE @BM_TRAINING_OK = 1;
DELETE FROM `gossip_menu` WHERE `MenuID` = 910001 AND @BM_TRAINING_OK = 1;
INSERT INTO `gossip_menu` (`MenuID`, `TextID`)
SELECT 910001, 910001 WHERE @BM_TRAINING_OK = 1;
DELETE FROM `gossip_menu_option` WHERE `MenuID` = 910001 AND `OptionID` IN (0, 1, 2) AND @BM_TRAINING_OK = 1;
INSERT INTO `gossip_menu_option` (`MenuID`, `OptionID`, `OptionIcon`, `OptionText`, `OptionType`, `OptionNpcFlag`, `ActionMenuID`, `BoxMoney`, `BoxText`)
SELECT 910001, 0, 3, 'Хочу продолжить обучение.', 5, 16, 0, 0, '' WHERE @BM_TRAINING_OK = 1
UNION ALL SELECT 910001, 1, 0, 'Хочу сбросить таланты.', 16, 16, 0, 0, '' WHERE @BM_TRAINING_OK = 1
UNION ALL SELECT 910001, 2, 0, 'Купить вторую специализацию.', 18, 16, 910001, 10000000, 'Обучиться второй специализации за 1000 золотых?' WHERE @BM_TRAINING_OK = 1;
DELETE FROM `trainer_spell` WHERE `TrainerId` = 910001 AND @BM_TRAINING_OK = 1;
INSERT INTO `trainer_spell` (`TrainerId`, `SpellId`, `MoneyCost`, `ReqLevel`)
SELECT 910001, 900000, 0, 1 WHERE @BM_TRAINING_OK = 1
UNION ALL SELECT 910001, 900001, 160, 4 WHERE @BM_TRAINING_OK = 1
UNION ALL SELECT 910001, 900023, 160, 4 WHERE @BM_TRAINING_OK = 1
UNION ALL SELECT 910001, 900006, 360, 6 WHERE @BM_TRAINING_OK = 1
UNION ALL SELECT 910001, 900022, 360, 6 WHERE @BM_TRAINING_OK = 1
UNION ALL SELECT 910001, 900002, 640, 8 WHERE @BM_TRAINING_OK = 1
UNION ALL SELECT 910001, 900009, 640, 8 WHERE @BM_TRAINING_OK = 1
UNION ALL SELECT 910001, 900011, 1000, 10 WHERE @BM_TRAINING_OK = 1
UNION ALL SELECT 910001, 900019, 1000, 10 WHERE @BM_TRAINING_OK = 1
UNION ALL SELECT 910001, 900003, 1440, 12 WHERE @BM_TRAINING_OK = 1
UNION ALL SELECT 910001, 900020, 1440, 12 WHERE @BM_TRAINING_OK = 1
UNION ALL SELECT 910001, 900014, 1960, 14 WHERE @BM_TRAINING_OK = 1
UNION ALL SELECT 910001, 900008, 2560, 16 WHERE @BM_TRAINING_OK = 1
UNION ALL SELECT 910001, 900015, 3240, 18 WHERE @BM_TRAINING_OK = 1
UNION ALL SELECT 910001, 900025, 3240, 18 WHERE @BM_TRAINING_OK = 1
UNION ALL SELECT 910001, 900004, 4000, 20 WHERE @BM_TRAINING_OK = 1
UNION ALL SELECT 910001, 900024, 4000, 20 WHERE @BM_TRAINING_OK = 1
UNION ALL SELECT 910001, 900010, 4840, 22 WHERE @BM_TRAINING_OK = 1
UNION ALL SELECT 910001, 900005, 5760, 24 WHERE @BM_TRAINING_OK = 1
UNION ALL SELECT 910001, 900026, 5760, 24 WHERE @BM_TRAINING_OK = 1
UNION ALL SELECT 910001, 900016, 6760, 26 WHERE @BM_TRAINING_OK = 1
UNION ALL SELECT 910001, 900013, 7840, 28 WHERE @BM_TRAINING_OK = 1
UNION ALL SELECT 910001, 900021, 7840, 28 WHERE @BM_TRAINING_OK = 1
UNION ALL SELECT 910001, 900007, 9000, 30 WHERE @BM_TRAINING_OK = 1
UNION ALL SELECT 910001, 900017, 9000, 30 WHERE @BM_TRAINING_OK = 1
UNION ALL SELECT 910001, 900012, 10240, 32 WHERE @BM_TRAINING_OK = 1
UNION ALL SELECT 910001, 900018, 11560, 34 WHERE @BM_TRAINING_OK = 1
UNION ALL SELECT 910001, 8737, 22000, 40 WHERE @BM_TRAINING_OK = 1;

SELECT @BM_TRAINING_OK AS `BlademasterTrainingInstalled`;
COMMIT;
