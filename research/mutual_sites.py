"""观测台址的独立复查。原始表和曲线里的位置都保留在私有依据中。"""
from functools import lru_cache
from zipfile import ZipFile
import math
import re
import io
from astrobench.files import ROOT, WORK, RAW, digest


def norm(label):
    return re.sub(r"[^A-Z0-9]","",label.upper())


def dms(t):
    a,b,c,s=t.split()
    return (int(a)+int(b)/60+float(c)/3600) * (-1 if s in ("S","W") else 1)


def make(lat,lon,source,locator,text):
    assert -90<=lat<=90 and -180<=lon<=180
    return dict(lat=round(lat,3),lon=round(lon,3),source=source,locator=locator,position_sha256=digest(text))


@lru_cache
def load_tables():
    import fitz
    main={}
    for i,s in enumerate((ROOT/"research/mutual_sites91.psv").read_text(encoding="utf-8").splitlines(),1):
        if s.startswith("#") or not s: continue
        code,place,lon,lat=s.split("|")
        main[norm(code)]=make(dms(lat),15*dms(lon),"PHEMU91-T1",f"p.402 Tab.1 {place}, PSV L{i}",s)
    tab={}
    path=WORK/"mutual/tables-catal-phemu03.pdf"
    with fitz.open(path) as doc:
        rows=[" ".join(t.split()) for t in doc[1].get_text(sort=True).splitlines() if t.strip()]
        for i,s in enumerate(rows,1):
            m=re.match(r"^([^(]+) \(.+\) [TtLl] \d+ (\d+ \d+ \d+ [EW]) (\d+ \d+ \d+ [NS])",s)
            if m:
                label=norm(m[1])
                tab[label]=make(dms(m[3]),dms(m[2]),path.name,f"p.2 Tab.2 {m[1]}, L{i}",s)
    if "BORDEAUX" not in tab or "KAVALURVBO" not in tab or len(tab)<40:
        raise ValueError("PHEMU03 地点表抽取不完整")
    # 指定近似观测区而非推定私人精确站址。保留地名库版本和地名号。
    code={"2510911":"SEVIL","3104324":"ZARAGOZA","3113576":"PIERA",
          "5121163":"HOLTS","3021670":"DAX","2523650":"RAGUSA","2517117":"GRANA"}
    towns={}
    with ZipFile(RAW/"cities5000.zip") as z, z.open("cities5000.txt") as f:
        for line in io.TextIOWrapper(f,encoding="utf8"):
            gid=line.partition("\t")[0]
            if gid in code:
                r=line.strip("\r\n").split("\t")
                towns[code[gid]]=make(float(r[4]),float(r[5]),"GeoNames",f"cities5000.zip ID {gid} {r[1]}",line.rstrip())
    assert len(towns)==len(code)
    return main,tab,towns


def resolve(year,site,header):
    label=norm(site)
    original=dict(lat=header["lat"],lon=header["lon"],source="curve_header",locator=header["curve"]+" L3")
    main,tab,towns=load_tables()
    if label in towns:
        selected=towns[label]
    elif year=="03":
        alt={"KAVALUR":"KAVALURVBO","KALAVUR":"KAVALURVBO","ELGIN":"ELGINOREGON",
             "CHATEAUGIRONR":"CHATEAUGIRON","CHATEAUGIRONV":"CHATEAUGIRON",
             "TORRECILLA":"TORRECILLADEVALMADRID","MUNDOSLHEIM":"MUNDOLSHEIM","YUNNAN":"YUNNANOBS"}
        selected=tab.get(alt.get(label,label))
        if not selected or label=="MONEGRILLO":
            return None
    elif year=="91" and label in main:
        selected=main[label]
    elif label in ("BRASO","BORDO","CALA","CERGA","PIC","TERAM"):
        prior={"CALA":"PIC","CERGA":"GRASS"}.get(label,label)
        selected={**main[prior],"nearby_station":True}
    elif label in ("SANQ","HOSTA","MONEG","NEWYORK","AFOEV","GEOS"):
        return None
    elif year=="97" and label in ("CHATEAUG","BORDEAUX","KAVALUR","VAINUBA","BUCHARES"):
        alt={"CHATEAUG":"CHATEAUGIRON","KAVALUR":"KAVALURVBO","VAINUBA":"KAVALURVBO",
             "BUCHARES":"BUCHAREST"}
        selected={**tab[alt.get(label,label)],"nearby_station":True}
    else:
        selected=original
    dd=math.hypot((selected["lon"]-original["lon"])*math.cos(math.radians(selected["lat"])),
                  selected["lat"]-original["lat"])
    return dict(**selected,header_offset_deg=round(dd,3))
