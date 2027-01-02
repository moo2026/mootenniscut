"""Load locally compiled tennis kernels. No compilation, cache or GPU activity at import."""
import ctypes as c
from fractions import Fraction
import numpy as np
from pathlib import Path
def connect(directory):
 global kernel,measure
 root=Path(directory).resolve(strict=True)
 kernel=c.CDLL(str(root/'spot-v1.dylib')).spot
 kernel.argtypes=[c.c_void_p]+[c.c_int]*4+[c.c_float]*3+[c.c_void_p]
 kernel.restype=c.c_int
 measure=c.CDLL(str(root/'serve-v1.dylib')).serve_rays
 ptr=c.c_void_p
 measure.argtypes=[ptr,ptr,c.c_int,ptr,c.c_int,ptr,c.c_int,ptr];measure.restype=c.c_int

def locate(frame,t,xy,orig,rad=11,weak=False):
 if frame.ndim!=4 or not frame.flags.c_contiguous or frame.dtype!=np.uint8 or frame.shape[3]!=3:raise ValueError("Expected contiguous N,H,W,3 BGR uint8")
 origin=np.asarray(orig);x,y=np.asarray(xy)-origin
 out=(c.c_float*6)()
 if not kernel(frame.ctypes.data,*frame.shape[:3],t,x,y,rad,c.addressof(out)):return
 if not weak and out[2]<13:return
 return (origin+out[:2],*out[2:])
flags=['standing_scale','flight_bearing','coverage','contact_height','sensitivity']
def pack(q):
 cfg=np.array([*q['camera'],float(Fraction(q['fps'])),q['drag'],q['hit_x'],q['hit_uncertainty_m'],q.get('radius_m',.033),q['height_m'],q['height_tol_m'],q['max_p50_mrad'],q['max_p85_mrad'],q['min_coverage'],*q['hit_height_limits'],q['max_span_kmh']],dtype='d')
 v,l,s=(np.ascontiguousarray(q[k],dtype='d') for k in ('samples','bounce_limits','standing'))
 if cfg.shape!=(16,) or v.shape!=(len(v),4) or l.shape!=(len(l),3) or s.shape!=(len(s),2,3):raise ValueError('shape')
 return cfg,v,l,s
def core(arr):
 cfg,v,l,s=arr;y=np.empty(8,'d')
 ret=measure(cfg.ctypes.data,v.ctypes.data,len(v),l.ctypes.data,len(l),s.ctypes.data,len(s),y.ctypes.data)
 if ret<0:raise ValueError('invalid calibration, frame order or endpoint')
 return y,[name for i,name in enumerate(flags) if ret & (1<<i)]

def estimate(config):
 scores,names=core(pack(config))
 return dict(model_kmh=float(scores[0]),distance_m=float(scores[1]),hit_height_m=float(scores[2]),
             bearing_mrad=scores[3:5].tolist(),sensitivity_kmh=scores[5:7].tolist(),
             display_est_kmh=int(scores[7]) or None,flags=names)
