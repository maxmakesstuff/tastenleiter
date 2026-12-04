"""Render a practice take of one level as audio, the way a learner might play it: slower, with
wrong notes, left-out notes and a stall. Used to test the microphone listener without a piano.

    uv run python tests/make_take.py the-entertainer 4 work/takes/slow.wav --speed 0.6 --wrong 9 --skip 14 --stall 20
"""
import argparse
import random
from pathlib import Path

from sheetmaker import audio, cli, ladder, skeleton


def main() -> None:
    p = argparse.ArgumentParser()
    p.add_argument("song"); p.add_argument("level", type=int); p.add_argument("out")
    p.add_argument("--speed", type=float, default=1.0)
    p.add_argument("--wrong", type=int, default=0, help="every n-th melody note is a neighbouring key")
    p.add_argument("--skip", type=int, default=0, help="every n-th melody note is left out")
    p.add_argument("--stall", type=int, default=0, help="a two-second stall before every n-th melody note")
    p.add_argument("--no-pedal", action="store_true")
    args = p.parse_args()
    song = skeleton.load(cli.song_path(args.song))
    arranged, rh, lh = cli.arrange(song, ladder.dims_for(args.level))
    bpm = float(song.meta.get("tempo") or 90) * args.speed
    notes, pedal = audio.perform(arranged, sorted(rh), sorted(lh), bpm)
    clock = audio._clock(arranged, bpm)
    melody = {round(clock(onset), 3) for onset, _, _ in rh}
    rng = random.Random(3)
    out, shift, count, changed = [], 0.0, 0, []
    stalls = []
    for start, end, key, velocity in notes:
        is_melody = any(abs(start - m) < 0.03 for m in melody) and velocity > 62
        if is_melody:
            count += 1
            if args.stall and count % args.stall == 0:
                shift += 2.0
                stalls.append(round(start, 2))
            if args.skip and count % args.skip == 0:
                changed.append(("skip", round(start + shift, 2), key))
                continue
            if args.wrong and count % args.wrong == 0:
                wrong = key + rng.choice([-2, -1, 1, 2])
                changed.append(("wrong", round(start + shift, 2), wrong))
                key = wrong
        out.append((start + shift, end + shift, key, velocity))
    stall_at = iter(stalls)
    pedal = [] if args.no_pedal else [(t + sum(2.0 for s in stalls if s <= t), down) for t, down in pedal]
    target = Path(args.out)
    target.parent.mkdir(parents=True, exist_ok=True)
    midi = target.with_suffix(".mid")
    midi.write_bytes(audio.midi_bytes(out, pedal))
    audio.render(midi, target)
    midi.unlink()
    print(f"{target}: {len(out)} notes; " + ", ".join(f"{kind} at {at}s" for kind, at, _ in changed[:8]) + (" ..." if len(changed) > 8 else ""))
    print(f"wrong={sum(1 for c in changed if c[0] == 'wrong')} skipped={sum(1 for c in changed if c[0] == 'skip')} stalls={len(stalls)}")


if __name__ == "__main__":
    main()
