"""What the app needs per level besides the PDF: SVG pages with addressable notes, the timing of
every note, and one recording per hand. Written into work/app/<slug>/level-NN/ by every build."""
from __future__ import annotations

import json
import shutil
from pathlib import Path

from . import audio, engrave


def folder(work: Path, slug: str, level: int, version: str = "simple") -> Path:
    """Where a level lives. The arranged ladder has its own folder; the original (above the
    ladder) belongs to both."""
    if version == "arranged" and level <= 19:
        return work / "app" / slug / "arranged" / f"level-{level:02d}"
    return work / "app" / slug / f"level-{level:02d}"


def export_original(work: Path, slug: str, level: int, song, bpm: float, page: dict, pages: set, texts: dict | None = None) -> Path:
    """The complete transcription for the app: the follower gets, per hand, the notes that start
    together; the recordings keep every note's own length."""
    from . import fullscore
    steps = {hand: fullscore.steps(song, hand) for hand in ("r", "l")}
    text = engrave.to_lilypond_full(song, **page, pages=pages, tags={h: steps[h][1] for h in steps})
    sound = (fullscore.played(song, "r"), fullscore.played(song, "l"))
    from . import explain, words
    about = {lang: explain.about_original(song, steps["r"][0], steps["l"][0], lang) for lang in words.LANGS}
    return _write(work, slug, level, "simple", song, steps["r"][0], steps["l"][0], bpm, text, sound, about, texts)


def export(work: Path, slug: str, level: int, song, rh, lh, bpm: float, page: dict, pages: set,
           version: str = "simple", about: dict | None = None, texts: dict | None = None) -> Path:
    rh, lh = sorted(rh, key=lambda e: e[0]), sorted(lh, key=lambda e: e[0])
    # the same page as the PDF (page breaks pinned), every note head tagged r<event>-<k> / l<event>-<k>
    text = engrave.to_lilypond(song, rh, lh, **page, fingered=True, pages=pages, ids=True)
    return _write(work, slug, level, version, song, rh, lh, bpm, text, (rh, lh), about, texts)


def export_sung(folder: Path, pdf: Path, draw) -> None:
    """The same level once more with the words under the notes (`sing.py`): pages for the app next to
    the plain ones, and a PDF to print. `draw(pages=..., probe=..., ids=...)` gives the LilyPond text;
    the words take room, so this version finds its own page breaks."""
    here = folder / "sung"
    shutil.rmtree(here, ignore_errors=True)
    here.mkdir(parents=True)
    source = here / "sung.ly"
    source.write_text(draw(probe=True), encoding="utf-8")
    engrave.render(source, here / "probe")
    source.write_text(draw(pages=(pages := engrave.page_starts(here / "probe.pdf"))), encoding="utf-8")
    engrave.render(source, here / "paper")
    source.write_text(draw(pages=pages, ids=True), encoding="utf-8")
    engrave.render(source, here / "sung", svg=True)
    if (here / "sung.svg").exists():
        (here / "sung.svg").rename(here / "sung-1.svg")
    for old in folder.glob("sung-*.svg"):
        old.unlink()
    drawn = sorted(here.glob("sung-*.svg"))
    for page in drawn:
        page.rename(folder / page.name)
    shutil.move(here / "paper.pdf", pdf)
    shutil.rmtree(here)
    target = folder / "score.json"
    score = json.loads(target.read_text(encoding="utf-8"))
    score["sung"] = len(drawn)
    target.write_text(json.dumps(score, separators=(",", ":")), encoding="utf-8")


def export_chords(out: Path, song, rh, lh, legend: list, bpm: float, draw) -> None:
    """The chord view in one key (`chords.py`): pages and PDFs per language, the timing, recordings.
    `draw(lang, pages=..., probe=...)` gives the LilyPond text."""
    from . import words
    shutil.rmtree(out, ignore_errors=True)
    out.mkdir(parents=True)
    source = out / "draw.ly"
    source.write_text(draw("en", probe=True), encoding="utf-8")
    engrave.render(source, out / "probe")
    pages = engrave.page_starts(out / "probe.pdf")
    for lang in words.LANGS:
        source.write_text(draw(lang, pages=pages), encoding="utf-8")
        engrave.render(source, out / f"sheet-{lang}")
        engrave.render(source, out / f"page-{lang}", svg=True)
        if (out / f"page-{lang}.svg").exists():
            (out / f"page-{lang}.svg").rename(out / f"page-{lang}-1.svg")
    for extra in [source, out / "probe.pdf", *out.glob("*.midi")]:
        extra.unlink()
    for name, hands in (("full", (rh, lh)), ("rh", (rh, [])), ("lh", ([], lh))):
        audio.write(out / name, *hands, bpm, song, bitrate="96k")
    score = _score(song, rh, lh, bpm)
    score.update(title=song.meta["title"], pages=len(list(out.glob("page-en-*.svg"))), chords=legend, key=song.bars[0].key.name)
    (out / "score.json").write_text(json.dumps(score, separators=(",", ":")), encoding="utf-8")


def _score(song, rh, lh, bpm: float) -> dict:
    """When every bar and every note comes, in quarter notes and in seconds of the recording."""
    clock = audio._clock(song, bpm)
    events = []
    for hand, hand_events in (("r", rh), ("l", lh)):
        for n, (onset, dur, pitches) in enumerate(hand_events):
            bar = song.bar_at(onset)
            events.append({"id": f"{hand}{n}", "hand": hand, "t": float(onset), "d": float(dur),
                           "s": round(clock(onset), 4), "e": round(clock(onset + dur), 4),
                           "pitches": [p.midi for p in pitches], "bar": bar.number})
    events.sort(key=lambda e: (e["t"], e["hand"]))
    return {"bpm": bpm,
            "bars": [{"number": b.number, "start": float(b.start), "length": float(b.end - b.start),
                      "beat": float(b.beat), "s": round(clock(b.start), 4)} for b in song.bars],
            "seconds": round(clock(song.end), 4), "events": events}


def _write(work: Path, slug: str, level: int, version: str, song, rh, lh, bpm: float, text: str, sound: tuple,
           about: dict | None = None, texts: dict | None = None) -> Path:
    out = folder(work, slug, level, version)
    if out.exists():
        shutil.rmtree(out)
    out.mkdir(parents=True)
    source = out / "page.ly"
    source.write_text(text, encoding="utf-8")
    engrave.render(source, out / "page", svg=True)
    single = out / "page.svg"
    if single.exists():
        single.rename(out / "page-1.svg")
    for extra in list(out.glob("page*.midi")) + [source]:
        extra.unlink()
    count = len(list(out.glob("page-*.svg")))

    score = {
        "slug": slug, "level": level, "version": version, "title": song.meta["title"], "pages": count,
        **_score(song, rh, lh, bpm),
        "about": about or {},   # per language: the explanation of this level as headed paragraphs
        "print": texts or {},   # per language: the words printed on the page, so the app can show them in the other one
    }
    (out / "score.json").write_text(json.dumps(score, separators=(",", ":")), encoding="utf-8")

    # one recording per hand, so the player can mute the other one
    for name, hands in (("rh", (sound[0], [])), ("lh", ([], sound[1]))):
        audio.write(out / name, *hands, bpm, song, bitrate="96k")
    return out
