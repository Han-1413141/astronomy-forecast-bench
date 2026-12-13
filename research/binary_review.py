"""逐行追溯食双星的原始测时，重读字节区间，独立核验各试次。"""
from collections import Counter, defaultdict
from decimal import Decimal as D
from functools import lru_cache
import argparse
import gzip
import hashlib
import re
from statistics import mean, median

from astrobench.archive import verify_attempt
from astrobench.files import ROOT, WORK, compact, digest, file_hash, put, read, records
from .tess_slices import CACHE, range_get, scene, store_segment, uri

FOLDER = ROOT/"binary"
BLIND = FOLDER / "blind/questions.jsonl.gz"
PRIVATE = FOLDER / "private"
KEYS = PRIVATE/"keys.jsonl.gz"
PROBES = PRIVATE/"slices.jsonl.gz"
COUNT = PRIVATE/"counts.json"


def fingerprint(path):
    with gzip.open(path, "rb") as f:
        return hashlib.file_digest(f, "sha256").hexdigest()


def segments(tic, restore=False):
    """仅由本版冻结的索引读取缺失片段，保留初次读取的元数据和重取时间。"""
    import requests
    from astrobench.storage import check_room
    from time import sleep

    assert fingerprint(PROBES) == read(COUNT)["jsonl_hash"][PROBES.name]
    selected = [x for x in records(PROBES) if x["tic"] == tic]
    if not selected:
        raise ValueError("未登记的 TIC")
    with requests.Session() as session:
        for event in selected:
            for name in ("header", "slice"):
                rec = event["source"][name]
                path = (WORK/rec["file"]).resolve()
                assert path.parent == CACHE.resolve() and path.suffix == ".gz"
                assert uri(event["product"]) == rec["url"]
                if path.exists() and path.with_suffix(".json").exists():
                    assert digest(gzip.decompress(path.read_bytes())) == rec["sha256"]
                    continue
                if not restore:
                    raise FileNotFoundError(path)
                a,b = map(int,re.fullmatch(r"bytes (\d+)-(\d+)/\d+",rec["range"]).groups())
                old_meta = {k:rec[k] for k in ("url","range","etag","timestamp","sha256")}
                new,data = range_get(session,rec["url"],a,b,rec["etag"])
                if any(new[k]!=v for k,v in old_meta.items() if k!="timestamp"):
                    raise ValueError("原公开产品已变化")
                check_room()
                put(CACHE/(path.stem+".restored_"+digest(new["timestamp"])[:16]+".json"),new)
                store_segment(path, old_meta, data)
                sleep(.9)
            request = scene(event["product"],float(event["obs"]["bjd"]))
            assert all(request[k]==event[k] for k in request)


@lru_cache(maxsize=12)
def text_table(name):
    return (WORK/name).read_text("utf-8-sig").splitlines()


def original(src, tic):
    line = text_table(src["file"])[src["line"] - 1]
    assert digest(line) == src["sha256"]
    fields = [v.strip() for v in line.split("\t")]
    assert int(fields[0]) == src["recno"] and int(fields[1]) == tic
    return fields


def time_entry(row,tic):
    f = original(row["source"],tic)
    assert (row["bjd"], row["lower_day"], row["upper_day"], row["cycle"]) == (f[2],f[3],f[4],int(f[5]))
    return D(f[2]) - 2457000, max(D(f[3]),D(f[4]))*1440


def check_photometry():
    tally = Counter()
    row_count = 0
    bytes_read = 0
    regions = set()
    for event in records(PROBES):
        tic = event["tic"]
        center,_ = time_entry(event["obs"],tic)
        check = scene(event["product"],float(center+2457000))
        assert all(event[k]==check[k] for k in check)
        src = event["source"]
        assert src["step_s"] == 120 and src["bjdref"] == "2457000" and src["timesys"] == "TDB"
        row_count += src["last_record"] - src["first_record"] + 1
        for side in ("header","slice"):
            region = src[side]
            if region["file"] not in regions:
                bytes_read += region["bytes"]
                regions.add(region["file"])
        label = event["category"]
        tags = [r["status"] for r in event["sampling"]]
        if all(x=="dip" for x in tags):
            tally[label+"_dip"] += 1
        elif not event["sampling"][0]["center_count"]:
            tally[label+"_no_center"] += 1
        else:
            tally[label+"_other"] += 1
    return dict(segments=len(regions), uncompressed_bytes=bytes_read, table_rows=row_count, checks=tally)


def check_sources(questions, keys):
    base = read(COUNT)
    for path in (BLIND, KEYS, PROBES, PRIVATE/"excluded.jsonl.gz"):
        assert fingerprint(path)==base["jsonl_hash"][path.name]
    assert file_hash(PRIVATE/"sources.jsonl.gz") == base["manifest_sha256"]
    assert file_hash(ROOT/"research/binary_protocol.md") == base["protocol"]
    assert file_hash(WORK/"nasa_ps.csv")==base["old_ps_sha256"]
    host_ids = set()
    c1, c2, pre_cutoff = set(), set(), set()
    disagreements = []
    gaps = []
    by_day = Counter()
    for uid,key in keys.items():
        q = questions[uid]
        data = q["input"]
        e = key["evidence"]
        tic = e["tic"]
        assert digest(compact(q))==key["prompt_sha256"] and q["task"]=="binary"
        assert data["cutoff"]==q["cutoff"]==2630 and int(data["origin_bjd"])==2457000
        assert set(q)=={"id","task","cutoff","input","prompt"}
        assert set(data)=={"cutoff","cycle","epoch","period","origin_bjd","uncertainty_epoch",
                           "uncertainty_period","platform"}
        assert key["group"]=="TIC/"+str(tic) and tic not in host_ids
        host_ids.add(tic)
        p = original(e["prior"]["source"],tic)
        assert p[2]=="1" and p[4][:10]<"2022-01-01"
        assert [D(p[i]) for i in range(7,11)] == [D(str(data[k])) for k in (
            "epoch","uncertainty_epoch","period","uncertainty_period")]
        copied = original(e["prior"]["later_corroboration"],tic)
        assert (D(p[7]),D(p[9])) == (D(copied[2]),D(copied[3]))
        assert e["prefix"]
        for anchor in e["prefix"]:
            tick,_ = time_entry(anchor,tic)
            assert tick<2630 and anchor["cycle"] in (1,2,3)
            assert abs((tick-D(p[7]))/D(p[9])-anchor["cycle"]-e["cycle_offset"])<=D(".1")
            pre_cutoff.add(anchor["source"]["recno"])
        t,err = time_entry(e["measurement"],tic)
        by_day[int(t + D(".5"))] += 1
        assert t == D(str(key["reference"]["mid"])) and err<=D("2.5") and t>=2660
        assert data["cycle"] == e["measurement"]["cycle"] + e["cycle_offset"]
        assert abs(t-D(p[7])-data["cycle"]*D(p[9])) < D(p[9])/4
        c1.add(e["measurement"]["source"]["recno"])
        w = e["window"]
        line = text_table(w["file"])[w["line"] - 1]
        assert digest(line)==w["sha256"] and int(line.split(",")[0])==w["sector"]
        m = e["mast"]
        row = read(WORK / m["file"])["data"][m["data_index"]]
        assert all(m[k]==v for k,v in row.items()) and digest(compact(row)) == m["entry_sha256"]
        assert 49<=w["sector"]==row["sequence_number"]<=80 and int(row["target_name"])==tic
        mjd = float(t)+56999.5
        assert row["t_min"] - 1/96 <= mjd <= row["t_max"]+1/96
        supported = []
        for r in e["checks"]:
            other = original(r["source"],tic)
            assert (other[2],other[3],other[4],other[5])==(r["photometry"],r["bjd"],r["sigma_day"],r["cycle"])
            if D(other[4])*1440 <= D("2.5"):
                gap = abs(D(other[3])-2457000-t)*1440
                assert gap<=5 and D(other[5])%1==0
                gaps.append(float(gap))
                supported.append(other[2])
                c2.add(r["source"]["recno"])
        if supported:
            assert sorted(supported)==["pdc","sap"] and key["stratum"]=="corroborated"
        else:
            assert key["stratum"]=="single" and all(r["status"]=="dip" for r in e["raw_check"]["sampling"])
    for x in records(PRIVATE/"excluded.jsonl.gz"):
        assert x["tic"] not in host_ids
        host_ids.add(x["tic"])
        if "拟合分歧" in x["reason"]:
            tic = x["tic"]
            t,_ = time_entry(x["disputed"],tic)
            offsets = []
            for check in x["checks"]:
                line = original(check["source"],tic)
                if D(line[4])*1440 <= D("2.5"):
                    offsets.append(float((D(line[3])-2457000-t)*1440))
            assert max(map(abs,offsets))>5
            disagreements.append(dict(tic=tic,fit_minus_C1_minutes=offsets,
                measured=[v.get("local_min_offset_min") for v in x["raw_check"]["sampling"]]))
    assert base["systems"] == len(host_ids) and len(c1)==len(keys)
    return dict(systems=len(host_ids), programme=len(keys), days=len(by_day), prior_events=len(pre_cutoff),
                measured_C1=len(c1), compared_C2=len(c2), worst_gap_min=max(gaps), median_gap_min=median(gaps),
                events_disputed=disagreements)


def metrics(errors):
    return dict(n=len(errors),hits=sum(x<=5 for x in errors),
                median_min=round(median(errors),6) if errors else None,
                mae_min=round(mean(errors),6) if errors else None,
                thresholds={str(n):sum(x<=n for x in errors) for n in (1,5,10,30,60)})


def trials(questions,keys):
    out = {}
    for name in ("science","coin","abstain"):
        folder = FOLDER / "runs/v10" / name
        report = verify_attempt(folder)
        assert report["grading"]["keys_sha256"]==file_hash(KEYS)
        assert report["attempt"]=="first" and report["status"]=="scored" and report["suite"]=="binary"
        assert file_hash(folder/"inputs.jsonl.gz")==file_hash(BLIND)
        answers = {r["id"]:r for r in records(folder/"answers.jsonl")}
        items = {r["id"]:r for r in records(folder/"by_item.jsonl.gz")}
        index = defaultdict(list)
        assert set(items)==set(keys)==set(answers)
        checked = set()
        sectors = defaultdict(list)
        for row in records(folder/"trace.jsonl.gz"):
            code = row["id"]
            assert code not in checked and row["request"]==questions[code] and row["output"]==answers[code]
            checked.add(code)
            obs = keys[code]["evidence"]
            marked = items[code]
            sec = str(obs["window"]["sector"])
            assert marked["sector_block"] == sec
            if name=="abstain":
                assert answers[code]["abstain"] and marked["status"]=="abstained" and marked["exact"]==0
                continue
            inp=questions[code]["input"]
            ref = D(obs["measurement"]["bjd"])-2457000
            pred = D(str(answers[code]["mid"]))
            unrounded = D(obs["prior"]["epoch"])+D(obs["prior"]["period"])*inp["cycle"]
            expected = unrounded if name=="science" else D(int(unrounded))+D(".5")
            assert abs(expected-pred) < D("1e-10")
            err = float(1440*abs(pred-ref))
            assert marked["error_minutes"]==err and marked["exact"]==int(err<=5)
            sectors[sec].append(int(err<=5))
            index["all"].append(err)
            index[keys[code]["stratum"]].append(err)
            index["reselected" if "first_incomplete" in obs else "initial"].append(err)
            index["shifted" if obs["cycle_offset"] else "original"].append(err)
            span = (ref-2630)
            index["within_year" if span<=365 else "after_year"].append(err)
        assert checked == set(keys)
        result = read(folder/"summary.json")["partitions"][0]["summary"]
        assert result["n"] == len(keys) and result["strict_hits"]==sum(x["exact"] for x in items.values())
        out[name] = dict(traces=len(checked),answered=result["answered"],strict_hits=result["strict_hits"],
                         ratings={group:metrics(v) for group,v in index.items()})
        if sectors:
            without = {k:mean(hit for other,arr in sectors.items() if k!=other for hit in arr) for k in sectors}
            out[name].update(sectors=len(sectors),macro_by_sector=round(mean(mean(v) for v in sectors.values()),6),
                             drop_one_sector_range=[round(f(without.values()),6) for f in (min,max)])
    return out


def run():
    questions = {q["id"]:q for q in records(BLIND)}
    keys = {k["id"]:k for k in records(KEYS)}
    assert len(keys)==len(questions)==read(COUNT)["questions"]
    results=dict(photometry=check_photometry(),sources=check_sources(questions,keys),trials=trials(questions,keys))
    print(compact(results["photometry"]))
    print(compact({k:v for k,v in results["sources"].items() if k!="events_disputed"}))
    print(compact(results["trials"]["science"]))
    put(PRIVATE/"review.json",results)


if __name__ == "__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--restore-tic",type=int,help="仅取回所列单一 TIC 的缺失片段。")
    args=parser.parse_args()
    if args.restore_tic is None:
        run()
    else:
        segments(args.restore_tic, restore=True)
