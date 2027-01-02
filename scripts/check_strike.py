"""Synthetic controls. Run with a directory containing the two local dylibs."""
import sys
import numpy as np
import cv2 as cv
import strike_effect as fx

def run(root):
    fx.connect(root)
    for direction in (1,-1):
        for case in ('turn','fly','bounce'):
            buf=np.full((23,184,252,3),53,'u1')
            for k,im in enumerate(buf):
                t=k-12
                x=126+direction*(abs(t)*9 if case=='turn' else t*9)
                y=92-(5*abs(t) if case=='bounce' else t*2)
                cv.circle(im,(x,y),4,(67,230,202),-1,cv.LINE_AA)
            obs=fx.vote(buf,direction,False,10,[0,0])
            if case=='turn':
                assert abs(obs['hit']-12)<=1
            else:
                assert 'why' in obs
    none=fx.audio_features(np.zeros((16800,2)))
    events={k:dict(vol='one',serve=True,est=55+5*k,fit=[],audio=none) for k in range(14)}
    cues=fx.design(events)
    assert cues[0]['radius']<cues[13]['radius'] and not cues[0]['audio']
    for v in events.values():
        v['audio']=[8,-23,-19,25,26,26]
    def test(db,ms):
        events[4]['audio']=[ms,db,db+3,25,26,26]
        return fx.design(events)[4]
    assert test(-30,9)['gain']<test(-16,9)['gain']
    assert test(-30,55)==test(-16,55)
    assert fx.estimate_flight([],[],[0,0,0])==[]
    assert fx.geometry([[3,4],[6,8]],[1,2])[1]==5
    for age in range(-1,9):
        im=np.zeros((220,220,3),'u1')
        ok=fx.draw(im,(110,110),(1.,0.),13.,0.,age,cues[7])
        assert bool(im.any())==ok==(0<=age<8)
    for sign in (-1,1):
        x=np.arange(12)*10.*sign
        p=np.column_stack([x,.002*x*x])
        assert not any(fx.path_flags(p).values())
        p[5,0]+=135
        assert all(fx.path_flags(p).values())
        im=np.zeros((220,220,3),'u1')
        fx.draw(im,(110,110),(sign,0.),22.,0.,3,cues[7])
        v=im.sum(axis=(0,2))
        assert v[(np.arange(220)-110)*sign>0].sum()>.92*v.sum()
    print('Passed synthetic turn, pass, bounce, timing, gain and drawing checks.')

if __name__=='__main__':
    run(sys.argv[1])
