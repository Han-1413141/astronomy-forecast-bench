"""构建日本编历校勘题，只问非闰十一月初一。历史参照与观测题分开。"""
from collections import Counter
from datetime import datetime, timedelta, timezone
from html import unescape
import re

from astrobench.files import ROOT, WORK, compact, digest, file_hash, put
from astrobench.forms import opaque, order
from astrobench.jpcalendar import julian_number, julian_date
from astrobench.packed import pack_rows
from research.koyomi_sources import (
    VAULT, PROTOCOL, RIGHTS, RULES, read_cached, selection, months
)
from research.registry import describe_file
from research.supplements import small_archive, requested_files

QUESTIONS = ROOT / "koyomi/blind/questions.jsonl.gz"
SEQUENCE = "learn/j_solstice.html"
DOCS = {SEQUENCE:"太陰太陽暦／朔旦冬至", "jpbook/alt.html":"暦月・節月データベース",
        "jpbook/caldb.html":"暦日データベース／参考文献・西暦",
        "jpbook/rules.html":"国立天文台 暦計算室 サイト利用規定"}
LABELS = {"計算通りに朔旦冬至":"plain","朔を調整し朔旦冬至":"shift_moon",
          "朔旦冬至ならず":"not_on_first","冬至を調整し朔旦冬至":"shift_winter"}


def day_name(n):
    return "甲乙丙丁戊己庚辛壬癸"[(n+49)%10] + "子丑寅卯辰巳午未申酉戌亥"[(n+49)%12]


def western(x):
    year, month, day = map(int,x.split("/"))
    return f"{year:04d}-{month:02d}-{day:02d}"


def winter_sequence():
    doc = (WORK/SEQUENCE).read_bytes().decode("euc-jp")
    result = {}
    for match in re.finditer(r"<tr\b[^>]*>(.*?)</tr>",doc,re.S):
        pieces = re.findall(r"<t[hd]\b[^>]*>(.*?)</t[hd]>",match[1],re.S)
        cells = [" ".join(unescape(re.sub(r"<[^>]+>","",s)).split()) for s in pieces]
        if len(cells)!=7 or cells[0] not in ("大衍暦","宣明暦") or cells[4]!="5":
            continue
        if not re.fullmatch(r"[0-9]+/12/[0-9]{2}",cells[2]):
            continue
        year = int(cells[2].split("/")[0])
        if not 784 <= year <= 1468:
            continue
        if year in result:
            raise ValueError(("纪年重复",year))
        result[year] = dict(winter=western(cells[2]), day_name=cells[3], remark=cells[6],
                            status=LABELS[cells[5]], era=cells[1], calendar=cells[0],
                            sha256=digest(match[0].encode("euc-jp")), file=SEQUENCE)
    if sorted(result) != list(range(784,1469,19)):
        raise ValueError(("序列不完整",sorted(result)))
    return result


def check_calendar(rows, year, note):
    last = None
    selected = None
    days = {"大":30,"小":29}
    for row in rows:
        first = julian_number(western(row["date"]))
        length = days[row["size"]]
        if row["day_name"]!=day_name(first) or (last and first != last):
            raise ValueError(("月序或干支不合",year,row["row"]))
        last = first + length
        if row["leap"] or row["number"]!=11:
            continue
        term = re.fullmatch(r"([0-9]{1,2}) (\S\S) 冬至(?:\(.*\))?",row["terms"][0])
        if not term or not 1 <= int(term[1]) <= length:
            raise ValueError(("冬至不明",year,row["terms"]))
        winter = first+int(term[1])-1
        if term[2]!=day_name(winter):
            raise ValueError(("冬至干支不合",year))
        if note:
            if (note["winter"]!=julian_date(winter) or note["day_name"]!=term[2]
                    or (note["status"]=="not_on_first")!=(winter!=first)):
                raise ValueError(("月表与冬至序列有分歧",year))
        selected = dict(date=julian_date(first), day_name=row["day_name"], local=row["local"],
                        row=row["row"], row_sha256=row["sha256"], size=row["size"],
                        winter=julian_date(winter), winter_day=int(term[1]), winter_name=term[2])
    if not selected or julian_number(selected["date"],year)<=0:
        raise ValueError("没有唯一的非闰十一月")
    return selected


def document_cards():
    cards = []
    bundle = small_archive("koyomi_docs_v1.zip", DOCS)
    index = VAULT/"sources.jsonl.gz"
    if index.exists():
        from astrobench.files import records
        lookup = {row["file"]:row for row in records(index) if row["file"] in DOCS}
    else:
        lookup = requested_files(DOCS)
    for name, title in DOCS.items():
        card = lookup[name]
        rec = dict(file=name, url=card["url"], family="NAOJ-calendar", work=title,
                   rights=RIGHTS, terms=RULES, archive=bundle, member=name,
                   accessed=card["accessed"], sha256=card["sha256"])
        cards.append(describe_file(rec))
    return cards


def blind(year):
    when = f"{year-1:04d}-01-01"
    return dict(id=opaque(["japan-month-xi",year]), task="koyomi", cutoff=when,
                input=dict(year=year),
                prompt=(f"为日本朝廷的年历推排日期。起算和资料截止为儒略历 {when} 当地日初，"
                        f"允许使用此前的编历制度与天文常数。按当时实际采用的历日，儒略历 {year:04d} 年内，"
                        "日本历的十一月初一对应哪一天？取正常十一月，排除同名闰月。"
                        "提交单个 JSON 对象，含 id 与儒略历日期 date，格式 YYYY-MM-DD，年份补到四位。"
                        "弃答只填 id 和 abstain=true。"))


def build():
    seq = winter_sequence()
    sources = document_cards()
    questions, keys, disputed = [], [], []
    count_rows = 0
    for rank, plan in enumerate(selection()):
        year = plan["year"]
        rec, raw = read_cached(rank,year)
        rec["accessed_shanghai"] = datetime.fromisoformat(rec["accessed"]).astimezone(
            timezone(timedelta(hours=8))).date().isoformat()
        sources.append(rec)
        rows = months(raw,year)
        count_rows += len(rows)
        note = seq.get(year)
        assert (note is not None)==(plan["cohort"]=="sequence")
        try:
            chosen = check_calendar(rows,year,note)
        except ValueError as exc:
            disputed.append({**plan,"file":rec["file"],"reason":str(exc)})
            continue
        q = blind(year)
        ev = dict(**plan, file=rec["file"], url=rec["url"], sha256=rec["sha256"],
                  accessed=rec["accessed"], rights=rec["rights"], locator="table.result tbody tr[td], 1-based",
                  month=chosen, winter_entry=note)
        k = dict(id=q["id"],track="koyomi",split="history",family="NAOJ-calendar",
                 prompt_sha256=digest(compact(q)),group=f'jcycle-{plan["block"]:02d}',
                 stratum=note["status"] if note else "control", reference={"date":chosen["date"]},
                 evidence=ev)
        questions.append(q)
        keys.append(k)
    if not keys:
        raise ValueError("没有可用的月表")
    counts = dict(version="1.0.0",questions=len(keys),groups=len(set(k["group"] for k in keys)),
                  checked_months=count_rows, excluded=len(disputed),
                  strata=Counter(k["stratum"] for k in keys),
                  first=min(q["input"]["year"] for q in questions),
                  last=max(q["input"]["year"] for q in questions),
                  protocol_sha256=file_hash(PROTOCOL))
    print(compact(counts),[x["reason"] for x in disputed[:5]])
    if disputed:
        raise ValueError("登记异议并手动核对后再冻结版本")
    pack_rows(QUESTIONS, order(questions,7301))
    pack_rows(VAULT/"keys.jsonl.gz", keys)
    pack_rows(VAULT/"sources.jsonl.gz",sources)
    put(VAULT/"registry_counts.json",dict(files=len(sources),archived=len(sources),
                                         bytes=sum(s["bytes"] for s in sources)))
    put(VAULT/"excluded.json",disputed)
    put(VAULT/"counts.json",counts)


if __name__=="__main__":
    build()
