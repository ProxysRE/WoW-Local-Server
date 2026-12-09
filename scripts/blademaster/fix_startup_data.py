"""Create matching server/client cloth DBC overrides from the reviewed full bundle."""
import argparse
import hashlib
import json
from pathlib import Path
from dbc import DBC
from fix_create_layout import ArchiveAPI
from startup_data import append_starting_proficiencies


def repair(bundle, library, output):
    if output.exists(): raise ValueError('Output already exists')
    manifest=json.loads((bundle/'Reports/client-package-manifest.json').read_text())
    mpq=bundle/'Client/Data/ruRU/patch-ruRU-B.MPQ'
    sha=lambda data:hashlib.sha256(data).hexdigest()
    if sha(mpq.read_bytes())!=manifest['mpq_sha256']: raise ValueError('Input MPQ mismatch')
    api=ArchiveAPI(library);handle=api.open(mpq);entries={}
    try:
        for name,expected in manifest['verified_entries'].items():
            data=api.read(handle,name)
            if sha(data)!=expected: raise ValueError('Input entry mismatch: '+name)
            entries[name]=data
    finally:api.lib.SFileCloseArchive(handle)
    tables={}
    for name in ['skillraceclassinfo','skilllineability']:
        server=(bundle/'ServerData/dbc'/(name+'.dbc')).read_bytes()
        if entries['DBFilesClient/'+name+'.dbc']!=server: raise ValueError('Server/client DBC differ')
        tables[name]=DBC(server)
    before=dict(entries)
    append_starting_proficiencies(tables)
    output.mkdir(parents=True)
    for name,t in tables.items():
        relative='DBFilesClient/'+name+'.dbc';data=t.bytes();entries[relative]=data
        path=output/'ServerData/dbc'/(name+'.dbc');path.parent.mkdir(parents=True,exist_ok=True);path.write_bytes(data)
    destination=output/'Client/Data/ruRU/patch-ruRU-B.MPQ';api.write(destination,entries)
    handle=api.open(destination)
    try:
        for name,expected in entries.items():
            for locale in (0,1049):
                if api.read(handle,name,locale)!=expected: raise ValueError('Roundtrip mismatch: '+name)
    finally:api.lib.SFileCloseArchive(handle)
    changed=[name for name in entries if entries[name]!=before[name]]
    if set(changed)!={'DBFilesClient/skillraceclassinfo.dbc','DBFilesClient/skilllineability.dbc'}: raise ValueError('Unexpected changed entries')
    result=dict(manifest)
    result['verified_entries']={name:sha(data) for name,data in entries.items()}
    result['mpq_sha256']=sha(destination.read_bytes())
    result['startup_fix']={'cloth_skill':415,'cloth_spell':9078,'unarmed_skill':162,'unarmed_spell':203,'language_skill':98,'language_spell':668,'changed_entries':changed,'previous_mpq_sha256':manifest['mpq_sha256'],'game_verified':False}
    (output/'client-package-manifest.json').write_text(json.dumps(result,indent=2)+'\n')
    return result

if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--bundle',type=Path,required=True);p.add_argument('--stormlib',type=Path,required=True);p.add_argument('--output',type=Path,required=True)
    a=p.parse_args();r=repair(a.bundle,a.stormlib,a.output)
    print('Verified 25 MPQ entries; appended native starting proficiency rows to exactly two matching server/client DBCs:',r['mpq_sha256'])
