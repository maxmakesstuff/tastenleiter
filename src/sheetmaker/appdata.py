"""What the app needs per level besides the PDF: SVG pages with addressable notes, the timing of
every note, and one recording per hand. Written into work/app/<slug>/level-NN/ by every build."""
from __future__ import annotations

import json
import shutil
from pathlib import Path

from . import audio, engrave


def folder(work: Path, slug: str, level: int) -> Path:
    return work / "app" / slug / f"level-{level:02d}"


def export(work: Path, slug: str, level: int, song, rh, lh, bpm: float, page: dict, pages: set) -> Path:
    out = folder(work, slug, level)
    if out.exists():
        shutil.rmtree(out)
    out.mkdir(parents=True)
    rh, lh = sorted(rh, key=lambda e: e[0]), sorted(lh, key=lambda e: e[0])

    # the same page as the PDF (page breaks pinned), every note head tagged r<event>-<k> / l<event>-<k>
    source = out / "page.ly"
    source.write_text(engrave.to_lilypond(song, rh, lh, **page, fingered=True, pages=pages, ids=True), encoding="utf-8")
    engrave.render(source, out / "page", svg=True)
    single = out / "page.svg"
    if single.exists():
        single.rename(out / "page-1.svg")
    for extra in list(out.glob("page*.midi")) + [source]:
        extra.unlink()
    count = len(list(out.glob("page-*.svg")))

    clock = audio._clock(song, bpm)
    events = []
    for hand, hand_events in (("r", rh), ("l", lh)):
        for n, (onset, dur, pitches) in enumerate(hand_events):
            bar = song.bar_at(onset)
            events.append({"id": f"{hand}{n}", "hand": hand, "t": float(onset), "d": float(dur),
                           "s": round(clock(onset), 4), "e": round(clock(onset + dur), 4),
                           "pitches": [p.midi for p in pitches], "bar": bar.number})
    events.sort(key=lambda e: (e["t"], e["hand"]))
    score = {
        "slug": slug, "level": level, "title": song.meta["title"], "bpm": bpm, "pages": count,
        "bars": [{"number": b.number, "start": float(b.start), "length": float(b.end - b.start),
                  "beat": float(b.beat), "s": round(clock(b.start), 4)} for b in song.bars],
        "seconds": round(clock(song.end), 4),
        "events": events,
    }
    (out / "score.json").write_text(json.dumps(score, separators=(",", ":")), encoding="utf-8")

    # one recording per hand, so the player can mute the other one
    for name, hands in (("rh", (rh, [])), ("lh", ([], lh))):
        audio.write(out / name, *hands, bpm, song, bitrate="96k")
    return out
