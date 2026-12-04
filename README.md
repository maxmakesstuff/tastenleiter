# Tastenleiter

Piano music you want to play, turned into sheets you can sight-read today, on a ladder of 19
levels from "one finger at a time" to close to the original. One song, many rungs: when a level
gets too easy, you step up.

The scans, the arrangements made from them and their song files stay on this computer. They are
copyrighted and are not part of this repository.

## Start

Double-click `Tastenleiter.command`, or in a terminal:

```
uv run sheet app            # opens http://localhost:8765 in the browser
uv run sheet app --share    # also reachable from an iPad on the same Wi-Fi
```

Use Chrome on the Mac: it is the browser that can read a piano over USB.

## What the app does

- **Your songs.** Every song with its 19 levels. The ladder across the top switches levels; the
  dot marks your own level, and a dotted rung is a level that changes nothing for this song.
- **Listen.** Play the recording of a level, slow it down to 50 %, mute one hand, repeat a few
  bars. Click a note to start from there. The space bar plays and pauses.
- **Play mode.** The app follows your playing, scrolls the sheet, shows the note you are at and
  marks slips. It reads your tempo against your own pulse (steady, getting faster, slowing down)
  and against the written tempo. "Wait for the right note" holds the cursor until you hit it.
  - *USB piano* (recommended): connect the Clavinova's USB TO HOST socket to the Mac. Every key
    of both hands is checked.
  - *Microphone*: no cable needed. It follows the tune well, hears chords and the left hand less
    reliably, and only marks wrong notes it is sure about. On the busiest levels it
    keeps its place by your tempo and judges less; the cable is the exact way.
- **Practice log.** Every run through play mode is kept: notes right, tempo, how even the pulse
  was. Bars that keep going wrong get a red dot on the sheet and can be repeated with one click.
  After two clean, even runs the app offers the next level.
- **Song text.** If the scan had words, "Show song text" opens them next to the sheet. Words only,
  no notes for the singer.
- **Add a song.** Put a scanned PDF into `1_Sources/ComplexSheetMusic`, choose its pages in the
  app and press "Create all levels". The result is a machine reading and is marked as not checked.
  "Check with Claude Code" starts Claude Code in the background to compare it with the scan and
  fix it (Claude Code must be installed on the Mac).
- **iPad as the sheet.** Switch on "iPad" on the start page (or start with `--share`) and open
  the address shown there in Safari on the iPad. The iPad shows the sheet, plays recordings and
  can start play mode; the Mac next to the piano does the listening. Adding songs and the Claude
  Code check only work on the Mac itself. Keep the Mac awake and the browser window open.

## Setting up another computer

```
brew install uv lilypond poppler fluid-synth ffmpeg
```

plus Audiveris (scan reading) and the piano samples; `CLAUDE.md` has the details. Then
`uv sync` and `uv run sheet app`.

## Tests

```
uv run pytest -q                       # arranger, importer, app server
node --test tests/js/*.test.mjs        # score follower
node tests/js/suite.mjs                # microphone listener on recordings (needs built levels)
```

The whole command line (`uv run sheet --help`) and how the arranger works are described in
`CLAUDE.md`.
