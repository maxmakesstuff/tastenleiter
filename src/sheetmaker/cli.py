"""`sheet` command line: build arrangements, move up and down the ladder, prepare scans."""
from __future__ import annotations

import argparse
import datetime
import functools
import shutil
import subprocess
import sys
from pathlib import Path

import yaml

from . import appdata, audio, chords, engrave, explain, fullimport, fullscore, importer, ladder, lefthand, lyrics, reduce, scan, simplify, sing, skeleton, underlay, words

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


def language(profile: dict) -> str:
    """The language of the printed pages and the app (profile.yaml `language`, German unless set)."""
    chosen = profile.get("language")
    return chosen if chosen in words.LANGS else words.DEFAULT


def page_texts(level: int, version: str, dims: ladder.Dims | None) -> dict:
    """What a page says in words, per language: the line under the title and the footer lines."""
    out = {}
    for lang in words.LANGS:
        if dims is None:
            out[lang] = [words.page_words(None, version, lang), words.tr("the piece as written: both hands complete", lang)]
        else:
            d = dims.describe(version, lang)
            out[lang] = [words.page_words(level, version, lang), "   |   ".join(d[:2]), "   |   ".join(d[2:])]
    return out


VERSIONS = ("simple", "arranged")
ORIGINAL = ladder.MAX_LEVEL + 1  # the level above the ladder: the piece as written


def slugs() -> list[str]:
    return sorted({p.stem for p in SONGS.glob("*.song")} | {p.stem for p in SONGS.glob("*.score")})


def song_path(slug: str) -> Path:
    path = SONGS / f"{slug}.song"
    if not path.exists():
        if (SONGS / f"{slug}.score").exists():
            return SONGS / f"{slug}.score"
        sys.exit(f"No song '{slug}' in songs/ (have: {', '.join(slugs()) or 'none yet'})")
    return path


def versions(slug: str) -> list[str]:
    """The ladders a song has: simple from its skeleton (.song), arranged from the original (.score)."""
    return [v for v, ext in zip(VERSIONS, ("song", "score")) if (SONGS / f"{slug}.{ext}").exists()]


def has_original(slug: str) -> bool:
    return (SONGS / f"{slug}.score").exists()


def top_level(slug: str) -> int:
    return ORIGINAL if has_original(slug) else ladder.MAX_LEVEL


def load(slug: str, version: str = "simple"):
    """A song as the given ladder needs it. The arranged ladder and the original read the .score."""
    if version == "simple":
        return skeleton.load(SONGS / f"{slug}.song")
    return fullscore.load(SONGS / f"{slug}.score")


def meta_of(slug: str) -> dict:
    return (skeleton if (SONGS / f"{slug}.song").exists() else fullscore).load(song_path(slug)).meta


def level_for(profile: dict, slug: str) -> int:
    return int(profile["songs"].get(slug, {}).get("level", profile["level"]))


def version_for(profile: dict, slug: str) -> str:
    have = versions(slug)
    wanted = profile["songs"].get(slug, {}).get("version")
    return wanted if wanted in have else have[0] if have else "simple"


def arrange(song, dims: ladder.Dims):
    """One level. A song read from a .score (it has `hands`) is thinned out from the original,
    one read from a .song gets its accompaniment built from the chord symbols."""
    if song.hands:
        song = reduce.prepare(song)
    song = simplify.fold_range(simplify.choose_key(song, dims.key), dims.key)
    melody = simplify.simplify_rhythm(song, dims.rhythm)
    if song.hands:
        rh = reduce.right(song, melody, dims.rh)
        lh = reduce.left(song, rh, dims.lh)
    else:
        rh = simplify.add_harmony(song, melody, dims.rh)
        lh = lefthand.build(song, rh, dims.lh)
    return song, simplify.respell(song, rh, dims.key), simplify.respell(song, lh, dims.key)


def out_base(title: str, level: int, version: str) -> Path:
    if level >= ORIGINAL:
        return OUTPUT / title / f"{title} - Original"
    return OUTPUT / title / f"{title} - {'Arranged' if version == 'arranged' else 'Level'} {level:02d}"


def build_original(slug: str, *, preview: bool = False) -> Path:
    """The .score as it stands: every voice of both hands, nothing left out."""
    song = fullscore.load(SONGS / f"{slug}.score")
    title = song.meta["title"]
    texts = page_texts(ORIGINAL, "simple", None)
    mine = texts[language(load_profile())]
    page = dict(subtitle="Preview of the transcription" if preview else mine[0], tagline=mine[1:], size=19)
    folder = WORK / slug
    folder.mkdir(parents=True, exist_ok=True)
    if preview:
        ly = folder / "original-preview.ly"
        ly.write_text(engrave.to_lilypond_full(song, **page), encoding="utf-8")
        engrave.render(ly, folder / "original-preview", png=True)
        return folder
    probe = folder / "original-probe"
    probe.with_suffix(".ly").write_text(engrave.to_lilypond_full(song, **page, probe=True), encoding="utf-8")
    engrave.render(probe.with_suffix(".ly"), probe)
    pages = engrave.page_starts(probe.with_suffix(".pdf"))
    ly = folder / "original.ly"
    ly.write_text(engrave.to_lilypond_full(song, **page, pages=pages), encoding="utf-8")
    base = out_base(title, ORIGINAL, "simple")
    engrave.render(ly, base)
    midi = base.with_suffix(".midi")
    if midi.exists():
        midi.rename(base.with_suffix(".mid"))
    bpm = float(song.meta.get("tempo") or 90)
    rh, inner, lh = fullscore.played(song, "r", slice(0, 1)), fullscore.played(song, "r", slice(1, None)), fullscore.played(song, "l")
    recording = audio.write(base, rh, lh, bpm, song, inner=inner)
    appdata.export_original(WORK, slug, ORIGINAL, song, bpm, page, pages, texts)
    build_sung(slug, ORIGINAL, "simple", load_profile())
    print(f"{title}, the original: {base.with_suffix('.pdf').relative_to(ROOT)}")
    print(f"    {stats(rh + inner, lh)}")
    print(f"    listen: {recording.relative_to(ROOT)}")
    return base.with_suffix(".pdf")


def sung_pdf(title: str, level: int, version: str) -> Path:
    return out_base(title, level, version).with_name(out_base(title, level, version).name + " - with words.pdf")


def syllable_file(slug: str, version: str) -> Path:
    """`songs/<slug>.sing`; where the tune of the .score differs, `songs/<slug>.arranged.sing` goes with it."""
    own = SONGS / f"{slug}.arranged.sing"
    return own if version == "arranged" and own.exists() else SONGS / f"{slug}.sing"


def build_sung(slug: str, level: int, version: str, profile: dict) -> bool:
    """The pages of a built level with the words under the notes, if the song has a .sing file."""
    path = syllable_file(slug, "arranged" if level >= ORIGINAL else version)
    folder = appdata.folder(WORK, slug, level, version)
    if not path.exists() or not (folder / "score.json").exists():
        return False
    if level >= ORIGINAL:
        song = fullscore.load(SONGS / f"{slug}.score")
        found = sing.syllables(path, reduce.prepare(song))
        mine = page_texts(ORIGINAL, "simple", None)[language(profile)]
        page = dict(subtitle=mine[0], tagline=mine[1:], size=19, sung=sing.lilypond(found, song))
        tags = {hand: fullscore.steps(song, hand)[1] for hand in ("r", "l")}
        draw = lambda ids=False, **more: engrave.to_lilypond_full(song, **page, tags=tags if ids else None, **more)
        title = song.meta["title"]
    else:
        song = load(slug, version)
        found = sing.syllables(path, reduce.prepare(song) if song.hands else song)
        dims = ladder.dims_for(level).with_pins({**profile["pins"], **profile["songs"].get(slug, {}).get("pins", {})})
        arranged, rh, lh = arrange(song, dims)
        rh, lh = sorted(rh, key=lambda e: e[0]), sorted(lh, key=lambda e: e[0])
        mine = page_texts(level, version, dims)[language(profile)]
        found = sing.follow(found, [e[0] for e in rh])
        page = dict(subtitle=mine[0], tagline=mine[1:], size=ladder.staff_size(level), fingered=True,
                    line_every=ladder.bars_per_line(level), sung=sing.lilypond(found, arranged))
        draw = lambda **more: engrave.to_lilypond(arranged, rh, lh, **page, **more)
        title = song.meta["title"]
    appdata.export_sung(folder, sung_pdf(title, level, version), draw)
    return True


def has_chords(slug: str) -> bool:
    """The chord view is for songs people sing: a skeleton with chords, and words."""
    return (SONGS / f"{slug}.song").exists() and any((SONGS / f"{slug}.{ext}").exists() for ext in ("sing", "lyrics.txt"))


@functools.lru_cache(maxsize=512)
def _chord_keys(slug: str, stamp: int) -> tuple:
    """For every step of the ladder's `key` the first step that gives the same key."""
    song = load(slug)
    names = [[b.key.name for b in simplify.choose_key(song, key).bars] for key in range(len(ladder.DIMS["key"]))]
    return tuple(names.index(name) for name in names)


def chords_folder(slug: str, level: int, profile: dict) -> Path:
    """Where the chord view for a level lives: it changes with the key of the level, nothing else."""
    pins = {**profile["pins"], **profile["songs"].get(slug, {}).get("pins", {})}
    key = ladder.dims_for(level).with_pins(pins).key if level < ORIGINAL else len(ladder.DIMS["key"]) - 1
    return WORK / "app" / slug / "chords" / f"key-{_chord_keys(slug, (SONGS / f'{slug}.song').stat().st_mtime_ns)[key]}"


def build_chords(slug: str, profile: dict) -> int:
    """The chord view in every key the ladder uses for this song."""
    if not has_chords(slug):
        return 0
    song = load(slug)
    path = SONGS / f"{slug}.sing"
    found = sing.syllables(path, song) if path.exists() else []
    keys = sorted(set(_chord_keys(slug, (SONGS / f"{slug}.song").stat().st_mtime_ns)))
    title = song.meta["title"]
    for key in keys:
        moved, rh, names, lh = chords.arrange(song, key, calm=not found)
        sung = sing.lilypond(found, moved) if found else ""
        def draw(lang, **more):
            subtitle = f"{words.tr('Words and chords', lang)}, {words.key(moved.bars[0].key.name, lang)}"
            return chords.lilypond(moved, rh, names, sung, lang, subtitle=subtitle, **more)
        out = WORK / "app" / slug / "chords" / f"key-{key}"
        appdata.export_chords(out, moved, rh, lh, chords.legend(names), float(song.meta.get("tempo") or 90), draw)
        (OUTPUT / title).mkdir(parents=True, exist_ok=True)
        shutil.copy(out / f"sheet-{language(profile)}.pdf", OUTPUT / title / f"{title} - Chords in {moved.bars[0].key.name}.pdf")
    return len(keys)


def cmd_chords(args) -> None:
    from concurrent.futures import ThreadPoolExecutor
    profile = load_profile()
    if args.song and not has_chords(args.song):
        sys.exit(f"'{args.song}' has no chord view (it needs songs/{args.song}.song and words: a .sing or .lyrics.txt file)")
    def one(slug):
        try:
            print(f"{slug}: chord view in {build_chords(slug, profile)} keys", flush=True)
        except Exception as error:
            print(f"{slug}: FAILED, {error}", flush=True)
    with ThreadPoolExecutor(4) as pool:
        list(pool.map(one, [args.song] if args.song else [s for s in slugs() if has_chords(s)]))


def cmd_underlay(args) -> None:
    """Words under the notes from the scan the song was imported from."""
    targets = {version: SONGS / f"{args.song}{'.arranged' if version == 'arranged' and len(versions(args.song)) > 1 else ''}.sing"
               for version in versions(args.song)}
    if any(t.exists() for t in targets.values()) and not args.force:
        sys.exit(f"songs/{args.song}.sing exists already; --force writes it anew (corrections made by hand are lost)")
    folders = [p for p in [WORK / "omr" / args.song, *sorted((WORK / "omr").glob(f"{args.song}-part*"))] if p.exists()]
    scan = underlay.read_scan(folders)
    if not sum(len(r) for b in scan for r in b.lines):
        sys.exit(f"No words found under the notes of the scan of '{args.song}'")
    for version, target in targets.items():
        song = load(args.song, version)
        song = reduce.prepare(song) if song.hands else song
        text, facts = underlay.text(song, scan)
        target.write_text("# Read from the scan by machine and not proofread yet.\n" + text, encoding="utf-8")
        sing.syllables(target, song)  # must parse
        print(f"Wrote songs/{target.name}: {facts['words']} syllables under {facts['notes']} notes")
    print(f"Now: sheet sing {args.song}, sheet chords {args.song}")


def cmd_sing(args) -> None:
    """Put the words under the notes of levels that are already built; the recordings stay."""
    from concurrent.futures import ThreadPoolExecutor
    profile = load_profile()
    for slug in ([args.song] if args.song else slugs()):
        if not (SONGS / f"{slug}.sing").exists():
            if args.song:
                sys.exit(f"'{slug}' has no songs/{slug}.sing yet (the words, one syllable per note)")
            continue
        jobs = [(level, version) for version in versions(slug) for level in range(1, ladder.MAX_LEVEL + 1)]
        jobs += [(ORIGINAL, "simple")] if has_original(slug) else []
        jobs = [job for job in jobs if args.level in (None, job[0])]
        with ThreadPoolExecutor(4) as pool:
            done = sum(pool.map(lambda job: build_sung(slug, *job, profile), jobs))
        print(f"{slug}: words under the notes of {done} levels", flush=True)


def stats(rh, lh) -> str:
    def span(events):
        ps = [p for _, _, group in events for p in group]
        return f"{min(ps, key=lambda p: p.midi).name}-{max(ps, key=lambda p: p.midi).name}" if ps else "-"

    shortest = min((d for _, d, _ in rh + lh), default=1)
    accidentals = sum(1 for _, _, group in rh + lh for p in group if p.alter)
    return f"RH {span(rh)}, LH {span(lh)}, shortest note {shortest} quarter, {accidentals} altered notes"


def build(slug: str, level: int, profile: dict, *, preview: bool = False, version: str = "simple") -> Path:
    if level >= ORIGINAL:
        return build_original(slug)
    song = load(slug, version)
    arranged_from = version == "arranged"
    if preview:
        dims, subtitle = ladder.Dims(5, 4, 2, 0), "Skeleton preview - melody and bass as transcribed"
        size, per_line = 20, 4
    else:
        pins = {**profile["pins"], **profile["songs"].get(slug, {}).get("pins", {})}
        dims = ladder.dims_for(level).with_pins(pins)
        size, per_line = ladder.staff_size(level), ladder.bars_per_line(level)
    arranged, rh, lh = arrange(song, dims)
    texts = page_texts(level, version, dims)
    mine = texts[language(profile)]
    tagline = mine[1:]
    if not preview:
        subtitle = mine[0]
    page = dict(subtitle=subtitle, tagline=tagline, size=size, line_every=per_line)
    text = engrave.to_lilypond(arranged, rh, lh, **page)

    title = song.meta["title"]
    name = "preview" if preview else f"{'arranged' if arranged_from else 'level'}-{level:02d}"
    ly_path = WORK / slug / f"{name}.ly"
    ly_path.parent.mkdir(parents=True, exist_ok=True)
    ly_path.write_text(text, encoding="utf-8")
    if preview:
        engrave.render(ly_path, WORK / slug / name, png=True)
        return WORK / slug
    out_base = globals()["out_base"](title, level, version)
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
    about = {lang: explain.about(arranged, rh, lh, level, version, song.bars[0].key.name, lang) for lang in words.LANGS}
    appdata.export(WORK, slug, level, arranged, rh, lh, bpm, page, pages, version=version, about=about, texts=texts)
    build_sung(slug, level, version, profile)
    print(f"{title}, level {level}{' (arranged)' if arranged_from else ''}: {out_base.with_suffix('.pdf').relative_to(ROOT)}")
    for line in dims.describe(version):
        print(f"    {line}")
    print(f"    {stats(rh, lh)}")
    engine = "sampled grand piano" if audio.sampled() else "built-in synth; install fluidsynth and the piano samples for the real sound"
    print(f"    listen: {recording.relative_to(ROOT)} ({engine})")
    return out_base.with_suffix(".pdf")


def cmd_build(args) -> None:
    profile = load_profile()
    for slug in ([args.song] if args.song else slugs()):
        song_path(slug)
        have = versions(slug)
        if args.version != "all" and args.version not in have and (args.level or 0) < ORIGINAL:
            sys.exit(f"'{slug}' has no {args.version} version (it needs songs/{slug}.{'score' if args.version == 'arranged' else 'song'})")
        wanted = have if args.version == "all" else [args.version]
        if args.all:
            for version in wanted:
                for level in range(1, ladder.MAX_LEVEL + 1):
                    build(slug, level, profile, version=version)
            if has_original(slug):
                build_original(slug)
            build_chords(slug, profile)
            continue
        level = args.level or level_for(profile, slug)
        if level >= ORIGINAL:
            if not has_original(slug):
                sys.exit(f"Level {ORIGINAL} is the original, and '{slug}' has no songs/{slug}.score yet")
            build_original(slug)
        else:
            for version in (wanted if args.version != "all" or args.level else [version_for(profile, slug)]):
                build(slug, level, profile, version=version)


def cmd_step(args) -> None:
    profile = load_profile()
    song_path(args.song)
    old = level_for(profile, args.song)
    top, version = top_level(args.song), version_for(profile, args.song)
    new = max(1, min(top, old + args.direction * args.steps))
    if new == old:
        sys.exit(f"Already at level {old}, the {'top' if args.direction > 0 else 'bottom'} of the ladder.")
    # a step can change nothing for a particular song (e.g. no bar has more than two chords):
    # keep going until the page really differs
    song = load(args.song, version)
    pins = {**profile["pins"], **profile["songs"].get(args.song, {}).get("pins", {})}
    page = lambda level: level if level >= ORIGINAL else arrange(song, ladder.dims_for(level).with_pins(pins))[1:]
    while page(new) == page(old) and 1 <= new + args.direction <= top:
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
        if getattr(before, name) != getattr(after, name) and max(old, new) < ORIGINAL:
            print(f"Changed {name}: {ladder.DIMS[name][getattr(before, name)]}  ->  {ladder.DIMS[name][getattr(after, name)]}")
    build(args.song, new, profile, version=version)


def cmd_words(args) -> None:
    """Write the explanations and page words of every built level again (both languages), without
    engraving anything: for levels built before the wording changed."""
    import json
    profile = load_profile()
    for slug in ([args.song] if args.song else slugs()):
        count = 0
        for version in versions(slug):
            song = load(slug, version)
            pins = {**profile["pins"], **profile["songs"].get(slug, {}).get("pins", {})}
            for level in range(1, ladder.MAX_LEVEL + 1):
                target = appdata.folder(WORK, slug, level, version) / "score.json"
                if not target.exists():
                    continue
                dims = ladder.dims_for(level).with_pins(pins)
                arranged, rh, lh = arrange(song, dims)
                data = json.loads(target.read_text(encoding="utf-8"))
                data["about"] = {lang: explain.about(arranged, rh, lh, level, version, song.bars[0].key.name, lang) for lang in words.LANGS}
                data["print"] = page_texts(level, version, dims)
                target.write_text(json.dumps(data, separators=(",", ":")), encoding="utf-8")
                count += 1
        target = appdata.folder(WORK, slug, ORIGINAL) / "score.json"
        if has_original(slug) and target.exists():
            song = fullscore.load(SONGS / f"{slug}.score")
            steps = {hand: fullscore.steps(song, hand)[0] for hand in ("r", "l")}
            data = json.loads(target.read_text(encoding="utf-8"))
            data["about"] = {lang: explain.about_original(song, steps["r"], steps["l"], lang) for lang in words.LANGS}
            data["print"] = page_texts(ORIGINAL, "simple", None)
            target.write_text(json.dumps(data, separators=(",", ":")), encoding="utf-8")
            count += 1
        print(f"{slug}: {count} levels")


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


def cmd_folder(args) -> None:
    """Put songs on one of the player's shelves of the start page; `off` takes them off."""
    profile = load_profile()
    for slug in args.songs:
        song_path(slug)
        entry = profile["songs"].setdefault(slug, {})
        if args.name == "off":
            entry.pop("folder", None)
        else:
            entry["folder"] = args.name
    save_profile(profile)
    print(f"{', '.join(args.songs)}: " + ("no folder" if args.name == "off" else f"folder {args.name}"))


def cmd_list(args) -> None:
    profile = load_profile()
    for slug in slugs():
        have = versions(slug) + (["original"] if has_original(slug) else [])
        song = load(slug, versions(slug)[0])
        folder = profile["songs"].get(slug, {}).get("folder")
        print(f"{slug:<28} level {level_for(profile, slug):>2}   {song.meta['title']} ({len(song.bars)} bars; {', '.join(have)})"
              + (f"   [{folder}]" if folder else ""))


def cmd_preview(args) -> None:
    profile = load_profile()
    song_path(args.song)
    if args.original or not (SONGS / f"{args.song}.song").exists():
        folder = build_original(args.song, preview=True)
        pattern = "original-preview*.png"
    else:
        folder = build(args.song, 0, profile, preview=True)
        pattern = "preview*.png"
    for png in sorted(folder.glob(pattern)):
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
    wanted = {"simple": ["song"], "arranged": ["score"], "both": ["song", "score"]}[args.versions]
    for ext in wanted:
        if (SONGS / f"{slug}.{ext}").exists() and not args.force:
            sys.exit(f"songs/{slug}.{ext} exists already; pass --force to overwrite it (add --reread to run recognition again)")
    folder = WORK / "omr" / slug
    time = tuple(int(x) for x in args.time.split("/")) if args.time else None
    fifths = None
    measures, full = [], []
    read = []
    if pdf.suffix.lower() in (".xml", ".musicxml", ".mxl"):  # a notation file instead of a scan
        pages, source = [(0, [pdf])], pdf.name
    else:
        if args.first is None:
            sys.exit("A scan needs the pages to read, e.g. `sheet import book.pdf 12 14 --slug my-song`")
        args.last = args.last or args.first
        source = f"{pdf.name} pages {args.first}-{args.last}"
        raws = scan.extract_pages(pdf, args.first, args.last, folder)
        pages = []
        for number, raw in zip(range(args.first, args.last + 1), raws):
            page_dir = folder / f"page-{number:03d}"
            clean = folder / f"page-{number:03d}.png"
            files = sorted(page_dir.glob("*.mxl")) if page_dir.exists() and not args.reread else []
            if not files:
                print(f"Reading page {number} ...", flush=True)
                scan.clean_page(raw, clean)
                files = scan.recognize(clean, page_dir)
            pages.append((number, files))
    full_state = (time, None)
    for number, files in pages:
        read += files
        for path in files:
            found, time, fifths = importer.read_file(path, time, fifths)
            print(f"  page {number}: {len(found)} bars" if number else f"  {len(found)} bars")
            measures += found
            if "score" in wanted:
                more, *full_state = fullimport.read_file(path, *full_state)
                full += more
    if args.key:
        offset = importer.Key.parse(args.key).fifths - measures[0].fifths
        for m in measures:
            m.fifths += offset
        for m in full:
            m.fifths += offset
    minor = bool(args.key and args.key.endswith("m"))
    title = args.title or slug.replace("-", " ").title()
    SONGS.mkdir(exist_ok=True)
    if "song" in wanted:
        text, warnings = importer.to_song(measures, title=title, composer=args.composer or "", source=source,
                                          tempo=args.tempo, minor=minor)
        target.write_text(text, encoding="utf-8")
        skeleton.load(target)  # must parse
        print(f"Wrote songs/{slug}.song: {len(measures)} bars, {len(warnings)} to check")
    if "score" in wanted:
        for m, raw in zip(full, measures):  # the piano part follows the key and time the skeleton reader settled on
            m.fifths, m.num, m.den = raw.fifths, raw.num, raw.den
        chords = [importer.chords_for(m) for m in measures]
        text, warnings = fullimport.to_score(full, chords, title=title, composer=args.composer or "", source=source,
                                             tempo=args.tempo, minor=minor)
        (SONGS / f"{slug}.score").write_text(text, encoding="utf-8")
        fullscore.load(SONGS / f"{slug}.score")  # must parse
        print(f"Wrote songs/{slug}.score: the complete piano part, {len(full)} bars, {len(warnings)} to check")
        for line in warnings:
            print(f"    {line}")
    if not pages[0][0]:
        return
    # a piano solo has no words: what a text reader finds on such pages is chord symbols and credits.
    # The music reader tells the two apart: under a sung line it finds some ten words a page, else a few.
    if len(importer.read_lyrics(read).split()) < 5 * len(read):
        return
    # the song text: Tesseract on the lyric lines if it is installed, else what the music reader caught
    text = lyrics.read_pdf(pdf, args.first, args.last, folder / "text")
    if not text and importer.read_lyrics(read).strip():
        text = lyrics.NOTE + importer.read_lyrics(read)
    kept = (SONGS / f"{slug}.lyrics.txt").exists() and "song" not in wanted  # a proofread text stays as it is
    if text and not kept:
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
    p.add_argument("--version", choices=[*VERSIONS, "all"], default="all",
                   help="simple (from the skeleton), arranged (thinned out from the original) or all the song has")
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

    p = sub.add_parser("folder", help="put songs into a folder of the start page, e.g. `sheet folder Christmas silent-night`; `off` removes")
    p.add_argument("name")
    p.add_argument("songs", nargs="+")
    p.set_defaults(func=cmd_folder)

    sub.add_parser("ladder", help="show all levels").set_defaults(func=cmd_ladder)
    p = sub.add_parser("words", help="write the explanations and page words of built levels again, without engraving")
    p.add_argument("song", nargs="?")
    p.set_defaults(func=cmd_words)
    p = sub.add_parser("chords", help="build the chord view (tune, words, chord names) of songs with words")
    p.add_argument("song", nargs="?")
    p.set_defaults(func=cmd_chords)
    p = sub.add_parser("underlay", help="read the words under the notes from the scan of a song (a draft to proofread)")
    p.add_argument("song")
    p.add_argument("--force", action="store_true", help="replace an existing songs/<song>.sing")
    p.set_defaults(func=cmd_underlay)
    p = sub.add_parser("sing", help="put the words (songs/<song>.sing) under the notes of built levels; recordings stay")
    p.add_argument("song", nargs="?")
    p.add_argument("--level", type=int)
    p.set_defaults(func=cmd_sing)
    sub.add_parser("list", help="show songs and their levels").set_defaults(func=cmd_list)

    p = sub.add_parser("preview", help="render the raw skeleton to PNG for checking against the source")
    p.add_argument("song")
    p.add_argument("--original", action="store_true", help="the complete transcription (.score) instead of the skeleton")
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
    p.add_argument("pdf", help="a scan (PDF) or a MusicXML file (.musicxml, .xml, .mxl)")
    p.add_argument("first", type=int, nargs="?")
    p.add_argument("last", type=int, nargs="?")
    p.add_argument("--versions", choices=["simple", "arranged", "both"], default="simple",
                   help="simple: melody and chords for the simple ladder (.song); arranged: the complete piano part "
                        "for the arranged ladder and the original (.score); both")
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
