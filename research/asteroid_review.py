"""发布前从原件复核。此脚本只读取已冻结的首试，技术检查不进入成绩。"""
from collections import Counter,defaultdict
from datetime import date,timedelta
import re
from statistics import mean,median

from astrobench.files import compact,records,read,put,digest,WORK
from astrobench.archive import verify_attempt
from astrobench.score import ratio,ci
from research.asteroid import FOLDER,seconds
from research.registry import verify


def confirm():
    verify(suite="asteroid")
    questions={}
    inventory=set()
    refs=defaultdict(lambda:defaultdict(set))
    events=defaultdict(list)
    totals=Counter()
    for q in records(FOLDER/"blind/questions.jsonl.gz"):
        data=q["input"]
        assert set(q)=={"id","task","input","prompt","cutoff"}
        assert set(data)=={"planet","date","elements","star","stations"}
        assert q["id"] not in questions and data["planet"] not in inventory
        assert all(set(s)=={"lat","lon","code","aperture_mm","method"} for s in data["stations"])
        assert not any(k in compact(q) for k in ["Euraster","http://","https://","O+","P+","O-","raw_sha256"])
        assert date.fromisoformat(data["date"])-date.fromisoformat(q["cutoff"][:10])==timedelta(days=7)
        questions[q["id"]]=(digest(compact(q)),data["date"],q["cutoff"][:10],data["stations"],data["planet"])
        inventory.add(data["planet"])
    for key in records(FOLDER/"private/keys.jsonl.gz"):
        sha,day,cut,sites,body=questions.pop(key["id"])
        assert sha==key["prompt_sha256"] and key["group"]=="MP/"+str(body)
        ev=key["evidence"]
        assert ev["star_ref"]["available_by"]<=cut
        assert ev["orbit"]["orbit_source_date"]<=cut
        assert day<"2019"
        for rec in (ev["orbit"],ev["star_ref"],ev["star_ref"].get("checked_at")):
            if rec:
                refs[rec["file"]][rec["row"]].add(rec["sha256"])
        ok=key["reference"]["seen_sites"]
        assert len(sites)==len(key["codes"]) and {s["code"] for s in sites}==set(key["codes"])
        assert ok==sorted(code for code,row in key["codes"].items() if row["code"]=="O+")
        assert len({r["site_block"] for r in key["codes"].values()})==len(sites)
        assert len({r["observer_block"] for r in key["codes"].values()})==len(sites)
        for v in key["codes"].values():
            typ=v["code"]
            assert typ in ("O-","O+")
            t0,t1=seconds(v["start"]),seconds(v["end"])
            assert 30<=t1-t0<=7200
            if typ=="O+":
                d,r=seconds(v["d"]),seconds(v["r"])
                assert t0<=d<r<=t1 and abs((r-d)-float(v["duration"]))<=.25
            totals[typ]+=1
        loc=ev["event"]
        events[loc["file"]].append((loc,body,day,key["codes"]))
    assert not questions
    # 独立于原始表的列解释，重新读取每一物理行；不使用缓存行摘要作为计算输入。
    lines=0
    for file,index in refs.items():
        with (WORK/file).open("rb") as stream:
            for line,raw in enumerate(stream,1):
                if line in index:
                    assert index.pop(line)=={digest(raw.rstrip(b"\n\r"))},(file,line)
                    lines+=1
        assert not index
    from research.euraster_parse import segments
    for file,check in events.items():
        units={(e["anchor"],e["sha256"]):e for e in segments(WORK/file)}
        for loc,body,day,points in check:
            unit=units[loc["anchor"],loc["sha256"]]
            assert unit["day"]==day and int(unit["number"])==body
            for row in points.values():
                other=unit["lines"][row["order"]-1]
                assert row["raw_sha256"]==other["sha256"] and not other["remark"]
                assert row["code"]==other["code"] and row["start"]==other["start"] and row["end"]==other["end"]
    counts=read(FOLDER/"private/counts.json")
    omitted=sum(1 for _ in records(FOLDER/"private/excluded.jsonl.gz"))
    assert omitted+len(inventory)==counts["events_examined"]
    assert len(inventory)==counts["groups"] and totals["O+"]==counts["positive"]
    assert sum(totals.values())==counts["stations"]
    return dict(events=len(inventory),omitted=omitted,astrometry_rows=lines,station_reports=totals)


def diagnostics():
    """附加的均衡诊断。统一使用同一批已评分的事件，不能算作另一套样本。"""
    baseline={}
    comparisons={}
    for name in ("negative","science","network","coin"):
        directory=FOLDER/"runs/v10"/name
        info=verify_attempt(directory)
        assert info["status"]=="scored" and info["attempt"]=="first"
        items=list(records(directory/"by_item.jsonl.gz"))
        index=read(directory/"summary.json")["partitions"][0]
        assert index["summary"]["n"]==len(items)
        if name=="negative":
            baseline={x["id"]:x["score"] for x in items}
        assert {x["id"] for x in items}==set(baseline)
        pos=[x for x in items if x["total_sites"]]
        neg=[x for x in items if not x["total_sites"]]
        d=Counter(x["exact"]-baseline[x["id"]] for x in items)
        balanced=(mean(x["exact"] for x in pos)+mean(x["exact"] for x in neg))/2
        # 只查找至少一个站的判定，与必须列对每个站的严格指标分栏。
        any_positive=sum(x["status"]=="answered" and
            (x["site_tp"]>0 or x["site_tn"]<x["stations"]-x["total_sites"]) for x in pos)
        any_negative=sum(x["exact"] for x in neg)
        bydate=defaultdict(list)
        for x in items:
            bydate[x["day_block"]].append(x["exact"]-baseline[x["id"]])
        macro=[mean(bydate[k]) for k in sorted(bydate)]
        comparisons[name]=dict(exact=index["summary"]["strict_hits"],positive_event_exact=sum(x["exact"] for x in pos),
          negative_event_exact=any_negative,n_positive=len(pos),n_negative=len(neg),positive_any=any_positive,
          exact_balanced_by_presence=round(balanced,6),
          presence_balanced=round((any_positive/len(pos)+any_negative/len(neg))/2,6),
          site_balanced=index["summary"]["site_balanced_accuracy"],
          versus_negative=dict(wins=d[1],losses=d[-1],same=d[0],days=len(bydate),
                             day_macro_gap=round(mean(macro),6),day_ci95=ci(macro)))
    return comparisons


if __name__=="__main__":
    report=confirm()
    print(compact(report))
    report["trials"]=diagnostics()
    for key,data in report["trials"].items():
        print(key,data["exact"],data["positive_event_exact"],data["site_balanced"],data["exact_balanced_by_presence"])
    put(FOLDER/"private/review.json",report)
