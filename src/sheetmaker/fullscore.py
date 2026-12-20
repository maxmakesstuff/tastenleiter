"""Parser for .score files: the complete piece, both hands, every voice. Format: see CLAUDE.md.

A .score is the original as the composer wrote it. It is engraved as it stands as the top of the
ladder, and the arranged ladder is made by thinning it out (`reduce.py`).
"""
from __future__ import annotations

import re
from fractions import Fraction as F
from pathlib import Path

from .model import Bar, Chord, ChordEvent, Item, Key, Note, Pitch, Song
from .skeleton import SongError

BASE = {"w": (F(4), "1"), "h": (F(2), "2"), "q": (F(1), "4"), "e": (F(1, 2), "8"), "s": (F(1, 4), "16"),
        "t": (F(1, 8), "32"), "x": (F(1, 16), "64")}
DYNAMICS = {"ppp", "pp", "p", "mp", "mf", "f", "ff", "fff", "sf", "sfz", "fz", "sfp", "rfz", "fp", "<", ">", "!"}
ORNAMENTS = {"mordent", "prall", "trill", "turn"}
CLEFS = {"treble", "bass"}
OTTAVA = {"8va", "8vb", "loco"}  # written at sounding pitch; the sign only changes how it is printed
TOUCH = {"ped", "ped-up", "accent", "ten", "arp"}
HANDS = ("r", "l")


def _value(text: str) -> tuple[F, str]:
    m = re.fullmatch(r"([whqestx])(\.{0,2})", text)
    if not m:
        raise ValueError(f"bad duration {text!r} (use w h q e s t x, optional dots)")
    dur, name = BASE[m[1]]
    return dur * {0: F(1), 1: F(3, 2), 2: F(7, 4)}[len(m[2])], name + m[2]


def _voice(text: str, start: F, bar_length: F) -> tuple[list[Item], F]:
    """One voice of one bar. Returns its symbols and the time it fills."""
    items: list[Item] = []
    t = start
    factors: list[F] = []
    opening: tuple | None = None
    grace: list = []
    in_grace = False
    pending: list[str] = []  # marks and clef that belong to the next symbol
    clef = ""
    for tok in re.findall(r"<[^>]*>\S*|\S+", text):
        m = re.fullmatch(r"(\d+)(?::(\d+))?\{", tok)
        if m:
            n = int(m[1])
            base = int(m[2]) if m[2] else 1 << (n.bit_length() - 1) if n & (n - 1) else n * 3 // 2
            factors.append(F(base, n))
            opening = (n, base)
            continue
        if tok == "g{":
            in_grace = True
            continue
        if tok == "}":
            if in_grace:
                in_grace = False
            elif factors and items:
                factors.pop()
                items[-1] = _with(items[-1], closes=items[-1].closes + 1)
            else:
                raise ValueError("'}' without an open group")
            continue
        if tok.startswith("!"):
            word = tok[1:]
            if word in CLEFS:
                clef = word
            elif word in DYNAMICS or word in ORNAMENTS or word in OTTAVA or word in TOUCH:
                pending.append(word)
            else:
                raise ValueError(f"unknown mark {tok!r}")
            continue
        if tok == "(":
            pending.append("(")
            continue
        if tok == ")":
            if not items:
                raise ValueError("')' before any note")
            items[-1] = _with(items[-1], marks=items[-1].marks + (")",))
            continue
        m = re.fullmatch(r"(<[^>]*>|[A-GRS][#b]*-?\d?):([a-z.]+)(~?)(['^]*)", tok)
        if not m:
            raise ValueError(f"cannot read {tok!r}")
        head, tie_all = m[1], bool(m[3])
        if head.startswith("<"):
            names = head[1:-1].split()
        else:
            names = [head]
        pitches, ties = [], []
        for name in names:
            if name in ("R", "S"):
                continue
            ties.append(name.endswith("~") or tie_all)
            pitches.append(Pitch.parse(name.rstrip("~")))
        order = sorted(range(len(pitches)), key=lambda i: pitches[i].midi)
        pitches, ties = tuple(pitches[i] for i in order), tuple(ties[i] for i in order)
        if in_grace:
            if not pitches:
                raise ValueError("a grace group holds notes only")
            grace.append((pitches, _value(m[2])[1]))
            continue
        if m[2] == "bar":
            if pitches or items:
                raise ValueError("':bar' is for a rest that fills the whole bar")
            dur, written = bar_length, "bar"
        else:
            dur, written = _value(m[2])
        for f in factors:
            dur *= f
        marks = tuple(pending) + tuple({"'": "stacc", "^": "fermata"}[c] for c in m[4])
        items.append(Item(t, dur, pitches, written, ties, opening, 0, tuple(grace), marks, names == ["S"], clef))
        opening, grace, pending, clef = None, [], [], ""
        t += dur
    if factors or in_grace:
        raise ValueError("a '{' group is not closed")
    return items, t - start


def _with(item: Item, **changes) -> Item:
    from dataclasses import replace
    return replace(item, **changes)


def load(path: Path) -> Song:
    meta: dict = {}
    lines = path.read_text(encoding="utf-8").splitlines()
    body_at = next((i for i, line in enumerate(lines) if line.strip() == "---"), None)
    if body_at is None:
        raise SongError(f"{path.name}: missing '---' between header and bars")
    for line in lines[:body_at]:
        if line.strip() and not line.startswith("#"):
            k, _, v = line.partition(":")
            meta[k.strip()] = v.strip()
    for required in ("title", "key", "time"):
        if required not in meta:
            raise SongError(f"{path.name}: header needs '{required}:'")

    # group the body into bars: a line "chords |" opens one, voice lines follow
    key = Key.parse(meta["key"])
    num, den = map(int, meta["time"].split("/"))
    blocks: list[dict] = []
    for lineno, raw in enumerate(lines[body_at + 1:], start=body_at + 2):
        line = re.split(r"(?:^|\s+)#", raw)[0].strip()
        if not line:
            continue
        where = f"{path.name}:{lineno}"
        try:
            if line.startswith("@"):
                cmd, _, arg = line[1:].partition(" ")
                if cmd == "key":
                    key = Key.parse(arg.strip())
                elif cmd == "time":
                    num, den = map(int, arg.split("/"))
                else:
                    raise ValueError(f"unknown directive @{cmd}")
            elif line.endswith("|"):
                blocks.append({"where": where, "chords": line[:-1].split(), "key": key, "time": (num, den), "voices": {}})
            else:
                m = re.fullmatch(r"([rl])(\d?):\s*(.*)", line)
                if not m or not blocks:
                    raise ValueError("expected 'chords |' to open a bar, then lines like 'r: ...' and 'l: ...'")
                name = (m[1], int(m[2] or 1))
                if name in blocks[-1]["voices"]:
                    raise ValueError(f"voice {m[1]}{m[2]} is given twice in this bar")
                blocks[-1]["voices"][name] = (m[3], where)
        except ValueError as e:
            raise SongError(f"{where}: {e}") from None
    if not blocks:
        raise SongError(f"{path.name}: no bars")

    song = Song(path.stem, meta)
    count = {h: max([v for b in blocks for (hand, v) in b["voices"] if hand == h], default=1) for h in HANDS}
    song.full = {h: [[] for _ in range(count[h])] for h in HANDS}
    t = F(0)
    for index, block in enumerate(blocks):
        bar = Bar(t, *block["time"], block["key"], number=index + 1)
        filled = set()
        parsed = {}
        for name, (text, where) in block["voices"].items():
            try:
                parsed[name] = _voice(text, F(0), bar.length)
            except ValueError as e:
                raise SongError(f"{where}: {e}") from None
            if parsed[name][0]:
                filled.add(parsed[name][1])
        short = [f for f in filled if f != bar.length]
        if len(filled) > 1 or any(f > bar.length for f in filled) or (short and 0 < index < len(blocks) - 1):
            detail = ", ".join(f"{h}{v}: {parsed[(h, v)][1]}" for h, v in sorted(parsed))
            raise SongError(f"{block['where']}: the voices must each fill the bar of {bar.length} quarters ({detail})")
        if short and index == 0 and len(blocks) > 1:
            bar.lead = bar.length - short[0]
        song.bars.append(bar)
        origin = bar.start + bar.lead
        for (hand, v), (items, _) in parsed.items():
            song.full[hand][v - 1] += [_with(i, onset=i.onset + origin) for i in items]
        chord_tokens = block["chords"]
        try:
            for i, tok in enumerate(chord_tokens):
                if tok in (".", "%"):
                    continue
                name, _, at = tok.partition("@")
                offset = (F(at) - 1) * bar.beat if at else bar.length * i / len(chord_tokens)
                song.chords.append(ChordEvent(bar.start + offset, None if name in ("-", "NC") else Chord.parse(name)))
        except ValueError as e:
            raise SongError(f"{block['where']}: {e}") from None
        t = bar.end
    first = 0 if song.bars[0].lead else 1
    for i, b in enumerate(song.bars):
        b.number = i + first

    song.hands = {h: sounding(song.full[h]) for h in HANDS}
    song.notes = melody(song)
    return song


def _walk(voices: list[list[Item]]) -> list[list]:
    """Every sounding note with the written note heads it is made of: [Note, [(voice, item, k), ...]]."""
    out: list[list] = []
    for v, items in enumerate(voices):
        held: dict[int, int] = {}  # midi -> index in out of a note waiting for its tie
        for i, item in enumerate(items):
            carry = {}
            for k, (pitch, tie) in enumerate(zip(item.pitches, item.ties)):
                at = held.get(pitch.midi)
                if at is not None and out[at][0].end == item.onset:
                    out[at][0] = Note(out[at][0].onset, out[at][0].dur + item.dur, out[at][0].pitch)
                else:
                    out.append([Note(item.onset, item.dur, pitch), []])
                    at = len(out) - 1
                out[at][1].append((v, i, k))
                if tie:
                    carry[pitch.midi] = at
            held = carry
    return out


def sounding(voices: list[list[Item]]) -> list[Note]:
    """What is heard: every note once, tied symbols joined into one long note."""
    return sorted((n for n, _ in _walk(voices)), key=lambda n: (n.onset, n.pitch.midi))


def steps(song: Song, hand: str) -> tuple[list, dict]:
    """One hand as the app follows it: the notes that start together are one event
    (onset, longest duration, pitches). Also which event every written note head belongs to:
    (voice, item, k) -> "r12-0"."""
    walked = _walk(song.full[hand])
    onsets = sorted({n.onset for n, _ in walked})
    events, tags = [], {}
    for index, onset in enumerate(onsets):
        group = [(n, refs) for n, refs in walked if n.onset == onset]
        pitches = sorted({n.pitch.midi: n.pitch for n, _ in group}.values(), key=lambda q: q.midi)
        events.append((onset, max(n.dur for n, _ in group), tuple(pitches)))
        for n, refs in group:
            k = [q.midi for q in pitches].index(n.pitch.midi)
            for ref in refs:
                tags[ref] = f"{hand}{index}-{k}"
    return events, tags


def played(song: Song, hand: str, voices: slice = slice(None)) -> list:
    """One hand for the recording: every note with its own length, grouped where both agree."""
    groups: dict[tuple, list] = {}
    for n in sounding(song.full[hand][voices]):
        groups.setdefault((n.onset, n.dur), []).append(n.pitch)
    return [(onset, dur, tuple(ps)) for (onset, dur), ps in sorted(groups.items())]


def melody(song: Song) -> list[Note]:
    """The tune: the top note of the right hand's first voice. Each note remembers what the right
    hand plays under it at that moment, as intervals, so the arranger can put it back later."""
    top = sounding(song.full["r"][:1])
    starts: dict[F, list[Note]] = {}
    for n in top:
        starts.setdefault(n.onset, []).append(n)
    under: dict[F, list[Pitch]] = {}
    for n in song.hands["r"]:
        under.setdefault(n.onset, []).append(n.pitch)
    out = []
    for onset in sorted(starts):
        lead = max(starts[onset], key=lambda n: n.pitch.midi)
        below = sorted({p for p in under.get(onset, []) if p.midi < lead.pitch.midi}, key=lambda p: -p.midi)
        gaps = tuple((lead.pitch.octave * 7 + lead.pitch.step - p.octave * 7 - p.step, lead.pitch.midi - p.midi) for p in below)
        out.append(Note(onset, lead.dur, lead.pitch, gaps))
    # one line: a note ends when the next begins
    for i in range(len(out) - 1):
        if out[i].end > out[i + 1].onset:
            out[i] = Note(out[i].onset, out[i + 1].onset - out[i].onset, out[i].pitch, out[i].under)
    return out
