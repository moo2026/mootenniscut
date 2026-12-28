"""Decode the entire export, flag dark areas, check stereo and screen for audio gaps."""
import argparse
import json
import math
import re
import subprocess as sp
from fractions import Fraction
from pathlib import Path

def check(path, fps, frames, width, height, fade=0):
    path = str(Path(path).resolve(strict=True))
    meta = json.loads(sp.check_output(['ffprobe','-v','error','-show_streams','-of','json',path]))
    v, = [s for s in meta['streams'] if s['codec_type']=='video'
          and not s.get('disposition',{}).get('attached_pic')]
    a, = [s for s in meta['streams'] if s['codec_type']=='audio']
    errors = []
    if (v['width'],v['height'],Fraction(v['avg_frame_rate'])) != (width,height,fps):
        errors.append('picture_format')
    if (a['channels'],a['sample_rate']) != (2,'48000'):
        errors.append('audio_format')
    if abs(float(a['duration'])-float(v['duration']))>max(.045,1/float(fps)):
        errors.append('duration_drift')
    if abs(float(a.get('start_time',0))-float(v.get('start_time',0)))>max(.045,1/float(fps)):
        errors.append('start_drift')
    dark = []
    n = 0
    size = 128*72
    with sp.Popen(['ffmpeg','-v','error','-xerror','-i',path,'-map','0:V:0',
                   '-vf','scale=128:72:flags=area,format=gray','-fps_mode','passthrough',
                   '-f','rawvideo','-'],stdout=sp.PIPE) as proc:
        while block := proc.stdout.read(size):
            if len(block)!=size:
                raise ValueError('Truncated video frame')
            if fade<=n<frames-fade:
                halves = (block[:size//2],block[size//2:])
                if min(map(sum,halves)) < size*12 or sum(block)<size*32:
                    if dark and dark[-1][1]==n:
                        dark[-1][1]+=1
                    else:
                        dark.append([n,n+1])
            n += 1
        if proc.wait():
            raise ValueError('Video decode failed')
    if n!=frames:
        errors.append('frame_count')
    if dark:
        errors.append('review_dark_frames')
    audio = sp.run(['ffmpeg','-nostats','-hide_banner','-xerror','-i',path,'-map','0:a:0',
                    '-af','silencedetect=n=-72dB:d=0.05,ebur128=peak=true:framelog=verbose',
                    '-f','null','-'],stderr=sp.PIPE,text=True)
    if audio.returncode:
        raise ValueError(audio.stderr[-500:])
    quiet = re.findall(r'silence_start: (\S+)',audio.stderr)
    if quiet:
        errors.append('review_silence')
    summary = audio.stderr.split('Summary:')[-1]
    def value(key):
        m = re.search(r'\s'+key+r':\s*(-?inf|[-0-9.]+)',summary)
        if not m:
            raise ValueError('Missing loudness measurement')
        return float(m[1]) if math.isfinite(float(m[1])) else None
    peak = value('Peak')
    if peak is None or peak>=-1:
        errors.append('review_peak')
    return dict(frames=n,dark_ranges=dark,silence_start_s=quiet,
                integrated_lufs=value('I'),true_peak_dbtp=peak,flags=errors)

if __name__=='__main__':
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('path')
    p.add_argument('--fps',type=Fraction,required=True)
    for name in ('frames','width','height'):
        p.add_argument('--'+name,type=int,required=True)
    p.add_argument('--fade',type=int,default=0,help='Intentional dark frames at each end')
    args = p.parse_args()
    if min(args.fps,args.frames,args.width,args.height)<=0 or not 0<=args.fade*2<args.frames:
        p.error('Invalid target format or fade')
    try:
        report = check(**vars(args))
        print(json.dumps(report,indent=2))
        raise SystemExit(1 if report['flags'] else 0)
    except (OSError,ValueError,KeyError,sp.CalledProcessError,ZeroDivisionError) as err:
        p.error(str(err))
