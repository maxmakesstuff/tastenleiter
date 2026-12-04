// Runs the microphone follower over recordings under several conditions. node tests/js/suite.mjs
import { listen } from './listen.mjs';
const E = (l) => [`work/app/the-entertainer/level-${l}/score.json`, `2_Output/The Entertainer/The Entertainer - Level ${l}.m4a`];
const cases = [
  ['entertainer 04', ...E('04'), {}], ['entertainer 09', ...E('09'), {}], ['entertainer 15', ...E('15'), {}], ['entertainer 19', ...E('19'), {}],
  ['04 noisy room', ...E('04'), { noise: 0.02 }], ['04 slow, echo, noise', ...E('04'), { speed: 0.6, room: true, noise: 0.01 }],
  ['09 slow, echo', ...E('09'), { speed: 0.7, room: true }], ['15 noisy', ...E('15'), { noise: 0.01 }],
  ...(process.argv[2] ? JSON.parse(process.argv[2]) : []),
];
for (const [name, score, audio, opt] of cases) {
  const r = listen(score, audio, opt);
  console.log(name.padEnd(24), `reached ${r.reached}/${r.steps}`.padEnd(18), `in time ${(100 * r.onTime).toFixed(0)}%`.padEnd(14), `false wrong ${r.falseWrong}`.padEnd(15), `bpm ${r.bpm} (true ${Math.round(r.target)})`, `steady ${r.steadiness.toFixed(2)}`);
}
