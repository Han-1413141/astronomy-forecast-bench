"""用题面轨道、星表和站址预测掩星。独立于观测记录和评分器。"""

from functools import lru_cache
from math import cos, sin, sqrt, radians, pi
from statistics import median

from .sky import astro, AU_KM

K = 0.01720209895
GM_SUN = K * K
LIGHT_DAYS_PER_AU = 499.004783836 / 86400.0
TILT = radians(23.439291111)
PERTURBERS = tuple(
    (body, astro.MassProduct(body))
    for body in (
        astro.Body.Mercury, astro.Body.Venus, astro.Body.EMB, astro.Body.Mars,
        astro.Body.Jupiter, astro.Body.Saturn, astro.Body.Uranus, astro.Body.Neptune,
    )
)


def dot(a, b):
    return a[0]*b[0]+a[1]*b[1]+a[2]*b[2]


def shifted(a, b, h):
    return a[0]+h*b[0], a[1]+h*b[1], a[2]+h*b[2]


def rotate(omega, node, inc):
    """将轨道面内的单位向量转换到 J2000 赤道坐标。"""
    x = cos(node)*cos(omega)-sin(node)*sin(omega)*cos(inc)
    y = sin(node)*cos(omega)+cos(node)*sin(omega)*cos(inc)
    z = sin(omega)*sin(inc)
    return x, y*cos(TILT)-z*sin(TILT), y*sin(TILT)+z*cos(TILT)


class Orbit:
    """高斯引力常数及原编目给出的平均日运动。时间单位日，距离单位 au。"""

    def __init__(self, elements):
        self.epoch = elements["epoch_jd_tt"]-2451545.0
        self.e = elements["e"]
        self.motion = radians(elements["dmotion"])
        self.M = radians(elements["M"])
        a = (K/self.motion)**(2/3)
        w, node, inc = (radians(elements[f]) for f in ("omega", "Node", "i"))
        self.p = tuple(a*v for v in rotate(w, node, inc))
        self.q = tuple(a*sqrt(1-self.e**2)*v for v in rotate(w+pi/2, node, inc))

    def reference(self, tt):
        """无摄动二体位置，忽略整周以保留小数精度。"""
        mean = (self.M+self.motion*(tt-self.epoch)+pi) % (2*pi)-pi
        ecc = mean
        for _ in range(20):
            correction = (ecc-self.e*sin(ecc)-mean)/(1-self.e*cos(ecc))
            ecc -= correction
            if abs(correction) < 1e-13:
                break
        else:
            raise ArithmeticError("偏近点角未收敛")
        x, y = cos(ecc)-self.e, sin(ecc)
        return tuple(x*a+y*b for a,b in zip(self.p,self.q))


def attracting_bodies(tt):
    time = astro.Time.FromTerrestrialTime(tt)
    data = []
    for body, mu in PERTURBERS:
        vec = astro.HelioVector(body,time)
        r2 = vec.x*vec.x+vec.y*vec.y+vec.z*vec.z
        data.append((mu,vec.x,vec.y,vec.z,mu/(r2*sqrt(r2))))
    return tuple(data)


# 整格天体位置与题序无关。缓存只含太阳系扰动天体，不缓存试题和输出。
grid_positions = lru_cache(maxsize=4096)(attracting_bodies)


def acceleration(reference, delta, perturbers):
    """Encke 法。积分相对瞬时二体轨道的偏差，同时扣除各行星对太阳的加速度。"""
    a,b,c = reference
    x,y,z = a+delta[0],b+delta[1],c+delta[2]
    d2 = x*x+y*y+z*z
    d02 = a*a+b*b+c*c
    central = GM_SUN/(d2*sqrt(d2))
    unperturbed = GM_SUN/(d02*sqrt(d02))
    ax,ay,az = a*unperturbed-x*central,b*unperturbed-y*central,c*unperturbed-z*central
    for mu,px,py,pz,indirect in perturbers:
        dx,dy,dz = px-x,py-y,pz-z
        distance2 = dx*dx+dy*dy+dz*dz
        direct = mu/(distance2*sqrt(distance2))
        ax += direct*dx-indirect*px
        ay += direct*dy-indirect*py
        az += direct*dz-indirect*pz
    return ax,ay,az


def correction_at(orbit, tt, step=4.0):
    """四阶 Runge–Kutta 定步长，末步截到当日中午。"""
    t = orbit.epoch
    if tt < t or step <= 0:
        raise ValueError("只支持从给定轨道历元向前预报")
    delta = velocity = (0.0,0.0,0.0)
    ref = orbit.reference(t)
    planets = grid_positions(t)
    while t < tt:
        h = min(tt-t,step)
        mid = t+h/2
        end = t+h
        solver = grid_positions if h == step else attracting_bodies
        ref_mid, ref_end = orbit.reference(mid), orbit.reference(end)
        planets_mid, planets_end = solver(mid), solver(end)
        a1 = acceleration(ref,delta,planets)
        v2 = shifted(velocity,a1,h/2)
        a2 = acceleration(ref_mid,shifted(delta,velocity,h/2),planets_mid)
        v3 = shifted(velocity,a2,h/2)
        a3 = acceleration(ref_mid,shifted(delta,v2,h/2),planets_mid)
        v4 = shifted(velocity,a3,h)
        a4 = acceleration(ref_end,shifted(delta,v3,h),planets_end)
        delta = tuple(delta[i]+h/6*(velocity[i]+2*v2[i]+2*v3[i]+v4[i]) for i in range(3))
        velocity = tuple(velocity[i]+h/6*(a1[i]+2*a2[i]+2*a3[i]+a4[i]) for i in range(3))
        ref,planets,t = ref_end,planets_end,end
    return delta,velocity,acceleration(ref,delta,planets)


def direction(star, tt):
    years = 2000+tt/365.25-star["epoch_jy"]
    dec = radians(star["dec_deg"])
    ra = radians(star["ra_deg"]+star["pm_ra_star"]*years/(3600000*cos(dec)))
    dec += radians(years*star["pm_dec"]/3600000)
    return cos(dec)*cos(ra), cos(dec)*sin(ra), sin(dec)


def radius_km(elements, albedo=0.14):
    return 0.5*1329*10**(-elements["H"]/5)/sqrt(albedo)


def network(inp):
    """只用布站纬度及绝对星等的控制。单站缺乏站间信息，弃答。"""
    sites = inp["stations"]
    if len(sites)<2:
        return None, dict(reason="single_station")
    lat = median(x["lat"] for x in sites)
    radius = radius_km(inp["elements"])
    ids = [s["code"] for s in sites if abs(s["lat"]-lat)*111.2 <= radius]
    return sorted(ids), dict(latitude=lat,radius_km=radius)


def search_site(base, star, orbit, correction, observer):
    """在给定世界日内搜索台站与影轴的最小距离。"""
    noon = base.AddDays(0.5)
    sun = astro.BaryState(astro.Body.Sun,noon)
    sun_v = sun.vx,sun.vy,sun.vz
    delta,velocity,acc = correction
    memo = {}

    def objective(day):
        if day in memo:
            return memo[day][0]
        t = base.AddDays(day)
        earth = astro.HelioVector(astro.Body.Earth,t)
        obs = astro.ObserverVector(t,observer,False)
        origin = earth.x+obs.x, earth.y+obs.y, earth.z+obs.z
        light_time = 0.0
        for _ in range(4):
            dt = t.tt-light_time-noon.tt
            motion = shifted(shifted(delta,velocity,dt),acc,dt*dt/2)
            heliocentric = shifted(orbit.reference(t.tt-light_time),motion,1.0)
            los = shifted(shifted(heliocentric,origin,-1),sun_v,-light_time)
            light_time = LIGHT_DAYS_PER_AU*sqrt(dot(los,los))
        along = dot(los,star)
        offset = shifted(los,star,-along)
        distance = AU_KM*sqrt(dot(offset,offset)) if along>0 else 1e12
        above = dot((obs.x,obs.y,obs.z),star)>0
        memo[day] = distance, above
        return distance

    # 两小时取样给出极小值区间。日界纳入左端，不含次日零点。
    grid = [i/12 for i in range(12)] + [1.0-1e-10]
    values = [objective(d) for d in grid]
    for i,x in enumerate(values):
        if (i and values[i-1] < x) or (i+1<len(grid) and values[i+1] < x):
            continue
        a,b = grid[max(i-1,0)],grid[min(i+1,len(grid)-1)]
        phi = (sqrt(5)-1)/2
        p,q = b-phi*(b-a),a+phi*(b-a)
        for _ in range(31):
            if objective(p)<objective(q):
                b,q = q,p
                p = b-phi*(b-a)
            else:
                a,p = p,q
                q = a+phi*(b-a)
        objective((a+b)/2)
    closest = min(memo,key=lambda x:memo[x][0])
    distance,above = memo[closest]
    return distance, above, round(closest*86400,3)


def predict(inp):
    """以最接近时位于地平上方、距离小于半径为阳性，不拟合当地天气和设备失误。"""
    orbit = Orbit(inp["elements"])
    midnight = astro.Time.Parse(inp["date"])
    epoch = midnight.AddDays(0.5).tt
    star = direction(inp["star"],epoch)
    correction = correction_at(orbit,epoch)
    radius = radius_km(inp["elements"])
    result = []
    diagnostic = dict(radius_km=round(radius,5), step_days=4, sites={})
    for s in inp["stations"]:
        observer = astro.Observer(s["lat"],s["lon"],0)
        distance, above, sec = search_site(midnight, star, orbit, correction, observer)
        diagnostic["sites"][s["code"]] = dict(miss_km=round(distance,3), ut_seconds=sec, above=above)
        if distance <= radius and above:
            result.append(s["code"])
    return sorted(result), diagnostic
