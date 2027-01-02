"""Explain an MP4 cut before encoding. By default no media is opened."""
import argparse
import json
from pathlib import Path
import subprocess as sp

from timeline import (cut_report, plan_cut, read_plan, samples, selection_args,
                      verify_inputs)


def preview(plan, base, mode='full', player=None, probe=False):
    title, fps, w, h, shots, chapters, reasons = plan_cut(plan, base, mode, player, allow_empty=True)
    if probe and shots:
        verify_inputs(shots, fps, w, h)
    n = shots[-1]['end'] if shots else 0
    fades = [[s['start'], s['start']+s['head']] for s in shots if s['head']]
    longest = max((b-a for a,b in fades), default=0)
    chosen = [key for key, reason in reasons.items() if reason == 'selected']
    # References to other, filtered-out rallies are valid. Typos are worth reviewing.
    order = {key: index for index, key in enumerate(reasons)}
    missing, later = [], []
    for point in plan['rallies']:
        pid = point['id']
        if reasons[pid] == 'selected':
            for key in point.get('dissolve_from', {}):
                if key not in order:
                    missing.append([pid, key])
                elif order[key] > order[pid]:
                    later.append([pid, key])
    return dict(title=title, mode=mode, player=player, fps=str(fps), width=w, height=h,
                total_rallies=len(reasons), selected_rallies=len(chosen), selected_ids=chosen,
                frames=n, seconds=round(float(n/fps), 6), audio_samples=samples(n, fps),
                mix_and_tail_bytes=samples(n, fps)*8 + longest*w*h*3//2,
                media_checked=bool(probe and shots), unknown_predecessors=missing,
                future_predecessors=later,
                decisions=reasons, chapters=chapters, hide_trails=fades, cuts=cut_report(shots))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('plan', type=Path)
    selection_args(parser)
    parser.add_argument('--probe', action='store_true', help='Check selected source metadata with ffprobe')
    args = parser.parse_args()
    try:
        report = preview(read_plan(args.plan), args.plan.resolve().parent,
                         args.mode, args.player, args.probe)
    except (ValueError, TypeError, KeyError, ZeroDivisionError, OSError, sp.CalledProcessError) as exc:
        parser.error(str(exc))
    print(json.dumps(report, ensure_ascii=False, indent=2))
    return int(not report['selected_rallies'] or bool(report['unknown_predecessors'] or report['future_predecessors']))


if __name__ == '__main__':
    raise SystemExit(main())
