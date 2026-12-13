"""历史日食可见性对照。只根据当地平太阳日及代表坐标解几何相交。"""
from datetime import datetime, timedelta

from .sky import astro, to_time


def predict(data):
    # 用题面公布的格里高利历连续日期。用当地正负半日而非无线电时区界确定日期。
    at_midnight = datetime.fromisoformat(data["date"]) - timedelta(hours=data["longitude"] / 15)
    start = to_time(at_midnight)
    station = astro.Observer(data["latitude"], data["longitude"], 0)
    event = astro.SearchLocalSolarEclipse(start.AddDays(-1), station)
    peak = event.peak.time
    detail = dict(first_day_ut=start.ut, last_day_ut=start.ut + 1, peak_ut=peak.ut)
    if not start.ut <= peak.ut < start.ut + 1:
        return False, detail
    # 局地事件在日出或日落附近时，只要偏食区间有日轮在地平上即记几何可见。
    instants = [event.partial_begin.time, peak, event.partial_end.time]
    heights = []
    for t in instants:
        sun = astro.Equator(astro.Body.Sun, t, station, True, True)
        height = astro.Horizon(t, station, sun.ra, sun.dec, astro.Refraction.Airless).altitude
        heights.append(height)
    detail.update(center_deg=heights, obscuration=event.obscuration, kind=event.kind.name)
    return max(heights) > -0.8333, detail
