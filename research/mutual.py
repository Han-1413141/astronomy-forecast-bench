"""从 IMCCE/NSDB 光度观测表和独立归档光变曲线取木卫互掩互食实测时刻。"""
from collections import Counter, defaultdict
from datetime import date, datetime, timedelta
from statistics import median
from pathlib import Path
import math
import re
import zipfile
import hashlib

from astrobench.files import WORK, FACTS, ROOT, compact, digest, jsonl, put, file_hash
from .occult import tabular
from .mutual_sites import resolve

FOLDER=WORK/"mutual"
MONTHS={v:i+1 for i,v in enumerate("JAN FEB MAR APR MAY JUN JUL AUG SEP OCT NOV DEC".split())}
SOURCE={"85":"phemu85-data.txt","91":"phemu91.data.txt","97":"data1-phemu97.txt","03":"tables-catal-phemu03.pdf"}
CAMPAIGN={"85":"PHEMU85","91":"PHEMU91","97":"PHEMU97","03":"PHEMU03"}
# 由表中的台址代码与原光变曲线标题对读。不同观测站即使时间相同也不相互代替。
ALIASES={
    "BARCE":"BARCELON", "BORDO":"BORDEAUX","BRASO":"BRESIL BRASOPOLIS","BUCAR":"BUCAREST",
    "BUCHARES":"BUCHAREST","BUCHAREST":"BUCAREST","CATAN":"CATANE CATANIA",
    "CATANIA":"CATANE CATANIA", "CERGA":"GRASSE", "GRANA":"GRENADE", "LAPRI":"LAPRIMAUD",
    "MOLET":"MOLLET","SANQ":"STQUINTI", "SILLA":"ESO", "SEVIL":"SEVIL",
    "KALAVUR":"KAVALUR", "VAINUBA":"KAVALUR","BOOSKOOP":"BOSKOOP",
    "LISBOA":"LISBOA LISBONNE","NAUSCHNY":"NAUCSHNY","OCA":"GRASSE",
    "TENERIFE":"TEIDE", "EKATERINBURG":"EKATERINBOUIRG", "MUNDOSLHEIM":"MUNDOLSHEIM",
    "MUNDOLSHEIM":"MUNDOLSHEIM","CHATEAUGIRONR":"CHATEAUGIRON","CHATEAUGIRONV":"CHATEAUGIRON",
    "NAUCHNY":"NAUCHNY NAUCSHNY","PRAGUE":"PRAHA PRAGUE","CATANIA2":"CATANIA2",
    "KAVALUR":"KAVALUR VBO", "VIENNA":"VIENNA VIENNE", "KALAVUR":"KAVALUR VBO"
}
SCALE={"85":(21,26,31,35,40),"91":(24,31,36,41,46),"97":(24,31,36,41,49)}


def stationary(value):
    return re.sub("[^A-Z0-9]","",value.upper())


def label_match(table,curve):
    prefix=stationary(table)
    candidate=stationary(curve)
    options=ALIASES.get(prefix,prefix).split()
    return any(candidate.startswith(x) or prefix=="BUCHARES" and x in candidate for x in options)


def num(s):
    try:
        return float(s.strip())
    except ValueError:
        return None


def fixed_rows(year):
    filename=SOURCE[year]
    a,b,c,d,e=SCALE[year]
    with (FOLDER/filename).open(encoding="latin1",newline="") as stream:
        for i,line in enumerate(stream,1):
            raw=line.rstrip("\r\n")
            if not raw.startswith("19"):
                continue
            yield dict(file=filename,line=i,row_sha256=digest(raw.encode("latin1")),
                       stamp=[int(raw[:4])]+[int(raw[j:j+2]) for j in range(4,14,2)],
                       event=raw[14:17],kind=raw[17],precision_s=num(raw[18:a]),
                       drop_mag=num(raw[a:b]),sigma_mag=num(raw[b:c]),co_s=num(raw[c:d]),
                       station_code=raw[d:e].strip())


def pdf_rows():
    """2003 表 3。每事件首行是预报，只有后续带站名及误差的行才是观测。"""
    import fitz
    heading=re.compile(r"^([1-4])\s*([EO])\s*([1-4])\(\s*([A-Z]?)\)")
    site=re.compile(r"^([A-Z][-A-Z0-9,. /_]+?) +(\d+) +(\d+) +(\d+) +([.\d]+) +([-+\d]+) ")
    errors=re.compile(r"^±\s*([\d.]+)\s*±\s*([\d.]+)")
    when=None
    event=None
    with fitz.open(FOLDER/SOURCE["03"]) as doc:
        for page_no in range(4,18):
            page=doc[page_no-1]
            lines=[" ".join(x.split()) for x in page.get_text(sort=True).splitlines() if x.strip()]
            for i,x in enumerate(lines):
                if re.fullmatch(r"20\d\d/\s*\d{1,2}/\s*\d{1,2}",x):
                    when=list(map(int,x.split("/")))
                    event=None
                    continue
                code=heading.match(x)
                if code and when:
                    event="".join(code.groups()[:3])
                    kind=code[4]
                row=site.match(x)
                if not row or not event:
                    continue
                err=errors.match(lines[i+1]) if i+1<len(lines) else None
                yield dict(file=SOURCE["03"],page=page_no,line=i+1,
                    row_sha256=digest(x+("\n"+lines[i+1] if err else "")),event=event,kind=kind,
                    stamp=when+[int(row[j]) for j in (2,3,4)],station_code=row[1],
                    drop_mag=num(row[5]),co_s=num(row[6]),precision_s=num(err[1]) if err else None,
                    sigma_mag=num(err[2]) if err else None)


def curve_header(z,name):
    with z.open(name) as source:
        header,sky,station=[source.readline().decode("latin-1").rstrip() for _ in range(3)]
    m=re.search(r"J([1-4])\s+(ECL|OCC)\s+J([1-4])\s+(\d+)\s+([A-Za-z]+)\s+(\d{4})",header)
    label=re.search(r"\(([^)]+)\)",header)
    if not m or not label:
        return None
    try:
        day=date(int(m[6]),MONTHS[m[5][:3].upper()],int(m[4]))
        half=2451544.5+(day-date(2000,1,1)).days
        if abs(float(sky[15:])-half)>.05:
            return None
        # 第三行经度按西正小时，纬度按北正弧度。
        lon,lat=-15*float(station[:10]),math.degrees(float(station[10:]))
        if not (-180<=lon<=180 and -90<=lat<=90) or abs(lon)+abs(lat)<1:
            return None
    except (ValueError,KeyError):
        return None
    return dict(curve=name,day=day.isoformat(),event=m[1]+m[2][0]+m[3],site=label[1].strip(),
                lat=round(lat,2),lon=round(lon,2),header_sha256=digest(header.encode("latin1")))


def confirm(z,meta,dt):
    """只在原始曲线中检查站、时间覆盖和暗化方向，不靠另一套历表删除难例。"""
    wanted = (dt-datetime.fromisoformat(meta["day"])).total_seconds()
    h=hashlib.sha256()
    points=[]
    with z.open(meta["curve"]) as stream:
        for i,line in enumerate(stream):
            h.update(line)
            if i<4:
                continue
            pieces=line.replace(b"D",b"E").split()
            if len(pieces)<4: continue
            try:
                time=int(pieces[0])*3600+int(pieces[1])*60+float(pieces[2])
                mag=float(pieces[3])
            except (ValueError,OverflowError):
                continue
            if not math.isfinite(mag) or not math.isfinite(time) or abs(mag)>25:
                continue
            if points and time<points[-1][0]-43200:
                time+=86400
            points.append((time,mag))
    if len(points)<12:
        return None
    points.sort()
    if not points[0][0] < wanted < points[-1][0]:
        return None
    left=[v for t,v in points if t<wanted-5]
    right=[v for t,v in points if t>wanted+5]
    if min(len(left),len(right))<4: return None
    # 以首末段为参照。暗化记录采用星等变暗量，越大表示亮度越低。
    section=max(2,len(points)//10)
    edge=median([v for t,v in points[:section]+points[-section:]])
    core=[v for t,v in points if abs(t-wanted)<=20]
    if not core or median(core)<=edge:
        return None
    return dict(**meta,curve_sha256=h.hexdigest(),readings=len(points),
                before_s=round(wanted-points[0][0],3),after_s=round(points[-1][0]-wanted,3),
                near_minimum_readings=len(core),inner_minus_edge_mag=round(median(core)-edge,6))


def issue(r):
    if not re.fullmatch("[1-4][EO][1-4]",r["event"]) or r["event"][0]==r["event"][2]:
        return "事件编码不明"
    if not r["precision_s"] or not 0<r["precision_s"]<=30:
        return "时刻无正误差或报告误差超过 30 秒"
    if not r["drop_mag"] or r["drop_mag"]<.02:
        return "缺少可测暗化量或小于 0.02 星等"
    if not r["sigma_mag"] or not 0<r["sigma_mag"]<=r["drop_mag"]/2:
        return "光度误差缺失或暗化小于二倍误差"
    return ""


def corroborate_1991(rows):
    """CDS 的日期列与原测光有整日偏差，保留异文，用原光变的历日、JD 和原始测时表定日。"""
    lookup=defaultdict(list)
    for i,r,h in tabular(FOLDER/"c91obs.tsv"):
        key=r["Phen"].replace("J","").replace(" ",""),r["TMIN"],num(r["Lflux"])
        lookup[key].append((i,r,h))
    for raw in rows:
        key=raw["event"],"%02d:%02d:%02d"%tuple(raw["stamp"][3:]),raw["drop_mag"]
        matches=lookup.get(key,[])
        if len(matches)==1:
            i,r,h=matches[0]
            diff=(date.fromisoformat(r["Date"])-date(*raw["stamp"][:3])).days
            raw["comparison"]=dict(file="c91obs.tsv",line=i,sha256=h,site=r["Site"],
                                   date=r["Date"],date_difference=diff,
                                   precision_match=num(r["e_TMINs"])==raw["precision_s"],
                                   status="日期不一致" if diff else "日期一致")
        else:
            raw["comparison"]=dict(file="c91obs.tsv",status="无唯一的时刻与减光量对应")
        yield raw


def corroborate_2003():
    for entry,ref in zip(pdf_rows(),tabular(FOLDER/"c03obs.tsv"),strict=True):
        i,r,h=ref
        timestamp=datetime(*entry["stamp"]).isoformat()
        name={"KALAVUR":"KAVALUR"}.get(entry["station_code"],entry["station_code"])
        if (r["Site"]!=name or timestamp!=r["Date"]+"T"+r["Obs.Max"]
                or entry["event"]!=r["Phen"] or entry["precision_s"]!=num(r["e_Obs.Max"])):
            raise ValueError(("CDS 与原论文表格错位",i))
        entry["comparison"]=dict(file="c03obs.tsv",line=i,sha256=h,site=r["Site"],curve_id=r["File"],
                                 weather=r["Qobs"],status="观测时刻与论文一致")
        yield entry


def main():
    from research.mutual_review import AMBIGUOUS, REASON
    all_chosen=[]
    rejects=[]
    summary={}
    for year,source in CAMPAIGN.items():
        curve_file="lc"+year+".zip"
        stats=Counter()
        curve_index=defaultdict(list)
        groups=defaultdict(list)
        with zipfile.ZipFile(FOLDER/curve_file) as z:
            for fn in z.namelist():
                if fn.endswith("/") or fn.endswith(".sh.txt"):
                    continue
                header=curve_header(z,fn)
                if header:
                    curve_index[header["day"], header["event"]].append(header)
                else: stats["curve_header_unresolved"]+=1
            stats["matched_headers"]=sum(map(len,curve_index.values()))
            observations=corroborate_2003() if year=="03" else fixed_rows(year)
            if year=="91":
                observations=corroborate_1991(observations)
            for row in observations:
                stats["records"]+=1
                why=issue(row)
                try:
                    moment=datetime(*row["stamp"])
                except ValueError:
                    why="日期或时分秒不规范"
                if not why:
                    day=moment.date().isoformat()
                    options=curve_index[day,row["event"]]
                    candidates=[item for item in options if label_match(row["station_code"],item["site"])]
                    if year=="03" and row["comparison"]["curve_id"]:
                        code=row["comparison"]["curve_id"].lower()
                        candidates=[item for item in candidates if Path(item["curve"]).stem.lower()==code]
                    if not candidates:
                        why="缺同日同事件且台址匹配的原始曲线"
                    else:
                        verified=[c for h in candidates if (c:=confirm(z,h,moment))]
                        if not verified:
                            why="原始测光未确认表列时刻前后均有数据及中央暗化"
                        elif len(verified)>1:
                            why="同站有多条相似光变曲线，滤光片或仪器未唯一对应"
                if not why:
                    where=resolve(year,row["station_code"],verified[0])
                    if not where:
                        why="台址地名与坐标冲突，无法可靠落点"
                if why:
                    rejects.append(dict(**row,source=source,reason=why))
                    stats[why]+=1
                    continue
                fact=dict(**row,source=source,photometry=verified[0],curve_file=curve_file,day=day,
                          lat=where["lat"],lon=where["lon"],location_evidence=where,utc=moment.isoformat()+"Z",
                          split="dev" if year in ("85","91") else "test",tolerance_s=120)
                groups[day,row["event"]].append(fact)
        for (day,event),items in sorted(groups.items()):
            if f"Jupiter/{day}/{event}" in AMBIGUOUS:
                rejects.extend(dict(**item,reason=REASON) for item in items)
                stats[REASON]+=len(items)
                continue
            items.sort(key=lambda item:(item["precision_s"],item["sigma_mag"],item["row_sha256"]))
            times=[datetime.fromisoformat(a["utc"]) for a in items]
            if (max(times)-min(times)).total_seconds()>120:
                stats["各站时刻极差超过 120 秒"]+=len(items)
                rejects.extend(dict(**x,reason="各站时刻极差超过 120 秒") for x in items)
                continue
            item=items[0]
            item["group"]=f"Jupiter/{day}/{event}"
            item["other_confirmations"]=len(items)-1
            all_chosen.append(item)
            stats["accepted"]+=1
            stats["同次事件其他测站"]+=len(items)-1
            rejects.extend(dict(**x,reason="同次事件其他测站") for x in items[1:])
        summary[source]=dict(stats)
        print(source,dict(stats),flush=True)
    assert len(all_chosen)+len(rejects)==sum(c["records"]for c in summary.values())
    jsonl(FACTS/"mutual.jsonl",all_chosen)
    jsonl(ROOT/"evidence/candidates/mutual.jsonl",rejects)
    put(ROOT/"evidence/check_mutual.json",dict(campaigns=summary,events=len(all_chosen),
        dates=len({x["day"]for x in all_chosen}),pairs=len({x["event"][::2]for x in all_chosen}),
        kind=Counter(x["event"][1]for x in all_chosen)))


if __name__=="__main__":
    main()
