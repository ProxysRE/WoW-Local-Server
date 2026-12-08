// Local Blademaster implementation. SPDX-License-Identifier: GPL-2.0-or-later
#include "BlademasterCombatData.h"
#include "BlademasterDefense.h"
#include "BlademasterDefenseData.h"
#include "BlademasterDiversion.h"
#include "Creature.h"
#include "CreatureAI.h"
#include "GameTime.h"
#include "Map.h"
#include "ObjectAccessor.h"
#include "Player.h"
#include "ThreatManager.h"
#include "UnitScript.h"

#include <algorithm>
#include <cmath>
#include <utility>

namespace Blademaster
{
namespace
{
constexpr char DiversionKey[] = "Blademaster.Diversion";
constexpr char DiversionOwnerKey[] = "Blademaster.DiversionOwner";

struct Diversion : DataMap::Base
{
    ObjectGuid owner;
    std::vector<ObjectGuid> images;
    uint64 expires = 0;
    std::size_t assigned = 0;
    bool chain = false;
    bool ended = false;
};

struct DiversionOwner : DataMap::Base
{
    uint64 generation = 0;
    std::vector<ObjectGuid> enemies;
};

bool EligibleEnemy(Player const* owner, Creature const* enemy)
{
    return owner && owner->IsAlive() && owner->IsInWorld() && enemy && enemy->IsAlive()
        && !enemy->IsInEvadeMode() && !enemy->GetCharmerOrOwnerPlayerOrPlayerItself()
        && enemy->GetMap() == owner->GetMap() && owner->IsInCombatWith(enemy)
        && owner->IsValidAttackTarget(enemy) && enemy->GetThreatMgr().CanHaveThreatList()
        && enemy->GetThreatMgr().IsThreatenedBy(owner) && !enemy->HasBreakableByDamageCrowdControlAura()
        && owner->IsWithinDistInMap(enemy, float(DEFENSIVE_IMAGE_RADIUS)) && owner->IsWithinLOSInMap(enemy)
        && std::fabs(owner->GetPositionZ() - enemy->GetPositionZ()) <= MAX_VERTICAL_DELTA;
}

Creature* AssignedImage(Creature* enemy, Diversion* state)
{
    if (!state || state->ended || uint64(GameTime::GetGameTimeMS().count()) >= state->expires)
        return nullptr;
    Player* owner = ObjectAccessor::GetPlayer(*enemy, state->owner);
    if (!owner || !DefenseImageWindow(owner) || !owner->HasAura(SPELL_MIRROR_IMAGES)
        || !EligibleEnemy(owner, enemy))
        return nullptr;
    std::size_t const count = state->images.size();
    for (std::size_t step = 0; step < (state->chain ? count : std::min<std::size_t>(1, count)); ++step)
    {
        std::size_t const index = (state->assigned + step) % count;
        Creature* image = enemy->GetMap()->GetCreature(state->images[index]);
        if (image && image->IsAlive() && image->GetEntry() == NPC_IMAGE
            && image->GetOwnerGUID() == owner->GetGUID() && image->IsAIEnabled
            && image->AI()->GetData(DATA_DEFENSIVE) && !image->AI()->GetData(DATA_DISMISSED)
            && enemy->CanCreatureAttack(image)
            && enemy->IsWithinLOSInMap(image) && enemy->IsWithinDistInMap(image, float(DEFENSIVE_IMAGE_RADIUS))
            && std::fabs(enemy->GetPositionZ() - image->GetPositionZ()) <= MAX_VERTICAL_DELTA)
        {
            state->assigned = index;
            return image;
        }
    }
    // An exhausted assignment cannot resume on a later summon or revived image.
    state->ended = true;
    return nullptr;
}
}

void EndDefensiveDiversion(Player* owner)
{
    if (!owner)
        return;
    auto* state = owner->CustomData.Get<DiversionOwner>(DiversionOwnerKey);
    if (!state)
        return;
    ++state->generation;
    auto enemies = std::move(state->enemies);
    state->enemies.clear();
    Map* map = owner->FindMap();
    if (!map)
        return;
    for (ObjectGuid const& guid : enemies)
        if (Creature* enemy = map->GetCreature(guid))
            if (auto* diversion = enemy->CustomData.Get<Diversion>(DiversionKey))
                if (diversion->owner == owner->GetGUID())
                {
                    enemy->CustomData.Erase(DiversionKey);
                    enemy->GetThreatMgr().ReevaluateVictim();
                }
}

void BeginDefensiveDiversion(Player* owner, std::vector<ObjectGuid> const& images)
{
    EndDefensiveDiversion(owner);
    if (!owner || !owner->IsInWorld() || !owner->IsAlive())
        return;
    int const window = DefenseImageWindow(owner);
    if (!window || images.empty() || !owner->HasAura(SPELL_MIRROR_IMAGES))
        return;
    // Copy GUIDs before any AddThreat/AI notification can modify the source map.
    std::vector<ObjectGuid> candidates;
    for (auto const& pair : owner->GetThreatMgr().GetThreatenedByMeList())
        candidates.push_back(pair.first);
    std::sort(candidates.begin(), candidates.end());
    auto* state = owner->CustomData.GetDefault<DiversionOwner>(DiversionOwnerKey);
    uint64 const generation = state->generation;
    uint64 const expires = uint64(GameTime::GetGameTimeMS().count()) + uint64(window);
    for (ObjectGuid const& guid : candidates)
    {
        if (state->generation != generation || !owner->HasAura(SPELL_MIRROR_IMAGES)
            || !DefenseImageWindow(owner))
            return;
        if (state->enemies.size() >= DEFENSIVE_IMAGE_TARGET_CAP)
            break;
        Creature* enemy = owner->GetMap()->GetCreature(guid);
        if (!EligibleEnemy(owner, enemy))
            continue;
        // A second tank cannot overwrite another living tank's diversion.
        if (auto* prior = enemy->CustomData.Get<Diversion>(DiversionKey))
            if (AssignedImage(enemy, prior))
                continue;
        auto* diversion = enemy->CustomData.GetDefault<Diversion>(DiversionKey);
        diversion->owner = owner->GetGUID();
        diversion->images = images;
        diversion->assigned = state->enemies.size() % images.size();
        diversion->expires = expires;
        diversion->chain = DefenseImageChain(owner);
        diversion->ended = false;
        state->enemies.push_back(guid);
        for (ObjectGuid const& imageGuid : images)
        {
            if (state->generation != generation || !owner->HasAura(SPELL_MIRROR_IMAGES))
                return;
            if (Creature* image = owner->GetMap()->GetCreature(imageGuid))
                // Zero references allow selection without matching/wiping threat.
                enemy->GetThreatMgr().AddThreat(image, 0.0f, nullptr, true, true);
        }
        if (state->generation != generation)
            return;
        enemy->GetThreatMgr().ReevaluateVictim();
    }
}

void RefreshDefensiveDiversion(Player* owner)
{
    if (!owner || !owner->FindMap())
        return;
    auto* state = owner->CustomData.Get<DiversionOwner>(DiversionOwnerKey);
    if (!state)
        return;
    auto const enemies = state->enemies;
    for (ObjectGuid const& guid : enemies)
        if (Creature* enemy = owner->GetMap()->GetCreature(guid))
            enemy->GetThreatMgr().ReevaluateVictim();
}

bool HasDefensiveDiversion(Player const* owner)
{
    if (!owner || !owner->IsInWorld() || !owner->IsAlive())
        return false;
    auto* state = owner->CustomData.Get<DiversionOwner>(DiversionOwnerKey);
    if (!state)
        return false;
    for (ObjectGuid const& guid : state->enemies)
        if (Creature* enemy = owner->GetMap()->GetCreature(guid))
            if (auto* diversion = enemy->CustomData.Get<Diversion>(DiversionKey))
                if (diversion->owner == owner->GetGUID())
                    if (Creature* image = AssignedImage(enemy, diversion))
                        if (enemy->GetThreatMgr().GetLastVictim() == image && enemy->GetVictim() == image)
                            return true;
    return false;
}

class BlademasterDiversionHooks : public UnitScript
{
public:
    BlademasterDiversionHooks() : UnitScript("BlademasterDiversionHooks", true,
        { UNITHOOK_SELECT_THREAT_VICTIM, UNITHOOK_ON_UNIT_EXIT_COMBAT,
          UNITHOOK_ON_UNIT_ENTER_EVADE_MODE }) { }

    void OnUnitExitCombat(Unit* unit) override
    {
        if (auto* state = unit->CustomData.Get<Diversion>(DiversionKey))
            state->ended = true;
        if (Player* owner = unit->ToPlayer())
            EndDefensiveDiversion(owner);
    }

    void OnUnitEnterEvadeMode(Unit* unit, uint8 /*reason*/) override
    {
        if (auto* state = unit->CustomData.Get<Diversion>(DiversionKey))
            state->ended = true;
    }
    void SelectThreatVictim(Unit* unit, Unit const* taunter, Unit*& victim) override
    {
        Creature* enemy = unit ? unit->ToCreature() : nullptr;
        if (enemy)
            if (auto* state = enemy->CustomData.Get<Diversion>(DiversionKey))
            {
                if (taunter && taunter->GetGUID() != state->owner)
                    return;
                if (Creature* image = AssignedImage(enemy, state))
                    victim = image;
            }
    }
};

void RegisterDiversionScripts()
{
    new BlademasterDiversionHooks();
}
}
