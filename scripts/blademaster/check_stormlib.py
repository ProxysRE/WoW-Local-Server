"""Smoke-test the public StormLib API with synthetic data, not game files."""
import argparse
import ctypes as C
import os
from pathlib import Path
import tempfile


def check(library):
    dll = C.WinDLL(str(library.resolve()), use_last_error=True) if os.name == 'nt' else C.CDLL(str(library.resolve()))
    handle, u32 = C.c_void_p, C.c_uint32
    native = C.c_wchar_p if os.name == 'nt' else C.c_char_p
    def bind(name, args, result=C.c_bool):
        fn = getattr(dll, name)
        fn.argtypes, fn.restype = args, result
        return fn
    create = bind('SFileCreateArchive', [native, u32, u32, C.POINTER(handle)])
    add = bind('SFileAddFileEx', [handle, native, C.c_char_p, u32, u32, u32])
    close = bind('SFileCloseArchive', [handle])
    open_archive = bind('SFileOpenArchive', [native, u32, u32, C.POINTER(handle)])
    open_file = bind('SFileOpenFileEx', [handle, C.c_char_p, u32, C.POINTER(handle)])
    size = bind('SFileGetFileSize', [handle, C.POINTER(u32)], u32)
    read = bind('SFileReadFile', [handle, C.c_void_p, u32, C.POINTER(u32), C.c_void_p])
    close_file = bind('SFileCloseFile', [handle])
    locale = bind('SFileSetLocale', [u32], u32)
    def path_arg(path):
        return str(path) if os.name == 'nt' else os.fsencode(path)
    previous = locale(0)
    payload = 'StormLib: UTF-8 проверка\n'.encode('utf-8')
    with tempfile.TemporaryDirectory() as temp:
        folder = Path(temp) / 'Проверка'
        folder.mkdir()
        source, archive = folder / 'source.txt', folder / 'probe.MPQ'
        source.write_bytes(payload)
        a = handle()
        if not create(path_arg(archive), 0x00100000, 32, C.byref(a)):
            raise RuntimeError('Cannot create archive')
        try:
            if not add(a, path_arg(source), b'DBFilesClient\\probe.txt', 0x200, 2, 2):
                raise RuntimeError('Cannot add compressed file')
        finally:
            close(a)
        a = handle()
        if not open_archive(path_arg(archive), 0, 0x100, C.byref(a)):
            raise RuntimeError('Cannot reopen archive')
        try:
            for language in (0, 1049):
                locale(language)
                f = handle()
                if not open_file(a, b'DBFilesClient\\probe.txt', 0, C.byref(f)):
                    raise RuntimeError('Cannot read neutral file for locale')
                try:
                    high = u32()
                    length = size(f, C.byref(high))
                    if high.value or length != len(payload):
                        raise RuntimeError('Wrong stored file length')
                    buffer, actual = C.create_string_buffer(length), u32()
                    if not read(f, buffer, length, C.byref(actual), None):
                        raise RuntimeError('Read failed')
                    if actual.value != length or buffer.raw != payload:
                        raise RuntimeError('Archive round-trip mismatch')
                finally:
                    close_file(f)
        finally:
            locale(previous)
            close(a)
    print('StormLib compressed MPQ round-trip passed: neutral/ruRU and Unicode paths')


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('library', type=Path)
    check(parser.parse_args().library)
