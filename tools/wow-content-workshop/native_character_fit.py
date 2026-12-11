"""Read-only private M2 -> editable Blender donor-animation fit. No ANIM export."""
import argparse,json,struct,subprocess,sys,hashlib
from pathlib import Path
p=argparse.ArgumentParser();p.add_argument('--map-tools',type=Path,required=True);p.add_argument('--assets',type=Path,required=True);p.add_argument('--model',default='character/human/female/humanfemale.m2');p.add_argument('--output',type=Path,required=True);p.add_argument('--blender',default='blender');a=p.parse_args()
pin='a284dcededbabbc4589cd064b9351bb176adca4c'
if a.model!='character/human/female/humanfemale.m2':raise ValueError('This first fit supports only the reviewed human female model')
if subprocess.check_output(['git','-C',str(a.map_tools),'rev-parse','HEAD'],text=True).strip()!=pin:raise ValueError('Unreviewed map-tools revision')
sys.path.insert(0,str(a.map_tools.resolve()));sys.path.insert(0,str(Path(__file__).parent))
import numpy as np
from wowmap.models import RawAssets,array_at,model_info,material_draws
from wowmap.poses import Skeleton,pose_options
from wow_workshop.mesh import blade
if a.output.exists():raise ValueError('Output exists')
a.output.mkdir(parents=True)
with RawAssets(a.assets) as raw:
 d=raw.read(a.model);info=model_info(d,a.model);selected={0,1,401,501,702,1301};draws=material_draws(raw,d,info,selected);tri=np.concatenate([x['triangles'] for x in draws]).astype(int)
 n,o=array_at(d,60,48);dtype=np.dtype(dict(names=['position','weights','bones','normal','uv','uv2'],formats=[('<f4',3),('u1',4),('u1',4),('<f4',3),('<f4',2),('<f4',2)],offsets=[0,12,16,20,32,40],itemsize=48));v=np.frombuffer(d,dtype=dtype,count=n,offset=o)
 gear={'main_hand':{'inventory_type':17,'subclass':8}}
 sk=Skeleton(raw,a.model,pose_options({'animation_id':27,'time_ms':0,'close_hands':True}),gear)
 pivots=[list(struct.unpack_from('<3f',d,k+76)) for k in sk.bones]
 count,start=array_at(d,240,40);attachment=None
 for i in range(count):
  aid,bone=struct.unpack_from('<Ih',d,start+40*i)
  if aid==1:attachment=dict(bone=bone,position=list(struct.unpack_from('<3f',d,start+40*i+8)))
 if attachment is None:raise ValueError('Missing main-hand attachment')
 used=set();reports={}
 for mode,duration in [('attack',650),('echo',850)]:
  times=sorted(set(list(range(0,duration+1,50))+[80,100,430,530,760,duration]));times=[t for t in times if t<=duration];frames=[]
  for t in times:
   actors=[]
   for ghost in ([False] if mode=='attack' else [False,True]):
    use_attack=(mode=='attack' and t<=430) or (ghost and 100<=t<=530)
    elapsed=t if mode=='attack' else t-100
    aid=18 if use_attack else 27;fraction=min(1,max(0,elapsed/430)) if use_attack else .2
    sample=Skeleton(raw,a.model,pose_options({'animation_id':aid,'fraction':fraction,'close_hands':True}),gear)
    matrices=[sample.matrix(i).tolist() for i in range(len(sk.bones))];expected=sample.skin(v)['position'];used.update(sample.dependencies)
    alpha=max(0,min(1,(t-80)/30,(760-t)/60)) if ghost else 1
    actors.append(dict(ghost=ghost,alpha=alpha,matrices=matrices,expected=expected.tolist(),offset=[0,.85,0] if ghost else [0,0,0]))
   frames.append(dict(t=t,actors=actors))
  payload=dict(model=a.model,mode=mode,duration_ms=duration,times=times,vertices=v['position'].tolist(),triangles=tri.tolist(),weights=v['weights'].tolist(),bone_indices=v['bones'].tolist(),parents=sk.parents,pivots=pivots,attachment=attachment,sword=blade(),frames=frames)
  folder=a.output/mode;folder.mkdir();(folder/'input.json').write_text(json.dumps(payload))
  result=subprocess.run([a.blender,'--background','--factory-startup','--threads','2','--python',str(Path(__file__).with_name('wow_workshop')/'blender_native_fit.py'),'--',str((folder/'input.json').resolve()),str(folder.resolve())],stdout=subprocess.PIPE,stderr=subprocess.STDOUT,text=True)
  (folder/'blender.log').write_text(result.stdout)
  if result.returncode or not (folder/'frames/000.png').exists():raise ValueError(result.stdout[-2000:])
  from PIL import Image,ImageDraw
  images=[Image.open(folder/'frames'/f'{i:03}.png').convert('RGB') for i in range(len(times))];images[0].save(folder/'motion.webp',save_all=True,append_images=images[1:-1],duration=[y-x for x,y in zip(times,times[1:])],loop=0,lossless=True)
  with Image.open(folder/'motion.webp') as im:
   total=0
   for i in range(im.n_frames):im.seek(i);im.load();total+=im.info.get('duration',0)
   if total!=duration:raise ValueError('Encoded duration mismatch')
  wanted=[0,100,200,350,500,duration];indices=sorted(set(min(range(len(times)),key=lambda i:abs(times[i]-t)) for t in wanted));sheet=Image.new('RGB',(256*len(indices),280),(25,29,33));dr=ImageDraw.Draw(sheet)
  for j,i in enumerate(indices):sheet.paste(images[i].resize((256,256)),(j*256,24));dr.text((j*256+8,6),str(times[i])+' ms',fill='white')
  sheet.save(folder/'phases.png');reports[mode]=json.loads((folder/'rig-proof.json').read_text());print('Rendered native '+mode,flush=True)
 report=dict(format='workshop.native-fit/1',map_tools_commit=pin,model_sha256=hashlib.sha256(d).hexdigest(),native_animation_id=18,native_duration_ms=next(row['duration_ms'] for row in sk.rows if row['animation_id']==18 and row['variation']==0),review_attack_duration_ms=430,gameplay_modified=False,character_animation_exported=False,textures_used=False,selected_geosets=sorted(selected),external_animation_dependencies=sorted(used),studies=reports)
 (a.output/'report.json').write_text(json.dumps(report,indent=2))
 (a.output/'index.html').write_text('<meta charset="utf-8"><style>body{background:#20272b;color:#ddd;font:18px sans-serif;max-width:950px;margin:2em auto}img{max-width:100%}a{color:lightblue}</style><h1>Мастер клинка — примерка на игровую модель</h1><p>Женская модель человека 3.3.5a, без текстур. Родной Attack2H ускорен с 1333 до 430 мс как донор для оценки. Это не перенесённая авторская анимация и не запись из клиента.</p>'+''.join('<h2>'+title+'</h2><img src="'+mode+'/motion.webp"><p><a href="'+mode+'/phases.png">Фазы</a></p>' for mode,title in [('attack','Двуручный удар — донор'),('echo','Независимый повтор пассивной копии')])+'<p>Внутри редактируемые .blend со скелетом. Совпадение deformation проверено численно. Хват второй руки, стиль и серверный контакт ещё не приняты. Нативный ANIM не экспортирован, установка в игру не требуется.</p>',encoding='utf-8')
