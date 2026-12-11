"""Build reviewable visual concepts without modifying the class or client."""
import html
import json
from pathlib import Path
import shutil
import subprocess
import tempfile
from PIL import Image,ImageDraw
from .class_drafts import catalog,compile_effect,interpolate,arm
from . import m2,mesh
from .preview import decoded_mesh
from .timeline import samples
from .common import digest,save_json


def study_times(study,fps=12):
    times={p['t'] for p in study['motion']['poses']}
    for image in study.get('images',[]):
        times.update(p['t'] for p in image['poses'])
        times.update([image['spawn_ms'],image['spawn_ms']+image['fade_in_ms']])
        if 'end_ms' in image:times.update([image['end_ms']-image['fade_out_ms'],image['end_ms']])
    times.update(marker['t'] for marker in study.get('review_markers',[]))
    if 'projectile' in study:
        launch=study['projectile'];start=launch['release_ms'];end=launch['impact_ms']
        times.update(round(start+(end-start)*fraction/4) for fraction in range(5))
    for contact in study['storyboard_contact_ms']:
        times.update(contact+t for t,a in study['effect']['opacity'] if contact+t<=study['motion']['duration_ms'])
    return samples(study['motion']['duration_ms'],fps,sorted(times))


def render_motion(study,native,output,blender):
    output=Path(output);output.mkdir();native=Path(native)
    fx=decoded_mesh(native);source_texture=Path(fx['materials'][0]['texture_file'])
    with Image.open(source_texture) as image:image.convert('RGBA').save(output/'effect-texture.png')
    times=study_times(study)
    # Reach is checked in local coordinates; the preview rotates the whole pose coherently.
    for track in [study['motion']['poses']]+[i['poses'] for i in study.get('images',[])]:
        for t in times:
            pose=interpolate(track,t);origin=pose['grip'];direction=pose['direction'];n=sum(x*x for x in direction)**.5;direction=[x/n for x in direction]
            for side,offset in [(1,.06),(-1,-.16)]:arm([side*.25,0,1.43],[x+offset*y for x,y in zip(origin,direction)],side)
    payload=dict(study=study,effect=fx,effect_texture=str((output/'effect-texture.png').resolve()),sword=mesh.blade(),times=times)
    save_json(output/'study-data.json',payload)
    script=Path(__file__).with_name('blender_class_study.py')
    result=subprocess.run([blender,'--background','--factory-startup','--threads','2','--python',str(script),'--',str((output/'study-data.json').resolve()),str(output.resolve())],stdout=subprocess.PIPE,stderr=subprocess.STDOUT,text=True,timeout=240)
    (output/'blender.log').write_text(result.stdout)
    if result.returncode or not (output/'frames/000.png').exists():raise ValueError('Storyboard render failed: '+result.stdout[-1800:])
    frames=[]
    for i in range(len(times)):
        with Image.open(output/'frames'/f'{i:03}.png') as image:frames.append(image.convert('RGB'))
    durations=[b-a for a,b in zip(times,times[1:])]
    frames[0].save(output/'motion.webp',save_all=True,append_images=frames[1:-1],duration=durations,loop=0,lossless=True)
    with Image.open(output/'motion.webp') as image:
        elapsed=0
        for i in range(image.n_frames):image.seek(i);image.load();elapsed+=image.info.get('duration',0)
        if elapsed!=study['motion']['duration_ms']:raise ValueError('Motion preview duration changed')
    wanted=[0,study['motion']['poses'][1]['t'],*[min(study['motion']['duration_ms'],t+25) for t in study['storyboard_contact_ms']],study['motion']['duration_ms']]
    wanted.extend(marker['t'] for marker in study.get('review_markers',[]))
    wanted.extend(p['t'] for image in study.get('images',[]) for p in image['poses'][1:-1])
    if 'leap' in study:
        launch=study['leap'];wanted.extend([round((launch['takeoff_ms']+launch['landing_ms'])/2),launch['landing_ms']])
    if 'projectile' in study:
        launch=study['projectile'];wanted.insert(2,round((launch['release_ms']+launch['impact_ms'])/2))
    chosen=list(dict.fromkeys(min(range(len(times)),key=lambda i:abs(times[i]-t)) for t in wanted))
    chosen.sort()
    sheet=Image.new('RGB',(256*len(chosen),282),(25,29,33));draw=ImageDraw.Draw(sheet)
    for col,i in enumerate(chosen):
        sheet.paste(frames[i].resize((256,256)),(col*256,26));draw.text((col*256+8,8),study['code']+' '+str(times[i])+'ms',fill=(230,230,220))
    sheet.save(output/'poses.png')
    report=dict(code=study['code'],sample_times_ms=times,encoded_duration_ms=elapsed,source_kind='procedural_articulated_proxy',
                two_hand_targets_reachable=True,character_animation_exported=False,game_verified=False,storyboard_contacts_ms=study['storyboard_contact_ms'],
                server_relative_events_ms=study['server_event_ms'],storyboard_preroll_ms=study['storyboard_preroll_ms'],
                review_markers=study.get('review_markers',[]),image_groups=[i['group'] for i in study.get('images',[])],
                note='Pre-roll is a review aid; server damage timing must not be delayed to match it',native_effect_sha256=digest(native))
    save_json(output/'report.json',report)
    return report


def build(output,blender='blender',render=True,codes=None):
    output=Path(output).resolve()
    if output.exists():raise ValueError('Output exists')
    data=catalog();entries=[x for x in data['studies'] if codes is None or x['code'] in codes]
    if not entries or (codes is not None and set(codes)!={x['code'] for x in entries}):raise ValueError('Unknown or empty study selection')
    if render and not shutil.which(blender):raise ValueError('Blender not found')
    output.parent.mkdir(parents=True,exist_ok=True)
    with tempfile.TemporaryDirectory(prefix='bm-studies-',dir=output.parent) as temp:
        staging=Path(temp)/'result';staging.mkdir();reports={};cards=[]
        for entry in entries:
            folder=staging/entry['code'];folder.mkdir();model=compile_effect(entry)
            reports[entry['code']]=dict(native=m2.export(model,folder/'native'))
            native=folder/'native/assets'/model['game_path']
            if render:
                reports[entry['code']]['motion']=render_motion(entry,native,folder/'motion',blender)
                print('Rendered '+entry['code'],flush=True)
            save_json(folder/'design.json',entry)
            preview='<img src="'+entry['code']+'/motion/motion.webp" alt="'+entry['code']+' proxy animation">' if render else ''
            poses='<a href="'+entry['code']+'/motion/poses.png">Фазы движения</a>' if render else ''
            markers=' '.join(str(m['t'])+' мс: '+m['label_ru']+'.' for m in entry.get('review_markers',[]))
            cards.append('<article><h2>'+html.escape(entry['code']+' — '+entry['name_ru'])+'</h2>'+preview+'<p>'+html.escape(entry['direction_ru'])+'</p><p>'+html.escape(entry.get('review_note_ru','')+' '+markers)+'</p>'+poses+'<p>Черновик; игровые движения не экспортированы.</p></article>')
        (staging/'index.html').write_text('<!doctype html><meta charset="utf-8"><title>Мастер клинка — визуальные наброски</title><style>body{background:#171c21;color:#ddd;font:16px sans-serif;max-width:1100px;margin:2em auto}main{display:grid;grid-template-columns:repeat(2,1fr);gap:20px}article{padding:16px;background:#232c34}img{width:100%;max-width:384px}a{color:#c7dce8}h1{color:#d8b576}</style><h1>Мастер клинка — наброски '+html.escape(data['version'])+'</h1><p>Условный манекен и собственные эффекты. Это постановка движений для обсуждения, а не видео из WoW. Механики и серверные тайминги не менялись.</p><main>'+''.join(cards)+'</main>',encoding='utf-8')
        save_json(staging/'reports.json',dict(format='blademaster.visual-studies/1',game_verified=False,gameplay_modified=False,studies=reports))
        shutil.move(str(staging),str(output))
    return reports
