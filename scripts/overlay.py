"""Render a silent, transparent ProRes 4444 overlay from reviewed output-frame coordinates."""
import argparse
import ctypes as ct
import json
import math
import subprocess as sp
import tempfile
from fractions import Fraction
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont
from timeline import integer, publish_new, read_plan, require

def segments(plan):
    # Never interpolate over lost detections or connect separate strokes.
    result = {}
    last = -1
    for shot in plan['shots']:
        kind = shot['kind']
        require(kind in ('normal','highlight'), 'Invalid shot kind')
        previous = None
        for t,x,y in shot['points']:
            require(integer(t) and last<t<plan['frames'] and 0<=x<=1 and 0<=y<=1,
                    'Provide sorted, nonoverlapping, visible samples in output coordinates')
            if previous and last+1==t:
                result[t] = (previous,(x,y),kind)
            previous = (x,y)
            last = t
    return result

def validate(plan):
    w,h,n = plan['width'],plan['height'],plan['frames']
    rate = Fraction(plan['fps'])
    require(all(integer(i) and i>0 for i in (w,h,n)) and w%2==h%2==0
            and 0<rate<=240, 'Invalid canvas or rate')
    lines = segments(plan)
    for a,b in hide_ranges(plan):
        # Neither endpoint may be in the hidden region.
        for i in range(a,b+1):
            lines.pop(i,None)
    speed = plan.get('speed')
    if speed is not None:
        a,b,k = speed['in'],speed['out'],speed['kmh']
        require(all(integer(i) for i in (a,b,k)) and a<b<=n and k>0, 'Invalid estimate')
    return lines

# v09. Lengths use the output clock. Thickness uses the final frame height.
REFERENCE_RATE = Fraction(60000, 1001)
WIDTH_SCALE = 1.6
FILL = (222, 255, 85)
RIM = (8, 24, 42)

def timing(plan):
    ratio = Fraction(plan['fps']) / REFERENCE_RATE
    return tuple(max(1, round(k * ratio)) for k in (14, 30, 4, 8))

def hide_ranges(plan):
    last = 0
    for start, stop in plan.get('hide_trails', []):
        require(integer(start) and integer(stop) and last <= start < stop <= plan['frames'],
                'Use sorted, nonoverlapping [start, stop) trail exclusions')
        yield start, stop
        last = stop

def trail_frames(plan, prepared=None):
    """Stream v09 line commands. Width precedes WIDTH_SCALE, opacity is 0..228."""
    lines = validate(plan) if prepared is None else prepared
    normal, highlight, rise, fall = timing(plan)
    w,h,n = plan['width'], plan['height'], plan['frames']
    scale = h / 2280
    masks = iter(plan.get('hide_trails', []))
    block = next(masks, None)
    active = []
    end = -1
    for i in range(n):
        while block and block[1] <= i:
            block = next(masks, None)
        if block and block[0] <= i:
            active.clear()
            yield []
            continue
        if i in lines:
            if i > end:
                start = i - 1
                end = i
                while end+1 in lines:
                    end += 1
            a,b,kind = lines[i]
            cap,base = (highlight,10) if kind == 'highlight' else (normal,6)
            coords = tuple(v*d for p in (a,b) for v,d in zip(p,(w-1,h-1)))
            active.append((i, start, end, cap, base*scale, coords))
        active = [s for s in active if i-s[0] < s[3] and i-s[2] < fall]
        frame = []
        gate = (math.sin(math.pi/2 * (block[0]-i)/fall)**2
                if block and block[0]-i < fall else 1.)
        for t,first,last,cap,width,coords in active:
            remaining = 1 - (i-t)/cap
            # A lost run leaves only its measured tail. A new run grows independently.
            gain = math.sin(math.pi/2 * min(1, (i-first)/rise))**2
            decay = math.cos(math.pi/2 * max(0, i-last)/fall)**2
            opacity = 228 * remaining * decay * gain
            if opacity >= .5:
                frame.append((*coords, width*math.sqrt(remaining), opacity*gate))
        yield frame

def trail_report(plan):
    """Input evidence gaps and output opacity jumps are separate review queues."""
    lines = validate(plan)
    gaps = []
    masks = list(hide_ranges(plan))
    for index, shot in enumerate(plan['shots']):
        pts = shot['points']
        for (t,*_), (u,*_) in zip(pts, pts[1:]):
            if u>t+1 and not any(a<u and b>t+1 for a,b in masks):
                gaps.append([index, t+1, u])
    prev = 0.
    jumps = []
    peak_drop = 0.
    for i,cmd in enumerate(trail_frames(plan, lines)):
        peak = max((line[-1] for line in cmd),default=0.) / 228
        peak_drop = max(peak_drop, prev-peak)
        if prev-peak >= .5:
            jumps.append(i)
        prev = peak
    return dict(gaps=gaps, single_frame_gaps=sum(b-a==1 for _,a,b in gaps),
                max_peak_drop=peak_drop, review_drop_frames=jumps)

_raster = None

def use_raster(path):
    """Only load an explicitly selected, locally built library."""
    global _raster
    if path is None:
        _raster = None
        return
    fn = ct.CDLL(str(Path(path).resolve(strict=True))).trail_mask_v1
    fn.argtypes = [ct.POINTER(ct.c_double)] + [ct.c_int]*5 + [ct.c_double]*2 + [ct.c_void_p]*2
    fn.restype = ct.c_int
    _raster = fn

def _reference(commands, size, x0, y0, scale, core, rim):
    x1,y1 = x0+size[0],y0+size[1]
    softness = max(1., 3.4*scale)
    for x,y,x2,y2,width,op in commands:
        dx,dy = x2-x,y2-y
        inv = 1 / max(dx*dx+dy*dy,.001)
        r = width*WIDTH_SCALE/2
        raw = op/228
        alpha = 255*raw*(.72+.28*raw)
        extent = r + 1.5*scale + softness/2
        left = max(x0, math.floor(min(x,x2)-extent))
        right = min(x1, math.ceil(max(x,x2)+extent)+1)
        for j in range(max(y0,math.floor(min(y,y2)-extent)),min(y1,math.ceil(max(y,y2)+extent)+1)):
            b = j-y
            row = (j-y0)*size[0]-x0
            for i in range(left,right):
                a = i-x
                u = (a*dx+b*dy)*inv
                u = 0 if u<0 else 1 if u>1 else u
                dist = math.hypot(a-u*dx,b-u*dy)
                if dist >= extent:
                    continue
                k = row+i
                edge = min(1.,.5+(r+1.5*scale-dist)/softness)
                rim[k] = max(rim[k],round(alpha*.225*edge))
                if dist < r+.5:
                    core[k] = max(core[k],round(alpha*.895*min(1.,r+.5-dist)))

def paint(pic, commands, background=None):
    """Rasterize a union of subpixel capsules once per layer, avoiding bright knots."""
    if not commands:
        return
    scale = pic.height / 2280
    pad = math.ceil(max(c[4] for c in commands)*WIDTH_SCALE/2 + 3.2*scale + 1)
    if background is not None:
        pad += max(5, math.ceil(pic.height/60))
    x0 = max(0, int(min(min(c[0],c[2]) for c in commands))-pad)
    y0 = max(0, int(min(min(c[1],c[3]) for c in commands))-pad)
    x1 = min(pic.width, int(max(max(c[0],c[2]) for c in commands))+pad+1)
    y1 = min(pic.height, int(max(max(c[1],c[3]) for c in commands))+pad+1)
    size = (x1-x0,y1-y0)
    core = bytearray(size[0]*size[1])
    rim = bytearray(len(core))
    if _raster is None:
        _reference(commands,size,x0,y0,scale,core,rim)
    else:
        require(all(len(c)==6 for c in commands),'Expected six values per trail capsule')
        values = (ct.c_double*(6*len(commands)))(*(v for c in commands for v in c))
        buf = ct.c_ubyte*len(core)
        require(_raster(values,len(commands),x0,y0,*size,scale,WIDTH_SCALE,
                        buf.from_buffer(core),buf.from_buffer(rim)), 'Invalid mask parameters')
    if background is not None:
        from adaptive_trail import layers
        tile = layers(background.crop((x0,y0,x1,y1)), Image.frombytes('L',size,bytes(core)),
                      Image.frombytes('L',size,bytes(rim)),pic.height)
        pic.alpha_composite(tile,dest=(x0,y0))
        return
    for color,mask in ((RIM,rim),(FILL,core)):
        layer = Image.new('RGBA',size,color)
        layer.putalpha(Image.frombytes('L',size,bytes(mask)))
        pic.alpha_composite(layer,dest=(x0,y0))

def frames(plan, prepared=None, background=None):
    lines = validate(plan) if prepared is None else prepared
    w,h,n = plan['width'],plan['height'],plan['frames']
    rate = Fraction(plan['fps'])
    speed = plan.get('speed')
    if speed is not None:
        a,b,k = speed['in'],speed['out'],speed['kmh']
        font = ImageFont.load_default(size=max(16,round(h*.055)))
        small = ImageFont.load_default(size=max(10,round(h*.023)))
    if background is not None:
        from adaptive_trail import background_frames
        source = background_frames(plan,background)
    for i,commands in enumerate(trail_frames(plan,lines)):
        pic = Image.new('RGBA',(w,h))
        paint(pic,commands,next(source) if background is not None else None)
        draw = ImageDraw.Draw(pic)
        if speed is not None and a<=i<b:
            alpha = round(255*min(1,(i-a+1)/(.2*float(rate)),(b-i)/(.35*float(rate))))
            style = dict(fill=(255,255,255,alpha),stroke_width=max(1,h//800),
                         stroke_fill=(20,25,30,alpha*2//3))
            draw.text((w*.05,h*.064),str(k),font=font,**style)
            draw.text((w*.05,h*.13),'EST. km/h',font=small,**style)
        yield pic

    if background is not None:
        next(source,None)

def render(plan,path,background=None):
    require(path.suffix.lower()=='.mov' and not path.exists() and not path.is_symlink(), 'Use a new .mov path')
    with tempfile.TemporaryDirectory(dir=path.parent, prefix='.overlay-') as name:
        staged = Path(name)/'layer.mov'
        encode(frames(plan, background=background), plan['fps'], staged)
        publish_new(staged, path)

def encode(stream, fps, path):
    first = next(stream)
    cmd = ['ffmpeg','-v','error','-n','-f','rawvideo','-pix_fmt','rgba',
           '-s',f'{first.width}x{first.height}','-framerate',str(Fraction(fps)),
           '-i','-','-an','-c:v','prores_ks','-profile:v','4','-pix_fmt','yuva444p10le',str(path.resolve())]
    with sp.Popen(cmd,stdin=sp.PIPE) as proc:
        proc.stdin.write(first.tobytes())
        for pic in stream:
            proc.stdin.write(pic.tobytes())
        proc.stdin.close()
        require(proc.wait()==0, 'Overlay encode failed')

if __name__=='__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('plan',type=Path)
    parser.add_argument('output',type=Path,nargs='?')
    parser.add_argument('--background',type=Path,help='Clean, graded, frame-aligned video for automatic local trail contrast')
    parser.add_argument('--audit',action='store_true',help='Review same-shot missing samples and opacity drops without encoding')
    parser.add_argument('--library',type=Path,help='Reuse cropped pieces from an existing project directory and output .fcpxml')
    parser.add_argument('--raster-lib',type=Path,help='Trusted local trail_mask_v1 library')
    args = parser.parse_args()
    try:
        if args.background and (args.audit or args.library):
            parser.error('Use --background only when rendering a full overlay')
        use_raster(args.raster_lib)
        plan = read_plan(args.plan)
        if args.audit:
            require(args.output is None and args.library is None, 'Audit takes only the input plan')
            print(json.dumps(trail_report(plan)))
        elif args.output is None:
            parser.error('Provide an output or use --audit')
        elif args.library is None:
            render(plan, args.output,args.background)
        else:
            import overlay_store
            overlay_store.overlay.use_raster(args.raster_lib)
            from overlay_store import publish
            print(json.dumps(publish(plan,args.output,args.library),indent=2))
    except (OSError,AttributeError,ValueError,TypeError,KeyError,ZeroDivisionError,sp.CalledProcessError) as err:
        parser.error(str(err))
