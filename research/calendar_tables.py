"""从早于活动的公开预报表生成离线对照，保留不对应任何试题的预报。"""
from datetime import datetime, date, timedelta
from collections import Counter
import re

from astrobench.files import WORK, ROOT, digest, put
from astrobench.packed import pack_rows

TABLES=WORK/"mutual"/"pred"
CONTROL=ROOT/"satellites"/"controls"
# 时间为该档案或原版论文最晚已可用日。预报只用该时点前公布的表格。
FILES={
    "table5.dat":("Saturn","AT93","1994-12-31",(24,32)),
    "phetri-calTASS-Xflux.txt":("Saturn","TASS","2007-12-24",(58,66)),
    "phetri-calD93-Xflux.txt":("Saturn","D93","2007-12-24",(58,66)),
    "pred_pheura07_LA06_selected.txt":("Uranus","LA06","2006-03-31",(40,49)),
    "pred_pheura07_GUST86_selected.txt":("Uranus","GUST86","2006-03-31",(38,47)),
    "pred_pheura07_LA-GUST_possible.txt":("Uranus","possible","2006-03-31",None),
}


def read_offsets():
    rows=[]
    for n,line in enumerate((WORK/"USleaps.dat").read_text("ascii").splitlines(),1):
        m=re.search(r"=JD\s+([0-9.]+)\s+TAI-UTC=\s+([0-9.]+)\s+S",line)
        if not m:continue
        day=date(2000,1,1)+timedelta(days=float(m[1])-2451544.5)
        if day.year>=1972:
            rows.append((day,32.184+float(m[2]),n))
    return rows


TIME_TABLE=read_offsets()


def utc_offset(day):
    day=date.fromisoformat(day) if isinstance(day,str) else day
    return max(row for row in TIME_TABLE if row[0]<=day)[1:]


def hms(text):
    fields=text.replace(".","").split()
    if len(fields)!=3 or any(not f.isdigit() for f in fields):
        raise ValueError("极大食时刻列不完整")
    h,m,s=map(int,fields)
    if h>24 or m>59 or s>60:
        raise ValueError("时刻越界")
    return (h*60+m)*60+s


def parse_line(name,line):
    planet,theory,release,interval=FILES[name]
    fields=line.split()
    if theory=="AT93":
        when=date(1900+int(fields[0]),int(fields[1]),int(fields[2]))
        event=fields[3][:3].upper()
    else:
        when=date(*map(int,fields[:3]))
        event=fields[3]+fields[4][0].upper()+fields[5]
    if not re.fullmatch("[1-8][OE][1-8]",event):
        raise ValueError("事件列不完整")
    times=[(theory,interval)] if theory!="possible" else [("LA06",(26,36)),("GUST86",(40,50))]
    for system,limits in times:
        segment=line[slice(*limits)]
        t=hms(segment)
        offset,location=utc_offset(when)
        utc=datetime.combine(when,datetime.min.time())+timedelta(seconds=round(t-offset))
        yield dict(planet=planet,event=event,day=utc.date().isoformat(),utc=utc.isoformat()+"Z",
                   tt_seconds=t,theory=system,available=release,tt_minus_utc=offset,
                   shift_source_row=location,category="possible" if theory=="possible" else "selected")


def forecasts():
    failures=[]
    for name in FILES:
        for n,line in enumerate((TABLES/name).read_text("latin-1").splitlines(),1):
            if not re.match(r"^\s*(?:9[56]|20(?:0[6-9]|10|11))\s+\d{1,2}\s+\d{1,2}\s+",line):
                continue
            source=dict(file=name,row=n,sha256=digest(line))
            try:
                rows=list(parse_line(name,line))
                for row in rows:
                    yield dict(**row,source=source)
            except ValueError as error:
                failures.append(dict(**source,reason=str(error)))
    if failures:
        print("待复核的预报表行",len(failures),[(r["file"],r["row"])for r in failures[:4]])
    put(CONTROL/"unreadable.json",failures)


def main():
    rows=list(forecasts())
    print(Counter((r["theory"],r["category"])for r in rows))
    pack_rows(CONTROL/"predictions.jsonl.gz",rows)


if __name__=="__main__":
    main()
