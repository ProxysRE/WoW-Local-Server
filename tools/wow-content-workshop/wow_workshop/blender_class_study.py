"""Blender-only articulated proxy previs. Does NOT export character animations."""
import bpy
from mathutils import Vector,Matrix,Quaternion
import json,sys,math
from pathlib import Path
source,out=sys.argv[sys.argv.index('--')+1:];out=Path(out);payload=json.loads(Path(source).read_text());study=payload['study']
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from wow_workshop.class_drafts import interpolate,arm,image_visibility
bpy.ops.object.select_all(action='SELECT');bpy.ops.object.delete(use_global=False)
scene=bpy.context.scene;scene.render.engine='CYCLES';scene.cycles.device='CPU';scene.cycles.samples=12;scene.cycles.use_denoising=False
scene.render.resolution_x=scene.render.resolution_y=384;scene.render.resolution_percentage=100;scene.render.image_settings.file_format='PNG';scene.render.fps=30
scene.world.color=(.20,.20,.20);scene.view_settings.view_transform='Standard';scene.frame_end=round(study['motion']['duration_ms']*.03)+1

def mat(name,color,alpha=1):
 m=bpy.data.materials.new(name);m.use_nodes=True;n=m.node_tree.nodes;l=m.node_tree.links;n.clear();o=n.new('ShaderNodeOutputMaterial');d=n.new('ShaderNodeBsdfDiffuse');d.inputs['Color'].default_value=(*color,1)
 if alpha<1:
  t=n.new('ShaderNodeBsdfTransparent');mix=n.new('ShaderNodeMixShader');mix.inputs[0].default_value=alpha;l.new(t.outputs[0],mix.inputs[1]);l.new(d.outputs[0],mix.inputs[2]);l.new(mix.outputs[0],o.inputs['Surface'])
 else:l.new(d.outputs[0],o.inputs['Surface'])
 return m
body=mat('Proxy only',(0.33,.36,.38));joint=mat('Joints',(.22,.24,.25));steel=mat('Blade',(.72,.76,.76));gripmat=mat('Grip',(.26,.17,.08));ghost=mat('Image study',(.55,.65,.7),.26)

def sphere(name,radius,material):
 bpy.ops.mesh.primitive_uv_sphere_add(segments=8,ring_count=4,radius=radius);o=bpy.context.object;o.name=name;o.data.materials.append(material);return o

def rod(name,radius,material):
 bpy.ops.mesh.primitive_cylinder_add(vertices=6,radius=radius,depth=1);o=bpy.context.object;o.name=name;o.data.materials.append(material);return o

def segment(o,a,b):
 a,b=Vector(a),Vector(b);delta=b-a;o.location=(a+b)/2;o.rotation_euler=delta.to_track_quat('Z','Y').to_euler();o.scale=(1,1,max(.001,delta.length))

def key(o,frame):
 q=o.rotation_euler.to_quaternion()
 if '_previous_quaternion' in o and q.dot(Quaternion(o['_previous_quaternion']))<0:q.negate()
 o['_previous_quaternion']=list(q);o.rotation_mode='QUATERNION';o.rotation_quaternion=q
 for name in ['location','rotation_quaternion','scale']:o.keyframe_insert(name,frame=frame)


def make_actor(prefix,material):
 objects={n:rod(prefix+n,r,material) for n,r in [('torso',.20),('upperR',.065),('lowerR',.055),('upperL',.065),('lowerL',.055),('thighR',.09),('shinR',.065),('thighL',.09),('shinL',.065)]}
 for n,r in [('head',.14),('handR',.065),('handL',.065)]:objects[n]=sphere(prefix+n,r,material)
 return objects


def actor_pose(objects,pose,offset=(0,0,0)):
 yaw=Matrix.Rotation(math.radians(pose.get('yaw',0)),3,'Z');shift=Vector(offset)+Vector(pose.get('root',[0,0,0]))
 def world(v):return yaw@Vector(v)+shift
 origin=Vector(pose['grip']);direction=Vector(pose['direction']).normalized();handR=origin+direction*.06;handL=origin-direction*.16
 local={}
 for side,name,hand in [(1,'R',handR),(-1,'L',handL)]:
  shoulder=[side*.25,0,1.43];elbow=arm(shoulder,list(hand),side);local['upper'+name]=(shoulder,elbow);local['lower'+name]=(elbow,list(hand));objects['hand'+name].location=world(hand);objects['hand'+name].scale=(1,1,1)
 for side,name,y in [(1,'R',-.16),(-1,'L',.20)]:
  hip=[side*.12,0,.92];knee=[side*.15,y*.5,.53];foot=[side*.17,y,.11];local['thigh'+name]=(hip,knee);local['shin'+name]=(knee,foot)
 local['torso']=([0,0,.95],[0,0,1.43])
 for name,(a,b) in local.items():segment(objects[name],world(a),world(b))
 objects['head'].location=world([0,0,1.69]);objects['head'].scale=(1,1,1)
 return world(origin),yaw@direction

swordmesh=payload['sword'];data=bpy.data.meshes.new('Blade proxy');data.from_pydata(swordmesh['vertices'],[],[f['v'] for f in swordmesh['faces']]);data.update()
data.materials.append(steel);data.materials.append(gripmat)
for poly,face in zip(data.polygons,swordmesh['faces']):poly.material_index=0 if face['material']==0 else 1
sword=bpy.data.objects.new('Two-hand blade proxy',data);scene.collection.objects.link(sword)
projectile=None
if study['motion']['mode']=='throw':projectile=bpy.data.objects.new('Projectile visual copy',data);scene.collection.objects.link(projectile)
owner=make_actor('Owner-',body);copies=[];copy_blades=[]
image_specs=study.get('images',[])
if study['motion']['mode']=='images':image_specs=[dict(group='active',offset=o,spawn_ms=250,fade_in_ms=100,poses=study['motion']['poses']) for o in [(-.85,.1,0),(.85,.1,0),(0,-.75,0)]]
ghost_mats=[mat('Image '+i['group']+' '+str(n),(.55,.65,.7) if i['group']!='guard' else (.65,.67,.59),.42 if i['group']=='guard' else .28) for n,i in enumerate(image_specs)]
copies=[make_actor('Image'+str(i)+'-',ghost_mats[i]) for i in range(len(image_specs))]
for i in range(len(copies)):
 gd=data.copy();gd.materials.clear();gd.materials.append(ghost_mats[i])
 for polygon in gd.polygons:polygon.material_index=0
 gs=bpy.data.objects.new('Image blade '+str(i),gd);scene.collection.objects.link(gs);copy_blades.append(gs)
# A neutral target and ground aid scale; this is not an imported game character.
bpy.ops.mesh.primitive_cylinder_add(vertices=8,radius=.18,depth=1.1,location=(0,1.55,.65));target=bpy.context.object;target.name='Target marker';target.data.materials.append(mat('Target',(.35,.29,.21)))
bpy.ops.mesh.primitive_plane_add(size=200,location=(0,0,-.015));bpy.context.object.data.materials.append(mat('Ground',(.10,.12,.13)))
if projectile:target.location.y=3.47
if 'leap' in study:target.location.y=study['leap']['distance']+1.3
# Native-exported effect geometry/UV is used for the contact cue.
fx=payload['effect'];ed=bpy.data.meshes.new('Draft effect');ed.from_pydata(fx['vertices'],[],[f['v'] for f in fx['faces']]);ed.update();uv=ed.uv_layers.new()
for loop in ed.loops:
 u,v=fx['uv'][loop.vertex_index];uv.data[loop.index].uv=(u,1-v)
fx_objects=[]
for j,contact in enumerate(study['storyboard_contact_ms']):
 m=bpy.data.materials.new('Contact cue '+str(j));m.use_nodes=True;n=m.node_tree.nodes;l=m.node_tree.links;n.clear();o=n.new('ShaderNodeOutputMaterial');e=n.new('ShaderNodeEmission');tex=n.new('ShaderNodeTexImage');tex.image=bpy.data.images.load(payload['effect_texture']);tex.image.pack();tex.extension='EXTEND';l.new(tex.outputs['Color'],e.inputs['Color'])
 trans=n.new('ShaderNodeBsdfTransparent');mix=n.new('ShaderNodeMixShader');mult=n.new('ShaderNodeMath');mult.operation='MULTIPLY';amount=n.new('ShaderNodeValue');l.new(tex.outputs['Alpha'],mult.inputs[0]);l.new(amount.outputs[0],mult.inputs[1]);l.new(mult.outputs[0],mix.inputs[0]);l.new(trans.outputs[0],mix.inputs[1]);l.new(e.outputs[0],mix.inputs[2]);l.new(mix.outputs[0],o.inputs['Surface'])
 instance=bpy.data.objects.new('Contact '+str(j),ed.copy());scene.collection.objects.link(instance);instance.data.materials.append(m)
 instance.rotation_euler=(math.radians(35),0,math.pi/2);instance.location=(0,.15,.9);instance.scale=(.7,.7,.7)
 if study['code']=='A05':instance.rotation_euler=(0,0,math.pi/2);instance.location=(0,0,.8);instance.scale=(1,1,1)
 if study['code']=='A03':instance.rotation_euler=(0,0,0);instance.location=(0,1.25,1.12)
 if study['code']=='A07':instance.location=(0,3.47,1.1);instance.scale=(.4,.4,.4)
 if study['code']=='A08':instance.rotation_euler=(0,0,0);instance.location=(0,.25,1.05)
 if 'leap' in study:instance.rotation_euler=(0,0,0);instance.location=(0,study['leap']['distance']+.65,.12)
 if 'cue' in study:
  cue=study['cue'];instance.rotation_euler=tuple(math.radians(v) for v in cue['rotation']);instance.location=cue['offset'];instance.scale=(cue['scale'],)*3
 fx_objects.append((instance,amount,contact))
for t in payload['times']:
 frame=1+t*.03;pose=interpolate(study['motion']['poses'],t);origin,direction=actor_pose(owner,pose)
 sword.location=origin;sword.rotation_euler=direction.to_track_quat('Z','Y').to_euler();sword.scale=(.72,.72,.72)
 for obj in [*owner.values(),sword]:key(obj,frame)
 if projectile:
  launch=study['projectile'];u=(t-launch['release_ms'])/(launch['impact_ms']-launch['release_ms']);visible=0<=u<=1
  release=interpolate(study['motion']['poses'],launch['release_ms']);projectile.location=Vector(release['grip'])+Vector((0,max(0,min(1,u))*launch['distance'],0));projectile.rotation_euler=(math.pi/2,0,u*6*math.pi);projectile.scale=(.72,.72,.72) if visible else (0,0,0);key(projectile,frame)
 for i,copy in enumerate(copies):
  spec=image_specs[i];ghost_pose=interpolate(spec['poses'],t);ghost_origin,ghost_direction=actor_pose(copy,ghost_pose,offset=spec['offset']);scale=image_visibility(spec,t)
  for obj in copy.values():obj.scale*=scale;key(obj,frame)
  gs=copy_blades[i];gs.location=ghost_origin;gs.rotation_euler=ghost_direction.to_track_quat('Z','Y').to_euler();gs.scale=(.72*scale,)*3;key(gs,frame)
 for obj,amount,contact in fx_objects:
  local=t-contact;duration=study['effect']['duration_ms']
  from wow_workshop.timeline import opacity
  value=opacity(study['effect']['opacity'],local) if 0<=local<=duration else 0
  amount.outputs[0].default_value=value;amount.outputs[0].keyframe_insert('default_value',frame=frame)
# Every authored segment is linear; all exact event times are present among frames.
for obj in bpy.data.objects:
 if obj.animation_data and obj.animation_data.action:
  for curve in obj.animation_data.action.fcurves:
   for point in curve.keyframe_points:point.interpolation='LINEAR'
for material in bpy.data.materials:
 if material.node_tree and material.node_tree.animation_data and material.node_tree.animation_data.action:
  for curve in material.node_tree.animation_data.action.fcurves:
   for point in curve.keyframe_points:point.interpolation='LINEAR'
cd=bpy.data.cameras.new('Study camera');camera=bpy.data.objects.new('Study camera',cd);scene.collection.objects.link(camera);center=Vector((0,1.6 if projectile else .45,1.25));camera.location=(3.3,5.4,2.7);camera.rotation_euler=(center-camera.location).to_track_quat('-Z','Y').to_euler();cd.type='ORTHO';cd.ortho_scale=3.65 if not projectile else 4.5;scene.camera=camera
if 'leap' in study:
 center=Vector((0,3.2,1.0));camera.location=(7,5.8,4);camera.rotation_euler=(center-camera.location).to_track_quat('-Z','Y').to_euler();cd.ortho_scale=8.5
for name,pos,power in [('Key',(0,1,5),700),('Fill',(-3,0,3),350)]:
 ld=bpy.data.lights.new(name,'AREA');ld.energy=power;ld.size=4;ob=bpy.data.objects.new(name,ld);scene.collection.objects.link(ob);ob.location=pos;ob.rotation_euler=(center-ob.location).to_track_quat('-Z','Y').to_euler()
scene.frame_set(1);bpy.ops.wm.save_as_mainfile(filepath=str(out/'motion-study.blend'))
(out/'frames').mkdir()
for i,t in enumerate(payload['times']):
 f=1+t*.03;scene.frame_set(int(f),subframe=f-int(f));scene.render.filepath=str(out/'frames'/f'{i:03}.png');bpy.ops.render.render(write_still=True)
