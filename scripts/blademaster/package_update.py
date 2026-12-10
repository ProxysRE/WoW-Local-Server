"""Build public runtime updater; add private client data locally, never in CI."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import shutil

ROOT = Path(__file__).resolve().parents[2]
EXE_HASH = '5eaec99ad96c721e4c4b94e50fa05069d6b725f778432bd565e4c9c12ddc4b07'
BUILD_COMMIT = os.environ.get('BLADEMASTER_BUILD_COMMIT', '443900243df4bf0b6d03c6e02ed4efd0c377b06c')
BUILD_RUN = int(os.environ.get('BLADEMASTER_BUILD_RUN', '48177732099'))


def digest(path):
    with path.open('rb') as stream:
        return hashlib.file_digest(stream, 'sha256').hexdigest()


def copy_tree(source, destination):
    if not source.is_dir():
        raise ValueError(f'Missing source directory: {source}')
    shutil.copytree(source, destination, dirs_exist_ok=True)


def manifest(output, complete):
    entries = []
    for directory, role in [('Server', 'server'), ('Tools', 'tool'),
                            ('Client', 'client'), ('ServerData', 'dbc'), ('SQL', 'sql')]:
        for path in sorted((output / directory).rglob('*')):
            # upload-artifact omits hidden placeholder files; they are not runtime data.
            if path.is_file() and path.name not in {'.gitkeep', '.dummy'}:
                entries.append(dict(path=path.relative_to(output).as_posix(), role=role, sha256=digest(path)))
    if complete:
        assert sum(x['role'] == 'dbc' for x in entries) in (18, 19)
        assert sum(x['role'] == 'sql' for x in entries) == 11
    value = dict(format='blademaster.update/1', complete=complete, source_commit=BUILD_COMMIT,
                 source_run=BUILD_RUN, client_exe_sha256=EXE_HASH,
                 previous_class_mpq_sha256=[], files=entries)
    (output / 'Update-Manifest.json').write_text(json.dumps(value, indent=2) + '\n', encoding='utf-8')


def public(runtime, mysql, output):
    if output.exists():
        raise ValueError('Output already exists')
    output.mkdir(parents=True)
    server = runtime / 'Server'
    licenses = output / 'Licenses'
    licenses.mkdir()
    for name in ['LICENSE', 'AUTHORS']:
        shutil.copy2(runtime / 'Source' / name, licenses / ('AzerothCore-' + name))
    shutil.copy2(ROOT / 'sources.lock.json', output / 'sources.lock.json')
    for name in ['worldserver.exe', 'authserver.exe', 'mysql.exe']:
        target = output / 'Server' / name
        target.parent.mkdir(exist_ok=True)
        shutil.copy2(server / name, target)
    for path in server.glob('*.dll'):
        shutil.copy2(path, output / 'Server' / path.name)
    copy_tree(server / 'Source/data/sql/updates', output / 'Server/Source/data/sql/updates')
    copy_tree(server / 'Source/modules/mod-playerbots/data/sql/playerbots/updates',
              output / 'Server/Source/modules/mod-playerbots/data/sql/playerbots/updates')
    # Keep prior custom auction migration available; no existing module settings change.
    for auction in sorted((ROOT / 'overlays/mod-ah-bot/data/sql/db-world').glob('*.sql')):
        destination = output / 'Server/Source/data/sql/custom/db_world' / auction.name
        destination.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(auction, destination)
    tools = output / 'Tools'
    tools.mkdir()
    for name in ['mysqldump.exe', 'mysql.exe']:
        shutil.copy2(mysql / 'bin' / name, tools / name)
    for path in [*mysql.glob('bin/*.dll'), *mysql.glob('lib/*.dll'), *server.glob('*.dll')]:
        shutil.copy2(path, tools / path.name)
    for pattern in ['LICENSE*', 'README*', 'docs/INFO*']:
        for path in mysql.glob(pattern):
            if path.is_file():
                shutil.copy2(path, tools / ('MySQL-' + path.name))
    for source, target in [('install-update.ps1', 'Install-Update.ps1'),
                           ('update-common.ps1', 'Update-Common.ps1'),
                           ('restore-update.ps1', 'Restore-Update.ps1')]:
        shutil.copy2(ROOT / 'scripts/blademaster' / source, output / target)
    shutil.copy2(ROOT / 'docs/BLADEMASTER_UPDATE_RU.md', output / 'UPDATE_RU.md')
    (output / 'BUILD-PROOF.json').write_text(json.dumps(dict(
        source_commit=BUILD_COMMIT, source_run=BUILD_RUN, cpp_compiled=True,
        runtime_verified=False, private_client_data_included=False), indent=2) + '\n', encoding='utf-8')
    manifest(output, False)


def combine(base, private, output):
    if output.exists():
        raise ValueError('Output already exists')
    # Verify both inputs before copying any part of the private combined delivery.
    value = json.loads((base / 'Update-Manifest.json').read_text(encoding='utf-8-sig'))
    for item in value['files']:
        if digest(base / item['path']) != item['sha256']:
            raise ValueError('Public runtime hash mismatch')
    hashes = json.loads((private / 'SHA256.json').read_text(encoding='utf-8-sig'))
    if not isinstance(hashes, dict):
        raise ValueError('Unsupported private package hash map')
    for name, expected in hashes.items():
        if digest(private / name) != expected:
            raise ValueError(f'Private package hash mismatch: {name}')
    copy_tree(base, output)
    for name in ['Client', 'ServerData', 'SQL']:
        copy_tree(private / name, output / name)
    copy_tree(private / 'Reports', output / 'Reports')
    manifest(output, True)
    proof = json.loads((output / 'BUILD-PROOF.json').read_text(encoding='utf-8'))
    proof['private_client_data_included'] = True
    (output / 'BUILD-PROOF.json').write_text(json.dumps(proof, indent=2) + '\n', encoding='utf-8')


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest='command', required=True)
    make = sub.add_parser('public')
    make.add_argument('--runtime', type=Path, required=True)
    make.add_argument('--mysql', type=Path, required=True)
    make.add_argument('--output', type=Path, required=True)
    merge = sub.add_parser('combine')
    merge.add_argument('--base', type=Path, required=True)
    merge.add_argument('--private', type=Path, required=True)
    merge.add_argument('--output', type=Path, required=True)
    args = vars(parser.parse_args())
    command = args.pop('command')
    (public if command == 'public' else combine)(**args)


if __name__ == '__main__':
    main()
