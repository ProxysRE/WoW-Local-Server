"""Explicit native effects for control/defense; no operational donor fields."""
from dbc import DBCError

UTILITY_NAMES = {
    "C01": ("Disrupting Swing", "SPELL_DISRUPTING_SWING"),
    "C02": ("Low Sweep", "SPELL_LOW_SWEEP"),
    "C03": ("Break Grip", "SPELL_BREAK_GRIP"),
    "C04": ("Distracting Lunge", "SPELL_DISTRACTING_LUNGE"),
    "C06": ("Halt Pursuit", "SPELL_HALT_PURSUIT"),
    "D01": ("Slipping Step", "SPELL_SLIPPING_STEP"),
    "D02": ("Iron Arc", "SPELL_IRON_ARC"),
    "D03": ("Gather Courage", "SPELL_GATHER_COURAGE"),
    "D05": ("Persistence", "SPELL_PERSISTENCE"),
    "H01": ("Gather Strength", "SPELL_GATHER_STRENGTH"),
    "M02": ("Windwalk", "SPELL_WINDWALK"),
    "U01": ("Divert Attention", "SPELL_DIVERT_ATTENTION"),
    "B02": ("Inspiring Example", "SPELL_INSPIRING_EXAMPLE"),
    "B03": ("Weapon Advantage", "SPELL_WEAPON_ADVANTAGE"),
    "D04": ("Cover Ally", "SPELL_COVER_ALLY"),
    "M01": ("Blade Leap", "SPELL_BLADE_LEAP"),
    "M03": ("Retreating Step", "SPELL_RETREATING_STEP")
}
UTILITY_APPEARANCES = {"C01": 6552, "C02": 1715, "C03": 676, "C04": 355, "C06": 23694,
                       "D01": 5277, "D02": 19263, "D03": 18499, "D05": 12975,
                       "H01": 20577, "M02": 2983, "U01": 1966,
                       "B02": 6673, "B03": 12328, "D04": 3411, "M01": 47482, "M03": 781}


def bindings(abilities):
    result = [(abilities[code]["spell_id"], "spell_blademaster_utility") for code in UTILITY_NAMES]
    result += [(abilities["D05"]["spell_id"], "aura_blademaster_reserve"),
               (abilities["H01"]["spell_id"], "aura_blademaster_recovery"),
               (abilities["U01"]["spell_id"], "spell_blademaster_threat_drop")]
    result += [(abilities["B02"]["spell_id"], "aura_blademaster_example"),
               (abilities["D04"]["spell_id"], "aura_blademaster_cover"),
               (abilities["M01"]["spell_id"], "spell_blademaster_movement"),
               (abilities["M03"]["spell_id"], "spell_blademaster_movement")]
    return result


def describe(code, data):
    duration = data.get("duration_ms", 0) / 1000
    if code == "C01":
        return f"Прерывает доступное для прерывания заклинание. Запрещает его школу на {duration:g} сек. Без оглушения."
    if code == "C02":
        return f"Снижает скорость выбранного противника на {data['slow_percent']}% на {duration:g} сек. Не наносит периодического урона."
    if code == "C03":
        return f"Обезоруживает основную руку противника на {duration:g} сек. Не обходит иммунитеты."
    if code == "C04":
        return f"Провоцирует противника на {duration:g} сек. и догоняет наивысшую угрозу. Дальность 30 м. Учитывает иммунитеты."
    if code == "C06":
        return f"Обездвиживает выбранного противника на {duration:g} сек. Получение урона снимает эффект."
    if code == "D01":
        return f"Повышает вероятность уклонения на {data['dodge_percent']} процентных пунктов на {duration:g} сек."
    if code == "D02":
        return f"Повышает вероятность парирования на {data['parry_percent']} процентных пунктов на {duration:g} сек. Требует разрешённый двуручник."
    if code == "D03":
        return f"Снимает страх и защищает от страха {duration:g} сек. Не снимает оглушение, ужас или дезориентацию."
    if code == "D05":
        return f"На {duration:g} сек. добавляет к максимальному и текущему здоровью {data['health_percent']}% исходного максимума. Возврат запаса не убивает."
    if code == "H01":
        interval = data['tick_ms'] / 1000
        return f"Вне боя восстанавливает {data['heal_percent_per_tick']}% максимального здоровья каждые {interval:g} сек. в течение {duration:g} сек. Движение, урон и бой прерывают."
    if code == "M02":
        return f"Вне боя даёт невидимость и +{data['speed_percent']}% скорости на {duration:g} сек. Атака, применение заклинания, урон и вход в бой снимают эффект."
    if code == "U01":
        return f"Снижает накопленную угрозу на {data['threat_reduction_percent']}% у всех преследующих вас существ. Не обнуляет угрозу и не прекращает бой."
    if code == "B02":
        return f"На 10 мин. повышает силу атаки участников группы или рейда в радиусе 30 м. на {data['attack_power_per_level']} за каждый уровень хозяина. Не складывается с аналогичными усилениями."
    if code == "B03":
        return f"На {duration:g} сек. усиливает следующие {data['charges']} прямые оружейные атаки на {data['bonus_percent']}%. Одна попытка атаки или применение приёма расходует один заряд независимо от числа целей."
    if code == "D04":
        return f"На {duration:g} сек. готовится принять один одиночный физический удар по союзнику группы в пределах 5 м. Переносится оставшийся после его защиты урон, не дебаффы. АоЕ и периодический урон не перехватываются."
    if code == "M01":
        return f"Прыгает к противнику в пределах 25 м. После приземления наносит {data['impact_weapon_percent']}% нормализованного урона оружия. Без оглушения. Требует прямого проходимого пути и данных навигации."
    if code == "M03":
        return f"Отступает на {data['distance']:g} м. назад по прямому проходимому пути. Не снимает контроль и не прекращает бой."
    raise DBCError("Missing utility description: " + code)


def populate(row, code, data, refs, weapon_mask, gcd_ms):
    if "duration_id" in data:
        duration = refs["spellduration"].by_id(data["duration_id"])
        if duration[1:] != [data["duration_ms"], 0, data["duration_ms"]]:
            raise DBCError(f"Changed duration reference for {code}")
        row[40] = data["duration_id"]

    enemy = data["target"] == "enemy"
    if enemy:
        row[4] |= 0x04000000  # negative, with normal immunity/hit handling
    target = 6 if enemy else (21 if code == "D04" else 1)
    row[86] = target
    # Native weapon requirements only on techniques that actually use a blade.
    if code in ("C01", "C02", "C03", "C06", "D02", "B03", "M01"):
        row[7] |= 0x400
        row[68:71] = [2, weapon_mask, 1 << 17]
        row[4] |= 0x40000
        row[19] = 1 if enemy else 0
    if code in ("C01", "C02", "C03", "C06"):
        row[213] = 2  # physical melee technique; no borrowed spell family
    if code in ("C02", "C03", "C06", "M02"):
        row[205:207] = [133, gcd_ms]

    def effect(index, kind, amount=0, aura=0, misc=0, mechanic=0):
        row[71 + index] = kind
        row[74 + index] = 1
        row[80 + index] = (amount - 1) & 0xFFFFFFFF
        row[83 + index] = mechanic
        row[86 + index] = target
        row[95 + index] = aura
        row[110 + index] = misc & 0xFFFFFFFF

    if code == "C01":
        row[3] = 26  # MECHANIC_INTERRUPT
        effect(0, 68)
    elif code == "C02":
        row[3] = 11  # MECHANIC_SNARE
        effect(0, 6, -data["slow_percent"], aura=33, mechanic=11)
    elif code == "C03":
        row[3] = 3  # MECHANIC_DISARM
        effect(0, 6, aura=67, mechanic=3)
    elif code == "C04":
        effect(0, 114)
        effect(1, 6, aura=11)
    elif code == "C06":
        row[3] = 7  # MECHANIC_ROOT, native PvP diminishing returns
        row[32] = 0x2  # break on damage, never on a miss
        effect(0, 6, aura=26, mechanic=7)
    elif code == "D01":
        effect(0, 6, data["dodge_percent"], aura=49)
    elif code == "D02":
        effect(0, 6, data["parry_percent"], aura=47)
    elif code == "D03":
        row[5] = 0x8000  # immunity removes the matching existing fear
        row[9] = 0x20000  # usable while fleeing, not while stunned/confused
        effect(0, 6, aura=77, misc=5)
    elif code == "D05":
        # The AuraScript turns this percent into a fixed reserve on first apply.
        # Native aura 34 adds/removes current+maximum HP and clamps removal to 1.
        effect(0, 6, data["health_percent"], aura=34)
    elif code == "H01":
        row[4] |= 0x10000000 | 0x100000  # out of combat only, stop autoattack
        row[5] = 0x40  # channeled
        row[31] = 0x1 | 0x10  # movement and damage abort cast
        row[32] = row[33] = 0x300E  # damage, movement, casts and attacks stop channel/aura
        effect(0, 6, data["heal_percent_per_tick"], aura=20)
        row[98] = data["tick_ms"]
    elif code == "M02":
        row[4] |= 0x10000000 | 0x100000
        row[32] = 0x3006  # damage, casts and attacks; movement is allowed
        effect(0, 6, data["invisibility_strength"], aura=18, misc=0)
        effect(1, 6, data["speed_percent"], aura=31)
    elif code == "U01":
        row[5] |= 0x400  # no new threat/engagement from the self-targeted helper cast
        effect(0, 3)  # script modifies existing threats, without creating new references
    elif code == "B02":
        row[205:207] = [133, gcd_ms]
        effect(0, 6, data["attack_power_per_level"], aura=99)
        row[86], row[92] = 56, data["radius_id"]  # caster-area raid, includes owner
    elif code == "B03":
        effect(0, 6, data["bonus_percent"], aura=4)
        row[36] = data["charges"]  # ProcCharges; word 37 is MaxLevel, not charges
    elif code == "D04":
        effect(0, 6, 100, aura=81, misc=1)  # split only physical damage, never whole spell
    elif code in ("M01", "M03"):
        effect(0, 3)  # validated movement, no donor jump/charge/stun effects
        row[205:207] = [133, gcd_ms]
        if code == "M01":
            row[4] |= 0x04000000
    else:
        raise DBCError("Unimplemented utility " + code)
