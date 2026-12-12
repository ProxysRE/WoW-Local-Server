import json,sys,unittest
from pathlib import Path
import numpy as np
from scipy.spatial.transform import Rotation
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from wow_workshop.native_reuse import blend_pose,timeline

class NativeReuseTests(unittest.TestCase):
 def test_blend_preserves_both_endpoints(self):
  a=np.array([np.eye(4)]);b=a.copy();b[0,:3,:3]=Rotation.from_euler('z',70,degrees=True).as_matrix();b[0,:3,3]=[1,2,3]
  np.testing.assert_array_equal(blend_pose(a,b,0,[-1],[[0,0,0]]),a);np.testing.assert_array_equal(blend_pose(a,b,1,[-1],[[0,0,0]]),b)
 def test_rotating_about_off_origin_pivot_keeps_joint_fixed(self):
  pivot=np.array([1.,2.,3.]);a=np.array([np.eye(4)]);b=a.copy();r=Rotation.from_euler('z',90,degrees=True).as_matrix();b[0,:3,:3]=r;b[0,:3,3]=pivot-r@pivot
  m=blend_pose(a,b,.5,[-1],[pivot])[0];np.testing.assert_allclose(m[:3,:3]@pivot+m[:3,3],pivot,atol=1e-8);self.assertAlmostEqual(np.linalg.det(m[:3,:3]),1)
 def test_child_inherits_parent_blend(self):
  a=np.array([np.eye(4),np.eye(4)]);b=a.copy();b[:,:3,3]=[1,0,0];m=blend_pose(a,b,.5,[-1,0],[[0,0,0],[0,0,1]])
  np.testing.assert_allclose(m[0,:3,3],[.5,0,0]);np.testing.assert_allclose(m[1,:3,3],[.5,0,0])
 def test_bad_weight_and_nonfinite_pose_refused(self):
  a=np.array([np.eye(4)])
  with self.assertRaises(ValueError):blend_pose(a,a,2,[-1],[[0,0,0]])
  a[0,0,0]=float('nan')
  with self.assertRaises(ValueError):blend_pose(a,a,.5,[-1],[[0,0,0]])
 def test_native_batch_uses_existing_class_ids_and_bounded_segments(self):
  root=Path(__file__).resolve().parents[1];m=json.loads((root/'drafts/blademaster-native-reuse.json').read_text());known={'A02':900001,'A04':900003,'T3_07':902130};self.assertEqual(len(m['entries']),3)
  for e in m['entries']:
   self.assertEqual(e['spell_id'],known[e['code']]);self.assertEqual(timeline(e,0)[-1],0);self.assertEqual(timeline(e,e['duration_ms'])[-1],0)
   self.assertLessEqual(e['segments'][-1]['end']+e['transition_ms'],e['duration_ms']);self.assertTrue(all(s['start']<s['end'] for s in e['segments']))
 def test_counter_crossfades_between_two_native_sources(self):
  e={'transition_ms':120,'segments':[{'animation_id':22,'start':120,'end':340},{'animation_id':85,'start':420,'end':800}]};first,f,second,g,mix,w=timeline(e,380)
  self.assertEqual((first['animation_id'],second['animation_id']),(22,85));self.assertAlmostEqual(mix,.5);self.assertEqual(w,1)
