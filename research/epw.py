"""Exoplanet Watch。仅供本地测评，一颗宿主只取一次，按原始曲线核对时标与覆盖。"""
import argparse
import csv
import json
import re
import statistics
import time
from collections import Counter, defaultdict
from datetime import date
from decimal import Decimal as D
from pathlib import Path

from astrobench.files import WORK, FACTS, ROOT, compact, digest, file_hash, records, jsonl, put, read
from research.acquire import fetch
from research.tess import ORIGIN, published

FILE = WORK/"epw_all.json"
ARCHIVE = "https://epw.ipac.caltech.edu/results/datasets/"
DATES = [f"{year}-{month}-01" for year in range(2010,2026) for month in ("01","07")]
SHARED = {"TrES-2","TrES-2A","HAT-P-7","HAT-P-07","HAT-P-11","KOI-13","Kepler-13A"}


def targets():
    """按照归档版 JSON 的目标层缩进分块。去掉的只有对象间的逗号。"""
    block=[]
    count=0
    with FILE.open(encoding="utf8") as stream:
        for n,line in enumerate(stream,1):
            if line.startswith("        {"):
                if block: raise ValueError("外层对象缩进已变动")
                first=n
                block.append(line)
            elif block:
                block.append(line)
                if line.startswith("        }"):
                    data=json.loads("".join(block).rstrip(", \n"))
                    if "identifier" not in data or "observations" not in data:
                        raise ValueError("目标对象结构变化")
                    count+=1
                    yield first,n,data
                    block=[]
    if count!=382 or block: raise ValueError("归档版目标计数变化，须重新登记快照")


def prior_map():
    excluded={x["host"] for x in records(FACTS/"tess.jsonl")}
    relevant={x["name"] for _,_,x in targets()}
    ids=defaultdict(set)
    with (WORK/"nasa_ps.csv").open(encoding="utf8",newline="") as stream:
        for row in csv.DictReader(stream):
            if row["pl_name"] in relevant and re.fullmatch(r"TIC [1-9][0-9]*",row["tic_id"]):
                ids[row["pl_name"]].add(row["tic_id"][4:])
    prior,_=published({tic for values in ids.values() for tic in values})
    return ids,prior,excluded


def obs_candidates(meta, tic, priors):
    """只按天体名称、事前参数、文献时序、测量质量及日期顺序筛选。"""
    planet=meta["name"]
    earlier=[x for x in priors if x["planet"]==planet]
    ep=meta["ephemeris"]
    if not earlier or not ep or "datasets" not in ep:
        return
    source=ep["datasets"]
    eligible=[]
    for r in meta["observations"]:
        code=r["identifier"]
        if not r.get("data_flag_ephemeris") or source.count(code)!=1: continue
        n=source.index(code)
        if ep["sources"][n]!="AAVSO" or not re.fullmatch(r"\d+",code):
            continue
        p,r_err=r["parameters"],r["errors"]
        mid=D(p["Tc"])
        sigma=D(r_err["Tc"])
        if (D(ep["Tcs"][n])!=mid or D(ep["Tcs_err"][n])!=sigma
            or not 0<sigma*1440<=5 or not 0<D(p["Rp/R*"])<1
            or not 0<D(r_err["Rp/R*"])<=D(p["Rp/R*"])/3
            or not 0<D(p["duration"])<D(p["Period"])/2):
            continue
        eligible.append((mid,code,r,n))
    for mid,code,r,n in sorted(eligible):
        # 每次观测取至少 90 日前的最近半年界。早期参数不按遇到的误差做筛选。
        for cutoff in reversed(DATES):
            cut=D((date.fromisoformat(cutoff)-date(2000,1,1)).days)+D("2451544.5")
            if cut+90>mid: continue
            options=[x for x in earlier if x["prior_release"]<cutoff
                    and x["prior_pubdate"]<cutoff[:7] and x["epoch"]<cut-2]
            if not options: break
            a=min(options,key=lambda x:(-int(x["prior_pubdate"].replace("-","")),
                                        x["errors"][1],x["errors"][0],x["ads"],x["prior_sha256"]))
            period=a["period"]
            epoch=a["epoch"]+a["offset"]/86400
            # 用发布表中已给的整数轨次核对端点，通过长期解验证整数对应。
            fit_p=D(ep["Period"])
            fit_epoch=D(ep["Tc"])
            phase=(fit_epoch-epoch)/fit_p
            catalog_cycle=D(ep["epochs"][n])
            if (catalog_cycle!=int(catalog_cycle) or abs(phase-round(phase))>D(".1")
                    or abs(period/fit_p-1)>D(".01")
                    or abs((mid-fit_epoch)/fit_p-catalog_cycle)>D(".1")):
                break
            cycle=round(phase)+int(catalog_cycle)
            if cycle<1 or epoch+cycle*period<cut+7: break
            nominal=meta["identifier"]+"/data_"+code+"_"+meta["identifier"]+".json"
            if (not re.fullmatch(r"[a-zA-Z0-9_.+-]+/data_[a-zA-Z0-9_.+-]+\.json", nominal)
                    or ".." in nominal or not r["files"]["file_data_json"].endswith("/"+nominal)):
                break
            public_prior=dict(epoch=round(float(epoch-ORIGIN),9),origin_bjd=ORIGIN,cutoff=float(cut-ORIGIN),
                              period=float(period),uncertainty_epoch=float(a["errors"][0]),
                              uncertainty_period=float(a["errors"][1]),platform="地面测光网络（以太阳系质心时刻统一归算）")
            secret={k:v for k,v in a.items() if k not in ("epoch","offset","period","errors")}
            yield dict(source="EPW",split="holdout",host=tic,signal=planet,group="TIC/"+tic,
                       prior=public_prior,**secret,original_epoch=str(a["epoch"]),original_period=str(period),
                       origin_correction_s=str(a["offset"]),cutoff_calendar=cutoff,cycle=cycle,catalog_cycle=int(catalog_cycle),
                       observer_block=digest("epw/"+r["obscode"]["id"])[:18],curve_file="epw/"+nominal,curve_url=ARCHIVE+nominal,
                       measurement_sha256=digest(compact(r)),measurement_id=code,ephemeris_index=n,
                       duration_day=p_duration(r),mid=float(mid-ORIGIN),uncertainty_min=float(D(r["errors"]["Tc"])*1440),
                       stratum="P<5d" if period<5 else "P>=5d",tolerance_minutes=10)
            break


def p_duration(row):
    return float(row["parameters"]["duration"])


def candidates():
    ids,prior,excluded=prior_map()
    for n1,n2,meta in targets():
        name=meta["name"]
        entry=dict(planet=name,host_name=meta["host"],target_id=meta["identifier"],
                   source_lines=[n1,n2],records=len(meta["observations"]))
        if name.startswith(("Kepler","KOI-")) or meta["host"] in SHARED:
            yield entry,[],"同一开普勒宿主或身份尚未排除"
        elif len(ids[name])!=1:
            yield entry,[],"没有唯一同名可核的 TIC 宿主"
        else:
            tic=next(iter(ids[name]))
            if tic in excluded:
                yield entry,[],"已收 TESS 的同一 TIC"
                continue
            options=list(obs_candidates(meta,tic,prior[tic]))
            yield entry,options,"未找到符合精度、时标、发布及轨次条件的先验与单次观测" if not options else ""


def check_curve(obs):
    p=WORK/obs["curve_file"]
    if not p.exists(): return "未取得对应测光原表",{}
    data=read(p)
    if not data or data[0][:4]!=["BJD_TDB","RNFLUX","ERROR","AIRMASS"]:
        return "原表时标或列序不一致",{}
    values=[]
    center=obs["mid"]+ORIGIN
    dur=obs["duration_day"]
    for r in data[1:]:
        try:
            t,f,e,air=map(float,r[:4])
            if (0<f<5 and 0<e<1 and 0<air<20):
                values.append(((t-center)/dur,f))
        except (ValueError,TypeError):
            continue
    core=[f for x,f in values if abs(x)<=.30]
    pre=[f for x,f in values if -.95<=x<-.54]
    post=[f for x,f in values if .54<x<=.95]
    proof=dict(sha256=file_hash(p),n=len(values),n_pre=len(pre),n_core=len(core),n_post=len(post))
    if len(values)<30 or min(len(pre),len(post),len(core))<5:
        return "同次测量中心及两侧的测光点不足",proof
    left,dim,right=map(statistics.median,(pre,core,post))
    proof.update(pre=left,core=dim,post=right)
    if dim>=min(left,right):
        return "原始归一化光度没有确认中部暗化",proof
    return "",proof


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--fetch",action="store_true")
    parser.add_argument("--preview",action="store_true")
    args=parser.parse_args()
    if args.preview:
        c=Counter()
        n=0
        for entry,options,reason in candidates():
            c[reason or "进入实测原表复核"]+=1
            n+=len(options)
        print(c,"eligible records",n)
        return
    import requests
    chosen=[]
    omitted=[]
    hosts=set()
    with requests.Session() as session:
        for entry,options,reason in candidates():
            if not reason and options[0]["host"] in hosts:
                reason="同一 TIC 已取其他行星"
            if reason:
                omitted.append(dict(**entry,reason=reason))
                continue
            failures=[]
            for trial in options:
                if args.fetch and not (WORK/trial["curve_file"]).is_file():
                    result=fetch(trial["curve_url"],WORK/trial["curve_file"],session)
                    print(trial["measurement_id"],result.get("status"),flush=True)
                    if result.get("status")==429: raise RuntimeError("服务端请求降低频率")
                    time.sleep(.38)
                error,proof=check_curve(trial)
                if error:
                    failures.append(dict(id=trial["measurement_id"],reason=error,proof=proof,file=trial["curve_file"]))
                    continue
                chosen.append({**entry,**trial,"photometry":proof,"earlier_rejections":failures})
                hosts.add(trial["host"])
                break
            else:
                omitted.append(dict(**entry,reason="原始测光复核未通过",rejected=failures))
    assert len(chosen)+len(omitted)==382 and len(chosen)==len(hosts)
    stats=dict(events=len(chosen),targets=382,source_sha256=file_hash(FILE),
               omitted=Counter(x["reason"]for x in omitted),observers=len({x["observer_block"]for x in chosen}))
    print(stats,flush=True)
    jsonl(FACTS/"epw.jsonl",chosen)
    jsonl(ROOT/"evidence/candidates/epw.jsonl",omitted)
    put(ROOT/"evidence/check_epw.json",stats)

if __name__=="__main__":
    main()
