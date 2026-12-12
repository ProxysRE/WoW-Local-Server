"""Visual replay of re-read M2 positions/opacity and decoded BLP on the saved actor."""
import bpy,json,sys
from pathlib import Path
source,folder=sys.argv[sys.argv.index('--')+1:];source=Path(source);folder=Path(folder);d=json.loads((folder/'decoded.json').read_text());bpy.ops.wm.open_mainfile(filepath=str(source/'native-fit.blend'));s=bpy.context.scene
for name in ['Steel blade path','Parry accent']:
 if name in bpy.data.objects:bpy.data.objects[name].hide_render=True
mesh=bpy.data.meshes.new('Re-read native strip');mesh.from_pydata(d['deformation']['frames'][0],[],[f['v'] for f in d['faces']]);ob=bpy.data.objects.new('Native M2 strip replay',mesh);s.collection.objects.link(ob);uv=mesh.uv_layers.new(name='Native UV')
for poly in mesh.polygons:
 for i in poly.loop_indices:uv.data[i].uv=d['uv'][mesh.loops[i].vertex_index]
m=bpy.data.materials.new('Decoded BLP alpha blend preview');m.use_nodes=True;n=m.node_tree.nodes;l=m.node_tree.links;n.clear();o=n.new('ShaderNodeOutputMaterial');e=n.new('ShaderNodeEmission');t=n.new('ShaderNodeBsdfTransparent');mix=n.new('ShaderNodeMixShader');tex=n.new('ShaderNodeTexImage');tex.image=bpy.data.images.load(str(folder/'decoded-texture.png'));tex.image.pack();mul=n.new('ShaderNodeMath');mul.operation='MULTIPLY';l.new(tex.outputs['Color'],e.inputs[0]);l.new(tex.outputs['Alpha'],mul.inputs[0]);l.new(mul.outputs[0],mix.inputs[0]);l.new(t.outputs[0],mix.inputs[1]);l.new(e.outputs[0],mix.inputs[2]);l.new(mix.outputs[0],o.inputs[0]);mesh.materials.append(m);ob.shape_key_add(name='Basis');times=d['deformation']['times']
for i,(time,vertices) in enumerate(zip(times,d['deformation']['frames'])):
 key=ob.shape_key_add(name='Native '+str(time))
 for vertex,pos in zip(key.data,vertices):vertex.co=pos
 for at,value in [(times[0],0),(times[max(0,i-1)],0),(time,1),(times[min(len(times)-1,i+1)],0),(times[-1],0)]:
  if at==time and value==0:continue
  key.value=value;key.keyframe_insert('value',frame=1+at*.03)
for time,value in d['animation']['opacity']:mul.inputs[1].default_value=value;mul.inputs[1].keyframe_insert('default_value',frame=1+time*.03)
for block in [mesh.shape_keys,m.node_tree]:
 for curve in block.animation_data.action.fcurves:
  for key in curve.keyframe_points:key.interpolation='LINEAR'
s.frame_set(1);bpy.ops.wm.save_as_mainfile(filepath=str(folder/'native-replay.blend'));(folder/'frames').mkdir()
for i,t in enumerate(d['review_times']):
 f=1+t*.03;s.frame_set(int(f),subframe=f-int(f));s.render.filepath=str(folder/'frames'/f'{i:03}.png');bpy.ops.render.render(write_still=True)
