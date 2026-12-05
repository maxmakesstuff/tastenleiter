import assert from 'node:assert/strict';
import { test } from 'node:test';
import { buildSteps, Follower, readyForNextLevel, troubleBars, OK, WRONG, MISSED } from '../../src/sheetmaker/app/static/follower.js';

// C D E | F+A(lh C3) G  — quarter notes
const events = [
  { id: 'r0', hand: 'r', t: 0, s: 0, bar: 1, pitches: [60] },
  { id: 'l0', hand: 'l', t: 0, s: 0, bar: 1, pitches: [48] },
  { id: 'r1', hand: 'r', t: 1, s: 1, bar: 1, pitches: [62] },
  { id: 'r2', hand: 'r', t: 2, s: 2, bar: 1, pitches: [64] },
  { id: 'r3', hand: 'r', t: 3, s: 3, bar: 1, pitches: [65, 69] },
  { id: 'r4', hand: 'r', t: 4, s: 4, bar: 2, pitches: [67] },
  { id: 'r5', hand: 'r', t: 5, s: 5, bar: 2, pitches: [69] },
  { id: 'r6', hand: 'r', t: 6, s: 6, bar: 2, pitches: [71] },
  { id: 'r7', hand: 'r', t: 7, s: 7, bar: 2, pitches: [72] },
];

test('steps join both hands and can be limited to one', () => {
  assert.equal(buildSteps(events).length, 8);
  assert.deepEqual(buildSteps(events)[0].notes.map((n) => n.midi), [60, 48]);
  assert.deepEqual(buildSteps(events, 'l').map((s) => s.notes[0].midi), [48]);
});

test('a clean run reaches the end with everything right', () => {
  const f = new Follower(buildSteps(events), { targetBpm: 60 });
  let t = 0;
  for (const keys of [[60, 48], [62], [64], [65, 69], [67], [69], [71], [72]]) { keys.forEach((k) => f.noteOn(k, t)); t += 1000; }
  assert.ok(f.done);
  const s = f.summary();
  assert.equal(s.accuracy, 1);
  assert.equal(s.bpm, 60);
  assert.ok(s.steadiness > 0.95);
});

test('a wrong key is marked and the piece goes on', () => {
  const f = new Follower(buildSteps(events));
  f.noteOn(60, 0); f.noteOn(48, 10);
  assert.equal(f.noteOn(61, 1000).type, 'wrong');
  assert.equal(f.index, 2);
  assert.equal(f.marks.get('r1-0'), WRONG);
  f.noteOn(64, 2000);
  assert.equal(f.index, 3);
  assert.equal(f.marks.get('r2-0'), OK);
});

test('playing the right key straight after a wrong one counts as a correction, not as the next note', () => {
  const f = new Follower(buildSteps(events));
  f.noteOn(60, 0); f.noteOn(48, 0);
  f.noteOn(61, 1000);
  assert.equal(f.noteOn(62, 1300).type, 'corrected');
  assert.equal(f.index, 2);
  assert.equal(f.marks.get('r1-0'), WRONG);
});

test('a skipped note is marked as missed and the follower catches up', () => {
  const f = new Follower(buildSteps(events));
  f.noteOn(60, 0); f.noteOn(48, 0);
  f.noteOn(64, 1000);  // D left out
  assert.equal(f.marks.get('r1-0'), MISSED);
  assert.equal(f.index, 3);
});

test('wait mode stays on the note until it is right', () => {
  const f = new Follower(buildSteps(events), { wait: true });
  f.noteOn(60, 0); f.noteOn(48, 0);
  assert.equal(f.noteOn(64, 500).waiting, true);
  assert.equal(f.index, 1);
  f.noteOn(62, 900);
  assert.equal(f.index, 2);
});

test('lenient mode lets one heard note stand for the chord', () => {
  const f = new Follower(buildSteps(events), { lenient: true });
  f.noteOn(60, 0);
  assert.equal(f.index, 1);
  assert.equal(f.marks.get('l0-0'), OK);
});

test('tempo: slow but even playing is steady, a stall is a hesitation', () => {
  const f = new Follower(buildSteps(events), { targetBpm: 120 });
  const keys = [[60, 48], [62], [64], [65, 69], [67], [69], [71], [72]];
  let t = 0;
  keys.forEach((ks, i) => { ks.forEach((k) => f.noteOn(k, t)); t += i === 5 ? 4000 : 1000; });
  const tempo = f.summary();
  assert.equal(tempo.bpm, 60);
  assert.equal(tempo.hesitations, 1);
  assert.ok(tempo.bars[2] > 0);
});

test('next level is suggested after two clean runs, trouble bars are ranked', () => {
  const good = { finished: true, accuracy: 0.97, steadiness: 0.8, bpm: 80, target: 90, bars: { 3: 1 } };
  const poor = { ...good, accuracy: 0.8, bars: { 3: 2, 7: 1 } };
  assert.equal(readyForNextLevel([poor, good, good]), true);
  assert.equal(readyForNextLevel([good, poor]), false);
  assert.equal(readyForNextLevel([{ ...good, hands: 'l' }, { ...good, hands: 'r' }]), false, 'one hand at a time is not the level');
  assert.deepEqual(troubleBars([poor, good])[0], { bar: 3, n: 3 });
});
