"""Append isolated, harmless GM-only bindings to matching private client tables."""
import argparse
import json
from pathlib import Path
import shutil
import struct
import sys
import tempfile
from .common import digest,save_json

# Shared lossless reader already maintained in this repository.
ROOT=Path(__file__).resolve().parents[3]
sys.path.insert(0,str(ROOT/'scripts/blademaster'))
from dbc import DBC,DBCError

ITEM=920010
DISPLAY=80000
SPELL=904000
VISUAL=20100
KIT=20100
EFFECT=10100
ICON=8000
SCHEMAS={'spell':234,'spellvisual':32,'spellvisualkit':38,'spellvisualeffectname':7,'item':8,'itemdisplayinfo':25,'spellicon':2}


def append_bindings(inputs):
    tables={name:DBC(table.bytes()) for name,table in inputs.items()}
    for name,fields in SCHEMAS.items():tables[name].require(fields)
    originals={name:list(t.records) for name,t in tables.items()}
    # No donor spell: a fresh dummy has no damage, aura, cost, cooldown or resource mechanics.
    s=tables['spell'];r=[0]*234
    r[0]=SPELL;r[28]=1;r[38:40]=[1,1];r[46]=1;r[68]=0xffffffff
    r[71]=3;r[74]=1;r[86]=1;r[131]=VISUAL;r[133]=ICON
    s.localized(r,136,'Workshop Arc Preview','Мастерская: тестовая дуга')
    s.localized(r,170,'Visual test only. No damage or stat changes.','Только визуальный тест. Без урона и изменения характеристик.')
    s.append(r)
    t=tables['spellvisual'];r=[0]*32;r[0]=VISUAL;r[2]=KIT;r[10]=1;r[16]=0xffffffff;t.append(r)
    t=tables['spellvisualkit'];r=[0]*38;r[0]=KIT;r[1:3]=[0xffffffff]*2;r[5]=EFFECT;t.append(r)
    t=tables['spellvisualeffectname'];f=lambda v:struct.unpack('<I',struct.pack('<f',v))[0]
    t.append([EFFECT,t.string('Workshop Arc Prototype'),t.string('Spells\\Workshop\\ww_arc.mdx'),0,f(1),f(.01),f(100)])
    t=tables['spellicon'];t.append([ICON,t.string('Interface\\Icons\\Workshop\\ww_blade')])
    # Item.dbc: ID, class, subclass, sound override, material, display, inventory, sheath.
    tables['item'].append([ITEM,2,8,0xffffffff,1,DISPLAY,17,1])
    t=tables['itemdisplayinfo'];r=[0]*25;r[0]=DISPLAY
    r[1]=t.string('Workshop\\ww_blade.mdx');r[5]=t.string('Workshop\\ww_blade');t.append(r)
    for name,t in tables.items():
        if t.records[:len(originals[name])]!=originals[name]:raise DBCError('Existing data mutated')
        if not bytes(t.strings).startswith(bytes(inputs[name].strings)):raise DBCError('Existing strings mutated')
    return tables


def build(client_dbc,native_dbc,assets,output):
    client_dbc,native_dbc,assets,output=map(Path,(client_dbc,native_dbc,assets,output))
    if output.exists():raise ValueError('Output exists')
    inputs={}
    for name in SCHEMAS:
        source=(native_dbc if name in ('item','itemdisplayinfo','spellicon') else client_dbc)/(name+'.dbc')
        inputs[name]=DBC.read(source)
    cast=DBC.read(native_dbc/'spellcasttimes.dbc').by_id(1)
    range_row=DBC.read(native_dbc/'spellrange.dbc').by_id(1)
    if cast[1:]!=[0,0,0] or any(range_row[1:5]):raise DBCError('Unexpected instant/self native references')
    required=['Item/ObjectComponents/Weapon/Workshop/ww_blade.m2','Item/ObjectComponents/Weapon/Workshop/ww_blade00.skin',
              'Item/ObjectComponents/Weapon/Workshop/ww_blade.blp','Spells/Workshop/ww_arc.m2',
              'Spells/Workshop/ww_arc00.skin','Spells/Workshop/ww_arc.blp','Interface/Icons/Workshop/ww_blade.blp']
    if any(not (assets/name).is_file() for name in required):raise ValueError('Missing reviewed prototype resource')
    tables=append_bindings(inputs)
    output=output.resolve();output.parent.mkdir(parents=True,exist_ok=True)
    with tempfile.TemporaryDirectory(prefix='ww-register-',dir=output.parent) as temp:
        staging=Path(temp)/'result';staging.mkdir();(staging/'client-dbc').mkdir();(staging/'server-dbc').mkdir()
        for name,t in tables.items():
            target=staging/'client-dbc'/(name+'.dbc');target.write_bytes(t.bytes())
            if name in ('spell','spellvisual','item','itemdisplayinfo'):shutil.copy2(target,staging/'server-dbc'/target.name)
        shutil.copytree(assets,staging/'assets')
        report=dict(format='wow-workshop.registration/1',ids=dict(item=ITEM,display=DISPLAY,spell=SPELL,visual=VISUAL,kit=KIT,effect=EFFECT,icon=ICON),
                    existing_records_unchanged=True,spell_has_only_dummy_self_effect=True,game_verified=False,
                    output_sha256={p.relative_to(staging).as_posix():digest(p) for p in staging.rglob('*') if p.is_file()})
        save_json(staging/'registration.json',report);shutil.move(str(staging),str(output))
    return report
