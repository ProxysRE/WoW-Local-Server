"""Batch native donor/adapted studies using the existing M2 reader and Blender rig."""
import argparse,copy,functools,hashlib,html,json,math,shutil,subprocess,sys
from pathlib import Path
import numpy as np
from PIL import Image,ImageDraw
from wow_workshop.native_retarget import point,unit,retarget,skin
from wow_workshop.native_reuse import blend_pose,timeline,check_animation_names,phase_indices,review_offset,image_alpha
from wow_workshop.motion_polish import lower_sweep,turn_pose
p=argparse.ArgumentParser();p.add_argument('--native-fit',type=Path,required=True);p.add_argument('--map-tools',type=Path,required=True);p.add_argument('--assets',type=Path,required=True);p.add_argument('--output',type=Path,required=True);p.add_argument('--blender',default='blender');p.add_argument('--manifest',type=Path);p.add_argument('--no-render',action='store_true');p.add_argument('--resume',action='store_true',help='Reuse completed renders in this output; regenerate deterministic inputs');a=p.parse_args()
root=Path(__file__).parent;pin='a284dcededbabbc4589cd064b9351bb176adca4c'
if subprocess.check_output(['git','-C',str(a.map_tools),'rev-parse','HEAD'],text=True).strip()!=pin:raise ValueError('Map tools pin differs')
sys.path.insert(0,str(a.map_tools.resolve()))
from wowmap.models import RawAssets
from wowmap.poses import Skeleton,pose_options
source=json.loads((a.native_fit/'input.json').read_text());base=np.array(source['frames'][-1]['actors'][0]['matrices']);parents=source['parents'];pivots=source['pivots'];attachment=source['attachment'];gear={'main_hand':{'inventory_type':17,'subclass':8}}
if source['model']!='character/human/female/humanfemale.m2' or len(parents)!=122:raise ValueError('Unreviewed source model')
manifest=json.loads((a.manifest or root/'drafts/blademaster-native-reuse.json').read_text())
labels={int(line.split(';')[0]):line.split(';')[1] for line in (root/'.deps/pywowlib/enums/animation_data.csv').read_text().splitlines() if line.split(';')[0].isdigit()}
check_animation_names(manifest,labels)
if a.output.exists() and not a.resume:raise ValueError('Output exists; use --resume for this batch')
a.output.mkdir(parents=True,exist_ok=a.resume);tasks=[];reports={}
renderer_signature=hashlib.sha256(b''.join((root/name).read_bytes() for name in ['wow_workshop/blender_native_fit.py','wow_workshop/animation_keys.py','verify_native_fit_blend.py','wow_workshop/native_reuse.py','wow_workshop/motion_polish.py'])).hexdigest()
with RawAssets(a.assets) as raw:
 @functools.lru_cache(maxsize=2048)
 def native(aid,variation,fraction):
  sample=Skeleton(raw,source['model'],pose_options({'animation_id':aid,'variation':variation,'fraction':fraction,'close_hands':True}),gear)
  return np.array([sample.matrix(i) for i in range(len(parents))])
 def sample_native(entry,t):
  one,fraction,two,other,cross,weight=timeline(entry,t);fraction=one.get('source_fraction_start',0)+fraction*(one.get('source_fraction_end',1)-one.get('source_fraction_start',0));m=native(one['animation_id'],one['variation'],round(fraction,8))
  if two:m=blend_pose(m,native(two['animation_id'],two['variation'],round(two.get('source_fraction_start',0)+other*(two.get('source_fraction_end',1)-two.get('source_fraction_start',0)),8)),cross,parents,pivots)
  return blend_pose(base,m,weight,parents,pivots),weight
 for entry in manifest['entries']:
  duration=entry['duration_ms'];two_hands=entry.get('grip','two_hand')=='two_hand';step=entry.get('key_step_ms',1.25 if entry['code']=='T3_07' else 2.5);keys=[i*step for i in range(round(duration/step)+1)];times=sorted(set(list(range(0,duration+1,50))+[duration]+[int(s[k]) for s in entry['segments'] for k in ['start','end']]))
  originals={t:sample_native(entry,t) for t in keys};selected=None
  def polish(m,t):
   if entry.get("leg_sweep"):m=lower_sweep(m,parents,pivots,entry["leg_sweep"])
   if entry.get("body_turn"):m=turn_pose(m,parents,pivots,entry["body_turn"],t)
   return m
  def adapted(t,factor):
   m,w=originals[t]
   if not two_hands:return polish(m.copy(),t)
   axis=unit(m[109,:3,0]);grip=point(m[109],attachment['position']);center=(point(m[20],pivots[20])+point(m[19],pivots[19]))/2;grip=center+(grip-center)*(1-w*(1-factor))+np.array([0,0,.08*w])
   left=m[109,:3,:3]@np.linalg.solve(base[109,:3,:3],base[39,:3,:3]);rotations=[m[41,:3,:3],left]
   try:return polish(retarget(m,parents,pivots,attachment,grip,axis,elbow_poles=[[-.35,-.65,-.45],[-.35,.65,-.45]],hand_rotations=rotations)[0],t)
   except ValueError as error:raise ValueError('t='+str(t)+' '+str(error)) from error
  for factor in [1,.95,.9,.85,.8,.75,.7]:
   try:
    rows={t:adapted(t,factor) for t in keys};selected=(factor,rows);break
   except ValueError as error:print(entry['code']+' reach factor '+str(factor)+': '+str(error),flush=True);continue
  if selected is None:raise ValueError(entry['code']+' needs more than allowed reach adaptation')
  factor,rows=selected;reports[entry['code']]=dict(entry=entry,reach_factor=factor,two_hand_corrected=two_hands,gameplay_modified=False,character_animation_exported=False,source_animation_durations={str(s['animation_id']):next(x['duration_ms'] for x in Skeleton(raw,source['model'],pose_options({'animation_id':s['animation_id'],'fraction':0}),gear).rows if x['animation_id']==s['animation_id'] and x['variation']==s['variation']) for s in entry['segments']},variants={})
  for variant in ['donor','adapted']:
   folder=a.output/entry['code']/variant;folder.mkdir(parents=True,exist_ok=a.resume);frames=[];dense=[]
   matrices={t:(originals[t][0] if variant=='donor' else rows[t]) for t in keys}
   for t in keys:
    m=matrices[t];offset=review_offset(entry,t,variant)
    state=dict(ghost=False,alpha=1,matrices=m.tolist(),offset=offset)
    if variant=='adapted' and two_hands:state['left_grip']=point(m[110],np.array(pivots[110])).tolist()
    if t in times:state['expected']=skin(source['vertices'],source['bone_indices'],source['weights'],m).tolist()
    states=[state]
    if entry.get('images') and variant=='adapted':
     for ghost_offset in entry['images']['offsets']:
      ghost=copy.deepcopy(state);ghost.update(ghost=True,alpha=image_alpha(entry['images'],t),offset=ghost_offset);states.append(ghost)
    if t in times:frames.append(dict(t=t,actors=copy.deepcopy(states)))
    dense.append(dict(t=t,actors=states))
   payload=copy.deepcopy(source);payload.update(mode='native_reuse',authored=True,duration_ms=duration,times=times,frames=frames,keyframes=dense,render_size=384,render_samples=8,render_ortho_scale=entry.get('camera_scale',4.5),camera_offset=entry.get('camera_offset',[0,0,0]),bulk_keys=True,framing_validation=True,renderer_signature=renderer_signature,dense_grip_validation=variant=='adapted' and two_hands,key_step_ms=step,validation_step_ms=step/2)
   if entry.get('projectile') and variant=='adapted':payload['projectile']=entry['projectile']
   if entry.get('images') and variant=='adapted':payload['image_preview']=entry['images']
   if variant=='adapted':
    for name in ['leg_sweep','body_turn']:
     if entry.get(name):payload[name+'_validation']=entry[name]
   if entry.get('leg_sweep') and variant=='adapted':
    chain=entry['leg_sweep']['chain'][:3];payload['limb_reference_lengths']=[dict(t=t,lengths=[float(np.linalg.norm(point(originals[t][0][x],pivots[x])-point(originals[t][0][y],pivots[y]))) for x,y in zip(chain,chain[1:])]) for t in keys]
   encoded=json.dumps(payload);same_input=(folder/'input.json').exists() and json.loads((folder/'input.json').read_text())==payload
   (folder/'input.json').write_text(encoded);tasks.append((entry,variant,folder,payload,same_input))
  print('Prepared '+entry['code']+' from native sources, reach factor '+str(factor),flush=True)
(a.output/'native-selection.json').write_text(json.dumps(reports,ensure_ascii=False,indent=2))
if a.no_render:raise SystemExit(0)
for entry,variant,folder,payload,same_input in tasks:
 proofs_complete=all((folder/(name+'-proof.json')).exists() for name,flag in [('framing','framing_validation'),('images','image_preview'),('sweep','leg_sweep_validation'),('turn','body_turn_validation'),('projectile','projectile')] if payload.get(flag))
 if a.resume and proofs_complete and same_input and (folder/'motion.webp').exists() and (folder/'saved-animation-proof.json').exists() and (variant=='donor' or not payload['dense_grip_validation'] or (folder/'between-frame-proof.json').exists()):
  proof=json.loads((folder/'saved-animation-proof.json').read_text())
  if variant=='adapted' and payload['dense_grip_validation']:proof['between_frames']=json.loads((folder/'between-frame-proof.json').read_text())
  reports[entry['code']]['variants'][variant]=proof
  print('Reused completed '+entry['code']+' '+variant,flush=True);continue
 (folder/'motion.webp').unlink(missing_ok=True)
 if (folder/'frames').exists():shutil.rmtree(folder/'frames')
 for stale in ['saved-animation-proof.json','between-frame-proof.json']:(folder/stale).unlink(missing_ok=True)
 result=subprocess.run([a.blender,'--background','--factory-startup','--python-exit-code','1','--threads','2','--python',str(root/'wow_workshop/blender_native_fit.py'),'--',str((folder/'input.json').resolve()),str(folder.resolve())],stdout=subprocess.PIPE,stderr=subprocess.STDOUT,text=True);(folder/'blender.log').write_text(result.stdout)
 if result.returncode:raise ValueError(result.stdout[-1600:])
 result=subprocess.run([a.blender,'--background','--factory-startup','--python-exit-code','1','--threads','2','--python',str(root/'verify_native_fit_blend.py'),'--',str(folder.resolve())],stdout=subprocess.PIPE,stderr=subprocess.STDOUT,text=True);(folder/'verify.log').write_text(result.stdout)
 if result.returncode:raise ValueError(result.stdout[-1600:])
 times=payload['times'];images=[Image.open(folder/'frames'/f'{i:03}.png').convert('RGB') for i in range(len(times))];images[0].save(folder/'motion.webp',save_all=True,append_images=images[1:-1],duration=[y-x for x,y in zip(times,times[1:])],loop=0,lossless=True)
 with Image.open(folder/'motion.webp') as image:
  duration=0
  for i in range(image.n_frames):image.seek(i);image.load();duration+=image.info.get('duration',0)
  if duration!=payload['duration_ms']:raise ValueError('Movie duration mismatch')
 indices=phase_indices(times,entry);sheet=Image.new('RGB',(256*len(indices),280),(25,29,33));draw=ImageDraw.Draw(sheet)
 for j,i in enumerate(indices):sheet.paste(images[i].resize((256,256)),(j*256,24));draw.text((j*256+8,6),str(times[i])+' ms',fill='white')
 sheet.save(folder/'phases.png');proof=json.loads((folder/'saved-animation-proof.json').read_text())
 if variant=='adapted' and payload['dense_grip_validation']:proof['between_frames']=json.loads((folder/'between-frame-proof.json').read_text())
 reports[entry['code']]['variants'][variant]=proof
 print('Rendered '+entry['code']+' '+variant,flush=True)
for code,entry_report in reports.items():
 for variant,proof in entry_report['variants'].items():
  for name in ['framing','projectile','images','sweep','turn']:
   extra=a.output/code/variant/(name+'-proof.json')
   if extra.exists():proof[name]=json.loads(extra.read_text())
(a.output/'report.json').write_text(json.dumps(reports,ensure_ascii=False,indent=2))
style='body{background:#20272b;color:#ddd;font:17px sans-serif;max-width:1100px;margin:2em auto;padding:10px}img{max-width:100%}.pair{display:flex;flex-wrap:wrap;gap:14px}.pair section{flex:1;min-width:300px}a{color:lightblue}'
parts=['<meta charset="utf-8"><style>'+style+'</style><h1>Мастер клинка — пакет адаптации родных движений</h1><p>Приёмы представлены парами. Слева донор с подобранной скоростью и переходами, справа постановка движения, хвата или проявления копий. Состав и ограничения указаны у каждого приёма. Это Blender-пробы, не запись игры и не новые серверные задержки.</p>']
for entry in manifest['entries']:
 c=entry['code'];parts.append('<h2>'+html.escape(c+' — '+entry['name_ru'])+'</h2><p>'+html.escape(entry['source_ru'])+'</p><div class="pair">'+''.join('<section><h3>'+title+'</h3><img src="'+c+'/'+v+'/motion.webp"><p><a href="'+c+'/'+v+'/phases.png">Фазы</a></p></section>' for v,title in [('donor','Донор'),('adapted','Адаптация')])+'</div><p>Охват движения: '+str(entry['duration_ms'])+' мс. Неподвижная опора стоп не заявлена; правки исходного движения указаны выше. Коэффициент выноса рукояти: '+str(reports[c]['reach_factor'])+'.</p>')
for entry in manifest['entries']:
 c=entry['code'];times=json.loads((a.output/c/'adapted/input.json').read_text())['times']
 parts.append('<h3>Покадровое сравнение — '+html.escape(c)+'</h3><div class="compare" data-code="'+c+'" data-times="'+html.escape(json.dumps(times),quote=True)+'"><label>Общий отсчёт: <output>0 мс</output> <input type="range" min="0" max="'+str(len(times)-1)+'" value="0"></label><div class="pair"><section><p>Донор</p><img src="'+c+'/donor/frames/000.png"></section><section><p>Адаптация</p><img src="'+c+'/adapted/frames/000.png"></section></div></div>')
parts.append('''<script>document.querySelectorAll('.compare').forEach(box=>{const times=JSON.parse(box.dataset.times),slider=box.querySelector('input'),pictures=box.querySelectorAll('img');slider.addEventListener('input',()=>{const i=Number(slider.value),frame=String(i).padStart(3,'0');box.querySelector('output').textContent=times[i]+' мс';pictures.forEach((img,j)=>img.src=box.dataset.code+'/'+(j?'adapted':'donor')+'/frames/'+frame+'.png');});});</script>''')
parts.append('<p>Локальные Blender-сцены редактируются. Экспорт ANIM и привязка к клиенту не выполнены. Качество пальцев, коллизии и соответствие формы удара способности требуют оценки.</p>');(a.output/'index.html').write_text(''.join(parts),encoding='utf-8')
