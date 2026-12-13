"""USNO 单站日食服务。串行、可断点继续，不把超时和其他错误计作不可见。"""
import argparse
from datetime import date
import time
import zipfile
from astrobench.files import WORK, RAW, ROOT, compact, put, read, records, file_hash
from .acquire import fetch

HOME = WORK / "usno"
BASE = "https://aa.usno.navy.mil/api/eclipses/solar/"
KEYS = ["BAO","Lijiang","lulin","OAO","sso","Otehiwai Observatory","vbo","wise",
        "salt","greenwich","lapalma","keck","Palomar","mcdonald","dao","omm","NOV","ctio","oalp"]


def positions():
    catalogue = read(WORK / "station.json")
    points = {}
    for key in KEYS:
        r = catalogue[key]
        code = key.lower().replace(" observatory","")
        points[code] = dict(name=r["name"],lat=round(r["latitude"],5),
                            lon=round((r["longitude"]+180)%360-180,5),height=round(r["elevation"]),
                            key=key,source=r["source"])
    if (WORK/"sites.json").exists() and read(WORK/"sites.json")!=points:
        raise ValueError("历表网格与原始站表不一致")
    put(WORK/"sites.json", points)
    return points


def run(start, end):
    import requests
    if not 1800 <= start <= end <= 2050:
        raise ValueError("超出 USNO 的日期范围")
    points = positions()
    HOME.mkdir(exist_ok=True)
    log_path=HOME/"log.jsonl"
    old={x["file"]:x for x in records(log_path)} if log_path.exists() else {}
    with requests.Session() as session, log_path.open("a", encoding="utf-8", newline="\n") as log:
        def get(filename,url,negative=False):
            path = HOME/filename
            if filename in old:
                if file_hash(path)!=old[filename]["sha256"] or old[filename]["url"]!=url:
                    raise ValueError("归档与 URL 或摘要不相符 "+filename)
                return read(path)
            for j in range(3):
                entry=fetch(url,path,session,accept_negative=negative)
                if not entry.get("cached"):
                    time.sleep(1.1)
                if entry.get("error"):
                    if entry.get("status") in (400,403,404,429):
                        break
                    time.sleep(2**(j+1))
                    continue
                result = read(path)
                if entry.get("cached"):
                    entry["status"] = 400 if result.get("error") else 200
                status=entry["status"]
                if status==400 and not (negative and result.get("error","").strip()==
                            "Eclipse not visible from selected location.  Please try another location."):
                    raise ValueError("非约定错误类型")
                if status==200 and ("properties" if negative else "eclipses_in_year") not in result:
                    raise ValueError("缺少历表字段")
                stored={k:entry[k] for k in ("url","sha256","accessed","status")}
                log.write(compact(dict(file=filename,**stored))+"\n")
                log.flush()
                return result
            raise RuntimeError((filename,entry.get("error")))
        # 从距离已归档年最近的年份向前补齐，因中断未完成的年不进入正式卷。
        for year in range(end,start-1,-1):
            annual=get(f"{year}.json",BASE+f"year?year={year}&ID=AstrCal1")
            for ev in annual["eclipses_in_year"]:
                day=date(ev["year"],ev["month"],ev["day"])
                assert day.year==year
                for code, site in points.items():
                    url = BASE + (f"date?date={day}&coords={site['lat']},{site['lon']}"
                                 f"&height={site['height']}&ID=AstrCal1")
                    get(f"{day}_{code}.json",url,True)
            print(year,len(annual["eclipses_in_year"]),flush=True)


def pack(rows):
    target=RAW/"usno.zip"
    with zipfile.ZipFile(target.with_suffix(".tmp"),"w") as z:
        for record in rows:
            name=record["file"]
            path=HOME/name
            assert file_hash(path)==record["sha256"]
            z.writestr(zipfile.ZipInfo(name),path.read_bytes(),compress_type=zipfile.ZIP_DEFLATED)
    target.with_suffix(".tmp").replace(target)


if __name__=="__main__":
    parser=argparse.ArgumentParser()
    parser.add_argument("--start",type=int,default=2000)
    parser.add_argument("--end",type=int,default=2026)
    args=parser.parse_args()
    run(args.start,args.end)
