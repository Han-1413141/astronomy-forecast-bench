"""按星表实体和观测日期去重。源文件按行读取，候选索引存于项目内 SQLite。"""
import csv
import math
import sqlite3
from collections import Counter, defaultdict
from datetime import date, datetime
from decimal import Decimal
from itertools import zip_longest
import json

from astrobench.files import WORK, ROOT, FACTS, digest, put, compact, jsonl

CANDIDATES = ROOT / "evidence" / "candidates"
DATUM = {"84", "85", "86", "87", "88", "89", "90", "91", "10"}


def tabular(path):
    """保留 VizieR 返回的原始物理行号与不含动态头的行摘要。"""
    header = None
    skip = 0
    with path.open(encoding="utf-8-sig", buffering=256 * 1024, newline="") as f:
        for line_no, line in enumerate(f, 1):
            if line.startswith("#") or not line.strip():
                continue
            pieces = line.rstrip("\n\r").split("\t")
            if header is None:
                header = pieces
                skip = 2
            elif skip:
                skip -= 1
            else:
                assert len(pieces) == len(header)
                yield line_no, dict(zip(header, (x.strip() for x in pieces))), digest(line.rstrip("\n\r"))


def angle(value):
    a, b, c = map(float, value.split())
    if not (0 <= b < 60 and 0 <= c < 60):
        raise ValueError("角度分秒超界")
    return (-1 if value.startswith("-") else 1) * (abs(a) + b/60 + c/3600)


def db_open(cache_file="selection.sqlite3"):
    conn = sqlite3.connect(WORK / cache_file)
    conn.executescript("""
        PRAGMA temp_store=FILE;
        PRAGMA cache_size=-2048;
        CREATE TABLE IF NOT EXISTS sky (xz INTEGER PRIMARY KEY, payload TEXT);
        CREATE TABLE IF NOT EXISTS aliases (id TEXT, xz INTEGER, PRIMARY KEY (id,xz));
        CREATE TABLE IF NOT EXISTS options (xz INTEGER, night TEXT, quality TEXT, detail TEXT);
        CREATE TABLE IF NOT EXISTS matches (night TEXT PRIMARY KEY, xz INTEGER UNIQUE);
        DELETE FROM sky;
        DELETE FROM aliases;
        DELETE FROM options;
        DELETE FROM matches;
    """)
    return conn


def register(conn, source):
    for line, row, sha in tabular(WORK / source):
        if not all(row[k] for k in ("RAICRS", "DEICRS", "pmRA", "pmDE", "XZ", "Vmag")):
            continue
        if row["m_DM"]:
            continue
        xz = int(row["XZ"])
        astrometry = dict(ra_h=round(angle(row["RAICRS"]), 9), dec_deg=round(angle(row["DEICRS"]), 8),
                          pm_ra_s_per_century=float(row["pmRA"]), pm_dec_arcsec_per_century=float(row["pmDE"]))
        star = dict(xz=xz, vmag=float(row["Vmag"]), position=astrometry,
                    catalog_file=source, catalog_row=line, catalog_sha256=sha)
        conn.execute("INSERT OR IGNORE INTO sky VALUES (?,?)", (xz, compact(star)))
        for prefix, field in (("X", "XZ"), ("R", "ZC"), ("S", "SAO")):
            if row[field] and int(row[field]) > 0:
                conn.execute("INSERT OR IGNORE INTO aliases VALUES (?,?)", (prefix + str(int(row[field])), xz))
        hip = row["HIP"]
        if hip.startswith("H") and hip[1:].strip().isdigit():
            conn.execute("INSERT OR IGNORE INTO aliases VALUES (?,?)", ("H"+str(int(hip[1:])), xz))
    conn.commit()


def reason(r, sources=("P", "A"), datums=DATUM):
    if r["Phen"] == "M":
        return "明确未掩，单列阴性机会"
    if r["Phen"] not in ("D", "R"):
        return "非消失或复现接触"
    if r["CatID"] not in ("S", "R", "X") or not r["CatNum"]:
        return "星表标识不足或非恒星"
    if r["DupErr"] or r["Valid"] or r["Cert"] != "1" or r["Obs"] != r["Src"]:
        return "有订正、重复、有效性标志或非确信观测"
    if r["Graze"] or r["Double"] or r["WDS"]:
        return "掠掩、双星或组分歧义"
    if r["Time"] not in ("G", "N", "R") or r["Srce"] not in sources:
        return "计时或来源不满足普通掩星卷"
    if r["HDatum"] not in datums or not all(r[k] for k in ("Long", "Lat", "Alt")):
        return "位置基准或高度缺失"
    if not r["Accur"] or not 0 < float(r["Accur"]) <= 0.25:
        return "未给有效精度或大于 0.25 秒"
    if not r["OC"] or abs(float(r["OC"])) > 4:
        return "档案月缘残差缺失或绝对值大于 4 角秒"
    return ""


def direction(r, axis):
    # PA 指月心到接触点，PAmoon 指月球运动。正投影为前缘消失，负投影为后缘复现。
    # 冲突和圆整到零的运动都不能据此改写原记录。只排除歧义项。
    if not all(axis[name] for name in ("PA", "PAmoon", "dMoon")):
        return None
    angle_diff = math.radians(float(axis["PA"]) - float(axis["PAmoon"]))
    velocity = float(axis["dMoon"]) * math.cos(angle_diff)
    return round(velocity, 7)


def select(conn):
    # 先按每夜可选目标数排序，减少可用目标少的夜晚被多次占用的星号挤出。
    # 通过增广路保证在每星、每夜最多一次的约束下匹配数最大。
    conn.executescript("""
        CREATE INDEX IF NOT EXISTS night_quality ON options(night, quality);
        CREATE INDEX IF NOT EXISTS pair ON options(night,xz);
    """)
    owners = {}
    by_night = {}
    choices = {}
    for night, xz in conn.execute("SELECT night,xz FROM options ORDER BY night,quality"):
        choices.setdefault(night, {})[xz] = None
    def augment(first):
        queue = [first]
        parents = {first: None}
        used = set()
        for day in queue:
            for star in choices[day]:
                if star in used:
                    continue
                used.add(star)
                next_day = owners.get(star)
                if next_day is not None:
                    if next_day not in parents:
                        parents[next_day] = (day, star)
                        queue.append(next_day)
                    continue
                while True:
                    owners[star] = day
                    by_night[day] = star
                    if parents[day] is None:
                        return
                    day, star = parents[day]
    for night in sorted(choices, key=lambda d:(len(choices[d]), d)):
        augment(night)
    conn.executemany("INSERT INTO matches VALUES (?,?)", by_night.items())
    conn.commit()
    return len(by_night)


def main():
    conn = db_open()
    for f in ("stars.tsv", "stars_faint.tsv"):
        if (WORK / f).exists():
            register(conn, f)
    total = Counter()
    misses = []
    details = CANDIDATES / "occultation_exclusions.jsonl"
    details.parent.mkdir(exist_ok=True, parents=True)
    with details.open("w", encoding="utf-8", newline="\n") as skip:
        for observation, geometry in zip_longest(tabular(WORK / "occ_obs.tsv"), tabular(WORK / "occ_axis.tsv")):
            line, r, sha = observation
            axis_line, axis, axis_sha = geometry
            if any(axis[field] != r[field] for field in ("recno","Obs","CatID","CatNum","Phen")):
                raise ValueError("方向表与接触表记录不对应")
            rec = int(r["recno"])
            why = reason(r)
            sign = direction(r, axis)
            if not why and (sign is None or sign * (1 if r["Phen"] == "D" else -1) <= 0):
                why = "接触代码与原档月缘运动方向冲突或缺失"
                skip.write(compact(dict(recno=rec, reason=why, contact=r["Phen"], pa=axis["PA"],
                                        pa_moon=axis["PAmoon"], velocity=sign, axis_row=axis_line,
                                        axis_sha256=axis_sha, obs_sha256=sha)) + "\n")
                total[why] += 1
                continue
            if r["Phen"] == "M":
                misses.append(dict(recno=rec, day=r["Obs"][:10], target=r["CatID"] + r["CatNum"],
                                   certainty=r["Cert"], valid=r["Valid"], graze=r["Graze"],
                                   datum=r["HDatum"], sha256=sha, time_source=r["Time"]))
            if not why:
                alias = r["CatID"] + str(int(r["CatNum"]))
                found = conn.execute("SELECT xz FROM aliases WHERE id=?", (alias,)).fetchall()
                if len(found) != 1:
                    why = "无唯一的非双星星表对应"
            if not why:
                try:
                    dt = datetime.fromisoformat(r["Obs"])
                    lat = angle(r["Lat"])
                    lon = angle(r["Long"])
                except ValueError:
                    why = "日期或站点格式存疑"
            if why:
                skip.write(compact(dict(recno=rec, reason=why)) + "\n")
                total[why] += 1
                continue
            xz = found[0][0]
            day = dt.date().isoformat()
            # 题面使用近似站位，约千米。与个人身份、站名和原报摘要隔离。
            item = dict(recno=rec, obs_row=line, obs_sha256=sha, alias=alias, day=day, contact=r["Phen"],
                        axis_row=axis_line, axis_sha256=axis_sha, radial_arcsec_s=sign,
                        pa=float(axis["PA"]), pa_moon=float(axis["PAmoon"]),
                        utc=r["Obs"], lat=round(lat, 2), lon=round(lon, 2), height_m=10*round(float(r["Alt"])/10),
                        horizontal_datum=r["HDatum"], vertical_datum=r["VDatum"], method=r["Meth1"],
                        time_source=r["Time"], accuracy_s=float(r["Accur"]), source_code=r["Srce"],
                        limb=r["Limb"], oc_arcsec=float(r["OC"]), certainty=r["Cert"])
            q = (str("GRN".index(r["Time"])) + str(int(r["Meth1"] not in ("G", "V", "P"))) +
                 f"{float(r['Accur']):.3f}/" + digest(str(rec)))
            conn.execute("INSERT INTO options VALUES (?,?,?,?)", (xz, day, q, compact(item)))
        conn.commit()
        n = select(conn)
        query = """SELECT o.detail, s.payload FROM matches m JOIN options o
                   ON o.xz=m.xz AND o.night=m.night JOIN sky s ON s.xz=m.xz
                   WHERE o.quality=(SELECT MIN(u.quality) FROM options u
                       WHERE u.night=m.night AND u.xz=m.xz) ORDER BY o.night"""
        by_source = Counter()
        by_contact = Counter()
        def items():
            for detail, payload in conn.execute(query):
                entry = {**json.loads(detail), **json.loads(payload)}
                key = entry["source_code"]
                by_source[key] += 1
                by_contact[entry["contact"]] += 1
                entry.update(group="XZ/" + str(entry["xz"]), source="ILOC" if key == "P" else "IOTA",
                             split="dev" if key == "P" else "test", tolerance_s=60)
                yield entry
        jsonl(FACTS / "occultation.jsonl", items())
        assert sum(by_source.values()) == n
        for row, in conn.execute("""SELECT o.detail FROM options o
            LEFT JOIN matches m ON m.xz=o.xz AND m.night=o.night
            WHERE m.night IS NULL OR o.quality != (SELECT MIN(u.quality) FROM options u
                       WHERE u.night=m.night AND u.xz=m.xz)"""):
            why = "同星或同一世界日仅选一条"
            skip.write(compact(dict(recno=json.loads(row)["recno"], reason=why)) + "\n")
            total[why] += 1
    conn.close()
    jsonl(CANDIDATES / "occultation_misses.jsonl", misses)
    stats = dict(n=n, by_source=by_source, by_contact=by_contact, rejected=total,
                 original=n+sum(total.values()), misses=len(misses))
    print(stats)
    put(ROOT / "evidence" / "check_occultation.json", stats)


if __name__ == "__main__":
    main()
