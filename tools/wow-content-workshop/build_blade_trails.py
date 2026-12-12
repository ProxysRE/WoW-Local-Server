"""Three effects on the previously verified native Blender studies."""
import argparse,hashlib,html,json,shutil,subprocess
from pathlib import Path
from PIL import Image,ImageDraw
from wow_workshop.effects import texture
p=argparse.ArgumentParser();p.add_argument('--native-batch',type=Path,required=True);p.add_argument('--output',type=Path,required=True);p.add_argument('--blender',default='blender');a=p.parse_args();root=Path(__file__).parent
if a.output.exists():raise ValueError('Output exists')
a.output.mkdir(parents=True);config=json.loads((root/'drafts/blademaster-blade-trails.json').read_text());reports={};parts=['<meta charset="utf-8"><style>body{background:#20272b;color:#ddd;font:17px sans-serif;max-width:1100px;margin:2em auto;padding:10px}img{max-width:100%}.pair{display:flex;flex-wrap:wrap;gap:12px}.pair section{flex:1;min-width:300px}a{color:lightblue}</style><h1>Мастер клинка — следы клинка 01</h1><p>Три движения из Native Reuse Batch 01. Анимации персонажа и оружия сохранены; справа добавлены короткие стальные следы. Визуальные окна не являются задержками серверного урона.</p>']
for entry in config['entries']:
 c=entry['code'];source=a.native_batch/c/'adapted';folder=a.output/c;folder.mkdir();payload=json.loads((source/'input.json').read_text());times=payload['times'];shutil.copy2(source/'input.json',folder/'input.json');shutil.copy2(source/'motion.webp',folder/'baseline.webp');shutil.copytree(source/'frames',folder/'baseline-frames')
 settings={k:v for k,v in config.items() if k!='entries'};settings['entry']=entry;(folder/'trail.json').write_text(json.dumps(settings,ensure_ascii=False,indent=2));texture(dict(kind='arc-feather',size=[128,32],rgba=config['texture_rgba'],feather=1.5)).save(folder/'steel-feather.png')
 r=subprocess.run([a.blender,'--background','--factory-startup','--python-exit-code','1','--threads','2','--python',str(root/'blender_blade_trails.py'),'--',str(source.resolve()),str(folder.resolve())],text=True,stdout=subprocess.PIPE,stderr=subprocess.STDOUT);(folder/'blender.log').write_text(r.stdout)
 if r.returncode:raise ValueError(r.stdout[-2000:])
 r=subprocess.run([a.blender,'--background','--factory-startup','--python-exit-code','1','--threads','2','--python',str(root/'verify_blade_trails.py'),'--',str(folder.resolve())],text=True,stdout=subprocess.PIPE,stderr=subprocess.STDOUT);(folder/'verify.log').write_text(r.stdout)
 if r.returncode:raise ValueError(r.stdout[-2000:])
 reports[c]=json.loads((folder/'trail-proof.json').read_text());reports[c]['interpolation']=json.loads((folder/'trail-interpolation-proof.json').read_text());images=[Image.open(folder/'frames'/f'{i:03}.png').convert('RGB') for i in range(len(times))];images[0].save(folder/'motion.webp',save_all=True,append_images=images[1:-1],duration=[y-x for x,y in zip(times,times[1:])],loop=0,lossless=True)
 with Image.open(folder/'motion.webp') as im:
  duration=0
  for i in range(im.n_frames):im.seek(i);im.load();duration+=im.info.get('duration',0)
  if duration!=payload['duration_ms']:raise ValueError('Encoded duration differs')
 chosen=sorted(set([min(range(len(times)),key=lambda i:abs(times[i]-t)) for t in [0,*entry['window'],sum(entry['window'])/2,*entry.get('glint_window',[]),payload['duration_ms']]]));sheet=Image.new('RGB',(256*len(chosen),280),(25,29,33));draw=ImageDraw.Draw(sheet)
 for j,i in enumerate(chosen):sheet.paste(images[i].resize((256,256)),(j*256,24));draw.text((j*256+8,6),str(times[i])+' ms',fill='white')
 sheet.save(folder/'phases.png')
 parts.append('<h2>'+html.escape(c+' — '+entry['name_ru'])+'</h2><div class="pair"><section><h3>Без эффекта</h3><img src="'+c+'/baseline.webp"></section><section><h3>Со следом</h3><img src="'+c+'/motion.webp"></section></div><div class="compare" data-code="'+c+'" data-times="'+html.escape(json.dumps(times),quote=True)+'"><label>Общий отсчёт: <output>0 мс</output> <input type="range" min="0" max="'+str(len(times)-1)+'" value="0"></label><div class="pair"><section><img src="'+c+'/baseline-frames/000.png"></section><section><img src="'+c+'/frames/000.png"></section></div></div><p><a href="'+c+'/phases.png">Фазы</a></p>');print('Rendered blade trail '+c,flush=True)
parts.append('''<script>document.querySelectorAll('.compare').forEach(box=>{const times=JSON.parse(box.dataset.times),slider=box.querySelector('input'),pictures=box.querySelectorAll('img');slider.addEventListener('input',()=>{const i=Number(slider.value),frame=String(i).padStart(3,'0');box.querySelector('output').textContent=times[i]+' мс';pictures.forEach((img,j)=>img.src=box.dataset.code+'/'+(j?'frames':'baseline-frames')+'/'+frame+'.png');});});</script><p>Сцены редактируются в Blender. Экспорта ANIM/M2, привязки к клиенту и проверки в игре пока нет. Отблеск парирования — постановочный акцент, а не вычисление столкновения оружия.</p>''');(a.output/'index.html').write_text(''.join(parts));(a.output/'report.json').write_text(json.dumps(reports,indent=2))
