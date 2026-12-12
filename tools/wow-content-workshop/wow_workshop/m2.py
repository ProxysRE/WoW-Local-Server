"""Conservative M2 v264 writer for NEW meshes only, via a pinned MIT dependency.

Never round-trip an existing animated character: upstream does not write external
.anim files, and silently treating that operation as supported would lose data.
"""
import importlib
import importlib.util
import math
import os
from pathlib import Path
import subprocess
import sys
import shutil
import tempfile
from PIL import Image
from . import mesh as meshes
from .blp import encode,inspect
from .common import digest,new_directory,save_json

PIN='55276dc5c2195da7fe136638a2a59716622f8c65'


def dependency():
    root=Path(os.environ.get('WOW_WORKSHOP_PYWOWLIB',Path(__file__).resolve().parents[1]/'.deps/pywowlib')).resolve()
    if not (root/'m2_file.py').is_file():raise ValueError('Run bootstrap.py or set WOW_WORKSHOP_PYWOWLIB to the pinned checkout')
    actual=subprocess.check_output(['git','-C',str(root),'rev-parse','HEAD'],text=True).strip()
    dirty=subprocess.check_output(['git','-C',str(root),'status','--porcelain','--untracked-files=no'],text=True)
    if actual!=PIN or dirty:raise ValueError('pywowlib checkout differs from reviewed pin')
    # Alias permits a checkout whose directory name is not literally pywowlib.
    if 'workshop_pywowlib' not in sys.modules:
        spec=importlib.util.spec_from_file_location('workshop_pywowlib',root/'__init__.py',submodule_search_locations=[str(root)])
        module=importlib.util.module_from_spec(spec);sys.modules[spec.name]=module;spec.loader.exec_module(module)
    return importlib.import_module('workshop_pywowlib.m2_file').M2File


def inspect_model(path):
    path=Path(path);raw=path.read_bytes()
    if raw[:8]!=b'MD20\x08\x01\x00\x00':raise ValueError('Expected MD20 version 264')
    m=dependency()(2,str(path))
    skins=[path.with_name(path.stem+str(i).zfill(2)+'.skin') for i in range(m.root.num_skin_profiles)]
    if any(not p.is_file() for p in skins):raise ValueError('Required SKIN companion missing')
    # This prototype handles only internal sequences. Refuse external/alias animations.
    if any(not seq.flags&0x130 or seq.flags&0x40 for seq in m.root.sequences):
        raise ValueError('External/aliased animation not supported by this authoring path')
    m.read_additional_files([str(p) for p in skins],{})
    for skin in m.skins:
        if any(i>=len(m.root.vertices) for i in skin.vertex_indices):raise ValueError('SKIN vertex reference outside model')
        if any(i>=len(skin.vertex_indices) for i in skin.triangle_indices):raise ValueError('SKIN triangle reference outside lookup')
        for sm in skin.submeshes:
            if sm.vertex_start+sm.vertex_count>len(skin.vertex_indices) or sm.index_start+sm.index_count>len(skin.triangle_indices):raise ValueError('Invalid SKIN submesh range')
    for v in m.root.vertices:
        if any(not math.isfinite(x) for x in (*v.pos,*v.normal,*v.tex_coords)):raise ValueError('Non-finite model coordinates')
        if sum(v.bone_weights)!=255 or any(i>=len(m.root.bones) for i,w in zip(v.bone_indices,v.bone_weights) if w):raise ValueError('Invalid bone weights')
    for skin in m.skins:
        for unit in skin.texture_units:
            if unit.skin_section_index>=len(skin.submeshes) or unit.material_index>=len(m.root.materials):raise ValueError('Invalid material binding')
    return m,dict(format='MD20',version=m.root.version,vertices=len(m.root.vertices),triangles=sum(len(s.triangle_indices)//3 for s in m.skins),
                  bones=len(m.root.bones),skin_count=len(m.skins),textures=[t.filename.value for t in m.root.textures],
                  sequences=[dict(id=s.id,duration_ms=s.duration,flags=s.flags) for s in m.root.sequences],
                  particles=len(m.root.particle_emitters),ribbons=len(m.root.ribbon_emitters),game_verified=False)


def _export(mesh,output):
    meshes.validate(mesh)
    deformation=mesh.get('deformation')
    if 'deformation' in mesh:
        from .native_strip import validate_deformation
        validate_deformation(mesh)
    M2File=dependency()
    output=Path(output)
    if output.exists():raise ValueError('Output exists')
    m=M2File(2);m.root.name.value=mesh['name']
    vertices=mesh['vertices'];minimum=tuple(min(v[i] for v in vertices) for i in range(3));maximum=tuple(max(v[i] for v in vertices) for i in range(3))
    bounds_vertices=vertices+[v for frame in deformation['frames'] for v in frame] if deformation else vertices
    if deformation:
        from .native_strip import extrema_points
        bounds_vertices+=extrema_points(deformation)
    minimum=tuple(min(v[i] for v in bounds_vertices) for i in range(3));maximum=tuple(max(v[i] for v in bounds_vertices) for i in range(3))
    radius=math.sqrt(sum(max(abs(minimum[i]),abs(maximum[i]))**2 for i in range(3))) if deformation else max(math.sqrt(sum(x*x for x in v)) for v in bounds_vertices)
    for bounds in (m.root.bounding_box,m.root.collision_box):bounds.min=minimum;bounds.max=maximum
    m.root.bounding_sphere_radius=m.root.collision_sphere_radius=radius
    m.add_dummy_anim_set((0,0,0));m.root.sequences[0].duration=mesh['animation']['duration_ms']
    if deformation:
        from .native_strip import write_bones
        write_bones(m,vertices,deformation)
    weight=m.root.texture_weights[0];weight.interpolation_type=1
    weight.timestamps[0].values=[t for t,v in mesh['animation']['opacity']]
    weight.values[0].values=[round(v*32767) for t,v in mesh['animation']['opacity']]
    # Atlas entries are uniform swatches: shared source for Blender colors and game textures.
    atlas=Image.new('RGBA',(256,16));count=len(mesh['materials'])
    for x in range(256):
        index=min(count-1,x*count//256);color=tuple(round(c*255) for c in mesh['materials'][index]['rgba'])
        for y in range(16):atlas.putpixel((x,y),color)
    if 'texture' in mesh:
        from .effects import texture
        atlas=texture(mesh['texture'])
    texture_path=mesh['game_path'].removesuffix('.m2')+'.blp'
    tex=m.add_texture(texture_path.replace('/','\\'),0,0);lookup=m.add_tex_lookup(tex,tex)
    expected_positions=[];expected_uv=[]
    for index,material in enumerate(mesh['materials']):
        pos=[];normals=[];uv=[];triangles=[];bone_indices=[]
        for face in mesh['faces']:
            if face['material']!=index:continue
            a,b,c=[vertices[i] for i in face['v']]
            u=[b[i]-a[i] for i in range(3)];v=[c[i]-a[i] for i in range(3)]
            cross=[u[1]*v[2]-u[2]*v[1],u[2]*v[0]-u[0]*v[2],u[0]*v[1]-u[1]*v[0]]
            length=math.sqrt(sum(x*x for x in cross));normal=tuple(x/length for x in cross)
            bone_indices.extend([((2*i+2 if 'midpoints' in deformation else i+1),0,0,0) for i in face['v']] if deformation else [(0,0,0,0)]*3)
            start=len(pos);pos.extend([a,b,c]);normals.extend([normal]*3);uv.extend([mesh['uv'][i] for i in face['v']] if 'uv' in mesh else [((index+.5)/count,.5)]*3);triangles.append([start,start+1,start+2])
        if not pos:continue
        expected_positions.extend(pos);expected_uv.extend(uv)
        geo=m.add_geoset(pos,normals,uv,None,triangles,bone_indices,[(255,0,0,0)]*len(pos),(0,0,0),(0,0,0),radius,0)
        additive=material.get('additive',False)
        m.add_material_to_geoset(geo,0x1|0x4 if additive or deformation else 0x4,2 if deformation else 4 if additive else 0,0,0,lookup,0,0,0,0,1,-1,0,0xffff)
    # Native writer runs on a private staging tree: no originals or installed client opened.
    output=new_directory(output);path=output/'assets'/mesh['game_path'];path.parent.mkdir(parents=True)
    m.write(str(path));blp=output/'assets'/texture_path;data=encode(atlas);inspect(data);blp.write_bytes(data)
    atlas.save(output/'atlas.png');save_json(output/'source.mesh.json',mesh)
    parsed,report=inspect_model(path)
    if len(parsed.root.vertices)!=3*len(mesh['faces']):raise ValueError('Lost vertices on export')
    if report['triangles']!=len(mesh['faces']):raise ValueError('Lost triangles on export')
    if any(not math.isclose(a,b,abs_tol=1e-6) for vertex,expected in zip(parsed.root.vertices,expected_positions) for a,b in zip(vertex.pos,expected)):
        raise ValueError('Vertex coordinates changed on export')
    if any(not math.isclose(a,b,abs_tol=1e-6) for vertex,expected in zip(parsed.root.vertices,expected_uv) for a,b in zip(vertex.tex_coords,expected)):
        raise ValueError('UV coordinates changed on export')
    if list(parsed.root.texture_weights[0].timestamps[0])!=[t for t,v in mesh['animation']['opacity']]:raise ValueError('Lost animation times')
    if list(parsed.root.texture_weights[0].values[0])!=[round(v*32767) for t,v in mesh['animation']['opacity']]:raise ValueError('Lost animation opacity')
    if deformation:
        from .native_strip import verify_roundtrip
        report['deformation']=verify_roundtrip(mesh,parsed)
    report.update(pywowlib_commit=PIN,source_kind='original_deforming_mesh' if deformation else 'original_procedural_mesh',not_registered_in_dbc_or_sql=True,
                  files={p.relative_to(output).as_posix():digest(p) for p in sorted(output.rglob('*')) if p.is_file()})
    save_json(output/'report.json',report)
    return report


def export(mesh,output):
    output=Path(output).resolve()
    if output.exists():raise ValueError('Output exists')
    output.parent.mkdir(parents=True,exist_ok=True)
    with tempfile.TemporaryDirectory(prefix='ww-m2-',dir=output.parent) as temp:
        staging=Path(temp)/'result'
        report=_export(mesh,staging)
        shutil.move(str(staging),str(output))
    return report
