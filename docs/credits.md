# Credits

Tastenleiter is a thin layer on the work of many people. Thank you.

## Software it runs on

| Project | Role | License |
|---|---|---|
| [LilyPond](https://lilypond.org) | engraves every sheet (PDF, SVG, MIDI) | GPL-3.0 |
| [Audiveris](https://github.com/Audiveris/audiveris) | optical music recognition for scans | AGPL-3.0 |
| [Tesseract OCR](https://github.com/tesseract-ocr/tesseract) | reads song texts from scans where Apple's text recognition is not available | Apache-2.0 |
| [FluidSynth](https://www.fluidsynth.org) | plays the recordings | LGPL-2.1 |
| [FFmpeg](https://ffmpeg.org) | levels and compresses the recordings | LGPL/GPL |
| [Poppler](https://poppler.freedesktop.org) | PDF pages and text positions | GPL |
| [uv](https://docs.astral.sh/uv/) | Python and packages | MIT/Apache-2.0 |
| [NumPy](https://numpy.org), [Pillow](https://python-pillow.org), [PyYAML](https://pyyaml.org) | image clean-up, audio fallback, settings | BSD, MIT-CMU, MIT |
| [Segno](https://github.com/heuer/segno) | draws the QR code for the tablet | BSD-3-Clause |
| [pytest](https://pytest.org), [Playwright](https://playwright.dev) | tests | MIT, Apache-2.0 |

These are separate programs that Tastenleiter calls; none of their code is included here.

## Sound

The recordings use the **Salamander Grand Piano** by Alexander Holm, a sampled Yamaha C5,
licensed [CC BY 3.0](https://creativecommons.org/licenses/by/3.0/), in the SF2 version prepared
by Roberto for the [FreePats project](https://freepats.zenvoid.org/Piano/acoustic-grand-piano.html).
The samples are not part of this repository; `soundfonts/salamander-readme.txt` is their
original readme. If you share recordings made with them, credit Alexander Holm.

## Ideas

- The fingering costs follow R. Parncutt, J. A. Sloboda, E. F. Clarke, M. Raekallio and
  P. Desain, "An ergonomic model of keyboard fingering for melodic fragments", *Music
  Perception* 14(4), 1997.
- The app's text face on the sheets is C059 by URW++, which ships with LilyPond.
- Browser features that make play mode possible: Web MIDI, Web Audio (AudioWorklet) and
  server-sent events.

## Music

The example songs are in the public domain: works by Ludwig van Beethoven, Johannes Brahms,
Christian Petzold, Franz Xaver Gruber and Scott Joplin, and the traditional tunes *Amazing
Grace* and *Greensleeves*. Song texts by Friedrich Schiller, John Newton, Joseph Mohr (English
by John Freeman Young) and from *Des Knaben Wunderhorn*. The song files were written for this
project and are covered by its MIT license.

## Made with

Designed and written by [maxmakesstuff](https://github.com/maxmakesstuff) in conversation with
[Claude Code](https://claude.com/claude-code) by Anthropic.
