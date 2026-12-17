from collections import defaultdict
from concurrent.futures import ProcessPoolExecutor
from functools import lru_cache
from itertools import combinations
import json
import math
from pathlib import Path
import random
import re
import subprocess
import sys
import tempfile

import numpy as np
from scipy.signal import oaconvolve

ROOT = Path(__file__).resolve().parent


def find_ref():
    for candidate in (ROOT / "reference", ROOT.parents[0] / "reference", ROOT.parents[1] / "reference"):
        if (candidate / "study-generaluser-gs" / "GeneralUser-GS.sf2").is_file():
            return candidate
    raise FileNotFoundError("Could not locate reference/study-generaluser-gs/GeneralUser-GS.sf2")


REF = find_ref()
sys.path.insert(0, str(REF / "study-python"))
from tinysoundfont import Synth

RATE = 32000
BANK = REF / "study-generaluser-gs" / "GeneralUser-GS.sf2"

SUITES = [
    ('impressionist', '睡莲与未干的水彩', '印象派钢琴与竖琴 · 德彪西调式、长笛与钢片琴',
     '利底亚与全音阶在水面上轻轻晕开，钢琴与竖琴交织出柔和分解和弦，长笛隔着留白落下淡彩。',
     '#9ab8b0', '晨光涟漪 垂柳倒影 颜料晕开 水面折光 午后云影 淡入暮色',
     [66, 61, 70, 74, 63, 58], [60, 57, 62, 65, 58, 60], [0, 46, 73, 8, 0]),
    ('ghibli', '云端信使的午后', '治愈管弦室内乐 · 钢琴、大提琴、圆号与木管',
     '舒展温暖的叙事旋律在钢琴与大提琴之间流转，木管与圆号托起晴空下的轻盈回响。',
     '#c9b186', '风过屋檐 纸飞机 积云之上 远山来信 暮色归航 晚灯初上',
     [76, 84, 80, 69, 73, 66], [62, 67, 64, 59, 60, 62], [0, 42, 60, 71, 0]),
    ('guqin', '松风听泉帖', '中式古韵器乐 · 拨弦余韵、竹笛与远磬',
     '羽调与商调五声在山间缓慢铺展，低音拨弦留出宽阔余韵，竹笛如松风穿过石阶。',
     '#8fa899', '山门晨雾 泉石相和 檐下听松 煮茶慢火 疏影横斜 寒山晚钟',
     [53, 62, 56, 60, 51, 48], [57, 62, 60, 55, 58, 57], [107, 24, 77, 14, 46]),
    ('lofi', '旧磁带与雨夜台灯', '复古 Lo-Fi 爵士 · 暖调电钢、清音吉他与轻刷鼓',
     '柔和的电钢琴九和弦裹着温热磁带质感，清音吉他与轻缓刷鼓陪你把深夜草稿一页页写完。',
     '#b8947d', '拧亮台灯 磁带起转 窗外微雨 深夜草稿 咖啡见底 翻过下一页',
     [72, 78, 70, 76, 68, 65], [65, 62, 58, 63, 60, 65], [4, 33, 27, 11, 4]),
    ('postrock', '天亮前的海岸公路', '清新器乐后摇 · 延迟清音吉他、弦乐与暖贝斯',
     '清透分解电吉他带着细腻回声层层叠加，温暖贝斯与缓起弦乐在克制律动里驶向黎明。',
     '#7fa0be', '空旷匝道 海岸线 远光灯 风穿过桥面 鱼肚白 驶入晨光',
     [68, 77, 82, 86, 74, 70], [64, 59, 62, 57, 60, 64], [27, 33, 49, 26, 27]),
]

COLORS = {
    'A': (0, 4, 7, 11, 14), 'B': (2, 5, 9, 12, 16, 19), 'C': (4, 7, 11, 14, 17),
    'D': (5, 9, 12, 16, 19), 'E': (7, 12, 14, 17, 21), 'F': (9, 12, 16, 19, 23),
    'G': (4, 8, 11, 14, 17), 'H': (9, 13, 16, 19, 23), 'I': (0, 4, 7, 9, 14),
    'J': (7, 11, 14, 17, 21), 'K': (2, 6, 9, 12, 16), 'L': (0, 4, 7, 11, 14, 18),
    'M': (0, 2, 7, 14), 'N': (5, 7, 12, 19), 'O': (9, 12, 16, 21, 26),
    'P': (0, 3, 7, 10, 14), 'Q': (5, 7, 10, 12, 15), 'R': (7, 10, 14, 19),
    'S': (10, 14, 17, 19, 22), 'T': (0, 4, 8, 10, 14), 'U': (2, 6, 10, 12, 16),
    'V': (2, 5, 7, 10, 14), 'W': (3, 7, 10, 14, 17), 'X': (7, 9, 14, 16),
}
FORMS = [
    'LLKELCBI FCLKUTEL DCBELKEL TUTULKEL FDBECFKL LIXELKIL',
    'ADCFEDEI ICHBDEJA DFAEBEJI FCGFDBEA DCEFGFBA ADBEICJA',
    'PPQRWSRP VVSRQWPV PRWQSQRP VQRSPWRV WSPQRRQP PQWRSPRP',
    'AHBJCGFI FGBJCHBA DDCFBJAI CHBJFGFI BCDEAHBJ ICFHBJAI',
    'MMNXOENM ONMXNEXM NMEOXNNM OXMNOMEX NNOEMXEI MXNOMENM',
]
THEMES = [
    '02432642 64210243 13542130 04654231 53102432 21042310',
    '02454321 23467542 45687543 32102432 54232410 02432120',
    '01243210 32012321 21032102 13453210 43213201 02103210',
    '43212431 21354210 65423421 12432103 31023421 42102310',
    '01442120 24564231 42014542 03567543 65423102 01454210',
]
RHYTHMS = [
    [(0.5, 1), (1.75, .6), (2.5, 1.35), (4, 2.6)],
    [(0, 1.4), (1.5, .45), (2, 2.35), (5, 1.7)],
    [(.25, 1.8), (2.5, .52), (3.12, 1.6), (5.5, 1.35)],
    [(.58, .82), (1.58, .4), (2, 1.32), (4.58, 1.65)],
    [(0, 2.45), (3, .85), (4, 1.5), (6, 1.35)],
]


def nearest(pool, target):
    return min(pool, key=lambda pitch: abs(pitch - target))


@lru_cache(maxsize=4096)
def voices(chord, previous):
    pool = [pitch for pitch in range(48, 76) if pitch % 12 in chord]
    def cost(shape):
        return sum(abs(old - new) + .21 * abs(new - center)
                   for old, new, center in zip(previous, shape, (53, 59, 64, 69))) + 6 * len(chord - {pitch % 12 for pitch in shape})
    return min((shape for shape in combinations(pool, 4)
                if min(npitch - pitch for pitch, npitch in zip(shape, shape[1:])) >= 2), key=cost)


def arrange(kind, chapter, bpm, key):
    rng = random.Random(4819 + kind * 31 + chapter)
    events = defaultdict(list)
    beat = 60 / bpm
    phrases = round(462 / (32 * beat))
    shape, bass = (53, 59, 64, 69), 40
    motif = list(map(int, THEMES[kind].split()[chapter]))
    scale = [(0, 2, 4, 6, 7, 9, 11), (0, 2, 4, 5, 7, 9, 11),
             (0, 2, 3, 7, 10) if chapter % 2 == 0 else (0, 3, 5, 7, 10),
             (0, 2, 4, 5, 7, 9, 11), (0, 2, 4, 5, 7, 9, 11)][kind]
    forms = FORMS[kind].split()
    for phrase in range(phrases):
        final = phrase == phrases - 1
        episode = phrase % 6
        form = forms[chapter if episode in (0, 1, 5) or final else (chapter + phrase // 2) % 6]
        if final:
            form = form[:6] + ['LL', 'II', 'PP' if chapter % 2 == 0 else 'VV', 'II', 'MM'][kind]
        intensity = (.77, .94, 1.04, .86, 1.1, .89)[episode] * (.86, .98, 1, 1.03, .95, .8)[chapter]
        contour = motif[:]
        if episode in (2, 4):
            contour = motif[4:] + motif[:4]
        if episode == 3:
            contour = [max(motif) - degree for degree in motif]
        if phrase % 2 and not final:
            contour[4:] = [motif[5], motif[3], motif[1], 0]
        if phrase >= 6 and not final:
            pivot = 1 + phrase // 6
            contour[pivot] += rng.choice((-1, 1))
            if episode in (1, 3, 5):
                form = form[:4] + forms[(chapter + phrase // 6) % 6][4:]
        for bar, symbol in enumerate(form):
            origin = (phrase * 8 + bar) * 4
            arch = math.sin(math.pi * (bar + .4) / 8)
            level = intensity * (.9 + .18 * arch) * (1 - .045 * bar if final else 1)
            closing = final and bar == 7
            def note(channel, pitch, at, hold, velocity):
                if closing and at > .8:
                    return
                def clock(position):
                    return position * beat + (.013 if kind >= 3 else .058) * math.sin(position * math.pi / 8)
                start = max(0, clock(origin + at) + rng.uniform(-.011, .011))
                end = max(start + .06, clock(origin + at + hold))
                strength = round(velocity * level + rng.uniform(-3, 3))
                events[round(RATE * start)].append((channel, pitch, max(9, strength)))
                events[round(RATE * end)].append((channel, pitch, 0))

            tones = COLORS[symbol]
            chord = {(key + interval) % 12 for interval in tones}
            shape = voices(frozenset(chord), shape)
            root = (key + tones[0]) % 12
            bass = nearest([pitch for pitch in range(33, 51) if pitch % 12 == root or
                            (bar % 4 in (1, 2) and pitch % 12 == (key + tones[1]) % 12)], bass)
            roll = rng.uniform(.015, .031) / beat
            if kind == 0:
                note(0, bass, 0, 3.85, 45)
                pattern = [(0, 2, 3, 1, 2), (1, 0, 2, 3, 2), (0, 1, 3, 2, 1)][(phrase + bar + chapter) % 3]
                for step, voice in enumerate(pattern):
                    at = step * (2 / 3 if chapter % 2 else .75)
                    note((step + phrase) % 2, shape[voice], at, min(2.5, 4.22 - at), 46 - step * 2)
                note(1, shape[1], roll, 3.4, 34)
            elif kind == 1:
                note(0, bass, 0, 3.95, 49)
                for step, voice in enumerate((0, 1, 3, 2, 1, 2) if chapter in (1, 2) else (0, 2, 1, 3)):
                    at = step * (2 / 3 if chapter in (1, 2) else 1)
                    note(0, shape[voice], at, min(2.2, 4.15 - at), 46 - step)
                note(0, shape[1], roll, 1.6, 34)
                if episode in (1, 2, 4) and bar % 2 == 0:
                    note(2, shape[1], .12, 3.68, 33)
            elif kind == 2:
                note(1, bass + 5 if (bass + 5) % 12 in chord else bass, 0, 3.8, 54)
                note(0, shape[0], .16, 3.4, 49)
                if bar % 3 != 2:
                    note(0, shape[2], rng.choice([1.33, 1.75, 2.5]), 1.94, 40)
                if bar == 0 and phrase % 3 == 0:
                    note(3, shape[3] + 12, .52, 4, 24)
                if episode in (2, 4) and bar % 2:
                    note(4, shape[1], 2.55, 1.9, 39)
                    note(4, shape[2], 2.55 + roll, 1.8, 36)
            else:
                note(1, bass, 0, 2.6 if kind == 3 else 3.9, 52)
                if kind == 3:
                    if bar % 4 != 3:
                        note(1, bass + 12, 2.6, .92, 36)
                    for at in rng.choice([(0, 2.58), (.08, 3.0), (0, 1.58, 3.58)]):
                        for index, pitch in enumerate(shape):
                            note(0, pitch, at + index * roll, 1.46 if not at else .7, 46 - index * 2)
                else:
                    pattern = [(0, 2, 1, 3, 2, 1, 3, 2), (0, 1, 2, 1, 3, 2, 1, 2), (0, 3, 2, 1, 2, 3, 1, 2)][(phrase + chapter) % 3]
                    for step, voice in enumerate(pattern):
                        if episode == 0 and step % 2:
                            continue
                        note(0, shape[voice], step / 2, .97, 45 - step % 3 * 3)
                        note(4, shape[voice], step / 2 + .75, .68, 24)
                    if episode or chapter in (3, 4):
                        for index in (0, 2):
                            note(2, shape[index], .08 + index * roll, 4.06, 31 + 3 * episode)
                if not final and (kind == 3 and episode != 3 or kind == 4 and episode in (2, 4, 5)):
                    swing = .58 if kind == 3 else .5
                    for pulse in range(4):
                        note(9, 36 if pulse % 2 == 0 else 38, pulse + .025 * (pulse % 2), .24, 41 if pulse % 2 == 0 else 30)
                        if rng.random() > .16:
                            note(9, 42, pulse + swing, .13, 23)
                    if bar % 4 == 2:
                        note(9, 36, 2 + swing, .18, 33)

            pair = bar // 2
            lead = [(2, 4, 2, 3), (1, 4, 3, 4), (2, 0, 2, 4), (2, 4, 2, 3), (3, 3, 3, 3)][kind][(phrase + chapter) % 4]
            answer = (kind + chapter + 1 + phrase // 4) % 5
            rhythm = RHYTHMS[kind if pair % 2 == 0 else answer]
            for index, (offset, duration) in enumerate(rhythm):
                if int(offset // 4) != bar % 2 or (episode == 3 and pair == 2):
                    continue
                degree = contour[(index + (pair % 2) * 4) % 8] + (0, 1, 0, -1)[pair]
                if episode in (1, 4) and index == 2:
                    degree += rng.choice([-2, 1, 2])
                mode = (0, 2, 4, 6, 8, 10) if symbol in 'TU' else scale
                octave, step = divmod(degree, len(mode))
                target = key + mode[step] + 12 * octave + (12 if lead == 2 and kind in (0, 2) and key < 61 else 0)
                if kind == 1 and lead == 1:
                    target -= 12
                if pair == 3 and index == 3:
                    target = nearest(range(key - 12, key + 25, 12), target)
                pitch = nearest([value for value in range(45, 85) if value % 12 in chord], target) if index in (0, 3) or duration > 1.5 else target
                at = offset % 4
                if index == 3 and pair == 3 and phrase % 2:
                    duration = min(3.65 - at, duration + .6)
                if index == 1 and phrase % 4 == 3 and pair == 1:
                    continue
                if index == 1 and episode in (2, 5) and kind in (0, 2):
                    note(lead, pitch + 2, at - .11, .1, 31)
                note(lead, pitch, at, duration, [48, 55, 47, 54, 51][kind] + (0, 4, 7, -3)[index])
            if bar % 2 and not closing and rhythm[-1][0] < 6 and (pair + phrase) % 3 != 0:
                reply = [3, 3 if lead != 3 else 1, 4, 3, 0][kind]
                for index, voice in enumerate((2, 1) if pair % 2 else (1, 3)):
                    note(reply, shape[voice] + (12 if kind == 0 else 0), 2.53 + index * .66, .68, 37 - index * 4)
    return events, round(phrases * 32 * beat * RATE)


def perform(kind, chapter, suite):
    bpm = suite[6][chapter]
    events, frames = arrange(kind, chapter, bpm, suite[7][chapter])
    synth = Synth(gain=-10, samplerate=RATE)
    bank = synth.sfload(str(BANK))
    for channel, program in [*enumerate(suite[8]), (9, 40 if kind == 3 else 0)]:
        synth.program_select(channel, bank, 0, program, channel == 9)
        synth.control_change(channel, 7, 76 if channel == 9 else 93)
        synth.control_change(channel, 10, 64 if channel == 9 else (46, 72, 59, 83, 88)[channel])
    audio = np.empty((frames + 6 * RATE, 2), dtype=np.float32)
    cursor = 0
    events[len(audio)] = []
    for frame in sorted(events):
        while cursor < frame:
            end = min(frame, cursor + 8192)
            if kind == 3:
                synth.pitchbend(0, 8192 + round(52 * math.sin(2.32 * cursor / RATE)))
            audio[cursor:end] = np.frombuffer(synth.generate_simple(end - cursor), dtype=np.float32).reshape(-1, 2)
            cursor = end
        for channel, pitch, velocity in sorted(events[frame], key=lambda event: event[2]):
            if velocity:
                synth.noteon(channel, pitch, velocity)
            else:
                synth.noteoff(channel, pitch)
    rng = np.random.default_rng(134 + kind)
    decay = (2.8, 2.2, 3.6, 1.2, 2.9)[kind]
    time = np.arange(int(RATE * decay)) / RATE
    envelope = np.exp(-6.91 * time / decay) * np.clip((time - .025) * 35, 0, 1)
    room = audio.mean(axis=1)
    for side in range(2):
        impulse = rng.normal(size=len(time)) * envelope
        impulse *= (.23 if kind != 3 else .13) / np.linalg.norm(impulse)
        impulse[int(RATE * (.037 + side * .016))] += .1
        audio[:, side] += oaconvolve(room, impulse.astype('f'))[:len(room)]
    return audio


def render(kind, encoder):
    suite = SUITES[kind]
    name, title, tag, desc, color, titles = suite[:6]
    track = 'study-' + name + '-astra'
    chapters = []
    frames = 0
    overlap = 6 * RATE
    fade = np.sin(np.linspace(0, np.pi / 2, overlap, dtype='f'))[:, None]
    tail = np.zeros((overlap, 2), dtype='f')
    raw = ROOT / 'media' / (track + '.part.raw')
    try:
        with raw.open('wb') as stream:
            for chapter, label in enumerate(titles.split()):
                chapters.append(dict(title=label, start=round(frames / RATE)))
                audio = perform(kind, chapter, suite)
                audio[:overlap] *= fade if chapter else np.minimum(1, fade * 12)
                audio[:overlap] += tail * fade[::-1]
                audio[:-overlap].tofile(stream)
                tail = audio[-overlap:].copy()
                frames += len(audio) - overlap
                print(track, chapter + 1, round(frames / RATE), flush=True)
                del audio
            (tail * fade[::-1]).tofile(stream)
            frames += overlap
        command = [encoder, '-hide_banner', '-nostats', '-y', '-f', 'f32le', '-ar', str(RATE), '-ac', '2', '-i', str(raw)]
        tone = 'highpass=f=35,treble=g=-2.5:f=6500,extrastereo=m=1.07,lowpass=f=' + str([11600, 11000, 10400, 7200, 11200][kind])
        analysis = subprocess.run(command + ['-af', tone + ',ebur128=framelog=verbose', '-f', 'null', '-'],
                                  stderr=subprocess.PIPE, check=True).stderr.decode(errors='replace')
        loudness = float(re.findall(r'I:\s+(-?[\d.]+) LUFS', analysis)[-1])
        master = (f'{tone},volume={-18.75 - loudness}dB,acompressor=threshold=0.26:ratio=1.45:attack=28:release=300,'
                  'alimiter=limit=0.67:attack=5:release=150:level=false:latency=true')
        out_final = ROOT / 'media' / (track + '-long.mp3')
        temp = ROOT / 'media' / (track + '-long.part.mp3')
        subprocess.run(command + ['-loglevel', 'error', '-af', master, '-c:a', 'libmp3lame', '-b:a', '96k',
                                  '-metadata', 'title=' + title, str(temp)], check=True)
        if out_final.exists():
            out_final.unlink()
        temp.replace(out_final)
    finally:
        raw.unlink(missing_ok=True)
    seconds = round((frames + 1105) / RATE)
    return dict(id=track, title=title, tag=tag, desc=desc, color=color, chapters=chapters, seconds=seconds)


if __name__ == '__main__':
    encoder = sys.argv[1] if len(sys.argv) > 1 else 'ffmpeg'
    with ProcessPoolExecutor(max_workers=5) as pool:
        tracks = list(pool.map(render, range(5), [encoder] * 5))
    (ROOT / 'astra-tracks.js').write_text('globalThis.studyAstraTracks = ' + json.dumps(tracks, ensure_ascii=False, indent=2) + ';\n', encoding='utf-8')
