"""Create a fresh content-only MPQ; validate and read every entry back."""
import ctypes as C
import os
from pathlib import Path
import shutil
import tempfile
from .blp import inspect as inspect_blp
from .common import digest,game_path,save_json
from .m2 import inspect_model


class Storm:
    def __init__(self,path):
        path=Path(path).resolve()
        self.lib=C.WinDLL(str(path),use_last_error=True) if os.name=='nt' else C.CDLL(str(path),use_errno=True)
        H=C.c_void_p;U=C.c_uint32;P=C.c_wchar_p if os.name=='nt' else C.c_char_p
        signatures={
            'SFileCreateArchive':([P,U,U,C.POINTER(H)],C.c_bool),
            'SFileAddFileEx':([H,P,C.c_char_p,U,U,U],C.c_bool),
            'SFileCloseArchive':([H],C.c_bool),
            'SFileOpenArchive':([P,U,U,C.POINTER(H)],C.c_bool),
            'SFileOpenFileEx':([H,C.c_char_p,U,C.POINTER(H)],C.c_bool),
            'SFileCloseFile':([H],C.c_bool),
            'SFileGetFileSize':([H,C.POINTER(U)],U),
            'SFileReadFile':([H,C.c_void_p,U,C.POINTER(U),C.c_void_p],C.c_bool),
            'SFileSetLocale':([U],U)}
        for name,(args,result) in signatures.items():
            function=getattr(self.lib,name);function.argtypes=args;function.restype=result
    def path(self,path):return str(path) if os.name=='nt' else os.fsencode(path)
    def path_arg(self,path):return self.path(path)
    def bind(self,name,args,result):
        fn=getattr(self.lib,name);fn.argtypes=args;fn.restype=result;return fn
    def error(self):return C.get_last_error() if os.name=='nt' else C.get_errno()
    def open(self,path):
        from contextlib import contextmanager
        storm=self
        @contextmanager
        def archive():
            handle=C.c_void_p()
            if not storm.lib.SFileOpenArchive(storm.path(path),0,0x100,C.byref(handle)):raise ValueError('Cannot open MPQ')
            class Reader:
                def read(self,name,locale=0):return storm.read(handle,name,locale)
            try:yield Reader()
            finally:storm.lib.SFileCloseArchive(handle)
        return archive()

    def read(self,archive,name,locale):
        previous=self.lib.SFileSetLocale(locale);handle=C.c_void_p()
        try:
            if not self.lib.SFileOpenFileEx(archive,name.replace('/','\\').encode('ascii'),0,C.byref(handle)):raise ValueError('Missing MPQ entry '+name)
            high=C.c_uint32();size=self.lib.SFileGetFileSize(handle,C.byref(high))
            if high.value or size==0xffffffff or size>128*1024*1024:raise ValueError('Unexpected MPQ entry length')
            buffer=C.create_string_buffer(size);actual=C.c_uint32()
            if not self.lib.SFileReadFile(handle,buffer,size,C.byref(actual),None) or actual.value!=size:raise ValueError('Incomplete MPQ read')
            return buffer.raw
        finally:
            if handle.value:self.lib.SFileCloseFile(handle)
            self.lib.SFileSetLocale(previous)


def asset_files(root):
    root=Path(root).resolve()
    if not root.is_dir():raise ValueError('Missing asset tree')
    files={};folded=set()
    for path in sorted(root.rglob('*')):
        if path.is_symlink():raise ValueError('Symlink in asset tree')
        if not path.is_file():continue
        name=game_path(path.relative_to(root).as_posix())
        if name.lower() in folded:raise ValueError('Case-insensitive asset path collision')
        folded.add(name.lower())
        if path.suffix.lower() not in ('.blp','.m2','.skin'):raise ValueError('Only reviewed content formats are accepted')
        if path.stat().st_size>128*1024*1024:raise ValueError('Asset exceeds prototype budget')
        files[name]=path
    if not files:raise ValueError('Empty asset tree')
    lookup={name.lower():name for name in files};used_skins=set()
    for name,path in files.items():
        if path.suffix.lower()=='.blp':inspect_blp(path.read_bytes())
        elif path.suffix.lower()=='.m2':
            _,report=inspect_model(path)
            for i in range(report['skin_count']):
                companion=name[:-3]+str(i).zfill(2)+'.skin'
                if companion.lower() not in lookup:raise ValueError('Missing SKIN in patch')
                used_skins.add(lookup[companion.lower()])
            for texture in report['textures']:
                if game_path(texture).lower() not in lookup:raise ValueError('Missing texture dependency in patch')
    if any(n not in used_skins for n in files if n.lower().endswith('.skin')):raise ValueError('Orphan SKIN companion')
    return files


def package(assets,output,library):
    assets=Path(assets).resolve();output=Path(output).resolve()
    if output.exists() or output.is_relative_to(assets):raise ValueError('Output must be new and outside assets')
    files=asset_files(assets);storm=Storm(library)
    output.parent.mkdir(parents=True,exist_ok=True)
    with tempfile.TemporaryDirectory(prefix='ww-mpq-',dir=output.parent) as temp:
        staging=Path(temp)/'result';staging.mkdir();target=staging/'Workshop-Content.MPQ';archive=C.c_void_p()
        previous=storm.lib.SFileSetLocale(0)
        try:
            if not storm.lib.SFileCreateArchive(storm.path(target),0x00100000,max(32,len(files)*2),C.byref(archive)):raise ValueError('Cannot create MPQ')
            for name,path in files.items():
                if not storm.lib.SFileAddFileEx(archive,storm.path(path),name.replace('/','\\').encode('ascii'),0x200,2,2):raise ValueError('Cannot add MPQ entry '+name)
            if not storm.lib.SFileCloseArchive(archive):raise ValueError('Cannot close MPQ')
            archive=C.c_void_p()
            if not storm.lib.SFileOpenArchive(storm.path(target),0,0x100,C.byref(archive)):raise ValueError('Cannot reopen MPQ')
            for name,path in files.items():
                for locale in (0,1049):
                    if storm.read(archive,name,locale)!=path.read_bytes():raise ValueError('MPQ roundtrip failed')
        finally:
            if archive.value:storm.lib.SFileCloseArchive(archive)
            storm.lib.SFileSetLocale(previous)
        report=dict(format='wow-workshop.content-patch/1',target_client=12340,mpq_sha256=digest(target),
                    files={name:digest(path) for name,path in files.items()},verified_locales=[0,1049],
                    game_verified=False,dbc_sql_registration_included=False,installation_performed=False)
        save_json(staging/'report.json',report)
        (staging/'README_RU.txt').write_text('Технический пакет ресурсов. Не устанавливать поверх рабочего патча класса.\nЗдесь нет DBC/SQL: модели ещё не привязаны к предметам и способностям.\nФайлы проверены обратным чтением, игровой запуск ещё не проверен.\n',encoding='utf-8')
        shutil.move(str(staging),str(output))
    return report
