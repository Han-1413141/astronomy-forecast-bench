"""在本地按试次保存输入、输出和运行记录。无外部模型接口。"""
import json
import shutil
import traceback
import sys
from pathlib import Path
from datetime import datetime, timezone

from .files import ROOT, jsonl, put, file_hash, compact, records
from .strict import rows
from .packed import text_out


def now():
    return datetime.now(timezone.utc).isoformat()


def inside_project(path):
    """对输出按解析后的路径限界。允许项目内部的任意新试次名。"""
    path = Path(path).resolve()
    if not path.is_relative_to(ROOT) or path == ROOT:
        raise ValueError("输出应位于本项目内的独立目录")
    for folder in path.parents:
        if folder == ROOT:
            break
        if (folder / "run.json").exists() or folder.name=="frozen":
            raise ValueError("试次内部和冻结区禁止追加输出")
    if any(name in {"private","evidence","vendor","research","astrobench"} for name in path.relative_to(ROOT).parts):
        raise ValueError("新试卷和试次须与真值、证据及代码目录分开")
    return path


def question_path(directory):
    directory=Path(directory)
    compressed=directory/"inputs.jsonl.gz"
    return compressed if compressed.is_file() else directory/"inputs.jsonl"


def verify_attempt(directory):
    directory = Path(directory).resolve()
    if not directory.is_relative_to(ROOT):
        raise ValueError("试次目录超出本项目")
    info = json.loads((directory / "run.json").read_bytes())
    if info.get("status") not in {"scored", "scored_with_errors", "failed"}:
        raise ValueError("试次未封存")
    files = {p.relative_to(directory).as_posix(): file_hash(p)
             for p in sorted(directory.rglob("*")) if p.is_file() and p != directory / "run.json"}
    if question_path(directory).name not in files or files != info["files"]:
        raise ValueError("已封存试次中的文件新增、缺失或被改动")
    return info


def selection(directory, out, states=("missing","invalid")):
    """从首试原文抽取待补测题面，避免泄露真值或把补测覆盖到首试上。"""
    path = Path(directory)
    info = verify_attempt(path)
    if info["attempt"]!="first":
        raise ValueError("补测试卷须取自首试")
    dest = inside_project(out)
    if dest.exists():
        raise FileExistsError(dest)
    if "all" in states:
        wanted=None
    elif info["status"]=="failed":
        raise ValueError("失败试次未完成评分，只能申请 all 以完整重试")
    else:
        marks=path/"by_item.jsonl"
        if not marks.is_file() and (path/"by_item.jsonl.gz").exists():
            marks=path/"by_item.jsonl.gz"
        wanted={x["id"] for x in records(marks) if x["status"] in states}
        if not wanted:
            raise ValueError("首试没有符合要求的待补测题目")
    selected=(q for q in records(question_path(path)) if wanted is None or q["id"] in wanted)
    if dest.suffix==".gz":
        from .packed import pack_rows
        pack_rows(dest, selected)
    else:
        jsonl(dest, selected)
    return sum(1 for _ in records(dest))


def grading_identity(suite):
    from . import VERSION as obs_version
    from knowledge import VERSION as know_version
    from .extensions import PARTITIONS
    if suite in PARTITIONS:
        folder=ROOT/suite/"private"
        from .files import read
        return dict(version=read(folder/"counts.json")["version"],keys_sha256=file_hash(folder/"keys.jsonl.gz"))
    folder={"observations":ROOT,"history":ROOT/"history","ephemeris":ROOT/"reference",
            "knowledge":ROOT/"knowledge"}[suite]
    return dict(version=know_version if suite=="knowledge" else obs_version,
                keys_sha256=file_hash(folder/"private"/"keys.jsonl"))


def begin(path, questions, track, method, parent=None):
    if not Path(questions).is_file():
        raise FileNotFoundError(questions)
    path = inside_project(path)
    identity=grading_identity(track)
    if parent:
        previous = Path(parent).resolve()
        info = verify_attempt(previous)
        if info["suite"] != track or info["attempt"] != "first":
            raise ValueError("复测应指向本题库的首试")
        if info.get("grading") and info["grading"]!=identity:
            raise ValueError("补测和首试所用真值版本不同")
        if path.is_relative_to(previous):
            raise ValueError("补测试次不可写入首试目录")
        original = rows(question_path(previous))
        if any(k not in original or compact(original[k]) != compact(v) for k, v in rows(questions).items()):
            raise ValueError("补测题面不属于首试")
    path.mkdir(exist_ok=False, parents=True)
    source_name="inputs.jsonl.gz" if Path(questions).suffix==".gz" else "inputs.jsonl"
    shutil.copyfile(questions, path / source_name)
    run = dict(suite=track, method=method, start=now(), python=sys.version, grading=identity,
               attempt="retry" if parent else "first", status="started",
               parent_manifest_sha256=file_hash(previous / "run.json") if parent else None)
    run["input_sha256"] = file_hash(question_path(path))
    if track == "satellites":
        run["published_table_sha256"] = file_hash(ROOT/"satellites/controls/predictions.jsonl.gz")
    run["code_sha256"] = {p.relative_to(ROOT).as_posix(): file_hash(p)
        for folder in ("astrobench", "knowledge") for p in sorted((ROOT/folder).glob("*.py"))}
    for p in [ROOT/"bench.py",ROOT/"knowledge_bench.py",*sorted((ROOT/"vendor").glob("*.whl"))]:
        run["code_sha256"][p.relative_to(ROOT).as_posix()]=file_hash(p)
    put(path / "run.json", run)
    return run


def finish(path, run, status):
    run["files"] = {p.relative_to(path).as_posix(): file_hash(p)
                    for p in sorted(path.rglob("*")) if p.is_file() and p != path / "run.json"}
    put(path / "run.json", {**run, "finish": now(), "status": status})


def execute(path, questions, suite, predict, method, evaluate, parent=None):
    path = Path(path)
    run = begin(path, questions, suite, method, parent)
    try:
        compressed=Path(questions).suffix==".gz"
        trace_out=text_out(path/"trace.jsonl.gz") if compressed else (path/"trace.jsonl").open("w",encoding="utf-8",newline="\n")
        with (path / "answers.jsonl").open("w", encoding="utf-8", newline="\n") as out, \
             trace_out as traces, \
             (path / "errors.jsonl").open("w", encoding="utf-8", newline="\n") as errors:
            for q in records(question_path(path)):
                event = dict(id=q["id"], start=now(), request=q, method=method)
                try:
                    response, calls = predict(q, method)
                    out.write(compact(response) + "\n")
                    event.update(status="received", output=response, tool_calls=calls)
                except Exception:
                    event.update(status="failed", error=traceback.format_exc())
                    errors.write(compact(event) + "\n")
                event["end"] = now()
                traces.write(compact(event) + "\n")
        report = evaluate(question_path(path), path / "answers.jsonl", path)
        finish(path, run, "scored_with_errors" if (path / "errors.jsonl").stat().st_size else "scored")
        return report
    except Exception:
        run["error"] = traceback.format_exc()
        finish(path, run, "failed")
        raise


def ingest(path, questions, answers, suite, evaluate, raw_dir=None, parent=None):
    """按字节保留外部日志，解析失败的答案同样保留。"""
    path = Path(path)
    run = begin(path, questions, suite, "import", parent)
    try:
        saved = path / ("answers.jsonl.gz" if Path(answers).suffix.lower() == ".gz" else "answers.jsonl")
        shutil.copyfile(answers, saved)
        if raw_dir:
            src = Path(raw_dir).resolve()
            if not src.is_dir() or path.resolve().is_relative_to(src) or src.is_relative_to(path.resolve()):
                raise ValueError("原始轨迹目录不能包含输出目录")
            def linked(p):
                return p.is_symlink() or getattr(p,"is_junction",lambda:False)()
            if linked(Path(raw_dir)) or any(linked(p) for p in src.rglob("*")):
                raise ValueError("只接收原始文件，不遍历符号链接或目录联接")
            shutil.copytree(src, path / "raw")
        run["raw_supplied"] = bool(raw_dir)
        report = evaluate(question_path(path), saved, path)
        finish(path, run, "scored")
        return report
    except Exception:
        run["error"] = traceback.format_exc()
        finish(path, run, "failed")
        raise
