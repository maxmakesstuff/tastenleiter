import test from 'node:test';
import assert from 'node:assert/strict';
import { MouthSwitch } from '../../src/sheetmaker/app/static/mouth.js';

// [opening, milliseconds] ... at 15 pictures a second
function run(parts, options) {
  const mouth = new MouthSwitch(options);
  let now = 0, turns = 0;
  for (const [open, ms] of parts) for (const end = now + ms; now < end; now += 66) if (mouth.push(open, now)) turns += 1;
  return turns;
}

test('one opening turns one line, however long it lasts', () => {
  assert.equal(run([[0.02, 1000], [0.18, 300], [0.02, 500]]), 1);
  assert.equal(run([[0.02, 1000], [0.18, 4000], [0.02, 500]]), 1);
});
test('open, shut, open turns two lines', () => assert.equal(run([[0.02, 1000], [0.18, 300], [0.02, 400], [0.18, 300]]), 2));
test('a short or small movement turns nothing', () => {
  assert.equal(run([[0.02, 1000], [0.18, 100], [0.02, 500]]), 0);
  assert.equal(run([[0.02, 1000], [0.06, 2000], [0.02, 500]]), 0);
});
test('a face that is lost for a moment does not turn a line by itself', () => assert.equal(run([[0.02, 1000], [-1, 500], [0.02, 500]]), 0));
test('lips that rest slightly apart are taken as shut', () => assert.equal(run([[0.045, 3000], [0.09, 1000], [0.045, 500], [0.16, 300]]), 1));
