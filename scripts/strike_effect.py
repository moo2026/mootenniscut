"""Side-view contact detection and response. All windows and calibration supplied by the caller."""
import ctypes as ct
from pathlib import Path
import cv2 as cv
import numpy as np
import scipy.signal as signal
from scipy.optimize import least_squares

def connect(build_dir):
 global _turn,_flash
 path=Path(build_dir).resolve(strict=True)
 _turn=ct.CDLL(str(path/'strike_turn.dylib')).turn
 _turn.argtypes=[ct.c_void_p,ct.c_int,ct.c_int,ct.c_void_p]
 _turn.restype=ct.c_int
 _flash=ct.CDLL(str(path/'strike_flash.dylib')).strike
 _flash.argtypes=[ct.c_void_p,ct.c_int,ct.c_int]+[ct.c_float]*6+[ct.c_int,ct.c_float,ct.c_float]
 _flash.restype=None

def _window(a):
 if a.shape!=(23,184,252,3) or not a.flags.c_contiguous or a.dtype!=np.uint8:
  raise ValueError("Expected 23 contiguous BGR uint8 frames of 252 by 184")
 return a
def vote(a,dir,serve,h,origin):
 _window(a)
 if dir not in (-1,1):raise ValueError("Expected horizontal direction +1 or -1")
 origin=np.asarray(origin,float)
 if origin.shape!=(2,) or not np.isfinite(origin).all():raise ValueError("Expected two crop coordinates")
 trials=[]
 for factor in (1.,.90,1.09):
  v=_detect(a if factor==1 else cv.convertScaleAbs(a.reshape(-1,252,3),alpha=factor),dir,serve,h,origin)
  if 'hit' in v:trials.append(v)
 if not trials:return {'why':'weak'}
 def agreement(v):
  return sum(abs(u['hit']-v['hit'])<=1 and np.linalg.norm(np.subtract(u['xy'][u['hit']],v['xy'][v['hit']]))<6 for u in trials)
 best=max(trials,key=agreement);best['votes']=int(agreement(best))
 if best['votes']<2:best['why']='unstable'
 elif best['score']<(5.5 if serve else 8):best['why']='low'
 return best
def _detect(a,dir,serve,h,origin):
 if a.nbytes!=23*184*252*3 or not a.flags.c_contiguous:raise ValueError("Invalid buffer")
 out=np.zeros(52,'f')
 if not _turn(a.ctypes.data,dir,int(serve),out.ctypes.data):return {'why':'weak'}
 dt,x,y,score,left,right=out[:6];hit=int(h+dt)
 xy={int(h+t-10):(pt+origin).round(1).tolist() for t,pt in enumerate(out[6:].reshape(-1,2)) if np.any(pt)}
 xy[hit]=(origin+[x,y]).round(1).tolist()
 return dict(hit=hit,delta=int(dt),score=round(float(score),2),left=int(left),right=int(right),xy=xy)
def audio_features(y):
 y=np.asarray(y,dtype=float)
 if y.shape!=(16800,2) or not np.isfinite(y).all():raise ValueError("Expected 350 ms of stereo 48 kHz PCM")
 # 2 ms analysis blocks, high-mid transient and lower band corroboration.
 def energy(lo,hi):
  v=signal.sosfilt(signal.butter(2,[lo,hi],fs=48000,btype='bandpass',output='sos'),y,axis=0)
  return np.mean(v.reshape(-1,2*96)**2,axis=1)
 hi=energy(1150,8400);lo=energy(240,1150)
 db=lambda q:10*np.log10(1.e-12+q)
 onset=np.arange(len(hi))*2-220
 def score(v):
  w=np.convolve(v,[.25,.5,.25],'same')
  return db(w),db(np.median(w[10:85]))
 h,h0=score(hi);l,l0=score(lo)
 e=.63*h+.37*l
 idx=np.flatnonzero((onset>=-22)&(onset<=60))
 m=idx[np.argmax(e[idx]-.08*abs(onset[idx]-12))]
 return [int(onset[m]),round(float(h[m]),1),round(float(l[m]),1),round(float(h[m]-h0),1),round(float(l[m]-l0),1),round(float(e[m]-np.median(e[m-15:m-5])),1)]
def _flight(x,t,cam):
 # Fit a single pre-bounce flight in camera ray coordinates. This is an
 # intensity cue only: spin and perspective leave the scale uncertain.
 cam=np.asarray(cam,float)
 side=np.sign(x[0,0]);dv=x[0,0]/x[0,2]
 depth=np.clip(abs((side*11.2-cam[0])/dv),1,15)
 def predict(p):
  r0=x[0]*p[0];v=p[1:]
  s=max(1.e-6,.02*np.hypot(v[0],v[2]));f=np.log1p(s*t)/s
  q=r0+f[:,None]*v
  q[:,1]+=9.81*(t*t*.25+.5*(t-f)/s)
  return q
 def fun(p):
  q=predict(p)
  return (np.cross(x,q)/np.maximum(.8,np.linalg.norm(q,axis=1))[:,None]).ravel()
 q0=depth/x[0,2]
 p=least_squares(fun,[min(23,q0),-side*20,-1,0],bounds=([1,-46,-19,-24],[26,46,16,24]),loss='soft_l1',f_scale=.003,max_nfev=55)
 q=predict(p.x)
 start=cam+q[0]*[1,-1,1]
 err=np.percentile(np.linalg.norm(fun(p.x).reshape(-1,3),axis=1),80)
 return np.array([np.linalg.norm(p.x[1:])*3.6,*start,err*1000])

def estimate_flight(rays,seconds,camera):
 """Use only pre-bounce, continuous-flight observations, starting at contact."""
 x=np.asarray(rays,float)
 t=np.asarray(seconds,float)
 if (t.ndim!=1 or x.shape!=(len(t),3) or len(t)<25 or t[0]!=0 or t[-1]<.46
     or t[-1]>.82 or np.any(np.diff(t)<=0) or not np.isfinite(t).all()
     or not np.isfinite(x).all() or not np.isfinite(camera).all() or np.shape(camera)!=(3,)
     or np.any(np.abs(np.linalg.norm(x,axis=1)-1)>.001) or x[0,2]<.01 or abs(x[0,0])<.01):
  return []
 out=[_flight(x[:k],t[:k],camera) for k in (len(t),len(t)-5)]
 if not np.isfinite(out).all():return []
 return [v.round(3).tolist() for v in out]
def speedcue(v):
 if v.get('serve') and v.get('est') and np.isfinite(v['est']) and v['est']>0:return 'serve',float(v['est'])
 if not v['fit']:return 'none',None
 q,s=v['fit']
 for speed,x,y,z,error in [q,s]:
  if not (30<speed<150 and abs(x)<15.5 and .1<y<3.7 and abs(z)<7.65 and error<11):return 'none',None
 if abs(q[0]-s[0])>10 or np.linalg.norm(np.subtract(q[1:4],s[1:4]))>1.7:return 'none',None
 return 'relative',.5*(q[0]+s[0])
def frac(v,lo,hi):return float(np.clip((v-lo)/(hi-lo),0,1))
def design(data):
 # Audio is conditioned on a known visual hit. It can never create an effect.
 levels=lambda v: .72*v['audio'][1]+.28*v['audio'][2]
 refs={i:np.median([levels(v) for v in data.values() if v['vol']==i]) for i in {v["vol"] for v in data.values()}}
 vref=[speedcue(v)[1] for v in data.values() if speedcue(v)[1] is not None]
 vmin,vmax=np.percentile(vref,[6,94]) if len(vref)>=8 else (0.,0.)
 stable=vmax>vmin+10
 cues={}
 for key,v in data.items():
  t,hi,lo,sh,sl,attack=v['audio']
  valid=bool(-20<=t<=40 and min(sh,sl)>=10 and attack>10)
  clean=frac(attack,10,22)*frac(min(sh,sl),10,18)
  level=frac(levels(v)-refs[v['vol']],-7,5)
  snap=.68*level+.32*frac(.7*sh+.3*sl,14,36)
  method,vel=speedcue(v)
  s=frac(vel,vmin,vmax) if vel is not None and stable else .50
  if not valid:snap=s
  else:snap=snap*(.58+.42*clean)+s*.42*(1-clean)
  if vel is None:s=.5+.55*(snap-.5)
  radius=.665+.565*(.84*s+.16*snap)
  brightness=.61+1.02*(.27*s+.73*snap)
  cues[key]=dict(velocity=method,audio=valid,speed_weight=round(s,4),sound_weight=round(snap,4),radius=round(radius,4),gain=round(brightness,4))
 return cues

def geometry(delta,offsets):
 """delta: 2-D displacement from contact, reprojected in a single view."""
 delta=np.asarray(delta,float)
 offsets=np.asarray(offsets,float)
 if len(offsets)<2 or np.any(np.diff(offsets)<=0) or offsets[0]<=0 or delta.shape!=(len(offsets),2):return None
 q=np.median(delta/offsets[:,None],axis=0)
 velocity=np.median(np.diff(delta,axis=0)/np.diff(offsets)[:,None],axis=0)
 if not np.isfinite(q).all() or np.linalg.norm(q)<1.e-6:return None
 return q/np.linalg.norm(q),float(np.linalg.norm(velocity))

def swing(window_bgr,index,center,direction,project):
 """center: crop pixels. project: local crop point pair -> final view point pair."""
 window=_window(window_bgr)
 if not 0<=index<22:return 0.,0
 v0=np.array(center,float)
 norm=np.array([-direction[1],direction[0]])
 gray=[cv.cvtColor(window[index+i],cv.COLOR_BGR2GRAY) for i in (0,1)]
 yy,xx=np.mgrid[0:184,0:252]
 r=np.hypot(xx-v0[0],yy-v0[1])
 mask=((r>=10)&(r<33)).astype('uint8')*255
 pts=cv.goodFeaturesToTrack(gray[0],48,.013,3,mask=mask,blockSize=5)
 if pts is None:return 0.,0
 options=dict(winSize=(13,13),maxLevel=2)
 q,ok,err=cv.calcOpticalFlowPyrLK(*gray,pts,None,**options)
 p,back,_=cv.calcOpticalFlowPyrLK(*gray[::-1],q,None,**options)
 action=(q-pts)[:,0];speed=np.linalg.norm(action,axis=1)
 valid=ok.ravel().astype(bool)&back.ravel().astype(bool)&(np.linalg.norm((p-pts)[:,0],axis=1)<1.6)&(speed>2)&(speed<38)&(err.ravel()<32)
 if valid.sum()<3:return 0.,int(valid.sum())
 u=np.median(action[valid],axis=0)
 # Convert a measured local displacement to the same B8 screen plane as the ball.
 dv=np.diff(project([v0,v0+u]),axis=0)[0]
 return float(np.clip(dv@norm,-12,12)),int(valid.sum())

def draw(im,point,direction,pixels_per_frame,bias,age,cue):
 if (im.ndim!=3 or im.shape[2]!=3 or im.dtype!=np.uint8
     or not im.flags.c_contiguous or not im.flags.writeable):
  raise ValueError("Expected writable packed BGR uint8 frame")
 h,w=im.shape[:2]
 x,y=point
 dx,dy=direction
 args=(x,y,dx,dy,pixels_per_frame,bias,age,cue['radius'],cue['gain'])
 if (not np.isfinite(args).all() or not 0<=age<8 or int(age)!=age or
     abs(np.hypot(dx,dy)-1)>.01 or min(x,y,w-x,h-y)<=86):return False
 _flash(im.ctypes.data,w,h,x,y,dx,dy,pixels_per_frame,bias,int(age),cue['radius'],cue['gain'])
 return True

def path_flags(points, reverse_px=1.5, delta_px=12.):
 """One uninterrupted side-view flight in a fixed projection. No bounces or contacts."""
 x=np.asarray(points,float)
 if x.ndim!=2 or x.shape[1]!=2 or len(x)<2 or not np.isfinite(x).all():
  raise ValueError("Expected finite Nx2 points")
 v=np.diff(x,axis=0)
 direction=np.sign(x[-1,0]-x[0,0])
 if direction==0:raise ValueError("No horizontal direction")
 rev=np.flatnonzero(direction*v[:,0]<-reverse_px)+1
 turns=np.flatnonzero(np.linalg.norm(np.diff(v,axis=0),axis=1)>delta_px)+1
 return dict(reverse=rev.tolist(),abrupt=turns.tolist())
