"""只检查实测目录和原曲线的站名、日期与覆盖。目录中的拟合时刻没有判分权。"""
from collections import defaultdict
from datetime import date
from functools import lru_cache
import re
from astrobench.files import WORK,digest,read
from research.other_curves import Reject

BASE=WORK/"mutual"
S95={"Almaty":"KAZ","Assy":"KAZ","Bordeaux":"BOR","Bucarest":"BUC",
     "Catania":"CAT","Charlottesville":"CHA","Chelmsford":"CHE","Crimean Lab.":"CRI",
     "ESO La Silla":"ESO","Itajuba":"ITA","Lumezzane":"FOG","Meudon":"MEU","OHP":"OHP",
     "Pic-du-Midi":"PIC","Stuttgart":"CZE"}
U07={"NTT":"ESO","TUG":"TUB","COV":"ELL","TNG":"CAN"}


@lru_cache(maxsize=3)
def results(family):
    from bs4 import BeautifulSoup
    f=BASE/{"u07":"ura07ast.txt","sat95":"sat95ast.html","sat09":"sat09ast.html"}[family]
    data=f.read_text("latin-1")
    if f.suffix==".html":
        data=BeautifulSoup(data,"lxml").get_text()
    index=defaultdict(list)
    for n,line in enumerate(data.splitlines(),1):
        if not re.match(r"^\s*(?:199[56]|200[789])\s+\d",line):continue
        s=line.split()
        if len(s)<8:continue
        day=date(*map(int,s[:3])).isoformat()
        event=s[3].upper()
        t=3600*int(s[5])+60*int(s[6])+float(s[7])
        entry=dict(file=f.relative_to(WORK).as_posix(),line=n,sha256=digest(line),site=s[4],reported_s=t)
        index[day,event,s[4]].append(entry)
    return index


def attribution(fact):
    audit=fact["proof"]
    family=audit["campaign"]
    if family not in ("sat95","sat09","u07"):
        if family=="campaign21":
            t=audit["published_fit"]["utc_fit_s"]
            if not audit["first_s"]<=t<=audit["last_s"]:
                raise Reject("国际木卫的实测范围未覆盖该次登记时刻")
        return
    code=audit["site"]
    if family=="sat95":
        if code=="Calern":
            match=re.search(r"150([brv])",audit["file"],re.I)
            code="GR"+match[1].upper() if match else "?"
        else:code=S95[code]
    elif family=="u07":
        code=U07.get(code,code)
    elif family=="sat09":
        code=fact["site"].get("raw_label",code)
    entries=results(family).get((fact["day"],fact["event"],code),[])
    audit["catalog_checks"]=entries
    # 无位置解不等于无光变。检查命中的正式解，未命中时保留独立的光度依据。
    if len(entries)>1:
        raise Reject("同一天同站同卫星对有多个登记解")
    if entries:
        t=entries[0]["reported_s"]
        if not audit["first_s"]<=t<=audit["last_s"]:
            raise Reject("原始采样范围未覆盖同站的登记时刻")


def ambiguity(fact):
    from astrobench import jovian
    from astrobench.satellite_almanac import choices
    e=fact["event"]
    inp=dict(day=fact["day"],planet=fact["planet"],front=int(e[0]),back=int(e[2]),
             event="eclipse" if e[1]=="E" else "occultation",lat=fact["lat"],lon=fact["lon"])
    if inp["planet"]=="Jupiter":
        radii={1:1821.49,2:1560.80,3:2631.20,4:2410.30}
        _,detail=jovian.predict(inp)
        options=[s for s in detail["candidates"] if s["jupiter_deg"]>0 and s["solar_deg"]<0
                 and s["axis_offset_km"]<radii[inp["front"]]+radii[inp["back"]]]
        audit=dict(method="daytime_and_contact_geometry",n=len(options))
    else:
        options=[{r["utc"] for r in choices(inp,other)} for other in (False,True)]
        audit=dict(method="same_prepublication_calendar",n=max(map(len,options)))
    fact["proof"]["multiplicity"]=audit
    if audit["n"]>1:
        raise Reject("公开条件下同日存在同种多次候选")
