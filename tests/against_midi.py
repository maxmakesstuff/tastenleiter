"""Compare a complete transcription (songs/<slug>.score) with a reference MIDI file of the same
piece, e.g. the one the Mutopia Project publishes next to its LilyPond source.

    uv run python tests/against_midi.py <slug> <file.mid> [--shift quarters]

Prints, per bar, the notes only one of the two has. Repeats must be written out the same way in
both (cut the reference or pass the bars to compare); grace notes and ornaments differ by nature.
"""
import struct
import sys
from collections import Counter
from fractions import Fraction as F
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
from sheetmaker import fullscore  # noqa: E402


def read_midi(path: Path) -> list[tuple[F, int]]:
    """(onset in quarter notes, key) of every note-on in the file."""
    data = path.read_bytes()
    division = struct.unpack(">H", data[12:14])[0]
    notes, at = [], 14
    while at < len(data):
        length = struct.unpack(">I", data[at + 4:at + 8])[0]
        track, at = data[at + 8:at + 8 + length], at + 8 + length
        i, tick, status = 0, 0, 0
        while i < len(track):
            delta = 0
            while True:
                byte = track[i]; i += 1
                delta = delta << 7 | byte & 0x7F
                if byte < 0x80:
                    break
            tick += delta
            if track[i] >= 0x80:
                status = track[i]; i += 1
            if status == 0xFF:
                size = track[i + 1]; i += 2 + size
            elif status in (0xF0, 0xF7):
                size = track[i]; i += 1 + size
            else:
                kind = status & 0xF0
                size = 1 if kind in (0xC0, 0xD0) else 2
                if kind == 0x90 and track[i + 1] > 0:
                    notes.append((F(tick, division), track[i]))
                i += size
    return sorted(notes)


def main() -> None:
    slug, midi = sys.argv[1], Path(sys.argv[2])
    shift = F(sys.argv[sys.argv.index("--shift") + 1]) if "--shift" in sys.argv else F(0)
    song = fullscore.load(Path(__file__).resolve().parents[1] / "songs" / f"{slug}.score")
    mine = Counter((n.onset, n.pitch.midi) for hand in song.hands.values() for n in hand)
    lead = song.bars[0].lead
    theirs = Counter((t + shift + lead, key) for t, key in read_midi(midi))
    names = "C C# D D# E F F# G G# A A# B".split()
    say = lambda key: f"{names[key % 12]}{key // 12 - 1}"
    wrong = 0
    for bar in song.bars:
        only_mine = sorted(k for k in mine - theirs if bar.start <= k[0] < bar.end)
        only_theirs = sorted(k for k in theirs - mine if bar.start <= k[0] < bar.end)
        if only_mine or only_theirs:
            wrong += 1
            print(f"bar {bar.number}: only in the .score {[(str(t - bar.start), say(k)) for t, k in only_mine]}; "
                  f"only in the MIDI {[(str(t - bar.start), say(k)) for t, k in only_theirs]}")
    after = sum(1 for (t, _), n in theirs.items() if t >= song.end)
    print(f"{len(song.bars)} bars, {sum(mine.values())} notes in the .score, {sum(theirs.values())} in the MIDI, "
          f"{wrong} bars differ, {after} MIDI notes after the last bar")


if __name__ == "__main__":
    main()
