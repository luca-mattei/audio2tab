import io
import wave

import numpy as np
import pytest

from audio2tab import tab
from audio2tab.audio import seconds
from audio2tab.pipeline import run

# Test phrase made up for this repo: E harmonic minor run, sixteenths at 120 BPM
PHRASE = [64, 66, 67, 69, 71, 72, 75, 76, 75, 72, 71, 69, 67, 66, 64, 71]
SR = 44100


@pytest.fixture
def square_wav(tmp_path):
    n = int(SR * 0.125)
    t = np.arange(n) / SR
    env = np.minimum(1, np.minimum(t / 0.004, (t[-1] - t) / 0.01))
    y = np.concatenate([np.sign(np.sin(2 * np.pi * 440 * 2 ** ((p - 69) / 12) * t)) * env
                        for p in PHRASE] + [np.zeros(SR // 2)])
    path = tmp_path / "square.wav"
    with wave.open(str(path), "wb") as w:
        w.setnchannels(1); w.setsampwidth(2); w.setframerate(SR)
        w.writeframes((y * 9000).astype("<i2").tobytes())
    return path


def test_seconds():
    assert seconds("1:15") == 75 and seconds("42.5") == 42.5


def test_fingering_keeps_pitches_and_position():
    tuning = tab.TUNINGS["standard"]
    out = tab.finger([(i, [p]) for i, p in enumerate(PHRASE)], tuning)
    assert [tuning[s] + f for _, ((s, f),) in out] == PHRASE
    frets = [f for _, ((_, f),) in out if f]
    assert max(frets) - min(frets) <= 7


def test_chord_uses_distinct_strings():
    ((_, shape),) = tab.finger([(0, [40, 47, 52])], tab.TUNINGS["standard"])
    assert len({s for s, _ in shape}) == 3


def test_out_of_range_is_folded():
    assert tab.fold(100, tab.TUNINGS["standard"], 24) == 88


def test_square_wave_end_to_end(square_wav, tmp_path):
    text, _, notes = run(square_wav, stem=None, bpm=120, midi=tmp_path / "x.mid")
    assert (tmp_path / "x.mid").stat().st_size > 0
    print(text, [n.pitch for n in notes])
    hits = sum(any(n.pitch == p and abs(n.start - i * 0.125) < 0.05 for n in notes)
               for i, p in enumerate(PHRASE))
    assert hits >= 14 and len(notes) <= 18


def test_web(square_wav):
    from audio2tab.web import create_app
    client = create_app().test_client()
    assert client.get("/").status_code == 200
    r = client.post("/tab", data={"audio": (io.BytesIO(square_wav.read_bytes()), "a.wav"),
                                  "stem": "none", "bpm": "120"})
    assert r.status_code == 200 and r.json["notes"] >= 14
