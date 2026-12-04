// Real page, real microphone path (getUserMedia -> AudioWorklet -> ears -> follower); the
// "microphone" is a recording that Chromium feeds in instead of the hardware.
import { chromium } from 'playwright';
const [wav, seconds] = [process.argv[2], Number(process.argv[3])];
const browser = await chromium.launch({ args: ['--use-fake-ui-for-media-stream', '--use-fake-device-for-media-stream', `--use-file-for-fake-audio-capture=${wav}%noloop`, '--autoplay-policy=no-user-gesture-required'] });
const context = await browser.newContext({ viewport: { width: 1280, height: 860 } });
await context.grantPermissions(['microphone'], { origin: 'http://localhost:8765' });
const page = await context.newPage();
const errors = [];
page.on('pageerror', (e) => errors.push(e.message));
page.on('console', (m) => { if (m.type() === 'error') errors.push(m.text()); });
await page.goto('http://localhost:8765/#/song/the-entertainer/4');
await page.waitForSelector('.page [data-n]');
await page.click('#mode-start');
await page.click('#source-list .choice:nth-child(2)');
await page.waitForSelector('#mode-row:not([hidden])', { timeout: 8000 });
const ear = await page.textContent('#ear-text');
const start = Date.now();
while (Date.now() - start < seconds * 1000 && !(await page.evaluate(() => document.querySelector('#result-dialog').open))) await page.waitForTimeout(1000);
const state = await page.evaluate(() => ({ dialog: document.querySelector('#result-dialog').open, result: document.querySelector('#result-dialog').innerText.replace(/\n+/g, ' | ').slice(0, 260), ok: document.querySelectorAll('.page .ok').length, wrong: document.querySelectorAll('.page .wrong').length, bpm: document.querySelector('#bpm').textContent, feel: document.querySelector('#feel').textContent, total: new Set([...document.querySelectorAll('.page [data-n]')].map((n) => n.dataset.n)).size }));
if (!state.dialog) await page.screenshot({ path: process.argv[4] || 'mic.png' });
console.log(JSON.stringify({ ear, took: Math.round((Date.now() - start) / 1000), ...state, errors }, null, 1));
await browser.close();
