// Local Blademaster implementation. SPDX-License-Identifier: GPL-2.0-or-later
#ifndef BLADEMASTER_DECEPTION_H
#define BLADEMASTER_DECEPTION_H

#include "ObjectGuid.h"
#include <cstdint>
#include <memory>
#include <vector>

class Player;
namespace Blademaster
{
struct CastBudget;
struct EchoHit
{
    ObjectGuid target;
    std::int32_t damage = 0;
    bool second = false;
};
struct EchoPacket
{
    std::vector<EchoHit> hits;
    float range = 5.0f;
    bool singleTarget = true;
};
void BeginImageCast(Player* player, std::shared_ptr<CastBudget> const& budget);
void RecordImageHit(Player* player, unsigned int spell, ObjectGuid target, std::int32_t damage);
void AdvanceImageCharges(Player* player, unsigned int spell);
void FinishImageCast(Player* player, std::shared_ptr<CastBudget> const& budget);
std::vector<ObjectGuid> SnapshotActiveImages(Player* owner);
void RepeatActiveImages(Player* owner, std::vector<ObjectGuid> const& images,
    std::shared_ptr<EchoPacket> const& packet, unsigned int percent);
bool CreatePassiveImage(Player* owner, std::shared_ptr<EchoPacket> const& packet, unsigned int percent);
}
#endif
