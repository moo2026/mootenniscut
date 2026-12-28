"""Render a silent, transparent ProRes 4444 overlay from reviewed output-frame coordinates."""
import argparse
import json
import math
import subprocess as sp
from fractions import Fraction
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont
from edit import require, integer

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

def frames(plan):
    w,h,n = plan['width'],plan['height'],plan['frames']
    rate = Fraction(plan['fps'])
    require(all(integer(i) and i>0 for i in (w,h,n)) and w%2==h%2==0
            and 0<rate<=240, 'Invalid canvas or rate')
    lines = segments(plan)
    speed = plan.get('speed')
    if speed is not None:
        a,b,k = speed['in'],speed['out'],speed['kmh']
        require(all(integer(i) for i in (a,b,k)) and a<b<=n and k>0, 'Invalid estimate')
        font = ImageFont.load_default(size=max(16,round(h*.055)))
        small = ImageFont.load_default(size=max(10,round(h*.023)))
    tail = []
    for i in range(n):
        pic = Image.new('RGBA',(w,h))
        draw = ImageDraw.Draw(pic)
        if i in lines:
            p,q,kind = lines[i]
            if i-1 not in lines:
                tail.clear()
            strong = kind=='highlight'
            duration = max(2,round(float(rate)*(.19 if strong else .10)))
            tail.append((i,p,q,duration,2.0 if strong else 1.2))
        elif i-1 in lines:
            tail = tail[-2:]
        tail = [line for line in tail if i-line[0]<line[3] and i-line[0]<=(line[3] if i in lines else 2)]
        for t,p,q,d,u in tail:
            fade = 1-(i-t)/d
            if i not in lines:
                fade *= .3
            coords = [(round(x*(w-1)),round(y*(h-1))) for x,y in (p,q)]
            draw.line(coords,fill=(222,255,85,round(228*fade)),width=max(1,round(h*u/480*math.sqrt(fade))))
        if speed is not None and a<=i<b:
            alpha = round(255*min(1,(i-a+1)/(.2*float(rate)),(b-i)/(.35*float(rate))))
            style = dict(fill=(255,255,255,alpha),stroke_width=max(1,h//800),
                         stroke_fill=(20,25,30,alpha*2//3))
            draw.text((w*.05,h*.064),str(k),font=font,**style)
            draw.text((w*.05,h*.13),'EST. km/h',font=small,**style)
        yield pic

def render(plan,path):
    require(path.suffix.lower()=='.mov' and not path.exists(), 'Use a new .mov path')
    stream = frames(plan)
    first = next(stream)
    cmd = ['ffmpeg','-v','error','-n','-f','rawvideo','-pix_fmt','rgba',
           '-s',f'{first.width}x{first.height}','-framerate',str(Fraction(plan['fps'])),
           '-i','-','-an','-c:v','prores_ks','-profile:v','4','-pix_fmt','yuva444p10le',str(path.resolve())]
    with sp.Popen(cmd,stdin=sp.PIPE) as proc:
        proc.stdin.write(first.tobytes())
        for pic in stream:
            proc.stdin.write(pic.tobytes())
        proc.stdin.close()
        require(proc.wait()==0, 'Overlay encode failed. Inspect partial output before retry')

if __name__=='__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('plan',type=Path)
    parser.add_argument('output',type=Path)
    args = parser.parse_args()
    try:
        render(json.loads(args.plan.read_text(encoding='utf-8')),args.output)
    except (OSError,ValueError,TypeError,KeyError,ZeroDivisionError) as err:
        parser.error(str(err))
