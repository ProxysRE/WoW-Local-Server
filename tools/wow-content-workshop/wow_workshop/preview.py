"""Blender preview from source mesh OR re-read exported M2 geometry.

This is a geometry/material preview, not a claim of native client shader parity.
"""
import json
from pathlib import Path
import shutil
import subprocess
import tempfile
from PIL import Image
from . import mesh as meshes
from .common import digest,new_directory,save_json,game_path


def decoded_mesh(path):
    from .m2 import inspect_model
    m,report=inspect_model(path)
    vertices=[list(v.pos) for v in m.root.vertices];faces=[];materials=[]
    skin=m.skins[0]
    for unit in skin.texture_units:
        sub=skin.submeshes[unit.skin_section_index]
        native=m.root.materials[unit.material_index]
        texture=m.root.textures[m.root.texture_lookup_table[unit.texture_combo_index]].filename.value
        texture=game_path(texture);local=path.parent/Path(texture).name
        if not local.is_file():raise ValueError('Preview needs the local exported texture companion')
        vertex=m.root.vertices[skin.vertex_indices[sub.vertex_start]]
        with Image.open(local) as image:
            image=image.convert('RGBA');u,v=vertex.tex_coords
            pixel=image.getpixel((min(image.width-1,max(0,int(u*image.width))),min(image.height-1,max(0,int(v*image.height)))))
        material=len(materials);materials.append(dict(name='game-material-'+str(material),rgba=[x/255 for x in pixel],additive=native.blending_mode==4))
        for i in range(sub.index_start,sub.index_start+sub.index_count,3):
            faces.append(dict(v=[skin.vertex_indices[skin.triangle_indices[i+j]] for j in range(3)],material=material))
    # Prototype keeps one uniform opacity curve; rejects arbitrary rigs at authoring boundary.
    duration=m.root.sequences[0].duration;weight=m.root.texture_weights[0]
    return dict(format='wow-workshop.mesh/1',name=m.root.name.value,game_path='Preview/model.m2',vertices=vertices,faces=faces,materials=materials,
                animation=dict(id=0,duration_ms=duration,opacity=[[t,v/32767] for t,v in zip(weight.timestamps[0],weight.values[0])]))


def render(source,output,blender='blender',look='wrath335'):
    source=Path(source).resolve();output=Path(output).resolve()
    if look not in ('wrath335','neutral'):raise ValueError('Unknown preview look')
    if output.exists():raise ValueError('Output exists')
    if not shutil.which(blender):raise ValueError('Blender executable not found')
    mesh=decoded_mesh(source) if source.suffix.lower()=='.m2' else json.loads(source.read_text())
    meshes.validate(mesh);output.parent.mkdir(parents=True,exist_ok=True)
    with tempfile.TemporaryDirectory(prefix='ww-preview-',dir=output.parent) as temp:
        staging=Path(temp)/'result';staging.mkdir();save_json(staging/'preview.mesh.json',mesh)
        runner=Path(__file__).with_name('blender_scene.py')
        result=subprocess.run([blender,'--background','--factory-startup','--threads','2','--python',str(runner),'--',str(staging/'preview.mesh.json'),str(staging),look],
                              stdout=subprocess.PIPE,stderr=subprocess.STDOUT,text=True,timeout=240)
        (staging/'blender.log').write_text(result.stdout)
        if result.returncode or not (staging/'preview.png').is_file():raise ValueError('Blender preview failed: '+result.stdout[-1500:])
        with Image.open(staging/'preview.png') as image:
            if image.size!=(512,512) or image.getbbox() is None:raise ValueError('Invalid Blender image')
        report=dict(source_sha256=digest(source),geometry_source='exported_m2' if source.suffix.lower()=='.m2' else 'mesh_json',
                    renderer='Blender Cycles CPU',preview_look=look,style_verified=False,native_client_shader_parity=False,game_verified=False,
                    files={p.name:digest(p) for p in staging.iterdir() if p.is_file()})
        save_json(staging/'report.json',report);shutil.move(str(staging),str(output))
    return report
