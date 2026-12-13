"""交付核对只读当前卷和现有首试记录，不重新运行大型程序。"""
from collections import Counter
from pathlib import Path
import re
from astrobench.files import ROOT, WORK, digest, compact, file_hash, records, read, put
from astrobench.archive import verify_attempt
from astrobench.extensions import PARTITIONS
from astrobench.strict import parse_line
from astrobench.packed import text_in


def singles(path):
    with text_in(path) as stream:
        for line in stream:
            yield parse_line(line)


def run():
    summary = {}
    all_ids = set()
    splits = Counter()
    audits = Counter()
    typed = Counter()
    tasks = ["observations","history","reference","knowledge",*PARTITIONS]
    for kind in tasks:
        directory = ROOT if kind=="observations" else ROOT / kind
        suffix = ".jsonl.gz" if kind in PARTITIONS else ".jsonl"
        paper = directory / "blind" / ("questions"+suffix)
        keys = directory / "private" / ("keys"+suffix)
        prompts = {}
        for q in singles(paper):
            uid = q["id"]
            assert uid not in all_ids and q["prompt"].strip()
            assert not set(q).intersection({"url","evidence","reference","family","group","source","answer","sample_id","stratum","split"})
            assert not re.search(r'https?://',compact(q))
            all_ids.add(uid)
            prompts[uid] = digest(compact(q))
        groups = set()
        counts = Counter()
        for key in singles(keys):
            assert prompts.pop(key["id"])==key["prompt_sha256"],key["id"]
            assert key["evidence"] and "reference" in key
            groups.add((key.get("track"),key["group"]))
            counts[key["split"]]+=1
        assert not prompts
        if kind in ("observations","satellites","asteroid","binary","kepler_eb"):
            splits.update(counts)
        summary[kind] = dict(questions=counts.total(),groups=len(groups),by_split=counts,
                             questions_sha256=file_hash(paper),keys_sha256=file_hash(keys))
        for f in (directory/"runs").glob("*/*/run.json"):
            rec = verify_attempt(f.parent)
            audits[rec["status"]]+=1
            typed[rec["attempt"]]+=1
    assert splits==Counter(dev=2004,test=3616,holdout=5512),splits
    assert sum(summary[k]["groups"] for k in ("observations","satellites","asteroid","binary","kepler_eb"))==8005
    assert len(all_ids)==11458,len(all_ids)
    report=dict(suites=summary,unique_ids=len(all_ids),observations_by_split=splits,archived_runs=audits,attempts=typed)
    print(compact({k:v for k,v in report.items() if k!="suites"}))
    put(ROOT/"evidence/package_check.json",report)


if __name__=="__main__":
    run()
