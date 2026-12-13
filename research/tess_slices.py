"""按 MAST 的正式产品名只读两分钟光变小段。服务器不能做字节区间读取时立即退出。"""
import argparse
from collections import defaultdict, Counter
from datetime import datetime, timezone
from functools import lru_cache
import gzip
import json
from math import isfinite
import os
from pathlib import Path
import re
from statistics import median
import struct
import time

from astrobench.files import WORK, ROOT, digest, file_hash, compact, put, read, records
from astrobench.storage import check_room

BASE = WORK / "eb"
CACHE = BASE / "sections"
ROW_LIMIT = 400
TIME_STEP = 120


@lru_cache(maxsize=1)
def mast_index():
    by_star = defaultdict(list)
    files = sorted(BASE.glob("obs_batch?.json"))
    assert len(files) == 8
    for p in files:
        contents = read(p)
        assert contents["status"] == "COMPLETE" and contents["paging"]["rowsTotal"] == len(contents["data"])
        for i, raw in enumerate(contents["data"]):
            name = raw["obs_id"]
            match = re.fullmatch(r"tess\d{13}-s(\d{4})-(\d{16})-\d{4}-s",name)
            if not match:
                continue
            tic = int(raw["target_name"])
            sector = raw["sequence_number"]
            assert int(match[2]) == tic and int(match[1]) == sector
            rec = dict(**raw, file=p.relative_to(WORK).as_posix(), data_index=i,
                       entry_sha256=digest(compact(raw)))
            by_star[tic,sector].append(rec)
    return by_star


def identify(tic, sector, full_bjd):
    approx_mjd = float(full_bjd) - 2400000.5
    return [entry for entry in mast_index()[tic, sector]
            if entry["t_min"] - 15/1440 <= approx_mjd <= entry["t_max"] + 15/1440]


def uri(product):
    tic = str(int(product["target_name"])).zfill(16)
    folders = "/".join(tic[j:j+4] for j in range(0,16,4))
    sector = f"s{product['sequence_number']:04d}"
    return "https://stpubdata.s3.amazonaws.com/tess/public/tid/" + sector + "/" + folders + "/" + product["obs_id"] + "_lc.fits"


def range_get(session, link, start, stop, etag=None):
    import requests
    assert 0 <= start <= stop and stop-start+1 <= 64000
    assert link.startswith(("https://stpubdata.s3.amazonaws.com/tess/public/tid/",
                            "https://stpubdata.s3.amazonaws.com/kepler/public/lightcurves/"))
    check_room()
    headers = {"Range":f"bytes={start}-{stop}", "Accept-Encoding":"identity"}
    if etag:
        headers["If-Match"] = etag
    with session.get(link, stream=True, headers=headers, timeout=(7,18)) as r:
        if r.status_code != 206:
            raise ValueError(f"{r.status_code} 服务未返回部分内容，不读取响应体")
        span = r.headers.get("Content-Range", "")
        if not span.startswith(f"bytes {start}-{stop}/"):
            raise ValueError("响应区间异常 "+span)
        if etag and r.headers.get("ETag") != etag:
            raise ValueError("产品版本变动")
        data = r.raw.read(stop-start+1)
        assert len(data) == stop-start+1
        locator = dict(url=link, range=span, etag=r.headers.get("ETag"),
                       timestamp=datetime.now(timezone.utc).isoformat(), sha256=digest(data))
    return locator, data


def store_segment(destination, meta, data):
    check_room()
    destination.parent.mkdir(exist_ok=True,parents=True)
    packed = gzip.compress(data,compresslevel=5,mtime=0)
    assert digest(gzip.decompress(packed)) == meta["sha256"]
    if destination.exists():
        assert digest(gzip.decompress(destination.read_bytes())) == meta["sha256"]
    else:
        interim = destination.with_suffix(".writing")
        with interim.open("xb") as target:
            target.write(packed)
            target.flush()
            os.fsync(target.fileno())
        interim.replace(destination)
    put(destination.with_suffix(".json"),meta)


def get_segment(session, key, product, start, size, etag=None):
    link = uri(product)
    destination = CACHE / (key + ".gz")
    details = destination.with_suffix(".json")
    if destination.exists() and details.exists():
        meta = read(details)
        data = gzip.decompress(destination.read_bytes())
    elif session is None:
        raise FileNotFoundError(destination.name)
    else:
        old = BASE / "part_167692429_61_header.raw"
        if key == "167692429_61_header" and old.exists():
            meta = read(old.with_suffix(".json"))
            data = old.read_bytes()
        else:
            meta,data = range_get(session,link,start,start+size-1,etag)
            time.sleep(.9)
        store_segment(destination,meta,data)
    assert meta["url"] == link and meta["range"].startswith(f"bytes {start}-{start+size-1}/")
    assert not etag or meta["etag"] == etag
    assert len(data) == size and digest(data) == meta["sha256"]
    record = dict(**meta, file=destination.relative_to(WORK).as_posix(), bytes=size,
                  rights="MAST/TESS 公开观测，保留来源、扇区、产品名和访问日。片段限本地复核。")
    return record,data


def array_header(data, identity="TICID"):
    fields = {}
    primary = {}
    for i in range(0,len(data),80):
        card = data[i:i+80]
        keyword = card[:8].strip().decode("ascii")
        if keyword == "END":
            if fields.get("EXTNAME") == "LIGHTCURVE":
                assert primary[identity] == fields[identity]
                return dict(primary, **fields), ((i+80+2879)//2880)*2880
            if fields.get("EXTNAME") == "PRIMARY":
                primary = fields
            fields = {}
        elif card[8:10] == b"= ":
            value = card[10:].decode("ascii").split("/")[0].strip().strip("'").strip()
            fields[keyword] = value
    raise ValueError("未取得完整的 LIGHTCURVE 扩展头，停止")


def columns(header):
    fields = {}
    ptr = 0
    for n in range(1, int(header["TFIELDS"])+1):
        name = header[f"TTYPE{n}"]
        code = header[f"TFORM{n}"]
        match = re.fullmatch("([0-9]*)([EDJKIB])", code)
        if not match or match[1] not in ("","1"):
            raise ValueError("非预期列格式 "+ code)
        fmt = dict(E="f",D="d",J="i",K="q",I="h",B="B")[match[2]]
        reader = struct.Struct(">"+fmt)
        fields[name] = ptr,reader
        ptr += reader.size
    assert ptr == int(header["NAXIS1"])
    return fields


def cut(product, center, session=None):
    tic, sector = int(product["target_name"]),product["sequence_number"]
    stem = f"{tic}_{sector}"
    meta, header_data = get_segment(session,stem+"_header",product,0,25920)
    h, origin = array_header(header_data)
    assert h["TIMESYS"] == "TDB" and int(h["BJDREFI"]) == 2457000 and float(h["BJDREFF"]) == 0
    assert int(h["TICID"]) == tic and int(h["SECTOR"]) == sector
    assert abs(float(h["TIMEDEL"])*86400 - TIME_STEP) < .0001
    width, nr = int(h["NAXIS1"]), int(h["NAXIS2"])
    assert width <= 132 and origin + nr * width <= int(meta["range"].split("/")[1])
    formatters = columns(h)
    expected = round((center-2457000-float(h["TSTART"]))/float(h["TIMEDEL"]))
    if expected < -1 or expected > nr:
        raise ValueError("测时不在该 MAST 产品采集时段")
    lo, hi = max(0, expected-120), min(nr,expected+121)
    assert hi-lo<=ROW_LIMIT
    offset = origin+lo*width
    assert meta["etag"]
    region, data = get_segment(session,stem+f"_{lo+1}_{hi}",product,offset,width*(hi-lo),meta["etag"])
    result = []
    for i in range(hi-lo):
        row = {}
        for col in ("TIME","CADENCENO","QUALITY","SAP_FLUX","PDCSAP_FLUX"):
            pos, reader = formatters[col]
            row[col] = reader.unpack_from(data,i*width+pos)[0]
        if isfinite(row["TIME"]):
            result.append(dict(**row, index=lo+i+1))
    if not result or min(abs(row["TIME"]+2457000-center) for row in result)>4/1440:
        raise ValueError("推算的行区间未覆盖中心附近的实测点")
    return dict(header=meta,slice=region,first_record=lo+1,last_record=hi,
                step_s=TIME_STEP,timesys=h["TIMESYS"],bjdref=h["BJDREFI"]),result


def morphology(rows, center, target):
    clean = [(1440*(r["TIME"]+2457000-center),r[target]) for r in rows
             if r["QUALITY"] == 0 and isfinite(r[target]) and r[target]>0]
    clean.sort()
    lower = [f for t,f in clean if -215 <= t <= -112]
    upper = [f for t,f in clean if 112 <= t <= 215]
    middle = [f for t,f in clean if abs(t)<=10]
    stats = dict(column=target, valid=len(clean), pre=len(lower), post=len(upper), center_count=len(middle))
    if min(len(lower),len(upper))<10 or len(middle)<5:
        return dict(**stats, status="partial")
    near = median(middle)
    base = min(median(lower), median(upper))
    side_info = [(side,median(side)) for side in (lower, upper)]
    noise = 1.4826*median([abs(f-average) for side,average in side_info for f in side])

    points = []
    for j in range(-108,109,2):
        local = [f for t,f in clean if abs(t-j)<=6]
        if len(local)>=4:
            points.append((median(local),j))
    if not points or not base:
        return dict(**stats,status="insufficient")
    floor,where = min(points,key=lambda pair:(pair[0],abs(pair[1])))
    stats.update(depth_fraction=round((base-near)/base,6), local_min_offset_min=where,
                 floor_depth_fraction=round((base-floor)/base,6), wing_sigma_fraction=round(noise/base,7))
    if base-near < max(4*noise, .002*base):
        return dict(**stats,status="weak")
    if near-floor > max(3*noise, .2*(base-floor)):
        return dict(**stats,status="offset")
    return dict(**stats,status="dip")


def scene(product,center,session=None):
    meta,rows = cut(product,center,session)
    readings = [morphology(rows,center,col) for col in ("SAP_FLUX","PDCSAP_FLUX")]
    flags = Counter(str(r["QUALITY"]) for r in rows)
    return dict(source=meta, sampling=readings, quality_flags=dict(flags))


def check_list():
    from .binary import initial,later,judge,positions,neighbors,timetable
    priors = initial()
    anchors,primary,aux = later()
    duplicates = neighbors(priors)
    dates = timetable()
    places = positions()
    other = {int(k[4:]) for k in places if k.startswith("TIC/")}
    for tic,prior in sorted(priors.items()):
        if tic in duplicates:
            continue
        result,reason = judge(tic,prior,anchors[tic],primary[tic],aux[tic],places,other,dates)
        field = "disputed" if "拟合分歧" in reason else "measurement"
        if field not in result:
            continue
        row = result[field]
        from .binary import recorded_instant
        sector = recorded_instant(dates, row["bjd"])["sector"]
        products = identify(tic,sector,row["bjd"])
        if len(products)!=1:
            continue
        group = "conflict" if field=="disputed" else "single" if not result["precise_checks"] else "paired"
        yield group,tic,products[0],float(row["bjd"])


def collect(group,begin,count):
    import requests
    assert 0 < count <= 4 and begin >= 0
    if group == "single":
        batch = [(tic,product,mid) for label,tic,product,mid in check_list() if group == label]
    else:
        from .binary import populations, sample_targets
        chosen, omitted, _, _ = populations()
        batch = [(item["tic"], item["mast"], float(row["bjd"]))
                 for label, item, row in sample_targets(chosen, omitted) if label == group]
    print("任务",group,len(batch),flush=True)
    with requests.Session() as session:
        for tic,product,mid in batch[begin:begin+count]:
            try:
                result = scene(product,mid,session)
                print(tic,[(x["status"],x.get("local_min_offset_min"))for x in result["sampling"]],flush=True)
            except (OSError, ValueError, KeyError, AssertionError) as exc:
                print(tic,type(exc).__name__,str(exc)[:144],flush=True)
                if str(exc).startswith("429"):
                    break


if __name__=="__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("group",choices=["conflict","single","paired"])
    parser.add_argument("begin",type=int)
    parser.add_argument("count",type=int)
    args=parser.parse_args()
    collect(args.group,args.begin,args.count)
