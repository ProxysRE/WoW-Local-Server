import sys,unittest,copy,math
from pathlib import Path
sys.path.insert(0,str(Path(__file__).parents[1]))
from wow_workshop.blade_trails import effect_windows,trail_phase,history_times,envelope
from wow_workshop.review_views import validate_views

class WindowTests(unittest.TestCase):
 def test_legacy_window_preserves_original_envelope(self):
  e={'window':[120,350]}
  for t in range(0,501,5):self.assertEqual(trail_phase(e,t),(120,envelope(t,120,350)))
 def test_two_hits_are_dark_in_gap_and_afterwards(self):
  e={'windows':[[100,200],[400,500]]}
  for t in [0,100,200,250,350,400,500,700]:self.assertEqual(trail_phase(e,t)[1],0)
  for t in [150,450]:self.assertEqual(trail_phase(e,t)[1],1)
 def test_second_hit_history_never_reaches_previous_hit(self):
  e={'windows':[[100,200],[400,500]]};start,alpha=trail_phase(e,410)
  self.assertEqual(start,400);self.assertGreater(alpha,0);self.assertGreaterEqual(min(history_times(410,start)),400)
 def test_bad_windows_refused(self):
  for windows in [[],[[100,100]],[[100,200],[150,250]],[[400,500],[100,200]],[[-1,100]],[[0,math.nan]],[[0,100,200]]]:
   with self.assertRaises(ValueError):effect_windows({'windows':windows})

class ViewTests(unittest.TestCase):
 def setUp(self):self.view={'name':'side','position':[0,6,2],'target':[0,0,1],'scale':6}
 def test_valid_camera_budget(self):self.assertEqual(validate_views([self.view]),[self.view])
 def test_paths_and_duplicate_names_refused(self):
  for name in ['../main','a/b','Side','a'*33]:
   v=copy.deepcopy(self.view);v['name']=name
   with self.assertRaises(ValueError):validate_views([v])
  with self.assertRaises(ValueError):validate_views([self.view,self.view])
 def test_degenerate_or_nonfinite_camera_refused(self):
  for field,value in [('position',[0,0,1]),('position',[0,math.inf,1]),('target',[0,1]),('scale',1),('scale',float('nan'))]:
   v=copy.deepcopy(self.view);v[field]=value
   with self.assertRaises(ValueError):validate_views([v])
 def test_render_budget_refused(self):
  for views in [[],[dict(self.view,name='v'+str(i)) for i in range(5)]]:
   with self.assertRaises(ValueError):validate_views(views)
