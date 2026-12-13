"""不使用出卷程序的选择函数，按公开观测行重新确定跨越起点的相邻两次主食。"""
from collections import Counter, defaultdict
from decimal import Decimal as D
from functools import lru_cache
from statistics import median,mean
import csv
import gzip
import hashlib

from astrobench.files import ROOT,WORK,records,put,file_hash,read,digest,compact
from astrobench.archive import verify_attempt
from .kepler_segments import sample

FOLDER=ROOT/"kepler_eb"
VAULT=FOLDER/"private"
PAPER=FOLDER/"blind/questions.jsonl.gz"
KEYS=VAULT/"keys.jsonl.gz"
ORIGIN=D(2400000)
DAY=D(86400)
T0=D(56344)


@lru_cache(maxsize=16)
def table(path):
    return (WORK/path).read_text("utf-8-sig").splitlines()


def fields(loc,kic):
    raw=table(loc["file"])[loc["line"]-1]
    result=[s.strip() for s in raw.split("\t")]
    assert digest(raw)==loc["sha256"] and int(result[0])==loc["recno"] and int(result[1])==kic
    return result


def read_all(stem):
    for path in sorted((WORK/"keb").glob(stem+".tsv")):
        with path.open(encoding="utf8") as src:
            for line in csv.reader(src,delimiter="\t"):
                if line and line[0].strip().isdigit():
                    yield [v.strip() for v in line]


def decode(line,channel):
    if channel=="Gies":
        assert line[2]=="1"
        return D(line[3])-ORIGIN,D(line[4])*DAY
    assert line[5]=="1"
    return (D(line[2])*DAY+D(line[3]))/DAY, D(line[4])


def check_selected(questions,keys):
    info = read(VAULT/"counts.json")
    assert info["protocol"]==file_hash(ROOT/"research/kepler_eb_protocol.md")
    assert info["manifest_sha256"]==file_hash(VAULT/"sources.jsonl.gz")
    assert info["former_keys_sha256"]==file_hash(ROOT/"binary/private/keys.jsonl.gz")
    assert info["former_hosts_sha256"]==file_hash(WORK/"nasa_ps.csv")
    for p in (PAPER,KEYS,VAULT/"excluded.jsonl.gz",VAULT/"segments.jsonl.gz"):
        with gzip.open(p,"rb")as stream:
            assert hashlib.file_digest(stream,"sha256").hexdigest()==info["jsonl_hash"][p.name]
    assert len(questions)==len(keys)==info["groups"]==info["questions"] and questions.keys()==keys.keys()
    indexed={}
    bracket=defaultdict(dict)
    boundary=Counter()
    for stem,channel in (("next?","Conroy"),("gies_final","Gies")):
        for line in read_all(stem):
            key=(channel,int(line[0]))
            if key in indexed:
                assert indexed[key]==line
                continue
            indexed[key]=line
            t,error=decode(line,channel)
            if channel=="Conroy" and line[3] in {"1319.760","-1439.770"}:
                boundary[line[3]]+=1
            bracket[channel,int(line[1])][t]=(int(line[0]),error)
    # 观测查询的两个独立窄窗只按记录号核对，预防合并时遗漏或错列。
    second=Counter()
    relevant={item["evidence"]["kic"]for item in keys.values()}
    for tag,channel in (("taiprimary","Gies"),("searchlate","Conroy")):
        for row in read_all(tag):
            if int(row[1]) not in relevant:
                continue
            assert row[:2]==indexed[channel,int(row[0])][:2]
            second[channel]+=1
    cohort=set()
    counted=Counter()
    gaps=[]
    close_count=0
    for uid,key in keys.items():
        q=questions[uid]
        assert key["prompt_sha256"]==digest(compact(q)) and q["task"]=="kepler_eb"
        assert set(q)=={"id","task","input","cutoff","prompt"}
        assert set(q["input"])=={"platform","cutoff","start","origin_bjd","epoch","period"}
        data=q["input"]
        assert data["origin_bjd"]==ORIGIN and data["start"]==T0 and data["cutoff"]==q["cutoff"]==56300
        e=key["evidence"]
        kic=e["kic"]
        assert kic not in cohort and key["group"]=="KIC/"+str(kic)
        cohort.add(kic)
        chan=key["family"]
        src=fields(e["prior"]["source"],kic)
        if chan=="Gies":
            assert src[2]=="P"
            period=D(src[5])
        else:
            assert src[2]==".00" and src[5]==key["stratum"] and src[5] in {"D","SD","OC"}
            period=D(src[4])
        assert D(str(data["period"]))==period
        assert abs((D(str(data["epoch"]))-D(src[3]))*DAY-D("66.184"))<D(".00001")
        assert D(src[3])<56109 and e["old_positions"]["dist_arcsec"]>=30
        verify=fields(e["catalogue"]["source"],kic)
        assert D(verify[4])==D(e["catalogue"]["period"])
        times=bracket[chan,kic]
        a=max(t for t in times if t<=T0)
        b=min(t for t in times if t>T0)
        for t,which in ((a,"before"),(b,"after")):
            recno,sigma=times[t]
            record=e[which]
            raw=fields(record["source"],kic)
            assert raw==indexed[chan,recno] and D(record["sigma_seconds"])==sigma
            assert 0 < sigma <= 150 and abs(t-T0)*DAY>2*sigma
            assert abs(D(record["mid"])-t)<=D("5.001e-11")
            if chan=="Conroy":
                assert raw[3] not in {"1319.760","-1439.770"}
            counted[chan]+=1
        assert D(".96") <= (b-a)/period <= D("1.04")
        assert abs(b-D(str(key["reference"]["mid"])))<=D("5.01e-11")
        if min(b-T0,T0-a)*1440 <= 5:
            close_count+=1
        for other in e.get("corroboration",[]):
            raw=fields(other["source"],kic)
            t,sigma=decode(raw,"Conroy")
            if sigma<=150 and raw[3] not in {"1319.760","-1439.770"}:
                gap=min(abs(a-t),abs(b-t))*1440
                assert gap<=5 and abs(gap-D(str(other["gap_min"])))<D(".0000001")
                gaps.append(float(gap))
    assert len(gaps)==info["dual_points"]
    excluded=Counter()
    for item in records(VAULT/"excluded.jsonl.gz"):
        assert item["kic"] not in cohort
        cohort.add(item["kic"])
        excluded[item["reason"]]+=1
    assert excluded==info["reasons"] and len(cohort)==info["pooled"]
    return dict(pre_and_post_rows=counted,verified_observations=sum(counted.values()),
                second_query=second,raw_extremes=boundary,within_5min_of_boundary=close_count,
                corroborating_events=len(gaps),median_gap_min=round(median(gaps),6),max_gap_min=round(max(gaps),6))


def photometry():
    checked=[]
    size=0
    for req in records(VAULT/"segments.jsonl.gz"):
        k=req["kic"]
        src=fields(req["source"],k)
        t,_=decode(src,"Gies" if "/150/" in req["source"]["table"] else "Conroy")
        assert abs(D(req["center"])-t)<D("5.01e-11")
        verify=sample(k,float(req["center"]),float(req["period"]))
        assert req["product"]==verify
        size+=sum(verify[p]["bytes"]for p in ("header","slice"))
        checked.append(dict(kic=k,why=req["why"],support=[x["status"]for x in verify["series"]],
                     lowest_offset_minutes=[x.get("minimum_offset_minutes") for x in verify["series"]]))
    return dict(products=len(checked),raw_bytes=size,pieces=2*len(checked),rows=73*len(checked),checks=checked)


def summary(rows):
    errors=[r[0] for r in rows]
    return dict(n=len(rows),within={str(t):sum(x<=t for x in errors) for t in (1,5,10,30,60)},
                median_min=round(median(errors),6),mae_min=round(mean(errors),6),
                p90_min=round(sorted(errors)[(9*len(errors)+9)//10-1],6),
                far_side=sum(r[0]>r[1]*720 for r in rows))


def trials(questions,keys):
    results={}
    for method in ("science","coin","abstain"):
        dest=FOLDER/"runs/v10"/method
        info=verify_attempt(dest)
        assert info["status"]=="scored" and info["suite"]=="kepler_eb"
        assert info["attempt"]=="first" and info["grading"]["keys_sha256"]==file_hash(KEYS)
        assert file_hash(dest/"inputs.jsonl.gz")==file_hash(PAPER)
        answers={r["id"]:r for r in records(dest/"answers.jsonl")}
        rows={r["id"]:r for r in records(dest/"by_item.jsonl.gz")}
        assert rows.keys()==answers.keys()==keys.keys()
        checked=set()
        grouped=defaultdict(list)
        shifts=defaultdict(Counter)
        rounding=defaultdict(list)
        for trace in records(dest/"trace.jsonl.gz"):
            uid=trace["id"]
            key=keys[uid]
            q=questions[uid]
            assert trace["request"]==q and uid not in checked and trace["output"]==answers[uid]
            checked.add(uid)
            entry=rows[uid]
            if method=="abstain":
                assert answers[uid]["abstain"] is True and not entry["exact"] and entry["status"]=="abstained"
                continue
            assert entry["status"]=="answered" and entry["group"]==key["group"]
            data=q["input"]
            period=D(str(data["period"]))
            start=D(str(data["start"]))
            epoch=D(str(data["epoch"]))
            cycle=int((start-epoch)/period)+1
            predicted=epoch+cycle*period if method=="science" else start+period/2
            actual=D(str(key["reference"]["mid"]))
            value=D(str(answers[uid]["mid"]))
            assert abs(value-predicted)<D("1e-10") and value>start
            err=(value-actual)*1440
            assert entry["error_minutes"]==float(abs(err)) and entry["exact"]==int(abs(err)<=5)
            family=key["family"]
            ev=key["evidence"]
            min_gap=min(actual-start,start-D(ev["before"]["mid"]))
            periods=("short" if period<D(".5") else "medium" if period<1 else "long")
            for name in (family,family+"/"+periods,family+"/"+key["stratum"],
                         family+("/boundary" if min_gap*1440<=5 else "/inside"),
                         family+("/high_sigma" if D(ev["after"]["sigma_seconds"])>60 else "/low_sigma")):
                grouped[name].append((float(abs(err)),float(period)))
            if method=="science":
                # 只作灵敏度分析，不改变首试输入或重新给分。
                for lag in (D("-67.184"),D("0"),D("67.184")):
                    shifts[family][str(lag)]+=int(abs(err-lag/60)<=5)
                uncorrected=epoch-D("66.184")/DAY
                n=int((start-uncorrected)/period)+1
                shifts[family]["no_clock_adjustment"]+=int(abs(uncorrected+n*period-actual)*1440<=5)
                digits=-D(ev["prior"]["period"]).as_tuple().exponent
                rounding[family].append(float(D(".5")*D(10)**(-digits)*cycle*1440))
        assert checked==set(keys)
        report=read(dest/"summary.json")["partitions"]
        for part in report:
            count=sum(r["exact"] for r in rows.values() if r["family"]==part["family"])
            assert part["summary"]["strict_hits"]==count
        results[method]=dict(traces=len(checked),by_group={n:summary(v)for n,v in grouped.items()},
                             time_shifts=shifts,period_rounding_min={n:[round(median(v),7),round(max(v),7)]for n,v in rounding.items()})
    return results


def run():
    keys={r["id"]:r for r in records(KEYS)}
    questions={r["id"]:r for r in records(PAPER)}
    evidence=check_selected(questions,keys)
    local=photometry()
    runs=trials(questions,keys)
    print(compact(evidence))
    print(compact({k:v for k,v in local.items()if k!="checks"}))
    science=runs["science"]
    print(compact({k:v for k,v in science.items() if k!="by_group"}))
    print(compact({k:v for k,v in science["by_group"].items() if "/" not in k or k.endswith("/inside")}))
    put(VAULT/"review.json", dict(rows=evidence,segments=local,trials=runs))


if __name__=="__main__":
    run()
