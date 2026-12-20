"""The arranged ladder: levels made by thinning out the original instead of inventing a pattern.

The simple ladder (`lefthand.py`) builds its left hand from chord symbols alone. Here the left
hand comes from what the composer wrote (`songs/*.score`): first only its bass notes, then the
bass with one more of its notes, then bass and chord, then the original figure on the beats, on
the half beats, and finally all of it. The right hand gets the composer's own notes under the
tune. So every level shows a larger part of the same accompaniment.
"""
from __future__ import annotations

from dataclasses import replace
from fractions import Fraction as F

from . import lefthand
from .model import Note, Song
from .simplify import Event

FINE = F(1, 8)  # a thirty-second: the shortest value the arranged levels print
COARSE = F(1, 4)  # tuplets are snapped to sixteenths below the original


def _snap(t: F) -> F:
    return t if t % FINE == 0 else round(t / COARSE) * COARSE


def plain(notes: list[Note]) -> list[Note]:
    """Notes moved onto values the levels below the original can print (no tuplets)."""
    out = {}
    for n in sorted(notes, key=lambda n: (n.onset, -n.dur)):
        onset, end = _snap(n.onset), _snap(n.end)
        if end <= onset:
            end = onset + COARSE
        out.setdefault((onset, n.pitch.midi), replace(n, onset=onset, dur=end - onset))
    return sorted(out.values(), key=lambda n: (n.onset, n.pitch.midi))


def prepare(song: Song) -> Song:
    """The original ready for arranging: one printable tune line, a printable left hand."""
    tune = plain(song.notes)
    line = []
    for i, n in enumerate(tune):  # one line: a note ends where the next begins
        if line and line[-1].onset == n.onset:
            continue
        nxt = next((m.onset for m in tune[i + 1:] if m.onset > n.onset), None)
        line.append(replace(n, dur=min(n.dur, nxt - n.onset)) if nxt is not None else n)
    return replace(song, notes=line, hands={**song.hands, "l": plain(song.hands.get("l", []))})


def right(song: Song, melody: list[Note], level: int) -> list[Event]:
    """The tune, from level 1 on with the notes the original right hand plays under it."""
    changes = {c.onset for c in song.chords}
    downbeats = {b.start for b in song.bars}
    events = []
    for n in melody:
        below = [n.pitch.transpose(-steps, -semis) for steps, semis in n.under]
        beat = song.bar_at(n.onset).beat
        if level == 0:
            below = []
        elif level == 1:
            below = below[:1] if n.dur >= beat and (n.onset in changes or n.onset in downbeats) else []
        else:
            below = below[:3]
        events.append((n.onset, n.dur, tuple(sorted([*below, n.pitch], key=lambda p: p.midi))))
    return events


def _grid(song: Song, notes: list[Note], grid_of) -> list[Event]:
    """The left hand as written, keeping only what starts on the grid; a kept note lasts until
    the next one unless the original really rests there."""
    kept: dict[F, list[Note]] = {}
    for n in notes:
        bar = song.bar_at(n.onset)
        grid = grid_of(bar)
        if grid is None or (n.onset - bar.start) % grid == 0:
            kept.setdefault(n.onset, []).append(n)
    onsets = sorted(kept)
    events = []
    for i, t in enumerate(onsets):
        bar = song.bar_at(t)
        grid = grid_of(bar) or FINE
        nxt = onsets[i + 1] if i + 1 < len(onsets) else song.end
        own = max(n.end for n in kept[t])
        own = max(t + grid, bar.start + -(-(own - bar.start) // grid) * grid)
        end = nxt if nxt - own < bar.beat else own
        pitches = sorted({n.pitch.midi: n.pitch for n in kept[t]}.values(), key=lambda p: p.midi)
        events.append((t, min(end, nxt) - t, tuple(pitches)))
    return events


def _shell(song: Song, notes: list[Note], level: int) -> list[Event]:
    """Levels 3 and 4: per harmony the bass of the original and the notes it puts on top,
    held together (3) or as bass then chord (4)."""
    events = []
    for start, end, _ in lefthand._segments(song, level):
        here = [n for n in notes if start <= n.onset < end] or [n for n in notes if n.onset < end and n.end > start]
        if not here:
            continue
        bass = min(here, key=lambda n: (n.pitch.midi, n.onset)).pitch
        weight: dict[int, F] = {}
        for n in here:
            if n.pitch.pc != bass.pc:
                weight[n.pitch.midi] = weight.get(n.pitch.midi, F(0)) + n.dur
        others = {}
        for n in here:  # the pitches above the bass, brought within reach of the hand
            if n.pitch.midi in weight:
                p = n.pitch
                while p.midi - bass.midi > 12:
                    p = p.transpose(-7, -12)
                others[p.midi] = (p, weight[n.pitch.midi] + others.get(p.midi, (p, F(0)))[1])
        bar = song.bar_at(start)
        beats = (end - start) / bar.beat
        if level == 3 or beats < 2 or not others:
            top = max(others.values(), key=lambda x: (x[1], -x[0].midi))[0] if others else None
            events.append((start, end - start, (bass, top) if top else (bass,)))
            continue
        block = sorted((p for p, _ in sorted(others.values(), key=lambda x: -x[1])[:3]), key=lambda p: p.midi)
        first = bar.beat * (2 if beats >= 4 and beats % 2 == 0 else 1)
        events.append((start, first, (bass,)))
        events.append((start + first, end - start - first, tuple(block)))
    return events


def left(song: Song, rh: list[Event], level: int) -> list[Event]:
    """The left hand at one of the eight steps, taken from the original's left hand."""
    notes = song.hands.get("l", [])
    if level <= 2 or not notes:
        return lefthand.build(song, rh, level)
    if level <= 4:
        events = _shell(song, notes, level)
    elif level == 5:
        events = _grid(song, notes, lambda bar: bar.beat)
    elif level == 6:
        events = _grid(song, notes, lambda bar: F(1, 2) if bar.compound else bar.beat / 2)
    else:
        events = _grid(song, notes, lambda bar: None)
    out = []
    for onset, dur, pitches in events:  # stay below the right hand (it may have been moved down)
        ceiling = min((p.midi for o, d, ps in rh if o < onset + dur and o + d > onset for p in ps), default=127)
        while max(p.midi for p in pitches) >= ceiling and min(p.midi for p in pitches) >= 40:
            pitches = tuple(p.transpose(-7, -12) for p in pitches)
        out.append((onset, dur, pitches))
    return out
