"""Moo TennisCut · 网球回合剪辑"""
import importlib
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys

COMMANDS = {
    'scan': ('scan', '定位运动窗口'),
    'plan': ('plan', '按原编号预检选球和剪点'),
    'review': ('render', '输出原编号试看'),
    'render': ('render', '导出并检查 MP4'),
    'overlay': ('overlay', '复核或渲染球迹'),
    'check': ('check_video', '解码检查已有成片'),
    'edit': ('edit', '导出 FCPXML 初剪'),
    'compare': ('compare', '对照手剪前后剪点'),
    'score': ('selection_scores', '从标准输入读取历史选球样本，按场回测'),
}


def doctor():
    """Inspect the actual interpreter and FFmpeg encoders without writing media."""
    packages = {}
    for name in ('numpy', 'cv2', 'PIL', 'scipy', 'sklearn'):
        try:
            packages[name] = importlib.import_module(name).__version__
        except Exception as exc:
            packages[name] = None
            print(f'{name}: {exc}', file=sys.stderr)
    found = set()
    for tool in ('ffmpeg', 'ffprobe'):
        if shutil.which(tool):
            try:
                text = subprocess.check_output([tool, '-hide_banner',
                    '-encoders' if tool == 'ffmpeg' else '-version'], text=True)
                found.add(tool)
                if tool == 'ffmpeg':
                    found.update(row.split()[1] for row in text.splitlines() if len(row.split()) >= 2)
            except (OSError, subprocess.CalledProcessError) as exc:
                print(exc, file=sys.stderr)
    needed = ('ffmpeg', 'ffprobe', 'libx264', 'aac', 'prores_ks')
    core = sys.version_info >= (3, 10)
    render = bool(core and all(name in found for name in needed[:4])
                  and packages['numpy'] and packages['cv2'])
    print(json.dumps(dict(python=sys.version.split()[0], packages=packages,
                          tools={name:name in found for name in needed},
                          offline_plan=core, mp4_dependencies=render), indent=2))
    return 0 if render else 1


def main():
    if len(sys.argv) == 1 or sys.argv[1] in ('-h', '--help'):
        print(__doc__ + '\npython3 -B mootenniscut.py COMMAND [ARGS]\n')
        print('  doctor    检查本机依赖')
        for key, (_, help_text) in COMMANDS.items():
            print(f'  {key:<9} {help_text}')
        return 0
    cmd, *args = sys.argv[1:]
    if cmd == 'doctor' and not args:
        return doctor()
    if cmd not in COMMANDS:
        print('Use --help to list commands.', file=sys.stderr)
        return 2
    script = Path(__file__).resolve().parent/'scripts'/(COMMANDS[cmd][0]+'.py')
    if cmd == 'review':
        args.insert(0, '--review')
    os.execv(sys.executable, [sys.executable, '-B', str(script), *args])


if __name__ == '__main__':
    raise SystemExit(main())
