"""Song text from a scan: the words printed under the vocal line, read with Tesseract.

Sheet music defeats ordinary text recognition (notes and beams turn into noise), so this goes in
two passes per page: a sparse pass finds where real words sit, then each of those lines is cut
out, enlarged and read on its own. Syllables split by hyphens are joined. The result is a draft
for the player to sing from, marked as not proofread.
"""
from __future__ import annotations

import re
import shutil
import subprocess
from pathlib import Path

from PIL import Image

WORD = re.compile(r"[A-Za-z][A-Za-z'’]*[,.!?:;]?")
NOTE = "# Read from the scan by machine and not proofread yet.\n\n"


DICTIONARY = Path("/usr/share/dict/words")
_known: set[str] | None = None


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
        return bare in _known or stem in _known or any(stem.endswith(end) and stem[: -len(end)] in _known for end in ("s", "ed", "ing", "es"))
    return sum(known(w) for w in words) / len(words)


def available() -> bool:
    return bool(shutil.which("tesseract")) and bool(shutil.which("pdftoppm"))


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
            or re.search(r"Music|Lyrics|Words by|Pedal|Copyright|Reserved", text):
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


def read_pdf(pdf: Path, first: int, last: int, work: Path) -> str:
    """Song text of the given pages; an empty string when there is none (or no Tesseract)."""
    if not available():
        return ""
    work.mkdir(parents=True, exist_ok=True)
    subprocess.run(["pdftoppm", "-r", "300", "-gray", "-png", "-f", str(first), "-l", str(last), str(pdf), str(work / "text")], check=True)
    sections = []
    for image in sorted(work.glob("text-*.png")):
        lines = read_page(image, work)
        image.unlink()
        if lines:
            sections.append("\n".join(lines))
    return NOTE + "\n\n".join(sections) + "\n" if sum(len(s.split()) for s in sections) >= 12 else ""
