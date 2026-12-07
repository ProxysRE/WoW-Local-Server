// Local Blademaster implementation. SPDX-License-Identifier: GPL-2.0-or-later

#include "BlademasterCombatData.h"
#include "ObjectAccessor.h"
#include "Player.h"
#include "PlayerScript.h"
#include "SpellAuraEffects.h"
#include "SpellInfo.h"
#include "SpellScript.h"
#include "SpellScriptLoader.h"
#include "ThreatManager.h"

#include <algorithm>
#include <limits>
#include <vector>

namespace Blademaster
{
class spell_blademaster_utility : public SpellScript
{
    PrepareSpellScript(spell_blademaster_utility);

    SpellCastResult CheckCast()
    {
        Unit* caster = GetCaster();
        Player* player = caster ? caster->ToPlayer() : nullptr;
        if (!player || player->getClass() != CLASS_BLADEMASTER || player->getPowerType() != POWER_ENERGY)
            return SPELL_FAILED_BAD_TARGETS;

        uint32 const spell = GetSpellInfo()->Id;
        if ((spell == SPELL_WINDWALK || spell == SPELL_GATHER_STRENGTH) && player->IsInCombat())
            return SPELL_FAILED_AFFECTING_COMBAT;

        // A refresh would grant the temporary health reserve again. The cooldown
        // normally prevents it, but explicitly reject recasts while it exists.
        if (spell == SPELL_PERSISTENCE && player->HasAura(SPELL_PERSISTENCE))
            return SPELL_FAILED_AURA_BOUNCED;

        if (spell == SPELL_DISTRACTING_LUNGE)
        {
            Unit* target = GetExplTargetUnit();
            if (!target || !target->CanHaveThreatList())
                return SPELL_FAILED_BAD_TARGETS;
        }

        return SPELL_CAST_OK;
    }

    void Register() override
    {
        OnCheckCast += SpellCheckCastFn(spell_blademaster_utility::CheckCast);
    }
};

class aura_blademaster_reserve : public AuraScript
{
    PrepareAuraScript(aura_blademaster_reserve);

    void CalculateReserve(AuraEffect const* /*effect*/, int32& amount, bool& canBeRecalculated)
    {
        canBeRecalculated = false;
        Unit* target = GetUnitOwner();
        if (!target || !target->IsAlive())
        {
            amount = 0;
            return;
        }

        uint64 const reserve = uint64(target->GetMaxHealth()) * uint32(std::clamp(amount, 0, 100)) / 100;
        amount = int32(std::min<uint64>(reserve, std::numeric_limits<int32>::max()));
        // Aura 34 itself adds current+maximum health on apply and removes the
        // fixed amount on expiration/cancellation, leaving living units at >=1 HP.
    }

    void Register() override
    {
        DoEffectCalcAmount += AuraEffectCalcAmountFn(
            aura_blademaster_reserve::CalculateReserve, EFFECT_0, SPELL_AURA_MOD_INCREASE_HEALTH);
    }
};

class aura_blademaster_recovery : public AuraScript
{
    PrepareAuraScript(aura_blademaster_recovery);

    void CheckCombat(AuraEffect const* /*effect*/)
    {
        Unit* target = GetTarget();
        if (!target || !target->IsInCombat())
            return;

        PreventDefaultAction();
        target->InterruptNonMeleeSpells(false, SPELL_GATHER_STRENGTH);
        target->RemoveAura(SPELL_GATHER_STRENGTH);
    }

    void Register() override
    {
        OnEffectPeriodic += AuraEffectPeriodicFn(
            aura_blademaster_recovery::CheckCombat, EFFECT_0, SPELL_AURA_OBS_MOD_HEALTH);
    }
};

class spell_blademaster_threat_drop : public SpellScript
{
    PrepareSpellScript(spell_blademaster_threat_drop);

    void ReduceThreat(SpellEffIndex /*index*/)
    {
        Unit* caster = GetCaster();
        if (!caster || caster->getClass() != CLASS_BLADEMASTER)
            return;

        // Updating a reference can invalidate threat iterators. Snapshot only
        // GUIDs and resolve each creature when processing it; never retain units.
        std::vector<ObjectGuid> enemies;
        for (auto const& entry : caster->GetThreatMgr().GetThreatenedByMeList())
            enemies.push_back(entry.first);

        for (ObjectGuid const& guid : enemies)
            if (Unit* enemy = ObjectAccessor::GetUnit(*caster, guid))
                enemy->GetThreatMgr().ModifyThreatByPercent(caster, -THREAT_REDUCTION_PERCENT);
    }

    void Register() override
    {
        OnEffectHitTarget += SpellEffectFn(spell_blademaster_threat_drop::ReduceThreat, EFFECT_0, SPELL_EFFECT_DUMMY);
    }
};

class BlademasterCombatEntry : public PlayerScript
{
public:
    BlademasterCombatEntry() : PlayerScript("BlademasterCombatEntry", { PLAYERHOOK_ON_PLAYER_ENTER_COMBAT }) { }

    void OnPlayerEnterCombat(Player* player, Unit* /*enemy*/) override
    {
        if (player->getClass() != CLASS_BLADEMASTER)
            return;

        player->RemoveAura(SPELL_WINDWALK);
        player->InterruptNonMeleeSpells(false, SPELL_GATHER_STRENGTH);
        player->RemoveAura(SPELL_GATHER_STRENGTH);
    }
};

void RegisterUtilityScripts()
{
    RegisterSpellScriptWithArgs(spell_blademaster_utility, "spell_blademaster_utility");
    RegisterSpellScriptWithArgs(aura_blademaster_reserve, "aura_blademaster_reserve");
    RegisterSpellScriptWithArgs(aura_blademaster_recovery, "aura_blademaster_recovery");
    RegisterSpellScriptWithArgs(spell_blademaster_threat_drop, "spell_blademaster_threat_drop");
    new BlademasterCombatEntry();
}
}
