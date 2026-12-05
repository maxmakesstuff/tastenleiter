// What does the microphone follower do with sounds that are not the piano? Plays the start of a
// recording, then only noise (speech, rustling, thumps), and counts what the noise moved.
//   node tests/js/noise.mjs [--verbose]
// It needs noise files in work/takes/noise/ (git-ignored). Make them once:
//   say -o work/takes/noise/speech.aiff "Some sentences, spoken the way one talks while practising."
//   ffmpeg -f lavfi -i "anoisesrc=d=20:c=white:a=0.5" -af "volume='if(lt(mod(t,1.3),0.12),1,0)':eval=frame,highpass=f=2000" work/takes/noise/rustle.wav
//   ffmpeg -f lavfi -i "anoisesrc=d=20:c=brown:a=0.9" -af "volume='if(lt(mod(t,0.9),0.04),1,0)':eval=frame,lowpass=f=400" work/takes/noise/thump.wav
//   ffmpeg -f lavfi -i "anoisesrc=d=20:c=pink:a=0.3" -af "volume='0.3+0.7*abs(sin(1.7*t))':eval=frame" work/takes/noise/swell.wav
import { execFileSync } from 'node:child_process';
import { readFileSync, existsSync } from 'node:fs';
import { buildSteps, Follower } from '../../src/sheetmaker/app/static/follower.js';
import { Ears, MicFollower } from '../../src/sheetmaker/app/static/ears.js';

const RATE = 44100;
const load = (path) => {
  const raw = execFileSync('ffmpeg', ['-v', 'error', '-i', path, '-ac', '1', '-ar', String(RATE), '-f', 'f32le', '-'], { maxBuffer: 1 << 30 });
  return new Float32Array(raw.buffer, raw.byteOffset, raw.byteLength / 4);
};
const rms = (a) => Math.sqrt(a.reduce((s, v) => s + v * v, 0) / a.length);

export function afterPiano(scorePath, audioPath, noisePath, { seconds = 12, level = 0.5, hiss = 0.002, mic: micOptions = {} } = {}) {
  const score = JSON.parse(readFileSync(scorePath, 'utf8'));
  const piano = load(audioPath).subarray(0, seconds * RATE), noise = load(noisePath);
  const gain = level * rms(piano) / rms(noise);
  const audio = new Float32Array(piano.length + 2 * RATE + noise.length);
  audio.set(piano);
  for (let i = 0; i < noise.length; i++) audio[piano.length + 2 * RATE + i] = gain * noise[i];
  let seed = 7; for (let i = 0; i < audio.length; i++) { seed = (seed * 1103515245 + 12345) & 0x7fffffff; audio[i] += hiss * (seed / 0x3fffffff - 1); }
  const follower = new Follower(buildSteps(score.events, 'both'), { lenient: true, targetBpm: score.bpm });
  const mic = new MicFollower(follower, new Ears(RATE), micOptions);
  let at0 = null, wrong = 0;
  const moves = [];
  for (let at = 0; at < audio.length; at += 2048) {
    if (at0 === null && at >= piano.length + RATE) at0 = follower.index;
    const before = follower.index;
    for (const r of mic.feed(audio.subarray(at, at + 2048))) if (at0 !== null && r.type === 'wrong') wrong++;
    if (at0 !== null && follower.index !== before) moves.push(((at - piano.length - 2 * RATE) / RATE).toFixed(1));
  }
  return { moved: follower.index - at0, wrong, moves };
}

if (process.argv[1].endsWith('noise.mjs')) {
  const N = 'work/takes/noise/';
  const songs = [['ode 04', 'work/app/ode-to-joy/level-04/score.json', '2_Output/Ode to Joy/Ode to Joy - Level 04.m4a'],
    ['entertainer 04', 'work/app/the-entertainer/level-04/score.json', '2_Output/The Entertainer/The Entertainer - Level 04.m4a'],
    ['entertainer 12', 'work/app/the-entertainer/level-12/score.json', '2_Output/The Entertainer/The Entertainer - Level 12.m4a']];
  let total = 0;
  for (const noise of ['speech.aiff', 'speech-de.aiff', 'rustle.wav', 'thump.wav', 'swell.wav']) {
    if (!existsSync(N + noise)) continue;
    for (const level of [0.15, 0.5, 1]) {
      const cells = songs.map(([name, s, a]) => { const r = afterPiano(s, a, N + noise, { level }); total += r.moved + r.wrong; return `${name}: moved ${r.moved}, wrong ${r.wrong}` + (process.argv.includes('--verbose') ? ` [${r.moves.join(' ')}]` : ''); });
      console.log(noise.padEnd(16), `x${level}`.padEnd(6), cells.join(' | '));
    }
  }
  console.log('total', total);
}
