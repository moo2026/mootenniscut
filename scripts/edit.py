"""Build an editable FCPXML rough cut from reviewed rally boundaries."""
import argparse
import json
import math
import subprocess as sp
import xml.etree.ElementTree as ET
from fractions import Fraction
from pathlib import Path

def require(ok, message):
    if not ok:
        raise ValueError(message)

def integer(n):
    return type(n) is int and n >= 0

def timecode(n, fps):
    return str(Fraction(n) / fps) + 's'

def probe(path):
    path = Path(path).resolve(strict=True)
    require(path.is_file(), "Expected a regular media file")
    info = json.loads(sp.check_output([
        'ffprobe', '-v', 'error', '-show_streams', '-show_format', '-of', 'json', str(path)
    ]))
    tracks = info['streams']
    v, = [t for t in tracks if t['codec_type'] == 'video'
          and not t.get('disposition', {}).get('attached_pic')]
    a, = [t for t in tracks if t['codec_type'] == 'audio']
    require(a['channels']==2 and a['sample_rate']=='48000', 'Expected 48 kHz stereo')
    require(v.get('sample_aspect_ratio','1:1') in ('1:1','N/A'), 'Expected square pixels')
    require(not v.get('tags',{}).get('rotate') and not any(
        i.get('rotation',0) for i in v.get('side_data_list',[])), 'Normalize rotation first')
    for field in ('color_transfer','color_space','color_primaries'):
        require(v.get(field) in ('bt709','unknown','unspecified',None), 'Confirm Rec.709 or conform first')
    rate = Fraction(v['avg_frame_rate'])
    require(rate > 0 and rate == Fraction(v['r_frame_rate']), 'Check variable frame rate')
    tc = next((s['tags']['timecode'] for s in tracks + [info['format']]
               if 'timecode' in s.get('tags',{})), None)
    return dict(width=v['width'],height=v['height'],fps=str(rate),
                frames=int(v['nb_frames']),timecode=tc,
                video_start=v.get('start_time'), audio_start=a.get('start_time'),
                audio_length=a.get('duration'), color_range=v.get('color_range'),
                pix_fmt=v.get('pix_fmt'), fields=v.get('field_order'))

def validate_camera(keys, length):
    if not keys:
        return
    previous = -1
    for frame, x, y, z in keys:
        require(integer(frame) and previous < frame < length, 'Bad camera time')
        require(all(type(n) in (int,float) and math.isfinite(n) for n in (x,y,z))
                and 0<=x<=1 and 0<=y<=1 and 1<=z<=8, 'Bad camera coordinates')
        previous = frame
    require(keys[0][0]==0 and keys[-1][0]==length-1, 'Cover both ends of the shot')

def camera(clip, keys, start, length, fps, aspect):
    if not keys:
        return
    validate_camera(keys, length)
    values = []
    for frame, x, y, z in keys:
        bound = (z-1)*50
        def clamp(u):
            return max(-bound,min(bound,u))
        px = clamp((.5-x)*100*z)*aspect
        py = clamp((y-.5)*100*z)
        values.append((timecode(start+frame,fps), f'{px:.8f} {py:.8f}', f'{z:.8f} {z:.8f}'))
    transform = ET.SubElement(clip,'adjust-transform',position=values[0][1],scale=values[0][2])
    for col,name in enumerate(('position','scale'),1):
        param = ET.SubElement(transform,'param',name=name)
        anim = ET.SubElement(param,'keyframeAnimation')
        for row in values:
            ET.SubElement(anim,'keyframe',time=row[0],value=row[col])

def selected(point, mode, player):
    require(type(point['keep']) is bool and type(point['highlight']) is bool, 'Use boolean decisions')
    for k in ['featured','winners']:
        if k=='winners' and point[k] is None:
            continue
        require(isinstance(point[k],list) and all(isinstance(n,str) and n.strip()
                for n in point[k]), 'Use player lists or null for an unknown result')
    if not point['keep']:
        return False
    if mode=='featured':
        return player in point['featured']
    if mode=='player':
        return player in point['featured'] and player in (point['winners'] or [])
    return mode=='full' or point['highlight']

def reviewed(plan, base, mode, player, *, direct=False):
    require(isinstance(plan['fps'],str),'Use an exact rate string')
    fps = Fraction(plan['fps'])
    w,h = plan['width'],plan['height']
    require(0<fps<=240 and integer(w) and integer(h) and min(w,h)>0, 'Invalid format')
    require(mode in ('full','highlights','player','featured') and (mode in ('player','featured'))==bool(player),
            'Use --player NAME only for player or featured mode')
    title = plan['title']+' · '+mode+(' · '+player if player else '')
    ids,used,rows = set(),{},[]
    for point in plan['rallies']:
        pid = point['id']
        require(isinstance(pid,str) and pid.strip() and pid not in ids, 'Duplicate or empty rally id')
        ids.add(pid)
        if not selected(point,mode,player):
            continue
        require(point['parts'], f'{pid}: missing shots')
        for i,part in enumerate(point['parts']):
            key = part['src']
            src = plan['sources'][key]
            f = (base / src['file']).resolve()
            a,b = part['in'],part['out']
            count,tc = src['frames'],src.get('start_frame',0) if direct else src['start_frame']
            require(all(integer(x) for x in (a,b,count,tc)) and a<b<=count,
                    f'{pid}: invalid source range')
            require(not any(max(a,x)<min(b,y) for x,y in used.setdefault(f,[])),
                    f'{pid}: duplicate source interval')
            used[f].append((a,b))
            validate_camera(part.get('camera'), b-a)
            rows.append((point,i,part,f,count,tc))
    require(rows, 'No eligible rallies')
    return title,fps,w,h,rows

def build(plan, base, mode='full', player=None, offline=False):
    title,fps,w,h,rows = reviewed(plan,base,mode,player)
    root = ET.Element('fcpxml',version='1.13')
    opts = ET.SubElement(root,'import-options')
    ET.SubElement(opts,'option',key='copy assets',value='0')
    res = ET.SubElement(root,'resources')
    ET.SubElement(res,'format',id='r1',width=str(w),height=str(h),
                  frameDuration=timecode(1,fps),colorSpace='1-1-1 (Rec. 709)')
    event = ET.SubElement(ET.SubElement(root,'library'),'event',name=title)
    project = ET.SubElement(event,'project',name=title)
    seq = ET.SubElement(project,'sequence',format='r1',tcStart='0s',tcFormat='NDF',
                        audioLayout='stereo',audioRate='48k')
    spine = ET.SubElement(seq,'spine')
    cursor = 0
    refs = {}
    for point,i,part,f,count,tc in rows:
        key,pid = part['src'],point['id']
        a,b = part['in'],part['out']
        if key not in refs:
            if not offline:
                info = probe(f)
                require((info['width'],info['height'],Fraction(info['fps']),info['frames'])==
                        (w,h,fps,count),f'{key}: media format or length mismatch')
                if info['timecode'] and info['timecode'] not in ('00:00:00:00','00:00:00;00'):
                    require(tc>0,'Confirm nonzero source start_frame in an FCP snapshot')
            refs[key] = 'r'+str(len(refs)+2)
            asset = ET.SubElement(res,'asset',id=refs[key],name=f.stem,format='r1',
                start=timecode(tc,fps),duration=timecode(count,fps),hasVideo='1',
                videoSources='1',hasAudio='1',audioSources='1',audioChannels='2',audioRate='48000')
            ET.SubElement(asset,'media-rep',kind='original-media',src=f.as_uri())
        start = a+tc
        clip = ET.SubElement(spine,'asset-clip',ref=refs[key],name=f'{pid}.{i+1}',
            offset=timecode(cursor,fps),start=timecode(start,fps),duration=timecode(b-a,fps))
        camera(clip,part.get('camera'),start,b-a,fps,w/h)
        if i==0 and point.get('chapter'):
            ET.SubElement(clip,'chapter-marker',start=timecode(start,fps),
                          duration=timecode(1,fps),value=point['chapter'])
        cursor += b-a
    require(cursor>0, 'No eligible rallies')
    seq.set('duration',timecode(cursor,fps))
    ET.indent(root)
    return root

def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('plan',type=Path)
    p.add_argument('output',type=Path)
    p.add_argument('--mode',choices=['full','highlights','player','featured'],default='full')
    p.add_argument('--player')
    p.add_argument('--offline',action='store_true',help='Skip media probe for synthetic examples')
    args = p.parse_args()
    try:
        plan = json.loads(args.plan.read_text(encoding='utf-8'))
        root = build(plan,args.plan.resolve().parent,args.mode,args.player,args.offline)
        xml = ET.tostring(root,encoding='unicode')
        ET.fromstring(xml)
        with args.output.open('x',encoding='utf-8') as out:
            out.write('<?xml version="1.0" encoding="UTF-8"?>\n<!DOCTYPE fcpxml>\n'+xml+'\n')
        print(args.output,root.find('.//sequence').get('duration'))
    except (ET.ParseError,ValueError,TypeError,OSError,KeyError,ZeroDivisionError,sp.CalledProcessError) as e:
        p.error(str(e))

if __name__=='__main__':
    main()
