"""严格解析。重复字段、非有限数、未知 ID 和重复作答一律拦截。"""
import json
import math
import re
from pathlib import Path


class FormatError(ValueError):
    pass


def reject_constants(value):
    raise FormatError(f"非法常数 {value}")


def finite_float(token):
    value = float(token)
    if not math.isfinite(value):
        raise FormatError("数值上溢")
    return value


def pairs_unique(items):
    obj = {}
    for key, value in items:
        if key in obj:
            raise FormatError(f"JSON 键重复 {key}")
        obj[key] = value
    return obj


def parse_line(line):
    parsed = json.loads(line, object_pairs_hook=pairs_unique, parse_constant=reject_constants,
                        parse_float=finite_float)
    if type(parsed) is not dict or type(parsed.get("id")) is not str:
        raise FormatError("每行必须是带字符串 id 的 JSON 对象")
    return parsed


def rows(path, allowed=None):
    parsed = {}
    from .packed import text_in
    with text_in(path,"utf-8-sig") as stream:
        for i, line in enumerate(stream, 1):
            if len(line) > 512000 or not line.strip():
                raise FormatError(f"第 {i} 行长度不合规或空行")
            try:
                record = parse_line(line)
            except (ValueError, RecursionError) as exc:
                raise FormatError(f"第 {i} 行解析失败，{exc}") from exc
            key = record["id"]
            if key in parsed or (allowed is not None and key not in allowed):
                raise FormatError(f"第 {i} 行 ID 重复或不属于此次试卷 {key}")
            parsed[key] = record
    return parsed


def number(value):
    return type(value) in (int, float) and abs(value) < 1e100 and math.isfinite(value)


def state(answer):
    if answer is None:
        return "missing"
    if set(answer) == {"id", "abstain"} and answer["abstain"] is True:
        return "abstained"
    return "answered"
