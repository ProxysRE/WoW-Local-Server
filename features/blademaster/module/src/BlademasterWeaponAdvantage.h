// Local Blademaster implementation. SPDX-License-Identifier: GPL-2.0-or-later
#ifndef BLADEMASTER_WEAPON_ADVANTAGE_H
#define BLADEMASTER_WEAPON_ADVANTAGE_H

class Player;

namespace Blademaster
{
// Snapshot once per personal cast/swing, including misses. Images do not call it.
int ConsumeWeaponAdvantage(Player* player);
void RegisterWeaponAdvantageScripts();
}
#endif
