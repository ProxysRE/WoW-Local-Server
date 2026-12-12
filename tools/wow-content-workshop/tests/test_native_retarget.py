import sys,unittest
from pathlib import Path
import numpy as np
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from wow_workshop.native_retarget import align,solve_elbow,unit,skin

class RetargetMathTests(unittest.TestCase):
 def test_alignment_preserves_orientation_and_length(self):
  for a,b in [([1,0,0],[0,0,1]),([0,1,0],[0,-1,0]),([0,0,1],[0,0,1])]:
   r=align(a,b);np.testing.assert_allclose(r@unit(a),unit(b),atol=1e-7);np.testing.assert_allclose(r.T@r,np.eye(3),atol=1e-7);self.assertAlmostEqual(np.linalg.det(r),1)
 def test_rejects_nonfinite_and_empty_axes(self):
  for v in [[0,0,0],[float('nan'),1,0],[float('inf'),0,0]]:
   with self.assertRaises(ValueError):unit(v)
 def test_two_link_solution_preserves_bone_lengths(self):
  a=np.array([0.,0.,0.]);b=np.array([.3,.1,0]);c=np.array([.6,0,0]);target=np.array([.4,.15,.1]);elbow=solve_elbow(a,b,c,target)
  self.assertAlmostEqual(np.linalg.norm(elbow-a),np.linalg.norm(b-a));self.assertAlmostEqual(np.linalg.norm(target-elbow),np.linalg.norm(c-b))
 def test_unreachable_wrist_is_not_silently_clamped(self):
  with self.assertRaises(ValueError):solve_elbow(np.array([0.,0,0]),np.array([.3,0,0]),np.array([.6,0,0]),np.array([2.,0,0]))
 def test_weighted_skinning_blends_translations(self):
  m=np.array([np.eye(4),np.eye(4)]);m[1,:3,3]=[2,0,0]
  result=skin([[1,0,0]],[[0,1,0,0]],[[128,128,0,0]],m)
  np.testing.assert_allclose(result,[[2,0,0]])
 def test_attachment_axis_controls_hilt_not_wrist_axis(self):
  from wow_workshop.native_retarget import retarget,point
  parents=[-1]*122;pivots=np.zeros((122,3));base=np.array([np.eye(4) for _ in parents])
  for shoulder,elbow,wrist,attach,side in [(20,34,41,109,-1),(19,33,39,110,1)]:
   pivots[shoulder]=[0,side*.18,1.5];pivots[elbow]=[.03,side*.22,1.2];pivots[wrist]=[.07,side*.24,.9];pivots[attach]=[.07,side*.24,.82]
   parents[elbow]=shoulder;parents[wrist]=elbow;parents[attach]=wrist
  angle=.22;r=np.array([[np.cos(angle),-np.sin(angle),0],[np.sin(angle),np.cos(angle),0],[0,0,1]])
  base[109,:3,:3]=r;base[109,:3,3]=pivots[109]-r@pivots[109]
  grip=np.array([.3,-.08,1.1]);axis=unit([.8,0,.2]);m,errors=retarget(base,parents,pivots,dict(position=pivots[109]),grip,axis)
  np.testing.assert_allclose(unit(m[109,:3,0]),axis,atol=1e-7)
  np.testing.assert_allclose(point(m[110],pivots[110]),grip-axis*.13,atol=1e-7)
  np.testing.assert_allclose(m[0],base[0]);self.assertLess(max(errors.values()),1e-7)
 def test_explicit_pole_avoids_elbow_side_flip_near_axis(self):
  a=np.array([0.,0,0]);b=np.array([0.,0,.3]);c=np.array([.01,0,.6]);pole=[0,1,0]
  left=solve_elbow(a,b,c,np.array([-.001,0,.5]),pole);right=solve_elbow(a,b,c,np.array([.001,0,.5]),pole)
  self.assertGreater(left[1],0);self.assertGreater(right[1],0);self.assertLess(np.linalg.norm(left-right),.003)
 def test_torso_changes_upper_body_but_keeps_feet_and_endpoints(self):
  from wow_workshop.native_retarget import torso_pose
  base=np.array([np.eye(4) for _ in range(122)]);parents=[-1]*122;parents[20]=4;pivots=np.zeros((122,3));pivots[4]=[0,0,1.3]
  study={'motion':{'poses':[{'t':0,'grip':[0,0,1],'direction':[1,0,0],'yaw':10},{'t':430,'grip':[0,0,1],'direction':[1,0,0],'yaw':10}]}}
  moved,_=torso_pose(study,base,parents,pivots,330);self.assertFalse(np.allclose(moved[4],base[4]));self.assertFalse(np.allclose(moved[20],base[20]))
  for i in [21,23,35,36]:np.testing.assert_allclose(moved[i],base[i])
  for t in [0,720]:np.testing.assert_allclose(torso_pose(study,base,parents,pivots,t)[0],base)
