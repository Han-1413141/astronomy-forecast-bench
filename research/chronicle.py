"""以一次日食为单位汇合同行评议论文和史料校勘，保留史料解释层。"""
from collections import Counter, defaultdict
import hashlib
import shutil
from pathlib import Path
from astrobench.files import ROOT, RAW, FACTS, WORK, jsonl, read, put, digest, file_hash

ARTICLES = {"Qufu":"early709.html", "RS16":"rs-supp.pdf", "RS21":"rs2020.pdf",
            "Soma":"nagaoka.pdf", "Ming":"ming.pdf","Byzantium":"byz.html"}
FAMILIES = {"Qufu":"AncientChina", "RS16":"HistoricalRotation", "RS21":"HistoricalRotation",
            "Soma":"Japan", "Ming":"Ming","Byzantium":"Byzantium"}
DATES = ROOT / "research" / "history.psv"


def jdn(year, month, day, gregorian):
    """天文学年号。给定历日正午的儒略日数。"""
    a = (14-month)//12
    y, m = year + 4800 - a, month + 12*a - 3
    common = day + (153*m+2)//5 + 365*y + y//4
    return common - y//100 + y//400 - 32045 if gregorian else common - 32083


def archive():
    for name, item in (("rs-supp.pdf",4290869),("rs-supp.zip",4290866),
                       ("rs2020.pdf",13885860),("fig13885863.zip",13885863)):
        meta = read(WORK/f"fig-{item}.json")
        assert meta["license"]["name"] == "CC BY 4.0" and len(meta["files"]) == 1
        with (WORK/name).open("rb") as f:
            assert hashlib.file_digest(f,"md5").hexdigest()==meta["files"][0]["computed_md5"]
        if not (RAW/name).exists():
            shutil.copyfile(WORK/name,RAW/name)
        assert file_hash(RAW/name)==file_hash(WORK/name)
    if not (RAW/"CN.zip").exists():
        shutil.copyfile(WORK/"CN.zip",RAW/"CN.zip")


def main():
    archive()
    hashes = {key:file_hash(WORK / f) for key,f in ARTICLES.items()}
    by_day = defaultdict(list)
    for i,line in enumerate(DATES.read_text(encoding="utf-8").splitlines(),1):
        if line.startswith("#") or not line.strip():
            continue
        day,source,place,lat,lon,seen,tier,locator,position,reason = line.split("|")
        assert seen in "01" and tier in ("A","B") and source in ARTICLES
        by_day[day].append(dict(code_source=source, source_sha256=hashes[source],
                       name=place, lat=float(lat), lon=float(lon), total=seen=="1", tier=tier,
                       locator=locator, coordinates_source=position, interpretation=reason,
                       record_line=i, record_sha256=digest(line)))
    facts = []
    for day,sites in by_day.items():
        assert len({p["name"] for p in sites})==len(sites)
        families = {FAMILIES[p["code_source"]] for p in sites}
        assert len(families)==1
        y,m,d = map(int,day.rsplit("-",2))
        gregorian = (y,m,d)>=(1582,10,15)
        assert (y,m,d)<(1582,10,5) or gregorian
        midday = jdn(y,m,d,gregorian)
        label = "直接记述" if all(a["tier"]=="A" for a in sites) else "含校勘判断"
        facts.append(dict(source=families.pop(), group="solar/"+str(midday), date=day,
                          calendar="Gregorian" if gregorian else "Julian", jdn=midday, stratum=label,
                          stations=sites))
    jsonl(FACTS/"chronicle.jsonl",sorted(facts,key=lambda x:x["jdn"]))
    skipped = [line.split("|") for line in (ROOT/"research"/"history_excluded.psv").read_text(
               encoding="utf-8").splitlines() if line and not line.startswith("#")]
    jsonl(ROOT/"evidence"/"candidates"/"chronicle.jsonl",
          (dict(source=s,locator=l,reason=r) for s,l,r in skipped))
    counts = dict(events=len(facts), sites=sum(map(len,by_day.values())), family=Counter(x["source"] for x in facts),
                  site_total=Counter("yes" if x["total"] else "no" for a in by_day.values() for x in a),
                  site_grade=Counter(x["tier"] for a in by_day.values() for x in a))
    put(ROOT/"evidence"/"check_chronicle.json", counts)
    print(counts)


if __name__=="__main__":
    main()
