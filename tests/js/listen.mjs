// Plays a recording to the ears as if it came through the microphone and reports how well the
// follower kept up.  node tests/js/listen.mjs <score.json> <audio> [--noise 0.01] [--speed 0.7] [--verbose]
import { execFileSync } from 'node:child_process';
import { readFileSync } from 'node:fs';
import { buildSteps, Follower } from '../../src/sheetmaker/app/static/follower.js';
import { Ears, MicFollower } from '../../src/sheetmaker/app/static/ears.js';

export function listen(scorePath, audioPath, { noise = 0, speed = 1, rate = 44100, verbose = false, hands = 'both', room = false, free = false, mic: micOptions = {} } = {}) {
  const score = JSON.parse(readFileSync(scorePath, 'utf8'));
  const filters = [];
  if (speed !== 1) filters.push(`atempo=${speed}`);
  if (room) filters.push('highpass=f=150', 'lowpass=f=6000', 'aecho=0.8:0.7:40|90:0.3|0.2');
  const args = ['-v', 'error', '-i', audioPath, ...(filters.length ? ['-af', filters.join(',')] : []), '-ac', '1', '-ar', String(rate), '-f', 'f32le', '-'];
  const raw = execFileSync('ffmpeg', args, { maxBuffer: 1 << 30 });
  const audio = new Float32Array(raw.buffer, raw.byteOffset, raw.byteLength / 4);
  if (noise) { let seed = 7; for (let i = 0; i < audio.length; i++) { seed = (seed * 1103515245 + 12345) & 0x7fffffff; audio[i] += noise * (seed / 0x3fffffff - 1); } }
  const steps = buildSteps(score.events, hands);
  const follower = new Follower(steps, { lenient: true, targetBpm: score.bpm });
  const mic = new MicFollower(follower, new Ears(rate), micOptions);
  const errors = [];
  let wrongs = 0;
  const reached = new Map();
  for (let at = 0; at < audio.length; at += 2048) {
    const before = follower.index;
    for (const r of mic.feed(audio.subarray(at, at + 2048))) if (r.type === 'wrong') { wrongs++; if (verbose) console.log('wrong?', r.midi, 'at step', follower.index, (at / rate).toFixed(2)); }
    for (let k = before; k < follower.index; k++) reached.set(k, 1000 * at / rate);
  }
  let onTime = 0;
  steps.forEach((step, k) => {
    if (!reached.has(k)) return;
    const late = reached.get(k) - 1000 * step.s / speed;
    if (free) return;
    errors.push(late);
    if (Math.abs(late - 120) < 250) onTime++;
  });
  const summary = follower.summary();
  return { steps: steps.length, reached: follower.index, hesitations: summary.hesitations, accuracy: summary.accuracy, onTime: onTime / steps.length, falseWrong: wrongs, bpm: summary.bpm, target: score.bpm * speed, steadiness: summary.steadiness };
}

if (process.argv[1].endsWith('listen.mjs')) {
  const [scorePath, audioPath, ...rest] = process.argv.slice(2);
  const opt = {};
  for (let i = 0; i < rest.length; i++) {
    if (rest[i] === '--verbose') opt.verbose = true;
    else if (rest[i] === '--room') opt.room = true;
    else { opt[rest[i].slice(2)] = isNaN(Number(rest[i + 1])) ? rest[i + 1] : Number(rest[i + 1]); i++; }
  }
  console.log(JSON.stringify(listen(scorePath, audioPath, opt)));
}
