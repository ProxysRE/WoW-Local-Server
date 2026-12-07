-- Opt-in foundation ONLY. Apply to a separate test world with matching patched DBC/core.
-- Does not change accounts, characters, existing classes, trainers, or bot settings.
-- Class 10 must be unoccupied. Re-running is safe only while it belongs to this prototype.
SET NAMES utf8mb4;
START TRANSACTION;

DELETE FROM `player_class_stats` WHERE `Class` = 10;
INSERT INTO `player_class_stats`
    (`Class`, `Level`, `BaseHP`, `BaseMana`, `Strength`, `Agility`, `Stamina`, `Intellect`, `Spirit`)
SELECT 10, `Level`, `BaseHP`, 0, `Strength`, `Agility`, `Stamina`, `Intellect`, `Spirit`
FROM `player_class_stats` WHERE `Class` = 4 AND `Level` BETWEEN 1 AND 80;

DELETE FROM `playercreateinfo` WHERE `class` = 10;
INSERT INTO `playercreateinfo`
    (`race`, `class`, `map`, `zone`, `position_x`, `position_y`, `position_z`, `orientation`)
SELECT 1, 10, `map`, `zone`, `position_x`, `position_y`, `position_z`, `orientation`
FROM `playercreateinfo` WHERE `race` = 1 AND `class` = 1;

DELETE FROM `playercreateinfo_skills` WHERE `classMask` = 512;
INSERT INTO `playercreateinfo_skills` (`raceMask`, `classMask`, `skill`, `rank`, `comment`) VALUES
(1, 512, 59000, 0, 'Blademaster prototype - Blade Mastery'),
(1, 512, 59001, 0, 'Blademaster prototype - Deception'),
(1, 512, 59002, 0, 'Blademaster prototype - Defense'),
(1, 512, 55, 0, 'Blademaster prototype - Two-Handed Swords'),
(1, 512, 172, 0, 'Blademaster prototype - Two-Handed Axes'),
(1, 512, 229, 0, 'Blademaster prototype - Polearms'),
(1, 512, 414, 0, 'Blademaster prototype - Leather');

DELETE FROM `playercreateinfo_spell_custom` WHERE `classmask` = 512;
INSERT INTO `playercreateinfo_spell_custom` (`racemask`, `classmask`, `Spell`, `Note`) VALUES
(1, 512, 900000, 'Blademaster prototype - Precise Cut'),
(1, 512, 81, 'Blademaster prototype - Dodge'),
(1, 512, 3127, 'Blademaster prototype - Parry'),
(1, 512, 197, 'Blademaster prototype - Two-Handed Axes'),
(1, 512, 200, 'Blademaster prototype - Polearms'),
(1, 512, 202, 'Blademaster prototype - Two-Handed Swords'),
(1, 512, 9077, 'Blademaster prototype - Leather');

DELETE FROM `playercreateinfo_action` WHERE `class` = 10;
INSERT INTO `playercreateinfo_action` (`race`, `class`, `button`, `action`, `type`) VALUES
(1, 10, 0, 6603, 0),
(1, 10, 1, 900000, 0),
(1, 10, 11, 6948, 128);

COMMIT;
