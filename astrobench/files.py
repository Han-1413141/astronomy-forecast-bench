"""固定项目路径、逐行读写，以及字节级摘要。"""
import hashlib
import json
from pathlib import Path
from .storage import atomic_text

ROOT = Path(__file__).resolve().parents[1]
WORK = ROOT / ".work"
FACTS = ROOT / "evidence" / "facts"
PRIVATE = ROOT / "private"
PUBLIC = ROOT / "blind"
RAW = ROOT / "evidence" / "archive"
REFERENCE = ROOT / "reference"
HISTORY = ROOT / "history"


def digest(data):
    if isinstance(data, str):
        data = data.encode("utf-8")
    return hashlib.sha256(data).hexdigest()


def file_hash(path):
    with Path(path).open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def compact(obj):
    return json.dumps(obj, sort_keys=True, allow_nan=False, ensure_ascii=False, separators=(",", ":"))


def write(path, text):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    with atomic_text(path) as stream:
        stream.write(text)


def put(path, data):
    write(path, json.dumps(data, ensure_ascii=False, sort_keys=True, allow_nan=False, indent=2) + "\n")


def jsonl(path, rows):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    with atomic_text(path) as stream:
        for row in rows:
            stream.write(compact(row) + "\n")


def read(path):
    return json.loads(Path(path).read_bytes())


def records(path):
    from .packed import text_in
    with text_in(path) as stream:
        for line in stream:
            if line.strip():
                yield json.loads(line)
