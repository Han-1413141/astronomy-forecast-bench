"""同一目录内校验后换名，防止卷空间不足时把已有文本截成空文件。"""
from contextlib import contextmanager
from pathlib import Path
import os
import shutil


ROOT=Path(__file__).resolve().parents[1]


def check_room(expected=0):
    if shutil.disk_usage(ROOT).free < expected + 256*1024*1024:
        raise OSError("磁盘余量不足，停止写入并保留上一个版本")


@contextmanager
def atomic_text(path):
    path=Path(path).resolve()
    if ROOT not in path.parents:
        raise ValueError("文本输出超出本项目")
    check_room()
    path.parent.mkdir(exist_ok=True,parents=True)
    temp=path.with_name(path.name+".writing")
    if temp.exists():
        raise FileExistsError("同名写入未完成，先检查 "+str(temp))
    with temp.open("x",encoding="utf-8",newline="\n") as stream:
        yield stream
        stream.flush()
        os.fsync(stream.fileno())
    temp.replace(path)


def install_text(input_file,output_file,columns=None,rows=None,empty_only=False):
    src=Path(input_file).resolve()
    dst=Path(output_file).resolve()
    if ROOT not in src.parents or ROOT not in dst.parents:
        raise ValueError("仅接受本项目内部的文本")
    text=src.read_text(encoding="utf-8")
    if not text.strip():
        raise ValueError("空文本禁止替换")
    if empty_only and dst.exists() and dst.stat().st_size:
        raise ValueError("目标文件非空")
    if rows is not None or columns is not None:
        lines=[line for line in text.splitlines() if line and not line.startswith("#")]
        if rows is not None and len(lines)!=rows:
            raise ValueError("记录行数不符")
        if columns is not None and any(len(line.split("|"))!=columns for line in lines):
            raise ValueError("字段数不符")
    with atomic_text(dst) as out:
        out.write(text)
    if dst.read_text(encoding="utf8")!=text:
        raise IOError("内容校验不符")
