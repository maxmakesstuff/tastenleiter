# Using the app

## Your songs

The start page lists every song with a small picture of its ladder: which levels exist and which
one is yours. Click a song to open it. A song that exists in two versions has a switch under
its name: "Simple" or "Arranged from the original" ([what that means](the-original.md)).

![Song library](images/library.png)

## Folders

Songs can be sorted into folders of your own, such as Christmas or Film music. Under a song choose
"Into a folder" (or "Move"), pick a folder or type the name of a new one. A folder exists as long as
a song is in it. On the start page a click on a folder opens and closes it; each screen remembers
which ones were open. When you add a song from a scan you can name its folder right away.

## Language

The app speaks German and English. "DE | EN" at the top of the start page switches; the choice
is kept on the computer that runs Tastenleiter and holds for every screen, the iPad included.
It covers the app, the explanations of the levels (in German with German note names: H, B, Fis,
Es) and the words printed on the sheets. A PDF keeps the language it was built in until the
level is built again. German is the default; the pictures in this guide show the English app.

## Reading a level

The ladder across the top switches between the 19 levels. The dot marks your own level; the line
below the ladder says what the level you are looking at adds. A dotted rung is a level that
changes nothing for this particular song. "Make level N my level" moves your marker.

The numbers above and below the notes are fingerings (1 is the thumb). They appear where you
could not work them out yourself: at the start, after a rest, when the hand moves or stretches,
and at the start of every fourth bar. A box above the first bar of a page spells the black keys
of the key signature in German note names, for example `fis, cis` for F sharp and C sharp.

A song with a complete copy has one more rung, "Original": the piece as written. The switch above
the ladder chooses between the simple and the arranged ladder; all screens follow it.

"Explain this level" opens a short text next to the sheet: the chords of the piece, what the left
hand does with them at this level and why, and where its pattern comes back.

"PDF" opens the printable sheet.

## Listening

- **Play / pause**: the round button or the space bar.
- **Back to the start**: the small button next to it, or the Home key.
- **Scrub bar**: drag it or click anywhere on it. Time is on the left, the bar number on the right.
- **Speed**: 50 % to 100 %, without changing the pitch.
- **Hands**: both, left only or right only. The choice also holds for play mode: the app then
  follows just that hand, prints the other hand's notes pale and notes the hand in the practice
  log. After a clean run with one hand it offers the other one, then both together. Only runs
  with both hands count towards the next level.
- **Repeat bars**: enter a first and a last bar to loop them.
- **Click a note** to continue from there.

On the last line of a page the sheet scrolls ahead so you can already read the next page.

## Play mode

Press "Start play mode" and choose how the app should listen.

![Play mode](images/play-mode.png)

- **USB piano (recommended).** Connect the piano's USB TO HOST socket to the computer and use
  Chrome or Edge. Every key of both hands is checked exactly.
- **Microphone.** No cable needed. It follows the tune well, hears chords and low left-hand
  notes less reliably, and only marks a wrong note when it is sure. On the busiest levels it
  keeps its place by your tempo and judges less.
  The same dialog lets you pick the microphone. The app prefers the computer's built-in one,
  because browsers like to default to a phone or headset nearby; your choice is remembered, and
  play mode shows which microphone is listening.
  In the dialog where you choose how the app listens, you can tick "Record the microphone during
  this run". The sound and what the app made of it are saved in `work/recordings/` on your
  computer and go nowhere else; they are for tuning the listening to your piano.

While you play:

- the current note is highlighted and the sheet scrolls with you;
- right notes turn green, slips red; a slip does not stop the piece;
- the tempo display shows your speed and whether you are steady, rushing or slowing, measured
  against your own pulse, not only against the written tempo;
- "Wait for the right note" holds the cursor until you hit it;
- "From the top" starts over, "Finish" ends the run and shows a summary.

With "Repeat bars" set, play mode loops those bars.

## Sight reading: the cover

A teacher sometimes slides a sheet of paper across the music at a steady speed, so you have to
read ahead of what you play. **Sight reading** in the bar at the bottom does the same:

- Switch on **Cover the notes in play mode**, then start play mode as usual.
- With your first note the cover starts and from then on keeps its own time, whether you keep up
  or not. Notes, stems, bar lines and fingerings blur and crumble away; staff lines and clefs stay.
- **Tempo of the cover**: 40 to 130 % of the written tempo.
- **A note disappears**: exactly when it is due, up to four beats before (harder: you must have
  read it already), or up to one beat after (gentler). It moves in quarter beats.
- "From the top" brings every note back and waits for your first note again. On a tablet the
  cover runs too; set it there and the Mac takes the setting over when you start.

The run is listed in the practice log like any other; the result says how the cover was set.

## Practice log

Every finished run is kept: notes right, tempo, how even your pulse was. Bars that went wrong
repeatedly get a red dot on the sheet; click it to loop that bar. After two clean and even runs
on your level the app offers the next one.

## Song text

- **Show words in the sheet** puts the first verse under the notes, one syllable per note, at every
  level. Every screen remembers its own choice, so the singers' iPad can show the words while yours
  does not. The PDF button then opens the sheet with words, ready to print.
- **Show the whole text** opens all verses next to the sheet.

The first button appears for songs with a `.sing` file ([Song format](song-format.md)).

## Words and chords

For singing and accompanying yourself without reading a left hand: "Chords" at the top of a song
switches to a sheet with only the tune, its words and, underneath, the names of the chords to play.
Above the sheet every chord of the song is shown once as keys on a small keyboard. Start with the
chord at its place in the bar and hold it, or repeat it on every beat.

- The tune keeps its rhythm where the words are under the notes, and is evened out where they are not.
- The chords are made simple: triads and plain sevenths, at most two in a bar.
- The key is that of the level you are on, so a low level has the fewest black keys.
- The recording plays the tune with these chords; "Left" plays the chords alone, to sing to.
- "Start play mode" offers only "Mouth only" here. Nobody checks the notes.
- The button appears for songs with words. If a song has no `.sing` file, the words are not under the
  notes; open them with "Show the whole text".
- PDFs are in `2_Output/<Title>/<Title> - Chords in <key>.pdf`, or behind the PDF button.

## Next line by mouth

For playing from the Mac's own screen without the microphone: switch on "By mouth" and the camera
watches your mouth. Open it wide for a moment and the sheet moves on by one line; close it before
the next one. The dialog shows what the camera sees as a bar, and how wide you have to open is up to
you. Page Down and Page Up move one line as well, for example to go back.

**Mouth only** is also a choice when you press "Start play mode". Then nobody listens: the whole line
you are playing is marked instead of single notes, and opening your mouth moves the mark to the next
line, on the iPad too. After the last line (or the last of the bars you repeat) it starts over, ready
for the next verse. Such a run has no result and is not listed in the practice log.

You do not need play mode for turning lines, though. In the other play modes the sheet no longer follows the microphone while
the mouth turns the lines. Talking may turn a line too when the mouth opens wide, and singing
certainly will, so switch it off for that.

It works on a Mac only, uses the face recognition built into macOS, and needs Apple's command line
tools (`xcode-select --install`). The pictures are measured on the Mac and not kept.

## A tablet as the music stand

Click "iPad" on the start page and switch on sharing (or start with `--share`). Point the tablet's
camera at the QR code shown there, or type the address into its browser. The tablet shows the sheet, plays recordings and can start
play mode; the computer next to the piano does the listening and both screens stay in step.

Anyone on the same Wi-Fi can open that address while sharing is on. Adding songs and the Claude
Code check only work on the computer itself.

## Adding a song

- **By hand**: write a `.song` file ([Song format](song-format.md)), then open the song and
  press "Create all levels".
- **From a scan**: "Add a song", pick the PDF, click the first and the last page of the piece,
  fill in the title, choose what to make of it, and press "Create all levels". "Simple" reads
  the tune and the chords, "Arranged from the original" copies the whole piano part (for the
  arranged ladder and level 20), "Both" does both. This needs the scan reader from
  [Getting started](getting-started.md). The song is marked "not checked yet" until someone has
  compared it with the scan; a copy of the whole piano part needs that check more than a tune.
