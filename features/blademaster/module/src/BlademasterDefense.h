// Local Blademaster implementation. SPDX-License-Identifier: GPL-2.0-or-later
#ifndef BLADEMASTER_DEFENSE_H
#define BLADEMASTER_DEFENSE_H
class Player;
class DamageInfo;
namespace Blademaster
{
bool IsDefenseDirectDamage(DamageInfo const& damage);
int DefenseDamagePenalty(Player const* player);
int DefenseCoverReduction(Player const* player);
int DefenseReserveBonus(Player const* player);
int DefenseImageWindow(Player const* player);
int DefenseImageHealthBonus(Player const* player);
bool DefenseImageChain(Player const* player);
}
#endif
