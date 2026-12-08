// Local Blademaster implementation. SPDX-License-Identifier: GPL-2.0-or-later
#ifndef BLADEMASTER_DIVERSION_H
#define BLADEMASTER_DIVERSION_H
#include "ObjectGuid.h"
#include <vector>
class Player;
namespace Blademaster
{
enum ImageData : unsigned int { DATA_IMAGE_GROUP = 1, DATA_DISMISSED = 2, DATA_DEFENSIVE = 3 };
void BeginDefensiveDiversion(Player* owner, std::vector<ObjectGuid> const& images);
void EndDefensiveDiversion(Player* owner);
void RefreshDefensiveDiversion(Player* owner);
bool HasDefensiveDiversion(Player const* owner);
void RegisterDiversionScripts();
}
#endif
