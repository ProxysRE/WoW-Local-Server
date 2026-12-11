import struct
import sys
from pathlib import Path
import unittest
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from wow_workshop.registration import DBC,DBCError,SCHEMAS,append_bindings,ITEM,DISPLAY,SPELL,VISUAL,KIT,EFFECT,ICON


def inputs():
    return {name:DBC(struct.pack('<4s4I',b'WDBC',1,fields,fields*4,1)+struct.pack('<'+str(fields)+'I',1,*([0]*(fields-1)))+b'\0') for name,fields in SCHEMAS.items()}


class RegistrationTests(unittest.TestCase):
    def test_existing_rows_and_strings_preserved(self):
        tables=inputs();before={n:t.bytes() for n,t in tables.items()};result=append_bindings(tables)
        self.assertEqual(before,{n:t.bytes() for n,t in tables.items()})
        for name,t in result.items():
            self.assertEqual(t.records[0],tables[name].records[0]);self.assertEqual(len(t.records),2)
    def test_dummy_has_no_mechanics(self):
        row=append_bindings(inputs())['spell'].by_id(SPELL)
        self.assertEqual(row[71:74],[3,0,0]);self.assertEqual(row[86:89],[1,0,0])
        self.assertEqual(row[29:33],[0]*4);self.assertEqual(row[42:44],[0,0])
        self.assertEqual(row[95:101],[0]*6);self.assertEqual(row[116:119],[0]*3)
        self.assertEqual(row[68],0xffffffff)
    def test_reference_chain_and_weapon_fields(self):
        t=append_bindings(inputs());self.assertEqual(t['item'].by_id(ITEM),[ITEM,2,8,0xffffffff,1,DISPLAY,17,1])
        self.assertEqual(t['spell'].by_id(SPELL)[131:134],[VISUAL,0,ICON])
        self.assertEqual(t['spellvisual'].by_id(VISUAL)[2],KIT)
        self.assertEqual(t['spellvisualkit'].by_id(KIT)[5],EFFECT)
    def test_any_id_collision_rejected(self):
        ids={'spell':SPELL,'item':ITEM,'itemdisplayinfo':DISPLAY,'spellvisual':VISUAL,'spellvisualkit':KIT,'spellvisualeffectname':EFFECT,'spellicon':ICON}
        for name,sid in ids.items():
            t=inputs();row=[0]*SCHEMAS[name];row[0]=sid;t[name].append(row)
            before={n:x.bytes() for n,x in t.items()}
            with self.assertRaises(DBCError):append_bindings(t)
            self.assertEqual(before,{n:x.bytes() for n,x in t.items()})
    def test_schema_mismatch_rejected(self):
        t=inputs();t['item']=t['spell']
        with self.assertRaises(DBCError):append_bindings(t)


if __name__=='__main__':unittest.main()
