"""Motion-guarded, five-frame SDR tennis denoising before follow and graphics."""
import cv2 as cv
import numpy as np

if __package__:
    from .denoise_backend import ptr, resolve, slots
else:
    from denoise_backend import ptr, resolve, slots


def dft_size(n):
    # Odd DFT padding can turn a half-pixel bias into a visible full-scale shift.
    guess=max(16,n//4)
    return min((k for k in range(max(16,guess//2),guess*2+1)
                if not k%2 and cv.getOptimalDFTSize(k)==k),key=lambda k:abs(k-guess))


def ramp(x):
    a=np.clip(x,0,1)
    return a*a*(3.-2.*a)


_LEVELS = [(.62,.43,.08,.67,5.), (.88,.74,.24,.86,6.5), (1.,.935,.50,.98,8.)]
_COEFF = np.array(_LEVELS, dtype='f')
_NEAR = 1-ramp((np.arange(256,dtype='f')-5)/14)
_LUT = np.r_[_NEAR, .75*_NEAR]


def clean5(buf, ball=None, levels=(2,), debug=None, radius=11, *, backend='auto'):
    """Return level -> denoised BGR uint8 image. Level 0 is always the input.

    Supply [t-2,t-1,t,t+1,t+2] in source coordinates, with None outside a
    continuous take. ball=(x,y) is the centre in the middle raw frame, before
    any crop or camera move. radius is the protection radius in those pixels.
    No source image is modified. Do not feed the output back as a neighbour.
    """
    # Neighbour support is rejected independently, never cross a cut or interpolate a detected ball.
    if len(buf)!=5 or buf[2] is None:
        raise ValueError('Expected five slots including an observed centre frame')
    if any(not isinstance(q,np.ndarray) or q.dtype!=np.uint8 or q.ndim!=3 or
           q.shape[2]!=3 or q.shape!=buf[2].shape for q in buf if q is not None):
        raise ValueError('Use equal-size uint8 BGR inputs')
    levels=tuple(levels)
    if not levels or any(level not in (1,2,3) for level in levels):
        raise ValueError('Choose from 1, 2, 3')
    if not isinstance(radius,int) or radius<1:
        raise ValueError('Use a positive integer ball protection radius')
    im=buf[2];H0,W0=im.shape[:2]
    y=cv.cvtColor(im,cv.COLOR_BGR2GRAY)
    if min(H0,W0)<64:
        raise ValueError('Need a useful background for registration')
    if ball is not None and (len(ball)!=2 or not 0<=ball[0]<W0 or not 0<=ball[1]<H0):
        raise ValueError('Ball is outside the middle frame')
    small=(dft_size(W0),dft_size(H0))
    def reduced(q):return cv.resize(q,small,interpolation=cv.INTER_AREA).astype('f')
    guide=reduced(y)
    detail=cv.GaussianBlur(y,(5,5),1.05)
    lib=resolve(backend, 'video')
    if lib is None:
        den=np.ones_like(y,'f')
        avg=im.astype('f')
    else:
        if H0*W0 > (2**31-1)//3:
            raise ValueError('Frame exceeds native index range')
        center=np.ascontiguousarray(im)
        images=[None]*4
        masks=[None]*4
    motion=np.zeros_like(y)
    shifts=[]
    for j,q in enumerate(buf):
        if j==2 or q is None:continue
        l=cv.cvtColor(q,cv.COLOR_BGR2GRAY)
        (dx,dy),quality=cv.phaseCorrelate(guide,reduced(l))
        dx*=W0/small[0];dy*=H0/small[1]
        shifts.append([round(dx,3),round(dy,3),round(quality,3)])
        if not np.isfinite([dx,dy,quality]).all() or quality<.18 or max(abs(dx),abs(dy))>3.0:continue
        if max(abs(dx),abs(dy))>.35:
            q=cv.warpAffine(q,np.float32([[1,0,-dx],[0,1,-dy]]),(W0,H0),flags=cv.INTER_LINEAR,borderMode=cv.BORDER_REFLECT)
            l=cv.cvtColor(q,cv.COLOR_BGR2GRAY)
        dif=cv.absdiff(detail,cv.GaussianBlur(l,(5,5),1.05))
        delta=cv.max(dif,cv.convertScaleAbs(cv.absdiff(l,y),alpha=.52))
        reject=cv.dilate(delta,cv.getStructuringElement(cv.MORPH_ELLIPSE,(5,5)))
        cv.max(motion,reject,dst=motion)
        if lib is not None:
            k=j if j<2 else j-1
            images[k]=np.ascontiguousarray(q)
            masks[k]=reject
            continue
        w=cv.LUT(reject,_NEAR*(1 if abs(j-2)==1 else .75))
        den+=w
        avg+=cv.multiply(q,cv.merge([w,w,w]),dtype=cv.CV_32F)
    # Restore current pixels at thin moving boundaries and around tracked balls.
    mask=cv.GaussianBlur(motion,(5,5),1)
    keep=np.zeros_like(y,'f') if lib is not None else ramp((mask.astype('f')-8)/16)
    if ball is not None:
        xx,yy=np.clip(np.rint(ball).astype(int),0,[W0-1,H0-1])
        feather=min(5,max(1,radius//2))
        # Limit the shield to a padded ball ROI. Preserve image-edge reflection.
        d=radius+2*feather+1
        x0,y0=max(0,xx-d),max(0,yy-d)
        patch=keep[y0:yy+d+1,x0:xx+d+1]
        shield=np.zeros(patch.shape,np.uint8)
        cv.circle(shield,(int(xx-x0),int(yy-y0)),radius,255,-1)
        blend=cv.GaussianBlur(shield,(2*feather+1,)*2,max(.6,feather*.4))
        np.maximum(patch,blend.astype('f')/255,out=patch)
        keep[yy,xx]=1
    if lib is not None:
        avg=np.empty(im.shape,'f')
        lib.accumulate5(H0*W0,ptr(center),slots(images),slots(masks),
                        ptr(_LUT),ptr(mask),ptr(keep),ptr(avg))
    else:
        avg/=den[:,:,None]
        base=im.astype('f')
        avg+=keep[:,:,None]*(base-avg)
    if debug is not None:
        debug.update(shifts=shifts,protected_pct=float(np.mean(keep>.98)*100),
                     backend='native' if lib is not None else 'reference')
    # Two scales. Smooth flat low-luma regions more; restore edge structure and moving detail.
    lum=cv.cvtColor(avg,cv.COLOR_BGR2GRAY)
    g=cv.GaussianBlur(lum,(5,5),.95)
    grad=cv.magnitude(cv.Sobel(g,cv.CV_32F,1,0,scale=.125),cv.Sobel(g,cv.CV_32F,0,1,scale=.125))
    edge=cv.GaussianBlur(cv.dilate(grad,np.ones((3,3),np.uint8)),(5,5),.85)
    low=cv.GaussianBlur(avg,(7,7),1.15)
    wide=cv.GaussianBlur(low,(11,11),2.15)
    out={0:im}
    if lib is not None:
        for level in levels:
            dst=np.empty(im.shape,np.uint8)
            lib.finish(H0*W0,ptr(center),ptr(avg),ptr(low),ptr(wide),ptr(g),
                       ptr(edge),ptr(keep),ptr(_COEFF[level-1]),ptr(dst))
            out[level]=dst
        return out
    shadow=1-ramp((g-50)/132)
    fine=avg-low;mid=low-wide
    highY=cv.cvtColor(fine,cv.COLOR_BGR2GRAY)
    midY=cv.cvtColor(mid,cv.COLOR_BGR2GRAY)
    for level in levels:
        temporal,hi,md,chroma,th=_LEVELS[level-1]
        flat=(1-ramp((edge-1.6)/th))*(1-keep)
        w=flat*(.54+.46*shadow)
        color=flat*(.81+.19*shadow)
        result=base+(avg-base)*temporal
        result-=(w*hi*highY+w*md*midY)[:,:,None]
        result-=(chroma*color)[:,:,None]*(fine-highY[:,:,None]+.52*(mid-midY[:,:,None]))
        out[level]=cv.convertScaleAbs(np.maximum(result,0))
    return out
