import tempfile
from pathlib import Path

from . import audio, tab


def run(source, start=None, end=None, stem="other", bpm=None, tuning="standard",
        chords=False, division=4, max_fret=24, min_note_ms=50, midi=None):
    """Returns (tab_text, bpm, notes). stem=None skips source separation."""
    strings = tab.TUNINGS[tuning]
    with tempfile.TemporaryDirectory() as tmp:
        clip = audio.trim(source, Path(tmp) / "clip.wav", start, end)
        bpm = bpm or audio.estimate_bpm(clip)  # full mix: drums help
        lead = audio.isolate(clip, tmp, stem) if stem else clip
        notes = audio.transcribe(lead, min_note_ms)
    if not chords:
        notes = tab.lead_line(notes)
    if midi:
        audio.write_midi(notes, midi, bpm)
    fingered = tab.finger(tab.quantize(notes, bpm, division), strings, max_fret)
    return tab.render(fingered, strings, division), bpm, notes
