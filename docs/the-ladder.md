# The ladder

Difficulty has four independent dimensions. Each level raises exactly one of them by one step,
so you always know what is new.

| Dimension | Steps |
|---|---|
| **Rhythm** | quarter notes only → paired eighths → dotted quarter → syncopation and ties → sixteenths → the original rhythm |
| **Key** | no key signature → up to 1, 2, 3 sharps or flats → the original key with its modulations |
| **Left hand** | one held note per bar → two per bar → one per chord → open fifths → root and fifth alternating → broken chords in quarters → in eighths → flowing arpeggios |
| **Right hand** | the tune alone → one harmony note on chord changes → two |

This is the simple ladder. Songs that are copied out in full have a second one, arranged from
the original, and the original itself as level 20: see
[The original and the arranged ladder](the-original.md).

## The 19 levels

| Level | Adds |
|---|---|
| 1 | Quarter notes and longer, no key signature, one held bass note per bar, tune alone |
| 2 | Eighth notes in pairs on the beat |
| 3 | Held bass notes, up to two per bar |
| 4 | Dotted quarter + eighth |
| 5 | A bass note on every chord change |
| 6 | Up to 1 sharp or flat |
| 7 | Open fifths in the left hand |
| 8 | Syncopation and ties across beats |
| 9 | Root and fifth alternating |
| 10 | Up to 2 sharps or flats |
| 11 | Broken chords in quarter notes |
| 12 | One harmony note under the tune on chord changes |
| 13 | Sixteenth notes |
| 14 | Up to 3 sharps or flats |
| 15 | Broken chords in eighth notes |
| 16 | The original key, modulations kept |
| 17 | The original rhythm of the tune |
| 18 | Two harmony notes on chord changes and downbeats |
| 19 | Flowing left-hand arpeggios up to the tenth |

`uv run sheet ladder` prints the same list from the code.

Level 3 is roughly where a first-year method book ends. New songs start at level 4; change
`level:` in `profile.yaml` to start elsewhere.

## Layout follows the level

Levels 1 to 9 are printed large with four bars per line. Above that the staff shrinks in steps
and LilyPond decides how many bars fit.

## What happens below the original key

Below level 16 the song is transposed into a key the level allows, chosen so the tune sits well
on the staff, and modulations are removed. Notes that land far outside the comfortable range
move by an octave, and awkward spellings after transposing are renamed (F flat becomes E).

## Some steps change nothing

A song in C major gains nothing from "up to 1 sharp or flat". The app shows such levels with a
dotted rung.

## Adjusting it

- **Too easy / too hard**: `uv run sheet harder <song>` or `easier`, or "Make level N my level"
  in the app.
- **One dimension bothers you**: pin it. `uv run sheet pin lh=2` freezes the left hand at step 2
  on every level; `--song <slug>` limits that to one song; `lh=off` releases it.
- **The order feels wrong**: the ladder is the list `LADDER` in `src/sheetmaker/ladder.py`.
  Reorder or split steps there.
