// The Mac's real microphone in a real browser, in a quiet room: the page must get the device,
// start listening, and room noise alone must not move the place.
import { chromium } from 'playwright';
const browser = await chromium.launch({ args: ['--use-fake-ui-for-media-stream'] });
const context = await browser.newContext();
await context.grantPermissions(['microphone'], { origin: 'http://localhost:8765' });
const page = await context.newPage();
const errors = [];
page.on('pageerror', (e) => errors.push(e.message));
page.on('console', (m) => { if (m.type() === 'error') errors.push(m.text()); });
await page.goto('http://localhost:8765/#/song/the-entertainer/4');
await page.waitForSelector('.page [data-n]');
await page.click('#mode-start');
await page.click('#source-list .choice:nth-child(2)');
await page.waitForSelector('#mode-row:not([hidden])', { timeout: 10000 });
const device = await page.evaluate(async () => {
  const devices = (await navigator.mediaDevices.enumerateDevices()).filter((d) => d.kind === 'audioinput').map((d) => d.label);
  const stream = await navigator.mediaDevices.getUserMedia({ audio: { echoCancellation: false, noiseSuppression: false, autoGainControl: false } });
  const track = stream.getAudioTracks()[0];
  const context = new AudioContext();
  const analyser = context.createAnalyser();
  context.createMediaStreamSource(stream).connect(analyser);
  await new Promise((r) => setTimeout(r, 1500));
  const data = new Float32Array(analyser.fftSize);
  analyser.getFloatTimeDomainData(data);
  const rms = Math.sqrt(data.reduce((a, v) => a + v * v, 0) / data.length);
  return { devices, using: track.label, state: track.readyState, sampleRate: context.sampleRate, roomLevelDb: Math.round(20 * Math.log10(rms + 1e-9)) };
});
await page.waitForTimeout(20000);
const after = await page.evaluate(() => ({ ear: document.querySelector('#ear-text').textContent, right: document.querySelector('#tally-ok').textContent, slips: document.querySelector('#tally-bad').textContent, feel: document.querySelector('#feel').textContent, marked: document.querySelectorAll('.page .ok, .page .wrong').length }));
console.log(JSON.stringify({ device, after, errors }, null, 1));
await browser.close();
