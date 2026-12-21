"""MusicXML -> .score: the complete piano part, both hands with their voices, as written.

The source is the scan reader's output (`sheet import ... --versions arranged`) or any MusicXML
file, for instance an export from a notation program. Nothing is simplified here; bars whose
voices do not add up are padded or cut so the file loads, and listed to be checked.
"""
from __future__ import annotations

import re

import xml.etree.ElementTree as ET
from dataclasses import dataclass, field
from fractions import Fraction as F
from pathlib import Path

from . import fullscore, importer
from .model import STEPS, Key, Pitch

TYPES = {"whole": ("w", F(4)), "half": ("h", F(2)), "quarter": ("q", F(1)), "eighth": ("e", F(1, 2)),
         "16th": ("s", F(1, 4)), "32nd": ("t", F(1, 8)), "64th": ("x", F(1, 16))}
GAPS = [(F(4), "w"), (F(3), "h."), (F(2), "h"), (F(3, 2), "q."), (F(1), "q"), (F(3, 4), "e."), (F(1, 2), "e"),
        (F(3, 8), "s."), (F(1, 4), "s"), (F(1, 8), "t"), (F(1, 16), "x")]


@dataclass
class Symbol:
    pos: F
    dur: F  # sounding
    code: str  # "q.", "e", or "bar"
    base: F  # the undotted written value
    pitches: list = field(default_factory=list)  # (Pitch, tied on)
    tuplet: tuple | None = None  # (actual, normal)
    grace: list = field(default_factory=list)  # (Pitch, code)


@dataclass
class FullMeasure:
    num: int
    den: int
    fifths: int
    voices: dict = field(default_factory=dict)  # (hand, voice id) -> [Symbol]
    implicit: bool = False

    @property
    def length(self) -> F:
        return F(4 * self.num, self.den)


def _piano(parts: list[ET.Element]) -> list[ET.Element]:
    """The parts that belong to the piano. A scan reader often splits one piano into a braced part
    for some systems and two single staves for others; a single staff with sung words is a voice
    line and stays out."""
    def sung(part):  # words under a good part of its notes; a stray word is a misread marking
        notes = [n for n in part.iter("note") if n.find("pitch") is not None]
        return bool(notes) and 3 * sum(1 for n in notes if n.find("lyric") is not None) > len(notes)

    def braced(part):
        return any(int(a.findtext("staves") or 1) >= 2 for a in part.iter("attributes"))

    return [p for p in parts if braced(p) or not sung(p)] or parts[-1:]


def read_file(path: Path, time: tuple[int, int] | None, fifths: int | None):
    """One MusicXML file. Returns (measures, last time signature, last key signature)."""
    root = importer._read_xml(path)
    piano = _piano(root.findall("part"))
    count = max(len(part.findall("measure")) for part in piano)
    measures = []
    divisions = [1] * len(piano)
    clefs: list[dict] = [{} for _ in piano]  # per part: staff number -> clef sign
    for index in range(count):
        collected: dict = {}
        implicit = False
        for pi, part in enumerate(piano):
            ms = part.findall("measure")
            if index >= len(ms):
                continue
            implicit = implicit or ms[index].get("implicit") == "yes"
            cursor = F(0)
            last: dict = {}  # voice -> its last symbol (chord notes attach to it)
            waiting: dict = {}  # voice -> grace notes for its next symbol
            for el in ms[index]:
                if el.tag == "attributes":
                    if el.findtext("divisions"):
                        divisions[pi] = int(el.findtext("divisions"))
                    if el.findtext("key/fifths") is not None and (pi == 0 or fifths is None):
                        fifths = int(el.findtext("key/fifths"))
                    if el.findtext("time/beats"):
                        time = (int(el.findtext("time/beats")), int(el.findtext("time/beat-type")))
                    for clef in el.findall("clef"):
                        clefs[pi][clef.get("number") or "1"] = clef.findtext("sign")
                elif el.tag == "backup":
                    cursor -= F(int(el.findtext("duration")), divisions[pi])
                elif el.tag == "forward":
                    cursor += F(int(el.findtext("duration")), divisions[pi])
                elif el.tag == "note":
                    staff = el.findtext("staff") or "1"
                    two = len(clefs[pi]) >= 2 or staff == "2"
                    hand = ("r" if staff == "1" else "l") if two else ("l" if clefs[pi].get("1") == "F" else "r")
                    voice = (hand, pi * 10 + int(el.findtext("voice") or 1))
                    pitch = None
                    if el.find("pitch") is not None:
                        pitch = Pitch(STEPS.index(el.findtext("pitch/step")), int(float(el.findtext("pitch/alter") or 0)),
                                      int(el.findtext("pitch/octave")))
                    kind = TYPES.get(el.findtext("type") or "")
                    dots = len(el.findall("dot"))
                    if el.find("grace") is not None:
                        if pitch and kind:
                            waiting.setdefault(voice, []).append((pitch, kind[0]))
                        continue
                    dur = F(int(el.findtext("duration") or 0), divisions[pi])
                    tied = any(t.get("type") == "start" for t in el.findall("tie"))
                    if el.find("chord") is not None and voice in last and pitch:
                        last[voice].pitches.append((pitch, tied))
                        continue
                    whole_bar = el.find("rest") is not None and (el.find("rest").get("measure") == "yes" or kind is None)
                    if kind is None and not whole_bar:
                        cursor += dur
                        continue
                    tm = el.find("time-modification")
                    step = dur
                    if not whole_bar:  # the printed value counts; the reader's own arithmetic is sometimes off
                        dur = kind[1] * {0: F(1), 1: F(3, 2), 2: F(7, 4)}.get(dots, F(1))
                        if tm is not None:
                            dur = dur * int(tm.findtext("normal-notes")) / int(tm.findtext("actual-notes"))
                    symbol = Symbol(cursor, dur, "bar" if whole_bar else kind[0] + "." * dots,
                                    F(0) if whole_bar else kind[1],
                                    [(pitch, tied)] if pitch else [],
                                    (int(tm.findtext("actual-notes")), int(tm.findtext("normal-notes"))) if tm is not None else None,
                                    waiting.pop(voice, []))
                    collected.setdefault(voice, []).append(symbol)
                    last[voice] = symbol
                    cursor += step
        if time is None:
            time = (4, 4)
        # a part that only rests through the bar is the reader's placeholder for a staff it put elsewhere
        for hand in ("r", "l"):
            mine = [v for v in collected if v[0] == hand]
            empty = [v for v in mine if all(s.code == "bar" or not s.pitches for s in collected[v])]
            if len(empty) < len(mine):
                for v in empty:
                    del collected[v]
            else:
                for v in empty[1:]:
                    del collected[v]
        measures.append(FullMeasure(time[0], time[1], fifths or 0, collected, implicit))
    return measures, time, fifths


def _gap(length: F) -> list[str] | None:
    out = []
    while length > 0:
        for value, code in GAPS:
            if value <= length:
                out.append(code)
                length -= value
                break
        else:
            return None
    return out


def _line(symbols: list[Symbol], length: F, filler: str) -> tuple[str, F, str]:
    """One voice of one bar as .score text. Returns (text, time filled, what looked wrong)."""
    tokens, t, wrong = [], F(0), ""
    group = None  # open tuplet: [sum, smallest written value, normal]
    for s in sorted(symbols, key=lambda s: s.pos):
        if s.code == "bar":
            if not tokens:
                return "R:bar", length, ""
            continue
        if s.pos + s.dur > length:
            wrong = wrong or "runs over the bar line, cut"
            break
        if s.pos < t:
            wrong = wrong or "notes overlap, one left out"
            continue
        if s.pos > t:
            if group:
                tokens.append("}")
                group = None
            gap = _gap(s.pos - t)
            if gap is None:
                wrong = wrong or "a gap that is no plain note value"
                gap = _gap(F(round((s.pos - t) * 16), 16)) or []
            tokens += [f"S:{code}" for code in gap]
            t = s.pos
        if group and not s.tuplet:
            tokens.append("}")
            group = None
        if s.tuplet and not group:
            actual, normal = s.tuplet
            tokens.append("3{" if (actual, normal) == (3, 2) else f"{actual}:{normal}{{")
            group = [F(0), s.base, normal]
        if s.grace:
            tokens.append("g{ " + " ".join(f"{p.name}:{code}" for p, code in s.grace) + " }")
        if not s.pitches:
            tokens.append(f"R:{s.code}")
        elif len(s.pitches) == 1:
            tokens.append(f"{s.pitches[0][0].name}:{s.code}" + ("~" if s.pitches[0][1] else ""))
        else:
            notes = sorted({p.midi: (p, tie) for p, tie in s.pitches}.values(), key=lambda x: x[0].midi)
            every = all(tie for _, tie in notes)
            inner = " ".join(p.name + ("~" if tie and not every else "") for p, tie in notes)
            tokens.append(f"<{inner}>:{s.code}" + ("~" if every else ""))
        t += s.dur
        if group:
            group[0] += s.dur
            group[1] = min(group[1], s.base)
            if group[0] % (group[1] * group[2]) == 0:
                tokens.append("}")
                group = None
    if group:
        tokens.append("}")
        wrong = wrong or "a tuplet group that does not close"
    return " ".join(tokens), t, wrong


def to_score(measures: list[FullMeasure], chords: list[list[str]], *, title: str, composer: str, source: str,
             tempo: int | None, minor: bool = False) -> tuple[str, list[str]]:
    """The .score text and the list of bars to check."""
    first = measures[0]
    out = [f"title: {title}"]
    if composer:
        out.append(f"composer: {composer}")
    out += [f"key: {Key.from_fifths(first.fifths, minor).name}", f"time: {first.num}/{first.den}"]
    if tempo:
        out.append(f"tempo: {tempo}")
    out += ["---", f"# Machine-read from {source}: the complete piano part. Check it against the source with",
            "# `sheet preview <song> --original` before trusting it.",
            "# 'chords |' opens a bar; r: and l: are the hands, r2: and l2: further voices; S is a silent filler", ""]
    warnings = []
    pickup = len(measures) > 1 and (first.implicit or all(
        sum((s.dur for s in v), F(0)) < first.length for v in first.voices.values())) and bool(first.voices)
    current = (first.num, first.den, first.fifths)
    for index, m in enumerate(measures):
        number = index if pickup else index + 1
        if (m.num, m.den) != current[:2]:
            out.append(f"@time {m.num}/{m.den}")
        if m.fifths != current[2]:
            out.append(f"@key {Key.from_fifths(m.fifths, minor).name}")
        current = (m.num, m.den, m.fifths)
        length = m.length
        if index == 0 and pickup:
            length = max(max((s.pos + s.dur for s in v), default=F(0)) for v in m.voices.values())
            length = min(length, m.length)
        lines, problems = [], []
        for hand in ("r", "l"):
            ids = sorted(v for h, v in m.voices if h == hand)
            k = -1
            for voice in ids:
                k += 1
                text, filled, wrong = _line(m.voices[(hand, voice)], length, "R" if k == 0 else "S")
                if filled < length and text != "R:bar":
                    pad = _gap(length - filled)
                    if pad is None:
                        wrong = wrong or "does not end on a plain note value"
                        pad = _gap(F(int((length - filled) * 16), 16)) or []
                    if filled or pad:
                        wrong = wrong or ("" if not filled else "is too short, filled up")
                    text = (text + " " + " ".join(f"{'R' if k == 0 else 'S'}:{code}" for code in pad)).strip()
                try:  # whatever the reader produced, the file must load
                    fits = fullscore._voice(text, F(0), m.length)[1] == length
                except ValueError:
                    fits = False
                if not fits:
                    wrong = "could not be read, left empty"
                    text = " ".join(f"{'R' if k == 0 else 'S'}:{code}" for code in _gap(length) or ["w"])
                if k and not re.search(r"[A-G][#b]*-?\d", text):  # a further voice with nothing to play in this bar
                    k -= 1
                    continue
                if k >= 4:  # more voices than a hand has: the reader split one line into several
                    problems.append(f"{hand} has more than four voices, the rest is left out")
                    break
                if wrong:
                    problems.append(f"{hand}{k + 1 if k else ''} {wrong}")
                if text:
                    lines.append(f"{hand}{k + 1 if k else ''}: {text}")
        if problems:
            warnings.append(f"bar {number}: {'; '.join(problems)}")
            out.append(f"# bar {number}: check ({'; '.join(problems)})")
        out.append(f"{' '.join(chords[index]) if index < len(chords) else '-'} |  # {number}")
        out += lines or ["r: R:bar"]
    return "\n".join(out) + "\n", warnings
