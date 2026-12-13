"""用独立固定日期验证轨道外推数量级。检验数据不作为题面、训练或评分依据。"""
from urllib.parse import urlencode
from math import dist
import argparse
import csv
import time
from statistics import median
from astrobench.files import WORK, ROOT, read, put, file_hash
from astrobench.shadow import Orbit, correction_at, shifted, AU_KM
from research.epoch import STARS
from research.asteroid import element_table
from research.acquire import fetch

DIRECTORY = WORK / "orbits_check"
JDS = (2451000.5, 2458849.5)


def url(number):
    params=dict(COMMAND=str(number)+";", EPHEM_TYPE="VECTORS", CENTER="500@10",
                VEC_TABLE="2", VEC_CORR="NONE", REF_PLANE="FRAME", OUT_UNITS="AU-D",
                REF_SYSTEM="ICRF", CSV_FORMAT="YES", OBJ_DATA="NO")
    data={k:"'"+v+"'" for k,v in params.items()}
    data["TLIST"]=",".join("'"+str(jd)+"'" for jd in JDS)
    return "https://ssd.jpl.nasa.gov/api/horizons.api?format=json&"+urlencode(data)


def load_jpl(number):
    path=DIRECTORY/f"{number}.json"
    info=read(path)
    values=info["result"]
    if ("$$SOE" not in values or "ICRF" not in values or "Sun (10)" not in values
            or "Target body name: "+str(number)+" " not in values):
        raise ValueError((number,values[:320]))
    rows=list(csv.reader(values.split("$$SOE")[1].split("$$EOE")[0].strip().splitlines()))
    assert tuple(float(r[0]) for r in rows)==JDS
    return path,[tuple(map(float,r[2:5])) for r in rows]


def download():
    import requests
    with requests.Session() as session:
        for number in STARS:
            record=fetch(url(number),DIRECTORY/f"{number}.json",session,max_bytes=30000)
            if record.get("error"):
                print(number,record.get("status"),str(record.get("error"))[:75])
                if record.get("status")==429:
                    break
                continue
            load_jpl(number)
            if not record.get("cached"):
                print("JPL",number,record["bytes"],flush=True)
                time.sleep(1.2)


def verify():
    models=element_table()
    comparison=[]
    tt=JDS[1]-2451545.0
    for number in STARS:
        source,(old,new)=load_jpl(number)
        orbit=Orbit(models[number]["elements"])
        start=orbit.reference(orbit.epoch)
        two_body=orbit.reference(tt)
        eight=shifted(two_body,correction_at(orbit,tt,8)[0],1.0)
        four=shifted(two_body,correction_at(orbit,tt,4)[0],1.0)
        comparison.append(dict(planet=number, sha256=file_hash(source), url=url(number),
            first_jd_tdb=JDS[0],last_jd_tdb=JDS[1],input_row_sha256=models[number]["orbit"]["sha256"],
            initial_km=dist(start,old)*AU_KM, two_body_km=dist(two_body,new)*AU_KM,
            eight_planets_step8_km=dist(eight,new)*AU_KM, eight_planets_km=dist(four,new)*AU_KM, step_8_vs_4_km=dist(eight,four)*AU_KM))
    put(ROOT/"evidence"/"orbit_control.json",comparison)
    for name in ("initial_km","two_body_km","eight_planets_km","step_8_vs_4_km"):
        numbers=[e[name] for e in comparison]
        print(name,"median/max",round(median(numbers),2),round(max(numbers),2))


if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--download",action="store_true")
    opts=p.parse_args()
    if opts.download:
        download()
    if all((DIRECTORY/f"{n}.json").is_file() for n in STARS):
        verify()
