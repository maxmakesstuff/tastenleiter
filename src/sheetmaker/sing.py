"""The words under the notes, for singing along (`songs/<slug>.sing`).

One syllable for every note of the tune, `|` between bars (bars in which no note begins are left
out):

    Stil-_-le | Nacht, | hei-li-ge | Nacht!

`-` divides a word (also over a bar line: `to-| -night`), `_` holds the syllable for one more note,
`.` is a note without words. Bars are counted, so a missing syllable is found where it is missing.

The syllables keep the rhythm of the tune at every level. Where a level moved a note a little, the
syllable goes with it; where a level left the note out, the syllable stays at its own time.
"""
from __future__ import annotations

import re
from fractions import Fraction as F
from pathlib import Path


def read(path: Path) -> list[list[tuple[str, bool]]]:
    """Per bar the syllables with a mark whether the word goes on after them."""
    text = " ".join(line for line in path.read_text(encoding="utf-8").splitlines() if not line.startswith("#"))
    bars = []
    for bar in text.split("|"):
        found = []
        for word in bar.split():
            parts = [p for p in word.split("-") if p]
            for i, part in enumerate(parts):
                found.append((part, i < len(parts) - 1 or word.endswith("-")))
        bars.append(found)
    while bars and not bars[-1]:
        bars.pop()
    return bars


def syllables(path: Path, song) -> list[tuple]:
    """(time, syllable, word goes on, held over further notes) for the tune of `song`."""
    onsets = {}
    for note in song.notes:
        bar = song.bar_at(note.onset)
        onsets.setdefault(bar.start, (bar.number, []))[1].append(note.onset)
    tune, words = [onsets[k] for k in sorted(onsets)], read(path)
    for (number, times), found in zip(tune, words):
        if len(times) != len(found):
            raise ValueError(f"{path.name}, bar {number}: {len(times)} notes but {len(found)} syllables "
                             f"({' '.join(s for s, _ in found)})")
    if len(tune) != len(words):
        raise ValueError(f"{path.name}: words for {len(words)} bars, but the tune has notes in {len(tune)}")
    out = []
    for (_, times), found in zip(tune, words):
        for time, (text, goes_on) in zip(times, found):
            if text == "_" and out:
                out[-1] = (*out[-1][:2], goes_on, True)
            else:
                out.append((time, "" if text == "." else text, goes_on, False))
    return out


def follow(found: list[tuple], onsets: list) -> list[tuple]:
    """Put every syllable at the note a level plays for it: the same moment, or a note at most half
    a beat away that no other syllable claims."""
    free = set(onsets) - {s[0] for s in found}
    out = []
    for i, s in enumerate(found):
        time = s[0]
        if time not in onsets:
            before = out[-1][0] if out else F(-1)
            after = found[i + 1][0] if i + 1 < len(found) else time + 4
            near = [o for o in free if before < o < after and abs(o - time) <= F(1, 2)]
            if near:
                time = min(near, key=lambda o: (abs(o - time), o))
                free.discard(time)
        out.append((time, *s[1:]))
    return out


def lilypond(found: list[tuple], song) -> str:
    """The line of words as a LilyPond context with its own rhythm, to stand between the staves."""
    start = song.bars[0].start + song.bars[0].lead
    tokens = [f"\\skip 4*{found[0][0] - start}"] if found[0][0] > start else []
    for i, (time, text, goes_on, held) in enumerate(found):
        end = found[i + 1][0] if i + 1 < len(found) else song.end
        if not text:
            tokens.append(f"\\skip 4*{end - time}")
            continue
        tokens.append(f'"{_quotes(text)}"4*{end - time}' + (" --" if goes_on else " __" if held else ""))
    return ("    \\new Lyrics \\with {\n"
            "      \\override LyricText.output-attributes = #'((class . \"sung\"))\n"
            "      \\override LyricHyphen.output-attributes = #'((class . \"sung\"))\n"
            "      \\override LyricExtender.output-attributes = #'((class . \"sung\"))\n"
            "      \\override LyricText.font-size = #1\n"
            "      \\override LyricSpace.minimum-distance = #0.9\n"
            "      \\override LyricHyphen.minimum-distance = #0.9\n"
            "      \\override VerticalAxisGroup.nonstaff-relatedstaff-spacing.padding = #0.8\n"
            "      \\override VerticalAxisGroup.nonstaff-unrelatedstaff-spacing.padding = #0.8\n"
            "    } \\lyricmode {\n      " + " ".join(tokens) + "\n    }")


def _quotes(text: str) -> str:
    """Straight quotes would end the LilyPond string; print real ones."""
    text = re.sub(r'^"', "“", text.replace("\\", ""))
    return text.replace('"', "”").replace("'", "’")
