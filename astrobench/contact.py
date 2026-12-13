"""从星表和给定站址预测一次月掩星。近似球形月球，忽略月缘地形和时标亚秒差。"""
from datetime import datetime, timedelta
from math import asin, degrees

from .sky import astro, AU_KM


def predict_contact(inp):
    base = astro.Time.Parse(inp["day"])
    obs = astro.Observer(inp["lat"], inp["lon"], inp["height_m"])
    ast = inp["position"]
    century = (base.tt + .5) / 36525
    ra = ast["ra_h"] + ast["pm_ra_s_per_century"] * century / 3600
    dec = ast["dec_deg"] + ast["pm_dec_arcsec_per_century"] * century / 3600
    # 单进程逐题设置星表位置。距离足够远，恒星视差可以忽略。
    astro.DefineStar(astro.Body.Star1, ra % 24, dec, 100000)
    calls = {}

    def separation(seconds):
        if seconds not in calls:
            t = base.AddDays(seconds/86400)
            moon = astro.Equator(astro.Body.Moon, t, obs, False, True)
            star = astro.Equator(astro.Body.Star1, t, obs, False, True)
            radius = degrees(asin(1737.4 / (moon.dist * AU_KM)))
            calls[seconds] = (astro.AngleBetween(moon.vec, star.vec) - radius) * 3600
        return calls[seconds]

    # 先找最小月心角距附近的一小时，再用黄金分割定位最近点。
    hour = 3600
    center = min(range(-2*hour, 27*hour, hour), key=separation)
    a, b = center - hour, center + hour
    golden = (5**.5 - 1) / 2
    x, y = b - golden * (b-a), a + golden * (b-a)
    while b - a > 1:
        if separation(x) < separation(y):
            b, y = y, x
            x = b - golden * (b-a)
        else:
            a, x = x, y
            y = a + golden * (b-a)
    inner = (a+b)/2
    sign = -1 if inp["contact"] == "D" else 1
    outer = inner + sign * (4*hour)
    inside = separation(inner)
    detail = dict(closest_utc_seconds=round(inner, 3), approach_arcsec=round(inside, 4),
                  radius_km=1737.4, ra=ra, dec=dec)
    if inside > 0 or separation(outer) < 0:
        return None, dict(**detail, status="no_crossing", evaluations=len(calls))
    while abs(outer-inner) > .1:
        t = (inner + outer) / 2
        if separation(t) <= 0:
            inner = t
        else:
            outer = t
    crossing = (inner + outer)/2
    detail.update(crossing_s=round(crossing, 4), evaluations=len(calls))
    if not 0 <= crossing < 86400:
        return None, dict(**detail, status="outside_day")
    instant = datetime.fromisoformat(inp["day"]) + timedelta(seconds=min(86399, round(crossing)))
    return instant.isoformat(timespec="seconds") + "Z", dict(**detail, status="root")
