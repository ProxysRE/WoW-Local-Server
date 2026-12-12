"""Retarget the original A01 study on the reviewed native skeleton. Blender only."""
import argparse,copy,json,subprocess,sys
from pathlib import Path
import numpy as np
from PIL import Image,ImageDraw
from wow_workshop.native_retarget import authored_targets,retarget,point,skin,torso_pose
p=argparse.ArgumentParser();p.add_argument('--native-fit',type=Path,required=True);p.add_argument('--output',type=Path,required=True);p.add_argument('--blender',default='blender');p.add_argument('--torso',action='store_true');a=p.parse_args()
source=json.loads((a.native_fit/'input.json').read_text());base=np.array(source['frames'][-1]['actors'][0]['matrices'])
if source['model']!='character/human/female/humanfemale.m2' or len(source['pivots'])!=122:raise ValueError('Unreviewed native skeleton')
study=json.loads((Path(__file__).parent/'drafts/blademaster-v01/manifest.json').read_text())['studies'][0]
if a.output.exists():raise ValueError('Output exists')
a.output.mkdir(parents=True);times=sorted(set(list(range(0,721,30))+[120,210,270,310,330,350,390,530,550,610,670,720]));frames=[];ribbons=[];max_error=0

def sample(t):
 grip,axis,weight=authored_targets(study,base,source['attachment'],t);start=torso_pose(study,base,source['parents'],source['pivots'],t)[0] if a.torso else base;m,errors=retarget(start,source['parents'],source['pivots'],source['attachment'],grip,axis,elbow_poles=[[-.35,-.65,-.45],[-.35,.65,-.45]] if a.torso else None)
 return grip,axis,m,errors

for t in range(0,721,5):
 _,_,_,errors=sample(t);max_error=max(max_error,*errors.values())
for t in times:
 grip,axis,m,errors=sample(t);state=dict(ghost=False,alpha=1,matrices=m.tolist(),expected=skin(source['vertices'],source['bone_indices'],source['weights'],m).tolist(),offset=[0,0,0],left_grip=point(m[110],np.array(source['pivots'][110])).tolist())
 frames.append(dict(t=t,actors=[state]));vertices=[]
 for age in np.linspace(60,0,12):
  g,d,_,_=sample(max(0,t-age));vertices.extend([(g+d*1.10).tolist(),(g+d*1.34).tolist()])
 opacity=.22*max(0,min(1,(t-270)/40,(390-t)/60));ribbons.append(dict(t=t,vertices=vertices,opacity=opacity))
payload=copy.deepcopy(source);payload.update(mode='authored_A01',duration_ms=720,times=times,frames=frames,ribbons=ribbons,authored=True)
if a.torso:
 keys=[]
 for t in range(0,721,5):
  _,_,m,_=sample(t);state=dict(ghost=False,alpha=1,matrices=m.tolist(),offset=[0,0,0],left_grip=point(m[110],np.array(source['pivots'][110])).tolist())
  if t in times:state['expected']=next(f['actors'][0]['expected'] for f in frames if f['t']==t)
  keys.append(dict(t=t,actors=[state]))
 payload.update(keyframes=keys,torso_authored=True)
(a.output/'input.json').write_text(json.dumps(payload));script=Path(__file__).parent/'wow_workshop/blender_native_fit.py'
r=subprocess.run([a.blender,'--background','--factory-startup','--python-exit-code','1','--threads','2','--python',str(script),'--',str((a.output/'input.json').resolve()),str(a.output.resolve())],stdout=subprocess.PIPE,stderr=subprocess.STDOUT,text=True);(a.output/'blender.log').write_text(r.stdout)
if r.returncode or not (a.output/'frames'/f'{len(times)-1:03}.png').exists():raise ValueError(r.stdout[-2000:])
verify=Path(__file__).with_name('verify_native_fit_blend.py');r=subprocess.run([a.blender,'--background','--factory-startup','--python-exit-code','1','--threads','2','--python',str(verify),'--',str(a.output.resolve())],stdout=subprocess.PIPE,stderr=subprocess.STDOUT,text=True);(a.output/'verify.log').write_text(r.stdout)
if r.returncode or not (a.output/'saved-animation-proof.json').exists():raise ValueError(r.stdout[-2000:])
images=[Image.open(a.output/'frames'/f'{i:03}.png').convert('RGB') for i in range(len(times))];images[0].save(a.output/'motion.webp',save_all=True,append_images=images[1:-1],duration=[y-x for x,y in zip(times,times[1:])],loop=0,lossless=True)
with Image.open(a.output/'motion.webp') as im:
 total=0
 for i in range(im.n_frames):im.seek(i);im.load();total+=im.info.get('duration',0)
 if total!=720:raise ValueError('Wrong encoded duration')
chosen=[min(range(len(times)),key=lambda i:abs(times[i]-t)) for t in [0,120,210,330,550,670]];sheet=Image.new('RGB',(256*len(chosen),280),(25,29,33));dr=ImageDraw.Draw(sheet)
for j,i in enumerate(chosen):sheet.paste(images[i].resize((256,256)),(j*256,24));dr.text((j*256+8,6),str(times[i])+' ms',fill='white')
sheet.save(a.output/'phases.png')
report=dict(format='workshop.authored-native-cut/1',code='A01',authored_motion=True,donor_motion_reused_for_arms=False,ready_pose_source=27,review_duration_ms=720,authored_segment_ms=[120,550],storyboard_contact_ms=330,server_event_ms=0,gameplay_modified=False,character_animation_exported=False,ribbon_exported_to_m2=False,grip_separation=.13,dense_reach_samples=145,max_grip_error=max_error,saved_blender=json.loads((a.output/'saved-animation-proof.json').read_text()))
report.update(torso_authored=a.torso,bone_keyframes=len(payload.get('keyframes',frames)))
if a.torso:report['between_frames']=json.loads((a.output/'between-frame-proof.json').read_text())
(a.output/'report.json').write_text(json.dumps(report,indent=2))
(a.output/'index.html').write_text('<meta charset="utf-8"><style>body{background:#20272b;color:#ddd;font:18px sans-serif;max-width:950px;margin:2em auto}img{max-width:100%}a{color:lightblue}</style><h1>Мастер клинка — авторский разрез на игровом скелете</h1><p>Первый перенос A01 с манекена на женскую модель человека. Руки рассчитаны заново для родных пропорций. Поза корпуса и ног — Ready2H, не готовая анимация удара.</p><img src="motion.webp"><p><a href="phases.png">Фазы</a></p><p>120 мс вход, 430 мс авторское движение, 120 мс возврат. Контакт в 330 мс — отметка постановки, не задержка игрового урона. След строится по пути клинка.</p><p>Без текстур. Пальцы и пересечения тела требуют визуальной доводки. Экспорт ANIM и нового M2-следа не выполнен, устанавливать в игру не нужно.</p>',encoding='utf-8')
# The frame scrubber reviews exact sampled poses without changing encoded timing.
if a.torso:
 page=a.output/'index.html';page.write_text(page.read_text().replace('Поза корпуса и ног — Ready2H, не готовая анимация удара.','Добавлены разворот и наклон верхней части корпуса. Таз и ноги сохраняют опору Ready2H.').replace('Первый перенос A01 с манекена на женскую модель человека.','A01: корпус, плечи и плотные ключи двуручного хвата на женской модели человека.'),encoding='utf-8')
page=a.output/'index.html';page.write_text(page.read_text()+'<h2>Покадровый просмотр</h2><input id=frame type=range min=0 max='+str(len(times)-1)+' value=0><span id=stamp>0 мс</span><br><img id=still src=frames/000.png><script>const times='+json.dumps(times)+';frame.oninput=()=>{let i=Number(frame.value);stamp.textContent=times[i]+" мс";still.src="frames/"+String(i).padStart(3,"0")+".png"}</script>',encoding='utf-8')
print('Authored native cut complete',len(times),'frames',max_error)
