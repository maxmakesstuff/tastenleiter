# Tastenleiter

**Piano sheet music that meets you where you are.** Tastenleiter takes a piece you want to play
and arranges it on a ladder of 19 difficulty levels, from one note per hand up to the original
itself. You sight-read the level that fits today and step up a rung when it gets easy. Same
song, all the way from beginner to the real thing.

*Tastenleiter* is German for "ladder of keys".

![A song open in Tastenleiter: the level ladder on top, the sheet with fingerings, playback controls below](docs/images/song.png)

## What it does

- **19 levels of every song.** Each level changes exactly one thing: a new rhythm, one more sharp
  or flat, a busier left hand, a fuller right hand. Large print and four bars per line on the
  lower levels.
- **The original on top.** Where a piece is copied out in full, level 20 is the composer's text,
  and a second ladder thins that original out step by step instead of inventing an
  accompaniment. You switch between the two on the song.
- **Every level explains itself**: the chords the piece is built on, what the left hand does
  with them at this level, and where its pattern comes back.
- **Fingerings on every note that needs one**, the same every time you practise, and the black
  keys of the key signature spelled out above each page (`fis, cis`).
- **A recording of every level** played on a sampled grand piano with pedal. Slow it down, mute a
  hand, loop a few bars, scrub through it, click a note to start there.
- **Play mode.** The app listens while you play, over a USB cable from a digital piano or through
  the microphone. It scrolls the sheet, shows where you are, marks slips and tells you whether
  your tempo is steady.
- **Practice log.** Bars that keep going wrong are marked on the sheet. After two clean, even
  runs the app offers the next level.
- **A tablet as the music stand.** An iPad on the same Wi-Fi shows the sheet and follows along
  while the computer listens.
- **German and English.** The app, the explanations and the words on the sheets come in both
  languages; German is the default, a switch on the start page changes it.
- **Your own scans.** Read a scanned PDF into a song with optical music recognition, then build
  all levels from it.

| The library | Play mode |
|---|---|
| ![Song library](docs/images/library.png) | ![Play mode following the player](docs/images/play-mode.png) |

The same four bars of Beethoven's *Ode to Joy* on level 1, level 9 and level 19:

![Level 1](docs/images/level-01.png)
![Level 9](docs/images/level-09.png)
![Level 19](docs/images/level-19.png)

## Quick start

Tastenleiter runs on your own computer. It was built and tested on macOS; see
[Getting started](docs/getting-started.md) for Linux notes and the optional parts.

```
brew install uv lilypond poppler fluid-synth ffmpeg
git clone https://github.com/maxmakesstuff/tastenleiter.git
cd tastenleiter
uv run sheet build --all     # arranges the example songs on all 19 levels (a few minutes)
uv run sheet app             # opens http://localhost:8765
```

Use Chrome if you want to connect a digital piano over USB.

## Example songs

Twenty-one public-domain pieces are included, so there is something to play right away:

| Song | Composer |
|---|---|
| Ode to Joy | Ludwig van Beethoven |
| Für Elise (opening section; also complete, with the original and the arranged ladder) | Ludwig van Beethoven |
| Minuet in G (also complete, with the original and the arranged ladder) | Christian Petzold |
| Lullaby (Wiegenlied) | Johannes Brahms |
| The Entertainer (first strain) | Scott Joplin |
| Amazing Grace | Traditional |
| Greensleeves | Traditional |
| Silent Night (*) | Franz Xaver Gruber |
| Jingle Bells (*) | James Lord Pierpont |
| O Tannenbaum (*) | Traditional |
| O du fröhliche (*) | Sicilian melody |
| Joy to the World (*) | Lowell Mason, after Handel |
| Deck the Halls (*) | Traditional Welsh |
| We Wish You a Merry Christmas (*) | Traditional English |
| Hark! The Herald Angels Sing (*) | Felix Mendelssohn Bartholdy |
| Adeste Fideles (*) | attributed to John Francis Wade |
| O Holy Night (*) | Adolphe Adam |
| Carol of the Bells (*) | Mykola Leontovych |
| Rondo alla Turca (theme and refrain; also complete, with the original and the arranged ladder) | Wolfgang Amadeus Mozart |
| Nocturne in E flat, Op. 9 No. 2 (theme and middle phrase) | Frédéric Chopin |
| Adagio cantabile from the Sonata "Pathétique" (theme; also complete, with the original and the arranged ladder) | Ludwig van Beethoven |

(*) Christmas carols, each with both ladders, all but Carol of the Bells with words to sing along. The piano settings were written for Tastenleiter, so level 20 is
that setting and not a historic edition. O Holy Night keeps Adam's harmony and accompaniment, fitted to two hands.

Each one is a small text file in [`songs/`](songs): the tune and the chords, nothing about
difficulty. Writing your own takes a few minutes, see [Song format](docs/song-format.md).

## Documentation

- [Getting started](docs/getting-started.md): installing, the piano samples, the scan reader
- [Using the app](docs/using-the-app.md): listening, play mode, practice log, tablet
- [The ladder](docs/the-ladder.md): what each of the 19 levels adds
- [The original and the arranged ladder](docs/the-original.md): level 20, the second ladder, the explanations, writing a complete copy
- [Song format](docs/song-format.md): writing a song by hand
- [Command line](docs/command-line.md): every `sheet` command
- [How it works](docs/how-it-works.md): arranger, fingering, engraving, score following
- [Credits](docs/credits.md): the people and projects this stands on
- [Contributing](CONTRIBUTING.md)

## A word on copyright

Tastenleiter can read scans of printed music. Most printed music is under copyright, and so is
an arrangement made from it. Use those for your own practice and keep them to yourself. The
repository ignores scans, generated sheets and every song file that is not explicitly listed as
public domain, so they cannot be committed by accident.

## Credits

Tastenleiter is glue around excellent free software: [LilyPond](https://lilypond.org) engraves
the sheets, [Audiveris](https://github.com/Audiveris/audiveris) reads the scans,
[FluidSynth](https://www.fluidsynth.org) plays the
[Salamander Grand Piano](https://freepats.zenvoid.org/Piano/acoustic-grand-piano.html) by
Alexander Holm, and the fingering model follows Parncutt et al. (1997). The full list is in
[Credits](docs/credits.md).

Built by [maxmakesstuff](https://github.com/maxmakesstuff) together with
[Claude Code](https://claude.com/claude-code).

## License

[MIT](LICENSE) for the code and the example song files. The piano samples and the other tools
keep their own licenses, see [Credits](docs/credits.md).
