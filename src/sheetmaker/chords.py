"""The chord view: the tune with its words and, below, the names of the chords to play. For singing
and accompanying oneself, the simplest way to play a song.

The chords come from the skeleton (`songs/<slug>.song`), made simple: triads and plain sevenths, the
root in the bass, at most two in a bar. Every bar names its chord again, so no one has to look back.
"""
from __future__ import annotations

from fractions import Fraction as F

from . import engrave, simplify, words
from .model import Chord, Pitch, Song


def simple(chord: Chord) -> Chord:
    """'Am7/G' -> 'Am', 'G13' -> 'G7', 'Fmaj7' -> 'F'."""
    q = chord.quality
    if "dim" in q or q.startswith("o") or "b5" in q:
        kind = "dim"
    elif "sus" in q:
        kind = "sus4"
    elif "aug" in q or q.startswith("+"):
        kind = "+"
    elif q.startswith("m") and not q.startswith("maj"):
        kind = "m"
    else:
        kind = "7" if q[:1] == "7" or q.startswith(("9", "11", "13")) else ""
    return Chord(chord.root, kind)


def _windows(bar) -> list[tuple]:
    """The parts of a bar that get one chord each: two beats in 4/4, two and one in 3/4."""
    size = bar.beat if bar.compound else 2 * bar.beat
    out, at = [], bar.start
    while at < bar.end:
        begin, end = max(at, bar.start + bar.lead), min(at + size, bar.end)
        if end > begin:
            out.append((begin, end))
        at += size
    return out


def plan(song: Song) -> list[tuple]:
    """(time, length, chord): in every part of a bar the chord that sounds longest there."""
    changes = sorted(song.chords, key=lambda c: c.onset)
    out = []
    for bar in song.bars:
        mine = []
        for begin, end in _windows(bar):
            held: dict = {}
            for i, c in enumerate(changes):
                until = changes[i + 1].onset if i + 1 < len(changes) else song.end
                share = min(until, end) - max(c.onset, begin)
                if share > 0 and c.chord:
                    name = simple(c.chord)
                    held[name] = held.get(name, F(0)) + share
            chord = max(held, key=held.get) if held else None  # the earlier one when equal
            if mine and mine[-1][2] == chord:
                mine[-1] = (mine[-1][0], end - mine[-1][0], chord)
            else:
                mine.append((begin, end - begin, chord))
        out += [m for m in mine if m[2]]
    return out


def tones(chord: Chord) -> list:
    found = chord.tones
    return found + [chord.root.transpose(6, 10)] if chord.quality == "7" else found


def hand(chord: Chord) -> tuple:
    """The chord as the left hand takes it: root at the bottom, between G2 and F#3."""
    pitches = [chord.root.above(Pitch(3, 1, 2))]
    for tone in tones(chord)[1:]:
        pitches.append(tone.above(pitches[-1]))
    return tuple(pitches)


def arrange(song: Song, key: int, calm: bool = False) -> tuple:
    """The song in the key of a level, with the tune in its own rhythm and the chords as a left hand.
    `calm` is for songs without syllables under the notes: nothing shorter than an eighth, no
    syncopation, stray notes back in reach."""
    song = simplify.choose_key(song, key)
    if calm:
        song = simplify.fold_range(song, min(key, 3))
    tune = simplify.simplify_rhythm(song, 2 if calm else 5)
    rh = simplify.respell(song, [(n.onset, n.dur, (n.pitch,)) for n in tune], key)
    found = plan(song)
    return song, sorted(rh, key=lambda e: e[0]), found, [(t, d, hand(c)) for t, d, c in found]


def legend(found: list[tuple]) -> list[dict]:
    """Every chord once, in the order it appears, with its keys counted from the C below its root."""
    out = []
    for chord in dict.fromkeys(c for _, _, c in found):
        root = chord.root.pc
        keys = [root] + [root + (t.pc - root) % 12 for t in tones(chord)[1:]]
        out.append({"name": {lang: words.chord(chord.name, lang) for lang in words.LANGS}, "keys": keys})
    return out


def _line(song: Song, found: list[tuple], lang: str) -> str:
    start = song.bars[0].start + song.bars[0].lead
    tokens, at = [], start
    for n, (time, dur, chord) in enumerate(found):
        if time > at:
            tokens.append(f"\\skip 4*{time - at}")
        name = words.chord(chord.name, lang)
        tokens.append(f"\\tweak output-attributes #'((data-n . \"l{n}-0\") (class . \"chord\")) \"{name}\"4*{dur}")
        at = time + dur
    return ("    \\new Lyrics \\with {\n"
            "      \\override LyricText.font-series = #'bold\n"
            "      \\override LyricText.font-size = #3\n"
            "      \\override LyricText.self-alignment-X = #LEFT\n"
            "      \\override VerticalAxisGroup.nonstaff-relatedstaff-spacing.padding = #1.6\n"
            "      \\override VerticalAxisGroup.nonstaff-nonstaff-spacing.padding = #1.6\n"
            "    } \\lyricmode {\n      " + " ".join(tokens) + "\n    }")


def lilypond(song: Song, rh: list, found: list, sung: str, lang: str, *, subtitle: str,
             pages: set | None = None, probe: bool = False) -> str:
    """One staff with the tune, the words, the chord names."""
    dense = any(d < F(1, 2) for _, d, _ in rh) or len(rh) > 7 * len(song.bars)
    meta = song.meta
    tempo = ""
    if meta.get("tempo"):
        unit, count = ("4.", round(float(meta["tempo"]) * 2 / 3)) if song.bars[0].compound else ("4", int(meta["tempo"]))
        tempo = f"\\tempo {unit} = {count}"
    head, _, rest = engrave.TEMPLATE.partition("rh = {")
    page = head % {"size": 20 if dense else 23, "system_gap": 15, "title": engrave._esc(meta["title"]),
                   "subtitle": engrave._esc(subtitle), "composer": engrave._composer(meta.get("composer", "")), "tagline": '""'}
    body = engrave.voice(song, rh, None if dense else 4, None, pages, probe, "r")
    return (page + "\\score {\n  <<\n    \\new Staff { \\clef treble " + tempo + "\n" + body + "\n    }\n"
            + (sung + "\n" if sung else "") + _line(song, found, lang) + "\n  >>\n" + rest[rest.index("  \\layout {"):])
