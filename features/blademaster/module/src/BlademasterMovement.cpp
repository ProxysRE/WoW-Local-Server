// Local Blademaster implementation. SPDX-License-Identifier: GPL-2.0-or-later
#include "BlademasterCombatData.h"
#include "DataMap.h"
#include "Map.h"
#include "MotionMaster.h"
#include "MoveSpline.h"
#include "MovementTypedefs.h"
#include "ObjectAccessor.h"
#include "PathGenerator.h"
#include "Player.h"
#include "ScriptMgr.h"
#include "SpellInfo.h"
#include "SpellScript.h"
#include "SpellScriptLoader.h"

#include <cmath>
#include <initializer_list>

namespace Blademaster
{
namespace
{
struct LeapState : DataMap::Base
{
    uint64 serial = 0;
};
constexpr char LeapKey[] = "Blademaster.Leap";

bool ClearJumpArc(Player* player, Position const& end)
{
    // Same apex used by MotionMaster::MoveJump. Check the actual arc, including
    // overhead geometry, rather than only ground-level line of sight.
    float const halfTime = JUMP_SPEED_Z / Movement::gravity;
    float const apex = -Movement::computeFallElevation(halfTime, false, -JUMP_SPEED_Z);
    float const height = player->GetCollisionHeight();
    float x = player->GetPositionX();
    float y = player->GetPositionY();
    float z = player->GetPositionZ();
    for (uint32 step = 1; step <= 16; ++step)
    {
        float const t = float(step) / 16;
        float const nextX = player->GetPositionX() + t * (end.GetPositionX() - player->GetPositionX());
        float const nextY = player->GetPositionY() + t * (end.GetPositionY() - player->GetPositionY());
        float const nextZ = player->GetPositionZ() + t * (end.GetPositionZ() - player->GetPositionZ())
            + 4 * apex * t * (1 - t);
        for (float offset : { 0.1f, height * 0.5f, height })
            if (!player->GetMap()->isInLineOfSight(x, y, z + offset, nextX, nextY, nextZ + offset,
                player->GetPhaseMask(), LINEOFSIGHT_ALL_CHECKS, VMAP::ModelIgnoreFlags::Nothing))
                return false;
        x = nextX;
        y = nextY;
        z = nextZ;
    }
    return true;
}

SpellCastResult GetLanding(Player* player, Unit* target, bool backstep, Position& landing)
{
    if (!player || player->getClass() != CLASS_BLADEMASTER || !player->IsAlive())
        return SPELL_FAILED_BAD_TARGETS;
    if (player->IsImmobilizedState())
        return SPELL_FAILED_ROOTED;
    if (player->GetTransport() || player->GetVehicle() || player->IsInFlight() || player->IsFlying()
        || player->IsFalling() || player->IsInWater() || !player->movespline->Finalized())
        return SPELL_FAILED_NOT_HERE;

    if (backstep)
    {
        float const angle = player->GetOrientation() + float(M_PI);
        float const x = player->GetPositionX() + BACKSTEP_DISTANCE * std::cos(angle);
        float const y = player->GetPositionY() + BACKSTEP_DISTANCE * std::sin(angle);
        float const z = player->GetMapHeight(x, y, player->GetPositionZ());
        landing.Relocate(x, y, z);
    }
    else
    {
        if (!target || !target->IsAlive() || !player->IsValidAttackTarget(target) || target->GetTransport()
            || target->IsFlying() || target->IsFalling() || !player->IsWithinLOSInMap(target))
            return SPELL_FAILED_BAD_TARGETS;
        if (!player->IsWithinDistInMap(target, 25.0f))
            return SPELL_FAILED_OUT_OF_RANGE;
        float x, y, z;
        target->GetNearPoint(player, x, y, z, player->GetCombatReach(), 0.0f, target->GetAngle(player));
        landing.Relocate(x, y, z);
    }
    float const distance = player->GetExactDist2d(&landing);
    if (distance < 1.0f)
        return SPELL_FAILED_TOO_CLOSE;
    if (std::fabs(landing.GetPositionZ() - player->GetPositionZ()) > MAX_VERTICAL_DELTA)
        return SPELL_FAILED_NOPATH;
    PathGenerator path(player);
    path.SetUseRaycast(true);
    path.SetSlopeCheck(true);
    path.SetPathLengthLimit(32.0f);
    // Never force a destination or accept shortcut/missing-mmap/far-poly paths.
    if (!path.CalculatePath(landing.GetPositionX(), landing.GetPositionY(), landing.GetPositionZ(), false)
        || path.GetPathType() != PATHFIND_NORMAL || path.GetPath().size() < 2
        || path.getPathLength() > distance + 1.0f
        || (path.GetActualEndPosition() - G3D::Vector3(
            landing.GetPositionX(), landing.GetPositionY(), landing.GetPositionZ())).squaredLength() > 0.25f
        || !ClearJumpArc(player, landing))
        return SPELL_FAILED_NOPATH;
    return SPELL_CAST_OK;
}

void CheckLanding(ObjectGuid owner, ObjectGuid victim, uint32 map, uint32 instance,
    uint64 serial, Position landing, uint32 remaining)
{
    Player* player = ObjectAccessor::FindPlayer(owner);
    if (!player || !player->IsInWorld() || !player->IsAlive()
        || player->GetMapId() != map || player->GetInstanceId() != instance)
        return;
    auto* state = player->CustomData.Get<LeapState>(LeapKey);
    if (!state || state->serial != serial)
        return;
    if (!player->movespline->Finalized())
    {
        if (remaining)
            player->m_Events.AddEventAtOffset([owner, victim, map, instance, serial, landing, remaining]()
            {
                CheckLanding(owner, victim, map, instance, serial, landing, remaining - 1);
            }, Milliseconds(LANDING_POLL_MS));
        return;
    }
    if (player->GetExactDist(&landing) > 1.0f)
        return;
    Unit* target = ObjectAccessor::GetUnit(*player, victim);
    if (target && target->IsAlive() && player->IsInCombatWith(target) && player->IsValidAttackTarget(target)
        && player->IsWithinMeleeRange(target) && player->IsWithinLOSInMap(target))
        player->CastSpell(target, SPELL_LEAP_IMPACT,
            TriggerCastFlags(TRIGGERED_FULL_MASK & ~TRIGGERED_DISALLOW_PROC_EVENTS));
}
}

class spell_blademaster_movement : public SpellScript
{
    PrepareSpellScript(spell_blademaster_movement);

    bool Validate(SpellInfo const* /*info*/) override
    {
        return ValidateSpellInfo({ SPELL_LEAP_IMPACT });
    }

    SpellCastResult CheckCast()
    {
        Position landing;
        return GetLanding(GetCaster() ? GetCaster()->ToPlayer() : nullptr, GetExplTargetUnit(),
            GetSpellInfo()->Id == SPELL_RETREATING_STEP, landing);
    }

    void Move(SpellEffIndex /*index*/)
    {
        Player* player = GetCaster() ? GetCaster()->ToPlayer() : nullptr;
        bool const backstep = GetSpellInfo()->Id == SPELL_RETREATING_STEP;
        Position landing;
        // Check again immediately before movement. A moving target may have
        // invalidated the original landing; do not jump to a stale position.
        if (GetLanding(player, GetHitUnit(), backstep, landing) != SPELL_CAST_OK)
            return;
        auto* state = player->CustomData.GetDefault<LeapState>(LeapKey);
        uint64 const serial = ++state->serial;
        ObjectGuid const owner = player->GetGUID();
        ObjectGuid const victim = backstep ? ObjectGuid::Empty : GetHitUnit()->GetGUID();
        uint32 const map = player->GetMapId();
        uint32 const instance = player->GetInstanceId();
        if (!backstep)
            player->AtTargetAttacked(GetHitUnit(), true);
        player->GetMotionMaster()->MoveJump(landing, backstep ? BACKSTEP_SPEED_XY : JUMP_SPEED_XY, JUMP_SPEED_Z, 0, !backstep);
        sScriptMgr->AnticheatSetUnderACKmount(player);
        if (!backstep)
            player->m_Events.AddEventAtOffset([owner, victim, map, instance, serial, landing]()
            {
                CheckLanding(owner, victim, map, instance, serial, landing, LANDING_MAX_POLLS);
            }, Milliseconds(LANDING_POLL_MS));
    }

    void Register() override
    {
        OnCheckCast += SpellCheckCastFn(spell_blademaster_movement::CheckCast);
        OnEffectHitTarget += SpellEffectFn(spell_blademaster_movement::Move, EFFECT_0, SPELL_EFFECT_DUMMY);
    }
};

void RegisterMovementScripts()
{
    RegisterSpellScriptWithArgs(spell_blademaster_movement, "spell_blademaster_movement");
}
}
