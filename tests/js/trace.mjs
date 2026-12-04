import { execFileSync } from 'node:child_process';
import { readFileSync } from 'node:fs';
import { buildSteps, Follower } from '../../src/sheetmaker/app/static/follower.js';
import { Ears, MicFollower } from '../../src/sheetmaker/app/static/ears.js';
const [scorePath, audioPath, from = 0, to = 40, noise = 0] = process.argv.slice(2);
const score = JSON.parse(readFileSync(scorePath, 'utf8'));
const raw = execFileSync('ffmpeg', ['-v', 'error', '-i', audioPath, '-ac', '1', '-ar', '44100', '-f', 'f32le', '-'], { maxBuffer: 1 << 30 });
const audio = new Float32Array(raw.buffer, raw.byteOffset, raw.byteLength / 4);
if (Number(noise)) { let seed = 7; for (let i = 0; i < audio.length; i++) { seed = (seed * 1103515245 + 12345) & 0x7fffffff; audio[i] += noise * (seed / 0x3fffffff - 1); } }
const steps = buildSteps(score.events);
const f = new Follower(steps, { lenient: true });
const ears = new Ears(44100);
const mic = new MicFollower(f, ears);
let n = 0;
for (let at = 0; at < audio.length; at += 1024) {
  for (const strike of ears.push(audio.subarray(at, at + 1024))) {
    const i = f.index, st = steps[i];
    const shares = st ? st.notes.map((x) => `${x.midi}:${ears.explains(strike, x.midi).toFixed(2)}`).join(' ') : '';
    const nx = steps[i + 1] ? steps[i + 1].notes.map((x) => `${x.midi}:${ears.explains(strike, x.midi).toFixed(2)}`).join(' ') : '';
    const res = mic.hear(strike);
    if (n >= from && n < to) console.log((strike.time / 1000).toFixed(2), 'str', strike.strength.toFixed(2), 'step', i, 'due', st?.s.toFixed(2), '| now', shares, '| next', nx, '|', res.map((r) => r.type + (r.midi ?? '')).join(',') || 'ignored', JSON.stringify(ears.identify(strike)).slice(0, 40));
    n++;
  }
}
