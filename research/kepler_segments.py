"""用公开 Kepler Q16 FITS 原始测光复核覆盖与局部下降。每次只读明确字节区间。"""
import argparse
import gzip
from math import isfinite
from statistics import median
import time

from astrobench.files import WORK, compact, digest, put,read,records
from astrobench.packed import pack_rows
from .kepler_eb import VAULT, derive, fixed_file
from .tess_slices import range_get, store_segment, columns, array_header

FOLDER=WORK/"keb/sections"
CACHE=VAULT/"segments.jsonl.gz"
SIGNALS=("SAP_FLUX","PDCSAP_FLUX")
BJD0=54833


def link(kic):
    name=f"{kic:09d}"
    return ("https://stpubdata.s3.amazonaws.com/kepler/public/lightcurves/"
            f"{name[:4]}/{name}/kplr{name}-2013098041711_llc.fits")


def fetch(kic, key, start, size, session, etag=None, original=None):
    path=FOLDER/f"{kic}_{key}.gz"
    if path.exists() and path.with_suffix(".json").is_file():
        raw=gzip.decompress(path.read_bytes())
        meta=read(path.with_suffix(".json"))
    else:
        if session is None:
            raise FileNotFoundError(path)
        meta,raw=range_get(session,link(kic),start,start+size-1,etag)
        if original:
            if any(original[k]!=v for k,v in meta.items() if k!="timestamp"):
                raise ValueError("源档已变动")
            put(FOLDER/(path.stem+".recovered_"+digest(meta["timestamp"])[:12]+".json"),meta)
            meta["timestamp"]=original["timestamp"]
        store_segment(path,meta,raw)
        time.sleep(.9)
    assert len(raw)==size and digest(raw)==meta["sha256"] and meta["url"]==link(kic)
    assert (not etag or etag==meta["etag"]) and meta["etag"]
    assert meta["range"].startswith(f"bytes {start}-{start+size-1}/")
    rec=dict(**meta,bytes=size,file=path.relative_to(WORK).as_posix(),
             rights="Kepler Mission Data, NASA/STScI MAST，引用公开档案地址、访问日期和产品号，本地只保留小段。")
    if original:
        assert original==rec
    return rec,raw


def measure(points, col, period):
    # Kepler 长曝光会抹平窄食。只检查指定测时附近是否有真实点及下降，不用最低点取代文献中心。
    clean=[(t,r[col]) for t,r in points if r["SAP_QUALITY"]==0 and isfinite(r[col]) and r[col]>0]
    near=min(150,period*1440*.16)
    far=min(900,period*1440*.38)
    mid=[f for dt,f in clean if abs(dt)<=30]
    lower=[f for dt,f in clean if -far<=dt<-near]
    upper=[f for dt,f in clean if near<dt<=far]
    around=[(f,t) for t,f in clean if abs(t)<=max(near,30)]
    out=dict(col=col,valid=len(clean),near_center=len(mid),left=len(lower),right=len(upper))
    if not mid or not lower or not upper or not around:
        return dict(out,status="coverage")
    level=min(median(lower),median(upper))
    floor,offset=min(around)
    return dict(out,status="dip" if median(mid)<level else "none",
                near_fraction=round(1-median(mid)/level,7),lowest_fraction=round(1-floor/level,7),
                minimum_offset_minutes=round(offset,4))


def sample(kic, center, period, session=None, original=None):
    original=original or {}
    hdr,raw=fetch(kic,"header",0,23040,session,original=original.get("header"))
    h,offset=array_header(raw,"KEPLERID")
    assert int(h["QUARTER"])==16 and int(h["KEPLERID"])==kic
    assert h["TIMESYS"]=="TDB" and int(h["BJDREFI"])==2454833 and float(h["BJDREFF"])==0
    dt=float(h["TIMEDEL"])
    assert abs(dt*1440-29.4244)<.001
    row_width=int(h["NAXIS1"])
    total=int(h["NAXIS2"])
    assert row_width==100 and total==4203
    converters=columns(h)
    projected=round((center-BJD0-float(h["TSTART"]))/dt)
    low,high=projected-36,projected+37
    assert low>0 and high<=total
    info,body=fetch(kic,f"{low+1}_{high}",offset+low*row_width,row_width*(high-low),session,
                    hdr["etag"],original.get("slice"))
    valid=[]
    for j in range(high-low):
        values={}
        for col in ("TIME","SAP_QUALITY","CADENCENO",*SIGNALS):
            at,fmt=converters[col]
            values[col]=fmt.unpack_from(body,j*row_width+at)[0]
        if isfinite(values["TIME"]):
            valid.append(((values["TIME"]+BJD0-center)*1440,values))
    assert any(abs(t)<20 for t,r in valid)
    return dict(header=hdr,slice=info,first=low+1,last=high,timesys=h["TIMESYS"],origin=2454833,
                step_days=h["TIMEDEL"],series=[measure(valid,col,period) for col in SIGNALS])


def design(chosen, omitted):
    selections={}
    def choose(row,label):
        value=selections.setdefault(row["kic"],dict(kic=row["kic"],why=[],period=row["prior"]["period"],
                                    source=row["after"]["source"],center=row["after"]["mid"]))
        value["why"].append(label)
    for role,stride in (("Conroy",100),("Gies15",15)):
        subset=[r for r in chosen if r["after"]["author"]==role]
        for x in sorted(subset,key=lambda r:r["kic"])[::stride]:
            choose(x,"index_"+role)
    ordered=sorted([r for r in chosen if r["after"]["author"]=="Conroy"],
                   key=lambda r:(float(r["after"]["observed_minus_computed_s"]),r["kic"]))
    for x in ordered[:2]+ordered[-2:]:
        choose(x,"extreme_interior")
    for s in ("-1439.770","1319.760"):
        examples=[x for x in omitted if x.get("after",{}).get("observed_minus_computed_s")==s]
        choose(min(examples,key=lambda r:r["kic"]),"at_limit")
    for x in omitted:
        if x["kic"]==9851944:
            choose(x,"disagree")
    return list(selections.values())


def run(begin, n,restore=None):
    import requests
    if restore:
        data=[r for r in records(CACHE) if r["kic"]==restore]
        if len(data)!=1:
            raise ValueError("未登记")
    else:
        chosen, excluded, *_ = derive()
        data=design(chosen,excluded)
        print("抽读位置",len(data))
        data=data[begin:begin+n]
    with requests.Session() as session:
        for x in data:
            try:
                obs=sample(x["kic"],float(x["center"]),float(x["period"]),session,x.get("product"))
                print(x["kic"],x["why"],[(y["status"],y.get("minimum_offset_minutes")) for y in obs["series"]])
            except (ValueError, OSError, AssertionError, KeyError) as error:
                print(x["kic"],repr(error)[:160])
                if str(error).startswith("429"):
                    break


def audit(chosen,omitted):
    manifest=[]
    for item in design(chosen,omitted):
        obs=sample(item["kic"],float(item["center"]),float(item["period"]))
        manifest.append(dict(**item,product=obs))
    return manifest


if __name__=="__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("begin",type=int,nargs="?",default=0)
    parser.add_argument("count",type=int,nargs="?",default=1,choices=[1,2,3,4])
    parser.add_argument("--restore-kic",type=int)
    args=parser.parse_args()
    run(args.begin,args.count,args.restore_kic)
