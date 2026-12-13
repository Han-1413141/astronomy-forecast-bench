"""以 IRSA 的 UCAC4 原编号核对 CDS 表与双星标志。每次最多 90 个编号。"""
from urllib.parse import urlencode
from datetime import date, timedelta
import argparse
import time
import csv

from astrobench.files import WORK, digest, compact, put, ROOT
from research.asteroid_stars import STAR_ROOT, identifier, AVAILABLE, row_id
from research.euraster_parse import segments
from research.occult import tabular
from research.acquire import fetch

FOLDER=STAR_ROOT/"ucac_check"
EXTRA=STAR_ROOT/"early/ipac4.csv"


def existing():
    keys={}
    for path in sorted((STAR_ROOT/"data").glob("uc4_*.tsv")):
        for n,r,sha in tabular(path):
            code=row_id("uc4",r)
            if code and r["pmRA"] and r["pmDE"]:
                keys[code]=r
    return keys


def read_ipac(path):
    with path.open(encoding="utf8",newline="") as fp:
        columns=fp.readline().strip().lower().split(",")
        if not {"ucac4_id","rac","spd","pmrac","pmdc","dsf"}.issubset(columns):
            raise ValueError("IRSA UCAC4 列名不全")
        for n,raw in enumerate(fp,2):
            fields=next(csv.reader([raw]))
            r=dict(zip(columns,fields,strict=True))
            ident=f"{int(r['ucac4_id']):09d}"
            code=ident[:3]+"-"+ident[3:]
            r["position"]=dict(ra_deg=int(r["rac"])/3.6e6,dec_deg=int(r["spd"])/3.6e6-90.,
                               epoch_jy=2000.,pm_ra_star=float(r["pmrac"]),pm_dec=float(r["pmdc"]))
            r["ref"]=dict(file=path.relative_to(WORK).as_posix(),row=n,sha256=digest(raw.rstrip("\r\n")),
                          catalog="IRSA/ucac4_sources",key=code,available_by=AVAILABLE["uc4"])
            yield code,r


def targets():
    from research.asteroid import station_issue
    known=existing()
    already={code for code,r in read_ipac(EXTRA)}
    wanted=set()
    for source in sorted(WORK.glob("eura[0-9][0-9].html")):
        for e in segments(source):
            if e.get("issue") or e["day"]>"2018-12-31":
                continue
            if not 0<int(e["number"])<=7316 or int(e["number"])==719:
                continue
            if (date.fromisoformat(e["day"])-timedelta(days=7)).isoformat()<AVAILABLE["uc4"]:
                continue
            code,key=identifier(e["star"])
            if code!="uc4" or key not in known or key in already:continue
            star=dict(dec_deg=float(known[key]["DEJ2000"]))
            if any(not station_issue(s,star) for s in e["lines"]):
                wanted.add(key)
    return sorted(wanted)


def ipac_filter(keys):
    ids=",".join(k.replace("-","") for k in keys)
    query=("SELECT ucac4_id,rac,spd,pmrac,pmdc,dsf FROM ucac4_sources WHERE ucac4_id IN ("+
           ids+") ORDER BY ucac4_id")
    return "https://irsa.ipac.caltech.edu/TAP/sync?"+urlencode(dict(
        QUERY=query,LANG="ADQL",FORMAT="csv",REQUEST="doQuery"))


def download():
    import requests
    wanted=targets()
    print("待核对",len(wanted),flush=True)
    with requests.Session() as session:
        for i in range(0,len(wanted),90):
            batch=wanted[i:i+90]
            path=FOLDER/f"{i//90:03d}.csv"
            rec=fetch(ipac_filter(batch),path,session,read_timeout=60,max_bytes=10000)
            if rec.get("error"):
                print(path.name,rec.get("status"),str(rec["error"])[:72],flush=True)
                if rec.get("status")==429:break
                continue
            received={k for k,r in read_ipac(path)}
            print(path.name,len(received),sorted(set(batch)-received)[:3],flush=True)
            if not rec.get("cached"):time.sleep(1.5)


def lookup():
    result={}
    for p in [EXTRA,*sorted(FOLDER.glob("*.csv"))]:
        for k,r in read_ipac(p):
            if k in result:
                raise ValueError("UCAC4 跨批重复 "+k)
            result[k]=r
    return result


def agrees(pos, other):
    return (abs(pos["ra_deg"]-other["ra_deg"])<=0.00000025
        and abs(pos["dec_deg"]-other["dec_deg"])<=0.00000025
        and abs(pos["pm_ra_star"]-other["pm_ra_star"])<0.01
        and abs(pos["pm_dec"]-other["pm_dec"])<0.01)


def comparison():
    data=lookup()
    known=existing()
    from research.asteroid import catalog_position
    overlap=set(data)&set(known)
    conflicts=sorted(k for k in overlap if not agrees(catalog_position("uc4",known[k]),data[k]["position"]))
    stats=dict(irsa=len(data),common=len(overlap),new=len(data)-len(overlap),conflicts=conflicts,
               flagged=sum(int(r["dsf"])!=0 for r in data.values()))
    put(ROOT/"evidence"/"ucac_check.json",stats)
    print(compact(stats)[:430])


if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--download",action="store_true")
    args=p.parse_args()
    if args.download:
        download()
    comparison()
