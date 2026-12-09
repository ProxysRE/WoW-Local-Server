import struct
import unittest
from dbc import DBC,DBCError
from startup_data import append_cloth


def table(rows):
    fields=len(rows[0]);data=b''.join(struct.pack('<'+'I'*fields,*r) for r in rows)
    return DBC(struct.pack('<4s4I',b'WDBC',len(rows),fields,fields*4,1)+data+b'\0')


class ClothTests(unittest.TestCase):
    def test_only_appends_cloth_preserving_old_rows_and_learning_flags(self):
        rc=table([[148,415,2047,1535,128,0,0,0],[9000,414,1,512,128,0,0,0]])
        ability=table([[4999,415,9078,0,1535,0,0,1,0,2,0,0,0,0],[9000,414,9077,1,512,0,0,1,0,2,0,0,0,0]])
        before=[list(rc.records),list(ability.records)]
        append_cloth({'skillraceclassinfo':rc,'skilllineability':ability})
        for original,t in zip(before,[rc,ability]):self.assertEqual(t.records[:-1],original)
        self.assertEqual(rc.words(rc.records[-1])[1:6],[415,1,512,128,0])
        self.assertEqual(ability.words(ability.records[-1])[1:10],[415,9078,1,512,0,0,1,0,2])
        with self.assertRaises(DBCError):append_cloth({'skillraceclassinfo':rc,'skilllineability':ability})
