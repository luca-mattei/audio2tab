import io
import wave

import numpy as np
import pytest

from audio2tab import play, tab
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


@pytest.mark.parametrize("division", [3, 4, 6, 8])
@pytest.mark.parametrize("tuning", tab.TUNINGS)
def test_parse_reads_back_render(tuning, division):
    strings = tab.TUNINGS[tuning]
    events = [(i * 2, [p]) for i, p in enumerate(PHRASE * 3)] + [(100, [52, 59, 64])]
    found, steps = play.parse(tab.render(tab.finger(events, strings), strings, division))
    assert found == division
    assert [(i, s["pitches"]) for i, s in enumerate(steps) if s["pitches"]] == events


def test_parse_accepts_hand_edits():
    strings = tab.TUNINGS["standard"]
    text = tab.render([(0, ((5, 9),)), (1, ((5, 12),)), (2, ((4, 9),))], strings)
    edited = text.replace("E|9-12-", "E|1112-").replace("B|-----9-", "B|-----8-")
    assert edited != text
    assert [s["pitches"] for s in play.parse(edited)[1][:3]] == [[75], [76], [67]]
    with pytest.raises(ValueError, match="longueur"):
        play.parse(text.replace("E|9-", "E|9--", 1))
    with pytest.raises(ValueError):
        play.parse("pas une tab")


def test_played_tab_is_transcribed_back(square_wav, tmp_path):
    from scipy.io import wavfile
    strings = tab.TUNINGS["standard"]
    text = tab.render(tab.finger([(i, [p]) for i, p in enumerate(PHRASE)], strings), strings)
    _, steps = play.mix(text, tmp_path / "mix.wav", bpm=120, original=square_wav)
    rate, data = wavfile.read(tmp_path / "mix.wav")
    assert np.abs(data[:, 1]).max() > 1000  # original on the right
    wavfile.write(tmp_path / "left.wav", rate, data[:, 0])
    _, _, notes = run(tmp_path / "left.wav", stem=None, bpm=120)
    hits = sum(any(n.pitch == s["pitches"][0] and abs(n.start - s["time"]) < 0.05 for n in notes)
               for s in steps if s["pitches"])
    assert hits >= 14


def test_player_page(square_wav, tmp_path):
    from audio2tab.web import create_app
    path = tmp_path / "a.tab.txt"
    path.write_text("120 BPM\n" + tab.render([(0, ((5, 3),))], tab.TUNINGS["standard"]))
    client = create_app(tab_file=path, original=square_wav).test_client()
    assert client.get("/play").status_code == 200
    text = client.get("/play/initial").json["tab"]
    r = client.post("/play/render", data={"tab": text})
    assert r.status_code == 200 and r.json["notes"] == 1 and r.json["bpm"] == 120
    assert not r.json["original"]  # another tab must not be compared with the prefilled audio
    assert client.post("/play/render", data={"tab": text, "preset": "1"}).json["original"]
    assert client.post("/play/render", data={"tab": "rien", "bpm": "120"}).status_code == 400
