"""实测归一化通量的极小分钟。与早期论文的拟合时刻分层出卷。"""
from collections import Counter,defaultdict
from datetime import date,datetime,timedelta
import math
from statistics import median
import re
import zipfile

from astrobench.files import FACTS,ROOT,WORK,digest,put,jsonl,records
from .mutual_sites import dms

FOLDER=WORK/"mutual"


def site_table(year):
    by_code={}
    if year=="09":
        fn="lc09sites.txt"
        lines=(FOLDER/fn).read_text(encoding="latin-1").splitlines()
        for line,s in enumerate(lines,1):
            m=re.match(r"^([A-Za-z_0-9]{3}):?\s+.*?\s+(\d+ +\d+ +[\d.]+ +[EW]) +(\d+ +\d+ +[\d.]+ +[NS])",s)
            if m:
                by_code[m[1]]=dict(file=fn,line=line,position_hash=digest(s),lat=round(dms(m[3]),4),
                                  lon=round(dms(m[2]),4),station=m[1])
    elif year=="15":
        from bs4 import BeautifulSoup
        fn="phemu15-explan2_e.htm"
        text=BeautifulSoup((FOLDER/fn).read_bytes(),"lxml").select_one("pre").get_text()
        for line,s in enumerate(text.splitlines(),1):
            parts=s.split()
            if len(parts)<4 or len(parts[0])!=3:
                continue
            try:
                lon=float(parts[1])
                lat=float(parts[2])
            except ValueError:
                continue
            if -90<=lat<=90 and -180<=lon<=360:
                by_code[parts[0]]=dict(file=fn,line=line,position_hash=digest(s),lat=round(lat,4),
                                      lon=round((lon+180)%360-180,4),station=parts[0])
    return by_code


def solutions(year):
    lookup=defaultdict(list)
    if year=="09":
        fn="obs2009t6.txt"
        for i,s in enumerate((FOLDER/fn).read_text(encoding="latin-1").splitlines(),1):
            parts=s.split()
            if len(parts)<17 or parts[0]!='2009': continue
            day=date(*map(int,parts[:3]))
            record=dict(file=fn,line=i,sha256=digest(s),site=parts[4],event=parts[3].upper(),
                        day=day.isoformat(),q=parts[-2],model_floor=float(parts[-1]))
            lookup[(day.strftime("%Y%m%d"),parts[3],parts[4])].append(record)
    elif year=="15":
        from bs4 import BeautifulSoup
        fn="phemu15-astrom.html"
        pre=BeautifulSoup((FOLDER/fn).read_bytes(),"lxml").select_one("pre")
        for i,s in enumerate(pre.get_text().splitlines(),1):
            x=s.split()
            if len(x)<18 or not re.match(r"^E20\d{10}_",x[-1]): continue
            record=dict(file=fn,line=i,sha256=digest(s),site=x[0],event=x[1].upper(),
                        day=date(*map(int,x[2:5])).isoformat(),q=x[-3],model_floor=float(x[-2]))
            lookup[x[-1]].append(record)
    return lookup


def raw_minimum(points):
    """按 UTC 自然分钟分桶，全用实测值，要求最暗分钟可靠且对平移半分钟稳定。"""
    if len(points)<30:
        return "不足 30 个有效光度点",None
    points=sorted(points)
    def peak(offset):
        buckets=defaultdict(list)
        for sec,value in points:
            buckets[math.floor((sec-offset)/60)].append(value)
        eligible={k:median(f) for k,f in buckets.items() if len(f)>=3}
        if len(eligible)<5:
            return None
        minimum=min(eligible.values())
        candidates=[k for k,v in eligible.items() if v==minimum]
        if len(candidates)!=1:
            return None
        k=candidates[0]
        if not all(j in eligible for j in range(k-2,k+3)):
            return None
        return k*60+30+offset,minimum,len(buckets[k])
    center=peak(0)
    alternate=peak(30)
    if not center or not alternate:
        return "极小值不唯一或两侧缺有效分钟",None
    if abs(center[0]-alternate[0])>60:
        return "平移半分钟后极小值跳变",None
    # 不能只拍到一侧边缘。对外侧各 15% 测点估计背景和离散程度。
    wing=max(len(points)*15//100,4)
    shoulders=[[p[1] for p in side] for side in (points[:wing],points[-wing:])]
    levels=list(map(median,shoulders))
    noise=median([abs(x-l)for a,l in zip(shoulders,levels)for x in a])*1.4826
    contrast=min(levels)-center[1]
    if contrast < max(.015,2*noise):
        return "极小分钟相对两端的暗化未通过信噪筛选",None
    if min(center[0]-points[0][0],points[-1][0]-center[0])<150:
        return "极小分钟距采样边缘不足 150 秒",None
    return "",dict(seconds=center[0],minimum=center[1],inside_samples=center[2],
                   median_margin=round(contrast,7),edge_mad_sigma=round(noise,7),
                   offset_30_s=alternate[0],sample_count=len(points),
                   interval_s=[round(points[0][0],4),round(points[-1][0],4)])


def resolve_curve(year,fn,data,sites,lookup):
    # 第 1 列是从文件历日 UTC 零时起算的分钟，第 2 列是观测量。
    # 第 3 列仅用于验证列序及研究者对原始观测的质量标志，不参与真值定位。
    m=re.fullmatch(r"[GE](\d{8})(?:\d{4})?_([1-4][oe][1-4])_([A-Za-z0-9_-]+)\.(?:txt|dat)",fn)
    if not m:
        return "文件名或事件类型不明",None
    key=(m[1],m[2],m[3][:3]) if year=="09" else fn.removesuffix("_O-C.dat")
    possible=lookup.get(key,[])
    if not possible: return "缺正式双坐标解及光度质量标记",None
    points=[]
    modeled=[]
    for line in data.splitlines():
        fields=line.split()
        if len(fields)!=3: continue
        try:
            t,observed,model=map(float,fields)
        except ValueError:
            continue
        if all(map(math.isfinite,(t,observed,model))):
            points.append((60*t,observed))
            modeled.append(model)
    if not points: return "原始曲线无有效点",None
    # 归档解的 Smin 是连续模型最低值，离散采样允许小的采样差。
    choices=[r for r in possible if abs(min(modeled)-r["model_floor"])<=.003]
    if len(choices)!=1 or choices[0]["q"]!="0":
        return "未唯一匹配质量为零的正常观测解",None
    evidence=choices[0]
    code=evidence["site"]
    if code not in sites: return "台站代码未在同版站表唯一定位",None
    if m[2].upper()!=evidence["event"]: return "事件次序不一致",None
    reason,fact=raw_minimum(points)
    if reason: return reason,None
    instant=datetime.strptime(m[1],"%Y%m%d")+timedelta(seconds=fact["seconds"])
    day=instant.date().isoformat()
    if day!=evidence["day"]:
        return "历日有歧义，极小值与目录跨日",None
    pos=sites[code]
    return "",dict(utc=instant.isoformat()+"Z",day=day,event=evidence["event"],source="PHEMU"+year,
                   lat=pos["lat"],lon=pos["lon"],location_evidence=pos,curve_file="lc"+year+".zip",
                   curve=fn,curve_sha256=digest(data),photometry=fact,quality=evidence,
                   target="sampled_minute",split="test",tolerance_s=120,
                   group=f"Jupiter/{day}/"+evidence["event"])


def collect(year):
    sites=site_table(year)
    lookup=solutions(year)
    stats=Counter()
    with zipfile.ZipFile(FOLDER/f"lc{year}.zip") as z:
        for name in z.namelist():
            contents=z.read(name)
            reason,item=resolve_curve(year,name,contents,sites,lookup)
            if reason:
                yield dict(curve=name,curve_file=f"lc{year}.zip",curve_sha256=digest(contents),reason=reason)
            else:
                yield item


def choose(items,existing):
    from research.mutual_review import AMBIGUOUS, REASON
    groups=defaultdict(list)
    dropped=[]
    kept=[]
    for item in items:
        if "reason" in item: dropped.append(item)
        elif item["group"] in existing: dropped.append(dict(**item,reason="该事件已有论文测时"))
        else: groups[item["group"]].append(item)
    for group,cases in sorted(groups.items()):
        if group in AMBIGUOUS:
            dropped.extend(dict(**item,reason=REASON) for item in cases)
            continue
        times=[datetime.fromisoformat(x["utc"]) for x in cases]
        if (max(times)-min(times)).total_seconds()>120:
            dropped.extend(dict(**i,reason="各有效通道时刻极差超过 120 秒") for i in cases)
            continue
        # 优先用采样较充分的原始曲线，同分时由源文件名散列排序。
        cases.sort(key=lambda x:(-x["photometry"]["sample_count"],digest(x["curve"])))
        chosen=cases[0]
        chosen["other_confirmations"]=len(cases)-1
        kept.append(chosen)
        dropped.extend(dict(**item,reason="同次事件已有另一站或通道") for item in cases[1:])
    return kept,dropped


def main():
    used={x["group"] for x in records(FACTS/"mutual.jsonl")}
    kept=[]
    omitted=[]
    counts={}
    for year in ["09","15"]:
        good,bad=choose(collect(year),used)
        counts[year]=dict(accepted=len(good),examined=len(good)+len(bad),
                          omitted=Counter(x["reason"]for x in bad))
        kept.extend(good)
        omitted.extend(bad)
        used.update(x["group"]for x in good)
    print(counts)
    put(ROOT/"evidence/check_photometry.json",counts)
    jsonl(FACTS/"photometry.jsonl",kept)
    jsonl(ROOT/"evidence/candidates/photometry.jsonl",omitted)


if __name__=="__main__":
    main()
