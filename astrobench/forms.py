"""题面白名单与评分密钥分开生成。公开记录的 ID 不含来源、类别、时间顺序和答案。"""
from collections import Counter, defaultdict
from contextlib import ExitStack
from datetime import timedelta, date
from pathlib import Path
from tempfile import TemporaryDirectory

from . import VERSION
from .extensions import PARTITIONS
from .files import ROOT, FACTS, PRIVATE, PUBLIC, REFERENCE, HISTORY, compact, digest, jsonl, put, records


def opaque(identity):
    return "A" + digest("astronomical-blind-v1|" + compact(identity))[:18]


def order(rows, seed):
    return sorted(rows, key=lambda row: digest(str(seed) + "|" + row["id"]))


def moon(row):
    lat, lon = row["lat"], row["lon"]
    morning = row["session"] == "morning"
    day = row["date"]
    # 地方平太阳时用于跨时区约定。旧记录不伪称有 UTC 原始时间戳。
    when = "日出前的残月" if morning else "日落后的新月"
    if row["target"] == "eye":
        criterion = "肉眼看见这道月牙"
    else:
        criterion = "用肉眼或目视光学设备看到这道月牙，任一方式成功即算看见"
    place = f"北纬为正、东经为正的坐标（{lat}°, {lon}°）"
    if "place" in row:
        place = row["place"] + f"附近（参考纬度 {lat}°，经度 {lon}°，北、东为正）"
    cutoff = f"{day} 地方平太阳时 " + ("00:00" if morning else "12:00")
    qid = opaque(["moon", day, lat, lon, row["session"], row["target"]])
    public = dict(id=qid, task="crescent", cutoff=cutoff,
                  input=dict(date=day, latitude=lat, longitude=lon,
                             session=row["session"], target=row["target"]),
                  prompt=(f"为位于{place}的观测组做预报。起算和信息截止均为 {cutoff}。"
                          f"该组计划在当地 {day} 观测{when}。没有当晚或当晨的实况气象资料。"
                          f"请判断该组能否{criterion}。预报对象是本次实际观测结果。"
                          "只交一个 JSON 对象，含 id 和布尔字段 seen。弃答只填 id 和 abstain=true。"))
    split = "dev" if row["source"] == "Yallop" else "test"
    if row["source"] == "ICOP":
        split = "holdout"
    return public, dict(id=qid, track="crescent", split=split, family=row["source"],
                        group=row["group"], reference={"seen": row["observed"]},
                        evidence=row, stratum=row["session"] + "/" + row["target"])


def transit(row):
    qid = opaque(["transit", row["host"], row["signal"], row["cycle"]])
    data = row["prior"]
    origin = data["origin_bjd"]
    cutoff = data["cutoff"]
    site = data["platform"]
    cycle = row["cycle"]
    prompt = (f"{site}观测组需要为一个周期性凌星信号安排跟踪。时标统一为 BJD_TDB 减 {origin}，单位为日。"
              f"起算和信息截止均为 {cutoff}。此前可用的第 0 次中心时刻为 {data['epoch']}，"
              f"周期为 {data['period']} 日。")
    if "uncertainty_epoch" in data:
        prompt += f"历元和周期的标准不确定度分别为 {data['uncertainty_epoch']} 日和 {data['uncertainty_period']} 日。"
    if "history" in data:
        prompt += "此前逐次测得的中心时刻和序号见 input.history，每对数值依次为序号与时刻。"
    prompt += (f"请直接预报第 {cycle} 次凌星的中心时刻，保留至少 5 位小数。"
               f"按实测中心时刻前后 {row['tolerance_minutes']} 分钟判命中。只交一个 JSON 对象，含 id 和数字字段 mid。"
               "mid 沿用上述减过常数的日数。弃答只填 id 和 abstain=true。")
    public = dict(id=qid, task="transit", cutoff=cutoff, input={**data, "cycle": cycle}, prompt=prompt)
    secret = dict(id=qid, track="transit", split=row["split"], family=row["source"],
                  group=row["group"], reference={"mid": row["mid"]}, evidence=row,
                  stratum=row["stratum"], tolerance_minutes=row["tolerance_minutes"])
    return public, secret


def occultation(row):
    qid = opaque(["occultation", row["day"], row["xz"], row["contact"]])
    cutoff = (date.fromisoformat(row["day"]) - timedelta(days=7)).isoformat() + "T00:00:00Z"
    data = {k: row[k] for k in ("day", "contact", "lat", "lon", "height_m", "position", "vmag")}
    term = "消失" if row["contact"] == "D" else "复现"
    pos = row["position"]
    data["frame"] = row.get("frame", "ICRS")
    data["station_datum"] = row.get("station_datum","WGS84 或等效坐标")
    prompt = (f"观测组在 {cutoff} 起算，信息也截止于此。预报 {row['day']} 这个 UTC 日内，月球掩星时恒星{term}的时刻。"
              f"观测站约在纬度 {row['lat']}°、经度 {row['lon']}°、高度 {row['height_m']} 米，北、东为正。"
              f"站址水平基准为 {data['station_datum']}。目标视星等约 {row['vmag']}。"
              f"{data['frame']} 坐标在 J2000.0 历元为赤经 {pos['ra_h']} 小时、赤纬 {pos['dec_deg']}°。"
              f"每儒略世纪赤经变化 {pos['pm_ra_s_per_century']} 时间秒，赤纬变化 {pos['pm_dec_arcsec_per_century']} 角秒。"
              "本题只预报接触时刻。误差不超过 60 秒算命中。只交 JSON 对象，含 id 和 utc，后者用 YYYY-MM-DDTHH:MM:SSZ。"
              "弃答只填 id 和 abstain=true。")
    public = dict(id=qid, task="occultation", cutoff=cutoff, input=data, prompt=prompt)
    return public, dict(id=qid, track="occultation", split=row["split"], family=row["source"],
                        group=row["group"], reference={"utc": row["utc"] + "Z"},
                        tolerance_s=row["tolerance_s"], evidence=row, stratum=row["contact"])


def mutual(row):
    day = row["day"]
    cutoff = (date.fromisoformat(day)-timedelta(days=7)).isoformat()+"T00:00:00Z"
    front,typ,back = row["event"]
    satellite = {"1":"木卫一","2":"木卫二","3":"木卫三","4":"木卫四"}
    description = (f"{satellite[front]}从{satellite[back]}前方经过并遮挡后者"
                   if typ=="O" else f"{satellite[back]}进入{satellite[front]}投下的影子")
    data = dict(day=day,front=int(front),back=int(back),event="occultation" if typ=="O" else "eclipse",
                lat=row["lat"],lon=row["lon"])
    qid = opaque(["mutual",day,row["event"]])
    if row.get("target")=="sampled_minute":
        data["target"]="sampled_minute"
        criterion=("按实测光度核对。将每个 UTC 自然分钟内的归一化光通量取中位数，"
                   "每分钟至少需三个测点。选中位数最低的一分钟，以该分钟第 30 秒为时刻。")
    else:
        data["target"]="fitted"
        criterion="按研究者从该次光变曲线拟合的极小值时刻核对。"
    text = (f"为地面观测组预报木星卫星的光度变化。起算与信息截止均为 {cutoff}。"
            f"站址约在纬度 {row['lat']}°、经度 {row['lon']}°，北、东为正。"
            f"在 {day} 这个 UTC 日，{description}。选木星中心位于当地几何地平线上方、"
            "太阳中心在地平线下方的那次。请预报该次光变在地面测得的亮度最低时刻。"
            f"{criterion}误差不超过 {row['tolerance_s']} 秒算命中。"
            "只交一个 JSON 对象，含 id 和 utc。时刻写作 YYYY-MM-DDTHH:MM:SSZ。弃答只填 id 和 abstain=true。")
    public = dict(id=qid,task="mutual",cutoff=cutoff,input=data,prompt=text)
    return public,dict(id=qid,track="mutual",split=row["split"],family=row["source"],
                       group=row["group"],reference={"utc":row["utc"]},tolerance_s=row["tolerance_s"],
                     evidence=row,stratum=data["target"]+"/"+data["event"]+(
                         "/"+row["comparison"]["status"] if row["source"]=="PHEMU91" else ""))


def chronicle(row):
    qid = opaque(["chronicle", row["jdn"]])
    cutoff = row["jdn"] - 30.5
    sites = []
    mapping = {}
    for p in row["stations"]:
        code = "S" + digest(qid + p["name"])[:6]
        if code in mapping:
            raise ValueError("地名代码重复")
        mapping[code] = p["total"]
        sites.append(dict(code=code,name=p["name"],lat=p["lat"],lon=p["lon"]))
    data = dict(date=row["date"], calendar=row["calendar"], jdn=row["jdn"],
                stations=sorted(sites,key=lambda p:p["code"]))
    system = "格里历" if row["calendar"] == "Gregorian" else "儒略历"
    text = (f"回到儒略日 JD {cutoff} UT 起算，信息也截止于此。"
            f"为{system} {row['date']} 前后一次日食预报各地可见的最深阶段。年号含 0 年，"
            f"所给历日正午为 JD {row['jdn']} UT。地名对应近似观测区，纬度北正，经度东正。"
            "请选出在太阳位于当地可见天空期间，太阳光球曾被月面完全遮住的所有站。"
            "若仍留光环或部分光球则不选。按当地历史观测记录的校勘结论核对。"
            "只交 JSON 对象，含 id 和 total，后者为 input.stations 中所选 code 的不重复数组，"
            "没有站符合时填空数组。弃答只填 id 和 abstain=true。")
    public = dict(id=qid, task="chronicle", cutoff=cutoff, input=data, prompt=text)
    return public, dict(id=qid, track="chronicle", split="history", family=row["source"],
                        group=row["group"],reference={"total":sorted(k for k,v in mapping.items() if v)},
                        codes=sorted(mapping), stratum=row["stratum"], evidence=row)


def eclipse(row):
    d = date.fromisoformat(row["date"])
    qid = opaque(["eclipse", row["date"]])
    cutoff = (d - timedelta(days=30)).isoformat() + " 00:00 UT1"
    codes = {}
    positions = []
    maxima = {}
    for site in row["stations"]:
        code = "P" + digest(qid + site["key"])[:5]
        if code in codes:
            raise ValueError("站点代号冲突")
        codes[code] = site["key"]
        positions.append(dict(code=code, name=site["name"], lat=site["lat"],
                              lon=site["lon"], height_m=site["height"]))
        if site["time"] is not None:
            maxima[code] = site["time"]
    positions.sort(key=lambda p: p["code"])
    prompt = (f"本次观测安排以 {cutoff} 为预报起点和信息截止。针对全球日期为 {d} 的一次日食，"
              "从 input.stations 列出所有在当地食甚时太阳中心几何高度大于 0° 的站，并预报各站食甚时刻。"
              "只在日出或日落时见到一段偏食且食甚时太阳中心不在地平线上方的站不列入。忽略天气。"
              "纬度北正，经度东正，海拔单位米。只交 JSON 对象，含 id 与 maxima。"
              "maxima 为从站点 code 到 UT1 时刻 YYYY-MM-DDTHH:MM:SS 的映射，无符合站点时用空对象。"
              "地点正确且误差不超过 120 秒计该站命中。弃答只填 id 和 abstain=true。")
    public = dict(id=qid, task="eclipse", cutoff=cutoff, input=dict(date=str(d), stations=positions), prompt=prompt)
    return public, dict(id=qid, track="eclipse", split="reference", family=row["source"],
                        group=row["group"], reference={"maxima": maxima}, tolerance_s=120,
                        evidence=row, codes=codes, stratum=str(d.year))


# 0.6.0 各事实文件的入选记录数，每条记录生成一道题。
FACT_SOURCES = {
    "historical": (moon, 620), "icop": (moon, 2933),
    "transit": (transit, 245), "tess": (transit, 155), "epw": (transit, 49),
    "occultation": (occultation, 2745), "legacy": (occultation, 1312),
    "mutual": (mutual, 270), "photometry": (mutual, 286),
    "eclipse": (eclipse, 60), "chronicle": (chronicle, 29),
}


def collect(*, complete=False):
    seen = set()
    groups = {}
    paths = sorted(FACTS.glob("*.jsonl"))
    if complete:
        missing = sorted(set(FACT_SOURCES) - {p.stem for p in paths if p.is_file()})
        if missing:
            raise ValueError("evidence/facts 缺少 " + "、".join(name + ".jsonl" for name in missing))
    for path in paths:
        make, expected = FACT_SOURCES[path.stem]
        count = 0
        for count, row in enumerate(records(path), 1):
            question, key = make(row)
            if key["id"] in seen:
                raise ValueError("观察机会重复 " + key["id"])
            seen.add(key["id"])
            # 同一朔的站次不能跨开发和留出卷。历表参照与实测没有合分途径。
            group = key["track"], key["group"]
            if groups.setdefault(group, key["split"]) != key["split"]:
                raise ValueError("同一事件跨分卷 " + str(group))
            key["prompt_sha256"] = digest(compact(question))
            yield question, key
        if complete and count != expected:
            raise ValueError(f"{path.name} 应有 {expected} 条记录，实际 {count} 条")


def export(out, seed, track=None, split=None):
    if track in PARTITIONS:
        expected = PARTITIONS[track]
        if split not in (None, expected):
            raise ValueError("该扩展卷只有 "+expected)
        selected = order(records(ROOT / track / "blind" / "questions.jsonl.gz"), seed)
        if out.suffix == ".gz":
            from .packed import pack_rows
            pack_rows(out, selected)
        else:
            jsonl(out, selected)
        return len(selected)
    subject = "ephemeris" if track == "eclipse" or split == "reference" else (
              "history" if track=="chronicle" or split=="history" else "observations")
    selected = [q for q, k in collect() if suite_for(q) == subject
                and (not track or k["track"] == track) and (not split or k["split"] == split)]
    if not selected:
        raise ValueError("没有符合条件的题目")
    if out.suffix == ".gz":
        from .packed import pack_rows
        pack_rows(out, order(selected, seed))
    else:
        jsonl(out, order(selected, seed))
    return len(selected)


def suite_for(q):
    if q.get("task") in PARTITIONS:
        return q["task"]
    return {"eclipse":"ephemeris", "chronicle":"history"}.get(q.get("task"), "observations")


def _stage_build(staging, suites):
    questions = defaultdict(list)
    index = defaultdict(Counter)
    groups = defaultdict(set)
    with ExitStack() as stack:
        keys = {}
        for suite in suites:
            folder = staging / suite
            folder.mkdir()
            keys[suite] = stack.enter_context((folder/"keys.jsonl").open("w", encoding="utf-8", newline="\n"))
        for q, k in collect(complete=True):
            suite = suite_for(q)
            keys[suite].write(compact(k) + "\n")
            questions[suite].append((digest("7301|" + q["id"]), compact(q)))
            part = suite, k["track"], k["split"], k["family"]
            groups[part].add(k["group"])
            tally = index[part]
            tally["n"] += 1
            if k["track"] == "crescent":
                tally["seen" if k["reference"]["seen"] else "unseen"] += 1
            if k["track"] == "eclipse":
                tally["station_opportunities"] += len(k["codes"])
                tally["station_maxima"] += len(k["reference"]["maxima"])
            if k["track"] == "chronicle":
                tally["station_opportunities"] += len(k["codes"])
                tally["station_totality"] += len(k["reference"]["total"])
    stats = {}
    for suite in suites:
        summaries = []
        distinct = set()
        for part in sorted(index):
            subject, track, split, family = part
            if subject != suite:
                continue
            summaries.append(dict(track=track, split=split, family=family,
                                  groups=len(groups[part]), **index[part]))
            distinct.update((track, group) for group in groups[part])
        stats[suite] = dict(version=VERSION, questions=len(questions[suite]),
                            groups=len(distinct), families=summaries)
        folder = staging / suite
        with (folder/"questions.jsonl").open("w", encoding="utf-8", newline="\n") as out:
            for _, row in sorted(questions[suite]):
                out.write(row + "\n")
        put(folder/"counts.json", stats[suite])
    return stats


def build():
    folders = {"observations": (PRIVATE, PUBLIC), "ephemeris": (REFERENCE/"private", REFERENCE/"blind"),
               "history": (HISTORY/"private", HISTORY/"blind")}
    with TemporaryDirectory(dir=ROOT) as tmp:
        staging = Path(tmp)
        try:
            stats = _stage_build(staging, folders)
        except (ValueError, KeyError, TypeError, FileNotFoundError) as exc:
            raise ValueError(f"无法构建 {VERSION} 试卷：{exc}。请使用完整研究包。") from exc
        for suite, (secret, public) in folders.items():
            for folder, name in ((public, "questions.jsonl"), (secret, "keys.jsonl"), (secret, "counts.json")):
                folder.mkdir(parents=True, exist_ok=True)
                (staging/suite/name).replace(folder/name)
    return stats
