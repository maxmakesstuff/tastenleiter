// The iPad side in Safari's engine (WebKit, iPad viewport and user agent), with a Chromium window
// playing the Mac that listens (demo player).
import { chromium, webkit, devices } from 'playwright';
const LAN = process.argv[2];
const mac = await (await chromium.launch()).newPage();
await mac.goto('http://localhost:8765/?demo#/');
const safari = await webkit.launch();
const context = await safari.newContext({ ...devices['iPad (gen 7)'] });
const ipad = await context.newPage();
const errors = [];
ipad.on('pageerror', (e) => errors.push(e.message));
ipad.on('console', (m) => { if (m.type() === 'error') errors.push(m.text()); });
await ipad.goto(`${LAN}/`);
await ipad.waitForSelector('.song-row');
const home = await ipad.evaluate(() => ({ songs: document.querySelectorAll('.song-row').length, addHidden: document.querySelector('#add-open').hidden, shareHidden: document.querySelector('#share-open').hidden }));
await ipad.screenshot({ path: process.argv[3] + '/webkit-home.png' });
await ipad.click('.song-row >> nth=1');
await ipad.waitForSelector('.page [data-n]');
const song = await ipad.evaluate(async () => {
  const a = new Audio(document.querySelector('#pdf-link').href.replace('sheet.pdf', 'full.m4a'));
  const can = a.canPlayType('audio/mp4');
  const loaded = await new Promise((resolve) => { a.addEventListener('loadedmetadata', () => resolve(Math.round(a.duration))); a.addEventListener('error', () => resolve('error')); a.load(); setTimeout(() => resolve('timeout'), 6000); });
  const t = [...document.querySelectorAll('.page svg text')].find((x) => /fis/.test(x.textContent));
  return { title: document.querySelector('#song-title').textContent, pages: document.querySelectorAll('.page').length, notes: document.querySelectorAll('.page [data-n]').length, canPlay: can, audioSeconds: loaded, font: document.fonts.check('12px Engraver'), keyBox: Boolean(t), lyricsButton: !document.querySelector('#lyrics-toggle').hidden };
});
await ipad.click('#lyrics-toggle');
const lyricsOpen = await ipad.evaluate(() => !document.querySelector('#lyrics').hidden && document.querySelectorAll('#lyrics-text p').length);
await ipad.click('#lyrics-close');
const lyricsClosed = await ipad.evaluate(() => document.querySelector('#lyrics').hidden);
// listen to the recording on the iPad itself
await ipad.click('#play');
await ipad.waitForTimeout(4000);
const playback = await ipad.evaluate(() => ({ playing: document.querySelector('#play').classList.contains('playing'), now: document.querySelectorAll('.page .now').length }));
await ipad.click('#play');
// start play mode from the iPad: the Mac must take over and the iPad must follow
await ipad.click('#mode-start');
await ipad.waitForSelector('#mode-row:not([hidden])', { timeout: 10000 });
await ipad.waitForTimeout(9000);
const during = await ipad.evaluate(() => ({ ear: document.querySelector('#ear-text').textContent, ok: document.querySelector('#tally-ok').textContent, bpm: document.querySelector('#bpm').textContent, marked: document.querySelectorAll('.page .ok').length, cursor: [...document.querySelectorAll('.cursor')].filter((c) => !c.hidden).length }));
await ipad.screenshot({ path: process.argv[3] + '/webkit-play.png' });
const macState = await mac.evaluate(() => ({ hash: location.hash, modeRow: !document.querySelector('#mode-row').hidden }));
await ipad.click('#mode-stop');
await ipad.waitForTimeout(1500);
const after = await ipad.evaluate(() => ({ dialog: document.querySelector('#result-dialog').open, text: document.querySelector('#result-dialog').innerText.replace(/\n+/g, ' | ').slice(0, 120) }));
const blocked = await ipad.evaluate(async () => (await fetch('/api/sources')).status);
console.log(JSON.stringify({ home, song, lyricsOpen, lyricsClosed, playback, during, macState, after, addingBlockedStatus: blocked, errors }, null, 1));
await safari.close(); await mac.context().browser().close();
