-- Generated bindings for the opt-in Blademaster module, not a live updater.
-- Requires matching core patch, combat DBC and module sources.
START TRANSACTION;

DELETE FROM `spell_script_names` WHERE `spell_id` = 900000 AND `ScriptName` = 'spell_blademaster_attack';
DELETE FROM `spell_script_names` WHERE `spell_id` = 900001 AND `ScriptName` = 'spell_blademaster_attack';
DELETE FROM `spell_script_names` WHERE `spell_id` = 900002 AND `ScriptName` = 'spell_blademaster_attack';
DELETE FROM `spell_script_names` WHERE `spell_id` = 900003 AND `ScriptName` = 'spell_blademaster_attack';
DELETE FROM `spell_script_names` WHERE `spell_id` = 900005 AND `ScriptName` = 'spell_blademaster_attack';
DELETE FROM `spell_script_names` WHERE `spell_id` = 900006 AND `ScriptName` = 'spell_blademaster_attack';
DELETE FROM `spell_script_names` WHERE `spell_id` = 900019 AND `ScriptName` = 'spell_blademaster_focus';
DELETE FROM `spell_script_names` WHERE `spell_id` = 900003 AND `ScriptName` = 'spell_blademaster_cone';
DELETE FROM `spell_script_names` WHERE `spell_id` = 900005 AND `ScriptName` = 'spell_blademaster_line';
INSERT INTO `spell_script_names` (`spell_id`, `ScriptName`) VALUES
(900000, 'spell_blademaster_attack'),
(900001, 'spell_blademaster_attack'),
(900002, 'spell_blademaster_attack'),
(900003, 'spell_blademaster_attack'),
(900005, 'spell_blademaster_attack'),
(900006, 'spell_blademaster_attack'),
(900019, 'spell_blademaster_focus'),
(900003, 'spell_blademaster_cone'),
(900005, 'spell_blademaster_line');

COMMIT;
