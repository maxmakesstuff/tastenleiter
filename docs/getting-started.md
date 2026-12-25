# Getting started

Tastenleiter runs locally: a small Python program arranges and engraves the music, and a page in
your browser shows it. It was built and tested on macOS. The command line should work on Linux
with the same tools installed; the app's network sharing and the start script are Mac-specific
and untested elsewhere.

## 1. The basics

```
brew install uv lilypond poppler fluid-synth ffmpeg
git clone https://github.com/maxmakesstuff/tastenleiter.git
cd tastenleiter
uv sync
```

| Tool | Needed for |
|---|---|
| [uv](https://docs.astral.sh/uv/) | Python and the project's packages |
| [LilyPond](https://lilypond.org) (tested with 2.26) | engraving the sheets (PDF, SVG, MIDI) |
| [poppler](https://poppler.freedesktop.org) | reading page layouts and scan PDFs |
| [FluidSynth](https://www.fluidsynth.org) | the recordings |
| [ffmpeg](https://ffmpeg.org) | compressing the recordings |

On Debian or Ubuntu: `apt install lilypond poppler-utils fluidsynth ffmpeg`, and uv from its
[install page](https://docs.astral.sh/uv/getting-started/installation/).

## 2. Build the example songs

```
uv run sheet build --all
```

This arranges every song in `songs/` on all 19 levels. PDFs, recordings and MIDI files land in
`2_Output/<Title>/`; the app's copies in `work/app/`. It takes a few minutes. You can also skip
this and press "Create all levels" on a song in the app.

## 3. Start the app

```
uv run sheet app            # opens http://localhost:8765
uv run sheet app --share    # also reachable from a tablet on the same Wi-Fi
```

On a Mac you can double-click `Tastenleiter.command` instead.

Use Chrome or Edge if you want to connect a digital piano over USB: they are the browsers that
support Web MIDI. Everything else works in Safari and Firefox too.

## 4. Optional: the grand piano

Without piano samples the recordings fall back to a plain built-in synthesiser, and the build
says so. For the real sound, download `SalamanderGrandPiano-SF2-V3+20200602.tar.xz` from
[freepats.zenvoid.org](https://freepats.zenvoid.org/Piano/acoustic-grand-piano.html) (1.2 GB
unpacked) and put the `.sf2` file at `soundfonts/salamander-grand.sf2`. Then build again.

## 5. Optional: reading your own scans

To turn a scanned PDF into a song you need the optical music reader:

1. Install [Audiveris](https://github.com/Audiveris/audiveris/releases) into `/Applications`.
2. Download the full `eng.traineddata` from
   [tesseract-ocr/tessdata](https://github.com/tesseract-ocr/tessdata) into
   `~/Library/Application Support/AudiverisLtd/audiveris/tessdata/`. The Homebrew file lacks the
   legacy model Audiveris needs.
3. `brew install tesseract` if you also want the song text read from the scan and have no Xcode command line tools
   (`xcode-select --install`); with them the Mac's own, better text recognition is used.

Put the PDF into `1_Sources/ComplexSheetMusic/` and use "Add a song" in the app, or
`uv run sheet import` ([Command line](command-line.md)). The result is a machine reading: check
it against the scan before you trust it. Remember that scans of printed music are usually
copyrighted; keep them and what you make from them private.

## 6. Optional: Claude Code as proofreader

If [Claude Code](https://claude.com/claude-code) is installed, a freshly imported song gets a
"Check with Claude Code" button. It starts Claude Code in the background with a briefing to
compare the song file with the scan and correct it. Without Claude Code the button explains
that it needs to be installed.

## Where things live

| Path | What |
|---|---|
| `songs/*.song` | one text file per song: tune and chords |
| `songs/*.lyrics.txt` | optional song text |
| `2_Output/<Title>/` | finished PDFs, recordings and MIDI, one per level |
| `1_Sources/ComplexSheetMusic/` | your scans |
| `profile.yaml` | your level per song (written by the app and the command line) |
| `progress.json` | your practice log |
| `work/` | intermediate files, safe to delete |
