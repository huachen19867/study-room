"""Render two conservatory-grade Guofeng Pop flagship singles (戏韵国风流行辑)
using real Erhu, Yangqin, Suona SF2 soundfonts + GeneralUser GS with true MIDI
pitch-bend Chinese ornaments (上滑音/揉弦/甩腔), Guzheng glissandos (刮奏),
Pipa tremolos (轮指), modern C-Pop drums, and dual-bus studio mastering.
"""
from collections import defaultdict
import json
import math
from pathlib import Path
import re
import subprocess
import sys

import numpy as np
from scipy.signal import fftconvolve

ROOT = Path(__file__).resolve().parent


def find_ref():
    for candidate in (ROOT / "reference", ROOT.parents[0] / "reference", ROOT.parents[1] / "reference"):
        if (candidate / "study-generaluser-gs" / "GeneralUser-GS.sf2").is_file():
            return candidate
    raise FileNotFoundError("Could not locate reference/study-generaluser-gs/GeneralUser-GS.sf2")


REF = find_ref()
sys.path.insert(0, str(REF / "study-python"))
from tinysoundfont import Synth  # noqa: E402

RATE = 44100
GS_SF2 = REF / "study-generaluser-gs" / "GeneralUser-GS.sf2"
CN_DIR = REF / "study-chinese-sf2" / "soundfont"
ERHU_SF2 = CN_DIR / "erhu.sf2"
YANGQIN_SF2 = CN_DIR / "yangqin.sf2"
SUONA_SF2 = CN_DIR / "suona.sf2"

# Channel allocation:
# Wet (concert hall reverb bus): 0=Erhu, 1=Dizi(Flute), 2=Guzheng(Koto), 3=Yangqin,
#                                4=Pipa(Shamisen), 5=Strings, 6=Cello/Piano, 7=Suona,
#                                11=DiziBreath(Shakuhachi), 13=Piano/RevCym
# Dry (tight punchy rhythm bus): 8=Electric Bass, 9=Pop Drums, 10=Taiko, 12=Bangu(Woodblock)
WET_CHANNELS = {0, 1, 2, 3, 4, 5, 6, 7, 11, 13}
DRY_CHANNELS = {8, 9, 10, 12}

# MIDI Drum notes (GM ch 9)
KICK = 36
SIDE = 37
SNARE = 38
HH_C = 42
HH_O = 46
TOM_L = 45
TOM_M = 47
CRASH = 49
RIDE = 51
SPLASH = 55
CRASH2 = 57


class ScoreBuilder:
    """Timeline event collector supporting noteon/noteoff, CC, and smooth pitchbend."""

    def __init__(self, bpm):
        self.bpm = float(bpm)
        self.spb = 60.0 / self.bpm
        self.events = []  # (time_sec, order, kind, ch, a, b)

    def t(self, beat):
        return beat * self.spb

    def note(self, ch, beat, dur_beats, pitch, vel, micro_ms=0.0):
        t0 = max(0.0, self.t(beat) + micro_ms / 1000.0)
        t1 = max(t0 + 0.03, self.t(beat + dur_beats) + micro_ms / 1000.0)
        p = int(max(24, min(108, round(pitch))))
        v = int(max(1, min(127, round(vel))))
        self.events.append((t0, 2, "on", ch, p, v))
        self.events.append((t1, 0, "off", ch, p, 0))

    def cc(self, ch, beat, ctrl, val, micro_ms=0.0):
        t0 = max(0.0, self.t(beat) + micro_ms / 1000.0)
        v = int(max(0, min(127, round(val))))
        self.events.append((t0, 1, "cc", ch, int(ctrl), v))

    def bend(self, ch, time_sec, semitones, range_semi=2.0):
        frac = max(-1.0, min(1.0, semitones / range_semi))
        val = int(round(8192 + frac * 8191))
        val = max(0, min(16383, val))
        self.events.append((max(0.0, time_sec), 1, "pb", ch, val, 0))

    def singing_note(self, ch, beat, dur_beats, pitch, vel, style="vib", cc_swell=True):
        """Expressive Chinese bowed/wind note with authentic pitch-bend ornaments."""
        t0 = self.t(beat)
        dur = dur_beats * self.spb
        t1 = t0 + dur
        self.note(ch, beat, max(0.12, dur_beats * 0.97), pitch, vel)

        step = 0.014  # ~70 Hz pitch-bend envelope resolution
        n_steps = max(2, int(dur / step))
        for i in range(n_steps + 1):
            u = i / n_steps
            ti = t0 + u * dur
            semi = 0.0

            if style == "scoop":
                # Classic Chinese upward slide into the target note (上滑音)
                if ti - t0 < 0.11:
                    r = (ti - t0) / 0.11
                    semi = -1.65 * (1.0 - r) ** 2
                elif dur > 0.45 and ti - t0 > 0.22:
                    vib_env = min(1.0, (ti - t0 - 0.22) / 0.25) * (1.0 - 0.5 * max(0.0, u - 0.8) / 0.2)
                    semi = 0.14 * vib_env * math.sin(2.0 * math.pi * 5.4 * (ti - t0 - 0.22))
            elif style == "cry":
                # Theatrical Qingyi 戏腔: dramatic upward scoop + rich weeping vibrato + trailing 甩腔 drop
                if ti - t0 < 0.13:
                    r = (ti - t0) / 0.13
                    semi = -2.0 * (1.0 - r) ** 1.8
                elif u > 0.80 and dur > 0.50:
                    r = (u - 0.80) / 0.20
                    semi = -1.35 * (r ** 1.6)
                elif dur > 0.38 and ti - t0 > 0.18:
                    vib_env = min(1.0, (ti - t0 - 0.18) / 0.22)
                    semi = 0.22 * vib_env * math.sin(2.0 * math.pi * 5.8 * (ti - t0 - 0.18))
            elif style == "fall":
                # Sighing downward fall-off (下滑叹息)
                if u > 0.72:
                    r = (u - 0.72) / 0.28
                    semi = -1.5 * (r ** 1.5)
                elif dur > 0.45 and ti - t0 > 0.20:
                    vib_env = min(1.0, (ti - t0 - 0.20) / 0.20)
                    semi = 0.13 * vib_env * math.sin(2.0 * math.pi * 5.2 * (ti - t0 - 0.20))
            elif style == "grace":
                # Quick upper mordent / appoggiatura flick (打音/倚音)
                if ti - t0 < 0.065:
                    semi = 1.8 * (1.0 - (ti - t0) / 0.065)
                elif dur > 0.45 and ti - t0 > 0.22:
                    vib_env = min(1.0, (ti - t0 - 0.22) / 0.22)
                    semi = 0.14 * vib_env * math.sin(2.0 * math.pi * 5.5 * (ti - t0 - 0.22))
            elif style == "vib":
                if dur > 0.36 and ti - t0 > 0.16:
                    vib_env = min(1.0, (ti - t0 - 0.16) / 0.24)
                    semi = 0.15 * vib_env * math.sin(2.0 * math.pi * 5.5 * (ti - t0 - 0.16))
            self.bend(ch, ti, semi)

        # Reset bend cleanly right after note off
        self.bend(ch, t1 + 0.01, 0.0)

        # Expressive CC11 breath/bow swell
        if cc_swell and dur > 0.35:
            self.cc(ch, beat, 11, 86)
            self.cc(ch, beat + dur_beats * 0.35, 11, 118)
            self.cc(ch, beat + dur_beats * 0.85, 11, 96)

    def guzheng_gliss(self, beat_end, scale_notes, vel_start=58, vel_end=108, dur_beats=0.85):
        """Authentic Guzheng 刮奏 sweeping pentatonic glissando landing on beat_end."""
        n = len(scale_notes)
        if n < 2:
            return
        start_b = beat_end - dur_beats
        for i, p in enumerate(scale_notes):
            u = i / (n - 1)
            # Slightly accelerating sweep into the downbeat
            b = start_b + dur_beats * (u ** 0.88)
            v = vel_start + (vel_end - vel_start) * u
            self.note(2, b, 1.4, p, v)

    def pipa_tremolo(self, beat, dur_beats, pitch, vel=88, rate=0.166):
        """Authentic Pipa 轮指 rapid rhythmic tremolo burst."""
        cur = 0.0
        idx = 0
        while cur < dur_beats - 0.04:
            arch = 0.82 + 0.24 * math.sin(math.pi * cur / max(0.2, dur_beats))
            v = vel * arch * (1.0 if idx % 2 == 0 else 0.88)
            self.note(4, beat + cur, rate * 1.15, pitch, v, micro_ms=(idx % 3 - 1) * 3.5)
            cur += rate
            idx += 1

    def guzheng_arp(self, beat, chord_notes, dur_beats=4.0, vel=76, pattern="flow"):
        """Rolling Guzheng pentatonic/extended chord accompaniment."""
        notes = sorted(chord_notes)
        if pattern == "sparse":
            for i, p in enumerate(notes[:4]):
                self.note(2, beat + i * 0.5, 2.2, p, vel - i * 3, micro_ms=i * 8)
        elif pattern == "flow":
            seq = [notes[0], notes[1 % len(notes)], notes[2 % len(notes)], notes[-1],
                   notes[2 % len(notes)], notes[1 % len(notes)], notes[-1], notes[2 % len(notes)]]
            for i, p in enumerate(seq[:int(dur_beats * 2)]):
                self.note(2, beat + i * 0.5, 1.35, p, vel * (0.95 if i % 2 == 0 else 0.82), micro_ms=(i % 2) * 6)
        elif pattern == "drive":
            seq = [notes[0], notes[2 % len(notes)], notes[-1], notes[1 % len(notes)]] * 4
            for i in range(int(dur_beats * 4)):
                if i % 2 == 0 or i in (3, 7, 11, 15):
                    p = seq[i % len(seq)]
                    self.note(2, beat + i * 0.25, 0.9, p, vel * (1.0 if i % 4 == 0 else 0.78))

    def yangqin_sparkle(self, beat, chord_notes, dur_beats=4.0, vel=68, dense=False):
        """Crystalline Yangqin 扬琴 accompaniment."""
        notes = sorted(chord_notes)
        hi = [n + 12 if n < 69 else n for n in notes]
        step = 0.25 if dense else 0.5
        steps = int(dur_beats / step)
        for i in range(steps):
            if not dense and i in (1, 5):
                continue
            p = hi[(i * 2 + (i // 4)) % len(hi)]
            v = vel * (1.0 if i % 4 == 0 else 0.76)
            self.note(3, beat + i * step, 0.85, p, v, micro_ms=(i % 3) * 4)

    def strings_pad(self, beat, chord_notes, dur_beats=4.0, vel=72, swell=True):
        for i, p in enumerate(chord_notes):
            self.note(5, beat, dur_beats * 0.99, p, vel - i * 2)
        if swell:
            self.cc(5, beat, 11, 78)
            self.cc(5, beat + dur_beats * 0.55, 11, 112)
            self.cc(5, beat + dur_beats * 0.95, 11, 90)

    def piano_voicing(self, beat, chord_notes, dur_beats=4.0, vel=72, ch=13):
        self.cc(ch, beat, 64, 127)
        for i, p in enumerate(sorted(chord_notes)):
            self.note(ch, beat, dur_beats * 0.95, p, vel - i * 2, micro_ms=i * 18)
        self.cc(ch, beat + dur_beats - 0.08, 64, 0)

    def bass_line(self, beat, root_midi, next_midi=None, dur_beats=4.0, vel=94, groove="ballad"):
        r = root_midi
        if groove == "soft":
            self.note(8, beat, dur_beats * 0.92, r, vel - 12)
        elif groove == "ballad":
            self.note(8, beat, 1.45, r, vel)
            self.note(8, beat + 1.5, 0.95, r, vel - 10)
            self.note(8, beat + 2.5, 0.95, r + 7, vel - 8)
            if next_midi is not None:
                pass_note = next_midi - 1 if next_midi > r else next_midi + 1
                self.note(8, beat + 3.5, 0.48, pass_note, vel - 12)
            else:
                self.note(8, beat + 3.5, 0.48, r, vel - 10)
        elif groove == "pop":
            self.note(8, beat, 0.95, r, vel + 4)
            self.note(8, beat + 1.0, 0.48, r + 12, vel - 10)
            self.note(8, beat + 1.5, 0.95, r, vel)
            self.note(8, beat + 2.5, 0.95, r + 7, vel - 4)
            self.note(8, beat + 3.5, 0.48, next_midi if next_midi else r, vel - 6)

    def pop_drums(self, beat, mode="chorus", fill=False, crash=False):
        """Modern C-Pop / Guofeng Pop drum groove + Taiko accents."""
        if crash:
            self.note(9, beat, 2.0, CRASH, 102)
            self.note(10, beat, 1.5, 45, 108)  # Deep Chinese Taiko punch on bar 1!
        if mode == "verse_rim":
            self.note(9, beat + 0.0, 0.4, KICK, 74)
            self.note(9, beat + 1.0, 0.3, SIDE, 68)
            self.note(9, beat + 2.5, 0.4, KICK, 66)
            self.note(9, beat + 3.0, 0.3, SIDE, 70)
            for h in range(8):
                self.note(9, beat + h * 0.5, 0.2, HH_C, 46 if h % 2 == 0 else 34)
        elif mode == "pre":
            for k in (0.0, 1.5, 2.0, 3.0):
                self.note(9, beat + k, 0.4, KICK, 86)
            self.note(9, beat + 1.0, 0.4, SNARE, 76)
            self.note(9, beat + 3.0, 0.4, SNARE, 82)
            self.note(10, beat + 0.0, 1.0, 45, 92)
            self.note(10, beat + 2.5, 0.8, 45, 86)
            for h in range(8):
                self.note(9, beat + h * 0.5, 0.2, HH_C, 58 if h % 2 == 0 else 44)
        elif mode == "chorus":
            for k in (0.0, 0.75, 2.0, 2.5):
                self.note(9, beat + k, 0.4, KICK, 104 if k in (0.0, 2.0) else 86)
            self.note(9, beat + 1.0, 0.5, SNARE, 98)
            self.note(9, beat + 3.0, 0.5, SNARE, 102)
            for h in range(8):
                note_h = HH_O if h == 7 else HH_C
                self.note(9, beat + h * 0.5, 0.3, note_h, 72 if h % 2 == 0 else 54)
            self.note(10, beat + 0.0, 1.0, 45, 96)
            self.note(10, beat + 2.5, 0.8, 48, 84)
        elif mode == "opera_bridge":
            # Authentic theatrical Chinese percussion: 板鼓/梆子 (ch 12) + 堂鼓 (ch 10)
            self.note(10, beat + 0.0, 1.2, 43, 98)
            self.note(12, beat + 0.5, 0.2, 76, 86)
            self.note(12, beat + 1.0, 0.2, 72, 92)
            self.note(12, beat + 1.75, 0.2, 76, 80)
            self.note(10, beat + 2.0, 0.8, 48, 86)
            self.note(12, beat + 2.5, 0.2, 72, 88)
            self.note(12, beat + 3.0, 0.2, 76, 94)
            self.note(12, beat + 3.5, 0.2, 76, 78)
        if fill:
            # Dramatic pre-downbeat pop + Taiko drum roll
            for i, off in enumerate((3.0, 3.25, 3.5, 3.75)):
                self.note(9, beat + off, 0.22, SNARE if i < 2 else TOM_M, 80 + i * 8)
                self.note(10, beat + off, 0.35, 45 + i * 2, 78 + i * 10)


def pentatonic_gliss_notes(root_pc, low_midi=57, high_midi=86):
    """Build minor-pentatonic Guzheng glissando scale (1 b3 4 5 b7)."""
    intervals = {0, 3, 5, 7, 10}
    return [m for m in range(low_midi, high_midi + 1) if (m - root_pc) % 12 in intervals]


def compose_qingyi():
    """Track 1: 《画屏惊梦》 — 84 BPM, A Minor -> B Minor (+2) Guofeng Opera Pop."""
    sb = ScoreBuilder(bpm=84.0)
    chapters = []

    def add_ch(title, beat):
        chapters.append(dict(title=title, start=round(sb.t(beat))))

    # Helper to transpose whole phrases for +2 key-up climax!
    def tr(notes, shift):
        return [n + shift for n in notes]

    b = 0.0

    # =========================================================================
    # CHAPTER 1: 序幕·纸窗灯影 (Intro, 8 bars = 32 beats)
    # =========================================================================
    add_ch("序幕·纸窗灯影", b)
    intro_chords = [
        ([57, 64, 69, 72], 45),  # Am
        ([53, 60, 64, 69], 41),  # Fmaj7
        ([55, 62, 67, 71], 43),  # G6
        ([52, 59, 64, 67], 40),  # Em7
        ([57, 64, 69, 72], 45),  # Am
        ([50, 57, 60, 64], 38),  # Dm9
        ([52, 59, 64, 68], 40),  # E7
        ([57, 64, 69, 72], 45),  # Am
    ]
    for i, (chd, bass) in enumerate(intro_chords):
        bar = b + i * 4
        sb.guzheng_arp(bar, chd, 4.0, vel=68, pattern="sparse" if i < 4 else "flow")
        sb.yangqin_sparkle(bar, chd, 4.0, vel=52, dense=False)
        sb.piano_voicing(bar, [bass + 12] + chd[:3], 4.0, vel=58)
        if i in (0, 4):
            sb.note(10, bar, 1.8, 43, 66)  # Distant solemn drum

    # Breathy Dizi intro sigh establishing the core motif
    intro_mel = [
        (0.5, 1.5, 76, 76, "scoop"), (2.0, 1.0, 79, 80, "vib"), (3.0, 1.0, 81, 84, "vib"),
        (4.0, 2.5, 84, 86, "fall"), (6.5, 1.5, 81, 78, "vib"),
        (8.0, 1.5, 79, 82, "scoop"), (9.5, 1.0, 76, 76, "plain"), (10.5, 1.5, 74, 74, "vib"),
        (12.0, 3.5, 76, 80, "fall"),
        (16.5, 1.5, 76, 78, "scoop"), (18.0, 1.0, 79, 84, "vib"), (19.0, 1.0, 81, 88, "grace"),
        (20.0, 2.0, 86, 88, "cry"), (22.0, 2.0, 84, 82, "fall"),
        (24.0, 1.5, 83, 84, "scoop"), (25.5, 1.0, 81, 80, "plain"), (26.5, 1.5, 80, 82, "vib"),  # G#5 变宫 tension!
        (28.0, 3.5, 81, 84, "fall"),
    ]
    for off, dur, p, v, st in intro_mel:
        sb.singing_note(1, b + off, dur, p, v, style=st)
        sb.singing_note(11, b + off, dur, p, int(v * 0.42), style="plain", cc_swell=False)
    b += 32.0

    # =========================================================================
    # CHAPTER 2: 主歌·红袖低吟 (Verse 1, 16 bars = 64 beats — Chromatic Descending Bass!)
    # =========================================================================
    add_ch("主歌·红袖低吟", b)
    # Iconic 牵丝戏/壁上观 chromatic descending bass: Am -> Am/G# -> Am/G -> D/F# -> Fmaj7 -> Em7 -> Dm7 -> E7
    verse_prog = [
        ([57, 60, 64, 69], 45),  # Am
        ([56, 60, 64, 69], 44),  # Am/G#
        ([55, 60, 64, 69], 43),  # Am/G
        ([54, 57, 62, 66], 42),  # D/F# (燕乐 #4 F#!)
        ([53, 57, 60, 64], 41),  # Fmaj7
        ([52, 55, 59, 64], 40),  # Em7
        ([50, 53, 57, 60], 38),  # Dm7
        ([52, 56, 59, 64], 40),  # E7
    ] * 2
    for i, (chd, bass) in enumerate(verse_prog):
        bar = b + i * 4
        nxt = verse_prog[i + 1][1] if i + 1 < len(verse_prog) else 41
        sb.guzheng_arp(bar, chd, 4.0, vel=72, pattern="flow")
        sb.yangqin_sparkle(bar, chd, 4.0, vel=58, dense=(i >= 8))
        sb.piano_voicing(bar, [bass + 12] + chd[:3], 4.0, vel=64)
        sb.bass_line(bar, bass, nxt, 4.0, vel=84, groove="soft" if i < 4 else "ballad")
        if i >= 4:
            sb.pop_drums(bar, mode="verse_rim", fill=(i == 15))
        if i >= 8:
            sb.strings_pad(bar, chd, 4.0, vel=64)
        if i in (7, 15):
            sb.pipa_tremolo(bar + 2.0, 1.8, chd[-1], vel=76)

    # Intimate singing Erhu lead melody (Verse 1A + 1B with climbing emotional peak)
    verse_mel = [
        # Bars 1-4 (Am -> Am/G# -> Am/G -> D/F#)
        (0.5, 1.0, 69, 86, "scoop"), (1.5, 0.5, 72, 82, "plain"), (2.0, 1.0, 74, 88, "vib"), (3.0, 1.0, 76, 90, "vib"),
        (4.0, 2.0, 76, 92, "cry"), (6.0, 1.0, 74, 84, "plain"), (7.0, 1.0, 72, 84, "vib"),
        (8.0, 1.5, 71, 86, "scoop"), (9.5, 0.5, 69, 80, "plain"), (10.0, 2.0, 67, 84, "fall"),
        (12.0, 1.5, 69, 88, "scoop"), (13.5, 2.2, 66, 84, "cry"),  # F#4 bittersweet 变徵!
        # Bars 5-8 (Fmaj7 -> Em7 -> Dm7 -> E7)
        (16.5, 1.0, 64, 84, "scoop"), (17.5, 0.5, 67, 82, "plain"), (18.0, 1.0, 69, 88, "vib"), (19.0, 1.0, 72, 90, "vib"),
        (20.0, 2.0, 71, 90, "fall"), (22.0, 1.5, 67, 84, "vib"),
        (24.0, 1.5, 69, 88, "scoop"), (25.5, 1.0, 72, 88, "vib"), (26.5, 1.5, 74, 92, "vib"),
        (28.0, 3.2, 76, 94, "cry"),
        # Bars 9-12 (Second half climbs into higher emotional intensity)
        (32.5, 1.0, 76, 92, "scoop"), (33.5, 0.5, 79, 90, "plain"), (34.0, 1.0, 81, 96, "vib"), (35.0, 1.0, 79, 92, "plain"),
        (36.0, 2.0, 80, 96, "cry"), (38.0, 1.0, 76, 88, "plain"), (39.0, 1.0, 74, 88, "vib"),
        (40.0, 1.5, 76, 92, "scoop"), (41.5, 0.5, 79, 90, "plain"), (42.0, 2.0, 76, 90, "fall"),
        (44.0, 1.5, 74, 90, "scoop"), (45.5, 2.2, 78, 92, "cry"),  # F#5 变徵
        # Bars 13-16
        (48.5, 1.0, 72, 90, "scoop"), (49.5, 0.5, 74, 88, "plain"), (50.0, 1.0, 76, 94, "vib"), (51.0, 1.0, 79, 96, "grace"),
        (52.0, 2.0, 76, 94, "vib"), (54.0, 1.5, 74, 88, "fall"),
        (56.0, 1.5, 72, 90, "scoop"), (57.5, 1.0, 74, 92, "vib"), (58.5, 1.5, 76, 96, "vib"),
        (60.0, 2.0, 79, 98, "scoop"), (62.0, 1.8, 80, 100, "cry"),  # G#5 leading straight to Pre-Chorus!
    ]
    for off, dur, p, v, st in verse_mel:
        sb.singing_note(0, b + off, dur, p, v, style=st)
    b += 64.0

    # =========================================================================
    # CHAPTER 3: 副歌·牵丝入戏 (Pre-Chorus 8 bars + Explosive Chorus 16 bars = 96 beats)
    # =========================================================================
    add_ch("副歌·牵丝入戏", b)
    pre_prog = [
        ([53, 57, 60, 64], 41),  # Fmaj7
        ([55, 59, 62, 64], 43),  # G6
        ([52, 55, 59, 62], 40),  # Em7
        ([57, 60, 64, 67], 45),  # Am7
        ([50, 53, 57, 64], 38),  # Dm9
        ([53, 57, 60, 64], 43),  # F/G
        ([52, 56, 59, 64], 40),  # E7
        ([52, 56, 59, 68], 40),  # E7 climax swell!
    ]
    for i, (chd, bass) in enumerate(pre_prog):
        bar = b + i * 4
        nxt = pre_prog[i + 1][1] if i + 1 < len(pre_prog) else 41
        sb.guzheng_arp(bar, chd, 4.0, vel=82, pattern="drive")
        sb.yangqin_sparkle(bar, chd, 4.0, vel=68, dense=True)
        sb.strings_pad(bar, chd, 4.0, vel=76 + i * 2)
        sb.bass_line(bar, bass, nxt, 4.0, vel=92, groove="ballad")
        sb.pop_drums(bar, mode="pre", fill=(i == 7), crash=(i == 0))
        if i in (3, 6, 7):
            sb.pipa_tremolo(bar + 1.0, 2.6, chd[-1] + 12, vel=86 + i)

    pre_mel = [
        (0.0, 1.5, 81, 96, "scoop"), (1.5, 0.5, 79, 92, "plain"), (2.0, 2.0, 76, 94, "vib"),
        (4.0, 1.5, 79, 96, "scoop"), (5.5, 0.5, 76, 92, "plain"), (6.0, 2.0, 74, 92, "vib"),
        (8.0, 1.5, 76, 96, "scoop"), (9.5, 1.0, 79, 96, "vib"), (10.5, 1.5, 81, 100, "grace"),
        (12.0, 3.2, 84, 102, "cry"),
        (16.0, 1.5, 86, 102, "scoop"), (17.5, 0.5, 84, 96, "plain"), (18.0, 2.0, 81, 98, "vib"),
        (20.0, 1.5, 84, 102, "scoop"), (21.5, 0.5, 81, 96, "plain"), (22.0, 2.0, 79, 96, "vib"),
        (24.0, 2.0, 81, 104, "scoop"), (26.0, 2.0, 83, 108, "vib"),
        (28.0, 3.5, 84, 110, "cry"),  # Soaring into the Chorus!
    ]
    for off, dur, p, v, st in pre_mel:
        sb.singing_note(0, b + off, dur, p, v, style=st)
        sb.singing_note(1, b + off, dur, p, int(v * 0.78), style="vib", cc_swell=False)

    # Huge Guzheng 刮奏 + Reverse Cymbal launching into Chorus 1!
    sb.guzheng_gliss(b + 32.0, pentatonic_gliss_notes(9, 57, 88), vel_start=62, vel_end=116, dur_beats=1.2)
    sb.note(13, b + 30.0, 2.0, 60, 76)  # subtle swell
    b += 32.0

    # Helper to render the Explosive 4-5-3-6-2-5-1 Chorus (reused in Final Key-Up +2!)
    def write_chorus(start_b, shift=0, suona_peak=False):
        root_pc = (9 + shift) % 12
        chorus_prog = [
            (tr([53, 57, 60, 64], shift), 41 + shift),  # IV  Fmaj7
            (tr([55, 59, 62, 64], shift), 43 + shift),  # V   G6
            (tr([52, 55, 59, 64], shift), 40 + shift),  # iii Em7
            (tr([57, 60, 64, 67], shift), 45 + shift),  # vi  Am7
            (tr([50, 53, 57, 60], shift), 38 + shift),  # ii  Dm7
            (tr([55, 60, 62, 67], shift), 43 + shift),  # Vsus G7sus4
            (tr([48, 52, 55, 59], shift), 36 + shift),  # I   Cmaj7
            (tr([52, 56, 59, 64], shift), 40 + shift),  # III7 E7 (theatrical turnaround!)
        ] * 2
        for i, (chd, bass) in enumerate(chorus_prog):
            bar = start_b + i * 4
            nxt = chorus_prog[i + 1][1] if i + 1 < len(chorus_prog) else 45 + shift
            sb.guzheng_arp(bar, chd, 4.0, vel=90, pattern="drive")
            sb.yangqin_sparkle(bar, chd, 4.0, vel=76, dense=True)
            sb.strings_pad(bar, chd + [chd[-1] + 12], 4.0, vel=90 if shift == 0 else 98)
            sb.bass_line(bar, bass, nxt, 4.0, vel=102, groove="pop")
            sb.pop_drums(bar, mode="chorus", fill=(i in (7, 15)), crash=(i in (0, 8)))
            # Crisp Pipa rhythmic accent & tremolo on bars 3, 7, 11, 15
            if i % 4 == 3:
                sb.pipa_tremolo(bar + 2.0, 1.8, chd[-1] + 12, vel=94)
            else:
                for p_off in (0.0, 0.75, 1.5, 2.5, 3.25):
                    sb.note(4, bar + p_off, 0.3, chd[1] + 12, 82)
            # Sweeping Guzheng 刮奏 into bar 8 & climax bar 12
            if i in (7, 11):
                sb.guzheng_gliss(bar + 4.0, pentatonic_gliss_notes(root_pc, 57 + shift, 88 + shift), 66, 116, 0.9)

        # Soaring, unforgettable 16-bar Guofeng Pop Chorus Hook!
        hook = [
            # Phrase 1 (IV -> V -> iii -> vi): soaring octave cry!
            (0.0, 0.75, 81, 108, "scoop"), (0.75, 0.75, 84, 106, "plain"), (1.5, 1.0, 86, 112, "grace"), (2.5, 1.5, 88, 116, "cry"),
            (4.0, 1.0, 86, 108, "plain"), (5.0, 0.5, 84, 102, "plain"), (5.5, 1.0, 83, 106, "vib"), (6.5, 1.5, 81, 104, "fall"),
            (8.0, 0.75, 79, 104, "scoop"), (8.75, 0.75, 81, 106, "plain"), (9.5, 1.0, 84, 110, "vib"), (10.5, 1.5, 83, 108, "cry"),
            (12.0, 2.5, 81, 110, "vib"), (14.5, 1.5, 76, 98, "fall"),
            # Phrase 2 (ii -> Vsus -> I -> III7): emotional turn
            (16.0, 0.75, 74, 102, "scoop"), (16.75, 0.75, 76, 104, "plain"), (17.5, 1.0, 81, 110, "vib"), (18.5, 1.5, 79, 108, "vib"),
            (20.0, 1.5, 79, 108, "scoop"), (21.5, 0.5, 81, 104, "plain"), (22.0, 2.0, 83, 110, "cry"),
            (24.0, 1.5, 84, 112, "scoop"), (25.5, 1.0, 83, 106, "plain"), (26.5, 1.5, 81, 106, "vib"),
            (28.0, 2.0, 80, 108, "cry"), (30.0, 1.8, 83, 112, "scoop"),  # G#5 -> B5 theatrical pull!
            # Phrase 3 (Second half higher peak!)
            (32.0, 0.75, 84, 112, "scoop"), (32.75, 0.75, 86, 112, "plain"), (33.5, 1.0, 88, 118, "grace"), (34.5, 1.5, 91, 120, "cry"),
            (36.0, 1.0, 88, 114, "plain"), (37.0, 0.5, 86, 108, "plain"), (37.5, 1.0, 84, 112, "vib"), (38.5, 1.5, 83, 108, "fall"),
            (40.0, 0.75, 81, 110, "scoop"), (40.75, 0.75, 84, 112, "plain"), (41.5, 1.0, 86, 114, "vib"), (42.5, 1.5, 88, 118, "cry"),
            (44.0, 2.5, 84, 114, "vib"), (46.5, 1.5, 81, 104, "fall"),
            # Phrase 4 (Resolution)
            (48.0, 1.0, 86, 112, "scoop"), (49.0, 0.5, 84, 106, "plain"), (49.5, 1.0, 81, 110, "vib"), (50.5, 1.5, 79, 108, "vib"),
            (52.0, 1.5, 81, 112, "scoop"), (53.5, 1.0, 83, 112, "vib"), (54.5, 1.5, 84, 114, "grace"),
            (56.0, 2.0, 88, 118, "cry"), (58.0, 2.0, 86, 112, "fall"),
            (60.0, 3.6, 81, 116, "cry"),
        ]
        for off, dur, p, v, st in hook:
            pp = p + shift
            # Erhu leads with passionate singing pitch bends; Dizi doubles cleanly for bright Guofeng lift
            sb.singing_note(0, start_b + off, dur, pp - 12 if pp > 88 else pp, v, style=st)
            sb.singing_note(1, start_b + off, dur, pp, int(v * 0.84), style="vib", cc_swell=False)
            sb.singing_note(11, start_b + off, dur, pp, int(v * 0.34), style="plain", cc_swell=False)
            # Tasteful Suona theatrical accent strictly on the Phrase 3 climax peak (bars 9-12 of key-up chorus!)
            if suona_peak and 32.0 <= off <= 44.0:
                sb.singing_note(7, start_b + off, dur, pp - 12, int(v * 0.56), style=st, cc_swell=False)

    write_chorus(b, shift=0, suona_peak=False)
    b += 64.0

    # =========================================================================
    # CHAPTER 4: 戏腔·板鼓甩腔 (Theatrical Opera Bridge, 16 bars = 64 beats!)
    # =========================================================================
    add_ch("戏腔·板鼓甩腔", b)
    bridge_chords = [
        ([57, 64, 69], 45), ([57, 64, 69], 45), ([53, 60, 64], 41), ([52, 56, 59], 40),
        ([57, 64, 69], 45), ([50, 57, 62], 38), ([55, 62, 67], 43), ([52, 56, 59], 40),
        ([53, 57, 60], 41), ([55, 59, 62], 43), ([52, 55, 59], 40), ([57, 60, 64], 45),
        ([50, 53, 57], 38), ([52, 56, 59], 40), ([54, 58, 61], 42), ([54, 58, 61], 42),  # F#7 pivot to B Minor!
    ]
    for i, (chd, bass) in enumerate(bridge_chords):
        bar = b + i * 4
        sb.pop_drums(bar, mode="opera_bridge", fill=(i == 15), crash=(i in (0, 8)))
        sb.yangqin_sparkle(bar, chd, 4.0, vel=74, dense=(i >= 8))
        if i % 2 == 0:
            sb.pipa_tremolo(bar, 1.5, chd[-1] + 12, vel=90)
        else:
            sb.guzheng_arp(bar, chd, 4.0, vel=82, pattern="sparse")
        if i >= 8:
            sb.strings_pad(bar, chd, 4.0, vel=68 + (i - 8) * 4)
            sb.bass_line(bar, bass, bridge_chords[min(15, i + 1)][1], 4.0, vel=88, groove="soft")
        if i == 15:
            # Massive Guzheng glissando in NEW KEY (B Minor) launching Key-Up Chorus!
            sb.guzheng_gliss(bar + 4.0, pentatonic_gliss_notes(11, 59, 90), 70, 122, 1.25)

    # Virtuosic Qingyi 戏腔 solo (high expressive pitch-bend scoops, weeping vibrato & 甩腔!)
    opera_solo = [
        (0.5, 1.5, 81, 98, "cry"), (2.0, 0.75, 84, 96, "grace"), (2.75, 1.25, 86, 104, "scoop"),
        (4.0, 2.5, 88, 108, "cry"), (6.5, 1.5, 84, 96, "fall"),
        (8.5, 1.0, 81, 98, "scoop"), (9.5, 0.5, 84, 96, "plain"), (10.0, 2.0, 86, 104, "cry"),
        (12.0, 1.5, 83, 100, "scoop"), (13.5, 2.2, 80, 102, "cry"),  # G#5 Peking Opera ache!
        (16.5, 1.0, 81, 100, "scoop"), (17.5, 0.5, 83, 98, "plain"), (18.0, 1.0, 84, 104, "grace"), (19.0, 1.0, 86, 106, "vib"),
        (20.0, 2.0, 88, 110, "cry"), (22.0, 1.0, 86, 100, "plain"), (23.0, 1.0, 84, 98, "fall"),
        (24.0, 1.5, 83, 102, "scoop"), (25.5, 1.0, 81, 100, "vib"), (26.5, 1.5, 79, 98, "fall"),
        (28.0, 3.2, 80, 106, "cry"),
        # Second half builds dramatically toward the B-Minor key modulation!
        (32.5, 1.0, 81, 104, "scoop"), (33.5, 0.5, 84, 102, "plain"), (34.0, 2.0, 88, 112, "cry"),
        (36.0, 1.5, 86, 108, "scoop"), (37.5, 2.0, 83, 106, "fall"),
        (40.0, 1.0, 84, 106, "scoop"), (41.0, 1.0, 86, 110, "vib"), (42.0, 2.0, 88, 114, "cry"),
        (44.0, 2.5, 91, 116, "cry"), (46.5, 1.2, 88, 108, "fall"),
        (48.0, 1.5, 86, 110, "scoop"), (49.5, 1.0, 84, 108, "plain"), (50.5, 1.5, 83, 110, "vib"),
        (52.0, 2.0, 84, 112, "scoop"), (54.0, 2.0, 86, 114, "vib"),
        (56.0, 2.0, 85, 116, "scoop"), (58.0, 2.0, 87, 118, "vib"),  # C#6 -> D#6 modulation pull!
        (60.0, 3.5, 90, 120, "cry"),  # F#6 peak into B Minor Final Chorus!
    ]
    for off, dur, p, v, st in opera_solo:
        sb.singing_note(0, b + off, dur, p - 12 if p > 88 else p, v, style=st)
        sb.singing_note(1, b + off, dur, p, int(v * 0.80), style="cry" if st == "cry" else "vib", cc_swell=False)
    b += 64.0

    # =========================================================================
    # CHAPTER 5: 升调·惊梦终章 (Key-Up Final Chorus +2 -> B Minor, 16 bars = 64 beats!)
    # =========================================================================
    add_ch("升调·惊梦终章", b)
    write_chorus(b, shift=2, suona_peak=True)
    b += 64.0

    # =========================================================================
    # CHAPTER 6: 尾声·余音散尽 (Quiet Theatrical Coda in B Minor, 8 bars = 32 beats)
    # =========================================================================
    add_ch("尾声·余音散尽", b)
    coda_chords = [
        ([55, 59, 62, 66], 43),  # Gmaj7
        ([57, 61, 64, 66], 45),  # A6
        ([54, 57, 61, 66], 42),  # F#m7
        ([59, 62, 66, 71], 47),  # Bm
        ([52, 55, 59, 62], 40),  # Em7
        ([54, 58, 61, 66], 42),  # F#7
        ([59, 62, 66, 71], 47),  # Bm
        ([59, 66, 71, 78], 47),  # Bm9 open harmonic
    ]
    for i, (chd, bass) in enumerate(coda_chords):
        bar = b + i * 4
        sb.guzheng_arp(bar, chd, 4.0, vel=max(44, 72 - i * 4), pattern="sparse")
        if i < 6:
            sb.yangqin_sparkle(bar, chd, 4.0, vel=max(38, 56 - i * 4), dense=False)
            sb.piano_voicing(bar, [bass + 12] + chd[:3], 4.0, vel=max(42, 60 - i * 3))
        if i == 0:
            sb.note(9, bar, 2.5, CRASH, 76)
            sb.note(10, bar, 2.0, 45, 72)

    coda_mel = [
        (0.5, 1.5, 78, 86, "scoop"), (2.0, 1.0, 81, 88, "vib"), (3.0, 1.0, 83, 90, "vib"),
        (4.0, 2.5, 86, 88, "fall"), (6.5, 1.5, 83, 80, "vib"),
        (8.0, 1.5, 81, 82, "scoop"), (9.5, 1.5, 78, 78, "fall"),
        (12.0, 3.5, 78, 82, "vib"),
        (16.5, 1.5, 76, 74, "scoop"), (18.0, 2.0, 78, 76, "vib"),
        (20.0, 2.0, 82, 74, "cry"),  # A#5 lingering sigh
        (24.0, 6.0, 83, 76, "fall"),  # Final B5 fading tenderly into silence
    ]
    for off, dur, p, v, st in coda_mel:
        sb.singing_note(0, b + off, dur, p, v, style=st)
    b += 32.0

    total_sec = sb.t(b) + 4.5
    return dict(
        id="study-qingyi",
        title="画屏惊梦",
        tag="戏韵国风流行 · 真二胡、扬琴、古筝刮奏、板鼓戏腔与唢呐",
        desc="以《牵丝戏》《青衣》式的下行半音低音与 4536251 引擎铺陈，真二胡弯音滑音吟唱戏腔，板鼓桥段后升大二度轰出终章。",
        color="#c86b5e",
        chapters=chapters,
        total_sec=total_sec,
        builder=sb,
    )


def compose_bishang():
    """Track 2: 《墨染壁上观》 — 78 BPM, D Minor -> E Minor (+2) Epic Melancholy Guofeng Pop."""
    sb = ScoreBuilder(bpm=78.0)
    chapters = []

    def add_ch(title, beat):
        chapters.append(dict(title=title, start=round(sb.t(beat))))

    def tr(notes, shift):
        return [n + shift for n in notes]

    b = 0.0

    # =========================================================================
    # CHAPTER 1: 开卷·残壁孤灯 (Intro, 8 bars = 32 beats)
    # =========================================================================
    add_ch("开卷·残壁孤灯", b)
    intro_chords = [
        ([50, 57, 62, 65], 38),  # Dm
        ([46, 53, 57, 62], 34),  # Bbmaj7
        ([48, 55, 60, 64], 36),  # C6
        ([50, 57, 62, 64], 38),  # Dm(add9)
        ([50, 57, 62, 65], 38),  # Dm
        ([43, 50, 55, 58], 31),  # Gm7
        ([45, 52, 57, 61], 33),  # A7
        ([50, 57, 62, 65], 38),  # Dm
    ]
    for i, (chd, bass) in enumerate(intro_chords):
        bar = b + i * 4
        sb.guzheng_arp(bar, [n + 12 for n in chd], 4.0, vel=68, pattern="sparse" if i < 4 else "flow")
        sb.yangqin_sparkle(bar, [n + 12 for n in chd], 4.0, vel=54, dense=False)
        sb.piano_voicing(bar, chd, 4.0, vel=60)
        if i in (0, 2, 4, 6):
            sb.note(10, bar, 2.0, 41, 78)  # Deep solemn Taiko pulse

    # Lone breathy Xiao/Dizi lament
    intro_mel = [
        (0.5, 1.5, 69, 76, "scoop"), (2.0, 1.0, 74, 82, "vib"), (3.0, 1.0, 76, 84, "vib"),
        (4.0, 2.5, 77, 86, "fall"), (6.5, 1.5, 76, 80, "vib"),
        (8.0, 1.5, 74, 82, "scoop"), (9.5, 1.0, 72, 78, "plain"), (10.5, 1.5, 69, 76, "fall"),
        (12.0, 3.5, 74, 82, "vib"),
        (16.5, 1.5, 74, 80, "scoop"), (18.0, 1.0, 77, 86, "vib"), (19.0, 1.0, 79, 88, "grace"),
        (20.0, 2.5, 81, 90, "cry"), (22.5, 1.5, 79, 84, "fall"),
        (24.0, 1.5, 77, 84, "scoop"), (25.5, 1.0, 76, 82, "plain"), (26.5, 1.5, 73, 84, "vib"),  # C#5 leading tone
        (28.0, 3.5, 74, 86, "fall"),
    ]
    for off, dur, p, v, st in intro_mel:
        sb.singing_note(1, b + off, dur, p, v, style=st)
        sb.singing_note(11, b + off, dur, p, int(v * 0.55), style="plain", cc_swell=False)
    b += 32.0

    # =========================================================================
    # CHAPTER 2: 主歌·青衫旧梦 (Verse 1, 16 bars = 64 beats)
    # =========================================================================
    add_ch("主歌·青衫旧梦", b)
    verse_prog = [
        ([50, 57, 62, 65], 38),  # Dm9
        ([48, 55, 60, 64], 40),  # C/E
        ([53, 57, 60, 64], 41),  # Fmaj7
        ([46, 53, 57, 62], 34),  # Bbmaj7
        ([43, 50, 55, 58], 43),  # Gm7
        ([50, 53, 57, 62], 41),  # Dm/F
        ([52, 56, 59, 64], 44),  # E7/G# (tragic chromatic climb!)
        ([45, 52, 57, 61], 45),  # A7
    ] * 2
    for i, (chd, bass) in enumerate(verse_prog):
        bar = b + i * 4
        nxt = verse_prog[i + 1][1] if i + 1 < len(verse_prog) else 34
        sb.guzheng_arp(bar, [n + 12 for n in chd], 4.0, vel=72, pattern="flow")
        sb.yangqin_sparkle(bar, [n + 12 for n in chd], 4.0, vel=60, dense=(i >= 8))
        sb.piano_voicing(bar, chd, 4.0, vel=66)
        sb.bass_line(bar, bass, nxt, 4.0, vel=86, groove="soft" if i < 4 else "ballad")
        # Warm solo cello singing counterline in low register
        sb.note(6, bar, 3.8, chd[1], 70 if i < 8 else 78)
        if i >= 4:
            sb.pop_drums(bar, mode="verse_rim", fill=(i == 15))
        if i >= 8:
            sb.strings_pad(bar, [n + 12 for n in chd], 4.0, vel=66)

    verse_mel = [
        (0.5, 1.0, 69, 88, "scoop"), (1.5, 0.5, 72, 84, "plain"), (2.0, 1.0, 74, 90, "vib"), (3.0, 1.0, 76, 92, "vib"),
        (4.0, 2.0, 76, 92, "fall"), (6.0, 1.0, 74, 86, "plain"), (7.0, 1.0, 72, 86, "vib"),
        (8.0, 1.5, 77, 92, "scoop"), (9.5, 0.5, 76, 88, "plain"), (10.0, 2.0, 74, 90, "vib"),
        (12.0, 3.2, 69, 88, "fall"),
        (16.5, 1.0, 67, 86, "scoop"), (17.5, 0.5, 69, 84, "plain"), (18.0, 1.0, 70, 90, "vib"), (19.0, 1.0, 74, 92, "vib"),
        (20.0, 2.0, 74, 92, "cry"), (22.0, 1.5, 72, 86, "fall"),
        (24.0, 1.5, 71, 90, "scoop"), (25.5, 1.0, 74, 92, "vib"), (26.5, 1.5, 76, 94, "vib"),
        (28.0, 3.4, 73, 96, "cry"),  # C#5 ache!
        # Second half
        (32.5, 1.0, 74, 92, "scoop"), (33.5, 0.5, 76, 90, "plain"), (34.0, 1.0, 77, 96, "vib"), (35.0, 1.0, 79, 96, "grace"),
        (36.0, 2.0, 81, 100, "cry"), (38.0, 1.0, 79, 92, "plain"), (39.0, 1.0, 77, 92, "vib"),
        (40.0, 1.5, 76, 94, "scoop"), (41.5, 0.5, 77, 92, "plain"), (42.0, 2.0, 74, 94, "fall"),
        (44.0, 3.2, 74, 94, "vib"),
        (48.5, 1.0, 70, 90, "scoop"), (49.5, 0.5, 72, 90, "plain"), (50.0, 1.0, 74, 96, "vib"), (51.0, 1.0, 77, 98, "vib"),
        (52.0, 2.0, 76, 96, "fall"), (54.0, 1.5, 74, 90, "vib"),
        (56.0, 1.5, 76, 96, "scoop"), (57.5, 1.0, 77, 98, "vib"), (58.5, 1.5, 79, 100, "vib"),
        (60.0, 3.5, 81, 104, "cry"),
    ]
    for off, dur, p, v, st in verse_mel:
        sb.singing_note(0, b + off, dur, p, v, style=st)
    b += 64.0

    # =========================================================================
    # CHAPTER 3: 副歌·长风难却 (Pre-Chorus 8 bars + Anthemic Chorus 16 bars = 96 beats)
    # =========================================================================
    add_ch("副歌·长风难却", b)
    pre_prog = [
        ([46, 53, 57, 62], 34),  # Bbmaj7
        ([48, 55, 60, 62], 36),  # C6
        ([45, 52, 57, 60], 33),  # Am7
        ([50, 57, 62, 65], 38),  # Dm7
        ([43, 50, 55, 58], 31),  # Gm7
        ([46, 53, 57, 62], 36),  # Bb/C
        ([45, 52, 57, 61], 33),  # A7
        ([45, 52, 57, 64], 33),  # A7 swell
    ]
    for i, (chd, bass) in enumerate(pre_prog):
        bar = b + i * 4
        nxt = pre_prog[i + 1][1] if i + 1 < len(pre_prog) else 34
        sb.guzheng_arp(bar, [n + 12 for n in chd], 4.0, vel=84, pattern="drive")
        sb.yangqin_sparkle(bar, [n + 12 for n in chd], 4.0, vel=70, dense=True)
        sb.strings_pad(bar, [n + 12 for n in chd], 4.0, vel=78 + i * 2)
        sb.note(6, bar, 3.8, chd[1], 84)
        sb.bass_line(bar, bass, nxt, 4.0, vel=94, groove="ballad")
        sb.pop_drums(bar, mode="pre", fill=(i == 7), crash=(i == 0))
        if i in (3, 6, 7):
            sb.pipa_tremolo(bar + 1.0, 2.5, chd[-1] + 12, vel=88)

    pre_mel = [
        (0.0, 1.5, 77, 96, "scoop"), (1.5, 0.5, 76, 92, "plain"), (2.0, 2.0, 74, 94, "vib"),
        (4.0, 1.5, 79, 98, "scoop"), (5.5, 0.5, 77, 94, "plain"), (6.0, 2.0, 76, 94, "vib"),
        (8.0, 1.5, 79, 100, "scoop"), (9.5, 1.0, 81, 102, "vib"), (10.5, 1.5, 84, 106, "grace"),
        (12.0, 3.2, 86, 108, "cry"),
        (16.0, 1.5, 84, 104, "scoop"), (17.5, 0.5, 81, 98, "plain"), (18.0, 2.0, 79, 100, "vib"),
        (20.0, 1.5, 81, 104, "scoop"), (21.5, 0.5, 79, 98, "plain"), (22.0, 2.0, 77, 100, "vib"),
        (24.0, 2.0, 79, 106, "scoop"), (26.0, 2.0, 81, 110, "vib"),
        (28.0, 3.5, 85, 112, "cry"),  # C#6 soaring pull into Chorus!
    ]
    for off, dur, p, v, st in pre_mel:
        sb.singing_note(0, b + off, dur, p, v, style=st)
        sb.singing_note(1, b + off, dur, p, int(v * 0.78), style="vib", cc_swell=False)
    sb.guzheng_gliss(b + 32.0, pentatonic_gliss_notes(2, 50, 84), 64, 118, 1.2)
    b += 32.0

    def write_epic_chorus(start_b, shift=0, suona_peak=False):
        root_pc = (2 + shift) % 12
        chorus_prog = [
            (tr([46, 53, 57, 62], shift), 34 + shift),  # Bbmaj7
            (tr([48, 55, 60, 62], shift), 36 + shift),  # C6
            (tr([45, 52, 57, 60], shift), 33 + shift),  # Am7
            (tr([50, 57, 62, 65], shift), 38 + shift),  # Dm9
            (tr([43, 50, 55, 58], shift), 31 + shift),  # Gm7
            (tr([48, 53, 55, 60], shift), 36 + shift),  # C7sus4
            (tr([41, 48, 53, 57], shift), 41 + shift),  # Fmaj7
            (tr([45, 52, 57, 61], shift), 33 + shift),  # A7
        ] * 2
        for i, (chd, bass) in enumerate(chorus_prog):
            bar = start_b + i * 4
            nxt = chorus_prog[i + 1][1] if i + 1 < len(chorus_prog) else 38 + shift
            hi_chd = [n + 12 for n in chd]
            sb.guzheng_arp(bar, hi_chd, 4.0, vel=90, pattern="drive")
            sb.yangqin_sparkle(bar, hi_chd, 4.0, vel=76, dense=True)
            sb.strings_pad(bar, hi_chd + [hi_chd[-1] + 12], 4.0, vel=92 if shift == 0 else 100)
            sb.note(6, bar, 3.8, chd[1] + 12, 90)
            sb.bass_line(bar, bass, nxt, 4.0, vel=102, groove="pop")
            sb.pop_drums(bar, mode="chorus", fill=(i in (7, 15)), crash=(i in (0, 8)))
            if i % 4 == 3:
                sb.pipa_tremolo(bar + 2.0, 1.8, hi_chd[-1], vel=94)
            if i in (7, 11):
                sb.guzheng_gliss(bar + 4.0, pentatonic_gliss_notes(root_pc, 50 + shift, 84 + shift), 68, 118, 0.9)

        hook = [
            (0.0, 1.0, 86, 112, "scoop"), (1.0, 0.5, 84, 106, "plain"), (1.5, 1.0, 81, 110, "vib"), (2.5, 1.5, 79, 108, "cry"),
            (4.0, 1.0, 81, 110, "scoop"), (5.0, 0.5, 84, 108, "plain"), (5.5, 1.0, 86, 114, "grace"), (6.5, 1.5, 89, 118, "cry"),
            (8.0, 1.0, 88, 112, "plain"), (9.0, 0.5, 86, 106, "plain"), (9.5, 1.0, 84, 110, "vib"), (10.5, 1.5, 81, 108, "fall"),
            (12.0, 2.5, 86, 114, "vib"), (14.5, 1.5, 81, 102, "fall"),
            (16.0, 0.75, 79, 104, "scoop"), (16.75, 0.75, 81, 106, "plain"), (17.5, 1.0, 82, 110, "vib"), (18.5, 1.5, 86, 114, "cry"),
            (20.0, 1.5, 84, 110, "scoop"), (21.5, 0.5, 81, 104, "plain"), (22.0, 2.0, 79, 108, "vib"),
            (24.0, 1.5, 81, 112, "scoop"), (25.5, 1.0, 84, 112, "vib"), (26.5, 1.5, 86, 114, "grace"),
            (28.0, 3.4, 85, 116, "cry"),  # C#6 tragic turn!
            # Second half soaring anthem
            (32.0, 1.0, 86, 114, "scoop"), (33.0, 0.5, 88, 112, "plain"), (33.5, 1.0, 89, 118, "grace"), (34.5, 1.5, 91, 120, "cry"),
            (36.0, 1.0, 89, 114, "plain"), (37.0, 0.5, 88, 110, "plain"), (37.5, 1.0, 86, 114, "vib"), (38.5, 1.5, 84, 110, "fall"),
            (40.0, 1.0, 81, 110, "scoop"), (41.0, 0.5, 84, 110, "plain"), (41.5, 1.0, 86, 116, "vib"), (42.5, 1.5, 89, 118, "cry"),
            (44.0, 2.5, 86, 114, "vib"), (46.5, 1.5, 81, 104, "fall"),
            (48.0, 1.0, 82, 110, "scoop"), (49.0, 0.5, 84, 108, "plain"), (49.5, 1.0, 86, 114, "vib"), (50.5, 1.5, 88, 116, "vib"),
            (52.0, 1.5, 89, 118, "scoop"), (53.5, 1.0, 88, 114, "plain"), (54.5, 1.5, 86, 114, "vib"),
            (56.0, 2.0, 88, 118, "cry"), (58.0, 2.0, 85, 114, "fall"),
            (60.0, 3.6, 86, 118, "cry"),
        ]
        for off, dur, p, v, st in hook:
            pp = p + shift
            sb.singing_note(0, start_b + off, dur, pp - 12 if pp > 87 else pp, v, style=st)
            sb.singing_note(1, start_b + off, dur, pp, int(v * 0.84), style="vib", cc_swell=False)
            if suona_peak and 32.0 <= off <= 44.0:
                sb.singing_note(7, start_b + off, dur, pp - 12, int(v * 0.52), style=st, cc_swell=False)

    write_epic_chorus(b, shift=0, suona_peak=False)
    b += 64.0

    # =========================================================================
    # CHAPTER 4: 间奏·丹青破墨 (Dramatic Instrumental Breakdown Bridge, 16 bars = 64 beats)
    # =========================================================================
    add_ch("间奏·丹青破墨", b)
    br_prog = [
        ([50, 57, 62], 38), ([50, 57, 62], 38), ([46, 53, 57], 34), ([48, 55, 60], 36),
        ([50, 57, 62], 38), ([43, 50, 55], 31), ([45, 52, 57], 33), ([45, 52, 57], 33),
        ([46, 53, 57], 34), ([48, 55, 60], 36), ([45, 52, 57], 33), ([50, 57, 62], 38),
        ([43, 50, 55], 31), ([45, 52, 57], 33), ([47, 54, 59], 35), ([47, 54, 59], 35),  # B7 pivot to E Minor!
    ]
    for i, (chd, bass) in enumerate(br_prog):
        bar = b + i * 4
        hi_chd = [n + 12 for n in chd]
        sb.pop_drums(bar, mode="opera_bridge" if i < 8 else "pre", fill=(i == 15), crash=(i in (0, 8)))
        sb.yangqin_sparkle(bar, hi_chd, 4.0, vel=76, dense=True)
        # Interlocking Pipa rhythmic drive
        for p_i in range(8):
            sb.note(4, bar + p_i * 0.5, 0.35, hi_chd[p_i % len(hi_chd)], 84 if p_i % 2 == 0 else 72)
        if i >= 6:
            sb.strings_pad(bar, hi_chd, 4.0, vel=72 + (i - 6) * 3)
            sb.bass_line(bar, bass, br_prog[min(15, i + 1)][1], 4.0, vel=92, groove="ballad")
        if i == 15:
            sb.guzheng_gliss(bar + 4.0, pentatonic_gliss_notes(4, 52, 86), 70, 122, 1.25)

    # Passionate Erhu bridge solo climbing into E Minor key change
    br_solo = [
        (0.5, 1.5, 74, 100, "cry"), (2.0, 1.0, 77, 102, "grace"), (3.0, 1.0, 79, 104, "vib"),
        (4.0, 2.5, 81, 108, "cry"), (6.5, 1.5, 77, 98, "fall"),
        (8.0, 1.5, 79, 102, "scoop"), (9.5, 1.0, 81, 106, "vib"), (10.5, 1.5, 84, 110, "grace"),
        (12.0, 3.2, 86, 112, "cry"),
        (16.0, 1.5, 84, 106, "scoop"), (17.5, 0.5, 81, 100, "plain"), (18.0, 2.0, 79, 104, "vib"),
        (20.0, 1.5, 77, 102, "scoop"), (21.5, 1.0, 76, 100, "plain"), (22.5, 1.5, 74, 102, "fall"),
        (24.0, 2.0, 73, 104, "cry"), (26.0, 2.0, 76, 106, "vib"),
        (28.0, 3.4, 81, 110, "cry"),
        (32.5, 1.0, 82, 108, "scoop"), (33.5, 0.5, 84, 106, "plain"), (34.0, 2.0, 86, 114, "cry"),
        (36.0, 1.5, 84, 110, "scoop"), (37.5, 2.0, 81, 108, "fall"),
        (40.0, 1.5, 84, 112, "scoop"), (41.5, 1.0, 86, 114, "vib"), (42.5, 1.5, 88, 116, "grace"),
        (44.0, 3.2, 89, 118, "cry"),
        (48.0, 1.5, 86, 112, "scoop"), (49.5, 1.0, 84, 110, "plain"), (50.5, 1.5, 83, 112, "vib"),
        (52.0, 2.0, 84, 114, "scoop"), (54.0, 2.0, 86, 116, "vib"),
        (56.0, 2.0, 87, 118, "scoop"), (58.0, 2.0, 88, 120, "vib"),  # D#6 -> E6 modulation pull!
        (60.0, 3.5, 91, 122, "cry"),
    ]
    for off, dur, p, v, st in br_solo:
        sb.singing_note(0, b + off, dur, p - 12 if p > 87 else p, v, style=st)
        if off >= 32.0:
            sb.singing_note(1, b + off, dur, p, int(v * 0.80), style="vib", cc_swell=False)
    b += 64.0

    # =========================================================================
    # CHAPTER 5: 升调·山河壁上 (Key-Up Final Chorus +2 -> E Minor, 16 bars = 64 beats!)
    # =========================================================================
    add_ch("升调·山河壁上", b)
    write_epic_chorus(b, shift=2, suona_peak=True)
    b += 64.0

    # =========================================================================
    # CHAPTER 6: 落款·一纸霜华 (Peaceful Coda in E Minor, 8 bars = 32 beats)
    # =========================================================================
    add_ch("落款·一纸霜华", b)
    coda_chords = [
        ([48, 55, 59, 64], 36),  # Cmaj7
        ([50, 57, 62, 64], 38),  # D6
        ([47, 54, 59, 62], 35),  # Bm7
        ([52, 59, 64, 67], 40),  # Em
        ([45, 52, 57, 60], 33),  # Am7
        ([47, 54, 59, 63], 35),  # B7
        ([52, 59, 64, 67], 40),  # Em
        ([52, 59, 64, 71], 40),  # Em9
    ]
    for i, (chd, bass) in enumerate(coda_chords):
        bar = b + i * 4
        sb.guzheng_arp(bar, [n + 12 for n in chd], 4.0, vel=max(44, 72 - i * 4), pattern="sparse")
        if i < 6:
            sb.piano_voicing(bar, chd, 4.0, vel=max(42, 64 - i * 3))
            sb.note(6, bar, 3.8, chd[1], max(42, 68 - i * 5))
        if i == 0:
            sb.note(9, bar, 2.5, CRASH, 76)
            sb.note(10, bar, 2.0, 41, 74)

    coda_mel = [
        (0.5, 1.5, 76, 86, "scoop"), (2.0, 1.0, 79, 88, "vib"), (3.0, 1.0, 81, 90, "vib"),
        (4.0, 2.5, 83, 88, "fall"), (6.5, 1.5, 81, 80, "vib"),
        (8.0, 1.5, 79, 82, "scoop"), (9.5, 1.5, 76, 78, "fall"),
        (12.0, 3.5, 76, 82, "vib"),
        (16.5, 1.5, 74, 74, "scoop"), (18.0, 2.0, 76, 76, "vib"),
        (20.0, 2.0, 75, 74, "cry"),
        (24.0, 6.0, 76, 76, "fall"),
    ]
    for off, dur, p, v, st in coda_mel:
        sb.singing_note(0, b + off, dur, p, v, style=st)
    b += 32.0

    total_sec = sb.t(b) + 4.5
    return dict(
        id="study-bishang",
        title="墨染壁上观",
        tag="史诗国风流行 · 真二胡、大提琴、古筝琵琶与现代抒情鼓组",
        desc="对标《壁上观》《难却》的苍茫悲壮气息，独奏大提琴托起真二胡高音泣诉，丹青间奏后升调推向壮阔终章。",
        color="#7b8fa6",
        chapters=chapters,
        total_sec=total_sec,
        builder=sb,
    )


def make_hall_ir(sr=RATE, seconds=2.4):
    """Smooth stereo concert-hall impulse response with early reflections + warm exponential tail."""
    rng = np.random.default_rng(20261217)
    n = int(sr * seconds)
    t = np.arange(n, dtype=np.float32) / sr
    ir = np.zeros((n, 2), dtype=np.float32)
    # Early reflections for spatial width
    for ms, gL, gR in [(18, 0.34, 0.22), (31, 0.22, 0.36), (47, 0.28, 0.19), (68, 0.18, 0.26), (92, 0.14, 0.16)]:
        idx = int(sr * ms / 1000.0)
        if idx < n:
            ir[idx, 0] += gL
            ir[idx, 1] += gR
    # Decorrelated lush velvet tail with progressive high-frequency damping
    noise_l = rng.standard_normal(n).astype(np.float32)
    noise_r = rng.standard_normal(n).astype(np.float32)
    env = np.exp(-t * 2.55) * np.clip((t - 0.025) / 0.04, 0.0, 1.0)
    # Simple warm 1-pole smoothing on tail
    alpha = 0.24
    for arr in (noise_l, noise_r):
        prev = 0.0
        for i in range(n):
            prev = prev + alpha * (arr[i] - prev)
            arr[i] = prev
    ir[:, 0] += noise_l * env * 0.20
    ir[:, 1] += noise_r * env * 0.20
    # Normalize IR energy
    ir /= np.sqrt(np.sum(ir ** 2) + 1e-8) * 1.15
    return ir


def render_bus(events, total_sec, allowed_channels, sr=RATE):
    """Render a specific subset of MIDI channels through our multi-SoundFont TinySoundFont synth."""
    synth = Synth(gain=-10, samplerate=sr)
    gs_id = synth.sfload(str(GS_SF2))
    erhu_id = synth.sfload(str(ERHU_SF2))
    yangqin_id = synth.sfload(str(YANGQIN_SF2))
    suona_id = synth.sfload(str(SUONA_SF2))

    # Configure programs, pan (CC10), volume (CC7), pitchbend range
    setup = {
        0: (erhu_id, 0, 0, 114, 60, 2.0),        # Real Erhu (center-left, expressive lead)
        1: (gs_id, 0, 73, 90, 70, 2.0),          # Dizi Flute (center-right)
        2: (gs_id, 0, 107, 96, 46, 2.0),         # Guzheng / Koto (left)
        3: (yangqin_id, 0, 0, 88, 82, 2.0),      # Real Yangqin (right)
        4: (gs_id, 0, 106, 94, 42, 2.0),         # Pipa / Shamisen (mid-left)
        5: (gs_id, 0, 48, 78, 64, 2.0),          # Cinematic Strings (wide)
        6: (gs_id, 0, 42, 92, 56, 2.0),          # Solo Cello
        7: (suona_id, 0, 0, 68, 68, 2.0),        # Real Suona (tasteful peak)
        8: (gs_id, 0, 33, 104, 64, 2.0),         # Electric Bass (center)
        9: (gs_id, 0, 0, 102, 64, 2.0),          # Modern Pop Drum Kit (center, is_drums=True)
        10: (gs_id, 0, 116, 102, 64, 2.0),       # Chinese Taiko Drum
        11: (gs_id, 0, 77, 66, 72, 2.0),         # Breathy Shakuhachi layer for Dizi
        12: (gs_id, 0, 115, 96, 76, 2.0),        # Bangu / Woodblock
        13: (gs_id, 0, 0, 84, 54, 2.0),          # Warm Grand Piano
    }
    for ch, (sfid, bank, prog, vol, pan, pb_r) in setup.items():
        if ch in allowed_channels:
            synth.program_select(ch, sfid, bank, prog, ch == 9)
            synth.control_change(ch, 7, vol)
            synth.control_change(ch, 10, pan)
            synth.control_change(ch, 11, 110)
            synth.pitchbend_range(ch, pb_r)
            synth.pitchbend(ch, 8192)

    filtered = [e for e in events if e[3] in allowed_channels]
    filtered.sort(key=lambda x: (x[0], x[1]))

    total_frames = int(math.ceil(total_sec * sr))
    out = np.zeros((total_frames, 2), dtype=np.float32)

    pos = 0
    idx = 0
    n_ev = len(filtered)
    block = 512

    while pos < total_frames:
        next_pos = min(total_frames, pos + block)
        t_end = next_pos / sr
        while idx < n_ev and filtered[idx][0] < t_end:
            ev_t, _, kind, ch, a, b = filtered[idx]
            ev_pos = min(next_pos, max(pos, int(round(ev_t * sr))))
            if ev_pos > pos:
                chunk = np.frombuffer(synth.generate(ev_pos - pos), dtype=np.float32).reshape(-1, 2)
                out[pos:ev_pos] = chunk
                pos = ev_pos
            if kind == "on":
                synth.noteon(ch, a, b)
            elif kind == "off":
                synth.noteoff(ch, a)
            elif kind == "cc":
                synth.control_change(ch, a, b)
            elif kind == "pb":
                synth.pitchbend(ch, a)
            idx += 1
        if next_pos > pos:
            chunk = np.frombuffer(synth.generate(next_pos - pos), dtype=np.float32).reshape(-1, 2)
            out[pos:next_pos] = chunk
            pos = next_pos

    return out


def master_and_encode(spec, ffmpeg_exe):
    sb = spec["builder"]
    total_sec = spec["total_sec"]
    print(f"[{spec['id']}] Rendering wet & dry buses ({total_sec:.1f}s @ {RATE}Hz)...", flush=True)
    wet_raw = render_bus(sb.events, total_sec, WET_CHANNELS, RATE)
    dry_raw = render_bus(sb.events, total_sec, DRY_CHANNELS, RATE)

    # Lush stereo concert-hall convolution reverb on wet bus (Erhu/Dizi/Guzheng/Yangqin/Pipa/Strings)
    ir = make_hall_ir(RATE, seconds=2.3)
    rev_l = fftconvolve(wet_raw[:, 0], ir[:, 0], mode="full")[:len(wet_raw)]
    rev_r = fftconvolve(wet_raw[:, 1], ir[:, 1], mode="full")[:len(wet_raw)]
    wet_mix = np.empty_like(wet_raw)
    wet_mix[:, 0] = wet_raw[:, 0] * 0.80 + rev_l * 0.42
    wet_mix[:, 1] = wet_raw[:, 1] * 0.80 + rev_r * 0.42

    # Subtle tight room on drums/bass so they sit inside the same world without losing punch
    short_ir = make_hall_ir(RATE, seconds=0.55)
    drev_l = fftconvolve(dry_raw[:, 0], short_ir[:, 0], mode="full")[:len(dry_raw)]
    drev_r = fftconvolve(dry_raw[:, 1], short_ir[:, 1], mode="full")[:len(dry_raw)]
    dry_mix = np.empty_like(dry_raw)
    dry_mix[:, 0] = dry_raw[:, 0] * 0.94 + drev_l * 0.12
    dry_mix[:, 1] = dry_raw[:, 1] * 0.94 + drev_r * 0.12

    mix = wet_mix * 1.15 + dry_mix * 0.92
    # Gentle fade in/out
    fi = int(0.15 * RATE)
    fo = int(2.2 * RATE)
    mix[:fi] *= np.linspace(0.0, 1.0, fi, dtype=np.float32)[:, None]
    mix[-fo:] *= np.linspace(1.0, 0.0, fo, dtype=np.float32)[:, None]

    # Write raw directly in media/ (NO tempfile.TemporaryDirectory!) so normal NTFS ACLs are inherited!
    raw_path = ROOT / "media" / f"{spec['id']}.part.raw"
    part_mp3 = ROOT / "media" / f"{spec['id']}-long.part.mp3"
    final_mp3 = ROOT / "media" / f"{spec['id']}-long.mp3"
    mix.astype(np.float32).tofile(raw_path)

    cmd_in = [ffmpeg_exe, "-hide_banner", "-nostats", "-y", "-f", "f32le", "-ar", str(RATE), "-ac", "2", "-i", str(raw_path)]
    # Warm studio C-Pop mastering EQ: clean sub, subtle Erhu emotional presence @ 2.1kHz, silky top end
    tone = "highpass=f=32,equalizer=f=2100:width_type=q:width=1.4:g=1.4,treble=g=-1.8:f=7500,extrastereo=m=1.08"
    ana = subprocess.run(cmd_in + ["-af", tone + ",ebur128=framelog=verbose", "-f", "null", "-"],
                         stderr=subprocess.PIPE, check=True).stderr.decode(errors="replace")
    lufs = float(re.findall(r"I:\s+(-?[\d.]+) LUFS", ana)[-1])
    target_lufs = -15.2
    gain_db = target_lufs - lufs
    master = (
        f"{tone},volume={gain_db:.2f}dB,"
        "acompressor=threshold=0.22:ratio=2.0:attack=18:release=220,"
        "alimiter=limit=0.84:attack=4:release=120:level=false"
    )
    subprocess.run(
        cmd_in + ["-loglevel", "error", "-af", master, "-c:a", "libmp3lame", "-b:a", "192k",
                  "-metadata", "title=" + spec["title"], str(part_mp3)],
        check=True,
    )
    raw_path.unlink(missing_ok=True)
    if final_mp3.exists():
        final_mp3.unlink()
    part_mp3.replace(final_mp3)

    # Verify final LUFS & true peak
    ver = subprocess.run(
        [ffmpeg_exe, "-hide_banner", "-nostats", "-i", str(final_mp3), "-af", "ebur128=peak=true", "-f", "null", "-"],
        stderr=subprocess.PIPE, check=True,
    ).stderr.decode(errors="replace")
    final_i = re.findall(r"I:\s+(-?[\d.]+) LUFS", ver)[-1]
    final_tp = re.findall(r"Peak:\s+(-?[\d.]+) dBFS", ver)[-1]
    print(f"[{spec['id']}] DONE -> {final_mp3.name} ({final_mp3.stat().st_size/1024/1024:.2f} MB), I={final_i} LUFS, TP={final_tp} dBFS", flush=True)

    return dict(
        id=spec["id"],
        title=spec["title"],
        tag=spec["tag"],
        desc=spec["desc"],
        color=spec["color"],
        chapters=spec["chapters"],
        seconds=round(total_sec),
    )


if __name__ == "__main__":
    ffmpeg_exe = sys.argv[1] if len(sys.argv) > 1 else "ffmpeg"
    specs = [compose_qingyi(), compose_bishang()]
    tracks = [master_and_encode(s, ffmpeg_exe) for s in specs]
    out_js = ROOT / "guofeng-tracks.js"
    out_js.write_text(
        "globalThis.studyGuofengTracks = " + json.dumps(tracks, ensure_ascii=False, indent=2) + ";\n",
        encoding="utf-8",
    )
    print("Wrote", out_js)
