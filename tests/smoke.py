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
    proc = sp.run([sys.executable,'-B',root/'scripts'/script,*args],capture_output=True,text=True)
    expect(proc.returncode==code,f'{script}: {proc.stdout} {proc.stderr}')
    return proc.stdout

def smoke(out,dtd,overlay):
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
    for mode,count in [('full',2),('highlights',2),('player',1)]:
        target = out/(mode+'.fcpxml')
        opts = ['--player','Blue'] if mode=='player' else []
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
    print('OK: media, scan, cut, compare, speed, black and audio checks',
          '+ DTD' if dtd else '', '+ overlay' if overlay else '')

if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('new_directory',type=Path)
    parser.add_argument('--dtd',type=Path)
    parser.add_argument('--overlay',action='store_true')
    args=parser.parse_args()
    smoke(args.new_directory.resolve(),args.dtd,args.overlay)
