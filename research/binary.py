"""从 TESS 早期食双星表和后期逐次主食观测生成独立回放。"""
import argparse
from collections import Counter, defaultdict
from datetime import datetime
from decimal import Decimal as D, ROUND_HALF_UP
from math import radians, sin, cos, degrees, asin, sqrt
from statistics import median

from astrobench.files import ROOT, WORK, FACTS, file_hash, records, digest, put, compact, read
from astrobench.forms import opaque
from astrobench.packed import pack_rows

BASE = WORK / "eb"
FOLDER = ROOT / "binary"
VERSION = "1.0.0"
ORIGIN = D(2457000)
CUTOFF = D(2630)
BEGIN = D(2660)
SIGMA_LIMIT = D("2.5")
LIMIT = 5
PROTOCOL = ROOT / "research/binary_protocol.md"


def lines(pattern, width, table):
    paths = sorted(BASE.glob(pattern))
    if not paths:
        raise ValueError("缺少原始查询 " + pattern)
    for p in paths:
        rows = 0
        identified = False
        with p.open(encoding="utf-8") as src:
            for n, line in enumerate(src, 1):
                line = line.rstrip("\n\r")
                if line.startswith("#Name: "):
                    identified = line[7:].strip() == table
                fields = [s.strip() for s in line.split("\t")]
                if not fields[0].isdigit():
                    continue
                if len(fields) != width or not identified:
                    raise ValueError((p.name, n, len(fields), table))
                rows += 1
                loc = dict(file=p.relative_to(WORK).as_posix(), line=n, sha256=digest(line), table=table)
                if pattern not in ("c1_census.tsv","c2_totals.tsv","kic?.tsv"):
                    loc["recno"] = int(fields[0])
                yield fields, loc
        if rows == 0:
            raise ValueError("未取得有效数据 " + p.name)


def positions():
    import csv
    planned = {"KIC/"+str(int(x["host"])) for x in records(FACTS / "transit.jsonl")}
    current = {}
    for p in sorted(BASE.glob("kepler_pos?.csv")):
        with p.open(encoding="utf8") as input_file:
            for row in csv.DictReader(input_file):
                key = "KIC/" + str(int(row["kepid"]))
                assert key not in current
                current[key] = float(row["ra"]),float(row["dec"])
    if set(current) != planned:
        raise ValueError("未能核对原卷全部 KIC " + str(len(current)))
    tic_hosts = {x["group"] for f in ("tess", "epw") for x in records(FACTS/(f+".jsonl"))}
    with (WORK/"nasa_ps.csv").open(encoding="utf8") as fp:
        for r in csv.DictReader(fp):
            hostname = "TIC/" + r["tic_id"].removeprefix("TIC ")
            if hostname in tic_hosts and hostname not in current and r["ra"] and r["dec"]:
                current[hostname] = float(r["ra"]), float(r["dec"])
    assert set(current) == planned | tic_hosts
    return current


def neighbors(prior):
    from itertools import combinations
    import csv
    with (BASE/"simbad_mirror.csv").open(encoding="utf8") as source:
        crosswalk = {int(r["id"].split()[1]):r for r in csv.DictReader(source)}
    duplicates = {}
    for i,j in combinations(sorted(prior),2):
        a, b = prior[i], prior[j]
        theta = separation(a["ra"], a["dec"], b["ra"], b["dec"])
        if theta > 120:
            continue
        rel = abs(D(a["period"])/D(b["period"])-1)
        cycle = (D(a["epoch"]) - D(b["epoch"])) / D(a["period"])
        residue = abs(cycle-round(cycle))
        samestar = i in crosswalk and j in crosswalk and crosswalk[i]["main_id"] == crosswalk[j]["main_id"]
        if not samestar and (rel > D(".0001") or residue > D(".01")):
            continue
        keep, omit = sorted((i,j),key=lambda key:(D(prior[key]["sigma_period"]),key))
        duplicates[omit] = dict(tic=keep, separation_arcsec=round(theta,5),
                        period_relative=float(rel), epoch_phase_gap=float(residue),
                        source="eb/simbad_mirror.csv", shared_name=samestar,
                        matched=[crosswalk.get(key) for key in (keep,omit)],
                        decision="同一星体" if samestar else "邻星近同周期与相位，观测孔径可能相互污染，按一组计")
    return duplicates


def separation(ra, dec, x, y):
    dra, ddec = radians(ra - x), radians(dec - y)
    haversine = sin(ddec / 2)**2 + cos(radians(dec)) * cos(radians(y)) * sin(dra / 2)**2
    return degrees(2 * asin(sqrt(min(1, haversine)))) * 3600


def initial():
    early = {}
    for r, loc in lines("prior?.tsv", 12, "J/ApJS/258/16/tess-ebs"):
        tic = int(r[1])
        if tic in early or r[2] != "1" or r[4][:10] >= "2022-01-01":
            raise ValueError("多信号或更新版本异常 " + str(tic))
        assert all(D(s) > 0 for s in r[7:11])
        early[tic] = dict(source=loc, posted=r[3], updated=r[4], ra=float(r[5]), dec=float(r[6]),
                          epoch=r[7], sigma_epoch=r[8], period=r[9], sigma_period=r[10], sectors=r[11])
    seen = set()
    for r, loc in lines("selected.tsv", 4, "J/AJ/170/322/tablea2"):
        tic = int(r[1])
        item = early[tic]
        assert tic not in seen
        assert D(item["epoch"]) == D(r[2]) and D(item["period"]) == D(r[3])
        item["later_corroboration"] = loc
        seen.add(tic)
    assert seen == set(early) and len(seen) == 152
    return early


def later():
    primary, anchors, auxiliary = defaultdict(list), defaultdict(list), defaultdict(list)
    primary_keys = set()
    census = Counter()
    c1 = "J/AJ/170/322/tablec1"
    c2 = "J/AJ/170/322/tablec2"
    for r, _ in lines("c1_census.tsv", 2, c1):
        census[int(r[0])] += 1
    assert sum(census.values()) == 3610 and len(census) == 152
    for pat in ("supplement_C1.tsv", "observed?.tsv", "edge.tsv"):
        for r, loc in lines(pat, 6, c1):
            tic = int(r[1])
            sec = D(r[2]) - ORIGIN
            row = dict(source=loc, bjd=r[2], lower_day=r[3], upper_day=r[4], cycle=int(r[5]),
                       sigma_min=float(max(D(r[3]), D(r[4]))*1440))
            if pat == "supplement_C1.tsv":
                assert sec < CUTOFF and row["cycle"] in (1,2,3)
                anchors[tic].append(row)
            else:
                key = (int(r[0]),tic,row["cycle"])
                assert sec >= BEGIN and key not in primary_keys
                primary[tic].append(row)
                primary_keys.add(key)
    check = {tuple(map(int, r)) for r, _ in lines("c1_totals.tsv",3,c1)}
    assert len(check) == 1564 and check == primary_keys
    refs = set()
    for r, loc in lines("gauss??.tsv",6,c2):
        assert D(r[3]) >= ORIGIN + BEGIN and r[2] in ("sap","pdc","ffi")
        assert loc["recno"] not in refs
        refs.add(loc["recno"])
        auxiliary[int(r[1])].append(dict(source=loc, photometry=r[2], bjd=r[3],
                                        sigma_day=r[4], sigma_min=float(D(r[4])*1440), cycle=r[5]))
    census2 = Counter(int(r[0]) for r,_ in lines("c2_totals.tsv",1,c2))
    assert sum(census2.values()) == 6621 and census2 == {tic:len(v) for tic,v in auxiliary.items()}
    assert set(anchors) == set(census)
    for store in (primary, anchors, auxiliary):
        for values in store.values():
            values.sort(key=lambda row:D(row["bjd"]))
    return anchors, primary, auxiliary


def timetable():
    day_zero = datetime(2000,1,1,12)
    def convert(s):
        return (datetime.fromisoformat(s) - day_zero).total_seconds() / 86400 + 2451545
    windows = []
    for i, line in enumerate((BASE/"ffi.csv").read_text("utf-8-sig").splitlines(),1):
        if i == 1 or not line.strip() or line.startswith("#"):
            continue
        sector, orbit, start, end = line.split(",")
        windows.append((convert(start), convert(end), dict(file="eb/ffi.csv", sector=int(sector),
                        orbit=int(orbit), line=i, sha256=digest(line), start=start, end=end)))
    return windows


def recorded_instant(windows, t):
    # BTJD 与任务区域采集时刻不是完全相同的时标。只检查观测区间，保留 15 分钟边界。
    region = [(max(a - float(t),float(t) - b,0), loc) for a,b,loc in windows]
    distance, loc = min(region,key=lambda x:x[0])
    if distance > 15 / 1440:
        return None
    return dict(**loc, gap_min=round(distance*1440,5))


def align(prior, anchors):
    epoch = D(prior["epoch"]) + ORIGIN
    period = D(prior["period"])
    shifts = []
    phases = []
    for r in anchors:
        diff = (D(r["bjd"]) - epoch) / period - r["cycle"]
        shift = int(diff.to_integral_value(rounding=ROUND_HALF_UP))
        shifts.append(shift)
        phases.append(abs(diff - shift))
    if not phases or max(phases) > D(".10") or len(set(shifts)) != 1:
        return None
    return shifts[0]


def counterpart(aux, t, period):
    matches = [r for r in aux if abs(D(r["bjd"]) - t) < period / 4]
    # 由原表的整周和半周区分主次食。只在同一实测时段做佐证。
    support = []
    for row in matches:
        if D(row["cycle"]) % 1:
            continue
        support.append(dict(**row, separation_min=round(float(abs(t-D(row["bjd"]))*1440),6)))
    return support


def judge(tic, prior, anchors, observations, aux, places, other_hosts, dates, require_pair=False):
    from .tess_slices import identify
    shift = align(prior, anchors)
    nearest = min((separation(prior["ra"],prior["dec"],x,y),kic) for kic,(x,y) in places.items())
    event = dict(tic=tic, prior=prior, prefix=anchors, cycle_offset=shift, total_post=len(observations),
                 total_check=len(aux), nearest_old_host_arcsec=round(nearest[0],4), nearest_host=nearest[1],
                 rejected_before=[])
    if tic in other_hosts or nearest[0] < 30:
        return event, "与主卷宿主重合或角距小于 30 角秒"
    if shift is None:
        return event, "旧测时对应的主次食或整数轨次不明确"
    if not observations:
        return event, "仅有后续 C2，未取得 C1 主测时" if aux else "指定窗口没有后续 C1 主食测时"
    period = D(prior["period"])
    epoch = D(prior["epoch"]) + ORIGIN
    cycles = [row["cycle"] for row in observations]
    if cycles != sorted(set(cycles)):
        return event, "测时记录对应的轨次不唯一"
    for obs in observations:
        n = obs["cycle"] + shift
        t = D(obs["bjd"])
        if abs(t - (epoch+n*period)) > period / 4 or n <= 0:
            return dict(event, disputed=obs), "后续记录存在不确定换周"
        if obs["sigma_min"] > float(SIGMA_LIMIT):
            event["rejected_before"].append(dict(row=obs, reason="主测时不确定度超限"))
            continue
        window = recorded_instant(dates, t)
        if not window:
            event["rejected_before"].append(dict(row=obs, reason="未落在核对的采集时段内"))
            continue
        if not 49 <= window["sector"] <= 80:
            event["rejected_before"].append(dict(row=obs, reason="超出论文明确说明的观测扇区"))
            continue
        matches = identify(tic,window["sector"], t)
        if len(matches) != 1:
            event["rejected_before"].append(dict(row=obs, reason="缺少唯一的两分钟 MAST 记录", nproducts=len(matches)))
            continue
        checks = counterpart(aux, t, period)
        precise = [x for x in checks if x["sigma_min"] <= float(SIGMA_LIMIT)]
        if require_pair and not precise:
            event["rejected_before"].append(dict(row=obs, reason="单项测时复核未通过后，须有对照拟合"))
            continue
        if any(x["separation_min"] > LIMIT for x in precise):
            return dict(event, disputed=obs, mast=matches[0], window=window, checks=checks), "同次高质量测时的两种拟合分歧超过五分钟"
        event.update(measurement=obs, checks=checks, cycle=n, window=window, mast=matches[0],
                     mid=float(t - ORIGIN), precise_checks=len(precise))
        return event,""
    return event,"窗口内没有满足门槛的主测时"


def assemble(item):
    r = item["prior"]
    data = dict(epoch=float(r["epoch"]), period=float(r["period"]), uncertainty_epoch=float(r["sigma_epoch"]),
                uncertainty_period=float(r["sigma_period"]), origin_bjd=int(ORIGIN), cutoff=float(CUTOFF),
                cycle=item["cycle"], platform="TESS 空间望远镜，高椭圆地球轨道")
    uid = opaque(["binary", item["tic"]])
    prompt = (f"为 {data['platform']}安排一次食双星主食测光。历元采用 BJD_TDB 减 2457000，单位为日。"
              f"起算和资料截止均为 {data['cutoff']}。当时第 0 次主食中心为 {r['epoch']}，周期 {r['period']} 日，"
              f"两者的标准不确定度依次为 {r['sigma_epoch']}、{r['sigma_period']} 日。"
              f"请直接预报第 {item['cycle']} 次主食的实测中心时刻，误差不超过 {LIMIT} 分钟算命中。"
              "只交含 id 和数值 mid 的 JSON 对象，mid 仍用上述减过常数的日数，建议保留至少 5 位小数。"
              "弃答只填 id 和 abstain=true。")
    q = dict(id=uid, task="binary", cutoff=float(CUTOFF), input=data, prompt=prompt)
    evidence = dict(**item, publication="10.3847/1538-4365/ac324a", observed_by="10.3847/1538-3881/ae0f9e",
                    timing="TESS BTJD, J/AJ/170/322 tablec1 BJDmid, TDB",
                    check_table="J/AJ/170/322 tablec2, same light curves, auxiliary only")
    k = dict(id=uid, group="TIC/"+str(item["tic"]), track="binary", family="TESS-EB", split="test",
             stratum="corroborated" if item["precise_checks"] else "single",
             reference=dict(mid=item["mid"]), tolerance_minutes=LIMIT,
             prompt_sha256=digest(compact(q)), evidence=evidence)
    return q,k


def populations():
    from .tess_slices import scene
    prior = initial()
    anchors, times, gauss = later()
    places = positions()
    other = {int(x["group"].split("/")[1]) for name in ("tess","epw") for x in records(FACTS/(name+".jsonl"))}
    calendar = timetable()
    duplicates = neighbors(prior)
    chosen, excluded, probes = [], [], []
    for tic in sorted(prior):
        if tic in duplicates:
            excluded.append(dict(tic=tic, prior=prior[tic], match=duplicates[tic], reason="相同星体或疑似同源光变"))
            continue
        arguments = (tic, prior[tic], anchors[tic], times[tic], gauss[tic], places, other, calendar)
        item, why = judge(*arguments)
        if not why and not item["precise_checks"]:
            obs = item["measurement"]
            product = item["mast"]
            raw = scene(product, float(obs["bjd"]))
            probes.append(dict(tic=tic, category="single", product=product, obs=obs, **raw))
            if all(r["status"] == "dip" for r in raw["sampling"]):
                item["raw_check"] = raw
            else:
                item, why = judge(*arguments, require_pair=True)
                item["first_incomplete"] = dict(product=product, obs=obs, raw_check=raw)
                if why == "窗口内没有满足门槛的主测时":
                    why = "单项测时无足量高质量测光，未找到合格的成对测时"
        if why:
            excluded.append(dict(**item, reason=why))
        else:
            chosen.append(item)
    return chosen, excluded, probes, (prior, anchors, times, gauss, places, other, duplicates)


def sample_targets(chosen, excluded):
    paired = [x for x in chosen if x["precise_checks"]]
    for event in paired[::10]:
        yield "paired", event, event["measurement"]
    for event in excluded:
        if "拟合分歧" in event["reason"]:
            yield "conflict", event, event["disputed"]


def build(preview=False):
    from .tess_slices import scene
    chosen, excluded, probes, sources = populations()
    prior, anchors, times, gauss, places, other, duplicates = sources
    for label, event, obs in sample_targets(chosen, excluded):
        raw = scene(event["mast"], float(obs["bjd"]))
        event["raw_check"] = raw
        if label == "paired" and any(x["center_count"] < 5 for x in raw["sampling"]):
            raise ValueError(("抽查发现无有效中心覆盖", event["tic"], raw["sampling"]))
        probes.append(dict(tic=event["tic"], category=label, product=event["mast"], obs=obs, **raw))
    assert len(chosen)+len(excluded) == 152
    assert len({r["tic"] for r in chosen}) == len(chosen) and all(r["mid"]>=float(BEGIN) for r in chosen)
    stats = dict(version=VERSION, questions=len(chosen), groups=len(chosen), excluded=len(excluded),
                 raw_lightcurves=Counter(row["category"] for row in probes),
                 later_matched=sum("first_incomplete" in x for x in chosen),
                 protocol=file_hash(PROTOCOL), systems=len(prior), published_c1_rows=3610,
                 post_c1=sum(map(len,times.values())), post_c2=sum(map(len,gauss.values())),
                 early_crosschecks=sum(map(len,anchors.values())), solutions_before_cutoff=len(anchors),
                 other_tics=len(other), other_kic=len(places)-len(other), deduplicated=len(duplicates),
                 old_ps_sha256=file_hash(WORK/"nasa_ps.csv"),
                 corrected_cycles=sum(bool(x["cycle_offset"]) for x in chosen),
                 observation_sectors=Counter(str(x["window"]["sector"])for x in chosen),
                 support=Counter(str(x["precise_checks"])for x in chosen),
                 reasons=Counter(x["reason"] for x in excluded),
                 max_uncertainty_min=max(x["measurement"]["sigma_min"]for x in chosen),
                 min_to_old_hosts_arcsec=min(x["nearest_old_host_arcsec"]for x in chosen),
                 time_range=[min(r["mid"] for r in chosen),max(r["mid"] for r in chosen)])
    print(compact(stats))
    if preview:
        print("入选的轨次调整",[(x["tic"],x["cycle_offset"]) for x in chosen if x["cycle_offset"]])
        return
    vault = FOLDER / "private"
    stats["manifest_sha256"] = file_hash(vault/"sources.jsonl.gz")
    pairs = [assemble(r)for r in chosen]
    assert len(set(q["id"]for q,k in pairs)) == len(pairs)
    payload = {
        FOLDER/"blind/questions.jsonl.gz": [q for q,k in sorted(pairs,key=lambda p:digest("2246"+p[0]["id"]))],
        vault/"keys.jsonl.gz": [k for q,k in pairs],
        vault/"excluded.jsonl.gz": excluded,
        vault/"slices.jsonl.gz": probes,
    }
    def fingerprint(items):
        import hashlib
        value = hashlib.sha256()
        for record in items:
            value.update((compact(record)+"\n").encode("utf8"))
        return value.hexdigest()
    stats["jsonl_hash"] = {path.name:fingerprint(data) for path,data in payload.items()}
    if (vault/"counts.json").exists() and read(vault/"counts.json") != stats:
        raise ValueError("本版已冻结")
    for path,data in payload.items():
        if path.exists():
            if fingerprint(records(path)) != stats["jsonl_hash"][path.name]:
                raise ValueError("与已存在的卷不符 " + path.name)
        else:
            pack_rows(path, data)
    put(vault/"counts.json",stats)


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--preview", action="store_true")
    build(p.parse_args().preview)
