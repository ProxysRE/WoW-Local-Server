// Local Blademaster implementation. SPDX-License-Identifier: GPL-2.0-or-later
#include "BlademasterCombatData.h"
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
#include <limits>
#include <utility>
#include <vector>

namespace Blademaster
{
enum class ImageGroup : uint32 { Active, Passive };
enum ImageData : uint32 { DATA_IMAGE_GROUP = 1, DATA_DISMISSED = 2 };

struct ImageState : DataMap::Base
{
    std::array<std::vector<ObjectGuid>, 2> groups;
};

static constexpr char ImageStateKey[] = "Blademaster.Images";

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
    ImageState* state = owner->CustomData.Get<ImageState>(ImageStateKey);
    if (!state)
        return;
    // Clear the owned collection before despawning: removal callbacks may re-enter.
    auto guids = std::move(state->groups[uint32(group)]);
    state->groups[uint32(group)].clear();
    for (ObjectGuid const& guid : guids)
        if (Creature* image = owner->GetMap()->GetCreature(guid))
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

bool CreateImage(Player* owner, ImageGroup group, uint32 lifetime, float angle)
{
    if (!ImageTemplateAvailable())
        return false;
    float x, y, z;
    if (!owner->GetClosePoint(x, y, z, owner->GetObjectSize(), 1.0f, angle)
        || !owner->IsWithinLOS(x, y, z) || std::fabs(z - owner->GetPositionZ()) > MAX_VERTICAL_DELTA)
        return false;
    TempSummon* image = owner->SummonCreature(NPC_IMAGE, x, y, z, owner->GetOrientation(),
        TEMPSUMMON_TIMED_OR_DEAD_DESPAWN, lifetime);
    if (!image)
        return false;
    image->AI()->SetData(DATA_IMAGE_GROUP, uint32(group));
    auto* state = owner->CustomData.GetDefault<ImageState>(ImageStateKey);
    state->groups[uint32(group)].push_back(image->GetGUID());
    return true;
}

// For the upcoming threshold talent. This manages only group ownership/lifetime;
// charge accumulation and the initial repeated attack are deliberately not enabled yet.
bool CreatePassiveImage(Player* owner)
{
    if (!owner || !owner->IsAlive() || !owner->IsInWorld() || owner->getClass() != CLASS_BLADEMASTER)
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
    if (!CreateImage(owner, ImageGroup::Passive, PASSIVE_IMAGE_LIFETIME_MS, 0.0f))
    {
        SyncImages(owner, ImageGroup::Passive);
        return false;
    }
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
        for (uint32 i = 0; i < IMAGE_COUNT; ++i)
            CreateImage(owner, _group, IMAGE_LIFETIME_MS, float(2.0 * M_PI * i / IMAGE_COUNT));
        SyncImages(owner, _group);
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
            ClearImages(owner, _group);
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

    Player* Owner() const
    {
        Unit* unit = me->GetOwner();
        Player* owner = unit ? unit->ToPlayer() : nullptr;
        return owner && owner->IsAlive() && owner->IsInWorld() && owner->GetMap() == me->GetMap() ? owner : nullptr;
    }

    bool Allowed(Unit const* target) const
    {
        Player* owner = Owner();
        return !dismissed && owner && target && target->IsAlive() && owner->GetSelectedUnit() == target
            && owner->IsInCombatWith(target) && owner->IsValidAttackTarget(target);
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
        uint64 const reserve = uint64(owner->GetMaxHealth()) * IMAGE_HEALTH_PERCENT / 100;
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
        me->SetBaseWeaponDamage(BASE_ATTACK, MINDAMAGE, std::max(0.0f, low * factor));
        me->SetBaseWeaponDamage(BASE_ATTACK, MAXDAMAGE, std::max(0.0f, high * factor));
        me->UpdateDamagePhysical(BASE_ATTACK);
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

    void SetData(uint32 id, uint32 value) override
    {
        if (id == DATA_IMAGE_GROUP && value <= uint32(ImageGroup::Passive))
            group = ImageGroup(value);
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
            SyncImages(owner, group);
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
          PLAYERHOOK_ON_LOGOUT, PLAYERHOOK_ON_MAP_CHANGED }) { }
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
