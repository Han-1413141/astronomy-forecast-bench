"""直接依据观测列复算分桶结果，并核验首试与事前历表。与建库解析器分别实现。"""
from collections import Counter, defaultdict
from datetime import date, datetime, timedelta
from decimal import Decimal as D, ROUND_FLOOR
from statistics import median, mean
import re

from astrobench.archive import verify_attempt
from astrobench.files import WORK, ROOT, digest, compact, file_hash, put, read, records

FOLDER = ROOT / "satellites"
PRIVATE = FOLDER / "private"
PUBLIC = FOLDER / "blind" / "questions.jsonl.gz"


def original(proof):
    """以十进制秒读取原始时间。只读取实测值，舍去拟合值。"""
    path = WORK / proof["file"]
    kind = proof["campaign"]
    lines = [x.strip() for x in path.read_text("latin1").splitlines() if x.strip()]
    if kind == "j79":
        desc = next(line for line in lines if line.lower().startswith("column 1"))
        assert "minutes" in desc.lower() and "UT" in desc
        hour = int(re.search(r"(\d+)h", desc)[1])
        mags = any("magnitude" in row.lower() for row in lines if row.lower().startswith("column 2"))
        for string in lines:
            if len(string.split()) == 2 and re.match(r"^[+\-.\d]", string):
                a, b = map(D, string.split())
                yield 3600 * hour + 60 * a, 10 ** (-0.4 * float(b)) if mags else float(b)
    elif kind == "sat95":
        correction = proof.get("midnight", {}).get("offset", 0)
        if correction:
            assert proof["day"] == "1995-07-22" and proof["event"] == "3E2" and correction == -86400
        for row in lines[4:]:
            h, m, s, mag = map(D, row.replace("D", "E").split()[:4])
            yield 3600 * h + 60 * m + s + correction, 10 ** (-0.4 * float(mag))
    elif kind in ("u07", "campaign21"):
        for row in lines:
            time, flux = row.split()[:2]
            yield D(time) * 60, float(flux)
    elif kind == "j21":
        jd = D("2400000.5") + (date.fromisoformat(proof["day"]) - date(1858, 11, 17)).days
        for row in lines:
            day, sec, flux = map(D, row.split()[:3])
            assert abs((day - jd) * 86400 - sec) < D(".02")
            yield sec, float(flux)
    elif kind == "sat09":
        epoch = (date.fromisoformat(proof["day"]) - date(1858, 11, 17)).days
        bias = D("65.184") if proof["day"] < "2009-01-01" else D("66.184")
        assert bias == D(str(proof["tt_minus_utc"]))
        for row in lines:
            mjd, clock, flux = map(D, row.split()[:3])
            second = (mjd - epoch) * 86400 - bias
            clock_utc = 60 * clock - (bias if proof["second_column"] == "TT" else 0)
            assert abs(float(second - clock_utc + 43200) % 86400 - 43200) <= .121
            yield second, float(flux)
    else:
        raise ValueError(kind)


def direct(proof):
    point = defaultdict(list)
    for instant, flux in original(proof):
        point[instant].append(flux)
    assert len(point) == proof["n_times"], proof["file"]
    assert sum(map(len, point.values())) == proof["n_raw"]
    result = []
    for phase in (0, 30):
        bins = defaultdict(list)
        for second, fluxes in point.items():
            k = int(((second - phase) / 60).to_integral_value(rounding=ROUND_FLOOR))
            bins[k].append(median(fluxes))
        candidates = sorted((median(vals), k) for k, vals in bins.items() if len(vals) >= 3)
        value, k = candidates[0]
        assert value < candidates[1][0] and len(candidates) >= 5
        assert all(len(bins[n]) >= 3 for n in range(k-2, k+3))
        result.append(k * 60 + 30 + phase)
        if phase == 0:
            assert len(bins[k]) == proof["measured"]["inside_samples"], proof["file"]
    assert abs(result[0] - result[1]) <= 60
    assert result[0] == proof["measured"]["seconds"], (proof["file"], result)
    return result[0]


def verify_position(loc, proof):
    assert -90 <= loc["lat"] <= 90 and -180 <= loc["lon"] < 180
    assert loc["key"] == proof["site"]
    if not loc.get("file"):
        assert loc["key"] in {"PAU", "AUR", "UNV", "VBO"}
        assert loc["doi"] == "10.1093/mnras/stac2538" and loc["table"] == "Table 2"
    elif loc["file"].startswith("research/"):
        line = (ROOT / loc["file"]).read_text("utf8").splitlines()[loc["line"] - 1]
        assert loc["sha256"] == digest(line)
        assert line.split("|")[1] == loc["raw_label"]
    elif loc["file"].endswith(".htm"):
        from bs4 import BeautifulSoup
        html = BeautifulSoup((WORK / loc["file"]).read_bytes(), "lxml")
        line = html.find("pre").get_text().splitlines()[loc["line"] - 1]
        assert line.split()[0] == loc["key"] and digest(line) == loc["sha256"]
    else:
        assert loc["file"] == proof["file"] and loc["key"] == "header"


def check_evidence():
    stats = read(PRIVATE / "counts.json")
    manifest = {a["file"]: a for a in records(PRIVATE / "sources.jsonl.gz")}
    assert file_hash(PRIVATE / "sources.jsonl.gz") == stats["source_sha256"]
    assert file_hash(ROOT / "research/satellite_sites.psv") == stats["station_table_sha256"]
    for source in manifest.values():
        assert source["url"] and source["rights"] and source["accessed"] and source["bytes"] > 0
    questions = {q["id"]: q for q in records(PUBLIC)}
    seen, names, days = set(), set(), set()
    counts, station = Counter(), Counter()
    differences = []
    for key in records(PRIVATE / "keys.jsonl.gz"):
        q = questions[key["id"]]
        inp = q["input"]
        assert digest(compact(q)) == key["prompt_sha256"]
        assert set(q) == {"prompt", "id", "input", "cutoff", "task"} and q["task"] == "satellites"
        assert set(inp) == {"front","back","event","day","planet","lat","lon","target"}
        dt = datetime.fromisoformat(q["cutoff"])
        assert dt.date() + timedelta(days=7) == date.fromisoformat(inp["day"])
        assert dt.strftime("%H%M%S%z") == "000000+0000"
        event = str(inp["front"]) + inp["event"][0].upper() + str(inp["back"])
        assert key["group"] == "/".join((inp["planet"], inp["day"], event))
        assert key["group"] not in seen
        seen.add(key["group"])
        days.add(inp["day"])
        target = datetime.fromisoformat(key["reference"]["utc"])
        assert target.strftime("%Y-%m-%d") == inp["day"] and target.second == 30
        assert key["tolerance_s"] == 120 and key["split"] == "test"
        evidence = key["evidence"]
        assert all(inp[x] == evidence["location"][x] for x in ("lat", "lon"))
        times = []
        for part in [evidence] + evidence["others"]:
            source = part["measurement"]
            assert source["file"] not in names
            names.add(source["file"])
            assert manifest[source["file"]]["sha256"] == source["sha256"] == file_hash(WORK / source["file"])
            assert source["day"] == inp["day"] and source["event"] == event
            assert source["multiplicity"]["n"] <= 1 and source["planet_alt"] > 0 and source["sun_alt"] < 0
            verify_position(part["location"], source)
            seconds = direct(source)
            times.append(seconds)
            counts[source["campaign"]] += 1
            station["clock_24h"] += int("midnight" in source)
            station["jd_day_changes"] += int(source.get("original_day", inp["day"]) != inp["day"])
            station["disputed_header"] += int(source.get("diff_gt_0_1deg", False))
        assert times[0] == target.hour * 3600 + target.minute * 60 + 30
        if len(times) > 1:
            differences.append(max(times) - min(times))
            assert differences[-1] <= 120
    assert len(questions) == len(seen) == stats["groups"]
    assert len(names) == stats["accepted_curves"]
    exclusions = list(records(PRIVATE / "excluded.jsonl.gz"))
    assert all(x["reason"] and manifest[x["file"]]["sha256"] == x["sha256"] for x in exclusions)
    assert len(names | {x["file"] for x in exclusions}) == stats["curves_reviewed"]
    return dict(files=len(manifest), verified_curve_count=len(names), independent_readings=counts,
                groups=len(seen), dates=len(days), rejected=len(exclusions), multi_station_range_s=Counter(differences),
                source_checks=station, questions_sha256=file_hash(PUBLIC), keys_sha256=file_hash(PRIVATE / "keys.jsonl.gz"))


def controls():
    path = FOLDER / "controls/predictions.jsonl.gz"
    assert read(PRIVATE / "counts.json")["pre_event_controls_sha256"] == file_hash(path)
    raw = {}
    result = Counter()
    for entry in records(path):
        meta = entry["source"]
        name = meta["file"]
        if name not in raw:
            raw[name] = (WORK / "mutual/pred" / name).read_text("latin1").splitlines()
        assert meta["sha256"] == digest(raw[name][meta["row"] - 1])
        assert entry["available"] < entry["day"]
        result[entry["theory"]] += 1
    return result


def summary(rows):
    errors = [x["error_seconds"] for x in rows if x["status"] == "answered"]
    return dict(n=len(rows), answered=len(errors), hits=sum(x["exact"] for x in rows),
                median_abs_s=median(errors) if errors else None,
                within_30_s=sum(x <= 30 for x in errors), within_60_s=sum(x <= 60 for x in errors))


def trials():
    questions = {q["id"]: q for q in records(PUBLIC)}
    result = {}
    truth = {r["id"]: r["reference"]["utc"] for r in records(PRIVATE / "keys.jsonl.gz")}
    for name in ("science", "alternative", "coin"):
        path = FOLDER / "runs/v10" / name
        report = verify_attempt(path)
        assert report["status"] == "scored" and report["suite"] == "satellites"
        assert report["grading"]["keys_sha256"] == file_hash(PRIVATE / "keys.jsonl.gz")
        assert file_hash(path / "inputs.jsonl.gz") == file_hash(PUBLIC)
        items = list(records(path / "by_item.jsonl.gz"))
        answers = {a["id"]: a for a in records(path / "answers.jsonl")}
        assert len(items) == len(answers) == len(truth)
        per_group = defaultdict(list)
        for row in items:
            code = row["id"]
            inp = questions[code]["input"]
            proposed = answers[code]
            if "utc" in proposed:
                err = abs((datetime.fromisoformat(proposed["utc"]) - datetime.fromisoformat(truth[code])).total_seconds())
                assert err == row["error_seconds"] and row["exact"] == int(err <= 120)
            else:
                assert proposed["abstain"] is True and row["exact"] == 0
            per_group[row["family"]].append(row)
            per_group[inp["planet"]].append(row)
            per_group[inp["event"]].append(row)
        n_trace = 0
        n_table = 0
        trace_ids = set()
        for trace in records(path / "trace.jsonl.gz"):
            assert trace["id"] not in trace_ids and trace["output"] == answers[trace["id"]]
            trace_ids.add(trace["id"])
            n_trace += 1
            assert trace["request"] == questions[trace["id"]]
            if name != "coin":
                for item in trace["tool_calls"]:
                    for record in item["result"].get("eligible", []):
                        n_table += 1
                        assert record["available"] < trace["request"]["cutoff"][:10]
        assert n_trace == len(truth)
        if name != "coin":
            assert n_table >= 36
        day = defaultdict(list)
        for item in items:
            day[item["day_block"]].append(item["exact"])
        result[name] = dict(summary=summary(items), agreed_traces=n_trace, table_entries_before_cutoff=n_table, groups={k:summary(v) for k,v in per_group.items()},
                            macro_by_day=round(mean(mean(v) for v in day.values()), 6))
    return result


if __name__ == "__main__":
    review = check_evidence()
    review["checked_predictions"] = controls()
    review["trials"] = trials()
    print(compact({k:v["summary"] for k,v in review["trials"].items()}))
    print(compact({k:v for k,v in review.items() if k != "trials"}))
    put(PRIVATE / "review.json", review)
