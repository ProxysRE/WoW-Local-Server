"""Package the matching DBC/UI prototype into a new, uninstalled MPQ bundle.

Uses the owner's WoWMapTools StormLib reader plus the public StormLib archive
creation API. No library is downloaded, and no existing client is opened for write.
"""
import argparse
import ctypes as C
import hashlib
import importlib.util
import json
import os
from pathlib import Path
import shutil
import tempfile

from build_dbc import build as build_dbc
from build_interface import build as build_interface

U32 = C.c_uint32
HANDLE = C.c_void_p


def load_storm(tools: Path, library: Path):
    reader = tools / "wowmap/mpq.py"
    spec = importlib.util.spec_from_file_location("blademaster_mpq_reader", reader)
    if spec is None or spec.loader is None:
        raise ValueError("Missing WoWMapTools reader")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module.Storm(library)


def write_mpq(storm, output: Path, files: dict[str, Path]) -> dict:
    if output.exists():
        raise ValueError("Existing MPQs are never overwritten")
    names = list(files)
    if len({n.replace("\\", "/").lower() for n in names}) != len(names):
        raise ValueError("Case-insensitive MPQ filename collision")
    for name in names:
        if not name.isascii() or name.startswith(("/", "\\")) or ".." in name.replace("\\", "/").split("/"):
            raise ValueError("Invalid archive path: " + name)
    path_type = C.c_wchar_p if os.name == "nt" else C.c_char_p
    create = storm.bind("SFileCreateArchive", [path_type, U32, U32, C.POINTER(HANDLE)], C.c_bool)
    add = storm.bind("SFileAddFileEx", [HANDLE, path_type, C.c_char_p, U32, U32, U32], C.c_bool)
    handle = HANDLE()
    old_locale = storm.lib.SFileSetLocale(0)  # neutral entries also resolve from ruRU
    try:
        # V1 + listfile, no encryption or incremental/binary patch entries.
        if not create(storm.path_arg(output), 0x00100000, max(32, len(files) * 2), C.byref(handle)):
            raise OSError(f"MPQ creation failed: {storm.error()}")
        for name, path in sorted(files.items()):
            if not add(handle, storm.path_arg(path), name.replace("/", "\\").encode("ascii"),
                       0x00000200, 0x02, 0x02):  # compression flag + zlib
                raise OSError(f"MPQ add failed for {name}: {storm.error()}")
        if not storm.lib.SFileCloseArchive(handle):
            raise OSError(f"MPQ close failed: {storm.error()}")
        handle = HANDLE()
    except Exception:
        if handle.value:
            storm.lib.SFileCloseArchive(handle)
        output.unlink(missing_ok=True)
        raise
    finally:
        storm.lib.SFileSetLocale(old_locale)
    hashes = {}
    try:
        with storm.open(output) as archive:
            for name, path in sorted(files.items()):
                original = path.read_bytes()
                for locale in (0, 1049):
                    if archive.read(name.replace("/", "\\"), locale=locale) != original:
                        raise ValueError("MPQ round-trip mismatch: " + name)
                hashes[name] = hashlib.sha256(original).hexdigest()
    except Exception:
        output.unlink(missing_ok=True)
        raise
    return hashes


def archive_files(dbc_directory, ui_directory, ui_report, addon_directory=None):
    files = {"DBFilesClient/" + p.name: p for p in dbc_directory.glob('*.dbc')}
    files.update({name: ui_directory / name for name in ui_report['output_sha256']})
    if addon_directory is not None:
        files.update({'Interface/AddOns/ACBlademaster/' + p.name: p
                      for p in addon_directory.iterdir() if p.is_file()})
    return files


def package(dbc: Path, client_input: Path, tools: Path, library: Path, output: Path, *, combat: bool = False) -> dict:
    output = output.resolve()
    if output.exists():
        raise ValueError("Output must be a new directory")
    for source in (dbc, client_input, tools):
        source = source.resolve()
        if output == source or source in output.parents:
            raise ValueError("Output cannot be inside an input directory")
    storm = load_storm(tools.resolve(), library.resolve())
    output.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=output.parent) as temp:
        staging = Path(temp) / "bundle"
        staging.mkdir()
        build_dbc(dbc, staging / "server-data", combat=combat)
        ui_report = build_interface(client_input, staging / "ui-overlay")
        files = archive_files(staging / 'server-data/DBFilesClient', staging / 'ui-overlay', ui_report,
                              staging / 'server-data/Interface/AddOns/ACBlademaster' if combat else None)
        mpq = staging / "client/Data/ruRU/patch-ruRU-B.MPQ"
        mpq.parent.mkdir(parents=True)
        hashes = write_mpq(storm, mpq, files)
        result = {"format": "blademaster.client-package/1", "prototype": "full-class-sources" if combat else "0.2", "combat": combat,
                  "install_ready": False, "runtime_verified": False,
                  "mpq": mpq.relative_to(staging).as_posix(),
                  "mpq_sha256": hashlib.sha256(mpq.read_bytes()).hexdigest(),
                  "verified_entries": hashes, "verified_locales": [0, 1049],
                  "dbc_manifest": "server-data/manifest.json",
                  "interface_manifest": "ui-overlay/interface-manifest.json",
                  "class_id": 10, "executable_modified": False}
        (staging / "package-manifest.json").write_text(
            json.dumps(result, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        (staging / "README.txt").write_text(
            ("Мастер клинка — полный класс, технический кандидат.\n\n" if combat else
             "Мастер клинка DEV0.2 — промежуточный технический пакет.\n\n") +
            "НЕ УСТАНАВЛИВАТЬ отдельно в рабочий клиент/сервер. Серверный патч и SQL\n"
            "еще не прошли совместную компиляцию и игровой прогон. Боты не изменяются.\n"
            f"MPQ содержит {len(hashes)} файлов DBC/UI/аддона. Все извлечены обратно\n"
            "и сверены побайтно. Это проверка упаковки, а не запуска игры.\n"
            "WoW.exe в пакет не входит и не изменяется. Пакет подготовлен для\n"
            "проверенной ruRU-сборки 3.3.5.12340 с уже измененной загрузкой GlueXML.\n"
            "Перед будущим тестом нужны отдельные копии клиента/сервера и баз.\n",
            encoding="utf-8")
        shutil.move(str(staging), str(output))
    return result


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--dbc", required=True, type=Path)
    parser.add_argument("--client-input", required=True, type=Path)
    parser.add_argument("--tools", required=True, type=Path)
    parser.add_argument("--stormlib", required=True, type=Path)
    parser.add_argument("--output", required=True, type=Path)
    parser.add_argument("--combat", action="store_true", help="Include all class talents and mandatory cost addon")
    args = parser.parse_args()
    report = package(args.dbc, args.client_input, args.tools, args.stormlib, args.output, combat=args.combat)
    print(f"Packaged and read-back verified {len(report['verified_entries'])} MPQ entries; not installed")
