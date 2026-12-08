-- Observer reacts to incoming melee dodge/parry, including zero-damage outcomes.
DELETE FROM `spell_proc` WHERE `SpellId` = 903018;
INSERT INTO `spell_proc` (`SpellId`, `ProcFlags`, `SpellTypeMask`, `SpellPhaseMask`, `HitMask`, `AttributesMask`, `Chance`) VALUES
(903018, 40, 0, 2, 48, 2, 100);
DELETE FROM `spell_custom_attr` WHERE `spell_id` = 903019 AND `attributes` = 0;
INSERT IGNORE INTO `spell_custom_attr` (`spell_id`, `attributes`) VALUES (903019, 0);
UPDATE `spell_custom_attr` SET `attributes` = `attributes` | 16777216 WHERE `spell_id` = 903019;
DELETE FROM `spell_custom_attr` WHERE `spell_id` = 903020 AND `attributes` = 0;
INSERT IGNORE INTO `spell_custom_attr` (`spell_id`, `attributes`) VALUES (903020, 0);
UPDATE `spell_custom_attr` SET `attributes` = `attributes` | 16777216 WHERE `spell_id` = 903020;
DELETE FROM `spell_custom_attr` WHERE `spell_id` = 902190 AND `attributes` = 0;
INSERT IGNORE INTO `spell_custom_attr` (`spell_id`, `attributes`) VALUES (902190, 0);
UPDATE `spell_custom_attr` SET `attributes` = `attributes` | 16777216 WHERE `spell_id` = 902190;
