"""Check one side-view serve using calibrated world rays. See references/serve-rays.md."""
import argparse
import json
import math
from fractions import Fraction
from pathlib import Path
from statistics import median
from estimate_serve import estimate_kmh

def require(ok, msg):
    if not ok:
        raise ValueError(msg)

def vec(v):
    x, down, z = map(float, v)
    require(all(map(math.isfinite,(x,down,z))) and math.hypot(x,z)>0, 'Invalid ray')
    return x, down, z

def percentile(values, p):
    v = sorted(values)
    n = (len(v)-1)*p
    return v[int(n)]+(v[math.ceil(n)]-v[int(n)])*(n-int(n))

def check(data):
    cx, height, cz = map(float, data['camera'])
    fps = float(Fraction(str(data['fps'])))
    k = float(data['drag'])
    radius = float(data.get('radius_m',.033))
    require(all(map(math.isfinite,(cx,height,cz,fps,k,radius))) and height>radius>0 and fps>0 and k>=0, 'Invalid camera, fps, radius or drag')
    def floor(ray, h=0):
        x,y,z = vec(ray)
        require(y>0, 'Ground point must be below horizon')
        t = (height-h)/y
        return cx+t*x, cz+t*z
    def contact(x0):
        x,y,z = vec(samples[0][1:])
        require(abs(x)>1e-9 and (x0-cx)/x>0, 'Invalid contact plane')
        t = (x0-cx)/x
        return (x0,cz+t*z), height-t*y
    limits = [data[k] for k in ('height_tol_m','max_p50_mrad','max_p85_mrad','max_span_kmh')]
    lo,hi = data['hit_height_limits']
    require(all(math.isfinite(x) and x>0 for x in limits) and
            0<lo<hi<math.inf and 0<data['min_coverage']<=1 and limits[1]<=limits[2],
            'Invalid validation thresholds')
    samples = data['samples']
    frames = [s[0] for s in samples]
    require(len(samples)>=3 and all(type(f) is int for f in frames) and sorted(set(frames))==frames, 'Use ordered source frames')
    n = frames[-1]-frames[0]
    x0 = float(data['hit_x'])
    dx = float(data['hit_uncertainty_m'])
    require(n>1 and dx>0 and math.isfinite(dx), 'Invalid span or uncertainty')
    require(math.isfinite(x0), 'Invalid hit plane')
    start,h = contact(x0)
    end = floor(samples[-1][1:],radius)
    dist = math.dist(start,end)
    speed = estimate_kmh(dist,n/fps,k)
    variants = [floor(v,radius) for v in data['bounce_limits']]
    require(len(set(variants))>=2, 'Vary measured landing position')
    bounds = [estimate_kmh(math.dist(contact(x)[0],b),(n+dt)/fps,k)
              for b in variants+[end] for dt in (-1,1) for x in (x0-dx,x0,x0+dx)]
    heights = []
    for feet,head in data['standing']:
        px,pz = floor(feet)
        u,v,w = vec(head)
        t = ((px-cx)*u+(pz-cz)*w)/(u*u+w*w)
        require(t>0, 'Inconsistent standing reference')
        heights.append(height-v*t)
    ref = float(data['height_m'])
    require(len(heights)>=1 and math.isfinite(ref) and ref>0,'Provide a verified standing reference')
    errors = []
    for frame,u,v,w in samples[1:-1]:
        vec((u,v,w))
        tau = (frame-frames[0])/n
        s = math.log1p(math.expm1(k*dist)*tau)/(k*dist) if k else tau
        x,z = (a+s*(b-a) for a,b in zip(start,end))
        angle = math.atan2(x-cx,z-cz)-math.atan2(u,w)
        errors.append(abs(math.remainder(angle,2*math.pi))*1000)
    p50,p85 = percentile(errors,.5),percentile(errors,.85)
    flags = []
    if max(abs(ref-hh) for hh in heights)>data['height_tol_m']: flags.append('standing_scale')
    if p50>data['max_p50_mrad'] or p85>data['max_p85_mrad']: flags.append('flight_bearing')
    if len(samples)/(n+1)<data['min_coverage']: flags.append('coverage')
    if not data['hit_height_limits'][0]<=h<=data['hit_height_limits'][1]: flags.append('contact_height')
    if max(bounds)-min(bounds)>data['max_span_kmh']: flags.append('sensitivity')
    return dict(frames=n,distance_m=dist,hit_height_m=h,standing_m=heights,
                height_median_m=median(heights),bearing_mrad=[p50,p85],flags=flags,
                mean_horizontal_kmh=estimate_kmh(dist,n/fps,0),model_kmh=speed,
                sensitivity_kmh=[min(bounds),max(bounds)],
                display_est_kmh=None if flags or not k else math.floor(speed+.5))

if __name__=='__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('plan',type=Path)
    args = parser.parse_args()
    try:
        print(json.dumps(check(json.loads(args.plan.read_text(encoding='utf-8'))),indent=2,allow_nan=False))
    except (ValueError,TypeError,KeyError,OSError,OverflowError,ZeroDivisionError,IndexError) as exc:
        parser.error(str(exc))
