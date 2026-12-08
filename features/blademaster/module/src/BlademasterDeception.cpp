// Local Blademaster implementation. SPDX-License-Identifier: GPL-2.0-or-later
#include "BlademasterCastBudget.h"
#include "BlademasterCombatData.h"
#include "BlademasterDeceptionData.h"
#include "BlademasterMasteryData.h"
#include "ObjectAccessor.h"
#include "Player.h"
#include "PlayerScript.h"
#include "Random.h"
#include "Spell.h"
#include "SpellAuraEffects.h"
#include "SpellInfo.h"
#include "SpellScript.h"
#include "SpellScriptLoader.h"

#include <algorithm>
#include <limits>

namespace Blademaster
{
namespace
{
struct ImprintState : DataMap::Base
{
    uint32 outsideCombat = 0;
    uint64 generation = 0;
};
constexpr char ImprintStateKey[] = "Blademaster.Imprint";

template<std::size_t N>
int TalentValue(Player* player, std::array<std::uint32_t, N> const& ranks)
{
    for (auto it = ranks.rbegin(); it != ranks.rend(); ++it)
        if (AuraEffect* effect = player->GetAuraEffect(*it, EFFECT_0))
            return effect->GetAmount();
    return 0;
}

bool HasImprint(Player* player)
{
    return player && player->getClass() == CLASS_BLADEMASTER && player->IsInWorld()
        && player->IsAlive() && TalentValue(player, MOVEMENT_IMPRINT) > 0;
}
}

void BeginImageCast(Player* player, std::shared_ptr<CastBudget> const& budget)
{
    if (!HasImprint(player) || !budget)
        return;
    budget->imprintGeneration = player->CustomData.GetDefault<ImprintState>(ImprintStateKey)->generation;
    budget->imprintGenerationCaptured = true;
    budget->activePercent = uint32(std::max(0, TalentValue(player, JOINT_ASSAULT)));
    if (budget->activePercent)
        budget->activePercent += uint32(std::max(0, TalentValue(player, MASTER_OF_REFLECTIONS)));
    if (budget->activePercent)
        budget->activeImages = SnapshotActiveImages(player);
    if (AuraEffect* effect = player->GetAuraEffect(PREPARED_STRIKE[0], EFFECT_0))
    {
        budget->preparedBonus = uint32(std::max(0, effect->GetAmount()));
        player->RemoveAura(PREPARED_STRIKE[0]);
    }
}

void RecordImageHit(Player* player, unsigned int spell, ObjectGuid target, std::int32_t damage)
{
    if (!HasImprint(player) || damage <= 0)
        return;
    CastBudget* budget = GetPersonalCastBudget(player, spell);
    if (!budget || budget->echo->hits.size() >= MAX_REPLAY_HITS)
        return;
    auto* state = player->CustomData.GetDefault<ImprintState>(ImprintStateKey);
    if (!budget->imprintGenerationCaptured || budget->imprintGeneration != state->generation)
        return;
    // Capture once AFTER personal bonuses/exposure, BEFORE armor/crit/absorb.
    // The repeat will bypass a second done/taken bonus calculation, not armor.
    budget->echo->singleTarget = spell != SPELL_BROAD_ARC && spell != SPELL_CIRCULAR_SEQUENCE
        && spell != SPELL_SWEEP_FOLLOWUP && spell != SPELL_PIERCING_BLADE
        && spell != FAN_OF_CUTS[0] && spell != REPLY_CIRCLE[0];
    budget->echo->range = spell == SPELL_THROWN_BLADE ? 25.0f : (spell == SPELL_PIERCING_BLADE ? 12.0f : 5.0f);
    budget->echo->hits.push_back({ target, damage, spell == SPELL_SWEEP_FOLLOWUP || spell == SPELL_TWIN_FOLLOWUP });
}

void AdvanceImageCharges(Player* player, unsigned int spell)
{
    if (!HasImprint(player))
        return;
    CastBudget* budget = GetPersonalCastBudget(player, spell);
    if (!budget || budget->imprintConsumed || budget->echo->hits.empty())
        return;
    auto* state = player->CustomData.GetDefault<ImprintState>(ImprintStateKey);
    if (!budget->imprintGenerationCaptured || budget->imprintGeneration != state->generation)
        return;
    budget->imprintConsumed = true;
    state->outsideCombat = 0;
    Aura* aura = player->GetAura(SPELL_MOVEMENT_CHARGES);
    uint32 const count = aura ? aura->GetStackAmount() : 0;
    if (count + 1 >= IMPRINT_THRESHOLD)
    {
        player->RemoveAura(SPELL_MOVEMENT_CHARGES);
        budget->imprintSummon = true;
        if (spell == RESONANT_STRIKE[0])
            budget->passiveBonus = FINISHER_ECHO_BONUS;
    }
    else if (!aura)
        player->AddAura(SPELL_MOVEMENT_CHARGES, player);
    else
        aura->SetStackAmount(uint8(count + 1));
}

void FinishImageCast(Player* player, std::shared_ptr<CastBudget> const& budget)
{
    if (!HasImprint(player) || !budget || budget->echoQueued || budget->echo->hits.empty())
        return;
    budget->echoQueued = true;
    auto* state = player->CustomData.Get<ImprintState>(ImprintStateKey);
    if (!state || !budget->imprintGenerationCaptured || state->generation != budget->imprintGeneration)
        return;
    ObjectGuid const owner = player->GetGUID();
    uint32 const map = player->GetMapId();
    uint32 const instance = player->GetInstanceId();
    uint64 const generation = budget->imprintGeneration;
    auto packet = std::make_shared<EchoPacket>(*budget->echo);
    bool const summon = budget->imprintSummon;
    uint32 const singleBonus = packet->singleTarget ? uint32(std::max(0, TalentValue(player, UNIFIED_STRIKE))) : 0;
    uint32 const passiveBonus = budget->passiveBonus + budget->preparedBonus + singleBonus;
    uint32 const doubleChance = uint32(std::max(0, TalentValue(player, DOUBLE_ECHO)));
    uint32 const activePercent = budget->activePercent ?
        std::min(ACTIVE_REPEAT_CAP, budget->activePercent + budget->preparedBonus + singleBonus) : 0;
    auto images = budget->activeImages;
    // Queue beyond the original damage, with only immutable snapshots and GUIDs.
    player->m_Events.AddEventAtOffset([owner, map, instance, generation, packet,
        summon, passiveBonus, doubleChance, activePercent, images]()
    {
        Player* player = ObjectAccessor::FindPlayer(owner);
        if (!HasImprint(player) || player->GetMapId() != map || player->GetInstanceId() != instance)
            return;
        auto* state = player->CustomData.Get<ImprintState>(ImprintStateKey);
        if (!state || state->generation != generation)
            return;
        if (summon)
        {
            uint32 const percent = uint32(TalentValue(player, MOVEMENT_IMPRINT)) + passiveBonus;
            if (CreatePassiveImage(player, packet, percent) && doubleChance && roll_chance_i(doubleChance))
                CreatePassiveImage(player, packet, percent);
        }
        if (activePercent)
            RepeatActiveImages(player, images, packet, activePercent);
    }, Milliseconds(1));
}

class spell_blademaster_prepared_strike : public SpellScript
{
    PrepareSpellScript(spell_blademaster_prepared_strike);
    SpellCastResult CheckCast()
    {
        Player* player = GetCaster() ? GetCaster()->ToPlayer() : nullptr;
        return player && player->getClass() == CLASS_BLADEMASTER && player->getPowerType() == POWER_ENERGY
            ? SPELL_CAST_OK : SPELL_FAILED_BAD_TARGETS;
    }
    void Register() override
    {
        OnCheckCast += SpellCheckCastFn(spell_blademaster_prepared_strike::CheckCast);
    }
};

class spell_blademaster_image_replay : public SpellScript
{
    PrepareSpellScript(spell_blademaster_image_replay);
    bool _hit = false;
    void BeforeTarget(SpellMissInfo miss) { _hit = miss == SPELL_MISS_NONE; }
    SpellCastResult CheckCast()
    {
        Unit* caster = GetCaster();
        Unit* owner = caster ? caster->GetOwner() : nullptr;
        Player* player = owner ? owner->ToPlayer() : nullptr;
        Unit* target = GetExplTargetUnit();
        return caster && caster->GetEntry() == NPC_IMAGE && HasImprint(player) && target
            && target->IsAlive() && player->IsInCombatWith(target) && player->IsValidAttackTarget(target)
            ? SPELL_CAST_OK : SPELL_FAILED_BAD_TARGETS;
    }
    void Damage()
    {
        if (!_hit)
            return;
        // DiceSides=1 and CastCustomSpell stores value-1. Set the snapshot back
        // after EffectSchoolDMG's usual done/taken bonuses, exactly once.
        int32 const value = GetSpell()->GetSpellValue()->EffectBasePoints[EFFECT_0];
        SetHitDamage(value < std::numeric_limits<int32>::max() ? std::max(0, value + 1) : value);
    }
    void Register() override
    {
        OnCheckCast += SpellCheckCastFn(spell_blademaster_image_replay::CheckCast);
        BeforeHit += BeforeSpellHitFn(spell_blademaster_image_replay::BeforeTarget);
        OnHit += SpellHitFn(spell_blademaster_image_replay::Damage);
    }
};

class BlademasterDeceptionLifecycle : public PlayerScript
{
public:
    BlademasterDeceptionLifecycle() : PlayerScript("BlademasterDeceptionLifecycle",
        { PLAYERHOOK_ON_UPDATE, PLAYERHOOK_ON_LOGIN, PLAYERHOOK_ON_LEARN_SPELL,
          PLAYERHOOK_ON_FORGOT_SPELL, PLAYERHOOK_ON_TALENTS_RESET, PLAYERHOOK_ON_AFTER_SPEC_SLOT_CHANGED,
          PLAYERHOOK_ON_PLAYER_JUST_DIED, PLAYERHOOK_ON_BEFORE_LOGOUT, PLAYERHOOK_ON_MAP_CHANGED,
          PLAYERHOOK_ON_AFTER_UPDATE_ATTACK_POWER_AND_DAMAGE }) { }

    static void Clear(Player* player)
    {
        if (player->getClass() != CLASS_BLADEMASTER)
            return;
        auto* state = player->CustomData.GetDefault<ImprintState>(ImprintStateKey);
        ++state->generation;
        state->outsideCombat = 0;
        player->RemoveAura(SPELL_MOVEMENT_CHARGES);
        player->RemoveAura(PREPARED_STRIKE[0]);
        player->RemoveAura(SPELL_WINDOW_COST);
        player->RemoveAura(SPELL_PASSIVE_IMAGES);
        player->RemoveAura(SPELL_MIRROR_IMAGES);
    }
    void OnPlayerUpdate(Player* player, uint32 diff) override
    {
        auto* state = player->CustomData.Get<ImprintState>(ImprintStateKey);
        if (!state || !player->HasAura(SPELL_MOVEMENT_CHARGES))
            return;
        if (player->IsInCombat())
            state->outsideCombat = 0;
        else if (diff >= IMPRINT_GRACE_MS - state->outsideCombat)
        {
            state->outsideCombat = 0;
            player->RemoveAura(SPELL_MOVEMENT_CHARGES);
        }
        else
            state->outsideCombat += diff;
    }
    void OnPlayerAfterUpdateAttackPowerAndDamage(Player* player, float& /*level*/, float& /*base*/,
        float& bonus, float& /*multiplier*/, bool ranged) override
    {
        if (ranged || player->getClass() != CLASS_BLADEMASTER)
            return;
        // The native stat loop adds every aura268 individually. Remove only the
        // overlap of our two talent sets; retain unrelated stat/AP buffs intact.
        int sum = 0;
        int highest = 0;
        for (AuraEffect const* effect : player->GetAuraEffectsByType(SPELL_AURA_MOD_ATTACK_POWER_OF_STAT_PERCENT))
        {
            uint32 const id = effect->GetId();
            if (effect->GetMiscValue() != STAT_AGILITY
                || (std::find(AGILE_STRENGTH.begin(), AGILE_STRENGTH.end(), id) == AGILE_STRENGTH.end()
                    && std::find(LIGHT_BLADE.begin(), LIGHT_BLADE.end(), id) == LIGHT_BLADE.end()))
                continue;
            int const amount = std::max(0, effect->GetAmount());
            sum += amount;
            highest = std::max(highest, amount);
        }
        bonus -= player->GetStat(STAT_AGILITY) * float(sum - highest) / 100.0f;
    }
    void OnPlayerLogin(Player* player) override { Clear(player); }
    void OnPlayerLearnSpell(Player* player, uint32 spell) override
    {
        if (spell >= 901100 && spell <= 901234)
            Clear(player);
    }
    void OnPlayerForgotSpell(Player* player, uint32 spell) override
    {
        if (spell >= 901100 && spell <= 901234)
            Clear(player);
    }
    void OnPlayerTalentsReset(Player* player, bool /*noCost*/) override { Clear(player); }
    void OnPlayerAfterSpecSlotChanged(Player* player, uint8 /*slot*/) override { Clear(player); }
    void OnPlayerJustDied(Player* player) override { Clear(player); }
    void OnPlayerBeforeLogout(Player* player) override { Clear(player); }
    void OnPlayerMapChanged(Player* player) override { Clear(player); }
};

void RegisterDeceptionScripts()
{
    RegisterSpellScriptWithArgs(spell_blademaster_prepared_strike, "spell_blademaster_prepared_strike");
    RegisterSpellScriptWithArgs(spell_blademaster_image_replay, "spell_blademaster_image_replay");
    new BlademasterDeceptionLifecycle();
}
}
