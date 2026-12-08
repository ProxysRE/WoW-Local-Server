// Local Blademaster implementation. SPDX-License-Identifier: GPL-2.0-or-later
#include "BlademasterCombatData.h"
#include "BlademasterDefenseData.h"
#include "BlademasterDefense.h"
#include "BlademasterDiversion.h"
#include "BlademasterMastery.h"
#include "BlademasterMasteryData.h"
#include "GameTime.h"
#include "Item.h"
#include "Player.h"
#include "PlayerScript.h"
#include "SpellAuraEffects.h"
#include "SpellInfo.h"
#include "SpellMgr.h"
#include "SpellScript.h"
#include "SpellScriptLoader.h"
#include "UnitScript.h"

#include <algorithm>
#include <vector>

namespace Blademaster
{
namespace
{
struct GuardGroup
{
    uint64 generation = 0;
    bool reserved = false;
};
struct DefenseState : DataMap::Base
{
    uint64 generation = 0;
    uint64 energyReadyAt = 0;
    uint32 percent = 0;
    std::vector<GuardGroup> meleeGroups;
};
constexpr int32 GuaranteedParryChance = 1000000; // exceeds the full native roll after ordinary reductions
constexpr char DefenseStateKey[] = "Blademaster.Defense";

template<std::size_t N>
int DefenseTalent(Player const* player, std::array<std::uint32_t, N> const& ranks)
{
    if (player)
        for (auto it = ranks.rbegin(); it != ranks.rend(); ++it)
            if (AuraEffect* effect = player->GetAuraEffect(*it, EFFECT_0))
                return std::max(0, effect->GetAmount());
    return 0;
}

bool HasDefenseWeapon(Player const* player)
{
    if (!player || player->getClass() != CLASS_BLADEMASTER || !player->CanUseAttackType(BASE_ATTACK))
        return false;
    Item* weapon = player->GetWeaponForAttack(BASE_ATTACK, true);
    if (!weapon)
        return false;
    ItemTemplate const* item = weapon->GetTemplate();
    return item->Class == ITEM_CLASS_WEAPON && item->InventoryType == INVTYPE_2HWEAPON
        && (item->SubClass == ITEM_SUBCLASS_WEAPON_AXE2 || item->SubClass == ITEM_SUBCLASS_WEAPON_SWORD2
            || item->SubClass == ITEM_SUBCLASS_WEAPON_POLEARM);
}

bool EligibleGuardDamage(DamageInfo const& damage)
{
    if (damage.GetDamageType() != DIRECT_DAMAGE && damage.GetDamageType() != SPELL_DIRECT_DAMAGE)
        return false;
    SpellInfo const* spell = damage.GetSpellInfo();
    if (!spell)
        return true;
    if (spell->IsAffectingArea() || spell->IsTargetingArea() || spell->MaxAffectedTargets > 1)
        return false;
    for (SpellEffectInfo const& effect : spell->Effects)
        if (effect.IsEffect() && effect.ChainTarget > 1)
            return false;
    return true;
}

uint32 Reservations(DefenseState const* state)
{
    return uint32(std::count_if(state->meleeGroups.begin(), state->meleeGroups.end(), [state](GuardGroup const& group)
    {
        return group.generation == state->generation && group.reserved;
    }));
}
}

bool IsDefenseDirectDamage(DamageInfo const& damage) { return EligibleGuardDamage(damage); }

int DefenseDamagePenalty(Player const* player)
{
    return std::clamp(DefenseTalent(player, STEEL_INTENT) / int(STEEL_PENALTY_DIVISOR), 0, 100);
}

int DefenseReserveBonus(Player const* player)
{
    return DefenseTalent(player, REMAIN_IN_RANKS);
}

int DefenseImageWindow(Player const* player)
{
    return HasDefenseWeapon(player) ? DefenseTalent(player, DEFENSIVE_REFLECTION) : 0;
}

int DefenseImageHealthBonus(Player const* player)
{
    return DefenseTalent(player, RELIABLE_REFLECTIONS) + DefenseTalent(player, MIRROR_GUARDIAN);
}

bool DefenseImageChain(Player const* player)
{
    return DefenseTalent(player, MIRROR_GUARDIAN) > 0;
}

int DefenseCoverReduction(Player const* player)
{
    if (player)
        for (std::size_t rank = ALLY_SCREEN.size(); rank > 0; --rank)
            if (player->HasAura(ALLY_SCREEN[rank - 1]))
                return int(rank * COVER_ABSORB_PER_RANK);
    return 0;
}

class spell_blademaster_catch_strike : public SpellScript
{
    PrepareSpellScript(spell_blademaster_catch_strike);
    SpellCastResult CheckCast()
    {
        return HasDefenseWeapon(GetCaster() ? GetCaster()->ToPlayer() : nullptr)
            ? SPELL_CAST_OK : SPELL_FAILED_EQUIPPED_ITEM_CLASS;
    }
    void Register() override
    {
        OnCheckCast += SpellCheckCastFn(spell_blademaster_catch_strike::CheckCast);
    }
};

class aura_blademaster_counter_guard : public AuraScript
{
    PrepareAuraScript(aura_blademaster_counter_guard);

    void Amount(AuraEffect const* /*effect*/, int32& amount, bool& recalculate)
    {
        amount = -1; // finite hit charges, not a finite damage pool
        recalculate = false;
    }

    void Absorb(AuraEffect* /*effect*/, DamageInfo& damage, uint32& amount)
    {
        amount = 0;
        Player* player = GetTarget() ? GetTarget()->ToPlayer() : nullptr;
        if (!HasDefenseWeapon(player) || !EligibleGuardDamage(damage)
            || !damage.GetDamage() || !GetAura()->GetCharges())
            return;
        auto* state = player->CustomData.Get<DefenseState>(DefenseStateKey);
        if (!state || !state->percent)
            return;
        bool const autoattack = !damage.GetSpellInfo() && damage.GetDamageType() == DIRECT_DAMAGE;
        bool credit = false;
        if (autoattack && !state->meleeGroups.empty())
        {
            GuardGroup& group = state->meleeGroups.back();
            if (group.generation != state->generation)
                group = { state->generation, false };
            credit = group.reserved;
        }
        if (!credit && GetAura()->GetCharges() <= Reservations(state))
            return; // the last charge is already reserved by an outer swing
        amount = uint32(std::min<uint64>(damage.GetDamage(),
            std::max<uint64>(1, uint64(damage.GetDamage()) * state->percent / 100)));
    }

    void AfterAbsorb(AuraEffect* /*effect*/, DamageInfo& damage, uint32& amount)
    {
        if (!amount)
            return;
        Player* player = GetTarget() ? GetTarget()->ToPlayer() : nullptr;
        auto* state = player ? player->CustomData.Get<DefenseState>(DefenseStateKey) : nullptr;
        if (!state)
            return;
        if (!damage.GetSpellInfo() && damage.GetDamageType() == DIRECT_DAMAGE && !state->meleeGroups.empty())
        {
            state->meleeGroups.back() = { state->generation, true };
            return; // both weapon schools share one charge until the end hook
        }
        GetAura()->DropCharge(AURA_REMOVE_BY_EXPIRE);
    }

    void Register() override
    {
        DoEffectCalcAmount += AuraEffectCalcAmountFn(aura_blademaster_counter_guard::Amount,
            EFFECT_0, SPELL_AURA_SCHOOL_ABSORB);
        OnEffectAbsorb += AuraEffectAbsorbFn(aura_blademaster_counter_guard::Absorb, EFFECT_0);
        AfterEffectAbsorb += AuraEffectAbsorbFn(aura_blademaster_counter_guard::AfterAbsorb, EFFECT_0);
    }
};

class spell_blademaster_counter : public SpellScript
{
    PrepareSpellScript(spell_blademaster_counter);
    bool Validate(SpellInfo const* /*info*/) override
    {
        return ValidateSpellInfo({ SPELL_COUNTER_GUARD, SPELL_DEFENSE_WINDOW });
    }
    SpellCastResult CheckCast()
    {
        Player* player = GetCaster() ? GetCaster()->ToPlayer() : nullptr;
        if (!HasDefenseWeapon(player))
            return SPELL_FAILED_EQUIPPED_ITEM_CLASS;
        return player->HasAura(SPELL_DEFENSE_WINDOW) ? SPELL_CAST_OK : SPELL_FAILED_CASTER_AURASTATE;
    }
    void PrepareGuard()
    {
        Player* player = GetCaster() ? GetCaster()->ToPlayer() : nullptr;
        if (!player)
            return;
        player->RemoveAura(SPELL_DEFENSE_WINDOW);
        player->CastSpell(player, SPELL_COUNTER_GUARD, true);
        if (Aura* aura = player->GetAura(SPELL_COUNTER_GUARD))
        {
            auto* state = player->CustomData.GetDefault<DefenseState>(DefenseStateKey);
            ++state->generation;
            state->percent = GUARD_PERCENT + uint32(DefenseTalent(player, CLOSED_LINE));
            uint32 const duration = GUARD_DURATION_MS + uint32(DefenseTalent(player, SHORT_RESPITE));
            aura->SetCharges(uint8(1 + DefenseTalent(player, DEPTH_OF_DEFENSE)));
            aura->SetMaxDuration(duration);
            aura->SetDuration(duration);
        }
    }
    void Register() override
    {
        OnCheckCast += SpellCheckCastFn(spell_blademaster_counter::CheckCast);
        OnCast += SpellCastFn(spell_blademaster_counter::PrepareGuard);
    }
};

class aura_blademaster_defense_observer : public AuraScript
{
    PrepareAuraScript(aura_blademaster_defense_observer);
    bool Check(ProcEventInfo& event)
    {
        Player* player = GetTarget() ? GetTarget()->ToPlayer() : nullptr;
        DamageInfo* damage = event.GetDamageInfo();
        return HasDefenseWeapon(player) && player->IsAlive() && event.GetActionTarget() == player
            && damage && damage->GetDamageType() != DOT && event.GetActor() != player
            && (event.GetHitMask() & (PROC_HIT_DODGE | PROC_HIT_PARRY));
    }
    void Handle(AuraEffect const* /*effect*/, ProcEventInfo& /*event*/)
    {
        PreventDefaultAction();
        Player* player = GetTarget()->ToPlayer();
        if (player->HasSpell(COUNTER_BLADE[0]))
            if (Aura* aura = player->AddAura(SPELL_DEFENSE_WINDOW, player))
            {
                aura->SetMaxDuration(DEFENSE_WINDOW_MS);
                aura->SetDuration(DEFENSE_WINDOW_MS);
            }
        int const energy = DefenseTalent(player, RETURN_BREATH);
        auto* state = player->CustomData.GetDefault<DefenseState>(DefenseStateKey);
        uint64 const now = uint64(GameTime::GetGameTimeMS().count());
        if (energy && now >= state->energyReadyAt && player->getPowerType() == POWER_ENERGY)
        {
            state->energyReadyAt = now + DEFENSE_ENERGY_COOLDOWN_MS;
            player->EnergizeBySpell(player, SPELL_DEFENSE_ENERGY, energy, POWER_ENERGY);
        }
    }
    void Register() override
    {
        DoCheckProc += AuraCheckProcFn(aura_blademaster_defense_observer::Check);
        OnEffectProc += AuraEffectProcFn(aura_blademaster_defense_observer::Handle, EFFECT_0, SPELL_AURA_DUMMY);
    }
};

class BlademasterDefenseHooks : public UnitScript
{
public:
    BlademasterDefenseHooks() : UnitScript("BlademasterDefenseHooks", true,
        { UNITHOOK_ON_MELEE_ABSORB_GROUP, UNITHOOK_MODIFY_THREAT, UNITHOOK_MODIFY_CRITICAL_CHANCE,
          UNITHOOK_ON_BEFORE_ROLL_MELEE_OUTCOME_AGAINST, UNITHOOK_MODIFY_MELEE_SPELL_AVOIDANCE,
          UNITHOOK_ON_MELEE_PARRY }) { }

    void ModifyCriticalChance(Unit const* attacker, Unit const* victim, SpellInfo const* spell, float& chance) override
    {
        Player const* player = victim ? victim->ToPlayer() : nullptr;
        if (!HasDefenseWeapon(player) || !attacker || !attacker->IsCreature()
            || attacker->GetCharmerOrOwnerPlayerOrPlayerItself() || (spell && spell->IsPositive()))
            return;
        chance -= float(DefenseTalent(player, UNSHAKABLE));
    }

    void OnBeforeRollMeleeOutcomeAgainst(Unit const* /*attacker*/, Unit const* victim, WeaponAttackType /*attackType*/,
        int32& /*attackerMaxSkill*/, int32& /*victimMaxSkill*/, int32& /*weaponSkill*/, int32& /*defenseSkill*/,
        int32& /*crit*/, int32& /*miss*/, int32& /*dodge*/, int32& parry, int32& /*block*/) override
    {
        Player const* player = victim ? victim->ToPlayer() : nullptr;
        if (HasDefenseWeapon(player) && player->HasAura(CATCH_THE_STRIKE[0]) && victim->GetUnitParryChance() > 0.0f)
            parry = GuaranteedParryChance;
        // Native front-facing/control/expertise rules still follow this hook.
        // Miss and dodge precede parry and leave the preparation intact.
    }

    void ModifyMeleeSpellAvoidance(Unit const* /*attacker*/, Unit const* victim,
        SpellInfo const* spell, bool parry, int32& chance) override
    {
        Player const* player = victim ? victim->ToPlayer() : nullptr;
        if (parry && spell && spell->GetSchoolMask() == SPELL_SCHOOL_MASK_NORMAL
            && HasDefenseWeapon(player) && player->HasAura(CATCH_THE_STRIKE[0]) && victim->GetUnitParryChance() > 0.0f)
            chance = GuaranteedParryChance;
    }

    void OnMeleeParry(Unit* /*attacker*/, Unit* victim, SpellInfo const* spell) override
    {
        Player* player = victim ? victim->ToPlayer() : nullptr;
        if (HasDefenseWeapon(player) && (!spell || spell->GetSchoolMask() == SPELL_SCHOOL_MASK_NORMAL))
            player->RemoveAura(CATCH_THE_STRIKE[0]);
    }

    void OnMeleeAbsorbGroup(Unit* /*attacker*/, Unit* victim, bool begin) override
    {
        Player* player = victim ? victim->ToPlayer() : nullptr;
        if (!player || player->getClass() != CLASS_BLADEMASTER)
            return;
        auto* state = player->CustomData.Get<DefenseState>(DefenseStateKey);
        if (!state)
            return;
        if (begin)
            state->meleeGroups.push_back({ state->generation, false });
        else if (!state->meleeGroups.empty())
        {
            GuardGroup const group = state->meleeGroups.back();
            state->meleeGroups.pop_back();
            if (group.reserved && group.generation == state->generation)
                if (Aura* aura = player->GetAura(SPELL_COUNTER_GUARD))
                    aura->DropCharge(AURA_REMOVE_BY_EXPIRE);
        }
    }

    void ModifyThreat(Unit const* source, SpellInfo const* spell, float& amount) override
    {
        Player const* player = source ? source->ToPlayer() : nullptr;
        if (!HasDefenseWeapon(player) || amount <= 0.0f || (spell && !IsPersonalWeaponAttack(spell->Id)))
            return;
        int bonus = DefenseTalent(player, BLADE_THREAT) + DefenseTalent(player, STEEL_INTENT);
        if (HasDefensiveDiversion(player))
            bonus += DefenseTalent(player, RETURN_TO_BATTLE);
        if (spell && spell->Id == COUNTER_BLADE[0])
            bonus += DefenseTalent(player, STRONG_RESPONSE);
        if (spell && (spell->Id == SPELL_BROAD_ARC || spell->Id == SPELL_CIRCULAR_SEQUENCE
            || spell->Id == SPELL_SWEEP_FOLLOWUP))
            bonus += DefenseTalent(player, CONTROL_SURROUNDINGS);
        if (spell && spell->Id == REPLY_CIRCLE[0])
            bonus += int(CIRCLE_BASE_THREAT_PERCENT) + DefenseTalent(player, NONE_SHALL_PASS);
        amount *= 1.0f + float(bonus) / 100.0f;
    }
};

class BlademasterDefenseLifecycle : public PlayerScript
{
public:
    BlademasterDefenseLifecycle() : PlayerScript("BlademasterDefenseLifecycle",
        { PLAYERHOOK_ON_LOGIN, PLAYERHOOK_ON_PLAYER_RESURRECT, PLAYERHOOK_ON_LEARN_SPELL,
          PLAYERHOOK_ON_FORGOT_SPELL, PLAYERHOOK_ON_TALENTS_RESET, PLAYERHOOK_ON_AFTER_SPEC_SLOT_CHANGED,
          PLAYERHOOK_ON_PLAYER_JUST_DIED, PLAYERHOOK_ON_BEFORE_LOGOUT, PLAYERHOOK_ON_MAP_CHANGED }) { }

    static void Clear(Player* player)
    {
        if (player->getClass() != CLASS_BLADEMASTER)
            return;
        if (auto* state = player->CustomData.Get<DefenseState>(DefenseStateKey))
        {
            ++state->generation;
            state->energyReadyAt = 0;
            state->percent = 0;
        }
        // Do not clear the synchronous melee stack: an end callback must still
        // unwind it if death or aura removal occurred inside absorption.
        player->RemoveAura(SPELL_DEFENSE_WINDOW);
        player->RemoveAura(SPELL_COUNTER_GUARD);
        player->RemoveAura(CATCH_THE_STRIKE[0]);
    }
    static void Ensure(Player* player)
    {
        if (player->getClass() != CLASS_BLADEMASTER || !player->IsInWorld() || !player->IsAlive())
            return;
        bool const needed = player->HasSpell(COUNTER_BLADE[0]) || DefenseTalent(player, RETURN_BREATH) > 0;
        if (needed && !player->HasAura(SPELL_DEFENSE_OBSERVER))
            player->AddAura(SPELL_DEFENSE_OBSERVER, player);
        else if (!needed)
            player->RemoveAura(SPELL_DEFENSE_OBSERVER);
    }
    void OnPlayerLogin(Player* player) override { Clear(player); Ensure(player); }
    void OnPlayerResurrect(Player* player, float /*health*/, bool& /*sickness*/) override { Ensure(player); }
    void OnPlayerLearnSpell(Player* player, uint32 spell) override
    {
        if (spell >= 902100 && spell <= 902234)
            Clear(player);
        Ensure(player);
    }
    void OnPlayerForgotSpell(Player* player, uint32 spell) override
    {
        if (spell >= 902100 && spell <= 902234)
            Clear(player);
        Ensure(player);
    }
    void OnPlayerTalentsReset(Player* player, bool /*noCost*/) override { Clear(player); Ensure(player); }
    void OnPlayerAfterSpecSlotChanged(Player* player, uint8 /*slot*/) override { Clear(player); Ensure(player); }
    void OnPlayerJustDied(Player* player) override { Clear(player); }
    void OnPlayerBeforeLogout(Player* player) override { Clear(player); }
    void OnPlayerMapChanged(Player* player) override { Clear(player); Ensure(player); }
};

void RegisterDefenseScripts()
{
    RegisterSpellScriptWithArgs(spell_blademaster_catch_strike, "spell_blademaster_catch_strike");
    RegisterSpellScriptWithArgs(aura_blademaster_counter_guard, "aura_blademaster_counter_guard");
    RegisterSpellScriptWithArgs(spell_blademaster_counter, "spell_blademaster_counter");
    RegisterSpellScriptWithArgs(aura_blademaster_defense_observer, "aura_blademaster_defense_observer");
    new BlademasterDefenseHooks();
    new BlademasterDefenseLifecycle();
}
}
