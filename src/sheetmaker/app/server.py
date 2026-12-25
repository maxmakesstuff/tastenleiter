"""Tastenleiter, the app: a local web server for browsing, playing and practising the arrangements.

Standard library only. The Mac runs the server and does the listening (USB piano or microphone,
in its browser); an iPad on the same network can be a second screen once sharing is switched on.
Everything that changes files or starts programs (adding songs, the Claude Code check, the
sharing switch) is only accepted from the Mac itself.
"""
from __future__ import annotations

import datetime
import json
import mimetypes
import os
import queue
import re
import shutil
import socket
import subprocess
import sys
import threading
import time
import uuid
from concurrent.futures import ThreadPoolExecutor
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, unquote, urlparse

from .. import appdata, cli, ladder, skeleton, words
from .mouth import Mouth

STATIC = Path(__file__).parent / "static"
SOURCES = cli.ROOT / "1_Sources" / "ComplexSheetMusic"
PROGRESS = cli.ROOT / "progress.json"
THUMBS = cli.WORK / "thumbs"
SLUG = re.compile(r"^[a-z0-9][a-z0-9-]*$")
RUNS_KEPT = 60
LOCK = threading.Lock()


def engraver_fonts() -> Path | None:
    """The text fonts LilyPond set the pages in; the browser needs the same ones or words overlap."""
    binary = shutil.which("lilypond")
    if not binary:
        return None
    found = sorted((Path(binary).resolve().parent.parent / "share" / "lilypond").glob("*/fonts/otf"))
    return found[-1] if found else None


FONTS = engraver_fonts()


def slugify(title: str) -> str:
    text = title.lower().replace("ä", "ae").replace("ö", "oe").replace("ü", "ue").replace("ß", "ss")
    return re.sub(r"[^a-z0-9]+", "-", text).strip("-")


# ---------------------------------------------------------------- live link between screens

class Hub:
    """Everything one screen reports (position, mistakes, tempo, commands) reaches all the others."""

    def __init__(self) -> None:
        self.listeners: list[queue.Queue] = []
        self.last: dict = {}

    def join(self) -> queue.Queue:
        q: queue.Queue = queue.Queue(maxsize=400)
        with LOCK:
            self.listeners.append(q)
        return q

    def leave(self, q: queue.Queue) -> None:
        with LOCK:
            if q in self.listeners:
                self.listeners.remove(q)

    def send(self, message: dict) -> None:
        if message.get("type") == "state":
            self.last = message
        with LOCK:
            targets = list(self.listeners)
        for q in targets:
            try:
                q.put_nowait(message)
            except queue.Full:
                pass


HUB = Hub()


# ---------------------------------------------------------------- background jobs

class Job:
    def __init__(self, kind: str, title: str) -> None:
        self.id = uuid.uuid4().hex[:10]
        self.kind, self.title = kind, title
        self.status = "running"  # running | done | failed
        self.log: list[str] = []
        self.done, self.total = 0, 0
        self.result: dict = {}

    def say(self, line: str) -> None:
        self.log.append(line.rstrip())

    def view(self) -> dict:
        return {"id": self.id, "kind": self.kind, "title": self.title, "status": self.status,
                "log": self.log[-200:], "done": self.done, "total": self.total, "result": self.result}


JOBS: dict[str, Job] = {}


def language() -> str:
    """The language of the app and of the printed pages: one setting for all screens, kept in profile.yaml."""
    chosen = cli.load_profile().get("language")
    return chosen if chosen in words.LANGS else words.DEFAULT


def T(text: str, **values) -> str:
    """A sentence of the server in the chosen language."""
    text = words.tr(text, language())
    return text.format(**values) if values else text


def start(job: Job, work) -> Job:
    JOBS[job.id] = job

    def run() -> None:
        try:
            work(job)
            if job.status == "running":
                job.status = "done"
        except Exception as error:  # the job log is the place the user sees it
            job.say(T("Stopped: {error}", error=T(str(error))))
            job.status = "failed"
        # kept on disk as well: a log that scrolled away in the browser can still be read
        folder = cli.WORK / "jobs"
        folder.mkdir(parents=True, exist_ok=True)
        stamp = datetime.datetime.now().strftime("%Y%m%d-%H%M%S")
        (folder / f"{stamp}-{job.kind}.log").write_text(f"{job.title} ({job.status})\n" + "\n".join(job.log) + "\n", encoding="utf-8")
        HUB.send({"type": "library"})

    threading.Thread(target=run, daemon=True).start()
    return job


def sheet(*args: str) -> list[str]:
    return [sys.executable, "-c", "from sheetmaker.cli import main; main()", *args]


def run_logged(job: Job, command: list[str], **kwargs) -> int:
    process = subprocess.Popen(command, cwd=cli.ROOT, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, **kwargs)
    for line in process.stdout:
        job.say(line)
    return process.wait()


def build_levels(job: Job, slug: str, levels: list[int]) -> None:
    job.total += len(levels)

    def one(level: int) -> None:
        done = subprocess.run(sheet("build", slug, "--level", str(level)), cwd=cli.ROOT, capture_output=True, text=True)
        with LOCK:
            job.done += 1
            job.say(T("Level {level} ready", level=level) if done.returncode == 0
                    else T("Level {level} failed: {why}", level=level, why=(done.stderr or done.stdout)[-300:]))
        if done.returncode != 0:
            job.result["failed"] = job.result.get("failed", []) + [level]

    with ThreadPoolExecutor(max_workers=3) as pool:
        list(pool.map(one, levels))


def ingest(job: Job, pdf: Path, first: int, last: int, title: str, composer: str, tempo: str,
           versions: str = "simple", folder: str = "") -> None:
    slug = slugify(title)
    job.result["slug"] = slug
    if not slug:
        raise ValueError("The song needs a title.")
    if versions not in ("simple", "arranged", "both"):
        raise ValueError("Unknown choice of versions.")
    if slug in cli.slugs():
        raise ValueError(T("There is already a song called '{title}'. Give this one another title or remove its files in songs/.", title=title))
    job.say(T("Reading pages {first} to {last} of {name}. This takes about 15 seconds per page.", first=first, last=last, name=pdf.name))
    command = sheet("import", str(pdf), str(first), str(last), "--slug", slug, "--title", title, "--versions", versions)
    if composer:
        command += ["--composer", composer]
    if tempo:
        command += ["--tempo", str(int(float(tempo)))]
    if run_logged(job, command) != 0:
        raise ValueError("The scan reader could not turn these pages into a song. The log above says where it stopped.")
    flagged = [line.strip() for line in job.log if re.match(r"\s+bar \d+", line)]
    with LOCK:
        profile = cli.load_profile()
        profile["songs"].setdefault(slug, {}).update({"checked": False, "to_check": flagged})
        if folder:
            profile["songs"][slug]["folder"] = folder
        cli.save_profile(profile)
    job.say(T("Building all levels."))
    build_levels(job, slug, list(range(1, cli.top_level(slug) + 1)))
    job.say(T("Done. The song is a machine reading and has not been checked against the scan yet."))


def claude_path() -> str | None:
    return os.environ.get("TASTENLEITER_CLAUDE") or shutil.which("claude")


def briefing(slug: str, notes: str) -> str:
    profile = cli.load_profile()
    entry = profile["songs"].get(slug, {})
    flagged = "\n".join(f"- {line}" for line in entry.get("to_check", [])) or "- none listed"
    have = cli.versions(slug)
    files = " and ".join(f"songs/{slug}.{'score' if v == 'arranged' else 'song'}" for v in have)
    work = ""
    if "simple" in have:
        work += (f"For songs/{slug}.song follow CLAUDE.md, section Workflow step 2 (Verify) and section Scan intake: compare "
                 "the song file bar by bar with the page images, count the bars per page, take out fill notes, use the printed "
                 "chord symbols, fix wrong notes, dropped bars, missed time changes and triplets.")
    if "arranged" in have:
        work += (f" songs/{slug}.score is the complete piano part (CLAUDE.md, section Complete transcription format): it must "
                 "become a note-accurate copy of the scan, both hands with all voices, rhythms, ties and accidentals. Crop the "
                 f"page images one system at a time to read them, render your version with `uv run sheet preview {slug} --original` "
                 "and compare, check every bar and not only the ones marked `# bar N: check`, put the printed chord symbols on "
                 "the chord lines, and remove the check marks when a bar is right.")
    return f"""You are asked from the Tastenleiter app to check one song against its scan. Work on your own until it is done; nobody is watching the terminal.

Song: {files} (machine reading of a scan, cleaned page images in work/omr/{slug}/).
{work} Leave songs/{slug}.lyrics.txt alone: the song text is read from the scan by machine and proofread by the player, not retyped here.

Bars the reader flagged:
{flagged}

What the player noticed:
{notes.strip() or "(nothing added)"}

When the song file is right: run `uv run sheet build {slug} --all`, look at one rendered page, then set `checked: true` for this song in profile.yaml (under songs -> {slug}) and remove its `to_check` list. Do not commit and do not touch other songs. Change the tool's own code under src/ only if this song cannot be built otherwise; then keep the change minimal, add a test, run `uv run pytest -q`, and say so in the summary. Finish with a short plain summary of what you changed and what you are still unsure about."""


def narrate(line: str) -> str | None:
    """One line of Claude Code's event stream as a short line for the job log."""
    try:
        event = json.loads(line)
    except ValueError:
        return line.strip() or None
    if event.get("type") == "assistant":
        said = []
        for part in event.get("message", {}).get("content", []):
            if part.get("type") == "text" and part.get("text", "").strip():
                said.append(part["text"].strip())
            elif part.get("type") == "tool_use":
                given = part.get("input", {})
                what = given.get("file_path") or given.get("command") or given.get("pattern") or ""
                said.append(f"[{part.get('name')}] {str(what)[:110]}")
        return "\n".join(said) or None
    if event.get("type") == "result":
        return None  # the closing summary was already said as text
    return None


def check_with_claude(job: Job, slug: str, notes: str) -> None:
    binary = claude_path()
    if not binary:
        raise ValueError("Claude Code is not installed on this computer.")
    job.say(T("Claude Code is checking the song against the scan. This can take a while."))
    process = subprocess.Popen(
        [binary, "-p", briefing(slug, notes), "--permission-mode", "acceptEdits", "--output-format", "stream-json", "--verbose",
         "--allowedTools", "Read", "Edit", "Write", "Glob", "Grep", "Bash(uv run sheet:*)", "Bash(uv run pytest:*)",
         "Bash(pdftoppm:*)", "Bash(pdfinfo:*)", "Bash(ls:*)", "Bash(cat:*)", "Bash(head:*)", "Bash(tail:*)", "Bash(grep:*)",
         "Bash(wc:*)", "Bash(mkdir:*)"],
        cwd=cli.ROOT, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True)
    for line in process.stdout:
        told = narrate(line)
        if told:
            job.say(told)
    if process.wait() != 0:
        raise ValueError("Claude Code stopped with an error. The log above has the details.")


# ---------------------------------------------------------------- library

_SAME: dict = {}


def same_as_before(slug: str, version: str = "simple", patient: bool = False) -> list:
    """Levels that print the same notes as the one before (a step that changes nothing for this song).

    Arranging all levels takes seconds for a long song, so the answer is kept until the song file
    changes: in memory, and next to the song's app data so a restart does not work it out again.
    `patient` is for the warm-up after the start: it pauses between levels so requests are served."""
    path = cli.SONGS / f"{slug}.{'score' if version == 'arranged' else 'song'}"
    stamp = path.stat().st_mtime
    if _SAME.get((slug, version), (None,))[0] != stamp:
        kept = cli.WORK / "app" / slug / f"same-{version}.json"
        try:
            data = json.loads(kept.read_text())
        except (OSError, ValueError):
            data = {}
        if data.get("stamp") != stamp or data.get("levels") != ladder.MAX_LEVEL:
            song = cli.load(slug, version)
            same, previous = [], None
            for level in range(1, ladder.MAX_LEVEL + 1):
                page = cli.arrange(song, ladder.dims_for(level))[1:]
                if page == previous:
                    same.append(level)
                previous = page
                if patient:
                    time.sleep(0.05)
            data = {"stamp": stamp, "levels": ladder.MAX_LEVEL, "same": same}
            if kept.parent.exists():
                kept.write_text(json.dumps(data))
        _SAME[(slug, version)] = (stamp, data["same"])
    return _SAME[(slug, version)][1]


def warm() -> None:
    for slug in cli.slugs():
        for version in cli.versions(slug):
            try:
                same_as_before(slug, version, patient=True)
            except Exception:
                pass


def built_levels(slug: str, version: str) -> list:
    """The levels of one ladder that exist for the app; the original (above the ladder) counts for both."""
    home = cli.WORK / "app" / slug
    ladder_home = home / "arranged" if version == "arranged" else home
    levels = {int(p.parent.name[-2:]) for p in ladder_home.glob("level-*/score.json")} - {cli.ORIGINAL}
    if (home / f"level-{cli.ORIGINAL:02d}" / "score.json").exists() and cli.has_original(slug):
        levels.add(cli.ORIGINAL)
    return sorted(levels)


FACTS: dict = {}
MOUTH = Mouth(cli.WORK)


def facts(slug: str, version: str) -> tuple:
    """Title, composer and number of bars of a song. Reading a long piece takes a moment and the start
    page asks for all of them, so the answer is kept until the song file changes."""
    path = cli.SONGS / f"{slug}.{'score' if version == 'arranged' else 'song'}"
    stamp = path.stat().st_mtime_ns if path.exists() else 0
    kept = FACTS.get((slug, version))
    if not kept or kept[0] != stamp:
        song = cli.load(slug, version)
        kept = FACTS[(slug, version)] = (stamp, (song.meta["title"], song.meta.get("composer", ""), len(song.bars)))
    return kept[1]


def song_info(slug: str, profile: dict, full: bool = False) -> dict:
    versions = cli.versions(slug)
    version = cli.version_for(profile, slug)
    try:
        title, composer, bars = facts(slug, version)
    except Exception as error:
        return {"slug": slug, "title": slug, "broken": str(error), "levels": [], "versions": versions, "version": version,
                "top": ladder.MAX_LEVEL, "folder": str(profile["songs"].get(slug, {}).get("folder") or "")}
    entry = profile["songs"].get(slug, {})
    info = {
        "slug": slug, "title": title, "composer": composer,
        "bars": bars, "level": min(cli.level_for(profile, slug), cli.top_level(slug)),
        "levels": built_levels(slug, version), "versions": versions, "version": version,
        "top": cli.top_level(slug), "original": cli.has_original(slug),
        "folder": str(entry.get("folder") or ""),
        "chords": cli.has_chords(slug) and any((cli.WORK / "app" / slug / "chords").glob("key-*/score.json")),
        "checked": entry.get("checked", True), "lyrics": (cli.SONGS / f"{slug}.lyrics.txt").exists(),
    }
    if full:
        info["to_check"] = entry.get("to_check", [])
        lyrics = cli.SONGS / f"{slug}.lyrics.txt"
        info["lyrics_text"] = lyrics.read_text(encoding="utf-8") if lyrics.exists() else ""
        info["same_as_before"] = same_as_before(slug, version)
    return info


def library() -> dict:
    profile = cli.load_profile()
    lang = language()
    ladders = {}
    for version in cli.VERSIONS:
        steps, previous = [], None
        names = ladder.labels(version, lang)
        for number, dims in enumerate(ladder.LADDER, start=1):
            changed = [n for n in names if previous and getattr(previous, n) != getattr(dims, n)]
            steps.append({"level": number, "adds": "; ".join(names[n][getattr(dims, n)] for n in (changed or names)),
                          "all": dims.describe(version, lang)})
            previous = dims
        steps.append({"level": cli.ORIGINAL, "adds": T("the original: the piece as written"),
                      "all": [T("the original: the piece as written")]})
        ladders[version] = steps
    return {"songs": [song_info(slug, profile) for slug in cli.slugs()], "ladder": ladders["simple"], "ladders": ladders,
            "language": lang}


def sources() -> list[dict]:
    out = []
    for pdf in sorted(SOURCES.glob("*.pdf")) if SOURCES.exists() else []:
        info = subprocess.run(["pdfinfo", str(pdf)], capture_output=True, text=True).stdout
        pages = re.search(r"Pages:\s+(\d+)", info)
        out.append({"name": pdf.name, "pages": int(pages[1]) if pages else 0})
    return out


def thumbnail(name: str, page: int, large: bool) -> Path | None:
    pdf = SOURCES / name
    if pdf.parent != SOURCES or not pdf.exists():
        return None
    target = THUMBS / f"{pdf.stem}-{page:04d}-{'l' if large else 's'}.jpg"
    if not target.exists():
        THUMBS.mkdir(parents=True, exist_ok=True)
        base = target.with_suffix("")
        subprocess.run(["pdftoppm", "-r", "110" if large else "38", "-jpeg", "-f", str(page), "-l", str(page),
                        "-singlefile", str(pdf), str(base)], capture_output=True)
    return target if target.exists() else None


def load_progress() -> dict:
    try:
        return json.loads(PROGRESS.read_text())
    except (OSError, ValueError):
        return {}


def runs_of(data: dict, slug: str, version: str) -> dict:
    """The runs of one ladder of a song, by level. The arranged ladder keeps its own, so a level 7
    there is not mixed up with the simple level 7; the original's runs are shared."""
    song = data.setdefault(slug, {})
    own = song.setdefault("arranged", {}) if version == "arranged" else song
    runs = {level: runs for level, runs in own.items() if level != "arranged"}
    if str(cli.ORIGINAL) in song:
        runs[str(cli.ORIGINAL)] = song[str(cli.ORIGINAL)]
    return runs


def add_run(slug: str, level: int, run: dict) -> dict:
    with LOCK:
        data = load_progress()
        version = cli.version_for(cli.load_profile(), slug)
        song = data.setdefault(slug, {})
        home = song.setdefault("arranged", {}) if version == "arranged" and level < cli.ORIGINAL else song
        runs = home.setdefault(str(level), [])
        run["date"] = datetime.datetime.now().isoformat(timespec="seconds")
        runs.append(run)
        del runs[:-RUNS_KEPT]
        PROGRESS.write_text(json.dumps(data, indent=1))
        return runs_of(data, slug, version)


def set_version(slug: str, version: str) -> None:
    with LOCK:
        profile = cli.load_profile()
        profile["songs"].setdefault(slug, {})["version"] = version
        cli.save_profile(profile)


def set_folder(slug: str, folder: str) -> None:
    """Folders are the player's own shelves on the start page (Christmas, film music ...): a name per song."""
    with LOCK:
        profile = cli.load_profile()
        entry = profile["songs"].setdefault(slug, {})
        if folder:
            entry["folder"] = folder
        else:
            entry.pop("folder", None)
        cli.save_profile(profile)


def set_language(lang: str) -> None:
    with LOCK:
        profile = cli.load_profile()
        profile["language"] = lang
        cli.save_profile(profile)


def set_level(slug: str, level: int, note: str) -> None:
    with LOCK:
        profile = cli.load_profile()
        old = cli.level_for(profile, slug)
        if old == level:
            return
        profile["songs"].setdefault(slug, {})["level"] = level
        profile["history"].append({"date": datetime.date.today().isoformat(), "song": slug, "from": old, "to": level,
                                   "note": note or "chosen in the app"})
        cli.save_profile(profile)


# ---------------------------------------------------------------- sharing on the home network

class Sharing:
    def __init__(self, port: int) -> None:
        self.port = port
        self.server: ThreadingHTTPServer | None = None

    @staticmethod
    def address() -> str | None:
        probe = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        try:
            probe.connect(("192.0.2.1", 9))  # no packet is sent; this only asks which interface would be used
            return probe.getsockname()[0]
        except OSError:
            return None
        finally:
            probe.close()

    def urls(self) -> list[str]:
        if not self.server:
            return []
        bonjour = subprocess.run(["scutil", "--get", "LocalHostName"], capture_output=True, text=True).stdout.strip() \
            if shutil.which("scutil") else ""
        name = f"{bonjour or socket.gethostname().removesuffix('.local')}.local"
        return [f"http://{name}:{self.port}", f"http://{self.address()}:{self.port}"]

    def qr(self) -> str:
        """The address as a QR code (SVG) for the tablet's camera. It carries the numeric address:
        that one works on every network, the .local name only where Bonjour does."""
        if not self.server:
            return ""
        import io

        import segno
        out = io.BytesIO()
        segno.make(self.urls()[-1], error="m").save(out, kind="svg", border=2, xmldecl=False, svgns=True,
                                                    omitsize=True, dark="#1b1a17", light="#ffffff")
        return out.getvalue().decode()

    def switch(self, on: bool) -> None:
        if on and not self.server:
            address = self.address()
            if not address:
                raise ValueError("This computer is not connected to a network.")
            self.server = Server((address, self.port), Handler)
            self.server.shared = True
            threading.Thread(target=self.server.serve_forever, daemon=True).start()
        elif not on and self.server:
            server, self.server = self.server, None
            threading.Thread(target=server.shutdown, daemon=True).start()
            server.server_close()


SHARING: Sharing | None = None


# ---------------------------------------------------------------- HTTP

class Server(ThreadingHTTPServer):
    daemon_threads = True
    allow_reuse_address = True
    shared = False


class Handler(BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"

    def log_message(self, *args) -> None:
        pass

    # -- helpers
    def on_this_mac(self) -> bool:
        return not self.server.shared and self.client_address[0] in ("127.0.0.1", "::1")

    def json(self, data, status: int = 200) -> None:
        body = json.dumps(data).encode()
        self.send_response(status)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(body)

    def fail(self, status: int, message: str) -> None:
        self.json({"error": T(message)}, status)

    def body(self) -> dict:
        length = int(self.headers.get("Content-Length") or 0)
        try:
            return json.loads(self.rfile.read(length) or b"{}")
        except ValueError:
            return {}

    def file(self, path: Path, cache: bool = False) -> None:
        if not path.is_file():
            return self.fail(404, "Not found")
        size = path.stat().st_size
        kind = mimetypes.guess_type(path.name)[0] or "application/octet-stream"
        if path.suffix == ".m4a":
            kind = "audio/mp4"
        start, end = 0, size - 1
        span = re.match(r"bytes=(\d*)-(\d*)", self.headers.get("Range") or "")
        if span and (span[1] or span[2]):
            if span[1]:
                start = int(span[1])
                end = min(int(span[2]), size - 1) if span[2] else size - 1
            else:
                start = max(0, size - int(span[2]))
            if start > end or start >= size:
                self.send_response(416)
                self.send_header("Content-Range", f"bytes */{size}")
                self.send_header("Content-Length", "0")
                self.end_headers()
                return
            self.send_response(206)
            self.send_header("Content-Range", f"bytes {start}-{end}/{size}")
        else:
            self.send_response(200)
        self.send_header("Content-Type", kind + ("; charset=utf-8" if kind.startswith("text/") or "javascript" in kind else ""))
        self.send_header("Content-Length", str(end - start + 1))
        self.send_header("Accept-Ranges", "bytes")
        self.send_header("Cache-Control", "max-age=3600" if cache else "no-cache")
        self.end_headers()
        if self.command == "HEAD":
            return
        with path.open("rb") as handle:
            handle.seek(start)
            left = end - start + 1
            while left > 0:
                chunk = handle.read(min(65536, left))
                if not chunk:
                    break
                try:
                    self.wfile.write(chunk)
                except (BrokenPipeError, ConnectionResetError):
                    return
                left -= len(chunk)

    def events(self) -> None:
        self.send_response(200)
        self.send_header("Content-Type", "text/event-stream")
        self.send_header("Cache-Control", "no-store")
        self.send_header("Connection", "close")
        self.end_headers()
        q = HUB.join()
        try:
            if HUB.last:
                self.wfile.write(f"data: {json.dumps(HUB.last)}\n\n".encode())
                self.wfile.flush()
            while True:
                try:
                    message = q.get(timeout=15)
                    self.wfile.write(f"data: {json.dumps(message)}\n\n".encode())
                except queue.Empty:
                    self.wfile.write(b": still here\n\n")
                self.wfile.flush()
        except (BrokenPipeError, ConnectionResetError, OSError):
            pass
        finally:
            HUB.leave(q)
            self.close_connection = True

    # -- routes
    def do_HEAD(self) -> None:
        self.do_GET()

    def do_GET(self) -> None:
        url = urlparse(self.path)
        path, query = unquote(url.path), parse_qs(url.query)
        if path == "/":
            return self.file(STATIC / "index.html")
        if path.startswith("/static/"):
            target = (STATIC / path[8:]).resolve()
            return self.file(target) if STATIC in target.parents else self.fail(404, "Not found")
        match = re.fullmatch(r"/fonts/(C059-[A-Za-z]+\.otf)", path)
        if match:
            return self.file(FONTS / match[1], cache=True) if FONTS else self.fail(404, "Not found")
        if path == "/favicon.ico":
            return self.file(STATIC / "icon.svg", cache=True)
        if path == "/api/events":
            return self.events()
        if path == "/api/status":
            return self.json({"this_mac": self.on_this_mac(), "sharing": bool(SHARING and SHARING.server),
                              "urls": SHARING.urls() if SHARING and self.on_this_mac() else [],
                              "qr": SHARING.qr() if SHARING and self.on_this_mac() else "",
                              "claude": bool(claude_path()), "max_level": ladder.MAX_LEVEL, "language": language()})
        if path == "/api/library":
            return self.json(library())
        if path == "/api/sources":
            return self.json(sources()) if self.on_this_mac() else self.fail(403, "Adding songs works on the Mac itself.")
        if path == "/api/sources/page":
            if not self.on_this_mac():
                return self.fail(403, "Adding songs works on the Mac itself.")
            image = thumbnail(query.get("pdf", [""])[0], int(query.get("page", ["1"])[0]), "large" in query)
            return self.file(image, cache=True) if image else self.fail(404, "No such page")
        if path == "/api/progress":
            slug = query.get("song", [""])[0]
            return self.json(runs_of(load_progress(), slug, cli.version_for(cli.load_profile(), slug)))
        match = re.fullmatch(r"/api/jobs/(\w+)", path)
        if match:
            job = JOBS.get(match[1])
            return self.json(job.view()) if job else self.fail(404, "No such job")
        if path == "/api/jobs":
            return self.json([j.view() for j in JOBS.values() if j.status == "running"])
        match = re.fullmatch(r"/api/song/([a-z0-9-]+)", path)
        if match:
            if match[1] not in cli.slugs():
                return self.fail(404, "No such song")
            return self.json(song_info(match[1], cli.load_profile(), full=True))
        match = re.fullmatch(r"/media/([a-z0-9-]+)/(\d+)/chords/(score\.json|page-(?:de|en)-\d+\.svg|sheet-(?:de|en)\.pdf|(?:full|rh|lh)\.m4a)", path)
        if match:
            slug, level = match[1], int(match[2])
            if slug not in cli.slugs() or not cli.has_chords(slug):
                return self.fail(404, "Not found")
            return self.file(cli.chords_folder(slug, level, cli.load_profile()) / match[3])
        match = re.fullmatch(r"/media/([a-z0-9-]+)/(\d+)/([\w.-]+)", path)
        if match:
            slug, level, name = match[1], int(match[2]), match[3]
            if slug not in cli.slugs():
                return self.fail(404, "Not found")
            version = cli.version_for(cli.load_profile(), slug)
            folder = appdata.folder(cli.WORK, slug, level, version)
            if name in ("full.m4a", "sheet.pdf", "sung.pdf"):
                try:
                    title = cli.meta_of(slug)["title"]
                except Exception:
                    return self.fail(404, "Not found")
                if name == "sung.pdf":
                    return self.file(cli.sung_pdf(title, level, version))
                base = cli.out_base(title, level, version)
                return self.file(base.with_suffix(".m4a" if name == "full.m4a" else ".pdf"))
            if re.fullmatch(r"score\.json|(?:page|sung)-\d+\.svg|[rl]h\.m4a", name):
                return self.file(folder / name)
        self.fail(404, "Not found")

    def mouth(self) -> None:
        """One camera picture in, the opening of the mouth out. The picture is measured and forgotten."""
        length = int(self.headers.get("Content-Length") or 0)
        if not self.on_this_mac():
            return self.fail(403, "This works on the Mac itself, not from a shared screen.")
        if not 0 < length <= 2_000_000:
            return self.fail(400, "Not a picture.")
        picture = self.rfile.read(length)
        try:
            return self.json({"open": MOUTH.measure(picture)})
        except RuntimeError as error:
            return self.fail(501, str(error))

    def recording(self) -> None:
        """Keep the microphone sound of one run (a wav) and what the listener made of it (JSON), so the
        listening can be tuned on the player's own piano. Only this Mac, only when the player asks."""
        query = parse_qs(urlparse(self.path).query)
        length = int(self.headers.get("Content-Length") or 0)
        if not self.on_this_mac():
            return self.fail(403, "This works on the Mac itself, not from a shared screen.")
        slug, part = query.get("song", [""])[0], query.get("part", ["wav"])[0]
        stamp = query.get("stamp", [""])[0]
        if not re.fullmatch(r"[a-z0-9-]+", slug) or not re.fullmatch(r"[0-9-]{8,20}", stamp) or part not in ("wav", "json") \
                or not 0 < length <= 150_000_000:
            return self.fail(400, "Not a recording.")
        folder = cli.WORK / "recordings"
        folder.mkdir(parents=True, exist_ok=True)
        target = folder / f"{slug}-{stamp}.{part}"
        target.write_bytes(self.rfile.read(length))
        return self.json({"file": str(target.relative_to(cli.ROOT))})

    def do_POST(self) -> None:
        if urlparse(self.path).path == "/api/recording":
            return self.recording()
        if urlparse(self.path).path == "/api/mouth":
            return self.mouth()
        path, data = urlparse(self.path).path, self.body()
        try:
            if path == "/api/session":
                HUB.send(data)
                return self.json({"ok": True})
            if path == "/api/progress":
                slug, level = str(data.get("song", "")), int(data.get("level", 0))
                if not SLUG.match(slug) or not 1 <= level <= cli.ORIGINAL:
                    return self.fail(400, "Unknown song or level")
                return self.json(add_run(slug, level, dict(data.get("run") or {})))
            if path == "/api/level":
                slug, level = str(data.get("song", "")), int(data.get("level", 0))
                if slug not in cli.slugs() or not 1 <= level <= cli.top_level(slug):
                    return self.fail(400, "Unknown song or level")
                set_level(slug, level, str(data.get("note", "")))
                return self.json({"ok": True})
            if path == "/api/version":
                slug, version = str(data.get("song", "")), str(data.get("version", ""))
                if slug not in cli.slugs() or version not in cli.versions(slug):
                    return self.fail(400, "This song has no such version")
                set_version(slug, version)
                HUB.send({"type": "library"})
                return self.json({"ok": True})
            if path == "/api/folder":
                slug, folder = str(data.get("song", "")), " ".join(str(data.get("folder", "")).split())[:40]
                if slug not in cli.slugs():
                    return self.fail(400, "Unknown song")
                set_folder(slug, folder)
                HUB.send({"type": "library"})
                return self.json({"ok": True})
            if path == "/api/language":
                lang = str(data.get("language", ""))
                if lang not in words.LANGS:
                    return self.fail(400, "Unknown language")
                set_language(lang)
                HUB.send({"type": "language", "language": lang})
                return self.json({"language": lang})
            if not self.on_this_mac():
                return self.fail(403, "This works on the Mac itself, not from a shared screen.")
            if path == "/api/share":
                SHARING.switch(bool(data.get("on")))
                return self.json({"sharing": bool(SHARING.server), "urls": SHARING.urls(), "qr": SHARING.qr()})
            if path == "/api/ingest":
                pdf = SOURCES / str(data.get("pdf", ""))
                if pdf.parent != SOURCES or not pdf.exists():
                    return self.fail(400, "Unknown scan")
                first, last = int(data["first"]), int(data["last"])
                title = str(data.get("title", "")).strip()
                job = Job("ingest", T("Adding {title}", title=title))
                start(job, lambda j: ingest(j, pdf, first, last, title, str(data.get("composer", "")).strip(),
                                            str(data.get("tempo", "")).strip(), str(data.get("versions") or "simple"),
                                            " ".join(str(data.get("folder", "")).split())[:40]))
                return self.json(job.view())
            if path == "/api/build":
                slug = str(data.get("song", ""))
                if slug not in cli.slugs():
                    return self.fail(400, "Unknown song")
                job = Job("build", T("Building all levels of {title}", title=slug))
                start(job, lambda j: build_levels(j, slug, list(range(1, cli.top_level(slug) + 1))))
                return self.json(job.view())
            if path == "/api/check":
                slug = str(data.get("song", ""))
                if slug not in cli.slugs():
                    return self.fail(400, "Unknown song")
                if not claude_path():
                    return self.fail(409, "Claude Code is not installed on this computer. Install it from claude.com/claude-code, then try again.")
                job = Job("check", T("Claude Code checks {title}", title=slug))
                start(job, lambda j: check_with_claude(j, slug, str(data.get("notes", ""))))
                return self.json(job.view())
        except (KeyError, ValueError, TypeError) as error:
            return self.fail(400, str(error))
        self.fail(404, "Not found")


def serve(port: int = 8765, share: bool = False, open_browser: bool = True) -> None:
    global SHARING
    SHARING = Sharing(port)
    server = Server(("127.0.0.1", port), Handler)
    if share:
        SHARING.switch(True)
    if shutil.which("caffeinate"):  # the Mac must stay awake while it listens to the piano
        subprocess.Popen(["caffeinate", "-i", "-w", str(os.getpid())])
    threading.Thread(target=warm, daemon=True).start()  # so the first click on a long song does not wait
    url = f"http://localhost:{port}"
    print(f"Tastenleiter is running at {url}  (Ctrl+C stops it)", flush=True)
    for shared in SHARING.urls():
        print(f"  on the home network: {shared}", flush=True)
    if open_browser:
        threading.Timer(0.6, lambda: subprocess.run(["open", url])).start()
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("\nStopped.")
    finally:
        SHARING.switch(False)
        server.server_close()
