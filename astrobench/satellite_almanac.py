"""观测前已出版历表的离线查询。星历只含当时预测，没有实测列或拟合结果。"""
from collections import defaultdict
from functools import lru_cache
from datetime import timedelta,date

from .files import ROOT,records


@lru_cache(maxsize=1)
def forecast_index():
    index=defaultdict(list)
    for row in records(ROOT/"satellites/controls/predictions.jsonl.gz"):
        key=row["planet"],row["day"],row["event"]
        index[key].append(row)
    return index


def choices(inp,alternate=False):
    name=str(inp["front"])+("E" if inp["event"]=="eclipse" else "O")+str(inp["back"])
    theories=("D93","GUST86","AT93") if alternate else ("TASS","LA06","AT93")
    cutoff=(date.fromisoformat(inp["day"])-timedelta(days=7)).isoformat()
    return [r for r in forecast_index().get((inp["planet"],inp["day"],name),[])
            if r["theory"] in theories and r["available"]<cutoff]


def predict(inp,alternate=False):
    if inp["planet"]=="Jupiter":
        from .jovian import predict as solve
        return solve(inp)
    rows=choices(inp,alternate)
    values={r["utc"] for r in rows}
    return (values.pop() if len(values)==1 else None),dict(eligible=rows,policy="unique_prediction")
