"""Scan intake: clean scanned pages and run Audiveris (optical music recognition) on them."""
from __future__ import annotations

import subprocess
from pathlib import Path

import numpy as np
from PIL import Image

AUDIVERIS = Path("/Applications/Audiveris.app/Contents/MacOS/Audiveris")
MARGIN = 80
MIN_INTERLINE = 18
TARGET_INTERLINE = 20
MAX_PIXELS = 18_000_000  # leaves room for the margin below the reader's 20 million limit


def extract_pages(pdf: Path, first: int, last: int, out: Path) -> list[Path]:
    """Pull the original scan images out of the PDF (no resampling)."""
    out.mkdir(parents=True, exist_ok=True)
    for old in out.glob("raw-*.png"):
        old.unlink()
    subprocess.run(["pdfimages", "-png", "-f", str(first), "-l", str(last), str(pdf), str(out / "raw")], check=True)
    return sorted(out.glob("raw-*.png"))


def staff_left_edge(black: np.ndarray) -> int | None:
    """x where the staves begin: leftmost start of the long horizontal runs (staff lines)."""
    height, width = black.shape
    starts = []
    for y in range(height):
        row = black[y]
        if row.sum() < width * 0.5:
            continue
        xs = np.flatnonzero(row)
        # longest run of black, tolerating small gaps
        gaps = np.flatnonzero(np.diff(xs) > 6)
        bounds = np.concatenate(([0], gaps + 1, [len(xs)]))
        runs = [(xs[bounds[i]], xs[bounds[i + 1] - 1]) for i in range(len(bounds) - 1)]
        a, b = max(runs, key=lambda r: r[1] - r[0])
        if b - a > width * 0.5:
            starts.append(int(a))
    return min(starts) if starts else None


def staff_interline(black: np.ndarray) -> int | None:
    """Most common distance between neighbouring staff lines, in pixels."""
    width = black.shape[1]
    rows = np.flatnonzero(black.sum(axis=1) > width * 0.5)
    if len(rows) < 5:
        return None
    lines = rows[np.concatenate(([True], np.diff(rows) > 1))]  # first row of each line
    gaps = np.diff(lines)
    gaps = gaps[gaps < 60]
    return int(np.bincount(gaps).argmax()) if len(gaps) else None


def clean_page(src: Path, dst: Path) -> None:
    """Remove the binding shadow left of the staves and add a white margin.

    The shadow touches the braces and makes the reader merge systems. Braces left of the
    outermost staff edge go too; the staves stay connected by their barlines.
    """
    image = Image.open(src).convert("L")
    interline = staff_interline(np.array(image) < 128)
    if interline and interline < MIN_INTERLINE:  # the reader wants about 20 px between staff lines
        limit = (MAX_PIXELS / (image.width * image.height)) ** 0.5  # and refuses images over 20 megapixels
        factor = min(TARGET_INTERLINE / interline, limit)
        image = image.resize((round(image.width * factor), round(image.height * factor)), Image.LANCZOS)
    gray = np.array(image)
    black = gray < 128
    left = staff_left_edge(black)
    if left is not None:
        gray[:, : max(0, left - 3)] = 255
    height, width = gray.shape
    canvas = np.full((height + 2 * MARGIN, width + 2 * MARGIN), 255, dtype=np.uint8)
    canvas[MARGIN:MARGIN + height, MARGIN:MARGIN + width] = gray
    Image.fromarray(canvas).save(dst)


def recognize(image: Path, out: Path) -> list[Path]:
    """Run Audiveris on one page image; returns the exported MusicXML files in order."""
    if not AUDIVERIS.exists():
        raise RuntimeError("Audiveris is not installed in /Applications (see CLAUDE.md, Scan intake)")
    out.mkdir(parents=True, exist_ok=True)
    for old in out.glob("*.mxl"):
        old.unlink()
    log = out / "audiveris.log"
    with log.open("w") as handle:
        subprocess.run([str(AUDIVERIS), "-batch", "-transcribe", "-export",
                        "-constant", "org.audiveris.omr.sheet.ProcessingSwitches.chordNames=true",
                        "-output", str(out), "--", str(image)],
                       stdout=handle, stderr=subprocess.STDOUT)
    files = sorted(out.glob("*.mxl"))
    if not files:
        raise RuntimeError(f"Audiveris produced no MusicXML for {image.name}; see {log}")
    return files
