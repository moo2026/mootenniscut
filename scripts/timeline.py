"""Shared frame-based rally decisions and media checks. Standard library only."""
import json
import math
import os
import subprocess as sp
from fractions import Fraction
from pathlib import Path

MODES = ('full', 'highlights', 'featured', 'player')


def selection_args(parser):
    parser.add_argument('--mode', choices=MODES, default='full')
    parser.add_argument('--player', help='Required for featured and player modes only')


def read_plan(path):
    def unique(items):
        data = {}
        for key, value in items:
            require(key not in data, f'Duplicate JSON key: {key}')
            data[key] = value
        return data
    data = json.loads(path.read_text(encoding='utf-8-sig'), object_pairs_hook=unique)
    require(isinstance(data, dict), 'Expected a JSON object')
    return data


def publish_new(staged, output):
    """Reserve the destination exclusively, including on volumes without hard links."""
    with output.open('xb') as reservation:
        empty = os.fstat(reservation.fileno())
    try:
        staged.replace(output)
    except OSError:
        # Remove only our own empty reservation, never an existing export.
        if output.exists() and os.path.samestat(empty, output.lstat()) and not output.stat().st_size:
            output.unlink()
        raise


def label(value):
    return isinstance(value, str) and value.isprintable() and value.strip() == value and bool(value)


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
    videos = [t for t in tracks if t['codec_type'] == 'video'
          and not t.get('disposition', {}).get('attached_pic')]
    audios = [t for t in tracks if t['codec_type'] == 'audio']
    require(len(videos) == len(audios) == 1, f'{path.name}: expected one video and one audio track')
    v, a = videos[0], audios[0]
    require('nb_frames' in v, f'{path.name}: missing frame count, conform source first')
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
    for key in keys:
        require(isinstance(key, (list, tuple)) and len(key) == 4, 'Use camera keys [frame,x,y,zoom]')
        frame, x, y, z = key
        require(integer(frame) and previous < frame < length, 'Bad camera time')
        require(all(type(n) in (int,float) and math.isfinite(n) for n in (x,y,z))
                and 0<=x<=1 and 0<=y<=1 and 1<=z<=8, 'Bad camera coordinates')
        previous = frame
    require(keys[0][0]==0 and keys[-1][0]==length-1, 'Cover both ends of the shot')

def validate_mode(mode, player):
    personal = mode in ('player', 'featured')
    require(mode in MODES and (label(player) if personal else player is None),
            'Use --player NAME only for player or featured mode')


def decision(point, mode, player):
    """Return one reason code. A manual exclusion takes priority in every cut."""
    validate_mode(mode, player)
    pid = point.get('id', '?')
    require(type(point['keep']) is bool and type(point['highlight']) is bool,
            f'{pid}: use boolean keep and highlight')
    for field in ('featured', 'winners'):
        names = point[field]
        if field == 'winners' and names is None:
            continue
        require(isinstance(names, list) and all(map(label, names)) and len(set(names)) == len(names),
                f'{pid}: use distinct, trimmed names in {field}')
    if not point['keep']:
        return 'excluded'
    if mode == 'highlights' and not point['highlight']:
        return 'not_highlight'
    if mode in ('featured', 'player') and player not in point['featured']:
        return 'not_featured'
    if mode == 'player':
        if not point['winners']:
            return 'unknown_result'
        if player not in point['winners']:
            return 'not_winner'
    return 'selected'


def selected(point, mode, player):
    return decision(point, mode, player) == 'selected'


def decisions(plan, mode, player):
    validate_mode(mode, player)
    result = {}
    require(isinstance(plan['rallies'], list) and plan['rallies'], 'Expected a nonempty rallies list')
    for point in plan['rallies']:
        require(isinstance(point, dict), 'Expected a rally object')
        pid = point['id']
        require(label(pid) and pid not in result, f'Duplicate or invalid rally id: {pid!r}')
        result[pid] = decision(point, mode, player)
    return result


def _review(plan, base, mode, player, *, direct, allow_empty):
    require(isinstance(plan, dict) and label(plan['title']), 'Expected a nonempty title')
    require(isinstance(plan['fps'], str), 'Use an exact rate string')
    fps = Fraction(plan['fps'])
    w, h = plan['width'], plan['height']
    require(0 < fps <= 240 and integer(w) and integer(h) and min(w,h) > 0, 'Invalid format')
    reasons = decisions(plan, mode, player)
    title = ' · '.join(filter(None, (plan['title'], mode, player)))
    sources = plan['sources']
    require(isinstance(sources, dict), 'Expected a sources object')
    media, used, rows = {}, {}, []
    for point in plan['rallies']:
        pid = point['id']
        if reasons[pid] != 'selected':
            continue
        require(isinstance(point.get('parts'), list) and point['parts'], f'{pid}: missing shots')
        if point.get('chapter') is not None:
            require(label(point['chapter']), f'{pid}: invalid chapter')
        for i, part in enumerate(point['parts']):
            where = f'{pid}.{i+1}'
            require(isinstance(part, dict), f'{where}: expected a part object')
            key = part.get('src')
            require(label(key) and key in sources, f'{where}: unknown source {key!r}')
            if key not in media:
                src = sources[key]
                require(isinstance(src, dict) and label(src.get('file')), f'{where}: missing media path')
                count, tc = src.get('frames'), src.get('start_frame', 0 if direct else None)
                require(integer(count) and count and integer(tc), f'{key}: check frames and start_frame')
                media[key] = (base / src['file']).resolve(), count, tc
            path, count, tc = media[key]
            a, b = part.get('in'), part.get('out')
            require(integer(a) and integer(b) and a < b <= count,
                    f'{where}: invalid source range [{a},{b}) on {key} ({count} frames)')
            used.setdefault(path, []).append((a,b,where))
            camera = part.get('camera')
            require(camera is None or isinstance(camera, list), f'{where}: expected camera keyframes')
            validate_camera(camera, b-a)
            rows.append((point,i,part,path,count,tc))

    # Sort for overlap detection only. The editor's order stays intact.
    for path, spans in used.items():
        spans.sort()
        for (_, end, previous), (start, _, current) in zip(spans, spans[1:]):
            require(start >= end, f'{current}: source overlaps {previous} on {path.name}')
    require(rows or allow_empty, 'No eligible rallies')
    return title, fps, w, h, rows, reasons


def reviewed(plan, base, mode, player, *, direct=False):
    return _review(plan, base, mode, player, direct=direct, allow_empty=False)[:5]


def plan_cut(plan, base, mode='full', player=None, *, allow_empty=False):
    title, fps, w, h, rows, reasons = _review(plan, base, mode, player, direct=True, allow_empty=allow_empty)
    require(w%2 == h%2 == 0, '4:2:0 needs even dimensions')
    end, shots, chapters = 0, [], []
    for point, i, part, path, count, _ in rows:
        key = point['id']
        n = part['out']-part['in']
        # Overlap is allowed only for the reviewed pair of rally IDs.
        head = 0
        if not i:
            edges = point.get('dissolve_from', {})
            require(isinstance(edges, dict) and all(label(k) and k != key and integer(v)
                                                   for k, v in edges.items()),
                    f'{key}: expected previous rally IDs mapped to safe overlap frames')
            if shots:
                prev = shots[-1]
                head = edges.get(prev['id'], 0)
                require(head+prev['head'] < prev['n'], f'{key}: overlapping transitions')
            require(head < n, f'{key}: transition consumes the shot')
            chapter = point.get('chapter') or key
            chapters.append((end-head+head//2,chapter))
        start = end-head
        end = start+n
        shots.append(dict(id=key, src=part['src'], part=i+1, file=path, count=count, first=part['in'], n=n,
                          head=head, start=start, end=end, camera=part.get('camera')))
    return title, fps, w, h, shots, chapters, reasons


def cuts(plan, base, mode='full', player=None):
    return plan_cut(plan, base, mode, player)[:6]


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
            seen[path] = m
        require(seen[path]['frames']==s['count'], f'{path.name}: frame count differs from plan')
        duration = seen[path].get('audio_length')
        if duration is not None:
            _, pos, length, _ = audio_span(s, fps)
            end = pos + length
            require(round(Fraction(duration)*48000) >= end-1,
                    f"{s['id']}: audio ends before the selected out point on {path.name}")


def samples(frame, fps):
    return round(frame*48000/fps)


def audio_span(shot, fps):
    """Round once on each clock, just as the decoder and output mixer do."""
    start = samples(shot['start'], fps)
    length = samples(shot['end'], fps) - start
    fade = samples(shot['start'] + shot['head'], fps) - start
    return start, samples(shot['first'], fps), length, fade


def cut_report(shots):
    fields = ('id', 'src', 'part', 'first', 'n', 'start', 'end', 'head')
    return [{k: shot[k] for k in fields} for shot in shots]
