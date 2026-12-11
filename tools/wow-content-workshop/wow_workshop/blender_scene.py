"""Executed inside Blender only. Scene authored from a validated neutral mesh."""
import bpy
from mathutils import Vector
import json,sys,math
from pathlib import Path
source,out,look=sys.argv[sys.argv.index('--')+1:]
profile=json.loads((Path(__file__).resolve().parents[1]/'styles/wrath335.json').read_text())['preview']
wrath=look=='wrath335'
mesh=json.loads(Path(source).read_text());out=Path(out)
bpy.ops.object.select_all(action='SELECT');bpy.ops.object.delete(use_global=False)
scene=bpy.context.scene
scene.render.engine='CYCLES';scene.cycles.device='CPU';scene.cycles.samples=profile['samples'] if wrath else 24;scene.cycles.use_denoising=False
scene.render.resolution_x=scene.render.resolution_y=512;scene.render.resolution_percentage=100
scene.render.image_settings.file_format='PNG';scene.render.film_transparent=True
scene.render.fps=30
scene.frame_end=max(2,round(mesh['animation']['duration_ms']*.03))
scene.view_settings.view_transform='Standard'
scene.world.color=(.15,.15,.15)
data=bpy.data.meshes.new(mesh['name']);data.from_pydata(mesh['vertices'],[],[f['v'] for f in mesh['faces']]);data.update()
obj=bpy.data.objects.new(mesh['name'],data);scene.collection.objects.link(obj)
for spec in mesh['materials']:
    material=bpy.data.materials.new(spec['name']);material.use_nodes=True
    nodes=material.node_tree.nodes;links=material.node_tree.links;nodes.clear()
    output=nodes.new('ShaderNodeOutputMaterial')
    texture=None
    if spec.get('texture_file'):
        texture=nodes.new('ShaderNodeTexImage');texture.image=bpy.data.images.load(spec['texture_file']);texture.image.pack()
        texture.extension='EXTEND'
    if spec.get('additive'):
        emit=nodes.new('ShaderNodeEmission');emit.inputs['Color'].default_value=spec['rgba'];emit.inputs['Strength'].default_value=profile['emission_strength'] if wrath else 1.3
        if texture:links.new(texture.outputs['Color'],emit.inputs['Color'])
        transparent=nodes.new('ShaderNodeBsdfTransparent');mix=nodes.new('ShaderNodeMixShader')
        strength=nodes.new('ShaderNodeValue');factor=nodes.new('ShaderNodeMath');factor.operation='MULTIPLY'
        links.new(strength.outputs[0],factor.inputs[0]);factor.inputs[1].default_value=1
        if texture:links.new(texture.outputs['Alpha'],factor.inputs[1])
        links.new(factor.outputs[0],mix.inputs[0])
        links.new(transparent.outputs[0],mix.inputs[1]);links.new(emit.outputs[0],mix.inputs[2]);links.new(mix.outputs[0],output.inputs['Surface'])
        for t,opacity in mesh['animation']['opacity']:
            strength.outputs[0].default_value=opacity;strength.outputs[0].keyframe_insert('default_value',frame=1+t*.03)
        if material.node_tree.animation_data and material.node_tree.animation_data.action:
            for curve in material.node_tree.animation_data.action.fcurves:
                for key in curve.keyframe_points:key.interpolation='LINEAR'
    else:
        if wrath:
            shader=nodes.new('ShaderNodeBsdfDiffuse');shader.inputs['Color'].default_value=spec['rgba'];shader.inputs['Roughness'].default_value=profile['roughness']
        else:
            shader=nodes.new('ShaderNodeBsdfPrincipled');shader.inputs['Base Color'].default_value=spec['rgba'];shader.inputs['Metallic'].default_value=.65;shader.inputs['Roughness'].default_value=.35
        if texture:links.new(texture.outputs['Color'],shader.inputs['Color' if wrath else 'Base Color'])
        links.new(shader.outputs[0],output.inputs['Surface'])
    data.materials.append(material)
for polygon,face in zip(data.polygons,mesh['faces']):polygon.material_index=face['material']
if 'uv' in mesh:
    layer=data.uv_layers.new(name='NativeUV')
    for loop in data.loops:
        u,v=mesh['uv'][loop.vertex_index];layer.data[loop.index].uv=(u,1-v)
points=[Vector(v) for v in mesh['vertices']]
minimum=Vector([min(v[i] for v in points) for i in range(3)]);maximum=Vector([max(v[i] for v in points) for i in range(3)])
center=(minimum+maximum)/2;extent=max(maximum-minimum)
camera_data=bpy.data.cameras.new('PreviewCamera');camera=bpy.data.objects.new('PreviewCamera',camera_data);scene.collection.objects.link(camera)
flat=maximum.z-minimum.z<.1
camera.location=center+Vector((.4,-1.7,3.8) if flat else (1,-5,1)) * extent
camera.rotation_euler=(center-camera.location).to_track_quat('-Z','Y').to_euler()
camera_data.type='ORTHO';camera_data.ortho_scale=extent*1.25;scene.camera=camera
for name,delta,power,size in [('Key',(-2,-3,4),600,4),('Rim',(2,1,3),900,3)]:
    light_data=bpy.data.lights.new(name,'AREA');light_data.energy=(profile['key_energy'] if name=='Key' else profile['rim_energy']) if wrath else power;light_data.shape='DISK';light_data.size=size
    light=bpy.data.objects.new(name,light_data);scene.collection.objects.link(light);light.location=center+Vector(delta)
    light.rotation_euler=(center-light.location).to_track_quat('-Z','Y').to_euler()
scene.frame_set(4 if flat else 1)
scene.render.filepath=str(out/'preview.png');bpy.ops.wm.save_as_mainfile(filepath=str(out/'scene.blend'));bpy.ops.render.render(write_still=True)

times=json.loads((out/'times.json').read_text())
if times:
    (out/'frames').mkdir()
    for i,t in enumerate(times):
        frame=1+t*.03;scene.frame_set(int(frame),subframe=frame-int(frame))
        scene.render.filepath=str(out/'frames'/f'{i:03}.png');bpy.ops.render.render(write_still=True)
