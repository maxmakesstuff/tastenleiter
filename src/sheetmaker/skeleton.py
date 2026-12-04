"""Parser for .song skeleton files (melody + chord symbols). Format: see CLAUDE.md."""
from __future__ import annotations

import re
from fractions import Fraction as F
from pathlib import Path

from .model import Bar, Chord, ChordEvent, Key, Note, Pitch, Song

DUR = {"w": F(4), "h": F(2), "q": F(1), "e": F(1, 2), "s": F(1, 4), "t": F(1, 8)}


class SongError(ValueError):
    pass


def parse_duration(text: str) -> F:
    m = re.fullmatch(r"([whqest])(\.{0,2})", text)
    if not m:
        raise ValueError(f"bad duration {text!r} (use w h q e s t, optional dots)")
    base = DUR[m[1]]
    return base * {0: F(1), 1: F(3, 2), 2: F(7, 4)}[len(m[2])]


def load(path: Path) -> Song:
    meta: dict = {}
    lines = path.read_text(encoding="utf-8").splitlines()
    body_at = next((i for i, line in enumerate(lines) if line.strip() == "---"), None)
    if body_at is None:
        raise SongError(f"{path.name}: missing '---' between header and measures")
    for line in lines[:body_at]:
        if line.strip() and not line.startswith("#"):
            k, _, v = line.partition(":")
            meta[k.strip()] = v.strip()
    for required in ("title", "key", "time"):
        if required not in meta:
            raise SongError(f"{path.name}: header needs '{required}:'")

    song = Song(path.stem, meta)
    key = Key.parse(meta["key"])
    num, den = map(int, meta["time"].split("/"))
    t = F(0)
    open_tie: tuple[int, Pitch] | None = None  # (index in song.notes, pitch)
    measures = [(i + 1, re.split(r"\s+#", l)[0].strip()) for i, l in enumerate(lines) if i > body_at]  # "  # ..." ends a line
    measures = [(n, l) for n, l in measures if l and not l.startswith("#")]
    n_measures = sum(1 for _, l in measures if not l.startswith("@"))
    seen = 0

    for lineno, line in measures:
        where = f"{path.name}:{lineno}"
        try:
            if line.startswith("@"):
                cmd, _, arg = line[1:].partition(" ")
                if cmd == "key":
                    key = Key.parse(arg)
                elif cmd == "time":
                    num, den = map(int, arg.split("/"))
                else:
                    raise ValueError(f"unknown directive @{cmd}")
                continue
            if "|" not in line:
                raise ValueError("measure line needs 'chords | melody'")
            chord_text, melody_text = (s.strip() for s in line.split("|", 1))
            seen += 1
            bar = Bar(t, num, den, key, number=seen)

            tokens = []
            for tok in melody_text.split():
                tie = tok.endswith("~")
                name, _, dur = tok.rstrip("~").partition(":")
                tokens.append((name, parse_duration(dur), tie))
            total = sum((d for _, d, _ in tokens), F(0))
            if total > bar.length:
                raise ValueError(f"measure holds {total} quarters, bar is {bar.length}")
            if total < bar.length:
                if seen == 1 and n_measures > 1:
                    bar.lead = bar.length - total  # pickup
                elif seen != n_measures:
                    raise ValueError(f"measure holds {total} quarters, bar is {bar.length}")
            song.bars.append(bar)

            pos = bar.start + bar.lead
            for name, dur, tie in tokens:
                if name != "R":
                    pitch = Pitch.parse(name)
                    if open_tie and open_tie[1] == pitch:
                        prev = song.notes[open_tie[0]]
                        song.notes[open_tie[0]] = Note(prev.onset, prev.dur + dur, pitch)
                    else:
                        song.notes.append(Note(pos, dur, pitch))
                    open_tie = (len(song.notes) - 1, pitch) if tie else None
                else:
                    open_tie = None
                pos += dur

            chord_tokens = chord_text.split()
            for i, tok in enumerate(chord_tokens):
                if tok in (".", "%"):
                    continue
                name, _, at = tok.partition("@")
                offset = (F(at) - 1) * bar.beat if at else bar.length * i / len(chord_tokens)
                chord = None if name in ("-", "NC") else Chord.parse(name)
                song.chords.append(ChordEvent(bar.start + offset, chord))
            t = bar.end
        except ValueError as e:
            raise SongError(f"{where}: {e}") from None

    if not song.bars:
        raise SongError(f"{path.name}: no measures")
    first = 0 if song.bars[0].lead else 1
    for i, b in enumerate(song.bars):
        b.number = i + first
    return song
