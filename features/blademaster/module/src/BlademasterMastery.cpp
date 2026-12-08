// Local Blademaster implementation. SPDX-License-Identifier: GPL-2.0-or-later
#include "BlademasterCastBudget.h"
#include "BlademasterCombatData.h"
#include "BlademasterMasteryData.h"
#include "Player.h"
#include "PlayerScript.h"
#include "SpellAuraEffects.h"
#include "SpellInfo.h"
#include "SpellMgr.h"
#include "SpellScript.h"
#include "SpellScriptLoader.h"

namespace Blademaster
{
namespace
{
template<std::size_t N>
int TalentAmount(Player* player, std::array<std::uint32_t, N> const& ranks)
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
            return IsSpecial(spell);
    }
}
}

int MasteryExposureBonus(Player* player)
{
    return TalentAmount(player, MEASURED_LUNGE);
}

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

    static void ClearWindow(Player* player)
    {
        if (player->getClass() == CLASS_BLADEMASTER)
            player->RemoveAura(SPELL_CRITICAL_WINDOW);
    }

    void OnPlayerLogin(Player* player) override { ClearWindow(player); EnsureObserver(player); }
    void OnPlayerResurrect(Player* player, float /*health*/, bool& /*sickness*/) override { EnsureObserver(player); }
    void OnPlayerLearnSpell(Player* player, uint32 spell) override
    {
        if (IsTalentSpell(spell))
            ClearWindow(player);
        EnsureObserver(player);
    }
    void OnPlayerForgotSpell(Player* player, uint32 spell) override
    {
        if (IsTalentSpell(spell))
            ClearWindow(player);
    }
    void OnPlayerTalentsReset(Player* player, bool /*noCost*/) override { ClearWindow(player); }
    void OnPlayerAfterSpecSlotChanged(Player* player, uint8 /*slot*/) override
    {
        ClearWindow(player);
        EnsureObserver(player);
    }
    void OnPlayerJustDied(Player* player) override { ClearWindow(player); }
    void OnPlayerBeforeLogout(Player* player) override { ClearWindow(player); }
};

void RegisterMasteryScripts()
{
    RegisterSpellScriptWithArgs(aura_blademaster_critical_observer, "aura_blademaster_critical_observer");
    new BlademasterMasteryLifecycle();
}
}
