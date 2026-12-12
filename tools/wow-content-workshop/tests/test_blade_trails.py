import sys,unittest,math
from pathlib import Path
sys.path.insert(0,str(Path(__file__).parents[1]))
from wow_workshop.blade_trails import envelope,history_times,strip,topology

class BladeTrails(unittest.TestCase):
 def test_window_does_not_glow_during_ready_or_return(self):
  for t in [-10,0,120,350,400]:self.assertEqual(envelope(t,120,350),0)
  self.assertEqual(envelope(220,120,350),1)
 def test_invalid_window_is_rejected(self):
  for start,end,fade in [(1,1,1),(2,1,1),(0,1,0),(0,math.nan,1)]:
   with self.assertRaises(ValueError):envelope(0,start,end,fade)
 def test_history_is_short_and_clamped_to_attack_start(self):
  times=history_times(140,120);self.assertEqual(times[0],120);self.assertEqual(times[-1],140);self.assertEqual(len(times),12)
  times=history_times(220,120);self.assertEqual(times[0],165);self.assertEqual(times[-1],220)
 def test_strip_uses_weapon_transform_and_original_scale(self):
  sample=lambda t,p:[t+p[0]*.63,p[1]*.63,p[2]*.63]
  vertices=strip(sample,[10,20],'tip');self.assertEqual(len(vertices),4);self.assertAlmostEqual((vertices[-1][0]+vertices[-2][0])/2,20);self.assertAlmostEqual(vertices[-1][2],2.20*.63)
  edge=strip(sample,[10,20],'edge');self.assertAlmostEqual(edge[-2][2],1.50*.63)
 def test_topology_stays_within_history_vertices(self):
  faces=topology(12);self.assertEqual(len(faces),11);self.assertEqual(faces[-1],[20,21,23,22]);self.assertEqual(max(max(f) for f in faces),23)
 def test_invalid_budget_and_unknown_style_stop(self):
  for n in [1,65,2.5]:
   with self.assertRaises(ValueError):history_times(10,0,samples=n)
   with self.assertRaises(ValueError):topology(n)
  with self.assertRaises(ValueError):strip(lambda t,p:p,[0,1],'ribbon-of-death')
