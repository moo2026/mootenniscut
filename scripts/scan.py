"""Emit a review index of motion bursts. Never cut or discard source media."""
import argparse
import json
from pathlib import Path
import subprocess as sp
from fractions import Fraction
from timeline import probe
from frame_stats import motion as motion_sum

def windows(path, gap=4, pad=3, threshold=2.0):
    meta = probe(path)
    fps = Fraction(meta['fps'])
    step = max(1,round(fps/5))
    size = 96*54
    args = ['ffmpeg','-v','error','-xerror','-i',str(Path(path).resolve()),
            '-map','0:V:0','-vf',f'select=not(mod(n\\,{step})),scale=96:54:flags=area,format=gray',
            '-fps_mode','passthrough','-f','rawvideo','-']
    ranges = []
    previous = None
    with sp.Popen(args,stdout=sp.PIPE) as proc:
        i = 0
        while data := proc.stdout.read(size):
            if len(data)!=size:
                raise ValueError('Partial frame')
            if previous is not None:
                motion = motion_sum(data,previous)/size
                if motion>=threshold:
                    if not ranges or i-ranges[-1][1] > gap*fps:
                        ranges.append([i-step,i])
                    ranges[-1][1] = i
            previous = data
            i += step
        if proc.wait() or not meta['frames']<=i<meta['frames']+step:
            raise ValueError('Source did not decode as expected')
    margin = round(pad*fps)
    return dict(**meta,review_windows=[
        [max(0,a-margin),min(meta['frames'],b+margin+1)] for a,b in ranges])

if __name__=='__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('source')
    parser.add_argument('--gap',type=float,default=4)
    parser.add_argument('--pad',type=float,default=3)
    parser.add_argument('--threshold',type=float,default=2)
    a = parser.parse_args()
    if not (a.gap>=0 and a.pad>=0 and a.threshold>0):
        parser.error('Invalid parameters')
    try:
        print(json.dumps(windows(a.source,a.gap,a.pad,a.threshold),indent=2))
    except (ValueError,OSError,KeyError,sp.CalledProcessError) as err:
        parser.error(str(err))
