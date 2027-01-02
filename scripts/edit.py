"""Build an editable FCPXML rough cut from reviewed rally boundaries."""
import argparse
import subprocess as sp
import xml.etree.ElementTree as ET
from fractions import Fraction
from pathlib import Path

from timeline import (integer, probe, read_plan, require, reviewed, selected,
                      selection_args, timecode, validate_camera)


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
    selection_args(p)
    p.add_argument('--offline',action='store_true',help='Skip media probe for synthetic examples')
    args = p.parse_args()
    try:
        plan = read_plan(args.plan)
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
