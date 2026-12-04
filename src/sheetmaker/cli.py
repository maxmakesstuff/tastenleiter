"""`sheet` command line: build arrangements, move up and down the ladder, prepare scans."""
from __future__ import annotations

import argparse
import datetime
import subprocess
import sys
from pathlib import Path

import yaml

from . import appdata, audio, engrave, importer, ladder, lefthand, lyrics, scan, simplify, skeleton

ROOT = Path(__file__).resolve().parents[2]
SONGS = ROOT / "songs"
OUTPUT = ROOT / "2_Output"
WORK = ROOT / "work"
PROFILE = ROOT / "profile.yaml"
VALUE_NAMES = {"1": "whole", "2": "half", "4": "quarter", "8": "eighth", "16": "sixteenth", "32": "thirty-second"}


def load_profile() -> dict:
    data = yaml.safe_load(PROFILE.read_text()) if PROFILE.exists() else {}
    data = data or {}
    data.setdefault("level", 4)
    data.setdefault("pins", {})
    data.setdefault("songs", {})
    data.setdefault("history", [])
    return data


def save_profile(profile: dict) -> None:
    PROFILE.write_text(yaml.safe_dump(profile, sort_keys=False, allow_unicode=True))


def song_path(slug: str) -> Path:
    path = SONGS / f"{slug}.song"
    if not path.exists():
        have = ", ".join(sorted(p.stem for p in SONGS.glob("*.song"))) or "none yet"
        sys.exit(f"No song '{slug}' in songs/ (have: {have})")
    return path


def level_for(profile: dict, slug: str) -> int:
    return int(profile["songs"].get(slug, {}).get("level", profile["level"]))


def arrange(song, dims: ladder.Dims):
    song = simplify.fold_range(simplify.choose_key(song, dims.key), dims.key)
    melody = simplify.simplify_rhythm(song, dims.rhythm)
    rh = simplify.add_harmony(song, melody, dims.rh)
    lh = lefthand.build(song, rh, dims.lh)
    return song, simplify.respell(song, rh, dims.key), simplify.respell(song, lh, dims.key)


def stats(rh, lh) -> str:
    def span(events):
        ps = [p for _, _, group in events for p in group]
        return f"{min(ps, key=lambda p: p.midi).name}-{max(ps, key=lambda p: p.midi).name}" if ps else "-"

    shortest = min((d for _, d, _ in rh + lh), default=1)
    accidentals = sum(1 for _, _, group in rh + lh for p in group if p.alter)
    return f"RH {span(rh)}, LH {span(lh)}, shortest note {shortest} quarter, {accidentals} altered notes"


def build(slug: str, level: int, profile: dict, *, preview: bool = False) -> Path:
    song = skeleton.load(song_path(slug))
    if preview:
        dims, subtitle = ladder.Dims(5, 4, 2, 0), "Skeleton preview - melody and bass as transcribed"
        size, per_line = 20, 4
    else:
        pins = {**profile["pins"], **profile["songs"].get(slug, {}).get("pins", {})}
        dims = ladder.dims_for(level).with_pins(pins)
        subtitle = f"Level {level}"
        size, per_line = ladder.staff_size(level), ladder.bars_per_line(level)
    arranged, rh, lh = arrange(song, dims)
    d = dims.describe()
    tagline = ["   |   ".join(d[:2]), "   |   ".join(d[2:])]
    page = dict(subtitle=subtitle, tagline=tagline, size=size, line_every=per_line)
    text = engrave.to_lilypond(arranged, rh, lh, **page)

    title = song.meta["title"]
    name = "preview" if preview else f"level-{level:02d}"
    ly_path = WORK / slug / f"{name}.ly"
    ly_path.parent.mkdir(parents=True, exist_ok=True)
    ly_path.write_text(text, encoding="utf-8")
    if preview:
        engrave.render(ly_path, WORK / slug / name, png=True)
        return WORK / slug
    out_base = OUTPUT / title / f"{title} - Level {level:02d}"
    # first run: every bar labelled, to learn where the pages break; then the real page with the
    # black-key reminders at exactly those bars
    probe = WORK / slug / f"{name}-probe"
    probe.with_suffix(".ly").write_text(engrave.to_lilypond(arranged, rh, lh, **page, fingered=True, probe=True), encoding="utf-8")
    engrave.render(probe.with_suffix(".ly"), probe)
    pages = engrave.page_starts(probe.with_suffix(".pdf"))
    ly_path.write_text(engrave.to_lilypond(arranged, rh, lh, **page, fingered=True, pages=pages), encoding="utf-8")
    engrave.render(ly_path, out_base)
    midi = out_base.with_suffix(".midi")
    if midi.exists():
        midi.rename(out_base.with_suffix(".mid"))
    bpm = float(song.meta.get("tempo") or 90)
    recording = audio.write(out_base, rh, lh, bpm, arranged)
    appdata.export(WORK, slug, level, arranged, rh, lh, bpm, page, pages)
    print(f"{title}, level {level}: {out_base.with_suffix('.pdf').relative_to(ROOT)}")
    for line in dims.describe():
        print(f"    {line}")
    print(f"    {stats(rh, lh)}")
    engine = "sampled grand piano" if audio.sampled() else "built-in synth; install fluidsynth and the piano samples for the real sound"
    print(f"    listen: {recording.relative_to(ROOT)} ({engine})")
    return out_base.with_suffix(".pdf")


def cmd_build(args) -> None:
    profile = load_profile()
    slugs = [args.song] if args.song else sorted(p.stem for p in SONGS.glob("*.song"))
    for slug in slugs:
        if args.all:
            levels = range(1, ladder.MAX_LEVEL + 1)
        else:
            levels = [args.level or level_for(profile, slug)]
        for level in levels:
            build(slug, level, profile)


def cmd_step(args) -> None:
    profile = load_profile()
    song_path(args.song)
    old = level_for(profile, args.song)
    new = max(1, min(ladder.MAX_LEVEL, old + args.direction * args.steps))
    if new == old:
        sys.exit(f"Already at level {old}, the {'top' if args.direction > 0 else 'bottom'} of the ladder.")
    # a step can change nothing for a particular song (e.g. no bar has more than two chords):
    # keep going until the page really differs
    song = skeleton.load(song_path(args.song))
    pins = {**profile["pins"], **profile["songs"].get(args.song, {}).get("pins", {})}
    page = lambda level: arrange(song, ladder.dims_for(level).with_pins(pins))[1:]
    while page(new) == page(old) and 1 <= new + args.direction <= ladder.MAX_LEVEL:
        print(f"Level {new} would look the same as level {old} for this song, going on to {new + args.direction}.")
        new += args.direction
    profile["songs"].setdefault(args.song, {})["level"] = new
    profile["history"].append({
        "date": datetime.date.today().isoformat(), "song": args.song, "from": old, "to": new,
        "note": args.note or ("too easy" if args.direction > 0 else "too hard"),
    })
    if args.direction > 0 and new > profile["level"] + 1:
        profile["level"] = new - 1  # new songs start one step below the best level reached
    save_profile(profile)
    before, after = ladder.dims_for(old), ladder.dims_for(new)
    for name in ladder.DIMS:
        if getattr(before, name) != getattr(after, name):
            print(f"Changed {name}: {ladder.DIMS[name][getattr(before, name)]}  ->  {ladder.DIMS[name][getattr(after, name)]}")
    build(args.song, new, profile)


def cmd_pin(args) -> None:
    profile = load_profile()
    target = profile["songs"].setdefault(args.song, {}).setdefault("pins", {}) if args.song else profile["pins"]
    name, _, value = args.setting.partition("=")
    if name not in ladder.DIMS:
        sys.exit(f"Unknown dimension '{name}' (have: {', '.join(ladder.DIMS)})")
    if value in ("", "off"):
        target.pop(name, None)
    else:
        target[name] = int(value)
    save_profile(profile)
    print(f"Pins now: {target or 'none'}")


def cmd_ladder(args) -> None:
    profile = load_profile()
    print(f"Default level for new songs: {profile['level']}\n")
    previous = None
    for i, dims in enumerate(ladder.LADDER, start=1):
        changed = [n for n in ladder.DIMS if previous and getattr(previous, n) != getattr(dims, n)]
        what = "; ".join(f"{n}: {ladder.DIMS[n][getattr(dims, n)]}" for n in (changed or ladder.DIMS))
        print(f"{i:>3}  {'+ ' if previous else ''}{what}")
        previous = dims


def cmd_list(args) -> None:
    profile = load_profile()
    for path in sorted(SONGS.glob("*.song")):
        song = skeleton.load(path)
        print(f"{path.stem:<28} level {level_for(profile, path.stem):>2}   {song.meta['title']} ({len(song.bars)} bars)")


def cmd_preview(args) -> None:
    profile = load_profile()
    folder = build(args.song, 0, profile, preview=True)
    for png in sorted(folder.glob("preview*.png")):
        print(png.relative_to(ROOT))


def cmd_pages(args) -> None:
    pdf = Path(args.pdf).resolve()
    out = WORK / "scans" / pdf.stem
    out.mkdir(parents=True, exist_ok=True)
    cmd = ["pdftoppm", "-r", str(args.dpi), "-png", "-f", str(args.first), "-l", str(args.last or args.first)]
    subprocess.run(cmd + [str(pdf), str(out / "page")], check=True)
    for png in sorted(out.glob("page-*.png")):
        print(png.relative_to(ROOT))


def cmd_import(args) -> None:
    pdf = Path(args.pdf).resolve()
    slug = args.slug
    target = SONGS / f"{slug}.song"
    if target.exists() and not args.force:
        sys.exit(f"songs/{slug}.song exists already; pass --force to overwrite it (add --reread to run recognition again)")
    folder = WORK / "omr" / slug
    raws = scan.extract_pages(pdf, args.first, args.last, folder)
    time = tuple(int(x) for x in args.time.split("/")) if args.time else None
    fifths = None
    measures = []
    read = []
    for number, raw in zip(range(args.first, args.last + 1), raws):
        page_dir = folder / f"page-{number:03d}"
        clean = folder / f"page-{number:03d}.png"
        files = sorted(page_dir.glob("*.mxl")) if page_dir.exists() and not args.reread else []
        if not files:
            print(f"Reading page {number} ...", flush=True)
            scan.clean_page(raw, clean)
            files = scan.recognize(clean, page_dir)
        read += files
        for path in files:
            found, time, fifths = importer.read_file(path, time, fifths)
            print(f"  page {number}: {len(found)} bars")
            measures += found
    if args.key:
        offset = importer.Key.parse(args.key).fifths - measures[0].fifths
        for m in measures:
            m.fifths += offset
    text, warnings = importer.to_song(
        measures, title=args.title or slug.replace("-", " ").title(), composer=args.composer or "",
        source=f"{pdf.name} pages {args.first}-{args.last}", tempo=args.tempo,
        minor=bool(args.key and args.key.endswith("m")))
    SONGS.mkdir(exist_ok=True)
    target.write_text(text, encoding="utf-8")
    skeleton.load(target)  # must parse
    print(f"Wrote songs/{slug}.song: {len(measures)} bars, {len(warnings)} to check")
    # the song text: Tesseract on the lyric lines if it is installed, else what the music reader caught
    text = lyrics.read_pdf(pdf, args.first, args.last, folder / "text")
    if not text and importer.read_lyrics(read).strip():
        text = lyrics.NOTE + importer.read_lyrics(read)
    if text:
        (SONGS / f"{slug}.lyrics.txt").write_text(text, encoding="utf-8")
        print(f"Wrote songs/{slug}.lyrics.txt: the sung text as read from the scan, {len(text.splitlines()) - 2} lines to proofread")


def cmd_app(args) -> None:
    from .app import server
    server.serve(args.port, share=args.share, open_browser=not args.no_browser)


def main() -> None:
    parser = argparse.ArgumentParser(prog="sheet", description=__doc__)
    sub = parser.add_subparsers(required=True)

    p = sub.add_parser("build", help="engrave a song at its current level into 2_Output")
    p.add_argument("song", nargs="?", help="song slug (default: every song)")
    p.add_argument("--level", type=int)
    p.add_argument("--all", action="store_true", help="build every level of the ladder")
    p.set_defaults(func=cmd_build)

    for name, direction in (("harder", 1), ("easier", -1)):
        p = sub.add_parser(name, help=f"move a song {name} on the ladder and rebuild")
        p.add_argument("song")
        p.add_argument("steps", nargs="?", type=int, default=1)
        p.add_argument("--note", help="what the player said, kept in the history")
        p.set_defaults(func=cmd_step, direction=direction)

    p = sub.add_parser("pin", help="fix one dimension, e.g. `sheet pin lh=2` or `sheet pin key=off --song x`")
    p.add_argument("setting")
    p.add_argument("--song")
    p.set_defaults(func=cmd_pin)

    sub.add_parser("ladder", help="show all levels").set_defaults(func=cmd_ladder)
    sub.add_parser("list", help="show songs and their levels").set_defaults(func=cmd_list)

    p = sub.add_parser("preview", help="render the raw skeleton to PNG for checking against the source")
    p.add_argument("song")
    p.set_defaults(func=cmd_preview)

    p = sub.add_parser("app", help="open Tastenleiter, the app, in the browser")
    p.add_argument("--port", type=int, default=8765)
    p.add_argument("--share", action="store_true", help="also serve the home network (iPad as a second screen)")
    p.add_argument("--no-browser", action="store_true")
    p.set_defaults(func=cmd_app)

    p = sub.add_parser("pages", help="render scan pages to PNG for reading")
    p.add_argument("pdf")
    p.add_argument("first", type=int)
    p.add_argument("last", type=int, nargs="?")
    p.add_argument("--dpi", type=int, default=200)
    p.set_defaults(func=cmd_pages)

    p = sub.add_parser("import", help="read scan pages (optical music recognition) into songs/<slug>.song")
    p.add_argument("pdf")
    p.add_argument("first", type=int)
    p.add_argument("last", type=int)
    p.add_argument("--slug", required=True)
    p.add_argument("--title")
    p.add_argument("--composer")
    p.add_argument("--tempo", type=int)
    p.add_argument("--time", help="time signature if the reader misses it, e.g. 4/4")
    p.add_argument("--key", help="override the key the reader found, e.g. G or Am")
    p.add_argument("--force", action="store_true", help="overwrite an existing skeleton")
    p.add_argument("--reread", action="store_true", help="run recognition again instead of using cached pages")
    p.set_defaults(func=cmd_import)

    args = parser.parse_args()
    try:
        args.func(args)
    except (skeleton.SongError, RuntimeError, ValueError) as e:
        sys.exit(str(e))
