-- Match the class10 DBC coefficients: core SQL rows override the file values.
-- Only our class slot changes; existing characters recalculate on their next login.
START TRANSACTION;
SET @BM_GT_OK = EXISTS (SELECT 1 FROM trainer WHERE Id=910001 AND Type=0 AND Requirement=10);
SET @BM_GT_OK = @BM_GT_OK AND (SELECT COUNT(*) FROM `gtchancetomeleecrit_dbc` WHERE ID BETWEEN 300 AND 399)=100;
SET @BM_GT_OK = @BM_GT_OK AND (SELECT COUNT(*) FROM `gtchancetospellcrit_dbc` WHERE ID BETWEEN 300 AND 399)=100;
SET @BM_GT_OK = @BM_GT_OK AND (SELECT COUNT(*) FROM `gtregenhpperspt_dbc` WHERE ID BETWEEN 300 AND 399)=100;
SET @BM_GT_OK = @BM_GT_OK AND (SELECT COUNT(*) FROM `gtregenmpperspt_dbc` WHERE ID BETWEEN 300 AND 399)=100;
SET @BM_GT_OK = @BM_GT_OK AND (SELECT COUNT(*) FROM `gtoctregenhp_dbc` WHERE ID BETWEEN 300 AND 399)=100;
SET @BM_GT_OK = @BM_GT_OK AND EXISTS (SELECT 1 FROM `gtchancetomeleecritbase_dbc` WHERE ID=3);
SET @BM_GT_OK = @BM_GT_OK AND EXISTS (SELECT 1 FROM `gtchancetospellcritbase_dbc` WHERE ID=3);
SET @BM_GT_OK = @BM_GT_OK AND (SELECT COUNT(*) FROM gtoctclasscombatratingscalar_dbc WHERE ID BETWEEN 97 AND 128)=32;
DROP TEMPORARY TABLE IF EXISTS bm_gt_requires_complete_rogue_coefficients;
CREATE TEMPORARY TABLE bm_gt_requires_complete_rogue_coefficients (ok INT PRIMARY KEY);
INSERT INTO bm_gt_requires_complete_rogue_coefficients VALUES (1);
INSERT INTO bm_gt_requires_complete_rogue_coefficients SELECT 1 WHERE NOT @BM_GT_OK;
INSERT INTO `gtchancetomeleecrit_dbc` (ID, Data) SELECT ID+600, Data FROM `gtchancetomeleecrit_dbc` WHERE ID BETWEEN 300 AND 399 ON DUPLICATE KEY UPDATE Data=VALUES(Data);
INSERT INTO `gtchancetospellcrit_dbc` (ID, Data) SELECT ID+600, Data FROM `gtchancetospellcrit_dbc` WHERE ID BETWEEN 300 AND 399 ON DUPLICATE KEY UPDATE Data=VALUES(Data);
INSERT INTO `gtregenhpperspt_dbc` (ID, Data) SELECT ID+600, Data FROM `gtregenhpperspt_dbc` WHERE ID BETWEEN 300 AND 399 ON DUPLICATE KEY UPDATE Data=VALUES(Data);
INSERT INTO `gtregenmpperspt_dbc` (ID, Data) SELECT ID+600, Data FROM `gtregenmpperspt_dbc` WHERE ID BETWEEN 300 AND 399 ON DUPLICATE KEY UPDATE Data=VALUES(Data);
INSERT INTO `gtoctregenhp_dbc` (ID, Data) SELECT ID+600, Data FROM `gtoctregenhp_dbc` WHERE ID BETWEEN 300 AND 399 ON DUPLICATE KEY UPDATE Data=VALUES(Data);
INSERT INTO `gtchancetomeleecritbase_dbc` (ID, Data) SELECT 9, Data FROM `gtchancetomeleecritbase_dbc` WHERE ID=3 ON DUPLICATE KEY UPDATE Data=VALUES(Data);
INSERT INTO `gtchancetospellcritbase_dbc` (ID, Data) SELECT 9, Data FROM `gtchancetospellcritbase_dbc` WHERE ID=3 ON DUPLICATE KEY UPDATE Data=VALUES(Data);
INSERT INTO gtoctclasscombatratingscalar_dbc (ID, Data) SELECT ID+192, Data FROM gtoctclasscombatratingscalar_dbc WHERE ID BETWEEN 97 AND 128 ON DUPLICATE KEY UPDATE Data=VALUES(Data);
DROP TEMPORARY TABLE bm_gt_requires_complete_rogue_coefficients;
COMMIT;
