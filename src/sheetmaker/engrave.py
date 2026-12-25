"""LilyPond output: note-value splitting, score template, rendering."""
from __future__ import annotations

import subprocess
from dataclasses import replace
from fractions import Fraction as F
from pathlib import Path

from . import fingering
from .model import Bar, Song
from .simplify import Event

VALUES = [(F(4), "1"), (F(3), "2."), (F(2), "2"), (F(3, 2), "4."), (F(1), "4"), (F(3, 4), "8."),
          (F(1, 2), "8"), (F(3, 8), "16."), (F(1, 4), "16"), (F(1, 8), "32")]
DOTTED = {F(3), F(3, 2), F(3, 4), F(3, 8)}


def _allowed(pos: F, v: F, bar: Bar) -> bool:
    """May a note value v start at in-bar position pos without hiding the beat?"""
    beat = bar.beat
    if pos + v > bar.length:
        return False
    plain = v * 2 / 3 if v in DOTTED else v
    last = pos + v - F(1, 64)
    if bar.compound:
        if v >= beat:
            return pos % beat == 0 and v % beat == 0
        return pos % min(plain, F(1, 2)) == 0 and pos // beat == last // beat
    if v >= beat:
        if pos % beat == 0:
            if v == beat * 3 / 2:  # dotted beat: only from a strong beat (any beat in 3/4)
                return bar.num == 3 or (pos / beat) % 2 == 0
            if bar.num == 4 and bar.den == 4 and 0 < pos < 2 < pos + v:
                return pos == 1 and v in (F(2), F(3))
            return True
        # off-beat note of one beat (eighth-quarter-eighth), inside a two-beat group
        return v == beat and pos % beat == beat / 2 and pos // (2 * beat) == last // (2 * beat)
    return pos % plain == 0 and pos // beat == last // beat


def split(pos: F, dur: F, bar: Bar) -> list[str]:
    """Split a duration starting at in-bar position pos into notatable LilyPond values."""
    if bar.den == 2:  # cut time is read like 4/4: the quarters stay visible
        bar = replace(bar, num=2 * bar.num, den=4)
    out = []
    while dur > 0:
        for v, text in VALUES:
            if v <= dur and _allowed(pos, v, bar):
                out.append(text)
                pos, dur = pos + v, dur - v
                break
        else:
            raise ValueError(f"cannot notate duration {dur} at position {pos}")
    return out


def _pitches(ps: tuple, tag: str | None = None) -> str:
    """One note or chord. With a tag every note head carries `data-n="<tag>-<k>"` in SVG output."""
    names = [p.ly() for p in ps]
    if tag:
        names = [f'\\tweak output-attributes #\'((data-n . "{tag}-{k}")) {name}' for k, name in enumerate(names)]
    return names[0] if len(names) == 1 else "<" + " ".join(names) + ">"


SHARPS = ["fis", "cis", "gis", "dis", "ais", "eis", "his"]
FLATS = ["b", "es", "as", "des", "ges", "ces", "fes"]


def black_keys(fifths: int) -> str:
    """The key signature spelled out in German note names, e.g. 'fis, cis'."""
    names = SHARPS[:fifths] if fifths > 0 else FLATS[:-fifths]
    return ", ".join(names) if names else "no sharps or flats"


def _reminder(text: str) -> str:
    return f'\\textMark \\markup \\bold \\box \\pad-markup #0.3 "{text}"'


def voice(song: Song, events: list[Event], line_every: int | None, fingers: dict | None = None,
          pages: set | None = None, probe: bool = False, ids: str | None = None, left: bool = False) -> str:
    """One hand as LilyPond. `pages` (bar indices that start a page) switches on the key reminders;
    `probe` labels every bar instead, to find out where LilyPond breaks the pages."""
    events = sorted(events, key=lambda e: e[0])
    fingers = fingers or {}
    tags = {e[0]: f"{ids}{n}" for n, e in enumerate(events)} if ids else {}
    lines = []
    prev_key = prev_time = None
    clef = "bass"
    for i, bar in enumerate(song.bars):
        tokens = []
        if pages is not None and i:
            tokens.append("\\pageBreak" if i in pages else "\\noPageBreak")
        if probe:
            tokens.append(_reminder(f"@{i}@"))
        elif pages is not None and ((i in pages and bar.key.fifths) or (bar.key != prev_key and (i or bar.key.fifths))):
            tokens.append(_reminder(black_keys(bar.key.fifths)))
        if bar.key != prev_key:
            tokens.append(bar.key.ly())
            prev_key = bar.key
        if (bar.num, bar.den) != prev_time:
            tokens.append(f"\\time {bar.num}/{bar.den}")
            prev_time = (bar.num, bar.den)
        t = bar.start + bar.lead
        if bar.lead:
            tokens.append(f"\\partial 4*{bar.length - bar.lead}")
        inside = [e for e in events if e[0] < bar.end and e[0] + e[1] > t]
        if left and inside:
            # a left hand taken from the original sometimes climbs far above its staff: read it in treble clef there
            keys = [p.midi for _, _, ps in inside for p in ps]
            wanted = "treble" if min(keys) >= 57 and sum(keys) / len(keys) >= 64 else "bass"
            if wanted != clef:
                tokens.append(f"\\clef {wanted}")
                clef = wanted
        if not inside and not bar.lead:
            tokens.append(f"R1*{bar.num}/{bar.den}")
        else:
            for onset, dur, ps in inside:
                start, end = max(onset, t), min(onset + dur, bar.end)
                if start > t:
                    tokens += ["r" + v for v in split(t - bar.start, start - t, bar)]
                parts = [_pitches(ps, tags.get(onset)) + v for v in split(start - bar.start, end - start, bar)]
                if start == onset:
                    parts[0] += fingers.get(onset, "")
                tokens.append("~ ".join(parts) + ("~" if onset + dur > bar.end else ""))
                t = end
            if t < bar.end:
                tokens += ["r" + v for v in split(t - bar.start, bar.end - t, bar)]
        last = i == len(song.bars) - 1
        end_mark = ' \\bar "|."' if last else " |"
        if line_every and bar.number and bar.number % line_every == 0 and not last:
            end_mark += " \\break"
        lines.append("  " + " ".join(tokens) + end_mark)
    return "\n".join(lines)


TEMPLATE = r"""\version "2.24.0"
\language "english"
#(set-global-staff-size %(size)s)

\paper {
  #(set-paper-size "a4")
  top-margin = 14\mm
  bottom-margin = 14\mm
  left-margin = 15\mm
  right-margin = 15\mm
  indent = 0
  markup-system-spacing.basic-distance = #22
  system-system-spacing.basic-distance = #%(system_gap)s
  ragged-last-bottom = ##t
  ragged-last = ##f
}

\header {
  title = "%(title)s"
  subtitle = "%(subtitle)s"
  composer = %(composer)s
  tagline = \markup \tiny \center-column { %(tagline)s }
}

rh = {
  \clef treble
%(rh)s
}

lh = {
  \clef bass
%(lh)s
}

\score {
  \new PianoStaff <<
    \new Staff = "rh" { %(tempo)s \rh }
%(sung)s
    \new Staff = "lh" \lh
  >>
  \layout {
    \context {
      \Score
      \override BarNumber.stencil = #(make-stencil-boxer 0.1 0.3 ly:text-interface::print)
      \override BarNumber.font-size = #-1
      \override BarNumber.padding = #1.5
      \override SpacingSpanner.common-shortest-duration = #(ly:make-moment 1/8)
      \override Fingering.font-size = #-3
      \override Fingering.staff-padding = #0.9
      \override TextMark.font-size = #-1
      \override TextMark.padding = #2
    }
  }
  \midi { }
}
"""


MARKS = {"(": "(", ")": ")", "stacc": "-.", "fermata": "\\fermata", "<": "\\<", ">": "\\>", "!": "\\!",
         "ped": "\\sustainOn", "ped-up": "\\sustainOff", "accent": "->", "ten": "--", "arp": "\\arpeggio"}
OTTAVA = {"8va": "\\ottava #1", "8vb": "\\ottava #-1", "loco": "\\ottava #0"}
VOICE_STYLE = ["\\voiceOne", "\\voiceTwo", "\\voiceThree", "\\voiceFour"]


def full_voice(song: Song, hand: str, v: int, tags: dict | None = None, pages: set | None = None,
               probe: bool = False) -> str:
    """One voice of a complete transcription, bar by bar, exactly as it is written in the .score."""
    voices = song.full[hand]
    items = voices[v]
    lines = []
    prev_key = prev_time = style = None
    at = 0  # next item of this voice
    for i, bar in enumerate(song.bars):
        tokens = []
        if v == 0:
            if hand == "r" and pages is not None and i:
                tokens.append("\\pageBreak" if i in pages else "\\noPageBreak")
            if hand == "r" and probe:
                tokens.append(_reminder(f"@{i}@"))
            elif hand == "r" and pages is not None and (
                    (i in pages and bar.key.fifths) or (bar.key != prev_key and (i or bar.key.fifths))):
                tokens.append(_reminder(black_keys(bar.key.fifths)))
            if bar.key != prev_key:
                tokens.append(bar.key.ly())
                prev_key = bar.key
            if (bar.num, bar.den) != prev_time:
                tokens.append(f"\\time {bar.num}/{bar.den}")
                prev_time = (bar.num, bar.den)
        if bar.lead:
            tokens.append(f"\\partial 4*{bar.length - bar.lead}")
        inside = []
        while at < len(items) and items[at].onset < bar.end:
            inside.append((at, items[at]))
            at += 1
        sounding_here = len(bar_voices := [w for w, other in enumerate(voices)
                                           if any(bar.start <= x.onset < bar.end and not x.hidden for x in other)])
        length = bar.length - bar.lead
        if not inside or all(item.hidden for _, item in inside):
            tokens.append(f"R4*{length}" if v == 0 and not sounding_here else f"s4*{length}")
        else:
            wanted = VOICE_STYLE[min(v, 3)] if sounding_here > 1 else "\\oneVoice"
            if wanted != style:
                tokens.append(wanted)
                style = wanted
            for index, item in inside:
                if item.clef:
                    tokens.append(f"\\clef {item.clef}")
                tokens.extend(OTTAVA[m] for m in item.marks if m in OTTAVA)
                if item.grace:
                    small = " ".join(_pitches(ps) + value for ps, value in item.grace)
                    tokens.append(f"\\grace {{ {small} }}")
                text = f"\\tuplet {item.tuplet[0]}/{item.tuplet[1]} {{ " if item.tuplet else ""
                if item.value == "bar":
                    text += f"R4*{length}"
                elif not item.pitches:
                    text += ("s" if item.hidden else "r") + item.value
                else:
                    names = []
                    for k, pitch in enumerate(item.pitches):
                        name = pitch.ly()
                        tag = tags.get((v, index, k)) if tags else None
                        if tag:
                            name = f'\\tweak output-attributes #\'((data-n . "{tag}")) {name}'
                        if item.ties[k] and not all(item.ties):
                            name += "~"
                        names.append(name)
                    text += (names[0] if len(names) == 1 else "<" + " ".join(names) + ">") + item.value
                    if all(item.ties):
                        text += "~"
                    text += "".join(MARKS.get(m, "\\" + m) for m in item.marks if m not in OTTAVA)
                tokens.append(text + " }" * item.closes)
        last = i == len(song.bars) - 1
        lines.append("  " + " ".join(tokens) + (' \\bar "|."' if last else " |"))
    return "\n".join(lines)


FULL_STAFF = r"""    \new Staff = "%(name)s" <<
%(voices)s
    >>"""


def to_lilypond_full(song: Song, *, subtitle: str, tagline: list[str], size: int, pages: set | None = None,
                     probe: bool = False, tags: dict | None = None, sung: str = "") -> str:
    """The complete transcription as a page: both hands with all their voices."""
    meta = song.meta
    tempo = ""
    if meta.get("tempo"):
        # the tempo of a song is quarter notes a minute; compound time counts dotted quarters
        unit, count = ("4.", round(float(meta["tempo"]) * 2 / 3)) if song.bars[0].compound else ("4", int(meta["tempo"]))
        mood = f'"{_esc(meta["mood"])}" ' if meta.get("mood") else ""
        tempo = f"\\tempo {mood}{unit} = {count}"
    staves = []
    for hand, name, clef in (("r", "rh", "treble"), ("l", "lh", "bass")):
        voices = []
        for v in range(len(song.full[hand])):
            body = full_voice(song, hand, v, (tags or {}).get(hand), pages, probe)
            lead = (f"\\clef {clef} " if v == 0 else "") + (f"{tempo} " if hand == "r" and v == 0 else "")
            voices.append(f"      \\new Voice {{ {lead}\n{body}\n      }}")
        staves.append(FULL_STAFF % {"name": name, "voices": "\n".join(voices)})
    if sung:
        staves.insert(1, sung)
    head, _, rest = TEMPLATE.partition("rh = {")
    layout = rest[rest.index("  \\layout {"):]
    return head % {
        "size": size, "system_gap": 14, "title": _esc(meta["title"]), "subtitle": _esc(subtitle),
        "composer": _composer(meta.get("composer", "")), "tagline": " ".join(f'"{_esc(line)}"' for line in tagline),
    } + "\\score {\n  \\new PianoStaff <<\n" + "\n".join(staves) + "\n  >>\n" + layout


def _composer(text: str) -> str:
    """A long credit would run off the page in large print."""
    return f'\\markup \\fontsize #{-3 if len(text) > 36 else 0} "{_esc(text)}"'


def _esc(text: str) -> str:
    return text.replace("\\", "").replace('"', "'")


def to_lilypond(song: Song, rh: list[Event], lh: list[Event], *, subtitle: str, tagline: list[str],
                size: int, line_every: int | None, fingered: bool = False, pages: set | None = None,
                probe: bool = False, ids: bool = False, sung: str = "") -> str:
    meta = song.meta
    tempo = ""
    if meta.get("tempo"):
        # the tempo of a song is quarter notes a minute; compound time counts dotted quarters
        unit, count = ("4.", round(float(meta["tempo"]) * 2 / 3)) if song.bars[0].compound else ("4", int(meta["tempo"]))
        mood = f'"{_esc(meta["mood"])}" ' if meta.get("mood") else ""
        tempo = f"\\tempo {mood}{unit} = {count}"
    return TEMPLATE % {
        "size": size,
        "system_gap": 16 if size >= 24 else 14,
        "title": _esc(meta["title"]),
        "subtitle": _esc(subtitle),
        "composer": _composer(meta.get("composer", "")),
        "tagline": " ".join(f'"{_esc(line)}"' for line in tagline),
        "tempo": tempo,
        "sung": sung,
        "rh": voice(song, rh, line_every, fingering.marks(song, rh, fingering.RH) if fingered else None, pages, probe,
                    "r" if ids else None),
        "lh": voice(song, lh, None, fingering.marks(song, lh, fingering.LH) if fingered else None,
                    ids="l" if ids else None, left=True),
    }


def page_starts(pdf: Path) -> set:
    """Bar indices that begin a page, read from the labels of a probe run."""
    import re
    text = subprocess.run(["pdftotext", str(pdf), "-"], capture_output=True, text=True, check=True).stdout
    starts = set()
    for page in text.split("\f"):
        found = [int(n) for n in re.findall(r"@(\d+)@", page)]
        if found:
            starts.add(min(found))
    return starts


def render(ly_path: Path, out_base: Path, png: bool = False, svg: bool = False) -> None:
    out_base.parent.mkdir(parents=True, exist_ok=True)
    cmd = ["lilypond", "-s", "-dno-point-and-click", "-o", str(out_base)]
    if svg:
        cmd += ["-dbackend=svg"]
    if png:
        cmd += ["--png", "-dresolution=110"]
    result = subprocess.run(cmd + [str(ly_path)], capture_output=True, text=True)
    if result.returncode != 0:
        raise RuntimeError(f"lilypond failed for {ly_path}:\n{result.stderr[-2000:]}")
