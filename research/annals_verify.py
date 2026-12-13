"""核对私有核读表、试卷、归档，或检验按站点和卷日取回的原段。"""
from collections import Counter
import argparse
from pathlib import Path
from astrobench.files import ROOT, records, put, read, compact, file_hash, digest
from astrobench.archive import verify_attempt
from research.annals import OUT, BOOK, material, cleaned


def external(key, path, is_table=False):
    path = path.resolve()
    if not path.is_relative_to(OUT) or not path.is_file():
        raise ValueError("请将人工取得的原段放入 annals/local")
    text = path.read_text("utf-8-sig")
    ev = key["evidence"]
    if is_table:
        processed = " ".join(text.split())
        expected = ev["event_check"]["row_sha256"]
    else:
        processed = cleaned(text)
        expected = ev["original"]["textual_sha256"]
    if digest(processed) != expected:
        raise ValueError("文字未匹配，请核验异文、段落首尾与录入格式。")
    print("外部段落文字校验通过", key["group"])


def run():
    blind = OUT / "blind/questions.jsonl.gz"
    keys = OUT / "private/keys.jsonl.gz"
    questions = {q["id"]: q for q in records(blind)}
    rows = {k["id"]: k for k in records(keys)}
    assert len(questions) == len(rows) == 12
    assert read(OUT / "private/counts.json")["book_sha256"] == file_hash(BOOK)
    for q,k in material():
        assert q == questions[q["id"]] and k == rows[k["id"]]
        assert all(x not in q["prompt"] for x in ("日食不見","實錄","实录","NASA","http", "KASI"))
    info = dict(questions_sha256=file_hash(blind), keys_sha256=file_hash(keys),
                records=len(rows), local_entire_primary_pages=0,
                reading_counts=Counter(k["stratum"] + "/" + str(k["reference"]["seen"]) for k in rows.values()),
                trials={})
    for method in ("science", "positive", "negative", "coin"):
        path = OUT / "runs/v10" / method
        record = verify_attempt(path)
        assert record["status"] == "scored" and file_hash(path / "inputs.jsonl.gz") == file_hash(blind)
        assert record["grading"]["keys_sha256"] == file_hash(keys)
        answers = {x["id"]: x for x in records(path / "answers.jsonl")}
        marks = {x["id"]: x for x in records(path / "by_item.jsonl.gz")}
        assert set(rows) == set(answers) == set(marks)
        matched = Counter()
        for code,k in rows.items():
            expected = int(k["reference"] == {"seen": answers[code]["seen"]})
            assert expected == marks[code]["score"]
            matched[k["stratum"]] += expected
        info["trials"][method] = dict(matched=matched, total_hits=sum(matched.values()))
    put(OUT / "private/review.json", info)
    print(compact(info["trials"]))


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--number")
    p.add_argument("--passage", type=Path)
    p.add_argument("--nasa-row", type=Path)
    args = p.parse_args()
    if args.passage or args.nasa_row or args.number:
        subset = [k for q,k in material() if k["group"] == "Eclipse/" + str(args.number)]
        if len(subset) != 1 or not (args.passage or args.nasa_row):
            p.error("指定已登记食典编号及原文段落或食典行。")
        if args.passage:
            external(subset[0], args.passage)
        if args.nasa_row:
            external(subset[0], args.nasa_row, True)
    else:
        run()
