-- Dedicated, ordinary attackable image; no trigger or avoidance flags.
-- Opt-in test database only. A foreign collision is preserved and refused by the summon code.
-- Template INSERT intentionally has no DELETE: templates may be referenced by other data.
START TRANSACTION;

INSERT IGNORE INTO `creature_template` (`entry`, `name`, `minlevel`, `maxlevel`, `faction`,
    `BaseAttackTime`, `RangeAttackTime`, `unit_class`, `type`, `ExperienceModifier`, `flags_extra`, `ScriptName`) VALUES
(910000, 'Отражение Мастера клинка', 1, 1, 35, 2000, 2000, 1, 7, 0, 0, 'npc_blademaster_image');
SET @BM_IMAGE_OWNED = (SELECT `entry` FROM `creature_template` WHERE `entry` = 910000 AND `ScriptName` = 'npc_blademaster_image');
DELETE FROM `creature_template_model` WHERE `CreatureID` = 910000 AND @BM_IMAGE_OWNED = 910000;
INSERT INTO `creature_template_model` (`CreatureID`, `Idx`, `CreatureDisplayID`, `DisplayScale`, `Probability`)
SELECT 910000, 0, 49, 1, 1 FROM `creature_template`
WHERE `entry` = 910000 AND `ScriptName` = 'npc_blademaster_image';

-- A group aura must never resurrect its images from a saved character aura.
DELETE FROM `spell_custom_attr` WHERE `spell_id` = 900007 AND `attributes` = 16777216;
DELETE FROM `spell_custom_attr` WHERE `spell_id` = 903002 AND `attributes` = 16777216;
INSERT IGNORE INTO `spell_custom_attr` (`spell_id`, `attributes`) VALUES
(900007, 0),
(903002, 0);
UPDATE `spell_custom_attr` SET `attributes` = `attributes` | 16777216
WHERE `spell_id` IN (900007, 903002);

COMMIT;
