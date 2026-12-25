"""Words under the notes from a scan: `songs/<slug>.sing`, made from where things stand on the page.

A syllable is printed below its note. The music reader's project files know the place of every note
head and bar line, the text recognition (`lyrics.py`) the place of every syllable. Two steps:

1. Which bar of the scan is a bar of the song? The skeleton may write repeats out, and the reader
   may have dropped bars, so bars are matched by the steps of the tune (cheapest path that prefers to
   go on to the next bar). The second time through a bar takes the second line of text.
2. In a bar the syllables go to the notes standing nearest above them, in order.
"""
from __future__ import annotations

import json
import re
import subprocess
import xml.etree.ElementTree as ET
import zipfile
from dataclasses import dataclass, field
from itertools import combinations
from pathlib import Path

import numpy as np
from PIL import Image

from . import lyrics

MIDDLE_LINE = {"TREBLE": 34, "BASS": 22, "ALTO": 28}  # B4, D3, C4 counted in steps from C0
NOT_SUNG = re.compile(r"(?i)^(cresc|dim|rit|rall|molto|poco|tempo|mf|mp|ff?|pp?|n\.?c|a|solo|with|pedal|d\.s|coda|al|fine)\.?$")
MARKING = re.compile(r"(?i)^(cresc|dim|rit|rall|mf|mp|n\.?c|d\.s|inst)\.?$")  # never a word of a song


@dataclass
class Syllable:
    text: str
    x: float          # its middle
    left: float
    right: float
    y: float
    goes_on: bool = False


@dataclass
class ScanBar:
    page: int
    left: float
    right: float
    heads: list = field(default_factory=list)   # (x, step) in the sung staff, top note of each column
    piano: list = field(default_factory=list)   # the same of the staff below: the tune while nobody sings
    lines: list = field(default_factory=list)   # lines of text below it, each a list of syllables


def _column_tops(heads: list) -> list:
    out: list = []
    for x, step in sorted(heads):
        if out and x - out[-1][0] < 14:
            out[-1] = (out[-1][0], max(step, out[-1][1]))
        else:
            out.append((x, step))
    return out


def _staves(project: Path) -> list[dict]:
    """Every staff of a page with its place, its bars and its note heads."""
    out = []
    with zipfile.ZipFile(project) as z:
        for name in sorted(n for n in z.namelist() if re.fullmatch(r"sheet#\d+/sheet#\d+\.xml", n)):
            for number, system in enumerate(ET.fromstring(z.read(name)).iter("system")):
                stacks = [(float(s.get("left")), float(s.get("right"))) for s in system.findall("stack")]
                clefs = {}
                for clef in system.iter("clef"):
                    clefs.setdefault(clef.get("staff"), clef.get("kind"))
                heads: dict = {}
                for head in system.iter("head"):
                    b = head.find("bounds")
                    if b is not None and head.get("staff") and head.get("pitch"):
                        step = MIDDLE_LINE.get(clefs.get(head.get("staff")) or "TREBLE", 34) - round(float(head.get("pitch")))
                        heads.setdefault(head.get("staff"), []).append((float(b.get("x")) + float(b.get("w")) / 2, step))
                staves = [s for s in system.iter("staff") if s.find("lines") is not None]
                for n, staff in enumerate(staves):
                    ys = [float(p.get("y")) for p in staff.find("lines").iter("point")]
                    if ys:
                        out.append({"top": min(ys), "bottom": max(ys), "bars": stacks, "clef": clefs.get(staff.get("id")),
                                    "heads": heads.get(staff.get("id"), []), "first": n == 0, "of": len(staves), "system": (name, number)})
    return sorted(out, key=lambda s: s["top"])


def _hyphen(page: np.ndarray, a: Syllable, b: Syllable, height: float) -> bool:
    """Is a short dash printed between two syllables of a line?"""
    x0, x1 = int(a.right) + 2, int(b.left) - 2
    y0, y1 = int(a.y - 0.25 * height), int(a.y + 0.35 * height)
    if x1 - x0 < 6:
        return False
    ink = page[y0:y1, x0:x1] < 128
    rows, columns = np.flatnonzero(ink.any(axis=1)), np.flatnonzero(ink.any(axis=0))
    if not len(rows) or not len(columns):
        return False
    runs = np.split(columns, np.flatnonzero(np.diff(columns) > 1) + 1)  # a longer line holds a syllable
    return rows[-1] - rows[0] <= 9 and max(map(len, runs)) in range(5, 25)


def _letters(page: np.ndarray, row: list[Syllable], heads: list) -> list[Syllable]:
    """A lone 'I' or 'a', which the text recognition passes over: a mark of that size on the line,
    below a sung note that has no syllable yet."""
    out = []
    y = float(np.median([s.y for s in row]))
    for x, _ in heads:
        if any(s.left - 14 < x < s.right + 14 for s in row):
            continue
        x0, x1 = int(x - 26), int(x + 26)
        x0 = max([x0] + [int(s.right) + 2 for s in row if s.right < x])
        x1 = min([x1] + [int(s.left) - 2 for s in row if s.left > x])
        ink = page[int(y - 17):int(y + 15), x0:x1] < 128
        columns = np.flatnonzero(ink.any(axis=0))
        runs = [r for r in np.split(columns, np.flatnonzero(np.diff(columns) > 1) + 1) if len(r) > 3]
        runs = [r for r in runs if r[0] > 0 and r[-1] < ink.shape[1] - 1]  # not the edge of a neighbour
        if len(runs) != 1:  # part of a longer syllable that was not read
            continue
        for run in runs:
            tall = np.flatnonzero(ink[:, run[0]:run[-1] + 1].any(axis=1))
            high, wide = tall[-1] - tall[0] + 1, len(run)
            letter = "I" if 19 <= high <= 29 and 5 <= wide <= 15 else "a" if 12 <= high <= 19 and 10 <= wide <= 21 else ""
            if letter:
                left = float(x0 + run[0])
                out.append(Syllable(letter, left + wide / 2, left, left + wide, y))
                break
    return out


def _pieces(boxes: list[dict]) -> list[dict]:
    """The best readings, and in their gaps what only another reading saw (a lone 'a' or 'I')."""
    kept = lyrics.best_boxes(boxes)
    taken = [(p["x"], p["x"] + p["w"], b["y"] + b["h"] / 2) for b in kept for p in b.get("parts", [])]
    extra = []
    for box in sorted(boxes, key=lambda b: -b["sure"]):
        middle = box["y"] + box["h"] / 2
        if box["sure"] < 0.5 or box["h"] > 60:
            continue
        for part in box.get("parts", []):
            left, right = part["x"], part["x"] + part["w"]
            if re.search("[A-Za-z]", part["text"]) and not any(
                    min(right, b) - max(left, a) > 3 and abs(y - middle) < 0.7 * box["h"] for a, b, y in taken):
                taken.append((left, right, middle))
                extra.append({**box, "text": part["text"], "x": left, "w": part["w"], "parts": [part]})
    return kept + extra


def _syllables(box: dict) -> list[Syllable]:
    out: list[Syllable] = []
    y = box["y"] + box["h"] / 2
    for part in box.get("parts", []):
        text, x, wide = re.sub(r"[_~=—–•*|]+", "", part["text"]), part["x"], part["w"]
        text = re.sub(r"\.{2,}|…|[\"“”]", "", text.replace("’", "'"))      # the line that holds a syllable, read as dots
        text = re.sub(r"^[^A-Za-z'(\-]+", "", text)
        if re.search("[a-z][A-Z]|^[A-Z]{2,}[.,]?$", text):   # 'yOU': the small print read as capitals
            text = text[:1] + text[1:].lower() if text[:1].isupper() and len(text) > 2 else text.lower()
        text = re.sub(r"[.,]{2,}$|/", ",", text)
        text = re.sub(r"([,.!?;])[a-z]{1,2}[.,]?$", r"\1", text)   # that line again, read as 'm' or 'n'
        if not re.search("[A-Za-z]", text):
            if "-" in text and out:
                out[-1].goes_on = True
            continue
        if text.startswith("-") and out:
            out[-1].goes_on = True
        pieces = [p for p in text.split("-") if p]
        share, at = wide / max(1, len(text)), text.index(pieces[0])
        for i, piece in enumerate(pieces):
            left = x + share * at
            right = left + share * len(piece)
            out.append(Syllable(piece, (left + right) / 2, left, right, y, i < len(pieces) - 1 or text.endswith("-")))
            at += len(piece) + 1
    return out


def _sung_only(row: list[Syllable]) -> list[Syllable]:
    """Without remarks in brackets ('(Instrumental ...', '... end solo)') and stray letters."""
    texts = [s.text for s in row]
    opened = next((i for i, w in enumerate(texts) if "(" in w), None)
    closed = next((i for i, w in enumerate(texts) if ")" in w), None)
    if opened is not None or closed is not None:
        first = opened if opened is not None and (closed is None or opened <= closed) else 0
        last = closed if closed is not None and closed >= first else len(row) - 1
        row = row[:first] + row[last + 1:]
    out = []
    for i, s in enumerate(row):
        bare = re.sub(r"[^A-Za-z]", "", s.text)
        inside = s.goes_on or (out and out[-1].goes_on)
        if len(bare) == 1 and bare not in "aAIoO" and not inside:
            continue
        out.append(s)
    return out


def _cuts(parts: list[str]) -> list[int]:
    """After which syllables a new word starts although a dash was seen (it was the line that holds the
    syllable before): the fewest cuts that leave nothing but real words, if the whole is none."""
    real = lambda words: all(lyrics._real_words([w.strip(",.!?:;")]) and (len(w.strip(",.!?:;")) > 3 or w.strip(",.!?:;").lower() in lyrics.SHORT)
                             for w in words)
    if len(parts) < 2 or lyrics._real_words(["".join(parts).strip(",.!?:;")]):
        return []
    for count in range(1, len(parts)):
        for cuts in combinations(range(len(parts) - 1), count):
            edges = [0, *(c + 1 for c in cuts), len(parts)]
            if real(["".join(parts[a:b]) for a, b in zip(edges, edges[1:])]):
                return list(cuts)
    return []


def _repair(row: list[Syllable]) -> None:
    """Mends a misread letter where the whole word shows what was meant ('nee-die' -> 'nee-dle')."""
    i = 0
    while i < len(row):
        j = i
        while j < len(row) - 1 and row[j].goes_on:
            j += 1
        word = "".join(s.text for s in row[i:j + 1])
        for k in _cuts([s.text for s in row[i:j + 1]]):
            row[i + k].goes_on = False
        mended = lyrics._repair(word)
        if len(mended) == len(word) and " " not in mended:
            for s in row[i:j + 1]:
                s.text, mended = mended[:len(s.text)], mended[len(s.text):]
        i = j + 1


def read_page(number: int, project: Path, image: Path, boxes: list[dict]) -> list[ScanBar]:
    """The bars of a page that have a sung staff, with the lines of text below them."""
    staves = _staves(project)
    picture = np.array(Image.open(image).convert("L"))
    lines: dict[int, list[list[Syllable]]] = {}
    for box in sorted(_pieces(boxes), key=lambda b: b["y"] + b["h"] / 2):
        middle = box["y"] + box["h"] / 2
        above = [n for n, s in enumerate(staves) if s["bottom"] < middle]
        if not above:
            continue
        n = above[-1]
        staff = staves[n]
        found = [s for s in _syllables(box) if not MARKING.match(s.text)]
        if not found or staff["clef"] == "BASS" or middle - staff["bottom"] > 190 or box["h"] > 70:
            continue
        rows = lines.setdefault(n, [])
        if rows and abs(rows[-1][0].y - middle) < 0.45 * box["h"]:
            rows[-1] += found
        else:
            rows.append(found)
    texts: dict[int, list] = {}
    for n, staff in enumerate(staves):
        texts[n] = []
        for row in lines.get(n, []):
            row = _sung_only(sorted(row, key=lambda s: s.x))
            words = "".join(s.text + ("" if s.goes_on else " ") for s in row).split()
            if not row or lyrics._real_words(words) < 0.4 or all(NOT_SUNG.match(w) for w in words) \
                    or (len(words) == 1 and len(words[0]) < 3 and not staff["heads"]):
                continue
            row = sorted(row + _letters(picture, row, _column_tops(staff["heads"])), key=lambda s: s.x)
            for a, b in zip(row, row[1:]):
                a.goes_on = a.goes_on or _hyphen(picture, a, b, 30)
                if a.text.endswith(".") and b.text[0].islower():  # the start of a holding line, not a full stop
                    a.text = a.text[:-1]
            _repair(row)
            texts[n].append(row)
    # the sung staff of a system is the one with the most words below it (a smudge read as a word must
    # not make a second one of the piano's), without words the first of three
    out = []
    size = lambda n: sum(map(len, texts[n]))
    for n, staff in enumerate(staves):
        system = [k for k in range(len(staves)) if staves[k]["system"] == staff["system"]]
        most = max(system, key=size)
        if n != most if size(most) else not (staff["first"] and staff["of"] >= 3):
            continue
        tops, rows = _column_tops(staff["heads"]), texts[n]
        below = staves[n + 1] if n + 1 < len(staves) and staves[n + 1]["clef"] != "BASS" and staves[n + 1]["bars"] == staff["bars"] else None
        under = _column_tops(below["heads"]) if below else []
        for left, right in staff["bars"]:
            inside = [[s for s in row if left - 12 <= s.x < right - 12] for row in rows]
            out.append(ScanBar(number, left, right, [h for h in tops if left <= h[0] < right],
                               [h for h in under if left <= h[0] < right], [r for r in inside if r]))
    return out


# ---------------------------------------------------------------- which bar is which

def _pairs(a: list, b: list) -> tuple[float, list]:
    """Cheapest way to match two rows of steps: (cost, pairs of places)."""
    cost = [[0.0] * (len(b) + 1) for _ in range(len(a) + 1)]
    for i in range(len(a) + 1):
        for j in range(len(b) + 1):
            if i or j:
                cost[i][j] = min(cost[i - 1][j] + 1 if i else 99, cost[i][j - 1] + 1 if j else 99,
                                 cost[i - 1][j - 1] + _off(a[i - 1], b[j - 1]) if i and j else 99)
    pairs, i, j = [], len(a), len(b)
    while i and j:
        if abs(cost[i][j] - cost[i - 1][j - 1] - _off(a[i - 1], b[j - 1])) < 1e-9:
            pairs.append((i - 1, j - 1))
            i, j = i - 1, j - 1
        elif abs(cost[i][j] - cost[i - 1][j] - 1) < 1e-9:
            i -= 1
        else:
            j -= 1
    return cost[-1][-1], pairs[::-1]


def _off(a: int, b: int) -> float:
    return 0.0 if a == b else 0.2 if (a - b) % 7 == 0 else 1.2


def match_bars(song_bars: list[list], scan: list[ScanBar]) -> list[int]:
    """For every bar of the song the bar of the scan it was read from."""
    far, n = 3.0, len(scan)
    steps = [[[h[1] for h in s.heads], [h[1] for h in s.piano]] for s in scan]

    def differs(tune, sung, played):
        def share(a):
            return _pairs(tune, a)[0] / max(1, len(tune), len(a)) * 2
        if not tune:
            return 0.0 if not sung else 1.0
        return min([share(a) + extra for a, extra in ((sung, 0.0), (played, 0.1 if not sung else 0.4)) if a], default=1.6)
    best = np.zeros(n)
    back = []
    for b, tune in enumerate(song_bars):
        here = np.array([differs(tune, *s) for s in steps])
        if b == 0:
            best = here + 0.02 * np.arange(n)
            continue
        jump = best.argmin()
        came = np.full(n, jump)
        cost = np.full(n, best[jump] + far)
        for step, extra in ((1, 0.0), (2, 1.2), (0, 1.5), (3, 1.8)):
            moved = np.concatenate([np.full(step, 1e9), best[: n - step] if step else best]) + extra
            came = np.where(moved < cost, np.arange(n) - step, came)
            cost = np.minimum(moved, cost)
        back.append(came)
        best = cost + here
    path = [int(best.argmin())]
    for came in reversed(back):
        path.append(int(came[path[-1]]))
    return path[::-1]


# ---------------------------------------------------------------- syllables to notes

def place(notes: list, bar: ScanBar, row: list[Syllable]) -> list[list[Syllable]]:
    """For every note (time as a share of the bar, step) the syllables that belong to it."""
    if not notes:
        return []
    if not row:
        return [[] for _ in notes]
    known: dict[int, float] = {}
    for heads in (bar.piano, bar.heads):  # the sung staff has the last word
        found = {i: heads[j][0] for i, j in _pairs([s for _, s in notes], [h[1] for h in heads])[1] if _off(notes[i][1], heads[j][1]) < 1}
        merged = {**known, **found}
        places = [merged[i] for i in sorted(merged)]
        known = merged if places == sorted(places) else found or known
    first = min([h[0] for h in bar.heads + bar.piano], default=bar.left + 40)
    marks = sorted({(notes[i][0], x) for i, x in known.items()} | {(1.0, bar.right)} | (set() if 0 in known else {(0.0, first)}))
    at = [known.get(i, float(np.interp(share, [m[0] for m in marks], [m[1] for m in marks]))) for i, (share, _) in enumerate(notes)]
    out: list[list[Syllable]] = [[] for _ in notes]
    row = list(row)
    while len(row) > len(notes):  # more syllables than notes: the two closest share one
        i = min(range(len(row) - 1), key=lambda k: row[k + 1].x - row[k].x)
        a, b = row[i], row[i + 1]
        row[i:i + 2] = [Syllable(a.text + ("" if a.goes_on else "~") + b.text, a.x, a.left, b.right, a.y, b.goes_on)]
    m, n = len(row), len(notes)
    cost = np.full((m + 1, n + 1), 1e9)
    cost[0, :] = 0
    for i in range(1, m + 1):
        for j in range(i, n + 1):
            cost[i, j] = min(cost[i, j - 1], cost[i - 1, j - 1] + abs(row[i - 1].x - at[j - 1]))
    i, j = m, n
    while i:
        if j > i and cost[i, j] == cost[i, j - 1]:
            j -= 1
        else:
            out[j - 1] = [row[i - 1]]
            i, j = i - 1, j - 1
    return out


def text(song, scan: list[ScanBar]) -> tuple[str, dict]:
    """The `.sing` text for a song, and how well it went."""
    bars = []
    for bar in song.bars:
        mine = [n for n in song.notes if bar.start <= n.onset < bar.end]
        bars.append([(float((n.onset - bar.start) / (bar.end - bar.start)), n.pitch.octave * 7 + n.pitch.step) for n in mine])
    path = match_bars([[s for _, s in b] for b in bars], scan)
    seen: dict[int, int] = {}
    out, sung = [], False
    facts = {"notes": 0, "words": 0, "shared": 0, "unused": 0, "jumps": sum(b != a + 1 for a, b in zip(path, path[1:]))}
    for notes, k in zip(bars, path):
        bar, visit = scan[k], seen.get(k, 0)
        seen[k] = visit + 1
        steps, voice = [s for _, s in notes], [h[1] for h in bar.heads]
        shared = sum(_off(steps[i], voice[j]) < 1 for i, j in _pairs(steps, voice)[1])
        if voice and shared < 0.5 * len(voice):
            row = []  # the piano plays here what is sung elsewhere, or another tune
            facts["other"] = facts.get("other", 0) + 1
            seen[k] = visit
        else:
            row = bar.lines[min(visit, len(bar.lines) - 1)] if bar.lines else []
        if not notes:
            facts["unused"] += len(row)
            continue
        tokens = ""
        for found in place(notes, bar, row):
            facts["notes"] += 1
            if found:
                word = found[0].text.replace("|", "").replace("_", "")
                facts["words"] += 1
                facts["shared"] += "~" in word
                tokens += word + ("-" if found[0].goes_on else " ")
                sung = True
            else:
                held = sung and bar.heads and (row or not bar.lines)
                tokens += ("_-" if tokens.endswith("-") else "_ ") if held else ". "
                sung = bool(held)
        out.append(tokens.strip())
    facts["read"] = sum(len(r) for b in scan for r in b.lines)
    facts["never"] = sum(len(r) for k, b in enumerate(scan) for r in b.lines[seen.get(k, 0):])
    return " |\n".join(out) + " |\n", facts


def read_scan(folders: list[Path]) -> list[ScanBar]:
    """All bars of a song's scan pages, as kept in `work/omr` by the import."""
    helper = lyrics._vision()
    if not helper:
        raise RuntimeError("Reading syllables from a scan needs a Mac with the Xcode command line tools")
    pages = sorted((int(p.stem[5:]), p) for f in folders for p in f.glob("page-*") if p.is_dir())
    todo = [p.with_suffix(".png") for _, p in pages if not p.with_suffix(".words.json").exists()]
    if todo:
        done = subprocess.run([str(helper), "--close", *map(str, todo)], capture_output=True, text=True, check=True).stdout.splitlines()
        for image, line in zip(todo, done):
            image.with_suffix(".words.json").write_text(line, encoding="utf-8")
    out = []
    for number, folder in pages:
        for project in sorted(folder.glob("*.omr")):
            out += read_page(number, project, folder.with_suffix(".png"), json.loads(folder.with_suffix(".words.json").read_text()))
    return out
