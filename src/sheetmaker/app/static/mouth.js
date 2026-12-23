// When does an open mouth mean "next line"? Pure logic, tested with node.
// Fed with the opening of the mouth (a share of the height of the face, -1 = no face) and the time in ms.
export class MouthSwitch {
  constructor({ wide = 0.07, hold = 170, rest = 140 } = {}) {
    this.wide = wide;   // how much wider than at rest counts as open
    this.hold = hold;   // it has to stay open this long: a word or a breath is over sooner
    this.rest = rest;   // and closed this long before the next one counts
    this.closed = null; // what this face looks like with the mouth shut
    this.since = null; this.shutSince = null; this.armed = true;
  }

  // 0 = shut, 1 = counts as open
  level(open) { return open < 0 || this.closed === null ? 0 : Math.max(0, (open - this.closed) / this.wide); }

  push(open, now) {
    if (open < 0) { this.since = null; this.shutSince = null; return false; }
    if (this.closed === null) this.closed = Math.min(open, 0.05);
    const level = this.level(open);
    if (level < 0.5) this.closed += (open - this.closed) * (open < this.closed ? 0.3 : 0.03);
    if (level >= 1) {
      this.shutSince = null;
      this.since ??= now;
      if (this.armed && now - this.since >= this.hold) { this.armed = false; return true; }
      return false;
    }
    this.since = null;
    if (level < 0.6) {
      this.shutSince ??= now;
      if (now - this.shutSince >= this.rest) this.armed = true;
    } else this.shutSince = null;
    return false;
  }
}
