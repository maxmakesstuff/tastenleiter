# Song format

A song is one text file, `songs/<slug>.song`: the tune as a single line and the chords. Nothing
about difficulty goes in here; the levels are worked out from it.

```
title: The Entertainer
composer: Scott Joplin (1902)
key: C            # C, G, Bb, F#m ...
time: 4/4
tempo: 84         # quarter notes per minute (optional)
mood: Not fast    # tempo text printed on the sheet (optional)
---
# one line per bar:  chords | melody
- | D4:e D#4:e                       # a short first bar is a pickup
C | E4:e C5:q E4:e C5:q E4:e C5:e~   # ~ ties into the next note of the same pitch
C G7 | C5:e D5:e E5:q B4:e D5:q C5:e~
@key F                               # key change from here on
@time 3/4                            # time change from here on
```

## Notes

- Pitch in scientific notation: `C4` is middle C, `F#4`, `Bb3`. `R` is a rest.
- Duration after the colon: `w` whole, `h` half, `q` quarter, `e` eighth, `s` sixteenth,
  `t` thirty-second. A dot lengthens by half: `q.`
- `~` after a note ties it to the next note of the same pitch.
- Each bar must add up to the time signature. The parser names the line if one does not. Only
  the first bar may be shorter (a pickup).

## Chords

- Several chords in a bar are spread evenly: `C G7` gives each half a bar.
- `.` holds a slot: `C . . G7` puts G7 on beat 4 of a 4/4 bar.
- `G7@3` puts a chord on a specific beat.
- `-` means no chord.
- Slash chords name the bass note: `D/F#`.
- Extensions (`maj7`, `9`, `sus4`) are kept as text and reduced to triads for the left
  hand.

## Other lines

- `@key F` and `@time 3/4` change key or time from the next bar on.
- `#` starts a comment line; two spaces and `#` after a bar start an end-of-line comment.

## Tips

- Write the tune in the octave it should be read in at the original level. Lower levels
  transpose it themselves.
- Leave out fills. If the accompaniment plays between two phrases, the tune should rest or hold
  there, or it never breathes.
- For pieces in 2/4, 3/8, 6/8 or cut time full of short notes, write doubled note values, as
  easy editions do (`greensleeves.song` and `silent-night.song` are examples).
- Triplets are not supported yet. Write triplet quarters as `e. e. e`.
- Check your work: `uv run sheet preview <slug>` renders the song file as it is.

## The whole piece instead of tune and chords

A `.song` file is a skeleton. To have the original as the top of the ladder, and levels that are
thinned out from it, write the complete piece into a `.score` file next to it:
[The original and the arranged ladder](the-original.md).

## Song text

`songs/<slug>.lyrics.txt` holds optional words: plain text, a blank line between verses. Lines
starting with `#` are shown as small print (source, author).

## Sharing a song

The repository ignores every file in `songs/` unless it is on the allow-list in `.gitignore`.
That is on purpose: a song file made from a copyrighted edition must not end up in a public
repository. Only add public-domain pieces to the list.

## Words under the notes (`songs/<slug>.sing`)

One syllable for every note of the tune, `|` between bars. Bars in which no note begins are left out.

```
# Joseph Mohr (1816). Public domain. One syllable for every note of the tune.
Stil-_-le | Nacht, | hei-li-ge | Nacht!
```

`-` divides a word (over a bar line: `to-| -night`), `_` holds the syllable for one more note, `.` is
a note without words. A bar with too many or too few syllables is reported with its number.
Where the tune of the `.score` has other notes than the `.song`, `songs/<slug>.arranged.sing` holds the
words for the arranged ladder and the original.

For songs imported from a scan with a sung line, `uv run sheet underlay <song>` writes a draft of these
files on a Mac: it reads each syllable and the note it stands under from the scan. Proofread it;
`--force` writes it anew and loses corrections. `uv run sheet build` adds the words to every level it builds; `uv run sheet sing <song>` adds them to
levels that are already built, without making the recordings again.
