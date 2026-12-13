"""球形日月与站心视位置计算。只适用于历史回算对照。"""
from math import asin, degrees
from .sky import astro, AU_KM


def classify(jdn, site):
    point=astro.Observer(site["lat"],site["lon"],0)
    base=astro.Time(jdn-2451545.0)
    cache={}

    def margin(hour):
        if hour in cache:
            return cache[hour][0]
        t=base.AddDays(hour/24)
        sun=astro.Equator(astro.Body.Sun,t,point,True,True)
        moon=astro.Equator(astro.Body.Moon,t,point,True,True)
        hs=astro.Horizon(t,point,sun.ra,sun.dec,astro.Refraction.Airless).altitude
        rs=degrees(asin(695700/(sun.dist*AU_KM)))
        rm=degrees(asin(1737.4/(moon.dist*AU_KM)))
        sep=astro.AngleBetween(sun.vec,moon.vec)
        # 以上缘可见为准。临近地平线处同时要求至少部分太阳本可在地平线上方。
        value=max(sep+rs-rm,-(hs+rs+34/60))
        cache[hour]=(value, hs, rm-rs, sep)
        return value

    approximate=min(range(-23,24),key=margin)
    a,b=approximate-1.2,approximate+1.2
    for _ in range(30):
        left=(2*a+b)/3
        right=(a+2*b)/3
        if margin(left) <= margin(right):
            b=right
        else:
            a=left
    peak=(a+b)/2
    value=margin(peak)
    _, altitude, surplus, sep=cache[peak]
    return value<=0,dict(hours_from_UT_noon=round(peak,5),airless_deg=round(altitude,4),
                         radius_difference_arcsec=round(surplus*3600,3),
                         centre_distance_arcsec=round(sep*3600,3),
                         margin_arcsec=round(value*3600,3),calls=len(cache),
                         modeled_delta_t_s=round((base.tt-base.ut)*86400,3))
