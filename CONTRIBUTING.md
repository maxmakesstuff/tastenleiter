# Contributing

Thank you for looking. Tastenleiter started as one person's practice tool, so there is plenty
left to do.

## Good first contributions

- **A public-domain song.** Add `songs/<slug>.song` ([format](docs/song-format.md)), build it,
  play it through, and open a pull request. The composer must have died more than 70 years ago
  and the piece must have been published before 1929; say where the tune comes from. Add the
  file to the allow-list in `.gitignore`, which ignores every song by default.
- **A notation feature a song needs.** Triplets, repeats and voltas, grace notes, dynamics and
  slurs are not supported yet.
- **Linux and Windows.** The app was only tested on macOS.
- **The microphone listener.** It follows well and judges cautiously; see
  [How it works](docs/how-it-works.md) for how to measure a change.

## Setting up

```
brew install uv lilypond poppler fluid-synth ffmpeg
uv sync
uv run pytest -q
node --test tests/js/*.test.mjs
```

## Ground rules

- **No copyrighted music.** No scans, no song files or song texts made from copyrighted
  editions, no generated sheets of them, not in code, tests, issues or screenshots.
- **Everything is deterministic.** The same song file and level always give the same page. Fix a
  bad result in the rules or in the song file, never in generated output.
- **One change per ladder step.** A test enforces that each level raises exactly one dimension
  by one step.
- **Look at the page.** A clean LilyPond run does not mean a readable sheet. Open the PDF before
  you call a change done.
- **Tests for rules.** A change to the arranger, fingering or follower comes with a test.

`CLAUDE.md` holds the working notes for AI coding assistants and is a useful map of the code
for humans too.
