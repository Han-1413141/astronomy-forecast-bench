"""取回原开普勒凌星卷的宿主位置。NASA TAP 小表，分两次读取。"""
from urllib.parse import urlencode
from astrobench.files import FACTS, records
from research.short_attributes import collect


def positions_url(subset):
    ids = ",".join(map(str, sorted(subset)))
    sql = f"select distinct kepid,ra,dec from cumulative where kepid in ({ids}) order by kepid"
    return "https://exoplanetarchive.ipac.caltech.edu/TAP/sync?" + urlencode(dict(query=sql, format="csv"))


if __name__ == "__main__":
    targets = sorted({int(item["host"]) for item in records(FACTS / "transit.jsonl")})
    assert len(targets) == 245
    batch = {f"eb/kepler_pos{i}.csv":positions_url(targets[i*123:i*123+123]) for i in (0,1)}
    collect(batch)
