// Local Blademaster implementation. SPDX-License-Identifier: GPL-2.0-or-later
#include "BlademasterCombatData.h"
#include "BlademasterDefense.h"
#include "BlademasterWeaponAdvantage.h"
#include "BlademasterMastery.h"
#include "Item.h"
#include "ObjectAccessor.h"
#include "Player.h"
#include "SpellAuraEffects.h"
#include "UnitScript.h"

#include <algorithm>
#include <limits>

namespace Blademaster
{
namespace
{
bool HasBlade(Player const* player)
{
    if (!player || player->getClass() != CLASS_BLADEMASTER)
        return false;
    Item* weapon = player->GetWeaponForAttack(BASE_ATTACK, true);
    if (!weapon)
        return false;
    ItemTemplate const* item = weapon->GetTemplate();
    return item->Class == ITEM_CLASS_WEAPON && item->InventoryType == INVTYPE_2HWEAPON
        && (item->SubClass == ITEM_SUBCLASS_WEAPON_AXE2 || item->SubClass == ITEM_SUBCLASS_WEAPON_SWORD2
            || item->SubClass == ITEM_SUBCLASS_WEAPON_POLEARM);
}
}

int ConsumeWeaponAdvantage(Player* player)
{
    if (!HasBlade(player))
        return 0;
    AuraEffect* effect = player->GetAuraEffect(SPELL_WEAPON_ADVANTAGE, EFFECT_0);
    if (!effect || !effect->GetBase()->GetCharges())
        return 0;
    int const bonus = effect->GetAmount();
    effect->GetBase()->DropCharge(AURA_REMOVE_BY_EXPIRE);
    return bonus;
}

class BlademasterWeaponSwings : public UnitScript
{
public:
    BlademasterWeaponSwings() : UnitScript("BlademasterWeaponSwings", true,
        { UNITHOOK_MODIFY_MELEE_DAMAGE, UNITHOOK_ON_BEFORE_ROLL_MELEE_OUTCOME_AGAINST }) { }

    void ModifyMeleeDamage(Unit* /*target*/, Unit* attacker, uint32& damage) override
    {
        Player* player = attacker ? attacker->ToPlayer() : nullptr;
        if (!HasBlade(player))
            return;
        int const mastery = MasteryAutoBonus(player);
        if (mastery)
            damage = uint32(std::min<uint64>(uint64(damage) * (100 + mastery) / 100,
                std::numeric_limits<uint32>::max()));
        if (AuraEffect* effect = player->GetAuraEffect(SPELL_WEAPON_ADVANTAGE, EFFECT_0))
            if (effect->GetBase()->GetCharges())
                damage = uint32(std::min<uint64>(uint64(damage) * (100 + effect->GetAmount()) / 100,
                    std::numeric_limits<uint32>::max()));
        int const penalty = DefenseDamagePenalty(player);
        if (penalty)
            damage = uint32(uint64(damage) * uint32(100 - penalty) / 100);
    }

    void OnBeforeRollMeleeOutcomeAgainst(Unit const* attacker, Unit const* /*victim*/, WeaponAttackType /*attackType*/,
        int32& /*attackerMaxSkill*/, int32& /*victimMaxSkill*/, int32& /*weaponSkill*/, int32& /*defenseSkill*/,
        int32& /*crit*/, int32& /*miss*/, int32& /*dodge*/, int32& /*parry*/, int32& /*block*/) override
    {
        // This pinned core calls this once per autoattack, after calculating all
        // weapon damage components. No const_cast or per-component charge use.
        if (attacker && attacker->IsPlayer() && attacker->getClass() == CLASS_BLADEMASTER)
            ConsumeWeaponAdvantage(ObjectAccessor::FindPlayer(attacker->GetGUID()));
    }
};

void RegisterWeaponAdvantageScripts()
{
    new BlademasterWeaponSwings();
}
}
