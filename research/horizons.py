"""历史证词的独立数值回算。仅请求已公开的历史站点，不提交现代观测位置和个体结果。"""
from datetime import datetime, timezone
import math
import csv
import zipfile
import time
from urllib.parse import urlencode
from astrobench.files import ROOT, RAW, WORK, FACTS, compact, digest, put, file_hash, jsonl, records, read
from research.acquire import fetch

BASE = "https://ssd.jpl.nasa.gov/api/horizons.api?"
LOG = ROOT / "evidence" / "horizons_requests.jsonl"


def jobs():
    for event in records(FACTS/"chronicle.jsonl"):
        jd = event["jdn"]
        for site in event["stations"]:
            field = f"{site['lon']},{site['lat']},0"
            for body in ("10","301"):
                params = dict(COMMAND=body,EPHEM_TYPE="OBSERVER",CENTER="coord@399",COORD_TYPE="GEODETIC",
                              SITE_COORD=field, START_TIME=f"JD{jd-1}.0", STOP_TIME=f"JD{jd+1}.0",
                              STEP_SIZE="10 m", QUANTITIES="2,4,13",ANG_FORMAT="DEG",CAL_FORMAT="JD",
                              CSV_FORMAT="YES",EXTRA_PREC="YES",OBJ_DATA="NO")
                url=BASE+"format=json&"+urlencode({k:"'"+v+"'" for k,v in params.items()},safe=",")
                filename=str(jd)+"_"+digest(field)[:10]+"_"+body+".json"
                yield dict(file="horizons/"+filename,url=url,body=body,station=site["name"],jdn=jd)


def series(obj):
    text=obj.get("result","")
    if "$$SOE" not in text or "$$EOE" not in text or "Ang-diam" not in text:
        raise ValueError(str(obj.get("error",text[-90:])))
    raw=text.split("$$SOE")[1].split("$$EOE")[0].strip()
    rows=[]
    for row in csv.reader(raw.splitlines()):
        jd,ra,dec,alt,diam=[float(row[i]) for i in (0,3,4,6,7)]
        rows.append((jd,ra,dec,alt,diam))
    if len(rows)!=289:
        raise ValueError(f"取到 {len(rows)} 行，期望 289")
    return rows


def obtain():
    import requests
    existing={x["file"]:x for x in records(LOG)} if LOG.exists() else {}
    with requests.Session() as session:
        for i,job in enumerate(jobs(),1):
            path=WORK/job["file"]
            if job["file"] in existing and path.exists():
                assert file_hash(path)==existing[job["file"]]["sha256"]
                continue
            status=fetch(job["url"],path,session)
            if status.get("error"):
                print(i,status["error"],flush=True)
                continue
            try:
                obj=read(path)
                table=series(obj)
                if not (table[0][0]==job["jdn"]-1 and table[-1][0]==job["jdn"]+1):
                    raise ValueError("星历起止不符")
                job.update(sha256=status["sha256"],accessed=status["accessed"],signature=obj["signature"],
                           numerical_sha256=digest(compact(table)))
                with LOG.open("a",encoding="utf-8",newline="\n") as f:
                    f.write(compact(job)+"\n")
                if i%10==0:
                    print("received",i,flush=True)
            except ValueError as exc:
                print(i,exc,flush=True)
            time.sleep(1)


def interpolate(values,index):
    """局部 6 点拉格朗日插值，先算站心日月方向余弦差，避开赤经 0 点。"""
    anchor=max(0,min(len(values)-6,math.floor(index)-2))
    t=index-anchor
    result=0
    for j in range(6):
        weight=math.prod((t-k)/(j-k) for k in range(6) if j!=k)
        result+=weight*values[anchor+j]
    return result


def direction(ra,dec):
    a,b=math.radians(ra),math.radians(dec)
    return math.cos(b)*math.cos(a),math.cos(b)*math.sin(a),math.sin(b)


def compare(sun,moon):
    data=[[] for _ in range(6)]
    for s,m in zip(sun,moon,strict=True):
        assert s[0]==m[0]
        a=direction(s[1],s[2])
        b=direction(m[1],m[2])
        diffs=[x-y for x,y in zip(a,b)]
        vals=diffs+[(m[4]-s[4])/2,s[3],s[4]/2]
        for arr,value in zip(data,vals):
            arr.append(value)

    def margin(i):
        dx,dy,dz,radius,alt,rs=[interpolate(a,i) for a in data]
        sep=2*math.degrees(math.asin(math.hypot(dx,dy,dz)/2))*3600
        return max(sep-radius, -(alt*3600+rs+34*60))
    minimum=min(range(len(sun)),key=margin)
    a,b=max(0,minimum-1.5),min(288,minimum+1.5)
    for _ in range(36):
        x,y=(a*2+b)/3,(a+b*2)/3
        if margin(x)<=margin(y):
            b=y
        else:
            a=x
    t=(a+b)/2
    return dict(margin_arcsec=round(margin(t),4), total=margin(t)<=0, jd_ut=round(sun[0][0]+t/144,8),
                alt_airless_deg=round(interpolate(data[4],t),4))


def audit():
    lookup={(x["jdn"],x["station"],x["body"]):x for x in records(LOG)}
    out=[]
    items=list(jobs())
    for x in items:
        if x["body"]!="10": continue
        tables={}
        for body in ("10","301"):
            record=lookup.get((x["jdn"],x["station"],body))
            if record:
                path=WORK/record["file"]
                assert file_hash(path)==record["sha256"]
                tables[body]=series(read(path))
        if len(tables)<2: continue
        result=compare(tables["10"],tables["301"])
        out.append(dict(jdn=x["jdn"],name=x["station"],**result))
    jsonl(ROOT/"evidence"/"horizons_geometry.jsonl",out)
    print("pairs",len(out),len(items)//2)
    if len(out)*2==len(items):
        with zipfile.ZipFile(RAW/"horizons.zip","w",compression=zipfile.ZIP_DEFLATED) as z:
            for job in sorted(items,key=lambda x:x["file"]):
                info=zipfile.ZipInfo(job["file"])
                z.writestr(info,(WORK/job["file"]).read_bytes(),compress_type=zipfile.ZIP_DEFLATED)


if __name__=="__main__":
    obtain()
    audit()
