// Local Blademaster implementation. SPDX-License-Identifier: GPL-2.0-or-later
#ifndef BLADEMASTER_CAST_BUDGET_H
#define BLADEMASTER_CAST_BUDGET_H

#include "DataMap.h"
#include "BlademasterDeception.h"
#include <memory>

class Player;

namespace Blademaster
{
struct CastBudget
{
    int weaponBonus = 0;
    int masteryBonus = 0;
    int defensePenalty = 0;
    unsigned int sequenceSpell = 0;
    unsigned int preparedBonus = 0;
    unsigned int passiveBonus = 0;
    unsigned int activePercent = 0;
    bool echoQueued = false;
    std::vector<ObjectGuid> activeImages;
    bool criticalConsumed = false;
    bool hitConsumed = false;
    bool imprintConsumed = false;
    bool imprintSummon = false;
    bool imprintGenerationCaptured = false;
    std::uint64_t imprintGeneration = 0;
    std::shared_ptr<EchoPacket> echo = std::make_shared<EchoPacket>();
    bool TakeCritical()
    {
        if (criticalConsumed)
            return false;
        criticalConsumed = true;
        return true;
    }
    bool TakeHit()
    {
        if (hitConsumed)
            return false;
        hitConsumed = true;
        return true;
    }
};

struct SweepContext : DataMap::Base
{
    std::shared_ptr<CastBudget> current;
};

struct AttackContext : DataMap::Base
{
    unsigned int spell = 0;
    std::shared_ptr<CastBudget> current;
};
inline constexpr char AttackContextKey[] = "Blademaster.AttackCast";

inline constexpr char SweepContextKey[] = "Blademaster.SweepCast";
// For the class proc handlers added with talents. Never retain the returned pointer.
CastBudget* GetSweepBudget(Player* player, unsigned int spellId);
CastBudget* GetPersonalCastBudget(Player* player, unsigned int spellId);
}
#endif
