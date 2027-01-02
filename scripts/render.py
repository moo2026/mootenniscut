"""Render reviewed rallies to a new MP4 with FFmpeg and OpenCV, without an editor."""
import argparse
import json
import subprocess as sp
import tempfile
from fractions import Fraction
from pathlib import Path

import cv2 as cv
import numpy as np
from check_video import check
from contact_release import dissolve
from edit import integer, probe, require, reviewed


def cuts(plan, base, mode='full', player=None):
    title, fps, w, h, rows = reviewed(plan, base, mode, player, direct=True)
    require(w%2 == h%2 == 0, '4:2:0 needs even dimensions')
    end, shots, chapters = 0, [], []
    for point, i, part, path, count, _ in rows:
        key = point['id']
        n = part['out']-part['in']
        # Overlap is allowed only for the reviewed pair of rally IDs.
        head = 0
        if not i:
            edges = point.get('dissolve_from', {})
            require(isinstance(edges,dict) and all(integer(v) for v in edges.values()),
                    f'{key}: expected previous rally IDs mapped to safe overlap frames')
            if shots:
                prev = shots[-1]
                head = edges.get(prev['id'], 0)
                require(head+prev['head'] < prev['n'], f'{key}: overlapping transitions')
            require(head < n, f'{key}: transition consumes the shot')
            label = point.get('chapter') or key
            require(isinstance(label,str) and label.isprintable(), 'Invalid chapter')
            chapters.append((end-head+head//2,label))
        start = end-head
        end = start+n
        shots.append(dict(id=key, file=path, count=count, first=part['in'], n=n,
                          head=head, start=start, end=end, camera=part.get('camera')))
    return title, fps, w, h, shots, chapters


def verify_inputs(shots, fps, w, h):
    seen = {}
    for s in shots:
        path = s['file']
        if path not in seen:
            m = probe(path)
            require((m['width'], m['height'], Fraction(m['fps'])) == (w,h,fps),
                    f'{path.name}: conform geometry or frame rate first')
            require(m['pix_fmt']=='yuv420p' and m['color_range'] in ('tv',None,'unknown')
                    and m['fields'] in ('progressive',None,'unknown'),
                    'Use progressive limited-range SDR yuv420p input')
            require(all(t is not None and abs(float(t)) < 1/48000
                        for t in (m['audio_start'],m['video_start'])),
                    'Conform source stream timestamps to zero without changing sync')
            seen[path] = m['frames']
        require(seen[path]==s['count'], f'{path.name}: frame count differs from plan')


def samples(frame, fps):
    return round(frame*48000/fps)


def mix(shots, fps, pcm):
    """Accumulate on the output clock. Only the current part is held in RAM."""
    with pcm.open('w+b') as f:
        for s in shots:
            start = samples(s['start'], fps)
            length = samples(s['end'],fps)-start
            fade = samples(s['start']+s['head'],fps)-start
            pos = samples(s['first'],fps)
            b = sp.check_output(['ffmpeg','-nostdin','-v','error','-xerror',
                '-ss',f'{pos/48000:.9f}','-i',s['file'],'-map','0:a:0',
                '-af',f'atrim=end_sample={length}','-f','f32le','-'])
            # At the physical end the two clocks can round in opposite directions.
            require(length*8-8 <= len(b) <= length*8, f"{s['id']}: missing audio")
            f.seek(start*8)
            if fade:
                old = np.frombuffer(f.read(fade*8),'<f4').reshape(-1,2)
                new = np.frombuffer(b[:fade*8],'<f4').reshape(-1,2)
                q = np.linspace(0,np.pi/2,fade)[:,None]
                f.seek(start*8)
                f.write((old*np.cos(q)+new*np.sin(q)).astype('<f4').tobytes())
            f.write(b[fade*8:])
            if len(b)<length*8:
                f.write(bytes(8))


def transform(frame, x, y, z, w, h):
    """Same scale on both axes, no RGB conversion. Coordinates refer to pixel edges."""
    if z==1:
        return frame
    x,y = np.clip((x,y),.5/z,1-.5/z)
    luma = w*h
    planes = (frame[:luma], frame[luma:luma+luma//4], frame[luma+luma//4:])
    dst = np.empty_like(frame)
    offset = 0
    for i,p in enumerate(planes):
        u,v = (w,h) if not i else (w//2,h//2)
        mat = np.array([[z,0,(.5-z*x)*u+(z-1)*.5],[0,z,(.5-z*y)*v+(z-1)*.5]])
        cv.warpAffine(p.reshape(v,u),mat,(u,v),dst=dst[offset:offset+p.size].reshape(v,u),
                      flags=cv.INTER_CUBIC,borderMode=cv.BORDER_REPLICATE)
        offset += p.size
    return dst


def picture(shots, fps, w, h, stream, scratch):
    size = w*h*3//2
    for index,s in enumerate(shots):
        tail = shots[index+1]['head'] if index+1<len(shots) else 0
        moves = s['camera']
        if moves:
            f,x,y,z = np.asarray(moves).T
            steps = np.column_stack([np.interp(np.arange(s['n']),f,val) for val in (x,y,z)])
        # Seek just before the requested PTS, dropping frames earlier than the seek.
        seek = max(0.,float((s['first']-Fraction(1,4))/fps))
        cmd = ['ffmpeg','-nostdin','-v','error','-xerror','-ss',f'{seek:.9f}','-i',s['file'],
               '-map','0:V:0','-frames:v',str(s['n']),'-fps_mode','passthrough',
               '-pix_fmt','yuv420p','-f','rawvideo','-']
        with sp.Popen(cmd,stdout=sp.PIPE) as src:
            try:
                for j in range(s['n']):
                    b = src.stdout.read(size)
                    require(len(b)==size, f"{s['id']}: short video")
                    a = np.frombuffer(b,np.uint8)
                    if moves:
                        a = transform(a,*steps[j],w,h)
                    if j<s['head']:
                        q = dissolve(j,0,0,s['head'])
                        prev = np.frombuffer(scratch.read(size),np.uint8)
                        a = cv.addWeighted(prev.reshape(-1,w),1-q,a.reshape(-1,w),q,0)
                    if j>=s['n']-tail:
                        if j==s['n']-tail:
                            scratch.seek(0)
                        scratch.write(a)
                    else:
                        stream.write(a)
                require(src.wait()==0,'Source decode failed')
            finally:
                if src.poll() is None:
                    src.kill()
        scratch.seek(0)


def metadata(path, chapters, fps, frames):
    lines = [';FFMETADATA1']
    for (start,label),(end,_) in zip(chapters, chapters[1:]+[(frames,'')]):
        value = ''.join(('\\' if c in '\\#;=' else '')+c for c in label)
        lines.extend(['[CHAPTER]',f'TIMEBASE=1/{fps.numerator}',
                      f'START={start*fps.denominator}',f'END={end*fps.denominator}',
                      'title='+value])
    path.write_text('\n'.join(lines)+'\n',encoding='utf-8')


def render(plan, output, mode='full', player=None, layer=None, crf=14):
    require(output.suffix.lower()=='.mp4' and not output.exists() and not output.is_symlink(),
            'Supply an unused .mp4 path')
    require(0<=crf<=51, 'Invalid x264 CRF')
    title, fps, w, h, shots, chapters = cuts(json.loads(plan.read_text(encoding='utf-8')),
                                            plan.resolve().parent,mode,player)
    verify_inputs(shots,fps,w,h)
    frames = shots[-1]['end']
    options = ['-map','0:v:0']
    if layer:
        v, = json.loads(sp.check_output(['ffprobe','-v','error','-select_streams','V',
            '-show_streams','-of','json',layer]))['streams']
        require((v['width'],v['height'],Fraction(v['avg_frame_rate']),int(v['nb_frames']))==
                (w,h,fps,frames) and v['pix_fmt'].startswith(('yuva','gbrap','rgba','bgra'))
                and float(v['start_time'])==0, 'Need a full-length, aligned alpha overlay')
        options = ['-i',layer,'-filter_complex',
                   '[0:v][3:v]overlay=repeatlast=0:eof_action=pass:format=yuv420[v]','-map','[v]']
    with tempfile.TemporaryDirectory(dir=output.parent,prefix='.rallies-') as name:
        folder = Path(name)
        pcm, meta = folder/'mix.f32', folder/'chapters.txt'
        mix(shots,fps,pcm)
        metadata(meta,chapters,fps,frames)
        cmd = ['ffmpeg','-nostdin','-n','-v','error','-xerror','-f','rawvideo',
               '-video_size',f'{w}x{h}','-pixel_format','yuv420p','-framerate',str(fps),'-i','-',
               '-ar','48000','-ac','2','-f','f32le','-i',pcm,'-f','ffmetadata','-i',meta,
               *options,'-map','1:a:0','-map_chapters','2','-metadata','title='+title,
               '-c:v','libx264','-preset','fast','-crf',str(crf),'-pix_fmt','yuv420p',
               '-video_track_timescale',str(fps.numerator),'-color_range','tv','-colorspace','bt709',
               '-color_primaries','bt709','-color_trc','bt709','-c:a','aac','-b:a','320k',
               '-movflags','+faststart',output.resolve()]
        with (folder/'tail.yuv').open('w+b') as scratch, sp.Popen(cmd,stdin=sp.PIPE) as enc:
            picture(shots,fps,w,h,enc.stdin,scratch)
            enc.stdin.close()
            require(enc.wait()==0,'Encoding failed')
    report = check(output,fps,frames,w,h)
    actual = json.loads(sp.check_output(['ffprobe','-v','error','-show_chapters',
                                         '-of','json',output]))['chapters']
    if len(actual)!=len(chapters) or any(abs(float(c['start_time'])-float(t/fps))>.002
            or c['tags']['title']!=label for c,(t,label) in zip(actual,chapters)):
        report['flags'].append('chapter_mismatch')
    report.update(fps=str(fps), chapters=chapters, output=str(output),
                  cuts=[{k:s[k] for k in ('id','first','n','start','end','head')} for s in shots])
    return report


if __name__=='__main__':
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('plan',type=Path)
    p.add_argument('output',type=Path)
    p.add_argument('--mode',choices=['full','highlights','featured','player'],default='full')
    p.add_argument('--player')
    p.add_argument('--layer',type=Path)
    p.add_argument('--crf',type=int,default=14)
    try:
        result = render(**vars(p.parse_args()))
        print(json.dumps(result,ensure_ascii=False,indent=2))
        raise SystemExit(1 if result['flags'] else 0)
    except (ValueError,TypeError,KeyError,ZeroDivisionError,OSError,sp.CalledProcessError,cv.error) as exc:
        p.error(str(exc))
