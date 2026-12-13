"""专家资料支持的手编题。编译只负责打乱和校验，标准答案从作者题簿读取。"""
from collections import Counter, defaultdict
from pathlib import Path
from datetime import datetime, timezone, timedelta
import json
import re
from astrobench.files import ROOT, WORK, digest, compact, put, read, jsonl, file_hash, records
from astrobench.packed import pack_rows
from . import VERSION

HERE = ROOT / "knowledge"
VAULT = HERE / "private"
BANK = VAULT / "bank"
QUESTIONS = HERE / "blind" / "questions.jsonl"
ITEMS = VAULT / "keys.jsonl"
EXPECTED_QUESTIONS = 151  # 1.1.0 手编题簿


def source_catalog():
    result = {}
    snapshot = VAULT / "sources.json"
    frozen = read(snapshot) if snapshot.exists() else {}
    for line in (VAULT / "sources.psv").read_text(encoding="utf-8").splitlines():
        if not line.strip() or line.startswith("#"):
            continue
        code, family, split, file, title, rights = line.split("|")
        local = WORK / file
        if code in result or split not in ("dev", "test", "holdout"):
            raise ValueError(line)
        known=frozen.get(code)
        if known is not None:
            if known["file"]!=file or (local.is_file() and file_hash(local)!=known["sha256"]):
                raise ValueError(f"来源 {code} 的字节或文件名已改变，请另立来源版本")
            if local.is_file() and (WORK/(file+".url")).read_text(encoding="utf-8").strip()!=known["url"]:
                raise ValueError(f"来源 {code} 的地址与冻结值不同")
            result[code]=dict(known,family=family,split=split,title=title,license=rights)
            continue
        dt = datetime.fromtimestamp(local.stat().st_mtime, tz=timezone(timedelta(hours=8)))
        result[code] = dict(title=title, family=family, split=split, license=rights, file=file,
                            url=(WORK/(file+".url")).read_text(encoding="utf-8").strip(),
                            accessed=dt.date().isoformat(), sha256=file_hash(local))
    splits = defaultdict(set)
    for m in result.values():
        splits[m["family"]].add(m["split"])
    assert all(len(v)==1 for v in splits.values())
    return result


def read_bank(catalog):
    rows, unique, concepts = [], set(), set()
    for file in sorted(BANK.glob("*.psv")):
        with file.open(encoding="utf-8") as stream:
            for i, line in enumerate(stream,1):
                if not line.strip() or line.startswith("#"):
                    continue
                try:
                    slug, skill, level, src, locator, fmt, stem, answer, reason = line.strip().split("|")
                    assert all((stem, reason, locator, answer, slug))
                    assert slug not in concepts and stem not in unique
                    assert skill in ("理解","辨析","推理","应用")
                    assert level in ("基础","进阶","综合")
                    assert re.fullmatch(r"[a-z0-9-]+",slug)
                    assert re.fullmatch(r"(M|T|[NV][0-9]+(?:\.[0-9]+)?)",fmt)
                    assert src in catalog and "http" not in stem
                    unique.add(stem)
                    concepts.add(slug)
                    rows.append(dict(slug=slug, skill=skill, level=level, source=src, locator=locator,
                                     fmt=fmt, stem=stem, answer=answer, reason=reason, book=file.stem, line=i))
                except (AssertionError, ValueError) as exc:
                    raise ValueError(f"题簿格式错误 {file.name} 行 {i}") from exc
    return rows


def assemble(row, source, rotation):
    form, raw = row["fmt"][0],row["answer"]
    stem, slug = row["stem"], row["slug"]
    qid = "K" + digest("calendars-knowledge-v1|"+slug+"|"+stem)[:18]
    public = dict(id=qid, task="calendar_knowledge")
    guide = "只交 JSON 对象，含 id 和 answer。"
    if form == "M":
        opts = raw.split("~")
        assert len(opts)==4 and len(set(opts))==4
        wrong = sorted(opts[1:],key=lambda t:digest("distractors/"+qid+t))
        wrong.insert(rotation,opts[0])
        public["options"] = dict(zip("ABCD",wrong))
        expected = "ABCD"[rotation]
        guide += "answer 填选项字母，四项中只有一项正确。"
        public["format"] = "letter"
    elif form == "T":
        expected = raw.split("~")
        guide += "answer 填所求短语或代码，不加解释。"
        public["format"] = "text"
    else:
        expected = json.loads(raw)
        tol = float(row["fmt"][1:])
        if form == "V":
            assert type(expected) is list and all(type(x) in (int,float) for x in expected)
            guide += f"answer 按所求顺序填含 {len(expected)} 个数值的 JSON 数组。"
            public.update(format="vector", length=len(expected))
        else:
            assert type(expected) in (int,float)
            guide += "answer 只填数值，不带单位。"
            public["format"] = "number"
        guide += f"每项容许绝对误差 {tol:g}。" if tol else "数值须准确。"
        public["absolute_tolerance"] = tol
    public.update(prompt=stem+guide+"弃答只填 id 和 abstain=true。")
    key = dict(id=qid, family=source["family"], split=source["split"], group=slug, format=public["format"],
               skill=row["skill"], level=row["level"], reference=expected, evidence=dict(
                   source=row["source"], locator=row["locator"], explanation=row["reason"],
                   bank=row["book"], line=row["line"], sha256=source["sha256"]),
               prompt_sha256=digest(compact(public)))
    return public,key


def build():
    try:
        sources = source_catalog()
        if not sources:
            raise ValueError("sources.psv 来源目录为空")
        data = read_bank(sources)
    except (FileNotFoundError, ValueError) as exc:
        raise ValueError(f"无法读取知识卷资料：{exc}。请使用完整研究包。") from exc
    if len(data) != EXPECTED_QUESTIONS:
        raise ValueError(f"知识卷 {VERSION} 的题簿应有 {EXPECTED_QUESTIONS} 题，实际 {len(data)} 题。请使用完整研究包。")
    counters = Counter()
    keys, questions = [], []
    options = Counter()
    for item in sorted(data,key=lambda x:digest("blue|"+x["slug"])):
        source = sources[item["source"]]
        family = source["family"]
        index = counters[family]
        # 每四题形成一个确定的随机排列，各家族答案位置最多相差一题。
        order = sorted(range(4),key=lambda pos:digest(f"v1/{family}/{index//4}/{pos}"))
        question,key = assemble(item,source,order[index%4])
        if item["fmt"] == "M":
            counters[family] += 1
            options[key["reference"]] += 1
        keys.append(key)
        questions.append(question)
    if len({k["id"] for k in keys}) != len(keys):
        raise ValueError("知识卷题号重复，请核对完整研究包中的题簿。")
    jsonl(QUESTIONS,sorted(questions,key=lambda x:digest("83211/"+x["id"])))
    jsonl(ITEMS,sorted(keys,key=lambda x:x["id"]))
    put(VAULT/"sources.json",sources)
    counts = dict(version=VERSION, n=len(keys), concepts=len({k["group"] for k in keys}), positions=options,
                  **{field: Counter(k[field] for k in keys)
                     for field in ("skill","level","format","family","split")})
    put(VAULT/"counts.json",counts)
    return counts


def export(path, seed, split=None):
    if path.exists():
        raise FileExistsError(path)
    try:
        ids = {k["id"] for k in records(ITEMS) if not split or k["split"] == split}
        pool = [q for q in records(QUESTIONS) if q["id"] in ids]
    except FileNotFoundError as exc:
        raise FileNotFoundError(f"知识卷缺少 {exc.filename}，请使用完整研究包。") from exc
    if not pool:
        raise ValueError("所选分卷为空，请核对分卷并使用完整研究包。")
    ordered = sorted(pool,key=lambda q:digest(str(seed)+"/"+q["id"]))
    if path.suffix == ".gz":
        pack_rows(path, ordered)
    else:
        jsonl(path, ordered)
    return len(pool)
