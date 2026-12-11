import hashlib
import json
from pathlib import Path, PurePosixPath


def digest(path):
    with Path(path).open('rb') as f:
        return hashlib.file_digest(f,'sha256').hexdigest()


def game_path(value):
    value=value.replace('\\','/')
    path=PurePosixPath(value)
    if (not value or not value.isascii() or ':' in value or path.is_absolute()
            or any(ord(c)<32 or c in '<>\"|?*' for c in value)
            or any(p in ('','.', '..') for p in value.split('/'))):
        raise ValueError('Expected a relative ASCII game path without traversal')
    return value


def new_directory(path):
    path=Path(path)
    path.mkdir(parents=True,exist_ok=False)
    return path


def save_json(path,value):
    Path(path).write_text(json.dumps(value,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
