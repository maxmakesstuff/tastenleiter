// Every sentence the page can say has its German: the ones in app.js (through t()) and the ones written in index.html.
import { test } from 'node:test';
import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';

globalThis.document = { documentElement: {} };
const { GERMAN, t, setLanguage } = await import('../../src/sheetmaker/app/static/i18n.js');
const folder = new URL('../../src/sheetmaker/app/static/', import.meta.url);
const app = readFileSync(new URL('app.js', folder), 'utf8');
const page = readFileSync(new URL('index.html', folder), 'utf8');

// names and marks that are the same in both languages
const SAME = new Set(['Tastenleiter', 'Tasten', 'leiter', 'iPad', 'PDF', 'DE', 'EN', 'Deutsch', 'English', '1_Sources/ComplexSheetMusic', 'work/recordings', '0:00']);

test('every sentence in app.js has its German', () => {
  const keys = [...app.matchAll(/\bt\('((?:[^'\\]|\\.)*)'/g)].map((m) => m[1]);
  for (const table of app.matchAll(/const (?:HANDS|VERSION_NAMES) = \{([^}]*)\}/g)) keys.push(...[...table[1].matchAll(/'([A-Z][^']*)'/g)].map((m) => m[1]));
  for (const list of app.matchAll(/\[((?:'[^']*',?\s*)+)\]\.map\(\(h\) => el\('th'/g)) keys.push(...[...list[1].matchAll(/'([^']*)'/g)].map((m) => m[1]));
  assert.ok(keys.length > 120, `only ${keys.length} sentences found: the pattern no longer fits app.js`);
  const missing = [...new Set(keys)].filter((key) => !(key in GERMAN));
  assert.deepEqual(missing, []);
});

test('every text written in index.html has its German', () => {
  const body = page.slice(page.indexOf('<body'), page.indexOf('<script'));
  const texts = [...body.replace(/<!--[\s\S]*?-->/g, '').matchAll(/>([^<>]+)</g)].map((m) => m[1].replace(/\s+/g, ' ').trim());
  const labels = [...body.matchAll(/\b(?:aria-label|placeholder|alt|title)="([^"]+)"/g)].map((m) => m[1]);
  const missing = [...new Set([...texts, ...labels])].filter((text) => /[A-Za-z]{2}/.test(text) && !SAME.has(text) && !(text in GERMAN));
  assert.deepEqual(missing, []);
});

test('a German sentence keeps the placeholders of its English one', () => {
  const names = (text) => [...text.matchAll(/\{(\w+)\}/g)].map((m) => m[1]).sort().join();
  for (const [english, german] of Object.entries(GERMAN)) assert.equal(names(german), names(english), english);
});

test('t() fills in values and falls back to English', () => {
  setLanguage('de');
  assert.equal(t('You are on level {level} of {top}', { level: 4, top: 20 }), 'Du bist auf Stufe 4 von 20');
  assert.equal(t('a sentence nobody translated'), 'a sentence nobody translated');
  setLanguage('en');
  assert.equal(t('Level {level}', { level: 7 }), 'Level 7');
});
