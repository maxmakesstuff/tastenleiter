"""The complete transcription (.score), the original as the level above the ladder, and the
arranged ladder that is thinned out from it."""
from fractions import Fraction as F
from pathlib import Path

import pytest

from sheetmaker import cli, engrave, explain, fullimport, fullscore, ladder, reduce, skeleton

ROOT = Path(__file__).resolve().parents[1]
HEAD = "title: T\nkey: C\ntime: 4/4\ntempo: 90\n---\n"


def load(tmp_path: Path, body: str, head: str = HEAD):
    path = tmp_path / "t.score"
    path.write_text(head + body)
    return fullscore.load(path)


def test_voices_ties_and_what_sounds(tmp_path):
    song = load(tmp_path, """C |
r: E5:h~ E5:q G5:q
r2: <C4 G4>:w
l: C3:q E3:q G3:h~
C |
r: C5:w
l: G3:h C3:h
""")
    assert len(song.bars) == 2 and len(song.full["r"]) == 2
    right = [(n.onset, n.dur, n.pitch.name) for n in song.hands["r"]]
    assert (F(0), F(3), "E5") in right  # the tied half and quarter are one note of three beats
    left = {(n.onset, n.dur, n.pitch.name) for n in song.hands["l"]}
    assert (F(2), F(4), "G3") in left  # a tie across the bar line
    # the tune is the top of the first voice; it remembers what the hand plays under it
    tune = song.notes
    assert [n.pitch.name for n in tune] == ["E5", "G5", "C5"]
    assert sorted(n.pitch.transpose(-s, -h).name for n in tune[:1] for s, h in n.under) == ["C4", "G4"]


def test_tuplets_grace_notes_and_marks(tmp_path):
    song = load(tmp_path, """C |
r: 3{ C5:e D5:e E5:e } g{ F5:s } E5:q !p ( D5:q' C5:q^ )
l: R:bar
""")
    items = song.full["r"][0]
    assert [i.dur for i in items[:3]] == [F(1, 3)] * 3 and items[0].tuplet == (3, 2) and items[2].closes == 1
    assert items[3].grace[0][0][0].name == "F5"
    assert items[4].marks == ("p", "(", "stacc") and items[5].marks == ("fermata", ")")
    text = engrave.to_lilypond_full(song, subtitle="x", tagline=["y"], size=20)
    assert "\\tuplet 3/2 { c''8" in text and "\\grace { f''16 }" in text and "\\fermata" in text


def test_a_voice_that_does_not_fill_its_bar_is_named(tmp_path):
    with pytest.raises(skeleton.SongError, match=r"t\.score:9.*fill the bar"):
        load(tmp_path, "C |\nr: C5:w\nl: C3:w\nC |\nr: C5:h\nl: C3:w\nC |\nr: C5:w\n")
    song = load(tmp_path, "C |\nr: G4:q\nl: R:q\nC |\nr: C5:w\nl: C3:w\n")  # a short first bar is a pickup
    assert song.bars[0].lead == 3 and song.bars[0].number == 0 and song.notes[0].onset == 3


def test_every_note_head_of_the_original_belongs_to_a_step(tmp_path):
    song = load(tmp_path, "C |\nr: E5:h G5:h\nr2: C4:w\nl: <C3 G3>:w\n")
    events, tags = fullscore.steps(song, "r")
    assert [(o, [p.name for p in ps]) for o, _, ps in events] == [(F(0), ["C4", "E5"]), (F(2), ["G5"])]
    assert tags[(0, 0, 0)] == "r0-1" and tags[(1, 0, 0)] == "r0-0" and tags[(0, 1, 0)] == "r1-0"
    text = engrave.to_lilypond_full(song, subtitle="x", tagline=["y"], size=20, tags={"r": tags, "l": fullscore.steps(song, "l")[1]})
    assert 'data-n . "r0-1"' in text and 'data-n . "l0-1"' in text and "\\voiceTwo" in text


MINUET = ROOT / "songs" / "minuet-in-g.score"


def test_the_arranged_ladder_shows_more_of_the_original_at_every_step():
    song = fullscore.load(MINUET)
    written = {(n.onset, n.pitch.midi) for n in song.hands["l"]}
    seen = []
    for level in range(1, ladder.MAX_LEVEL + 1):
        arranged, rh, lh = cli.arrange(song, ladder.dims_for(level))
        # every level can be engraved (all note values exist) and the hands do not cross
        engrave.to_lilypond(arranged, rh, lh, subtitle="x", tagline=["y"], size=20, line_every=None)
        for onset, dur, pitches in lh:
            above = [p.midi for o, d, ps in rh if o < onset + dur and o + d > onset for p in ps]
            assert not above or max(p.midi for p in pitches) < min(above) or min(p.midi for p in pitches) < 40
        seen.append(len(lh))
    assert seen == sorted(seen)  # never fewer left-hand notes on a higher level
    # in the original key the top of the ladder plays exactly the notes the composer wrote for the left hand
    _, _, lh = cli.arrange(song, ladder.dims_for(19))
    assert {(o, p.midi) for o, _, ps in lh for p in ps} == written
    # ... and below it only notes of the original, never invented ones
    _, _, lh = cli.arrange(song, ladder.dims_for(16))
    assert {(o, p.midi) for o, _, ps in lh for p in ps} <= written


def test_the_low_levels_of_both_ladders_share_their_left_hand():
    song = fullscore.load(MINUET)
    plain = cli.arrange(song, ladder.dims_for(3))
    assert plain[2] == reduce.lefthand.build(plain[0], plain[1], ladder.dims_for(3).lh)


def test_tuplets_are_snapped_below_the_original(tmp_path):
    song = load(tmp_path, """C |
r: 3{ C5:e D5:e E5:e } E5:q D5:h
l: 3{ C3:q E3:q G3:q } C3:h
C |
r: C5:w
l: C3:w
""")
    for level in (1, 9, 19):
        arranged, rh, lh = cli.arrange(song, ladder.dims_for(level))
        assert all((o * 4).denominator == 1 and (d * 8).denominator == 1 for o, d, _ in rh + lh)
        engrave.to_lilypond(arranged, rh, lh, subtitle="x", tagline=["y"], size=20, line_every=None)


def test_every_level_explains_itself():
    song = fullscore.load(MINUET)
    arranged, rh, lh = cli.arrange(song, ladder.dims_for(9))
    about = explain.about(arranged, rh, lh, 9, "arranged", "G")
    heads = [p["head"] for p in about]
    assert heads[:3] == ["The harmony", "What the left hand does", "Where it repeats"] and "New since level 8" in heads
    assert "G is home" in about[0]["text"] and "bass note first" in about[1]["text"]
    simple = explain.about(arranged, rh, lh, 9, "simple", "G")
    assert simple[1]["text"] != about[1]["text"]
    low = cli.arrange(song, ladder.dims_for(1))
    assert "moved to C" in explain.about(*low, 1, "arranged", "G")[0]["text"]
    original = explain.about_original(song, fullscore.steps(song, "r")[0], fullscore.steps(song, "l")[0])
    assert any("two voices" in p["text"] for p in original)


def xml_note(step, octave, kind, dur, staff, voice, extra=""):
    pitch = f"<pitch><step>{step}</step><octave>{octave}</octave></pitch>" if step else "<rest/>"
    return f"<note>{extra}{pitch}<duration>{dur}</duration><voice>{voice}</voice><type>{kind}</type><staff>{staff}</staff></note>"


def test_a_notation_file_becomes_a_score(tmp_path):
    bar = (xml_note("E", 5, "half", 8, 1, 1) + xml_note("G", 5, "quarter", 4, 1, 1)  # one quarter short: to check
           + "<backup><duration>12</duration></backup>"
           + xml_note("C", 3, "half", 8, 2, 5) + xml_note("G", 3, "half", 8, 2, 5)
           + xml_note("E", 3, "half", 8, 2, 5, "<chord/>"))
    xml = ("<score-partwise><part id='P1'><measure number='1'><attributes><divisions>4</divisions><key><fifths>0</fifths></key>"
           "<time><beats>4</beats><beat-type>4</beat-type></time><staves>2</staves><clef number='1'><sign>G</sign></clef>"
           f"<clef number='2'><sign>F</sign></clef></attributes>{bar}</measure><measure number='2'>{bar}</measure></part></score-partwise>")
    path = tmp_path / "piece.xml"
    path.write_text(xml)
    measures, time, fifths = fullimport.read_file(path, None, None)
    assert time == (4, 4) and len(measures) == 2
    text, warnings = fullimport.to_score(measures, [["C"], ["C"]], title="Piece", composer="", source="piece.xml", tempo=None)
    assert "r: E5:h G5:q R:q" in text and "l: C3:h <E3 G3>:h" in text
    assert len(warnings) == 2 and "bar 1" in warnings[0]
    (tmp_path / "piece.score").write_text(text)
    assert len(fullscore.load(tmp_path / "piece.score").bars) == 2


def test_ottava_pedal_and_touch_marks_reach_the_page(tmp_path):
    song = load(tmp_path, """C |
r: !8va C7:q !ped D7:q !loco !accent E5:q !ped-up !arp <C5 E5 G5>:q
l: !8vb C1:h !loco !ten !fz C3:h
""")
    assert [e[2][0].midi for e in fullscore.played(song, "r")][:2] == [96, 98]   # written at sounding pitch
    text = engrave.to_lilypond_full(song, subtitle="", tagline=[], size=20)
    for mark in ("\\ottava #1 c''''4", "\\ottava #0 e''4->", "\\sustainOn", "\\sustainOff", "\\arpeggio", "\\ottava #-1 c,,2", "c2--\\fz"):
        assert mark in text, mark
    with pytest.raises(ValueError, match="unknown mark"):
        load(tmp_path, "C |\nr: !loud C5:w\nl: C3:w\n")


def test_compound_time_prints_the_dotted_quarter_count(tmp_path):
    path = tmp_path / "c.score"
    path.write_text("title: T\nkey: C\ntime: 6/8\ntempo: 90\n---\nC |\nr: C5:h.\nl: C3:h.\n")
    text = engrave.to_lilypond_full(fullscore.load(path), subtitle="", tagline=[], size=20)
    assert "4. = 60" in text    # the tempo is quarter notes a minute; a dotted quarter is three halves of one
