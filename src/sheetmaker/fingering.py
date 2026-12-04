"""Fingerings: which finger plays each note, and where the number is worth printing.

Each hand is fingered on its own by finding the cheapest path through all finger choices
(dynamic programming). The costs follow Parncutt et al. (1997), "An ergonomic model of keyboard
fingering", weighted for a reader who wants to stay in a five-finger position: one finger per
staff step is free, stretches, thumb crossings and jumps cost, and so do thumb and little finger
on black keys. The left hand is the right hand mirrored.

A number is printed only where the reader cannot derive it: at the start, after a rest, when the
hand moves or stretches, and at the first note of every fourth bar as a reminder.
"""
from __future__ import annotations

from fractions import Fraction as F
from itertools import combinations

from .model import Song

RH, LH = 1, -1
# semitones from the lower-numbered to the higher-numbered finger:
# (smallest possible, smallest comfortable, relaxed from, relaxed to, largest comfortable, largest possible)
SPAN = {
    (1, 2): (-5, -3, 1, 5, 8, 10), (1, 3): (-4, -2, 3, 7, 10, 12), (1, 4): (-3, -1, 5, 9, 12, 14),
    (1, 5): (-1, 1, 7, 10, 13, 15), (2, 3): (1, 1, 1, 2, 3, 5), (2, 4): (1, 1, 3, 4, 5, 7),
    (2, 5): (2, 2, 5, 6, 8, 10), (3, 4): (1, 1, 1, 2, 2, 4), (3, 5): (1, 1, 3, 4, 5, 7),
    (4, 5): (1, 1, 1, 2, 3, 5),
}
BLACK = {1, 3, 6, 8, 10}
HOP = 8  # lifting the hand to a new place
REMIND_EVERY = 4  # bars
IMPOSSIBLE = 60.0


def _pair(a: int, xa: int, b: int, xb: int, together: bool) -> float:
    """Cost of finger a on key xa and finger b on key xb (keys mirrored for the left hand)."""
    if a == b:
        if xa == xb and not together:
            return 0.0
        return IMPOSSIBLE if together else HOP
    (lo, xlo), (hi, xhi) = sorted(((a, xa), (b, xb)))
    span = xhi - xlo
    least, snug, rel_from, rel_to, wide, most = SPAN[(lo, hi)]
    if together and span <= 0:
        return IMPOSSIBLE
    if not least <= span <= most:
        return IMPOSSIBLE if together else HOP
    stretch = 2.0 * (max(0, snug - span) + max(0, span - wide))
    if span < 0:
        return stretch + 2  # thumb under / finger over
    weight = 1 if lo == 1 else 2
    return stretch + weight * (max(0, rel_from - span) + max(0, span - rel_to))


def _own(fingers: tuple, pitches: tuple, xs: tuple) -> float:
    """Cost of one note or chord by itself."""
    cost = 0.0
    for f, p in zip(fingers, pitches):
        if f == 4:
            cost += 0.2
        if p.pc in BLACK:
            cost += 3.0 if f == 1 else 0.5 if f == 5 else 0.0
    for (fa, xa), (fb, xb) in combinations(zip(fingers, xs), 2):
        cost += 3 * _pair(fa, xa, fb, xb, True)  # a chord takes its natural shape first
    return cost


def _position(fingers: tuple, pitches: tuple, hand: int) -> set:
    """Where the hand sits: the staff step under finger 0. One value means a five-finger position."""
    return {hand * (p.octave * 7 + p.step) - f for f, p in zip(fingers, pitches)}


def assign(events: list, hand: int) -> list[tuple]:
    """Fingers for every event, in the order of its pitches (low to high)."""
    if not events:
        return []
    layers = []
    for onset, dur, pitches in events:
        xs = tuple(hand * p.midi for p in pitches)
        choices = []
        for combo in combinations(range(1, 6), len(pitches)):
            fingers = combo if hand == RH else tuple(reversed(combo))
            place = _position(fingers, pitches, hand)
            shape = 0.5 * (len(place) > 1)  # prefer one finger per staff step (a fifth is 1-5)
            choices.append((fingers, xs, _own(fingers, pitches, xs) + shape, place))
        layers.append(choices)

    def step(prev, cur, rested: bool) -> float:
        (fa, xa, _, pa), (fb, xb, _, pb) = prev, cur
        top = (-1, 0) if hand == RH else (0, -1)  # the outer voice leads; the other end of a chord counts half
        cost = _pair(fa[top[0]], xa[top[0]], fb[top[0]], xb[top[0]], False)
        if len(fa) > 1 or len(fb) > 1:
            cost += 0.5 * _pair(fa[top[1]], xa[top[1]], fb[top[1]], xb[top[1]], False)
        if pa != pb:
            cost += 1.5  # the hand leaves its position
        if len(fa) > 1 and len(fb) > 1:
            cost = min(cost, 2.0)  # from chord to chord the hand re-forms anyway
        return min(cost, 2.0) * 0.5 if rested else cost

    best = [(c[2], None) for c in layers[0]]
    trail = [best]
    for i in range(1, len(layers)):
        rested = events[i][0] - (events[i - 1][0] + events[i - 1][1]) >= 1
        row = []
        for cur in layers[i]:
            cost, back = min((best[k][0] + step(prev, cur, rested), k) for k, prev in enumerate(layers[i - 1]))
            row.append((cost + cur[2], back))
        trail.append(row)
        best = row
    k = min(range(len(best)), key=lambda j: best[j][0])
    out = []
    for i in range(len(layers) - 1, -1, -1):
        out.append(layers[i][k][0])
        k = trail[i][k][1]
    return out[::-1]


def marks(song: Song, events: list, hand: int) -> dict[F, str]:
    """LilyPond fingering suffix per onset, only for the notes where a number helps."""
    fingers = assign(events, hand)
    out: dict[F, str] = {}
    place = None
    reminded = None
    for i, ((onset, dur, pitches), fs) in enumerate(zip(events, fingers)):
        here = _position(fs, pitches, hand)
        bar = song.bar_at(onset)
        due = bar.number % REMIND_EVERY == 1 and reminded != bar.number
        rested = i > 0 and onset - (events[i - 1][0] + events[i - 1][1]) >= 1
        if i == 0 or rested or due or len(here) > 1 or here != place:
            # stacked like the notes: outermost number furthest from the staff
            out[onset] = "".join(f"^{f}" for f in fs) if hand == RH else "".join(f"_{f}" for f in reversed(fs))
            if due:
                reminded = bar.number
        place = here if len(here) == 1 else None
    return out
