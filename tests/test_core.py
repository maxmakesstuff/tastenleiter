from fractions import Fraction as F
from pathlib import Path

from sheetmaker import engrave, ladder, simplify, skeleton
from sheetmaker.cli import arrange
from sheetmaker.model import Bar, Chord, Key, Pitch

C = Key.parse("C")
SONG = """title: T
key: {key}
time: 4/4
---
{body}
"""


def load(tmp_path: Path, body: str, key: str = "C"):
    path = tmp_path / "t.song"
    path.write_text(SONG.format(key=key, body=body))
    return skeleton.load(path)


def test_pitch_transpose_keeps_spelling():
    assert Pitch.parse("F#4").transpose(-4, -7).name == "B3"
    assert Pitch.parse("B4").transpose(3, 5).name == "E5"
    assert Pitch.parse("C4").midi == 60 and Pitch.parse("C4").ly() == "c'"


def test_key_signatures():
    assert Key.parse("G").fifths == 1 and Key.parse("Dm").fifths == -1
    assert Key.from_fifths(-2, False).name == "Bb" and Key.from_fifths(0, True).name == "Am"


def test_chord_tones():
    assert [t.name for t in Chord.parse("Bm7").tones] == ["B", "D", "F#"]
    assert Chord.parse("C6/9").bass is None
    assert Chord.parse("D/F#").bass_tone.name == "F#"


def test_split_respects_beats():
    bar = Bar(F(0), 4, 4, C)
    assert engrave.split(F(0), F(4), bar) == ["1"]
    assert engrave.split(F(1), F(3), bar) == ["2."]
    assert engrave.split(F(1, 2), F(3, 2), bar) == ["4", "8"]
    assert engrave.split(F(3, 2), F(2), bar) == ["8", "4."]
    assert engrave.split(F(0), F(3), Bar(F(0), 3, 4, C)) == ["2."]


def test_bad_measure_length_names_the_line(tmp_path):
    try:
        load(tmp_path, "C | C4:w\nC | C4:h\nC | C4:w")
    except skeleton.SongError as e:
        assert "t.song:6" in str(e)
    else:
        raise AssertionError("expected SongError")


def test_ties_merge_across_bars(tmp_path):
    song = load(tmp_path, "C | C4:h. D4:q~\nG | D4:w")
    assert [(n.pitch.name, n.dur) for n in song.notes] == [("C4", 3), ("D4", 5)]


def test_level_one_is_quarters_only(tmp_path):
    song = load(tmp_path, "C | E4:e C5:q E4:e C5:s D5:s E5:e G4:q~\nG | G4:w")
    notes = simplify.simplify_rhythm(song, 0)
    assert all(n.onset % 1 == 0 and n.dur % 1 == 0 for n in notes)


def test_pairs_level_has_no_syncopation(tmp_path):
    song = load(tmp_path, "C | E4:e C5:q E4:e C5:q. D5:e\nG | G4:w")
    notes = simplify.simplify_rhythm(song, 1)
    onsets = [n.onset for n in notes]
    for n in notes:
        if n.onset % 1:  # an off-beat eighth needs a partner on the beat and must not be held over
            assert n.onset - F(1, 2) in onsets and n.dur == F(1, 2)


def test_original_rhythm_is_untouched(tmp_path):
    song = load(tmp_path, "C | E4:e C5:q E4:e C5:s D5:s E5:e G4:q\nG | G4:w")
    assert simplify.simplify_rhythm(song, 5) == song.notes


def test_low_levels_remove_the_key_signature(tmp_path):
    song = load(tmp_path, "A | A4:q C#5:q E5:h\nE | E5:w", key="A")
    arranged, rh, lh = arrange(song, ladder.dims_for(1))
    assert arranged.bars[0].key.fifths == 0
    assert all(p.alter == 0 for _, _, group in rh + lh for p in group)


def test_a_semitone_down_keeps_plain_names(tmp_path):
    # F sharp major to F major is the same letter a semitone lower, not eleven semitones up
    song = load(tmp_path, "F# | F#4:q C#5:q F#5:q C#5:q\nB | B4:w", key="F#")
    for target in (-1, 0):
        level = next(n for n in range(1, 20) if ladder.dims_for(n).key == (1 if target else 0))
        arranged, rh, lh = arrange(song, ladder.dims_for(level))
        if arranged.bars[0].key.fifths == target:
            assert all(abs(p.alter) <= 1 for _, _, group in rh + lh for p in group)
    moved = simplify.choose_key(song, 1)
    assert all(abs(n.pitch.alter) <= 1 for n in moved.notes)


def test_left_hand_stays_below_the_melody(tmp_path):
    song = load(tmp_path, "C | E4:q G4:q C5:h\nF | A4:w")
    for level in range(1, ladder.MAX_LEVEL + 1):
        arranged, rh, lh = arrange(song, ladder.dims_for(level))
        for bar in arranged.bars:
            def inside(events):
                return [p.midi for o, d, group in events for p in group if bar.start <= o < bar.end]
            assert max(inside(lh)) < min(inside(rh)), (level, bar.number)


def test_each_level_changes_exactly_one_dimension():
    for a, b in zip(ladder.LADDER, ladder.LADDER[1:]):
        diffs = [n for n in ladder.DIMS if getattr(a, n) != getattr(b, n)]
        assert len(diffs) == 1 and getattr(b, diffs[0]) == getattr(a, diffs[0]) + 1


def test_audio_has_sound_for_every_note():
    from sheetmaker import audio
    from sheetmaker.model import Pitch
    a4 = Pitch.parse("A4")
    samples = audio.synthesize([([(F(0), F(1), (a4,)), (F(2), F(1), (a4,))], 1.0)], bpm=60)
    second = lambda s: abs(samples[int(s * audio.RATE):int((s + 0.5) * audio.RATE)]).max()
    assert second(0) > 0.5 and second(2) > 0.5      # both notes sound
    assert second(1.3) < 0.01                        # silence in the rest between them
    assert abs(samples).max() <= 0.85 + 1e-9


def test_audio_is_shaped_by_bar_and_phrase():
    from sheetmaker import audio
    song = skeleton.load(Path(__file__).parents[1] / "songs" / "the-entertainer.song")
    _, rh, _ = arrange(song, ladder.dims_for(4))
    loud = audio._phrasing(rh)
    assert len(loud) == len(rh) and min(loud) < max(loud) == 1.0
    first = song.bars[1]
    assert audio._accent(song, first.start) > audio._accent(song, first.start + F(1, 2))
    clock = audio._clock(song, 60)
    assert clock(1) == 1.0                                         # steady at the start
    assert clock(song.end) - clock(song.end - 1) > 1.3             # slowing at the end


def test_skeleton_allows_end_of_line_comments(tmp_path):
    f = tmp_path / "x.song"
    f.write_text("title: X\nkey: D\ntime: 4/4\n---\nD | F#4:h A4:h   # the F# is a note, this is a comment\n")
    assert [n.pitch.name for n in skeleton.load(f).notes] == ["F#4", "A4"]


def test_step_skips_levels_that_change_nothing(tmp_path, monkeypatch):
    from sheetmaker import cli
    songs = tmp_path / "songs"
    songs.mkdir()
    (songs / "x.song").write_text("title: X\nkey: C\ntime: 4/4\n---\nC G | E4:h D4:h\nC | C4:w\n")
    monkeypatch.setattr(cli, "SONGS", songs)
    monkeypatch.setattr(cli, "PROFILE", tmp_path / "profile.yaml")
    monkeypatch.setattr(cli, "build", lambda *a, **k: None)
    cli.save_profile({"level": 4, "pins": {}, "songs": {}, "history": []})
    cli.cmd_step(type("A", (), {"song": "x", "direction": 1, "steps": 1, "note": None})())
    new = cli.load_profile()["songs"]["x"]["level"]
    song = skeleton.load(songs / "x.song")
    assert new > 5 and arrange(song, ladder.dims_for(new))[1:] != arrange(song, ladder.dims_for(4))[1:]


def test_fold_range_moves_a_high_bar_as_a_whole(tmp_path):
    f = tmp_path / "x.song"
    f.write_text("title: X\nkey: C\ntime: 4/4\n---\nC | C4:q E4:q G4:q E4:q\nC | G5:q C6:q D6:q C6:q\n")
    song = simplify.fold_range(skeleton.load(f), 0)
    assert [n.pitch.name for n in song.notes[4:]] == ["G4", "C5", "D5", "C5"]   # shape kept, one octave down
    assert all(simplify.RH_LOW <= n.pitch.midi <= simplify.RH_HIGH for n in song.notes)


def test_fold_range_leaves_a_note_just_outside_alone(tmp_path):
    f = tmp_path / "x.song"
    f.write_text("title: X\nkey: C\ntime: 4/4\n---\nC | B3:q A3:q B3:q D4:q\nC | C4:q F3:q C4:h\n")
    names = [n.pitch.name for n in simplify.fold_range(skeleton.load(f), 0).notes]
    assert names == ["B3", "A3", "B3", "D4", "C4", "F4", "C4"]   # A3 stays, F3 is too low and moves


def test_transposed_notes_get_plain_names(tmp_path):
    song = load(tmp_path, "G | G4:w", key="G")
    hand = [(song.bars[0].start, 4, (Pitch.parse("Fb4"), Pitch.parse("Abb4"), Pitch.parse("F#4"), Pitch.parse("Eb4")))]
    names = [p.name for p in simplify.respell(song, hand, 1)[0][2]]
    assert names == ["E4", "G4", "F#4", "Eb4"]
    assert simplify.respell(song, hand, 4) == hand  # original key: the written spelling stands


def test_performance_pedals_with_the_harmony_and_voices_the_tune(tmp_path):
    from sheetmaker import audio
    song = load(tmp_path, "C G | C5:q D5:q E5:q D5:q\nF | C5:w\nC | C5:w\nC | C5:w")
    arranged, rh, lh = arrange(song, ladder.dims_for(12))
    notes, pedal = audio.perform(arranged, rh, lh, 60)
    downs = [round(t, 2) for t, down in pedal if down]
    assert downs[:3] == [0.09, 2.09, 4.09]  # bar start, chord change on beat 3, next bar
    assert pedal[-1][1] is False and all(a[0] <= b[0] for a, b in zip(pedal, pedal[1:]))
    top = max(n[2] for n in notes if n[0] < 0.1)
    assert all(n[3] > m[3] for n in notes for m in notes if n[0] < 0.1 and m[0] < 0.1 and n[2] == top and m[2] < top)
    data = audio.midi_bytes(notes, pedal)
    assert data[:4] == b"MThd" and data.count(b"\x90") >= len(notes) and data.endswith(b"\x00\xff\x2f\x00")


def _events(names: str):
    return [(F(i), F(1), tuple(Pitch.parse(n) for n in chunk.split("+"))) for i, chunk in enumerate(names.split())]


def test_fingering_follows_the_textbook():
    from sheetmaker import fingering
    flat = lambda names, hand: [f for fs in fingering.assign(_events(names), hand) for f in fs]
    assert flat("C4 D4 E4 F4 G4 F4 E4 D4 C4", fingering.RH) == [1, 2, 3, 4, 5, 4, 3, 2, 1]  # five-finger position
    assert flat("C4 D4 E4 F4 G4 A4 B4 C5", fingering.RH) == [1, 2, 3, 1, 2, 3, 4, 5]  # thumb under
    assert flat("C3 D3 E3 F3 G3 A3 B3 C4", fingering.LH) == [5, 4, 3, 2, 1, 3, 2, 1]
    assert flat("C3+G3 F2+C3", fingering.LH) == [5, 1, 5, 1]  # open fifths


def test_finger_numbers_only_where_the_hand_moves(tmp_path):
    from sheetmaker import fingering
    song = load(tmp_path, "C | C4:q D4:q E4:q F4:q\nC | G4:q A4:q B4:q C5:q")
    events = [(n.onset, n.dur, (n.pitch,)) for n in song.notes]
    shown = fingering.marks(song, events, fingering.RH)
    assert shown == {F(0): "^1", F(3): "^1"}  # start, and the thumb passing under on F


def test_black_keys_are_named_in_german():
    assert engrave.black_keys(3) == "fis, cis, gis"
    assert engrave.black_keys(-2) == "b, es"
    assert engrave.black_keys(0) == "no sharps or flats"
