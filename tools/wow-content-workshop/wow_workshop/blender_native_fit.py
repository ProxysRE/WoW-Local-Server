"""Editable native skeleton preview, verified against the read-only CPU sampler."""
import bpy,json,sys,math
from pathlib import Path
from mathutils import Vector,Matrix,Quaternion
sys.path.insert(0,str(Path(__file__).parent.parent))
from wow_workshop.animation_keys import Channels
source,out=sys.argv[sys.argv.index('--')+1:];p=json.loads(Path(source).read_text());out=Path(out)
bpy.ops.object.select_all(action='SELECT');bpy.ops.object.delete(use_global=False)
s=bpy.context.scene;s.render.engine='CYCLES';s.cycles.samples=12;s.cycles.use_denoising=False;s.render.resolution_x=s.render.resolution_y=480;s.render.resolution_percentage=100;s.render.image_settings.file_format='PNG';s.render.fps=30;s.frame_end=round(p['duration_ms']*.03)+1;s.world.color=(.15,.15,.15);s.view_settings.view_transform='Standard'
if 'render_size' in p:
 if not 128<=p['render_size']<=1024 or not 1<=p.get('render_samples',8)<=64:raise ValueError('Render budget outside preview limits')
 s.render.resolution_x=s.render.resolution_y=p['render_size'];s.cycles.samples=p.get('render_samples',8)
if p.get('image_preview'):s.cycles.transparent_max_bounces=32
def material(name,color,alpha=1):
 m=bpy.data.materials.new(name);m.use_nodes=True;n=m.node_tree.nodes;l=m.node_tree.links;n.clear();o=n.new('ShaderNodeOutputMaterial');d=n.new('ShaderNodeBsdfDiffuse');d.inputs[0].default_value=(*color,1)
 t=n.new('ShaderNodeBsdfTransparent');mix=n.new('ShaderNodeMixShader');mix.inputs[0].default_value=alpha;l.new(t.outputs[0],mix.inputs[1]);l.new(d.outputs[0],mix.inputs[2]);l.new(mix.outputs[0],o.inputs[0]);return m,mix
body,_=material('Clay proportions study',(.27,.34,.39));ghost,ghost_mix=material('Passive image',(.55,.67,.72),.30);steel,_=material('Own proxy sword',(.62,.67,.68));floor,_=material('Floor',(.11,.13,.14))
def actor(index):
 arm=bpy.data.armatures.new('Native bones '+str(index));rig=bpy.data.objects.new('Native rig '+str(index),arm);s.collection.objects.link(rig);bpy.context.view_layer.objects.active=rig;rig.select_set(True);bpy.ops.object.mode_set(mode='EDIT')
 for i,pivot in enumerate(p['pivots']):
  b=arm.edit_bones.new(str(i));b.head=pivot;b.tail=Vector(pivot)+Vector((0,0,.04))
 for i,parent in enumerate(p['parents']):
  if parent>=0:arm.edit_bones[str(i)].parent=arm.edit_bones[str(parent)]
 bpy.ops.object.mode_set(mode='OBJECT');rig.select_set(False)
 mesh=bpy.data.meshes.new('Original body geometry');mesh.from_pydata(p['vertices'],[],p['triangles']);mesh.update();ob=bpy.data.objects.new('Original human proportions '+str(index),mesh);s.collection.objects.link(ob);mesh.materials.append(ghost if index else body)
 for i in range(len(p['pivots'])):ob.vertex_groups.new(name=str(i))
 for vertex,(bones,weights) in enumerate(zip(p['bone_indices'],p['weights'])):
  total=sum(weights)
  for b,w in zip(bones,weights):
   if w:ob.vertex_groups[b].add([vertex],w/total,'ADD')
 mod=ob.modifiers.new('Original M2 weights','ARMATURE');mod.object=rig
 data=bpy.data.meshes.new('Own sword');data.from_pydata(p['sword']['vertices'],[],[f['v'] for f in p['sword']['faces']]);data.materials.append(ghost if index else steel);blade=bpy.data.objects.new('Hand attachment sword '+str(index),data);s.collection.objects.link(blade)
 return rig,ob,blade
actors=[actor(i) for i in range(len(p['frames'][0]['actors']))];max_error=0
buffer=Channels() if p.get('bulk_keys') else None
def insert(obj,field,frame):
 if buffer is None:obj.keyframe_insert(field,frame=frame)
 else:buffer.add(obj.id_data,obj.path_from_id(field),frame,getattr(obj,field))
trail=None
if 'ribbons' in p:
 data=bpy.data.meshes.new('Blade path ribbon');data.from_pydata(p['ribbons'][0]['vertices'],[],[[i*2,i*2+1,i*2+3,i*2+2] for i in range(len(p['ribbons'][0]['vertices'])//2-1)]);trail=bpy.data.objects.new('Authored steel trail',data);s.collection.objects.link(trail)
 tm=bpy.data.materials.new('Brief steel path');tm.use_nodes=True;n=tm.node_tree.nodes;l=tm.node_tree.links;n.clear();o=n.new('ShaderNodeOutputMaterial');e=n.new('ShaderNodeEmission');e.inputs[0].default_value=(.64,.73,.77,1);t=n.new('ShaderNodeBsdfTransparent');mix=n.new('ShaderNodeMixShader');l.new(t.outputs[0],mix.inputs[1]);l.new(e.outputs[0],mix.inputs[2]);l.new(mix.outputs[0],o.inputs[0]);data.materials.append(tm);trail.shape_key_add(name='Basis')
for sample in p.get('keyframes',p['frames']):
 f=1+sample['t']*.03
 for (rig,ob,blade),state in zip(actors,sample['actors']):
  done=set()
  def pose(i):
   if i in done:return
   parent=p['parents'][i]
   if parent>=0:pose(parent)
   pb=rig.pose.bones[str(i)];rest=rig.data.bones[str(i)].matrix_local;desired=Matrix(state['matrices'][i])@rest
   if parent>=0:
    parent_rest=rig.data.bones[str(parent)].matrix_local;parent_pose=Matrix(state['matrices'][parent])@parent_rest
    pb.matrix_basis=rest.inverted()@parent_rest@parent_pose.inverted()@desired
   else:pb.matrix_basis=rest.inverted()@desired
   done.add(i)
  for i in range(len(p['pivots'])):pose(i)
  bpy.context.view_layer.update()
  # Verify Blender's actual armature deformation before adding presentation offsets.
  if 'expected' in state:
   deps=bpy.context.evaluated_depsgraph_get();ev=ob.evaluated_get(deps);mesh=ev.to_mesh()
   error=max((Vector(v.co)-Vector(expected)).length for v,expected in zip(mesh.vertices,state['expected']));ev.to_mesh_clear();max_error=max(max_error,error)
   if error>2e-4:raise ValueError('Native skeleton mismatch: '+str(error))
  for bone in rig.pose.bones:
   bone.rotation_mode='QUATERNION'
   q=bone.rotation_quaternion.copy()
   if '_previous_fit_quaternion' in bone and q.dot(Quaternion(bone['_previous_fit_quaternion']))<0:q.negate()
   bone.rotation_quaternion=q;bone['_previous_fit_quaternion']=list(q)
   for field in ['location','rotation_quaternion','scale']:insert(bone,field,f)
  rig.location=state['offset'];ob.location=state['offset'];insert(rig,'location',f);insert(ob,'location',f)
  att=p['attachment'];matrix=Matrix(state['matrices'][att['bone']]);pos=matrix@Vector(att['position']);blade.location=pos+Vector(state['offset']);blade.rotation_mode='QUATERNION';blade.rotation_quaternion=(matrix.to_3x3()@Matrix.Rotation(math.pi/2,3,'Y')).to_quaternion();blade.scale=(.63,)*3
  q=blade.rotation_quaternion.copy()
  if '_previous_fit_quaternion' in blade and q.dot(Quaternion(blade['_previous_fit_quaternion']))<0:q.negate()
  blade.rotation_quaternion=q;blade['_previous_fit_quaternion']=list(q)
  for field in ['location','rotation_quaternion','scale']:insert(blade,field,f)
  if state['ghost']:ghost_mix.inputs[0].default_value=.30*state['alpha'];ghost_mix.inputs[0].keyframe_insert('default_value',frame=f)
 if trail and sample['t'] in p['times']:
  ribbon=next(r for r in p['ribbons'] if r['t']==sample['t']);key=trail.shape_key_add(name='Path '+str(sample['t']))
  for vertex,co in zip(key.data,ribbon['vertices']):vertex.co=co
  for other in trail.data.shape_keys.key_blocks[1:]:other.value=1 if other==key else 0;other.keyframe_insert('value',frame=f)
  # Future keys must also be zero at earlier authored points.
  for earlier in p['times']:
   if earlier<sample['t']:key.value=0;key.keyframe_insert('value',frame=1+earlier*.03)
  key.value=1;mix.inputs[0].default_value=ribbon['opacity'];mix.inputs[0].keyframe_insert('default_value',frame=f)
if buffer:buffer.flush(bpy)
if p.get('projectile'):
 spec=p['projectile'];start=spec['release_ms'];end=spec['end_ms'];f=1+start*.03;s.frame_set(int(f),subframe=f-int(f));held=actors[0][2];rotation=held.rotation_quaternion.copy();local_center=Vector(tuple((min(v.co[i] for v in held.data.vertices)+max(v.co[i] for v in held.data.vertices))/2 for i in range(3)));center=held.matrix_world@local_center
 pivot=bpy.data.objects.new('Thrown preview pivot',None);s.collection.objects.link(pivot);pivot.rotation_mode='QUATERNION';projectile=held.copy();projectile.animation_data_clear();projectile.name='Thrown preview blade';s.collection.objects.link(projectile);projectile.parent=pivot;projectile.matrix_parent_inverse=Matrix.Identity(4);projectile.rotation_mode='QUATERNION';projectile.rotation_quaternion=Quaternion();projectile.location=-Vector(tuple(local_center[i]*held.scale[i] for i in range(3)))
 for t in range(start,end+1,10):
  u=(t-start)/(end-start);pivot.location=center+Vector((spec['distance']*u,0,0));pivot.rotation_quaternion=Quaternion((0,1,0),2*math.pi*u)@rotation;pivot.keyframe_insert('location',frame=1+t*.03);pivot.keyframe_insert('rotation_quaternion',frame=1+t*.03)
 for obj,keys in [(held,[(0,False),(start,True),(end,False),(p['duration_ms'],False)]),(projectile,[(0,True),(start,False),(end,True),(p['duration_ms'],True)])]:
  for t,hidden in keys:obj.hide_render=hidden;obj.keyframe_insert('hide_render',frame=1+t*.03)
 (out/'projectile-reference.json').write_text(json.dumps(dict(start=center[:],end=(center+Vector((spec['distance'],0,0)))[:],center_local=local_center[:],rotation_pivot='mesh bounding box center',release_ms=start,end_ms=end,speed_reference=spec['distance']/((end-start)/1000),gameplay_modified=False,native_export=False),indent=2))

for obj in bpy.data.objects:
 if obj.animation_data and obj.animation_data.action:
  for curve in obj.animation_data.action.fcurves:
   for key in curve.keyframe_points:key.interpolation='CONSTANT' if curve.data_path=='hide_render' else 'LINEAR'
for datablock in [m.node_tree for m in bpy.data.materials if m.use_nodes]+[o.data.shape_keys for o in bpy.data.objects if o.type=='MESH' and o.data.shape_keys]:
 if datablock.animation_data and datablock.animation_data.action:
  for curve in datablock.animation_data.action.fcurves:
   for key in curve.keyframe_points:key.interpolation='CONSTANT' if curve.data_path=='hide_render' else 'LINEAR'
bpy.ops.mesh.primitive_plane_add(size=200,location=(0,0,-.02));bpy.context.object.data.materials.append(floor)
cd=bpy.data.cameras.new('Camera');cam=bpy.data.objects.new('Camera',cd);s.collection.objects.link(cam);center=Vector((0,.3,1));cam.location=(3.8,4,2.4);cam.rotation_euler=(center-cam.location).to_track_quat('-Z','Y').to_euler();cd.type='ORTHO';cd.ortho_scale=3.5;s.camera=cam
if p.get('authored'):
 center=Vector((0,.3,1.25));cam.rotation_euler=(center-cam.location).to_track_quat('-Z','Y').to_euler();cd.ortho_scale=float(p.get('render_ortho_scale',4.25))
 if not 3<=cd.ortho_scale<=8:raise ValueError('Preview camera scale outside 3..8')
camera_offset=Vector(p.get('camera_offset',[0,0,0]));cam.location+=camera_offset;center+=camera_offset;cam.rotation_euler=(center-cam.location).to_track_quat('-Z','Y').to_euler()
for pos,power in [((2,0,5),700),((-3,2,3),400)]:
 ld=bpy.data.lights.new('Light','AREA');ld.energy=power;ld.size=4;o=bpy.data.objects.new('Light',ld);s.collection.objects.link(o);o.location=pos;o.rotation_euler=(center-o.location).to_track_quat('-Z','Y').to_euler()
(out/'rig-proof.json').write_text(json.dumps(dict(max_vertex_error=max_error,tolerance=2e-4,bones=len(p['pivots']),vertices=len(p['vertices']),tested_frames=len(p['frames']),animation_exported=False),indent=2))
s.frame_set(1);bpy.ops.wm.save_as_mainfile(filepath=str(out/'native-fit.blend'));(out/'frames').mkdir()
for i,t in enumerate(p['times']):
 f=1+t*.03;s.frame_set(int(f),subframe=f-int(f));s.render.filepath=str(out/'frames'/f'{i:03}.png');bpy.ops.render.render(write_still=True)
