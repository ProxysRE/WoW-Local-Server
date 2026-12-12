import sys,unittest,json
from pathlib import Path
sys.path.insert(0,str(Path(__file__).parents[1]))
from wow_workshop.animation_keys import Channels
class Sequence:
 def __getitem__(self,index):
  if index>=3:raise IndexError
  return [1,2,3][index]
class KeyBufferTests(unittest.TestCase):
 def test_vector_sequence_without_iter_method_is_split(self):
  c=Channels();c.add('rig','pose.bones["20"].location',1,Sequence());self.assertEqual(len(c.rows),3);self.assertEqual(c.rows[('rig','pose.bones["20"].location',2)],[(1.,3.)])
 def test_scalar_and_fractional_frames_are_preserved(self):
  c=Channels();c.add('rig','location',1,[0,0,0]);c.add('rig','location',1.075,[1,2,3]);c.add('material','alpha',1,.25);self.assertEqual(c.rows[('rig','location',1)],[(1.,0.),(1.075,2.)]);self.assertEqual(c.rows[('material','alpha',0)],[(1.,.25)])
 def test_quaternion_components_keep_signed_values(self):
  c=Channels();c.add('blade','rotation_quaternion',1,[-1,0,0,0]);self.assertEqual(c.rows[('blade','rotation_quaternion',0)][0][1],-1)
 def test_duplicate_or_backward_frame_is_rejected(self):
  for t in [1,0]:
   c=Channels();c.add('rig','location',1,[0,0,0])
   with self.assertRaises(ValueError):c.add('rig','location',t,[1,1,1])
class BatchManifestTests(unittest.TestCase):
 def test_six_entries_match_class_and_are_bounded(self):
  root=Path(__file__).parents[1];m=json.loads((root/'drafts/blademaster-native-reuse-02.json').read_text());catalog=json.loads((root.parents[1]/'features/blademaster/class-catalog.json').read_text());spells={a['code']:a['spell_id'] for a in catalog['abilities']};self.assertEqual({e['code'] for e in m['entries']},{'A03','A05','A07','M01','D01','D02'})
  for e in m['entries']:
   self.assertEqual(e['spell_id'],spells[e['code']]);self.assertLessEqual(e['segments'][-1]['end']+e['transition_ms'],e['duration_ms']);self.assertTrue(all(s['start']<s['end'] for s in e['segments']))
 def test_flight_and_leap_are_review_references_with_matching_speed(self):
  root=Path(__file__).parents[1];m={e['code']:e for e in json.loads((root/'drafts/blademaster-native-reuse-02.json').read_text())['entries']};p=m['A07']['projectile'];self.assertEqual(p['distance']/((p['end_ms']-p['release_ms'])/1000),50);p=m['M01']['root_leap'];self.assertEqual(p['distance']/((p['end']-p['start'])/1000),80)
class CoverageTests(unittest.TestCase):
 def test_all_37_buttons_are_accounted_without_counting_passives(self):
  root=Path(__file__).parents[1];m=json.loads((root/'drafts/blademaster-animation-coverage.json').read_text());c=json.loads((root.parents[1]/'features/blademaster/class-catalog.json').read_text());expected={a['code']:a['spell_id'] for a in c['abilities']};expected.update({n['key']:n['rank_spell_ids'][0] for t in c['talent_trees'] for n in t['nodes'] if n['kind']=='active'});self.assertEqual({e['code']:e['spell_id'] for e in m['entries']},expected);self.assertEqual(len(m['entries']),37);self.assertTrue(all(not e['live_binding_changed'] for e in m['entries']))

class AnimationNameTests(unittest.TestCase):
 def test_bow_is_not_accepted_as_thrown(self):
  from wow_workshop.native_reuse import check_animation_names
  m={'entries':[{'code':'A07','segments':[{'animation_id':46,'animation_name':'AttackThrown'}]}]}
  with self.assertRaises(ValueError):check_animation_names(m,{46:'AttackBow',107:'AttackThrown'})
  m['entries'][0]['segments'][0]['animation_id']=107;check_animation_names(m,{46:'AttackBow',107:'AttackThrown'})
