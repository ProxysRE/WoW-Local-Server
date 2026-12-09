-- Optional per-item auction valuation, in copper/unit before existing quality multipliers.
-- Zero means no override. NPC BuyPrice/SellPrice and player inventories are untouched.
CREATE TABLE IF NOT EXISTS `mod_auctionmarket_price` (
  `item` INT UNSIGNED NOT NULL,
  `base_price` BIGINT UNSIGNED NOT NULL DEFAULT 0,
  PRIMARY KEY (`item`)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;

-- Keep uncommon but genuinely scarce profession reagents below bulk-material stock.
-- Preserve operator overrides and all previous limits for boss/raid reagents.
INSERT IGNORE INTO `mod_auctionmarket_item`
(`item`, `max_units`, `max_lots`, `stack_size`, `restock_seconds`, `allow_filtered`) VALUES
(13926, 10, 2, 5, 1800, 0),
(7971, 10, 2, 5, 1800, 0),
(12811, 10, 2, 5, 1800, 0),
(11754, 10, 2, 5, 1800, 0);
