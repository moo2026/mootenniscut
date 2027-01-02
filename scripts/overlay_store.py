"""Immutable, reusable transparent subclips with a frame-aligned FCPXML placement map."""
import hashlib
import json
import os
import subprocess as sp
import tempfile
import xml.etree.ElementTree as ET
from fractions import Fraction
from pathlib import Path

import PIL
import overlay
from timeline import require, timecode


def digest(path):
    h = hashlib.sha256()
    with path.open('rb') as src:
        while block := src.read(1024 * 1024):
            h.update(block)
    return h.hexdigest()


def pieces(plan):
    """Yield layer number, timeline offset, local plan and normalized line data."""
    lines = overlay.validate(plan)
    rate = Fraction(plan['fps'])
    shape = dict(width=plan['width'], height=plan['height'], fps=str(rate))
    if plan.get('speed') is not None:
        s = plan['speed']
        count = s['out'] - s['in']
        speed = {'kmh': s['kmh'], 'in': 0, 'out': count}
        yield 2, s['in'], dict(shape, frames=count, speed=speed), {}
    # Keep all simultaneous fades in one mask. Carry the approaching transition
    # even when it starts after a cropped piece ends.
    fall = overlay.timing(plan)[3]
    blocks = iter(overlay.hide_ranges(plan))
    block = next(blocks,None)
    groups = []
    for t in sorted(lines):
        while block and block[1] <= t:
            block = next(blocks,None)
        stop = block[0] if block else None
        if not groups or groups[-1][0] != stop or t-groups[-1][1][-1] >= fall:
            groups.append((stop,[]))
        groups[-1][1].append(t)
    for stop,times in groups:
        start = times[0]
        end = min(stop if stop is not None else plan['frames'], times[-1]+fall)
        local = {t-start: lines[t] for t in times}
        item = dict(shape,frames=end-start)
        if stop is not None and stop-end < fall:
            item['hide_trails'] = [[stop-start,stop-start+1]]
        yield 1, start, item, local


def bounds(local, lines):
    """Preserve source pixel density. Align crop edges to compression blocks."""
    w, h = local['width'], local['height']
    if lines:
        points = [p for a, b, _ in lines.values() for p in (a, b)]
        xs = [round(x*(w-1)) for x, _ in points]
        ys = [round(y*(h-1)) for _, y in points]
        left, top, right, bottom = min(xs), min(ys), max(xs)+1, max(ys)+1
    else:
        # Identical glyph bounds across fade frames. Measure at full opacity.
        sample = dict(local, fps='1', frames=1,
                      speed={'in': 0, 'out': 1, 'kmh': local['speed']['kmh']})
        box = next(overlay.frames(sample, {})).getchannel('A').getbbox()
        require(box, 'No visible text in canvas')
        left, top, right, bottom = box
    margin = 16 + h//120
    def edge(a, b, limit):
        lo = max(0, (a-margin)//16*16)
        hi = min(limit, (b+margin+15)//16*16)
        hi = min(limit, max(hi, lo+64))
        return max(0, min(lo, hi-64)), hi
    x0, x1 = edge(left, right, w)
    y0, y1 = edge(top, bottom, h)
    return x0, y0, x1, y1


def materialize(folder, version, local, lines, box):
    payload = json.dumps([version, local, lines, box], sort_keys=True,
                         allow_nan=False, separators=(',', ':')).encode()
    key = hashlib.sha256(payload).hexdigest()
    media = folder / (key+'.mov')
    record = folder / (key+'.json')
    if media.exists() or record.exists():
        require(media.is_file() and record.is_file() and not media.is_symlink()
                and not record.is_symlink(), 'Incomplete overlay entry: '+key)
        info = json.loads(record.read_text(encoding='utf-8'))
        require(info['key'] == key and info['sha256'] == digest(media),
                'Existing media changed. Preserve it and use a fresh library: '+key)
        return media, True
    with tempfile.TemporaryDirectory(dir=folder, prefix='.render-') as staging:
        temp = Path(staging) / media.name
        raw = (image.crop(box) for image in overlay.frames(local, lines))
        overlay.encode(raw, local['fps'], temp)
        v, = json.loads(sp.check_output([
            'ffprobe', '-v', 'error', '-show_streams', '-of', 'json', temp
        ]))['streams']
        require(v['codec_name']=='prores' and v['pix_fmt'].startswith('yuva')
                and (v['width'], v['height'])==(box[2]-box[0], box[3]-box[1])
                and int(v['nb_frames'])==local['frames']
                and Fraction(v['avg_frame_rate'])==Fraction(local['fps']),
                'Invalid crop geometry, alpha, timing or count')
        info = dict(key=key, sha256=digest(temp), frames=local['frames'], crop=box)
        meta = Path(staging) / record.name
        meta.write_text(json.dumps(info, sort_keys=True), encoding='utf-8')
        # Only one writer per library. Never replace existing connected media.
        require(not media.exists() and not record.exists(), 'Concurrent render')
        temp.rename(media)
        meta.rename(record)
    return media, False


def publish(plan, output, folder):
    """Create a standalone overlay project. Does not edit the user's cut."""
    require(folder.is_dir(), 'Choose an existing, persistent media directory')
    require(output.suffix == '.fcpxml' and not output.exists(), 'Use a new .fcpxml path')
    folder = folder.resolve()
    todo = list(pieces(plan))
    require(todo, 'No visible intervals')
    w, h, fps = plan['width'], plan['height'], Fraction(plan['fps'])
    version = [digest(Path(__file__)), digest(Path(overlay.__file__)), PIL.__version__]
    root = ET.Element('fcpxml', version='1.13')
    ET.SubElement(ET.SubElement(root,'import-options'),'option',key='copy assets',value='0')
    resources = ET.SubElement(root,'resources')
    formats, assets = {}, {}
    def fmt(width, height):
        size = width, height
        if size not in formats:
            ref = 'f'+str(len(formats)+1)
            formats[size] = ref
            ET.SubElement(resources,'format',id=ref,width=str(width),height=str(height),
                          frameDuration=timecode(1,fps),colorSpace='1-1-1 (Rec. 709)')
        return formats[size]
    event = ET.SubElement(ET.SubElement(root,'library'),'event',name=output.stem)
    project = ET.SubElement(event,'project',name=output.stem)
    length = timecode(plan['frames'],fps)
    seq = ET.SubElement(project,'sequence',format=fmt(w,h),duration=length,tcStart='0s')
    gap = ET.SubElement(ET.SubElement(seq,'spine'),'gap',start='0s',offset='0s',duration=length)
    hits = 0
    lock = folder / '.overlay-writer.lock'
    with lock.open('x'):
        try:
            for lane, start, local, lines in sorted(todo, key=lambda item: item[1]):
                box = bounds(local,lines)
                path, hit = materialize(folder,version,local,lines,box)
                hits += int(hit)
                a,b,c,d = box
                span = timecode(local['frames'],fps)
                if path not in assets:
                    ref = 'r'+str(len(assets)+1)
                    assets[path] = ref
                    asset = ET.SubElement(resources,'asset',id=ref,format=fmt(c-a,d-b),
                        name=path.stem,start='0s',duration=span,hasVideo='1',videoSources='1')
                    ET.SubElement(asset,'media-rep',kind='original-media',src=path.as_uri())
                clip = ET.SubElement(gap,'asset-clip',ref=assets[path],lane=str(lane),
                    name=('Serve' if lane==2 else 'Trail')+f' {start}',
                    offset=timecode(start,fps),duration=span,start='0s')
                ET.SubElement(clip,'adjust-conform',type='none')
                ET.SubElement(clip,'adjust-transform',position=f'{(a+c-w)*50/h:.10f} {(h-b-d)*50/h:.10f}')
            ET.indent(root)
            xml = ET.tostring(root,encoding='unicode')
            ET.fromstring(xml)
            with output.open('x',encoding='utf-8') as f:
                f.write('<?xml version="1.0" encoding="UTF-8"?>\n<!DOCTYPE fcpxml>\n'+xml+'\n')
        finally:
            lock.unlink()
    return dict(clips=len(todo), reused=hits, rendered=len(todo)-hits,
                unique_files=len(assets), media_bytes=sum(p.stat().st_size for p in assets))
