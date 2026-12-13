"""按清单串行取回公开原件。下载时计算 SHA-256，断点单位为完整文件。"""
import argparse
from datetime import datetime, timezone
from pathlib import Path
import hashlib
import sys
from astrobench.storage import check_room
import time
from urllib.parse import urlparse

from astrobench.files import ROOT, WORK, compact, read, write, file_hash


def fetch(url, path, session, expected=None, accept_negative=False, read_timeout=45, max_bytes=None):
    """支持项目私有 .work 内的取回，不把错误页当作记录或覆盖既有文件。"""
    path = path.resolve()
    if WORK.resolve() not in path.parents or urlparse(url).scheme != "https":
        raise ValueError("仅允许 HTTPS 公开原件和项目内 .work 目录")
    path.parent.mkdir(exist_ok=True, parents=True)
    entry = dict(url=url, file=path.relative_to(WORK.resolve()).as_posix(),
                 accessed=datetime.now(timezone.utc).isoformat())
    if path.exists():
        if not path.is_file() or not path.stat().st_size:
            raise ValueError("已有文件为空或类型错误，拒绝用作原件 " + path.name)
        sha = file_hash(path)
        if expected and sha != expected:
            raise ValueError("本地文件与清单不符 " + path.name)
        if path.with_name(path.name+".url").is_file():
            if path.with_name(path.name+".url").read_text(encoding="utf-8").strip() != url:
                raise ValueError("已有文件来自其他 URL " + path.name)
        return dict(**entry, cached=True, sha256=sha, bytes=path.stat().st_size)
    check_room()
    tmp = path.with_name(path.name + ".part")
    sha = hashlib.sha256()
    try:
        with session.get(url, timeout=(10, read_timeout), stream=True) as response:
            entry["status"] = response.status_code
            if not (accept_negative and response.status_code == 400):
                response.raise_for_status()
            length=int(response.headers.get('Content-Length','0') or 0)
            if max_bytes and length>max_bytes:
                raise ValueError("源文件超过本次小文件读取上限")
            check_room(length)
            first = True
            with tmp.open("wb") as stream:
                for chunk in response.iter_content(65536):
                    if max_bytes and stream.tell()+len(chunk)>max_bytes:
                        raise ValueError("流式响应超过本次小文件读取上限")
                    if first:
                        if path.suffix.lower() == ".pdf" and not chunk.startswith(b"%PDF"):
                            raise ValueError("预期为 PDF，收到其他内容")
                        if path.suffix.lower() == ".zip" and not chunk.startswith(b"PK"):
                            raise ValueError("无 ZIP 文件头")
                        if path.suffix.lower() in (".csv",".tsv",".dat") and b"<html" in chunk[:500].lower():
                            raise ValueError("表格地址返回 HTML")
                        first = False
                    sha.update(chunk)
                    stream.write(chunk)
        entry.update(bytes=tmp.stat().st_size, sha256=sha.hexdigest())
        if not entry["bytes"]:
            raise ValueError("没有内容")
        if accept_negative and entry["status"] == 400:
            if read(tmp).get("error", "").strip() != "Eclipse not visible from selected location.  Please try another location.":
                raise ValueError("USNO 返回非预期错误")
        if expected and sha.hexdigest()!=expected:
            raise ValueError("字节版本变化，保留 .part 待核对")
        tmp.replace(path)
        write(path.with_name(path.name+".url"),url)
    except Exception as exc:
        entry["error"] = str(exc)[:260]
    with (WORK / "requests.jsonl").open("a", encoding="utf-8", newline="\n") as audit:
        audit.write(compact(entry) + "\n")
    return entry


def download(items):
    import requests
    with requests.Session() as session:
        for spec in items:
            path = WORK / spec["file"]
            out = fetch(spec["url"],path,session,spec.get("sha256"),spec.get("usno",False))
            print(spec["file"],out.get("status", "cache" if out.get("cached") else "error"),
                  out.get("error",out.get("bytes")),flush=True)
            if not out.get("cached"):
                time.sleep(.35)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("manifest", type=Path)
    args = parser.parse_args()
    download(read(args.manifest))
