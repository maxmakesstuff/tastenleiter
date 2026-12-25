"""Song text from a scan: putting together what the text recognition found."""
import pytest

from sheetmaker import lyrics


def box(text, x, y, w=100, h=30, sure=1.0):
    return {"text": text, "x": x, "y": y, "w": w, "h": h, "sure": sure}


def test_a_line_is_read_from_left_to_right_and_syllables_are_joined():
    assert lyrics._merge([box("ho - ly", 300, 102), box("Si - lent night,", 0, 100, 250), box("night!", 450, 98)]) == ["Silent night, holy night!"]


def test_the_better_reading_of_the_same_place_wins():
    assert lyrics._merge([box("a1l is cqlm", 0, 100, sure=0.3), box("all is calm", 2, 101)]) == ["all is calm"]


def test_two_verses_stay_two_lines():
    assert lyrics._merge([box("all is calm", 0, 100), box("all is bright", 0, 135)]) == ["all is calm", "all is bright"]


@pytest.mark.skipif(not lyrics.DICTIONARY.exists(), reason="needs the word list of the system")
def test_words_to_look_at_first():
    assert lyrics.doubtful("# qwrt\n\nSilent nxght, holy nxght") == ["nxght"]


@pytest.mark.skipif(not lyrics.DICTIONARY.exists(), reason="needs the word list of the system")
@pytest.mark.parametrize("read, meant", [("peopie", "people"), ("yourhand,", "your hand,"), ("beauti ful", "beautiful"), ("all is calm", "all is calm"), ("Xqzt", "Xqzt")])
def test_plain_misreadings_are_mended_and_the_rest_is_left_alone(read, meant):
    assert lyrics.mend(read) == meant
