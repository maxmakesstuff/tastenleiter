"""Words under the notes from a scan: which bar is which, and which syllable goes to which note."""
import zipfile

from PIL import Image

from sheetmaker import underlay
from sheetmaker.underlay import ScanBar, Syllable


def syllable(text, x, goes_on=False):
    return Syllable(text, x, x - 10, x + 10, 100, goes_on)


def bar(*steps, lines=()):
    return ScanBar(1, 0, 400, [(50 + 100 * i, s) for i, s in enumerate(steps)], [], [list(l) for l in lines])


def test_a_repeat_written_out_goes_back_to_the_same_bars():
    scan = [bar(28, 30, 32), bar(33, 31), bar(28, 28, 35), bar(30, 29)]
    tune = [[h[1] for h in b.heads] for b in scan]
    assert underlay.match_bars(tune[:2] + tune, scan) == [0, 1, 0, 1, 2, 3]


def test_a_bar_the_reader_dropped_does_not_shift_the_rest():
    scan = [bar(28, 30, 32), bar(28, 28, 35), bar(30, 29, 31)]
    found = underlay.match_bars([[28, 30, 32], [34, 34, 27, 27], [28, 28, 35], [30, 29, 31]], scan)
    assert found[0] == 0 and found[2:] == [1, 2]


def test_syllables_go_to_the_notes_above_them_and_a_held_note_gets_none():
    b = bar(28, 30, 32, 33)
    found = underlay.place([(0, 28), (0.25, 30), (0.5, 32), (0.75, 33)], b, [syllable("Si", 52, True), syllable("lent", 247)])
    assert [[s.text for s in f] for f in found] == [["Si"], [], ["lent"], []]


def test_two_syllables_on_one_note_share_it():
    found = underlay.place([(0, 28)], bar(28), [syllable("the", 45), syllable("on", 70)])
    assert found[0][0].text == "the~on"


def test_remarks_in_brackets_are_not_sung():
    row = [syllable(w, 50 * i) for i, w in enumerate(["ho", "ly", "(Solo", "ad", "lib)", "night"])]
    assert [s.text for s in underlay._sung_only(row)] == ["ho", "ly", "night"]


def test_a_smudge_below_the_piano_does_not_make_it_a_second_voice(tmp_path):
    staff = lambda n, y: (f'<part><staff id="{n}"><lines>' + "".join(f'<line><point x="0" y="{y + 20 * i}"/></line>' for i in range(5))
                          + "</lines></staff></part>")
    head = lambda n, x, y: f'<head staff="{n}" pitch="0"><bounds x="{x}" y="{y}" w="20" h="20"/></head>'
    xml = ('<sheet><system><stack left="0" right="400"/>' + staff(1, 100) + staff(2, 400) + staff(3, 700)
           + head(1, 90, 130) + head(1, 290, 130) + head(2, 90, 430) + "</system></sheet>")
    with zipfile.ZipFile(tmp_path / "p.omr", "w") as z:
        z.writestr("sheet#1/sheet#1.xml", xml)
    Image.new("L", (400, 1000), 255).save(tmp_path / "p.png")
    box = lambda text, x, y: {"text": text, "sure": 1, "x": x, "y": y, "w": 60, "h": 30, "parts": [{"text": text, "x": x, "w": 60}]}
    found = underlay.read_page(1, tmp_path / "p.omr", tmp_path / "p.png", [box("all", 70, 220), box("calm", 270, 220), box("bob", 70, 520)])
    assert [[[s.text for s in row] for row in b.lines] for b in found] == [[["all", "calm"]]]
