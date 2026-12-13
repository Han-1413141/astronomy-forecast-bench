"""直接读归档表格、按儒略历年长累计天数复核月序与三个试次。"""
from collections import Counter, defaultdict
from math import floor
from zipfile import ZipFile

from bs4 import BeautifulSoup

from astrobench.archive import verify_attempt
from astrobench.files import ROOT, compact, digest, file_hash, put, records, read

FOLDER = ROOT/"koyomi"
PRIVATE = FOLDER/"private"
PUBLIC = FOLDER/"blind/questions.jsonl.gz"


def serial(value):
    y, m, d = map(int, value.replace("/","-").split("-"))
    n = y-1
    lengths = [31,28+int(y%4==0),31,30,31,30,31,31,30,31,30,31]
    assert 1 <= m <= 12 and 1 <= d <= lengths[m-1]
    return n*365 + n//4 + sum(lengths[:m-1]) + d + 1721423


def day_sign(day):
    i = (day - 2451551) % 60
    return "甲乙丙丁戊己庚辛壬癸"[i%10]+"子丑寅卯辰巳午未申酉戌亥"[i%12]


def table(src):
    with ZipFile(ROOT/src["archive"]) as bundle:
        data=bundle.read(src["member"])
        assert digest(data)==src["sha256"]
        doc=BeautifulSoup(data.decode("euc-jp"),"html.parser")
    for tr in doc.select("tr"):
        cells = tr.select("th,td")
        if cells:
            yield [t.get_text("",strip=True) for t in cells]
    doc.decompose()


def check_all(questions,keys):
    sources = {s["file"]:s for s in records(PRIVATE/"sources.jsonl.gz")}
    notes={}
    for a in table(sources["learn/j_solstice.html"]):
        if len(a)==7 and a[4]=="5" and a[2].count("/")==2:
            year=int(a[2].split("/")[0])
            if year in range(784,1469,19):
                assert year not in notes
                notes[year]=a
    assert len(notes)==37
    total = Counter()
    blocks = defaultdict(list)
    years = set()
    for uid,key in keys.items():
        q=questions[uid]
        assert digest(compact(q))==key["prompt_sha256"]
        assert set(q)=={"id","task","cutoff","input","prompt"} and set(q["input"])=={"year"}
        assert not any(w in q["prompt"] for w in ("十九","朔旦","冬至","NAOJ","出典","http","調整"))
        ev=key["evidence"]
        year = q["input"]["year"]
        assert q["cutoff"]==f"{year-1:04d}-01-01" and year==ev["year"] and year not in years
        years.add(year)
        blocks[key["group"]].append(year)
        src=sources[ev["file"]]
        assert ev["sha256"]==src["sha256"] and ev["url"]==src["url"] and ev["accessed"]==src["accessed"]
        rows=[r for r in table(src) if len(r)==9 and r[2]==str(year+660)]
        assert len(rows) in (12,13)
        first_days = []
        found=0
        for i,row in enumerate(rows):
            first=serial(row[0])
            assert row[5]==day_sign(first)
            length={"大":30,"小":29}[row[6]]
            if i+1<len(rows):
                assert serial(rows[i+1][0]) - first == length
                total["next_month_checked"]+=1
            if "冬至" in row[7]:
                assert "閏" not in row[1] and "11月01日" in row[1]
                nth,sign,_=row[7].split(maxsplit=2)
                assert first==serial(key["reference"]["date"])
                assert i+1==ev["month"]["row"] and row[1]==ev["month"]["local"]
                winter_day=first+int(nth)-1
                assert winter_day==serial(ev["month"]["winter"]) and sign==day_sign(winter_day)
                if year in notes:
                    assert serial(notes[year][2])==winter_day and notes[year][3]==sign
                    assert ev["winter_entry"]["era"]==notes[year][1] and key["stratum"]!="control"
                    total["sequence"]+=1
                else:
                    assert key["stratum"]=="control"
                found+=1
            if "閏11月" in row[1]:
                total["intercalary_xi"]+=1
            if "閏" not in row[1]:
                first_days.append(row[1].split("月01日")[0][-2:])
        assert first_days==[f"{m:02d}" for m in range(1,13)] and found==1
        total["months"]+=len(rows)
        total["annual_tables"]+=1
        total["leap_years"]+=len(rows)-12
    assert len(blocks)==37 and len(years)==74
    for pair in blocks.values():
        a,b=sorted(pair)
        assert a in notes and 1<=b-a<=18
    return dict(**total,groups=len(blocks))


def trials(questions,keys):
    output={}
    for method in ("science","coin","abstain"):
        run=FOLDER/"runs/v10"/method
        info=verify_attempt(run)
        assert info["attempt"]=="first" and info["suite"]=="koyomi" and info["status"]=="scored"
        assert info["grading"]["keys_sha256"]==file_hash(PRIVATE/"keys.jsonl.gz")
        assert file_hash(PUBLIC)==file_hash(run/"inputs.jsonl.gz")
        answers = {x["id"]:x for x in records(run/"answers.jsonl")}
        results = {x["id"]:x for x in records(run/"by_item.jsonl.gz")}
        assert answers.keys()==results.keys()==keys.keys()
        shifts = Counter()
        blocks = defaultdict(list)
        tested = set()
        sensitivity=Counter()
        for trace in records(run/"trace.jsonl.gz"):
            uid=trace["id"]
            assert uid not in tested and trace["request"]==questions[uid] and trace["output"]==answers[uid]
            tested.add(uid)
            res=results[uid]
            truth=serial(keys[uid]["reference"]["date"])
            answer=answers[uid]
            if method=="abstain":
                assert res["status"]=="abstained" and res["score"]==0 and answer=={"id":uid,"abstain":True}
            else:
                error=serial(answer["date"])-truth
                shifts[error]+=1
                assert error==res["signed_days"] and float(not error)==res["score"]
                if method=="science":
                    calc=trace["tool_calls"][0]["result"]
                    for lon in (120,135,135.75,140):
                        # 由保存的合朔及冬至儒略日独立还原候选的地方日。
                        winter=floor(calc["winter_ut_jd"]+.5+lon/360.)
                        new=sorted([floor(d+.5+lon/360.) for d in calc["conjunctions_ut_jd"]])
                        selected=new[0] if new[1]>winter else new[1]
                        sensitivity[str(lon)]+=int(selected==truth)
                        if lon==135.75:
                            assert selected==serial(answer["date"])
            blocks[keys[uid]["group"]].append(res["score"])
        assert tested==keys.keys()
        stats=read(run/"summary.json")["partitions"][0]["summary"]
        assert stats["strict_hits"]==shifts[0] and stats["answered"]==sum(shifts.values())
        output[method]=dict(traces=len(tested),day_errors=shifts,both_correct=sum(sum(x)==2 for x in blocks.values()),
                            exact_by_changed_longitude=sensitivity)
    return output


def run():
    prompts={q["id"]:q for q in records(PUBLIC)}
    keys={k["id"]:k for k in records(PRIVATE/"keys.jsonl.gz")}
    assert prompts.keys()==keys.keys() and len(keys)==74
    result=dict(calendar=check_all(prompts,keys),trials=trials(prompts,keys))
    put(PRIVATE/"review.json",result)
    print(compact(result))


if __name__=="__main__":
    run()
