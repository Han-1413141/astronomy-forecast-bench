"""本模块只接收单道盲题。不访问密钥或归档。"""
from datetime import datetime, timedelta
from decimal import Decimal

from .files import digest


def predict(q, method):
    ident = q["id"]
    inp = q["input"]
    log = []
    if method == "abstain":
        return dict(id=ident, abstain=True), log
    if q["task"] == "koyomi":
        from .jpcalendar import solstice_month
        if method == "science":
            value, detail = solstice_month(inp["year"])
            log.append(dict(tool="astronomy_engine/2.1.19", input=inp, result=detail))
        elif method == "coin":
            value = f'{inp["year"]:04d}-12-16'
            log.append(dict(tool="fixed_julian_day", input=inp, result=value))
        else:
            raise ValueError("古历参照仅支持 science、coin 和 abstain")
        return dict(id=ident, date=value), log
    if q["task"] == "annals":
        if method == "science":
            from .annals import predict as calendar
            value, detail = calendar(inp)
            log.append(dict(tool="historical_local_eclipse", input=inp, result=detail))
        elif method == "coin":
            value = int(digest("annals/" + ident)[0], 16) < 8
        else:
            value = method == "positive"
        return dict(id=ident, seen=value), log
    if q["task"] == "crescent":
        if method == "science":
            from .sky import moon_at_horizon, visibility
            g = moon_at_horizon(inp["date"], inp["latitude"], inp["longitude"], inp["session"] == "morning")
            value = visibility(g, inp["target"] == "any_visual", inp["session"]=="morning")
            log.append(dict(tool="astronomy_engine/2.1.19", input=inp, result=g))
            if value is None:
                return dict(id=ident, abstain=True), log
        elif method == "coin":
            value = int(digest("fixed_coin|" + ident)[0], 16) < 8
        else:
            value = method == "positive"
        return dict(id=ident, seen=value), log
    if q["task"] == "kepler_eb":
        start = Decimal(str(inp["start"]))
        period = Decimal(str(inp["period"]))
        if method == "science":
            origin = Decimal(str(inp["epoch"]))
            number = int((start-origin)//period) + 1
            mid = origin + number*period
            log.append(dict(tool="first_period_after", input=inp, cycle=number, result=str(mid)))
        elif method == "coin":
            mid = start + period/2
            log.append(dict(tool="fixed_half_period", input=inp, result=str(mid)))
        else:
            return dict(id=ident, abstain=True), log
        return dict(id=ident, mid=float(mid)), log
    if q["task"] in ("transit", "binary"):
        if method == "science":
            mid = Decimal(str(inp["epoch"])) + inp["cycle"] * Decimal(str(inp["period"]))
            log.append(dict(tool="linear", input=inp, result=str(mid)))
            return dict(id=ident, mid=float(mid)), log
        if method == "coin":
            mid = inp["epoch"] + inp["cycle"] * inp["period"]
            # 固定相位对照，故意丢弃日内时刻。
            return dict(id=ident, mid=float(int(mid)) + 0.5), log
        return dict(id=ident, abstain=True), log
    if q["task"]=="satellites":
        if method in ("science", "alternative"):
            from .satellite_almanac import predict as forecast
            instant, detail = forecast(inp, alternate=method=="alternative")
            label = "jovian_geometry" if inp["planet"]=="Jupiter" else "published_pre_event_tables"
            log.append(dict(tool=label,input=inp,result=detail))
            if instant:
                return dict(id=ident,utc=instant),log
        elif method=="coin":
            return dict(id=ident,utc=inp["day"]+"T12:00:00Z"),log
        return dict(id=ident,abstain=True),log
    if q["task"] == "mutual":
        if method == "science":
            from .jovian import predict as jovian
            instant,detail=jovian(inp)
            log.append(dict(tool="astronomy_engine/jovian_geometry",input=inp,result=detail))
            if instant:
                return dict(id=ident,utc=instant),log
        elif method=="coin":
            return dict(id=ident,utc=inp["day"]+"T12:00:00Z"),log
        return dict(id=ident,abstain=True),log
    if q["task"] == "occultation":
        if method == "science":
            from .contact import predict_contact
            instant, detail = predict_contact(inp)
            log.append(dict(tool="astronomy_engine/spherical_limb", input=inp, result=detail))
            if instant:
                return dict(id=ident, utc=instant), log
        elif method == "coin":
            return dict(id=ident, utc=inp["day"]+"T12:00:00Z"), log
        return dict(id=ident, abstain=True), log
    if q["task"] == "asteroid":
        if method in ("network", "science"):
            from . import shadow
            solver = shadow.network if method == "network" else shadow.predict
            sites, detail = solver(inp)
            tool = "latitude_median" if method == "network" else "encke_eight_planets"
            log.append(dict(tool=tool, input=inp, result=detail))
            if sites is None:
                return dict(id=ident, abstain=True), log
        else:
            sites = sorted(s["code"] for s in inp["stations"] if method=="positive" or
                           (method=="coin" and int(digest("station|"+s["code"])[0],16) < 8))
        return dict(id=ident, seen_sites=sites), log
    if q["task"] == "chronicle":
        total = []
        for site in inp["stations"]:
            if method == "science":
                from .history import classify
                result, detail = classify(inp["jdn"], site)
                log.append(dict(tool="historical_spheres", site=site, jdn=inp["jdn"], result=detail))
            else:
                result = method=="positive" or (method=="coin" and int(digest(site["code"])[0],16)<8)
            if result:
                total.append(site["code"])
        return dict(id=ident,total=sorted(total)), log
    if q["task"] == "eclipse":
        maxima = {}
        if method == "science":
            from .sky import astro
            event = astro.Time.Parse(inp["date"])
            for site in inp["stations"]:
                observer = astro.Observer(site["lat"], site["lon"], site["height_m"])
                local = astro.SearchLocalSolarEclipse(event.AddDays(-1), observer)
                t = local.peak.time
                sun = astro.Equator(astro.Body.Sun, t, observer, True, True)
                alt = astro.Horizon(t, observer, sun.ra, sun.dec, astro.Refraction.Airless).altitude
                log.append(dict(tool="astronomy_engine.local_solar_eclipse", site=site,
                                after=str(event.AddDays(-1)), peak=str(t), airless_deg=alt))
                if -1 <= t.ut - event.ut < 2 and alt > 0:
                    maxima[site["code"]] = t.Utc().isoformat(timespec="seconds")
        elif method in ("positive", "coin"):
            for station in inp["stations"]:
                if method == "positive" or int(digest(station["code"])[0], 16) < 4:
                    solar_noon = datetime.fromisoformat(inp["date"]) + timedelta(hours=12-station["lon"]/15)
                    maxima[station["code"]] = solar_noon.isoformat(timespec="seconds")
        return dict(id=ident, maxima=maxima), log
    raise ValueError(q["task"])
