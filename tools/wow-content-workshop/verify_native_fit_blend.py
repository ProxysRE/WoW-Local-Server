"""Run inside Blender to verify saved, re-evaluated animation and attachment keys."""
import bpy,json,sys
from pathlib import Path
from mathutils import Vector,Matrix
folder=Path(sys.argv[sys.argv.index('--')+1]);p=json.loads((folder/'input.json').read_text());bpy.ops.wm.open_mainfile(filepath=str(folder/'native-fit.blend'))
max_vertex=0;max_attachment=0;max_left_grip=0;max_hilt_error=0
for sample in p['frames']:
 f=1+sample['t']*.03;bpy.context.scene.frame_set(int(f),subframe=f-int(f));deps=bpy.context.evaluated_depsgraph_get()
 for index,state in enumerate(sample['actors']):
  ob=bpy.data.objects['Original human proportions '+str(index)];ev=ob.evaluated_get(deps);mesh=ev.to_mesh()
  error=max((v.co-Vector(expected)).length for v,expected in zip(mesh.vertices,state['expected']));ev.to_mesh_clear();max_vertex=max(max_vertex,error)
  point=p['attachment'];expected=Matrix(state['matrices'][point['bone']])@Vector(point['position'])+Vector(state['offset']);blade=bpy.data.objects['Hand attachment sword '+str(index)];max_attachment=max(max_attachment,(blade.location-expected).length)
  if 'left_grip' in state:
   rig=bpy.data.objects['Native rig '+str(index)];bone=rig.pose.bones['110'];rest=rig.data.bones['110'].matrix_local
   actual=bone.matrix@rest.inverted()@Vector(p['pivots'][110]);max_left_grip=max(max_left_grip,(actual-Vector(state['left_grip'])).length)
   hilt=blade.location-blade.rotation_quaternion@Vector((0,0,.13));max_hilt_error=max(max_hilt_error,(actual-hilt).length)
if max_vertex>2e-4 or max_attachment>2e-4 or max_left_grip>2e-4 or max_hilt_error>2e-4:raise ValueError('Saved animation disagrees with sample: '+str((max_vertex,max_attachment,max_left_grip,max_hilt_error)))
(folder/'saved-animation-proof.json').write_text(json.dumps(dict(max_vertex_error=max_vertex,max_attachment_error=max_attachment,max_left_grip_error=max_left_grip,max_hilt_error=max_hilt_error,tolerance=.0002,frames=len(p['frames']),verified_saved_blend=True),indent=2))
if p.get('torso_authored') or p.get('dense_grip_validation'):
 max_between=0;max_foot=0;refs={};rig=bpy.data.objects['Native rig 0'];blade=bpy.data.objects['Hand attachment sword 0']
 step_ms=p.get('validation_step_ms',2.5);samples=round(p['duration_ms']/step_ms)+1
 for step in range(samples):
  t=step*step_ms;f=1+t*.03;bpy.context.scene.frame_set(int(f),subframe=f-int(f))
  bone=rig.pose.bones['110'];actual=bone.matrix@rig.data.bones['110'].matrix_local.inverted()@Vector(p['pivots'][110]);hilt=blade.location-blade.rotation_quaternion@Vector((0,0,.13));max_between=max(max_between,(actual-hilt).length)
  for i in [21,23,35,36]:
   foot=rig.pose.bones[str(i)].matrix@rig.data.bones[str(i)].matrix_local.inverted()@Vector(p['pivots'][i])
   if i not in refs:refs[i]=foot.copy()
   max_foot=max(max_foot,(foot-refs[i]).length)
 if max_between>.0015 or (p.get('torso_authored') and max_foot>.00002):raise ValueError('Between-frame grip/support failed '+str((max_between,max_foot)))
 (folder/'between-frame-proof.json').write_text(json.dumps(dict(samples=samples,step_ms=step_ms,key_step_ms=p.get('key_step_ms',5),max_hilt_error=max_between,hilt_tolerance=.0015,max_foot_bone_drift=max_foot,foot_motion_from_donor=bool(p.get('dense_grip_validation')),foot_tolerance=.00002 if p.get('torso_authored') else None),indent=2))
print('Saved native animation verified',max_vertex,max_attachment)
