-- Only the class observer handles crits, not one proc per talent rank.
DELETE FROM `spell_proc` WHERE `SpellId` = 903005;
INSERT INTO `spell_proc` (`SpellId`, `ProcFlags`, `SpellTypeMask`, `SpellPhaseMask`, `HitMask`, `AttributesMask`, `Chance`) VALUES
(903005, 20, 1, 2, 2, 2, 100);
-- Remove only an empty owned row; preserve any existing nonzero custom flags.
DELETE FROM `spell_custom_attr` WHERE `spell_id` = 903006 AND `attributes` = 0;
INSERT IGNORE INTO `spell_custom_attr` (`spell_id`, `attributes`) VALUES (903006, 0);
UPDATE `spell_custom_attr` SET `attributes` = `attributes` | 16777216 WHERE `spell_id` = 903006;
-- Remove only an empty owned row; preserve any existing nonzero custom flags.
DELETE FROM `spell_custom_attr` WHERE `spell_id` = 900190 AND `attributes` = 0;
INSERT IGNORE INTO `spell_custom_attr` (`spell_id`, `attributes`) VALUES (900190, 0);
UPDATE `spell_custom_attr` SET `attributes` = `attributes` | 16777216 WHERE `spell_id` = 900190;
-- Remove only an empty owned row; preserve any existing nonzero custom flags.
DELETE FROM `spell_custom_attr` WHERE `spell_id` = 903008 AND `attributes` = 0;
INSERT IGNORE INTO `spell_custom_attr` (`spell_id`, `attributes`) VALUES (903008, 0);
UPDATE `spell_custom_attr` SET `attributes` = `attributes` | 16777216 WHERE `spell_id` = 903008;
-- Remove only an empty owned row; preserve any existing nonzero custom flags.
DELETE FROM `spell_custom_attr` WHERE `spell_id` = 903009 AND `attributes` = 0;
INSERT IGNORE INTO `spell_custom_attr` (`spell_id`, `attributes`) VALUES (903009, 0);
UPDATE `spell_custom_attr` SET `attributes` = `attributes` | 16777216 WHERE `spell_id` = 903009;
