"""Read-only collection of the small client files needed for the class prototype.

Uses the owner's existing WoWMapTools StormLib reader; no DLL is downloaded or run
from an unverified source. No client file is changed and no upload is performed.
"""
import argparse
from contextlib import ExitStack
import hashlib
import importlib.util
import json
import os
from pathlib import Path
import re
import tempfile
from zipfile import ZipFile, ZIP_DEFLATED

INTERFACE_FILES = (
    "Interface/GlueXML/CharacterCreate.lua",
    "Interface/GlueXML/CharacterCreate.xml",
    "Interface/GlueXML/GlueStrings.lua",
    "Interface/FrameXML/Constants.lua",
    "Interface/FrameXML/GlobalStrings.lua",
    "Interface/AddOns/Blizzard_TalentUI/Blizzard_TalentUI.lua",
    "Interface/AddOns/Blizzard_AchievementUI/Blizzard_AchievementUI.lua",
)
LOCALES = {"enUS": 1033, "enGB": 2057, "deDE": 1031, "frFR": 1036,
           "ruRU": 1049, "esES": 3082, "esMX": 2058, "koKR": 1042,
           "zhCN": 2052, "zhTW": 1028}


def archive_key(path: Path, data: Path):
    name = path.name.lower()
    locale = path.parent != data
    if name.startswith("patch"):
        standard = re.fullmatch(r"patch(?:-[a-z]{4})?(?:-(\d+))?\.mpq", name)
        # Letter-named custom patches follow numbered patches. Record the order:
        # a nonstandard loader may use another precedence and needs review.
        if standard:
            return (3, int(standard.group(1) or 1), locale, name)
        return (4, 0, name, locale)
    family = next((i for i, prefix in enumerate(("common", "expansion", "lichking"))
                   if name.startswith(prefix)), 0)
    return (family, 0, name, locale)


def collect(client: Path, tools: Path, output: Path, library: Path | None = None, locale="ruRU"):
    client, tools, output = client.resolve(), tools.resolve(), output.resolve()
    if output.exists():
        raise ValueError("Output already exists; choose a new ZIP filename")
    if not (client / "WoW.exe").is_file() or not (client / "Data").is_dir():
        raise ValueError("Choose the client root containing WoW.exe and Data")
    reader = tools / "wowmap/mpq.py"
    if not reader.is_file():
        raise ValueError("Choose the existing WoWMapTools folder containing wowmap/mpq.py")
    spec = importlib.util.spec_from_file_location("blademaster_storm_reader", reader)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    library = library or tools / "tools/StormLib.dll"
    storm = module.Storm(library)
    data = client / "Data"
    if locale not in LOCALES:
        raise ValueError("Unsupported client locale")
    archives = sorted((p for p in data.rglob("*") if p.is_file() and p.suffix.lower() == ".mpq"
                       and (p.parent == data or p.parent == data / locale)),
                      key=lambda p: archive_key(p, data))
    if not archives:
        raise ValueError("No MPQ archives found")
    found = {}
    sources = {}
    with ExitStack() as stack:
        opened = [(p, stack.enter_context(storm.open(p))) for p in archives]
        for name in INTERFACE_FILES:
            # Honor already-extracted loose files when explicitly present.
            loose = client / name
            if loose.is_file():
                found[name] = loose.read_bytes()
                sources[name] = "loose:" + name
                continue
            for path, archive in opened:
                try:
                    raw = archive.read(name.replace("/", "\\"), locale=LOCALES[locale],
                                       max_bytes=8 * 1024 * 1024)
                except OSError as error:
                    if re.search(r"error (2|3)\)", str(error)):
                        continue
                    raise
                if raw.startswith(b"PTCH"):
                    raise ValueError(f"Delta-patched {name} needs extraction with the client's patch chain")
                found[name] = raw
                sources[name] = str(path.relative_to(client))
    executable = (client / "WoW.exe").read_bytes()
    if not executable.startswith(b"MZ"):
        raise ValueError("WoW.exe is not a PE executable")
    missing = sorted(set(INTERFACE_FILES) - set(found))
    manifest = {
        "format": "blademaster.client-input/1", "locale": locale, "missing": missing,
        "files": {name: {"source": sources[name], "sha256": hashlib.sha256(raw).hexdigest()}
                  for name, raw in found.items()},
        "wow_exe_sha256": hashlib.sha256(executable).hexdigest(),
        "archive_order": [str(p.relative_to(client)) for p in archives],
        "archive_order_note": "Natural patch ordering; verify custom-loader precedence before patching.",
    }
    output.parent.mkdir(parents=True, exist_ok=True)
    handle, temporary = tempfile.mkstemp(prefix=".blademaster-input-", suffix=".zip", dir=output.parent)
    os.close(handle)
    try:
        with ZipFile(temporary, "w", ZIP_DEFLATED) as bundle:
            for name, raw in found.items():
                bundle.writestr(name, raw)
            bundle.writestr("WoW.exe", executable)
            bundle.writestr("manifest.json", json.dumps(manifest, ensure_ascii=False, indent=2))
        Path(temporary).replace(output)
    except BaseException:
        Path(temporary).unlink(missing_ok=True)
        raise
    return manifest


def choose_folder(title):
    import tkinter as tk
    from tkinter import filedialog
    root = tk.Tk()
    root.withdraw()
    result = filedialog.askdirectory(title=title)
    root.destroy()
    if not result:
        raise ValueError("Cancelled")
    return Path(result)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--client", type=Path)
    parser.add_argument("--tools", type=Path)
    parser.add_argument("--stormlib", type=Path)
    parser.add_argument("--locale", choices=sorted(LOCALES), default="ruRU")
    parser.add_argument("--output", type=Path, default=Path("Blademaster_Client_Input.zip"))
    args = parser.parse_args()
    try:
        client = args.client or choose_folder("Папка клиента WoW: содержит WoW.exe и Data")
        tools = args.tools or choose_folder("Папка WoWMapTools: содержит wowmap и tools/StormLib.dll")
        result = collect(client, tools, args.output, args.stormlib, args.locale)
    except (OSError, ValueError, ImportError) as error:
        parser.exit(1, f"Collection failed: {error}\n")
    print(f"Created: {args.output.resolve()}")
    if result["missing"]:
        print("Missing files: " + ", ".join(result["missing"]))
    print("The client was not changed. Upload this ZIP to your existing WoW DBC folder.")


if __name__ == "__main__":
    main()
