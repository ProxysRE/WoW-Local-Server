import sys,unittest,struct,os,tempfile
from pathlib import Path
sys.path.insert(0,str(Path(__file__).parents[1]))
from wow_workshop.registration import DBC,DBCError,SCHEMAS,append_bindings
from wow_workshop.trail_registration import append_previews,ENTRIES

def inputs():
 t={name:DBC(struct.pack('<4s4I',b'WDBC',1,fields,fields*4,1)+struct.pack('<'+str(fields)+'I',1,*([0]*(fields-1)))+b'\0') for name,fields in SCHEMAS.items()}
 return append_bindings(t)
class TrailRegistration(unittest.TestCase):
 def test_all_original_rows_strings_and_inputs_survive(self):
  t=inputs();before={n:x.bytes() for n,x in t.items()};out=append_previews(t)
  self.assertEqual(before,{n:x.bytes() for n,x in t.items()})
  for n,x in out.items():self.assertEqual(x.records[:len(t[n].records)],t[n].records);self.assertEqual(len(x.records),len(t[n].records)+3);self.assertTrue(bytes(x.strings).startswith(bytes(t[n].strings)))
 def test_new_spells_only_change_identity_text_and_visual(self):
  t=inputs();out=append_previews(t);base=t['spell'].by_id(904000);allowed={0,131,*range(136,152),*range(170,186)}
  for _,sid,vid,kid,eid,_,_ in ENTRIES:
   row=out['spell'].by_id(sid)
   self.assertEqual([x for i,x in enumerate(row) if i not in allowed],[x for i,x in enumerate(base) if i not in allowed]);self.assertEqual(row[131],vid);self.assertEqual(out['spellvisual'].by_id(vid)[2],kid);self.assertEqual(out['spellvisualkit'].by_id(kid)[5],eid)
 def test_collision_any_table_fails_without_mutating_inputs(self):
  for name,id in [('spell',904001),('spellvisual',20102),('spellvisualkit',20103),('spellvisualeffectname',10103)]:
   t=inputs();row=[0]*t[name].fields;row[0]=id;t[name].append(row);before={n:x.bytes() for n,x in t.items()}
   with self.assertRaises(DBCError):append_previews(t)
   self.assertEqual(before,{n:x.bytes() for n,x in t.items()})
 def test_modified_base_mechanics_or_animation_are_rejected(self):
  for n,id,field in [('spell',904000,71),('spellvisualkit',20100,2)]:
   t=inputs();row=t[n].by_id(id);row[field]=999;idx=next(i for i,r in enumerate(t[n].records) if t[n].words(r)[0]==id);t[n].records[idx]=t[n].pack(row)
   with self.assertRaises(DBCError):append_previews(t)

class TrailMPQAdapter(unittest.TestCase):
 @unittest.skipUnless(os.environ.get('WOW_WORKSHOP_STORMLIB'),'Set native StormLib path')
 def test_shared_class_writer_and_workshop_reader_preserve_dbc(self):
  from wow_workshop.mpq import Storm
  from package_client import write_mpq
  with tempfile.TemporaryDirectory(prefix='ww gm space ') as temp:
   root=Path(temp);files={}
   for name,t in append_previews(inputs()).items():
    p=root/(name+'.dbc');p.write_bytes(t.bytes());files['DBFilesClient/'+p.name]=p
   storm=Storm(os.environ['WOW_WORKSHOP_STORMLIB']);mpq=root/'class.MPQ';report=write_mpq(storm,mpq,files);self.assertEqual(len(report),4)
   with storm.open(mpq) as archive:
    for name,p in files.items():self.assertEqual(archive.read(name,locale=1049),p.read_bytes())
