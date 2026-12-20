"""MusicXML (from the scan reader) -> .song skeleton: melody line + chords per bar.

The reader's output is a dense, imperfect piano score. This module reduces it to what the
arranger needs:
  melody  = the top line of the upper staff (highest note not covered by a higher held note)
  chords  = printed chord symbols where the reader caught them, otherwise inferred from the
            notes sounding in each half bar
Bars whose rhythm did not add up in the reader's output are reported so they can be checked.
"""
from __future__ import annotations

import xml.etree.ElementTree as ET
import zipfile
from dataclasses import dataclass, field
from fractions import Fraction as F
from pathlib import Path

from . import engrave
from .model import LOF, SEMI, STEPS, Bar, Key, Pitch, Tone

GRID = F(1, 4)  # everything is snapped to sixteenth notes
VALUE_CODES = {"1": "w", "2.": "h.", "2": "h", "4.": "q.", "4": "q", "8.": "e.", "8": "e",
               "16.": "s.", "16": "s", "32": "t"}
KINDS = {"major": "", "minor": "m", "dominant": "7", "major-seventh": "maj7", "minor-seventh": "m7",
         "diminished": "dim", "augmented": "aug", "suspended-fourth": "sus4", "suspended-second": "sus2",
         "major-sixth": "6", "minor-sixth": "m6", "dominant-ninth": "9", "major-ninth": "maj9",
         "minor-ninth": "m9", "diminished-seventh": "dim7", "half-diminished": "m7b5"}


@dataclass
class RawNote:
    onset: F  # within the measure, in quarters
    dur: F
    pitch: Pitch
    upper: bool
    tie_in: bool = False
    tie_out: bool = False
    x: float | None = None  # horizontal position inside the measure (page layout)
    healthy: bool = False  # its staff added up to a full bar in the reader's output


@dataclass
class RawMeasure:
    length: F
    num: int
    den: int
    fifths: int
    notes: list[RawNote] = field(default_factory=list)
    symbols: list[tuple[F, str]] = field(default_factory=list)  # printed chord symbols
    pickup: bool = False
    suspect: str = ""


def _snap(value: F) -> F:
    return round(value / GRID) * GRID


def _read_xml(path: Path) -> ET.Element:
    if path.suffix == ".mxl":
        with zipfile.ZipFile(path) as z:
            name = next(n for n in z.namelist() if n.endswith(".xml") and not n.startswith("META-INF"))
            return ET.fromstring(z.read(name))
    return ET.parse(path).getroot()


def _symbol(harmony: ET.Element) -> str | None:
    step = harmony.findtext("root/root-step")
    if not step:
        return None
    alter = int(float(harmony.findtext("root/root-alter") or 0))
    name = step + ("#" * alter if alter > 0 else "b" * -alter) + KINDS.get(harmony.findtext("kind") or "", "")
    bass = harmony.findtext("bass/bass-step")
    if bass:
        b_alter = int(float(harmony.findtext("bass/bass-alter") or 0))
        name += "/" + bass + ("#" * b_alter if b_alter > 0 else "b" * -b_alter)
    return name


def read_lyrics(paths: list[Path]) -> str:
    """The sung text the reader found under the notes: words only, one line per phrase.

    Syllables are joined into words; a rest in the voice, or a word that starts with a capital
    letter after a comma-less pause, starts a new line; every page starts a new section. The
    reader's text recognition is rough, so this is a draft to proofread against the scan.
    """
    sections = []
    for path in paths:
        root = _read_xml(path)
        lines, words, word, paused = [], [], "", False
        for part in root.findall("part"):
            if not any(n.find("lyric") is not None for n in part.iter("note")):
                continue
            for note in part.iter("note"):
                if note.find("chord") is not None:
                    continue
                lyric = next((l for l in note.findall("lyric") if (l.get("number") or "1") == "1"), None)
                if lyric is None:
                    paused = paused or note.find("rest") is not None
                    continue
                text = (lyric.findtext("text") or "").strip()
                if not text:
                    continue
                if paused and words and not word:
                    lines.append(" ".join(words))
                    words = []
                paused = False
                word += text
                if (lyric.findtext("syllabic") or "single") in ("single", "end"):
                    words.append(word)
                    word = ""
            break  # the first part with words is the voice
        if word:
            words.append(word)
        if words:
            lines.append(" ".join(words))
        if lines:
            sections.append("\n".join(lines))
    return "\n\n".join(sections) + ("\n" if sections else "")


def _key_alter(step: int, fifths: int) -> int:
    """Alteration a key signature gives to a note name (step 0 = C)."""
    sharps = [3, 0, 4, 1, 5, 2, 6]  # F C G D A E B
    if fifths > 0:
        return 1 if step in sharps[:fifths] else 0
    return -1 if step in sharps[::-1][:-fifths] else 0


def read_file(path: Path, time: tuple[int, int] | None, fifths: int | None):
    """Read one MusicXML file. Returns (measures, last time signature, last key signature)."""
    root = _read_xml(path)
    parts = root.findall("part")
    count = max(len(p.findall("measure")) for p in parts)
    measures: list[RawMeasure] = []
    clefs = ["G"] * len(parts)
    divisions = [1] * len(parts)
    part_fifths: list[int | None] = [None] * len(parts)
    # voice-and-piano scores: the sung line is the first of three or more parts
    voice = 0 if len(parts) >= 3 and not any(n.find("chord") is not None for n in parts[0].iter("note")) else None

    for index in range(count):
        per_part = []
        overflow = []
        symbols: list[tuple[F, str]] = []
        implicit = False
        width = 0.0
        for pi, part in enumerate(parts):
            ms = part.findall("measure")
            if index >= len(ms):  # the reader gave this part fewer bars than the others
                per_part.append([])
                overflow.append(F(0))
                continue
            measure = ms[index]
            implicit = implicit or measure.get("implicit") == "yes"
            cursor, last_onset, reach = F(0), F(0), F(0)
            last_x = None
            width = max(width, float(measure.get("width") or 0))
            notes = []
            marked: dict[tuple[int, int], int] = {}  # accidentals printed earlier in this bar
            for el in measure:
                if el.tag == "attributes":
                    if el.findtext("divisions"):
                        divisions[pi] = int(el.findtext("divisions"))
                    if el.findtext("key/fifths") is not None:
                        part_fifths[pi] = int(el.findtext("key/fifths"))
                        if pi == 0:  # lower staves get misread more often; they follow the top one
                            fifths = part_fifths[pi]
                    if el.findtext("time/beats"):
                        time = (int(el.findtext("time/beats")), int(el.findtext("time/beat-type")))
                    if el.findtext("clef/sign"):
                        clefs[pi] = el.findtext("clef/sign")
                elif el.tag == "backup":
                    cursor -= F(int(el.findtext("duration")), divisions[pi])
                elif el.tag == "forward":
                    cursor += F(int(el.findtext("duration")), divisions[pi])
                elif el.tag == "harmony":
                    name = _symbol(el)
                    if name:
                        symbols.append((_snap(cursor), name))
                elif el.tag == "note":
                    if el.find("grace") is not None:
                        continue
                    dur = F(int(el.findtext("duration") or 0), divisions[pi])
                    onset = last_onset if el.find("chord") is not None else cursor
                    x = float(el.get("default-x")) if el.get("default-x") else None
                    if el.find("chord") is None:
                        last_onset = cursor
                        last_x = x
                        cursor += dur
                    else:
                        x = last_x  # chord notes share the column of their main note
                    reach = max(reach, onset + dur)
                    if el.find("pitch") is not None and el.find("rest") is None:
                        pitch = Pitch(STEPS.index(el.findtext("pitch/step")),
                                      int(float(el.findtext("pitch/alter") or 0)),
                                      int(el.findtext("pitch/octave")))
                        where = (pitch.step, pitch.octave)
                        if el.find("accidental") is not None:
                            marked[where] = pitch.alter
                        elif fifths is not None and part_fifths[pi] not in (None, fifths):
                            # this staff's key signature was misread: spell the note in the real key
                            pitch = Pitch(pitch.step, marked.get(where, _key_alter(pitch.step, fifths)), pitch.octave)
                        ties = {t.get("type") for t in el.findall("tie")}
                        notes.append(RawNote(onset, dur, pitch, False, "stop" in ties, "start" in ties, x))
            per_part.append(notes)
            overflow.append(reach)

        if time is None:
            raise ValueError(f"{path.name}: no time signature found; pass --time, e.g. --time 4/4")
        num, den = time
        length = F(4 * num, den)
        m = RawMeasure(length, num, den, fifths or 0, symbols=symbols)
        active = [pi for pi, notes in enumerate(per_part) if notes]
        # the upper staff is the one that sits highest; a lone staff counts if it is around or above middle C
        def middle(pi: int) -> float:
            pitches = sorted(n.pitch.midi for n in per_part[pi])
            return pitches[len(pitches) // 2]

        upper = max(active, key=middle) if active else None
        if voice in active:
            upper = voice
        if len(active) == 1 and middle(active[0]) < 57:
            upper = None
        for pi in active:
            for n in per_part[pi]:
                n.upper = pi == upper
                m.notes.append(n)
        reach = max(overflow, default=F(0))
        if index == 0 and implicit and 0 < reach < length:
            m.pickup = True
            m.length = _snap(reach)
        else:
            for pi in active:
                for n in per_part[pi]:
                    n.healthy = overflow[pi] == length
            estimated, columns = retime(m, width)
            if estimated:
                m.suspect = f"{estimated} of {columns} note positions estimated from the page layout"
        measures.append(m)
    return measures, time, fifths


# ---------------------------------------------------------------- timing from layout

COLUMN_TOLERANCE = 9.0  # tenths of a staff space: notes closer than this share a column


def retime(m: RawMeasure, width: float) -> tuple[int, int]:
    """Rebuild note onsets from their horizontal positions.

    Notes printed in one column sound together. A column takes its time from a staff that
    added up correctly; where no staff did, the time is interpolated between its neighbours.
    Returns (columns estimated, columns total).
    """
    placed = sorted((n for n in m.notes if n.x is not None), key=lambda n: n.x)
    if not placed:
        return 0, 0
    columns: list[list[RawNote]] = []
    for n in placed:
        if columns and n.x - columns[-1][0].x <= COLUMN_TOLERANCE:
            columns[-1].append(n)
        else:
            columns.append([n])

    times: list[F | None] = []
    previous = F(-1)
    for column in columns:
        trusted = [n.onset for n in column if n.healthy]
        t = _snap(min(trusted) if trusted else min(n.onset for n in column))
        if not trusted and len(columns) > 1 and not all(n.onset < m.length for n in column):
            t = None
        if t is not None and (t <= previous or t >= m.length):
            t = None
        times.append(t)
        if t is not None:
            previous = t

    estimated = sum(1 for t in times if t is None)
    xs = [c[0].x for c in columns]
    end_x = max(width, xs[-1] + 1)
    for i, t in enumerate(times):
        if t is not None:
            continue
        before = next(((xs[j], times[j]) for j in range(i - 1, -1, -1) if times[j] is not None), (min(0.0, xs[0]), F(0)))
        after = next(((xs[j], times[j]) for j in range(i + 1, len(times)) if times[j] is not None), (end_x, m.length))
        share = (xs[i] - before[0]) / max(after[0] - before[0], 1e-6)
        guess = _snap(before[1] + (after[1] - before[1]) * F(share).limit_denominator(64))
        low = (times[i - 1] + GRID) if i and times[i - 1] is not None else F(0)
        times[i] = max(low, min(guess, m.length - GRID))
    for column, t in zip(columns, times):
        for n in column:
            n.onset = t
    return estimated, len(columns)


# ---------------------------------------------------------------- melody

def melody_line(measures: list[RawMeasure]) -> list[tuple[F, F, Pitch]]:
    """Skyline of the upper staff on an absolute timeline: (onset, duration, pitch)."""
    notes = []  # absolute (onset, end, pitch), ties merged
    open_ties: dict[int, int] = {}
    start = F(0)
    for m in measures:
        for n in sorted((n for n in m.notes if n.upper), key=lambda n: n.onset):
            onset = start + min(_snap(n.onset), m.length)
            end = start + min(_snap(n.onset + n.dur), m.length)
            if end <= onset:
                continue
            midi = n.pitch.midi
            if n.tie_in and midi in open_ties and notes[open_ties[midi]][1] == onset:
                i = open_ties[midi]
                notes[i] = (notes[i][0], end, n.pitch)
            else:
                notes.append((onset, end, n.pitch))
                i = len(notes) - 1
            if n.tie_out:
                open_ties[midi] = i
            else:
                open_ties.pop(midi, None)
        start += m.length

    notes.sort(key=lambda n: (n[0], -n[2].midi))
    line: list[tuple[F, F, Pitch]] = []
    for onset, end, pitch in notes:
        if any(o <= onset < e and p.midi > pitch.midi for o, e, p in notes if o <= onset):
            continue  # a higher note starts here or is still sounding
        if line and line[-1][0] == onset:
            continue
        if line and line[-1][0] + line[-1][1] > onset:
            line[-1] = (line[-1][0], onset - line[-1][0], line[-1][2])
        line.append((onset, end - onset, pitch))
    return line


# ---------------------------------------------------------------- chords

def _spell(pc: int, fifths: int) -> Tone:
    best = None
    for step in range(7):
        for alter in (-1, 0, 1):
            if (SEMI[step] + alter) % 12 == pc:
                distance = abs(LOF[step] + 7 * alter - (fifths + 2))
                if best is None or distance < best[0]:
                    best = (distance, Tone(step, alter))
    return best[1]


def infer_chord(weights: dict[int, F], bass_pc: int | None, fifths: int) -> str | None:
    """Best-fitting major/minor/diminished triad for a pitch-class weight profile."""
    total = sum(weights.values())
    if not total:
        return None
    best = None
    for root in range(12):
        for suffix, third, fifth in (("", 4, 7), ("m", 3, 7), ("dim", 3, 6)):
            tones = {root, (root + third) % 12, (root + fifth) % 12}
            score = sum(w if pc in tones else -w / 2 for pc, w in weights.items())
            score += weights.get(root, 0) / 2
            if bass_pc == root:
                score += total / 4
            elif bass_pc in tones:
                score += total / 10
            if suffix == "dim":
                score -= total / 10
            if best is None or score > best[0]:
                best = (score, root, suffix, tones)
    _, root, suffix, tones = best
    name = _spell(root, fifths).name + suffix
    if bass_pc is not None and bass_pc != root and bass_pc in tones:
        name += "/" + _spell(bass_pc, fifths).name
    return name


def chords_for(m: RawMeasure) -> list[str]:
    """One or two chord names for a bar (two when the halves clearly differ)."""
    def profile(a: F, b: F):
        weights: dict[int, F] = {}
        lowest = None
        for n in m.notes:
            overlap = min(n.onset + n.dur, b) - max(n.onset, a)
            if overlap > 0:
                weights[n.pitch.pc] = weights.get(n.pitch.pc, F(0)) + overlap
                if lowest is None or n.pitch.midi < lowest.midi:
                    lowest = n.pitch
        return weights, (lowest.pc if lowest else None)

    def printed(a: F, b: F):
        return next((name for at, name in m.symbols if a <= at < b), None)

    halves = m.num % 2 == 0 and m.num >= 4 and not m.pickup
    spans = [(F(0), m.length / 2), (m.length / 2, m.length)] if halves else [(F(0), m.length)]
    names = [printed(a, b) or infer_chord(*profile(a, b), m.fifths) for a, b in spans]
    if len(names) == 2 and names[1] in (None, names[0]):
        names = names[:1]
    if len(names) == 2 and names[0] is None:
        names[0] = "-"
    return [n or "-" for n in names]


# ---------------------------------------------------------------- writing

def to_song(measures: list[RawMeasure], *, title: str, composer: str, source: str, tempo: int | None,
            minor: bool = False) -> tuple[str, list[str]]:
    line = melody_line(measures)
    first = measures[0]
    key = Key.from_fifths(first.fifths, minor)
    out = [f"title: {title}"]
    if composer:
        out.append(f"composer: {composer}")
    out += [f"key: {key.name}", f"time: {first.num}/{first.den}"]
    if tempo:
        out.append(f"tempo: {tempo}")
    out += ["---", f"# Machine-read from {source}. Check with `sheet preview` before trusting it.",
            "# chords | melody"]
    warnings = []
    start = F(0)
    current = (first.num, first.den, first.fifths)
    for number, m in enumerate(measures, start=0 if first.pickup else 1):
        if (m.num, m.den) != current[:2]:
            out.append(f"@time {m.num}/{m.den}")
        if m.fifths != current[2]:
            out.append(f"@key {Key.from_fifths(m.fifths, minor).name}")
        current = (m.num, m.den, m.fifths)
        if m.suspect:
            warnings.append(f"bar {number}: {m.suspect}")
            out.append(f"# bar {number}: check rhythm ({m.suspect})")
        bar = Bar(F(0), m.num, m.den, key)
        offset = bar.length - m.length  # pickup bars sit at the end of a full bar
        end = start + m.length
        tokens = []
        t = start
        for onset, dur, pitch in line:
            if onset >= end or onset + dur <= start:
                continue
            a, b = max(onset, start), min(onset + dur, end)
            if a > t:
                tokens += ["R:" + VALUE_CODES[v] for v in engrave.split(t - start + offset, a - t, bar)]
            values = [VALUE_CODES[v] for v in engrave.split(a - start + offset, b - a, bar)]
            for i, v in enumerate(values):
                tied = i < len(values) - 1 or onset + dur > end
                tokens.append(f"{pitch.name}:{v}" + ("~" if tied else ""))
            t = b
        if t < end:
            tokens += ["R:" + VALUE_CODES[v] for v in engrave.split(t - start + offset, end - t, bar)]
        out.append(f"{' '.join(chords_for(m))} | {' '.join(tokens)}")
        start = end
    return "\n".join(out) + "\n", warnings
