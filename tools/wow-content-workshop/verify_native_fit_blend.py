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
   hilt=blade.location-blade.rotation_quaternion@Vector((0,0,.13));max_hilt_error=max(max_hilt_error,(rig.matrix_world@actual-hilt).length)
if max_vertex>2e-4 or max_attachment>2e-4 or max_left_grip>2e-4 or max_hilt_error>2e-4:raise ValueError('Saved animation disagrees with sample: '+str((max_vertex,max_attachment,max_left_grip,max_hilt_error)))
(folder/'saved-animation-proof.json').write_text(json.dumps(dict(max_vertex_error=max_vertex,max_attachment_error=max_attachment,max_left_grip_error=max_left_grip,max_hilt_error=max_hilt_error,tolerance=.0002,frames=len(p['frames']),verified_saved_blend=True),indent=2))
if p.get('torso_authored') or p.get('dense_grip_validation'):
 max_between=0;max_foot=0;refs={};rig=bpy.data.objects['Native rig 0'];blade=bpy.data.objects['Hand attachment sword 0']
 step_ms=p.get('validation_step_ms',2.5);samples=round(p['duration_ms']/step_ms)+1
 for step in range(samples):
  t=step*step_ms;f=1+t*.03;bpy.context.scene.frame_set(int(f),subframe=f-int(f))
  bone=rig.pose.bones['110'];actual=rig.matrix_world@bone.matrix@rig.data.bones['110'].matrix_local.inverted()@Vector(p['pivots'][110]);hilt=blade.location-blade.rotation_quaternion@Vector((0,0,.13));max_between=max(max_between,(actual-hilt).length)
  for i in [21,23,35,36]:
   foot=rig.matrix_world@rig.pose.bones[str(i)].matrix@rig.data.bones[str(i)].matrix_local.inverted()@Vector(p['pivots'][i])
   if i not in refs:refs[i]=foot.copy()
   max_foot=max(max_foot,(foot-refs[i]).length)
 if max_between>.0015 or (p.get('torso_authored') and max_foot>.00002):raise ValueError('Between-frame grip/support failed '+str((max_between,max_foot)))
 (folder/'between-frame-proof.json').write_text(json.dumps(dict(samples=samples,step_ms=step_ms,key_step_ms=p.get('key_step_ms',5),max_hilt_error=max_between,hilt_tolerance=.0015,max_foot_bone_drift=max_foot,foot_motion_from_donor=bool(p.get('dense_grip_validation')),foot_tolerance=.00002 if p.get('torso_authored') else None),indent=2))
print('Saved native animation verified',max_vertex,max_attachment)

if p.get('projectile'):
 spec=p['projectile'];ref=json.loads((folder/'projectile-reference.json').read_text());ob=bpy.data.objects['Thrown preview blade'];held=bpy.data.objects['Hand attachment sword 0'];maximum=0;minimum_z=1e9
 for t in range(p['duration_ms']+1):
  f=1+t*.03;bpy.context.scene.frame_set(int(f),subframe=f-int(f));visible=spec['release_ms']<=t<spec['end_ms']
  if bool(ob.hide_render)==visible or bool(held.hide_render)!=visible:raise ValueError('Thrown/held visibility wrong')
  if visible:
   u=(t-spec['release_ms'])/(spec['end_ms']-spec['release_ms']);expected=Vector(ref['start'])+Vector((spec['distance']*u,0,0));maximum=max(maximum,(ob.matrix_world@Vector(ref['center_local'])-expected).length);minimum_z=min(minimum_z,min((ob.matrix_world@v.co).z for v in ob.data.vertices))
 if maximum>2e-5 or minimum_z<.01:raise ValueError('Projectile path drift or floor intersection '+str((maximum,minimum_z)))
 (folder/'projectile-proof.json').write_text(json.dumps(dict(samples=p['duration_ms']+1,max_position_error=maximum,min_visible_vertex_z=minimum_z,ground_plane_verified=True,held_visibility_verified=True,speed_reference=50,gameplay_modified=False,native_export=False),indent=2))
if p.get('framing_validation'):
 from bpy_extras.object_utils import world_to_camera_view
 bounds=[1.,1.,0.,0.];depth=True
 for sample in p['frames']:
  f=1+sample['t']*.03;bpy.context.scene.frame_set(int(f),subframe=f-int(f));deps=bpy.context.evaluated_depsgraph_get()
  names=[name for i in range(len(p['frames'][0]['actors'])) for name in ['Original human proportions '+str(i),'Hand attachment sword '+str(i)]]+(['Thrown preview blade'] if p.get('projectile') else [])
  for name in names:
   ob=bpy.data.objects[name]
   if ob.hide_render:continue
   ev=ob.evaluated_get(deps);mesh=ev.to_mesh()
   for vertex in mesh.vertices:
    uv=world_to_camera_view(bpy.context.scene,bpy.context.scene.camera,ob.matrix_world@vertex.co);bounds=[min(bounds[0],uv.x),min(bounds[1],uv.y),max(bounds[2],uv.x),max(bounds[3],uv.y)];depth=depth and uv.z>0
   ev.to_mesh_clear()
 if not depth or min(bounds[:2])<.01 or max(bounds[2:])>.99:raise ValueError('Character/weapon outside camera '+str(bounds))
 (folder/'framing-proof.json').write_text(json.dumps(dict(bounds=bounds,positive_depth=depth,margin=.01,frames=len(p['frames']),passed=True),indent=2))

if p.get('image_preview'):
 tree=bpy.data.materials['Passive image'].node_tree;mix=next(n for n in tree.nodes if n.type=='MIX_SHADER');maximum=0;count=len(p['frames'][0]['actors'])-1
 for sample in p['frames']:
  f=1+sample['t']*.03;bpy.context.scene.frame_set(int(f),subframe=f-int(f));alphas=[a['alpha'] for a in sample['actors'] if a['ghost']]
  if len(alphas)!=count or any(abs(a-alphas[0])>1e-8 for a in alphas):raise ValueError('Shared ghost material requires equal opacity')
  maximum=max(maximum,abs(mix.inputs[0].default_value-.30*alphas[0]))
 if count!=3 or maximum>2e-6:raise ValueError('Image count or opacity differs')
 (folder/'images-proof.json').write_text(json.dumps(dict(images=count,frames=len(p['frames']),max_opacity_error=maximum,all_actors_geometry_verified=True,spell_lifetime_not_simulated=True,gameplay_modified=False,native_export=False),indent=2))

if p.get('leg_sweep_validation'):
 spec=p['leg_sweep_validation'];rig=bpy.data.objects['Native rig 0'];maximum=-1e9;length_error=0;refs=p['limb_reference_lengths']
 def joint(i):return rig.matrix_world@rig.pose.bones[str(i)].matrix@rig.data.bones[str(i)].matrix_local.inverted()@Vector(p['pivots'][i])
 count=round(p['duration_ms']/.625)+1
 for step in range(count):
  f=1+step*.625*.03;bpy.context.scene.frame_set(int(f),subframe=f-int(f));upper,lower,ankle,toe=spec['chain'];a,b,c=[joint(i) for i in [upper,lower,ankle]];maximum=max(maximum,c.z)
  t=step*.625;j=min(len(refs)-2,int(t/p['key_step_ms']));u=(t-refs[j]['t'])/(refs[j+1]['t']-refs[j]['t']);expected=[refs[j]['lengths'][i]*(1-u)+refs[j+1]['lengths'][i]*u for i in [0,1]]
  length_error=max(length_error,abs((a-b).length-expected[0]),abs((b-c).length-expected[1]))
 if maximum>spec['max_ankle_z']+.001 or length_error>2e-4:raise ValueError('Saved low sweep height/length failed '+str((maximum,length_error)))
 (folder/'sweep-proof.json').write_text(json.dumps(dict(samples=count,step_ms=.625,max_ankle_z=maximum,ankle_limit=spec['max_ankle_z'],height_tolerance=.001,max_segment_length_error_from_native=length_error,length_tolerance=2e-4,gameplay_modified=False,native_export=False),indent=2))

if p.get('body_turn_validation'):
 import math
 rig=bpy.data.objects['Native rig 0'];previous=None;total=0;count=round(p['duration_ms']/1.25)+1
 for step in range(count):
  f=1+step*1.25*.03;bpy.context.scene.frame_set(int(f),subframe=f-int(f));m=rig.pose.bones['0'].matrix@rig.data.bones['0'].matrix_local.inverted();angle=math.atan2(m[1][0],m[0][0])
  if previous is not None:total+=math.remainder(angle-previous,2*math.pi)
  previous=angle
 degrees=math.degrees(total)
 if abs(degrees-p['body_turn_validation']['degrees'])>.01:raise ValueError('Saved full turn is incomplete '+str(degrees))
 (folder/'turn-proof.json').write_text(json.dumps(dict(samples=count,step_ms=1.25,unwrapped_degrees=degrees,target_degrees=p['body_turn_validation']['degrees'],degree_tolerance=.01,planted_feet_claimed=False,gameplay_modified=False,native_export=False),indent=2))
