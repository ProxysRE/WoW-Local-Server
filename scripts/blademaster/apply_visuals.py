"""Append isolated visual records from a private recipe; preserve spell mechanics."""
import argparse
import hashlib
import json
import math
from pathlib import Path
import struct
from dbc import DBC, DBCError


def apply(spells, visuals, kits, effects, recipe):
    for table, fields in [(spells,234),(visuals,32),(kits,38),(effects,7)]:
        table.require(fields)
    if recipe.get('format') != 'blademaster.visual-recipe/1':
        raise DBCError('Unknown visual recipe')
    # Work transactionally, including all validation: callers retain untouched inputs on failure.
    tables = [DBC(t.bytes()) for t in (spells, visuals, kits, effects)]
    s,v,k,e = tables
    source = [list(t.records) for t in tables]
    effects_by_name, kits_by_name, profiles = {}, {}, {}
    def unique(mapping, name, value):
        if name in mapping:
            raise DBCError('Duplicate recipe name')
        mapping[name] = value
    for spec in recipe.get('effects',[]):
        row = effects.by_id(spec['source'])
        row[0] = spec['id']
        scale = spec['scale']
        if not isinstance(scale,(float,int)) or not math.isfinite(scale) or not 0 < scale <= 1:
            raise DBCError('Unsafe visual scale')
        row[4] = struct.unpack('<I',struct.pack('<f',scale))[0]
        e.append(row)
        unique(effects_by_name,spec['name'],row[0])
    for spec in recipe.get('kits',[]):
        row = [0]*38
        row[0], row[1], row[2] = spec['id'], 0xffffffff, spec.get('animation',0xffffffff)
        # Only known animation/effect slots; no unknown character procedures or sustained shakes.
        if row[2] not in (0xffffffff,18,19,22,23,58,126):
            raise DBCError('Unreviewed animation')
        for field, name in spec.get('effects',{}).items():
            field = int(field)
            if not 3 <= field <= 14:
                raise DBCError('Invalid kit effect slot')
            row[field] = effects_by_name[name]
        row[15] = spec.get('sound',0)
        k.append(row)
        unique(kits_by_name,spec['name'],row[0])
    for spec in recipe['profiles']:
        row = [0]*32
        row[0],row[10],row[16] = spec['id'],1,0xffffffff
        for field,name in spec.get('kits',{}).items():
            field = int(field)
            if not 1 <= field <= 6:
                raise DBCError('Invalid visual phase')
            row[field] = kits_by_name[name]
        v.append(row)
        unique(profiles,spec['name'],row[0])
    changes = {}
    for assignment in recipe['assignments']:
        visual = profiles[assignment['profile']] if assignment['profile'] else 0
        for sid in assignment['spell_ids']:
            if not 900000 <= sid <= 903999 or sid in changes:
                raise DBCError('Foreign or repeated spell ID')
            s.by_id(sid)
            changes[sid] = visual
    changed = []
    for i,raw in enumerate(s.records):
        row = s.words(raw)
        if row[0] in changes:
            row[131:133] = [changes[row[0]],0]
            s.records[i] = s.pack(row)
            if raw != s.records[i]:
                changed.append(row[0])
    for a,b in zip(source[0],s.records):
        if a[:524] != b[:524] or a[532:] != b[532:]:
            raise DBCError('Non-visual spell mutation')
    for before,table in zip(source[1:],tables[1:]):
        if table.records[:len(before)] != before:
            raise DBCError('Native visual records changed')
    report = dict(format='blademaster.applied-visuals/1', game_verified=False,
                  changed_spell_ids=changed, assigned_spell_count=len(changes),
                  appended_records=dict(visuals=len(v.records)-len(source[1]),
                                        kits=len(k.records)-len(source[2]),effects=len(e.records)-len(source[3])),
                  only_spell_fields_changed=[131,132], native_records_preserved=True,
                  input_sha256=[hashlib.sha256(t.bytes()).hexdigest() for t in (spells,visuals,kits,effects)],
                  output_sha256=[hashlib.sha256(t.bytes()).hexdigest() for t in tables])
    return tables,report


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    for flag in ['spell','visuals','kits','effects','recipe','output']:
        parser.add_argument('--'+flag,type=Path,required=True)
    args=parser.parse_args()
    if args.output.exists():
        raise ValueError('Output exists')
    tables,report=apply(*(DBC.read(getattr(args,n)) for n in ['spell','visuals','kits','effects']),
                        json.loads(args.recipe.read_text()))
    args.output.mkdir(parents=True)
    for t,name in zip(tables,['spell','spellvisual','spellvisualkit','spellvisualeffectname']):
        (args.output/(name+'.dbc')).write_bytes(t.bytes())
    (args.output/'Applied.json').write_text(json.dumps(report,indent=2)+'\n')
    print(json.dumps(report['appended_records']),len(report['changed_spell_ids']),'changed spells')


if __name__=='__main__':
    main()
