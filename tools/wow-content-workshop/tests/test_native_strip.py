import sys,unittest,tempfile,copy
from pathlib import Path
sys.path.insert(0,str(Path(__file__).parents[1]))
from wow_workshop.native_strip import make_mesh,validate_deformation,decoded_positions,verify_roundtrip,verify_reference,sample
from wow_workshop.m2 import export,inspect_model

def fixture():
 return make_mesh(dict(times=[0,50,100],opacity=[0,.65,0],frames=[[[0,0,z],[0,.1,z],[1,0,z],[1,.1,z]] for z in [0,.5,1]]),'TEST')

class NativeStrip(unittest.TestCase):
 def test_native_bones_tracks_and_skin_roundtrip(self):
  with tempfile.TemporaryDirectory() as temp:
   m=fixture();out=Path(temp)/'out';r=export(m,out);model,info=inspect_model(out/'assets'/m['game_path']);self.assertEqual(info['bones'],5);self.assertEqual(r['deformation']['moving_bones'],4);self.assertTrue(r['deformation']['skin_palette_verified']);self.assertEqual(model.root.materials[0].blending_mode,2)
   self.assertTrue(all(abs(v[2]-.25)<1e-6 for v in decoded_positions(model,25)))
   self.assertGreaterEqual(model.root.bounding_box.max[2],1)
 def test_fractional_time_is_linear_and_clamped(self):
  self.assertEqual(sample([0,10],[[0,2,4],[10,12,14]],2.5),[2.5,4.5,6.5]);self.assertEqual(sample([0,10],[[0],[10]],20),[10])
 def test_bad_key_grids_and_nonfinite_positions_are_rejected(self):
  for change in [dict(times=[0,0,100]),dict(times=[0,50.5,100]),dict(times=[0,50,99]),dict(frames=[[[0,0,0]]]*3)]:
   m=fixture();m['deformation'].update(change)
   with self.assertRaises(ValueError):validate_deformation(m)
  m=fixture();m['deformation']['frames'][1][0][0]=float('nan')
  with self.assertRaises(ValueError):validate_deformation(m)
 def test_tampered_track_is_detected(self):
  with tempfile.TemporaryDirectory() as temp:
   m=fixture();out=Path(temp)/'out';export(m,out);model,_=inspect_model(out/'assets'/m['game_path']);model.root.bones[1].translation.values[0].values[1]=(10,10,10)
   with self.assertRaises(ValueError):verify_roundtrip(m,model)
 def test_invalid_export_leaves_no_output(self):
  with tempfile.TemporaryDirectory() as temp:
   out=Path(temp)/'out';m=fixture();m['deformation']={}
   with self.assertRaises(ValueError):export(m,out)
   self.assertFalse(out.exists())

class NativeReference(unittest.TestCase):
 def test_independent_midpoint_reference_and_corruption(self):
  with tempfile.TemporaryDirectory() as temp:
   m=fixture();out=Path(temp)/'out';export(m,out);model,_=inspect_model(out/'assets'/m['game_path']);capture=dict(frames=m['deformation']['frames'],validation_times=[0,25,100],validation_frames=[[[0,0,z],[0,.1,z],[1,0,z],[1,.1,z]] for z in [0,.25,1]],validation_opacity=[0,.325,0]);self.assertLess(verify_reference(capture,model)['max_position_error'],1e-6)
   capture['validation_frames'][1][0][2]=.5
   with self.assertRaises(ValueError):verify_reference(capture,model)

class CurvedStrip(unittest.TestCase):
 def test_native_parent_scale_encodes_curved_interval(self):
  with tempfile.TemporaryDirectory() as temp:
   m=fixture();m['deformation']['midpoints']=[[[0,0,z],[0,.1,z],[1,0,z],[1,.1,z]] for z in [.2,.7]];out=Path(temp)/'out';report=export(m,out);model,_=inspect_model(out/'assets'/m['game_path']);self.assertEqual(len(model.root.bones),9);self.assertTrue(report['deformation']['curved_intervals']);self.assertTrue(all(abs(v[2]-.2)<1e-6 for v in decoded_positions(model,25)));self.assertTrue(all(abs(v[2]-.0875)<1e-6 for v in decoded_positions(model,12.5)))
   model.root.bones[1].scale.interpolation_type=0
   with self.assertRaises(ValueError):verify_roundtrip(m,model)
 def test_curved_motion_bounds_include_between_key_extremum(self):
  with tempfile.TemporaryDirectory() as temp:
   m=fixture();m['deformation']['midpoints']=[[[0,0,z],[0,.1,z],[1,0,z],[1,.1,z]] for z in [2,.7]];out=Path(temp)/'out';export(m,out);model,_=inspect_model(out/'assets'/m['game_path']);self.assertGreater(model.root.bounding_box.max[2],2);self.assertTrue(all(v[2]<=model.root.bounding_box.max[2] for v in decoded_positions(model,28.125)))
