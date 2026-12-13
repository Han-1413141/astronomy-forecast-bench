"""严格先验的 TESS 单次凌星计时。按 TIC 分组，早期历元与周期只取同一篇原始文献。"""
import csv
import re
from collections import Counter, defaultdict
from datetime import date
from decimal import Decimal as D
from pathlib import Path

from astrobench.files import ROOT, RAW, WORK, FACTS, jsonl, put, digest, compact

EXCLUDE = {"HAT-P-07", "HAT-P-11", "Kepler-448", "TrES-2A"}
EARLY = ("2018-07-01", "2019-01-01", "2019-07-01", "2020-01-01",
         "2020-07-01", "2021-01-01", "2021-07-01")
ORIGIN = 2450000


def name(s):
    return s[:14].replace(" ", "")


def table(n, header):
    with (RAW / f"tess{n}.txt").open(encoding="utf-8") as stream:
        for line, row in enumerate(stream, 1):
            if line > header and row.strip():
                yield line, row.rstrip("\n\r")


def offset(time_system, epoch):
    if time_system in ("BJD-TDB", "BJD/TDB"):
        return D(0)
    if time_system != "BJD-UTC":
        return None
    # TT-UTC = 32.184s + (TAI-UTC)。日界附近保留 1 天空白，忽略 TDB-TT 毫秒周期项。
    shifts = [(2453736.5, 33), (2454832.5, 34), (2456109.5, 35),
              (2457204.5, 36), (2457754.5, 37)]
    if epoch < shifts[0][0] or any(abs(epoch-D(day)) < 1 for day, _ in shifts):
        return None
    return D("32.184") + max(value for day, value in shifts if day < epoch)


def published(tics):
    lookup = defaultdict(list)
    flags = Counter()
    with (WORK / "nasa_ps.csv").open(encoding="utf-8-sig", newline="") as stream:
        for line, r in enumerate(csv.DictReader(stream), 2):
            tic = r["tic_id"].removeprefix("TIC ")
            if tic not in tics:
                continue
            epoch = D(r["pl_tranmid"])
            period = D(r["pl_orbper"])
            seconds = offset(r["pl_tsystemref"], epoch)
            pub, released = r["pl_pubdate"], r["releasedate"]
            ref = re.search(r"/abs/([^/<> ]+)/abstract", r["pl_refname"])
            if seconds is None:
                flags["时标无明确 BJD-TDB 或可改正的 BJD-UTC"] += 1
                continue
            if not (re.fullmatch(r"[0-9]{4}-[0-9]{2}", pub)
                    and re.fullmatch(r"[0-9]{4}-[0-9]{2}-[0-9]{2}", released) and ref):
                flags["缺发表年月、收录日或 ADS 标识"] += 1
                continue
            if period <= 0 or any(r[key+"lim"] != "0" for key in ("pl_tranmid","pl_orbper")):
                flags["非完整测值"] += 1
                continue
            if not all(r[field+"err"+side] for field in ("pl_tranmid", "pl_orbper") for side in "12"):
                flags["缺不确定度"] += 1
                continue
            err = [max(abs(D(r[field+"err1"])), abs(D(r[field+"err2"])))
                   for field in ("pl_tranmid", "pl_orbper")]
            if min(err) <= 0:
                flags["零不确定度"] += 1
                continue
            item = dict(prior_row=line, prior_sha256=digest(compact(r)), prior_pubdate=pub,
                        prior_release=released, ads=ref.group(1), planet=r["pl_name"], epoch=epoch,
                        scale=r["pl_tsystemref"], offset=seconds, period=period, errors=err)
            lookup[tic].append(item)
    return lookup, flags


def evaluate_system(system, tic, table1line, model, observations, priors):
    if system in EXCLUDE or "Kepler" in system:
        return None, "历史开普勒系统隔离"
    if not priors:
        return None, "没有带明确时标、发表时间和误差的早期先验"
    # 仅在密钥侧使用论文表 3 识别同一行星和轨道编号，不把拟合参数写入预报条件。
    l3, m = model
    if not (m[83:90] == "BJD_TDB" and m[36:48].strip() and m[59:73].strip()):
        return None, "没有可复核轨次的 BJD_TDB 参考零点"
    p3, e3 = D(m[36:48]), D(m[59:73])
    matched = [x for x in priors if abs(x["period"] / p3 - 1) < D("0.01")]
    if len({x["planet"] for x in matched}) != 1:
        return None, "周期与对象无法唯一匹配"
    reason = "没有同时早于起算日的发表记录、归档日期及历元"
    for cutoff in EARLY:
        cut = D((date.fromisoformat(cutoff) - date(2000, 1, 1)).days) + D("2451544.5")
        eligible = [x for x in matched if x["prior_pubdate"] < cutoff[:7]
                    and x["prior_release"] < cutoff and x["epoch"] < cut - 2]
        if not eligible:
            continue
        # 固定的截止日内选择最新发表、最小周期不确定度的一条先验，同分时按 ADS 号确定。
        a = min(eligible, key=lambda x: (-int(x["prior_pubdate"].replace("-", "")),
                                        x["errors"][1], x["errors"][0], x["ads"], x["prior_sha256"]))
        epoch = a["epoch"] + a["offset"] / 86400
        zero = (e3 - epoch)/p3
        if abs(zero - round(zero)) > D(".1"):
            return None, "两套轨次零点对应不明确"
        reason = "没有符合起算日、事件类型和报告精度的后续单次测量"
        for l4, r in observations:
            orbit = int(r[15:20])
            mid, sigma = D(r[21:34]), D(r[35:44])
            cycle = orbit + round(zero)
            predicted = epoch + a["period"] * cycle
            if predicted < cut + 7 or mid < cut + 7 or cycle < 1 or not 0 < sigma*1440 <= 5:
                continue
            if abs(e3 + orbit*p3 - mid) > p3 * D(".1"):
                return None, "表 3 与表 4 的轨次不一致"
            payload = dict(platform="TESS 空间望远镜（绕地轨道）", cutoff=float(cut-ORIGIN),
                           epoch=round(float(epoch-ORIGIN), 9), origin_bjd=ORIGIN,
                           period=float(a["period"]), uncertainty_epoch=float(a["errors"][0]),
                           uncertainty_period=float(a["errors"][1]))
            meta = {k:v for k,v in a.items() if k not in ("epoch","offset","period","errors")}
            return dict(source="TESS", split="holdout", host=tic, signal=system, group="TIC/"+tic,
                        prior=payload, **meta, original_epoch=str(a["epoch"]), original_period=str(a["period"]),
                        origin_correction_s=str(a["offset"]), cutoff_calendar=cutoff, cycle=cycle, catalog_cycle=orbit,
                        table1_row=table1line, table3_row=l3, table3_sha256=digest(m), measurement_row=l4,
                        measurement_sha256=digest(r), mid=float(mid-ORIGIN), uncertainty_min=float(sigma*1440),
                        stratum="P<5d" if a["period"] < 5 else "P>=5d", tolerance_minutes=10), ""
    return None, reason


def main():
    tics = {name(r): (n, str(int(r[15:25]))) for n, r in table(1, 14)}
    models = {name(r): (n,r) for n,r in table(3,25)}
    obs = defaultdict(list)
    for n,r in table(4,26):
        if r[56:].strip()=="This work" and r[53:55].strip()=="1" and r[45:52]=="BJD_TDB":
            obs[name(r)].append((n,r))
    priors, flags = published({t for _, t in tics.values()})
    results, rejected = [], []
    included = set()
    for sys, times in sorted(obs.items()):
        if sys not in tics:
            rejected.append(dict(system=sys, reason="无唯一表 1 同名对应"))
            continue
        n1,tic = tics[sys]
        item, reason = evaluate_system(sys,tic,n1,models[sys],
                                       sorted(times,key=lambda x: D(x[1][21:34])),priors[tic])
        if not item or tic in included:
            rejected.append(dict(system=sys,tic=tic,reason=reason or "同一宿主只取一次"))
            continue
        included.add(tic)
        results.append(item)
    assert len(included) == len(results) and len(results)+len(rejected)==len(obs)
    jsonl(FACTS/"tess.jsonl",results)
    jsonl(ROOT/"evidence"/"candidates"/"tess.jsonl",rejected)
    stats = dict(single_timings=sum(map(len,obs.values())), systems=len(obs), accepted=len(results),
                 cutoff_counts=Counter(x["cutoff_calendar"] for x in results),
                 scales=Counter(x["scale"] for x in results), prior_flags=flags,
                 excluded=Counter(x["reason"] for x in rejected))
    put(ROOT/"evidence"/"check_tess.json",stats)
    print(stats)


if __name__ == "__main__":
    main()
