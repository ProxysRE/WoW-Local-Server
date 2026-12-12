import sys,unittest,copy
from pathlib import Path
import numpy as np
sys.path.insert(0,str(Path(__file__).parents[1]))
from wow_workshop.motion_polish import lower_sweep,turn_pose
from wow_workshop.native_retarget import point

class MotionPolishTests(unittest.TestCase):
 def setUp(self):
  self.p=[-1,0,1,2,-1];self.v=np.array([[0,0,1],[.3,.1,1.3],[.7,.1,1.2],[.8,.1,1.1],[-.2,0,0]])
  self.m=np.repeat(np.eye(4)[None],5,axis=0);self.spec={'chain':[0,1,2,3],'max_ankle_z':.45,'extension_ratio':.98}
 def test_low_sweep_preserves_chain_lengths_and_other_support(self):
  # This synthetic leg is too short to reach the lower target: fail rather than stretch.
  with self.assertRaises(ValueError):lower_sweep(self.m,self.p,self.v,dict(self.spec,max_ankle_z=.05))
  self.v=np.array([[0,0,1],[.5,0,1],[1,.1,1],[1.1,.1,.95],[-.2,0,0]])
  n=lower_sweep(self.m,self.p,self.v,self.spec)
  self.assertAlmostEqual(point(n[2],self.v[2])[2],.45)
  for a,b in [(0,1),(1,2)]:self.assertAlmostEqual(np.linalg.norm(point(n[a],self.v[a])-point(n[b],self.v[b])),np.linalg.norm(self.v[a]-self.v[b]))
  np.testing.assert_array_equal(n[4],self.m[4]);np.testing.assert_array_equal(self.m,np.repeat(np.eye(4)[None],5,axis=0))
 def test_low_sweep_flattens_toe_at_full_correction(self):
  self.v=np.array([[0,0,1],[.5,0,1],[1,.1,1],[1.1,.1,.95],[-.2,0,0]])
  n=lower_sweep(self.m,self.p,self.v,self.spec);self.assertAlmostEqual(point(n[3],self.v[3])[2],point(n[2],self.v[2])[2])
 def test_already_low_foot_is_untouched(self):
  self.spec['max_ankle_z']=.9;self.v[2,2]=.2;np.testing.assert_array_equal(lower_sweep(self.m,self.p,self.v,self.spec),self.m)
 def test_wrong_hierarchy_and_invalid_reach_ratio_rejected(self):
  p=self.p.copy();p[2]=0
  with self.assertRaises(ValueError):lower_sweep(self.m,p,self.v,self.spec)
  for value in [1,1.1,.5]:
   spec=copy.deepcopy(self.spec);spec['extension_ratio']=value
   with self.assertRaises(ValueError):lower_sweep(self.m,self.p,self.v,spec)
 def test_whole_turn_preserves_distances_height_and_grip(self):
  spec={'start':100,'end':700,'degrees':360}
  for t in range(0,901,25):
   n=turn_pose(self.m,self.p,self.v,spec,t)
   points=[point(n[i],self.v[i]) for i in range(5)]
   for i in range(5):self.assertAlmostEqual(points[i][2],self.v[i,2])
   for i in range(4):self.assertAlmostEqual(np.linalg.norm(points[i]-points[4]),np.linalg.norm(self.v[i]-self.v[4]))
  np.testing.assert_allclose(turn_pose(self.m,self.p,self.v,spec,900),self.m,atol=1e-14)
 def test_full_turn_keys_retain_a_revolution(self):
  spec={'start':100,'end':700,'degrees':360};angles=[]
  for t in range(0,901,5):
   n=turn_pose(self.m,self.p,self.v,spec,t);angles.append(np.arctan2(n[0,1,0],n[0,0,0]))
  self.assertAlmostEqual(np.unwrap(angles)[-1]-angles[0],2*np.pi)
 def test_bad_turn_window_and_nonfinite_angle_rejected(self):
  for spec in [{'start':100,'end':100,'degrees':360},{'start':0,'end':100,'degrees':float('nan')},{'start':0,'end':100,'degrees':1000}]:
   with self.assertRaises(ValueError):turn_pose(self.m,self.p,self.v,spec,50)
