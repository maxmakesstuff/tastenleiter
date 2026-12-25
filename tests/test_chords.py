"""The chord view: tune, words, simple chords."""
from fractions import Fraction as F

import pytest

from sheetmaker import chords, cli, engrave
from sheetmaker.model import Bar, Chord, Key

SONGS = [s for s in cli.slugs() if cli.has_chords(s)]


@pytest.mark.parametrize("name, plain", [("Am7/G", "Am"), ("G13", "G7"), ("Fmaj7", "F"), ("D/F#", "D"), ("Bm7b5", "Bdim"), ("C6/9", "C"), ("Gsus4", "Gsus4")])
def test_chords_are_made_simple(name, plain):
    assert chords.simple(Chord.parse(name)).name == plain


@pytest.mark.parametrize("slug", SONGS)
def test_at_most_two_chords_in_a_bar_and_every_bar_says_its_chord(slug):
    song = cli.load(slug)
    found = chords.plan(song)
    for bar in song.bars:
        mine = [c for c in found if bar.start <= c[0] < bar.end]
        assert len(mine) <= 2
        if any(c.chord and c.onset == bar.start for c in song.chords):
            assert mine and mine[0][0] == bar.start + bar.lead
    assert all(a[0] + a[1] <= b[0] for a, b in zip(found, found[1:]))


def test_the_longest_chord_of_a_half_bar_wins():
    song = cli.load("silent-night")
    assert [c[2].name for c in chords.plan(song)[:7]] == ["C", "C", "C", "C", "G7", "G7", "C"]


def test_hand_and_keyboard_show_the_same_keys():
    for name in ("C", "G7", "Bb", "F#m", "Bdim"):
        chord = Chord.parse(name)
        pitches = chords.hand(chord)
        assert 43 <= pitches[0].midi <= 54
        assert {p.midi % 12 for p in pitches} == {k % 12 for k in chords.legend([(F(0), F(4), chord)])[0]["keys"]}


def test_levels_with_the_same_key_share_one_sheet():
    profile = {"pins": {}, "songs": {}}
    folders = {level: cli.chords_folder("jingle-bells", level, profile).name for level in range(1, 21)}
    assert folders[1] == "key-0" and folders[20] == "key-1"


def test_cut_time_is_written_in_plain_values():
    bar = Bar(F(0), 2, 2, Key.parse("C"))
    same = Bar(F(0), 4, 4, Key.parse("C"))
    assert engrave.split(F(5, 2), F(3, 2), bar) == engrave.split(F(5, 2), F(3, 2), same) == ["4", "8"]
    assert engrave.split(F(0), F(4), bar) == ["1"]
