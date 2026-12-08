// Local Blademaster implementation. SPDX-License-Identifier: GPL-2.0-or-later
#ifndef BLADEMASTER_MASTERY_H
#define BLADEMASTER_MASTERY_H

class Player;

namespace Blademaster
{
bool IsPersonalWeaponAttack(unsigned int spell);
int MasteryExposureBonus(Player* player);
int MasteryDamageBonus(Player* player, unsigned int spell);
int MasteryAutoBonus(Player* player);
int MasteryCrossBonus(Player* player);
unsigned int MasteryArcTargetBonus(Player* player);
void MasteryAfterCast(Player* player, unsigned int spell);
}
#endif
