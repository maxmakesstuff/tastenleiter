"""The words under the notes."""
from fractions import Fraction as F

import pytest

from sheetmaker import cli, engrave, reduce, sing


def tune(slug, version):
    song = cli.load(slug, version)
    return reduce.prepare(song) if song.hands else song


@pytest.mark.parametrize("slug", sorted({p.name.split(".")[0] for p in cli.SONGS.glob("*.sing")}))
def test_every_note_has_its_syllable(slug):
    for version in cli.versions(slug):
        song, path = tune(slug, version), cli.syllable_file(slug, version)
        found = sing.syllables(path, song)
        assert {s[0] for s in found} <= {n.onset for n in song.notes}


def test_a_missing_syllable_is_named_by_its_bar(tmp_path):
    song = tune("silent-night", "simple")
    text = (cli.SONGS / "silent-night.sing").read_text(encoding="utf-8").replace("Al-les", "Alles")
    (tmp_path / "x.sing").write_text(text, encoding="utf-8")
    with pytest.raises(ValueError, match="bar 5: 2 notes but 1 syllables"):
        sing.syllables(tmp_path / "x.sing", song)


def test_held_syllables_and_divided_words(tmp_path):
    (tmp_path / "x.sing").write_text("# who\nStil-_-le | to-|-night!", encoding="utf-8")
    assert sing.read(tmp_path / "x.sing") == [[("Stil", True), ("_", True), ("le", False)], [("to", True)], [("night!", False)]]


def test_a_syllable_goes_with_a_note_the_level_moved():
    found = [(F(0), "a", True, False), (F(3, 2), "b", False, False), (F(3), "c", False, False)]
    assert [s[0] for s in sing.follow(found, [F(0), F(2), F(3)])] == [0, 2, 3]
    assert [s[0] for s in sing.follow(found, [F(0), F(3)])] == [0, F(3, 2), 3]  # the note is gone, the word stays


def test_the_words_stand_between_the_staves():
    song = tune("silent-night", "simple")
    line = sing.lilypond(sing.syllables(cli.SONGS / "silent-night.sing", song), song)
    arranged, rh, lh = cli.arrange(cli.load("silent-night"), cli.ladder.dims_for(4))
    page = engrave.to_lilypond(arranged, rh, lh, subtitle="", tagline=[], size=20, line_every=4, sung=line)
    assert page.index('\\new Staff = "rh"') < page.index("\\new Lyrics") < page.index('\\new Staff = "lh"')
    assert '"Stil"4*2 --' in page
