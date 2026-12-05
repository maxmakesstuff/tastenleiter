// Score following: where in the piece is the player, which notes were right, how steady is the tempo.
// Pure logic, no browser APIs: fed with key presses from a USB piano or with notes heard by ears.js.

export const OK = 'ok', WRONG = 'wrong', MISSED = 'missed';

// Notes of both hands that start together form one step.
export function buildSteps(events, hands = 'both') {
  const steps = [];
  for (const ev of events) {
    if (hands !== 'both' && ev.hand !== hands) continue;
    let step = steps[steps.length - 1];
    if (!step || Math.abs(step.t - ev.t) > 1e-6) {
      step = { t: ev.t, s: ev.s, bar: ev.bar, notes: [] };
      steps.push(step);
    }
    ev.pitches.forEach((midi, k) => step.notes.push({ id: `${ev.id}-${k}`, midi, hand: ev.hand }));
  }
  return steps;
}

const median = (xs) => { const s = [...xs].sort((a, b) => a - b); return s.length ? s[Math.floor(s.length / 2)] : 0; };

export class Follower {
  // lenient: one heard note completes a chord (microphone); strict: every key counts (USB piano)
  constructor(steps, { wait = false, lenient = false, targetBpm = 90 } = {}) {
    this.steps = steps;
    this.wait = wait;
    this.lenient = lenient;
    this.targetBpm = targetBpm;
    this.reset();
  }

  reset(index = 0) {
    this.index = index;
    this.marks = new Map();       // note id -> ok | wrong | missed
    this.times = new Map();       // step index -> ms when it was played
    this.pending = this._pendingOf(index);
    this.strays = [];             // recent keys that fitted nowhere, to find the place again when lost
    this.lastWrongAdvance = null; // step we moved past because of a wrong key, in case it was a slip of the ear
    this.extra = 0;               // wrong keys in total
    this.hesitations = [];        // bars before which the player stalled
    this.started = null;
    this.finishedAt = null;
  }

  get done() { return this.index >= this.steps.length; }

  _pendingOf(i) { return i < this.steps.length ? new Set(this.steps[i].notes.map((n) => n.midi)) : new Set(); }

  _mark(step, midi, value) {
    for (const n of step.notes) if (n.midi === midi && this.marks.get(n.id) !== OK) this.marks.set(n.id, value);
  }

  _complete(i, time) {
    const step = this.steps[i];
    for (const n of step.notes) if (!this.marks.has(n.id)) this.marks.set(n.id, this.lenient ? OK : MISSED);
    this.times.set(i, time);
    if (this.started === null) this.started = time;
    this._hesitation(i, time);
    this.index = i + 1;
    this.pending = this._pendingOf(this.index);
    if (this.done) this.finishedAt = time;
  }

  _skipTo(j, time) {
    for (let k = this.index; k < j; k++) {
      for (const n of this.steps[k].notes) if (!this.marks.has(n.id)) this.marks.set(n.id, MISSED);
      this.times.set(k, time);
    }
    this.index = j;
    this.pending = this._pendingOf(j);
  }

  // A key was pressed (or a note was heard). Returns what changed, for the screen.
  noteOn(midi, time) {
    if (this.done) return { type: 'done' };
    const step = this.steps[this.index];

    if (this.pending.has(midi)) {
      this._mark(step, midi, OK);
      this.pending.delete(midi);
      this.lastWrongAdvance = null;
      this.strays = [];
      if (this.pending.size === 0 || this.lenient) this._complete(this.index, time);
      return { type: 'hit', midi };
    }

    // the key belongs to the step we just left because of a wrong note: the player corrected themselves
    if (this.lastWrongAdvance !== null && !this.wait) {
      const back = this.steps[this.lastWrongAdvance];
      if (back.notes.some((n) => n.midi === midi) && time - (this.times.get(this.lastWrongAdvance) ?? 0) < 2500) {
        this._mark(back, midi, WRONG); // stays marked: it took two tries
        this.lastWrongAdvance = null;
        return { type: 'corrected', midi };
      }
    }

    // a chord note arriving late, after the step was already left
    const before = this.steps[this.index - 1];
    if (before && before.notes.some((n) => n.midi === midi) && time - (this.times.get(this.index - 1) ?? -1e9) < 350) {
      this._mark(before, midi, OK);
      return { type: 'late', midi };
    }

    // the player went on although something is still open: catch up
    if (!this.wait) {
      for (let j = this.index + 1; j <= Math.min(this.index + 2, this.steps.length - 1); j++) {
        if (this.steps[j].notes.some((n) => n.midi === midi)) {
          this._skipTo(j, time);
          return this.noteOn(midi, time);
        }
      }
    }

    // lost? two keys in a row that match two neighbouring steps further on show where the player is
    if (!this.wait) {
      this.strays.push(midi);
      if (this.strays.length >= 3) {
        const earlier = this.strays[this.strays.length - 2];
        for (let j = this.index + 1; j <= Math.min(this.index + 24, this.steps.length - 1); j++) {
          if (this.steps[j].notes.some((n) => n.midi === midi) && this.steps[j - 1].notes.some((n) => n.midi === earlier)) {
            this._skipTo(j, time);
            this.strays = [];
            const result = this.noteOn(midi, time);
            return { ...result, type: 'found' };
          }
        }
      }
    }

    // a wrong key
    this.extra += 1;
    const open = step.notes.filter((n) => this.pending.has(n.midi));
    const nearest = open.sort((a, b) => Math.abs(a.midi - midi) - Math.abs(b.midi - midi))[0];
    if (nearest) this._mark(step, nearest.midi, WRONG);
    if (this.wait) return { type: 'wrong', midi, waiting: true };
    if (nearest) this.pending.delete(nearest.midi);
    if (this.pending.size === 0 || this.lenient) {
      const left = this.index;
      this._complete(left, time);
      this.lastWrongAdvance = left;
    }
    return { type: 'wrong', midi };
  }

  // ---- tempo
  _span(quarters) {
    // the most recent stretch of playing that covers at least `quarters`
    const last = this.index - 1;
    if (last < 1) return null;
    let first = last;
    while (first > 0 && this.steps[last].t - this.steps[first].t < quarters && this.times.has(first - 1)) first--;
    const beats = this.steps[last].t - this.steps[first].t;
    const ms = this.times.get(last) - this.times.get(first);
    return beats > 0 && ms > 0 ? { beats, ms, first, last } : null;
  }

  _hesitation(i, time) {
    if (i < 4) return;
    const usual = this._usualMsPerQuarter(i - 1);
    const beats = this.steps[i].t - this.steps[i - 1].t;
    const took = time - this.times.get(i - 1);
    if (usual && beats > 0 && took > 1.7 * usual * beats && took - usual * beats > 350) {
      this.hesitations.push(this.steps[i].bar);
    }
  }

  _usualMsPerQuarter(upTo) {
    const rates = [];
    for (let k = Math.max(1, upTo - 24); k <= upTo; k++) {
      const beats = this.steps[k].t - this.steps[k - 1].t;
      if (beats > 0 && this.times.has(k) && this.times.has(k - 1)) rates.push((this.times.get(k) - this.times.get(k - 1)) / beats);
    }
    return rates.length >= 4 ? median(rates) : null;
  }

  tempo() {
    const now = this._span(4);
    if (!now || now.beats < 2) return null;
    const bpm = 60000 * now.beats / now.ms;
    const usual = this._usualMsPerQuarter(this.index - 1);
    const own = usual ? 60000 / usual : bpm;
    const drift = bpm / own;  // against the player's own pace in this run
    return {
      bpm, own, target: this.targetBpm, ofTarget: own / this.targetBpm, drift,
      feel: drift > 1.1 ? 'rushing' : drift < 0.9 ? 'dragging' : 'steady',
    };
  }

  summary() {
    let ok = 0, wrong = 0, missed = 0;
    const bars = {};
    this.steps.slice(0, this.index).forEach((step) => {
      for (const n of step.notes) {
        const mark = this.marks.get(n.id);
        if (mark === OK) ok++;
        else if (mark === WRONG) { wrong++; bars[step.bar] = (bars[step.bar] || 0) + 1; }
        else if (mark === MISSED) { missed++; bars[step.bar] = (bars[step.bar] || 0) + 1; }
      }
    });
    for (const bar of this.hesitations) bars[bar] = (bars[bar] || 0) + 0.5;
    const notes = ok + wrong + missed;
    const usual = this._usualMsPerQuarter(this.index - 1);
    const rates = [];
    for (let k = 1; k < this.index; k++) {
      const beats = this.steps[k].t - this.steps[k - 1].t;
      if (beats > 0 && this.times.has(k) && this.times.has(k - 1)) rates.push((this.times.get(k) - this.times.get(k - 1)) / beats);
    }
    const mid = median(rates);
    const spread = mid ? median(rates.map((r) => Math.abs(r - mid))) / mid : 0;
    return {
      notes, ok, wrong, missed, extra: this.extra, bars,
      accuracy: notes ? ok / notes : 0,
      bpm: usual ? Math.round(60000 / usual) : null,
      target: this.targetBpm,
      steadiness: Math.max(0, 1 - 2 * spread),  // 1 = like a metronome
      hesitations: this.hesitations.length,
      finished: this.done,
      steps: this.index, of: this.steps.length,
    };
  }
}

// Should the app suggest the next level? Two clean, steady runs through to the end, with both
// hands: a run with one hand says nothing about the level.
export function readyForNextLevel(runs) {
  const recent = runs.filter((r) => r.finished && (r.hands ?? 'both') === 'both').slice(-2);
  return recent.length === 2 && recent.every((r) => r.accuracy >= 0.95 && r.steadiness >= 0.6 && r.bpm && r.bpm >= 0.8 * r.target);
}

// Bars that went wrong most often in the last runs, worst first.
export function troubleBars(runs, last = 5) {
  const total = {};
  for (const run of runs.slice(-last)) for (const [bar, n] of Object.entries(run.bars || {})) total[bar] = (total[bar] || 0) + n;
  return Object.entries(total).map(([bar, n]) => ({ bar: Number(bar), n })).sort((a, b) => b.n - a.n);
}
