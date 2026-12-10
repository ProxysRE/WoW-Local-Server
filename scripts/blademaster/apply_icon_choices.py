"""Apply a private visual review to owned class spell rows, never their mechanics."""
import argparse
import hashlib
import json
from pathlib import Path
from dbc import DBC, DBCError


def apply_choices(spells, spell_icons, proposals, choices):
    if proposals.get('format') != 'blademaster.icon-proposals/1' or choices.get('format') != 'blademaster.icon-review/1':
        raise DBCError('Unknown icon review format')
    entries = proposals['entries']
    by_code = {entry['code']: entry for entry in entries}
    selected = choices['selections']
    if len(by_code) != len(entries) or set(selected) != set(by_code):
        raise DBCError('Incomplete, duplicated or unknown review codes')
    icon_paths = {}
    for raw in spell_icons.records:
        row = spell_icons.words(raw)
        path = bytes(spell_icons.strings[row[1]:]).split(b'\0')[0].decode('utf-8')
        icon_paths[row[0]] = path.lower().replace('\\', '/').removesuffix('.blp')
    rows = {spells.words(raw)[0]: index for index, raw in enumerate(spells.records)}
    resolved, targets, report = {}, {}, []
    for code, entry in by_code.items():
        ids = entry['spell_ids']
        if not ids or any(not 900000 <= sid <= 903999 or sid not in rows for sid in ids):
            raise DBCError('Review references an unowned or absent spell')
        value = selected[code]
        if value == 'Сейчас':
            icon_id = spells.words(spells.records[rows[ids[0]]])[133]
        elif value in ('A', 'B'):
            index = ord(value) - ord('A')
            if index >= len(entry['candidates']):
                raise DBCError('Missing candidate for ' + code)
            candidate = entry['candidates'][index]
            path = candidate['path'].lower().replace('\\', '/').removesuffix('.blp')
            available = [i for i in candidate['spell_icon_ids'] if icon_paths.get(i) == path]
            if not available:
                raise DBCError('Candidate has no verified native SpellIcon row')
            icon_id = min(available)
        else:
            raise DBCError('A custom drawing must be supplied before applying ' + code)
        if icon_id not in icon_paths:
            raise DBCError('Unknown native icon')
        resolved[code] = icon_id
        for sid in ids:
            if sid in targets:
                raise DBCError('Repeated spell ID in review')
            targets[sid] = icon_id
        report.append(dict(code=code, choice=value, spell_ids=ids, icon_id=icon_id))
    # Visible proc/charge auras follow the mechanic they describe. Hidden
    # observers, replay damage and cost probes are intentionally left alone.
    helper_sources = {903000: 'A02', 903002: 'A08', 903006: 'T1_07',
                      903008: 'T1_11', 903009: 'T1_18', 903012: 'T2_04',
                      903019: 'T3_07', 903020: 'T3_14'}
    for sid, code in helper_sources.items():
        if sid in rows and code in resolved:
            targets[sid] = resolved[code]
    before = list(spells.records)
    for sid, icon_id in targets.items():
        i = rows[sid]
        row = spells.words(spells.records[i])
        row[133] = icon_id
        spells.records[i] = spells.pack(row)
    changed = []
    for a, b in zip(before, spells.records):
        if a == b:
            continue
        old, new = spells.words(a), spells.words(b)
        if old[0] not in targets or [i for i in range(len(old)) if old[i] != new[i]] != [133]:
            raise DBCError('Unexpected non-icon mutation')
        changed.append(new[0])
    return dict(format='blademaster.applied-icons/1', status='data_verified_game_test_pending',
                selection_count=len(report), rank_spell_count=sum(len(e['spell_ids']) for e in entries),
                visible_helper_count=sum(sid in targets for sid in helper_sources),
                changed_spell_ids=changed, entries=report)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for flag in ['spell', 'spell-icons', 'proposals', 'choices', 'output', 'report']:
        parser.add_argument('--' + flag, type=Path, required=True)
    args = parser.parse_args()
    if args.output.exists() or args.report.exists():
        raise ValueError('Output already exists')
    spells = DBC.read(args.spell)
    spells.require(234)
    icons = DBC.read(args.spell_icons)
    icons.require(2)
    report = apply_choices(spells, icons, json.loads(args.proposals.read_text()),
                           json.loads(args.choices.read_text(encoding='utf-8-sig')))
    report['input_spell_sha256'] = hashlib.sha256(args.spell.read_bytes()).hexdigest()
    report['output_spell_sha256'] = hashlib.sha256(spells.bytes()).hexdigest()
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_bytes(spells.bytes())
    args.report.parent.mkdir(parents=True, exist_ok=True)
    args.report.write_text(json.dumps(report, ensure_ascii=False, indent=2) + '\n')
    print('Applied', report['selection_count'], 'review entries;', len(report['changed_spell_ids']), 'spell icons changed')


if __name__ == '__main__':
    main()
