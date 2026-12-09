"""Repack a known private class MPQ, changing only CharacterCreate.xml.

Client files stay local. The MPQ must match the supplied package manifest.
Uses the public StormLib API; no client or server is opened for write.
"""
import argparse
import ctypes as C
import hashlib
import json
import os
from pathlib import Path
import tempfile

from build_interface import relayout_class_buttons

XML = 'Interface/GlueXML/CharacterCreate.xml'
H, U = C.c_void_p, C.c_uint32


def digest(data):
    return hashlib.sha256(data).hexdigest()


class ArchiveAPI:
    def __init__(self, path):
        self.lib = (C.WinDLL if os.name == 'nt' else C.CDLL)(str(path))
        self.path_type = C.c_wchar_p if os.name == 'nt' else C.c_char_p
        declarations = [
            ('SFileOpenArchive', [self.path_type,U,U,C.POINTER(H)],C.c_bool),
            ('SFileOpenFileEx',[H,C.c_char_p,U,C.POINTER(H)],C.c_bool),
            ('SFileGetFileSize',[H,C.POINTER(U)],U),
            ('SFileReadFile',[H,C.c_void_p,U,C.POINTER(U),C.c_void_p],C.c_bool),
            ('SFileCloseFile',[H],C.c_bool), ('SFileCloseArchive',[H],C.c_bool),
            ('SFileSetLocale',[U],U),
            ('SFileCreateArchive',[self.path_type,U,U,C.POINTER(H)],C.c_bool),
            ('SFileAddFileEx',[H,self.path_type,C.c_char_p,U,U,U],C.c_bool)]
        for name,args,result in declarations:
            func=getattr(self.lib,name);func.argtypes=args;func.restype=result

    def path(self, path):
        return str(path.resolve()) if os.name == 'nt' else os.fsencode(path.resolve())

    def read(self, handle, name, locale=0):
        previous=self.lib.SFileSetLocale(locale)
        file=H()
        try:
            if not self.lib.SFileOpenFileEx(handle,name.replace('/','\\').encode('ascii'),0,C.byref(file)):
                raise OSError('Cannot read MPQ entry: '+name)
            high=U();size=self.lib.SFileGetFileSize(file,C.byref(high))
            if high.value or size==0xffffffff or size>128*1024*1024:
                raise ValueError('Unsupported MPQ entry size')
            buffer=C.create_string_buffer(size);read=U()
            if not self.lib.SFileReadFile(file,buffer,size,C.byref(read),None) or read.value!=size:
                raise OSError('Incomplete MPQ entry: '+name)
            return buffer.raw
        finally:
            if file.value: self.lib.SFileCloseFile(file)
            self.lib.SFileSetLocale(previous)

    def open(self,path):
        handle=H()
        if not self.lib.SFileOpenArchive(self.path(path),0,0x100,C.byref(handle)):
            raise OSError('Cannot open MPQ')
        return handle

    def write(self, path, entries):
        if path.exists(): raise ValueError('Output MPQ already exists')
        path.parent.mkdir(parents=True,exist_ok=True)
        handle=H();previous=self.lib.SFileSetLocale(0)
        try:
            if not self.lib.SFileCreateArchive(self.path(path),0x00100000,max(32,len(entries)*2),C.byref(handle)):
                raise OSError('Cannot create MPQ')
            with tempfile.TemporaryDirectory() as temp:
                for i,(name,data) in enumerate(sorted(entries.items())):
                    file=Path(temp)/str(i);file.write_bytes(data)
                    if not self.lib.SFileAddFileEx(handle,self.path(file),name.replace('/','\\').encode('ascii'),0x200,2,2):
                        raise OSError('Cannot add MPQ entry: '+name)
            if not self.lib.SFileCloseArchive(handle): raise OSError('Cannot close MPQ')
            handle=H()
        except Exception:
            if handle.value: self.lib.SFileCloseArchive(handle)
            path.unlink(missing_ok=True)
            raise
        finally: self.lib.SFileSetLocale(previous)


def repair(input_mpq, entry_manifest, library, output_mpq):
    manifest=json.loads(entry_manifest.read_text(encoding='utf-8-sig'))
    if digest(input_mpq.read_bytes())!=manifest['mpq_sha256']:
        raise ValueError('Input MPQ does not match the reviewed manifest')
    api=ArchiveAPI(library);handle=api.open(input_mpq)
    entries={}
    try:
        for name,expected in manifest['verified_entries'].items():
            data=api.read(handle,name)
            if digest(data)!=expected: raise ValueError('Entry checksum mismatch: '+name)
            entries[name]=data
    finally: api.lib.SFileCloseArchive(handle)
    before=dict(entries)
    xml=entries[XML].decode('utf-8')
    entries[XML]=relayout_class_buttons(xml,expected_count=11).encode('utf-8')
    if entries[XML]==before[XML]: raise ValueError('Layout fix is already present')
    api.write(output_mpq,entries)
    handle=api.open(output_mpq)
    try:
        for name,expected in entries.items():
            for locale in (0,1049):
                if api.read(handle,name,locale)!=expected: raise ValueError('MPQ round-trip mismatch: '+name)
    finally: api.lib.SFileCloseArchive(handle)
    changed=[name for name in entries if entries[name]!=before[name]]
    if changed!=[XML]: raise ValueError('Unexpected changes beyond character creation layout')
    result=dict(manifest)
    result['mpq_sha256']=digest(output_mpq.read_bytes())
    result['verified_entries']={name:digest(data) for name,data in entries.items()}
    result['layout_fix']={'version':1,'changed_entries':changed,'previous_mpq_sha256':manifest['mpq_sha256'],
                         'native_button_scale':True,'runtime_verified':False}
    return result


if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--input-mpq',type=Path,required=True)
    p.add_argument('--entry-manifest',type=Path,required=True)
    p.add_argument('--stormlib',type=Path,required=True)
    p.add_argument('--output-mpq',type=Path,required=True)
    p.add_argument('--output-report',type=Path,required=True)
    a=p.parse_args()
    r=repair(a.input_mpq,a.entry_manifest,a.stormlib,a.output_mpq)
    a.output_report.write_text(json.dumps(r,indent=2)+'\n',encoding='utf-8')
    print('Verified',len(r['verified_entries']),'entries; only CharacterCreate.xml changed')
