"""Build an isolated UI overlay from the owner's collected 12340 client files.

No executable is run, copied or modified. Outputs are not installed into a client.
Only the exact reviewed input profile is accepted; unknown clients need review.
"""
from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path
import re
import shutil
import struct
import tempfile
import xml.etree.ElementTree as ET

from collect_client import INTERFACE_FILES

PROFILE = {
    "WoW.exe": "5eaec99ad96c721e4c4b94e50fa05069d6b725f778432bd565e4c9c12ddc4b07",
    INTERFACE_FILES[0]: "f041474fa333e063bc8b30919c9a85ddc663e86e799f59505be2d911b90cff73",
    INTERFACE_FILES[1]: "5492a4dccfc414fe1a7e8bb3f3b994d2382e65e182759a082c6d5c212cb13a1d",
    INTERFACE_FILES[2]: "258f4b99299588f34c499edbf71acf23b5600ee9d1b04d88e1bc56f7f66a2b01",
    INTERFACE_FILES[3]: "e8685d15e54a88da0ed3da7eaff7897ae2d49bd2b05a23d8b32a49ddb4fcebf2",
    INTERFACE_FILES[4]: "b0b68c5500834322ce80604768cf558ecdcf9b3ec4c15c01fcbef69fb41901ab",
    INTERFACE_FILES[5]: "3058bbae9f87a20111bdcccf35717f1dddc633933a131eb0d80dc403d1541e5f",
    INTERFACE_FILES[6]: "910db0f7359b979287fb566f574c482ce9c48eda9f978edba1a46e8ace633139",
}
MARKER = "-- Blademaster prototype UI v0.2"
# Observed in the supplied executable, consistent with the public reference:
# https://github.com/suprsokr/allow-custom-gluexml-mithril/blob/main/binary-patches/allow-custom-gluexml.json
# These are inspection assertions, NOT a recipe applied to unknown executables.
GLUE_BYTES = {0x1F41BF: b"\xEB", 0x415A25: b"\xEB", 0x415A3F: b"\x03",
              0x415A95: b"\x03", 0x415B46: b"\xEB", 0x415B5F: b"\xB8\x03\x00\x00\x00\xEB\xED"}


def sha(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def inspect_executable(data: bytes) -> dict:
    if sha(data) != PROFILE["WoW.exe"]:
        raise ValueError("Unreviewed WoW.exe; refusing to assume binary compatibility")
    pe = struct.unpack_from("<I", data, 0x3C)[0]
    if data[:2] != b"MZ" or data[pe:pe + 4] != b"PE\0\0":
        raise ValueError("Invalid PE executable")
    machine, = struct.unpack_from("<H", data, pe + 4)
    if machine != 0x14C:
        raise ValueError("Expected an x86 client")
    signature = struct.pack("<II", 0xFEEF04BD, 0x10000)
    if data.count(signature) != 1:
        raise ValueError("Expected one fixed file-version resource")
    version_at = data.index(signature)
    high, low = struct.unpack_from("<II", data, version_at + 8)
    version = [high >> 16, high & 0xFFFF, low >> 16, low & 0xFFFF]
    if version != [3, 3, 5, 12340]:
        raise ValueError("Expected client 3.3.5.12340")
    if not all(data[offset:offset + len(value)] == value for offset, value in GLUE_BYTES.items()):
        raise ValueError("Reviewed GlueXML patch signature no longer matches")
    characteristics, = struct.unpack_from("<H", data, pe + 22)
    return {"sha256": sha(data), "version": version, "architecture": "x86",
            "large_address_aware": bool(characteristics & 0x20),
            "custom_gluexml_signature": "already_present", "modified": False,
            "runtime_verified": False}


def once(text: str, old: str, new: str) -> str:
    if text.count(old) != 1:
        raise ValueError("Interface anchor is missing or ambiguous: " + old[:80])
    return text.replace(old, new, 1)


def table_entry(text: str, table: str, entry: str) -> str:
    return once(text, table + " = {", table + " = {\r\n" + entry)


def class_button_xml() -> str:
    """Eleven native 38px buttons, six plus five, in the existing reserved band."""
    buttons = []
    for index in range(11):
        x = -97.5 + (index % 6) * 39
        y = -463 - (index // 6) * 44
        buttons.append(
            f'<CheckButton name="CharacterCreateClassButton{index + 1}" '
            f'inherits="CharacterCreateClassButtonTemplate" id="{index + 1}">\r\n'
            f'\t<Anchors><Anchor point="TOP" relativeTo="CharacterCreateConfigurationFrame" '
            f'relativePoint="TOP" x="{x:g}" y="{y:g}"/></Anchors>\r\n'
            '\t</CheckButton>')
    return "\r\n".join(buttons)


def relayout_class_buttons(xml: str, *, expected_count: int) -> str:
    pattern = r'<CheckButton name="CharacterCreateClassButton(\d+)" inherits="CharacterCreateClassButtonTemplate" id="\d+"[^>]*>.*?</CheckButton>'
    matches = list(re.finditer(pattern, xml, re.DOTALL))
    if [int(m[1]) for m in matches] != list(range(1, expected_count + 1)):
        raise ValueError(f"Expected exactly {expected_count} class buttons in order")
    # Do not silently discard any unrelated controls between button blocks.
    for left, right in zip(matches, matches[1:]):
        if xml[left.end():right.start()].strip():
            raise ValueError("Class buttons are not a contiguous group")
    result = xml[:matches[0].start()] + class_button_xml() + xml[matches[-1].end():]
    ET.fromstring(result)
    return result


def transform(files: dict[str, bytes]) -> dict[str, bytes]:
    text = {name: data.decode("utf-8") for name, data in files.items()}
    if any("BLADEMASTER" in value or MARKER in value for value in text.values()):
        raise ValueError("Blademaster is already defined in the input interface")
    lua, xml, glue, constants = INTERFACE_FILES[:4]
    # Enumeration indices are not class IDs. Preserve the engine's GetAvailableClasses order.
    text[lua] = once(text[lua], "MAX_CLASSES_PER_RACE = 10;", "MAX_CLASSES_PER_RACE = 11;")
    text[lua] = table_entry(text[lua], "CLASS_ICON_TCOORDS",
                           '\t["BLADEMASTER"] = {0, 0.25, 0, 0.25}, -- temporary warrior icon')

    # Keep native scale: XML anchor offsets belong to the parent coordinate
    # system. Dividing offsets by a child scale moved the grid into customization.
    text[xml] = relayout_class_buttons(text[xml], expected_count=10)

    text[constants] = table_entry(text[constants], "RAID_CLASS_COLORS",
                                  '\t["BLADEMASTER"] = { r = 217/255, g = 164/255, b = 65/255 },')
    text[constants] = table_entry(text[constants], "CLASS_SORT_ORDER", '\t"BLADEMASTER",')
    text[constants] = table_entry(text[constants], "CLASS_ICON_TCOORDS",
                                  '\t["BLADEMASTER"] = {0, 0.25, 0, 0.25}, -- temporary warrior icon')
    description = (
        "Мастер клинка сражается двуручным мечом, топором или древковым оружием, "
        "расходуя энергию на боевые приемы. Основная характеристика — ловкость.|n|n"
        "Мастерство клинка развивает непрерывное наступление, Обман — боевые образы, "
        "а Мастер обороны — уклонение, парирование и контратаки. "
        "Технический прототип: полный набор способностей и талантов еще не реализован."
    )
    lines = [MARKER, 'BLADEMASTER_DISABLED = "Недоступно для выбранной расы в прототипе.";',
             f'CLASS_BLADEMASTER = "{description}";', 'CLASS_BLADEMASTER_FEMALE = CLASS_BLADEMASTER;']
    info = ["Роли: нанесение урона, танкование", "Двуручные мечи, топоры и древковое оружие",
            "Кожаная броня; кольчуга с 40 уровня", "Использует энергию", "Основная характеристика: ловкость"]
    lines.extend(f'CLASS_INFO_BLADEMASTER{i} = "- {value}";' for i, value in enumerate(info))
    text[glue] += "\r\n" + "\r\n".join(lines) + "\r\n"
    return {name: text[name].encode("utf-8") for name in (lua, xml, glue, constants)}


def build(source: Path, destination: Path) -> dict:
    source, destination = source.resolve(), destination.resolve()
    if destination.exists() or destination == source or source in destination.parents:
        raise ValueError("Output must be a new directory outside the source")
    files = {name: (source / name).read_bytes() for name in PROFILE}
    for name, data in files.items():
        if sha(data) != PROFILE[name]:
            raise ValueError("Unreviewed input file: " + name)
    manifest = json.loads((source / "manifest.json").read_text(encoding="utf-8"))
    if manifest.get("format") != "blademaster.client-input/1" or manifest.get("locale") != "ruRU":
        raise ValueError("Expected a ruRU collector manifest")
    if manifest.get("missing") or manifest.get("wow_exe_sha256") != sha(files["WoW.exe"]):
        raise ValueError("Incomplete or mismatched collector manifest")
    for name in INTERFACE_FILES:
        if manifest["files"][name]["sha256"] != sha(files[name]):
            raise ValueError("Collector hash mismatch: " + name)
    executable = inspect_executable(files["WoW.exe"])
    output = transform({name: files[name] for name in INTERFACE_FILES})
    report = {"format": "blademaster.interface/1", "prototype": "0.2", "locale": "ruRU",
              "executable": executable, "input_sha256": {n: sha(v) for n, v in files.items()},
              "output_sha256": {n: sha(v) for n, v in output.items()},
              "audited_unchanged": list(INTERFACE_FILES[4:]),
              "temporary_icon": "warrior atlas cell; no new texture required",
              "runtime_verified": False,
              "notes": ["Talent and achievement Lua contain no fixed class-token lists to extend.",
                        "Talent tabs retain existing background paths in the DBC prototype.",
                        "Requires matching core, SQL and DBC; overlay alone is not playable."]}
    destination.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=destination.parent) as temp:
        staging = Path(temp) / "overlay"
        staging.mkdir()
        for name, data in output.items():
            path = staging / name
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_bytes(data)
        (staging / "interface-manifest.json").write_text(
            json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        shutil.move(str(staging), str(destination))
    return report


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--input", type=Path, required=True, help="Extracted collector ZIP")
    parser.add_argument("--output", type=Path, required=True, help="New overlay directory")
    args = parser.parse_args()
    result = build(args.input, args.output)
    print(f"Prepared {len(result['output_sha256'])} UI files; WoW.exe unchanged; not installed")
