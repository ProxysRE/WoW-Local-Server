"""Stage and verify the full class together; never build C++, import SQL or install."""
import argparse
import hashlib
import json
from pathlib import Path, PurePosixPath
import shutil
import tempfile

from build_dbc import build as build_dbc
from build_interface import build as build_interface
from dbc import DBC

ROOT = Path(__file__).resolve().parents[2]
SQL_ORDER = ('001_prototype_world.sql', '002_combat_scripts.sql', '003_image_template.sql',
             '004_attack_power_group.sql', '005_mastery_procs.sql', '006_deception_charges.sql',
             '007_defense_procs.sql', '008_training.sql', '009_northshire_start.sql',
             '010_live_stat_coefficients.sql', '011_town_trainers.sql')


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def inventory(folder):
    result = {}
    for path in sorted(folder.rglob('*')):
        if path.is_symlink():
            raise ValueError('Symlinks are not supported in a bundle')
        if path.is_file() and path != folder / 'bundle-manifest.json':
            result[path.relative_to(folder).as_posix()] = digest(path)
    return result


def checked_path(root, relative):
    path = PurePosixPath(relative)
    if path.is_absolute() or not path.parts or '..' in path.parts or '\\' in relative or ':' in relative:
        raise ValueError('Invalid bundle path')
    resolved = (root / relative).resolve()
    if root not in resolved.parents:
        raise ValueError('Bundle path escapes its root')
    return resolved


def verify(folder):
    folder = folder.resolve()
    if (folder / 'bundle-manifest.json').is_symlink():
        raise ValueError('Linked manifest is not supported')
    report = json.loads((folder / 'bundle-manifest.json').read_text(encoding='utf-8'))
    if report.get('format') != 'blademaster.full-source-bundle/1' or report.get('install_ready') is not False:
        raise ValueError('Unknown or falsely install-ready bundle')
    for name in report['files']:
        checked_path(folder, name)
    required = {'README.md', 'source/patches/blademaster-core.patch'} | {
        'source/scripts/blademaster/' + name for name in (
            'build_dbc.py', 'build_interface.py', 'combat_data.py', 'prepare_bundle.py', 'package_client.py')}
    if not required.issubset(report['files']):
        raise ValueError('Missing reproducible source tools')
    if inventory(folder) != report['files']:
        raise ValueError('Missing, extra, changed or linked bundle file')
    if any(Path(name).suffix.lower() == '.exe' for name in report['files']):
        raise ValueError('Executables must not be included')
    if report.get('class_id') != 10 or any(report.get(key) is not False for key in (
            'cpp_compiled', 'runtime_verified', 'mpq_built', 'sql_imported')):
        raise ValueError('Wrong class or misleading candidate status')
    dbc = json.loads((folder / 'server/dbc-manifest.json').read_text(encoding='utf-8'))
    combat = dbc.get('combat', {})
    if len(combat.get('implemented_codes', [])) != 27 or len(combat.get('implemented_talents', [])) != 81:
        raise ValueError('Incomplete class data')
    for name, metadata in dbc['files'].items():
        server = folder / 'server/dbc' / name
        client = folder / 'client/patch-content/DBFilesClient' / name
        if digest(server) != metadata['sha256'] or server.read_bytes() != client.read_bytes():
            raise ValueError('Server/client DBC mismatch: ' + name)
    addon = combat['required_client_addon']
    if set(addon) != {'Cost.lua', 'Data.lua', 'ACBlademaster.toc'}:
        raise ValueError('Incomplete required cost addon')
    for name, expected in addon.items():
        if digest(checked_path(folder, 'client/Interface/AddOns/ACBlademaster/' + name)) != expected:
            raise ValueError('Required cost addon mismatch')
    ui = json.loads((folder / 'client/interface-manifest.json').read_text(encoding='utf-8'))
    for name, expected in ui['output_sha256'].items():
        if digest(checked_path(folder, 'client/patch-content/' + name)) != expected:
            raise ValueError('Client overlay mismatch')
    source = folder / 'source'
    if json.loads((source / 'sources.lock.json').read_text(encoding='utf-8')) != report['source_pins']:
        raise ValueError('Source revision pins mismatch')
    for name, expected in combat['design_sha256'].items():
        if digest(checked_path(source, 'features/blademaster/' + name)) != expected:
            raise ValueError('Class tuning/source mismatch')
    if report.get('sql_order') != ['server/sql/' + name for name in SQL_ORDER]:
        raise ValueError('Wrong SQL import order')
    for name in SQL_ORDER:
        if (folder / 'server/sql' / name).read_bytes() != (source / 'features/blademaster/sql' / name).read_bytes():
            raise ValueError('SQL/source mismatch')
    talents = DBC.read(folder / 'server/dbc/talent.dbc')
    for tab in (9400, 9401, 9402):
        if sum(talents.words(row)[1] == tab for row in talents.records) != 27:
            raise ValueError('Incomplete talent tree')
    return report


def prepare(dbc_input, client_input, output):
    dbc_input, client_input, output = (p.resolve() for p in (dbc_input, client_input, output))
    if output.exists():
        raise ValueError('Output must be a new directory')
    for source in (dbc_input, client_input, ROOT / 'features', ROOT / 'scripts', ROOT / 'patches'):
        if output == source or source in output.parents:
            raise ValueError('Output cannot be inside source data')
    output.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=output.parent) as temp:
        root = Path(temp) / 'bundle'
        root.mkdir()
        ui = build_interface(client_input, root / 'ui-build')
        dbc = build_dbc(dbc_input, root / 'dbc-build', combat=True)
        (root / 'server').mkdir()
        shutil.copytree(root / 'dbc-build/DBFilesClient', root / 'server/dbc')
        shutil.copy2(root / 'dbc-build/manifest.json', root / 'server/dbc-manifest.json')
        client = root / 'client'
        shutil.copytree(root / 'dbc-build/DBFilesClient', client / 'patch-content/DBFilesClient')
        shutil.copytree(root / 'dbc-build/Interface', client / 'Interface')
        for name in ui['output_sha256']:
            target = client / 'patch-content' / name
            target.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(root / 'ui-build' / name, target)
        shutil.copy2(root / 'ui-build/interface-manifest.json', client / 'interface-manifest.json')
        shutil.rmtree(root / 'ui-build')
        shutil.rmtree(root / 'dbc-build')
        feature = ROOT / 'features/blademaster'
        shutil.copytree(feature, root / 'source/features/blademaster')
        (root / 'source/patches').mkdir()
        shutil.copy2(ROOT / 'patches/blademaster-core.patch', root / 'source/patches/blademaster-core.patch')
        shutil.copy2(ROOT / 'sources.lock.json', root / 'source/sources.lock.json')
        (root / 'source/scripts/blademaster').mkdir(parents=True)
        for script in (ROOT / 'scripts/blademaster').glob('*.py'):
            shutil.copy2(script, root / 'source/scripts/blademaster' / script.name)
        shutil.copy2(feature / 'BUNDLE.md', root / 'README.md')
        (root / 'server/sql').mkdir()
        for name in SQL_ORDER:
            shutil.copy2(feature / 'sql' / name, root / 'server/sql' / name)
        report = {
            'format': 'blademaster.full-source-bundle/1', 'class_id': 10,
            'install_ready': False, 'cpp_compiled': False, 'runtime_verified': False,
            'mpq_built': False, 'sql_imported': False, 'target': 'Windows / 3.3.5a ruRU 12340',
            'dbc_overrides_only': True, 'dbc_count': len(dbc['files']),
            'general_abilities': 27, 'talent_nodes': 81,
            'sql_order': ['server/sql/' + name for name in SQL_ORDER],
            'source_pins': json.loads((ROOT / 'sources.lock.json').read_text(encoding='utf-8')),
            'files': inventory(root),
        }
        (root / 'bundle-manifest.json').write_text(json.dumps(report, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
        verify(root)
        root.rename(output)
    return report


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--dbc', type=Path)
    parser.add_argument('--client-input', type=Path)
    parser.add_argument('--output', type=Path)
    parser.add_argument('--verify', type=Path)
    args = parser.parse_args()
    if args.verify:
        result = verify(args.verify)
    else:
        if not all((args.dbc, args.client_input, args.output)):
            parser.error('--dbc, --client-input and --output are required for staging')
        result = prepare(args.dbc, args.client_input, args.output)
    print(f"Verified {len(result['files'])} files; 27 abilities / 81 talents; source candidate, not installed")
