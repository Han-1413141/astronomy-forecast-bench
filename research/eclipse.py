"""按固定站网完整纳入 USNO 年表中的日食，单次日食只出一道题。"""
from collections import Counter
from datetime import date, datetime, timedelta

from astrobench.files import FACTS, WORK, RAW, ROOT, records, read, file_hash, jsonl, put
from astrobench.sky import month_id, astro
from .usno_grid import positions, pack


def key_time(day, info):
    """USNO 只给日号，跨月时用前后一天复原年月。"""
    dates = [day + timedelta(days=offset) for offset in (-1, 0, 1)]
    dates = [d for d in dates if d.day == int(info["day"])]
    if len(dates) != 1:
        raise ValueError("食甚日期不能唯一确定")
    return dates[0].isoformat() + "T" + info["time"]


def main(first=2000,last=2026):
    folder = WORK / "usno"
    log = {x["file"]: x for x in records(folder / "log.jsonl")}
    stations = positions()
    assert len(stations) == 19
    total = []
    used = set()
    kinds = Counter()

    def checked(name):
        record = log[name]
        path = folder / name
        assert record["sha256"] == file_hash(path)
        used.add(name)
        return read(path)

    for year in range(first, last+1):
        annual = checked(f"{year}.json")
        for global_event in annual["eclipses_in_year"]:
            day = date(year, global_event["month"], global_event["day"])
            sites = []
            for name, data in stations.items():
                file = f"{day}_{name}.json"
                response = checked(file)
                item = {**data, "locator": file, "time": None}
                if "error" in response:
                    assert log[file]["status"] == 400 and response["error"].strip() == (
                        "Eclipse not visible from selected location.  Please try another location.")
                    item["status"] = "no_local_eclipse"
                else:
                    assert log[file]["status"] == 200
                    prop = response["properties"]
                    local_start = date(prop["year"], prop["month"], prop["day"])
                    assert abs((local_start - day).days) <= 1
                    assert all(abs((datetime.fromisoformat(key_time(day,e)).date()-day).days)<=1
                               for e in prop["local_data"])
                    coords = response["geometry"]["coordinates"]
                    assert abs(coords[0] - data["lon"]) < 0.0001 and abs(coords[1] - data["lat"]) < 0.0001
                    assert float(response["geometry"]["height"].rstrip("m")) == data["height"]
                    local = prop["local_data"]
                    peak = [e for e in local if e["phenomenon"] == "Maximum Eclipse"]
                    assert len(peak) <= 1 and local
                    if peak:
                        item["altitude"] = float(peak[0]["altitude"])
                        if item["altitude"] > 0:
                            item["time"] = key_time(day, peak[0])
                            item["status"] = "maximum_above"
                        else:
                            item["status"] = "maximum_at_or_below"
                    else:
                        assert any(e["phenomenon"] in ("Sunrise", "Sunset") for e in local)
                        item["status"] = "partial_only"
                kinds[item["status"]] += 1
                sites.append(item)
            t = astro.SearchMoonPhase(0, astro.Time.Parse(str(day)).AddDays(-1), 3)
            group = month_id(str(t))
            total.append(dict(source="USNO", group=group, date=str(day), stations=sites,
                              yearly_source=f"{year}.json"))
    assert len(used)==last-first+1+len(total)*len(stations)
    assert len(total) == len(set(x["group"] for x in total))
    manifest = [log[k] for k in sorted(used)]
    pack(manifest)
    jsonl(FACTS / "eclipse.jsonl", total)
    jsonl(ROOT / "evidence" / "usno_requests.jsonl", manifest)
    put(ROOT / "evidence" / "check_usno.json",dict(first_year=first,last_year=last,
         events=len(total),stations=len(stations),opportunities=sum(kinds.values()),status=kinds))
    print("完整站网", len(total), kinds)


if __name__ == "__main__":
    main()
