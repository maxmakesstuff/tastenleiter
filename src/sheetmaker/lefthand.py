"""Left-hand generator: turns chord symbols into an accompaniment pattern per level."""
from __future__ import annotations

from fractions import Fraction as F

from .model import Chord, Pitch, Song
from .simplify import Event

# pattern tables: beats in the segment -> [(tone, beats)], tone in R 3 5 8 10
ALTERNATE = {4: [("R", 2), ("5", 2)], 3: [("R", 1), ("5", 1), ("5", 1)], 2: [("R", 1), ("5", 1)], 1: [("R", 1)]}
BROKEN = {4: [("R", 1), ("3", 1), ("5", 1), ("3", 1)], 3: [("R", 1), ("3", 1), ("5", 1)],
          2: [("R", 1), ("5", 1)], 1: [("R", 1)]}
H = F(1, 2)
EIGHTHS = {4: [(t, H) for t in "R585R585"], 3: [(t, H) for t in "R58585"],
           2: [(t, H) for t in "R585"], 1: [("R", H), ("5", H)]}
FLOWING = {4: [(t, H) for t in ("R", "5", "8", "10", "8", "10", "8", "5")],
           3: [(t, H) for t in ("R", "5", "8", "10", "8", "5")],
           2: [(t, H) for t in ("R", "5", "8", "10")], 1: [("R", H), ("5", H)]}
PATTERNS = {4: ALTERNATE, 5: BROKEN, 6: EIGHTHS, 7: FLOWING}
SPAN = {0: 0, 1: 0, 2: 0, 3: 7, 4: 7, 5: 7, 6: 12, 7: 16}
CENTER = {0: 54, 1: 54, 2: 54, 3: 50, 4: 50, 5: 50, 6: 45, 7: 43}


def _tone(chord: Chord, bass: Pitch, which: str) -> Pitch:
    if which == "R":
        return bass
    if which == "8":
        return bass.transpose(7, 12)
    target = F(7) if which == "5" else F(7, 2)
    others = [t for t in chord.tones if t.pc != bass.pc] or chord.tones
    tone = min(others, key=lambda t: abs((t.pc - bass.pc) % 12 - target))
    pitch = tone.above(bass)
    return pitch.transpose(7, 12) if which == "10" else pitch


def _place_bass(chord: Chord, level: int, ceiling: int, prev: int | None) -> Pitch:
    tone = chord.bass_tone
    best = None
    for octave in range(1, 5):
        p = Pitch(tone.step, tone.alter, octave)
        if p.midi < 36:
            continue
        cost = abs(p.midi - CENTER[level]) + (abs(p.midi - prev) * F(1, 2) if prev else 0)
        if p.midi + SPAN[level] >= ceiling:
            cost += 100
        if best is None or cost < best[0]:
            best = (cost, p)
    return best[1]


def _bass(chord: Chord | None):
    return chord.bass_tone if chord else None


def _segments(song: Song, level: int) -> list[tuple[F, F, Chord | None]]:
    """Chord spans cut at bar lines, thinned to what the level allows."""
    chords = sorted(song.chords, key=lambda c: c.onset)

    def active(t: F):
        return next((c.chord for c in reversed(chords) if c.onset <= t), None)

    out = []
    for bar in song.bars:
        first = bar.start + bar.lead
        if level == 0:
            cuts = [first]
        elif level == 1:
            half = bar.start + bar.length / 2
            two = bar.num % 2 == 0 and bar.num >= 4 and not bar.lead
            cuts = [first, half] if two and _bass(active(half)) != _bass(active(first)) else [first]
        else:
            cuts = {first}
            for c in chords:
                if first < c.onset < bar.end:
                    cuts.add(bar.start + ((c.onset - bar.start) // bar.beat) * bar.beat)
            cuts = sorted(cuts)
        for i, start in enumerate(cuts):
            end = cuts[i + 1] if i + 1 < len(cuts) else bar.end
            chord = active(start) if level <= 1 else active(max(
                [c.onset for c in chords if start <= c.onset < end], default=start))
            same = _bass(out[-1][2]) == _bass(chord) if out and level == 2 else out and out[-1][2] == chord
            if out and level in (2, 3) and same and out[-1][1] == start and start != bar.start:
                out[-1] = (out[-1][0], end, chord)
            else:
                out.append((start, end, chord))
    return out


def build(song: Song, rh: list[Event], level: int) -> list[Event]:
    events: list[Event] = []
    prev = None
    for start, end, chord in _segments(song, level):
        if chord is None:
            continue
        bar = song.bar_at(start)
        sounding = [p.midi for o, d, ps in rh for p in ps if o < bar.end and o + d > bar.start]
        bass = _place_bass(chord, level, min(sounding, default=127), prev)
        prev = bass.midi
        if level <= 2:
            events.append((start, end - start, (bass,)))
        elif level == 3:
            events.append((start, end - start, (bass, _tone(chord, bass, "5"))))
        elif bar.compound:
            t, which = start, "R"
            while t < end:
                events.append((t, min(bar.beat, end - t), (_tone(chord, bass, which),)))
                t, which = t + bar.beat, "5"
        else:
            table = PATTERNS[level]
            t = start
            while t < end:
                beats = min(int((end - t) / bar.beat), 4) or 1
                for which, length in table[beats]:
                    dur = min(length * bar.beat, end - t)
                    if dur > 0:
                        events.append((t, dur, (_tone(chord, bass, which),)))
                        t += dur
    return events
