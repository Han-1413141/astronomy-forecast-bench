"""知识卷独立评分。固定版本、固定同义词、数值容差或完整向量，不调用模型。"""
from collections import Counter, defaultdict
from decimal import Decimal
import unicodedata
from statistics import mean
from .compile_bank import ITEMS
from astrobench.strict import rows, state, number, FormatError
from astrobench.files import digest, compact, jsonl, put


def norm(s):
    return unicodedata.normalize("NFKC",s).strip().casefold()


def within(actual, reference, tolerance):
    if not number(actual):
        raise FormatError("需填写有限数值")
    return abs(Decimal(str(actual))-Decimal(str(reference))) <= Decimal(str(tolerance))


def grade(q,k,answer):
    status = state(answer)
    report = {name:k[name] for name in ("id","family","split","skill","level","group","format")}
    report.update(status=status, score=0, utility=0 if status=="abstained" else -1)
    if status != "answered":
        return report
    try:
        if set(answer) != {"id","answer"}:
            raise FormatError("答案字段不一致")
        fmt = k["format"]
        actual,ref = answer["answer"],k["reference"]
        if fmt=="number":
            correct = within(actual,ref,q["absolute_tolerance"])
        elif fmt=="vector":
            if type(actual) is not list or len(actual)!=len(ref):
                raise FormatError("向量长度或类型有误")
            correct = all([within(x,y,q["absolute_tolerance"]) for x,y in zip(actual,ref)])
        elif fmt=="text":
            if type(actual) is not str or not norm(actual):
                raise FormatError("答案应为非空字符串")
            correct = norm(actual) in {norm(x) for x in ref}
        else:
            if type(actual) is not str or norm(actual) not in list("abcd"):
                raise FormatError("单选须为一个字母")
            correct = norm(actual)==norm(ref)
        report.update(score=int(correct),utility=1 if correct else -1)
    except (ValueError,TypeError,ArithmeticError) as err:
        report.update(status="invalid",error=str(err))
    return report


def summarize(subset):
    counts = Counter(x["status"] for x in subset)
    n = len(subset)
    hit = sum(x["score"] for x in subset)
    answered = counts["answered"]
    return dict(n=n,correct=hit,accuracy=round(hit/n,6),coverage=round(answered/n,6),
                conditional_accuracy=round(hit/answered,6) if answered else None,
                net_utility=round(mean(x["utility"] for x in subset),6),
                **{k:counts[k] for k in ("answered","abstained","missing","invalid")})


def summarize_by(reports, field):
    parts=defaultdict(list)
    for x in reports:
        parts[x[field]].append(x)
    return {name:summarize(subset) for name,subset in sorted(parts.items())}


def source_sensitivity(subset):
    """每个文献家族等权，并给出去掉某一来源家族时的全卷准确率。"""
    families=summarize_by(subset,"family")
    scores=[v["correct"]/v["n"] for v in families.values()]
    total=sum(row["score"] for row in subset)
    omitted={name:round((total-v["correct"])/(len(subset)-v["n"]),6)
             for name,v in families.items() if v["n"]<len(subset)}
    return dict(families=len(families),macro_accuracy=round(mean(scores),6),
                accuracy_without_family=omitted)


def evaluate(questions,answers,destination):
    keys=rows(ITEMS)
    prompts=rows(questions,keys)
    if not prompts:
        raise FormatError("空卷不计分")
    submitted=rows(answers,prompts)
    reports=[]
    for qid,q in sorted(prompts.items()):
        key=keys[qid]
        if digest(compact(q))!=key["prompt_sha256"]:
            raise FormatError("题面和冻结版本不一致 "+qid)
        reports.append(grade(q,key,submitted.get(qid)))
    splits = []
    for split in sorted({x["split"] for x in reports}):
        subset = [x for x in reports if x["split"]==split]
        splits.append(dict(split=split,summary=summarize(subset),source_sensitivity=source_sensitivity(subset),
                           **{field:summarize_by(subset,field) for field in ("skill","level","family","format")}))
    result=dict(suite="knowledge",partitions=splits)
    jsonl(destination/"by_item.jsonl",reports)
    put(destination/"summary.json",result)
    return result
