"""为 Euraster 观测逐一匹配早期星表，任务输入不用 Gaia 的事后改订位置。"""
from collections import Counter,defaultdict
from datetime import date, timedelta
from itertools import islice
import re
import time
import argparse
from urllib.parse import urlencode
from astrobench.files import WORK, ROOT, put, records, file_hash, jsonl
from .acquire import fetch
from .occult import tabular

ORBIT_FILE = WORK/"orbits1998.tsv"
STAR_ROOT = WORK/"aststar"
EVENTS = WORK/"euraster.parsed.jsonl"
# 先按原查询年度查找。实际筛选使用下方逐星表核对的可用日期。
AVAILABLE = {
    "hip": "1998-01-01",
    "tycho97": "1998-01-01",
    "ppmn": "1992-01-01",
    "ppms": "1994-01-01",
    "tyc": "2000-03-01",
    "uc2": "2003-08-01",
    "uc3": "2009-10-01",
    "uc4": "2012-12-01",
    "urat": "2015-05-01",
}
CAT={
    "hip":("I/239/hip_main",1998,"HIP,RAICRS,DEICRS,pmRA,pmDE,MultFlag,CCDM,Plx"),
    "tyc":("I/259/tyc2",2001,"TYC1,TYC2,TYC3,RAmdeg,DEmdeg,pmRA,pmDE,pflag,HIP,CCDM"),
    "uc2":("I/289/out",2005,"2UCAC,RAJ2000,DEJ2000,pmRA,pmDE"),
    "uc3":("I/315/out",2010,"3UC,RAJ2000,DEJ2000,pmRA,pmDE"),
    "uc4":("I/322A/out",2014,"UCAC4,RAJ2000,DEJ2000,pmRA,pmDE"),
    "urat":("I/329/urat1",2016,"URAT1,RAICRS,DEICRS,Epoch,pmRA,pmDE"),
}
BASE="https://vizier.cfa.harvard.edu/viz-bin/asu-tsv?-source="


def identifier(label):
    s="".join(label.split()).upper()
    m=re.fullmatch(r"TYC(\d{1,4})-(\d{1,5})-(\d)",s)
    if m:
        return "tyc","-".join(str(int(x))for x in m.groups())
    m=re.fullmatch(r"HIP(\d+)",s)
    if m: return "hip",str(int(m[1]))
    m=re.fullmatch(r"(?:2UCAC|UCAC2)(\d+)",s)
    if m:return "uc2",m[1].zfill(8)
    m=re.fullmatch(r"(3UC|4UC|1UT)(\d{1,3})-(\d{1,6})",s)
    if m:
        code={"3UC":"uc3","4UC":"uc4","1UT":"urat"}[m[1]]
        return code,m[2].zfill(3)+"-"+m[3].zfill(6)
    return None,None


def historical_identifier(label,day):
    """依当时可用的版次取号。Tycho 初版和第二版用不同字段，不把晚版位置移到早期。"""
    code,key=identifier(label)
    when=date.fromisoformat(day)-timedelta(days=7)
    if code=="tyc" and when.isoformat()<AVAILABLE["tyc"]:
        return "tycho97",key
    ppm=re.fullmatch(r"PPM\s+(\d+)",label)
    if ppm:
        n=int(ppm[1])
        return ("ppmn" if n<=181731 else "ppms"),str(n)
    return code,key


def candidates():
    targets=defaultdict(set)
    for event in records(EVENTS):
        if "issue" in event: continue
        if not 0<int(event["number"])<=7316: continue
        key,value=identifier(event["star"])
        if not key or int(event["day"][:4])<max(1999,CAT[key][1]): continue
        if not any(x["code"]in ("O+","O-") and x["method"] in ("CCD","VID","VIS","PHM")
                   and x["datum"].startswith("W") and x["lat"]!=None for x in event["lines"]):
            continue
        targets[key].add(value)
    return targets


def query(code,section):
    table,_,fields=CAT[code]
    if code=="tyc":
        parts=[t.split("-")for t in section]
        # 一次查询得到二维约束的交集，随后在本地精确核对三段编号。
        filters="TYC1="+",".join(sorted({r[0]for r in parts}))+"&TYC2="+",".join(sorted({r[1]for r in parts}))
    elif code=="hip":
        filters="HIP="+",".join(section)
    else:
        filters=fields.split(",")[0]+"=%3C%3C,"+",".join(section)
    return BASE+table+"&-out="+fields+"&-out.max=unlimited&"+filters


def row_id(code,r):
    field=CAT[code][2].split(",")[0]
    if not r[field] or r[field]==field or set(r[field])=={"-"}:
        return None
    if code=="tyc":return "-".join(str(int(r[x]))for x in ("TYC1","TYC2","TYC3"))
    key=CAT[code][2].split(",")[0]
    if code=="hip": return str(int(r[key]))
    return r[key]


def batches(code,values):
    n=60 if code=="tyc" else 48
    vals=sorted(values)
    for i in range(0,len(vals),n):
        yield f"{code}_{i//n:03}.tsv",vals[i:i+n]


def ipac_query(ids):
    numbers=",".join(x.replace("-","") for x in sorted(ids))
    query_text=("SELECT urat1_id,ra,dec,epoch,pmr,pmd FROM urat1 WHERE urat1_id IN ("+
                numbers+") ORDER BY urat1_id")
    return "https://irsa.ipac.caltech.edu/TAP/sync?"+urlencode(
        dict(QUERY=query_text, LANG="ADQL", FORMAT="csv", REQUEST="doQuery"))


def irsa_rows(path):
    """IPAC URAT1 的标识为带区号乘 10^6 加区内编号。只作无损的标识键和列名映射。"""
    import csv
    from astrobench.files import digest
    with path.open("r",encoding="utf8",newline="") as fp:
        if fp.readline().strip().lower()!="urat1_id,ra,dec,epoch,pmr,pmd":
            raise ValueError("IRSA 列头异常")
        for line,raw in enumerate(fp,2):
            if not raw.strip():
                continue
            number,ra,dec,epoch,pmr,pmd=next(csv.reader([raw]))
            key=f"{int(number):09d}"
            if len(key)!=9:
                raise ValueError("URAT1 编号越界")
            row=dict(URAT1=key[:3]+"-"+key[3:],RAICRS=ra,DEICRS=dec,Epoch=epoch,
                     pmRA=pmr,pmDE=pmd)
            yield line,row,digest(raw.rstrip("\r\n"))


def additional_stars():
    """补取原查询未覆盖的早期公开年份与 WEB 记录。只看题面条件和报告种类。"""
    from research.euraster_parse import segments
    targets=defaultdict(set)
    for source in sorted(WORK.glob("eura[0-9][0-9].html")):
        for x in segments(source):
            if x.get("issue") or not "1998-07-14"<=x["day"]<"2019-01-01":
                continue
            if not 0<int(x["number"])<=7316 or int(x["number"])==719:
                continue
            code,key=identifier(x["star"])
            if not code or (date.fromisoformat(x["day"])-timedelta(days=7)).isoformat()<AVAILABLE[code]:
                continue
            if not any(row["code"] in ("O+","O-") and not row.get("remark") and
                       row["datum"] in ("WS","WW","W") and row["lat"] is not None and
                       row["method"] in ("CCD","VID","VIS","PHM","WEB") for row in x["lines"]):
                continue
            targets[code].add(key)
    for code in CAT:
        mask="urat_[0-9][0-9][0-9]_ipac.csv" if code=="urat" else code+"_[0-9][0-9][0-9].tsv"
        for source in sorted((STAR_ROOT/"data").glob(mask)):
            for _,r,_ in (irsa_rows(source) if code=="urat" else tabular(source)):
                targets[code].discard(row_id(code,r))
    return targets


def download(wanted,extra=False):
    import requests
    targets=additional_stars() if extra else candidates()
    print("targets",{k:len(v)for k,v in targets.items()},flush=True)
    with requests.Session() as session:
        for code in wanted:
            output={}
            for name,section in batches(code,targets[code]):
                if extra:
                    name=name.replace(code+"_",code+"_additional_")
                if code=="urat":
                    name=name.replace(".tsv","_ipac.csv")
                    url=ipac_query(section)
                else:
                    url=query(code,section)
                path=STAR_ROOT/"data"/name
                if path.exists() and path.with_name(name+".url").read_text(encoding="utf8").strip()!=url:
                    raise ValueError("原输入集合已变化，需冻结旧查询")
                result=fetch(url,path,session,read_timeout=180,max_bytes=96256)
                if not result.get("cached"):time.sleep(.8)
                if result.get("error"):
                    print(name,result.get("status"),"请求失败，保留供补取",flush=True)
                    continue
                found=set()
                for i,r,sha in (irsa_rows(path) if code=='urat' else tabular(path)):
                    k=row_id(code,r)
                    if k in section: found.add(k)
                output[name]={"needed":len(section),"received":len(found),"unmatched":sorted(set(section)-found)}
                if not found:
                    print(name,"无结果，请核对表结构与过滤条件",flush=True)
                    break
            print(code,len(output),sum(x["received"] for x in output.values()),flush=True)
            put(STAR_ROOT/(code+("_additional" if extra else "")+"_set.json"),output)


if __name__=="__main__":
    parser=argparse.ArgumentParser()
    parser.add_argument("tables",nargs="*",default=list(CAT))
    parser.add_argument("--additional",action="store_true")
    args=parser.parse_args()
    download(args.tables,args.additional)
