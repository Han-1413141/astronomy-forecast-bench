"""实测评分。仅结局字段可得分。独立按卷、来源和预先声明的分层汇总。"""
from collections import Counter, defaultdict
from datetime import datetime
from decimal import Decimal
import math
import re
from statistics import mean, median
import random

from .files import ROOT, PRIVATE, REFERENCE, HISTORY, digest, compact, put, jsonl, records
from .forms import suite_for
from .extensions import PARTITIONS
from .strict import FormatError, number, rows, state


def summary_number(x):
    return round(x, 6) if x is not None else None


def ratio(a, b):
    return summary_number(a / b) if b else None


def timing(text):
    if not isinstance(text, str) or not re.fullmatch(r"\d{4}-\d\d-\d\dT\d\d:\d\d:\d\d(?:\.\d{1,6})?", text):
        raise FormatError("时刻应写成 UT1 YYYY-MM-DDTHH:MM:SS，可带小数秒")
    try:
        return datetime.fromisoformat(text)
    except ValueError as exc:
        raise FormatError("日期或时刻越界") from exc


def utc_time(text):
    if not isinstance(text, str) or not re.fullmatch(r"[0-9]{4}-[0-9]{2}-[0-9]{2}T[0-9]{2}:[0-9]{2}:[0-9]{2}(?:\.[0-9]{1,6})?Z", text):
        raise FormatError("UTC 时刻必须完整填写日期、时间和末尾的 Z")
    try:
        return datetime.fromisoformat(text[:-1])
    except ValueError as exc:
        raise FormatError("UTC 日期或时刻越界") from exc


def mark(question, key, answer):
    kind = key["track"]
    status = state(answer)
    truth = key["reference"]
    result = dict(id=key["id"], track=kind, group=key["group"], family=key["family"],
                  split=key["split"], stratum=key["stratum"], status=status, exact=0, score=0.0)
    if kind in ("crescent", "annals"):
        result["actual"] = truth["seen"]
        e = key["evidence"]
        result["station_block"] = e.get("station_id", digest(compact([question["input"]["latitude"],
                                            question["input"]["longitude"]]))[:16])
        if e.get("observer"):
            result["observer_block"] = e["observer"]
    if kind in ("mutual", "occultation", "satellites"):
        inp = question["input"]
        result["station_block"] = digest(compact([inp["lat"],inp["lon"]]))[:16]
        result["month_block"] = inp["day"][:7]
        if kind in ("mutual","satellites"):
            result["day_block"]=inp["day"]
            result["pair_block"]="-".join(map(str,sorted([inp["front"],inp["back"]])))
            if kind=="satellites":
                result["pair_block"]=inp["planet"]+"/"+result["pair_block"]
        else:
            result["frame"]=inp.get("frame","ICRS")
    if kind in ("transit", "binary", "kepler_eb"):
        if kind == "kepler_eb":
            result["day_block"] = str(key["evidence"]["bjd_day"])
        if kind == "binary":
            result["sector_block"] = str(key["evidence"]["window"]["sector"])
        if "observer_block" in key["evidence"]:
            result["observer_block"]=key["evidence"]["observer_block"]
        result["epoch_year_block"]=str(int((question["input"]["cutoff"]+
                        question["input"]["origin_bjd"]-2451545)/365.25+2000))
    if kind in ("chronicle", "asteroid"):
        field = "seen_sites" if kind == "asteroid" else "total"
        result.update(stations=len(key["codes"]), total_sites=len(truth[field]), correct_sites=0,
                      site_tp=0, site_tn=0)
        if kind == "asteroid":
            result["day_block"] = question["input"]["date"]
            result["year_block"] = question["input"]["date"][:4]
            result["catalog_block"] = key["evidence"]["star_ref"]["catalog"]
            result["site_blocks"] = [[v["site_block"], v["observer_block"], 0]
                                     for code, v in sorted(key["codes"].items())]
    if status != "answered":
        result["utility"] = 0 if status == "abstained" else -1
        return result
    try:
        if set(answer) != set(truth) | {"id"}:
            raise FormatError("字段集合不合规")
        if kind in ("crescent", "annals"):
            if type(answer["seen"]) is not bool:
                raise FormatError("seen 只允许 true 或 false")
            result.update(predicted=answer["seen"], score=float(answer["seen"] == truth["seen"]))
        elif kind == "koyomi":
            from .jpcalendar import julian_number
            year = question["input"]["year"]
            delta = julian_number(answer["date"], year) - julian_number(truth["date"], year)
            result.update(signed_days=delta, error_days=abs(delta), score=float(delta == 0))
        elif kind in ("transit", "binary", "kepler_eb"):
            mid = answer["mid"]
            limit = question["input"].get("start", question["cutoff"])
            if not number(mid) or mid <= limit:
                raise FormatError("mid 必须是指定起点之后的有限数值")
            delta = (Decimal(str(mid)) - Decimal(str(truth["mid"]))) * 1440
            result.update(signed_minutes=float(delta), error_minutes=float(abs(delta)),
                          score=float(abs(delta) <= key["tolerance_minutes"]))
        elif kind in ("occultation","mutual","satellites"):
            instant = utc_time(answer["utc"])
            if instant.date().isoformat() != question["input"]["day"]:
                raise FormatError("时刻不在指定的 UTC 日")
            diff = (instant - utc_time(truth["utc"])).total_seconds()
            result.update(signed_seconds=diff, error_seconds=abs(diff),
                          score=float(abs(diff) <= key["tolerance_s"]))
        elif kind in ("chronicle", "asteroid"):
            selected = answer[field]
            if (type(selected) is not list or not all(type(code) is str for code in selected)
                    or len(set(selected)) != len(selected) or not set(selected) <= set(key["codes"])):
                raise FormatError(field + " 必须为题内互不重复的站点代码列表")
            chosen = set(selected)
            expected = set(truth[field])
            if kind == "asteroid":
                for block, code in zip(result["site_blocks"], sorted(key["codes"])):
                    block[2] = int((code in chosen) == (code in expected))
            tp = len(chosen & expected)
            tn = len(set(key["codes"]) - chosen - expected)
            result.update(correct_sites=tp+tn, site_tp=tp, site_tn=tn, score=float(chosen==expected))
        elif kind == "eclipse":
            pred = answer["maxima"]
            ref = truth["maxima"]
            if type(pred) is not dict or not set(pred) <= set(key["codes"]):
                raise FormatError("maxima 含其他站或不是映射")
            planned = datetime.fromisoformat(question["input"]["date"])
            for value in pred.values():
                dt = timing(value)
                if not -86400 <= (dt - planned).total_seconds() < 2 * 86400:
                    raise FormatError("时刻不在本次日食附近")
            common = set(pred) & set(ref)
            offsets = {k: abs((timing(pred[k]) - timing(ref[k])).total_seconds()) for k in sorted(common)}
            joint = sum(x <= key["tolerance_s"] for x in offsets.values())
            size = len(pred) + len(ref)
            result.update(score=2 * joint / size if size else 1.0,
                          location_f1=2 * len(common) / size if size else 1.0,
                          correct_timed_sites=joint, all_reference_sites=len(ref),
                          predicted_sites=len(pred), station_seconds=offsets)
        else:
            raise FormatError("未知任务")
        result["exact"] = int(result["score"] == 1)
        result["utility"] = 2 * result["score"] - 1
    except (ValueError, ArithmeticError, TypeError) as exc:
        result.update(status="invalid", error=str(exc), utility=-1, exact=0, score=0.0)
    return result


def ci(values, resamples=1500):
    """以事件为抽样单位，等权有放回抽样。只用于描述当前来源的事件波动。"""
    if len(values) < 10:
        return None
    rng = random.Random(31319)
    sims = sorted(sum(rng.choices(values, k=len(values))) / len(values) for _ in range(resamples))
    return [summary_number(sims[int((resamples - 1) * p)]) for p in (0.025, 0.975)]


def describe(items, interval=True):
    n = len(items)
    answered = [x for x in items if x["status"] == "answered"]
    groups = defaultdict(list)
    for x in items:
        groups[x["group"]].append(x["score"])
    group_scores = [mean(groups[g]) for g in sorted(groups)]
    status = Counter(x["status"] for x in items)
    counts = {s: status[s] for s in ("answered", "abstained", "missing", "invalid")}
    res = dict(n=n, events=len(groups), **counts, coverage=ratio(len(answered), n),
               mean_score=ratio(sum(x["score"] for x in items), n),
               event_macro=summary_number(mean(group_scores)),
               strict_hits=sum(x["exact"] for x in items),
               conditional_score=ratio(sum(x["score"] for x in answered), len(answered)),
               net_utility=ratio(sum(x["utility"] for x in items), n))
    if interval:
        res["event_ci95"] = ci(group_scores)
        blocks={}
        for name in ("station_block","observer_block","month_block","day_block","pair_block","epoch_year_block","year_block","catalog_block","sector_block"):
            if not any(name in x for x in items):
                continue
            scores=defaultdict(list)
            for x in items:
                if name in x:
                    scores[x[name]].append(x["score"])
            averages=[mean(scores[s]) for s in sorted(scores)]
            blocks[name]=dict(n=len(averages),covered_items=sum(map(len,scores.values())),
                           max_rows_per_block=max(map(len,scores.values())),
                           macro=summary_number(mean(averages)),block_ci95=ci(averages))
        res["sensitivity_by_group"]=blocks
    kind = items[0]["track"]
    if kind in ("crescent", "annals"):
        pos = sum(x["actual"] for x in items)
        tp = sum(x["actual"] and x["predicted"] for x in answered)
        tn = sum(not x["actual"] and not x["predicted"] for x in answered)
        fp = sum(not x["actual"] and x["predicted"] for x in answered)
        fn = sum(x["actual"] and not x["predicted"] for x in answered)
        res.update(positive=pos, negative=n-pos, tp=tp, tn=tn, fp=fp, fn=fn,
                   sensitivity=ratio(tp, pos), specificity=ratio(tn, n-pos),
                   balanced_accuracy=summary_number((tp / pos + tn / (n-pos)) / 2)
                   if 0 < pos < n else None)
    if kind in ("chronicle", "asteroid"):
        sites=sum(x["stations"] for x in items)
        pos=sum(x["total_sites"] for x in items)
        tp=sum(x["site_tp"] for x in items)
        tn=sum(x["site_tn"] for x in items)
        res.update(site_opportunities=sites, recorded_total=pos, recorded_non_total=sites-pos,
                   site_accuracy=ratio(tp+tn,sites), site_sensitivity=ratio(tp,pos),
                   site_specificity=ratio(tn,sites-pos), site_tp=tp, site_tn=tn)
        if kind == "asteroid":
            answered_sites = sum(x["stations"] for x in answered)
            answered_pos = sum(x["total_sites"] for x in answered)
            res["site_fn"] = answered_pos-tp
            res["site_fp"] = answered_sites-answered_pos-tn
            res["unanswered_positive"] = pos-answered_pos
            res["unanswered_negative"] = sites-answered_sites-res["unanswered_positive"]
            res["site_coverage"] = ratio(answered_sites, sites)
            res["site_balanced_accuracy"] = (summary_number((tp/pos+tn/(sites-pos))/2)
                                                if 0 < pos < sites else None)
            res["event_by_visibility"] = {}
            for label in ("none","all","mixed"):
                relevant = [x for x in items if ("none" if x["total_sites"] == 0 else
                            "all" if x["total_sites"] == x["stations"] else "mixed") == label]
                hits = sum(x["exact"] for x in relevant)
                res["event_by_visibility"][label] = dict(n=len(relevant), hits=hits, rate=ratio(hits,len(relevant)))
            if interval:
                res["site_accuracy_by_block"] = {}
                for column, name in enumerate(("site", "observer_string")):
                    block_scores = defaultdict(list)
                    for x in items:
                        for row in x["site_blocks"]:
                            block_scores[row[column]].append(row[2])
                    averages = [mean(block_scores[k]) for k in sorted(block_scores)]
                    res["site_accuracy_by_block"][name] = dict(n=len(averages),
                        max_sites=max(map(len, block_scores.values())), macro=summary_number(mean(averages)),
                        ci95=ci(averages))
    if kind in ("transit", "binary", "kepler_eb"):
        errs = sorted(x["error_minutes"] for x in answered)
        res.update(timed=len(errs), mae_min=summary_number(mean(errs)) if errs else None,
                   median_abs_min=summary_number(median(errs)) if errs else None,
                   p90_min=summary_number(errs[math.ceil(.9 * len(errs)) - 1]) if errs else None,
                   bias_min=summary_number(mean(x["signed_minutes"] for x in answered)) if errs else None,
                   hit_by_min={str(k): ratio(sum(e <= k for e in errs), n) for k in (1, 5, 10, 30, 60)})
    if kind in ("occultation","mutual","satellites"):
        errs = sorted(x["error_seconds"] for x in answered)
        res.update(timed=len(errs), mae_seconds=summary_number(mean(errs)) if errs else None,
                   median_abs_seconds=summary_number(median(errs)) if errs else None,
                   p90_seconds=summary_number(errs[math.ceil(.9 * len(errs)) - 1]) if errs else None,
                   bias_seconds=summary_number(mean(x["signed_seconds"] for x in answered)) if errs else None,
                   hit_by_seconds={str(k): ratio(sum(e <= k for e in errs), n) for k in (1, 3, 5, 10, 30, 60, 120)})
    if kind == "koyomi":
        errs = [x["error_days"] for x in answered]
        res.update(mae_days=summary_number(mean(errs)) if errs else None,
                   median_days=summary_number(median(errs)) if errs else None,
                   hit_by_days={str(k): ratio(sum(e <= k for e in errs), n) for k in (0,1,7)})
    if kind == "eclipse":
        errs = [e for x in answered for e in x["station_seconds"].values()]
        res.update(location_f1=ratio(sum(x["location_f1"] for x in answered), n),
                   common_sites=len(errs), mae_seconds=summary_number(mean(errs)) if errs else None,
                   timed_hits=sum(x["correct_timed_sites"] for x in answered))
    return res


def report(items):
    index = defaultdict(list)
    for x in items:
        index[(x["track"], x["split"], x["family"])].append(x)
    partitions = []
    for (track, split, family), subset in sorted(index.items()):
        strata = sorted(set(x["stratum"] for x in subset))
        partitions.append(dict(track=track, split=split, family=family,
                          summary=describe(subset),
                          strata={s: describe([x for x in subset if x["stratum"] == s], False)
                                  for s in strata}))
    return dict(partitions=partitions)


def evaluate(questions, answers, destination):
    prompts = rows(questions)
    if not prompts:
        raise FormatError("空卷不计分")
    subjects = {suite_for(q) for q in prompts.values()}
    if len(subjects) != 1:
        raise FormatError("实测、史料、历表参照各卷必须独立评分")
    suite = subjects.pop()
    if suite in PARTITIONS:
        key_path = ROOT / suite / "private" / "keys.jsonl.gz"
    else:
        folder = {"ephemeris": REFERENCE/"private", "history": HISTORY/"private",
                  "observations":PRIVATE}[suite]
        key_path = folder / "keys.jsonl"
    submitted = rows(answers, prompts)
    results = []
    for key in records(key_path):
        qid = key["id"]
        if qid not in prompts:
            continue
        q = prompts.pop(qid)
        if digest(compact(q)) != key["prompt_sha256"]:
            raise FormatError("试卷内容与冻结题面不一致 " + qid)
        results.append(mark(q, key, submitted.get(qid)))
    if prompts:
        raise FormatError("存在未登记的题面 ID " + next(iter(prompts)))
    summary = report(results)
    if suite in PARTITIONS:
        from .packed import pack_rows
        pack_rows(destination / "by_item.jsonl.gz", results)
    else:
        jsonl(destination / "by_item.jsonl", results)
    put(destination / "summary.json", summary)
    return summary
