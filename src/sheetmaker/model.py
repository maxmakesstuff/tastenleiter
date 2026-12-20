"""Core music data model: pitches, keys, chords, bars, songs.

All times and durations are Fractions measured in quarter notes.
"""
from __future__ import annotations

import re
from dataclasses import dataclass, field
from fractions import Fraction as F

STEPS = "CDEFGAB"
SEMI = [0, 2, 4, 5, 7, 9, 11]
LOF = [0, 2, 4, -1, 1, 3, 5]  # line-of-fifths position of each natural step


def _alter(text: str) -> int:
    return text.count("#") - text.count("b")


@dataclass(frozen=True)
class Pitch:
    step: int  # 0..6 = C..B
    alter: int
    octave: int  # scientific: C4 = middle C

    @property
    def midi(self) -> int:
        return 12 * (self.octave + 1) + SEMI[self.step] + self.alter

    @property
    def pc(self) -> int:
        return self.midi % 12

    def transpose(self, dsteps: int, dsemis: int) -> "Pitch":
        octave, step = divmod(self.octave * 7 + self.step + dsteps, 7)
        natural = 12 * (octave + 1) + SEMI[step]
        return Pitch(step, self.midi + dsemis - natural, octave)

    @staticmethod
    def parse(text: str) -> "Pitch":
        m = re.fullmatch(r"([A-G])([#b]*)(-?\d)", text)
        if not m:
            raise ValueError(f"bad pitch {text!r} (expected e.g. F#4)")
        return Pitch(STEPS.index(m[1]), _alter(m[2]), int(m[3]))

    @property
    def name(self) -> str:
        acc = "#" * self.alter if self.alter > 0 else "b" * -self.alter
        return f"{STEPS[self.step]}{acc}{self.octave}"

    def ly(self) -> str:
        acc = "s" * self.alter if self.alter > 0 else "f" * -self.alter
        marks = "'" * (self.octave - 3) if self.octave >= 3 else "," * (3 - self.octave)
        return STEPS[self.step].lower() + acc + marks


@dataclass(frozen=True)
class Tone:
    """A pitch name without octave (used for key tonics and chord tones)."""

    step: int
    alter: int

    @property
    def pc(self) -> int:
        return (SEMI[self.step] + self.alter) % 12

    def transpose(self, dsteps: int, dsemis: int) -> "Tone":
        p = Pitch(self.step, self.alter, 4).transpose(dsteps, dsemis)
        return Tone(p.step, p.alter)

    def above(self, floor: Pitch) -> Pitch:
        """Lowest pitch with this name strictly above `floor`."""
        for octave in range(floor.octave - 1, floor.octave + 3):
            p = Pitch(self.step, self.alter, octave)
            if p.midi > floor.midi:
                return p
        raise AssertionError

    @property
    def name(self) -> str:
        return STEPS[self.step] + ("#" * self.alter if self.alter > 0 else "b" * -self.alter)


@dataclass(frozen=True)
class Key:
    tonic: Tone
    minor: bool = False

    @property
    def fifths(self) -> int:
        """Key-signature accidentals: +sharps / -flats."""
        return LOF[self.tonic.step] + 7 * self.tonic.alter - (3 if self.minor else 0)

    @staticmethod
    def parse(text: str) -> "Key":
        m = re.fullmatch(r"([A-G])([#b]?)(m?)", text.strip())
        if not m:
            raise ValueError(f"bad key {text!r} (expected e.g. G, Bb, F#m)")
        return Key(Tone(STEPS.index(m[1]), _alter(m[2])), bool(m[3]))

    @staticmethod
    def from_fifths(fifths: int, minor: bool) -> "Key":
        i = fifths + (3 if minor else 0)
        return Key(Tone((i * 4) % 7, (i + 1) // 7), minor)

    def ly(self) -> str:
        acc = "s" * self.tonic.alter if self.tonic.alter > 0 else "f" * -self.tonic.alter
        return f"\\key {STEPS[self.tonic.step].lower()}{acc} \\{'minor' if self.minor else 'major'}"

    @property
    def name(self) -> str:
        return self.tonic.name + ("m" if self.minor else "")


@dataclass(frozen=True)
class Chord:
    root: Tone
    quality: str = ""  # raw suffix, e.g. "m7", "6/9", "7sus"
    bass: Tone | None = None

    @staticmethod
    def parse(text: str) -> "Chord":
        m = re.fullmatch(r"([A-G])([#b]?)(.*?)(?:/([A-G])([#b]?))?", text)
        if not m:
            raise ValueError(f"bad chord {text!r}")
        bass = Tone(STEPS.index(m[4]), _alter(m[5])) if m[4] else None
        return Chord(Tone(STEPS.index(m[1]), _alter(m[2])), m[3], bass)

    @property
    def tones(self) -> list[Tone]:
        """Root, third (or sus4), fifth - correctly spelled."""
        q = self.quality
        minor = q.startswith("m") and not q.startswith("maj")
        dim = "dim" in q or q.startswith("o")
        aug = "aug" in q or q.startswith("+")
        third = (3, 5) if "sus" in q else (2, 3) if (minor or dim) else (2, 4)
        fifth = (4, 6) if dim else (4, 8) if aug else (4, 7)
        return [self.root, self.root.transpose(*third), self.root.transpose(*fifth)]

    @property
    def bass_tone(self) -> Tone:
        return self.bass or self.root

    def transpose(self, dsteps: int, dsemis: int) -> "Chord":
        bass = self.bass.transpose(dsteps, dsemis) if self.bass else None
        return Chord(self.root.transpose(dsteps, dsemis), self.quality, bass)

    @property
    def name(self) -> str:
        return self.root.name + self.quality + (f"/{self.bass.name}" if self.bass else "")


@dataclass
class Bar:
    start: F  # start of the (full) bar on the timeline
    num: int
    den: int
    key: Key
    lead: F = F(0)  # skipped time at the start (pickup bars)
    number: int = 1

    @property
    def length(self) -> F:
        return F(4 * self.num, self.den)

    @property
    def end(self) -> F:
        return self.start + self.length

    @property
    def compound(self) -> bool:
        return self.den == 8 and self.num % 3 == 0 and self.num > 3

    @property
    def beat(self) -> F:
        if self.compound:
            return F(3, 2)
        return F(4, self.den)


@dataclass(frozen=True)
class Note:
    onset: F
    dur: F
    pitch: Pitch
    under: tuple = ()  # what the original puts below this melody note: (steps, semitones) down from it

    @property
    def end(self) -> F:
        return self.onset + self.dur


@dataclass(frozen=True)
class Item:
    """One written symbol of a complete transcription (`songs/*.score`): a note, a chord or a rest."""

    onset: F
    dur: F  # how long it sounds, tuplets counted in
    pitches: tuple = ()  # low to high; empty = rest
    value: str = "4"  # the written value in LilyPond terms: "8", "4.", ...
    ties: tuple = ()  # per pitch: tied to the same pitch in the next symbol
    tuplet: tuple | None = None  # (3, 2) on the first symbol of a triplet group
    closes: int = 0  # tuplet groups that end after this symbol
    grace: tuple = ()  # small notes before it: ((pitches, value), ...)
    marks: tuple = ()  # "(", ")", "p", "mf", "stacc", "fermata" ...
    hidden: bool = False  # a rest that takes time but is not printed
    clef: str = ""  # clef change in front of it

    @property
    def end(self) -> F:
        return self.onset + self.dur


@dataclass(frozen=True)
class ChordEvent:
    onset: F
    chord: Chord | None  # None = no chord (left hand rests)


@dataclass
class Song:
    slug: str
    meta: dict
    bars: list[Bar] = field(default_factory=list)
    notes: list[Note] = field(default_factory=list)
    chords: list[ChordEvent] = field(default_factory=list)
    full: dict | None = None  # complete transcription: hand ("r", "l") -> voices -> Items
    hands: dict = field(default_factory=dict)  # the same as sounding notes per hand, ties joined

    def bar_at(self, t: F) -> Bar:
        for bar in self.bars:
            if t < bar.end:
                return bar
        return self.bars[-1]

    @property
    def end(self) -> F:
        return self.bars[-1].end
