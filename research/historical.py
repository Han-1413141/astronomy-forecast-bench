"""从原 PDF 逐页提取原始事实。MIT 转录只用来交叉核对。"""
import csv
import re
import shutil
from collections import Counter, defaultdict
from datetime import date

import fitz

from astrobench.files import WORK, RAW, FACTS, ROOT, jsonl, put, digest
from astrobench.sky import month_id, moon_at_horizon


def normalize(page):
    return " ".join(page.get_text().split()).translate(str.maketrans("·−–", ".--"))


def paper_data():
    disagreements = []
    raw = defaultdict(list)
    transcribed = defaultdict(list)
    with (RAW / "alrefay.csv").open(encoding="utf-8-sig") as fp:
        for n, row in enumerate(csv.reader(fp), 1):
            if n > 1:
                transcribed[(float(row[0]), float(row[1]), row[2].strip().replace("/", "-"),
                             row[-1].strip())].append(n)
    regex = (r"(\d{2}\.\d+)\s+(\d{2}\.\d+)\s+(\d{4}/\d{2}/\d{2})\s+(-?\d+\.\d+)\s+"
             r"(-?\d+)\s+(-?\d+\.\d+)\s+(-?\d+\.\d+)\s+(-?\d+\.\d+)(?:\s+([NTB])\b)?")
    with fitz.open(WORK / "alrefay.pdf") as doc:
        for pg in range(5, 13):
            text = normalize(doc[pg - 1])
            found = list(re.finditer(regex, text))
            assert len(found) == len(re.findall(r"\d{4}/\d{2}/\d{2}", text))
            for number, m in enumerate(found, 1):
                lat, lon, day, age, lag, arc_v, arc_l, az, flag = m.groups()
                label = flag or "Not_seen"
                k = (float(lat), float(lon), day.replace("/", "-"), label)
                where = dict(page=pg + 266, pdf_page=pg, row_on_page=number,
                             table="I" if flag else "II", normalized_sha256=digest(m.group(0)))
                raw[k].append((where, float(age), float(lag)))
    omissions = []
    for k, lines in sorted(transcribed.items()):
        if len(raw.get(k, [])) != len(lines):
            disagreements.append(dict(key=k, paper_n=len(raw.get(k, [])), csv_lines=lines))
    rows = []
    for (lat, lon, day, label), values in raw.items():
        refs = [v[0] for v in values]
        key = (lat, lon, day, label)
        csv_lines = transcribed.get(key, [])
        if not csv_lines:
            disagreements.append(dict(key=key, paper_n=len(values), csv_lines=[]))
        age, lag = values[0][1:]
        fact = dict(source="KACST", locator=refs, check_lines=csv_lines, date=day,
                    lat=lat, lon=lon, target="any_visual", observed=label != "Not_seen",
                    recorded=label, session="evening", printed_age_h=age, printed_lag_min=lag)
        if len(values) > 1:
            omissions.append(dict(reason="重复印行，保留首行", first=refs[0], repeated=refs[1:]))
        rows.append(fact)
    return rows, disagreements, omissions


def early_data():
    transcribed = {}
    with (RAW / "yallop.csv").open(encoding="utf-8-sig") as fp:
        for n, row in enumerate(csv.reader(fp), 1):
            if n > 1:
                transcribed[int(row[0])] = (n, int(row[1]), int(row[2]), int(row[3]), row[4],
                                            float(row[6]), float(row[7]), row[16].strip())
    regex = (r"\b(\d{1,3})\s+(18\d\d|19\d\d)\s+(\d\d?)\s+(\d\d?)\s+([ME])\s+([-\d.]+)\s+"
             r"([-\d.]+)\s+([-\d.]+)\s+(?:[+\-\d.]+\s+){8}([VI](?:\([FVBIT]\))?)")
    rows = []
    differences = []
    with fitz.open(WORK / "yallop.pdf") as doc:
        for pg in range(6, 12):
            text = normalize(doc[pg - 1])
            found = list(re.finditer(regex, text))
            assert len(found) == len(re.findall(r"\d{4} \d+ \d+ [ME] ", text))
            for n, m in enumerate(found, 1):
                num, year, month, day, session, jd, lat, lon, flag = m.groups()
                num = int(num)
                y, mo, d = int(year), int(month), int(day)
                check = transcribed.get(num)
                key = (y, mo, d, session, float(lat), float(lon), flag)
                if not check or key != check[1:]:
                    differences.append(dict(num=num, paper=key, csv=check))
                where = dict(pdf_page=pg, table="4", entry=num, row_on_page=n,
                             normalized_sha256=digest(m.group(0)))
                rows.append(dict(source="Yallop", locator=[where], check_lines=[check[0]] if check else [],
                                 date=date(y, mo, d).isoformat(), lat=float(lat), lon=float(lon),
                                 target="eye", session="morning" if session == "M" else "evening",
                                 printed_new_moon_jd=float(jd) + 2400000, observed=flag.startswith("V"),
                                 recorded=flag))
    return rows, differences


def screen(fact):
    morning = fact["session"] == "morning"
    geo = moon_at_horizon(fact["date"], fact["lat"], fact["lon"], morning)
    if not geo:
        return "按日地月位置复算，日期或地平事件存疑"
    fact["group"] = month_id(geo["conjunction"])
    fact["audit_geo"] = geo
    if fact["source"] == "KACST":
        if abs(geo["age_h"] - fact["printed_age_h"]) > 1.5:
            return "原表月龄与独立复算相差超过 1.5 小时"
        if abs(geo["lag_min"] - fact["printed_lag_min"]) > 8:
            return "原表月落间隔与复算相差超过 8 分钟"
    if fact["source"] == "Yallop":
        import astronomy as astro
        delta = (astro.Time.Parse(geo["conjunction"]).ut + 2451545) - fact["printed_new_moon_jd"]
        if abs(delta) > 0.125:
            return "表载合朔日与复算相差超过 3 小时"
        num = fact["locator"][0]["entry"]
        if num in (44, 169, 194, 195):
            return "TN69 第 12 页讨论的争议或特殊观测"
        if fact["recorded"] in ("V(B)", "V(T)", "V(V)", "I(B)", "V(F)", "I(V)"):
            return "涉及光学辅助搜寻或可见方式改变，另列"
    if abs(geo["age_h"]) > 120 or (geo["age_h"] < 0) != morning:
        return "月相方向或距朔时间异常"
    return None


def main():
    RAW.mkdir(exist_ok=True, parents=True)
    for name in ("alrefay.csv", "yallop.csv", "gh-license.txt"):
        if not (RAW / name).exists():
            shutil.copyfile(WORK / name, RAW / name)
    rows, diffs, omissions = paper_data()
    early, diff_early = early_data()
    print("原件", len(rows), len(early), "转录差异", diffs, diff_early[:8], flush=True)
    assert len(rows) == 470 and len(early) == 295
    assert len(set(x["locator"][0]["entry"] for x in early)) == 295
    candidates = []
    used = set()
    accepted = []
    for fact in rows + early:
        reason = screen(fact)
        if fact["source"] == "Yallop" and fact.get("group") in used:
            reason = reason or "同一朔望月已经列入独立留出来源"
        if reason:
            candidates.append(dict(reason=reason, **fact))
        else:
            if fact["source"] == "KACST":
                used.add(fact["group"])
            accepted.append(fact)
    grouped = defaultdict(list)
    for r in accepted:
        grouped[(r["lat"], r["lon"], r["date"], r["session"])].append(r)
    final = []
    for group in grouped.values():
        if len({r["observed"] for r in group}) > 1:
            candidates.extend(dict(reason="同站同一时段的报告冲突", **r) for r in group)
        else:
            final.append(group[0])
            for r in group[1:]:
                omissions.append(dict(reason="同站同一场，合并报告", first=group[0]["locator"],
                                      repeated=r["locator"]))
    jsonl(FACTS / "historical.jsonl", final)
    jsonl(ROOT / "evidence" / "candidates" / "historical.jsonl", candidates)
    put(ROOT / "evidence" / "check_historical.json",
        dict(disagreements=dict(KACST=diffs, Yallop=diff_early), duplicates=omissions))
    print(Counter((r["source"], r["observed"]) for r in final))
    print(Counter(r["reason"] for r in candidates), "组数", len({r["group"] for r in final}))


if __name__ == "__main__":
    main()
