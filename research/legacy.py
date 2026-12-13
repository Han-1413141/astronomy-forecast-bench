"""扩展较早的普通月掩星。新版星表只用于跨号和排歧，题面位置只从事前资料生成。"""
import math
import json
from collections import Counter
from datetime import datetime, timedelta
from itertools import zip_longest

from astrobench.files import ROOT, WORK, FACTS, records, jsonl, digest, compact, put
from .occult import CANDIDATES, DATUM, tabular, angle, register, db_open, reason, direction, select

# VI/132C ReadMe 注 28。保留原测地基准，避免把旧地域坐标标为 WGS84。
DATUM_NAMES = {code:"WGS84 或等效坐标" for code in DATUM}
DATUM_NAMES.update({
    "16":"European Datum 1950", "28":"New Zealand Geodetic Datum 1949",
    "29":"North American Datum 1927", "34":"OSGB36", "37":"Potsdam",
    "40":"Pulkovo 1942", "41":"South American Datum 1969", "46":"Tokyo Datum",
    "63":"Arc-Cape", "66":"Australian Geodetic Datum", "73":"Hermannskogel",
    "80":"ETRS89", "81":"Amersfoort 1885", "82":"NAD83"})
CODES = {"I":"ILOC", "P":"ILOC", "X":"ILOC", "A":"IOTA", "R":"RGO"}


def hip_position(r):
    # HIP 给出 ICRS 1991.25 历元。pmRA 是 mu_alpha cos(delta)，单位 mas/年。
    if r["MultFlag"] or r["CCDM"] or not all(r[k] for k in ("RAICRS","DEICRS","pmRA","pmDE","Vmag")):
        return None
    ra, dec = float(r["RAICRS"]), float(r["DEICRS"])
    mu = float(r["pmRA"])/math.cos(math.radians(dec))
    mud = float(r["pmDE"])
    return dict(ra_h=round(((ra + 8.75*mu/3600000)/15) % 24, 9),
                dec_deg=round(dec + 8.75*mud/3600000, 8),
                pm_ra_s_per_century=round(mu/150,7), pm_dec_arcsec_per_century=round(mud/10,6))


def sao_position(r):
    if r["delFlag"] or r["m_HD"] or not all(r[k] for k in ("RA2000","DE2000","pmRA2000","pmDE2000","Vmag")):
        return None
    return dict(ra_h=round(angle(r["RA2000"]),9), dec_deg=round(angle(r["DE2000"]),8),
                pm_ra_s_per_century=round(float(r["pmRA2000"])*100,6),
                pm_dec_arcsec_per_century=round(float(r["pmDE2000"])*100,6))


def separation(a,b):
    # J2000 两坐标的近似角距，仅作跨表错配排查。
    dx = (15*(a["ra_h"]-b["ra_h"])+180) % 360 - 180
    dy = a["dec_deg"]-b["dec_deg"]
    return round(3600*math.hypot(dx*math.cos(math.radians(a["dec_deg"])),dy),4)


def register_priors(conn):
    conn.executescript("""
        DROP TABLE IF EXISTS prior;
        CREATE TABLE prior (xz INTEGER, from_day TEXT, data TEXT, PRIMARY KEY(xz,from_day));
    """)
    for fn in ("stars.tsv", "stars_faint.tsv"):
        register(conn, fn)
    for code, name, fn, available, frame, convert in (
        ("S","SAO","sao_area.tsv","1992-01-01","FK5",sao_position),
        ("H","HIP","hip_all.tsv","1998-01-01","ICRS",hip_position)):
        for line, row, sha in tabular(WORK/fn):
            alias = code + str(int(row[name]))
            found = conn.execute("SELECT s.xz,s.payload FROM aliases a JOIN sky s ON a.xz=s.xz WHERE a.id=?",
                                 (alias,)).fetchall()
            if len(found)!=1:
                continue
            pos = convert(row)
            if not pos:
                continue
            xz, data = found[0]
            original = json.loads(data)
            arcsec = separation(original["position"],pos)
            if arcsec > 5:
                continue
            star = dict(xz=xz, position=pos, vmag=float(row["Vmag"]), frame=frame,
                        catalog_file=fn, catalog_row=line, catalog_sha256=sha,
                        available_by=available, identifier=alias,
                        crosswalk_file=original["catalog_file"], crosswalk_row=original["catalog_row"],
                        crosswalk_sha256=original["catalog_sha256"], match_arcsec=arcsec)
            conn.execute("INSERT INTO prior VALUES (?,?,?)", (xz,available,compact(star)))
        conn.commit()


def inputs():
    for obs in tabular(WORK/"occ_old.tsv"):
        yield "occ_old.tsv",obs,obs
    for obs,axis in zip_longest(tabular(WORK/"occ_obs.tsv"),tabular(WORK/"occ_axis.tsv")):
        # 仅补原始卷因旧测地基准而未纳入的站点。
        if obs[1]["HDatum"] not in DATUM:
            if any(obs[1][k]!=axis[1][k] for k in ("recno","Obs","CatID","CatNum","Phen")):
                raise ValueError("辅助投影记录和原观测错位")
            yield "occ_obs.tsv",obs,axis


def build(conn):
    occupied = set()
    dates = set()
    for item in records(FACTS/"occultation.jsonl"):
        occupied.add(item["xz"])
        dates.add(item["day"])
    rejects = Counter()
    raw = Counter()
    with (CANDIDATES/"legacy_exclusions.jsonl").open("w",encoding="utf-8",newline="\n") as rejected:
        def reject(rec,why):
            rejects[why]+=1
            rejected.write(compact(dict(recno=rec,reason=why))+"\n")

        for fn,(line,r,sha),(axis_line,axis,axis_sha) in inputs():
            raw[fn]+=1
            rec = int(r["recno"])
            day = r["Obs"][:10]
            why = reason(r,CODES,DATUM_NAMES)
            if not why and day < "1992-01-08":
                why="未确认该截止日前可用的对应星表行"
            if not why and day in dates:
                why = "本日已有普通掩星"
            if not why:
                projected = direction(r,axis)
                if projected is None or projected*(1 if r["Phen"]=="D" else -1)<=0:
                    why = "原档接触方向冲突或投影缺失"
            if not why:
                alias = r["CatID"] + str(int(r["CatNum"]))
                hits = conn.execute("SELECT xz FROM aliases WHERE id=?",(alias,)).fetchall()
                if len(hits)!=1:
                    why = "无唯一单星跨号"
                elif hits[0][0] in occupied:
                    why = "主卷已用同星"
            if not why:
                try:
                    dt = datetime.fromisoformat(r["Obs"])
                    lat,lon = angle(r["Lat"]), angle(r["Long"])
                    cutoff = (dt.date()-timedelta(days=7)).isoformat()
                except ValueError:
                    why = "站点或时间格式存疑"
            if not why:
                xz = hits[0][0]
                if day>="2004-01-08":
                    star = json.loads(conn.execute("SELECT payload FROM sky WHERE xz=?",(xz,)).fetchone()[0])
                    star.update(frame="ICRS",available_by="2004-01-01")
                else:
                    data = conn.execute("SELECT data FROM prior WHERE xz=? AND from_day<=? ORDER BY from_day DESC LIMIT 1",
                                        (xz,cutoff)).fetchone()
                    if not data:
                        why="截止日前星表不全、复星或位置跨号存疑"
                    else:
                        star=json.loads(data[0])
            if why:
                reject(rec,why)
                continue
            item = dict(recno=rec,obs_file=fn,obs_row=line,obs_sha256=sha,axis_row=axis_line,axis_sha256=axis_sha,
                        alias=alias,day=day,contact=r["Phen"],radial_arcsec_s=projected,pa=float(axis["PA"]),
                        pa_moon=float(axis["PAmoon"]),utc=r["Obs"],lat=round(lat,2),lon=round(lon,2),
                        height_m=10*round(float(r["Alt"])/10),station_datum=DATUM_NAMES[r["HDatum"]],
                        horizontal_datum=r["HDatum"], vertical_datum=r["VDatum"],method=r["Meth1"],
                        time_source=r["Time"],accuracy_s=float(r["Accur"]),source_code=r["Srce"],
                        limb=r["Limb"],oc_arcsec=float(r["OC"]),certainty=r["Cert"],
                        group=f"XZ/{xz}",source=CODES[r["Srce"]],tolerance_s=60,
                        split="test" if r["Srce"]=="A" else "dev",**star)
            # 排序不参考观测时刻、O-C、程序表现或方向。
            quality = (str("GRN".index(r["Time"])) + str(int(r["Meth1"] not in ("G","V","P"))) +
                       str(int(r["HDatum"] not in DATUM)) + f"{float(r['Accur']):.3f}/" + digest(str(rec)))
            conn.execute("INSERT INTO options VALUES (?,?,?,?)",(xz,day,quality,compact(item)))
        conn.commit()
        n=select(conn)
        sources,contact,catalogs,datum = Counter(),Counter(),Counter(),Counter()
        query="""SELECT o.detail, m.night IS NOT NULL AND o.quality=(SELECT MIN(u.quality)
                 FROM options u WHERE u.xz=o.xz AND u.night=o.night) AS chosen
                 FROM options o LEFT JOIN matches m ON o.xz=m.xz AND o.night=m.night ORDER BY o.night"""
        def chosen():
            for payload,use in conn.execute(query):
                item = json.loads(payload)
                if not use:
                    reject(item["recno"],"同星或同日只取一条")
                    continue
                sources[item["source_code"]]+=1
                contact[item["contact"]]+=1
                catalogs[item["catalog_file"]]+=1
                datum[item["horizontal_datum"]]+=1
                yield item
        jsonl(FACTS/"legacy.jsonl",chosen())
        assert sum(sources.values())==n and n+sum(rejects.values())==sum(raw.values())
        return dict(n=n,by_source=sources,by_contact=contact,by_catalog=catalogs,by_datum=datum,
                    examined=raw,rejected=rejects)


def main():
    conn=db_open("legacy.sqlite3")
    try:
        register_priors(conn)
        stats=build(conn)
        put(ROOT/"evidence"/"check_legacy.json",stats)
        print(stats)
    finally:
        conn.close()


if __name__=="__main__":
    main()
