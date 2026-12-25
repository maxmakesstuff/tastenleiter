# How it works

```
songs/x.song ──► skeleton ──► arrange (per level) ──► engrave ──► LilyPond ──► PDF, SVG, MIDI
                                   │                                 │
                                   ├──► fingering                    └──► app data (timing per note)
                                   └──► perform ──► FluidSynth ──► recording
```

Everything is deterministic: the same song file and level always produce the same page.

## From song to arrangement

`skeleton.py` parses the song file into bars, melody notes and chord events. All times are exact
fractions of a quarter note. `cli.arrange` then applies the level's four settings:

1. **Key** (`simplify.choose_key`): transpose into a key the level allows, choosing the one where
   the tune fits the staff best. `fold_range` moves stray notes by octaves, `respell` renames
   notes that landed on double accidentals.
2. **Rhythm** (`simplify.simplify_rhythm`): snap the tune to the level's grid and straighten
   syncopation the level does not allow yet.
3. **Right hand** (`simplify.add_harmony`): add chord notes under the tune.
4. **Left hand** (`lefthand.build`): one pattern per level, always below the tune.

## Fingering

`fingering.py` chooses fingers for each hand by dynamic programming: the cheapest path through
all finger choices for the whole piece. Costs follow the model of Parncutt, Sloboda, Clarke,
Raekallio and Desain (1997): comfortable and maximal spans between finger pairs, penalties for
the weak fourth finger, thumbs on black keys and crossings, weighted here towards staying in a
five-finger position. The left hand is the right hand mirrored. Only fingers the reader cannot
derive are printed.

## Engraving

`engrave.py` splits durations into readable note values and writes LilyPond source. LilyPond
runs twice: a probe run with every bar labelled shows where the page breaks fall, and the real
run pins them there and puts the black-key reminder above the first bar of each page. For the
app, LilyPond also writes SVG in which every note head carries an id.

## The recording

`audio.py` turns the arrangement into a performance before any sound is made: the tune voiced
above the accompaniment, bar accents, phrases that grow towards their long note, slightly rolled
chords, a slowing ending, and the sustain pedal changed with every harmony. FluidSynth renders
it on the Salamander Grand Piano; ffmpeg levels and compresses it. One recording is made per
hand, so the app can mute either.

## Reading scans

`scan.py` pulls the page image out of the PDF, scales it, whitens the binding shadow and runs
Audiveris, which exports MusicXML. `importer.py` reduces that to a song file: it rebuilds the
timing from the page layout (notes printed in one column sound together), takes the top line of
the upper staff as the tune, and infers chords from the notes sounding in each half bar. Bars it
is unsure about are listed for checking. `lyrics.py` reads the words with the Mac's own text recognition (Tesseract elsewhere)
and mends plain misreadings with a word list.

## The app

A local web server from Python's standard library (`app/server.py`) and a page without a build
step (`app/static/`, plain JavaScript modules).

**Following the player** (`follower.js`): the score is cut into steps, the notes of both hands
that start together. A wrong key is marked and the piece goes on; a corrected or skipped note is
recognised; the tempo is judged against the player's own pulse. A USB piano feeds it key presses
through Web MIDI.

**The microphone** (`ears.js`) does not transcribe. For every short frame of sound it asks one
question: is the sound that was just added explained by a note the score expects now or soon? It
compares the added power at the harmonics of each expected note with what chance would give.
It calls a wrong note only on a clear, strong, single pitch, and ignores anything below a
whisper or far below the piano's recent loudness. Before it believes any note it waits 70 ms
and checks that the sound stayed on the pitch of that key and kept ringing: a piano does, a
talking voice or a thump does not. While it waits for your first note it also measures how loud the
room itself is, and ignores anything close to that.

**Second screens**: the computer listens, a tablet shows. Every screen reports through one
endpoint and hears the others over server-sent events. The shared server is a second socket that
is only open while sharing is on; adding songs, the Claude Code check and the sharing switch
are refused there.

## Tests and measuring

```
uv run pytest -q                    # arranger, importer, fingering, server
node --test tests/js/*.test.mjs     # follower and listener logic
uv run python tests/make_take.py    # render a learner's take: slower, wrong notes, stalls
node tests/js/suite.mjs             # how well the listener followed those takes
```

`tests/browser/` holds end-to-end runs with Playwright (a recording fed in as the microphone,
the tablet side in WebKit). Tune the listener with recordings, not by feel.

## Not supported yet

In the levels below the original: triplets (snapped to sixteenths), two-voice writing, grace
notes, dynamics and slurs. The original (level 20) has them, and 8va signs and pedal marks too.
Nowhere yet: repeats and voltas (a piece is written out the way it is played).
