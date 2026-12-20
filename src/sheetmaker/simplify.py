"""Right-hand side of the arranger: key choice, rhythm simplification, harmony notes."""
from __future__ import annotations

from dataclasses import replace
from fractions import Fraction as F

from .model import LOF, SEMI as SEMI_OF, ChordEvent, Key, Note, Pitch, Song

RH_LOW, RH_HIGH = 59, 81  # comfortable melody range B3..A5 for transposed levels
MAX_ACCIDENTALS = [0, 1, 2, 3]
STRAY = 2  # a single note this many semitones below the range stays put: a leap would read worse


# ---------------------------------------------------------------- key

def _regions(song: Song) -> list[tuple[Key, F, F]]:
    out: list[tuple[Key, F, F]] = []
    for bar in song.bars:
        if out and out[-1][0] == bar.key:
            out[-1] = (bar.key, out[-1][1], bar.end)
        else:
            out.append((bar.key, bar.start, bar.end))
    return out


def _range_cost(notes: list[Note], semis: int) -> int:
    cost = 0
    for n in notes:
        m = n.pitch.midi + semis
        cost += max(0, RH_LOW - m, m - RH_HIGH)
    return cost


def choose_key(song: Song, level: int) -> Song:
    """Transpose so the key signature stays within the level's limit.

    Below 'original key' every key region is moved to the same key signature,
    which also removes modulations.
    """
    if level >= len(MAX_ACCIDENTALS):
        return song
    limit = MAX_ACCIDENTALS[level]
    regions = _regions(song)
    if all(abs(k.fifths) <= limit for k, _, _ in regions) and len({k.fifths for k, _, _ in regions}) == 1:
        return song

    best = None
    for fifths in range(-limit, limit + 1):
        plan, total = [], 0
        for key, start, end in regions:
            target = Key.from_fifths(fifths, key.minor)
            notes = [n for n in song.notes if start <= n.onset < end]
            dsteps = (target.tonic.step - key.tonic.step) % 7
            # semitones that belong to this step distance: F sharp to F is a unison down a
            # semitone, not a unison up eleven (which would spell every note with ten sharps)
            dsemis = (SEMI_OF[target.tonic.step] + target.tonic.alter
                      - SEMI_OF[key.tonic.step] - key.tonic.alter
                      + (12 if target.tonic.step < key.tonic.step else 0))
            options = [(dsteps + 7 * o, dsemis + 12 * o) for o in (-2, -1, 0, 1)]
            shift = min(options, key=lambda s: (_range_cost(notes, s[1]), abs(s[1])))
            total += _range_cost(notes, shift[1]) * 10
            plan.append((start, end, target, shift))
        score = total + abs(fifths) + abs(plan[0][3][1]) * F(1, 5)
        if best is None or score < best[0]:
            best = (score, plan)

    out = Song(song.slug, song.meta, [], [], [])
    for start, end, target, (dsteps, dsemis) in best[1]:
        out.bars += [replace(b, key=target) for b in song.bars if start <= b.start < end]
        out.notes += [replace(n, pitch=n.pitch.transpose(dsteps, dsemis)) for n in song.notes if start <= n.onset < end]
        out.chords += [
            ChordEvent(c.onset, c.chord.transpose(dsteps, dsemis) if c.chord else None)
            for c in song.chords if start <= c.onset < end
        ]
        # the original's left hand goes along, by the same interval but staying in its own octave
        low = min(((dsteps + 7 * o, dsemis + 12 * o) for o in range(-3, 4)), key=lambda s: abs(s[1]))
        for hand, notes in song.hands.items():
            out.hands.setdefault(hand, []).extend(
                replace(n, pitch=n.pitch.transpose(*low)) for n in notes if start <= n.onset < end)
    return out


def fold_range(song: Song, level: int) -> Song:
    """Below 'original key', move stray melody notes by octaves into the comfortable range.

    A bar that is mostly out of range moves as a whole, so a high or low phrase keeps its
    shape; single stray notes, and whatever still sticks out afterwards, move on their own.
    """
    if level >= len(MAX_ACCIDENTALS):
        return song
    notes = []
    for bar in song.bars:
        group = [n for n in song.notes if bar.start <= n.onset < bar.end]
        if not group:
            continue
        # judged on everything sounding in the bar, including a note tied in from the bar before
        sounding = [(min(n.end, bar.end) - max(n.onset, bar.start), n) for n in song.notes
                    if n.onset < bar.end and n.end > bar.start]
        outside = sum(d for d, n in sounding if not RH_LOW <= n.pitch.midi <= RH_HIGH)
        octaves = 0
        if 2 * outside > sum(d for d, _ in sounding):  # most of the bar is out of range
            octaves = min((-2, -1, 0, 1, 2), key=lambda o: (_range_cost(group, 12 * o), abs(o)))
        for n in group:
            pitch = n.pitch.transpose(7 * octaves, 12 * octaves)
            while pitch.midi < RH_LOW - STRAY:
                pitch = pitch.transpose(7, 12)
            while pitch.midi > RH_HIGH:
                pitch = pitch.transpose(-7, -12)
            notes.append(replace(n, pitch=pitch))
    return replace(song, notes=notes)


def respell(song: Song, hand: list, level: int) -> list:
    """After transposing, rename notes that landed on awkward spellings (F flat, B double flat).

    Chromatic neighbours keep their name (D sharp to E in C major); only double accidentals
    and names more than a few fifths outside the key are swapped for the same key on the piano.
    """
    if level >= len(MAX_ACCIDENTALS):
        return hand

    def plain(pitch: Pitch, key: Key) -> Pitch:
        fifths = LOF[pitch.step] + 7 * pitch.alter
        shift = 1 if fifths < key.fifths - 6 or pitch.alter < -1 else -1 if fifths > key.fifths + 10 or pitch.alter > 1 else 0
        if not shift:
            return pitch
        return min((Pitch(step, pitch.midi - 12 * (octave + 1) - SEMI_OF[step], octave)
                    for step in range(7) for octave in (pitch.octave - 1, pitch.octave, pitch.octave + 1)
                    if LOF[step] + 7 * (pitch.midi - 12 * (octave + 1) - SEMI_OF[step])
                    == LOF[pitch.step] + 7 * pitch.alter + 12 * shift), key=lambda q: abs(q.alter))

    return [(onset, dur, tuple(plain(q, song.bar_at(onset).key) for q in pitches)) for onset, dur, pitches in hand]


# ---------------------------------------------------------------- rhythm

def simplify_rhythm(song: Song, level: int) -> list[Note]:
    notes = sorted(song.notes, key=lambda n: n.onset)
    if level >= 5 or not notes:
        return notes

    def grid_for(bar) -> F:
        if level == 0:
            return bar.beat
        return F(1, 4) if level == 4 else min(F(1, 2), bar.beat)

    # 1. snap onsets to the grid; when two notes want one slot the stronger survives
    slots: dict[F, tuple[tuple, Note]] = {}

    def claim(t: F, note: Note, on_grid: bool) -> None:
        prio = (on_grid, note.dur)
        if t not in slots or prio > slots[t][0]:
            slots[t] = (prio, note)

    for n in notes:
        bar = song.bar_at(n.onset)
        grid = grid_for(bar)
        pos = n.onset - bar.start
        if pos % grid == 0:
            claim(n.onset, n, True)
        else:
            lo = bar.start + (pos // grid) * grid
            hi = lo + grid
            # a note that sounds through the next grid point is an anticipation: push it there
            claim(hi if n.end > hi else lo, n, False)

    # 2. remove syncopation / dotted figures the level does not allow
    def straighten(unit_of, pairs_only: bool) -> None:
        for t in sorted(slots):
            if t not in slots:
                continue
            bar = song.bar_at(t)
            unit = unit_of(bar)
            pos = t - bar.start
            if pos % unit == 0:
                continue
            prio, note = slots[t]
            prev_beat = bar.start + (pos // unit) * unit
            next_beat = prev_beat + unit
            following = min((s for s in slots if s > t), default=song.end)
            if note.end > next_beat and following > next_beat:  # held over the beat
                del slots[t]
                slots[next_beat] = (prio, note)
            elif pairs_only and prev_beat not in slots:  # eighth after a dotted quarter
                del slots[t]
                slots[prev_beat] = (prio, note)

    simple = not any(b.compound for b in song.bars)
    if level in (1, 2) and simple:
        straighten(lambda bar: bar.beat, pairs_only=(level == 1))
    if level == 4:
        straighten(lambda bar: F(1, 2), pairs_only=False)

    # 3. durations: sustain to the next note unless the original has a real rest
    onsets = sorted(slots)
    out = []
    for i, t in enumerate(onsets):
        note = slots[t][1]
        bar = song.bar_at(t)
        grid = grid_for(bar)
        nxt = onsets[i + 1] if i + 1 < len(onsets) else song.end
        orig_end = max(t + grid, bar.start + round((note.end - bar.start) / grid) * grid)
        end = nxt if nxt - orig_end < bar.beat else orig_end
        out.append(Note(t, min(end, nxt) - t, note.pitch, note.under))
    return out


# ---------------------------------------------------------------- harmony notes

Event = tuple[F, F, tuple]  # onset, duration, pitches (low to high)


def add_harmony(song: Song, melody: list[Note], level: int) -> list[Event]:
    events: list[Event] = []
    chords = sorted((c for c in song.chords), key=lambda c: c.onset)
    change_times = {c.onset for c in chords}
    downbeats = {b.start for b in song.bars}
    for n in melody:
        pitches = [n.pitch]
        chord = next((c.chord for c in reversed(chords) if c.onset <= n.onset), None)
        beat = song.bar_at(n.onset).beat
        wanted = 0
        if chord and n.dur >= beat:
            if level >= 1 and n.onset in change_times:
                wanted = 1 if level == 1 else 2
            elif level >= 2 and n.onset in downbeats:
                wanted = 1
        if wanted:
            below = []
            for tone in chord.tones:
                gap = (n.pitch.pc - tone.pc) % 12
                if 3 <= gap <= 9:
                    octave_fix = n.pitch.transpose(-7, -12)
                    below.append((gap, tone.above(octave_fix) if tone.above(octave_fix).midi < n.pitch.midi
                                  else tone.above(octave_fix).transpose(-7, -12)))
            below = [p for _, p in sorted(below, key=lambda x: x[0]) if p.midi >= 57]
            pitches = sorted(below[:wanted] + [n.pitch], key=lambda p: p.midi)
        events.append((n.onset, n.dur, tuple(pitches)))
    return events
