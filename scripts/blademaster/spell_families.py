"""Private family and stable 96-bit masks for native server/client spell modifiers."""
from dbc import DBC, DBCError

FAMILY = 18
# Append-only: these indices are shared with the client's spell-mod packets.
BITS = {code: 1 << index for index, code in enumerate(
    ("A01", "A02", "A03", "A04", "A05", "A06", "A07", "T1_07", "T1_13", "T1_27", "T2_07", "T2_13", "M02", "M03", "T3_07", "T3_13", "C04", "C02", "D04"))}


def mask(codes):
    result = 0
    for code in codes:
        if code not in BITS:
            raise DBCError("Unknown private spell flag: " + code)
        result |= BITS[code]
    if not result:
        raise DBCError("A private spell modifier must have an explicit nonempty mask")
    return result


def apply(tables, source, abilities, nodes):
    # Refuse a pre-existing claim on the private family before emitting output.
    files = {p.name.lower(): p for p in source.iterdir() if p.is_file()}
    old = DBC.read(files["spell.dbc"])
    if any(old.words(r)[208] == FAMILY for r in old.records):
        raise DBCError("Family 18 is already occupied in the input Spell.dbc")
    classes = tables["chrclasses"]
    for index, record in enumerate(classes.records):
        row = classes.words(record)
        if row[0] == 10:
            row[56] = FAMILY  # ChrClasses.SpellClassSet; word 3 is NOT this field
            classes.records[index] = classes.pack(row)
        elif row[56] == FAMILY:
            raise DBCError("Another class already owns SpellClassSet 18")
    mapping = {abilities[code]["spell_id"]: bit for code, bit in BITS.items() if code in abilities}
    mapping.update({entry: BITS[code] for code in BITS if code in nodes
                    for entry in nodes[code]["rank_spell_ids"]})
    # Read-only native cost references; blocked from casting by their SpellScript.
    mapping.update({903010: BITS["A03"], 903011: BITS["A03"]})
    spells = tables["spell"]
    for index in range(len(old.records), len(spells.records)):
        row = spells.words(spells.records[index])
        row[208], row[209:212] = FAMILY, [mapping.get(row[0], 0), 0, 0]
        spells.records[index] = spells.pack(row)
