"""Append three harmless GM previews using the already-reviewed r5 prototype."""
import struct
from .registration import DBC,DBCError

SCHEMAS={'spell':234,'spellvisual':32,'spellvisualkit':38,'spellvisualeffectname':7}
ENTRIES=[('A02',904001,20101,20101,10101,'Thrust','Выпад'),('A04',904002,20102,20102,10102,'Wide Arc','Широкая дуга'),('T3_07',904003,20103,20103,10103,'Counter','Контратака')]

def append_previews(inputs):
 tables={n:DBC(inputs[n].bytes()) for n in SCHEMAS}
 for n,fields in SCHEMAS.items():tables[n].require(fields)
 s,v,k,e=[tables[n] for n in SCHEMAS];base=s.by_id(904000)
 if base[71:74]!=[3,0,0] or base[86:89]!=[1,0,0] or any(base[29:33]+base[42:44]+base[95:101]+base[116:119]):raise DBCError('r5 visual prototype is not harmless/self-only')
 if base[131:134]!=[20100,0,8000]:raise DBCError('Unexpected prototype visual/icon references')
 visual=v.by_id(20100);kit=k.by_id(20100);effect=e.by_id(10100)
 if visual[2]!=20100 or kit[5]!=10100 or kit[1:3]!=[0xffffffff,0xffffffff]:raise DBCError('Unexpected prototype reference chain')
 f=lambda value:struct.unpack('<I',struct.pack('<f',value))[0]
 for code,sid,vid,kid,eid,en,ru in ENTRIES:
  row=list(base);row[0]=sid;row[131]=vid;s.localized(row,136,'GM Workshop: '+en+' Trail','GM мастерская: '+ru+' — след');s.localized(row,170,'Native model test. No damage. Stand still; model motion is baked.','Проверка модели. Без урона. Стойте на месте; траектория запечена.');s.append(row)
  row=list(visual);row[0]=vid;row[2]=kid;v.append(row)
  row=list(kit);row[0]=kid;row[5]=eid;k.append(row)
  row=list(effect);row[0]=eid;row[1]=e.string('Workshop Native Trail '+code);row[2]=e.string('Spells\\Workshop\\Blademaster\\ww_trail_'+code.lower()+'.mdx');row[4:7]=[f(1),f(.01),f(100)];e.append(row)
 for n,t in tables.items():
  if t.records[:len(inputs[n].records)]!=inputs[n].records or not bytes(t.strings).startswith(bytes(inputs[n].strings)):raise DBCError('Existing prototype/class data mutated')
 return tables
