"""Verify saved effect interpolation, phase gating and camera bounds in Blender."""
import bpy,json,sys
from pathlib import Path
sys.path.insert(0,str(Path(__file__).parent))
from wow_workshop.blade_trails import effect_windows
from mathutils import Vector
from bpy_extras.object_utils import world_to_camera_view
folder=Path(sys.argv[sys.argv.index('--')+1]);p=json.loads((folder/'input.json').read_text());config=json.loads((folder/'trail.json').read_text());entry=config['entry'];bpy.ops.wm.open_mainfile(filepath=str(folder/'native-fit.blend'));s=bpy.context.scene
blade=bpy.data.objects['Hand attachment sword 0'];trail=bpy.data.objects['Steel blade path'];alpha=trail.data.materials[0].node_tree.nodes['Window opacity'];bounds=[1.,1.,0.,0.];max_tip=0;active=0
windows=effect_windows(entry);window_counts=[0]*len(windows)
step=config['keys_ms']/2;times=sorted(set([i*step for i in range(round(p['duration_ms']/step)+1)]+p['times']));local=[[-.055,0,2.20],[.055,0,2.20]] if entry['kind']=='tip' else [[0,0,1.50],[0,0,2.20]]
for t in times:
 f=1+t*.03;s.frame_set(int(f),subframe=f-int(f));value=alpha.outputs[0].default_value
 if not any(start<t<end for start,end in windows):
  if abs(value)>1e-7:raise ValueError('Trail visible outside attack window')
 if value>1e-4:
  for i,(start,end) in enumerate(windows):
   if start<t<end:window_counts[i]+=1
  active+=1;ev=trail.evaluated_get(bpy.context.evaluated_depsgraph_get());data=ev.to_mesh()
  for v,pos in zip(data.vertices[-2:],local):max_tip=max(max_tip,(v.co-blade.matrix_world@Vector(pos)).length)
  for v in data.vertices:
   uv=world_to_camera_view(s,s.camera,v.co);bounds=[min(bounds[0],uv.x),min(bounds[1],uv.y),max(bounds[2],uv.x),max(bounds[3],uv.y)]
   if uv.z<=0:raise ValueError('Effect behind camera')
  ev.to_mesh_clear()
 if 'glint_window' in entry:
  ob=bpy.data.objects['Parry accent'];v=ob.data.materials[0].node_tree.nodes['Window opacity'].outputs[0].default_value
  if (t<=entry['glint_window'][0] or t>=entry['glint_window'][1]) and abs(v)>1e-7:raise ValueError('Parry accent outside window')
  if v>1e-4:
   for vertex in ob.data.vertices:
    uv=world_to_camera_view(s,s.camera,ob.matrix_world@vertex.co);bounds=[min(bounds[0],uv.x),min(bounds[1],uv.y),max(bounds[2],uv.x),max(bounds[3],uv.y)]
if not all(window_counts) or not active or max_tip>.01 or min(bounds[:2])<.01 or max(bounds[2:])>.99:raise ValueError('Effect drift or framing '+str((active,max_tip,bounds)))
(folder/'trail-interpolation-proof.json').write_text(json.dumps(dict(samples=len(times),step_ms=step,active_samples=active,max_current_blade_error=max_tip,tolerance=.01,visible_effect_bounds=bounds,camera_margin=.01,phase_gating=True,window_active_samples=window_counts,verified_saved_scene=True),indent=2));print('Saved effect interpolation passed',max_tip)
