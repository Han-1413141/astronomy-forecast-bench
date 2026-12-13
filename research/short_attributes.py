"""按小型 URL 映射轮询研究材料。所有响应留在本项目，逐件检查，拒绝大文件。"""
import sys
import time
from pathlib import Path
from astrobench.files import WORK,read
from research.acquire import fetch


def collect(batch):
    import requests
    if len(batch)>36:
        raise ValueError("请先分批")
    with requests.Session() as session:
        for name,url in batch.items():
            r=fetch(url,WORK/name,session,read_timeout=37,max_bytes=96256)
            print(name, r.get("status","缓存" if r.get("cached") else "连接失败"),r.get("bytes",0),
                  str(r.get("error",""))[:101],flush=True)
            if r.get("status")==429:
                break
            if not r.get("cached"):
                time.sleep(1.05)


if __name__=="__main__":
    path=Path(sys.argv[1]).resolve()
    if not path.is_relative_to(WORK.resolve()):
        raise ValueError("仅使用工作资料目录")
    collect(read(path))
