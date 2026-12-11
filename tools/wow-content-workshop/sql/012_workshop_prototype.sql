-- GM-only visual prototype. No loot, vendors, trainers or auction source.
SET NAMES utf8mb4;
START TRANSACTION;
SET @WW_OK = NOT EXISTS (SELECT 1 FROM item_template WHERE entry=920010 AND
    (name<>'Workshop Prototype Blade' OR description<>'WoW Content Workshop prototype / v1'));
SET @WW_OK = @WW_OK AND NOT EXISTS (SELECT 1 FROM spell_script_names WHERE spell_id=904000);
DROP TEMPORARY TABLE IF EXISTS ww_requires_free_or_owned_prototype;
CREATE TEMPORARY TABLE ww_requires_free_or_owned_prototype (ok INT PRIMARY KEY);
INSERT INTO ww_requires_free_or_owned_prototype VALUES (1);
INSERT INTO ww_requires_free_or_owned_prototype SELECT 1 WHERE NOT @WW_OK;
INSERT INTO item_template
(entry,class,subclass,SoundOverrideSubclass,name,displayid,Quality,Flags,BuyCount,BuyPrice,SellPrice,InventoryType,AllowableClass,AllowableRace,ItemLevel,RequiredLevel,maxcount,stackable,dmg_min1,dmg_max1,dmg_type1,delay,bonding,Material,sheath,description)
VALUES
(920010,2,8,-1,'Workshop Prototype Blade',80000,0,0,1,0,0,17,512,-1,1,1,1,1,1,2,0,3200,1,1,1,'WoW Content Workshop prototype / v1')
ON DUPLICATE KEY UPDATE displayid=80000,AllowableClass=512,bonding=1;
DROP TEMPORARY TABLE ww_requires_free_or_owned_prototype;
COMMIT;
