#include "AuctionMarket.h"
#include "AuctionHouseBotConfig.h"
#include "AuctionHouseBotCommon.h"
#include "AuctionHouseMgr.h"
#include "Config.h"
#include "DatabaseEnv.h"
#include "QueryResult.h"
#include "Item.h"
#include "ItemTemplate.h"
#include "Log.h"
#include "ObjectMgr.h"
#include "Random.h"
#include "DBCStores.h"
#include "SpellInfo.h"
#include "SpellMgr.h"
#include <algorithm>
#include <ctime>
#include <set>
#include <tuple>

namespace AuctionMarket
{
namespace
{
bool enabled = true;
uint32 listingLimit = 6000;
bool recoverMaterials = true;
uint32 fallbackPricePercent = 100;
std::set<uint32> professionMaterials;
std::set<uint32> professionProducts;
std::map<uint32, uint64> basePrices;
struct Override
{
    Limits limits;
    bool allow = false;
};
std::map<uint32, Override> overrides;
// Kept across config reloads; timestamps are wall-clock seconds, never Player/Item pointers.
std::map<std::pair<uint32, uint32>, time_t> nextSupply;

bool SafeProfessionItem(ItemTemplate const& item)
{
    return item.Quality >= 1 && item.Quality <= 4 && item.Class != 12 &&
        item.Bonding != BIND_WHEN_PICKED_UP && item.Bonding != BIND_QUEST_ITEM &&
        !item.Duration && !item.HasFlag(ITEM_FLAG_CONJURED) && !item.HasFlag(ITEM_FLAG_HAS_LOOT);
}

bool MaterialClass(uint32 itemClass)
{
    return itemClass == 0 || itemClass == 3 || itemClass == 5 || itemClass == 7;
}

uint32 Group(ItemTemplate const& item)
{
    uint32 band = (item.Class == 2 || item.Class == 4) ? std::min(item.RequiredLevel / 10, 8u) : 0;
    return (item.Class << 24) | (item.SubClass << 16) | (item.InventoryType << 8) | band;
}

uint32 Weight(uint32 itemClass)
{
    return itemClass == 7 ? 4 : itemClass == 0 ? 3 : 1;
}
}

void Load()
{
    enabled = sConfigMgr->GetOption<bool>("AuctionHouseBot.Market.Enable", true);
    listingLimit = std::clamp(sConfigMgr->GetOption<uint32>(
        "AuctionHouseBot.Market.MaxListings", 6000), 100u, 20000u);
    recoverMaterials = sConfigMgr->GetOption<bool>("AuctionHouseBot.Market.RecoverProfessionMaterials", true);
    fallbackPricePercent = std::clamp(sConfigMgr->GetOption<uint32>("AuctionHouseBot.Market.FallbackPricePercent", 100), 1u, 10000u);
    basePrices.clear();
    if (WorldDatabase.Query("SHOW TABLES LIKE 'mod_auctionmarket_price'"))
    {
        if (QueryResult rows = WorldDatabase.Query("SELECT item, base_price FROM mod_auctionmarket_price WHERE base_price > 0"))
        {
            do
            {
                Field* fields = rows->Fetch();
                basePrices[fields[0].Get<uint32>()] = std::min(fields[1].Get<uint64>(), uint64(100000000));
            } while (rows->NextRow());
        }
    }
    overrides.clear();
    // Also protect fresh installations if custom SQL has not yet been installed.
    for (uint32 id : {17203u, 18562u, 19018u, 17010u, 17011u, 12363u, 22450u, 23572u,
        30183u, 34664u, 36908u, 43102u, 45087u, 47556u, 49908u})
        overrides[id] = {{2, 2, 1, 3600}, false};
    overrides[17203].allow = true;
    overrides[13468] = {{10, 2, 5, 1800}, false};
    overrides[22794] = {{10, 2, 5, 1800}, false};
    QueryResult exists = WorldDatabase.Query("SHOW TABLES LIKE 'mod_auctionmarket_item'");
    if (exists)
    {
        QueryResult rows = WorldDatabase.Query(
            "SELECT item, max_units, max_lots, stack_size, restock_seconds, allow_filtered FROM mod_auctionmarket_item");
        if (rows)
        {
            do
            {
                Field* f = rows->Fetch();
                overrides[f[0].Get<uint32>()] = {{std::min(f[1].Get<uint32>(), 10000u),
                    std::min(f[2].Get<uint32>(), 20u), std::min(f[3].Get<uint32>(), 1000u),
                    std::clamp(f[4].Get<uint32>(), 60u, 604800u)}, f[5].Get<bool>()};
            } while (rows->NextRow());
        }
    }
    LOG_INFO("module", "AuctionMarket: enabled={}, listing limit={}, item rules={}",
        enabled, listingLimit, overrides.size());
}

void AddCraftedItems(std::set<uint32>& items)
{
    if (!enabled)
        return;
    professionMaterials.clear();
    professionProducts.clear();
    // Include gathering and all primary/secondary crafting professions.
    std::set<uint32> const professions = {129, 164, 165, 171, 182, 185, 186, 197, 202, 333, 356, 393, 755, 773};
    std::map<uint32, std::set<uint32>> materialCoverage, productCoverage;
    for (uint32 i = 0; i < sSkillLineAbilityStore.GetNumRows(); ++i)
    {
        auto ability = sSkillLineAbilityStore.LookupEntry(i);
        if (!ability || !professions.count(ability->SkillLine))
            continue;
        SpellInfo const* spell = sSpellMgr->GetSpellInfo(ability->Spell);
        if (!spell)
            continue;
        for (int32 reagent : spell->Reagent)
        {
            if (reagent <= 0)
                continue;
            ItemTemplate const* item = sObjectMgr->GetItemTemplate(uint32(reagent));
            if (item && SafeProfessionItem(*item) && MaterialClass(item->Class))
            {
                professionMaterials.insert(item->ItemId);
                materialCoverage[ability->SkillLine].insert(item->ItemId);
            }
        }
        for (auto const& effect : spell->Effects)
        {
            // Permanent enchanting creates a tradable scroll when cast on vellum.
            if ((effect.Effect != SPELL_EFFECT_CREATE_ITEM && effect.Effect != SPELL_EFFECT_CREATE_ITEM_2 &&
                effect.Effect != SPELL_EFFECT_ENCHANT_ITEM) || !effect.ItemType)
                continue;
            ItemTemplate const* item = sObjectMgr->GetItemTemplate(effect.ItemType);
            if (!item)
                continue;
            items.insert(item->ItemId);
            if (SafeProfessionItem(*item))
            {
                professionProducts.insert(item->ItemId);
                productCoverage[ability->SkillLine].insert(item->ItemId);
            }
        }
    }
    // Vendor-only reagents also need a valid acquisition source in market mode.
    if (recoverMaterials)
        items.insert(professionMaterials.begin(), professionMaterials.end());
    for (uint32 skill : professions)
        LOG_INFO("module", "AuctionMarket profession {}: {} tradable materials, {} crafted products",
            skill, materialCoverage[skill].size(), productCoverage[skill].size());
}

bool Enabled()
{
    return enabled;
}

uint32 ListingLimit()
{
    return listingLimit;
}
bool IsProfessionMaterial(uint32 item)
{
    return enabled && recoverMaterials && professionMaterials.count(item);
}

bool AllowOverride(uint32 item)
{
    if (!enabled)
        return false;
    auto it = overrides.find(item);
    if (it != overrides.end() && it->second.allow)
        return true;
    if (IsProfessionMaterial(item))
        return true;
    ItemTemplate const* info = sObjectMgr->GetItemTemplate(item);
    return info && info->Class != 2 && info->Class != 4 && professionProducts.count(item);
}

uint64 SellerBasePrice(ItemTemplate const& item, bool useBuyPrice)
{
    uint64 selected = useBuyPrice ? item.BuyPrice : item.SellPrice;
    if (!enabled)
        return selected;
    auto price = basePrices.find(item.ItemId);
    if (price != basePrices.end())
        return price->second;
    if (selected)
        return selected;
    if (!SafeProfessionItem(item) || (!IsProfessionMaterial(item.ItemId) && !professionProducts.count(item.ItemId)))
        return 0;
    // Preserve NPC prices and existing quality multipliers. This is only an
    // auction valuation for legitimate goods that have no selected NPC price.
    uint64 other = useBuyPrice ? item.SellPrice : item.BuyPrice;
    if (other)
        return other;
    static constexpr uint32 qualityWeight[] = {1, 1, 2, 5, 20};
    uint64 level = std::clamp(std::max(item.ItemLevel, item.RequiredLevel), 1u, 1000u);
    uint64 fallback = std::max(uint64(20), level * level * qualityWeight[item.Quality]);
    return std::clamp(fallback * fallbackPricePercent / 100, uint64(1), uint64(100000000));
}

void AuditCatalog(AHBConfig* config)
{
    if (!enabled)
        return;
    std::set<uint32> const* bins[] = {&config->GreyTradeGoodsBin, &config->WhiteTradeGoodsBin,
        &config->GreenTradeGoodsBin, &config->BlueTradeGoodsBin, &config->PurpleTradeGoodsBin,
        &config->OrangeTradeGoodsBin, &config->YellowTradeGoodsBin, &config->GreyItemsBin,
        &config->WhiteItemsBin, &config->GreenItemsBin, &config->BlueItemsBin, &config->PurpleItemsBin,
        &config->OrangeItemsBin, &config->YellowItemsBin};
    uint32 materials = 0, products = 0;
    std::map<std::pair<uint32, uint32>, uint32> categories;
    for (auto bin : bins)
        for (uint32 id : *bin)
        {
            materials += IsProfessionMaterial(id) ? 1 : 0;
            products += professionProducts.count(id) ? 1 : 0;
            if (auto item = sObjectMgr->GetItemTemplate(id))
                ++categories[{item->Class, item->SubClass}];
        }
    LOG_INFO("module", "AuctionMarket house {}: {} of {} profession materials admitted, {} crafted products; remaining filters/whitelist stay active",
        config->GetAHID(), materials, recoverMaterials ? professionMaterials.size() : 0, products);
    for (auto const& [category, count] : categories)
        LOG_INFO("module", "AuctionMarket house {}: class {} subclass {} admitted {} item types",
            config->GetAHID(), category.first, category.second, count);
}

StockCycle Snapshot(AHBConfig* config, AuctionHouseObject* house)
{
    StockCycle cycle;
    cycle.house = config->GetAHID();
    std::set<uint32> const* bins[] = {&config->GreyTradeGoodsBin, &config->WhiteTradeGoodsBin,
        &config->GreenTradeGoodsBin, &config->BlueTradeGoodsBin, &config->PurpleTradeGoodsBin,
        &config->OrangeTradeGoodsBin, &config->YellowTradeGoodsBin, &config->GreyItemsBin,
        &config->WhiteItemsBin, &config->GreenItemsBin, &config->BlueItemsBin, &config->PurpleItemsBin,
        &config->OrangeItemsBin, &config->YellowItemsBin};
    for (uint32 bin = 0; bin < 14; ++bin)
    {
        for (uint32 id : *bins[bin])
        {
            ItemTemplate const* item = sObjectMgr->GetItemTemplate(id);
            if (!item || !item->Quality || item->Quality > 4 || item->Class == 12)
                continue;
            Limits limits = DefaultLimits(item->Class, item->Quality, item->GetMaxStackSize());
            auto rule = overrides.find(id);
            if (rule != overrides.end())
                limits = rule->second.limits;
            if (limits.units && limits.lots && limits.stack)
                cycle.entries.push_back({id, bin, Group(*item), item->Class, item->GetMaxStackSize(), limits});
        }
    }
    for (auto it = house->GetAuctionsBegin(); it != house->GetAuctionsEnd(); ++it)
    {
        AuctionEntry const* auction = it->second;
        if (!gBotsId.count(auction->owner.GetCounter()))
            continue;
        cycle.units[auction->item_template] += auction->itemCount;
        ++cycle.lots[auction->item_template];
        if (ItemTemplate const* item = sObjectMgr->GetItemTemplate(auction->item_template))
            ++cycle.groupLots[Group(*item)];
    }
    return cycle;
}

void ReportCapacity(AHBConfig* config, AuctionHouseObject* house, uint32 botListings)
{
    if (!enabled)
        return;
    static std::map<uint32, time_t> lastReport;
    time_t now = time(nullptr);
    if (now < lastReport[config->GetAHID()] + 300)
        return;
    lastReport[config->GetAHID()] = now;
    auto cycle = Snapshot(config, house);
    uint32 missing = 0;
    for (auto const& entry : cycle.entries)
        if (IsProfessionMaterial(entry.item) && !cycle.lots[entry.item])
            ++missing;
    LOG_INFO("module", "AuctionMarket house {}: capacity {}/{}, {} profession material types missing; stock waits for expired lots/free slots",
        config->GetAHID(), botListings, listingLimit, missing);
}

uint32 StockCycle::Pick(uint32& bin, uint32& count)
{
    time_t now = time(nullptr);
    Entry const* selected = nullptr;
    uint32 ties = 0;
    std::tuple<uint32, uint64, uint32> best{9, UINT64_MAX, UINT32_MAX};
    for (Entry const& entry : entries)
    {
        auto supply = nextSupply.find({house, entry.item});
        if (supply != nextSupply.end() && now < supply->second)
            continue;
        uint32 amount = AvailableToList(entry.limits, units[entry.item], lots[entry.item], entry.maxStack);
        if (!amount)
            continue;
        // Cover missing commodities first, then missing equipment/recipes, then repetitions.
        bool commodity = entry.itemClass == 7 || entry.itemClass == 0 || entry.itemClass == 6 || IsProfessionMaterial(entry.item) ||
            (professionProducts.count(entry.item) && (entry.itemClass == 3 || entry.itemClass == 16));
        uint32 tier = lots[entry.item] ? 2 : commodity ? 0 : 1;
        auto rank = std::make_tuple(tier,
            uint64(groupLots[entry.group]) * 12 / Weight(entry.itemClass), lots[entry.item]);
        if (rank < best)
        {
            best = rank;
            selected = &entry;
            ties = 1;
        }
        else if (rank == best && urand(1, ++ties) == 1)
            selected = &entry;
    }
    if (!selected)
        return 0;
    bin = selected->bin;
    count = AvailableToList(selected->limits, units[selected->item], lots[selected->item], selected->maxStack);
    return selected->item;
}

void StockCycle::Posted(uint32 item, uint32 count)
{
    for (Entry const& entry : entries)
    {
        if (entry.item != item)
            continue;
        units[item] += count;
        ++lots[item];
        ++groupLots[entry.group];
        nextSupply[{house, item}] = time(nullptr) + entry.limits.interval;
        return;
    }
}
}
