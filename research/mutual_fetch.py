"""只请求天体力学机构目录列出的原始测光文本。逐件记录私有原件 URL、访问时刻及散列。"""
import re
from urllib.parse import urljoin
from astrobench.files import WORK,put
from .acquire import download

DIRECTORIES={
    "sat95.html":("sat95",r"d[A-Za-z0-9_+-]+\.[a-zA-Z0-9]{3}$"),
    "sat09.html":("sat09",r"2[0-9]{7}_[1-8][eo][1-8]_[a-zA-Z0-9_]+\.(txt|dat)$"),
    "lc79.html":("j79",r"197[39]-\d\d-\d\d-[a-zA-Z0-9_-]+\.txt$"),
    "ura07.html":("u07",r"G2[0-9]{7}_[1-5][eo][1-5]_[a-zA-Z0-9_]+\.txt$"),
    "phemu21cat.html":("j21",r"2021-\d\d-\d\d_[1-4][eo][1-4]_[a-zA-Z0-9_]+\.dat$")}


def entries():
    from bs4 import BeautifulSoup
    for key,(code,pattern) in DIRECTORIES.items():
        path=WORK/"mutual"/key
        base=path.with_name(key+".url").read_text(encoding="utf8").strip()
        body=BeautifulSoup(path.read_bytes(),"lxml")
        for a in body.select("a[href]"):
            name=a["href"]
            if re.fullmatch(pattern,name,re.I):
                yield dict(url=urljoin(base,name),file="mutual/"+code+"/"+name)


if __name__=="__main__":
    rows=list(entries())
    print(len(rows),flush=True)
    put(WORK/"extra_curves.json",rows)
    download(rows)
