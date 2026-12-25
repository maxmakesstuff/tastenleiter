// Tastenleiter: library, sheet viewer, playback, play mode, iPad link.
import { MouthSwitch } from './mouth.js';
import { buildSteps, Follower, readyForNextLevel, troubleBars } from './follower.js';
import { Ears, MicFollower } from './ears.js';
import { t, setLanguage, language, translatePage } from './i18n.js';

const $ = (selector, root = document) => root.querySelector(selector);
const $$ = (selector, root = document) => [...root.querySelectorAll(selector)];
const el = (tag, props = {}, ...children) => {
  const node = Object.assign(document.createElement(tag), props);
  node.append(...children.filter((c) => c !== null && c !== undefined));
  return node;
};
const me = Math.random().toString(36).slice(2, 10);
const demo = new URLSearchParams(location.search).has('demo');
const SPEEDS = [50, 60, 70, 80, 90, 100];
const HANDS = { both: 'Both hands', l: 'Left hand only', r: 'Right hand only' };  // said through t()
const RING_OUT = 3500;  // ms between the last note and the result

async function get(url) {
  const response = await fetch(url);
  const data = await response.json();
  if (!response.ok) throw new Error(data.error || t('That did not work.'));
  return data;
}
async function post(url, body) {
  const response = await fetch(url, { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(body) });
  const data = await response.json();
  if (!response.ok) throw new Error(data.error || t('That did not work.'));
  return data;
}

const S = {
  status: { this_mac: false, sharing: false, urls: [], claude: false, max_level: 19 },
  library: { songs: [], ladder: [] },
  song: null, level: null, score: null,
  steps: [], notes: new Map(), stepOfNote: new Map(), pages: [],
  chords: localStorage.getItem('chords') === 'on',   // the chord view, where a song has one
  hands: ['l', 'r'].includes(localStorage.getItem('hands')) ? localStorage.getItem('hands') : 'both', speed: 1, loop: null,
  mode: 'idle',            // idle | play (play mode on this screen) | mirror (following the Mac)
  follower: null, source: null, runs: {},
  current: -1,
};
const audio = new Audio();
audio.preload = 'auto';

// Sight reading: in play mode a cover takes the notes away at a steady tempo, like a teacher's sheet of paper.
// pace is in percent of the written tempo; lead is how many beats before a note is due it disappears.
const sight = { on: false, pace: 80, lead: 0, from: 0, q0: 0, t0: null, next: 0, frame: 0, pieces: null };
try {
  const kept = JSON.parse(localStorage.getItem('sight') || '{}');
  sight.on = kept.on === true;
  if (kept.pace >= 40 && kept.pace <= 130) sight.pace = kept.pace;
  if (kept.lead >= -1 && kept.lead <= 4) sight.lead = kept.lead;
} catch { /* nothing kept */ }

if (/AppleWebKit/.test(navigator.userAgent) && !/Chrome|Chromium|Edg/.test(navigator.userAgent)) document.documentElement.classList.add('webkit');

const capital = (text) => text.charAt(0).toUpperCase() + text.slice(1);
// 1.5 is written 1,5 in German
const number = (n) => n.toLocaleString(language());

// The page was engraved in one language. Its words (the line under the title, the footer) are known in both,
// so they are shown in the language of the app; each line stays centred where it was.
function printedWords() {
  const words = S.score?.print;
  if (!words || !words[language()]) return;
  const mine = words[language()];
  for (const page of S.pages) for (const span of $$('svg text tspan', page)) {
    const now = span.textContent.trim();
    if (!now) continue;
    for (const list of Object.values(words)) {
      const i = list.indexOf(now);
      if (i < 0 || mine[i] === undefined || mine[i] === now) continue;
      const group = span.closest('g');
      const before = group.getBBox();
      span.textContent = mine[i];
      const after = group.getBBox();
      const move = /translate\(([-\d.]+),\s*([-\d.]+)\)/.exec(group.getAttribute('transform') || '');
      if (move) group.setAttribute('transform', `translate(${Number(move[1]) + (before.width - after.width) / 2}, ${move[2]})`);
      break;
    }
  }
}

let toastTimer;
function toast(message, ms = 3800) {
  const box = $('#toast');
  box.textContent = message; box.hidden = false;
  clearTimeout(toastTimer);
  toastTimer = setTimeout(() => { box.hidden = true; }, ms);
}

// ------------------------------------------------------------------ views

let opening = 0;   // counts requests to open a song or level; a load that was overtaken gives up

function show(view) {
  for (const section of $$('.view')) section.hidden = section.id !== view;
  if (view !== 'song') { opening++; stopMode(false); audio.pause(); }
}

function route() {
  const [, view, slug, level] = location.hash.split('/');
  if (view === 'song' && slug) openSong(slug, Number(level) || null);
  else if (view === 'add' && S.status.this_mac) openAdd();
  else { show('home'); renderHome(); }
}
const go = (hash) => { if (location.hash === hash) route(); else location.hash = hash; };

// ------------------------------------------------------------------ library

async function refreshLibrary() {
  S.library = await get('/api/library');
  if (!$('#home').hidden) renderHome();
}

// Simple (accompaniment built from the chords) or arranged (thinned out from the original): the choice
// is kept per song on the Mac, so every screen shows the same one.
const VERSION_NAMES = { simple: 'Simple', arranged: 'Arranged from the original' };
async function setVersion(slug, version) {
  try { await post('/api/version', { song: slug, version }); } catch (error) { toast(error.message); }
}
function versionSwitch(song, className) {
  const group = el('div', { className, role: 'group', ariaLabel: t('Version of {title}', { title: song.title }) });
  for (const version of song.versions) {
    const button = el('button', { textContent: t(VERSION_NAMES[version]) });
    button.setAttribute('aria-pressed', String(version === song.version));
    button.addEventListener('click', (event) => { event.stopPropagation(); if (version !== song.version) setVersion(song.slug, version); });
    group.append(button);
  }
  return group;
}

// Folders are the player's own shelves (Christmas, film music ...): a name kept per song on the Mac. Which
// ones stand open is remembered per screen.
const folderNames = () => [...new Set(S.library.songs.map((song) => song.folder).filter(Boolean))].sort((a, b) => a.localeCompare(b));
function openFolders() {
  try { return new Set(JSON.parse(localStorage.getItem('folders-open') || '[]')); } catch { return new Set(); }
}
function keepFolder(name, open) {
  const all = openFolders();
  if (open) all.add(name); else all.delete(name);
  try { localStorage.setItem('folders-open', JSON.stringify([...all])); } catch { /* private mode: it just is not remembered */ }
}
function chooseFolder(song) {
  $('#folder-title').textContent = t('Folder for {title}', { title: song.title });
  const move = async (folder) => {
    $('#folder-dialog').close();
    if (folder) keepFolder(folder, true);
    try { await post('/api/folder', { song: song.slug, folder }); } catch (error) { toast(error.message); }
  };
  const list = $('#folder-list');
  list.replaceChildren();
  for (const name of folderNames()) {
    const button = el('button', { type: 'button', className: 'choice', textContent: name });
    button.setAttribute('aria-pressed', String(name === song.folder));
    button.addEventListener('click', () => move(name));
    list.append(button);
  }
  if (song.folder) {
    const none = el('button', { type: 'button', className: 'choice', textContent: t('No folder') });
    none.addEventListener('click', () => move(''));
    list.append(none);
  }
  const form = $('#folder-new');
  form.reset();
  form.onsubmit = (event) => { event.preventDefault(); const name = new FormData(form).get('name').trim(); if (name) move(name); };
  $('#folder-dialog').showModal();
}

function renderHome() {
  const list = $('#songs');
  list.replaceChildren();
  $('#empty').hidden = S.library.songs.length > 0;
  $('#add-open').hidden = !S.status.this_mac;
  $('#share-open').hidden = !S.status.this_mac;
  $('#folders').replaceChildren(...folderNames().map((name) => el('option', { value: name })));
  const names = folderNames(), open = openFolders(), shelves = new Map();
  for (const name of names.length ? [...names, ''] : []) {
    const songs = S.library.songs.filter((song) => (song.folder || '') === name);
    if (!songs.length) continue;
    const id = `folder-${shelves.size}`;
    const inside = el('ul', { className: 'songs-inside', id, hidden: !open.has(name) });
    const head = el('button', { className: 'folder-row' },
      el('span', { className: 'folder-name', textContent: name || t('Without a folder') }),
      el('span', { className: 'folder-count', textContent: songs.length === 1 ? t('1 song') : t('{n} songs', { n: songs.length }) }));
    head.setAttribute('aria-expanded', String(open.has(name)));
    head.setAttribute('aria-controls', id);
    head.addEventListener('click', () => {
      inside.hidden = !inside.hidden;
      head.setAttribute('aria-expanded', String(!inside.hidden));
      keepFolder(name, !inside.hidden);
    });
    list.append(el('li', { className: 'folder' }, head, inside));
    shelves.set(name, inside);
  }
  for (const song of S.library.songs) {
    const mini = el('div', { className: 'mini' });
    const top = song.top || S.status.max_level;
    for (let level = 1; level <= top; level++) {
      const bar = el('i');
      bar.style.height = `${22 + 78 * level / top}%`;
      if (song.levels.includes(level)) bar.className = 'built';
      if (level === song.level) bar.className = 'here';
      if (level > S.status.max_level) bar.classList.add('original');
      mini.append(bar);
    }
    const built = song.levels.length;
    const where = song.level > S.status.max_level ? t('You are on the original') : t('You are on level {level} of {top}', { level: song.level, top });
    const kinds = [song.versions?.length === 1 && song.versions[0] === 'arranged' ? t('arranged from the original') : '',
      song.original ? t('with the original') : ''].filter(Boolean).join(', ');
    const row = el('button', { className: 'song-row' },
      el('div', {},
        el('div', { className: 'song-name' }, song.title, song.checked === false ? el('span', { className: 'badge', textContent: t('not checked yet') }) : null),
        el('div', { className: 'song-meta', textContent: [song.composer, song.broken ? t('The song file has an error') : t('{n} bars', { n: song.bars }), kinds].filter(Boolean).join(', ') })),
      el('div', {}, mini, el('div', { className: 'mini-says', textContent: built ? where : t('No levels built yet') })));
    row.addEventListener('click', () => go(`#/song/${song.slug}`));
    const item = el('li', {}, row);
    const tools = el('div', { className: 'song-tools-row' });
    if ((song.versions || []).length > 1) tools.append(versionSwitch(song, 'versions small'));
    const folder = el('button', { className: 'folder-move', textContent: song.folder ? t('Move') : t('Into a folder') });
    folder.setAttribute('aria-label', t('Folder for {title}', { title: song.title }));
    folder.addEventListener('click', () => chooseFolder(song));
    tools.append(folder);
    item.append(tools);
    (shelves.get(song.folder || '') || list).append(item);
  }
}

// ------------------------------------------------------------------ jobs (adding songs, checks)

function jobView(job, lines = 12) {
  const share = job.total ? Math.round(100 * job.done / job.total) : (job.status === 'running' ? 8 : 100);
  const state = job.status === 'running' ? (job.total ? t('{done} of {total}', { done: job.done, total: job.total }) : t('working')) : job.status === 'done' ? t('finished') : t('stopped');
  const bar = el('span'); bar.style.width = `${share}%`;
  const log = el('div', { className: 'job-log', textContent: job.log.slice(-lines).join('\n') });
  queueMicrotask(() => { log.scrollTop = log.scrollHeight; });
  return el('div', { className: 'job' }, el('div', { className: 'job-title' }, el('span', { textContent: job.title }), el('span', { textContent: state })),
    el('div', { className: 'meter' }, bar), log);
}

function watchJob(job, into, done) {
  const tick = async () => {
    let now;
    try { now = await get(`/api/jobs/${job.id}`); } catch { return; }
    into.replaceChildren(jobView(now));
    if (now.status === 'running') setTimeout(tick, 1200);
    else { await refreshLibrary(); done?.(now); }
  };
  tick();
}

// ------------------------------------------------------------------ add a song

const pick = { pdf: null, first: null, last: null };

async function openAdd() {
  show('add');
  let sources;
  try { sources = await get('/api/sources'); } catch (error) { toast(error.message); return go('#/'); }
  const tabs = $('#pdfs');
  tabs.replaceChildren();
  if (!sources.length) {
    $('#pages-hint').textContent = t('There are no scans yet. Put a PDF into the folder 1_Sources/ComplexSheetMusic and open this page again.');
    $('#thumbs').replaceChildren();
    return;
  }
  for (const source of sources) {
    const tab = el('button', { type: 'button', textContent: t('{name} ({n} pages)', { name: source.name.replace(/\.pdf$/i, ''), n: source.pages }), role: 'tab' });
    tab.addEventListener('click', () => choosePdf(source, tab));
    tabs.append(tab);
  }
  choosePdf(sources[0], tabs.firstChild);
}

function choosePdf(source, tab) {
  for (const other of $$('#pdfs button')) other.setAttribute('aria-selected', other === tab);
  Object.assign(pick, { pdf: source.name, first: null, last: null });
  const grid = $('#thumbs');
  grid.replaceChildren();
  for (let page = 1; page <= source.pages; page++) {
    const url = `/api/sources/page?pdf=${encodeURIComponent(source.name)}&page=${page}`;
    const zoom = el('button', { type: 'button', className: 'zoom', textContent: '⤢', title: t('Look closer'), ariaLabel: t('Look closer at page {page}', { page }) });
    zoom.addEventListener('click', (event) => { event.stopPropagation(); $('#page-large').src = `${url}&large=1`; $('#page-dialog').showModal(); });
    const thumb = el('div', { className: 'thumb', tabIndex: 0, role: 'button', ariaLabel: t('Page {page}', { page }) },
      el('img', { loading: 'lazy', src: url, alt: '' }), el('span', { className: 'num', textContent: String(page) }), zoom);
    thumb.dataset.page = page;
    const choose = () => choosePage(page);
    thumb.addEventListener('click', choose);
    thumb.addEventListener('keydown', (event) => { if (event.key === 'Enter' || event.key === ' ') { event.preventDefault(); choose(); } });
    grid.append(thumb);
  }
  paintPick();
}

function choosePage(page) {
  if (pick.first === null || pick.last !== null) { pick.first = page; pick.last = null; }
  else if (page < pick.first) { pick.last = pick.first; pick.first = page; }
  else pick.last = page;
  paintPick();
}

function paintPick() {
  const last = pick.last ?? pick.first;
  for (const thumb of $$('#thumbs .thumb')) {
    const page = Number(thumb.dataset.page);
    thumb.classList.toggle('chosen', pick.first !== null && page >= pick.first && page <= last);
  }
  $('#selection').textContent = pick.first === null ? t('No pages chosen yet.')
    : pick.last === null ? t('Page {page}. Click the last page of the song, or go on if it is a single page.', { page: pick.first })
      : pick.first === pick.last ? t('Page {page}', { page: pick.first }) : t('Pages {first} to {last}', { first: pick.first, last: pick.last });
  $('#add-go').disabled = pick.first === null;
}

$('#add-form').addEventListener('submit', async (event) => {
  event.preventDefault();
  const form = new FormData(event.target);
  const button = $('#add-go');
  button.disabled = true;
  try {
    const job = await post('/api/ingest', { pdf: pick.pdf, first: pick.first, last: pick.last ?? pick.first,
      title: form.get('title'), composer: form.get('composer'), tempo: form.get('tempo'), versions: form.get('versions') || 'simple',
      folder: form.get('folder') || '' });
    watchJob(job, $('#add-job'), (finished) => {
      button.disabled = false;
      if (finished.status === 'done' && finished.result.slug) {
        const open = el('button', { type: 'button', className: 'solid', textContent: t('Open the song') });
        open.addEventListener('click', () => go(`#/song/${finished.result.slug}`));
        $('#add-job').append(open);
      }
    });
  } catch (error) { toast(error.message, 6000); button.disabled = false; }
});

// ------------------------------------------------------------------ one song

async function openSong(slug, level) {
  show('song');
  const ticket = ++opening;
  if (!S.song || S.song.slug !== slug) {
    stopMode(false);
    // clear the song shown before, so a slow load never looks like the wrong song
    S.song = null; S.level = null;
    $('#song-title').textContent = S.library.songs.find((s) => s.slug === slug)?.title || '';
    $('#song-sub').textContent = t('Loading');
    $('#sheet').replaceChildren(); $('#ladder').replaceChildren(); $('#ladder-says').replaceChildren();
    $('#lyrics-toggle').hidden = true; $('#sung-toggle').hidden = true; $('#chords-toggle').hidden = true; $('#lyrics').hidden = true; $('#unchecked').hidden = true;
    let song, runs;
    try { song = await get(`/api/song/${slug}`); } catch (error) { if (ticket === opening) { toast(error.message); go('#/'); } return; }
    try { runs = await get(`/api/progress?song=${slug}`); } catch { runs = {}; }
    if (ticket !== opening) return;
    S.song = song; S.runs = runs;
    $('#song-title').textContent = S.song.title;
    $('#lyrics-toggle').hidden = !S.song.lyrics;
    $('#lyrics').hidden = true;
    $('#lyrics-toggle').setAttribute('aria-pressed', 'false');
    $('#lyrics-toggle').textContent = t('Show the whole text');
    const paragraphs = (S.song.lyrics_text || '').split(/\n\s*\n/).filter((p) => p.trim());
    $('#lyrics-text').replaceChildren(...paragraphs.map((text) => (text.trim().startsWith('#')
      ? el('p', { className: 'hint', textContent: text.trim().replace(/^#\s*/, '') }) : el('p', { textContent: text.trim() }))));
    renderNotice();
    S.level = null;
  }
  const built = S.song.levels;
  if (!built.length) {
    renderLadder();
    const empty = el('div', { className: 'sheet-empty' });
    if (!S.status.this_mac) empty.append(el('p', { textContent: t('This song has no levels yet. They are built on the computer that runs Tastenleiter.') }));
    else {
      const slot = el('div', {});
      const button = el('button', { className: 'solid', textContent: t('Create all levels') });
      button.addEventListener('click', async () => {
        button.disabled = true;
        try {
          const job = await post('/api/build', { song: slug });
          watchJob(job, slot, () => { if (S.song?.slug === slug && !$('#song').hidden) { S.song = null; openSong(slug, null); } });
        } catch (error) { toast(error.message); button.disabled = false; }
      });
      empty.append(el('p', { textContent: t('This song has no levels yet. Creating them all takes a minute or two.') }), button, slot);
    }
    $('#sheet').replaceChildren(empty);
    return;
  }
  const wanted = level || S.level || S.song.level;
  const best = built.includes(wanted) ? wanted : built.reduce((a, b) => (Math.abs(b - wanted) < Math.abs(a - wanted) ? b : a));
  if (best !== S.level) await loadLevel(best);
}

const lastCheck = new Map();  // song -> the finished Claude Code job, so its report stays readable

function renderNotice() {
  const box = $('#unchecked');
  const report = lastCheck.get(S.song.slug);
  box.hidden = S.song.checked !== false && !report;
  if (box.hidden) return;
  if (S.song.checked !== false) {
    const close = el('button', { className: 'quiet small', textContent: t('Hide') });
    close.addEventListener('click', () => { lastCheck.delete(S.song.slug); renderNotice(); });
    box.replaceChildren(el('div', { className: 'notice-line' }, el('span', { textContent: t('Claude Code has checked this song against the scan. Its report:') }), close), jobView(report, 40));
    return;
  }
  const flagged = S.song.to_check?.length ? t(' The reader was unsure about {n} bars.', { n: S.song.to_check.length }) : '';
  const line = el('div', { className: 'notice-line' }, el('span', { textContent: t('This song was read from the scan by machine and has not been checked.{flagged} Expect wrong notes and filler from the accompaniment.', { flagged }) }));
  box.replaceChildren(line);
  if (!S.status.this_mac) return;
  const notes = el('textarea', { placeholder: t('Anything you noticed? For example: “bar 12 sounds wrong”, “the intro is missing”. Optional.') });
  const slot = el('div');
  const button = el('button', { className: 'solid', textContent: t('Check with Claude Code') });
  button.addEventListener('click', async () => {
    button.disabled = true;
    try {
      const job = await post('/api/check', { song: S.song.slug, notes: notes.value });
      const slug = S.song.slug;
      watchJob(job, slot, async (finished) => {
        lastCheck.set(slug, finished);
        if (S.song?.slug === slug) { const level = S.level; S.song = null; await openSong(slug, level); }
      });
    } catch (error) { slot.replaceChildren(el('p', { textContent: error.message })); button.disabled = false; }
  });
  if (!S.status.claude) {
    line.append(el('span', { textContent: t('To have it checked on this computer, install Claude Code first (claude.com/claude-code).') }));
    return;
  }
  line.append(button);
  box.append(notes, slot);
  if (report) slot.replaceChildren(el('p', { textContent: t('The last check ended without marking the song as checked. Its report:') }), jobView(report, 40));
}

const levelName = (level) => (level > S.status.max_level ? t('The original') : t('Level {level}', { level }));
// the same inside a sentence: German keeps its capital letters
const levelInText = (level) => (level > S.status.max_level ? t('the original') : t('level {level}', { level }));

function renderLadder(hover = null) {
  const rail = $('#ladder');
  const top = S.song.top || S.status.max_level;
  const switcher = $('#versions');
  switcher.hidden = (S.song.versions || []).length < 2;
  for (const button of switcher.children) button.setAttribute('aria-pressed', String(button.dataset.version === S.song.version));
  if (rail.children.length !== top) {
    rail.replaceChildren();
    for (let level = 1; level <= top; level++) {
      const original = level > S.status.max_level;
      const rung = el('button', { className: original ? 'rung original' : 'rung', textContent: original ? t('Original') : String(level) });
      rung.dataset.level = level;
      rung.addEventListener('click', () => go(`#/song/${S.song.slug}/${level}`));
      // the preview is for a mouse or the keyboard only: when a tap changes the page, iPad Safari
      // takes the tap for "hovering" and never sends the click
      rung.addEventListener('pointerenter', (event) => { if (event.pointerType === 'mouse') renderLadder(level); });
      rung.addEventListener('pointerleave', (event) => { if (event.pointerType === 'mouse') renderLadder(); });
      rung.addEventListener('focus', () => { if (rung.matches(':focus-visible')) renderLadder(level); });
      rail.append(rung);
    }
  }
  for (const rung of rail.children) {
    const level = Number(rung.dataset.level);
    rung.disabled = !S.song.levels.includes(level);
    rung.setAttribute('aria-current', level === S.level);
    rung.classList.toggle('mine', level === S.song.level);
    rung.classList.toggle('same', (S.song.same_as_before || []).includes(level));
    rung.setAttribute('aria-label', `${levelName(level)}${level === S.song.level ? t(', your level') : ''}`);
  }
  const says = $('#ladder-says');
  const level = hover || S.level;
  const step = (S.library.ladders?.[S.song.version] || S.library.ladder)[level - 1];
  if (!step) return says.replaceChildren();
  const same = (S.song.same_as_before || []).includes(level);
  const text = level > S.status.max_level ? t('Level {level} is {what}', { level, what: step.adds }) : level === 1 ? t('Level 1: {what}', { what: step.adds })
    : t('Level {level} adds: {what}', { level, what: step.adds }) + (same ? t(' (changes nothing in this song)') : '');
  says.replaceChildren(el('span', { textContent: text }));
  if (!hover && S.level && S.level !== S.song.level) {
    const mine = el('button', { textContent: capital(t('Make {level} my level', { level: levelInText(S.level) })) });
    mine.addEventListener('click', () => setMyLevel(S.level, 'chosen in the app'));
    says.append(el('span', { textContent: t('Your level is {level}.', { level: S.song.level > S.status.max_level ? t('the original') : S.song.level }) }), mine);
  } else if (!hover && S.level === S.song.level) says.append(el('span', { textContent: t('This is your level.') }));
}

async function setMyLevel(level, note) {
  try {
    await post('/api/level', { song: S.song.slug, level, note });
    S.song.level = level;
    renderLadder();
    refreshLibrary();
    toast(t('{level} is now your level for this song.', { level: levelName(level) }));
  } catch (error) { toast(error.message); }
}

// The chord view: the tune with its words, and below it the names of the chords to play.
const inChords = () => Boolean(S.chords && S.song?.chords);
const mediaBase = (level) => `/media/${S.song.slug}/${level}${inChords() ? '/chords' : ''}`;

function paintChords() {
  const button = $('#chords-toggle');
  button.hidden = !S.song?.chords;
  button.setAttribute('aria-pressed', String(inChords()));
}
$('#chords-toggle').addEventListener('click', () => {
  S.chords = !S.chords;
  try { localStorage.setItem('chords', S.chords ? 'on' : 'off'); } catch { /* private browsing: not remembered */ }
  if (S.level) loadLevel(S.level);
});

// Every chord of the song once, as keys to press on a small keyboard.
function chordLegend(chords) {
  const box = el('div', { className: 'chord-legend', role: 'list', ariaLabel: t('The chords of this song') });
  for (const { name, keys } of chords) {
    const top = Math.max(...keys) > 11 ? 24 : 12, white = [0, 2, 4, 5, 7, 9, 11];
    let i = -1, whites = '', blacks = '';
    for (let key = 0; key < top; key++) {
      const down = keys.includes(key) ? ' class="down"' : '';
      if (white.includes(key % 12)) { i += 1; whites += `<rect x="${i * 10}" y="0" width="10" height="34"${down}/>`; }
      else blacks += `<rect x="${i * 10 + 7}" y="0" width="6" height="21"${down || ' class="black"'}/>`;
    }
    const card = el('div', { className: 'chord-card', role: 'listitem' }, el('strong', { textContent: name[language()] }));
    card.insertAdjacentHTML('beforeend', `<svg viewBox="-0.5 -0.5 ${(i + 1) * 10 + 1} 35" style="width:${(i + 1) * 0.62}rem" aria-hidden="true">${whites}${blacks}</svg>`);
    box.append(card);
  }
  return box;
}

async function loadLevel(level) {
  const keepBar = S.steps[S.current]?.bar ?? null;
  const wasMode = S.mode;
  stopMode(false);
  audio.pause();
  const ticket = ++opening;
  const chords = inChords();   // tune, words and chord names instead of the piano part
  const base = mediaBase(level);
  let score, pages;
  try {
    score = await get(`${base}/score.json`);
    const sung = score.sung && wordsInSheet();   // the same level engraved with the words under the notes
    const name = chords ? `page-${language()}` : sung ? 'sung' : 'page';
    pages = await Promise.all(Array.from({ length: sung ? score.sung : score.pages }, (_, i) => fetch(`${base}/${name}-${i + 1}.svg`).then((r) => r.text())));
  } catch (error) { if (ticket === opening) toast(t('This level could not be loaded. Build it again on the Mac.')); return; }
  if (ticket !== opening) return;
  S.level = level;
  S.score = score;
  const sheet = $('#sheet');
  sheet.replaceChildren();
  S.pages = pages.map((svg) => {
    const page = el('div', { className: 'page' });
    page.innerHTML = svg.slice(svg.indexOf('<svg'));
    const root = $('svg', page);
    root.removeAttribute('width'); root.removeAttribute('height');
    // LilyPond writes text sizes about a fifth too large for its own layout; without this, words run into each other
    for (const text of $$('text', root)) text.setAttribute('font-size', String(0.836 * Number(text.getAttribute('font-size'))));
    // Safari does not blur single parts of a drawing with CSS alone; it needs filters inside the drawing (sight reading)
    root.insertAdjacentHTML('afterbegin', '<defs>' + [0.12, 0.3, 0.55].map((soft, i) =>
      `<filter id="soft${i + 1}" filterUnits="userSpaceOnUse" x="-110" y="-150" width="320" height="450"><feGaussianBlur stdDeviation="${soft}"/></filter>`).join('') + '</defs>');
    page.append(el('div', { className: 'cursor', hidden: true }));
    sheet.append(page);
    return page;
  });
  S.notes = new Map();
  for (const page of S.pages) for (const node of $$('[data-n]', page)) {
    const id = node.dataset.n;
    if (!S.notes.has(id)) S.notes.set(id, []);
    S.notes.get(id).push(node);
  }
  const kind = level > S.status.max_level ? t('The original') : S.song.version === 'arranged' ? t('Level {level}, arranged from the original', { level }) : t('Level {level}', { level });
  if (chords) sheet.prepend(chordLegend(score.chords));
  $('#song-sub').textContent = `${chords ? t('Words and chords') : kind}, ${t('{n} bars', { n: score.bars.filter((b) => b.number > 0).length })}, ${t('quarter note = {bpm}', { bpm: Math.round(score.bpm) })}`;
  printedWords();
  paintAbout();
  $('#pdf-link').href = chords ? `${base}/sheet-${language()}.pdf` : `${base}/${score.sung && wordsInSheet() ? 'sung' : 'sheet'}.pdf`;
  paintSung();
  paintChords();
  setHands(S.hands, true);
  paintSight();
  renderLadder();
  history.replaceState(null, '', `#/song/${S.song.slug}/${level}`);
  sheet.scrollTop = 0;
  S.current = -1;
  paintTrouble();
  paintLoop();
  paintScrub(0);
  if (keepBar !== null) {
    const at = S.steps.findIndex((step) => step.bar >= keepBar);
    if (at > 0) { audio.currentTime = S.steps[at].s; highlight(at, true); }
  }
  if (wasMode === 'play') publish();
}

function setHands(hands, fresh = false) {
  S.hands = hands;
  try { localStorage.setItem('hands', hands); } catch { /* private browsing: not remembered */ }
  for (const button of $$('#hands button')) button.setAttribute('aria-pressed', button.dataset.hands === hands);
  // the hand that rests is printed pale
  $('#sheet').dataset.hands = hands;
  $('#mode-hands').textContent = t(HANDS[hands]);
  $('#mode-hands').hidden = hands === 'both';
  if (!S.score) return;
  S.steps = buildSteps(S.score.events, hands);
  S.stepOfNote = new Map();
  S.steps.forEach((step, i) => step.notes.forEach((n) => S.stepOfNote.set(n.id, i)));
  const base = mediaBase(S.level);
  const at = fresh ? 0 : audio.currentTime;
  const playing = !audio.paused;
  audio.src = `${base}/${hands === 'both' ? 'full' : hands + 'h'}.m4a`;
  audio.playbackRate = S.speed;
  audio.currentTime = at;
  if (playing) audio.play();
}

// ------------------------------------------------------------------ drawing on the sheet

function noteNodes(step) { return step ? step.notes.flatMap((n) => S.notes.get(n.id)?.slice(0, 1) ?? []) : []; }

// "Mouth only": nobody listens, the line being played is marked instead of the note.
const byLine = () => S.source === 'mouth' && (S.mode === 'play' || S.mode === 'mirror');

function highlightLine(index, scroll) {
  for (const node of $$('.page [data-n].now')) node.classList.remove('now');
  S.current = index;
  for (const page of S.pages) $('.cursor', page).hidden = true;
  const { of, rows } = rowsOfSteps(), row = rows[of[index]];
  if (!row) return;
  const box = rowBox(row), frame = row.page.getBoundingClientRect(), pad = frame.width * 0.035;
  const cursor = $('.cursor', row.page);
  Object.assign(cursor.style, { left: '1.5%', width: '97%', top: `${box.top - frame.top - pad}px`, height: `${box.bottom - box.top + (inChords() ? 1.3 : 2) * pad}px` });   // nothing is printed below the chord names
  cursor.classList.remove('waiting');
  cursor.hidden = false;
  $('#mode-line').textContent = t('Line {n} of {all}', { n: of[index] + 1, all: rows.length });
  if (!scroll) return;
  const sheet = $('#sheet'), view = sheet.getBoundingClientRect();
  const place = sheet.scrollTop + box.top - view.top - view.height * 0.1;
  // the top of the page stays in view as long as the first line fits below it
  sheet.scrollTo({ top: of[index] === 0 && sheet.scrollTop + box.bottom - view.top + 2 * pad < view.height ? 0 : place });
}

// The next line (or the one before). After the last line, or the last of the repeated bars, it starts over.
function stepLine(by) {
  const { of, rows } = rowsOfSteps();
  let first = 0, last = rows.length - 1;
  if (S.loop) {
    const inside = S.steps.flatMap((step, i) => (step.bar >= S.loop.from && step.bar <= S.loop.to ? [of[i]] : []));
    if (inside.length) { first = inside[0]; last = inside.at(-1); }
  }
  let row = of[S.follower.index] + by;
  if (row > last) row = first;
  row = Math.max(first, row);
  const ear = $('#ear');
  ear.classList.remove('heard'); void ear.offsetWidth; ear.classList.add('heard');
  jumpTo(rows[row].first);
}

function highlight(index, scroll = true) {
  if (byLine()) { highlightLine(index, scroll); return; }
  for (const node of $$('.page [data-n].now')) node.classList.remove('now');
  S.current = index;
  const step = S.steps[index];
  const nodes = noteNodes(step);
  for (const page of S.pages) $('.cursor', page).hidden = true;
  if (!nodes.length) return;
  for (const n of step.notes) for (const node of S.notes.get(n.id) ?? []) node.classList.add('now');
  const page = nodes[0].closest('.page');
  const frame = page.getBoundingClientRect();
  let left = Infinity, top = Infinity, right = -Infinity, bottom = -Infinity;
  for (const node of nodes) {
    if (node.closest('.page') !== page) continue;
    const box = node.getBoundingClientRect();
    left = Math.min(left, box.left); top = Math.min(top, box.top); right = Math.max(right, box.right); bottom = Math.max(bottom, box.bottom);
  }
  const pad = Math.max(6, frame.width * 0.008);
  const cursor = $('.cursor', page);
  Object.assign(cursor.style, { left: `${left - frame.left - pad}px`, top: `${top - frame.top - 2.5 * pad}px`,
    width: `${right - left + 2 * pad}px`, height: `${bottom - top + 5 * pad}px` });
  cursor.hidden = false;
  cursor.classList.toggle('waiting', Boolean(S.follower?.wait && S.waiting));
  if (scroll && !(mouth.on && S.mode === 'play')) keepInView(top, bottom);   // the mouth turns the lines then
}

// Everything printed on the sheet that belongs to a moment of the music: note heads, stems, beams, bar lines,
// fingerings. Each piece gets the time (in quarter notes) of the notes it stands with; staff lines and clefs stay.
function coverPieces() {
  if (sight.pieces?.score === S.score) return sight.pieces.list;
  const rows = [];
  let lastLeft = Infinity, lastPage = null;
  for (const step of buildSteps(S.score.events, 'both')) {
    const heads = step.notes.map((n) => S.notes.get(n.id)?.[0]).filter(Boolean);
    if (!heads.length) continue;
    const page = heads[0].closest('.page');
    const boxes = heads.filter((node) => node.closest('.page') === page).map((node) => node.getBoundingClientRect());
    const left = Math.min(...boxes.map((b) => b.left));
    if (page !== lastPage || left < lastLeft - page.getBoundingClientRect().width * 0.25) rows.push({ page, top: Infinity, bottom: -Infinity, head: boxes[0].width, marks: [] });
    const row = rows.at(-1);
    row.top = Math.min(row.top, ...boxes.map((b) => b.top));
    row.bottom = Math.max(row.bottom, ...boxes.map((b) => b.bottom));
    row.marks.push({ x: left, t: step.t });
    lastLeft = left; lastPage = page;
  }
  rows.forEach((row, i) => {
    const before = rows[i - 1]?.page === row.page ? rows[i - 1] : null, after = rows[i + 1]?.page === row.page ? rows[i + 1] : null;
    const room = 0.5 * Math.max(row.bottom - row.top, 6 * row.head);
    row.from = before ? (before.bottom + row.top) / 2 : row.top - room;
    row.to = after ? (row.bottom + after.top) / 2 : row.bottom + room;
  });
  const list = [];
  for (const page of S.pages) {
    const wide = page.getBoundingClientRect().width * 0.3;
    for (const node of $('svg', page).children) {
      if (node.tagName === 'style' || node.tagName === 'defs') continue;
      if (node.matches('.sung') || $('.sung', node)) continue;   // whoever sings along still needs the words
      const box = node.getBoundingClientRect();
      if (box.width > wide || (!box.width && !box.height)) continue;
      const middle = (box.top + box.bottom) / 2;
      const row = rows.find((r) => r.page === page && middle >= r.from && middle < r.to);
      if (!row) continue;
      // small signs go with the note they stand at, long ones (beams, slurs) with the last note they reach
      const x = box.width < 3 * row.head ? (box.left + box.right) / 2 : box.right - 0.5 * row.head;
      const mark = row.marks.findLast((m) => m.x - 1.2 * row.head <= x);
      if (mark) list.push({ node, t: mark.t });
    }
  }
  list.sort((a, b) => a.t - b.t);
  sight.pieces = { score: S.score, list };
  return list;
}

function sightRestore() {
  cancelAnimationFrame(sight.frame);
  sight.t0 = null;
  for (const node of $$('.page svg .vanish')) node.classList.remove('vanish');
}

// The cover starts with the player's first note and from then on keeps its own time.
function sightStart(q0, t0 = performance.now()) {
  const list = coverPieces();
  sight.q0 = q0; sight.t0 = t0;
  sight.next = list.findIndex((piece) => piece.t >= q0 - 1e-6);
  if (sight.next < 0) sight.next = list.length;
  cancelAnimationFrame(sight.frame);
  sightTick();
}

function sightTick() {
  if (sight.t0 === null || !S.score) return;
  const list = coverPieces();
  const q = sight.q0 + (performance.now() - sight.t0) / 60000 * S.score.bpm * sight.pace / 100 + sight.lead;
  while (sight.next < list.length && list[sight.next].t <= q + 1e-6) {
    const { node } = list[sight.next++];
    // every piece drifts its own way, so a note falls apart instead of sliding off
    const far = () => `${(Math.random() - 0.5) * 1.6}px`;
    node.style.setProperty('--dx', far()); node.style.setProperty('--dy', far());
    node.style.setProperty('--wait', `${Math.random() * 0.12}s`);
    node.classList.add('vanish');
  }
  if (sight.next < list.length) sight.frame = requestAnimationFrame(sightTick);
}

function sightSays() {
  const beats = (n) => (n === 0.25 ? t('a quarter of a beat') : n === 0.5 ? t('half a beat') : n === 1 ? t('1 beat') : t('{n} beats', { n: number(n) }));
  const size = beats(Math.abs(sight.lead));
  const lead = sight.lead === 0 ? t('on the beat') : sight.lead > 0 ? t('{beats} early', { beats: size }) : t('{beats} late', { beats: size });
  const bpm = S.score ? Math.round(S.score.bpm * sight.pace / 100) : null;
  return { lead, bpm, size, short: t('Cover at {pace}%, {lead}', { pace: sight.pace, lead }) };
}

function paintSight() {
  const says = sightSays();
  $('#sight-open').textContent = sight.on ? `${sight.pace}%, ${says.lead}` : t('Off');
  $('#sight-open').setAttribute('aria-pressed', sight.on);
  $('#mode-sight').textContent = says.bpm ? t('Cover {bpm}, {lead}', { bpm: says.bpm, lead: says.lead }) : says.short;
  $('#mode-sight').hidden = !sight.on;
  $('#sight-on').checked = sight.on;
  $('#sight-pace').value = sight.pace; $('#sight-lead').value = sight.lead;
  $('#sight-pace').disabled = $('#sight-lead').disabled = !sight.on;
  $('#sight-pace-say').textContent = t('{pace}% of the written tempo', { pace: sight.pace }) + (says.bpm ? t(', {bpm} quarter notes a minute', { bpm: says.bpm }) : '');
  $('#sight-lead-say').textContent = sight.lead === 0 ? t('exactly when it is due') : sight.lead > 0 ? t('{beats} before it is due', { beats: says.size }) : t('{beats} after it is due', { beats: says.size });
}

function setSight(change, keep = true) {
  Object.assign(sight, change);
  if (keep) { try { localStorage.setItem('sight', JSON.stringify({ on: sight.on, pace: sight.pace, lead: sight.lead })); } catch { /* not remembered */ } }
  paintSight();
}

$('#sight-open').addEventListener('click', () => { paintSight(); $('#sight-dialog').showModal(); });
$('#sight-on').addEventListener('change', (event) => setSight({ on: event.target.checked }));
$('#sight-pace').addEventListener('input', (event) => setSight({ pace: Number(event.target.value) }));
$('#sight-lead').addEventListener('input', (event) => setSight({ lead: Number(event.target.value) }));

// Which line of music every step sits on: a new line starts where the notes jump back to the left or to a new page.
function rowsOfSteps() {
  if (S.rows?.steps === S.steps) return S.rows;
  const of = [], rows = [];
  let lastLeft = Infinity, lastPage = null;
  S.steps.forEach((step, i) => {
    const node = noteNodes(step)[0];
    if (node) {
      const page = node.closest('.page'), left = node.getBoundingClientRect().left;
      if (page !== lastPage || left < lastLeft - page.getBoundingClientRect().width * 0.25) rows.push({ page, first: i, last: i });
      lastLeft = left; lastPage = page;
    }
    if (!rows.length) rows.push({ page: null, first: i, last: i });
    rows.at(-1).last = i;
    of.push(rows.length - 1);
  });
  S.rows = { steps: S.steps, of, rows };
  return S.rows;
}

function rowBox(row) {
  let top = Infinity, bottom = -Infinity;
  for (let i = row.first; i <= row.last; i++) for (const node of noteNodes(S.steps[i])) {
    const box = node.getBoundingClientRect();
    top = Math.min(top, box.top); bottom = Math.max(bottom, box.bottom);
  }
  return { top, bottom };
}

// One line of music down (or up), so that the line to play stands at the top of the view.
let turning = null;
function turnLine(by = 1) {
  if (S.mode === 'play' && S.source === 'mouth') { stepLine(by); return; }
  const sheet = $('#sheet'), view = sheet.getBoundingClientRect(), { rows } = rowsOfSteps();
  if (!rows.length) return;
  const margin = view.height * 0.1;
  const places = rows.map((row) => sheet.scrollTop + rowBox(row).top - view.top - margin);
  const now = performance.now();
  // while the sheet is still moving, count from the line it is moving to
  const here = turning && now < turning.until ? turning.row : Math.max(0, places.findLastIndex((y) => y <= sheet.scrollTop + 6));
  const row = Math.min(rows.length - 1, Math.max(0, here + by));
  turning = { row, until: now + 900 };
  sheet.scrollTo({ top: row === 0 ? 0 : places[row] });
}

function keepInView(top, bottom, index = S.current) {
  const sheet = $('#sheet');
  const view = sheet.getBoundingClientRect();
  // On the last line of a page, move up far enough to read the first line of the next page ahead.
  const { of, rows } = rowsOfSteps();
  const row = rows[of[index]], next = rows[of[index] + 1];
  if (row && next && row.page && next.page && next.page !== row.page) {
    const here = rowBox(row), there = rowBox(next);
    const margin = view.height * 0.06;
    // show both lines; if the screen is too short for that, keep the line being played at the top
    const toTop = here.top - margin - view.top, toBottom = there.bottom + margin - view.bottom;
    let move = 0;
    if (there.bottom - here.top + 2 * margin > view.height || toTop < 0) move = toTop;
    else if (toBottom > 0) move = toBottom;
    if (Math.abs(move) > 4) sheet.scrollTo({ top: sheet.scrollTop + move });
    return;
  }
  const middle = (top + bottom) / 2;
  if (middle < view.top + view.height * 0.18 || middle > view.top + view.height * 0.58) {
    sheet.scrollTo({ top: sheet.scrollTop + middle - (view.top + view.height * 0.33) });
  }
}

function paintMarks(marks) {
  for (const node of $$('.page [data-n].ok, .page [data-n].wrong, .page [data-n].missed')) node.classList.remove('ok', 'wrong', 'missed');
  for (const [id, mark] of marks) for (const node of S.notes.get(id) ?? []) node.classList.add(mark);
}

function firstNodeOfBar(bar) {
  const step = S.steps.find((s) => s.bar === bar);
  return noteNodes(step)[0] ?? null;
}

function paintTrouble() {
  for (const dot of $$('.trouble')) dot.remove();
  if (inChords()) return;   // the runs belong to the piano part
  const runs = S.runs[String(S.level)] || [];
  for (const { bar, n } of troubleBars(runs).slice(0, 8)) {
    if (n < 2) continue;
    const node = firstNodeOfBar(bar);
    if (!node) continue;
    const page = node.closest('.page');
    const frame = page.getBoundingClientRect(), box = node.getBoundingClientRect();
    const dot = el('div', { className: 'trouble', title: t('Bar {bar} went wrong {n} times in your last runs', { bar, n: Math.round(n) }) });
    Object.assign(dot.style, { left: `${box.left - frame.left - frame.width * 0.012}px`, top: `${box.top - frame.top - frame.width * 0.035}px` });
    page.append(dot);
  }
}

function paintLoop() {
  for (const mark of $$('.loop-mark')) mark.remove();
  $('#loop-clear').hidden = !S.loop;
  if (!S.loop) return;
  for (const [bar, side] of [[S.loop.from, 'left'], [S.loop.to + 1, 'left']]) {
    const node = firstNodeOfBar(bar);
    if (!node) continue;
    const page = node.closest('.page');
    const frame = page.getBoundingClientRect(), box = node.getBoundingClientRect();
    const mark = el('div', { className: 'loop-mark' });
    Object.assign(mark.style, { [side]: `${box.left - frame.left - frame.width * 0.014}px`, top: `${box.top - frame.top - frame.width * 0.05}px`, height: `${frame.width * 0.11}px` });
    page.append(mark);
  }
}

$('#sheet').addEventListener('click', (event) => {
  const node = event.target.closest('[data-n]');
  if (!node) return;
  const index = S.stepOfNote.get(node.dataset.n);
  if (index === undefined) return;
  if (S.mode === 'play') jumpTo(index);
  else if (S.mode === 'idle') { audio.currentTime = S.steps[index].s; highlight(index, false); }
});
window.addEventListener('resize', () => { if (S.current >= 0) highlight(S.current, false); paintTrouble(); paintLoop(); });

// ------------------------------------------------------------------ listening to the recording

function loopTimes() {
  if (!S.loop || !S.score) return null;
  const from = S.score.bars.find((b) => b.number === S.loop.from);
  const after = S.score.bars.find((b) => b.number === S.loop.to + 1);
  return from ? { start: from.s, end: after ? after.s : S.score.seconds } : null;
}

const clock = (seconds) => `${Math.floor(seconds / 60)}:${String(Math.floor(seconds % 60)).padStart(2, '0')}`;
const recordingLength = () => (Number.isFinite(audio.duration) && audio.duration > 0 ? audio.duration : S.score?.seconds || 0);
let scrubbing = false;

function stepAt(t) {
  let index = -1;
  while (index + 1 < S.steps.length && S.steps[index + 1].s <= t + 0.03) index++;
  return index;
}

function paintScrub(now = audio.currentTime) {
  const length = recordingLength(), bar = $('#scrub');
  bar.max = length || 1;
  if (!scrubbing) bar.value = now;
  bar.style.setProperty('--at', `${length ? Math.min(100, 100 * now / length) : 0}%`);
  $('#scrub-now').textContent = clock(now);
  $('#scrub-end').textContent = clock(length);
  const step = S.steps[Math.max(0, stepAt(now))];
  $('#scrub-bar').textContent = step ? t('Bar {bar}', { bar: Math.max(1, step.bar) }) : '';
}

function seek(t, scroll = true) {
  t = Math.max(0, Math.min(t, Math.max(0, recordingLength() - 0.05)));
  audio.currentTime = t;
  const index = stepAt(t);
  if (index >= 0) highlight(index, scroll);
  else { S.current = -1; for (const page of S.pages) $('.cursor', page).hidden = true; $('#sheet').scrollTop = 0; }
  paintScrub(t);
}

$('#scrub').addEventListener('pointerdown', () => { scrubbing = true; });
$('#scrub').addEventListener('input', () => { scrubbing = true; seek(Number($('#scrub').value)); });
$('#scrub').addEventListener('change', () => { scrubbing = false; });
window.addEventListener('pointerup', () => { scrubbing = false; });
$('#rewind').addEventListener('click', () => { if (S.mode === 'idle') seek(loopTimes()?.start ?? 0); });
for (const name of ['timeupdate', 'loadedmetadata', 'durationchange', 'seeked']) audio.addEventListener(name, () => paintScrub());

function tick() {
  if (audio.paused) return;
  paintScrub();
  const loop = loopTimes();
  if (loop && (audio.currentTime >= loop.end - 0.02 || audio.currentTime < loop.start - 0.3)) audio.currentTime = loop.start;
  const t = audio.currentTime + 0.03;
  let index = S.current >= 0 && S.steps[S.current]?.s <= t ? S.current : 0;
  while (index + 1 < S.steps.length && S.steps[index + 1].s <= t) index++;
  if (S.steps[index] && S.steps[index].s <= t && index !== S.current) highlight(index);
  requestAnimationFrame(tick);
}

$('#play').addEventListener('click', async () => {
  if (S.mode !== 'idle') return;
  if (audio.paused) {
    const loop = loopTimes();
    if (loop && (audio.currentTime < loop.start || audio.currentTime >= loop.end)) audio.currentTime = loop.start;
    try { await audio.play(); } catch { toast(t('The recording for this level is missing. Build the level again on the Mac.')); }
  } else audio.pause();
});
audio.addEventListener('play', () => { $('#play').classList.add('playing'); $('#play').setAttribute('aria-label', t('Pause')); requestAnimationFrame(tick); });
audio.addEventListener('pause', () => { $('#play').classList.remove('playing'); $('#play').setAttribute('aria-label', t('Play the recording')); });
audio.addEventListener('ended', () => { audio.currentTime = 0; });

for (const percent of SPEEDS) {
  const button = el('button', { textContent: `${percent}%` });
  button.setAttribute('aria-pressed', percent === 100);
  button.addEventListener('click', () => {
    S.speed = percent / 100; audio.playbackRate = S.speed;
    for (const other of $$('#speed button')) other.setAttribute('aria-pressed', other === button);
  });
  $('#speed').append(button);
}
for (const button of $$('#hands button')) button.addEventListener('click', () => { if (S.mode === 'idle') setHands(button.dataset.hands); });

function readLoop() {
  const from = parseInt($('#loop-from').value, 10), to = parseInt($('#loop-to').value, 10);
  S.loop = from > 0 ? { from, to: to >= from ? to : from } : null;
  paintLoop();
}
$('#loop-from').addEventListener('change', readLoop);
$('#loop-to').addEventListener('change', readLoop);
$('#loop-clear').addEventListener('click', () => { $('#loop-from').value = ''; $('#loop-to').value = ''; readLoop(); });
function setLoop(from, to) { $('#loop-from').value = from; $('#loop-to').value = to; readLoop(); }

$('#lyrics-toggle').addEventListener('click', () => {
  const panel = $('#lyrics');
  panel.hidden = !panel.hidden;
  if (!panel.hidden && !$('#about').hidden) $('#about-toggle').click();
  $('#lyrics-toggle').setAttribute('aria-pressed', String(!panel.hidden));
  $('#lyrics-toggle').textContent = panel.hidden ? t('Show the whole text') : t('Hide the whole text');
  if (S.current >= 0) requestAnimationFrame(() => highlight(S.current, false));
});

// The words under the notes, for singing along. Every screen remembers its own choice.
function wordsInSheet() {
  try { return localStorage.getItem('words-in-sheet') === 'on'; } catch { return false; }
}
function paintSung() {
  const button = $('#sung-toggle');
  button.hidden = !S.score?.sung || inChords();
  button.setAttribute('aria-pressed', String(wordsInSheet()));
  button.textContent = wordsInSheet() ? t('Hide words in the sheet') : t('Show words in the sheet');
}
$('#sung-toggle').addEventListener('click', () => {
  try { localStorage.setItem('words-in-sheet', wordsInSheet() ? 'off' : 'on'); } catch { /* private browsing: not remembered */ }
  loadLevel(S.level);
});

$('#lyrics-close').addEventListener('click', () => $('#lyrics-toggle').click());

// What this level is, in words: the harmony, what the left hand does with it and why (written at build time).
function paintAbout() {
  const all = S.score?.about || [];
  const about = Array.isArray(all) ? all : all[language()] || all.en || [];   // levels built before the app spoke German carry one list
  $('#about-toggle').hidden = !about.length;
  if (!about.length) $('#about').hidden = true;
  $('#about-toggle').setAttribute('aria-pressed', String(!$('#about').hidden));
  $('#about-title').textContent = S.level ? levelName(S.level) : t('This level');
  $('#about-text').replaceChildren(...about.flatMap((part) => [el('h4', { textContent: part.head }), el('p', { textContent: part.text })]));
}
$('#about-toggle').addEventListener('click', () => {
  const panel = $('#about');
  panel.hidden = !panel.hidden;
  if (!panel.hidden && !$('#lyrics').hidden) $('#lyrics-toggle').click();
  $('#about-toggle').setAttribute('aria-pressed', String(!panel.hidden));
  $('#about-toggle').textContent = panel.hidden ? t('Explain this level') : t('Hide the explanation');
  if (S.current >= 0) requestAnimationFrame(() => highlight(S.current, false));
});
$('#about-close').addEventListener('click', () => $('#about-toggle').click());
for (const button of $('#versions').children) {
  button.addEventListener('click', () => { if (S.song && button.dataset.version !== S.song.version) setVersion(S.song.slug, button.dataset.version); });
}

// ------------------------------------------------------------------ ears: USB piano and microphone

const input = { midi: null, context: null, stream: null, tap: null, mic: null, demoTimer: null, tape: null, node: null, wired: null, micName: '' };

async function midiInputs() {
  if (!navigator.requestMIDIAccess) return [];
  try {
    input.midi = input.midi || await navigator.requestMIDIAccess();
    return [...input.midi.inputs.values()];
  } catch { return []; }
}

function onMidi(event) {
  const [status, key, velocity] = event.data;
  if ((status & 0xf0) === 0x90 && velocity > 0 && S.mode === 'play' && S.source === 'midi') played(S.follower.noteOn(key, performance.now()));
}

// Which microphone? The one the player picked, else the computer's own: browsers like to default
// to a phone or a headset nearby, and those hear the piano worse.
const BUILT_IN = /built-in|macbook|imac|internal/i;
async function microphones() {
  const all = navigator.mediaDevices?.enumerateDevices ? await navigator.mediaDevices.enumerateDevices() : [];
  // names are only told once the page may use a microphone
  return all.filter((d) => d.kind === 'audioinput' && d.label && !['default', 'communications'].includes(d.deviceId));
}
function preferred(mics) {
  const chosen = localStorage.getItem('mic');
  return mics.find((d) => d.deviceId === chosen) || mics.find((d) => BUILT_IN.test(d.label)) || null;
}

async function openMic() {
  if (!navigator.mediaDevices?.getUserMedia) throw new Error(t('This browser does not let the page use the microphone here. Let the Mac do the listening.'));
  input.context = input.context || new AudioContext();
  await input.context.resume();
  const listen = (deviceId) => navigator.mediaDevices.getUserMedia({ audio: { echoCancellation: false, noiseSuppression: false, autoGainControl: false, ...(deviceId ? { deviceId: { exact: deviceId } } : {}) } });
  const using = () => input.stream?.getAudioTracks()[0];
  if (!input.stream || using().readyState !== 'live') input.stream = await listen(preferred(await microphones())?.deviceId);
  // the first time, the names were not known yet: now they are, so switch if this is not the wanted one
  const want = preferred(await microphones());
  if (want && using().getSettings().deviceId !== want.deviceId) {
    try {
      const better = await listen(want.deviceId);
      for (const track of input.stream.getTracks()) track.stop();
      input.stream = better;
    } catch { /* that microphone is gone: keep the one that works */ }
  }
  if (!input.tap) {
    await input.context.audioWorklet.addModule('/static/tap.js');
    input.tap = new AudioWorkletNode(input.context, 'tap');
    input.tap.port.onmessage = (event) => {
      if (S.mode !== 'play' || S.source !== 'mic' || !input.mic) return;
      const tape = input.tape;
      if (tape && tape.samples < 15 * 60 * tape.rate) { tape.chunks.push(event.data); tape.samples += event.data.length; }
      for (const result of input.mic.feed(event.data)) {
        if (tape) tape.log.push({ s: +(tape.samples / tape.rate).toFixed(3), step: S.follower.index, type: result?.type, midi: result?.midi });
        played(result);
      }
    };
  }
  if (input.wired !== input.stream) {
    input.node?.disconnect();
    input.node = input.context.createMediaStreamSource(input.stream);
    input.node.connect(input.tap);
    input.wired = input.stream;
  }
  input.micName = using().label.replace(/\s*\((Built-in|[0-9a-f]{4}:[0-9a-f]{4})\)$/i, '');
  if (input.context.state !== 'running') throw new Error(t('Click once in the window on the Mac, so it may listen.'));
}

// A stand-in player for trying the app without a piano: plays at 80 % with a slip now and then.
function startDemo() {
  let i = 0;
  const begin = performance.now();
  const next = () => {
    if (S.mode !== 'play' || S.source !== 'demo' || i >= S.follower.steps.length) return;
    const step = S.follower.steps[i];
    for (const n of step.notes) played(S.follower.noteOn(i % 17 === 9 ? n.midi + 1 : n.midi, performance.now()));
    i = Math.max(i + 1, S.follower.index);
    const following = S.follower.steps[i];
    if (following) input.demoTimer = setTimeout(next, Math.max(30, begin + following.s * 1000 / 0.8 - performance.now() - (S.follower.steps[0].s * 1000 / 0.8)));
  };
  next();
}

// ------------------------------------------------------------------ play mode

// The list of microphones in the dialog. Empty until the browser has been allowed to listen once.
async function paintMicPick() {
  const row = $('#mic-row'), pick = $('#mic-pick');
  const mics = await microphones().catch(() => []);
  row.hidden = false;
  $('#mic-allow').hidden = mics.length > 0;
  pick.hidden = !mics.length;
  const want = preferred(mics);
  pick.replaceChildren(...mics.map((d) => el('option', { value: d.deviceId, textContent: d.label, selected: d.deviceId === want?.deviceId })));
  if (!want) pick.prepend(el('option', { value: '', textContent: t('Whatever the browser picks'), selected: true }));
}
$('#mic-pick').addEventListener('change', (event) => {
  if (event.target.value) localStorage.setItem('mic', event.target.value); else localStorage.removeItem('mic');
  // let go of the one in use, so the next run opens the chosen one
  for (const track of input.stream?.getTracks() ?? []) track.stop();
  input.stream = null;
});
$('#mic-allow').addEventListener('click', async () => {
  try { await openMic(); } catch (error) { toast(error.name === 'NotAllowedError' ? t('The microphone is blocked for this page. Allow it in the browser’s address bar.') : error.message, 7000); }
  paintMicPick();
});

function chooseSource() {
  const list = $('#source-list');
  list.replaceChildren();
  const add = (source, title, text, disabled = false) => {
    const button = el('button', { className: 'choice', disabled }, el('strong', { textContent: title }), el('span', { textContent: text }));
    button.addEventListener('click', () => { $('#source-dialog').close(); startMode(source); });
    list.append(button);
    return button;
  };
  // with chords everyone plays as they like and sings the tune: there is nothing to check note by note
  if (inChords()) {
    if (canWatch()) add('mouth', t('Mouth only'), t('Nobody listens. The line you play is marked, and opening your mouth moves on to the next one. After the last line it starts over.'));
    if (!canWatch()) add('mouth', t('Mouth only'), t('The camera is not available in this browser.'), true);
    $('#mic-row').hidden = true; $('#record').closest('label').hidden = true;
    $('#source-dialog').showModal();
    return;
  }
  $('#record').closest('label').hidden = false;
  const piano = add('midi', t('USB piano'), t('Looking for a piano. If the browser asks whether this page may use MIDI devices, allow it.'), true);
  add('mic', t('Microphone'), t('Works without a cable. Follows the tune well, hears chords and the left hand less reliably, and only marks wrong notes it is sure about.'));
  if (canWatch()) add('mouth', t('Mouth only'), t('Nobody listens. The line you play is marked, and opening your mouth moves on to the next one. After the last line it starts over.'));
  paintMicPick();
  if (demo) add('demo', t('Demo player'), t('The app plays by itself at 80 % with a few slips, to show how play mode looks.'));
  $('#source-dialog').showModal();
  midiInputs().then((inputs) => {
    piano.disabled = !inputs.length;
    $('strong', piano).textContent = inputs.length ? t('USB piano: {name}', { name: inputs[0].name }) : t('USB piano');
    $('span', piano).textContent = inputs.length ? t('Exact: every key of both hands is checked.')
      : t('No piano found. Connect the Clavinova with a USB cable (the socket marked USB TO HOST), switch it on, then open this again.');
  });
}

async function startMode(source) {
  if (!S.score) return;
  audio.pause();
  try {
    if (source === 'midi') {
      const inputs = await midiInputs();
      if (!inputs.length) throw new Error(t('No USB piano found.'));
      for (const device of inputs) device.onmidimessage = onMidi;
    }
    if (source === 'mic') await openMic();
    if (source === 'mouth' && !mouth.on) {
      toast(t('Starting the camera. The first time this takes half a minute.'));
      await mouthOn();
      if (!mouth.on) throw new Error($('#mouth-says').textContent);
      mouth.borrowed = true;   // switched on for this run only
    }
  } catch (error) {
    toast(error.name === 'NotAllowedError' ? t('The microphone is blocked for this page. Allow it in the browser’s address bar, then start again.') : error.message, 7000);
    publish({ error: error.message });
    return;
  }
  S.source = S.lastSource = source;
  S.steps = buildSteps(S.score.events, S.hands);
  S.follower = new Follower(S.steps, { wait: $('#wait').checked, lenient: source === 'mic', targetBpm: S.score.bpm });
  if (source === 'mic') input.mic = new MicFollower(S.follower, new Ears(input.context.sampleRate));
  input.tape = source === 'mic' && $('#record').checked ? { chunks: [], samples: 0, log: [], rate: input.context.sampleRate, song: S.song.slug, level: S.level, hands: S.hands } : null;
  S.mode = 'play';
  S.waiting = false;
  const start = S.loop ? Math.max(0, S.steps.findIndex((s) => s.bar >= S.loop.from)) : 0;
  jumpTo(start, true);
  showModeRow(true);
  $('#ear-text').textContent = source === 'midi' ? t('Listening to the piano') : source === 'mic' ? t('Listening through {mic}', { mic: input.micName || t('the microphone') }) : source === 'mouth' ? t('Open your mouth: next line') : t('Demo player');
  paintHud();
  if (source === 'demo') startDemo();
  publish();
}

function showModeRow(on) {
  $('#mode-row').classList.toggle('by-mouth', on && S.source === 'mouth');
  $('#mode-row').hidden = !on;
  $('#scrub-row').hidden = on;
  $('#listen-row').hidden = on;
}

function jumpTo(index, clear = false) {
  const f = S.follower;
  clearTimeout(input.endTimer); input.endTimer = null;
  sightRestore(); sight.from = index;
  if (clear) f.reset(index);
  else { f.index = index; f.pending = f._pendingOf(index); f.lastWrongAdvance = null; f.strays = []; }
  paintMarks(f.marks);
  highlight(index);
  publish();
}

function played(result) {
  if (!result || S.mode !== 'play') return;
  const f = S.follower;
  S.waiting = Boolean(result.waiting);
  const ear = $('#ear');
  ear.classList.remove('heard'); void ear.offsetWidth; ear.classList.add('heard');
  // repeating a few bars: back to their start once they are through
  if (S.loop && (f.done || f.steps[f.index].bar > S.loop.to)) {
    const start = Math.max(0, f.steps.findIndex((s) => s.bar >= S.loop.from));
    const keep = new Map([...f.marks].filter(([id]) => { const step = f.steps[S.stepOfNote.get(id)]; return step && (step.bar < S.loop.from || step.bar > S.loop.to); }));
    f.marks = keep;
    f.index = start; f.pending = f._pendingOf(start); f.finishedAt = null;
    sightRestore(); sight.from = start;
  }
  if (sight.on && sight.t0 === null && !f.done && f.index > sight.from) sightStart(f.steps[sight.from].t);
  paintMarks(f.marks);
  if (!f.done) highlight(f.index); else highlight(-1);
  paintHud();
  publish();
  // the last notes get to ring out before the result covers the sheet
  if (f.done) {
    $('#feel').textContent = t('Played through');
    input.endTimer ??= setTimeout(finishMode, RING_OUT);
  }
}

function hud() {
  const f = S.follower;
  const tempo = f.tempo();
  let ok = 0, bad = 0;
  for (const mark of f.marks.values()) if (mark === 'ok') ok++; else bad++;
  return { ok, bad, bpm: tempo ? Math.round(tempo.bpm) : null, drift: tempo ? tempo.drift : 1, feel: tempo ? tempo.feel : null,
    ofTarget: tempo ? tempo.ofTarget : null, target: Math.round(f.targetBpm), waiting: S.waiting };
}

function paintHud(h = hud()) {
  $('#bpm').textContent = h.bpm ?? '–';
  $('#tally-ok').textContent = h.ok;
  $('#tally-bad').textContent = h.bad;
  const offset = Math.max(-1, Math.min(1, (h.drift - 1) / 0.3));
  $('#needle-hand').style.left = `${50 + 46 * offset}%`;
  const pace = h.ofTarget === null ? '' : t(' at {percent}% of the written tempo', { percent: Math.round(100 * h.ofTarget) });
  $('#feel').textContent = h.waiting ? t('Waiting for the right note') : h.feel === null ? t('Play the first note')
    : h.feel === 'steady' ? t('Steady') + pace : h.feel === 'rushing' ? t('Getting faster') : t('Slowing down');
}

// The recording of a run: a wav of what the microphone heard and a note of what the app made of it.
async function saveTape() {
  const tape = input.tape;
  input.tape = null;
  if (!tape || tape.samples < tape.rate) return;
  const wav = new DataView(new ArrayBuffer(44 + 2 * tape.samples));
  const text = (at, word) => [...word].forEach((c, i) => wav.setUint8(at + i, c.charCodeAt(0)));
  text(0, 'RIFF'); wav.setUint32(4, 36 + 2 * tape.samples, true); text(8, 'WAVEfmt '); wav.setUint32(16, 16, true);
  wav.setUint16(20, 1, true); wav.setUint16(22, 1, true); wav.setUint32(24, tape.rate, true); wav.setUint32(28, 2 * tape.rate, true);
  wav.setUint16(32, 2, true); wav.setUint16(34, 16, true); text(36, 'data'); wav.setUint32(40, 2 * tape.samples, true);
  let at = 44;
  for (const chunk of tape.chunks) for (const v of chunk) { wav.setInt16(at, Math.max(-1, Math.min(1, v)) * 32767, true); at += 2; }
  const now = new Date(), two = (n) => String(n).padStart(2, '0');
  const stamp = `${now.getFullYear()}${two(now.getMonth() + 1)}${two(now.getDate())}-${two(now.getHours())}${two(now.getMinutes())}${two(now.getSeconds())}`;
  const url = (part) => `/api/recording?song=${tape.song}&stamp=${stamp}&part=${part}`;
  const notes = { song: tape.song, level: tape.level, hands: tape.hands, rate: tape.rate, wait: $('#wait').checked, loop: S.loop, heard: tape.log };
  try {
    const saved = await fetch(url('wav'), { method: 'POST', body: wav.buffer }).then((r) => r.json());
    await fetch(url('json'), { method: 'POST', body: JSON.stringify(notes) });
    if (saved.error) throw new Error(saved.error);
    toast(t('Recording saved: {file}', { file: saved.file }), 6000);
  } catch (error) { toast(t('The recording could not be saved. {why}', { why: error.message })); }
}

function stopMode(report = true) {
  if (S.mode === 'idle') return;
  const wasPlay = S.mode === 'play';
  saveTape();
  clearTimeout(input.demoTimer);
  clearTimeout(input.endTimer); input.endTimer = null;
  sightRestore();
  S.mode = 'idle';
  if (wasPlay && mouth.borrowed) mouthOff();
  showModeRow(false);
  if (wasPlay && report) publish();
}

async function finishMode() {
  if (S.mode !== 'play') return;
  if (S.source === 'mouth') {   // nobody listened, so there is nothing to report
    stopMode();
    highlight(S.current, false);
    return;
  }
  const f = S.follower;
  const summary = f.summary();
  const source = S.source;
  stopMode(false);
  if (summary.steps < 8) { toast(t('Too short to count as a run.')); publish(); return; }
  const run = { ...summary, source, hands: S.hands, wait: f.wait, loop: S.loop };
  if (sight.on) run.sight = { pace: sight.pace, lead: sight.lead };
  if (!S.loop && source !== 'demo') {
    try { S.runs = await post('/api/progress', { song: S.song.slug, level: S.level, run }); } catch { /* the run is still shown */ }
  }
  showResult(run);
  paintTrouble();
  publish({ result: run });
}

function figure(value, label) { return el('div', { className: 'figure' }, el('strong', { textContent: value }), el('span', { textContent: label })); }

function showResult(run, remote = false) {
  const body = $('#result-body');
  body.replaceChildren();
  const which = run.hands === 'l' ? t(', left hand') : run.hands === 'r' ? t(', right hand') : '';
  $('#result-title').textContent = (run.finished ? t('Played through') : t('Stopped in bar {bar}', { bar: S.steps[Math.min(run.steps, S.steps.length - 1)]?.bar ?? '?' })) + which;
  body.append(el('div', { className: 'figures' },
    figure(`${Math.round(100 * run.accuracy)}%`, t('notes right')),
    figure(run.bpm ?? '–', t('your tempo (written: {bpm})', { bpm: Math.round(run.target) })),
    figure(run.steadiness >= 0.8 ? t('Even') : run.steadiness >= 0.6 ? t('Fairly even') : t('Uneven'), t('pulse')),
    figure(String(run.wrong + run.missed), run.source === 'mic' ? t('slips heard') : t('slips'))));
  if (run.sight) {
    const size = Math.abs(run.sight.lead) === 1 ? t('1 beat') : t('{n} beats', { n: number(Math.abs(run.sight.lead)) });
    const lead = run.sight.lead === 0 ? t('on the beat') : run.sight.lead > 0 ? t('{beats} early', { beats: size }) : t('{beats} late', { beats: size });
    body.append(el('p', { className: 'hint', textContent: t('Sight reading: the notes were covered at {pace}% of the written tempo, {lead}.', { pace: run.sight.pace, lead }) }));
  }
  if (run.source === 'mic') body.append(el('p', { className: 'hint', textContent: t('Through the microphone only clear wrong notes are counted; left-out notes and chords are not judged.') }));
  const bars = Object.entries(run.bars || {}).sort((a, b) => b[1] - a[1]).slice(0, 6).map(([bar]) => Number(bar)).sort((a, b) => a - b);
  if (bars.length) {
    const list = el('div', { className: 'bars-list' });
    for (const bar of bars) {
      const button = el('button', { type: 'button', textContent: t('Bar {bar}', { bar }) });
      button.addEventListener('click', () => { setLoop(Math.max(1, bar - 1), bar + 1); $('#result-dialog').close(); toast(t('Repeating bars {from} to {to}. Play the recording or start play mode.', { from: Math.max(1, bar - 1), to: bar + 1 })); });
      list.append(button);
    }
    body.append(el('p', { textContent: t('Where it went wrong. Choose a bar to repeat it with its neighbours:') }), list);
  }
  const runs = S.runs[String(S.level)] || [];
  const next = S.song.levels.find((l) => l > S.level && !(S.song.same_as_before || []).includes(l));
  if (!remote && !run.loop && (run.hands ?? 'both') === 'both' && next && readyForNextLevel(runs)) {
    const up = el('button', { type: 'button', className: 'solid', textContent: t('Go to {level}', { level: levelInText(next) }) });
    up.addEventListener('click', async () => { $('#result-dialog').close(); await setMyLevel(next, 'two clean runs in the app'); go(`#/song/${S.song.slug}/${next}`); });
    body.append(el('div', { className: 'suggest' }, el('span', { textContent: t('Two clean, even runs in a row. {level} is waiting.', { level: levelName(next) }) }), up));
  }
  if (!remote && !run.loop && run.finished && (run.hands === 'l' || run.hands === 'r') && run.accuracy >= 0.9) {
    const other = run.hands === 'l' ? 'r' : 'l';
    const tried = runs.some((r) => r.hands === other);
    const to = tried ? 'both' : other;
    const on = el('button', { type: 'button', className: 'solid', textContent: to === 'both' ? t('Both hands') : to === 'r' ? t('Right hand') : t('Left hand') });
    on.addEventListener('click', () => { $('#result-dialog').close(); setHands(to); });
    body.append(el('div', { className: 'suggest' }, el('span', { textContent: to === 'both' ? t('Each hand has had its turn. Put them together?') : to === 'r' ? t('That hand sits. Now the right one?') : t('That hand sits. Now the left one?') }), on));
  }
  $('#result-dialog').showModal();
}

$('#mode-start').addEventListener('click', () => {
  if (!S.score) return;
  if (!S.status.this_mac && !navigator.requestMIDIAccess) return command({ action: 'start' });
  if (!S.status.this_mac) {
    // a shared screen: the Mac listens
    return command({ action: 'start' });
  }
  chooseSource();
});
$('#mode-stop').addEventListener('click', () => (S.mode === 'mirror' ? command({ action: 'finish' }) : finishMode()));
$('#mode-restart').addEventListener('click', () => {
  if (S.mode === 'mirror') return command({ action: 'restart' });
  const start = S.loop ? Math.max(0, S.steps.findIndex((s) => s.bar >= S.loop.from)) : 0;
  jumpTo(start, true); paintHud();
});
$('#wait').addEventListener('change', () => {
  if (S.mode === 'mirror') return command({ action: 'wait', wait: $('#wait').checked });
  if (S.follower) { S.follower.wait = $('#wait').checked; S.waiting = false; publish(); }
});

// ------------------------------------------------------------------ practice log

$('#history-open').addEventListener('click', () => {
  const body = $('#history-body');
  body.replaceChildren();
  const runs = (S.runs[String(S.level)] || []).slice(-12).reverse();
  if (!runs.length) body.append(el('p', { textContent: t('No runs on {level} yet. Start play mode and play it through; every run is kept here.', { level: levelInText(S.level) }) }));
  else {
    const trouble = troubleBars(S.runs[String(S.level)] || []).filter((t) => t.n >= 2).slice(0, 6);
    if (trouble.length) {
      const list = el('div', { className: 'bars-list' });
      for (const { bar } of trouble) {
        const button = el('button', { type: 'button', textContent: t('Bar {bar}', { bar }) });
        button.addEventListener('click', () => { setLoop(Math.max(1, bar - 1), bar + 1); $('#history-dialog').close(); });
        list.append(button);
      }
      body.append(el('p', { textContent: t('Bars that keep going wrong (marked with a red dot on the sheet). Choose one to repeat it:') }), list);
    }
    const table = el('table', { className: 'runs' });
    table.append(el('tr', {}, ...['When', 'Hands', 'Notes right', 'Tempo', 'Pulse', 'Heard by'].map((h) => el('th', { textContent: t(h) }))));
    for (const run of runs) {
      const when = new Date(run.date).toLocaleString(language(), { day: 'numeric', month: 'short', hour: '2-digit', minute: '2-digit' });
      table.append(el('tr', {}, el('td', { textContent: when + (run.finished ? '' : t(' (not to the end)')) }),
        el('td', { textContent: run.hands === 'l' ? t('left') : run.hands === 'r' ? t('right') : t('both') }),
        el('td', { textContent: `${Math.round(100 * run.accuracy)}%` }), el('td', { textContent: run.bpm ? t('{done} of {total}', { done: run.bpm, total: Math.round(run.target) }) : '–' }),
        el('td', { textContent: run.steadiness >= 0.8 ? t('even') : run.steadiness >= 0.6 ? t('fairly even') : t('uneven') }),
        el('td', { textContent: run.source === 'midi' ? t('USB piano') : run.source === 'mic' ? t('microphone') : t('demo') })));
    }
    body.append(table);
  }
  $('#history-dialog').showModal();
});

// ------------------------------------------------------------------ iPad link: the Mac listens, other screens follow

let lastSent = 0, sendTimer = null;
function publish(extra = {}) {
  if (!S.status.this_mac || !S.song) return;
  const send = () => {
    lastSent = performance.now(); sendTimer = null;
    const f = S.follower;
    post('/api/session', { type: 'state', from: me, song: S.song.slug, level: S.level, chords: inChords(), hands: S.hands,
      mode: S.mode === 'play' ? 'play' : 'idle', index: S.mode === 'play' && f ? f.index : S.current,
      marks: S.mode === 'play' && f ? [...f.marks] : [], hud: S.mode === 'play' && f ? hud() : null,
      wait: Boolean(f?.wait), source: S.source,
      sight: S.mode === 'play' && sight.on ? { pace: sight.pace, lead: sight.lead, q0: sight.q0, ran: sight.t0 === null ? null : (performance.now() - sight.t0) / 1000 } : null,
      ...extra }).catch(() => {});
  };
  if (extra.result || extra.error || performance.now() - lastSent > 90) { clearTimeout(sendTimer); send(); }
  else if (!sendTimer) sendTimer = setTimeout(send, 90);
}

function command(body) {
  return post('/api/session', { type: 'command', from: me, song: S.song.slug, level: S.level, chords: inChords(), hands: S.hands, wait: $('#wait').checked,
    sight: { on: sight.on, pace: sight.pace, lead: sight.lead }, ...body })
    .then(() => { if (body.action === 'start') toast(t('Asked the Mac to listen.')); })
    .catch((error) => toast(error.message));
}

// Both screens show the same view while one of them plays: the places in it are counted differently.
async function sameView(chords) {
  if (inChords() === Boolean(chords) || !S.song?.chords) return;
  S.chords = Boolean(chords);
  await loadLevel(S.level);
}

async function onMessage(message) {
  if (message.from === me) return;
  if (message.type === 'language') { if (message.language !== language()) location.reload(); return; }
  if (message.type === 'library') { await refreshLibrary(); if (S.song && !$('#song').hidden) { const slug = S.song.slug, level = S.level; S.song = null; openSong(slug, level); } return; }
  if (message.type === 'command' && S.status.this_mac) {
    if (message.action === 'start') {
      if (!S.song || S.song.slug !== message.song || S.level !== message.level || $('#song').hidden) {
        history.replaceState(null, '', `#/song/${message.song}/${message.level}`);
        await openSong(message.song, message.level);
      }
      await sameView(message.chords);
      if (S.hands !== message.hands) setHands(message.hands);
      $('#wait').checked = Boolean(message.wait);
      if (message.sight) setSight({ on: Boolean(message.sight.on), pace: Number(message.sight.pace) || 80, lead: Number(message.sight.lead) || 0 });
      const inputs = await midiInputs();
      startMode(inChords() ? 'mouth' : demo ? 'demo' : S.lastSource === 'mouth' ? 'mouth' : inputs.length ? 'midi' : 'mic');
    } else if (S.mode === 'play') {
      if (message.action === 'finish') finishMode();
      if (message.action === 'restart') { jumpTo(0, true); paintHud(); }
      if (message.action === 'wait') { $('#wait').checked = message.wait; S.follower.wait = message.wait; publish(); }
    }
    return;
  }
  if (message.type === 'state' && !S.status.this_mac) {
    if (message.error) return toast(t('The Mac says: {error}', { error: message.error }), 7000);
    if (message.mode === 'play') {
      if (!S.song || S.song.slug !== message.song || S.level !== message.level || $('#song').hidden) {
        history.replaceState(null, '', `#/song/${message.song}/${message.level}`);
        await openSong(message.song, message.level);
      }
      await sameView(message.chords);
      if (S.hands !== message.hands) setHands(message.hands);
      if (S.mode !== 'mirror' || S.source !== message.source) { audio.pause(); S.mode = 'mirror'; S.source = message.source; showModeRow(true); }
      $('#ear-text').textContent = message.source === 'midi' ? t('The Mac hears the piano') : message.source === 'mouth' ? t('The Mac watches for your mouth') : t('The Mac listens through its microphone');
      $('#wait').checked = Boolean(message.wait);
      paintMarks(new Map(message.marks));
      highlight(message.index);
      if (message.hud) paintHud(message.hud);
      // the cover on this screen runs on its own clock, set by the Mac's
      const cover = message.sight;
      $('#mode-sight').hidden = !cover;
      if (!cover || cover.ran === null) { if (sight.t0 !== null) sightRestore(); }
      else {
        Object.assign(sight, { pace: cover.pace, lead: cover.lead });
        const t0 = performance.now() - cover.ran * 1000;
        if (sight.t0 === null || sight.q0 !== cover.q0) sightStart(cover.q0, t0); else sight.t0 = t0;
      }
      if (cover) $('#mode-sight').textContent = t('Cover {bpm}', { bpm: Math.round(S.score.bpm * cover.pace / 100) });
    } else if (S.mode === 'mirror') {
      S.mode = 'idle'; showModeRow(false); sightRestore(); paintSight(); highlight(S.current, false);
      if (!message.result) toast(t('Play mode ended on the Mac.'));
      if (message.result && S.song) { try { S.runs = await get(`/api/progress?song=${S.song.slug}`); } catch { /* keep the old log */ } showResult(message.result, true); paintTrouble(); }
    }
  }
}

function listenToServer() {
  const stream = new EventSource('/api/events');
  stream.onmessage = (event) => { try { onMessage(JSON.parse(event.data)); } catch { /* ignore a broken message */ } };
}

// sharing dialog (Mac only)
async function paintShare() {
  $('#share-on').checked = S.status.sharing;
  const urls = $('#share-urls');
  urls.replaceChildren();
  if (!S.status.sharing) return;
  const links = S.status.urls.map((url) => el('a', { href: url, textContent: url.replace('http://', '') }));
  if (S.status.qr) {
    const code = el('div', { className: 'qr', role: 'img', ariaLabel: t('QR code with the address for the iPad') });
    code.innerHTML = S.status.qr;  // drawn by this Mac's own server
    urls.append(code, el('div', { className: 'urls-text' },
      el('p', { textContent: t('Point the iPad’s camera at the code and tap the link it shows.') }),
      el('p', { className: 'hint', textContent: t('Or type one of these into Safari:') }), ...links));
  } else {
    urls.append(el('p', { textContent: t('Open one of these in Safari on the iPad:') }), ...links);
  }
}
$('#share-open').addEventListener('click', () => { paintShare(); $('#share-dialog').showModal(); });
$('#share-on').addEventListener('change', async (event) => {
  try {
    Object.assign(S.status, await post('/api/share', { on: event.target.checked }));
    // this click is the moment the browser lets the page prepare its ears for later
    if (S.status.sharing) { midiInputs(); openMic().catch(() => {}); }
  } catch (error) { toast(error.message); }
  paintShare();
});

// ------------------------------------------------------------------ the next line by mouth

// The camera watches the mouth; the pictures go to the server on this very Mac, which measures them.
const mouth = { on: false, wide: 0.07, camera: '', stream: null, video: null, gate: null, round: 0 };
try { Object.assign(mouth, JSON.parse(localStorage.getItem('mouth') || '{}')); } catch { /* defaults */ }

function canWatch() {
  return ['localhost', '127.0.0.1', '[::1]'].includes(location.hostname) && Boolean(navigator.mediaDevices?.getUserMedia);
}

function paintMouth(open = null) {
  $('#mouth-field').hidden = !canWatch();
  if (open !== null && S.mode === 'play' && S.source === 'mouth') $('#ear-text').textContent = open < 0 ? t('I cannot see your face.') : t('Open your mouth: next line');
  $('#mouth-open').textContent = mouth.on ? t('On') : t('Off');
  $('#mouth-open').setAttribute('aria-pressed', String(mouth.on));
  $('#mode-mouth').hidden = !mouth.on;
  $('#mouth-on').checked = mouth.on;
  $('#mouth-wide').value = mouth.wide;
  $('#mouth-wide-say').textContent = mouth.wide <= 0.05 ? t('a little') : mouth.wide <= 0.09 ? t('clearly') : t('wide');
  const level = mouth.on && open !== null ? mouth.gate.level(open) : 0;
  $('#mouth-bar').style.width = `${Math.min(100, level * 60)}%`;
  $('#mouth-meter').classList.toggle('open', level >= 1);
  if (!mouth.on) $('#mouth-says').textContent = '';
  else if (open !== null) $('#mouth-says').textContent = open < 0 ? t('I cannot see your face.') : level >= 1 ? t('Open: next line') : t('Closed');
}

function mouthOff() {
  mouth.on = false; mouth.borrowed = false; mouth.round += 1;
  for (const track of mouth.stream?.getTracks() || []) track.stop();
  mouth.stream = null;
  paintMouth();
}

async function mouthOn() {
  mouthOff();
  const round = mouth.round;
  $('#mouth-on').checked = true;
  $('#mouth-says').textContent = t('Starting the camera. The first time this takes half a minute.');
  try {
    const watch = (id) => navigator.mediaDevices.getUserMedia({ video: { width: 640, height: 480, frameRate: 24, ...(id ? { deviceId: { exact: id } } : {}) } });
    let stream = await watch(mouth.camera).catch((error) => { if (!mouth.camera || error.name === 'NotAllowedError') throw error; mouth.camera = ''; return watch(); });
    const cameras = (await navigator.mediaDevices.enumerateDevices()).filter((d) => d.kind === 'videoinput');
    // browsers like to pick an iPhone lying nearby; the camera of this Mac is the one that sees the player
    const own = cameras.find((d) => /facetime|macbook|built-in|integriert/i.test(d.label) && !/iphone/i.test(d.label));
    if (!mouth.camera && own && stream.getVideoTracks()[0].getSettings().deviceId !== own.deviceId) {
      for (const track of stream.getTracks()) track.stop();
      stream = await watch(own.deviceId);
    }
    if (round !== mouth.round) { for (const track of stream.getTracks()) track.stop(); return; }
    const used = stream.getVideoTracks()[0].getSettings().deviceId;
    $('#camera-pick').replaceChildren(...cameras.map((d, i) => el('option', { value: d.deviceId, textContent: d.label || String(i + 1), selected: d.deviceId === used })));
    $('#camera-row').hidden = cameras.length < 2;
    mouth.stream = stream;
    mouth.video = el('video', { muted: true, playsInline: true, srcObject: stream });
    await mouth.video.play();
    mouth.gate = new MouthSwitch({ wide: mouth.wide });
    mouth.on = true;
    paintMouth();
    watchMouth(round);
  } catch (error) {
    mouthOff();
    $('#mouth-says').textContent = error.name === 'NotAllowedError' ? t('The camera is blocked for this page. Allow it in the browser’s address bar.') : error.message;
  }
}

async function watchMouth(round) {
  const canvas = el('canvas', { width: 480, height: 360 }), pen = canvas.getContext('2d');
  let failed = 0;
  while (mouth.on && round === mouth.round) {
    const began = performance.now();
    if (!$('#song').hidden && mouth.video.readyState >= 2) {
      const { videoWidth: w, videoHeight: h } = mouth.video;
      canvas.height = Math.round(480 * h / w);
      pen.drawImage(mouth.video, 0, 0, canvas.width, canvas.height);
      const picture = await new Promise((done) => canvas.toBlob(done, 'image/jpeg', 0.8));
      try {
        const answer = await fetch('/api/mouth', { method: 'POST', body: picture });
        const said = await answer.json();
        if (round !== mouth.round) return;
        if (!answer.ok) throw new Error(said.error);
        failed = 0;
        const turn = mouth.gate.push(said.open, performance.now());
        paintMouth(said.open);
        if (turn && !$$('dialog').some((d) => d.open)) turnLine();
      } catch (error) {
        failed += 1;
        if (failed > 5) { mouthOff(); $('#mouth-says').textContent = error.message; toast(error.message, 7000); return; }
      }
    }
    await new Promise((done) => setTimeout(done, Math.max(10, 66 - (performance.now() - began))));
  }
}

function keepMouth() {
  try { localStorage.setItem('mouth', JSON.stringify({ wide: mouth.wide, camera: mouth.camera })); } catch { /* not remembered */ }
}
$('#mouth-open').addEventListener('click', () => { paintMouth(); $('#mouth-dialog').showModal(); });
$('#mouth-on').addEventListener('change', (event) => (event.target.checked ? mouthOn() : mouthOff()));
$('#mouth-wide').addEventListener('input', (event) => { mouth.wide = Number(event.target.value); if (mouth.gate) mouth.gate.wide = mouth.wide; keepMouth(); paintMouth(); });
$('#camera-pick').addEventListener('change', (event) => { mouth.camera = event.target.value; keepMouth(); mouthOn(); });

// ------------------------------------------------------------------ start

for (const button of $$('[data-go]')) button.addEventListener('click', () => go('#/'));
$('#add-open').addEventListener('click', () => go('#/add'));
window.addEventListener('hashchange', route);
document.addEventListener('keydown', (event) => {
  if (event.target.matches('input, textarea') || $('#song').hidden || event.metaKey || event.ctrlKey) return;
  if (event.key === 'PageDown' || event.key === 'PageUp') { event.preventDefault(); turnLine(event.key === 'PageDown' ? 1 : -1); }
  if (event.key === 'Home' && S.mode === 'idle') { event.preventDefault(); $('#rewind').click(); }
  if (event.key === ' ') { event.preventDefault(); (S.mode === 'idle' ? $('#play') : $('#mode-restart')).click(); }
});

(async function start() {
  try {
    S.status = await get('/api/status');
    S.library = await get('/api/library');
  } catch { document.body.textContent = t('Tastenleiter is not running. Start it with “uv run sheet app”.'); return; }
  setLanguage(S.status.language);
  translatePage();
  for (const button of $$('#language button')) {
    button.setAttribute('aria-pressed', String(button.dataset.language === language()));
    button.addEventListener('click', async () => {
      if (button.dataset.language === language()) return;
      try { await post('/api/language', { language: button.dataset.language }); location.reload(); } catch (error) { toast(error.message); }
    });
  }
  document.documentElement.classList.remove('loading');
  paintMouth();
  listenToServer();
  route();
})();
