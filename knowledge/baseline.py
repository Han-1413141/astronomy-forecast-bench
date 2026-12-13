"""只读盲题的计算器。词法规则选公式，无题号、来源、题库或答案访问。"""
import math
import re
from datetime import datetime

from astrobench.files import digest


def solar_day_count(turns):
    return turns - 1


def minute_hms(s):
    t=datetime.strptime(s,"%H:%M:%S")
    return (t.hour*60+t.minute)*60+t.second


def calculate(q):
    text=q["prompt"].split("只交 JSON")[0].replace("−","-")
    if q["format"] not in ("number","vector","text"):
        return None
    from .calculations import solve
    extra=solve(text)
    if extra:
        return extra
    numbers=[float(x) for x in re.findall(r"[+-]?\d+(?:\.\d+)?",text)]
    stamps=re.findall(r"\d\d:\d\d:\d\d",text)
    if "完整儒略日 JD" in text and "格里历" in text and "UT1" in text:
        y,m,d,hh,mm=[int(x) for x in numbers[:5]]
        dt=datetime(y,m,d,hh,mm)
        days=(dt-datetime(2000,1,1,12)).total_seconds()/86400
        return "gregorian_jd",2451545.0+days
    if "改正儒略日 MJD" in text and "JD 为" in text:
        return "JD_to_MJD",numbers[0]-2400000.5
    if "公元前" in text and "带符号的年号" in text:
        n=re.search(r"公元前\s*(\d+)\s*年",text)
        return "historical_to_astronomical",1-int(n[1])
    if "黄金数" in text and "公元" in text:
        y=int(re.search(r"公元\s*(\d+)\s*年",text)[1])
        return "metonic",y%19+1
    if "最少经过几年" in text and "周期" in text and len(numbers)==3:
        return "cycle_lcm",math.lcm(*map(int,numbers))
    if "中央经线" in text and "地方平太阳正午" in text:
        east,arcmin,zone=numbers
        return "mean_noon",720+4*(zone-east-arcmin/60)
    if "视减平" in text and "分钟" in text and len(numbers)==4:
        h1,m1,h2,m2=numbers
        return "equation_time",60*(h1-h2)+m1-m2
    if "地方时角" in text and "视恒星时" in text and "视赤经" in text:
        gast,ra,longitude=numbers[:3]
        if "西经" in text:
            longitude*=-1
        return "hour_angle",((gast-ra)*15+longitude+180)%360-180
    if "几何高度" in text and "赤纬" in text and "纬" in text and len(numbers)>=2:
        phi,dec=numbers[:2]
        if "南纬" in text.split("赤纬")[0]:
            phi=-abs(phi)
        if "南纬" in text.split("赤纬")[-1]:
            dec=-abs(dec)
        if "上中天" in text:
            return "upper_transit",90-abs(phi-dec)
        if "下中天" in text:
            return "lower_transit",abs(phi+dec)-90
        if "地方时角" in text and len(numbers)==3:
            p,d,h=map(math.radians,(phi,dec,numbers[2]))
            value=math.sin(d)*math.sin(p)+math.cos(p)*math.cos(d)*math.cos(h)
            return "equatorial_to_horizon",math.degrees(math.asin(value))
    if "海天线" in text and "地球" in text and "千米" in text and len(numbers)==2:
        r,height=numbers
        return "horizon_dip",math.degrees(math.acos(r/(r+height)))
    if "全食阶段" in text and len(stamps)==4:
        return "C3_minus_C2",(minute_hms(stamps[2])-minute_hms(stamps[1]))%86400
    if "年周视差" in text and "毫角秒" in text and "秒差距" in text and len(numbers)==1:
        return "parallax_to_pc",1000/numbers[0]
    if "视差区间" in text and "毫角秒" in text and "pc" in text and len(numbers)==2:
        return "parallax_interval",sorted(1000/x for x in numbers)
    if "两星" in text and "pc" in text and "角距" in text:
        a,b,theta=numbers
        return "cosine_law",math.sqrt(a*a+b*b-2*a*b*math.cos(math.radians(theta)))
    if "基线" in text and "球半径" in text and "半径夹角" in text:
        theta,r=numbers
        return "spherical_chord",2*r*math.sin(math.radians(theta/2))
    if "沿" in text and "纬圈" in text and "经度改变" in text and len(numbers)==3:
        r,phi,dlon=numbers
        return "parallel_arc",r*math.cos(math.radians(phi))*math.radians(dlon)
    if "相对遥远恒星转" in text and "顺向自转" in text and len(numbers)==1:
        return "prograde_synodic",solar_day_count(numbers[0])
    if "同心" in text and "面积百分数" in text:
        return "disc_fraction",round(100*numbers[0]**2,10)
    if "角秒" in text and "每年" in text and "约需多少年" in text:
        return "angular_drift",3600*numbers[1]/numbers[0]
    if "角速度" in text and "山脊" in text:
        speed,theta,alt=numbers
        return "normal_velocity",60*alt/(speed*math.sin(math.radians(theta)))
    if "秒" in text and "光行时" in text and "往返" in text:
        return "roundtrip",numbers[0]*2*numbers[-1]
    if "太阳日" in text and "东为正" in text and "自转" in text:
        return "rotation_shift",-numbers[0]*numbers[1]
    if "地球赤道半径" in text and "γ 的绝对值" in text and len(numbers)==2:
        return "axis_distance",numbers[0]*numbers[1]
    return None


def predict(question,method):
    qid=question["id"]
    if method=="rules":
        solved=calculate(question)
        if solved:
            name,result=solved
            return dict(id=qid,answer=result),[dict(tool=name, input=question["prompt"], result=result)]
    if method in ("random","first") and question["format"]=="letter":
        # 固定随机对照只在有四个选项时猜测，不看答案及出卷顺序。
        index=int(digest("random_choice_2026/"+qid)[:12],16)%4 if method=="random" else 0
        return dict(id=qid,answer="ABCD"[index]),[]
    return dict(id=qid,abstain=True),[]
