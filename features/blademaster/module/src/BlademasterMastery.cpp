// Local Blademaster implementation. SPDX-License-Identifier: GPL-2.0-or-later
#include "BlademasterCastBudget.h"
#include "BlademasterCombatData.h"
#include "BlademasterDeceptionData.h"
#include "BlademasterMasteryData.h"
#include "BlademasterMastery.h"
#include "Player.h"
#include "PlayerScript.h"
#include "SpellAuraEffects.h"
#include "SpellInfo.h"
#include "Spell.h"
#include "SpellMgr.h"
#include "SpellScript.h"
#include "SpellScriptLoader.h"
#include "UnitScript.h"

#include <algorithm>

namespace Blademaster
{
namespace
{
template<std::size_t N>
int TalentAmount(Player const* player, std::array<std::uint32_t, N> const& ranks)
{
    if (player)
        for (auto it = ranks.rbegin(); it != ranks.rend(); ++it)
            if (AuraEffect* effect = player->GetAuraEffect(*it, EFFECT_0))
                return effect->GetAmount();
    return 0;
}

bool IsSpecial(uint32 spell)
{
    return spell == MOMENT_OF_WEAKNESS[0] || spell == FAN_OF_CUTS[0];
}

bool IsTalentSpell(uint32 spell)
{
    return (spell >= 900100 && spell <= 900234) || (spell >= 901100 && spell <= 901234)
        || (spell >= 902100 && spell <= 902234);
}

bool IsPersonalAttack(uint32 spell)
{
    switch (spell)
    {
        case SPELL_PRECISE_CUT:
        case SPELL_REVEALING_LUNGE:
        case SPELL_CROSS_STRIKE:
        case SPELL_BROAD_ARC:
        case SPELL_CIRCULAR_SEQUENCE:
        case SPELL_SWEEP_FOLLOWUP:
        case SPELL_PIERCING_BLADE:
        case SPELL_THROWN_BLADE:
        case SPELL_LEAP_IMPACT:
            return true;
        default:
            return IsSpecial(spell) || spell == PERFECT_CUT[0] || spell == RESONANT_STRIKE[0]
                || spell == TWIN_LUNGE[0] || spell == SPELL_TWIN_FOLLOWUP
                || spell == COUNTER_BLADE[0] || spell == REPLY_CIRCLE[0];
    }
}
}

bool IsPersonalWeaponAttack(unsigned int spell) { return IsPersonalAttack(spell); }

int MasteryExposureBonus(Player* player)
{
    return TalentAmount(player, MEASURED_LUNGE);
}

int MasteryDamageBonus(Player* player, unsigned int spell)
{
    if (!player || player->getClass() != CLASS_BLADEMASTER)
        return 0;
    int amount = TalentAmount(player, CLEAN_TECHNIQUE);
    if (AuraEffect* rhythm = player->GetAuraEffect(CONTINUOUS_RHYTHM[0], EFFECT_0))
        amount += rhythm->GetAmount();
    if (player->HasAura(SPELL_MIRROR_IMAGES))
        amount += TalentAmount(player, WOVEN_REFLECTIONS);
    if (spell == SPELL_PRECISE_CUT || spell == SPELL_CROSS_STRIKE)
        amount += TalentAmount(player, REPEAT_PRECISION);
    if (spell == SPELL_CROSS_STRIKE)
        amount += TalentAmount(player, FOLLOW_THROUGH);
    if (spell == SPELL_BROAD_ARC || spell == SPELL_PIERCING_BLADE)
        amount += TalentAmount(player, SHARP_EDGE);
    return amount;
}

int MasteryAutoBonus(Player* player)
{
    return MasteryDamageBonus(player, 0) + TalentAmount(player, STEADY_PRESSURE);
}

int MasteryCrossBonus(Player* player)
{
    return TalentAmount(player, EXPLOIT_OPENING);
}

unsigned int MasteryArcTargetBonus(Player* player)
{
    return uint32(TalentAmount(player, LONG_ARC));
}

void MasteryAfterCast(Player* player, unsigned int spell)
{
    if (!player || player->getClass() != CLASS_BLADEMASTER || !player->IsAlive())
        return;
    if (spell == SPELL_LEAP_IMPACT)
    {
        int const discount = TalentAmount(player, CONFIDENT_STEP);
        if (discount > 0)
            player->CastCustomSpell(SPELL_LEAP_DISCOUNT, SPELLVALUE_BASE_POINT0, -discount, player, true);
        return;
    }
    // The current cast has already passed cost calculation. The marker affects
    // only the next A01; A01, delayed hits and images never refresh it.
    if (spell == SPELL_PRECISE_CUT || spell == SPELL_SWEEP_FOLLOWUP
        || spell == SPELL_TWIN_FOLLOWUP || !IsPersonalAttack(spell))
        return;
    int const discount = TalentAmount(player, PRESERVE_TEMPO);
    if (discount > 0)
        player->CastCustomSpell(SPELL_TEMPO_DISCOUNT, SPELLVALUE_BASE_POINT0, -discount, player, true);
}

class BlademasterTargetModifiers : public UnitScript
{
public:
    BlademasterTargetModifiers() : UnitScript("BlademasterTargetModifiers", true,
        { UNITHOOK_MODIFY_MELEE_SPELL_AVOIDANCE, UNITHOOK_MODIFY_SPELL_BASE_POWER_COST }) { }

    void ModifyMeleeSpellAvoidance(Unit const* attacker, Unit const* /*target*/,
        SpellInfo const* spell, bool /*parry*/, int32& chance) override
    {
        Player const* player = attacker ? attacker->ToPlayer() : nullptr;
        if (player && player->getClass() == CLASS_BLADEMASTER && spell && IsSpecial(spell->Id))
            chance -= TalentAmount(player, UNERRING_TECHNIQUE) * 100;
        // The native caller still enforces cannot-dodge/parry and clamps zero.
    }

    void ModifySpellBasePowerCost(Unit const* caster, SpellInfo const* spell,
        Spell const* cast, int32& cost) override
    {
        Player const* player = caster ? caster->ToPlayer() : nullptr;
        if (!player || player->getClass() != CLASS_BLADEMASTER || !spell || spell->Id != SPELL_CROSS_STRIKE)
            return;
        if (spell->ManaCost != CROSS_STRIKE_CLIENT_FLOOR)
            return; // A mismatched dataset is rejected by the attack's CheckCast.
        Unit* target = cast ? cast->m_targets.GetUnitTarget()
            : (player->IsInWorld() ? player->GetSelectedUnit() : nullptr);
        int discount = 0;
        if (target && target->HasAura(SPELL_EXPOSURE, player->GetGUID()))
            discount = std::clamp(TalentAmount(player, FULL_EXPOSURE), 0,
                int(CROSS_STRIKE_BASE_COST - CROSS_STRIKE_CLIENT_FLOOR));
        cost += int(CROSS_STRIKE_BASE_COST - CROSS_STRIKE_CLIENT_FLOOR) - discount;
        // Runs BEFORE native flat/pct cost modifiers. No power refund or target
        // selection substitution: an explicit cast uses its actual unit target.
    }
};

class spell_blademaster_cost_probe : public SpellScript
{
    PrepareSpellScript(spell_blademaster_cost_probe);
    SpellCastResult CheckCast()
    {
        return SPELL_FAILED_SPELL_UNAVAILABLE;
    }
    void Register() override
    {
        OnCheckCast += SpellCheckCastFn(spell_blademaster_cost_probe::CheckCast);
    }
};

class spell_blademaster_rhythm : public SpellScript
{
    PrepareSpellScript(spell_blademaster_rhythm);

    SpellCastResult CheckCast()
    {
        Player* player = GetCaster() ? GetCaster()->ToPlayer() : nullptr;
        return player && player->getClass() == CLASS_BLADEMASTER && player->getPowerType() == POWER_ENERGY
            ? SPELL_CAST_OK : SPELL_FAILED_BAD_TARGETS;
    }

    void Register() override
    {
        OnCheckCast += SpellCheckCastFn(spell_blademaster_rhythm::CheckCast);
    }
};

class aura_blademaster_rhythm : public AuraScript
{
    PrepareAuraScript(aura_blademaster_rhythm);
    uint32 _extended = 0;

    void Reset(AuraEffect const* /*effect*/, AuraEffectHandleModes /*mode*/)
    {
        _extended = 0;
        SetMaxDuration(RHYTHM_DURATION_MS);
        SetDuration(RHYTHM_DURATION_MS);
    }

public:
    void Extend(Player* player)
    {
        uint32 const cap = uint32(TalentAmount(player, ONE_DESIGN));
        if (_extended >= cap || GetDuration() <= 0)
            return;
        uint32 const gain = std::min(RHYTHM_EXTENSION_STEP_MS, cap - _extended);
        _extended += gain;
        SetMaxDuration(RHYTHM_DURATION_MS + _extended);
        SetDuration(GetDuration() + gain);
    }

private:
    void Register() override
    {
        AfterEffectApply += AuraEffectApplyFn(aura_blademaster_rhythm::Reset,
            EFFECT_0, SPELL_AURA_DUMMY, AURA_EFFECT_HANDLE_REAL_OR_REAPPLY_MASK);
    }
};

class aura_blademaster_critical_observer : public AuraScript
{
    PrepareAuraScript(aura_blademaster_critical_observer);

    bool Validate(SpellInfo const* /*info*/) override
    {
        return ValidateSpellInfo({ SPELL_CRITICAL_WINDOW, SPELL_CRITICAL_ENERGY });
    }

    bool Check(ProcEventInfo& event)
    {
        Player* player = GetTarget() ? GetTarget()->ToPlayer() : nullptr;
        DamageInfo* damage = event.GetDamageInfo();
        if (!player || player->getClass() != CLASS_BLADEMASTER || event.GetActor() != player
            || !player->IsAlive() || player->getPowerType() != POWER_ENERGY || !damage
            || !(event.GetHitMask() & PROC_HIT_CRITICAL) || damage->GetDamageType() == DOT)
            return false;
        SpellInfo const* spell = event.GetSpellInfo();
        if (!spell)
            return event.GetTypeMask() & PROC_FLAG_DONE_MELEE_AUTO_ATTACK;
        // Only our direct personal attacks. Never item procs, periodic damage,
        // images (a creature actor), or another class's injected spell.
        return IsPersonalAttack(spell->Id) && GetPersonalCastBudget(player, spell->Id);
    }

    void Handle(AuraEffect const* /*effect*/, ProcEventInfo& event)
    {
        PreventDefaultAction();
        Player* player = GetTarget() ? GetTarget()->ToPlayer() : nullptr;
        if (!player || !player->IsAlive())
            return;
        SpellInfo const* spell = event.GetSpellInfo();
        if (spell)
        {
            CastBudget* budget = GetPersonalCastBudget(player, spell->Id);
            if (!budget || !budget->TakeCritical())
                return;
        }
        int const baseEnergy = TalentAmount(player, ENERGY_RESPONSE);
        if (baseEnergy > 0)
            player->EnergizeBySpell(player, SPELL_CRITICAL_ENERGY,
                baseEnergy + TalentAmount(player, STEADY_BREATH), POWER_ENERGY);
        if (Aura* aura = player->GetAura(CONTINUOUS_RHYTHM[0]))
            if (auto* script = aura->GetScript<aura_blademaster_rhythm>("aura_blademaster_rhythm"))
                script->Extend(player);
        // One critical enables one choice. Specials can refund energy, but can
        // never reopen their own or each other's shared opportunity.
        if ((!spell || !IsSpecial(spell->Id))
            && (player->HasSpell(MOMENT_OF_WEAKNESS[0]) || player->HasSpell(FAN_OF_CUTS[0])))
            if (Aura* aura = player->AddAura(SPELL_CRITICAL_WINDOW, player))
            {
                aura->SetMaxDuration(CRITICAL_WINDOW_MS);
                aura->SetDuration(CRITICAL_WINDOW_MS);
            }
    }

    void Register() override
    {
        DoCheckProc += AuraCheckProcFn(aura_blademaster_critical_observer::Check);
        OnEffectProc += AuraEffectProcFn(aura_blademaster_critical_observer::Handle, EFFECT_0, SPELL_AURA_DUMMY);
    }
};

class BlademasterMasteryLifecycle : public PlayerScript
{
public:
    BlademasterMasteryLifecycle() : PlayerScript("BlademasterMasteryLifecycle",
        { PLAYERHOOK_ON_LOGIN, PLAYERHOOK_ON_PLAYER_RESURRECT, PLAYERHOOK_ON_LEARN_SPELL,
          PLAYERHOOK_ON_FORGOT_SPELL, PLAYERHOOK_ON_TALENTS_RESET, PLAYERHOOK_ON_AFTER_SPEC_SLOT_CHANGED,
          PLAYERHOOK_ON_PLAYER_JUST_DIED, PLAYERHOOK_ON_BEFORE_LOGOUT }) { }

    static void EnsureObserver(Player* player)
    {
        if (player->getClass() == CLASS_BLADEMASTER && player->IsInWorld() && player->IsAlive()
            && !player->HasAura(SPELL_CRITICAL_OBSERVER))
            player->AddAura(SPELL_CRITICAL_OBSERVER, player);
    }

    static void ClearTemporaryEffects(Player* player)
    {
        if (player->getClass() == CLASS_BLADEMASTER)
        {
            player->RemoveAura(SPELL_CRITICAL_WINDOW);
            player->RemoveAura(CONTINUOUS_RHYTHM[0]);
            player->RemoveAura(SPELL_TEMPO_DISCOUNT);
            player->RemoveAura(SPELL_LEAP_DISCOUNT);
        }
    }

    void OnPlayerLogin(Player* player) override { ClearTemporaryEffects(player); EnsureObserver(player); }
    void OnPlayerResurrect(Player* player, float /*health*/, bool& /*sickness*/) override { EnsureObserver(player); }
    void OnPlayerLearnSpell(Player* player, uint32 spell) override
    {
        if (IsTalentSpell(spell))
            ClearTemporaryEffects(player);
        EnsureObserver(player);
    }
    void OnPlayerForgotSpell(Player* player, uint32 spell) override
    {
        if (IsTalentSpell(spell))
            ClearTemporaryEffects(player);
    }
    void OnPlayerTalentsReset(Player* player, bool /*noCost*/) override { ClearTemporaryEffects(player); }
    void OnPlayerAfterSpecSlotChanged(Player* player, uint8 /*slot*/) override
    {
        ClearTemporaryEffects(player);
        EnsureObserver(player);
    }
    void OnPlayerJustDied(Player* player) override { ClearTemporaryEffects(player); }
    void OnPlayerBeforeLogout(Player* player) override { ClearTemporaryEffects(player); }
};

void RegisterMasteryScripts()
{
    new BlademasterTargetModifiers();
    RegisterSpellScriptWithArgs(spell_blademaster_cost_probe, "spell_blademaster_cost_probe");
    RegisterSpellScriptWithArgs(aura_blademaster_critical_observer, "aura_blademaster_critical_observer");
    RegisterSpellScriptWithArgs(spell_blademaster_rhythm, "spell_blademaster_rhythm");
    RegisterSpellScriptWithArgs(aura_blademaster_rhythm, "aura_blademaster_rhythm");
    new BlademasterMasteryLifecycle();
}
}
