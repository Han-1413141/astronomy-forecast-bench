"""仅以原始逐设备报告判定结果。参考坐标由地名库和公开转录核验。"""
import collections
from datetime import datetime
import math
import csv
import unicodedata
import zipfile
import io
import shutil

from astrobench.files import WORK, ROOT, RAW, FACTS, read, records, jsonl, put, digest, file_hash
from astrobench.sky import moon_at_horizon, month_id

EXCLUDED = ROOT / "evidence" / "candidates"
SOURCES = WORK / "icop.parsed.jsonl"

REVIEWED = {}
ADMIN = {}


def name(text):
    # 不合并语种，不做模糊拼写相似检索。只规范大小写、空格和附标。
    return "".join(ch for ch in unicodedata.normalize("NFKD", text.casefold()) if ch.isalnum())


def distance(a, b):
    la, lo = map(math.radians, a)
    lb, lp = map(math.radians, b)
    h = math.sin((lb - la) / 2) ** 2 + math.cos(la) * math.cos(lb) * math.sin((lp - lo) / 2) ** 2
    return 12742 * math.asin(min(1., math.sqrt(h)))


def town_key(row):
    return name(row["country"]), name(row["city"])


def reviewed_towns():
    by_source = collections.defaultdict(lambda: collections.defaultdict(list))
    table = ROOT / "research" / "town_review.psv"
    for line in table.read_text(encoding="utf-8").splitlines():
        if not line or line.startswith("#"):
            continue
        nation, city, library, geo_id, admin, notes = line.split("|")
        key = name(nation), name(city)
        if key in ADMIN:
            raise ValueError(f"重复的人工地名映射 {key}")
        ADMIN[key] = {name(x) for x in admin.split(",") if x}
        by_source[library][geo_id].append(key)
    for library, targets in by_source.items():
        target = RAW / (library + ".zip")
        if not target.exists():
            shutil.copyfile(WORK / target.name, target)
        with zipfile.ZipFile(target) as archive, archive.open(library+".txt") as raw:
            for line in io.TextIOWrapper(raw, encoding="utf-8"):
                geo_id = line.partition("\t")[0]
                if geo_id not in targets:
                    continue
                fields = line.split("\t")
                for key in targets.pop(geo_id):
                    REVIEWED[key] = geo_id, float(fields[4]), float(fields[5]), target.name
                if not targets:
                    break
        if targets:
            raise ValueError(f"地名库缺少指定编号 {sorted(targets)}")


def gazetteer(wanted):
    countries = {}
    with (RAW / "countries.txt").open(encoding="utf-8-sig") as stream:
        for line in stream:
            if line.startswith("#") or not line.strip():
                continue
            r = line.split("\t")
            countries[r[0]] = name(r[4])
    countries.update(PS="palestine", TR="turkey", HK="hongkong", GM="gambia", US="unitedstates",
                     GB="unitedkingdom", IR="iran", AE="unitedarabemirates", SY="syria")
    aliases = collections.defaultdict(dict)
    by_country = collections.defaultdict(set)
    for nation, city in wanted:
        by_country[nation].add(city)
    with zipfile.ZipFile(RAW / "cities5000.zip") as archive, \
         archive.open("cities5000.txt") as source, io.TextIOWrapper(source, encoding="utf-8") as file:
        for line in file:
            r = line.rstrip("\n").split("\t")
            nation = countries.get(r[8])
            if nation not in by_country or r[6] != "P":
                continue
            relevant = by_country[nation]
            for part in (r[1], r[2], *r[3].split(",")):
                candidate = name(part)
                if candidate in relevant:
                    aliases[nation, candidate][r[0]] = (float(r[4]), float(r[5]))
    return aliases


def choose_position(key, coords, aliases, months):
    places = aliases[key]
    points = sorted(coords.get(key, {}))
    if key in REVIEWED:
        gid, lat, lon, source = REVIEWED[key]
        return (lat, lon), dict(geonames_id=gid, gazetteer=source, city_match="reviewed_city_admin",
                                conflicting_transcription=any(distance((lat, lon), pt) > 30 for pt in points))
    # 同一地名只有一处落点，且所有独立编录的地点均与之相距不超过 30 km。
    allowed = [(gid, pt) for gid, pt in places.items() if all(distance(pt, old) <= 30 for old in points)]
    if len(allowed) == 1:
        gid, center = allowed[0]
        return center, dict(geonames_id=gid, city_match="exact_country_alias",
                            hilal_lines=sorted({n for lines in coords.get(key, {}).values() for n in lines})[:5])
    if not places and points and all(distance(pt, points[0]) <= 12 for pt in points):
        # 未列入城市库的地点，需要同一坐标至少两个月的独立编录。
        point = min(points, key=lambda xy: (-len(coords[key][xy]), xy))
        lines = sorted(coords[key][point])
        witnesses = {}
        for line in lines:
            witnesses.setdefault(months[line], line)
        if len(witnesses) >= 2:
            return point, dict(city_match="repeated_coordinate", hilal_lines=list(witnesses.values())[:5])
    return None


def main():
    ADMIN.clear()
    REVIEWED.clear()
    reviewed_towns()
    for n in ("countries.txt", "cities5000.zip", "license-geo.txt"):
        if not (RAW / n).exists():
            shutil.copyfile(WORK / n, RAW / n)
    want = set()
    months = {}
    anchors = collections.defaultdict(lambda: collections.defaultdict(list))
    for row in records(SOURCES):
        if not row.get("city"):
            continue
        key = town_key(row)
        if "observed" in row:
            want.add(key)
        if len(row["hilal"]) == 1:
            a = row["hilal"][0]
            if abs(a["lat"]) <= 90 and abs(a["lon"]) <= 180:
                anchors[key][a["lat"], a["lon"]].append(a["line"])
                months[a["line"]] = row["ref"]
    aliases = gazetteer(want)
    positions = {k:choose_position(k, anchors, aliases, months) for k in sorted(want)}
    groups = collections.defaultdict(list)
    exclusions = []
    conflicts = set()
    for row in records(SOURCES):
        coord = dict(source="ICOP", ref=row["ref"], date=row["date"], locator=row["locator"],
                     entry_sha256=row["entry_sha256"], session=row["session"])
        if "reason" in row:
            exclusions.append({**coord, "reason":row["reason"]})
            continue
        key = town_key(row)
        if not positions[key] or key == ("egypt", "مصر") or (ADMIN.get(key) and name(row["admin"]) not in ADMIN[key]):
            exclusions.append({**coord, "reason":"城市无法唯一定位或坐标矛盾", "city":row["city"],
                               "country":row["country"]})
            continue
        point, where = positions[key]
        lat, lon = map(lambda n:round(n, 4), point)
        group = row["date"], lat, lon, row["session"]
        if row["cloud"] not in ("clear", "partly cloudy"):
            exclusions.append({**coord, "reason":"完全阴天或天空记录不全"})
            continue
        if any((other["flag"] == "V") != row["observed"] for other in row["hilal"]):
            conflicts.add((group,row["target"]))
        fact = dict(**coord, target=row["target"], lat=lat, lon=lon, place=row["country"] + " · " + row["city"], admin=row["admin"],
                    observation_method=row["methods"], context=row["cloud"],
                    matched_rows=[x["line"] for x in row["hilal"]], observed=row["observed"],
                    location_evidence=where, station_id=digest(str((lat, lon)))[:16], observer=row["witness_hash"])
        groups[group].append(fact)
    past = {x["group"] for x in records(FACTS / "historical.jsonl")}
    accepted = []
    duplicates = []
    for k, items in sorted(groups.items()):
        # 同城同时段只出一次。若两类渠道共有，先取单纯肉眼组，选择规则不读结果。
        target = "eye" if any(x["target"]=="eye" for x in items) else "any_visual"
        duplicates.extend(dict(**x, reason="同城同时段已保留单纯肉眼组")
                          for x in items if x["target"]!=target)
        items = [x for x in items if x["target"]==target]
        if (k,target) in conflicts or len(set(x["observed"] for x in items)) > 1:
            exclusions.extend(dict(**x, reason="同地点报告或独立转录相互矛盾") for x in items)
            continue
        day, lat, lon, session = k
        direction = -1 if session=="morning" else 1
        geo = moon_at_horizon(day, lat, lon, session=="morning")
        if not geo or not -18 <= geo["age_h"] * direction <= 84:
            exclusions.extend(dict(**x, reason="月相或日期与该时段尝试窗口不合") for x in items)
            continue
        gid = month_id(geo["conjunction"])
        if gid in past:
            exclusions.extend(dict(**x, reason="同一朔已进入历史卷") for x in items)
            continue
        if items[0]["observed"] and (geo["age_h"]*direction <= 0 or geo["lag_min"]*direction < -3):
            exclusions.extend(dict(**x, reason="正报告的月相方向或地平线位置存疑") for x in items)
            continue
        item = items[0]
        item.update(group=gid, audit_geo=geo,
                    corroborating=[x["locator"] for x in items[1:]])
        accepted.append(item)
        duplicates.extend(dict(**x,reason="同一城市同一日合并") for x in items[1:])
    assert len(accepted) + len(duplicates) + len(exclusions) == sum(1 for _ in records(SOURCES))
    jsonl(FACTS / "icop.jsonl", accepted)
    jsonl(EXCLUDED / "icop.jsonl", exclusions + duplicates)
    jsonl(ROOT / "evidence" / "icop_requests.jsonl", list(records(WORK / "icop" / "log.jsonl")))
    stats = dict(accepted=len(accepted), merged=len(duplicates), events=len({x["group"] for x in accepted}),
                 people_hashes=len({x["observer"] for x in accepted}),
                 cities=len({x["station_id"] for x in accepted}),
                 countries=len({x["place"].split(" · ")[0] for x in accepted}),
                 by_weather=collections.Counter(x["context"] for x in accepted),
                 by_session_target=collections.Counter(x["session"]+"/"+x["target"] for x in accepted),
                 reasons=collections.Counter(x["reason"] for x in exclusions))
    put(ROOT / "evidence" / "check_icop.json", stats)
    print(stats)


if __name__ == "__main__":
    main()
