"""Compare two unretimed FCPXML primary storylines using original media and source time."""
import argparse
import json
import unicodedata
import xml.etree.ElementTree as ET
from collections import Counter
from fractions import Fraction
from pathlib import Path
from urllib.parse import unquote, urlsplit

def timeline(path, name=None):
    path = Path(path)
    root = ET.parse(path / 'Info.fcpxml' if path.is_dir() else path)
    projects = [p for p in root.findall('.//project') if name is None or p.get('name') == name]
    if len(projects) != 1:
        raise ValueError('Select exactly one project with --before-name or --after-name')
    seq = projects[0].find('sequence')
    resources = {r.get('id'):r for r in root.find('resources')}
    step = resources[seq.attrib['format']].attrib['frameDuration']
    fps = 1 / Fraction(step.removesuffix('s'))
    def frame(value):
        n = Fraction(value.removesuffix('s')) * fps
        if n.denominator != 1:
            raise ValueError('Non-frame-aligned source')
        return int(n)
    cuts = []
    for c in seq.find('spine'):
        if c.tag in ('transition','gap'):
            continue
        if c.tag != 'asset-clip' or c.find('timeMap') is not None or c.get('enabled')=='0':
            raise ValueError('Use a flat, enabled, normal-speed primary storyline')
        asset = resources[c.attrib['ref']]
        original = asset.find("media-rep[@kind='original-media']")
        if original is None:
            raise ValueError('Missing original media reference')
        if frame(resources[asset.attrib['format']].attrib['frameDuration']) != 1:
            raise ValueError('Mixed frame rates')
        url = urlsplit(original.attrib['src'])
        if url.scheme != 'file' or url.netloc not in ('','localhost'):
            raise ValueError('Only local media references are supported')
        key = unicodedata.normalize('NFC',unquote(url.path))
        start = frame(c.get('start','0s')) - frame(asset.get('start','0s'))
        end = start + frame(c.attrib['duration'])
        cuts.append((key,start,end,c.get("name") or asset.get("name")))
    if not cuts:
        raise ValueError('Empty primary storyline')
    return fps,cuts

def compare(old,new):
    # Connected components keep splits, merges and repeated footage out of trim statistics.
    rows = old + new
    n = len(old)
    graph = [set() for _ in rows]
    for i,(src,a,b,*_) in enumerate(old):
        for j,(other,x,y,*_) in enumerate(new,n):
            if src == other and max(a,x)<min(b,y):
                graph[i].add(j)
                graph[j].add(i)
    def describe(row):
        path, start, end, *names = row
        return dict(clip=names[0] if names else None, media=Path(path).name,
                    source_frames=[start, end])

    events = []
    seen = set()
    for i in range(len(rows)):
        if i in seen:
            continue
        group, todo = set(), {i}
        while todo:
            k = todo.pop()
            group.add(k)
            todo.update(graph[k]-group)
        seen.update(group)
        left = sorted(k for k in group if k<n)
        right = sorted(k-n for k in group if k>=n)
        rec = dict(before=[k+1 for k in left],after=[k+1 for k in right])
        rec.update(before_clips=[describe(old[k]) for k in left],
                   after_clips=[describe(new[k]) for k in right])
        if not left:
            kind = 'added'
        elif not right:
            kind = 'removed'
        elif len(left)==len(right)==1:
            _,a,b = old[left[0]][:3]
            _,x,y = new[right[0]][:3]
            rec.update(in_delta=x-a,out_delta=y-b)
            kind = 'same_range' if (a,b)==(x,y) else 'trimmed'
        else:
            kind = 'one_to_many' if len(left)==1 else 'many_to_one' if len(right)==1 else 'complex'
        events.append(dict(kind=kind,**rec))
    return dict(counts=dict(Counter(e['kind'] for e in events)),events=events)

def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('before')
    p.add_argument('after')
    p.add_argument('--before-name')
    p.add_argument('--after-name')
    args = p.parse_args()
    try:
        fps,old = timeline(args.before,args.before_name)
        fps2,new = timeline(args.after,args.after_name)
        if fps != fps2:
            raise ValueError('Different timeline rates')
        result = compare(old,new)
        if not any(e['before'] and e['after'] for e in result['events']):
            raise ValueError('No source overlap. Check relinking or project selection')
        print(json.dumps(dict(fps=str(fps),**result),indent=2,ensure_ascii=False))
    except (ValueError,OSError,KeyError,ET.ParseError,AttributeError,ZeroDivisionError) as err:
        p.error(str(err))

if __name__=='__main__':
    main()
