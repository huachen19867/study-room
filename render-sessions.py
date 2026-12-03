"""Three six-chapter scores for the existing GeneralUser GS renderer."""
from collections import defaultdict
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
import json
import runpy
import sys

ROOT = Path(__file__).resolve().parent
engine = runpy.run_path(str(ROOT / "render-variety.py"))
SUITES = [
    dict(id="study-tango", title="舞池收起最后一把椅子", tag="室内探戈 · 班多钮手风琴、拨弦贝斯与钢琴",
         desc="低音踩出三三二，手风琴在半音间折返。空拍留给钢琴，把舞步轻轻接住。",
         color="#d8ad8b", chapters=["蜡面木地板","第一步","反身","只留脚步","双人影","收椅子"],
         tempi=[91,94,87,84,96,89], shifts=[0,0,5,0,2,0],gain=4.0,
         patches=[(0,23,94,59),(1,32,94,57),(2,0,85,77)]),
    dict(id="study-ink", title="墨还没有干", tag="五声拨弦 · 筝音色与笛声",
         desc="低弦一声之后，三个上行音拖着余韵落下。笛声隔句作答，两件乐器轮流留白。",
         color="#c4d1bd", chapters=["研墨","逆锋","行笔","枯笔","落款","纸背"],
         tempi=[61,65,59,56,63,58], shifts=[0,0,5,0,-2,0],gain=4.7,
         patches=[(0,107,107,54),(1,73,78,78),(2,107,87,62)]),
    dict(id="study-soul", title="唱片翻到没有人声的那面", tag="慢速灵魂乐 · 电钢琴、清音吉他与电贝斯",
         desc="电钢琴在后半拍按下九和弦，吉他把尾音拖到下一拍。贝斯比鼓先一步走向新和弦。",
         color="#c2accc", chapters=["落针","背拍","暖灯","贝斯独白","第二面","空槽"],
         tempi=[70,74,68,65,75,69],shifts=[0,0,-2,0,2,0],gain=4.5,
         patches=[(0,4,99,49),(1,33,92,62),(2,27,97,74),(9,0,70,64)])]

def tango(note, bar, phrase, chapter):
    roots = [45,40,45,43,41,38,40,45]
    root = roots[bar]
    third = 3 if bar in (0,2,5,7) else 4
    for at, interval in [(0,0),(1.5,7),(3,0)]:
        note(1, root+interval, at, .55, 66 if at == 0 else 54)
    for at in ([2.5] if chapter == 3 else [.75,2.5]):
        for interval in (third,7):
            note(2,root+12+interval,at,.34,51)
    offsets = [(0,7,.9),(1,8,.42),(1.5,7,.84),(3,third,.75)]
    if bar % 2: offsets = [(.5,third,1.3),(2,2,.4),(2.5,0,1.35)]
    if (phrase+chapter)%4 == 2: offsets = list(reversed([ (3-at,p,h*.55) for at,p,h in offsets if at<=3 ]))
    if bar == 7: offsets = [(0,7,.55),(1,third,.65),(2,0,1.8)]
    for at, interval, hold in offsets:
        if chapter != 3 or bar % 2:
            note(0,root+24+interval,at,hold,61)

def ink(note, bar, phrase, chapter):
    scale = [50,53,55,57,60,62,65,67]
    degree = [0,2,3,1,2,4,1,0][bar]
    note(2,scale[degree]-12,0,2.8,50)
    rhythm = [(.25,0,.9),(1.5,1,.42),(2,2,1.6)] if bar % 2 == 0 else [(1,2,.85),(2.25,0,1.65)]
    if phrase % 4 == 2: rhythm = [(0,2,1.3),(2,1,1.5)]
    if bar == 7: rhythm = [(.5,0,3)]
    flute = bar % 4 == 3 or chapter == 2 and bar % 2
    for at,step,hold in rhythm:
        pitch = scale[degree+step]+(12 if flute else 0)
        if chapter == 3 and at < 1: continue
        if not flute and phrase % 3 == 1 and at >= 1:
            note(0,pitch-2,at-.12,.09,39)
        note(1 if flute else 0,pitch,at,hold,53 if flute else 64)

def soul(note, bar, phrase, chapter):
    root = [41,38,43,36,45,38,43,41][bar]
    minor = bar in (1,2,4,5,6)
    keys = [root+12+(3 if minor else 4),root+19,root+(22 if minor or bar==3 else 23),root+26]
    for at in ([1.65] if chapter == 3 else [.66,2.65]):
        for i,pitch in enumerate(keys): note(0,pitch,at+i*.016,.95,54-i)
    for at,pitch,hold in [(0,root,1.3),(1.66,root+7,.4),(2.5,root,1),(3.75,[38,43,36,45,38,43,41,41][bar]-1,.19)]:
        note(1,pitch,at,hold,61)
    for at, pitch in [(0,36),(1.05,37),(2.66,36),(3.05,37)]:
        note(9,pitch,at,.15,46)
    if chapter != 3:
        for at in [.65,1.65,2.65,3.65]: note(9,42,at,.12,32)
        rhythm = [(.33,2,.8),(1.66,1,.48),(2.33,0,1.45)] if bar % 2 == 0 else [(1,0,.5),(1.66,1,1.8)]
        if phrase % 4 == 1: rhythm = [(.66,1,1.6),(2.66,2,.96)]
        for at,i,hold in rhythm: note(2,keys[i]+(12 if chapter==4 else 0),at,hold,61)

def arrange(kind, chapter, bpm, shift):
    beat = engine["RATE"] * 60 / bpm
    phrases = round(7.5*bpm/32)
    events = defaultdict(list)
    write_bar = (tango,ink,soul)[kind]
    for phrase in range(phrases):
        full = phrase % 6
        for bar in range(8):
            origin = (phrase*8 + bar)*4
            def note(channel,pitch,at,hold,velocity):
                pitch += 0 if channel==9 else shift
                start = round((origin+at)*beat)
                end = round((origin+min(4,at+hold))*beat)
                events[start].append((channel,pitch,velocity + (0,2,0,-4,-2,1)[full]))
                events[end].append((channel,pitch,0))
            write_bar(note,bar,phrase,chapter)
    return events,round(phrases*32*beat)

if __name__ == "__main__":
    encoder = sys.argv[1] if len(sys.argv)>1 else "ffmpeg"
    with ThreadPoolExecutor(max_workers=3) as pool:
        jobs = [pool.submit(engine["render"],i,suite,encoder,arrange) for i,suite in enumerate(SUITES)]
        tracks = [job.result() for job in jobs]
    (ROOT/"sessions-tracks.js").write_text("globalThis.studySessions = "+json.dumps(tracks,ensure_ascii=False,indent=2)+";\n",encoding="utf8")
