// Local Blademaster implementation. SPDX-License-Identifier: GPL-2.0-or-later

#include "BlademasterCombatData.h"
#include "BlademasterDefense.h"
#include "BlademasterDiversion.h"
#include "BlademasterDeceptionData.h"
#include "BlademasterCastBudget.h"
#include "BlademasterWeaponAdvantage.h"
#include "BlademasterMasteryData.h"
#include "BlademasterMastery.h"
#include "ObjectAccessor.h"
#include "Player.h"
#include "SpellAuraEffects.h"
#include "SpellInfo.h"
#include "SpellScript.h"
#include "SpellScriptLoader.h"

#include <algorithm>
#include <cmath>
#include <iterator>
#include <limits>
#include <list>

namespace Blademaster
{
void RegisterUtilityScripts();
void RegisterSequenceScripts();
void RegisterImageScripts();
void RegisterMovementScripts();
void RegisterMasteryScripts();
void RegisterDeceptionScripts();
void RegisterDefenseScripts();

class spell_blademaster_attack : public SpellScript
{
    PrepareSpellScript(spell_blademaster_attack);

    bool _hit = false;
    int _weaponBonus = 0;
    int _masteryBonus = 0;
    int _defensePenalty = 0;
    std::shared_ptr<CastBudget> _budget;
    std::shared_ptr<CastBudget> _previous;
    unsigned int _previousSpell = 0;
    ObjectGuid _owner;

    void RestoreContext()
    {
        if (!_budget)
            return;
        if (Player* player = ObjectAccessor::FindPlayer(_owner))
            if (auto* context = player->CustomData.Get<AttackContext>(AttackContextKey))
                if (context->current == _budget)
                {
                    context->current = _previous;
                    context->spell = _previousSpell;
                }
    }

public:
    ~spell_blademaster_attack() override { RestoreContext(); }

private:

    void SnapshotAdvantage()
    {
        uint32 const spell = GetSpellInfo()->Id;
        if (spell != SPELL_CIRCULAR_SEQUENCE && spell != SPELL_SWEEP_FOLLOWUP
            && spell != TWIN_LUNGE[0] && spell != SPELL_TWIN_FOLLOWUP)
            if (Player* player = GetCaster() ? GetCaster()->ToPlayer() : nullptr)
            {
                _weaponBonus = ConsumeWeaponAdvantage(player);
                _masteryBonus = MasteryDamageBonus(player, spell);
                _defensePenalty = DefenseDamagePenalty(player);
                auto* context = player->CustomData.GetDefault<AttackContext>(AttackContextKey);
                _owner = player->GetGUID();
                _previous = context->current;
                _previousSpell = context->spell;
                _budget = std::make_shared<CastBudget>();
                BeginImageCast(player, _budget);
                context->current = _budget;
                context->spell = spell;
                if (spell == MOMENT_OF_WEAKNESS[0] || spell == FAN_OF_CUTS[0])
                    player->RemoveAura(SPELL_CRITICAL_WINDOW);
            }
    }

    void FinishImageThreshold()
    {
        FinishImageCast(GetCaster() ? GetCaster()->ToPlayer() : nullptr, _budget);
    }

    void RecordEcho()
    {
        if (_hit && GetHitUnit() && !GetHitUnit()->IsImmunedToDamage(GetCaster(), GetSpellInfo()))
            RecordImageHit(GetCaster() ? GetCaster()->ToPlayer() : nullptr, GetSpellInfo()->Id,
                GetHitUnit()->GetGUID(), GetHitDamage());
    }

    void AdvanceImprint()
    {
        if (_hit)
            AdvanceImageCharges(GetCaster() ? GetCaster()->ToPlayer() : nullptr, GetSpellInfo()->Id);
    }

    void GrantNextDiscount()
    {
        MasteryAfterCast(GetCaster() ? GetCaster()->ToPlayer() : nullptr, GetSpellInfo()->Id);
    }

    bool Validate(SpellInfo const* /*spellInfo*/) override
    {
        return ValidateSpellInfo({ SPELL_EXPOSURE });
    }

    SpellCastResult CheckCast()
    {
        Unit* caster = GetCaster();
        Player* player = caster ? caster->ToPlayer() : nullptr;
        if (!player || player->getClass() != CLASS_BLADEMASTER)
            return SPELL_FAILED_BAD_TARGETS;
        if (GetSpellInfo()->Id == SPELL_CROSS_STRIKE && GetSpellInfo()->ManaCost != CROSS_STRIKE_CLIENT_FLOOR)
            return SPELL_FAILED_SPELL_UNAVAILABLE;

        // Native CheckCast validates energy, equipment, range, facing and cooldowns.
        return SPELL_CAST_OK;
    }

    void HandleDamage()
    {
        if (!_hit || GetHitDamage() <= 0)
            return;

        Unit* target = GetHitUnit();
        Unit* caster = GetCaster();
        if (!target || !caster || target->IsImmunedToDamage(caster, GetSpellInfo()))
            return;

        int bonus = _weaponBonus;
        int mastery = _masteryBonus;
        int penalty = _defensePenalty;
        if (CastBudget* budget = GetSweepBudget(caster->ToPlayer(), GetSpellInfo()->Id))
        {
            bonus = budget->weaponBonus;
            mastery = budget->masteryBonus;
            penalty = budget->defensePenalty;
        }
        if (bonus)
            SetHitDamage(int32(std::min<int64>(int64(GetHitDamage()) * (100 + bonus) / 100,
                std::numeric_limits<int32>::max())));
        if (mastery)
            SetHitDamage(int32(std::min<int64>(int64(GetHitDamage()) * (100 + mastery) / 100,
                std::numeric_limits<int32>::max())));

        if (penalty)
            SetHitDamage(int32(int64(GetHitDamage()) * (100 - penalty) / 100));

        bool const perfect = GetSpellInfo()->Id == PERFECT_CUT[0];
        if (GetSpellInfo()->Id != SPELL_CROSS_STRIKE && !perfect)
            return;

        // Aura lookup/removal always includes its owner. Other Blademasters'
        // exposure effects remain untouched. OnHit precedes armor/crit handling.
        if (!target->GetAura(SPELL_EXPOSURE, caster->GetGUID()))
            return;

        uint32 const exposureBonus = perfect ? PERFECT_EXPOSURE_BONUS_PERCENT
            : CROSS_STRIKE_BONUS_PERCENT + uint32(MasteryCrossBonus(caster->ToPlayer()));
        int64 const damage = int64(GetHitDamage()) * (100 + exposureBonus) / 100;
        SetHitDamage(int32(std::min<int64>(damage, std::numeric_limits<int32>::max())));
        target->RemoveAura(SPELL_EXPOSURE, caster->GetGUID());
    }

    void BeforeTarget(SpellMissInfo miss)
    {
        _hit = miss == SPELL_MISS_NONE;
    }

    void HandleExposure()
    {
        // AfterHit is not called for a miss/dodge/parry/immune outcome. Adding
        // the marker directly avoids rolling a second, independent spell hit.
        if (GetSpellInfo()->Id != SPELL_REVEALING_LUNGE)
            return;

        Unit* target = GetHitUnit();
        Unit* caster = GetCaster();
        if (caster && target && target->IsAlive() && !target->IsImmunedToDamage(caster, GetSpellInfo()))
            if (Aura* aura = caster->AddAura(SPELL_EXPOSURE, target))
            {
                int32 const duration = aura->GetSpellInfo()->GetDuration() + MasteryExposureBonus(caster->ToPlayer());
                aura->SetMaxDuration(duration);
                aura->SetDuration(duration);
            }
    }

    void Register() override
    {
        OnCheckCast += SpellCheckCastFn(spell_blademaster_attack::CheckCast);
        OnCast += SpellCastFn(spell_blademaster_attack::SnapshotAdvantage);
        AfterCast += SpellCastFn(spell_blademaster_attack::FinishImageThreshold);
        AfterCast += SpellCastFn(spell_blademaster_attack::RestoreContext);
        AfterCast += SpellCastFn(spell_blademaster_attack::GrantNextDiscount);
        BeforeHit += BeforeSpellHitFn(spell_blademaster_attack::BeforeTarget);
        OnHit += SpellHitFn(spell_blademaster_attack::HandleDamage);
        OnHit += SpellHitFn(spell_blademaster_attack::RecordEcho);
        AfterHit += SpellHitFn(spell_blademaster_attack::AdvanceImprint);
        AfterHit += SpellHitFn(spell_blademaster_attack::HandleExposure);
    }
};

class spell_blademaster_area : public SpellScript
{
    PrepareSpellScript(spell_blademaster_area);

public:
    explicit spell_blademaster_area(Targets target) : _target(target) { }

private:
    Targets _target;

    void FilterTargets(std::list<WorldObject*>& targets)
    {
        Unit* caster = GetCaster();
        if (!caster)
        {
            targets.clear();
            return;
        }

        bool const line = GetSpellInfo()->Id == SPELL_PIERCING_BLADE;
        bool const circle = GetSpellInfo()->Id == REPLY_CIRCLE[0];
        targets.remove_if([caster, line, circle](WorldObject* object)
        {
            Unit* target = object->ToUnit();
            if (!target || !caster->IsWithinLOSInMap(target))
                return true;

            // Avoid pulling enemies on another floor despite a shared 2D radius.
            if (std::fabs(caster->GetPositionZ() - target->GetPositionZ()) > MAX_VERTICAL_DELTA)
                return true;

            if (line)
                return !caster->HasInLine(target, LINE_HALF_WIDTH);

            return !circle && !caster->isInFront(target, float(M_PI / 2.0));
        });
        targets.sort([caster](WorldObject* left, WorldObject* right)
        {
            float const leftDistance = caster->GetExactDist2d(left);
            float const rightDistance = caster->GetExactDist2d(right);
            if (leftDistance != rightDistance)
                return leftDistance < rightDistance;

            return left->GetGUID() < right->GetGUID();
        });
        uint32 const cap = MAX_AREA_TARGETS + (GetSpellInfo()->Id == SPELL_BROAD_ARC
            ? MasteryArcTargetBonus(caster->ToPlayer()) : 0);
        if (targets.size() > cap)
        {
            auto end = targets.begin();
            std::advance(end, cap);
            targets.erase(end, targets.end());
        }
    }

    void Register() override
    {
        OnObjectAreaTargetSelect += SpellObjectAreaTargetSelectFn(
            spell_blademaster_area::FilterTargets, EFFECT_ALL, _target);
    }
};

class spell_blademaster_focus : public SpellScript
{
    PrepareSpellScript(spell_blademaster_focus);

    SpellCastResult CheckCast()
    {
        Unit* caster = GetCaster();
        Player* player = caster ? caster->ToPlayer() : nullptr;
        if (!player || player->getClass() != CLASS_BLADEMASTER || player->getPowerType() != POWER_ENERGY)
            return SPELL_FAILED_BAD_TARGETS;

        return SPELL_CAST_OK;
    }

    void Enhance(SpellEffIndex /*index*/)
    {
        Player* player = GetCaster() ? GetCaster()->ToPlayer() : nullptr;
        if (!player || player->getClass() != CLASS_BLADEMASTER || SnapshotActiveImages(player).empty())
            return;
        for (auto it = PRESERVE_ENERGY.rbegin(); it != PRESERVE_ENERGY.rend(); ++it)
            if (AuraEffect* effect = player->GetAuraEffect(*it, EFFECT_0))
            {
                SetEffectValue(GetEffectValue() + std::max(0, effect->GetAmount()));
                break;
            }
    }

    void Register() override
    {
        // Native SPELL_EFFECT_ENERGIZE clamps to max energy and logs the actual gain.
        OnCheckCast += SpellCheckCastFn(spell_blademaster_focus::CheckCast);
        OnEffectHitTarget += SpellEffectFn(spell_blademaster_focus::Enhance, EFFECT_0, SPELL_EFFECT_ENERGIZE);
    }
};
}

void Addmod_blademasterScripts()
{
    Blademaster::RegisterUtilityScripts();
    Blademaster::RegisterSequenceScripts();
    Blademaster::RegisterImageScripts();
    Blademaster::RegisterDeceptionScripts();
    Blademaster::RegisterDefenseScripts();
    Blademaster::RegisterDiversionScripts();
    Blademaster::RegisterMovementScripts();
    Blademaster::RegisterWeaponAdvantageScripts();
    Blademaster::RegisterMasteryScripts();
    RegisterSpellScriptWithArgs(Blademaster::spell_blademaster_attack, "spell_blademaster_attack");
    RegisterSpellScriptWithArgs(Blademaster::spell_blademaster_focus, "spell_blademaster_focus");
    RegisterSpellScriptWithArgs(Blademaster::spell_blademaster_area, "spell_blademaster_cone",
        TARGET_UNIT_CONE_ENEMY_24);
    RegisterSpellScriptWithArgs(Blademaster::spell_blademaster_area, "spell_blademaster_line",
        TARGET_UNIT_SRC_AREA_ENEMY);
    RegisterSpellScriptWithArgs(Blademaster::spell_blademaster_area, "spell_blademaster_circle",
        TARGET_UNIT_SRC_AREA_ENEMY);
}
