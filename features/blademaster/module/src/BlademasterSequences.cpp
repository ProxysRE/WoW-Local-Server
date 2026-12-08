// Local Blademaster implementation. SPDX-License-Identifier: GPL-2.0-or-later
#include "BlademasterCombatData.h"
#include "BlademasterDefense.h"
#include "BlademasterDeceptionData.h"
#include "BlademasterMasteryData.h"
#include "BlademasterCastBudget.h"
#include "BlademasterWeaponAdvantage.h"
#include "BlademasterMastery.h"
#include "ObjectAccessor.h"
#include "Player.h"
#include "Spell.h"
#include "SpellInfo.h"
#include "SpellScript.h"
#include "SpellScriptLoader.h"

#include <cmath>
#include <list>
#include <vector>

namespace Blademaster
{
CastBudget* GetSweepBudget(Player* player, unsigned int spellId)
{
    bool const twin = spellId == TWIN_LUNGE[0] || spellId == SPELL_TWIN_FOLLOWUP;
    if (!player || (!twin && spellId != SPELL_CIRCULAR_SEQUENCE && spellId != SPELL_SWEEP_FOLLOWUP))
        return nullptr;
    auto* context = player->CustomData.Get<SweepContext>(SweepContextKey);
    CastBudget* budget = context ? context->current.get() : nullptr;
    return budget && budget->sequenceSpell == (twin ? TWIN_LUNGE[0] : SPELL_CIRCULAR_SEQUENCE) ? budget : nullptr;
}

CastBudget* GetPersonalCastBudget(Player* player, unsigned int spellId)
{
    if (CastBudget* sweep = GetSweepBudget(player, spellId))
        return sweep;
    auto* context = player ? player->CustomData.Get<AttackContext>(AttackContextKey) : nullptr;
    return context && context->spell == spellId ? context->current.get() : nullptr;
}

class spell_blademaster_sweep : public SpellScript
{
    PrepareSpellScript(spell_blademaster_sweep);
    std::shared_ptr<CastBudget> _budget;
    std::shared_ptr<CastBudget> _previous;
    ObjectGuid _owner;
    bool _area;
    uint32 _followup = SPELL_SWEEP_FOLLOWUP;

public:
    explicit spell_blademaster_sweep(bool area = true) : _area(area) { }
    ~spell_blademaster_sweep() override
    {
        if (Player* player = ObjectAccessor::FindPlayer(_owner))
            if (auto* context = player->CustomData.Get<SweepContext>(SweepContextKey))
                if (context->current == _budget)
                    context->current = _previous;
    }

private:

    void Begin()
    {
        if (Player* player = GetCaster() ? GetCaster()->ToPlayer() : nullptr)
        {
            auto* context = player->CustomData.GetDefault<SweepContext>(SweepContextKey);
            _previous = context->current;
            _owner = player->GetGUID();
            _budget = std::make_shared<CastBudget>();
            _budget->sequenceSpell = GetSpellInfo()->Id;
            _followup = _area ? SPELL_SWEEP_FOLLOWUP : SPELL_TWIN_FOLLOWUP;
            BeginImageCast(player, _budget);
            _budget->weaponBonus = ConsumeWeaponAdvantage(player);
            _budget->masteryBonus = MasteryDamageBonus(player, GetSpellInfo()->Id);
            _budget->defensePenalty = DefenseDamagePenalty(player);
            context->current = _budget;
        }
    }

    bool Validate(SpellInfo const* /*info*/) override
    {
        return ValidateSpellInfo({ SPELL_SWEEP_FOLLOWUP, SPELL_TWIN_FOLLOWUP });
    }

    void Filter(std::list<WorldObject*>& targets)
    {
        Unit* caster = GetCaster();
        if (!caster)
        {
            targets.clear();
            return;
        }
        targets.remove_if([caster](WorldObject* target)
        {
            return !target->IsUnit() || !caster->IsWithinLOSInMap(target)
                || std::fabs(caster->GetPositionZ() - target->GetPositionZ()) > MAX_VERTICAL_DELTA;
        });
        targets.sort([caster](WorldObject* a, WorldObject* b)
        {
            float const left = caster->GetExactDist2d(a);
            float const right = caster->GetExactDist2d(b);
            return left == right ? a->GetGUID() < b->GetGUID() : left < right;
        });
        while (targets.size() > MAX_AREA_TARGETS)
            targets.pop_back();
    }

    void QueueSecond()
    {
        Player* player = GetCaster() ? GetCaster()->ToPlayer() : nullptr;
        if (!player)
            return;
        std::vector<ObjectGuid> targets;
        for (auto const& target : *GetSpell()->GetUniqueTargetInfo())
            targets.push_back(target.targetGUID);
        ObjectGuid const owner = player->GetGUID();
        uint32 const map = player->GetMapId();
        uint32 const instance = player->GetInstanceId();
        auto* context = player->CustomData.GetDefault<SweepContext>(SweepContextKey);
        if (context->current == _budget)
            context->current = _previous;
        auto budget = _budget;
        uint32 const followup = _followup;
        // The player's own event processor dies with the player object. The
        // closure retains GUIDs only, never this SpellScript or live units.
        player->m_Events.AddEventAtOffset([owner, map, instance, targets, budget, followup]()
        {
            Player* caster = ObjectAccessor::FindPlayer(owner);
            if (!caster || !caster->IsInWorld() || !caster->IsAlive()
                || caster->GetMapId() != map || caster->GetInstanceId() != instance)
                return;
            auto* context = caster->CustomData.GetDefault<SweepContext>(SweepContextKey);
            auto previous = context->current;
            context->current = budget;
            for (ObjectGuid const& guid : targets)
                if (Unit* target = ObjectAccessor::GetUnit(*caster, guid))
                    if (target->IsAlive() && caster->IsInCombatWith(target) && caster->IsValidAttackTarget(target)
                        && caster->IsWithinDistInMap(target, 5.0f) && caster->IsWithinLOSInMap(target)
                        && std::fabs(caster->GetPositionZ() - target->GetPositionZ()) <= MAX_VERTICAL_DELTA)
                        caster->CastSpell(target, followup,
                            TriggerCastFlags(TRIGGERED_FULL_MASK & ~TRIGGERED_DISALLOW_PROC_EVENTS));
            FinishImageCast(caster, budget);
            context->current = previous;
        }, Milliseconds(SWEEP_DELAY_MS));
    }

    void Register() override
    {
        OnCast += SpellCastFn(spell_blademaster_sweep::Begin);
        if (_area)
            OnObjectAreaTargetSelect += SpellObjectAreaTargetSelectFn(
                spell_blademaster_sweep::Filter, EFFECT_ALL, TARGET_UNIT_SRC_AREA_ENEMY);
        AfterCast += SpellCastFn(spell_blademaster_sweep::QueueSecond);
    }
};

class spell_blademaster_challenge : public SpellScript
{
    PrepareSpellScript(spell_blademaster_challenge);

    SpellCastResult CheckCast()
    {
        Player* player = GetCaster() ? GetCaster()->ToPlayer() : nullptr;
        return player && player->getClass() == CLASS_BLADEMASTER ? SPELL_CAST_OK : SPELL_FAILED_BAD_TARGETS;
    }

    void Filter(std::list<WorldObject*>& targets)
    {
        Unit* caster = GetCaster();
        targets.remove_if([caster](WorldObject* object)
        {
            Unit* enemy = object->ToUnit();
            if (!caster || !enemy || !enemy->CanHaveThreatList() || !caster->IsWithinLOSInMap(enemy)
                || std::fabs(caster->GetPositionZ() - enemy->GetPositionZ()) > MAX_VERTICAL_DELTA)
                return true;
            if (enemy->IsInCombatWith(caster))
                return false;
            Unit* victim = enemy->GetVictim();
            return !victim || !caster->IsInRaidWith(victim);
        });
    }

    void Register() override
    {
        OnCheckCast += SpellCheckCastFn(spell_blademaster_challenge::CheckCast);
        OnObjectAreaTargetSelect += SpellObjectAreaTargetSelectFn(
            spell_blademaster_challenge::Filter, EFFECT_ALL, TARGET_UNIT_SRC_AREA_ENEMY);
    }
};

void RegisterSequenceScripts()
{
    RegisterSpellScriptWithArgs(spell_blademaster_sweep, "spell_blademaster_sweep");
    RegisterSpellScriptWithArgs(spell_blademaster_sweep, "spell_blademaster_twin_lunge", false);
    RegisterSpellScriptWithArgs(spell_blademaster_challenge, "spell_blademaster_challenge");
}
}
