"""只从古籍核读簿得到有食或未见，食典只校对全球事件与日期。"""
from collections import Counter
from datetime import date, timedelta
from math import floor
import re
import unicodedata

from astrobench.files import ROOT, HISTORY, read, put, compact, digest, records, file_hash
from astrobench.packed import pack_rows
from astrobench.forms import opaque
from research.chronicle import jdn

BOOK = ROOT / "research/annals.psv"
OUT = ROOT / "annals"
VERSION = "1.0.0"
READ_ON = "2026-12-13"
PAPER = dict(
    url="https://harg.kasi.re.kr/pro_plus/down/200511/200511_079-092.pdf",
    citation="김동빈，조선시대 일식 기록의 분석，2005，79–92，附录一 pp.90–91，附录二 p.92",
    accessed=READ_ON, rights="原文权利保留。仅引历日、JDE、定位和独立判读，不转发论文。",
    policy="附录一追溯实录，附录二只对照事件。表中现代食分不作观测证据。",
)
MOVE = [
    "https://english.seoul.go.kr/seoul-views/meaning-of-seoul/1-history/",
    "https://www.korea.net/NewsFocus/Culture/view?articleId=288476&koreanId=287999",
    "https://contents.history.go.kr/mobile/kc/view.do?levelId=kc_i306100",
]
# 用宫区代表点说明城市位置。不主张每一站就在此坐标。
SITES = {
    "开京": ((37,59,9.28), (126,32,32.795), "1278rev-001", "https://whc.unesco.org/en/list/1278/maps/"),
    "汉阳": ((37,34,44), (126,59,28), "816", "https://whc.unesco.org/en/list/816/maps"),
}


def cleaned(text):
    return "".join(c for c in text if not c.isspace() and unicodedata.category(c)[0] not in "PS")


def sexagenary(day):
    return "甲乙丙丁戊己庚辛壬癸"[(day + 9) % 10] + "子丑寅卯辰巳午未申酉戌亥"[(day + 1) % 12]


def dms(angle):
    d, m, s = angle
    return round(d + m / 60 + s / 3600, 5)


def historic_day(text):
    fields = date.fromisoformat(text)
    return jdn(fields.year, fields.month, fields.day, text >= "1582-10-15")


def parse(line, index):
    (no, jde, day, current_date, julian, cycle, result, precision, locus, phrase, note, source,
     passage_sha, size, catalog_id, time_day, stamp, table_digest, boundary) = line.split("|")
    jd = int(julian)
    assert result in ("0","1") and precision in ("direct", "capital")
    assert set(map(len, (passage_sha, table_digest))) == {64}
    assert len(cleaned(phrase)) <= int(size)
    assert historic_day(day) == jd and cycle == sexagenary(jd)
    assert current_date == (date(2000,1,1) + timedelta(days=jd-2451545)).isoformat()
    old_capital = current_date.startswith("1393-")
    city = "开京" if old_capital else "汉阳"
    lat, lon, monument, map_url = SITES[city]
    # 验证独立全球食典的食甚与校勘 JDE 指向同一次事件。3 分钟只用于识别。
    hh, mm, ss = map(int, stamp.split(":"))
    jde_nasa = historic_day(time_day) - .5 + (hh * 3600 + mm * 60 + ss) / 86400
    seconds = abs(jde_nasa - float(jde)) * 86400
    assert seconds < 180 and int(jde_nasa + .5 + dms(lon) / 360) == jd
    assert int(float(jde) + .5 + dms(lon) / 360) == jd
    century = (int(time_day[:4]) - 1) // 100 * 100
    link = f"https://eclipse.gsfc.nasa.gov/SEcat5/SE{century+1}-{century+100}.html"
    identity = opaque(["historic_solar_disk", jd])
    cutoff = (date.fromisoformat(current_date) - timedelta(days=30)).isoformat() + " 地方平太阳时 00:00"
    inp = dict(latitude=dms(lat), longitude=dms(lon), place=city, date=current_date,
               calendar="proleptic Gregorian", jdn=jd)
    prompt = (f"为{city}宫区安排一次候日观测，代表纬度 {dms(lat)}°、经度 {dms(lon)}°，北、东为正。"
              f"起算及资料截止为 {cutoff}。指定的当地平太阳日是 {current_date}，"
              f"采用延伸格里高利历，对应历日编号 JDN {jd}。没有当日天气实况。"
              "预报当日候日记录会否报见日面亏缺。任何程度的日食都算，明确未见填 false。"
              "只交含 id 和布尔值 seen 的 JSON 对象。弃答只填 id 和 abstain=true。")
    q = dict(id=identity, task="annals", cutoff=cutoff, input=inp, prompt=prompt)
    license_text = ("国史编纂委员会实录，古文事实与短引，网站、图像与现代译文权利保留。"
                    if "sillok.history" in source else
                    "古文事实及短引，对读维基文库贡献者转录，转录按对应页 CC BY-SA 条款。")
    original = dict(url=source, location=locus, reading=phrase, adjudication=note, accessed=READ_ON,
                    rights=license_text, textual_sha256=passage_sha, normalized_characters=int(size),
                    hash_scope="匹配核读短句的原文段落，去空白、Unicode 标点和符号后 UTF-8")
    sites = dict(site=city, url=map_url, map_id=monument, capital_history=MOVE, accessed=READ_ON,
                 rights="UNESCO 坐标事实及政府沿革引证。网页及制图权利保留。", raw_lat=list(lat), raw_lon=list(lon))
    catalog = dict(url=link, number=catalog_id, date_tt=time_day, maximum_tt=stamp, accessed=READ_ON,
                   rights="NASA/GSFC, Fred Espenak 与 Jean Meeus，食典日期事实。",
                   row_sha256=table_digest, hash_scope="列值逐项以 ASCII 单个空格拼合，不含网页链接与行号。",
                   difference_s=round(seconds,3), calendar_note=boundary)
    evidence = dict(original=original, paper=dict(**PAPER, serial=int(no), local_calendar_date=day,
                    sexagenary=cycle, jde=jde), geographic=sites, event_check=catalog,
                    reading=dict(file="research/annals.psv", line=index, sha256=digest(line)))
    k = dict(id=identity, track="annals", group=f"Eclipse/{catalog_id}", family="Joseon",
             split="history", stratum=precision, reference=dict(seen=result=="1"),
             evidence=evidence, prompt_sha256=digest(compact(q)))
    return q,k


def material():
    for n, line in enumerate(BOOK.read_text("utf8").splitlines(),1):
        if line and not line.startswith("#"):
            yield parse(line,n)


def main():
    pairs = list(material())
    exclusions = []
    rejected = BOOK.with_name("annals_rejected.psv")
    for line in rejected.read_text("utf8").splitlines():
        if not line or line.startswith("#"):
            continue
        n, year, kind, why, url = line.split("|")
        exclusions.append(dict(serial=int(n), year=year, outcome=kind, reason=why, location=url, accessed=READ_ON))
    serials = [k["evidence"]["paper"]["serial"] for q,k in pairs] + [x["serial"] for x in exclusions]
    assert sorted(serials) == list(range(1,19))
    prior = {q["input"]["jdn"] for q in records(HISTORY / "blind/questions.jsonl")}
    assert historic_day("1406-06-16") in prior
    assert all(abs(q["input"]["jdn"]-d)>2 for q,k in pairs for d in prior)
    assert len({k["group"] for q,k in pairs}) == len({q["id"] for q,k in pairs}) == len(pairs)
    stats = dict(version=VERSION, questions=len(pairs), groups=len(pairs), rejected=len(exclusions),
                 independent_capital_areas=len({q["input"]["place"] for q,k in pairs}),
                 positive=sum(k["reference"]["seen"] for q,k in pairs),
                 negative=sum(not k["reference"]["seen"] for q,k in pairs),
                 by_evidence=Counter(k["stratum"] for q,k in pairs),
                 book_sha256=file_hash(BOOK), rejected_sha256=file_hash(rejected),
                 text_digest_count=len(pairs), primary_page_file_count=0,
                 max_date_link_error_s=max(k["evidence"]["event_check"]["difference_s"] for q,k in pairs))
    path = OUT / "private"
    if (path/"counts.json").exists() and read(path/"counts.json") != stats:
        raise ValueError("请为核读簿更动单列新版本")
    pack_rows(OUT/"blind/questions.jsonl.gz", (q for q,k in sorted(pairs,key=lambda z:digest("8193/"+z[0]["id"]))))
    pack_rows(path/"keys.jsonl.gz", (k for q,k in pairs))
    pack_rows(path/"excluded.jsonl.gz", exclusions)
    put(path/"counts.json", stats)
    print(compact(stats))


if __name__=="__main__":
    main()
