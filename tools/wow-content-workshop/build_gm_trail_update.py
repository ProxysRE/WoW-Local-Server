"""Merge isolated GM trail bindings into the verified full r5 class update."""
import argparse,hashlib,json,shutil,sys,tempfile
from pathlib import Path
from wow_workshop.common import digest,game_path
from wow_workshop.mpq import Storm,asset_files
from wow_workshop.trail_registration import append_previews,SCHEMAS,ENTRIES
from wow_workshop.registration import DBC
sys.path.insert(0,str(Path(__file__).resolve().parents[2]/'scripts/blademaster'))
from package_client import write_mpq
R5='034ba95125ca2065ff0ce95b67704c1ae49770d88fb20233355b8e8f447a626e'

def build(base,assets,library,output):
 base,assets,output=map(lambda p:Path(p).resolve(),(base,assets,output))
 if output.exists() or output.is_relative_to(base) or output.is_relative_to(assets):raise ValueError('Output must be new and outside inputs')
 manifest=json.loads((base/'Update-Manifest.json').read_text());old=base/'Client/Data/ruRU/patch-ruRU-B.MPQ'
 if manifest['format']!='blademaster.update/1' or digest(old)!=R5:raise ValueError('Expected the verified full r5 update')
 for row in manifest['files']:
  path=game_path(row['path']);p=base/path
  if not p.is_file() or digest(p)!=row['sha256']:raise ValueError('Base payload checksum mismatch: '+path)
 native=asset_files(assets);expected={f'Spells/Workshop/Blademaster/ww_trail_{c.lower()}{suffix}' for c,*_ in ENTRIES for suffix in ['.m2','00.skin','.blp']}
 if set(native)!=expected:raise ValueError('Expected exactly three reviewed native trail sets')
 storm=Storm(library);output.parent.mkdir(parents=True,exist_ok=True)
 with tempfile.TemporaryDirectory(prefix='ww-gm-',dir=output.parent) as temp:
  staging=Path(temp)/'result';shutil.copytree(base,staging);extract=Path(temp)/'mpq-files';extract.mkdir();before={}
  with storm.open(old) as archive:
   names=archive.read('(listfile)').decode('utf-8-sig').splitlines()
   for name in names:
    if name.startswith('('):continue
    name=game_path(name.replace('\\','/'));p=extract/name;p.parent.mkdir(parents=True,exist_ok=True);data=archive.read(name);p.write_bytes(data);before[name]=digest(p)
  if len({n.lower() for n in before})!=len(before):raise ValueError('Case-colliding base archive')
  lookup={n.lower():n for n in before};tables={n:DBC.read(extract/lookup['dbfilesclient/'+n+'.dbc']) for n in SCHEMAS}
  for name in ['spell','spellvisual']:
   if tables[name].bytes()!=(base/'ServerData/dbc'/(name+'.dbc')).read_bytes():raise ValueError('Base client/server DBC mismatch')
  updated=append_previews(tables);changed=set()
  for name,table in updated.items():
   path=lookup['dbfilesclient/'+name+'.dbc'];(extract/path).write_bytes(table.bytes());changed.add(path)
   if name in ['spell','spellvisual']:(staging/'ServerData/dbc'/(name+'.dbc')).write_bytes(table.bytes())
  for name,p in native.items():
   if name.lower() in lookup:raise ValueError('Native resource path already exists')
   target=extract/name;target.parent.mkdir(parents=True,exist_ok=True);shutil.copy2(p,target)
  files={p.relative_to(extract).as_posix():p for p in extract.rglob('*') if p.is_file()}
  for name,value in before.items():
   if name not in changed and digest(files[name])!=value:raise ValueError('Unrelated MPQ entry changed')
  new=staging/'Client/Data/ruRU/patch-ruRU-B.MPQ';new.unlink();verified=write_mpq(storm,new,files)
  for row in manifest['files']:row['sha256']=digest(staging/row['path'])
  manifest['previous_class_mpq_sha256']=list(dict.fromkeys(manifest['previous_class_mpq_sha256']+[R5]));manifest['workshop_gm_trails']=[dict(code=c,spell=s,visual=v,kit=k,effect=e) for c,s,v,k,e,*_ in ENTRIES]
  (staging/'Update-Manifest.json').write_text(json.dumps(manifest,ensure_ascii=False,indent=2)+'\n')
  report=dict(format='workshop.gm-trail-update/1',target_client=12340,base_mpq_sha256=R5,mpq_sha256=digest(new),verified_entries=verified,verified_locales=[0,1049],appended_dbc={n:len(updated[n].records)-len(tables[n].records) for n in SCHEMAS},existing_dbc_records_and_strings_unchanged=True,changed_existing_mpq_entries=sorted(changed),new_resources=sorted(native),server_binaries_reused=True,sql_unchanged=True,game_verified=False,ids=manifest['workshop_gm_trails'])
  reports=staging/'Reports/NativeTrails';reports.mkdir(parents=True,exist_ok=True);(reports/'Registration.json').write_text(json.dumps(report,indent=2));shutil.copy2(staging/'UPDATE_RU.md',reports/'PREVIOUS_R5_UPDATE_RU.md');shutil.copy2(Path(__file__).parent/'docs/GM_TRAILS_UPDATE_RU.md',staging/'UPDATE_RU.md');proof=json.loads((staging/'BUILD-PROOF.json').read_text());proof['native_trails_gm_test']=report;(staging/'BUILD-PROOF.json').write_text(json.dumps(proof,ensure_ascii=False,indent=2)+'\n');(staging/'SHA256.json').write_text(json.dumps({p.relative_to(staging).as_posix():digest(p) for p in sorted(staging.rglob('*')) if p.is_file() and p!=staging/'SHA256.json'},indent=2));shutil.move(str(staging),str(output))
 return report

if __name__=='__main__':
 p=argparse.ArgumentParser();p.add_argument('--base',required=True,type=Path);p.add_argument('--assets',required=True,type=Path);p.add_argument('--stormlib',required=True,type=Path);p.add_argument('--output',required=True,type=Path);a=p.parse_args();r=build(a.base,a.assets,a.stormlib,a.output);print('GM trail update built;',len(r['verified_entries']),'MPQ entries read back twice')
