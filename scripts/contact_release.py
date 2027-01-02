"""C profile. Weights for a measured line segment in the current output view.

Inputs in output frames and pixels. For retimed footage compute elapsed time
on the output clock. Never generate points, bridge gaps or extend a shot here.
"""
from math import cos, pi, sin, sqrt
from fractions import Fraction

RATE = 60000/1001

def smooth(x):
    x=max(0.,min(1.,x))
    return x*x*(3.-2.*x)

def weights(now, hit, start, end, tip, *, fps=RATE, scale=1.,
            movement=None, distance=None, hidden=False, cap=14):
    """Return width factor and opacity / 228. Times are global frame indices.

    start/end bound a continuous measured stroke, inclusive. tip is the later
    point of the segment [tip-1,tip]. Split at impact, allowing a shared anchor.
    scale is relative to a 2160-wide reference with the same player size.
    movement: maximum face-centre displacement (first 3 reference frames).
    distance: current face centre to segment midpoint. None means unavailable.
    """
    if hidden:
        return 0.,0.
    rate=float(Fraction(fps))/RATE
    if rate<=0 or scale<=0 or cap<=0 or not start<tip<=end:
        raise ValueError('Invalid timing, scale or segment')
    if hit is not None and start<hit<end:
        raise ValueError('Split measured stroke at contact')
    if tip>now:
        return 0.,0.
    n=(now-hit)/rate if hit is not None else 0.
    active=0<n<25
    outgoing=active and start>=hit
    life=min(cap,1+.45*n+.25*max(0,n-12)) if outgoing else cap
    age=(now-tip)/rate
    if age>=life or now-end>=8*rate:
        return 0.,0.
    remain=1-age/life
    fade=sin(.5*pi*min(1.,(now-start)/(4*rate)))**2
    if active and end<=hit:
        timeout=2 if movement is None else 2.6
        fade*=1-smooth(n/timeout)
        if movement is not None:
            fade*=1-smooth(movement/(18*scale))
        fade*=cos(.5*pi*min(1.,(hit-end)/(8*rate)))**2
    else:
        fade*=cos(.5*pi*min(1.,max(0,now-end)/(8*rate)))**2
    if outgoing:
        fade*=smooth((tip-1-hit)/rate/max(1.,min(3.,.45*n)))
        if distance is not None and n<10:
            fade*=1-.88*(1-smooth((distance/scale-5)/17))*(1-smooth((n-6)/4))
    opacity=remain*fade
    return (sqrt(remain),opacity) if opacity>.002 else (0.,0.)

def dissolve(frame, cut, before, after):
    """Return incoming picture weight on [cut-before,cut+after)."""
    if min(before,after)<0 or before+after==0:
        raise ValueError('Supply available handles')
    return smooth((frame-cut+before+.5)/(before+after))
