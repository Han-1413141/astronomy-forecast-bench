"""按年读取日本国立天文台历日。每批小量串行，校验后归档，断点恢复。"""
import argparse
from datetime import datetime,timezone
from html import unescape
import json
import os
import re
import time
from zipfile import ZipFile, ZIP_DEFLATED

from astrobench.files import ROOT,WORK,RAW,compact,digest,put,read,records,file_hash
from astrobench.storage import check_room
from astrobench.packed import pack_rows

ARCHIVE=RAW/"koyomi"
VAULT=ROOT/"koyomi/private"
BASE=WORK/"jpbook"
PROTOCOL=ROOT/"research/koyomi_plan.md"
SITE="https://eco.mtk.nao.ac.jp/"
DB=SITE+"cgi-bin/koyomi/caldb_s.cgi"
RIGHTS="(C) NAOJ，日本国立天文台暦計算室。按 2026-12-09 站点使用规定保留网页原件、出处和链接。"
RULES=SITE+"koyomi/site/"
ZONE=timezone.utc
LIMIT=32768


def selection():
    offsets=sorted(range(1,19),key=lambda n:digest("japan-control-1/"+str(n)))
    plans=[]
    for cycle,first in enumerate(range(784,1469,19)):
        for cohort,year in (("sequence",first),("control",first+offsets[cycle%18])):
            plans.append(dict(year=year,block=cycle,cohort=cohort))
    assert len(plans)==len({r["year"] for r in plans})==74
    return plans


def origin(year):
    return DB+f"?gengo=a000&year={year}&month=0&jg=2"


def months(raw, year):
    doc=raw.decode("euc-jp")
    head=re.search(r'<table\b[^>]*class="result"[^>]*>(.*?)</table>',doc,re.S)
    if not head:
        raise ValueError("没有历日表")
    rows=[]
    for match in re.finditer(r'<tr[^>]*>(.*?)</tr>',head[1],re.S):
        parsed=re.findall(r"<td[^>]*>(.*?)</td>",match[1],re.S)
        if not parsed:
            continue
        values=[" ".join(unescape(re.sub(r"<[^>]+>","",x)).split()) for x in parsed]
        if len(values)!=9 or not re.match(r"\d+/\d{2}/\d{2}$",values[0]):
            raise ValueError(("月表行有异",values[:3]))
        target=re.search(r'(\d\d)月01日',values[1])
        if not target or not values[2].isdigit() or int(values[2])!=year+660:
            raise ValueError((year,values[:3]))
        rows.append(dict(date=values[0],local=values[1],day_name=values[5],number=int(target[1]),
                         leap="閏"in values[1],size=values[6],terms=values[7:],row=len(rows)+1,
                         sha256=digest(match[0].encode("euc-jp"))))
    if len(rows) not in (12,13) or [x["number"]for x in rows if not x["leap"]]!=list(range(1,13)):
        raise ValueError(("年表月数不完整",year,len(rows)))
    return rows


def group_for(rank):
    return ARCHIVE/f"part{rank//10+1:02d}.zip"


def names(y):
    return f"jpbook/yr{y:04d}.html",f"receipt/{y:04d}.json"


def read_cached(rank,year):
    path=group_for(rank)
    k,j=names(year)
    with ZipFile(path)as z:
        assert z.namelist().count(k)==1 and z.namelist().count(j)==1
        data=z.read(k)
        rec=json.loads(z.read(j))
    assert digest(data)==rec["sha256"] and len(data)==rec["bytes"] and rec["url"]==origin(year)
    assert rec["file"]==rec["member"]==k
    return rec,data


def append(path,key,data,receipt,meta):
    check_room()
    path.parent.mkdir(exist_ok=True,parents=True)
    staging=path.with_suffix(".writing")
    if staging.exists():
        raise FileExistsError(staging)
    with ZipFile(staging,mode="x",compression=ZIP_DEFLATED,compresslevel=5) as new:
        if path.exists():
            with ZipFile(path) as old:
                for name in old.namelist():
                    if name in (key,receipt):
                        raise ValueError("禁止覆盖已有证据")
                    new.writestr(old.getinfo(name),old.read(name))
        new.writestr(key,data)
        new.writestr(receipt,compact(meta).encode("utf8"))
    with ZipFile(staging) as check:
        assert check.testzip() is None and digest(check.read(key))==meta["sha256"]
    staging.replace(path)


def acquire(begin,count):
    import requests
    plans=selection()
    local={}
    for r in records(WORK/"requests.jsonl"):
        if r.get("file","").startswith("jpbook/yr") and r.get("sha256") and not r.get("error"):
            local[r["file"]]=r
    last=0.
    with requests.Session() as session:
        for rank in range(begin,min(len(plans),begin+count)):
            plan=plans[rank]
            y=plan["year"]
            key,receipt=names(y)
            path=group_for(rank)
            if path.exists():
                with ZipFile(path) as z:
                    exists=key in z.namelist()
                if exists:
                    read_cached(rank,y)
                    continue
            url=origin(y)
            if key in local:
                data=(WORK/key).read_bytes()
                assert digest(data)==local[key]["sha256"] and url==local[key]["url"]
                accessed=local[key]["accessed"]
            else:
                gap=3.5-(time.monotonic()-last)
                if gap>0:
                    time.sleep(gap)
                check_room()
                with session.get(url,stream=True,headers={"Accept-Encoding":"identity"},timeout=(5,15)) as res:
                    if res.status_code!=200 or not res.url.startswith(DB):
                        raise ValueError((y,res.status_code))
                    data=res.raw.read(LIMIT+1)
                    if not 0<len(data)<=LIMIT:
                        raise ValueError("响应长度超出年度小表范围")
                accessed=datetime.now(ZONE).isoformat()
                last=time.monotonic()
            parsed=months(data,y)
            meta=dict(file=key,family="NAOJ-calendar",work="暦月・節月データベース",url=url,member=key,
                      archive=path.relative_to(ROOT).as_posix(),sha256=digest(data),bytes=len(data),accessed=accessed,
                      rights=RIGHTS,terms=RULES)
            append(path,key,data,receipt,meta)
            print(rank,y,len(parsed),flush=True)


if __name__=="__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("begin",type=int)
    parser.add_argument("count",type=int,choices=range(1,9))
    a=parser.parse_args()
    acquire(a.begin,a.count)
