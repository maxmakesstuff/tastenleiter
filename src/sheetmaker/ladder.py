"""The difficulty ladder: each level changes exactly one dimension versus the one below."""
from __future__ import annotations

from dataclasses import dataclass, replace

RHYTHM = [
    "quarter notes and longer only",
    "eighth notes in pairs on the beat",
    "dotted quarter + eighth",
    "syncopation and ties across beats (eighth-note level)",
    "sixteenth notes, straight",
    "original melody rhythm",
]
KEY = [
    "no key signature (C major / A minor)",
    "up to 1 sharp or flat",
    "up to 2 sharps or flats",
    "up to 3 sharps or flats",
    "original key, modulations kept",
]
LH = [
    "one held bass note per bar",
    "held bass notes, up to two per bar",
    "bass note on every chord change",
    "open fifths (two notes) on every chord change",
    "root and fifth alternating",
    "broken chords in quarter notes",
    "broken chords in eighth notes (1-5-8-5)",
    "flowing eighth-note arpeggios up to the tenth",
]
RH = [
    "single-line melody",
    "one harmony note under the melody on chord changes",
    "two harmony notes on chord changes and downbeats",
]
DIMS = {"rhythm": RHYTHM, "key": KEY, "lh": LH, "rh": RH}

# the arranged ladder climbs the same steps, but takes both hands from the original (`reduce.py`)
LH_ARRANGED = LH[:3] + [
    "the original's bass with one more of its notes, held",
    "the original's bass, then its chord",
    "the original left hand, only what falls on the beats",
    "the original left hand on beats and half beats",
    "the original left hand, every note",
]
RH_ARRANGED = [
    "single-line melody",
    "one of the original's notes under the melody on main beats",
    "the original's notes under the melody",
]
ARRANGED = {"rhythm": RHYTHM, "key": KEY, "lh": LH_ARRANGED, "rh": RH_ARRANGED}


def labels(version: str = "simple", lang: str = "en") -> dict:
    tables = ARRANGED if version == "arranged" else DIMS
    if lang == "en":
        return tables
    from . import words
    return {name: [words.tr(text, lang) for text in table] for name, table in tables.items()}


@dataclass(frozen=True)
class Dims:
    rhythm: int
    key: int
    lh: int
    rh: int

    def describe(self, version: str = "simple", lang: str = "en") -> list[str]:
        from . import words
        return [f"{words.tr(name, lang)}: {table[getattr(self, name)]}" for name, table in labels(version, lang).items()]

    def with_pins(self, pins: dict) -> "Dims":
        clean = {}
        for name, value in (pins or {}).items():
            if name not in DIMS:
                raise ValueError(f"unknown dimension {name!r} (have: {', '.join(DIMS)})")
            clean[name] = max(0, min(int(value), len(DIMS[name]) - 1))
        return replace(self, **clean)


#        rhythm key lh rh
LADDER = [
    Dims(0, 0, 0, 0),  # 1
    Dims(1, 0, 0, 0),  # 2
    Dims(1, 0, 1, 0),  # 3  <- roughly the CurrentSkill book
    Dims(2, 0, 1, 0),  # 4
    Dims(2, 0, 2, 0),  # 5
    Dims(2, 1, 2, 0),  # 6
    Dims(2, 1, 3, 0),  # 7
    Dims(3, 1, 3, 0),  # 8
    Dims(3, 1, 4, 0),  # 9
    Dims(3, 2, 4, 0),  # 10
    Dims(3, 2, 5, 0),  # 11
    Dims(3, 2, 5, 1),  # 12
    Dims(4, 2, 5, 1),  # 13
    Dims(4, 3, 5, 1),  # 14
    Dims(4, 3, 6, 1),  # 15
    Dims(4, 4, 6, 1),  # 16
    Dims(5, 4, 6, 1),  # 17
    Dims(5, 4, 6, 2),  # 18
    Dims(5, 4, 7, 2),  # 19
]
MAX_LEVEL = len(LADDER)


def dims_for(level: int) -> Dims:
    return LADDER[max(1, min(level, MAX_LEVEL)) - 1]


def staff_size(level: int) -> int:
    return 26 if level <= 5 else 24 if level <= 9 else 22 if level <= 13 else 20


def bars_per_line(level: int) -> int | None:
    return 4 if level <= 9 else None
