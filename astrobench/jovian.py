"""木卫互食和互掩的几何近似，不读取光变、实测极小值或原档 C−O。"""
from math import sqrt
from datetime import datetime, timedelta

from .sky import astro, AU_KM

MOONS = ("", "io", "europa", "ganymede", "callisto")


def dot(u,v):
    return sum(a*b for a,b in zip(u,v))


def length(x):
    return sqrt(dot(x,x))


def vector(v):
    return (v.x,v.y,v.z)


def add(a,b):
    return tuple(x+y for x,y in zip(a,b))


def difference(a,b):
    return tuple(x-y for x,y in zip(a,b))


def normalized(x):
    norm=length(x)
    return tuple(v/norm for v in x)


def offset(state,delta):
    return (state.x+delta*state.vx,state.y+delta*state.vy,state.z+delta*state.vz)


def closest(observer,t,first,second,shadow):
    # 时刻为地面接收 UTC。用一次迭代求从木星到观测者的光行时。
    earth=add(vector(astro.HelioVector(astro.Body.Earth,t)),vector(astro.ObserverVector(t,observer,False)))
    g=difference(vector(astro.HelioVector(astro.Body.Jupiter,t)),earth)
    epoch=t.AddDays(-length(g)/astro.C_AUDAY)
    jupiter=astro.HelioState(astro.Body.Jupiter,epoch)
    g=difference(vector(jupiter),earth)
    epoch=t.AddDays(-length(g)/astro.C_AUDAY)
    jupiter=astro.HelioState(astro.Body.Jupiter,epoch)
    satellites=astro.JupiterMoons(epoch)
    front,back=getattr(satellites,first),getattr(satellites,second)
    los=normalized(g)
    emission=-dot(vector(back),los)/astro.C_AUDAY
    far=add(offset(jupiter,emission),offset(back,emission))
    if shadow:
        # 入射日光先经过施食星，后到受食星。星间光行时内采用瞬时速度。
        axis=normalized(far)
        crossing=emission-dot(difference(vector(back),vector(front)),axis)/astro.C_AUDAY
    else:
        axis=normalized(difference(far,earth))
        crossing=-dot(vector(front),los)/astro.C_AUDAY
    near=add(offset(jupiter,crossing),offset(front,crossing))
    delta=difference(far,near)
    depth=dot(delta,axis)
    # 施食星必须在相应视线的前方。相反次序的合不作为本题候选。
    if depth<=0:
        return 1e8
    return sqrt(max(0.,dot(delta,delta)-depth**2))*AU_KM


def altitude(body,instant,observer):
    coord=astro.Equator(body,instant,observer,True,True)
    return astro.Horizon(instant,observer,coord.ra,coord.dec,astro.Refraction.Airless).altitude


def refine(center,step,miss):
    a,b=center-step,center+step
    f=(5**.5-1)/2
    x,y=b-f*(b-a),a+f*(b-a)
    while b-a>.2:
        if miss(x)<miss(y):
            b,y=y,x
            x=b-f*(b-a)
        else:
            a,x=x,y
            y=a+f*(b-a)
    return (a+b)/2


def predict(inp):
    origin=astro.Time.Parse(inp["day"])
    observer=astro.Observer(inp["lat"],inp["lon"],0)
    first,second=MOONS[inp["front"]],MOONS[inp["back"]]
    shadow=inp["event"]=="eclipse"
    cache={}
    def miss(second_of_day):
        if second_of_day not in cache:
            cache[second_of_day]=closest(observer,origin.AddDays(second_of_day/86400),
                                        first,second,shadow)
        return cache[second_of_day]
    # 同一对卫星在同一世界日内可能多次合。先把各极小值都算清，再按站址筛选。
    step=900
    candidates=[]
    for t in range(0,86401,step):
        if miss(t)>=1e8 or not miss(t-step)>=miss(t)<miss(t+step):
            continue
        peak=refine(t,step,miss)
        if not 0<=peak<86400 or miss(peak)>20000:
            continue
        instant=origin.AddDays(peak/86400)
        jup=altitude(astro.Body.Jupiter,instant,observer)
        sun=altitude(astro.Body.Sun,instant,observer)
        candidates.append(dict(seconds=round(peak,3),axis_offset_km=round(miss(peak),1),
                          jupiter_deg=round(jup,3),solar_deg=round(sun,3)))
    detail=dict(candidates=candidates,evaluations=len(cache),light_time=True,
                model="JupiterMoons / multi-minimum topocentric geometry")
    visible=[c for c in candidates if c["jupiter_deg"]>-.6]
    if not visible:
        return None,detail
    preferred=min(visible,key=lambda c:(c["solar_deg"]>0,c["axis_offset_km"]))
    peak=preferred["seconds"]
    detail.update(utc_day_seconds=peak,axis_offset_km=preferred["axis_offset_km"])
    instant=datetime.fromisoformat(inp["day"])+timedelta(seconds=min(86399,round(peak)))
    return instant.isoformat(timespec="seconds")+"Z",detail
