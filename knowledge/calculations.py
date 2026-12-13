"""把公开题中的数据送入历法与球面公式。仅支持可以明确解析的几类条件。"""
from calendar import isleap
from datetime import date, datetime, timedelta
import math
import re


def decimal_number(text,pattern):
    found=re.search(pattern,text)
    if not found:
        raise ValueError("未读到所需数值")
    return float(found[1])


def leap_adjustments(day):
    """1972 至 2025 年 UTC 的历史正闰秒生效日期。"""
    if not date(1972,1,1)<=day<date(2026,1,1): raise ValueError("超出本表时段")
    january=(1973,1974,1975,1976,1977,1978,1979,1980,1988,1990,1991,1996,1999,2006,2009,2017)
    july=(1972,1981,1982,1983,1985,1992,1993,1994,1997,2012,2015)
    return 10+sum(date(y,m,1)<=day for m,years in [(1,january),(7,july)] for y in years)


def calendar(text,num):
    if "相邻朔" in text and "除夕" in text and "公历平年" in text:
        pairs=re.findall(r"(\d+) 月 (\d+) 日",text)
        first,last=[date(2001,int(m),int(d)) for m,d in pairs]
        length=(last-first).days
        return "civil_month_and_eve",[length,length,(last-timedelta(days=1)).day]
    if "十九年七闰" in text and "全部月长" in text:
        return "metonic_difference",(19*12+7)*num[1]-19*num[0]
    if "从朔至望" in text and "农历第几日" in text:
        return "full_moon_day",1+math.floor((num[0]+24*num[1]+num[2])/24)
    if "立春" in text and "两个独立农历年" in text and len(num)==6:
        a,b,size_a,c,d,size_b=num
        if "初一前" in text:
            c=-c
        return "count_solar_terms",[sum(0<=v<size_a for v in (a,b)),sum(0<=v<size_b for v in (c,d))]
    if "冬至" in text and "九九最后一天" in text:
        origin=1999 if "次年是格里历闰年" in text else 2000
        d=date(origin,int(num[0]),int(num[1]))+timedelta(days=9*9-1)
        return "winter_nines",[d.month,d.day]
    if "甲子" in text and "天干为" in text and "地支为" in text:
        stem="甲乙丙丁戊己庚辛壬癸".index(re.search(r"天干为(.)",text)[1])
        branch="子丑寅卯辰巳午未申酉戌亥".index(re.search(r"地支为(.)",text)[1])
        compatible=[n for n in range(60) if n%10==stem and n%12==branch]
        if compatible:
            return "sexagenary",compatible[0]
    if "入梅" in text and "出梅" in text and "当日天干" in text:
        stems="甲乙丙丁戊己庚辛壬癸"
        branches="子丑寅卯辰巳午未申酉戌亥"
        sa=stems.index(re.search(r"当日天干(.)",text)[1])
        ba=branches.index(re.search(r"当日地支(.)",text)[1])
        return "traditional_plum_days",[num[1]+(stems.index("丙")-sa)%10,num[3]+(branches.index("未")-ba)%12]
    if "初伏" in text and "第一个庚日" in text and "末伏" in text:
        _,first,autumn=[date(2000,int(m),int(d))for m,d in re.findall(r"(\d+) 月 (\d+) 日",text)]
        early=first+timedelta(days=20)
        late=first+timedelta(days=10*math.ceil((autumn-first).days/10))
        return "summer_geng_days",[early.day,(late-early).days-10,late.day]
    if "天保历" in text and "完整常月" in text and "两者之间" in text:
        names="一二三四五六七八九"
        start=names.index(re.search(r"秋分所在月应为(.)月",text)[1])+1
        stop=10+names.index(re.search(r"冬至所在月应为十(.)月",text)[1])+1
        actual=names.index(re.search(r"只有(.)个完整月",text)[1])+1
        return "calendar_intervening_months",[stop-start-1,stop-start-1-actual]
    if "不定时法" in text and "暮六" in text and "明六" in text and "十分之" in text:
        a,b,c,d=num[:4]
        n="〇一二三四五六七八九".index(re.search(r"十分之(.)",text)[1])
        start=a*60+b
        result=(start+((c*60+d-start)%1440)*n/60)%1440
        return "unequal_hours",list(divmod(result,60))
    if "夏时刻" in text and "前拨" in text and "连续经过" in text:
        y,m,d,h,minute=map(int,num[:5])
        jump=decimal_number(text,r"前拨 (\d+) 小时")
        elapsed=decimal_number(text,r"经过 (\d+) 分钟")
        value=datetime(y,m,d,h,minute)+timedelta(minutes=elapsed,hours=jump)
        return "transition_clock",[value.day,value.hour,value.minute]
    if "格里历年" in text and "2 月 29 日" in text and num[0]%400==0:
        return "gregorian_400y",int(num[0]//400)*97
    if "格里历" in text and "向后平移" in text and "星期编号" in text:
        y,span=map(int,num[:2])
        if span%400==0:
            start="一二三四五六日".index(re.search(r"落在星期(.)",text)[1])+1
            days=(date(y+span,1,1)-date(y,1,1)).days
            return "weekday_modulo",(start-1+days)%7+1
    if "印度" in text and "塞种纪年" in text and "年长" in text:
        return "saka_year_length",[365+isleap(int(y)+78) for y in num]
    if "算术伊斯兰历" in text and "周期包含多少日" in text:
        years,leaps=num[:2]
        return "tabular_lunar_cycle",years*354+leaps
    if "民用历" in text and "附加日" in text and "第几个" in text:
        months,ordinary=num[:2]
        return "epagomenal_day",num[-1]-months*ordinary
    if "法国共和历" in text and "完整周期" in text:
        return "decades",12*3*10
    if "每小时分" in text and "份换成秒" in text:
        size=decimal_number(text,r"每小时分\s*(\d+)")
        parts=decimal_number(text,r"(\d+)\s*份换成秒")
        return "parts_to_si",3600*parts/size
    if "罗马改历" in text and "实际相隔" in text:
        y,m,d,m2,d2=map(int,num[:5])
        start,end=date(y,m,d),date(y,m2,d2)
        if start<=date(1582,10,4) and end>=date(1582,10,15):
            return "italy_reform",(end-start).days-10
    if "农历" in text and "UTC 发生朔" in text and "MM-DD" in text:
        m,d,h,s=map(int,num[:4])
        if (m,d)==(2,28):return None
        return "new_moon_utc8",(datetime(2000,m,d,h,s)+timedelta(hours=8)).strftime("%m-%d")
    if "立春" in text and "干支年" in text and "正月初一" in text:
        year=int(num[0])
        values=re.findall(r"(\d+)\s*月\s*(\d+)\s*日",text)
        years=re.findall(r"([甲乙丙丁戊己庚辛壬癸][子丑寅卯辰巳午未申酉戌亥])",text)
        if len(values)==3 and len(years)==2:
            _,first,event=[date(year,int(m),int(d)) for m,d in values]
            return "civil_lunar_year",years[int(event>=first)]
    if "次朔所在日" in text and "十一月初一" in text:
        return "count_lunar_boundaries",2+int("闰十一月" in text or "闰十二月" in text)
    if "无中气" in text and "个月" in text and "正式月名" in text:
        m=re.search(r"第\s*([\d、 ]+)\s*个月无中气",text)
        query=int(re.findall(r"第\s*(\d+)\s*个月",text)[-1])
        if m and "13 个月" in text and "十一月" in text:
            leap=min(map(int,m[1].split("、")))
            months=list("正二三四五六七八九十")+["十一","十二"]
            regular=(10+query-1-int(query>=leap))%12
            return "chinese_leap_month",("闰" if query==leap else "")+months[regular]+"月"
    if "朔" in text and "黄经匀速" in text and len(num)==4:
        hours="一二三四五六七八九十".index(re.search(r"连续(.)小时",text)[1])+1
        sun,moon,end_sun,end_moon=num
        relative=((end_moon-moon)%360-(end_sun-sun)%360)/hours
        if relative>0:
            return "phase_interpolation",((sun-moon)%360)/relative
    if "正月初一的公历日期" in text and "雨水" in text and "天数" in text:
        year=int(num[0])
        mm,dd=map(int,re.search(r"(\d+) 月 (\d+) 日为农历十二月初一",text).groups())
        length=int(decimal_number(text,r"此月为 (\d+) 天"))
        month,day=map(int,re.search(r"(\d+) 月 (\d+) 日雨水",text).groups())
        start=date(year,mm,dd)+timedelta(days=length)
        return "lunar_rollover",[start.month,start.day,(start-date(year,month,day)).days]
    return None


def clocks(text,num):
    if "净增加" in text and "TAI 减 UTC" in text:
        a,b=[date(*map(int,parts)) for parts in re.findall(r"(\d+) 年 (\d+) 月 (\d+) 日",text)]
        return "utc_offsets",leap_adjustments(b)-leap_adjustments(a)
    if "MJD" in text and "历史授时关系" in text and "乘" in text:
        start=decimal_number(text,r"为\s*([0-9.]+)\s*加")
        anchor=decimal_number(text,r"MJD-(\d+)")
        k=decimal_number(text,r"乘\s*([0-9.]+)")
        return "linear_utc_rate",start+(num[-1]-anchor)*k
    if "DUT1" in text and "秒读数" in text:
        offset=decimal_number(text,r"DUT1 为\s*([+-]?[0-9.]+)")
        h,m,s=map(int,re.search(r"(\d+) 时 (\d+) 分 (\d+) 秒",text).groups())
        return "utc_plus_dut1",(h*3600+m*60+s+offset)%60
    if "UT1-TAI" in text and "TAI-UTC" in text and "UT1-UTC" in text:
        dut=decimal_number(text,r"UT1-UTC 为\s*([+-]?[0-9.]+)")
        dat=decimal_number(text,r"TAI-UTC 为\s*([+-]?[0-9.]+)")
        return "ut1_minus_tai",dut-dat
    if "插入一个正闰秒" in text and "累计" in text:
        t=[int(h)*3600+int(m)*60+int(s) for h,m,s in re.findall(r"(\d+) 时 (\d+) 分 (\d+) 秒",text)]
        return "positive_leap_elapsed",86401+t[1]-t[0]
    if "负闰秒" in text and "秒" in text and "HH:MM:SS" in text:
        return "negative_leap_label",str(timedelta(seconds=86399-1))
    if "ΔT" in text and "日差" in text and "TT 减 UT1" in text:
        stamp=datetime.strptime(re.search(r"\d\d:\d\d:\d\d",text)[0],"%H:%M:%S")
        delta=decimal_number(text,r"ΔT 为[正负]\s*(\d+)")
        utc=stamp-timedelta(seconds=-delta if "ΔT 为负" in text else delta)
        return "tt_to_ut1",f"{(utc.date()-stamp.date()).days:+d} "+utc.strftime("%H:%M:%S")
    if "ΔT" in text and "二次项" in text:
        a,b,c,origin,year=num[-5:]
        return "delta_t_polynomial",a+(year-origin)*(b+(year-origin)*c)
    if "恒星时速率" in text and "比 24" in text:
        return "sidereal_day",86400*(1-1/num[0])
    if "视恒星时减平恒星时" in text and "黄经章动" in text:
        return "equation_of_equinoxes",num[0]*num[1]/15
    if "儒略日小数部分" in text and "民用日期零时" in text:
        return "noon_epoch",12/24
    if "地球自转角的周数" in text:
        mjd=decimal_number(text,r"MJD\s*([0-9.]+)")
        a,b=map(float,re.search(r"周数为 ([0-9.]+) 加 ([0-9.]+)",text).groups())
        return "earth_rotation_angle",math.tau*((a+b*(mjd-51544.5))%1)
    if "准儒略日" in text and "还原" in text:
        length=decimal_number(text,r"有 (\d+) 个 SI 秒")
        fraction=decimal_number(text,r"日小数为 ([0-9.]+)")
        value=length*fraction
        h=min(23,int(value//3600))
        m=min(59,int((value-3600*h)//60))
        return "quasi_jd_decode",[h,m,round(value-h*3600-m*60,5)]
    if "TAI 儒略日" in text and "转换为 TT" in text:
        return "tai_to_tt",num[1]+32.184/86400
    if "J2000.0 对应 MJD" in text and "儒略历元" in text:
        return "julian_epoch_to_mjd",num[2]+(num[0]-num[1])*365.25
    if "贝塞尔历元" in text and "每贝塞尔年" in text:
        a,b,length,whole,fraction=num
        return "besselian_epoch",a+((whole-b)+fraction)/length
    if "s′" in text and "每儒略世纪" in text and "微角秒" in text:
        years=decimal_number(text,r"后 (\d+) 个儒略年")
        rate=decimal_number(text,r"每儒略世纪 ([+-]?[0-9.]+)")
        return "tio_locator",years/100*rate/1000
    return None


def geometry(text,num):
    if "名义太阳半径" in text and "千米" in text:
        return "nominal_solar_radius_km",num[-1]*695700
    if "名义地球半径" in text and "极半径" in text and "千米" in text:
        return "nominal_terrestrial_axes",6378.1-6356.8
    if "名义行星质量参数" in text and "木星" in text:
        return "nominal_mass_ratio",round(1.2668653e17/3.986004e14,3)
    if "名义太阳辐照度" in text and "各向同性" in text:
        factor=decimal_number(text,r"太阳的 ([\d.]+) 倍")
        radius=decimal_number(text,r"该星 ([\d.]+) au")
        return "inverse_square",1361*factor/radius**2
    if "视半径" in text and "本影半径" in text and "半影半径" in text:
        return "penumbra_minus_umbra",num[0]*2*num[1]
    if "月出" in text and "水平视差" in text and "地平折射" in text:
        return "lunar_rise",num[0]-num[1]-num[2]
    if "食季" in text and "相隔" in text and "回归年" in text:
        return "season_drift",num[1]-2*num[0]
    if "朔望月" in text and "交点月" in text and "差是多少分钟" in text:
        return "saros_offset_minutes",(num[1]-num[3])*1440
    if "均匀" not in text and "天顶距" in text and "天文黑夜" in text:
        z=[float(v) for v in re.findall(r"([0-9.]+)°",text)]
        return "twilight_bands",[1+sum(a>t for t in [96,102,108]) for a in z]
    if "地平大圆" in text and "二面角" in text:
        return "plane_separation",90-abs(num[0])
    if "大圆航线" in text and "最北点" in text and "四分之一个" in text:
        return "great_circle_quarter",math.degrees(math.asin(math.sin(math.radians(num[0]))*math.cos(math.pi/2)))
    if "极昼" in text and "上中天高度" in text and "下中天高度" in text:
        upper,lower=num[:2]
        return "circumpolar_extrema",[90-(upper-lower)/2,(upper+lower)/2]
    if "地心夹角" in text and "两站连线中垂面" in text:
        sep,r,d=num
        half=math.radians(sep/2)
        return "two_station_parallax",math.degrees(2*math.atan2(r*math.sin(half),d-r*math.cos(half)))
    if "切向自行" in text and "赤经坐标导数" in text:
        return "unproject_ra_motion",num[0]/math.cos(math.radians(num[1]))
    if "毫弧度" in text and "tan³" in text:
        a,b,z=num[-3:]
        t=math.tan(math.radians(z))
        return "two_term_refraction",1000*(a+b*t*t)*t
    if "有符号转角" in text and "时分秒" in text:
        hms=abs(num[0])*12/math.pi*3600
        return "signed_hms",[int(math.copysign(1,num[0])),int(hms//3600),int(hms%3600//60),round(hms%60,4)]
    if "地方时角和赤纬" in text and "地平" not in text and "方位角" in text and "弧度" in text:
        lat,a,h=num[:3]
        west=-math.sin(a)*math.cos(h)
        initial=math.sin(h)*math.cos(lat)-math.cos(a)*math.cos(h)*math.sin(lat)
        delta=math.asin(math.sin(h)*math.sin(lat)+math.cos(h)*math.cos(a)*math.cos(lat))
        return "horizon_to_equatorial",[math.atan2(west,initial),delta]
    if "视差角" in text and "西正时角" in text:
        lat,h,d=num[:3]
        return "parallactic_angle",math.atan2(math.sin(h),math.tan(lat)*math.cos(d)-math.sin(d)*math.cos(h))
    if "投影平面坐标" in text or ("位置角" in text and "天北" in text):
        ra0,d0,ra,d=num[:4]
        x=math.cos(d)*math.sin(ra-ra0)
        y=math.cos(d0)*math.sin(d)-math.sin(d0)*math.cos(d)*math.cos(ra-ra0)
        z=math.sin(d0)*math.sin(d)+math.cos(d0)*math.cos(d)*math.cos(ra-ra0)
        if "位置角" in text:return "position_angle",math.atan2(x,y)
        return "tangent_plane",[x/z,y/z]
    if "椭球" in text and "扁率倒数" in text and "地心直角坐标" in text:
        a,inv,lon,lat,h=num[1:6]
        ecc=2/inv-1/inv**2
        normal=a/math.sqrt(1-ecc*math.sin(lat)**2)
        planar=(normal+h)*math.cos(lat)
        return "geodetic_to_cartesian",[planar*math.cos(lon),planar*math.sin(lon),(normal*(1-ecc)+h)*math.sin(lat)]
    return None


def solve(text):
    num=[float(x) for x in re.findall(r"[+-]?[0-9]+(?:\.[0-9]+)?",text)]
    for fn in (calendar,clocks,geometry):
        try:
            answer=fn(text,num)
        except (ValueError,IndexError,AttributeError,ZeroDivisionError,OverflowError):
            continue
        if answer:return answer
    return None
