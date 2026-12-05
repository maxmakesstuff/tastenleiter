// Listening through the microphone. Pure signal processing, no browser APIs, so it can be tested
// on recordings: find the moments a key is struck, and tell which of the notes the score expects
// next explain the sound that was added at that moment.
//
// A piano through a laptop microphone cannot be transcribed note by note with any reliability, but
// the score says what should come, and checking "was that the expected note?" is much easier.

const LOW_HZ = 60, HIGH_HZ = 5000;
const HARMONICS = 8;

function fft(re, im) {
  const n = re.length;
  for (let i = 1, j = 0; i < n; i++) {
    let bit = n >> 1;
    for (; j & bit; bit >>= 1) j ^= bit;
    j ^= bit;
    if (i < j) { let t = re[i]; re[i] = re[j]; re[j] = t; t = im[i]; im[i] = im[j]; im[j] = t; }
  }
  for (let len = 2; len <= n; len <<= 1) {
    const ang = -2 * Math.PI / len, wr = Math.cos(ang), wi = Math.sin(ang);
    for (let i = 0; i < n; i += len) {
      let cr = 1, ci = 0;
      for (let k = 0; k < len / 2; k++) {
        const a = i + k, b = a + len / 2;
        const xr = re[b] * cr - im[b] * ci, xi = re[b] * ci + im[b] * cr;
        re[b] = re[a] - xr; im[b] = im[a] - xi; re[a] += xr; im[a] += xi;
        const nr = cr * wr - ci * wi; ci = cr * wi + ci * wr; cr = nr;
      }
    }
  }
}

export const hz = (midi) => 440 * 2 ** ((midi - 69) / 12);

export class Ears {
  constructor(sampleRate, { size = 4096, hop = 1024 } = {}) {
    this.rate = sampleRate; this.size = size; this.hop = hop;
    this.window = Float32Array.from({ length: size }, (_, i) => 0.5 - 0.5 * Math.cos(2 * Math.PI * i / (size - 1)));
    this.buffer = new Float32Array(size);
    this.filled = 0;
    this.samples = 0;       // samples consumed so far
    this.frames = [];       // recent magnitude spectra, newest last
    this.linear = [];       // the same spectra, not compressed
    this.flux = [];         // matching onset strengths
    this.lastOnset = -1e9;
    this.floor = null;
    this.lo = Math.floor(LOW_HZ * size / sampleRate);
    this.hi = Math.ceil(HIGH_HZ * size / sampleRate);
    this.level = 0;         // running loudness, for the input meter
    this.loudest = 0;       // loudest level heard lately
  }

  // Feed audio; returns one frame per hop: { time (ms), power (sound added over the last 70 ms,
  // per frequency), total (its sum), loud (all sound now), strength, strike (a clear attack) }
  push(samples) {
    const found = [];
    let at = 0;
    while (at < samples.length) {
      const take = Math.min(samples.length - at, this.size - this.filled);
      this.buffer.set(samples.subarray(at, at + take), this.filled);
      this.filled += take; at += take; this.samples += take;
      if (this.filled === this.size) {
        found.push(this._frame());
        this.buffer.copyWithin(0, this.hop);
        this.filled = this.size - this.hop;
      }
    }
    return found;
  }

  _frame() {
    const n = this.size, re = new Float32Array(n), im = new Float32Array(n);
    let energy = 0;
    for (let i = 0; i < n; i++) { re[i] = this.buffer[i] * this.window[i]; energy += this.buffer[i] * this.buffer[i]; }
    this.level = Math.sqrt(energy / n);
    // the loudest the piano has been lately; it fades over a few minutes
    this.loudest = Math.max(this.level, this.loudest * 0.9999);

    fft(re, im);
    const mag = new Float32Array(this.hi + 2), lin = new Float32Array(this.hi + 2);
    const phase = new Float32Array(this.hi + 2);
    // steady background (room noise, hum) is tracked per frequency and taken off first
    if (!this.floor) this.floor = new Float32Array(this.hi + 2).fill(Infinity);
    let loud = 0;
    for (let k = this.lo; k <= this.hi; k++) {
      const v = Math.hypot(re[k], im[k]);
      phase[k] = Math.atan2(im[k], re[k]);
      this.floor[k] = Math.min(v, this.floor[k] * 1.01 + 1e-7);
      lin[k] = Math.max(0, v - 2 * this.floor[k]);
      mag[k] = Math.log1p(40 * lin[k]);
      loud += lin[k] * lin[k];
    }
    this.phaseBefore = this.phase; this.phase = phase;
    const prev = this.frames[this.frames.length - 1];
    let rise = 0, sum = 1e-9;
    if (prev) for (let k = this.lo; k <= this.hi; k++) { const d = mag[k] - prev[k]; if (d > 0) rise += d; sum += mag[k]; }
    this.frames.push(mag); this.linear.push(lin); this.flux.push(prev ? rise / sum : 0);
    if (this.frames.length > 12) { this.frames.shift(); this.linear.shift(); this.flux.shift(); }

    const m = this.linear.length;
    const before = this.linear[Math.max(0, m - 4)];
    const power = new Float32Array(lin.length);
    let total = 0;
    for (let k = this.lo; k <= this.hi; k++) { const d = lin[k] - before[k]; if (d > 0) { power[k] = d * d; total += d * d; } }
    const time = 1000 * (this.samples - this.size / 2) / this.rate;
    // a clear attack: the onset strength two frames ago was a peak well above its surroundings
    let strike = false, strength = 0;
    const f = this.flux;
    if (m >= 8) {
      const c = m - 3;
      strength = f[c];
      const around = [f[c - 4], f[c - 3], f[c - 2], f[c + 2]].sort((a, b) => a - b)[1];
      strike = strength >= 0.045 && strength >= 2.2 * around + 0.01 && strength >= f[c - 1] && strength >= f[c + 1]
        && time - this.lastOnset > 70 && this.level > 0.0015;
      if (strike) this.lastOnset = time;
    }
    return { time, power, total, loud, strength, strike };
  }

  // Power of the added sound close to one frequency, and how many bins that covers.
  _near(power, freq) {
    const centre = freq * this.size / this.rate;
    const reach = Math.max(1, centre * 0.025);
    const from = Math.max(this.lo, Math.round(centre - reach)), to = Math.min(this.hi, Math.round(centre + reach));
    let sum = 0;
    for (let k = from; k <= to; k++) sum += power[k];
    return [sum, Math.max(0, to - from + 1)];
  }

  // How much of the added sound do the harmonics of this note account for (0..1)?
  // Corrected for chance: the harmonics of a low note lie so close together that they would
  // "explain" a good part of any sound.
  explains(strike, midi, needFundamental = false) {
    const f0 = hz(midi);
    let comb = 0, odd = 0, bins = 0, first = 0;
    for (let h = 1; h <= HARMONICS; h++) {
      const f = f0 * h;
      if (f > HIGH_HZ) break;
      if (f < LOW_HZ) continue;
      const [v, n] = this._near(strike.power, f);
      comb += v; bins += n;
      if (h % 2) odd += v;
      if (h === 1) first = v;
    }
    if (!comb || !strike.total) return 0;
    if (needFundamental && first < 0.1 * comb) return 0;
    // a note an octave higher lights up only every second harmonic of this one
    if (odd < 0.12 * comb) return 0;
    const chance = bins / (this.hi - this.lo + 1);
    return Math.max(0, (comb / strike.total - chance) / (1 - chance));
  }

  // The exact frequency sounding in one bin, from how far its phase turned since the last frame.
  _exact(k) {
    if (!this.phaseBefore) return k * this.rate / this.size;
    const expected = 2 * Math.PI * k * this.hop / this.size;
    let d = this.phase[k] - this.phaseBefore[k] - expected;
    d -= 2 * Math.PI * Math.round(d / (2 * Math.PI));
    return (k + d * this.size / (2 * Math.PI * this.hop)) * this.rate / this.size;
  }

  // How far off pitch (in cents) is this note in what sounds now? A piano is in tune and stays
  // there; a voice is somewhere between the keys and glides. Measured on the first three harmonics
  // above `from` Hz: below that the bins are too wide to tell a quarter tone, so a low note is
  // judged by its overtones.
  offPitch(midi, from = 280, harmonics = 3) {
    const lin = this.linear[this.linear.length - 1];
    const f0 = hz(midi);
    let sum = 0, weight = 0, used = 0;
    for (let h = Math.max(1, Math.ceil(from / f0)); used < harmonics; h++) {
      const f = f0 * h;
      if (f > HIGH_HZ) break;
      used++;
      const centre = f * this.size / this.rate;
      const reach = Math.max(1, centre * 0.025);
      let best = -1, top = 0;
      for (let k = Math.max(this.lo, Math.round(centre - reach)); k <= Math.min(this.hi, Math.round(centre + reach)); k++) if (lin[k] > top) { top = lin[k]; best = k; }
      if (best < 0) continue;
      const cents = 1200 * Math.log2(this._exact(best) / f);
      sum += top * Math.abs(cents); weight += top;
    }
    return weight ? sum / weight : 99;
  }

  // How loud the lowest harmonics of this note are right now.
  sounding(midi, harmonics = 3) {
    const lin = this.linear[this.linear.length - 1];
    let sum = 0;
    for (let h = 1; h <= harmonics; h++) {
      const f = hz(midi) * h;
      if (f < LOW_HZ || f > HIGH_HZ) continue;
      const centre = f * this.size / this.rate, reach = Math.max(1, centre * 0.025);
      let top = 0;
      for (let k = Math.max(this.lo, Math.round(centre - reach)); k <= Math.min(this.hi, Math.round(centre + reach)); k++) top = Math.max(top, lin[k]);
      sum += top;
    }
    return sum;
  }

  // Best guess for an unexpected note.
  identify(strike, low = 36, high = 96) {
    let best = { midi: null, share: 0 };
    for (let midi = low; midi <= high; midi++) {
      const share = this.explains(strike, midi, true);
      if (share > best.share) best = { midi, share };
    }
    return best;
  }
}

const RELATED = new Set([12, 19, 24, 28]);  // intervals a single piano note can be mistaken for

// Joins the ears to a follower. Every frame it asks: does the sound that was just added belong to
// a note the score expects now (or within the next two steps)? Unexpected sounds are only called
// wrong notes when they are unmistakable.
export class MicFollower {
  constructor(follower, ears, { expect = 0.4, ahead = 0.6, unknown = 0.6, settle = 3, inTune = 45, inTuneWrong = 30, keep = 0.3, fastest = 0.25, aboveRoom = 2.5 } = {}) {
    this.follower = follower; this.ears = ears;
    this.expect = expect; this.ahead = ahead; this.unknown = unknown;
    this.settle = settle; this.inTune = inTune; this.inTuneWrong = inTuneWrong;  // frames, cents, cents
    this.aboveRoom = aboveRoom;  // how far above the room's own noise a sound must be
    this.fastest = fastest;  // the shortest a written gap may be played, as a share of its written length
    this.keep = keep;  // share of its loudness the note must keep while it settles
    this.held = null;
    this.room = Infinity;  // the level of the room without the piano
    this.strengths = [];   // how hard the recent recognised notes were struck
    this.attacks = [];     // how much sound they added
    this.lastHit = -1e9;   // ms
    this.lastMidi = new Set();
    this.armed = true;     // edge trigger: a note has to stop "arriving" before the same one counts again
    this.aheadSeen = 0;
  }

  feed(samples) {
    const out = [];
    for (const frame of this.ears.push(samples)) out.push(...this.hear(frame));
    return out;
  }

  _accept(result, frame, midis) {
    this.lastHit = frame.time;
    this.lastMidi = new Set(midis);
    this.armed = false;
    this.aheadSeen = 0;
    if (frame.strength) { this.strengths.push(frame.strength); if (this.strengths.length > 9) this.strengths.shift(); }
    this.attacks.push(frame.total); if (this.attacks.length > 9) this.attacks.shift();
    return [result];
  }

  // A note is only believed once it has rung in tune for a moment (three frames, 70 ms): a piano
  // sits on its pitch and keeps sounding, a voice is somewhere between the keys, glides and
  // breaks off. `then` is what happens if it holds.
  _hold(midi, frame, limit, then) {
    this.held = { midi, frame, limit, then, off: 0, frames: 0, loud: this.ears.sounding(midi), least: Infinity };
    return [];
  }

  _settle() {
    const h = this.held;
    h.off = Math.max(h.off, this.ears.offPitch(h.midi));
    const now = this.ears.sounding(h.midi);
    h.loud = Math.max(h.loud, now); h.least = Math.min(h.least, now);
    if (++h.frames < this.settle) return [];
    this.held = null;
    if (h.off > h.limit || h.least < this.keep * h.loud) { this.armed = true; this.aheadSeen = 0; return []; }
    return h.then();
  }

  // Nobody plays several times faster than written. A step that would come sooner than that after
  // the one before is not a new note: it is the last one still ringing (the overtones of a held
  // low note are the pitches of other keys).
  _tooSoon(j, time) {
    const f = this.follower;
    if (f.index === 0 || !f.times.has(f.index - 1)) return false;
    const quarters = f.steps[j].t - f.steps[f.index - 1].t;
    return time - f.times.get(f.index - 1) < this.fastest * quarters * 60000 / f.targetBpm;
  }

  hear(frame) {
    const f = this.follower;
    if (f.done) return [];
    if (this.held) return this._settle();
    // a quiet room is not a piano: nothing counts below a whisper, or far below the piano's own loudness
    // ... or close to the room's own noise. That is measured while waiting for the first note (it
    // creeps up, so a hum is learnt in seconds); once music sounds it can only be corrected downwards.
    this.room = Math.min(this.ears.level, this.lastHit < 0 ? this.room * 1.003 + 1e-6 : this.room);
    if (this.ears.level < Math.max(0.0015, 0.03 * this.ears.loudest, this.aboveRoom * this.room)) { this.armed = true; return []; }
    // is anything arriving at all? Measured against everything sounding, or against how much the recent notes added when they were struck
    const recent = [...this.attacks].sort((x, y) => x - y)[Math.floor(this.attacks.length / 2)] ?? 0;
    const arriving = frame.loud > 1e-7 && (frame.total > 0.1 * frame.loud || (recent > 0 && frame.total > 0.25 * recent));
    if (!arriving) { this.armed = true; return []; }
    const since = frame.time - this.lastHit;
    const score = (midi) => this.ears.explains(frame, midi);

    const open = [...f.pending].map((midi) => ({ midi, share: score(midi) })).sort((a, b) => b.share - a.share);
    if (open.length && open[0].share >= this.expect) {
      // the same key again needs a fresh attack; a different key only a short pause
      if (this._tooSoon(f.index, frame.time)) return [];
      const repeat = this.lastMidi.has(open[0].midi);
      if (since < (repeat ? 140 : 100) || (repeat && !this.armed)) return [];
      // still the attack of the step before? Its notes share harmonics with many others.
      if (since < 220 && [...this.lastMidi].some((midi) => score(midi) >= open[0].share)) return [];
      const heard = open.filter((o) => o.share >= Math.max(0.25, 0.5 * open[0].share));
      const step = f.steps[f.index];
      return this._hold(heard[0].midi, frame, this.inTune, () => {
        for (const o of heard.slice(1)) f._mark(step, o.midi, 'ok');
        return this._accept(f.noteOn(heard[0].midi, frame.time), frame, step.notes.map((n) => n.midi));
      });
    }
    if (open.length && open[0].share < 0.15) this.armed = true;

    // the player is further on than we thought (a soft note went unheard): two frames in a row must agree
    // How far on may they be? Two steps always; more when, at the pace played so far, the time
    // for those steps has already passed (low left-hand notes between two tune notes go unheard).
    let reach = Math.min(f.index + 2, f.steps.length - 1);
    if (f.index > 0 && f.times.has(f.index - 1)) {
      const pace = f._usualMsPerQuarter(f.index - 1) ?? 60000 / f.targetBpm;
      const from = f.steps[f.index - 1].t, at = f.times.get(f.index - 1);
      const limit = Math.min(f.index + 8, f.steps.length - 1);
      while (reach < limit && at + (f.steps[reach + 1].t - from) * pace <= frame.time + 0.35 * pace) reach++;
    }
    if (!f.wait && since > 220) {
      for (let j = f.index + 1; j <= reach; j++) {
        const best = f.steps[j].notes.map((n) => ({ midi: n.midi, share: this.ears.explains(frame, n.midi, true) }))
          .sort((a, b) => b.share - a.share)[0];
        if (best && best.share >= this.ahead && !this.lastMidi.has(best.midi) && !this._tooSoon(j, frame.time)) {
          if (++this.aheadSeen < 2) return [];
          return this._hold(best.midi, frame, this.inTune, () => {
            const notes = f.steps[j].notes.map((n) => n.midi);
            f._skipTo(j, frame.time);
            return this._accept(f.noteOn(best.midi, frame.time), frame, notes);
          });
        }
      }
    }
    this.aheadSeen = 0;

    // a wrong note: only on a clear attack, about as hard as the notes before, clearly one pitch,
    // in the range where a laptop microphone hears fundamentals, and not an echo of what was just played
    if (!frame.strike || since < 120) return [];
    const usual = [...this.strengths].sort((x, y) => x - y)[Math.floor(this.strengths.length / 2)] ?? 0.3;
    if (frame.strength < 0.7 * usual) return [];
    const guess = this.ears.identify(frame, 52, 96);
    if (guess.midi === null || guess.share < this.unknown) return [];
    // not a wrong note if it is one the score has close by: then the place is off, not the player
    const nearby = f.steps.slice(Math.max(0, f.index - 2), reach + 1).flatMap((st) => st.notes.map((n) => n.midi));
    if (nearby.includes(guess.midi)) return [];
    const expected = [...f.pending, ...this.lastMidi];
    if (expected.some((midi) => midi === guess.midi || RELATED.has(Math.abs(midi - guess.midi)))) return [];
    return this._hold(guess.midi, frame, this.inTuneWrong, () => {
      this.lastHit = frame.time;
      return [f.noteOn(guess.midi, frame.time)];
    });
  }
}
