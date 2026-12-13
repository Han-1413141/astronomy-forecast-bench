"""欧洲小行星掩星事件。原始观测与预报行分离，每个小行星和背景星最多入卷一次。"""
import argparse
import math
import re
from collections import Counter,defaultdict
from datetime import date,timedelta

from astrobench.files import ROOT,WORK,compact,digest,file_hash,records,read,put
from astrobench.forms import opaque
from astrobench.packed import pack_rows
from research.asteroid_stars import CAT,AVAILABLE,ORBIT_FILE,STAR_ROOT,historical_identifier,row_id,irsa_rows
from research.euraster_parse import segments
from research.occult import tabular

FOLDER=ROOT/"asteroid"
OBS_PERIOD=("1998-07-14","2018-12-31")
EPOCH=2451000.5
VERSION="1.0.0"
ELEM_NAMES=("M","omega","Node","i","e","dmotion","H")
EPOCH_REPORT=ROOT/"evidence/epoch_comparison.json"


def element_table():
    """按 CDS I/245 Note (1) 核订统一历元。第 719 号例外绝不填充。"""
    evidence=read(EPOCH_REPORT)
    assert len(evidence)==10
    assert all(x["epochs"][1]["jd"]==EPOCH and x["epochs"][1]["residual_mean_longitude_deg"]<0.01
               and x["epochs"][0]["residual_mean_longitude_deg"]>1 for x in evidence)
    lookup={}
    for n,row,sha in tabular(ORBIT_FILE):
        planet=int(row["Planet"])
        assert date.fromisoformat(row["Date"]) < date(1998,1,1) and int(row["Year2"]) < 1998
        if planet==719:continue
        if (row["Ep"]!="1998-06-02" or row["Equinox"]!="2000"
            or any(not row[k] for k in ELEM_NAMES)):continue
        data={k:float(row[k]) for k in ELEM_NAMES}
        if not (0<=data["e"]<1 and data["dmotion"]>0):continue
        assert planet not in lookup
        quality=dict(U=int(row["Unum"]) if row["Unum"] else None, last_year=int(row["Year2"]))
        lookup[planet]=dict(elements=dict(data,epoch_jd_tt=EPOCH,quality=quality),orbit=dict(file=ORBIT_FILE.name,
                 row=n,sha256=sha,received_Ep=row["Ep"],orbit_source_date=row["Date"],
                 last_measurement_year=int(row["Year2"]),corrected_by="CDS I/245 Note (1)",authority=row["Source"]))
    return lookup


def catalog_position(code,r):
    if any(not r[k] or r[k].strip().lower() in ("null","nan") for k in ("pmRA","pmDE")):return
    if code=="hip" and (r["MultFlag"] or r["CCDM"]):return
    if code=="tyc" and (r["pflag"] or r["CCDM"] or r["TYC3"]!="1"):return
    if code=="hip":
        keys=("RAICRS","DEICRS")
        epoch=1991.25
    elif code=="tyc":
        keys=("RAmdeg","DEmdeg")
        epoch=2000.0
    elif code=="urat":
        keys=("RAICRS","DEICRS")
        epoch=float(r["Epoch"])
    else:
        keys=("RAJ2000","DEJ2000")
        epoch=2000.0
    if any(not r[k]for k in keys):return
    ra,dec=[float(r[k])for k in keys]
    if not (0<=ra<360 and -90<dec<90):return
    if code=="urat" and (not 2011<=epoch<=2016 or any(abs(float(r[k]))>=9000 for k in ("pmRA","pmDE"))):return
    return dict(ra_deg=ra,dec_deg=dec,epoch_jy=epoch,pm_ra_star=float(r["pmRA"]),pm_dec=float(r["pmDE"]))


def sexagesimal(s):
    degree,minute,sec=map(float,s.split())
    if not (0<=minute<60 and 0<=sec<60):
        raise ValueError("非法六十进制坐标")
    return (-1 if s.startswith("-") else 1)*(abs(degree)+minute/60+sec/3600)


def early_stars():
    # 早期 Tycho、PPM 北表和南表。PPM 的赤经自行是每年的时间秒，须换成切向毫角秒。
    tables=(("tycho97","tycEarly","I/239/tyc_main"),("ppmn","ppmN","I/146/ppm1"),
            ("ppms","ppmS","I/193/ppm2"))
    for code,name,cat in tables:
        path=STAR_ROOT/"early"/(name+".tsv")
        for n,r,sha in tabular(path):
            if code=="tycho97":
                if not re.fullmatch(r"\d+\s+\d+\s+1",r["TYC"]):continue
                if r["MultFlag"]!="Y" or r["m_HIP"] or r["Proxy"]:continue
                if not all(r[k] for k in ("RAICRS","DEICRS","pmRA","pmDE")):continue
                key="-".join(str(int(v)) for v in r["TYC"].split())
                ra,dec=float(r["RAICRS"]),float(r["DEICRS"])
                dra,ddec=float(r["pmRA"]),float(r["pmDE"])
                epoch=1991.25
            else:
                if r["Flag1"] or r["Flag2"] or r["Flag5"]=="R":continue
                key=str(int(r["PPM"]))
                ra=15*sexagesimal(r["RAJ2000"])
                dec=sexagesimal(r["DEJ2000"])
                dra=float(r["pmRA"])*15000*math.cos(math.radians(dec))
                ddec=float(r["pmDE"])*1000
                epoch=2000.0
            pos=dict(ra_deg=ra,dec_deg=dec,epoch_jy=epoch,pm_ra_star=dra,pm_dec=ddec)
            ref=dict(file=path.relative_to(WORK).as_posix(),row=n,sha256=sha,
                     catalog=cat,key=key,available_by=AVAILABLE[code])
            yield (code,key),dict(position=pos,star_ref=ref)


def catalog_table():
    # Tycho 批量检索得到两个字段的交集。三段编号精确匹配，重复检索只存一次。
    lookup={}
    conflicts=set()
    for code in CAT:
        mask = "urat_*_ipac.csv" if code=="urat" else code+"_*.tsv"
        for path in sorted((STAR_ROOT/"data").glob(mask)):
            for n,r,sha in (irsa_rows(path) if code=="urat" else tabular(path)):
                key=row_id(code,r)
                if not key:continue
                position=catalog_position(code,r)
                if position is None:continue
                alias=code,key
                if alias in lookup:
                    if lookup[alias]["position"]!=position:conflicts.add(alias)
                    continue
                lookup[alias]=dict(position=position,
                    star_ref=dict(file=path.relative_to(WORK).as_posix(),row=n,sha256=sha,
                                  catalog="IRSA/urat1" if code=="urat" else CAT[code][0],key=key,available_by=AVAILABLE[code]))
    from research.ucac_check import lookup as ipac_table, agrees
    independent=ipac_table()
    # CDS 表与 IRSA 共享原观测，只核实表的转录和原星号，不计为独立事件。
    for key in [k for k in lookup if k[0]=="uc4"]:
        entry=lookup[key]
        other=independent.get(key[1])
        if not other or int(other["dsf"])!=0 or not agrees(entry["position"],other["position"]):
            conflicts.add(key)
            continue
        entry["star_ref"]["checked_at"]=other["ref"]
        entry["star_ref"]["dsf"]=int(other["dsf"])
    for number,r in independent.items():
        key=("uc4",number)
        if key not in lookup and int(r["dsf"])==0:
            lookup[key]=dict(position=r["position"],star_ref=dict(r["ref"],dsf=0))
    for key,data in early_stars():
        if key in lookup:conflicts.add(key)
        else:lookup[key]=data
    for a in conflicts:lookup.pop(a)
    return lookup


def seconds(value):
    match=re.fullmatch(r"([0-9]{1,2}):([0-9]{2}):([0-9]{2}(?:[.][0-9]*)?)",value.strip())
    if not match:raise ValueError("时刻未明确")
    h,m,s=map(float,match.groups())
    if h>=24 or m>=60 or s>=60:raise ValueError("时刻越界")
    return 3600*h+60*m+s


def station_issue(r,star):
    if r["code"] not in ("O+","O-"):return "预测或非明确正负报告"
    if r.get("remark"):return "台站有单列说明，保留为待复核"
    if r["datum"]not in ("WS","WW","W") or r["lat"] is None or abs(r["lat"])>90 or abs(r["lon"])>180:
        return "坐标或 WGS84 水平基准不明"
    if abs(r["lat"]-star["dec_deg"])>=90:return "目标无法升至该站地平以上"
    if r["method"]not in ("VID","VIS","CCD","PHM","WEB"):return "观测方法不明"
    if not re.fullmatch(r"[MLB][0-9]{2,4}",r["scope"]):return "缺口径信息"
    if not 20<=int(r["scope"][1:])<=9900:return "设备口径越界"
    try:
        start=seconds(r["start"])
        end=seconds(r["end"])
        if end<start:return "跨 UT 日，日期有歧义"
        if not 30<=end-start<=7200:return "窗口过短或过长"
    except ValueError:
        return "缺可复核的实测时段"
    if r["code"]=="O+":
        try:
            begin=seconds(r.get("d",""))
            finish=seconds(r.get("r",""))
            duration=float(r.get("duration",""))
            if not start<=begin<finish<=end or not duration>0:return "消失复现不在完整观测窗口"
            if abs(finish-begin-duration)>.25:return "消失复现和时长不一致"
        except ValueError:return "缺两次接触实测"
    return ""


def station_block(event,reference,stats):
    grouped=defaultdict(list)
    for row in event["lines"]:
        if row["code"]=="P+":continue
        reason=station_issue(row,reference["position"])
        if reason:
            stats[reason]+=1
            continue
        key=round(row["lat"],2),round(row["lon"],2)
        grouped[key].append(row)
    choices=[]
    for (lat,lon),rows in grouped.items():
        if len({r["code"] for r in rows})!=1:
            stats["同一舍入站址报告冲突"]+=len(rows)
            continue
        # 仅使用事前可知的口径与设备作为优先级，不参考是否观测到。
        candidates=sorted(rows,key=lambda r:(-int(r["scope"][1:]),r["method"],r["observer"]))
        chosen=candidates[0]
        stats["同站其他报告"]+=len(rows)-1
        where=digest(compact([lat,lon]))[:20]
        witness=dict(order=chosen["order"],raw_sha256=chosen["sha256"],code=chosen["code"],
                     observer_block=chosen["observer"][:20],site_block=where,
                     **{k:chosen[k] for k in ("start","end","country","datum","d","r","duration","timing")
                         if k in chosen})
        choices.append(dict(input=dict(lat=lat,lon=lon,aperture_mm=int(chosen["scope"][1:]),
                              method=chosen["method"]),witness=witness))
    # 同一报告人不因一个夜晚多次提交而产生额外站点。
    seen=set()
    for station in sorted(choices,key=lambda s:s["witness"]["site_block"]):
        person=station["witness"]["observer_block"]
        if person in seen:
            stats["同次同一署名多站"]+=1
            continue
        seen.add(person)
        yield station


def selection_issue(event,orbits,catalog):
    if event.get("issue"):return event["issue"]
    day=date.fromisoformat(event["day"])
    if event["day"]>OBS_PERIOD[1]:return "2019 后只刊有阳性事件"
    if event["day"]<OBS_PERIOD[0]:return "早于轨道表统一起点"
    if int(event["number"])not in orbits:return "无完整的 1998 版编号轨道或特殊历元"
    code,star=historical_identifier(event["star"],event["day"])
    if not code:return "星号无法映射到支持的事前星表"
    if day-timedelta(days=7)<date.fromisoformat(AVAILABLE[code]):return "起算早于星表保守可用日"
    if (code,star)not in catalog:
        if code=="uc4":return "UCAC4 行或复核缺失、自行不确定、双星标志或跨库冲突"
        return "星表行缺失、分量不明或自行未定"
    if event.get("unplaced_note"):return "说明不能唯一归入台站"
    if any(r["code"].startswith(("O+1","O+2","O+3")) for r in event["lines"]):
        return "出现多次事件或双星分量"
    return ""


def stream_events():
    for p in sorted(WORK.glob("eura[0-9][0-9].html")):
        yield from segments(p)


def too_close(where,occupied,remember=True):
    """将不同星表的位置归到 J2000，比对星名别写。10 角秒内只留一个。"""
    ra=where["ra_deg"]+(2000-where["epoch_jy"])*where["pm_ra_star"]/3.6e6/math.cos(math.radians(where["dec_deg"]))
    dec=where["dec_deg"]+(2000-where["epoch_jy"])*where["pm_dec"]/3.6e6
    for a,d in occupied:
        if abs(d-dec)>10/3600:continue
        diff=abs((ra-a+180)%360-180)
        if math.hypot(diff*math.cos(math.radians(dec)),d-dec)*3600<10:return True
    if remember:
        occupied.append((ra,dec))
    return False


def scan():
    station_reasons=Counter()
    rejected=[]
    potential=[]
    orbits=element_table()
    stars=catalog_table()
    events=0
    for event in stream_events():
        events+=1
        loc=dict(file=event["file"],anchor=event["anchor"],sha256=event["sha256"])
        reason=selection_issue(event,orbits,stars)
        if not reason:
            body=int(event["number"])
            star=stars[historical_identifier(event["star"],event["day"])]
            stations=list(station_block(event,star,station_reasons))
            if not stations:
                reason="未留下明确的同日实测站"
        if reason:
            rejected.append(dict(**loc,reason=reason))
            continue
        tag=digest(compact([event["day"],body,event["star"]]))
        potential.append(dict(source="Euraster",planet=body,tag=tag,star=event["star"],
                              day=event["day"],event=loc,stations=stations,
                              **orbits[body],**star))
    chosen=[]
    bodies=set()
    sky=[]
    main=ROOT/"blind"/"questions.jsonl"
    lunar=[(15*q["input"]["position"]["ra_h"], q["input"]["position"]["dec_deg"])
           for q in records(main) if q["task"]=="occultation"]
    if len(lunar)!=4057:
        raise ValueError("请先提供冻结 0.6 版月掩星盲卷")
    # 先保留多站事件，再以固定输入散列打破平手。
    for x in sorted(potential,key=lambda e:(-len(e["stations"]),e["tag"])):
        why=None
        if x["planet"] in bodies:why="该小行星已有另一场次"
        elif too_close(x["position"],lunar,False):why="与月掩星盲卷的背景星相距小于 10 角秒"
        elif too_close(x["position"],sky):why="该背景星或 10 角秒内同一目标已用"
        if why:
            rejected.append(dict(**x["event"],reason=why))
            continue
        bodies.add(x["planet"])
        chosen.append(x)
    assert events==len(chosen)+len(rejected)
    stats=dict(events_examined=events,candidate_events=len(potential),lunar_blind_sha256=file_hash(main),
               excluded_events=Counter(x["reason"]for x in rejected),excluded_stations=station_reasons)
    return chosen,rejected,stats


def make(event):
    ident=opaque(["minor_planet_occultation",event["planet"],event["star"],event["day"]])
    cutoff=(date.fromisoformat(event["day"])-timedelta(days=7)).isoformat()+" 00:00 UT"
    data=dict(planet=event["planet"],date=event["day"],elements=event["elements"],
              star=event["position"],stations=[])
    codes={}
    observed=[]
    for station in event["stations"]:
        proof=station["witness"]
        name="S"+digest(ident+"|"+proof["site_block"])[:8]
        if name in codes:raise ValueError("台站代码冲突")
        codes[name]=proof
        data["stations"].append(dict(code=name,**station["input"]))
        if proof["code"]=="O+":observed.append(name)
    data["stations"].sort(key=lambda r:r["code"])
    prompt=(f"给定以下观测安排。星表和轨道信息截止于 {cutoff}。预报 {data['date']} 这个世界日的"
        f"第 {data['planet']} 号小行星掩星候选，哪些站会实际记录到目标星被遮挡？"
        "各站均将监测该机会，不提供当晚结果或天气。使用 input 中同一套历史资料。"
        "elements 是日心瞬时轨道，J2000 黄道及春分点，epoch_jd_tt 为历元的 TT 儒略日。"
        "M、omega、Node、i 分别为平近点角、近心点幅角、升交点黄经和倾角，单位度。"
        "e 是偏心率，dmotion 是每日平运动度数，H 是绝对星等。quality 的 U 是原表轨道不确定性代码，空值表示未列，last_year 为最晚观测年。"
        "star 给 J2000 轴向的赤经赤纬（度）、儒略历元 epoch_jy、含赤纬余弦的赤经自行和赤纬自行（毫角秒每年）。"
        "台站纬度北正、经度东正，WGS84，位置取至 0.01°，口径单位毫米。VIS 目视，VID 视频，WEB 网络摄像头，PHM 光度计，CCD 相机。"
        "只交 JSON 对象，含 id 和 seen_sites。后者为不重复的站点 code 数组，全部未记录填空数组。"
        "整组地点均正确才算命中。弃答只填 id 和 abstain=true。")
    question=dict(id=ident,task="asteroid",input=data,cutoff=cutoff,prompt=prompt)
    size=len(codes)
    evidence=dict(event=event["event"],orbit=event["orbit"],star_ref=event["star_ref"],star_label=event["star"],
                accepted_station_reports=size)
    key=dict(id=ident,track="asteroid",split="holdout",family="Euraster",group=f"MP/{event['planet']}",
             codes=codes,stratum="single" if size==1 else "two" if size==2 else "three_or_more",
             evidence=evidence,reference=dict(seen_sites=sorted(observed)),prompt_sha256=digest(compact(question)))
    return question,key


def prepare(preview=False):
    chosen,rejected,stats=scan()
    reports=[s["witness"]for x in chosen for s in x["stations"]]
    sources={x["file"]:x for x in records(FOLDER/"private/sources.jsonl.gz")}
    for x in chosen:
        assert x["event"]["file"] in sources and x["orbit"]["file"] in sources
        assert x["star_ref"]["file"] in sources
        if "checked_at" in x["star_ref"]:
            assert x["star_ref"]["checked_at"]["file"] in sources
        assert x["star_ref"]["available_by"] <= (date.fromisoformat(x["day"])-timedelta(days=7)).isoformat()
        assert x["orbit"]["last_measurement_year"]<1998
        assert len({s["witness"]["observer_block"] for s in x["stations"]})==len(x["stations"])
        assert len({s["witness"]["site_block"] for s in x["stations"]})==len(x["stations"])
    assert len(chosen)==len({e["planet"] for e in chosen})
    assert len(chosen)==len({(e["star_ref"]["catalog"],e["star_ref"]["key"]) for e in chosen})
    numpos=sum(s["code"]=="O+"for s in reports)
    counts=Counter("none" if all(y["witness"]["code"]=="O-" for y in x["stations"]) else
                   "all" if all(y["witness"]["code"]=="O+" for y in x["stations"]) else
                   "mixed" for x in chosen)
    stats.update(version=VERSION,questions=len(chosen),groups=len(chosen),dates=len({x["day"] for x in chosen}),
                 start=min(x["day"]for x in chosen),end=max(x["day"]for x in chosen),
                 event_years=Counter(x["day"][:4]for x in chosen),station_country=Counter(r["country"]for r in reports),
                 source_sha256=file_hash(FOLDER/"private/sources.jsonl.gz"),
                 distinct_observer_strings=len({s["observer_block"]for s in reports}),
                 distinct_site_bins=len({s["site_block"]for s in reports}),
                 source_catalog=Counter(x["star_ref"]["catalog"]for x in chosen),
                 orbit_u=Counter(str(x["elements"]["quality"]["U"])for x in chosen),
                 stations=len(reports),positive=numpos,negative=len(reports)-numpos,configurations=counts)
    print("场次",stats["questions"],"站次",len(reports),"阳性",numpos,counts,flush=True)
    print(stats["source_catalog"],stats["excluded_events"],flush=True)
    if preview:return
    assert counts["none"] and counts["all"] and counts["mixed"]
    secret=FOLDER/"private"
    public=FOLDER/"blind"
    ids={make(x)[0]["id"]for x in chosen}
    assert len(ids)==len(chosen)
    if (secret/"counts.json").is_file() and read(secret/"counts.json")!=stats:
        raise ValueError("建卷条件与冻结版本不同，须另建版本")
    pack_rows(public/"questions.jsonl.gz",(make(x)[0] for x in sorted(chosen,key=lambda t:digest("824/"+t["tag"]))))
    pack_rows(secret/"keys.jsonl.gz",(make(x)[1]for x in sorted(chosen,key=lambda x:x["planet"])))
    pack_rows(secret/"excluded.jsonl.gz",rejected)
    put(secret/"counts.json",stats)


if __name__=="__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--preview",action="store_true")
    args=parser.parse_args()
    prepare(args.preview)
