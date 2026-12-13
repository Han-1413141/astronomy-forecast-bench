"""其他卫星光变曲线的时间、站址与观测列。先核对单位和标识，再提取观测量。"""
from collections import Counter,defaultdict
from datetime import date,datetime,timedelta
from math import degrees, isfinite
from pathlib import Path
import re
from statistics import median

from astrobench.files import ROOT,WORK,read,digest,file_hash,put,compact
from research.calendar_tables import utc_offset
from research.photometry import raw_minimum
from research import campaign21

BASE=WORK/"mutual"
TABLE=ROOT/"research/satellite_sites.psv"
SOURCE_TABLE=ROOT/"research/satellite_table_origins.psv"
SOURCES={"sat95":"PHESAT95","u07":"PHEURA07","sat09":"PHESAT09",
         "j79":"PHEMU73-79","j21":"Catani21","campaign21":"PHEMU21"}


class Reject(ValueError):
    pass


def dms(field):
    a,b,c,s=field.split()
    if not (0<=int(b)<60 and 0<=float(c)<60 and s in ("N","E","W","S")):
        raise Reject("站址角度无效")
    return (int(a)+int(b)/60+float(c)/3600)*(-1 if s in "SW" else 1)


def table_sites():
    origins={}
    for line in SOURCE_TABLE.read_text("utf8").splitlines():
        if not line or line.startswith("#"):continue
        name,doi,table,publication,verified=line.split("|")
        origins[name]=dict(doi=doi,table=table,publication=publication,verified_text=verified,
                           read_on="2026-12-13",rights="仅用论文坐标数值，版权见论文原刊")
    result={}
    for n,line in enumerate(TABLE.read_text("utf8").splitlines(),1):
        if not line or line.startswith("#"):continue
        family,key,kind,x,y,site=line.split("|")
        lon=dms(x)*(15 if kind=="h" else 1)
        r=dict(**origins[family],file="research/satellite_sites.psv",line=n,sha256=digest(line),
               key=site,raw_label=key,lat=round(dms(y),4),lon=round((lon+180)%360-180,4))
        assert (family,key) not in result
        result[family,key]=r
    return result


def jupiter_early(name,lines,audit):
    # 摄影地点取逐曲线第一手记录。地方恒星时没有单独的时制与换日依据，暂不纳入。
    match=re.match(r"(\d{4}-\d\d-\d\d)-([1-4][OE][1-4])-",name)
    if not match:raise Reject("复合互食互掩，未分解为一场明确事件")
    day,event=match.groups()
    header=" ".join(lines[:10])
    if not re.search(r"J"+event[0]+r"\s+"+("[Ee]" if event[1]=="E" else "[Oo]")+r"\S*\s+J"+event[2],header):
        raise Reject("木卫次序未在表头确认")
    coords=re.search(r"lat\s*=\s*(\d+)d\s*(\d+)'\s*([\d.]+)\"([NS])\s+lon\s*=\s*(\d+)d\s*(\d+)'\s*([\d.]+)\"([EW])",header,re.I)
    if not coords:raise Reject("原始表头无完整站址")
    lat=dms(" ".join(coords.groups()[:4]))
    lon=dms(" ".join(coords.groups()[4:]))
    site=dict(file="mutual/j79/"+name,key="header",locator="lat=, lon=",lat=round(lat,4),lon=round(lon,4))
    first=next((s for s in lines[:24] if re.match(r"column 1",s,re.I)),"")
    second=next((s for s in lines[:24] if re.match(r"column 2",s,re.I)),"")
    if "UTC in hours" in first:
        scale,start=3600,0
    else:
        m=re.search(r"(minutes|seconds) from (\d+)h\s*(?:(\d+)\s*min)?\s*UT",first,re.I)
        if not m:raise Reject("原时标不是可直接解释的 UT")
        scale=60 if m[1].lower()=="minutes" else 1
        start=int(m[2])*3600+int(m[3] or 0)*60
    mag="magnitude" in second.lower()
    if "flux" not in second.lower() and not mag:raise Reject("旧木卫光度单位不清")
    audit.update(clock=first,observed_column=second)
    points=[]
    first_data=lines.index(second)+1
    for line in lines[first_data:]:
        cols=line.split()
        if len(cols)!=2:continue
        try:t,value=map(float,cols[:2])
        except ValueError:continue
        points.append((start+t*scale,10**(-0.4*value) if mag else value))
    return day,event,site,points


def saturn_early(name,lines,sites,audit):
    m=re.match(r"S([1-8])\s+(OCC|ECL)\s+S([1-8])\s+(\d+)\s+([A-Za-z]{3})\s+(\d{4})\s*\(([^)]+)\)",lines[0])
    if not m:raise Reject("土卫表头的事件类型、日期或站名有歧义")
    month="JAN FEB MAR APR MAY JUN JUL AUG SEP OCT NOV DEC".split().index(m[5].upper())+1
    day=date(int(m[6]),month,int(m[4])).isoformat()
    event=m[1]+m[2][0]+m[3]
    station=re.sub(r"^(GRASSE-T150)\s+[BVR]$",r"\1",m[7].upper().strip())
    if ("sat95",station)not in sites:raise Reject("站名与论文台站不唯一对应")
    site=sites["sat95",station]
    audit.update(clock="h m s UTC",observed_column="4: delta magnitude",raw_location=lines[2])
    # 保留原站位差异。1995 年表头第三行存在小数点和复用其他站址的问题，题面用论文站表。
    location=re.fullmatch(r"([+\-]?\d?\.\d{6})\s*([+\-]?\d?\.\d{7})",lines[2])
    if location:
        lon=-float(location[1])*15
        lat=degrees(float(location[2]))
        audit["header_lon_lat"]=[round(lon,5),round(lat,5)]
        audit["diff_gt_0_1deg"]=max(abs(site["lat"]-lat),abs(site["lon"]-lon))>.1
    declared=re.search(r"(\d+)\s*PTS",lines[0],re.I)
    points=[]
    for line in lines[4:]:
        fields=line.replace("D","E").split()
        if not fields:continue
        if len(fields)<4:
            raise Reject("测光点截断")
        try:
            h,m,s,mag=map(float,fields[:4])
        except ValueError as e:
            raise Reject("无法按 UTC 和星等列读取") from e
        if not (0<=h<=24 and 0<=m<=59 and 0<=s<=60 and abs(mag)<20):
            raise Reject("UTC 或星等越界")
        points.append(((h*60+m)*60+s,10**(-0.4*mag)))
    if declared:
        audit.update(declared_count=int(declared[1]),actual_rows=len(points))
        if int(declared[1])!=len(points):raise Reject("表头点数与实际内容不符")
    if day=="1995-07-22" and event=="3E2" and min(t for t,y in points)>23*3600 and max(t for t,y in points)>86400:
        from bs4 import BeautifulSoup
        ref=BASE/"sat95ast.html"
        text=BeautifulSoup(ref.read_bytes(),"lxml").get_text()
        code={"CATANE-T90":"CAT","OHP-T80":"OHP","PIC-DU-MIDI-T105":"PIC"}.get(station)
        matches=[(n,s) for n,s in enumerate(text.splitlines(),1)
                 if re.match(r"^\s*1995\s+7\s+22\s+3e2\s+"+str(code)+r"\s+0\s+4\s+",s,re.I)]
        if len(matches)!=1:raise Reject("跨午夜缺站点目录佐证")
        n,raw=matches[0]
        audit["midnight"]=dict(file="mutual/sat95ast.html",line=n,sha256=digest(raw),site=code,offset=-86400)
        points=[(t-86400,y)for t,y in points]
    return day,event,site,points


def newer(curve,lines,sites,audit,international):
    family=curve.parent.name
    fields=curve.stem.split("_")
    text=fields[0].removeprefix("G").removeprefix("E")
    day=(datetime.strptime(text[:8],"%Y%m%d").date().isoformat() if "-" not in text else text)
    event=fields[1].upper()
    code=fields[3] if family=="campaign21" else fields[2]
    if family=="campaign21":
        locations,solutions=international
        matches=solutions.get(curve.name,[])
        if len(matches)!=1 or code not in locations:
            raise Reject("缺少唯一的 2021 国际观测解或站点")
        claim=matches[0]
        audit["published_fit"]=claim
        if claim["event"]!=event or claim["day"]!=day or claim["site"]!=code or claim["qc"]!="0":
            raise Reject("原表标识、质量标记或历日不合格")
        site=locations[code]
    else:
        if (family,code)not in sites:raise Reject("原始站码没有唯一位置依据")
        site=sites[family,code]
    if not re.fullmatch(r"[1-8][OE][1-8]",event):raise Reject("事件型别不确定")
    if family=="sat09" and curve.suffix==".dat":raise Reject("原说明将 dat 标为低质量")
    day_mjd=(date.fromisoformat(day)-date(1858,11,17)).days
    dt,location=utc_offset(day)
    points=[]
    second_offsets=[]
    fitted=[]
    for row in lines:
        if not row:continue
        try:
            cols=list(map(float,row.split()))
        except ValueError as e:
            raise Reject("非数值测光点") from e
        if not all(map(isfinite,cols)):raise Reject("出现非有限测光值")
        if family=="sat09":
            if len(cols)<4:raise Reject("缺 MJD 或测量列")
            t=(cols[0]-day_mjd)*86400-dt
            second_offsets.append((t+dt-60*cols[1]+43200)%86400-43200)
            value=cols[2]
        elif family=="j21":
            if len(cols)<5:raise Reject("缺秒列或测量列")
            t=cols[1]
            second_offsets.append((cols[0]-2400000.5-day_mjd)*86400-t)
            value=cols[2]
        else:
            if len(cols)!=3:raise Reject("数据列与通量说明不符")
            t=cols[0]*60
            value=cols[1]
            if family=="campaign21":
                fitted.append(cols[2])
        points.append((t,value))
    if family=="sat09":
        audit.update(clock="MJD(TT)-TT_UTC, col1",tt_minus_utc=dt,tai_utc_row=location,observed_column=3,
                     median_col1_minus_col2_s=round(median(second_offsets),4),
                     max_utc_mismatch_s=round(max(abs(x-dt)for x in second_offsets),5))
        if audit["max_utc_mismatch_s"]<=0.12:
            audit["second_column"]="UTC"
        elif max(abs(x)for x in second_offsets)<=0.12:
            audit["second_column"]="TT"
        else:
            raise Reject("土卫两列时刻无法相互校验")
    elif family=="j21":
        audit.update(clock="JD / UTC s",observed_column=3,day_from_jd=(date(1858,11,17)+timedelta(
            days=round(median(second_offsets)/86400)+day_mjd)).isoformat(),
            median_delta_s=round(median(second_offsets),4))
        shift=round(median(second_offsets)/86400)
        if abs(shift)>1 or max(abs(t-shift*86400)for t in second_offsets)>.02:
            raise Reject("逐点儒略日与秒列不合")
        audit["original_day"]=day
        day=audit["day_from_jd"]
        angles=ROOT/"research/catani_t4.psv"
        selector="|".join((day,event,code))+"|"
        matches=[(n,line)for n,line in enumerate(angles.read_text("utf8").splitlines(),1)
                 if line.startswith(selector)]
        if len(matches)!=1:raise Reject("儒略日与论文表 4 无唯一配对")
        n,raw=matches[0]
        clock,err=raw.split("|")[-2:]
        h,m,s=map(float,clock.split(":"))
        expected=h*3600+m*60+s
        audit["table4"]=dict(file="research/catani_t4.psv",line=n,sha256=digest(raw),uncertainty_s=float(err),
                             paper_page=6,utc_fit=clock)
        if not min(t for t,_ in points)<=expected<=max(t for t,_ in points):
            raise Reject("采样范围没有覆盖论文表 4 的拟合中心")
    else:
        audit.update(clock="minutes from 00 UTC",observed_column=2)
        if family=="campaign21":
            if abs(min(fitted)-claim["floor"])>.003:
                raise Reject("曲线列序与目录的模型通量校验不符")
    return day,event,site,points


def parse(curve,sites,international,audit):
    data=curve.read_bytes()
    if not data:raise Reject("原件为空")
    lines=[x.strip()for x in data.decode("latin-1").splitlines()if x.strip()]
    family=curve.parent.name
    audit.update(file=curve.relative_to(WORK).as_posix(),sha256=digest(data),campaign=family)
    if family=="j79":
        day,event,site,points=jupiter_early(curve.name,lines,audit)
    elif family=="sat95":
        day,event,site,points=saturn_early(curve.name,lines,sites,audit)
    else:
        day,event,site,points=newer(curve,lines,sites,audit,international)
    planet=("Saturn" if family.startswith("sat") else "Uranus" if family=="u07" else "Jupiter")
    audit.update(day=day,event=event,site=site["key"],planet=planet)
    if not points:raise Reject("没有有效测光点")
    grouped=defaultdict(list)
    for t,y in points:
        if not (isfinite(t) and isfinite(y)):raise Reject("非有限时间或亮度")
        grouped[t].append(y)
    series=sorted((t,median(ys))for t,ys in grouped.items())
    gaps=[b[0]-a[0]for a,b in zip(series,series[1:])]
    audit.update(n_raw=len(points),n_times=len(series),first_s=round(series[0][0],5),
                 last_s=round(series[-1][0],5),cadence_s=round(median(gaps),4) if gaps else None)
    if series[-1][0]-series[0][0]>12*3600:raise Reject("跨日或长间隙，无法按本日排序")
    wing=max(4,len(series)*15//100)
    norm=median(y for t,y in series[:wing]+series[-wing:])
    if norm<=0:raise Reject("曲线参考通量无效")
    reason,measure=raw_minimum([(t,y/norm)for t,y in series])
    if reason:raise Reject(reason)
    seconds=measure["seconds"]
    if not 0<=seconds<86400:raise Reject("实测最低分钟与所给世界日不符")
    at=datetime.fromisoformat(day)+timedelta(seconds=seconds)
    audit.update(wing_flux=norm,measured=measure)
    from astrobench.sky import astro
    from astrobench.jovian import altitude
    station=astro.Observer(site["lat"],site["lon"],0)
    moment=astro.Time.Parse(at.isoformat()+"Z")
    planet_height=altitude(getattr(astro.Body,planet),moment,station)
    solar_height=altitude(astro.Body.Sun,moment,station)
    audit.update(sun_alt=round(solar_height,3),planet_alt=round(planet_height,3))
    if planet_height<=0 or solar_height>=0:raise Reject("未满足日没后且母行星在地平以上")
    return dict(day=day,planet=planet,event=event,utc=at.isoformat()+"Z",lat=site["lat"],lon=site["lon"],
                proof=audit,site=site,source=SOURCES[family],group=planet+"/"+day+"/"+event)


def pool():
    sites=table_sites()
    international=campaign21.stations(),campaign21.solutions()
    for family in SOURCES:
        for p in sorted((BASE/family).iterdir()):
            if not p.is_file() or p.suffix in (".url",".part"):continue
            audit={}
            try:
                fact=parse(p,sites,international,audit)
            except Reject as e:
                yield None,dict(audit,reason=str(e))
            else:
                yield fact,audit


if __name__=="__main__":
    count=Counter()
    keep=Counter()
    groups=set()
    issues=Counter()
    rows={}
    for x,a in pool():
        count[a["campaign"]]+=1
        rows[a["file"]]=a
        if x:
            keep[a["campaign"]]+=1
            groups.add(x["group"])
        else:
            issues[a["reason"]]+=1
    print(count,keep,len(groups))
    print(issues)
    put(WORK/"sat_curve_lint.json",rows)
