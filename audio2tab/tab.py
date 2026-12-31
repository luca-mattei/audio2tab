"""Notes -> guitar tablature: fingering optimisation and ASCII rendering."""
from dataclasses import dataclass
from itertools import product

# MIDI pitches, low string first
TUNINGS = {
    "standard": [40, 45, 50, 55, 59, 64],
    "eb": [39, 44, 49, 54, 58, 63],
    "drop-d": [38, 45, 50, 55, 59, 64],
    "d": [38, 43, 48, 53, 57, 62],
    "drop-c": [36, 43, 48, 53, 57, 62],
    "7": [35, 40, 45, 50, 55, 59, 64],
}
NAMES = ["C", "C#", "D", "D#", "E", "F", "F#", "G", "G#", "A", "A#", "B"]


@dataclass(frozen=True)
class Note:
    start: float
    end: float
    pitch: int
    velocity: float = 1.0


def lead_line(notes, overlap=0.5):
    """Keep one note at a time: louder notes win, higher ones on near ties."""
    kept = []
    for n in sorted(notes, key=lambda n: (-round(n.velocity, 1), -n.pitch)):
        clash = any(
            min(n.end, k.end) - max(n.start, k.start)
            > overlap * min(n.end - n.start, k.end - k.start)
            for k in kept
        )
        if not clash:
            kept.append(n)
    return sorted(kept, key=lambda n: n.start)


def quantize(notes, bpm, division=4):
    """Group notes by grid step (division=4 means sixteenth notes)."""
    step = 60 / bpm / division
    origin = min((n.start for n in notes), default=0)
    grid = {}
    for n in notes:
        grid.setdefault(round((n.start - origin) / step), set()).add(n.pitch)
    return [(i, sorted(grid[i])) for i in sorted(grid)]


def fold(pitch, tuning, max_fret):
    """Move a pitch by octaves until the guitar can play it."""
    while pitch < tuning[0]:
        pitch += 12
    while pitch > tuning[-1] + max_fret:
        pitch -= 12
    return pitch


def shapes(pitches, tuning, max_fret, span=4):
    """Every playable ((string, fret), ...) for simultaneous pitches."""
    pitches = sorted({fold(p, tuning, max_fret) for p in pitches})[-len(tuning):]
    while pitches:
        options = [
            [(s, p - t) for s, t in enumerate(tuning) if 0 <= p - t <= max_fret]
            for p in pitches
        ]
        found = []
        for shape in product(*options):
            fretted = [f for _, f in shape if f]
            if len({s for s, _ in shape}) == len(shape) and (
                not fretted or max(fretted) - min(fretted) <= span
            ):
                found.append(shape)
        if found:
            return found
        pitches = pitches[1:]  # unplayable chord: drop the lowest note
    return []


def finger(events, tuning, max_fret=24):
    """Viterbi search over (shape, hand position) for the least hand movement.

    Position p covers frets p..p+3 at no cost, p+4 with a small stretch.
    """
    def positions(shape):
        fretted = [f for _, f in shape if f]
        if not fretted:
            return [(p, 0.3) for p in range(1, max_fret + 1)]
        low, high = min(fretted), max(fretted)
        return [(p, 0.5 if high == p + 4 else 0)
                for p in range(max(1, high - 4), low + 1)]

    layers = []  # one dict per event: state -> (cost, previous state)
    for _, pitches in events:
        layer = {}
        for shape in shapes(pitches, tuning, max_fret):
            for pos, stretch in positions(shape):
                own = stretch + 0.02 * pos
                if not layers:
                    layer[shape, pos] = (own, None)
                    continue
                layer[shape, pos] = min(
                    ((cost + own + (1 + abs(pos - q) if pos != q else 0)
                      + 0.2 * abs(shape[-1][0] - prev[-1][0]), (prev, q))
                     for (prev, q), (cost, _) in layers[-1].items()),
                    key=lambda c: c[0])
        layers.append(layer)
    if not layers:
        return []
    state = min(layers[-1], key=lambda s: layers[-1][s][0])
    path = []
    for layer in reversed(layers):
        path.append(state[0])
        state = layer[state][1]
    return [(step, shape) for (step, _), shape in zip(events, reversed(path))]


def render(fingered, tuning, division=4, beats=4, bars_per_line=2):
    """ASCII tab, one column per grid step."""
    if not fingered:
        return "(no notes found)"
    cells = {step: dict(shape) for step, shape in fingered}
    per_bar = division * beats
    bars = max(cells) // per_bar + 1
    labels = [NAMES[p % 12] for p in tuning]
    pad = max(map(len, labels))
    blocks = []
    for first in range(0, bars, bars_per_line):
        lines = [labels[s].ljust(pad) + "|" for s in range(len(tuning))]
        for bar in range(first, min(first + bars_per_line, bars)):
            for step in range(bar * per_bar, (bar + 1) * per_bar):
                cell = cells.get(step, {})
                width = max([2] + [len(str(f)) + 1 for f in cell.values()])
                for s in range(len(tuning)):
                    lines[s] += str(cell.get(s, "")).ljust(width, "-")
            lines = [line + "|" for line in lines]
        blocks.append(f"[{first + 1}]\n" + "\n".join(reversed(lines)))
    return "\n\n".join(blocks)
