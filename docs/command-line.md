# Command line

Everything the app does, and a little more, is available as `uv run sheet <command>`.

| Command | What it does |
|---|---|
| `sheet list` | songs and their current level |
| `sheet ladder` | all 19 levels |
| `sheet words [song]` | write the explanations and the words on the pages of all built levels again, in both languages, without engraving (after the wording changed) |
| `sheet build` | engrave every song at its current level into `2_Output/` |
| `sheet build <song>` | one song at its current level |
| `sheet build <song> --level 7` | one specific level |
| `sheet build <song> --all` | the whole ladder (`sheet build --all` does it for every song): every version the song has, and the original |
| `sheet build <song> --level 7 --version arranged` | one level of one ladder (`simple` or `arranged`) |
| `sheet build <song> --level 20` | the original, for songs with a `.score` file |
| `sheet harder <song> [steps]` | step up, log it, rebuild |
| `sheet easier <song> [steps]` | step down |
| `sheet folder <name> <song> [<song> ...]` | put songs into a folder of the start page; the name `off` takes them out |
| `sheet pin lh=2 [--song <song>]` | freeze one dimension (`rhythm`, `key`, `lh`, `rh`); `lh=off` releases it |
| `sheet preview <song>` | render the song file itself as a PNG, to compare with the source |
| `sheet preview <song> --original` | the same for the complete copy (`.score`) |
| `sheet import <pdf> 1 3 --slug my-song --title "My Song"` | read scan pages 1 to 3 into `songs/my-song.song` |
| `sheet import <pdf> 1 3 --slug my-song --versions both` | also copy the whole piano part into `songs/my-song.score` (`arranged`: only that) |
| `sheet import piece.musicxml --slug my-song --versions arranged` | the same from a notation file |
| `sheet pages <pdf> 5 7` | scan pages as PNG files for reading |
| `sheet app [--share] [--port 8765] [--no-browser]` | start the app |

`harder` and `easier` take `--note "why"`, which is kept in the history in `profile.yaml`.

## Importing a scan

```
uv run sheet import 1_Sources/ComplexSheetMusic/book.pdf 12 14 \
    --slug my-song --title "My Song" --composer "Someone" --tempo 66
```

Page numbers are PDF pages, one song per import. Options: `--time 4/4` and `--key G` override
what the reader found, `--reread` runs the recognition again instead of using the cached pages,
`--force` overwrites an existing song file (and your corrections in it).

The import prints the bars it was unsure about. Then:

1. `uv run sheet preview my-song` and compare the PNG with the scan, starting with those bars.
2. Correct `songs/my-song.song` by hand. The most common fix is removing accompaniment notes the
   reader mistook for the tune, and replacing guessed chords with the printed chord symbols.
3. `uv run sheet build my-song --all`.

## What a build writes

For every level, in `2_Output/<Title>/`:

- a PDF to print,
- an `.m4a` recording,
- a `.mid` file for notation apps.

The app's own files (one SVG per page, timing data, a recording per hand) go to
`work/app/<slug>/level-NN/`.
