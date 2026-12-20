# The original and the arranged ladder

A piano teacher looked at the first version of Tastenleiter and said two things. The top of the
ladder should be the piece itself, not an arrangement of it. And a learner should understand what
the left hand is doing: that it is the same harmony on every level, shown in part at the bottom
and in full at the top. This page describes what came of that.

## Two ways to climb

| | Simple | Arranged from the original |
|---|---|---|
| Made from | the tune and the chord symbols (`songs/<song>.song`) | a complete copy of the piece (`songs/<song>.score`) |
| Left hand | a pattern built from the chords: bass notes, fifths, broken chords, arpeggios | the composer's own left hand, more of it at every step |
| Right hand | the tune, later with chord notes under it | the tune, later with the notes the composer wrote under it |
| Good for | songs, lead sheets, anything you only have a tune and chords for | piano pieces, where the accompaniment is part of the music |

A song can have one or both. In the app a switch on the song (and next to it in the song list)
chooses which one you see; the choice is remembered per song and every screen follows it.

Both ladders climb the same 19 steps and share their first six levels note for note: up to there
the left hand plays bass notes only. From level 7 they part:

| Left-hand step | Simple | Arranged |
|---|---|---|
| 4 | open fifths on every chord | the original's bass with the note it most uses above it, held |
| 5 | root and fifth alternating | the original's bass, then its chord |
| 6 | broken chords in quarter notes | the original left hand, only what falls on the beats |
| 7 | broken chords in eighth notes | the original left hand on beats and half beats |
| 8 | flowing arpeggios | the original left hand, every note |

## Level 20: the original

Where a complete copy exists, the ladder has one more rung, marked "Original". It is the piece as
written: both hands, second voices, triplets, grace notes, ornaments. Everything else works as on
the other levels: the recording, play mode, the cover for sight reading, the practice log.

Not written yet: repeats. A piece is written out once through, the way it is played.

## "Explain this level"

Every level comes with a short text, opened with "Explain this level" on the song:

- **The harmony**: the chords the piece is built on, which one is home, and where the chords of
  the opening come back.
- **What the left hand does** at this level, why, and the first bars as an example.
- **Where it repeats**: bars that share a left-hand shape or are note for note the same.
- **The right hand**, **what is new** since the level below, and what stays the same on every
  level.

The text is worked out from the notes of that level. It is there to help you see patterns: the
bass note you hold at level 1 is the first note of the arpeggio at level 19 and the bass of the
original.

## Writing a complete copy

A `.score` file holds the whole piece as text. A line `chords |` opens a bar, then one line per
voice:

```
title: Minuet in G
composer: Christian Petzold (c. 1725)
key: G
time: 3/4
tempo: 112
---
G |
r: D5:q G4:e A4:e B4:e C5:e
l: <B3 D4>:h A3:q
l2: G3:h S:q
G/B |
r: D5:q G4:q G4:q
l: B3:h.
```

- `r:` and `l:` are the hands; `r2:`, `l2:` are further voices of that hand (a held note under
  moving ones, for example).
- Notes, durations and chord symbols as in the [song format](song-format.md), plus `x` for a
  sixty-fourth. `<B3 D4>:h` is a chord, `R:q` a rest, `S:q` a silent filler for a voice that is
  not there for part of the bar, `R:bar` a rest for the whole bar.
- Every voice must fill its bar exactly. The first bar may be a pickup.
- Ties: `C4:q~` (the whole chord) or `<C4~ E4>:q` (one note of it).
- Triplets: `3{ C4:e D4:e E4:e }`; other groups as `5:4{ ... }`.
- Grace notes: `g{ B4:e } A4:h.`
- Before a note: `!p !mf !f !sf !fz !< !> !!` for dynamics and hairpins, `!mordent !prall !trill
  !turn`, `!accent`, `!ten` (tenuto), `!arp` (rolled chord), `!ped` and `!ped-up` for the pedal,
  `!bass` or `!treble` for a clef change, `(` to open a slur. After a note: `)` closes the slur,
  `'` is staccato, `^` a fermata.
- 8va: write the notes at the pitch they sound, put `!8va` before the first one and `!loco`
  before the first note after the passage (`!8vb` for an octave lower). The sign only changes
  how the notes are printed.
- The chord line is your analysis of the harmony. The low levels and the explanations are built
  on it, so use slash chords where the bass is not the root (`G/B`).

`uv run sheet preview <song> --original` renders the file so you can compare it with your
source. `uv run python tests/against_midi.py <song> reference.mid` compares its notes with a
MIDI file of the piece.

You can also start from a machine reading:

```
uv run sheet import book.pdf 12 14 --slug my-piece --versions arranged   # from a scan
uv run sheet import piece.musicxml --slug my-piece --versions arranged   # from a notation program
```

`--versions` takes `simple` (the tune and chords only), `arranged` (the complete piano part) or
`both`. A scan read by machine is a draft: bars whose voices did not add up are marked in the
file, and the others need a look too.
