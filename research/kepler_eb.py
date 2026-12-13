"""Kepler 指定起点以后首次主食。数据来源及准入条件见 kepler_eb_protocol.md。"""
import argparse
from collections import defaultdict, Counter
from decimal import Decimal as D
from datetime import date
from hashlib import sha256
from statistics import median
from urllib.parse import urlsplit, parse_qs

from astrobench.files import WORK,ROOT,compact,digest,file_hash,records,put,read
from astrobench.forms import opaque
from astrobench.packed import pack_rows
from .binary import positions,separation

VERSION = "1.0.0"
FOLDER = ROOT/"kepler_eb"
VAULT = FOLDER/"private"
BASE = WORK/"keb"
PROTOCOL = ROOT/"research/kepler_eb_protocol.md"
ORIGIN = D(2400000)
CUTOFF = D(56300)
START = D(56344)
DAY = D(86400)
CLOCK = D("66.184")
SIGMA = D("150")
MINUTES = 5
T2011 = "J/AJ/142/160/table3"
T2012 = "J/AJ/143/137/table1"
C2014 = "J/AJ/147/45/table1"
G2015 = "J/AJ/150/178/table2"
K2016 = "J/AJ/151/68/catalog"
DOIS = {"Slawson":"10.1088/0004-6256/142/5/160","Conroy":"10.1088/0004-6256/147/2/45",
        "Gies12":"10.1088/0004-6256/143/6/137","Gies15":"10.1088/0004-6256/150/6/178"}


def queries(pattern, table, width, empty=False):
    paths = sorted(BASE.glob(pattern+".tsv"))
    if not paths:
        raise FileNotFoundError(pattern)
    for path in paths:
        which = None
        count = 0
        with path.open(encoding="utf8") as handle:
            for no,line in enumerate(handle,1):
                s = line.rstrip("\n\r")
                if s.startswith("#Name: "):
                    which = s[7:].strip()
                if s.startswith("#ERROR") or s.startswith("#INFO\tError"):
                    raise ValueError(path.name)
                parts = [a.strip() for a in s.split("\t")]
                if not parts[0].isdigit():
                    continue
                assert which == table and len(parts) == width,(path.name,no,parts)
                count += 1
                loc = dict(file=path.relative_to(WORK).as_posix(),line=no,table=which,
                           sha256=digest(s),recno=int(parts[0]))
                yield parts, loc
        url=path.with_name(path.name+".url").read_text("utf8").strip()
        maximum=int(parse_qs(urlsplit(url).query)["-out.max"][0])
        assert count < maximum and which==table and (empty or count>0),(path.name,count,maximum)


def earlier():
    early = defaultdict(list)
    check = [(int(r[0]),int(r[1])) for r,_ in queries("ebs_check",T2011,2)]
    seen = []
    for r, loc in queries("ebs?",T2011,6):
        kic = int(r[1])
        seen.append((int(r[0]),kic))
        early[kic].append(dict(source=loc,number=r[2],t0=r[3],period=r[4],morph=r[5],author="Slawson"))
    assert len(seen)==2177 and sorted(seen)==sorted(check) and len(set(seen))==len(seen)
    selected = {}
    coords = {}
    for r,loc in queries("gies2012",T2012,9):
        if r[2]!="P":
            continue
        kic = int(r[1])
        assert kic not in selected
        coords[kic] = dict(ra=float(r[7]),dec=float(r[8]),source=loc)
        selected[kic] = dict(source=loc,t0=r[3],period=r[5],sigma_t0_last=r[4],
                             sigma_p_last=r[6],morph="P",author="Gies12")
    assert len(selected)==41
    candidates = set()
    for r,loc in queries("quick_catalog","J/AJ/147/45/binaries",5):
        kic=int(r[1])
        assert kic not in candidates
        candidates.add(kic)
        coords.setdefault(kic,dict(ra=float(r[3]),dec=float(r[4]),source=loc))
    assert len(candidates)==1274
    for kic in sorted(candidates-set(selected)):
        rows=early.get(kic,[])
        if len(rows)==1 and rows[0]["number"]==".00" and rows[0]["morph"] in ("D","SD","OC") and rows[0]["t0"]:
            selected[kic]=rows[0]
    for r in selected.values():
        assert D(54900)<D(r["t0"])<D(56109) and D(r["period"])>0
        r["epoch"] = str((D(r["t0"])+CLOCK/DAY).quantize(D(".0000000001")))
        r["corrected_seconds"]="66.184"
        r["doi"]=DOIS[r["author"]]
    return early, selected, coords, candidates


def later_catalogues():
    multiple = {int(x[1]):loc for x,loc in queries("kirk_multi","J/AJ/151/68/table6",2)}
    reflected = {int(x[1]):loc for x,loc in queries("kirk_other","J/AJ/151/68/table3",2)}
    depths = {int(x[1]):loc for x,loc in queries("depth","J/AJ/151/68/table8",2)}
    wrong = {int(x[1]):dict(source=loc,corrected=int(x[2]))
             for x,loc in queries("early_multiples","J/AJ/142/160/table2",3)}
    fp = {int(x[1]):dict(source=loc,parent=int(x[2])) for x,loc in queries("false_kics","J/AJ/147/119/table2",3)
          if x[1] and x[2] and int(x[1])!=int(x[2])}
    late = defaultdict(list)
    for r,loc in queries("kirk",K2016,6):
        assert r[3]=="1"
        late[int(r[1])].append(dict(source=loc,t0=r[5], period=r[4],survey=r[2]))
    gies = {}
    for r,loc in queries("gies_head","J/AJ/150/178/table1",7):
        if r[2]=="P":
            assert int(r[1]) not in gies
            gies[int(r[1])]=dict(source=loc,t0=r[3],period=r[4])
    return wrong,fp,multiple,reflected,depths,late,gies


def timings(pattern, author, period=None):
    is_g = author=="Gies15"
    by_host = defaultdict(list)
    index = {}
    for r,loc in queries(pattern,G2015 if is_g else C2014,6):
        _,kic,a,b,c,d = r
        kic = int(kic)
        if loc["recno"] in index:
            # 计算跨度超过 9 日的系统追加查询。前后分块可能重合，只取一次。
            assert r==index[loc["recno"]]
            continue
        index[loc["recno"]]=r
        if is_g:
            assert a=="1"
            t, uncertainty = D(b)-ORIGIN, D(c)*DAY
            row = dict(bjd=b,sigma_day=c,depth_scale=d)
        else:
            assert d=="1"
            t, uncertainty = D(a)+D(b)/DAY, D(c)
            row = dict(computed=a,observed_minus_computed_s=b)
        assert t.is_finite() and uncertainty.is_finite() and uncertainty>=0
        if period:
            assert period[0]<=t<=period[1]
        row.update(author=author,doi=DOIS[author],mid=str(t.quantize(D(".0000000001"))),
                   sigma_seconds=str(uncertainty),source=loc)
        by_host[kic].append(row)
    for values in by_host.values():
        values.sort(key=lambda r:D(r["mid"]))
    return by_host


def old_positions():
    earlier_hosts = positions()
    for item in records(ROOT/"binary/private/keys.jsonl.gz"):
        sky=item["evidence"]["prior"]
        assert item["group"] not in earlier_hosts
        earlier_hosts[item["group"]]=sky["ra"],sky["dec"]
    return earlier_hosts


def controls():
    left = timings("gies_late","Gies15")
    right = timings("overlap","Conroy")
    matched = []
    for kic, observations in right.items():
        for c in observations:
            nominal=D(c["computed"])
            idx=[g for g in left.get(kic,[]) if abs(D(g["mid"])-nominal)<D(".045")]
            assert len(idx)<=1
            if idx:
                matched.append((kic,(D(idx[0]["mid"])-nominal)*DAY,D(c["observed_minus_computed_s"])))
    assert len(matched)==441 and len({x[0] for x in matched})==27
    errors={name:float(median(abs(diff-sign*oc) for _,diff,oc in matched))
            for name,sign in (("add",1),("computed",0),("subtract",-1))}
    return dict(matched=len(matched),systems=27,median_abs_seconds=errors,
                earlier_window=[56220,56248],measurement="J/AJ/150/178/Table2",comparison="J/AJ/147/45/Table1")


def phase(t, epoch, period):
    z=(D(t)-D(epoch))/D(period)
    return abs(z-round(z))


def neighborhood(kic, origin, positions_by_id):
    x,y=origin["ra"],origin["dec"]
    dist,key=min((separation(x,y,a,b),name) for name,(a,b) in positions_by_id.items())
    return dict(nearest=key,dist_arcsec=round(dist,5),same_id=("KIC/"+str(kic)) in positions_by_id)


def pair_at_cutoff(values):
    left = [v for v in values if D(v["mid"])<=START]
    right = [v for v in values if D(v["mid"])>START]
    if not left or not right:
        return None
    return left[-1],right[0]


def on_edge(event):
    """受原表有效范围限制的结果需另计，即使其拟合误差非常小。"""
    return event.get("observed_minus_computed_s") in {"-1439.770","1319.760"}


def inspect_case(kic,prior,coords,catalogues,old,gies,conroy):
    wrong,fp,multiple,reflected,depths,late,head = catalogues
    direct=prior["author"]=="Gies12"
    selected = gies if direct else conroy
    place = coords[kic]
    neighborhood_record = neighborhood(kic,place,old)
    row = dict(kic=kic,prior=prior,coordinates=place,old_positions=neighborhood_record,
               variable_depth=depths.get(kic),count_in_window=len(selected.get(kic,[])))
    if neighborhood_record["same_id"] or neighborhood_record["dist_arcsec"]<30:
        return row,"旧卷同星或近邻"
    for blocked,why in ((wrong,"经勘误的旧编号"),(fp,"已知污染源另有编号"),
                        (multiple,"后期标出多历元"),(reflected,"反射效应系统")):
        if kic in blocked:
            return dict(row,reference_case=blocked[kic]),why
    checks = [head[kic]] if direct else late.get(kic,[])
    if len(checks)!=1 or not checks[0]["t0"]:
        return dict(row,catalogue=checks),"后期目录不能唯一核对编号"
    verify = row["catalogue"] = checks[0]
    period = D(prior["period"])
    new_period = D(verify["period"])
    if abs(new_period/period-1)>D(".02"):
        return row,"两版周期相差超过百分之二"
    gap = phase(prior["epoch"],verify["t0"],new_period)
    row["epoch_phase_gap"]=float(gap)
    if gap>D(".20"):
        return row,"初始历元的主次食身份有歧义"
    events=selected.get(kic,[])
    pair=pair_at_cutoff(events)
    if not pair:
        return dict(row,unpaired=events),"指定时点前后没有完整测时"
    a,b=pair
    row.update(before=a,after=b)
    ta,tb=D(a["mid"]),D(b["mid"])
    ratio=(tb-ta)/period
    row["period_ratio"]=float(ratio)
    if abs(ratio-1)>D(".04"):
        return row,"未能证实相邻两个主食"
    if any(on_edge(event) for event in pair):
        return row,"测时偏差等于反复出现的编目边界值"
    for event in pair:
        epoch=D(event["mid"])
        assert D(56305)<epoch<D(56391)
        if not 0 < D(event["sigma_seconds"]) <= SIGMA:
            return row,"测时不确定度缺失或超过 150 秒"
        if abs(epoch-START)*DAY <= 2*D(event["sigma_seconds"]):
            return row,"观测与指定时点的先后关系不稳"
        check_time = event.get("computed",event["mid"])
        if phase(check_time,verify["t0"],new_period)>D(".20"):
            return row,"后期主食的相位定义不一致"
    if not direct:
        step = D(b["computed"])-D(a["computed"])
        row["nominal_step"]=str(step)
        if abs(step/new_period-1)>D(".02"):
            return row,"缺少相邻的名义主食时刻"
    else:
        group=[]
        for chosen in pair:
            t=D(chosen["mid"])
            relevant=[x for x in conroy.get(kic,[]) if abs(D(x["mid"])-t)<period/4]
            if len(relevant)>1:
                return row,"同次辅助测时不唯一"
            for c in relevant:
                diff=abs(D(c["mid"])-t)*1440
                precise=0<D(c["sigma_seconds"])<=SIGMA
                group.append(dict(against=chosen["source"]["recno"],gap_min=float(diff),precise=precise,at_limit=on_edge(c),**c))
        row["corroboration"]=group
        if any(item["precise"] and item["gap_min"]>MINUTES for item in group):
            return row,"对应的两篇精确测时相差超过五分钟"
    row["bjd_day"]=int(tb+D(".5"))
    return row,""


def unique_systems(accepted,excluded):
    """不同编号的邻星若周期、相位相同，只保留早期资料较新的记录，再按编号排。"""
    shared = []
    kept=[]
    for v in sorted(accepted,key=lambda x:(x["prior"]["author"]!="Gies12",x["kic"])):
        a=v["coordinates"]
        p=v["prior"]
        for u in kept:
            b=u["coordinates"]
            if abs(a["dec"]-b["dec"])>120/3600:
                continue
            dist=separation(a["ra"],a["dec"],b["ra"],b["dec"])
            t=u["prior"]
            if dist<=120:
                rel=abs(D(p["period"])/D(t["period"])-1)
                delta=phase(p["epoch"],t["epoch"],t["period"])
                shared.append(dict(ids=[u["kic"],v["kic"]],seconds=round(dist,5),
                                   relative=float(rel),phase=float(delta)))
                if rel<=D(".0001") and delta<=D(".01"):
                    excluded.append(dict(v,reason="相同相位周期的近邻信号",neighbor=shared[-1]))
                    break
        else:
            kept.append(v)
    return kept, shared


def assemble(row):
    prior=row["prior"]
    uid=opaque(["kepler-first",row["kic"]])
    data=dict(platform="Kepler 空间望远镜，绕日轨道",cutoff=int(CUTOFF),origin_bjd=int(ORIGIN),
              start=int(START),epoch=float(prior["epoch"]),period=float(prior["period"]))
    prompt=(f"为 {data['platform']}安排食双星主食观测。资料截止和预报起算均为 {CUTOFF}.0。"
            f"时刻统一用 BJD_TDB 减 {ORIGIN}，单位为日。已知早期一次主食中心为 {prior['epoch']}，"
            f"当时采用的周期为 {prior['period']} 日。直接预报 {START}.0 之后第一次主食的实测中心时刻。"
            f"误差不超过 {MINUTES} 分钟算命中。只交含 id 和数值 mid 的 JSON 对象，"
            "mid 采用上述日数，建议保留至少 6 位小数。弃答只填 id 和 abstain=true。")
    q=dict(id=uid,task="kepler_eb",cutoff=int(CUTOFF),input=data,prompt=prompt)
    k=dict(id=uid,group="KIC/"+str(row["kic"]),track="kepler_eb",split="holdout",
           family="Gies" if prior["author"]=="Gies12" else "Conroy",
           stratum=prior["morph"],tolerance_minutes=MINUTES,reference=dict(mid=float(row["after"]["mid"])),
           prompt_sha256=digest(compact(q)),evidence=row)
    return q,k


def fixed_file(destination, rows, expected):
    def hash_rows(items):
        key=sha256()
        for row in items:
            key.update((compact(row)+"\n").encode("utf8"))
        return key.hexdigest()
    value=hash_rows(rows)
    if expected and expected!=value:
        raise ValueError("冻结摘要不符 "+destination.name)
    if destination.exists():
        if hash_rows(records(destination))!=value:
            raise ValueError("与本版内容冲突 "+destination.name)
    else:
        pack_rows(destination,rows)
    return value


def derive():
    original,priors,positions_by_kic,pool = earlier()
    catalogs=later_catalogues()
    direct=timings("gies_final","Gies15",(56330,56380))
    shifts=timings("next?","Conroy",(56305,56391))
    previous=old_positions()
    out=[]
    excluded=[]
    for kic in sorted(pool|set(priors)):
        if kic not in priors:
            entries=original.get(kic,[])
            if len(entries)!=1 or entries[0]["number"]!=".00":
                cause="缺少可唯一使用的早表编号"
            elif not entries[0]["t0"]:
                cause="早表缺少主食历元"
            else:
                cause="椭球变量或尚未分类"
            excluded.append(dict(kic=kic,reason=cause,early=entries,coordinates=positions_by_kic[kic]))
            continue
        event,cause=inspect_case(kic,priors[kic],positions_by_kic,catalogs,previous,direct,shifts)
        if cause:
            excluded.append(dict(**event,reason=cause))
        else:
            out.append(event)
    chosen,near=unique_systems(out,excluded)
    identifiers=[x["kic"] for x in (chosen+excluded)]
    assert len(set(identifiers))==len(identifiers)==1284
    return chosen, excluded, near, priors, previous, direct, shifts


def make(preview=False):
    chosen, excluded, near, priors, previous, direct, shifts = derive()
    stats=dict(version=VERSION, pooled=len(chosen)+len(excluded),prior=len(priors),questions=len(chosen),groups=len(chosen),
               pre_sources=Counter(v["author"] for v in priors.values()),
               rows_in_window=dict(Gies=sum(map(len,direct.values())), Conroy=sum(map(len,shifts.values()))),
               measurement=Counter(x["after"]["author"] for x in chosen),
               morphology=Counter(x["prior"]["morph"] for x in chosen),
               excluded=len(excluded),reasons=Counter(v["reason"] for v in excluded),
               near_pairs=near,dist_to_old_min=min(v["old_positions"]["dist_arcsec"] for v in chosen),
               old_hosts=len(previous),separate_days=len({x["bjd_day"] for x in chosen}),
               dual_systems=sum(any(c["precise"] and not c["at_limit"] for c in v.get("corroboration",[])) for v in chosen),
               dual_points=sum(c["precise"] and not c["at_limit"] for v in chosen for c in v.get("corroboration",[])),
               change_depth=sum(v["variable_depth"] is not None for v in chosen),
               timing_check=controls(),protocol=file_hash(PROTOCOL))
    print(compact({key:value for key,value in stats.items() if key!="near_pairs"}))
    print("近邻对",len(near))
    if preview:
        return stats
    from .kepler_segments import audit
    local= audit(chosen,excluded)
    assert all(col["status"]=="dip" for row in local
               if any(why.startswith("index_") or why=="extreme_interior" for why in row["why"])
               for col in row["product"]["series"])
    stats["photometry_spotchecks"]=len(local)
    stats["manifest_sha256"]=file_hash(VAULT/"sources.jsonl.gz")
    stats["former_keys_sha256"]=file_hash(ROOT/"binary/private/keys.jsonl.gz")
    stats["former_hosts_sha256"]=file_hash(WORK/"nasa_ps.csv")
    pairs = [assemble(row) for row in chosen]
    assert len({q["id"]for q,k in pairs})==len(pairs)
    assert len({q["prompt"]for q,k in pairs})==len(pairs)
    freeze=VAULT/"counts.json"
    frozen=read(freeze) if freeze.exists() else {}
    if frozen and {k:v for k,v in frozen.items() if k!="jsonl_hash"}!=stats:
        raise ValueError("此版本已经冻结")
    files={
        FOLDER/"blind/questions.jsonl.gz": [q for q,k in sorted(pairs,key=lambda p:digest("1924/"+p[0]["id"]))],
        VAULT/"keys.jsonl.gz": [k for q,k in sorted(pairs,key=lambda p:p[1]["id"])],
        VAULT/"excluded.jsonl.gz": excluded,
        VAULT/"segments.jsonl.gz": local,
    }
    stats["jsonl_hash"]={path.name:fixed_file(path,rows,frozen.get("jsonl_hash",{}).get(path.name)) for path,rows in files.items()}
    if not frozen:
        put(freeze,stats)
    return stats


if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--preview",action="store_true")
    make(p.parse_args().preview)
