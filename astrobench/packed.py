"""小体积的只读扩展卷。标准 gzip + UTF-8 JSONL，写完校验后再换名。"""
from contextlib import contextmanager
import gzip
import io
import os
from pathlib import Path

from .storage import ROOT,check_room


def text_in(path,encoding="utf-8"):
    path=Path(path)
    if path.suffix.lower()==".gz":
        return gzip.open(path,mode="rt",encoding=encoding)
    return path.open(encoding=encoding)


@contextmanager
def text_out(path):
    path=Path(path).resolve()
    if not path.is_relative_to(ROOT) or path.suffix!=".gz":
        raise ValueError("压缩输出须采用项目内 .gz 文件")
    check_room()
    path.parent.mkdir(parents=True,exist_ok=True)
    tmp=path.with_name(path.name+".writing")
    with tmp.open("xb")as stream:
        with gzip.GzipFile(filename="",fileobj=stream,compresslevel=5,mode="wb",mtime=0)as packed:
            with io.TextIOWrapper(packed,encoding="utf-8",newline="\n")as writer:
                yield writer
        stream.flush()
        os.fsync(stream.fileno())
    with gzip.open(tmp,"rb")as test:
        while test.read(65536):
            pass
    tmp.replace(path)


def pack_rows(path,rows):
    from .files import compact
    with text_out(path)as stream:
        for row in rows:
            stream.write(compact(row)+"\n")
