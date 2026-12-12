"""Bake three saved Blender trails into new standalone M2/SKIN/BLP resources."""
import argparse,json,subprocess,shutil,html
from pathlib import Path
from wow_workshop.native_strip import make_mesh,verify_reference,decoded_positions
from wow_workshop.m2 import export,inspect_model
from wow_workshop.preview import decoded_mesh
from PIL import Image
p=argparse.ArgumentParser();p.add_argument('--trails',type=Path,required=True);p.add_argument('--output',type=Path,required=True);p.add_argument('--blender',default='blender');p.add_argument('--render',action='store_true');a=p.parse_args();root=Path(__file__).parent
if a.output.exists():raise ValueError('Output exists')
a.output.mkdir(parents=True);reports={};parts=['<meta charset="utf-8"><style>body{background:#20272b;color:#ddd;font:17px sans-serif;max-width:1100px;margin:2em auto;padding:10px}img{max-width:100%}.pair{display:flex;flex-wrap:wrap;gap:12px}.pair section{flex:1;min-width:300px}a{color:lightblue}</style><h1>Мастер клинка — нативные следы 01</h1><p>Справа проигрываются данные, повторно прочитанные из M2 и BLP. Это Blender-воспроизведение нативных данных, не запись игры и не гарантия совпадения шейдеров клиента. У контратаки нативный след пока без отдельного отблеска парирования.</p>']
for code in ['A02','A04','T3_07']:
 folder=a.output/code;folder.mkdir();capture_path=folder/'capture.json';source=a.trails/code
 r=subprocess.run([a.blender,'--background','--factory-startup','--python-exit-code','1','--threads','2','--python',str(root/'capture_native_strip.py'),'--',str(source.resolve()),str(capture_path.resolve())],stdout=subprocess.PIPE,stderr=subprocess.STDOUT,text=True);(folder/'capture.log').write_text(r.stdout)
 if r.returncode:raise ValueError(r.stdout[-2000:])
 capture=json.loads(capture_path.read_text());mesh=make_mesh(capture,code);report=export(mesh,folder/'native');path=folder/'native/assets'/mesh['game_path'];model,_=inspect_model(path);report['independent_reference']=verify_reference(capture,model);(folder/'report.json').write_text(json.dumps(report,indent=2));reports[code]=report
 # Decode native bytes for a visual replay; the capture is not used as replay geometry.
 decoded=decoded_mesh(path);decoded['deformation']=dict(times=capture['times'],frames=[decoded_positions(model,t) for t in capture['times']]);decoded['review_times']=json.loads((source/'input.json').read_text())['times']
 with Image.open(path.with_suffix('.blp')) as image:image.convert('RGBA').save(folder/'decoded-texture.png')
 (folder/'decoded.json').write_text(json.dumps(decoded))
 if a.render:
  r=subprocess.run([a.blender,'--background','--factory-startup','--python-exit-code','1','--threads','2','--python',str(root/'replay_native_strip.py'),'--',str(source.resolve()),str(folder.resolve())],stdout=subprocess.PIPE,stderr=subprocess.STDOUT,text=True);(folder/'replay.log').write_text(r.stdout)
  if r.returncode:raise ValueError(r.stdout[-2000:])
  times=decoded['review_times'];images=[Image.open(folder/'frames'/f'{i:03}.png').convert('RGB') for i in range(len(times))];images[0].save(folder/'motion.webp',save_all=True,append_images=images[1:-1],duration=[b-a for a,b in zip(times,times[1:])],loop=0,lossless=True);shutil.copy2(source/'motion.webp',folder/'reference.webp');shutil.copytree(source/'frames',folder/'reference-frames')
  with Image.open(folder/'motion.webp') as image:
   elapsed=0
   for i in range(image.n_frames):image.seek(i);image.load();elapsed+=image.info.get('duration',0)
   if elapsed!=times[-1]:raise ValueError('Replay duration changed')
  parts.append('<h2>'+html.escape(code)+'</h2><div class="pair"><section><h3>Прежний Blender</h3><img src="'+code+'/reference.webp"></section><section><h3>Повторно прочитанный M2/BLP</h3><img src="'+code+'/motion.webp"></section></div><div class="compare" data-code="'+code+'" data-times="'+html.escape(json.dumps(times),quote=True)+'"><label>Общий отсчёт: <output>0 мс</output> <input type="range" min="0" max="'+str(len(times)-1)+'" value="0"></label><div class="pair"><section><img src="'+code+'/reference-frames/000.png"></section><section><img src="'+code+'/frames/000.png"></section></div></div>')
 print('Exported native trail '+code,flush=True)
(a.output/'report.json').write_text(json.dumps(reports,indent=2))

parts.append("""<script>document.querySelectorAll('.compare').forEach(box=>{const times=JSON.parse(box.dataset.times),slider=box.querySelector('input'),pictures=box.querySelectorAll('img');slider.addEventListener('input',()=>{const i=Number(slider.value),frame=String(i).padStart(3,'0');box.querySelector('output').textContent=times[i]+' мс';pictures.forEach((img,j)=>img.src=box.dataset.code+'/'+(j?'frames':'reference-frames')+'/'+frame+'.png');});});</script><p>Ресурсы находятся в подпапках native/assets/Spells/Workshop/Blademaster. Регистрации в DBC/SQL и установочного патча нет. Траектория запечена относительно начала координат персонажа для этой постановки; это не автоматическое следование любому оружию в движущейся игре.</p>""");(a.output/'index.html').write_text(''.join(parts))
