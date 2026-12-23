"""The app server: what it serves, what only the Mac itself may do, and the links between screens."""
import json
import threading
import time
import urllib.error
import urllib.request

import pytest

from sheetmaker import cli
from sheetmaker.app import server


@pytest.fixture
def app(tmp_path, monkeypatch):
    monkeypatch.setattr(server, "PROGRESS", tmp_path / "progress.json")
    monkeypatch.setattr(server, "language", lambda: "en")
    running = server.Server(("127.0.0.1", 0), server.Handler)
    threading.Thread(target=running.serve_forever, daemon=True).start()
    yield f"http://127.0.0.1:{running.server_address[1]}", running
    running.shutdown()
    running.server_close()


def call(url, body=None, headers=None):
    request = urllib.request.Request(url, data=json.dumps(body).encode() if body is not None else None, headers=headers or {})
    try:
        with urllib.request.urlopen(request, timeout=5) as response:
            return response.status, response.read(), dict(response.headers)
    except urllib.error.HTTPError as error:
        return error.code, error.read(), dict(error.headers)


def test_titles_become_file_names():
    assert server.slugify("Für Elise (leicht)") == "fuer-elise-leicht"
    assert server.slugify("  Ode to Joy! ") == "ode-to-joy"


def test_library_and_page_are_served(app):
    url, _ = app
    status, body, _ = call(f"{url}/api/library")
    data = json.loads(body)
    assert status == 200 and len(data["ladder"]) == 20 and data["ladder"][19]["level"] == 20  # 19 steps and the original
    assert "original" in data["ladders"]["arranged"][6]["adds"] and "original" not in data["ladders"]["simple"][6]["adds"]
    assert any(song["slug"] == "the-entertainer" for song in data["songs"])
    minuet = next(song for song in data["songs"] if song["slug"] == "minuet-in-g")
    assert minuet["versions"] == ["simple", "arranged"] and minuet["top"] == 20 and minuet["original"]
    assert next(song for song in data["songs"] if song["slug"] == "ode-to-joy")["top"] == 19
    status, body, headers = call(f"{url}/")
    assert status == 200 and b"Tastenleiter" in body
    assert call(f"{url}/static/../server.py")[0] == 404
    assert call(f"{url}/media/the-entertainer/4/../../../profile.yaml")[0] == 404


def test_audio_can_be_fetched_in_pieces(app, tmp_path, monkeypatch):
    url, _ = app
    monkeypatch.setattr(server, "STATIC", tmp_path)
    (tmp_path / "sound.m4a").write_bytes(bytes(range(200)))
    status, body, headers = call(f"{url}/static/sound.m4a", headers={"Range": "bytes=10-19"})
    assert status == 206 and body == bytes(range(10, 20))
    assert headers["Content-Range"] == "bytes 10-19/200" and headers["Content-Type"] == "audio/mp4"
    status, body, _ = call(f"{url}/static/sound.m4a", headers={"Range": "bytes=190-"})
    assert status == 206 and len(body) == 10
    assert call(f"{url}/static/sound.m4a", headers={"Range": "bytes=500-"})[0] == 416


def test_a_shared_screen_may_practise_but_not_change_the_library(app):
    url, running = app
    assert json.loads(call(f"{url}/api/status")[1])["this_mac"] is True
    running.shared = True  # as if the request came in over the home network
    assert json.loads(call(f"{url}/api/status")[1])["this_mac"] is False
    for path, body in (("/api/ingest", {"pdf": "x.pdf", "first": 1, "last": 1, "title": "X"}),
                       ("/api/check", {"song": "the-entertainer"}), ("/api/share", {"on": True}), ("/api/build", {"song": "the-entertainer"})):
        assert call(f"{url}{path}", body)[0] == 403
    assert call(f"{url}/api/sources")[0] == 403
    status, body, _ = call(f"{url}/api/progress", {"song": "the-entertainer", "level": 4, "run": {"accuracy": 0.9}})
    assert status == 200 and json.loads(body)["4"][0]["accuracy"] == 0.9
    assert json.loads(call(f"{url}/api/progress?song=the-entertainer")[1])["4"][0]["date"]


def test_a_song_switches_between_its_versions(app, tmp_path, monkeypatch):
    url, _ = app
    monkeypatch.setattr(cli, "PROFILE", tmp_path / "profile.yaml")
    info = lambda: json.loads(call(f"{url}/api/song/minuet-in-g")[1])
    assert info()["version"] == "simple"
    assert call(f"{url}/api/version", {"song": "minuet-in-g", "version": "arranged"})[0] == 200
    assert info()["version"] == "arranged"
    assert call(f"{url}/api/version", {"song": "ode-to-joy", "version": "arranged"})[0] == 400  # it has no .score
    # each ladder keeps its own practice history; the original's is shared
    call(f"{url}/api/progress", {"song": "minuet-in-g", "level": 7, "run": {"accuracy": 0.5}})
    call(f"{url}/api/progress", {"song": "minuet-in-g", "level": 20, "run": {"accuracy": 0.7}})
    call(f"{url}/api/version", {"song": "minuet-in-g", "version": "simple"})
    runs = json.loads(call(f"{url}/api/progress?song=minuet-in-g")[1])
    assert "7" not in runs and runs["20"][0]["accuracy"] == 0.7
    assert call(f"{url}/api/level", {"song": "minuet-in-g", "level": 20})[0] == 200
    assert call(f"{url}/api/level", {"song": "ode-to-joy", "level": 20})[0] == 400


def test_a_song_moves_into_a_folder_and_out_again(app, tmp_path, monkeypatch):
    url, _ = app
    monkeypatch.setattr(cli, "PROFILE", tmp_path / "profile.yaml")
    folder = lambda: json.loads(call(f"{url}/api/song/ode-to-joy")[1])["folder"]
    assert folder() == ""
    assert call(f"{url}/api/folder", {"song": "ode-to-joy", "folder": "  Winter   evenings "})[0] == 200
    assert folder() == "Winter evenings"
    listed = {song["slug"]: song["folder"] for song in json.loads(call(f"{url}/api/library")[1])["songs"]}
    assert listed["ode-to-joy"] == "Winter evenings" and listed["minuet-in-g"] == ""
    assert call(f"{url}/api/folder", {"song": "ode-to-joy", "folder": ""})[0] == 200
    assert folder() == ""
    assert call(f"{url}/api/folder", {"song": "no-such-song", "folder": "x"})[0] == 400


def test_sharing_offers_a_qr_code_of_the_address(monkeypatch):
    class Shared(server.Sharing):
        def urls(self):
            return ["http://piano.local:8765", "http://192.168.1.20:8765"]

    sharing = Shared.__new__(Shared)
    sharing.server = None
    assert sharing.qr() == ""
    sharing.server = object()
    assert sharing.qr().startswith("<svg") and "viewBox" in sharing.qr()


def test_a_recording_of_a_run_is_kept_on_this_mac_only(app, tmp_path, monkeypatch):
    url, running = app
    monkeypatch.setattr(cli, "WORK", tmp_path / "work")
    monkeypatch.setattr(cli, "ROOT", tmp_path)

    def send(query, body=b"RIFFxxxx"):
        request = urllib.request.Request(f"{url}/api/recording?{query}", data=body)
        try:
            with urllib.request.urlopen(request, timeout=5) as response:
                return response.status, json.loads(response.read())
        except urllib.error.HTTPError as error:
            return error.code, json.loads(error.read())

    status, saved = send("song=ode-to-joy&stamp=20260101-120000&part=wav")
    assert status == 200 and (tmp_path / saved["file"]).read_bytes() == b"RIFFxxxx"
    assert send("song=../etc&stamp=20260101-120000&part=wav")[0] == 400
    assert send("song=ode-to-joy&stamp=20260101-120000&part=sh")[0] == 400
    running.shared = True
    assert send("song=ode-to-joy&stamp=20260101-120000&part=wav")[0] == 403


def test_what_one_screen_reports_reaches_the_others(app):
    url, _ = app
    received = []

    def listen():
        with urllib.request.urlopen(f"{url}/api/events", timeout=5) as stream:
            for raw in stream:
                if raw.startswith(b"data: "):
                    received.append(json.loads(raw[6:]))
                    return

    listener = threading.Thread(target=listen, daemon=True)
    listener.start()
    time.sleep(0.3)
    call(f"{url}/api/session", {"type": "command", "action": "start", "song": "the-entertainer", "level": 4})
    listener.join(3)
    assert received and received[0]["action"] == "start"


def test_the_check_hands_claude_a_full_briefing(tmp_path, monkeypatch):
    fake = tmp_path / "claude"
    fake.write_text("#!/bin/sh\necho \"asked: $2\" | head -c 120\necho\necho done checking\n")
    fake.chmod(0o755)
    monkeypatch.setenv("TASTENLEITER_CLAUDE", str(fake))
    text = server.briefing("the-entertainer", "bar 12 sounds wrong")
    assert "songs/the-entertainer.song" in text and "bar 12 sounds wrong" in text and "checked: true" in text
    job = server.Job("check", "test")
    server.check_with_claude(job, "the-entertainer", "bar 12 sounds wrong")
    assert any("done checking" in line for line in job.log)


def test_claudes_event_stream_becomes_readable_lines():
    event = {"type": "assistant", "message": {"content": [{"type": "text", "text": "Bar 7 was dropped."},
                                                          {"type": "tool_use", "name": "Edit", "input": {"file_path": "songs/x.song"}}]}}
    assert server.narrate(json.dumps(event)) == "Bar 7 was dropped.\n[Edit] songs/x.song"
    assert server.narrate(json.dumps({"type": "system"})) is None
    assert server.narrate("plain words") == "plain words"


def test_without_claude_the_check_says_so(app, monkeypatch):
    url, _ = app
    monkeypatch.setattr(server, "claude_path", lambda: None)
    status, body, _ = call(f"{url}/api/check", {"song": "the-entertainer"})
    assert status == 409 and "not installed" in json.loads(body)["error"]


def test_choosing_a_level_is_logged(tmp_path, monkeypatch):
    profile = tmp_path / "profile.yaml"
    monkeypatch.setattr(cli, "PROFILE", profile)
    server.set_level("the-entertainer", 6, "two clean runs in the app")
    saved = cli.load_profile()
    assert saved["songs"]["the-entertainer"]["level"] == 6
    assert saved["history"][-1]["note"] == "two clean runs in the app"
