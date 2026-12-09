"""Build the opt-in Blademaster DBC foundation from the owner's client data.

This does not patch WoW.exe, create an MPQ, install SQL, or modify the input.
GlueXML/FrameXML integration is a separate required step before in-game testing.
"""
from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path
import shutil
import struct
import tempfile

from dbc import DBC, DBCError

CLASS = 10
MASK = 1 << (CLASS - 1)
SPELL = 900000
SKILLS = (59000, 59001, 59002)
TABS = (9400, 9401, 9402)
WEAPON_MASK = (1 << 1) | (1 << 6) | (1 << 8)  # 2H axe, polearm, 2H sword
GT_BASE = ("gtchancetomeleecritbase", "gtchancetospellcritbase")
GT_LEVEL = ("gtchancetomeleecrit", "gtchancetospellcrit", "gtregenhpperspt",
            "gtregenmpperspt", "gtoctregenhp", "gtoctregenmp")
REQUIRED = ("chrclasses", "charbaseinfo", "charstartoutfit", "spell", "skillline",
            "skilllineability", "skillraceclassinfo", "talenttab",
            "gtoctclasscombatratingscalar", *GT_BASE, *GT_LEVEL)


def build(source: Path, destination: Path, *, combat: bool = False) -> dict:
    source, destination = source.resolve(), destination.resolve()
    if destination.exists():
        raise DBCError("Output must be a new directory; existing builds are never overwritten")
    if destination == source or source in destination.parents:
        raise DBCError("Output cannot be inside the input directory")
    paths = {p.name.lower(): p for p in source.iterdir() if p.is_file()}
    required = (*REQUIRED, "talent") if combat else REQUIRED
    missing = [n + ".dbc" for n in required if n + ".dbc" not in paths]
    if missing:
        raise DBCError("Missing input: " + ", ".join(missing))
    tables = {n: DBC.read(paths[n + ".dbc"]) for n in required}
    originals = {n: list(t.records) for n, t in tables.items()}
    hashes = {n: hashlib.sha256(paths[n + ".dbc"].read_bytes()).hexdigest() for n in required}

    classes = tables["chrclasses"]
    classes.require(60)
    row = classes.by_id(4)
    row[0], row[1], row[2] = CLASS, 1, 3  # energy, not rogue class identity
    classes.localized(row, 4, "Blademaster", "Мастер клинка")
    classes.localized(row, 21, "Blademaster", "Мастер клинка")
    classes.localized(row, 38, "Blademaster", "Мастер клинка")
    row[55], row[56], row[58], row[59] = classes.string("BLADEMASTER"), 0, 0, 0
    # Preserve the donor's flags; armor proficiencies are explicit spells/skills.
    classes.append(row)

    pairs = tables["charbaseinfo"]
    pairs.require(2, 2)
    if any(r[1] == CLASS for r in pairs.records):
        raise DBCError("Class slot 10 is already used by a race/class pair")
    # Human only for the first isolated prototype, not a final race restriction.
    pairs.records.append(bytes((1, CLASS)))

    outfit = tables["charstartoutfit"]
    outfit.require(77, 296)
    if any(r[5] == CLASS for r in outfit.records):
        raise DBCError("Class slot 10 already has a starting outfit")
    donors = [r for r in outfit.records if r[4:6] == bytes((1, 1))]
    if len(donors) != 2 or {r[6] for r in donors} != {0, 1}:
        raise DBCError("Expected male and female human warrior outfits")
    appearances = {}
    for raw in outfit.records:
        values = outfit.words(raw)
        for index in range(24):
            item = values[2 + index]
            if item not in (0, 0xFFFFFFFF):
                appearances[item] = (values[26 + index], values[50 + index])
    items = [38, 39, 40, 49778, 6948]
    if any(item not in appearances for item in items):
        raise DBCError("Missing a required starter item appearance")
    next_id = outfit.next_id()
    for donor in donors:
        raw = bytearray(donor)
        struct.pack_into("<I", raw, 0, next_id)
        next_id += 1
        raw[5] = CLASS
        # A complete 24-slot outfit: shirt, pants, boots, 2H sword, hearthstone.
        # Preserve resolved display/type values so the creation preview can render gear.
        displays = [appearances[item][0] for item in items]
        inventory = [appearances[item][1] for item in items]
        struct.pack_into("<72I", raw, 8, *(items + [0xFFFFFFFF] * 19
                                         + displays + [0] * 19 + inventory + [0] * 19))
        outfit.records.append(bytes(raw))

    spell = tables["spell"]
    spell.require(234)
    row = spell.by_id(1752)
    if row[71:74] != [121, 80, 0]:
        raise DBCError("Sinister Strike donor layout changed; refusing an unsafe spell clone")
    row[0] = SPELL
    row[1] = 0
    row[12:16] = [0] * 4  # no stance requirements
    row[28:31] = [1, 0, 0]
    row[38:44] = [1, 1, 0, 3, 40, 0]  # level 1, energy, provisional cost 40
    row[68:71] = [2, WEAPON_MASK, 1 << 17]
    for base in (71, 74, 77, 80, 83, 86, 89, 92, 95, 98, 101, 104, 107, 110,
                 113, 116, 119, 122, 125, 128, 216, 229):
        row[base + 1:base + 3] = [0, 0]  # strip combo points and all secondary effects
    row[119] = 0
    row[204] = 0
    row[208:212] = [0] * 4  # generic family: no rogue-specific proc hooks
    spell.localized(row, 136, "Precise Cut", "Точный разрез")
    spell.localized(row, 153, "", "")
    spell.localized(row, 170, "A precise two-handed weapon strike. Prototype tuning.",
                    "Точный удар двуручным оружием. Настройки первого прототипа.")
    spell.localized(row, 187, "", "")
    spell.append(row)

    lines = tables["skillline"]
    lines.require(56)
    labels = (("Blade Mastery", "Мастерство клинка"), ("Deception", "Обман"),
              ("Master of Defense", "Мастер обороны"))
    for entry, (en, ru) in zip(SKILLS, labels):
        row = lines.by_id(38)
        row[0] = entry
        lines.localized(row, 3, en, ru)
        lines.localized(row, 20, "", "")
        lines.localized(row, 38, "", "")
        lines.append(row)

    rc = tables["skillraceclassinfo"]
    rc.require(8)
    rows = [rc.words(r) for r in rc.records]
    if any(r[3] == MASK for r in rows):
        raise DBCError("Class slot 10 is already present in SkillRaceClassInfo")
    next_id = rc.next_id()
    for skill in (*SKILLS, 55, 172, 229, 414, 415, 162, 98, 413):
        donor_skill = 38 if skill in SKILLS else skill
        donors = [r for r in rows if r[1] == donor_skill]
        if not donors:
            raise DBCError(f"Missing skill/race/class donor {donor_skill}")
        row = list(donors[0])
        row[0:4] = [next_id, skill, 1, MASK]
        row[5] = 40 if skill == 413 else 0
        rc.append(row)
        next_id += 1

    abilities = tables["skilllineability"]
    abilities.require(14)
    rows = [abilities.words(r) for r in abilities.records]
    next_id = abilities.next_id()
    for entry, skill in ((SPELL, SKILLS[0]), (197, 172), (200, 229), (202, 55),
                         (9077, 414), (9078, 415), (203, 162), (668, 98), (3127, 95)):
        donor = 1752 if entry == SPELL else entry
        row = list(next(r for r in rows if r[2] == donor))
        row[0:10] = [next_id, skill, entry, 1, MASK, 0, 0, 1, 0, 2]
        row[10:14] = [0] * 4
        abilities.append(row)
        next_id += 1

    tabs = tables["talenttab"]
    tabs.require(24)
    donors = sorted((tabs.words(r) for r in tabs.records if tabs.words(r)[20] == 8),
                    key=lambda r: r[22])
    if len(donors) != 3:
        raise DBCError("Expected three rogue talent tab donors")
    for index, (entry, (en, ru), donor) in enumerate(zip(TABS, labels, donors)):
        row = list(donor)
        row[0], row[20], row[21], row[22] = entry, MASK, 0, index
        tabs.localized(row, 1, en, ru)
        tabs.append(row)
    # Empty class tabs only; no existing talents are copied to the new class.

    changed_indices = {}
    for name in (*GT_BASE, *GT_LEVEL):
        gt = tables[name]
        gt.require(1)
        block = 1 if name in GT_BASE else 100
        if len(gt.records) != 11 * block:
            raise DBCError(f"Unexpected class block count in {name}")
        indices = list(range(9 * block, 10 * block))
        for offset, target in enumerate(indices):
            gt.records[target] = originals[name][3 * block + offset]
        changed_indices[name] = indices

    scalar = tables["gtoctclasscombatratingscalar"]
    scalar.require(2)
    donors = {scalar.words(r)[0]: scalar.words(r) for r in scalar.records}
    changed = []
    for index, raw in enumerate(scalar.records):
        row = scalar.words(raw)
        if 9 * 32 < row[0] <= 10 * 32:
            row[1] = donors[row[0] - 6 * 32][1]
            scalar.records[index] = scalar.pack(row)
            changed.append(index)
    if len(changed) != 32:
        raise DBCError("Expected 32 rating coefficients for class slot 10")
    changed_indices["gtoctclasscombatratingscalar"] = changed

    combat_manifest = None
    if combat:
        from combat_data import append_combat, generated_sources
        for path, expected in generated_sources().items():
            if not path.exists() or path.read_text(encoding="utf-8") != expected:
                raise DBCError(f"Stale shared contract: {path.name}; run combat_data.py --write")
        combat_manifest = append_combat(tables, source)
        addon = Path(__file__).resolve().parents[2] / "features/blademaster/client/ACBlademaster"
        combat_manifest["required_client_addon"] = {
            p.name: hashlib.sha256(p.read_bytes()).hexdigest() for p in sorted(addon.iterdir()) if p.is_file()}

    # Verify original records byte-for-byte, with only the unused class's gt block exempt.
    for name, old in originals.items():
        allowed = set(changed_indices.get(name, []))
        for index, record in enumerate(old):
            if index not in allowed and tables[name].records[index] != record:
                raise DBCError(f"An existing class record was modified in {name}")
    manifest = {
        "format": "blademaster.dbc-foundation/1", "class_id": CLASS, "class_mask": MASK,
        "spell_id": SPELL, "prototype_races": [1], "power": "energy",
        "status": "not-installable-without-core-sql-and-client-interface",
        "input_sha256": hashes,
        "files": {name + ".dbc": {
            "added_records": len(t.records) - len(originals[name]),
            "modified_unused_gt_records": len(changed_indices.get(name, [])),
            "sha256": hashlib.sha256(t.bytes()).hexdigest(),
        } for name, t in tables.items()},
    }
    if combat_manifest:
        manifest["combat"] = combat_manifest
    destination.parent.mkdir(parents=True, exist_ok=True)
    temporary = Path(tempfile.mkdtemp(prefix=".blademaster-", dir=destination.parent))
    try:
        folder = temporary / "DBFilesClient"
        folder.mkdir()
        for name, table in tables.items():
            data = table.bytes()
            DBC(data)  # structural round-trip validation before publication
            (folder / (name + ".dbc")).write_bytes(data)
        if combat:
            addon = Path(__file__).resolve().parents[2] / "features/blademaster/client/ACBlademaster"
            shutil.copytree(addon, temporary / "Interface/AddOns/ACBlademaster")
        (temporary / "manifest.json").write_text(json.dumps(manifest, ensure_ascii=False, indent=2),
                                                 encoding="utf-8")
        temporary.rename(destination)
    except BaseException:
        shutil.rmtree(temporary, ignore_errors=True)
        raise
    return manifest


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--input", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--combat", action="store_true", help="Internal unfinished combat iteration; not a game release")
    args = parser.parse_args()
    try:
        result = build(args.input, args.output, combat=args.combat)
    except (DBCError, OSError, StopIteration) as error:
        parser.exit(1, f"Build refused: {error}\n")
    print(f"Built {len(result['files'])} DBC files. Not an installable client patch yet.")


if __name__ == "__main__":
    main()
