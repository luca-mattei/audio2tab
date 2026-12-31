"""Audio -> notes: trim (ffmpeg), isolate (Demucs), transcribe (Basic Pitch)."""
import subprocess
import sys
from pathlib import Path

from .tab import Note


def seconds(text):
    """'3:30' or '210' -> 210.0"""
    total = 0.0
    for part in str(text).split(":"):
        total = total * 60 + float(part)
    return total


def trim(source, target, start=None, end=None):
    cmd = ["ffmpeg", "-y", "-loglevel", "error"]
    if start is not None:
        cmd += ["-ss", str(start)]
    cmd += ["-i", str(source)]
    if end is not None:
        length = end - (start or 0)
        if length <= 0:
            raise ValueError("end must be after start")
        cmd += ["-t", str(length)]
    subprocess.run(cmd + ["-ac", "2", "-ar", "44100", str(target)], check=True)
    return Path(target)


def isolate(source, workdir, stem="other"):
    """Synth leads land in 'other'; 'guitar' and 'piano' need the 6-stem model."""
    model = "htdemucs_6s" if stem in ("guitar", "piano") else "htdemucs"
    subprocess.run(
        [sys.executable, "-m", "demucs", "-n", model, "--two-stems", stem,
         "-o", str(workdir), str(source)], check=True)
    return Path(workdir) / model / Path(source).stem / f"{stem}.wav"


def transcribe(source, min_note_ms=50, onset=0.5, frame=0.3):
    """min_note_ms is far below Basic Pitch's default so fast runs survive."""
    import basic_pitch
    from basic_pitch.inference import predict

    model = Path(basic_pitch.__file__).parent / "saved_models/icassp_2022/nmp.onnx"
    _, _, events = predict(
        str(source), model, onset_threshold=onset, frame_threshold=frame,
        minimum_note_length=min_note_ms)
    return sorted((Note(float(s), float(e), int(p), float(a))
                   for s, e, p, a, _ in events), key=lambda n: n.start)


def estimate_bpm(source):
    import librosa
    import numpy as np

    y, sr = librosa.load(str(source), sr=22050)
    return float(np.atleast_1d(librosa.beat.beat_track(y=y, sr=sr)[0])[0]) or 120.0


def write_midi(notes, target, bpm):
    import pretty_midi

    midi = pretty_midi.PrettyMIDI(initial_tempo=bpm)
    guitar = pretty_midi.Instrument(program=30, name="Lead")
    for n in notes:
        guitar.notes.append(pretty_midi.Note(
            int(min(127, max(1, n.velocity * 127))), n.pitch, n.start, n.end))
    midi.instruments.append(guitar)
    midi.write(str(target))
