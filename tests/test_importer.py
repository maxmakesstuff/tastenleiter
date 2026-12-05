from fractions import Fraction as F
from pathlib import Path

from sheetmaker import importer, skeleton


def note(step, octave, dur, x, chord=False, voice=1):
    return (f'<note default-x="{x}">{"<chord/>" if chord else ""}<pitch><step>{step}</step><octave>{octave}</octave></pitch>'
            f"<duration>{dur}</duration><voice>{voice}</voice></note>")


def score(upper: str, lower: str, attrs: str = "<time><beats>4</beats><beat-type>4</beat-type></time>") -> str:
    def part(pid, body, clef):
        return (f'<part id="{pid}"><measure number="1" width="400"><attributes><divisions>4</divisions>'
                f"<key><fifths>0</fifths></key>{attrs}<clef><sign>{clef}</sign></clef></attributes>{body}</measure></part>")
    return f"<score-partwise>{part('P1', upper, 'G')}{part('P2', lower, 'F')}</score-partwise>"


def read(tmp_path: Path, xml: str, **kw):
    path = tmp_path / "page.xml"
    path.write_text(xml)
    return importer.read_file(path, kw.get("time"), None)[0]


def test_melody_is_the_top_line_and_chord_is_inferred(tmp_path):
    upper = note("E", 5, 8, 20) + note("G", 4, 8, 20, chord=True) + note("G", 5, 8, 200)
    lower = note("C", 3, 16, 20)
    measures = read(tmp_path, score(upper, lower))
    line = importer.melody_line(measures)
    assert [(p.name, d) for _, d, p in line] == [("E5", 2), ("G5", 2)]
    assert importer.chords_for(measures[0]) == ["C"]


def test_overlong_staff_is_retimed_from_the_layout(tmp_path):
    # the reader strung two simultaneous voices one after the other in the upper staff (8 quarters);
    # the lower staff adds up, so columns shared with it get its timing
    upper = note("E", 5, 8, 20) + note("D", 5, 8, 200) + note("C", 4, 8, 20) + note("B", 3, 8, 200)
    lower = note("C", 3, 8, 20) + note("G", 2, 8, 200)
    measures = read(tmp_path, score(upper, lower))
    onsets = sorted({n.onset for n in measures[0].notes})
    assert onsets == [F(0), F(2)]
    assert [p.name for _, _, p in importer.melody_line(measures)] == ["E5", "D5"]


def test_missing_time_signature_needs_the_option(tmp_path):
    xml = score(note("E", 5, 16, 20), note("C", 3, 16, 20), attrs="")
    try:
        read(tmp_path, xml)
    except ValueError as e:
        assert "--time" in str(e)
    else:
        raise AssertionError("expected ValueError")
    assert len(read(tmp_path, xml, time=(4, 4))) == 1


def test_written_skeleton_parses(tmp_path):
    upper = note("E", 5, 6, 20) + note("D", 5, 2, 150) + note("C", 5, 8, 200)
    measures = read(tmp_path, score(upper, note("C", 3, 16, 20)))
    text, warnings = importer.to_song(measures, title="T", composer="", source="test", tempo=None)
    path = tmp_path / "t.song"
    path.write_text(text)
    song = skeleton.load(path)
    assert not warnings and [n.pitch.name for n in song.notes] == ["E5", "D5", "C5"]
    assert sum(n.dur for n in song.notes) == 4


def test_key_alter():
    assert [importer._key_alter(s, 6) for s in range(7)] == [1, 1, 1, 1, 1, 1, 0]   # F# major: all but B
    assert [importer._key_alter(s, -4) for s in range(7)] == [0, -1, -1, 0, 0, -1, -1]  # Ab major: B E A D flat
    assert importer._key_alter(3, 1) == 1 and importer._key_alter(0, 1) == 0


def test_song_text_lines_are_cleaned():
    from sheetmaker import lyrics
    assert "Something is familiar," in lyrics._clean("¢ ¢ Some - thing is fa - mil - iar, __ My")
    assert lyrics._clean("Music and Lyrics by SOMEBODY") == ""
    assert lyrics._clean("MINUET IN G MAJOR") == ""
    assert lyrics._clean("@ @e @e Cd @ _ © o_o Cd") == ""
