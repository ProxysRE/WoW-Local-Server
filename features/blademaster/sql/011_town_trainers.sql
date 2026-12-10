-- Additional class trainers; retain existing spawns and allocate unused GUIDs.
SET NAMES utf8mb4;
START TRANSACTION;
SET @BM_TOWNS_OK = EXISTS (SELECT 1 FROM creature_template WHERE entry=910001 AND name='Наставник Мастеров клинка');
SET @BM_TOWNS_OK = @BM_TOWNS_OK AND EXISTS (SELECT 1 FROM trainer WHERE Id=910001 AND Type=0 AND Requirement=10);
SET @BM_TOWNS_OK = @BM_TOWNS_OK AND EXISTS (SELECT 1 FROM creature WHERE id=913 AND map=0);
SET @BM_TOWNS_OK = @BM_TOWNS_OK AND EXISTS (SELECT 1 FROM creature WHERE id=5479 AND map=0);
DROP TEMPORARY TABLE IF EXISTS bm_towns_requires_owned_trainer_and_anchors;
CREATE TEMPORARY TABLE bm_towns_requires_owned_trainer_and_anchors (ok INT PRIMARY KEY);
INSERT INTO bm_towns_requires_owned_trainer_and_anchors VALUES (1);
INSERT INTO bm_towns_requires_owned_trainer_and_anchors SELECT 1 WHERE NOT @BM_TOWNS_OK;
INSERT INTO creature (id,map,zoneId,areaId,spawnMask,phaseMask,position_x,position_y,position_z,orientation,spawntimesecs,wander_distance,MovementType,Comment)
SELECT 910001, a.map, 12, 87, a.spawnMask, a.phaseMask,
a.position_x+1.5*COS(a.orientation+PI()/2), a.position_y+1.5*SIN(a.orientation+PI()/2),
a.position_z,a.orientation,120,0,0,'Blademaster: Goldshire trainer'
FROM creature a WHERE a.id=913 AND a.map=0
AND NOT EXISTS (SELECT 1 FROM creature WHERE id=910001 AND map=0 AND Comment='Blademaster: Goldshire trainer')
ORDER BY a.guid LIMIT 1;
INSERT INTO creature (id,map,zoneId,areaId,spawnMask,phaseMask,position_x,position_y,position_z,orientation,spawntimesecs,wander_distance,MovementType,Comment)
SELECT 910001, a.map, 1519, 1519, a.spawnMask, a.phaseMask,
a.position_x+1.5*COS(a.orientation+PI()/2), a.position_y+1.5*SIN(a.orientation+PI()/2),
a.position_z,a.orientation,120,0,0,'Blademaster: Stormwind trainer'
FROM creature a WHERE a.id=5479 AND a.map=0
AND NOT EXISTS (SELECT 1 FROM creature WHERE id=910001 AND map=0 AND Comment='Blademaster: Stormwind trainer')
ORDER BY a.guid LIMIT 1;
DROP TEMPORARY TABLE bm_towns_requires_owned_trainer_and_anchors;
COMMIT;
