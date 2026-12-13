"""PHEMU21 目录逐项核对。每批至多取 8 个小文本，不取大文件或图像。"""
from collections import defaultdict,Counter
from datetime import date
import argparse
import re
from urllib.parse import urljoin
from astrobench.files import WORK,digest,ROOT,put,read
from research.short_attributes import collect

BASE=WORK/"mutual"
POOL=BASE/"campaign21"


def stations():
    from bs4 import BeautifulSoup
    filename="phemu21-explan2_e.htm"
    p=BASE/filename
    pre=BeautifulSoup(p.read_bytes(),"lxml").select_one("pre")
    lookup={}
    for n,row in enumerate(pre.get_text().splitlines(),1):
        fields=row.strip().split()
        if len(fields)<4 or len(fields[0])!=3:continue
        try:
            lon,lat=map(float,fields[1:3])
        except ValueError:continue
        if not(-180<=lon<=360 and -90<=lat<=90):continue
        name=fields[0]
        if name in lookup:raise ValueError(name+" 站码重复")
        lookup[name]=dict(file="mutual/"+filename,tag="pre",line=n,sha256=digest(row),key=name,
                          lat=round(lat,4),lon=round((lon+180)%360-180,4))
    # 正式论文 Table 2 补正网络站表的小数点和漏列地点。
    official = {"AUR": (1.690555,43.540833),"PAU":(248.047780,33.811944),
                "UNV":(23.783333,37.968555),"VBO":(78.826300,12.494750)}
    for code,(lon,lat) in official.items():
        lookup[code]=dict(key=code,lat=round(lat,4),lon=round((lon+180)%360-180,4),
                          doi="10.1093/mnras/stac2538",table="Table 2",
                          url="https://academic.oup.com/view-large/374550301",read_on="2026-12-13",
                          rights="仅列经纬度事实，原论文权利归原权利人")
    return lookup


def sizes():
    from bs4 import BeautifulSoup
    html=BeautifulSoup((BASE/"points21.html").read_bytes(),"lxml")
    sizes={}
    for tr in html.find_all("tr"):
        cols=tr.find_all("td")
        if len(cols)<4:continue
        name=cols[1].get_text().strip()
        if not name.endswith("_O-C.dat"):continue
        unit=cols[3].get_text().strip()
        sizes[name]=float(unit[:-1]) if unit.endswith('K') else int(unit)/1024 if unit.isdecimal() else 1000
    return sizes


def solutions():
    from bs4 import BeautifulSoup
    filename="phemu21-astrom.htm"
    html=BeautifulSoup((BASE/filename).read_bytes(),"lxml")
    lookup=defaultdict(list)
    for n,row in enumerate(html.select("pre")[0].get_text().splitlines(),1):
        f=row.split()
        if len(f)<18 or not re.fullmatch(r"E2021[0-9]{8}_[1-4][eo][1-4]_[0-9]_[A-Za-z0-9_]+",f[-1]):
            continue
        label=f[-1]+"_O-C.dat"
        lookup[label].append(dict(day=date(*map(int,f[2:5])).isoformat(),event=f[1].upper(),site=f[0],
                                  file="mutual/"+filename,tag="pre[0]",line=n,sha256=digest(row),
                                  qc=f[-3],floor=float(f[-2]),utc_fit_s=3600*int(f[5])+60*int(f[6])+float(f[7])))
    return lookup


def catalogue():
    data=solutions()
    sites=stations()
    sizes_kb=sizes()
    groups=defaultdict(list)
    status={}
    for name,size in sizes_kb.items():
        if len(data[name])!=1:
            status[name]="无唯一双坐标解"
            continue
        entry=data[name][0]
        if entry["qc"]!="0":
            status[name]="作者质量标记异常"
        elif entry["site"] not in sites:
            status[name]="无唯一观测站"
        elif size>92:
            status[name]="大于本轮轻量原件上限，待后续取回"
        else:
            group=entry["day"]+"/"+entry["event"]
            groups[group].append((size,name))
            status[name]=group
    return {g:[n for size,n in sorted(rows)] for g,rows in sorted(groups.items())},status


def followup():
    """只补缺少合格站次的事件。一轮每个事件至多补一条。"""
    results=read(WORK/"sat_curve_lint.json")
    covered={row["day"]+"/"+row["event"] for row in results.values()
             if row["campaign"] in ("campaign21","j21") and not row.get("reason")}
    groups,decisions=catalogue()
    pending=[]
    for group,choices in groups.items():
        if group in covered:continue
        available=[name for name in choices if not (POOL/name).exists()]
        if available:pending.append(available[0])
    put(WORK/"curve21_followup.json",dict(to_check=pending,covered=sorted(covered),decisions=decisions))
    print("可核对新增候选",len(pending),flush=True)


def retrieve(step):
    groups,status=catalogue()
    base=(BASE/"points21.html.url").read_text(encoding="utf8").strip()
    # 同一场次先查最小的完整曲线，依据初审失败组有针对性地取回替代记录。
    ordered=[rows[0]for rows in groups.values()]
    if step.startswith("next_"):
        candidate=read(WORK/"curve21_followup.json")
        ordered=candidate["to_check"]
        step=step.split("_")[1]
    start=int(step)*8
    batch=ordered[start:start+8]
    print("原目录",len(status),"组",len(groups),"本次",len(batch),flush=True)
    collect({"mutual/campaign21/"+name:urljoin(base,name) for name in batch})


if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("step")
    arg=p.parse_args().step
    if arg=="followup":followup()
    else:retrieve(arg)
