import sys,json,unittest,math
from pathlib import Path
sys.path.insert(0,str(Path(__file__).parents[1]))
from wow_workshop.native_reuse import review_offset,image_alpha
ROOT=Path(__file__).parents[1]
class Batch03Tests(unittest.TestCase):
 def test_image_group_fades_in_and_out_without_a_new_button(self):
  p={'appear':[120,240],'fade':[600,800]}
  for t in [0,120,800,900]:self.assertEqual(image_alpha(p,t),0)
  for t in [240,300,600]:self.assertEqual(image_alpha(p,t),1)
  self.assertAlmostEqual(image_alpha(p,180),.5)
 def test_invalid_fade_windows_stop(self):
  with self.assertRaises(ValueError):image_alpha({'appear':[200,100],'fade':[600,800]},300)
  with self.assertRaises(ValueError):image_alpha({'appear':[100,300],'fade':[200,400]},300)
 def test_backward_motion_is_visual_and_holds_destination(self):
  e={'root_move':{'start':120,'end':480,'vector':[-2,0,0]}}
  self.assertEqual(review_offset(e,0,'adapted'),[0,0,0]);self.assertEqual(review_offset(e,300,'adapted'),[-1,0,0]);self.assertEqual(review_offset(e,900,'adapted'),[-2,0,0]);self.assertEqual(review_offset(e,300,'donor'),[0,0,0])
 def test_existing_leap_and_dodge_paths_are_preserved(self):
  m=json.loads((ROOT/'drafts/blademaster-native-reuse-02.json').read_text())
  for e in m['entries']:
   for t in range(0,e['duration_ms']+1,25):
    expected=[0,0,0]
    if e.get('root_leap'):
     p=e['root_leap'];u=max(0,min(1,(t-p['start'])/(p['end']-p['start'])));expected=[p['distance']*u,0,4*p['height']*u*(1-u)]
    if e.get('side_step'):
     a,b=e['segments'][0]['start'],e['segments'][-1]['end'];u=max(0,min(1,(t-a)/(b-a)));expected=[0,e['side_step']*math.sin(math.pi*u)**2,0]
    self.assertEqual(review_offset(e,t,'adapted'),expected)
 def test_five_entries_match_existing_active_ids(self):
  m=json.loads((ROOT/'drafts/blademaster-native-reuse-03.json').read_text());c=json.loads((ROOT.parents[1]/'features/blademaster/class-catalog.json').read_text());ids={a['code']:a['spell_id'] for a in c['abilities']};ids.update({n['key']:n['rank_spell_ids'][0] for t in c['talent_trees'] for n in t['nodes'] if n['kind']=='active'});self.assertEqual({e['code'] for e in m['entries']},{'A08','C02','C06','M03','T2_13'})
  for e in m['entries']:self.assertEqual(e['spell_id'],ids[e['code']]);self.assertLessEqual(e['segments'][-1]['end']+e['transition_ms'],e['duration_ms'])
  group=next(e['images'] for e in m['entries'] if e['code']=='A08');self.assertEqual(len(group['offsets']),3);self.assertEqual(len({tuple(v) for v in group['offsets']}),3)
