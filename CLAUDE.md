# Tastenleiter (AiMusicSheetMaker)

Turns piano music the player wants to play into arrangements they can sight-read today, and makes
them slightly harder each time the player says the last version was too easy. One song, many
levels: the same piece carries the player from beginner to the original.

## The player

- Instrument: piano, grand staff.
- Reference for what is sight-readable now: `1_Sources/CurrentSkill/` (photos of a beginner method
  book). That is roughly ladder level 3: quarter notes and paired eighths, five-finger positions,
  one held left-hand note per bar, no key signature, 3/4 and 4/4, large print, four bars per line.
- The player said they can do "a little harder than that", so new songs start at level 4
  (`profile.yaml`).
- Goal is sight-reading, not practising. When in doubt, err on the easy side and let them step up.

## Folders

| Path | What |
|---|---|
| `1_Sources/CurrentSkill/` | What the player can read now. Calibration only. |
| `1_Sources/ComplexSheetMusic/` | Music the player wants to play (scans). Read-only. |
| `songs/*.song` | One skeleton per song: melody + chord symbols. The source of the simple ladder. |
| `songs/*.score` | The complete piece, both hands with all voices. The source of the original (level 20) and of the arranged ladder. |
| `2_Output/<Title>/` | Finished PDFs, one per level, each with an `.m4a` to listen to (`audio.py`: a sampled grand piano played with pedal) and a `.mid` for notation apps. Generated, never edit. |
| `profile.yaml` | Current level per song, pins, feedback history. Written by the CLI. |
| `soundfonts/` | Piano samples for the listening copy (1.2 GB, git-ignored, see Listening copy). |
| `src/sheetmaker/app/` | Tastenleiter, the app: server and page. |
| `progress.json` | Practice runs recorded by the app. Git-ignored. |
| `work/` | LilyPond sources, previews, scan page images. Git-ignored, safe to delete. |
| `src/sheetmaker/` | The tool. `tests/` covers the rules. |

## Commands

Run everything with `uv run`. LilyPond (`brew install lilypond`) and poppler must be installed.

```
uv run sheet list                      # songs and their current level
uv run sheet ladder                    # all 19 levels, one change per step
uv run sheet words [song]              # rewrite explanations and page words of built levels (both languages), no engraving
uv run sheet build [song]              # engrave at the current level -> 2_Output
uv run sheet build song --level 7      # a specific level
uv run sheet build song --all          # the whole ladder: every version the song has, and the original
uv run sheet build song --level 7 --version arranged   # one level of the arranged ladder
uv run sheet build song --level 20     # the original (needs songs/song.score)
uv run sheet chords [song]             # the chord view (tune, words, chord names) of songs with words
uv run sheet underlay song            # draft songs/song.sing from the scan the song came from
uv run sheet sing [song]               # words (songs/song.sing) under the notes of built levels, recordings stay
uv run sheet harder song [steps]       # player said "too easy": step up, log it, rebuild
uv run sheet easier song [steps]       # player said "too hard"
uv run sheet pin lh=2 [--song song]    # freeze one dimension; `lh=off` releases it
uv run sheet folder Christmas song [song ...]   # the player's folders on the start page; `off` as name removes
uv run sheet import <pdf> 1 3 --slug my-song --title "My Song" [--composer X --tempo 66]
                                       # read scan pages 1-3 into songs/my-song.song
uv run sheet import <pdf> 1 3 --slug my-song --versions both   # also the complete piano part -> songs/my-song.score
uv run sheet import piece.musicxml --slug my-song --versions arranged   # from a notation file instead of a scan
uv run sheet preview song              # skeleton as PNG in work/<song>/ to check against the source
uv run sheet preview song --original   # the complete transcription (.score) as PNG
uv run sheet pages <pdf> 5 7           # scan pages 5-7 -> PNG in work/scans/ for reading
uv run sheet app [--share]             # Tastenleiter in the browser; --share lets an iPad join
uv run pytest -q
```

## Workflow

1. **Skeleton.** `sheet import` reads the scan pages of one song into `songs/<slug>.song`
   (format below): the melody as a single line and the chords. Nothing about difficulty goes in
   here. Page numbers are PDF pages, one song per import.
2. **Verify.** `sheet preview <slug>`, then look at the PNG next to the cleaned scan page
   (`work/omr/<slug>/page-NNN.png`), starting with the bars the import listed as "to check".
   Correct the `.song` file by hand where the reader got it wrong; `import --force` would overwrite
   those corrections. The most important correction is taking out fill notes: these arrangements
   typically have a long tune note at the start of the bar and the next phrase's pickup in the
   second half, and everything the accompaniment plays in between must go, or the tune never
   breathes. Use the printed chord
   symbols from the scan instead of the inferred ones. The parser rejects bars whose note values do not add up and names the line.
3. **Build.** `sheet build <slug>`, then open the PDF page as an image and check it before telling
   the player it is ready.
4. **Feedback.** Map what the player says to a command, never edit output by hand:
   - "too easy" / "a bit harder" -> `sheet harder <slug>`; "way too easy" -> `sheet harder <slug> 3`
   - "too hard" -> `sheet easier <slug>`
   - specific ("left hand is boring", "I hate the flats") -> `sheet pin` on that dimension
   - pass `--note "<their words>"` so the history in `profile.yaml` explains every move.

## Scan intake (`sheet import`)

Per page: `scan.py` pulls the original image out of the PDF, upscales it to about 20 px between
staff lines, whitens the binding shadow left of the staves (it fuses with the braces and makes the
reader merge systems), then runs Audiveris, which exports MusicXML into `work/omr/<slug>/`.
Recognition takes about 15 s per page and is cached; `--reread` runs it again.

`importer.py` reduces the reader's score to a skeleton:

- **Timing** is rebuilt from the page layout: notes printed in one column sound together. A column
  takes its time from a staff whose bar added up; the rest are interpolated and the bar is listed
  as "to check".
- **Melody** is the top line of the upper staff. In dense solo-piano writing this also picks up
  fills and octave jumps, so the result is a draft of the tune, not a clean lead line. In
  voice-and-piano scores (three or more parts, the first one a single line) the vocal line is the
  melody wherever it sings.
- **Key** changes are taken from the top staff only; a lower staff whose key signature was misread
  is re-spelled in the real key.
- The reader sometimes drops a whole bar and misses time changes (a single 2/4 bar), and
  quarter-note triplets come out garbled. Count the bars per page against the scan, and write
  triplet quarters as `e. e. e`.
- **Chords** are inferred from the notes sounding in each half bar (major, minor, diminished triads
  with the bass note). Printed chord symbols are used where the reader catches them, which is rare.
- Pages without a printed time or key signature inherit it from the page before; `--time` and
  `--key` override what the reader found.

Setup on a new machine: `brew install lilypond poppler`, Audiveris from its GitHub releases into
`/Applications`, and the full `eng.traineddata` from github.com/tesseract-ocr/tessdata into
`~/Library/Application Support/AudiverisLtd/audiveris/tessdata/` (the Homebrew file lacks the
legacy OCR model the reader needs).

## Listening copy (`audio.py`)

The player learns partly by ear, so the recording should sound like their Yamaha Clavinova.
`perform` turns the arrangement into a performance: the tune voiced above the accompaniment, bar
accents, phrases that grow towards their long note, slightly rolled chords, a slowing ending, and
the sustain pedal changed with every harmony and at least once a bar (up on the change, down just
after). `render` plays that on the Salamander Grand Piano (a sampled Yamaha C5, CC-BY 3.0,
Alexander Holm) with FluidSynth. Without FluidSynth or the samples the build falls back to a plain
built-in synth and says so in its output.

Setup: `brew install fluid-synth`, then download `SalamanderGrandPiano-SF2-V3+20200602.tar.xz`
from freepats.zenvoid.org/Piano/acoustic-grand-piano.html and put the `.sf2` at
`soundfonts/salamander-grand.sf2`.

## Fingerings and black-key reminders

The player used to pencil in fingerings and wants the same ones every time they practise.
`fingering.py` fingers each hand by cheapest path over all finger choices (costs after Parncutt et
al. 1997, weighted towards staying in a five-finger position; the left hand is the right hand
mirrored). A number is printed only where the reader cannot derive it: at the start, after a
rest, when the hand moves or stretches, and on the first note of every fourth bar. If the player
dislikes a pattern, change the costs, never the output.

The player reads sharps and flats badly, so the key signature is spelled out in German note names
in a box (`fis, cis`) above the first bar of every page and above every key change
(`engrave.black_keys`). LilyPond decides the page breaks, so the build runs it twice: a probe run
with every bar labelled tells `engrave.page_starts` where the pages begin, and the real run pins
the breaks there. Pages in C major carry no box.

## The app (`uv run sheet app`)

Tastenleiter is the player's front end: a local web server (`src/sheetmaker/app/server.py`,
standard library only) and a page without a build step (`app/static/`). `README.md` describes it
from the player's side. What matters when changing it:

- **Per level the app needs** SVG pages in which every note head carries `data-n="r<event>-<k>"`
  (right hand) or `l...`, a `score.json` with the time of every note in quarter notes and in
  seconds of the recording, and one recording per hand. `appdata.export` writes them into
  `work/app/<slug>/level-NN/` on every build; a level that was never built does not show up.
- **Following the player** is `static/follower.js` (pure logic, tested with
  `node --test tests/js/*.test.mjs`): steps are the notes of both hands that start together; a
  wrong key is marked and the piece goes on; a corrected or skipped note is recognised; the tempo
  is judged against the player's own pulse. A USB piano (Web MIDI) feeds it key presses.
- **The microphone** is `static/ears.js`. It does not transcribe: for every frame it asks whether
  the sound just added is explained by a note the score expects now or in the next two steps, and
  it calls a wrong note only on a clear, strong, single pitch. Low left-hand notes between two
  tune notes often go unheard, so it may look further ahead (up to eight steps) once the time for
  those steps has passed at the player's pace; without that it lost its place on the top levels. Nothing
  counts below a whisper or far below the piano's own recent loudness: a test with the Mac's real
  microphone in a silent room (`tests/browser/realmic.mjs`) showed room noise moving the cursor.
  Every note it is about to believe is held for three frames (70 ms) and dropped unless the sound
  stayed in tune with that key (`Ears.offPitch`, from the phase advance between frames) and kept
  sounding: voices and thumps fail that, piano notes pass. `node tests/js/noise.mjs` counts what
  speech and other noise still move.
  Low notes are judged by their overtones above 280 Hz (their fundamentals fall into bins too wide
  to tell a quarter tone; the first real recording showed right low chords being refused), and
  while waiting for the first note the listener measures the room's own level and ignores sound
  close to it (the same recording showed room rumble taken for the opening bass note).
  A step is also refused when it would come more than four times faster than written. For trouble
  on the player's real piano, have them tick "Record the microphone during this run": the wav and
  the listener's log land in `work/recordings/` and replay with `node tests/js/listen.mjs`.
  `tests/browser/` holds the browser runs (recording fed in as microphone, iPad side in WebKit);
  they need `npm i playwright` in a scratch folder and a running app. Tune it with recordings, not by
  feel: `uv run python tests/make_take.py` renders a learner's take (slower, wrong notes, stalls),
  `node tests/js/suite.mjs` and `node tests/js/listen.mjs` report how well it was followed.
- **Sight reading** (`sight` in `app.js`) is a cover that takes the notes away at a set tempo once
  the first note was played. `coverPieces` gives every top-level piece of the SVG the time of the
  note column it stands at (long pieces like beams go with the last note they reach; staff lines
  and everything left of a line's first note stay). Safari does not blur parts of an SVG with CSS
  `filter: blur()`, so `loadLevel` puts blur filters into every page and `.webkit` uses those.
  Other screens run the cover on their own clock, set from the Mac's state messages.
  `tests/browser/sight.mjs` runs both sides.
- **Second screens.** The Mac listens; an iPad shows. Everything one screen reports goes through
  `POST /api/session` and reaches the others over `GET /api/events` (server-sent events). Only
  requests from the Mac itself may add songs, start the Claude Code check or switch sharing; the
  shared server is a second socket on the network address that is opened only while sharing is on.
- **The Claude Code check** runs `claude -p` with a briefing built in `server.briefing` and a
  short list of allowed tools. `TASTENLEITER_CLAUDE` points to another binary (used by the tests).
- **Folders** on the start page are a name per song in `profile.yaml` (`folder`), set with
  `POST /api/folder` from any screen or `sheet folder`; a folder exists while a song is in it. The
  start page asks for every song, so `server.facts` and `same_as_before` keep what they read until
  the song file changes (the latter also on disk, `work/app/<slug>/same-<version>.json`): arranging
  every level of every song after each start made the app crawl once there were 27 songs.
- **Song text** lives in `songs/<slug>.lyrics.txt`: words only, a blank line between sections,
  lines starting with `#` are shown as small print. `sheet import` writes a draft with
  `lyrics.py` (on a Mac Apple's Vision through `ocr.swift`, page read in overlapping strips; elsewhere
  Tesseract on each lyric line; noise lines dropped; `lyrics.doubtful` lists words in no word list), only for scores with a sung line (the
  music reader finds some ten words a page there, next to none in a piano solo). It is rough; the player proofreads
  it in the text file. Do not retype song texts by hand: they are copyrighted, and the Claude Code
  check is told to leave them alone.
- **Words under the notes** (`sing.py`, `songs/<slug>.sing`, format in `docs/song-format.md`): a
  Lyrics line with its own rhythm between the staves, taken from the tune; `sing.follow` moves a
  syllable with a note the level moved. `cli.build_sung` engraves the level a second time (own page
  breaks): `sung-N.svg` next to `page-N.svg`, `sung` (page count) in `score.json`, and
  `... - with words.pdf`. Marks carry the class `sung`; the sight-reading cover leaves them alone.
  Syllables of copyrighted songs are not typed in by hand; `sheet underlay <song>` (`underlay.py`) reads
  them from the scan: note heads and bar lines from Audiveris' project files (`.omr`), syllables with
  their places from `ocr.swift --close` (kept as `work/omr/<slug>/page-NNN.words.json`), bars matched to
  the skeleton by the steps of the tune, repeats included. The tune of a `.score` has other notes, so
  `songs/<slug>.arranged.sing` goes with the arranged ladder and the original (`cli.syllable_file`). A draft: look at it next to the scan.
- **The chord view** (`chords.py`, `cli.build_chords`): tune, words and simplified chord names on one
  staff, for songs with a `.song` and words (`cli.has_chords`). It depends only on the key of a level,
  so it is built once per distinct key into `work/app/<slug>/chords/key-K/` (pages and PDFs per
  language, recordings, `score.json` whose left hand is the chords; the chord names carry `l<n>-0`)
  and served as `/media/<slug>/<level>/chords/...`. In `app.js` `inChords()` and `mediaBase()` switch;
  state messages carry `chords`, so a mirroring screen changes view too. Only "Mouth only" play mode.
- **Next line by mouth**: `app.js` sends camera pictures (15 a second) to `POST /api/mouth` (this Mac
  only); `mouth.py` runs `mouth.swift` (Vision face landmarks, compiled into `work/mouth-helper` on
  first use), which answers with the lip gap as a share of the face height. `static/mouth.js` decides
  what counts as an opening (tested), `turnLine` scrolls. While it is on, play mode does not scroll.
  "Mouth only" is a play mode with `S.source === 'mouth'`: the follower only holds the place, `stepLine`
  moves it to the first step of the next line and `highlight` marks the line (`byLine`).
- LilyPond writes SVG text about a fifth too large for its own layout; the page scales it back
  (`loadLevel` in `app.js`) and loads LilyPond's own text font from `/fonts/`.
- The practice history is `progress.json` (git-ignored). The player's level per song stays in
  `profile.yaml`.

## Two ladders and the original

A piano teacher's verdict on the first version: the left hand of the ladder was a scheme, not the
composer's accompaniment, and the top of the ladder was not the piece. So a song can now have:

- **Simple** (`.song`): the ladder below, its left hand built from the chord symbols (`lefthand.py`).
- **Arranged** (`.score`): the same 19 steps, but both hands are thinned out from the original
  (`reduce.py`). Left hand: bass notes as in the simple ladder (levels 1-6), then the original's
  bass with the note it most uses above it, bass then chord, the original figure on the beats, on
  the half beats, and all of it in one voice. Right hand: the tune (the top note of the first
  right-hand voice), then the notes the original puts under it. Tuplets are snapped to sixteenths
  here; ornaments, grace notes and second voices come only with the original.
- **The original** (level 20, `cli.ORIGINAL`): the `.score` engraved as it stands
  (`engrave.to_lilypond_full`), every voice, tuplets, grace notes, ornaments. It belongs to both
  ladders. Not carried yet: repeats (write the piece out the way it is played, once through).

Which versions a song has follows from its files. The player picks the one to see in the app (a
switch on the song and in the song list); the choice is kept per song in `profile.yaml`
(`version`), so every screen shows the same one, and `progress.json` keeps the arranged ladder's
runs apart (`arranged` inside the song). Generated files: `2_Output/<Title>/<Title> - Arranged
NN.pdf` and `... - Original.pdf`, app data in `work/app/<slug>/arranged/level-NN/` and
`work/app/<slug>/level-20/`.

Every level carries an explanation for the learner (`explain.py`, in `score.json` as `about`, in
the app under "Explain this level"): the chords of the piece and where they come back, what the
left hand does with them at this level and why, where its pattern repeats, what changed since the
level below. It is generated from the notes, never written by hand.

## Complete transcription format (`songs/*.score`)

```
title: Minuet in G
composer: Christian Petzold (c. 1725)
key: G
time: 3/4
tempo: 112
---
G |                                  # a line "chords |" opens a bar (chords as in .song)
r: D5:q G4:e A4:e B4:e C5:e          # right hand
l: <B3 D4>:h A3:q                    # left hand; <...> is a chord
l2: G3:h S:q                         # a second voice of that hand (r2, r3, l2 ...)
D |
r: g{ B4:e } A4:h.                   # g{ } = grace notes before the next note
l: D4:q D3:e C4:e B3:e A3:e
```

- Notes and durations as in `.song`, plus `x` (sixty-fourth). `R` is a rest, `S` a silent filler
  (takes time, prints nothing: for a voice that enters late or leaves early), `R:bar` a rest for
  the whole bar.
- Every voice line must fill its bar exactly; the parser names the line that does not. The first
  bar may be short (pickup) if all its voices agree.
- Ties: `C4:q~` ties the note or the whole chord to the next symbol, `<C4~ E4>:q` only that note.
- Tuplets: `3{ C4:e D4:e E4:e }` (three in the time of two), `5:4{ ... }` for others.
- Marks before a note: `!p !mf !f !< !> !!` (dynamics, hairpins and their end), `!mordent !prall
  !trill !turn`, `!bass !treble` (clef change), `(` opens a slur; after a note `)` closes it,
  `'` is staccato, `^` a fermata (`C5:q'`, `G4:h^`).
- Also before a note: `!sf !fz !sfp !rfz`, `!accent`, `!ten`, `!arp` (rolled chord), `!ped` / `!ped-up`,
  and `!8va` / `!8vb` ... `!loco`: an ottava sign from that note to the note marked `!loco`. Notes
  are always written at sounding pitch; the sign only changes the print.
- `@key` and `@time` between bars as in `.song`.
- The chord line is the analysis the levels and the explanations are built on: use slash chords
  where the bass is not the root (`G/B`), so the bass notes of the low levels are the real ones.
- `sheet import ... --versions arranged|both` writes a machine reading of the piano part
  (`fullimport.py`); it marks the bars whose voices did not add up with `# bar N: check`. It is a
  draft: compare every bar with the scan (`sheet preview <slug> --original`).

## The ladder

Four independent dimensions; each level raises exactly one of them by one step (enforced by a test):

- `rhythm` 0-5: quarters only -> eighth pairs -> dotted quarter -> syncopation -> sixteenths -> original
- `key` 0-4: no key signature -> up to 1, 2, 3 accidentals -> original key (below 4, modulations are removed)
- `lh` 0-7: one bass note per bar -> two per bar -> every chord -> open fifths -> root/fifth
  alternating -> broken chords in quarters -> in eighths -> flowing arpeggios
- `rh` 0-2: melody alone -> one harmony note on chord changes -> two

The order lives in `LADDER` in `src/sheetmaker/ladder.py`. If the player repeatedly finds one kind
of step too big, reorder or split steps there rather than special-casing a song. Staff size and
bars per line also follow the level (large print, four bars per line up to level 9).

## Skeleton format (`songs/*.song`)

```
title: The Entertainer
composer: Scott Joplin (1902)
key: C            # C, G, Bb, F#m ...
time: 4/4
tempo: 84         # quarter-note bpm (optional)
mood: Not fast    # tempo text (optional)
---
# one line per bar:  chords | melody
- | D4:e D#4:e                       # short first bar = pickup
C | E4:e C5:q E4:e C5:q E4:e C5:e~   # ~ ties into the next note of the same pitch
C G7 | C5:e D5:e E5:q B4:e D5:q C5:e~
@key F                               # key change from here on
@time 3/4                            # time change from here on
```

- Notes: scientific pitch (`C4` = middle C, `F#4`, `Bb3`), `R` = rest. Durations: `w h q e s t`
  (whole to thirty-second), dots allowed (`q.`).
- Chords: several per bar are spread evenly; `.` holds a slot (`C . . G7`), `G7@4` puts a chord on
  beat 4, `-` means no chord. Slash chords give the bass note (`D/F#`). Extensions are kept as text
  and reduced to triads.
- Write the melody in the octave it should be read in at the original level. Low levels transpose.
- `#` starts a comment line; two spaces and `#` after a bar start an end-of-line comment.
- For pieces in 2/4 or cut time full of sixteenths, write the skeleton in doubled note values (as
  easy editions do).

## Architecture

`fullscore.py` parses a `.score` into the same `model.Song` with `full` (the written symbols per
hand and voice) and `hands` (the sounding notes); `cli.arrange` thins such a song out with
`reduce.py` instead of building a left hand. `skeleton.py` parses a song into `model.Song` (bars, melody notes, chord events; all times are
Fractions of a quarter note). `cli.arrange` then runs: `simplify.choose_key` (transpose into the
allowed key signature, best fit for the melody range) -> `simplify.simplify_rhythm` (snap to the
level's grid, straighten syncopation) -> `simplify.add_harmony` -> `lefthand.build` (pattern per
level, always below the melody). `engrave.py` splits durations into readable note values and writes
LilyPond; LilyPond produces PDF and MIDI. `audio.py` renders the listening copy (see above). Below the original key, `simplify.fold_range` also moves
stray melody notes by octaves into B3-A5 (a bar that is mostly out of range moves as a whole), and
`simplify.respell` renames transposed notes that landed on double accidentals or far-out names
(F flat in G major becomes E); chromatic neighbours like D sharp in C major keep their name.

Not supported yet: triplets (the importer snaps them to sixteenths), two-voice melodies,
repeats/voltas, grace notes, dynamics and slurs (the original, level 20, has all but repeats). Add
them when a song needs them.

## Two languages

German is the default, English the other one; `profile.yaml` `language` holds the choice for the
app, the printed pages and the server's messages (`POST /api/language`, a switch on the start
page; every screen reloads). English is written where it is used; the German lives in two lists:
`src/sheetmaker/words.py` (ladder steps, explanations, page words, server messages, and German
names for notes, chords and keys: H, B, Fis, Es, `fis-Moll`) and `app/static/i18n.js` (everything
the page says: `t('English sentence {value}', {value})` in `app.js`, and the text and labels of
`index.html`, which `translatePage` swaps at the start). Tests fail when a sentence has no German
(`tests/js/i18n.test.mjs`, `tests/test_words.py`). `score.json` carries the explanation (`about`)
and the words printed on the page (`print`) in both languages; the page itself is engraved in the
language of the build, and `printedWords` in `app.js` swaps those lines in the SVG. After changing
wording run `uv run sheet words`. A tempo is always quarter notes a minute; in compound time the
page prints the dotted-quarter count. Do not name a local variable `t` in `app.js`.

## Rules

- Everything is deterministic: same skeleton + same level = same page. Fix problems in the rules or
  the skeleton, not in generated files.
- Look at rendered output before calling it done; a clean LilyPond run does not mean a readable page.
- The scans in `1_Sources/ComplexSheetMusic/` are copyrighted publications. Arrangements made from
  them are for the player's own practice: do not publish, share or upload them. The repository is
  public (github.com/maxmakesstuff/tastenleiter), so it ignores `1_Sources/`, `2_Output/`,
  `profile.yaml`, `progress.json` and every file in `songs/` that is not on the allow-list in
  `.gitignore`. Only public-domain pieces go on that list. Never name, quote or show a copyrighted
  song in code, tests, docs, screenshots or commit messages, and remember the ignored files have no
  backup in git.
- The documentation for people is `README.md` and `docs/`. Keep it in step when behaviour changes.
