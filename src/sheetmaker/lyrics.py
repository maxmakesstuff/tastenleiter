"""Song text from a scan: the words printed under the vocal line, read with Tesseract.

Sheet music defeats ordinary text recognition (notes and beams turn into noise), so this goes in
two passes per page: a sparse pass finds where real words sit, then each of those lines is cut
out, enlarged and read on its own. Syllables split by hyphens are joined. The result is a draft
for the player to sing from, marked as not proofread.
"""
from __future__ import annotations

import json
import re
import shutil
import subprocess
from pathlib import Path

from PIL import Image

WORD = re.compile(r"[A-Za-z][A-Za-z'’]*[,.!?:;]?")
NOTE = "# Read from the scan by machine and not proofread yet.\n\n"


DICTIONARY = Path("/usr/share/dict/words")
_known: set[str] | None = None
# sung every day, but not in the old word list macOS ships
EVERYDAY = set("heard gonna wanna gotta didn't couldn't wouldn't shouldn't can't won't don't isn't wasn't ain't i've you've "
               "we've i'll you'll we'll he's she's it's let's that's there's everything's ev'ry ev'rything different arriving worries okay yeah whoa".split())
SHORT = set("a i o an as at be by do go he if in is it me my no of on or so to up us we all and are but can did for get had has her "
            "him his how let may new not now off one our out see she the too was way who why yet you".split())
LOOKALIKE = [("i", "l"), ("l", "i"), ("l", "t"), ("t", "l"), ("f", "t"), ("i", "t"), ("c", "e"), ("e", "c"), ("1", "l"), ("0", "o"), ("rn", "m"), ("tt", "ttl")]


def _real_words(words: list[str]) -> float:
    """Share of the words that are English (when the system has a word list; otherwise all count)."""
    global _known
    if _known is None:
        _known = {w.strip().lower() for w in DICTIONARY.read_text().splitlines()} if DICTIONARY.exists() else set()
    if not _known:
        return 1.0
    def known(word: str) -> bool:
        bare = re.sub(r"[^a-z']", "", word.lower().replace("’", "'"))
        stem = bare.split("'")[0]
        return bare in _known or bare in EVERYDAY or stem in _known or any(stem.endswith(end) and stem[: -len(end)] in _known for end in ("s", "ed", "ing", "es")) \
            or (stem.endswith("ies") and stem[:-3] + "y" in _known)
    return sum(known(w) for w in words) / len(words)


def available() -> bool:
    return bool(shutil.which("tesseract") or shutil.which("swiftc")) and bool(shutil.which("pdftoppm"))


def _tesseract(image: Path, *args: str) -> str:
    return subprocess.run(["tesseract", str(image), "-", *args], capture_output=True, text=True).stdout


def _bands(image: Path) -> list[int]:
    """Vertical positions of the lines that hold several confident words."""
    hits = []
    for row in _tesseract(image, "--psm", "11", "tsv").splitlines()[1:]:
        cells = row.split("\t")
        if len(cells) >= 12 and cells[10].replace(".", "").lstrip("-").isdigit() and float(cells[10]) > 40 \
                and len(cells[11]) >= 3 and WORD.fullmatch(cells[11]):
            hits.append(int(cells[7]) + int(cells[9]) // 2)
    bands: list[list[int]] = []
    for y in sorted(hits):
        if bands and y - bands[-1][-1] < 45:
            bands[-1].append(y)
        else:
            bands.append([y])
    return [sum(b) // len(b) for b in bands if len(b) >= 2]


def _clean(line: str) -> str:
    line = re.sub(r"[_~=—–]+", " ", line)
    line = re.sub(r"(?<=[A-Za-z])\s*-\s*(?=[a-z])", "", line)  # fa - mil - iar -> familiar
    tokens = line.split()
    words = [w for w in tokens if WORD.fullmatch(w) and (len(w.strip(",.!?:;")) > 1 or w.strip(",.!?:;") in ("I", "a", "A", "O"))]
    text = " ".join(words)
    # titles, credits and playing instructions are not sung; neither is a line that is mostly noise
    shouting = any(len(w) >= 4 and w.isupper() for w in words)  # names in credits, section labels
    if not words or len(words) < 0.6 * len(tokens) or shouting or _real_words(words) < 0.6 \
            or re.search(r"Music|Lyrics|Words by|Disney|Moderately|Slowly|Freely|[Tt]empo|Pedal|Copyright|Reserved", text):
        return ""
    return text


def read_page(image: Path, work: Path) -> list[str]:
    page = Image.open(image)
    lines = []
    for n, y in enumerate(_bands(image)):
        strip = page.crop((0, max(0, y - 60), page.width, min(page.height, y + 60)))
        strip = strip.resize((strip.width * 2, strip.height * 2), Image.LANCZOS)
        path = work / f"strip-{n}.png"
        strip.save(path)
        best = max((_clean(line) for line in _tesseract(path, "--psm", "6").splitlines()), key=len, default="")
        path.unlink()
        if len(best.split()) >= 2:
            lines.append(best)
    return lines


HELPER = Path(__file__).resolve().parents[2] / "work" / "ocr-helper"


def _vision() -> Path | None:
    """The Mac's own text recognition (`ocr.swift`, compiled on first use): far fewer wrong words."""
    source = Path(__file__).with_name("ocr.swift")
    if not shutil.which("swiftc"):
        return None
    if not HELPER.exists() or HELPER.stat().st_mtime < source.stat().st_mtime:
        HELPER.parent.mkdir(parents=True, exist_ok=True)
        if subprocess.run(["swiftc", "-O", "-o", str(HELPER), str(source)], capture_output=True).returncode:
            return None
    return HELPER


def best_boxes(boxes: list[dict]) -> list[dict]:
    """Every place of the page once: where readings overlap, the one with the most real words."""
    kept: list[dict] = []
    def worth(b):
        words = WORD.findall(b["text"])
        return (_real_words(words) * sum(map(len, words)) if words else 0) * b["sure"]
    for box in sorted(boxes, key=worth, reverse=True):
        over = lambda k: (min(k["x"] + k["w"], box["x"] + box["w"]) - max(k["x"], box["x"]) > 0.2 * min(k["w"], box["w"])
                          and abs(k["y"] + k["h"] / 2 - box["y"] - box["h"] / 2) < 0.6 * min(k["h"], box["h"]))
        if worth(box) > 0 and not any(over(k) for k in kept):
            kept.append(box)
    return kept


def _merge(boxes: list[dict]) -> list[str]:
    """The boxes of one page (a word may be in several of them) as lines of text, top to bottom."""
    kept = best_boxes(boxes)
    rows: list[list[dict]] = []
    for box in sorted(kept, key=lambda b: b["y"] + b["h"] / 2):
        middle = box["y"] + box["h"] / 2
        if rows and middle - rows[-1][-1]["y"] - rows[-1][-1]["h"] / 2 < 0.45 * box["h"]:
            rows[-1].append(box)
        else:
            rows.append([box])
    out = []
    for row in rows:
        text = " ".join(b["text"] for b in sorted(row, key=lambda b: b["x"]))
        text = re.sub(r"[_~=—–•*]+", " ", text)
        text = re.sub(r"(?<=[A-Za-z])\s*-[\s-]*(?=[a-z])", "", text)
        line = mend(_clean(re.sub(r"\b(cresc|dim|rit|Inst|lib|arr)\b\.?", " ", text)))
        if len(line.split()) >= 2:
            out.append(line)
    return out


def doubtful(text: str) -> list[str]:
    """Words of a text that are in no word list: where to look first when proofreading."""
    words = [w for line in text.splitlines() if not line.startswith("#") for w in (x.strip(",.!?:;") for x in WORD.findall(line))]
    return [w for w in dict.fromkeys(words) if not _real_words([w])]


def _repair(word: str) -> str:
    """A word in no word list, mended where there is exactly one way: a letter taken for a lookalike
    ('peopie'), or two words printed close together ('yourhand')."""
    bare = word.strip(",.!?:;")
    if len(bare) < 4 or _real_words([bare]):
        return word
    low = bare.lower()
    ways = {low[:i] + new + low[i + len(old):] for old, new in LOOKALIKE for i in range(len(low)) if low.startswith(old, i)}
    ways = {w for w in ways if w in _known}
    if not ways:
        fits = lambda part: part in SHORT if len(part) <= 3 else part in _known
        ways = {f"{low[:i]} {low[i:]}" for i in range(1, len(low)) if fits(low[:i]) and fits(low[i:])}
    if len(ways) != 1:
        return word
    mended = ways.pop()
    return word.replace(bare, mended[0].upper() + mended[1:] if bare[0].isupper() else mended)


def mend(line: str) -> str:
    """Joins the halves of torn words ('hap py') and repairs single ones. Without a word list nothing changes."""
    words = line.split()
    _real_words(words or ["a"])
    if not _known:
        return line
    out: list[str] = []
    for word in words:
        bare = lambda w: w.strip(",.!?:;").lower()
        if out and out[-1][-1].isalpha() and bare(out[-1] + word) in _known and word[0].islower() \
                and not (_real_words([out[-1]]) and _real_words([word])):
            out[-1] += word
        else:
            out.append(word)
    return " ".join(_repair(w) for w in out)


def _read_pages(images: list[Path], work: Path) -> list[list[str]]:
    helper = _vision()
    if helper:
        done = subprocess.run([str(helper), *map(str, images)], capture_output=True, text=True)
        pages = [json.loads(line) for line in done.stdout.splitlines()]
        if done.returncode == 0 and len(pages) == len(images):
            return [_merge(page) for page in pages]
    return [read_page(image, work) for image in images] if shutil.which("tesseract") else []


def read_pdf(pdf: Path, first: int, last: int, work: Path) -> str:
    """Song text of the given pages; an empty string when there is none (or no Tesseract)."""
    if not available():
        return ""
    work.mkdir(parents=True, exist_ok=True)
    subprocess.run(["pdftoppm", "-r", "300", "-gray", "-png", "-f", str(first), "-l", str(last), str(pdf), str(work / "text")], check=True)
    images = sorted(work.glob("text-*.png"))
    sections = ["\n".join(lines) for lines in _read_pages(images, work) if lines]
    for image in images:
        image.unlink()
    return NOTE + "\n\n".join(sections) + "\n" if sum(len(s.split()) for s in sections) >= 12 else ""
