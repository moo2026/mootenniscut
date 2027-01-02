"""Choose tennis trail contrast from clean aligned RGB video, never the overlay itself."""
from fractions import Fraction
import json
import subprocess as sp
import numpy as np
from PIL import Image, ImageFilter

def smooth(t):
    t = np.clip(t, 0., 1.)
    return t*t*(3.-2.*t)

def palette(values):
    """Map local luma to a continuous palette, retaining green-yellow branding."""
    w = smooth((np.asarray(values,dtype='f')-112.)/83.)[...,None]
    core = [222,255,85] + w*np.array([-46,-2,-75],dtype='f')
    rim = [8,24,42] + w*np.array([-5,-12,-15],dtype='f')
    return core.astype('uint8'), rim.astype('uint8')

def layers(rgb, core, edge, height):
    """Return a straight-alpha tile. core and edge are coverage/opacity masks."""
    radius = max(1,round(2.25*height/1080))
    gray = rgb.convert('L').filter(ImageFilter.BoxBlur(max(2.,height/88.)))
    field = np.asarray(gray)
    # Compute colors only on pixels in the stroke. MaxFilter expands symmetrically.
    thick = np.asarray(core)
    for axis in (0,1):
        # Separable maximum, zero outside the tile.
        base = thick
        thick = base.copy()
        for k in range(1,min(radius+1,base.shape[axis])):
            lo,hi = (slice(None,-k),slice(k,None)) if axis==0 else ((slice(None),slice(None,-k)),(slice(None),slice(k,None)))
            np.maximum(thick[lo], base[hi], out=thick[lo])
            np.maximum(thick[hi], base[lo], out=thick[hi])
    thick = np.asarray(Image.fromarray(thick).filter(ImageFilter.BoxBlur(.78)))
    out = np.zeros((rgb.height,rgb.width,4),'u1')
    y,x = np.nonzero(np.maximum(thick,np.asarray(edge)))
    if not len(y):
        return Image.fromarray(out)
    lum = field[y,x]
    amount = smooth((lum.astype('f')-112.)/83.)
    c,e = palette(lum)
    a = np.asarray(core)[y,x].astype('f')/255.
    b = np.asarray(edge)[y,x].astype('f')/255.
    # Keep the head bright on the curtain, preserving the original zero at the tail.
    a = a + amount*(np.power(a,.79)-a)
    weight = thick[y,x].astype('f')/255.
    b = np.maximum(b,amount*np.minimum(.94,1.04*np.power(weight,.77)))
    k = b*(1.-a)
    alpha = a+k
    out[y,x,:3] = np.rint((c*a[:,None]+e*k[:,None])/np.maximum(alpha[:,None],1e-6)).clip(0,255)
    out[y,x,3] = np.rint(alpha*255).clip(0,255)
    return Image.fromarray(out)

def background_frames(plan, path):
    """Require the clean, post-grade, post-edit CFR timeline; reject off-by-one sources."""
    probe = sp.check_output(['ffprobe','-v','error','-select_streams','V','-show_streams','-of','json',str(path)])
    tracks = json.loads(probe)['streams']
    if len(tracks) != 1:
        raise ValueError('Expected a single clean video stream')
    v = tracks[0]
    w,h,n = plan['width'],plan['height'],plan['frames']
    if ((v['width'],v['height']) != (w,h) or Fraction(v['avg_frame_rate'])!=Fraction(plan['fps'])
        or Fraction(v['r_frame_rate']) != Fraction(plan['fps'])
        or any(item.get('rotation', 0) for item in v.get('side_data_list', []))
        or abs(float(v.get('start_time',0)))>.0001 or int(v.get('nb_frames',n))!=n):
        raise ValueError('Background dimensions, start, frame count and rate must match the plan')
    cmd = ['ffmpeg','-v','error','-xerror','-i',str(path),'-map','0:V:0','-an','-fps_mode','passthrough',
           '-pix_fmt','rgb24','-f','rawvideo','-']
    with sp.Popen(cmd,stdout=sp.PIPE) as proc:
        try:
            for _ in range(n):
                data = proc.stdout.read(w*h*3)
                if len(data)!=w*h*3:
                    raise ValueError('Background shorter than plan')
                yield Image.frombytes('RGB',(w,h),data)
            if proc.stdout.read(1) or proc.wait():
                raise ValueError('Background longer than plan or decode failed')
        finally:
            if proc.poll() is None:
                proc.terminate()
