"""儒略历数值化及历史历书参照的现代几何对照，仅接收盲卷中的年度。"""
import math
import re


def julian_number(value, expected_year=None):
    if type(value) is not str or not re.fullmatch(r"[0-9]{4}-[0-9]{2}-[0-9]{2}", value):
        raise ValueError("儒略历日期用四位年 YYYY-MM-DD")
    year, month, day = map(int, value.split("-"))
    if not year or (expected_year is not None and year != expected_year):
        raise ValueError("日期须在题定年内")
    lengths = (31, 29 if year % 4 == 0 else 28, 31, 30, 31, 30, 31, 31, 30, 31, 30, 31)
    if not 1 <= month <= 12 or not 1 <= day <= lengths[month-1]:
        raise ValueError("儒略历月日无效")
    a = (14-month)//12
    m = month + 12*a - 3
    y = year + 4800 - a
    return day + (153*m+2)//5 + 365*y + y//4 - 32083


def julian_date(jdn):
    c = jdn + 32082
    d = (4*c + 3)//1461
    e = c - (1461*d)//4
    m = (5*e + 2)//153
    day = e - (153*m + 2)//5 + 1
    month = m + 3 - 12*(m//10)
    year = d - 4800 + m//10
    return f"{year:04d}-{month:02d}-{day:02d}"


def solstice_month(year, longitude=135.75):
    """取京畿地方平时与冬至同日或此前的最后一个合朔日。"""
    from .sky import astro

    def local_day(t):
        return math.floor(2451545 + t.ut + .5 + longitude/360.)

    winter = astro.Seasons(year).dec_solstice
    winter_day = local_day(winter)
    first = astro.SearchMoonPhase(0., winter.AddDays(-33), 40.)
    second = astro.SearchMoonPhase(0., first.AddDays(20), 15.)
    moons = [local_day(first), local_day(second)]
    if not 29 <= moons[1] - moons[0] <= 30:
        raise ValueError("合朔间隔异常")
    selected = max(n for n in moons if n <= winter_day)
    return julian_date(selected), {
        "longitude_east":longitude, "winter_ut_jd":winter.ut + 2451545,
        "conjunctions_ut_jd":[m.ut+2451545 for m in (first,second)],
        "winter_day_jdn":winter_day, "conjunction_day_jdn":moons,
        "selected_jdn":selected
    }
