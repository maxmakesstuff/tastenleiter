"""What a level is, said in words: the harmony of the piece, what the left hand does with it at
this level and why, and where its pattern comes back. Written into score.json for the app.

The point (a piano teacher's request): the learner should see that the accompaniment is the same
harmony on every level, shown in part at the bottom of the ladder and in full at the top.
"""
from __future__ import annotations

from collections import Counter

from . import ladder, words
from .model import Song

LH_SIMPLE = [
    "The left hand plays one note per bar and holds it: the bass note of the chord the bar starts with. "
    "That note is the foundation of the harmony. Everything the left hand does further up the ladder grows out of it.",
    "Still held bass notes, but now two in a bar where the harmony changes in the middle of it: the bass moves "
    "when the chord does.",
    "The bass now follows every chord change. This is the complete bass line of the piece, one note per chord.",
    "Every bass note gets its fifth on top, two notes struck together. Root and fifth are the frame of a chord; "
    "the note that makes it major or minor is left to the tune.",
    "Root and fifth are no longer struck together but one after the other. The same two notes as one level "
    "below, spread over the bar: the first step from a held chord to an accompaniment that moves.",
    "The chord is broken up into single notes, one per beat: root, third, fifth. All three notes of the chord "
    "are there now, so the left hand alone tells you whether it is major or minor.",
    "The same broken chords in eighth notes: root, fifth, octave, fifth. Twice as many notes, but the hand "
    "still only spells out the chord of the bar.",
    "Flowing arpeggios that reach a tenth above the bass. It fills the space between bass and tune, but it is "
    "still one chord per group. The first note of each group is the note you played alone at level 1.",
]
LH_ARRANGED = LH_SIMPLE[:3] + [
    "From here on the left hand is the composer's own. Per chord it plays the bass note of the original together "
    "with the note the original most often puts above it, and holds both.",
    "The original's bass note first, then the rest of its chord as a block. That is the skeleton of the "
    "accompaniment as the composer wrote it: bass, then harmony.",
    "The composer's left hand, but only the notes that fall on a beat. What it plays between the beats is "
    "still left out, so the shape is there and the hand has time.",
    "The composer's left hand on the beats and half way between them. Only the fastest notes are still missing.",
    "The composer's left hand, every note, written as one line. What is still missing is in the original "
    "(level 20): notes held under moving ones, ornaments, second voices.",
]
RHYTHM_WHY = [
    "The tune moves in quarter notes and longer, so the eyes can stay ahead of the hands.",
    "Eighth notes come in, always in pairs on the beat, so every beat still starts with a note.",
    "The dotted quarter with an eighth appears: the first rhythm where a note starts between two beats.",
    "Syncopation: notes that start off the beat and are held across it. The pulse has to be felt, not read.",
    "Sixteenth notes, still straight on the grid.",
    "The tune has its original rhythm.",
]
KEY_WHY = [
    "The piece is moved into a key without sharps or flats, so only white keys are needed apart from single marked notes.",
    "The key may have one sharp or flat.",
    "The key may have two sharps or flats.",
    "The key may have three sharps or flats.",
    "The piece is in its original key, and it changes key where the composer does.",
]
RH_SIMPLE = [
    "The right hand plays the tune alone.",
    "Where the chord changes, the right hand adds one note of that chord under the tune.",
    "On chord changes and at the start of a bar the right hand adds two chord notes under the tune.",
]
RH_ARRANGED = [
    "The right hand plays the tune alone.",
    "On the main beats the right hand adds the note the composer wrote directly under the tune.",
    "The right hand plays the tune with all the notes the composer wrote under it at the same moment.",
]


def _bars(numbers: list[int], lang: str = "en", limit: int = 10) -> str:
    """'1-4, 9, 11' from bar numbers."""
    runs, out = [], []
    for n in sorted(set(numbers)):
        if runs and n == runs[-1][1] + 1:
            runs[-1][1] = n
        else:
            runs.append([n, n])
    for a, b in runs:
        out.append(str(a) if a == b else f"{a}-{b}")
    return ", ".join(out[:limit]) + (words.tr(" and more", lang) if len(out) > limit else "")


def _names(song: Song) -> list[tuple]:
    """(bar, chord name at its start) for every bar that has a chord."""
    chords = sorted(song.chords, key=lambda c: c.onset)
    out = []
    for bar in song.bars:
        now = next((c.chord for c in reversed(chords) if c.onset <= bar.start + bar.lead), None)
        out.append((bar, now.name if now else None))
    return out


def harmony(song: Song, original_key: str, lang: str = "en") -> str:
    _ = lambda text, **kw: words.tr(text, lang).format(**kw)
    chord = lambda name: words.chord(name, lang)
    seen = [c.chord.name for c in sorted(song.chords, key=lambda c: c.onset) if c.chord]
    if not seen:
        return ""
    order = list(dict.fromkeys(name.split("/")[0] for name in seen))  # a chord over another bass note is the same chord
    turned = next((name for name in seen if "/" in name), None)
    per_bar = [(bar, name) for bar, name in _names(song) if bar.number > 0]  # a pickup is no bar of its own
    home = song.bars[0].key.tonic.name + ("m" if song.bars[0].key.minor else "")
    at_home = sum(1 for _, name in per_bar if name and name.split("/")[0] in (home, home + "7"))
    text = _("The piece is built on {n} chords: {names}" if len(order) != 1 else "The piece is built on {n} chord: {names}",
             n=len(order), names=", ".join(chord(name) for name in order[:12]))
    text += _(" and others. ") if len(order) > 12 else ". "
    text += _("{home} is home: {n} of {total} bars start on it. ", home=chord(home), n=at_home, total=len(per_bar))
    if turned:
        upper, bass = turned.split("/")
        text += _("A name like {turned} means the chord of {chord} with {bass} as its lowest note: "
                  "the harmony is {chord}, the left hand plays {bass}. ", turned=chord(turned), chord=chord(upper), bass=chord(bass))
    # does the opening come back?
    line = [name for _, name in per_bar]
    for length in (8, 4):
        if len(line) < 2 * length:
            continue
        first = line[:length]
        again = [i for i in range(length, len(line) - length + 1)
                 if sum(a != b for a, b in zip(first, line[i:i + length])) <= length // 8]
        if again:
            spots = ", ".join(f"{per_bar[i][0].number}-{per_bar[i + length - 1][0].number}" for i in again[:4])
            text += _("The chords of bars {a}-{b} come back in bars {spots}: learn them once and you know those bars too. ",
                      a=per_bar[0][0].number, b=per_bar[length - 1][0].number, spots=spots)
            break
    now = song.bars[0].key.name
    if now != original_key:
        text += _("The original is in {old}; this level is moved to {new}. Every chord moved by the same "
                  "distance, so they relate to each other exactly as in the original.",
                  old=words.key(original_key, lang), new=words.key(now, lang))
    return text.strip()


def patterns(song: Song, lh: list, lang: str = "en") -> str:
    """Where the left hand repeats itself: the same notes, or the same shape on another chord."""
    _ = lambda text, **kw: words.tr(text, lang).format(**kw)
    exact: dict[tuple, list[int]] = {}
    shape: dict[tuple, list[int]] = {}
    for bar in song.bars:
        inside = [(o - bar.start, d, tuple(p.midi for p in ps)) for o, d, ps in lh if bar.start <= o < bar.end]
        if not inside or bar.lead:
            continue
        low = min(m for _, _, ms in inside for m in ms)
        exact.setdefault(tuple(inside), []).append(bar.number)
        shape.setdefault(tuple((o, d, tuple(m - low for m in ms)) for o, d, ms in inside), []).append(bar.number)
    if not shape:
        return ""
    total = sum(len(v) for v in shape.values())
    best = max(shape.values(), key=len)
    same = max(exact.values(), key=len)
    parts = []
    one_note = len(max(shape, key=lambda k: len(shape[k]))) == 1  # a single held note is no pattern worth naming
    if len(best) >= 3 and len(best) * 4 >= total and not one_note:
        parts.append(_("{n} of {total} bars use one and the same left-hand shape (same rhythm, same distances "
                       "between the notes), only moved to the chord of the bar: bars {bars}.", n=len(best), total=total, bars=_bars(best, lang)))
    if len(same) >= 2:
        parts.append(_("Bars {bars} are note for note the same in the left hand.", bars=_bars(same, lang))
                     + (_(" The same bass note keeps coming back: that is the home of the piece.") if one_note and len(same) >= 4 else ""))
    if not parts:
        parts.append(_("The left hand has no bar pattern that keeps coming back here; it follows the harmony bar by bar."))
    return " ".join(parts)


def example(song: Song, lh: list, lang: str = "en", count: int = 4) -> str:
    """The first bars: chord and what the left hand plays in them."""
    rows = []
    for bar, name in _names(song):
        if bar.lead or not name:
            continue
        notes = [ps for o, _, ps in lh if bar.start <= o < bar.end]
        if not notes:
            continue
        played = " ".join("+".join(words.note(p.name.rstrip("0123456789-"), lang) for p in ps) for ps in notes[:8])
        rows.append(words.tr("bar {n} ({chord}): {played}", lang).format(n=bar.number, chord=words.chord(name, lang), played=played))
        if len(rows) == count:
            break
    return "; ".join(rows)


def texture(song: Song, lh: list, lang: str = "en") -> str:
    """The original's left hand in a few words, from its most common bar."""
    _ = lambda text, **kw: words.tr(text, lang).format(**kw)
    kinds = Counter()
    for bar in song.bars:
        inside = [(o, ps) for o, _, ps in lh if bar.start <= o < bar.end]
        if not inside or bar.lead:
            continue
        sizes = [len(ps) for _, ps in inside]
        if len(inside) == 1:
            kinds["one note or chord held through the bar"] += 1
        elif sizes[0] == 1 and all(s > 1 for s in sizes[1:]):
            kinds["a bass note followed by chords"] += 1
        elif all(s == 1 for s in sizes) and len(inside) >= 4:
            kinds["broken chords, the notes of the harmony one after the other"] += 1
        elif all(s == 1 for s in sizes):
            kinds["a line of single notes that walks with the harmony"] += 1
        else:
            kinds["chords and single notes mixed"] += 1
    if not kinds:
        return ""
    (first, n), *rest = kinds.most_common(2)
    total = sum(kinds.values())
    text = _("Most of the time ({n} of {total} bars) the composer's left hand plays {what}", n=n, total=total, what=_(first))
    if rest and rest[0][1] * 4 >= total:
        text += _("; in {n} bars it is {what}", n=rest[0][1], what=_(rest[0][0]))
    return text + "."


def about(song: Song, rh: list, lh: list, level: int, version: str, original_key: str, lang: str = "en") -> list[dict]:
    """The explanation of one level of the ladder as headed paragraphs."""
    _ = lambda text, **kw: words.tr(text, lang).format(**kw)
    dims = ladder.dims_for(level)
    arranged = version == "arranged"
    out = []
    text = harmony(song, original_key, lang)
    if text:
        out.append({"head": _("The harmony"), "text": text})
    hand = _((LH_ARRANGED if arranged else LH_SIMPLE)[dims.lh])
    sample = example(song, lh, lang)
    out.append({"head": _("What the left hand does"), "text": hand + (_(" The first bars: {sample}.", sample=sample) if sample else "")})
    out.append({"head": _("Where it repeats"), "text": patterns(song, lh, lang)})
    out.append({"head": _("The right hand"), "text": f"{_(RHYTHM_WHY[dims.rhythm])} {_((RH_ARRANGED if arranged else RH_SIMPLE)[dims.rh])}"})
    if level > 1:
        before = ladder.dims_for(level - 1)
        texts = {"rhythm": RHYTHM_WHY, "key": KEY_WHY, "lh": LH_ARRANGED if arranged else LH_SIMPLE,
                 "rh": RH_ARRANGED if arranged else RH_SIMPLE}
        changed = next(n for n in ladder.DIMS if getattr(before, n) != getattr(dims, n))
        label = ladder.labels(version, lang)[changed][getattr(dims, changed)]
        what = _({"rhythm": "the rhythm of the tune", "key": "the key", "lh": "the left hand", "rh": "the right hand"}[changed])
        out.append({"head": _("New since level {n}", n=level - 1),
                    "text": (_("Only {what} changed: {label}. ", what=what, label=label)
                             + ("" if changed == "lh" else _(texts[changed][getattr(dims, changed)]))).strip()})
    if arranged and dims.lh <= 2:
        out.append({"head": _("Simple and arranged"), "text":
                    _("Up to level 6 both versions have the same left hand: bass notes only. From level 7 the arranged "
                      "version takes its left hand from the composer, the simple one builds a pattern from the chords.")})
    out.append({"head": _("What stays the same"), "text":
                _("The chords and their bass notes are the same on every level of this piece. A higher level does not "
                  "bring new harmony, it shows more of the same one. If you can name the chord of a bar here, you can "
                  "name it in the original.")})
    return [p for p in out if p["text"]]


def about_original(song: Song, rh: list, lh: list, lang: str = "en") -> list[dict]:
    _ = lambda text, **kw: words.tr(text, lang).format(**kw)
    out = []
    text = harmony(song, song.bars[0].key.name, lang)
    if text:
        out.append({"head": _("The harmony"), "text": text})
    voices = len(song.full["l"]) if song.full else 1
    hand = texture(song, lh, lang)
    if voices > 1:
        hand += _(" In places it is written in two voices: one note is held while another moves above or below it. "
                  "Stems up and stems down tell them apart.")
    sample = example(song, lh, lang)
    out.append({"head": _("What the left hand does"), "text": hand + (_(" The first bars: {sample}.", sample=sample) if sample else "")})
    out.append({"head": _("Where it repeats"), "text": patterns(song, lh, lang)})
    out.append({"head": _("The piece as written"), "text":
                _("This is the composer's text, not an arrangement: both hands complete, with second voices, ornaments "
                  "and grace notes. Compare a bar with the same bar at level 19, 15 or 7: the bass note and the chord "
                  "are the ones you already know. The levels below showed parts of this accompaniment; here it is whole.")})
    return [p for p in out if p["text"]]
