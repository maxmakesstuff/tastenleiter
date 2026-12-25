// Every page of a level is shown: piano part, with words, chord view.
// node tests/browser/pages.mjs [http://localhost:8765] (needs `npm i playwright` and a running app)
import { chromium } from 'playwright';
const base = process.argv[2] || 'http://localhost:8765';
const browser = await chromium.launch();
const { songs } = await (await fetch(`${base}/api/library`)).json();
let wrong = 0, seen = 0;
await Promise.all([0, 1, 2, 3].map(async (lane) => {
  for (const song of songs.filter((s, i) => i % 4 === lane && s.levels.length)) {
    const level = song.levels.includes(4) ? 4 : song.levels[0];
    for (const [name, words, chords] of [['piano', 'off', 'off'], ['words', 'on', 'off'], ['chords', 'on', 'on']]) {
      if (chords === 'on' && !song.chords) continue;
      const score = await (await fetch(`${base}/media/${song.slug}/${level}${chords === 'on' ? '/chords' : ''}/score.json`)).json();
      const page = await (await browser.newContext()).newPage();
      await page.addInitScript(([w, c]) => { localStorage.setItem('words-in-sheet', w); localStorage.setItem('chords', c); }, [words, chords]);
      await page.goto(`${base}/#/song/${song.slug}/${level}`);
      await page.waitForSelector('.page [data-n]');
      const want = name === 'words' && score.sung ? score.sung : score.pages;
      const got = await page.$$eval('.page', (n) => n.length);
      const lost = await page.evaluate((ids) => ids.filter((id) => !document.querySelector(`[data-n^="${id}-"]`)).length, score.events.map((e) => e.id));
      seen += 1;
      if (got !== want || lost) { wrong += 1; console.log(`${song.slug} ${name}: ${got} of ${want} pages, ${lost} notes missing`); }
      await page.context().close();
    }
  }
}));
console.log(`${seen} views, ${wrong} wrong`);
await browser.close();
process.exit(wrong ? 1 : 0);
