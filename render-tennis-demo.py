#!/usr/bin/env python3
"""Render the README's silent demo from the public synthetic smoke-test fixture.

Requirements: Python 3, Pillow, ffmpeg; a Simplified Chinese Noto Sans CJK font.
Example (new scratch path, no personal media):
  python3 -B tests/smoke.py "$WORK/fixture" --direct
  python3 -B render-tennis-demo.py "$WORK/fixture" "$WORK/demo"
Set DEMO_FONT to a different CJK TrueType/OpenType font if needed.
The court is only a schematic; timeline and chapter counts derive from the synthetic MP4 exports.
"""
import json
import math
import os
from pathlib import Path
import subprocess
import sys

from PIL import Image, ImageDraw, ImageFont

fixture, out = map(Path, sys.argv[1:3])
out.mkdir(parents=True, exist_ok=False)
match = json.loads((fixture / "match.json").read_text())
rallies = match["rallies"]
source_frames = match["sources"]["A"]["frames"]
modes = ("full", "highlights", "featured", "player")
clip_lists = {}
for mode in modes:
    chapters = json.loads(subprocess.check_output([
        "ffprobe", "-v", "error", "-show_chapters", "-of", "json", fixture/(mode+".mp4")
    ]))["chapters"]
    labels = {r.get("chapter", r["id"]): r["id"] for r in rallies}
    clip_lists[mode] = [labels[c["tags"]["title"]] for c in chapters]
assert list(clip_lists.values()) == [["P01","P03"]]*3 + [["P01"]]
font_path = os.environ.get("DEMO_FONT", "/usr/share/fonts/opentype/noto/NotoSansCJK-Regular.ttc")
font_index = int(os.environ.get("DEMO_FONT_INDEX", "2"))
fonts = {}
def f(size):
    if size not in fonts:
        fonts[size] = ImageFont.truetype(font_path, size, index=font_index)
    return fonts[size]

W,H=960,540
FPS=15
# US Open-inspired palette: ink navy, court blue and sparing tennis-ball yellow.
# No event branding or official affiliation.
BG="#071A36"; PANEL="#10294B"; PAPER="#F4F7FC"; MUTED="#B3C6E1"
LIME="#D8F343"; BLUE="#89B8F7"; INACTIVE="#405779"; COURT="#1762B3"; LINE="#F5F9FF"
KEEP="#245BA2"; SURROUND="#163C59"; TRAIL="#A9D99C"
def frame(n):
    t=n/FPS
    stage=0 if t<3.4 else (1 if t<6.8 else 2)
    img=Image.new("RGB",(W,H), BG)
    d=ImageDraw.Draw(img)
    def txt(x,y,s,size=18,color=PAPER,anchor="lt"):
        d.text((x,y),s,font=f(size),fill=color,anchor=anchor)
    def rect(z,col):
        d.rectangle(z,fill=col)
    txt(42,32,"Moo TennisCut",34,PAPER)
    txt(920,40,"SYNTHETIC WORKFLOW / 0"+str(stage+1),15,MUTED, "rt")
    headings = ["01   逐分标记，保留完整回合", "02   P01 与 P03 之间叠化 18 帧", "03   同一份清单，四种剪法"]
    subheads = ["人工确认哪些回合值得保留，不猜测未知胜者。", "两个回合各 180 帧，叠化后共 342 帧。编号在第 171 帧切换。", "Blue 在 P03 有关键表现，胜方待核。个人高光保留这一分，个人得分暂不收录。"]
    txt(42,91,headings[stage],29)
    txt(44,135,subheads[stage],17,MUTED)
    if stage<2:
        # Schematic tennis court: doubles lines, net, and moving ball only.
        rect((42,170,576,388),SURROUND)
        x0,y0,x1,y1=115,190,500,365
        rect((x0,y0,x1,y1),COURT)
        d.rectangle((x0,y0,x1,y1),outline=LINE,width=2)
        for y in [212,343]: d.line((x0,y,x1,y),fill=LINE,width=2)
        cx=(x0+x1)//2; cy=(y0+y1)//2
        d.line((cx,y0,cx,y1),fill=PAPER,width=3)
        for x in [cx-104,cx+104]:
            d.line((x,212,x,343),fill=LINE,width=2)
        d.line((cx-104,cy,cx+104,cy),fill=LINE,width=2)
        # Ball's schematic path; no inferred player positions or real footage.
        p=(t*0.75)%1
        bx=133+(482-133)*(1-abs(2*p-1)); by=cy+58*math.sin(2*math.pi*p)
        for i in range(6):
            q=(p-i*0.012)%1
            qx=133+(482-133)*(1-abs(2*q-1)); qy=cy+58*math.sin(2*math.pi*q)
            d.ellipse((qx-2,qy-2,qx+2,qy+2),fill=TRAIL)
        d.ellipse((bx-6,by-6,bx+6,by+6),fill=LIME)
        for x,y,c in [(144,220,BLUE),(184,337,BLUE),(430,229,PAPER),(472,330,PAPER)]:
            d.ellipse((x-9,y-9,x+9,y+9),fill=c,outline=BG,width=2)
        txt(57,376,"球场示意 · 非实拍",12,MUTED)
        rect((598,170,918,388),PANEL)
        txt(620,187,"回合记录  /  match.json",17,MUTED)
        for i,r in enumerate(rallies):
            y=231+i*48
            color=LIME if r["keep"] else INACTIVE
            rect((622,y+1,630,y+25),color)
            txt(642,y,r["id"],18)
            txt(708,y,"保留" if r["keep"] else "跳过",17,LIME if r["keep"] else MUTED)
            txt(894,y,("Blue / Green" if r["winners"] else "胜者未判定"),14,MUTED,"rt")
        # Source timeline. Exact frame coordinates are derived from the fixture.
        x0,y0,x1=44,426,918
        txt(x0,403,("原片  ·  480 帧" if stage==0 else "正片  ·  342 帧（含叠化）"),15,MUTED)
        included=[r for r in rallies if r["keep"]] if stage==1 else rallies
        duration=342 if stage==1 else source_frames
        rect((x0,y0,x1,y0+53),PANEL)
        offset=0
        for r in included:
            part=r["parts"][0]; length=part["out"]-part["in"]
            if stage==1: length=171
            left=offset if stage==1 else part["in"]; offset+=length
            x=x0+round((x1-x0)*left/duration)
            xx=x0+round((x1-x0)*(left+length)/duration)
            rect((x+1,y0+1,xx-2,y0+52),KEEP if r["keep"] else INACTIVE)
            if r["keep"]: rect((x+1,y0+1,xx-2,y0+4),LIME)
            txt((x+xx)//2,y0+26,r["id"],18,PAPER,"mm")
        p=((t if stage==0 else t-3.4)/3.4)
        play=x0+int((x1-x0)*p)
        d.rectangle((play-1,y0-4,play+1,y0+57),fill=PAPER)
        txt(x0,491,"0",13,MUTED)
        txt(x1,491,str(duration)+" f",13,MUTED,"rt")
    else:
        # Data from real sample outputs, not a mock FCP interface.
        labels={"full":"比赛正片","highlights":"精彩集锦","featured":"Blue 个人高光","player":"Blue 个人得分"}
        for i,mode in enumerate(modes):
            y=173+i*81
            rect((42,y,918,y+72),PANEL)
            txt(61,y+14,labels[mode],21)
            txt(61,y+48,mode+".mp4",14,MUTED)
            for j,clip in enumerate(clip_lists[mode]):
                a=320+j*205
                rect((a,y+13,a+195,y+59),KEEP)

                txt(a+97,y+36,clip,19,PAPER,"mm")
            txt(895,y+25,str(len(clip_lists[mode]))+" 分",24,PAPER,"rt")
        txt(42,499,"按合成样片的实际章节核对",15,MUTED)
    for i in range(3):
        rect((801+i*40,511,834+i*40,515),LIME if i==stage else INACTIVE)
    return img

# Encode from frames via pipe, no audio track. Use ffmpeg for deterministic looping GIF.
movie=out/"tennis-demo.mp4"
cmd=["ffmpeg","-v","error","-n","-f","rawvideo","-pixel_format","rgb24","-video_size",f"{W}x{H}",
     "-framerate",str(FPS),"-i","-","-an","-c:v","libx264","-crf","23","-pix_fmt","yuv420p","-movflags","+faststart",str(movie)]
proc=subprocess.Popen(cmd,stdin=subprocess.PIPE)
for n in range(153):
    proc.stdin.write(frame(n).tobytes())
proc.stdin.close()
if proc.wait(): raise SystemExit("MP4 encoding failed")
subprocess.run(["ffmpeg","-v","error","-n","-i",str(movie),
    "-vf","fps=8,scale=800:-1:flags=lanczos,split[a][b];[a]palettegen=max_colors=40[p];[b][p]paletteuse=dither=none",
    "-loop","0",str(out/"tennis-demo.gif")],check=True)
