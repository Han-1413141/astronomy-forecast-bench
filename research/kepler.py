"""用公开的早期星表排班，按后期光变曲线实测复原中心时刻。"""
from collections import Counter, defaultdict
import math
from decimal import Decimal, ROUND_HALF_UP

from astrobench.files import ROOT, FACTS, WORK, digest, jsonl, put

CUTOFF = Decimal("1460")  # BJD_TDB = 2456360，2013-03-08
PLAN_FROM = CUTOFF + Decimal("7")
END = Decimal("1524")
EARLY_SHIFT_SECONDS = Decimal("66.184")
ONE_DAY = Decimal(86400)


def planning_catalog():
    with (WORK / "bat3.txt").open(encoding="ascii", buffering=1024 * 1024) as fp:
        for line_no, line in enumerate(fp, 1):
            if line_no <= 80:
                continue
            koi = line[0:7].strip()
            host = int(line[8:16])
            t0 = Decimal(line[24:33].strip())
            period = Decimal(line[44:59].strip())
            sigma_t = Decimal(line[34:43].strip())
            sigma_p = Decimal(line[60:71].strip())
            if host <= 0:
                raise ValueError(f"KIC 缺失于 {line_no}")
            row = dict(host=str(host), signal=koi, prior_row=line_no, original_epoch=str(t0),
                       prior_sha256=digest(line.rstrip("\r\n")), period=str(period))
            if min(t0, period) <= 0 or min(sigma_p, sigma_t) < 0:
                yield row, "早表缺少可用历元、周期或不确定度"
                continue
            # 2013-02 的数据发布说明中已经给出早期长曝光时标补偿。
            epoch = (t0 + EARLY_SHIFT_SECONDS / ONE_DAY).quantize(Decimal("0.00000001"))
            cycle = math.ceil((PLAN_FROM - epoch) / period)
            forecast = epoch + cycle * period
            row.update(cycle=cycle, prior=dict(epoch=float(epoch), period=float(period), origin_bjd=2454900,
                       cutoff=float(CUTOFF), platform="开普勒空间望远镜（日心绕日轨道）",
                       uncertainty_epoch=float(sigma_t), uncertainty_period=float(sigma_p)))
            yield row, None if forecast < END else "预定周期超出可核验的观测期"


def measurements(active):
    matched = defaultdict(list)
    n = 0
    with (WORK / "k9-3.txt").open(encoding="ascii", buffering=1024 * 1024) as fp:
        for line_no, line in enumerate(fp, 1):
            if line_no <= 46:
                continue
            n += 1
            koi = line[:7].strip()
            if koi not in active or float(line[13:24]) < 1459:
                continue
            row = active[koi]
            base = Decimal(line[13:24].strip())
            epoch = Decimal(str(row["prior"]["epoch"]))
            period = Decimal(row["period"])
            # 不假定两表 n=0 的历元一致，用事前周期找最近的后表期次。
            fraction = (base - epoch) / period
            num = int(fraction.to_integral_value(rounding=ROUND_HALF_UP))
            if num != row["cycle"]:
                continue
            residual = Decimal(line[25:35].strip())
            sigma = Decimal(line[36:43].strip())
            observed = base + residual / 1440
            record = dict(measurement_row=line_no, catalog_cycle=int(line[8:12]),
                          model_time=str(base), oc_min=str(residual), uncertainty_min=float(sigma),
                          error_flag=line[44].strip(), outlier=int(line[92:94]), overlap=int(line[95]),
                          measurement_sha256=digest(line.rstrip("\r\n")),
                          mid=float(observed.quantize(Decimal("0.000000001"))))
            reason = None
            if abs(fraction - num) >= Decimal("0.25"):
                reason = "两表历元对齐相差至少四分之一周期"
            elif observed <= CUTOFF:
                reason = "实测时刻不在起算之后"
            elif record["error_flag"] or record["outlier"] or record["overlap"]:
                reason = "后表标记不确定度、异常值或凌星重叠"
            elif not (0 < sigma <= 5):
                reason = "后表单次测时不确定度不在 (0,5] 分钟"
            matched[koi].append((record, reason))
    assert n == 295187
    return matched


def cycle_reference():
    """独立利用 Holczer 表 2 声明的历元和周期，核实表 3 的整数期次。"""
    index={}
    with (WORK/"k9-2.txt").open(encoding="ascii") as stream:
        for n, line in enumerate(stream,1):
            if n<26 or not line.strip():
                continue
            index[line[:7].strip()] = dict(row=n, epoch=float(line[8:19]), period=float(line[29:41]),
                                            sha256=digest(line.rstrip("\r\n")))
    return index


def main():
    cycle_table=cycle_reference()
    potential = {}
    rejected = []
    for row, reason in planning_catalog():
        if reason:
            rejected.append({**row, "reason": reason})
        else:
            assert row["signal"] not in potential
            potential[row["signal"]] = row
    matched = measurements(potential)
    selected = []
    hosts = set()
    for koi, row in sorted(potential.items(), key=lambda pair: Decimal(pair[0])):
        entries = matched.get(koi, [])
        if len(entries) != 1:
            rejected.append(dict(**row, reason="无该次测时或期次无法唯一匹配", matches=len(entries)))
            continue
        fact, reason = entries[0]
        host = row["host"]
        if host in hosts and not reason:
            reason = "同一恒星已有较小编号且质量合格的信号"
        if reason:
            rejected.append({**row, **fact, "reason": reason})
            continue
        check=cycle_table[koi]
        phase=(row["prior"]["epoch"]-check["epoch"])/check["period"]
        if (abs(phase-round(phase))>0.1
                or abs(float(row["period"])/check["period"]-1)>=0.01
                or fact["catalog_cycle"]-round(phase)!=row["cycle"]):
            rejected.append({**row,**fact,"reason":"表 2 与表 3 未能独立复核整数期次"})
            continue
        fact["cycle_check"]=dict(**check, offset=round(phase))
        hosts.add(host)
        period = float(row["period"])
        band = "P<5d" if period < 5 else "5d<=P<20d" if period < 20 else "P>=20d"
        group = "KIC/" + host
        selected.append(dict(**row, **fact, source="Kepler", group=group, stratum=band,
                             origin_correction_s=str(EARLY_SHIFT_SECONDS), tolerance_minutes=10,
                             split="test"))
    assert len(selected) + len(rejected) == 2338
    jsonl(FACTS / "transit.jsonl", selected)
    jsonl(ROOT / "evidence" / "candidates" / "kepler.jsonl", rejected)
    stats = dict(accepted=len(selected), excluded=Counter(x["reason"] for x in rejected),
                 by_period=Counter(x["stratum"] for x in selected))
    put(ROOT / "evidence" / "check_kepler.json", stats)
    print(stats)


if __name__ == "__main__":
    main()
