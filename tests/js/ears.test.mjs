import assert from 'node:assert/strict';
import { test } from 'node:test';
import { buildSteps, Follower } from '../../src/sheetmaker/app/static/follower.js';
import { Ears, MicFollower, hz } from '../../src/sheetmaker/app/static/ears.js';

const RATE = 44100;

// A plucked-string-like tone: a few decaying harmonics, as a piano note roughly looks to the ears.
function tone(out, midi, at, seconds, loud = 0.3) {
  const start = Math.floor(at * RATE), n = Math.floor(seconds * RATE);
  for (let i = 0; i < n && start + i < out.length; i++) {
    const t = i / RATE;
    let v = 0;
    for (let h = 1; h <= 5; h++) v += Math.sin(2 * Math.PI * hz(midi) * h * t) * Math.exp(-t * (1.5 + 0.7 * h)) / h;
    out[start + i] += loud * v * Math.min(1, t / 0.004);
  }
}

function play(notes, seconds, noise = 0) {
  const audio = new Float32Array(Math.floor(seconds * RATE));
  for (const [midi, at] of notes) tone(audio, midi, at, 1.2);
  let seed = 11;
  if (noise) for (let i = 0; i < audio.length; i++) { seed = (seed * 1103515245 + 12345) & 0x7fffffff; audio[i] += noise * (seed / 0x3fffffff - 1); }
  return audio;
}

function follow(events, audio) {
  const follower = new Follower(buildSteps(events), { lenient: true, targetBpm: 100 });
  const mic = new MicFollower(follower, new Ears(RATE));
  const seen = [];
  for (let at = 0; at < audio.length; at += 2048) seen.push(...mic.feed(audio.subarray(at, at + 2048)));
  return { follower, seen };
}

const tune = [60, 62, 64, 65, 67, 65, 64, 62, 60, 64, 67, 72];
const events = tune.map((midi, i) => ({ id: `r${i}`, hand: 'r', t: i, s: 0.5 + i * 0.6, bar: 1 + Math.floor(i / 4), pitches: [midi] }));

test('a tune played as written is followed to the end, in a noisy room too', () => {
  for (const noise of [0, 0.01]) {
    const { follower, seen } = follow(events, play(tune.map((midi, i) => [midi, 0.5 + i * 0.6]), 9, noise));
    assert.ok(follower.done, `stopped at step ${follower.index} with noise ${noise}`);
    assert.equal(seen.filter((r) => r.type === 'wrong').length, 0);
    assert.ok(Math.abs(follower.summary().bpm - 100) <= 4);
  }
});

test('a clearly wrong key is marked and the tune goes on', () => {
  const played = tune.map((midi, i) => [i === 5 ? 70 : midi, 0.5 + i * 0.6]);
  const { follower, seen } = follow(events, play(played, 9));
  assert.ok(follower.done);
  assert.equal(seen.filter((r) => r.type === 'wrong').length, 1);
  assert.equal(follower.marks.get('r5-0'), 'wrong');
});

test('silence and steady noise move nothing', () => {
  const { follower } = follow(events, play([], 4, 0.02));
  assert.equal(follower.index, 0);
});

test('a chord with the left hand counts when the tune note is heard', () => {
  const both = [{ id: 'l0', hand: 'l', t: 0, s: 0.5, bar: 1, pitches: [48] }, ...events];
  const { follower } = follow(both, play([[48, 0.5], ...tune.map((midi, i) => [midi, 0.5 + i * 0.6])], 9));
  assert.ok(follower.done);
});

test('small sounds in a quiet room (a chair, a click) move nothing', () => {
  const audio = play([], 6, 0.0004);
  for (const at of [1.0, 2.3, 3.1, 4.6]) tone(audio, [60, 64, 62, 67][Math.floor(at) % 4], at, 0.3, 0.001);
  const { follower } = follow(events, audio);
  assert.equal(follower.index, 0);
});

// A voice-like sound: harmonics on a pitch between the keys that glides, with slow syllables.
function voice(out, at, seconds, fromMidi, toMidi, loud = 0.2) {
  const start = Math.floor(at * RATE), n = Math.floor(seconds * RATE);
  let phase = 0;
  for (let i = 0; i < n && start + i < out.length; i++) {
    const t = i / RATE, f = hz(fromMidi + (toMidi - fromMidi) * (i / n));
    phase += 2 * Math.PI * f / RATE;
    let v = 0;
    for (let h = 1; h <= 6; h++) v += Math.sin(h * phase) / h;
    out[start + i] += loud * v * Math.min(1, t / 0.03, (seconds - t) / 0.03);
  }
}

test('a voice near the expected note moves nothing: it is not in tune and does not stay put', () => {
  const audio = play([], 8, 0.0005);
  // "syllables" around the first note of the tune (60), between the keys
  [[60.5, 60.6], [59.5, 59.4], [60.6, 61.4], [59.4, 58.6], [60.5, 60.5], [61.5, 60.6]].forEach(([a, b], i) => voice(audio, 0.6 + i * 1.1, 0.35, a, b));
  const run = (options) => {
    const follower = new Follower(buildSteps(events), { lenient: true, targetBpm: 100 });
    const mic = new MicFollower(follower, new Ears(RATE), options);
    const seen = [];
    for (let at = 0; at < audio.length; at += 2048) seen.push(...mic.feed(audio.subarray(at, at + 2048)));
    return follower.index + seen.filter((r) => r.type === 'wrong').length;
  };
  assert.ok(run({ inTune: 1e9, inTuneWrong: 1e9, keep: 0 }) > 0, 'without the check this voice would be taken for notes');
  assert.equal(run(), 0);
});
