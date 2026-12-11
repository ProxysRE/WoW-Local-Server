"""UV-aware Blender preview from source or re-read exported M2, not native shader parity."""
import json
from pathlib import Path
import shutil
import subprocess
import tempfile
from PIL import Image,ImageDraw
from . import mesh as meshes
from .common import digest,save_json,game_path
from .timeline import samples,opacity,verify_rendered_curve


def decoded_mesh(path):
    from .m2 import inspect_model
    m,report=inspect_model(path)
    vertices=[list(v.pos) for v in m.root.vertices];faces=[];materials=[];skin=m.skins[0]
    for unit in skin.texture_units:
        sub=skin.submeshes[unit.skin_section_index];native=m.root.materials[unit.material_index]
        texture=game_path(m.root.textures[m.root.texture_lookup_table[unit.texture_combo_index]].filename.value)
        local=path.parent/Path(texture).name
        if not local.is_file():raise ValueError('Preview needs local texture companion')
        material=len(materials)
        materials.append(dict(name='game-material-'+str(material),rgba=[1,1,1,1],additive=native.blending_mode==4,texture_file=str(local.resolve())))
        for i in range(sub.index_start,sub.index_start+sub.index_count,3):
            faces.append(dict(v=[skin.vertex_indices[skin.triangle_indices[i+j]] for j in range(3)],material=material))
    duration=m.root.sequences[0].duration;weight=m.root.texture_weights[0]
    return dict(format='wow-workshop.mesh/1',name=m.root.name.value,game_path='Preview/model.m2',vertices=vertices,
                uv=[list(v.tex_coords) for v in m.root.vertices],faces=faces,materials=materials,
                animation=dict(id=0,duration_ms=duration,opacity=[[t,v/32767] for t,v in zip(weight.timestamps[0],weight.values[0])]))


def render(source,output,blender='blender',look='wrath335',animate=False,fps=20):
    source=Path(source).resolve();output=Path(output).resolve()
    if look not in ('wrath335','neutral'):raise ValueError('Unknown preview look')
    if output.exists():raise ValueError('Output exists')
    if not shutil.which(blender):raise ValueError('Blender executable not found')
    mesh=decoded_mesh(source) if source.suffix.lower()=='.m2' else json.loads(source.read_text())
    meshes.validate(mesh)
    times=samples(mesh['animation']['duration_ms'],fps,[t for t,v in mesh['animation']['opacity']]) if animate else []
    output.parent.mkdir(parents=True,exist_ok=True)
    with tempfile.TemporaryDirectory(prefix='ww-preview-',dir=output.parent) as temp:
        staging=Path(temp)/'result';staging.mkdir()
        for i,material in enumerate(mesh['materials']):
            if 'texture_file' in material:
                with Image.open(material['texture_file']) as image:image.convert('RGBA').save(staging/f'texture-{i}.png')
                material['texture_file']=str(staging/f'texture-{i}.png')
        if 'texture' in mesh:
            from .effects import texture
            texture(mesh['texture']).save(staging/'procedural.png')
            for material in mesh['materials']:material['texture_file']=str(staging/'procedural.png')
        save_json(staging/'preview.mesh.json',mesh);save_json(staging/'times.json',times)
        runner=Path(__file__).with_name('blender_scene.py')
        result=subprocess.run([blender,'--background','--factory-startup','--threads','2','--python',str(runner),'--',str(staging/'preview.mesh.json'),str(staging),look],
                              stdout=subprocess.PIPE,stderr=subprocess.STDOUT,text=True,timeout=240)
        (staging/'blender.log').write_text(result.stdout)
        if result.returncode or not (staging/'preview.png').is_file():raise ValueError('Blender preview failed: '+result.stdout[-1500:])
        with Image.open(staging/'preview.png') as image:
            if image.size!=(512,512) or image.getbbox() is None:raise ValueError('Invalid Blender image')
        timeline=[];curve_verified=None
        if animate:
            frames=[]
            for i,t in enumerate(times):
                with Image.open(staging/'frames'/f'{i:03}.png') as image:frames.append(image.convert('RGBA'))
                timeline.append(dict(time_ms=t,expected_opacity=opacity(mesh['animation']['opacity'],t),alpha_sum=sum(frames[-1].getchannel('A').get_flattened_data())))
            if all(m.get('additive') for m in mesh['materials']):curve_verified=verify_rendered_curve(timeline)
            durations=[b-a for a,b in zip(times,times[1:])]
            frames[0].save(staging/'animation.webp',save_all=True,append_images=frames[1:-1],duration=durations,loop=0,lossless=True)
            with Image.open(staging/'animation.webp') as image:
                elapsed=0
                for i in range(image.n_frames):image.seek(i);image.load();elapsed+=image.info.get('duration',0)
                if elapsed!=mesh['animation']['duration_ms'] and any(f.tobytes()!=frames[0].tobytes() for f in frames[1:-1]):raise ValueError('Encoded preview duration changed')
            peak_index=max(range(len(timeline)),key=lambda i:timeline[i]['expected_opacity'])
            chosen=list(dict.fromkeys([0,peak_index,len(frames)//2,3*len(frames)//4,len(frames)-1]))
            sheet=Image.new('RGB',(256*len(chosen),282),(30,32,36));draw=ImageDraw.Draw(sheet)
            for col,i in enumerate(chosen):
                image=frames[i].resize((256,256),Image.Resampling.LANCZOS);sheet.paste(image,(col*256,26),image)
                draw.text((col*256+8,8),str(times[i])+'ms',fill=(230,230,220))
            sheet.save(staging/'timeline.png');save_json(staging/'timeline.json',timeline)
        report=dict(source_sha256=digest(source),geometry_source='exported_m2' if source.suffix.lower()=='.m2' else 'mesh_json',
                    renderer='Blender Cycles CPU',preview_look=look,uv_textures=True,animated=animate,sample_times_ms=times,encoded_duration_ms=elapsed if animate else None,rendered_opacity_curve_verified=curve_verified,
                    style_verified=False,native_client_shader_parity=False,game_verified=False,
                    files={p.relative_to(staging).as_posix():digest(p) for p in staging.rglob('*') if p.is_file()})
        save_json(staging/'report.json',report);shutil.move(str(staging),str(output))
    return report
