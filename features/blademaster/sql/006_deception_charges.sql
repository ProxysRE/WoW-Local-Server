-- Temporary threshold charges must not survive relogging. Preserve other custom flags.
DELETE FROM `spell_custom_attr` WHERE `spell_id` = 903012 AND `attributes` = 0;
INSERT IGNORE INTO `spell_custom_attr` (`spell_id`, `attributes`) VALUES (903012, 0);
UPDATE `spell_custom_attr` SET `attributes` = `attributes` | 16777216 WHERE `spell_id` = 903012;
-- Temporary threshold charges must not survive relogging. Preserve other custom flags.
DELETE FROM `spell_custom_attr` WHERE `spell_id` = 901190 AND `attributes` = 0;
INSERT IGNORE INTO `spell_custom_attr` (`spell_id`, `attributes`) VALUES (901190, 0);
UPDATE `spell_custom_attr` SET `attributes` = `attributes` | 16777216 WHERE `spell_id` = 901190;
-- Temporary threshold charges must not survive relogging. Preserve other custom flags.
DELETE FROM `spell_custom_attr` WHERE `spell_id` = 903015 AND `attributes` = 0;
INSERT IGNORE INTO `spell_custom_attr` (`spell_id`, `attributes`) VALUES (903015, 0);
UPDATE `spell_custom_attr` SET `attributes` = `attributes` | 16777216 WHERE `spell_id` = 903015;
