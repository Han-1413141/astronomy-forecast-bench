"""同站当日存在多个可观测事件，按观测机会排除所有对应该日期与卫星组合的通道。"""
from astrobench.files import ROOT, records, jsonl

AMBIGUOUS = {
    "Jupiter/2003-02-28/1O4": "campaign03.txt L244–245",
    "Jupiter/2009-08-25/1E2": "obs2009t6.txt L200–203,404–406",
    "Jupiter/2014-12-25/2O3": "phemu2015-all.txt L100,105",
    "Jupiter/2015-01-24/4E1": "phemu2015-all.txt L172,175",
}
REASON = "同站同 UTC 日有两次相同顺序的互掩或互食，不能唯一指定"


def record_review():
    # 根据前次程序保存的全部几何极小值筛查，随后按外部历表及测时逐项核对。
    # 这里不读取预测对错，不按误差大小筛题。
    radii = {1:1821.49,2:1560.80,3:2631.20,4:2410.30}
    checks = {}
    count = 0
    for trial in records(ROOT/"runs/v05/mutual_site/trace.jsonl"):
        p = trial["request"]["input"]
        count += 1
        limit = radii[p["front"]] + radii[p["back"]]
        options = [x for x in trial["tool_calls"][0]["result"]["candidates"]
                   if x["axis_offset_km"] < limit and x["jupiter_deg"] > 0 and x["solar_deg"] < 0]
        if len(options) == 1:
            continue
        kind = "O" if p["event"]=="occultation" else "E"
        group=f"Jupiter/{p['day']}/{p['front']}{kind}{p['back']}"
        checks[group] = dict(group=group, v05_id=trial["id"], candidates=options,
                             radius_sum_km=limit, check=AMBIGUOUS[group], reason=REASON)
    assert count==560 and checks.keys()==AMBIGUOUS.keys()
    jsonl(ROOT/"evidence/mutual_ambiguities.jsonl",checks.values())

if __name__=="__main__":
    record_review()
