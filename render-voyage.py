"""Render five new long-form study suites (Voyage collection) via GeneralUser GS."""
from collections import defaultdict
from concurrent.futures import ThreadPoolExecutor
import json
from pathlib import Path
import subprocess
import sys

ROOT = Path(__file__).resolve().parent


def find_ref():
    for candidate in (ROOT / "reference", ROOT.parents[0] / "reference", ROOT.parents[1] / "reference"):
        if (candidate / "study-generaluser-gs" / "GeneralUser-GS.sf2").is_file():
            return candidate
    raise FileNotFoundError("Could not locate reference/study-generaluser-gs/GeneralUser-GS.sf2")


REF = find_ref()
sys.path.insert(0, str(REF / "study-python"))
from tinysoundfont import Synth  # noqa: E402

RATE = 32000
BANK = REF / "study-generaluser-gs" / "GeneralUser-GS.sf2"

SUITES = [
    dict(
        id="study-baroque",
        title="烛台边的赋格草稿",
        tag="巴洛克室内乐 · 羽管键琴、大提琴与长笛",
        desc="羽管键琴在三拍里织出对位声部，大提琴走稳通奏低音，长笛隔乐句轻声应和。",
        color="#d4b98c",
        chapters=["点烛", "起句", "模仿", "倒影", "低音变奏", "余烬"],
        tempi=[78, 84, 72, 80, 86, 70],
        shifts=[0, 0, -2, 3, 2, 0],
        gain=4.0,
        meter=3,
        patches=[(0, 6, 82, 50), (1, 42, 92, 72), (2, 73, 74, 42), (3, 24, 72, 80)],
    ),
    dict(
        id="study-noir",
        title="霓虹熄灭后的转角",
        tag="午夜爵士 · 次中音萨克斯、电钢琴与低音提琴",
        desc="低音提琴慢步穿过雨后街口，电钢琴按下松弛的七九和弦，萨克斯在空拍里缓缓吐气。",
        color="#8fb4cc",
        chapters=["关店", "湿路面", "慢步", "低音拐角", "深蓝时分", "黎明前"],
        tempi=[68, 72, 64, 66, 74, 62],
        shifts=[0, 2, -2, 0, 3, 0],
        gain=4.2,
        meter=4,
        patches=[(0, 66, 80, 58), (1, 4, 88, 46), (2, 32, 98, 64), (9, 40, 58, 70)],
    ),
    dict(
        id="study-mediterranean",
        title="石阶尽头的白墙",
        tag="地中海原声 · 尼龙弦吉他、手风琴与拨弦低音",
        desc="尼龙弦吉他以六八拍轻轻摇晃，手风琴拉出带海风的长句，低音在暖阳下不紧不慢。",
        color="#e2b887",
        chapters=["白石阶", "午后影", "海风廊", "静院", "红屋顶", "暮色港"],
        tempi=[126, 134, 120, 114, 138, 118],
        shifts=[0, 0, 5, -2, 2, 0],
        gain=4.1,
        meter=6,
        patches=[(0, 24, 96, 48), (1, 21, 76, 76), (2, 32, 90, 64), (3, 25, 68, 40)],
    ),
    dict(
        id="study-nordic",
        title="雪线以上的观测站",
        tag="北欧氛围 · 独奏大提琴、缓起弦乐与颤音琴",
        desc="大提琴在宽广的五度间缓慢游走，弦乐垫像低云覆过山脊，颤音琴落下稀疏的冷光。",
        color="#9ebbc9",
        chapters=["白雾", "气压计", "极昼边", "冰层下", "回望山脊", "灯塔微光"],
        tempi=[58, 62, 54, 52, 64, 56],
        shifts=[0, 0, -2, 3, 5, 0],
        gain=3.8,
        meter=4,
        patches=[(0, 42, 88, 56), (1, 49, 72, 64), (2, 11, 76, 78), (3, 27, 68, 44)],
    ),
    dict(
        id="study-shakuhachi",
        title="竹帘外的第一阵风",
        tag="东亚器乐 · 尺八、十三弦筝与三味线",
        desc="以都节音阶的半音落差起兴，尺八气声悠长，筝弦在低音托衬下疏密有致地应答。",
        color="#a6bfa8",
        chapters=["竹影", "露未干", "过廊", "空庭", "晚风起", "卷帘"],
        tempi=[58, 62, 55, 52, 64, 56],
        shifts=[0, 0, 5, -2, 2, 0],
        gain=4.5,
        meter=4,
        patches=[(0, 77, 82, 68), (1, 107, 94, 52), (2, 107, 82, 60), (3, 106, 62, 42)],
    ),
]


def play_events(sound, pipe, events, length):
    cursor = 0
    chunk = 4096
    for frame in sorted(events):
        while cursor < frame:
            step = min(chunk, frame - cursor)
            pipe.write(sound.generate_simple(step))
            cursor += step
        for channel, pitch, velocity in events[frame]:
            if velocity:
                sound.noteon(channel, pitch, max(1, min(127, velocity)))
            else:
                sound.noteoff(channel, pitch)
    while cursor < length:
        step = min(chunk, length - cursor)
        pipe.write(sound.generate_simple(step))
        cursor += step
    return length


def baroque(note, bar, phrase, chapter):
    # 3/4 Baroque Sarabande / Minuet in D minor: Dm - C - Bb - A7 - Dm - Gm - A7 - Dm
    chords = [
        (50, [57, 62, 65, 69], [62, 64, 65, 67, 69, 70, 74]),
        (48, [55, 60, 64, 67], [60, 62, 64, 67, 69, 72]),
        (46, [53, 58, 62, 65], [58, 60, 62, 65, 67, 69, 70]),
        (45, [52, 57, 61, 64], [57, 61, 62, 64, 67, 69]),
        (50, [53, 57, 62, 65], [62, 65, 67, 69, 72, 74]),
        (43, [55, 58, 62, 67], [58, 62, 65, 67, 69, 70]),
        (45, [55, 57, 61, 64], [61, 64, 65, 67, 69, 73]),
        (50, [57, 62, 65, 69], [62, 64, 65, 69, 74]),
    ]
    bass, voicing, scale = chords[bar]
    # Cello continuo
    note(1, bass - 12, 0.0, 1.85, 64)
    note(1, bass - 12 + (7 if bar % 2 == 0 else 5), 2.0, 0.92, 54)
    # Lute gentle arpeggio on beat 2
    if chapter != 3:
        for idx, p in enumerate(voicing[:3]):
            note(3, p, 1.0 + idx * 0.08, 0.85, 44 - idx * 2)
    # Harpsichord contrapuntal pattern
    pattern = [0, 2, 1, 3, 2, 1] if (bar + phrase) % 2 == 0 else [3, 2, 1, 2, 0, 1]
    if chapter == 4:
        pattern = [0, 1, 2, 3, 2, 3]
    for step, idx in enumerate(pattern):
        at = step * 0.5
        if chapter == 3 and step % 2 == 1:
            continue
        pitch = voicing[idx % len(voicing)] + (12 if step in (3, 5) and phrase % 3 == 1 else 0)
        note(0, pitch, at, 0.44, 52 if step % 2 == 0 else 44)
    # Flute lyrical answer on alternate phrases, or cello solo in chapter 3
    if chapter == 3:
        mel = [(0.0, 2, 1.4), (1.5, 3, 0.5), (2.0, 1, 0.95)] if bar % 2 == 0 else [(0.0, 4, 1.8), (2.0, 2, 0.9)]
        for at, deg, hold in mel:
            note(1, scale[deg % len(scale)] - 12, at, hold, 60)
    elif phrase % 2 == 0 or chapter in (2, 4):
        mel = (
            [(0.0, 3, 0.95), (1.0, 4, 0.48), (1.5, 2, 0.48), (2.0, 1, 0.92)]
            if bar % 2 == 0
            else [(0.5, 4, 0.95), (1.5, 3, 0.5), (2.0, 2, 0.92)]
        )
        if bar == 7:
            mel = [(0.0, 2, 0.9), (1.0, 0, 1.9)]
        for at, deg, hold in mel:
            note(2, scale[deg % len(scale)] + 12, at, hold, 52)


def noir(note, bar, phrase, chapter):
    # 4/4 Midnight Jazz in C minor: Cm9 - Fm9 - Bb13 - EbMaj7 - AbMaj7 - Dm7b5 - G7alt - Cm9
    chords = [
        (36, [50, 55, 58, 63], [60, 62, 63, 65, 67, 70, 72]),
        (41, [51, 56, 60, 67], [60, 63, 65, 67, 68, 72]),
        (46, [50, 56, 60, 67], [62, 65, 67, 68, 70, 74]),
        (39, [50, 55, 58, 62], [58, 62, 63, 67, 70, 74]),
        (44, [51, 55, 60, 63], [60, 63, 67, 68, 72]),
        (38, [53, 56, 60, 65], [60, 62, 65, 68, 72]),
        (43, [53, 56, 59, 63], [59, 62, 63, 65, 68, 71]),
        (36, [50, 55, 58, 63], [60, 62, 63, 67, 70, 72]),
    ]
    next_roots = [41, 46, 39, 44, 38, 43, 36, 36]
    root, voicing, scale = chords[bar]
    # Walking acoustic bass
    walk = [root, root + 7, root + 5, next_roots[bar] - 1 if bar % 2 == 0 else next_roots[bar] + 2]
    for beat_i, p in enumerate(walk):
        note(2, p, beat_i, 0.88, 66 if beat_i in (0, 2) else 56)
    # Soft brush drums
    for beat_i in range(4):
        note(9, 42, beat_i, 0.14, 34 if beat_i % 2 == 0 else 40)
        if beat_i in (1, 3):
            note(9, 42, beat_i + 0.66, 0.12, 28)
    if chapter != 3:
        note(9, 36, 0.0, 0.15, 36)
        if bar % 2 == 1:
            note(9, 38, 3.66, 0.12, 26)
    # Warm Rhodes comping
    comp_hits = [0.66, 2.66] if bar % 2 == 0 else [0.0, 2.33]
    if chapter == 3:
        comp_hits = [0.0, 1.66, 3.0]
    for at in comp_hits:
        for i, p in enumerate(voicing):
            note(1, p, at + i * 0.018, 1.1, 48 - i)
    # Tenor Saxophone sultry phrases (rests during bass/piano spotlight in chapter 3)
    if chapter != 3 and (bar % 2 == 0 or phrase % 3 != 1):
        lines = (
            [(0.33, 2, 1.15), (1.66, 4, 0.72), (2.66, 3, 1.1)]
            if bar % 2 == 0
            else [(0.66, 4, 0.85), (1.66, 2, 0.55), (2.33, 0, 1.45)]
        )
        if (phrase + chapter) % 4 == 2:
            lines = [(0.0, 5, 1.3), (1.66, 3, 0.7), (2.66, 1, 1.15)]
        if bar == 7:
            lines = [(0.33, 2, 0.9), (1.66, 0, 2.1)]
        for at, deg, hold in lines:
            note(0, scale[deg % len(scale)], at, hold, 56 if chapter != 5 else 48)


def mediterranean(note, bar, phrase, chapter):
    # 6/8 Mediterranean acoustic in A minor (meter=6 eighth-note beats per bar)
    chords = [
        (45, [57, 60, 64, 69], [64, 65, 67, 69, 71, 72, 76]),
        (43, [55, 59, 62, 67], [62, 64, 67, 69, 71, 74]),
        (41, [53, 57, 60, 65], [60, 62, 64, 65, 69, 72]),
        (40, [52, 56, 59, 64], [59, 62, 64, 68, 71, 74]),
        (38, [53, 57, 62, 65], [62, 64, 65, 69, 72, 74]),
        (45, [57, 60, 64, 69], [64, 67, 69, 72, 76]),
        (40, [56, 59, 62, 64], [59, 62, 64, 68, 71]),
        (45, [57, 60, 64, 69], [64, 65, 69, 72, 76]),
    ]
    root, voicing, scale = chords[bar]
    # Acoustic bass on 1 and 4 (dotted-quarter feel)
    note(2, root, 0.0, 2.6, 62)
    note(2, root + 7, 3.0, 2.6, 52)
    # Nylon guitar rolling 6/8 arpeggio
    arp = [0, 1, 2, 3, 2, 1] if bar % 2 == 0 else [0, 2, 1, 3, 2, 0]
    for step, idx in enumerate(arp):
        vel = 60 if step in (0, 3) else 48
        note(0, voicing[idx], float(step), 1.45, vel)
    # Steel guitar / mandolin shimmer on alternate phrases
    if phrase % 2 == 1 or chapter in (1, 4):
        for at, deg in [(1.5, 2), (4.5, 4)]:
            note(3, scale[deg % len(scale)], at, 0.9, 44)
    # Accordion warm cantabile (silent in chapter 3 quiet courtyard)
    if chapter != 3:
        mel = (
            [(0.0, 3, 2.7), (3.0, 4, 1.35), (4.5, 2, 1.35)]
            if bar % 2 == 0
            else [(0.0, 2, 1.8), (2.0, 1, 0.9), (3.0, 0, 2.7)]
        )
        if (phrase + chapter) % 3 == 2:
            mel = [(0.0, 4, 1.8), (2.0, 3, 0.9), (3.0, 2, 1.8), (5.0, 1, 0.9)]
        if bar == 7:
            mel = [(0.0, 1, 1.8), (2.0, 0, 3.7)]
        for at, deg, hold in mel:
            note(1, scale[deg % len(scale)], at, hold, 52)


def nordic(note, bar, phrase, chapter):
    # 4/4 Nordic Ambient in D Dorian/Minor: Dm9 - BbMaj7 - FMaj7 - Csus2 - Gm9 - Dm9 - Am7 - Csus2
    chords = [
        (38, [53, 57, 60, 64], [62, 64, 65, 69, 72, 74]),
        (34, [53, 57, 62, 65], [58, 62, 65, 69, 70, 74]),
        (41, [52, 57, 60, 65], [60, 64, 65, 69, 72, 76]),
        (36, [55, 57, 62, 67], [60, 62, 67, 69, 72, 74]),
        (43, [53, 58, 62, 65], [62, 65, 67, 69, 70, 74]),
        (38, [53, 57, 60, 64], [62, 64, 65, 69, 72, 74]),
        (45, [52, 55, 60, 64], [60, 64, 67, 69, 72]),
        (36, [55, 57, 62, 67], [60, 62, 67, 72, 74]),
    ]
    root, voicing, scale = chords[bar]
    # Slow strings pad: wide open fifths + soft upper tone
    pad_notes = [root + 12, root + 19, voicing[1], voicing[3]]
    for i, p in enumerate(pad_notes):
        note(1, p, i * 0.04, 3.85, 44 - i * 2)
    # Clean electric guitar sparse swells
    if chapter != 3 and (bar % 2 == 0 or phrase % 2 == 1):
        for at, idx in [(0.5, 0), (2.5, 2)]:
            note(3, voicing[idx], at, 1.4, 46)
    # Vibraphone cold starlight pings
    if chapter != 2 or bar % 2 == 1:
        pings = [(1.0, 4), (2.75, 2)] if bar % 2 == 0 else [(1.5, 5), (3.25, 3)]
        if phrase % 3 == 0:
            pings = [(2.0, 4)]
        for at, deg in pings:
            note(2, scale[deg % len(scale)] + 12, at, 1.6, 42)
    # Solo Cello expressive slow melody
    if bar % 2 == 0 or chapter in (1, 4):
        lines = [(0.0, 1, 2.6), (2.75, 2, 1.15)] if bar % 2 == 0 else [(0.5, 3, 1.9), (2.5, 0, 1.4)]
        if bar == 7:
            lines = [(0.0, 2, 1.5), (1.5, 0, 2.4)]
        for at, deg, hold in lines:
            note(0, scale[deg % len(scale)] - 12, at, hold, 58)


def shakuhachi(note, bar, phrase, chapter):
    # 4/4 Japanese In-scale (Miyako-bushi): D, Eb, G, A, Bb, D, Eb, G
    scale = [50, 51, 55, 57, 58, 62, 63, 67, 69, 70]
    roots = [0, 3, 2, 0, 4, 2, 3, 0]
    deg = roots[bar]
    # Low Koto drone / anchor
    note(2, scale[deg] - 12, 0.0, 3.4, 52)
    if bar % 2 == 1:
        note(2, scale[(deg + 2) % 5] - 12, 2.5, 1.4, 42)
    # Koto delicate plucks
    koto_rhythm = (
        [(0.5, 0, 1.2), (1.75, 1, 0.65), (2.5, 3, 1.35)]
        if bar % 2 == 0
        else [(0.75, 2, 1.1), (2.25, 0, 1.6)]
    )
    if phrase % 3 == 2:
        koto_rhythm = [(0.25, 3, 1.4), (2.0, 1, 1.7)]
    for at, step, hold in koto_rhythm:
        if chapter == 3 and at < 1.0:
            continue
        p = scale[deg + step]
        if phrase % 4 == 1 and at >= 1.5:
            note(1, scale[deg + step + 1], at - 0.14, 0.11, 40)
        note(1, p, at, hold, 58)
    # Shamisen light syncopated accent in select chapters
    if chapter in (1, 4) and bar % 2 == 1:
        note(3, scale[deg + 2], 1.5, 0.45, 48)
        note(3, scale[deg], 3.25, 0.55, 44)
    # Shakuhachi breathy phrases with generous ma (silence)
    play_flute = (bar % 2 == 0 and chapter != 3) or (bar % 4 == 2) or (chapter == 2)
    if play_flute:
        breath = (
            [(0.25, 2, 1.95), (2.5, 1, 1.35)]
            if bar % 2 == 0
            else [(1.0, 3, 1.5), (2.75, 2, 1.1)]
        )
        if bar == 7:
            breath = [(0.5, 0, 3.2)]
        for at, step, hold in breath:
            note(0, scale[deg + step] + 12, at, hold, 54 if chapter != 5 else 46)


WRITERS = (baroque, noir, mediterranean, nordic, shakuhachi)


def arrange(kind, suite, chapter, bpm, shift):
    meter = suite["meter"]
    beat = RATE * 60 / bpm
    # Target ~7.8 minutes per chapter -> ~47 minutes per 6-chapter suite
    phrases = max(6, round(7.8 * bpm / (8 * meter)))
    events = defaultdict(list)
    write_bar = WRITERS[kind]
    for phrase in range(phrases):
        arch = phrase % 6
        dyn = (0, 2, 1, -4, -2, 1)[arch]
        for bar in range(8):
            origin = (phrase * 8 + bar) * meter

            def note(channel, pitch, at, hold, velocity):
                p = pitch if channel == 9 else pitch + shift
                start = round((origin + at) * beat)
                end = round((origin + min(meter, at + hold)) * beat)
                events[start].append((channel, p, max(12, velocity + dyn)))
                events[end].append((channel, p, 0))

            write_bar(note, bar, phrase, chapter)
    return events, round(phrases * 8 * meter * beat)


def render(kind, suite, encoder):
    sound = Synth(gain=-8, samplerate=RATE)
    bank = sound.sfload(str(BANK))
    for channel, program, volume, pan in suite["patches"]:
        sound.program_select(channel, bank, 0, program, channel == 9)
        sound.control_change(channel, 7, volume)
        sound.control_change(channel, 10, pan)
    media = ROOT / "media"
    temp = media / (suite["id"] + "-long.part.mp3")
    child = subprocess.Popen(
        [
            encoder, "-hide_banner", "-loglevel", "error", "-y",
            "-f", "f32le", "-ar", str(RATE), "-ac", "2", "-i", "pipe:0",
            "-af",
            f"volume={suite['gain']},acompressor=threshold=0.16:ratio=1.5:attack=20:release=240,"
            "alimiter=limit=0.78:attack=5:release=100:level=false",
            "-codec:a", "libmp3lame", "-b:a", "96k",
            "-metadata", "title=" + suite["title"],
            str(temp),
        ],
        stdin=subprocess.PIPE,
    )
    chapters = []
    frames = 0
    try:
        for index, (name, bpm, shift) in enumerate(zip(suite["chapters"], suite["tempi"], suite["shifts"])):
            chapters.append({"title": name, "start": round(frames / RATE)})
            events, length = arrange(kind, suite, index, bpm, shift)
            frames += play_events(sound, child.stdin, events, length)
            print(suite["id"], name, round(frames / RATE), flush=True)
        child.stdin.write(sound.generate_simple(RATE))
        frames += RATE
        child.stdin.close()
        if child.wait():
            raise RuntimeError("FFmpeg did not finish " + suite["id"])
        temp.replace(media / (suite["id"] + "-long.mp3"))
    except BaseException:
        child.kill()
        child.wait()
        temp.unlink(missing_ok=True)
        raise
    return {
        **{key: suite[key] for key in ("id", "title", "tag", "desc", "color")},
        "chapters": chapters,
        "seconds": round(frames / RATE),
    }


def main():
    encoder = sys.argv[1] if len(sys.argv) > 1 else "ffmpeg"
    with ThreadPoolExecutor(max_workers=len(SUITES)) as pool:
        jobs = [pool.submit(render, i, suite, encoder) for i, suite in enumerate(SUITES)]
        tracks = [job.result() for job in jobs]
    (ROOT / "voyage-tracks.js").write_text(
        "globalThis.studyVoyageTracks = " + json.dumps(tracks, ensure_ascii=False, indent=2) + ";\n",
        encoding="utf-8",
    )


if __name__ == "__main__":
    main()
