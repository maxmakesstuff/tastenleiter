"""The second language: German names for notes and chords, German ladder and explanations."""
import json
import re
import threading
import urllib.request

from sheetmaker import cli, explain, ladder, words
from sheetmaker.app import server


def test_notes_chords_and_keys_get_their_german_names():
    assert [words.note(n, "de") for n in ("B", "Bb", "F#", "Eb", "Ab", "Db", "C")] == ["H", "B", "Fis", "Es", "As", "Des", "C"]
    assert words.chord("F#m7/C#", "de") == "Fism7/Cis" and words.chord("Bb", "de") == "B" and words.chord("B7", "de") == "H7"
    assert words.key("F#m", "de") == "fis-Moll" and words.key("Bb", "de") == "B-Dur" and words.key("Em", "de") == "e-Moll"
    assert words.note("Bb", "en") == "Bb" and words.chord("B7", "en") == "B7" and words.key("Em", "en") == "Em"


def test_every_step_of_both_ladders_has_its_german():
    for version in cli.VERSIONS:
        english, german = ladder.labels(version), ladder.labels(version, "de")
        for name in english:
            assert len(german[name]) == len(english[name])
            assert all(de != en for de, en in zip(german[name], english[name])), name
    assert ladder.dims_for(9).describe("simple", "de")[2].startswith("linke Hand: ")


def test_every_sentence_of_the_explanations_has_its_german():
    for table in (explain.LH_SIMPLE, explain.LH_ARRANGED, explain.RHYTHM_WHY, explain.KEY_WHY, explain.RH_SIMPLE, explain.RH_ARRANGED):
        for sentence in table:
            assert sentence in words.DE, sentence
    # a German sentence keeps the placeholders of its English one
    names = lambda text: sorted(re.findall(r"\{(\w+)\}", text))
    for english, german in words.DE.items():
        assert names(english) == names(german), english


def test_a_level_is_explained_in_both_languages():
    song = cli.load("minuet-in-g", "arranged")
    arranged, rh, lh = cli.arrange(song, ladder.dims_for(9))
    german = explain.about(arranged, rh, lh, 9, "arranged", song.bars[0].key.name, "de")
    english = explain.about(arranged, rh, lh, 9, "arranged", song.bars[0].key.name, "en")
    assert [p["head"] for p in german][:2] == ["Die Harmonie", "Was die linke Hand macht"]
    assert [p["head"] for p in english][:2] == ["The harmony", "What the left hand does"]
    text = " ".join(p["text"] for p in german)
    assert "G/H" in text and "Takt 1 (G)" in text      # B is H in German, also as the bass of a chord
    assert not re.search(r"\b(the|bars?|chords?|left hand)\b", text), text
    assert cli.page_texts(9, "arranged", ladder.dims_for(9))["de"][0] == "Stufe 9, nach dem Original arrangiert"


def test_the_language_is_one_setting_for_all_screens(tmp_path, monkeypatch):
    monkeypatch.setattr(cli, "PROFILE", tmp_path / "profile.yaml")
    running = server.Server(("127.0.0.1", 0), server.Handler)
    threading.Thread(target=running.serve_forever, daemon=True).start()
    url = f"http://127.0.0.1:{running.server_address[1]}"

    def call(path, body=None):
        request = urllib.request.Request(url + path, data=json.dumps(body).encode() if body is not None else None)
        try:
            with urllib.request.urlopen(request, timeout=5) as response:
                return response.status, json.loads(response.read())
        except urllib.error.HTTPError as error:
            return error.code, json.loads(error.read())

    try:
        assert call("/api/status")[1]["language"] == "de"            # German unless chosen otherwise
        assert "Stufe" not in json.dumps(call("/api/library")[1]["ladders"]) and "Basston" in call("/api/library")[1]["ladders"]["simple"][0]["adds"]
        assert call("/api/song/no-such-song")[1]["error"] == "Dieses Stück gibt es nicht"
        assert call("/api/language", {"language": "fr"})[0] == 400
        assert call("/api/language", {"language": "en"}) == (200, {"language": "en"})
        assert cli.load_profile()["language"] == "en"
        assert "bass note" in call("/api/library")[1]["ladders"]["simple"][0]["adds"]
        assert call("/api/song/no-such-song")[1]["error"] == "No such song"
    finally:
        running.shutdown()
        running.server_close()
