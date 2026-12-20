"""Listening copy: a recording of an arrangement, playable in any audio player.

MIDI files need a synthesiser with a sound bank, which many players lack (VLC on macOS crashes on
them), so the build also writes real audio. With FluidSynth and the piano samples in
`soundfonts/` it is a sampled Yamaha grand played with pedal and dynamics (`perform`, `render`);
without them a plain built-in synth (`synthesize`).
"""
from __future__ import annotations

import random
import shutil
import struct
import subprocess
import wave
from pathlib import Path

import numpy as np

RATE = 22050
HARMONICS = [(1, 1.0), (2, 0.45), (3, 0.25), (4, 0.12), (5, 0.06)]
RELEASE = 0.12  # seconds of fade after the key is let go

SOUNDFONT = Path(__file__).resolve().parents[2] / "soundfonts" / "salamander-grand.sf2"
MELODY, INNER, BASS = 84, 60, 58  # key velocities: the tune sings above the notes under it and the left hand
PEDAL_LIFT = 0.03  # seconds the pedal is up at a harmony change, so the old chord clears ...
PEDAL_CATCH = 0.09  # ... and goes down again just after the new notes are struck
ROLL = 0.012  # seconds between the notes of a chord, bottom to top


def _tone(midi: int, seconds: float) -> np.ndarray:
    """One struck-string-like note: a few harmonics, quick attack, slow decay, short release."""
    freq = 440.0 * 2 ** ((midi - 69) / 12)
    n = int((seconds + RELEASE) * RATE)
    t = np.arange(n) / RATE
    wave_ = sum(a * np.sin(2 * np.pi * freq * k * t) * np.exp(-t * (1.2 + 0.6 * k)) for k, a in HARMONICS)
    wave_ *= np.minimum(1.0, t / 0.005)
    tail = int(RELEASE * RATE)
    wave_[-tail:] *= np.linspace(1.0, 0.0, tail)
    return wave_


def _clock(song, bpm: float):
    """Quarter-note position -> seconds. Steady, with a ritardando over the last two bars."""
    quarter = 60.0 / bpm
    if song is None or len(song.bars) < 4:
        return lambda t: float(t) * quarter
    start, end = float(song.bars[-2].start), float(song.end)
    grid = np.linspace(0.0, end, int(end * 8) + 1)
    pace = 1.0 + 0.45 * np.clip((grid - start) / (end - start), 0.0, 1.0)  # ends 45 % slower
    seconds = np.concatenate(([0.0], np.cumsum(np.diff(grid) * quarter * pace[:-1])))
    return lambda t: float(np.interp(float(t), grid, seconds, right=seconds[-1] + (float(t) - end) * quarter * 1.45))


def _accent(song, onset) -> float:
    """Metric weight: bar start strongest, other beats lighter, notes between beats lightest."""
    if song is None:
        return 1.0
    bar = song.bar_at(onset)
    pos = onset - bar.start + bar.lead
    return 1.0 if pos == 0 else 0.88 if pos % bar.beat == 0 else 0.76


def _phrasing(events) -> list[float]:
    """Loudness per melody note: each phrase grows towards its last note, the one that is held."""
    out, phrase = [], []
    for i, (onset, dur, _) in enumerate(events):
        phrase.append(i)
        gap = events[i + 1][0] - (onset + dur) if i + 1 < len(events) else 1
        if dur >= 2 or gap > 0:
            out += [0.7 + 0.3 * (k + 1) / len(phrase) for k in range(len(phrase))]
            phrase = []
    return out


def synthesize(hands, bpm: float, song=None) -> np.ndarray:
    """hands: (events, gain) per hand; events are (onset, dur, pitches) in quarter notes.

    With a song the playing is shaped like a person would: bar accents, phrases that grow
    towards their long note, a slowing ending. Without one every note is played alike.
    """
    clock = _clock(song, bpm)
    end = max((clock(on + dur) for events, _ in hands for on, dur, _ in events), default=0.0)
    out = np.zeros(int((end + 1.5) * RATE))
    for h, (events, gain) in enumerate(hands):
        shape = _phrasing(events) if song is not None and h == 0 else [1.0] * len(events)
        for (onset, dur, pitches), loud in zip(events, shape):
            start_s = clock(onset)
            start = int(start_s * RATE)
            level = gain * loud * _accent(song, onset)
            for pitch in pitches:
                tone = _tone(pitch.midi, clock(onset + dur) - start_s)
                out[start:start + len(tone)] += level * tone[: len(out) - start]
    peak = np.abs(out).max()
    return out / peak * 0.85 if peak else out


def _room(dry: np.ndarray) -> np.ndarray:
    """A little reverb so the notes do not stop dead: the signal convolved with a decaying noise tail."""
    n = int(1.2 * RATE)
    tail = np.random.default_rng(7).standard_normal(n) * np.exp(-np.arange(n) / (0.28 * RATE))
    size = len(dry) + n
    wet = np.fft.irfft(np.fft.rfft(dry, size) * np.fft.rfft(tail, size), size)[: len(dry)]
    mix = dry + 0.22 * wet / (np.abs(wet).max() or 1.0)
    return mix / np.abs(mix).max() * 0.85


def perform(song, rh, lh, bpm: float, inner=()):
    """Turn the two hands into a performance: (start, end, key, velocity) in seconds, and pedal moves.

    The tune is voiced above the accompaniment, bars and phrases are shaped as in `synthesize`,
    chords are very slightly rolled, and the pedal changes with the harmony (and at least once a
    bar): up on the change, down again right after, the way a pianist catches the new chord.
    """
    clock = _clock(song, bpm)
    human = random.Random(7)  # the same page always sounds the same
    notes = []
    for events, top, is_melody in ((rh, MELODY, True), (lh, BASS, False), (list(inner), INNER, False)):
        shape = _phrasing(events) if is_melody else [1.0] * len(events)
        for (onset, dur, pitches), loud in zip(events, shape):
            start, end = clock(onset), clock(onset + dur)
            ordered = sorted(pitches, key=lambda p: p.midi)
            for k, pitch in enumerate(ordered):
                base = top if not is_melody or k == len(ordered) - 1 else INNER
                velocity = base * loud * _accent(song, onset) + human.uniform(-3, 3)
                begin = start + k * ROLL + human.uniform(0, 0.006)
                notes.append((begin, max(end, begin + 0.08), pitch.midi, max(20, min(120, round(velocity)))))
    changes = {b.start for b in song.bars} | {c.onset for c in song.chords if c.chord}
    first = min((n[0] for n in notes), default=0.0)
    pedal = []
    for t in sorted(changes):
        at = clock(t)
        if at > first:
            pedal.append((at - PEDAL_LIFT, False))
        pedal.append((at + PEDAL_CATCH, True))
    finish = max((n[1] for n in notes), default=0.0)
    pedal = [(t, down) for t, down in pedal if t < finish] + [(finish + 1.2, False)]  # the last chord rings on
    return sorted(notes), pedal


def midi_bytes(notes, pedal, tail: float = 2.0) -> bytes:
    """A standard MIDI file of the performance, one tick per millisecond; `tail` lets the sound ring out."""
    events = [(round(t * 1000), 1, bytes([0xB0, 64, 127 if down else 0])) for t, down in pedal]
    for start, end, key, velocity in notes:
        events.append((round(start * 1000), 2, bytes([0x90, key, velocity])))
        events.append((round(end * 1000), 0, bytes([0x80, key, 0])))
    events.sort()
    last = max((t for t, _, _ in events), default=0)
    events.append((last + round(tail * 1000), 1, bytes([0xB0, 64, 0])))

    def varlen(n: int) -> bytes:
        out = [n & 0x7F]
        while n := n >> 7:
            out.append(0x80 | n & 0x7F)
        return bytes(reversed(out))

    track = b"\x00\xff\x51\x03\x07\xa1\x20" + b"\x00\xc0\x00"  # 120 bpm at 500 ticks per quarter = 1 ms per tick
    now = 0
    for t, _, message in events:
        track += varlen(t - now) + message
        now = t
    track += b"\x00\xff\x2f\x00"
    return b"MThd" + struct.pack(">IHHH", 6, 0, 1, 500) + b"MTrk" + struct.pack(">I", len(track)) + track


def sampled() -> bool:
    return bool(shutil.which("fluidsynth")) and SOUNDFONT.exists()


def render(midi: Path, wav: Path) -> None:
    """Play a MIDI file on the sampled grand into a wav file, with a little room around it."""
    subprocess.run(["fluidsynth", "-ni", "-q", "-F", str(wav), "-r", "44100", "-g", "0.6", "-C", "0", "-R", "1",
                    "-o", "synth.reverb.room-size=0.55", "-o", "synth.reverb.damp=0.35",
                    "-o", "synth.reverb.level=0.35", "-o", "synth.reverb.width=0.9",
                    "-o", "synth.polyphony=512", str(SOUNDFONT), str(midi)],
                   check=True, capture_output=True)
    with wave.open(str(wav), "rb") as handle:
        params, frames = handle.getparams(), handle.readframes(handle.getnframes())
    samples = np.frombuffer(frames, dtype="<i2").astype(float)
    peak = np.abs(samples).max()
    if peak:
        samples *= 0.9 * 32767 / peak
    with wave.open(str(wav), "wb") as handle:
        handle.setparams(params)
        handle.writeframes(samples.astype("<i2").tobytes())


def write(path: Path, rh, lh, bpm: float, song=None, bitrate: str = "160k", inner=()) -> Path:
    """Write the recording next to the PDF: .m4a when ffmpeg is installed, otherwise .wav."""
    wav = path.with_suffix(".wav")
    if song is not None and sampled():
        played = path.with_suffix(".played.mid")
        played.write_bytes(midi_bytes(*perform(song, rh, lh, bpm, inner)))
        render(played, wav)
        played.unlink()
        return _compress(wav, bitrate, ["-af", "loudnorm=I=-18:TP=-1.5:LRA=14", "-ar", "44100"])
    samples = (_room(synthesize([(rh, 1.0), (lh, 0.5), (list(inner), 0.6)], bpm, song)) * 32767).astype("<i2")
    with wave.open(str(wav), "wb") as handle:
        handle.setnchannels(1)
        handle.setsampwidth(2)
        handle.setframerate(RATE)
        handle.writeframes(samples.tobytes())
    return _compress(wav, "96k")


def _compress(wav: Path, bitrate: str, extra: tuple | list = ()) -> Path:
    if not shutil.which("ffmpeg"):
        return wav
    m4a = wav.with_suffix(".m4a")
    done = subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-i", str(wav), *extra, "-c:a", "aac", "-b:a", bitrate, str(m4a)],
                          capture_output=True, text=True)
    if done.returncode != 0:
        return wav
    wav.unlink()
    return m4a
