"""Load a verified saved study; reuse its rig, camera, sword and body unchanged."""
import bpy,sys,json,hashlib,math
from pathlib import Path
from mathutils import Vector
root=Path(__file__).parent;sys.path.insert(0,str(root))
from wow_workshop.blade_trails import envelope,history_times,strip,topology,effect_windows,trail_phase
source,out=sys.argv[sys.argv.index('--')+1:];source=Path(source);out=Path(out)
p=json.loads((source/'input.json').read_text());config=json.loads((out/'trail.json').read_text());entry=config['entry'];bpy.ops.wm.open_mainfile(filepath=str(source/'native-fit.blend'));s=bpy.context.scene
rig=bpy.data.objects['Native rig 0'];blade=bpy.data.objects['Hand attachment sword 0']
def digest():
 data=[]
 for ob in [rig,blade]:
  data.append((ob.name,[(f.data_path,f.array_index,[(list(k.co),k.interpolation) for k in f.keyframe_points]) for f in ob.animation_data.action.fcurves]))
 return hashlib.sha256(json.dumps(data).encode()).hexdigest()
before=digest()
def at(t):
 f=1+t*.03;s.frame_set(int(f),subframe=f-int(f));return blade.matrix_world.copy()
cache={}
def sample(t,pos):
 if t not in cache:cache[t]=at(t)
 return cache[t]@Vector(pos)
windows=effect_windows(entry);times=sorted(set(list(range(0,p['duration_ms']+1,config['keys_ms']))+[p['duration_ms']]+p['times']+[v for w in windows for v in w]+entry.get('glint_window',[])))
rows=[]
for t in times:
 start,alpha=trail_phase(entry,t);vertices=strip(sample,history_times(t,start,config['history_ms'],config['samples']),entry['kind']);rows.append((t,vertices,config['opacity']*alpha))
def shader(name,textured=True):
 m=bpy.data.materials.new(name);m.use_nodes=True;n=m.node_tree.nodes;l=m.node_tree.links;n.clear();o=n.new('ShaderNodeOutputMaterial');e=n.new('ShaderNodeEmission');e.inputs[0].default_value=(*config['texture_rgba'][:3],1);e.inputs[1].default_value=1;t=n.new('ShaderNodeBsdfTransparent');mix=n.new('ShaderNodeMixShader');value=n.new('ShaderNodeValue');value.name='Window opacity';mul=n.new('ShaderNodeMath');mul.operation='MULTIPLY';l.new(value.outputs[0],mul.inputs[0])
 if textured:
  tex=n.new('ShaderNodeTexImage');tex.image=bpy.data.images.load(str(out/'steel-feather.png'));tex.image.pack();l.new(tex.outputs['Color'],e.inputs[0]);l.new(tex.outputs['Alpha'],mul.inputs[1])
 else:mul.inputs[1].default_value=.60
 l.new(mul.outputs[0],mix.inputs[0]);l.new(t.outputs[0],mix.inputs[1]);l.new(e.outputs[0],mix.inputs[2]);l.new(mix.outputs[0],o.inputs[0]);return m,value
mesh=bpy.data.meshes.new('Short weapon history');mesh.from_pydata(rows[0][1],[],topology(config['samples']));ob=bpy.data.objects.new('Steel blade path',mesh);s.collection.objects.link(ob);uv=mesh.uv_layers.new(name='History age and feather')
for poly in mesh.polygons:
 for idx in poly.loop_indices:
  vertex=mesh.loops[idx].vertex_index;uv.data[idx].uv=(vertex//2/(config['samples']-1),vertex%2)
material,opacity=shader('Reused steel feather');mesh.materials.append(material)
# Keep the newest edge attached exactly, rather than approximating it with
# interpolation of historical world-space points. Reuse Blender's Hook modifier.
local_tip=[[-.055,0,2.20],[.055,0,2.20]] if entry['kind']=='tip' else [[0,0,1.50],[0,0,2.20]]
bind=at(0);bound=[bind@Vector(v) for v in local_tip]
for v,pos in zip(mesh.vertices[-2:],bound):v.co=pos
ob.shape_key_add(name='Basis')
for t,vertices,alpha in rows:
 key=ob.shape_key_add(name='History '+str(t));key.value=0
 for v,pos in zip(key.data,vertices[:-2]+bound):v.co=pos
 for at_time,value in [(times[0],0),(max(times[0],t-config['keys_ms']),0),(t,1),(min(times[-1],t+config['keys_ms']),0),(times[-1],0)]:
  if at_time==t and value==0:continue
  key.value=value;key.keyframe_insert('value',frame=1+at_time*.03)
 opacity.outputs[0].default_value=alpha;opacity.outputs[0].keyframe_insert('default_value',frame=1+t*.03)
group=ob.vertex_groups.new(name='Current blade edge');group.add([len(mesh.vertices)-2,len(mesh.vertices)-1],1,'REPLACE');hook=ob.modifiers.new('Exact current weapon edge','HOOK');hook.object=blade;hook.vertex_group=group.name;hook.matrix_inverse=bind.inverted()
glint=None
if 'glint_window' in entry:
 # Two small crossing blades of light on the weapon, not a contact simulation.
 data=bpy.data.meshes.new('Small parry glint');vertices=[];faces=[]
 for angle,length,width in [(0,.18,.018),(math.pi/2,.12,.014)]:
  base=len(vertices)
  for x,y in [(-length,0),(0,width),(length,0),(0,-width)]:vertices.append([x*math.cos(angle)-y*math.sin(angle),0,x*math.sin(angle)+y*math.cos(angle)])
  faces.append([base+i for i in range(4)])
 data.from_pydata(vertices,[],faces);glint=bpy.data.objects.new('Parry accent',data);s.collection.objects.link(glint);gm,gop=shader('Brief parry accent',False);data.materials.append(gm);glint.rotation_mode='QUATERNION'
 for t in times:
  glint.matrix_world=at(t);glint.location=glint.matrix_world@Vector((0,-.09,1.6));glint.keyframe_insert('location',frame=1+t*.03);glint.rotation_mode='QUATERNION';glint.keyframe_insert('rotation_quaternion',frame=1+t*.03);glint.keyframe_insert('scale',frame=1+t*.03);gop.outputs[0].default_value=envelope(t,*entry['glint_window'],fade=25)*.60;gop.outputs[0].keyframe_insert('default_value',frame=1+t*.03)
for block in [mesh.shape_keys,material.node_tree]+([glint,gm.node_tree] if glint else []):
 if block.animation_data and block.animation_data.action:
  for f in block.animation_data.action.fcurves:
   for k in f.keyframe_points:k.interpolation='LINEAR'
assert digest()==before,'Original animation was changed'
s.frame_set(1);bpy.ops.wm.save_as_mainfile(filepath=str(out/'native-fit.blend'))
# Reopen to ensure effect assets and animation survive saving.
bpy.ops.wm.open_mainfile(filepath=str(out/'native-fit.blend'));s=bpy.context.scene;rig=bpy.data.objects['Native rig 0'];blade=bpy.data.objects['Hand attachment sword 0'];assert digest()==before
max_error=0
for t,vertices,alpha in rows:
 f=1+t*.03;s.frame_set(int(f),subframe=f-int(f));expected_points=vertices[:-2]+[blade.matrix_world@Vector(v) for v in local_tip];ev=bpy.data.objects['Steel blade path'].evaluated_get(bpy.context.evaluated_depsgraph_get());data=ev.to_mesh();max_error=max(max_error,max((v.co-Vector(expected)).length for v,expected in zip(data.vertices,expected_points)));ev.to_mesh_clear()
if max_error>2e-5:raise ValueError('Saved trail mismatch '+str(max_error))
(out/'trail-proof.json').write_text(json.dumps(dict(saved_scene_verified=True,max_vertex_error=max_error,tolerance=2e-5,original_animation_sha256=before,original_animation_unchanged=True,history_ms=config['history_ms'],samples=config['samples'],shape_keys=len(rows),native_export=False),indent=2))
(out/'frames').mkdir()
for i,t in enumerate(p['times']):
 f=1+t*.03;s.frame_set(int(f),subframe=f-int(f));s.render.filepath=str(out/'frames'/f'{i:03}.png');bpy.ops.render.render(write_still=True)
