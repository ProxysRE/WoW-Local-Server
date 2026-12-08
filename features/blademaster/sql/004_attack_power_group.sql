-- Join the existing Flat AP Buffs exclusive-highest category.
-- Do not replace its shared rules or its other member spells.
DELETE FROM `spell_group` WHERE `id` = 1004 AND `spell_id` = 900020;
INSERT INTO `spell_group` (`id`, `spell_id`) VALUES (1004, 900020);
