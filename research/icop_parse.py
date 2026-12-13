"""从 ICOP 原始报告中只保留核验必要的字段。浏览器预测地图和官方荐日不用作实测。"""
from collections import defaultdict, Counter
from datetime import datetime, date
import re
import csv
import unicodedata

from bs4 import BeautifulSoup
from astrobench.files import RAW, WORK, ROOT, jsonl, digest, file_hash, records


def norm(text):
    return " ".join(unicodedata.normalize("NFKC", text).split())


def name_key(text):
    text = re.sub(r"^(?:(?:Dr|Eng|Mr|Ms|Mrs|Prof|Sheikh|Captain|Haj)\.\s*)+", "", norm(text), flags=re.I)
    return digest(text.casefold())


def location(s):
    return norm(s).casefold().strip(" ,،.-")


def hilal():
    by_name = defaultdict(list)
    with (RAW / "hilal.csv").open(encoding="utf-8-sig", newline="") as fp:
        for rowno, row in enumerate(csv.reader(fp), 1):
            if not row[0].startswith("ICOP") or row[9] not in ("E","M"):
                continue
            ref = row[0][6:].lower() + row[0][4:6]
            try:
                day = date(*map(int,row[1:4])).isoformat()
                coords = (float(row[4]), float(row[5]))
            except ValueError:
                continue
            by_name[(ref, day, name_key(row[16]), row[9])].append(
                dict(line=rowno, lat=coords[0], lon=coords[1], flag=row[8], method=row[7]))
    return by_name


def single_page(info, by_name):
    file = WORK / "icop" / info["file"]
    assert file_hash(file) == info["sha256"]
    ref = file.stem
    soup = BeautifulSoup(file.read_bytes(), "lxml", from_encoding="utf-8")
    block = day = country = None
    number = 0
    for tag in soup.select("a[name],h2,div.observ"):
        if tag.name == "a":
            block = tag.get("name")
        elif tag.name == "h2":
            text = norm(tag.get_text(" "))
            if "required" in tag.get("class", []):
                try:
                    day = datetime.strptime(text, "%a %d %B %Y").date().isoformat()
                except ValueError:
                    day = None
            else:
                country = text
        else:
            number += 1
            if block not in ("waxing","waning"):
                continue
            text = norm(tag.get_text(" "))
            period = "evening" if block=="waxing" else "morning"
            coord = dict(ref=ref, locator=number, date=day, country=country,
                         entry_sha256=digest(text),session=period)
            phrase = "After sunset" if period=="evening" else "Before sunrise"
            marker = re.search(r"Time of observation:\s*"+phrase+r"\s*\.\s*(.*?)\s*:\s*(?:ICOP member\s+)?(.*?) from (.+?) City in (.+?) State mentioned that the sky was (.*?), the atmospheric condition was (.*?), the crescent", text)
            if not marker or not day or not country:
                yield dict(**coord, reason="非明确日落后或日出前观测，或日期地点字段缺失")
                continue
            status, witness, city, state, cloud, sky = marker.groups()
            ident = name_key(witness)
            methods = re.findall(r"the crescent was (not sought|not seen|seen) by (naked eye|binocular|telescope|CCD Imaging)", text)
            if not city or len(methods) < 4:
                yield dict(**coord, reason="地点或逐设备原始记录缺失")
                continue
            status = norm(status).lower()
            means = {k:v for v,k in methods[:4]}
            if len(means) != 4:
                yield dict(**coord, reason="逐设备记录多义")
                continue
            anchors = by_name.get((ref, day, ident, "E" if period=="evening" else "M"),[])
            coord.update(city=norm(city), admin=norm(state), witness_hash=ident, status=status,
                         methods=means, sky=sky, cloud=cloud, hilal=anchors)
            used = [k for k in ("naked eye","binocular","telescope") if means[k] != "not sought"]
            detected = any(means[k] == "seen" for k in used)
            if not used:
                coord["reason"] = "无目视尝试"
            elif status not in ("seen","not seen"):
                coord["reason"] = "转述他人或结果状态不明确"
            elif means["CCD Imaging"] != "not sought":
                coord["reason"] = "混用 CCD 影像"
            elif (status == "seen") != detected:
                coord["reason"] = "报告总标记与目视字段不一致"
            else:
                coord["observed"] = detected
                coord["target"] = "eye" if used == ["naked eye"] else "any_visual"
            yield coord


def main():
    by_name = hilal()
    out = WORK / "icop.parsed.jsonl"
    def stream():
        for info in records(WORK / "icop" / "log.jsonl"):
            yield from single_page(info, by_name)
    jsonl(out.with_suffix(".tmp"), stream())
    out.with_suffix(".tmp").replace(out)
    print(Counter((r["session"],r.get("reason",r.get("target"))) for r in records(out)))


if __name__ == "__main__":
    main()
