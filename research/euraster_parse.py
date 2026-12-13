"""Frappa, E. - Euraster - 2023。按网页的一次掩星分段，保留原始块摘要。"""
import html
import re
from collections import Counter
from datetime import date, datetime
from astrobench.files import WORK, ROOT, digest, jsonl, records

ANCHOR = re.compile(r"""<a\s+name=["']?([0-9]{4}-[^"'\s>]+)["']?\s*>\s*</a>""",re.I)
EVENT = re.compile(r"^(\d{4}/\d\d/\d\d)\s*\|\s*([0-9]+)\s*\|([^|]+)\|([^\n]+)")
BEGIN = re.compile(r"^\s*([PO][+?−-]\d*)\s*\|", re.M)
MONTHS = {k:i+1 for i,k in enumerate("jan feb mar apr may jun jul aug sep oct nov dec".split())}


def forecast_date(label):
    found=re.search(r"(\d{4})[-/](\d{1,2}|[A-Za-z]{3})[-/](\d{1,2})(?!\d)",label)
    if found:
        year,month,day=found.groups()
        try:
            return date(int(year),int(month) if month.isdigit() else MONTHS[month.lower()],int(day)).isoformat()
        except (KeyError,ValueError):
            return None
    return None


def position(value):
    direction, degrees, minutes, seconds = value.strip().split()
    degrees, minutes, seconds=map(float,(degrees,minutes,seconds))
    if direction not in "EWNS" or not 0<=degrees<=180 or not 0<=minutes<60 or not 0<=seconds<60:
        raise ValueError(value)
    sign=-1 if direction in "SW" else 1
    return round(sign*(degrees+minutes/60+seconds/3600),6)


def segments(path):
    source = path.read_bytes().decode("latin-1")
    anchors=list(ANCHOR.finditer(source))
    for i,m in enumerate(anchors):
        block=source[m.start():anchors[i+1].start() if i+1<len(anchors) else len(source)]
        plain=html.unescape(re.sub(r"<[^>]+>","",block)).strip().replace("\r","")
        first=EVENT.match(plain)
        if not first:
            yield dict(file=path.name,anchor=m.group(1),sha256=digest(block.encode("latin-1")),issue="非标准标题")
            continue
        day,ident,asteroid,star=first.groups()
        # 将斜体说明与具体观测行对应。事件标题处的注释另外处理。
        annotated=re.sub(r"<i(?=[ >])","[[remark]]<i",block,flags=re.I)
        marked=html.unescape(re.sub(r"<[^>]+>","",annotated)).strip().replace("\r","")
        remarks=[]
        for mrow in BEGIN.finditer(marked):
            stop=marked.find("|;",mrow.end())
            if stop>=0 and len(marked[mrow.start():stop].split("|"))>=11:
                remarks.append(marked[mrow.start():stop].count("[[remark]]"))
        lines=[]
        for start in BEGIN.finditer(plain):
            end=plain.find("|;",start.end())
            if end<0:
                continue
            fields=[" ".join(v.split()) for v in plain[start.start():end].split("|")]
            if len(fields)<11:
                continue
            row=dict(code=fields[0],start=fields[2],end=fields[3],height=fields[9],datum=fields[10],
                     order=len(lines)+1,remark=bool(remarks[len(lines)]),sha256=digest(plain[start.start():end+2].strip()))
            try:
                row.update(lon=position(fields[7]),lat=position(fields[8]))
            except ValueError:
                row.update(lon=None,lat=None)
            if fields[0]=="P+":
                row.update(prediction=fields[1],dated=forecast_date(fields[1]))
            else:
                # 仅保存散列后的记录人标识。原报姓名和精细站址不进入题面。
                row.update(observer=digest(" ".join(fields[1].casefold().split())),method=fields[5],
                           scope=fields[4],country=fields[6])
                if len(fields)>16:
                    row.update(duration=fields[11],d=fields[12],d_error=fields[13],r=fields[14],
                               r_error=fields[15],timing=fields[16])
            lines.append(row)
        yield dict(file=path.name,anchor=m.group(1),day=day.replace("/","-"),number=ident,
                   asteroid=asteroid.strip(),star=star.strip(),sha256=digest(block.encode("latin-1")),
                   lines=lines,has_comment=bool(re.search(r"<i[ >]",block,re.I)),
                   unplaced_note=marked.count("[[remark]]")!=sum(remarks))


def main():
    def all_events():
        for path in sorted(WORK.glob("eura[0-9][0-9].html")):
            counts=Counter()
            forecasts=Counter()
            for event in segments(path):
                counts["all"]+=1
                if "issue" in event:
                    counts["bad"]+=1
                    yield event
                    continue
                pred=[x for x in event["lines"] if x["code"]=="P+"]
                obs=[x for x in event["lines"] if x["code"] in ("O+","O-")]
                if obs and all(x["code"]=="O-" for x in obs): counts["miss"]+=1
                if len(pred)==1:
                    counts["P"]+=1
                    forecasts[re.split(r"[#:\s]",pred[0]["prediction"])[0]]+=1
                    if pred[0]["dated"] and pred[0]["dated"]<event["day"]:
                        counts["dated"]+=1
                        if obs and all(x["code"]=="O-" for x in obs): counts["neg"]+=1
                        if len(set(x["code"] for x in obs))==2: counts["mix"]+=1
                        if any(x["code"]=="O+" and x.get("timing") in ("RAD++","GPS++","NTP++","LAC") for x in obs):
                            counts["timed"]+=1
                yield event
            print(path.stem,dict(counts),forecasts.most_common(3),flush=True)
    jsonl(WORK/"euraster.parsed.jsonl",all_events())


if __name__=="__main__":
    main()
