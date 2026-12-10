"""Synthetic regression tests: visual isolation and multi-target followups."""
import copy
import struct
import unittest
from dbc import DBC, DBCError
from apply_visuals import apply


def table(fields, rows):
    return DBC(struct.pack('<4s4I',b'WDBC',len(rows),fields,fields*4,1)+
               b''.join(struct.pack('<'+str(fields)+'I',*r) for r in rows)+b'\0')


class VisualTests(unittest.TestCase):
    def setUp(self):
        rows=[]
        for sid in [42,900000,903001]:
            row=[0]*234;row[0]=sid;row[47]=0x42480000;row[133]=111;row[131]=7;rows.append(row)
        self.tables=[table(234,rows),table(32,[[7]+[0]*31]),table(38,[[8]+[0]*37]),
                     table(7,[[9,0,0,0,0x3f800000,0,0]])]
        self.recipe=dict(format='blademaster.visual-recipe/1',
            effects=[dict(name='hit',id=10000,source=9,scale=.5)],
            kits=[dict(name='hit',id=20000,effects={'4':'hit'})],
            profiles=[dict(name='impact',id=20000,kits={'3':'hit'})],
            assignments=[dict(profile='impact',spell_ids=[903001]),dict(profile=None,spell_ids=[900000])])

    def test_isolation_and_followup(self):
        before=[t.bytes() for t in self.tables]
        (s,v,k,e),report=apply(*self.tables,self.recipe)
        self.assertEqual(before,[t.bytes() for t in self.tables])
        self.assertEqual(s.by_id(42),self.tables[0].by_id(42))
        for sid in [900000,903001]:
            old,new=self.tables[0].by_id(sid),s.by_id(sid)
            self.assertEqual(old[:131]+old[133:],new[:131]+new[133:])
        visual=v.by_id(s.by_id(903001)[131]);self.assertEqual(visual[1:3],[0,0])
        self.assertEqual(visual[4:7],[0,0,0])
        kit=k.by_id(visual[3]);self.assertEqual(kit[1:3],[0xffffffff]*2)
        self.assertEqual(kit[17:],[0]*21)
        self.assertEqual(s.by_id(900000)[131:133],[0,0])
        self.assertTrue(report['native_records_preserved'])
        self.assertEqual(e.by_id(10000)[4],0x3f000000)

    def rejected(self,mutator):
        recipe=copy.deepcopy(self.recipe);mutator(recipe)
        before=[t.bytes() for t in self.tables]
        with self.assertRaises((DBCError,KeyError)):
            apply(*self.tables,recipe)
        self.assertEqual(before,[t.bytes() for t in self.tables])

    def test_foreign_spell_rejected(self):
        self.rejected(lambda r:r['assignments'][0].update(spell_ids=[42]))
    def test_duplicate_spell_rejected(self):
        self.rejected(lambda r:r['assignments'].append(r['assignments'][0]))
    def test_native_collision_rejected(self):
        self.rejected(lambda r:r['profiles'][0].update(id=7))
    def test_bad_scale_rejected(self):
        for scale in [0,-1,2,float('nan')]:
            self.rejected(lambda r:r['effects'][0].update(scale=scale))
    def test_unknown_animation_rejected(self):
        self.rejected(lambda r:r['kits'][0].update(animation=17))
    def test_unknown_phase_rejected(self):
        self.rejected(lambda r:r['profiles'][0].update(kits={'7':'hit'}))
    def test_missing_kit_rejected(self):
        self.rejected(lambda r:r['profiles'][0].update(kits={'3':'missing'}))


if __name__=='__main__':
    unittest.main()
