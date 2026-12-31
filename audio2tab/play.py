"""Tab text -> sound, to check a tab by ear against the original."""
import re
import tempfile
from pathlib import Path

import numpy as np

from .audio import trim
from .tab import NAMES, TUNINGS

SR = 44100
STRING = re.compile(r"\s*([A-G]#?)\s*\|(.*\|)\s*$")


def _cells(notes, width, steps):
    """Split a bar into `steps` cells of 2-3 characters: (cost, [(col, width)...]) or None.

    render() makes a cell 3 wide when it holds a two-digit fret, 2 otherwise. Hand
    edits break that rule, so other widths are allowed at a cost.
    """
    best = {0: (0, [])}  # column -> cheapest split so far
    for _ in range(steps):
        following = {}
        for col, (cost, cells) in best.items():
            natural = 3 if any(len(f) > 1 for f in notes.get(col, {}).values()) else 2
            for w in (2, 3):
                if col + w > width or any(c in notes for c in range(col + 1, col + w)):
                    continue
                option = (cost + (w != natural), cells + [(col, w)])
                if col + w not in following or option[0] < following[col + w][0]:
                    following[col + w] = option
        best = following
    return best.get(width)


def parse(text):
    """Read a tab written by render(), even corrected by hand.

    Returns (division, steps); a step is dict(pitches, line, col, width, bar).
    """
    lines, blocks, block = text.splitlines(), [], []
    for i, line in enumerate(lines + [""]):
        if STRING.match(line):
            block.append(i)
        elif block:
            blocks.append(block)
            block = []
    if not blocks:
        raise ValueError("aucune tablature trouvée")

    bars = []  # (first line, first column, width, {column: {string: fret}}, tuning)
    for block in blocks:
        labels = [STRING.match(lines[i])[1] for i in reversed(block)]
        tuning = next((t for t in TUNINGS.values() if [NAMES[p % 12] for p in t] == labels), None)
        if tuning is None:
            raise ValueError(f"ligne {block[0] + 1} : accordage inconnu ({' '.join(labels)})")
        rows = [lines[i].rstrip() for i in reversed(block)]
        pipes = [[c for c, ch in enumerate(row) if ch == "|"] for row in rows]
        if any(p != pipes[0] for p in pipes):
            raise ValueError(f"mesure {len(bars) + 1} ou {len(bars) + 2} : "
                             "les cordes n'ont pas toutes la même longueur")
        for left, right in zip(pipes[0], pipes[0][1:]):
            notes = {}
            for s, row in enumerate(rows):
                # frets go up to 36; an edit can leave two notes touching ("1112")
                for m in re.finditer(r"[12]\d|3[0-6]|\d", row[left + 1:right]):
                    notes.setdefault(m.start(), {})[s] = m[0]
            bars.append((block[0], left + 1, right - left - 1, notes, tuning))

    options = {}
    for division in (3, 4, 6, 8):
        split = [_cells(notes, width, division * 4) for _, _, width, notes, _ in bars]
        options[division] = split
    division = min(options, key=lambda d: (sum(s is None for s in options[d]),
                                           sum(s[0] for s in options[d] if s)))
    steps = []
    for n, ((line, left, _, notes, tuning), split) in enumerate(zip(bars, options[division]), 1):
        if split is None:
            raise ValueError(f"mesure {n} : rythme illisible, vérifie l'alignement des notes")
        for col, w in split[1]:
            steps.append(dict(
                pitches=sorted(tuning[s] + int(f) for s, f in notes.get(col, {}).items()),
                line=line, col=left + col, width=w, bar=n))
    return division, steps


def find_bpm(text):
    match = re.search(r"(\d+(?:[.,]\d+)?)\s*BPM", text, re.I)
    return float(match[1].replace(",", ".")) if match else None


def synth(steps, step_seconds, octave=0):
    """Plain sawtooth-like tone; each note rings until the next one."""
    y = np.zeros(int(len(steps) * step_seconds * SR) + 1)
    starts = [i for i, s in enumerate(steps) if s["pitches"]]
    for i, following in zip(starts, starts[1:] + [len(steps)]):
        a, b = int(i * step_seconds * SR), int(following * step_seconds * SR)
        t = np.arange(b - a) / SR
        env = np.exp(-1.5 * t) * np.clip(t / 0.004, 0, 1) * np.clip((t[-1] - t) / 0.008, 0, 1)
        for pitch in steps[i]["pitches"]:
            f = 440 * 2 ** ((pitch + 12 * octave - 69) / 12)
            y[a:b] += env * sum(np.sin(2 * np.pi * k * f * t) / k
                                for k in range(1, 13) if k * f < SR / 2)
    peak = np.abs(y).max()
    return y * 0.7 / peak if peak else y


def mix(text, target, bpm=None, octave=0, original=None, start=0):
    """Write a WAV: tab on the left, original on the right (silent if not given).

    `start` is where bar 1 begins in the original. Returns (bpm, steps with times).
    """
    from scipy.io import wavfile

    bpm = bpm or find_bpm(text)
    if not bpm or not 20 <= bpm <= 400:
        raise ValueError("indique le BPM (entre 20 et 400)")
    if start < 0:
        raise ValueError("le début dans l'original ne peut pas être négatif")
    division, steps = parse(text)
    step = 60 / bpm / division
    left = synth(steps, step, octave)
    right = np.zeros_like(left)
    if original:
        with tempfile.TemporaryDirectory() as tmp:
            clip = trim(original, Path(tmp) / "o.wav", start, start + len(left) / SR)
            data = wavfile.read(clip)[1].mean(axis=1)[:len(left)] / 32768
        right[:len(data)] = data
    wavfile.write(target, SR, (np.stack([left, right], 1).clip(-1, 1) * 32767).astype("<i2"))
    return bpm, [dict(s, time=i * step) for i, s in enumerate(steps)]
