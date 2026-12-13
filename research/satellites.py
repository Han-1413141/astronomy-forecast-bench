"""按实测光度最低分钟建立跨行星独立扩展。"""
import argparse
from datetime import date,timedelta
from collections import defaultdict,Counter
from pathlib import Path

from astrobench.files import ROOT,WORK,digest,compact,put,read,records,file_hash
from astrobench.packed import pack_rows
from astrobench.forms import opaque
from research.other_curves import pool,Reject,TABLE,SOURCE_TABLE
from research.curve_crosscheck import attribution,ambiguity
from research.campaign21 import catalogue,POOL

FOLDER=ROOT/"satellites"
LABEL={"Jupiter":"木星","Saturn":"土星","Uranus":"天王星"}
PREFIX={"Jupiter":"木卫","Saturn":"土卫","Uranus":"天卫"}
VERSION="1.0.0"


def make(entry):
    day=entry["day"]
    planet=entry["planet"]
    a,action,b=entry["event"]
    name=PREFIX[planet]
    front=name+"零一二三四五六七八"[int(a)]
    back=name+"零一二三四五六七八"[int(b)]
    cutoff=(date.fromisoformat(day)-timedelta(days=7)).isoformat()+"T00:00:00Z"
    ident=opaque(["other_moons",planet,day,entry["event"]])
    description=(front+"掩蔽"+back if action=="O" else back+"进入"+front+"投下的影子")
    data=dict(day=day,planet=planet,lat=entry["lat"],lon=entry["lon"],front=int(a),back=int(b),
              event="eclipse" if action=="E" else "occultation",target="sampled_minute")
    text=(f"你在安排{LABEL[planet]}的地面测光。起算与信息截止为 {cutoff}。"
          f"给定观测站纬度 {entry['lat']}°、经度 {entry['lon']}°，北、东为正。"
          f"预报 {day} 这个 UTC 日{description}时，地面接收的光变在哪一分钟最暗。"
          "取太阳中心在地平线下方、母行星中心在地平线以上的那次。按 UTC 自然分钟分桶，"
          "每分钟至少三个不同时间的测量。取实测相对光通量中位数最低的一分钟，以第 30 秒为代表。"
          "绝对误差不超过 120 秒算命中。只交 JSON 对象，含 id 和 utc，"
          "时刻写为 YYYY-MM-DDTHH:MM:SSZ。弃答只填 id 和 abstain=true。")
    question=dict(id=ident,task="satellites",cutoff=cutoff,input=data,prompt=text)
    evidence=dict(measurement=entry["proof"],location=entry["site"],others=entry["supports"])
    key=dict(id=ident,group=entry["group"],track="satellites",family=entry["source"],
             split="test",stratum=data["event"],reference=dict(utc=entry["utc"]),tolerance_s=120,
             evidence=evidence,prompt_sha256=digest(compact(question)))
    return question,key


def filter_curves():
    available=defaultdict(list)
    rejected=[]
    for entry,audit in pool():
        if not entry:
            rejected.append(audit)
            continue
        try:
            attribution(entry)
            ambiguity(entry)
        except Reject as error:
            rejected.append(dict(audit,reason=str(error)))
        else:
            available[entry["group"]].append(entry)
    chosen=[]
    # 同日同一遮挡次序只能有一个被计分的事件。预先按测光采样间隔及文件名打破平手。
    for group,options in sorted(available.items()):
        times=[x["proof"]["measured"]["seconds"]for x in options]
        if max(times)-min(times)>120:
            for x in options:
                rejected.append(dict(x["proof"],reason="同场多站的合格最低分钟相差超过两分钟"))
            continue
        candidates=sorted(options,key=lambda x:(x["proof"]["cadence_s"],digest(x["proof"]["file"])))
        representative=candidates[0]
        representative["supports"]=[dict(location=e["site"],measurement=e["proof"]) for e in candidates[1:]]
        chosen.append(representative)
    # 只以公开事件标识核对旧卷，真值不参与选取。
    main=set()
    for q in records(ROOT/"blind/questions.jsonl"):
        if q["task"]!="mutual":continue
        p=q["input"]
        main.add("Jupiter/"+p["day"]+"/"+str(p["front"])+("O" if p["event"]=="occultation" else "E")+str(p["back"]))
    assert len(main)==556
    assert not ({x["group"] for x in chosen}&main)
    return chosen,rejected


def prepare(preview=False):
    chosen,rejected=filter_curves()
    artifacts=[q["proof"] for q in chosen]
    artifacts.extend(e["measurement"] for q in chosen for e in q["supports"])
    all_files=artifacts+rejected
    by_group=Counter(x["source"] for x in chosen)
    collective=Counter(x["planet"] for x in chosen)
    series=Counter(x["campaign"] for x in all_files)
    reasons=Counter(x["reason"] for x in rejected)
    pairs={(x["planet"],tuple(sorted(x["event"][::2]))) for x in chosen}
    dayset={x["day"]for x in chosen}
    stats=dict(version=VERSION,questions=len(chosen),groups=len(chosen),dates=len(dayset),
               unique_pairs=len(pairs),curves_reviewed=len(all_files),by_campaign=series,
               by_planet=collective,by_family=by_group,accepted_curves=len(artifacts),
               corroborating_curves=len(artifacts)-len(chosen),rejected=len(rejected),reasons=reasons,
               multi_site_or_channel=sum(bool(x["supports"]) for x in chosen),
               dates_min_max=[min(dayset),max(dayset)],station_table_sha256=file_hash(TABLE),
               site_papers_sha256=file_hash(SOURCE_TABLE),catani_table4=file_hash(ROOT/"research/catani_t4.psv"),
               pre_event_controls_sha256=file_hash(FOLDER/"controls/predictions.jsonl.gz"),
               unique_station_positions=len({(x["lat"],x["lon"]) for x in chosen}))
    print("曲线",len(all_files),"筛入",len(artifacts),"分组",len(chosen),by_group)
    _,statuses=catalogue()
    unprocessed={f:why for f,why in statuses.items() if not (POOL/f).exists()}
    print("未提取",len(unprocessed),"几何及归属争议",{reason:n for reason,n in reasons.items()
          if "候选" in reason or "登记" in reason or "同场" in reason})
    stats["campaign21_unprocessed"]=len(unprocessed)
    if preview:
        return
    secret=FOLDER/"private"
    sources={r["file"]:r for r in records(secret/"sources.jsonl.gz")}
    stats["source_sha256"]=file_hash(secret/"sources.jsonl.gz")
    assert all(sources[v["file"]]["sha256"]==v["sha256"] for v in all_files)
    assert len(all_files)==len({v["file"] for v in all_files})
    assert len(chosen)==len(set(v["group"] for v in chosen))
    assert len(chosen)==len({make(e)[0]["id"]for e in chosen})
    if (secret/"counts.json").exists() and read(secret/"counts.json")!=stats:
        raise ValueError("已冻结版本发生变化，请另建版本")
    pack_rows(FOLDER/"blind/questions.jsonl.gz",(make(x)[0] for x in sorted(chosen,key=lambda e:digest("6131"+e["group"]))))
    pack_rows(secret/"keys.jsonl.gz",(make(x)[1] for x in chosen))
    pack_rows(secret/"excluded.jsonl.gz",rejected)
    put(secret/"campaign21_candidates.json",unprocessed)
    record_backups(unprocessed, {x["group"] for x in chosen})
    put(secret/"counts.json",stats)


def record_backups(unprocessed, groups):
    reason_counts=Counter()
    for code in unprocessed.values():
        if "Jupiter/"+code in groups:
            reason_counts["已入选事件的同场备用文件"] += 1
        else:
            reason_counts[code] += 1
    put(FOLDER/"private/campaign21_status.json",reason_counts)


if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--preview",action="store_true")
    prepare(p.parse_args().preview)
