"""核对 I/245 编目历元。仅取与星表有关的天体轨道，不查询任何受试场次。"""
from urllib.parse import urlencode
from datetime import date
import csv
import argparse
import re
import time

from astrobench.files import ROOT,WORK,file_hash,read,put
from research.acquire import fetch
from research.occult import tabular

STARS=[1,2,3,4,10,135,1000,2345,4086,7200]
CHECK=WORK/"epoch"
DAYS=(2450966.5,2451000.5)


def url(number):
    params=dict(COMMAND=str(number)+";",EPHEM_TYPE="ELEMENTS",CENTER="500@10",REF_PLANE="ECLIPTIC",
                OUT_UNITS="AU-D",REF_SYSTEM="ICRF",CSV_FORMAT="YES",OBJ_DATA="NO")
    data={k:"'"+v+"'"for k,v in params.items()}
    data["TLIST"]=",".join("'"+str(jd)+"'"for jd in DAYS)
    return "https://ssd.jpl.nasa.gov/api/horizons.api?format=json&"+urlencode(data)


def collect(numbers):
    import requests
    with requests.Session()as session:
        for number in numbers:
            p=CHECK/f"{number}.json"
            result=fetch(url(number),p,session)
            if result.get("error"):
                print(number,result["error"][:93])
                if result.get("status")==429:break
                continue
            data=read(p)
            if data.get("error") or "$$SOE" not in data.get("result",""):
                print(number,str(data.get("error",data.get("result")))[:160])
                break
            print(number,p.stat().st_size,flush=True)
            if not result.get("cached"):time.sleep(.6)


def angular_diff(x,y):
    return abs((x-y+180)%360-180)


def compare():
    checks=[]
    for n,row,sha in tabular(WORK/"orbits1998.tsv"):
        number=int(row["Planet"])
        if number not in STARS:continue
        p=CHECK/f"{number}.json"
        if not p.is_file():continue
        result=read(p)["result"]
        name=re.search(r"Target body name:\s*([^\n]+)",result)
        if not name or name[1].split()[0]!=str(number):
            raise ValueError("天体未匹配 "+str(number))
        raw=result.split("$$SOE")[1].split("$$EOE")[0].strip()
        test=[]
        for r in csv.reader(raw.splitlines()):
            # 两历元环回比较。MA 为平近点角，OM 为升交点黄经，W 为近心点幅角。
            if not r:continue
            jd=float(r[0])
            if jd not in DAYS:raise ValueError(r)
            ma,om,w=map(float,[r[9],r[5],r[6]])
            error_ma=angular_diff(float(row["M"]),ma)
            error_lambda=angular_diff(sum(float(row[k])for k in ("M","Node","omega")),ma+om+w)
            test.append(dict(jd=jd,date=r[1].strip(),residual_ma_deg=round(error_ma,8),
                             residual_mean_longitude_deg=round(error_lambda,8)))
        assert len(test)==2
        checks.append(dict(planet=number,name=name[1].strip(),original_epoch=row["Ep"],row=n,row_sha256=sha,
                           lookup_sha256=file_hash(p),reference="epoch/"+p.name,epochs=test))
    if checks:
        print("差值",[(s['planet'],[round(x['residual_mean_longitude_deg'],4) for x in s['epochs']])for s in checks])
        put(ROOT/"evidence/epoch_comparison.json",checks)


if __name__=="__main__":
    cli=argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--fetch",action="store_true")
    cli.add_argument("--limit",type=int,default=len(STARS))
    args=cli.parse_args()
    if args.fetch:collect(STARS[:args.limit])
    compare()
