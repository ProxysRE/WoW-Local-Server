// Local Blademaster implementation. SPDX-License-Identifier: GPL-2.0-or-later
#include "BlademasterCombatData.h"
#include "BlademasterDeception.h"
#include "BlademasterDeceptionData.h"
#include "BlademasterDefense.h"
#include "BlademasterDefenseData.h"
#include "BlademasterDiversion.h"
#include "BlademasterMasteryData.h"
#include "ObjectAccessor.h"
#include "CreatureScript.h"
#include "Item.h"
#include "Map.h"
#include "MotionMaster.h"
#include "ObjectMgr.h"
#include "Player.h"
#include "PlayerScript.h"
#include "ScriptedCreature.h"
#include "SpellAuraEffects.h"
#include "SpellInfo.h"
#include "SpellScript.h"
#include "SpellScriptLoader.h"
#include "TemporarySummon.h"
#include "ThreatManager.h"

#include <algorithm>
#include <array>
#include <cmath>
#include <deque>
#include <limits>
#include <utility>
#include <vector>

namespace Blademaster
{
enum class ImageGroup : uint32 { Active, Passive };

struct ImageState : DataMap::Base
{
    std::array<std::vector<ObjectGuid>, 2> groups;
};

struct ImageReplayRequest
{
    std::shared_ptr<EchoPacket> packet;
    uint32 percent = 0;
};

struct ImageRepeatState : DataMap::Base
{
    std::shared_ptr<EchoPacket> packet;
    uint32 percent = 0;
    uint32 inFlight = 0;
    std::deque<ImageReplayRequest> pending;
};
constexpr char ImageRepeatKey[] = "Blademaster.ImageRepeat";

static constexpr char ImageStateKey[] = "Blademaster.Images";

template<std::size_t N>
int ImageTalent(Player* owner, std::array<std::uint32_t, N> const& ranks)
{
    for (auto it = ranks.rbegin(); it != ranks.rend(); ++it)
        if (AuraEffect* effect = owner->GetAuraEffect(*it, EFFECT_0))
            return std::max(0, effect->GetAmount());
    return 0;
}

bool ImageTemplateAvailable()
{
    CreatureTemplate const* data = sObjectMgr->GetCreatureTemplate(NPC_IMAGE);
    uint32 const script = sObjectMgr->GetScriptId("npc_blademaster_image");
    return data && script && data->ScriptID == script;
}

uint32 GroupAura(ImageGroup group)
{
    return group == ImageGroup::Active ? SPELL_MIRROR_IMAGES : SPELL_PASSIVE_IMAGES;
}

void ClearImages(Player* owner, ImageGroup group)
{
    if (group == ImageGroup::Active)
        EndDefensiveDiversion(owner);
    ImageState* state = owner->CustomData.Get<ImageState>(ImageStateKey);
    if (!state)
        return;
    // Clear the owned collection before despawning: removal callbacks may re-enter.
    auto guids = std::move(state->groups[uint32(group)]);
    state->groups[uint32(group)].clear();
    Map* map = owner->FindMap();
    if (!map)
        return;
    for (ObjectGuid const& guid : guids)
        if (Creature* image = map->GetCreature(guid))
            if (image->GetEntry() == NPC_IMAGE && image->GetOwnerGUID() == owner->GetGUID())
            {
                image->AI()->SetData(DATA_DISMISSED, 1);
                image->DespawnOrUnsummon();
            }
}

void SyncImages(Player* owner, ImageGroup group)
{
    ImageState* state = owner->CustomData.Get<ImageState>(ImageStateKey);
    if (!state)
        return;
    auto& guids = state->groups[uint32(group)];
    uint32 remaining = 0;
    guids.erase(std::remove_if(guids.begin(), guids.end(), [owner, &remaining](ObjectGuid const& guid)
    {
        Creature* creature = owner->GetMap()->GetCreature(guid);
        if (!creature || !creature->IsAlive() || creature->GetEntry() != NPC_IMAGE
            || creature->GetOwnerGUID() != owner->GetGUID())
            return true;
        TempSummon* image = creature->ToTempSummon();
        if (!image)
            return true;
        remaining = std::max(remaining, image->GetTimer());
        return false;
    }), guids.end());
    if (guids.empty())
    {
        owner->RemoveAura(GroupAura(group));
        return;
    }
    if (Aura* aura = owner->GetAura(GroupAura(group)))
    {
        if (aura->GetStackAmount() != guids.size())
            aura->SetStackAmount(uint8(guids.size()));
        aura->SetMaxDuration(std::max(aura->GetMaxDuration(), int32(remaining)));
        aura->SetDuration(int32(remaining));
    }
}

std::vector<ObjectGuid> SnapshotActiveImages(Player* owner)
{
    if (!owner || !owner->IsInWorld())
        return {};
    SyncImages(owner, ImageGroup::Active);
    ImageState* state = owner->CustomData.Get<ImageState>(ImageStateKey);
    return state ? state->groups[uint32(ImageGroup::Active)] : std::vector<ObjectGuid>{};
}

void RepeatActiveImages(Player* owner, std::vector<ObjectGuid> const& images,
    std::shared_ptr<EchoPacket> const& packet, unsigned int percent)
{
    if (!owner || !owner->IsInWorld() || !packet || packet->hits.empty() || !owner->HasAura(SPELL_MIRROR_IMAGES))
        return;
    ImageState* state = owner->CustomData.Get<ImageState>(ImageStateKey);
    if (!state)
        return;
    auto const& current = state->groups[uint32(ImageGroup::Active)];
    for (ObjectGuid const& guid : images)
    {
        if (std::find(current.begin(), current.end(), guid) == current.end())
            continue;
        Creature* image = owner->GetMap()->GetCreature(guid);
        if (!image || !image->IsAlive() || image->GetEntry() != NPC_IMAGE || image->GetOwnerGUID() != owner->GetGUID())
            continue;
        if (image->AI()->GetData(DATA_DEFENSIVE))
            continue;
        auto* repeat = image->CustomData.GetDefault<ImageRepeatState>(ImageRepeatKey);
        if (repeat->pending.size() + repeat->inFlight < ACTIVE_REPLAY_QUEUE_CAP)
            repeat->pending.push_back({ packet, std::min<uint32>(percent, ACTIVE_REPEAT_CAP) });
    }
}

TempSummon* CreateImage(Player* owner, ImageGroup group, uint32 lifetime, float angle)
{
    if (!ImageTemplateAvailable())
        return nullptr;
    float x, y, z;
    if (!owner->GetClosePoint(x, y, z, owner->GetObjectSize(), 1.0f, angle)
        || !owner->IsWithinLOS(x, y, z) || std::fabs(z - owner->GetPositionZ()) > MAX_VERTICAL_DELTA)
        return nullptr;
    TempSummon* image = owner->SummonCreature(NPC_IMAGE, x, y, z, owner->GetOrientation(),
        TEMPSUMMON_TIMED_OR_DEAD_DESPAWN, lifetime);
    if (!image)
        return nullptr;
    image->AI()->SetData(DATA_IMAGE_GROUP, uint32(group));
    auto* state = owner->CustomData.GetDefault<ImageState>(ImageStateKey);
    state->groups[uint32(group)].push_back(image->GetGUID());
    return image;
}

bool CreatePassiveImage(Player* owner, std::shared_ptr<EchoPacket> const& packet, unsigned int percent)
{
    if (!packet || packet->hits.empty() || !owner || !owner->IsAlive() || !owner->IsInWorld()
        || owner->getClass() != CLASS_BLADEMASTER)
        return false;
    SyncImages(owner, ImageGroup::Passive);
    auto* state = owner->CustomData.GetDefault<ImageState>(ImageStateKey);
    auto& guids = state->groups[uint32(ImageGroup::Passive)];
    while (guids.size() >= PASSIVE_IMAGE_CAP)
    {
        ObjectGuid const oldest = guids.front();
        guids.erase(guids.begin());
        if (Creature* image = owner->GetMap()->GetCreature(oldest))
            if (image->GetEntry() == NPC_IMAGE && image->GetOwnerGUID() == owner->GetGUID())
            {
                image->AI()->SetData(DATA_DISMISSED, 1);
                image->DespawnOrUnsummon();
            }
    }
    uint32 lifetime = PASSIVE_IMAGE_LIFETIME_MS;
    for (auto it = LINGERING_SILHOUETTE.rbegin(); it != LINGERING_SILHOUETTE.rend(); ++it)
        if (AuraEffect* effect = owner->GetAuraEffect(*it, EFFECT_0))
        {
            lifetime += uint32(std::max(0, effect->GetAmount()));
            break;
        }
    TempSummon* image = CreateImage(owner, ImageGroup::Passive, lifetime, 0.0f);
    if (!image)
    {
        SyncImages(owner, ImageGroup::Passive);
        return false;
    }
    auto* repeat = image->CustomData.GetDefault<ImageRepeatState>(ImageRepeatKey);
    repeat->packet = packet;
    for (auto it = SHORT_ECHO.rbegin(); it != SHORT_ECHO.rend(); ++it)
        if (AuraEffect* effect = owner->GetAuraEffect(*it, EFFECT_0))
        {
            percent += uint32(std::max(0, effect->GetAmount()));
            break;
        }
    repeat->percent = std::min<uint32>(percent, PASSIVE_REPEAT_CAP);
    if (!owner->HasAura(SPELL_PASSIVE_IMAGES) && !owner->AddAura(SPELL_PASSIVE_IMAGES, owner))
    {
        ClearImages(owner, ImageGroup::Passive);
        return false;
    }
    SyncImages(owner, ImageGroup::Passive);
    return true;
}

class spell_blademaster_image_cast : public SpellScript
{
    PrepareSpellScript(spell_blademaster_image_cast);

    bool Validate(SpellInfo const* /*info*/) override
    {
        return ValidateSpellInfo({ SPELL_IMAGE_APPEARANCE, SPELL_PASSIVE_IMAGES });
    }

    SpellCastResult CheckCast()
    {
        Player* owner = GetCaster() ? GetCaster()->ToPlayer() : nullptr;
        if (!owner || owner->getClass() != CLASS_BLADEMASTER || !ImageTemplateAvailable())
            return SPELL_FAILED_BAD_TARGETS;
        return owner->HasAura(SPELL_MIRROR_IMAGES) ? SPELL_FAILED_AURA_BOUNCED : SPELL_CAST_OK;
    }

    void Register() override
    {
        OnCheckCast += SpellCheckCastFn(spell_blademaster_image_cast::CheckCast);
    }
};

class aura_blademaster_images : public AuraScript
{
    PrepareAuraScript(aura_blademaster_images);
public:
    explicit aura_blademaster_images(ImageGroup group) : _group(group) { }
private:
    ImageGroup _group;

    void Apply(AuraEffect const* /*effect*/, AuraEffectHandleModes /*mode*/)
    {
        Player* owner = GetTarget()->ToPlayer();
        if (!owner || _group != ImageGroup::Active)
            return;
        ClearImages(owner, _group);
        uint32 const lifetime = IMAGE_LIFETIME_MS + uint32(ImageTalent(owner, LASTING_RESONANCE));
        for (uint32 i = 0; i < IMAGE_COUNT; ++i)
            CreateImage(owner, _group, lifetime, float(2.0 * M_PI * i / IMAGE_COUNT));
        SyncImages(owner, _group);
        BeginDefensiveDiversion(owner, SnapshotActiveImages(owner));
        int const discount = ImageTalent(owner, UNBROKEN_TEMPO);
        if (discount && owner->HasAura(SPELL_MIRROR_IMAGES))
        {
            owner->CastCustomSpell(SPELL_WINDOW_COST, SPELLVALUE_BASE_POINT0, -discount, owner, true);
            if (Aura* aura = owner->GetAura(SPELL_WINDOW_COST))
                if (Aura* group = owner->GetAura(SPELL_MIRROR_IMAGES))
                {
                    aura->SetMaxDuration(group->GetMaxDuration());
                    aura->SetDuration(group->GetDuration());
                }
        }
    }

    void Tick(AuraEffect const* /*effect*/)
    {
        PreventDefaultAction();
        if (Player* owner = GetTarget()->ToPlayer())
            SyncImages(owner, _group);
    }

    void Remove(AuraEffect const* /*effect*/, AuraEffectHandleModes /*mode*/)
    {
        if (Player* owner = GetTarget()->ToPlayer())
        {
            if (_group == ImageGroup::Active)
                owner->RemoveAura(SPELL_WINDOW_COST);
            ClearImages(owner, _group);
        }
    }

    void Register() override
    {
        AfterEffectApply += AuraEffectApplyFn(
            aura_blademaster_images::Apply, EFFECT_0, SPELL_AURA_PERIODIC_DUMMY, AURA_EFFECT_HANDLE_REAL);
        OnEffectPeriodic += AuraEffectPeriodicFn(aura_blademaster_images::Tick, EFFECT_0, SPELL_AURA_PERIODIC_DUMMY);
        AfterEffectRemove += AuraEffectRemoveFn(
            aura_blademaster_images::Remove, EFFECT_0, SPELL_AURA_PERIODIC_DUMMY, AURA_EFFECT_HANDLE_REAL);
    }
};

struct npc_blademaster_image : ScriptedAI
{
    explicit npc_blademaster_image(Creature* creature) : ScriptedAI(creature) { }
    ImageGroup group = ImageGroup::Active;
    bool dismissed = false;
    bool defensive = false;
    bool repeatStarted = false;
    bool repeatCompleted = false;
    float snapshotLow = 0.0f;
    float snapshotHigh = 0.0f;

    Player* Owner() const
    {
        Unit* unit = me->GetOwner();
        Player* owner = unit ? unit->ToPlayer() : nullptr;
        return owner && owner->IsAlive() && owner->IsInWorld() && owner->GetMap() == me->GetMap() ? owner : nullptr;
    }

    bool SafeTarget(Unit const* target) const
    {
        Player* owner = Owner();
        return !dismissed && me->IsAlive() && owner && target && target->IsAlive()
            && owner->IsInCombatWith(target) && owner->IsValidAttackTarget(target)
            && !target->HasBreakableByDamageCrowdControlAura();
    }

    bool Allowed(Unit const* target) const
    {
        Player* owner = Owner();
        return (group != ImageGroup::Passive || repeatCompleted) && SafeTarget(target)
            && owner && owner->GetSelectedUnit() == target;
    }

    void RepeatHits(std::shared_ptr<EchoPacket> const& packet, uint32 percent, bool second)
    {
        Player* owner = Owner();
        if (dismissed || !owner || !packet)
            return;
        bool usedFallback = false;
        for (EchoHit const& hit : packet->hits)
        {
            if (hit.second != second)
                continue;
            Unit* target = ObjectAccessor::GetUnit(*me, hit.target);
            if (!target || !target->IsAlive())
            {
                // At most one replacement target per strike, even for an AoE.
                if (usedFallback)
                    continue;
                target = owner->GetSelectedUnit();
                // Never hit an original surviving recipient twice via fallback.
                if (target && std::any_of(packet->hits.begin(), packet->hits.end(),
                    [target, second](EchoHit const& other)
                    {
                        return other.second == second && other.target == target->GetGUID();
                    }))
                    continue;
                usedFallback = true;
            }
            if (!SafeTarget(target) || !me->IsWithinLOSInMap(target)
                || !me->IsWithinDistInMap(target, packet->range + 2.0f)
                || std::fabs(me->GetPositionZ() - target->GetPositionZ()) > MAX_VERTICAL_DELTA)
                continue;
            int32 const damage = int32(std::min<int64>(
                int64(hit.damage) * percent / 100, std::numeric_limits<int32>::max()));
            if (damage > 0)
            {
                me->SetFacingToObject(target);
                me->CastCustomSpell(packet->singleTarget ? SPELL_IMAGE_REPLAY : SPELL_IMAGE_AREA_REPLAY,
                    SPELLVALUE_BASE_POINT0, damage, target, true);
            }
        }
    }

    void ScheduleRepeat(std::shared_ptr<EchoPacket> const& packet, uint32 percent, bool initial)
    {
        scheduler.Schedule(Milliseconds(IMAGE_REPEAT_DELAY_MS), [this, packet, percent, initial](TaskContext /*context*/)
        {
            RepeatHits(packet, percent, false);
            scheduler.Schedule(Milliseconds(SWEEP_DELAY_MS), [this, packet, percent, initial](TaskContext /*secondContext*/)
            {
                RepeatHits(packet, percent, true);
                if (initial)
                    repeatCompleted = true;
                else if (auto* state = me->CustomData.Get<ImageRepeatState>(ImageRepeatKey))
                    if (state->inFlight)
                        --state->inFlight;
            });
        });
    }

    bool CanAIAttack(Unit const* target) const override { return Allowed(target); }
    bool CanBeProximityAggroedBy(Creature const* /*attacker*/) const override { return false; }
    void MoveInLineOfSight(Unit* /*unit*/) override { }
    void AttackStart(Unit* target) override
    {
        if (Allowed(target))
            ScriptedAI::AttackStart(target);
    }

    void IsSummonedBy(WorldObject* summoner) override
    {
        Player* owner = summoner ? summoner->ToPlayer() : nullptr;
        if (!owner || owner->getClass() != CLASS_BLADEMASTER)
        {
            me->DespawnOrUnsummon();
            return;
        }
        me->SetOwnerGUID(owner->GetGUID());
        me->SetFaction(owner->GetFaction());
        me->SetLevel(owner->GetLevel());
        me->SetReactState(REACT_PASSIVE);
        me->SetObjectScale(owner->GetObjectScale());
        if (Item* weapon = owner->GetWeaponForAttack(BASE_ATTACK, true))
            me->SetVirtualItem(0, weapon->GetEntry());
        me->SetSheath(SHEATH_STATE_MELEE);
        uint64 const reserve = uint64(owner->GetMaxHealth()) * IMAGE_HEALTH_PERCENT
            * uint64(100 + ImageTalent(owner, CLEAR_SILHOUETTE)) / 10000;
        uint32 const health = uint32(std::clamp<uint64>(reserve, 1, std::numeric_limits<uint32>::max()));
        me->SetStatFlatModifier(UNIT_MOD_HEALTH, BASE_VALUE, float(health));
        me->SetHealth(me->GetMaxHealth());
        me->SetAttackTime(BASE_ATTACK, std::max<uint32>(100, owner->GetAttackTime(BASE_ATTACK)));
        me->SetStatFlatModifier(UNIT_MOD_ATTACK_POWER, BASE_VALUE, 0.0f);
        me->SetStatFlatModifier(UNIT_MOD_ATTACK_POWER, TOTAL_VALUE, 0.0f);
        me->SetStatFlatModifier(UNIT_MOD_DAMAGE_MAINHAND, BASE_VALUE, 0.0f);
        me->SetStatFlatModifier(UNIT_MOD_DAMAGE_MAINHAND, TOTAL_VALUE, 0.0f);
        float low, high;
        owner->CalculateMinMaxDamage(BASE_ATTACK, false, true, low, high, 0);
        float const factor = float(IMAGE_DAMAGE_PERCENT) / 100.0f / me->GetAPMultiplier(BASE_ATTACK, false);
        snapshotLow = std::max(0.0f, low * factor);
        snapshotHigh = std::max(0.0f, high * factor);
        me->SetBaseWeaponDamage(BASE_ATTACK, MINDAMAGE, snapshotLow);
        me->SetBaseWeaponDamage(BASE_ATTACK, MAXDAMAGE, snapshotHigh);
        me->UpdateDamagePhysical(BASE_ATTACK);
        int const accuracy = ImageTalent(owner, REFLECTED_TECHNIQUE);
        int const threat = ImageTalent(owner, CONCEALED_DESIGN);
        if (accuracy)
            me->CastCustomSpell(SPELL_IMAGE_ACCURACY, SPELLVALUE_BASE_POINT0, accuracy, me, true);
        if (threat)
            me->CastCustomSpell(SPELL_IMAGE_THREAT, SPELLVALUE_BASE_POINT0, -threat, me, true);
        me->GetThreatMgr().RegisterRedirectThreat(SPELL_MIRROR_IMAGES, owner->GetGUID(), 100);
        owner->CastSpell(me, SPELL_IMAGE_APPEARANCE, true);
        scheduler.Schedule(Milliseconds(IMAGE_SCAN_MS), [this](TaskContext context)
        {
            Player* owner = Owner();
            if (!owner)
            {
                me->DespawnOrUnsummon();
                return;
            }
            Unit* target = owner->GetSelectedUnit();
            if (Allowed(target))
            {
                if (me->GetVictim() != target)
                    AttackStart(target);
            }
            else
            {
                me->AttackStop();
                if (!owner->IsInCombat())
                    me->CombatStop(true);
                me->GetMotionMaster()->MoveFollow(owner, 2.0f, float(M_PI));
            }
            context.Repeat(Milliseconds(IMAGE_SCAN_MS));
        });
    }

    void ApplyGroupDamage()
    {
        Player* owner = Owner();
        if (!owner)
            return;
        defensive = group == ImageGroup::Active && DefenseImageWindow(owner) > 0;
        if (defensive)
        {
            uint64 const reserve = uint64(owner->GetMaxHealth()) * DEFENSIVE_IMAGE_HEALTH_PERCENT
                * uint64(100 + DefenseImageHealthBonus(owner)) / 10000;
            uint32 const health = uint32(std::clamp<uint64>(reserve, 1, std::numeric_limits<uint32>::max()));
            me->SetStatFlatModifier(UNIT_MOD_HEALTH, BASE_VALUE, float(health));
            me->SetHealth(me->GetMaxHealth());
            me->GetThreatMgr().UnregisterRedirectThreat(SPELL_MIRROR_IMAGES);
            float const factor = float(DEFENSIVE_IMAGE_DAMAGE_PERCENT) / float(IMAGE_DAMAGE_PERCENT);
            me->SetBaseWeaponDamage(BASE_ATTACK, MINDAMAGE, snapshotLow * factor);
            me->SetBaseWeaponDamage(BASE_ATTACK, MAXDAMAGE, snapshotHigh * factor);
            me->UpdateDamagePhysical(BASE_ATTACK);
            return;
        }
        float const factor = 1.0f + float(group == ImageGroup::Active
            ? ImageTalent(owner, CLEAR_COMMAND) : ImageTalent(owner, UNFADING_TRACE)) / 100.0f;
        me->SetBaseWeaponDamage(BASE_ATTACK, MINDAMAGE, snapshotLow * factor);
        me->SetBaseWeaponDamage(BASE_ATTACK, MAXDAMAGE, snapshotHigh * factor);
        me->UpdateDamagePhysical(BASE_ATTACK);
    }

    uint32 GetData(uint32 id) const override
    {
        if (id == DATA_DISMISSED)
            return dismissed ? 1 : 0;
        return id == DATA_DEFENSIVE && defensive ? 1 : 0;
    }

    void SetData(uint32 id, uint32 value) override
    {
        if (id == DATA_IMAGE_GROUP && value <= uint32(ImageGroup::Passive))
        {
            group = ImageGroup(value);
            ApplyGroupDamage();
        }
        if (id == DATA_DISMISSED && value)
        {
            dismissed = true;
            scheduler.CancelAll();
            me->AttackStop();
            me->CombatStop(true);
        }
    }

    void JustDied(Unit* /*killer*/) override
    {
        if (Player* owner = Owner())
        {
            SyncImages(owner, group);
            RefreshDefensiveDiversion(owner);
        }
    }

    void EnterEvadeMode(EvadeReason /*why*/ = EVADE_REASON_OTHER) override
    {
        // A helper must not keep an encounter alive or reset its own health.
        SetData(DATA_DISMISSED, 1);
        me->DespawnOrUnsummon();
    }

    void UpdateAI(uint32 diff) override
    {
        if (dismissed)
            return;
        auto* repeat = me->CustomData.Get<ImageRepeatState>(ImageRepeatKey);
        if (group == ImageGroup::Passive && !repeatStarted && repeat && repeat->packet)
        {
            repeatStarted = true;
            ScheduleRepeat(repeat->packet, repeat->percent, true);
        }
        if (group == ImageGroup::Active && repeat)
            while (!repeat->pending.empty())
            {
                auto request = std::move(repeat->pending.front());
                repeat->pending.pop_front();
                ++repeat->inFlight;
                ScheduleRepeat(request.packet, request.percent, false);
            }
        scheduler.Update(diff);
        if (me->GetVictim() && !Allowed(me->GetVictim()))
            me->AttackStop();
        if (Allowed(me->GetVictim()))
            DoMeleeAttackIfReady();
    }
};

class BlademasterImageCleanup : public PlayerScript
{
public:
    BlademasterImageCleanup() : PlayerScript("BlademasterImageCleanup",
        { PLAYERHOOK_ON_PLAYER_JUST_DIED, PLAYERHOOK_ON_BEFORE_LOGOUT,
          PLAYERHOOK_ON_LOGOUT, PLAYERHOOK_ON_MAP_CHANGED, PLAYERHOOK_ON_LEARN_SPELL,
          PLAYERHOOK_ON_FORGOT_SPELL, PLAYERHOOK_ON_TALENTS_RESET, PLAYERHOOK_ON_AFTER_SPEC_SLOT_CHANGED }) { }
    static void Clear(Player* owner)
    {
        if (!owner->CustomData.Get<ImageState>(ImageStateKey))
            return;
        owner->RemoveAura(SPELL_MIRROR_IMAGES);
        owner->RemoveAura(SPELL_PASSIVE_IMAGES);
        ClearImages(owner, ImageGroup::Active);
        ClearImages(owner, ImageGroup::Passive);
    }
    void OnPlayerJustDied(Player* player) override { Clear(player); }
    void OnPlayerLearnSpell(Player* player, uint32 spell) override
    {
        if (spell >= 902100 && spell <= 902230)
            Clear(player);
    }
    void OnPlayerForgotSpell(Player* player, uint32 spell) override
    {
        if (spell >= 902100 && spell <= 902230)
            Clear(player);
    }
    void OnPlayerTalentsReset(Player* player, bool /*noCost*/) override { Clear(player); }
    void OnPlayerAfterSpecSlotChanged(Player* player, uint8 /*slot*/) override { Clear(player); }
    void OnPlayerBeforeLogout(Player* player) override { Clear(player); }
    void OnPlayerLogout(Player* player) override { Clear(player); }
    void OnPlayerMapChanged(Player* player) override { Clear(player); }
};

void RegisterImageScripts()
{
    RegisterSpellScriptWithArgs(spell_blademaster_image_cast, "spell_blademaster_image_cast");
    RegisterSpellScriptWithArgs(aura_blademaster_images, "aura_blademaster_active_images", ImageGroup::Active);
    RegisterSpellScriptWithArgs(aura_blademaster_images, "aura_blademaster_passive_images", ImageGroup::Passive);
    RegisterCreatureAI(npc_blademaster_image);
    new BlademasterImageCleanup();
}
}
