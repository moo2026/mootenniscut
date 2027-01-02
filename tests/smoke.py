"""Exercise the public commands using only synthetic media, inside a new scratch directory."""
import argparse
import json
from pathlib import Path
import shutil
import subprocess as sp
import sys
import xml.etree.ElementTree as ET

root = Path(__file__).resolve().parents[1]

def expect(condition, message):
    if not condition:
        raise RuntimeError(message)

def run(script,*args,code=0):
    path = root/script if script=='mootenniscut.py' else root/'scripts'/script
    proc = sp.run([sys.executable,'-B',path,*args],capture_output=True,text=True)
    expect(proc.returncode==code,f'{script}: {proc.stdout} {proc.stderr}')
    return proc.stdout

def smoke(out,dtd,overlay,direct):
    out.mkdir(exist_ok=False)
    plan = out/'match.json'
    shutil.copyfile(root/'examples'/'match.json',plan)
    rate = '60000/1001'
    for bad in (False,True):
        movie = out/('damaged.mov' if bad else 'court.mov')
        tone = 'anullsrc=r=48000:cl=stereo' if bad else 'sine=frequency=400:sample_rate=48000'
        cmd = ['ffmpeg','-v','error','-n','-f','lavfi','-i',f'testsrc2=size=640x360:rate={rate}',
               '-f','lavfi','-i',tone,'-t','8.008','-ac','2','-c:a','pcm_s16le','-c:v','mpeg4','-q:v','4']
        if bad:
            cmd += ['-vf',"drawbox=x=0:y=180:w=640:h=180:color=black:t=fill:enable='between(n,80,109)'"]
        sp.run([*cmd,movie],check=True)
        data = json.loads(run('check_video.py',movie,'--frames','480','--width','640',
                              '--height','360','--fps',rate,code=1 if bad else 0))
        if bad:
            expect(data['dark_ranges']==[[80,110]] and data['silence_start_s'],data)
        else:
            expect(not data['flags'],data)
    expect(json.loads(run('scan.py',out/'court.mov','--threshold','0.1'))['review_windows'],'Missing motion')
    for mode,count in [('full',2),('highlights',2),('featured',2),('player',1)]:
        target = out/(mode+'.fcpxml')
        opts = ['--player','Blue'] if mode in ('featured','player') else []
        run('edit.py',plan,target,'--mode',mode,*opts)
        expect(len(ET.parse(target).findall('.//asset-clip'))==count,mode)
        if dtd:
            sp.run(['xmllint','--nonet','--noout','--dtdvalid',dtd.resolve().as_uri(),target],check=True)
    run('edit.py',plan,out/'full.fcpxml',code=2)
    comparison = json.loads(run('compare.py',out/'full.fcpxml',out/'player.fcpxml'))
    expect(comparison['counts']==dict(same_range=1,removed=1),comparison)
    expect(run('estimate_serve.py','--distance','15','--frames','30','--fps','60',
               '--drag','0').startswith('108 km/h'),'Speed check')
    if overlay:
        target = out/'overlay.mov'
        run('overlay.py',root/'examples'/'overlay.json',target)
        raw = sp.check_output(['ffmpeg','-v','error','-xerror','-i',target,'-vf','alphaextract',
                               '-pix_fmt','gray','-f','rawvideo','-'])
        size=640*360
        expect(len(raw)==90*size and max(raw[:size])<10 and max(raw[40*size:41*size])>160
               and max(raw[-size:])<10,'Invalid alpha or duration')
        store = out/'library'
        store.mkdir()
        def batch(plan, name):
            dest = out/(name+'.fcpxml')
            result = json.loads(run('overlay.py',plan,dest,'--library',store))
            if dtd:
                sp.run(['xmllint','--nonet','--noout','--dtdvalid',dtd.resolve().as_uri(),dest],check=True)
            return result
        sample = root/'examples'/'overlay.json'
        first = batch(sample,'one')
        expect(first['rendered']==3 and first['media_bytes']<target.stat().st_size,first)
        second = batch(sample,'two')
        expect(second['rendered']==0 and second['reused']==3,second)
        change = json.loads(sample.read_text(encoding='utf-8'))
        change['shots'][0]['points'][1][1] += .01
        copy = out/'change.json'
        copy.write_text(json.dumps(change),encoding='utf-8')
        third = batch(copy,'edit')
        expect(third['rendered']==1 and third['reused']==2,third)
        expect(len(list(store.glob('[a-f0-9]*.mov')))==4,'Duplicate renders')
        print('Single file vs reusable media, bytes:',target.stat().st_size, first['media_bytes'])
    if direct:
        data=json.loads(plan.read_text(encoding='utf-8'))
        data['rallies'][-1]['dissolve_from']={'P01':18}
        cut=out/'direct.json'
        cut.write_text(json.dumps(data),encoding='utf-8')
        for mode,n in [('full',342),('highlights',342),('featured',342),('player',180)]:
            dest=out/(mode+'.mp4')
            opts=['--player','Blue'] if mode in ('player','featured') else []
            result=json.loads(run('render.py',cut,dest,'--mode',mode,*opts))
            expected=json.loads(run('mootenniscut.py','plan',cut,'--probe','--mode',mode,*opts))
            expect(expected['media_checked'] and all(result[k]==expected[k]
                   for k in ('frames','chapters','cuts','mode','player','fps')), expected)
            expect(result['frames']==n and not result['flags'],result)
            if n==342:
                expect(result['chapters'][1]==[171,'Tiebreak'],result)
        run('render.py',cut,out/'full.mp4',code=2)
        empty=json.loads(run('plan.py',cut,'--mode','player','--player','Green',code=1))
        expect(empty['selected_rallies']==0, empty)
        review=out/'review.mp4'
        report=json.loads(run('mootenniscut.py','review',cut,review))
        expect(report['review'] and report['frames']==342 and not report['flags'], report)
        # Compare the decoded ID region just before and after the midpoint with stable references.
        crop=sp.check_output(['ffmpeg','-v','error','-i',review,'-vf',
            'crop=36:18:14:326,format=gray','-f','rawvideo','-'])
        size=36*18
        def distance(a,b):
            return sum(abs(i-j) for i,j in zip(crop[a*size:(a+1)*size],crop[b*size:(b+1)*size]))
        expect(distance(170,10)<distance(170,300) and distance(171,300)<distance(171,10),
               'Wrong rally ID at chapter boundary')
        bad=out/'invalid.json'
        bad.write_text('{"keep":true,"keep":false}')
        run('render.py',bad,out/'invalid.mp4',code=2)
        expect(not (out/'invalid.mp4').exists(), 'Invalid plan left an output')
        if overlay:
            data['rallies']=data['rallies'][2:]
            data['rallies'][0]['parts'][0]['out']=360
            cut=out/'layer.json'
            cut.write_text(json.dumps(data),encoding='utf-8')
            final=out/'layered.mp4'
            result=json.loads(run('render.py',cut,final,'--layer',out/'overlay.mov'))
            expect(result['frames']==90 and not result['flags'],result)
            def pixels(path,start):
                return sp.check_output(['ffmpeg','-v','error','-i',path,'-vf',
                    f'trim=start_frame={start}:end_frame={start+90},setpts=PTS-STARTPTS,format=gray',
                    '-f','rawvideo','-'])
            raw=pixels(out/'court.mov',270)
            enc=pixels(final,0)
            expect(len(raw)==len(enc)==640*360*90,'Overlay timing')
            def region(buf,t):
                off=640*360*t
                return [buf[off+640*y+x] for y in range(16,64) for x in range(25,120)]
            def delta(t):
                return sum(abs(x-y) for x,y in zip(region(raw,t),region(enc,t)))
            expect(delta(40)>delta(0)+2000 and delta(40)>delta(89)+2000,'Speed layer missing')
        print('OK: direct MP4, selections, transitions, chapters and no overwrite')
    print('OK: media, scan, cut, compare, speed, black and audio checks',
          '+ DTD' if dtd else '', '+ overlay' if overlay else '')

if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('new_directory',type=Path)
    parser.add_argument('--dtd',type=Path)
    parser.add_argument('--overlay',action='store_true')
    parser.add_argument('--direct',action='store_true')
    args=parser.parse_args()
    smoke(args.new_directory.resolve(),args.dtd,args.overlay,args.direct)
