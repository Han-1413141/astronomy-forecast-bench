"""无网络天文计算。只读取固定版本的 Astronomy Engine 和当题公开数据。"""
import math
import sys
from datetime import datetime, timedelta

from .files import ROOT, file_hash

WHEEL = ROOT / "vendor" / "astronomy_engine-2.1.19-py3-none-any.whl"
if file_hash(WHEEL) != "232ba7dd2bbf42225c48be6721b676e8c6c079dbd4588d2781dfa68adcb6f67f":
    raise RuntimeError("离线天文计算模块的 SHA-256 与登记值不同")
sys.path.insert(0, str(WHEEL))
import astronomy as astro  # noqa: E402

AU_KM = 149597870.7


def solar_noon(day, lon):
    """地方平太阳日正午。日期由观测地给定，不根据实测结果调整。"""
    return datetime.fromisoformat(day) + timedelta(hours=12 - lon / 15)


def to_time(t):
    return astro.Time.Parse(t.isoformat(timespec="seconds") + "Z")


def moon_at_horizon(day, lat, lon, morning=False):
    station = astro.Observer(lat, lon, 0)
    start = solar_noon(day, lon)
    if morning:
        start -= timedelta(hours=12)
    time = to_time(start)
    edge = astro.Direction.Rise if morning else astro.Direction.Set
    sun = astro.SearchRiseSet(astro.Body.Sun, station, edge, time, 0.55)
    if not sun:
        return None
    moon = astro.SearchRiseSet(astro.Body.Moon, station, edge, sun.AddDays(-0.32), 0.64)
    conjunction = astro.SearchMoonPhase(0, sun.AddDays(-6), 12)
    if not (moon and conjunction):
        return None
    lag = (moon.ut - sun.ut) * 1440
    age = (sun.ut - conjunction.ut) * 24
    best = sun.AddDays(4 * lag / (9 * 1440))
    m = astro.Equator(astro.Body.Moon, best, station, True, True)
    s = astro.Equator(astro.Body.Sun, best, station, True, True)
    hm = astro.Horizon(best, station, m.ra, m.dec, astro.Refraction.Airless)
    hs = astro.Horizon(best, station, s.ra, s.dec, astro.Refraction.Airless)
    elongation = astro.AngleBetween(m.vec, s.vec)
    parallax = math.degrees(math.asin(6378.14 / (m.dist * AU_KM)))
    width = 60 * 0.27245 * parallax * (1 - math.cos(math.radians(elongation)))
    delta_alt = hm.altitude - hs.altitude
    return dict(conjunction=str(conjunction), age_h=round(age, 3), lag_min=round(lag, 2),
                vertical_deg=round(delta_alt, 3), width_arcmin=round(width, 4),
                separation_deg=round(elongation, 3), horizon_at=str(sun))


def month_id(t):
    """只用于分组，月序从 2000-01-06 的朔开始。"""
    return "lunation/" + str(round((astro.Time.Parse(t).ut - 5.26) / 29.53058885))


def visibility(geo, optical, morning=False):
    """Odeh 式的无折射近似。阈值固定，未按测试集调参。"""
    if geo is None:
        return None
    sign = -1 if morning else 1
    if sign * geo["lag_min"] <= 0 or sign * geo["age_h"] <= 0:
        return False
    w = geo["width_arcmin"]
    v = geo["vertical_deg"] - (7.1651 - 6.3226 * w + 0.7319 * w ** 2 - 0.1018 * w ** 3)
    return v >= (-0.96 if optical else 2.0)
