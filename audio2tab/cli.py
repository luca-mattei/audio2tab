import argparse
from pathlib import Path

from .audio import seconds
from .pipeline import run
from .tab import TUNINGS


def main():
    p = argparse.ArgumentParser(prog="audio2tab", description="Audio file -> guitar tab")
    p.add_argument("audio", nargs="?", help="mp3, wav, flac, m4a...")
    p.add_argument("--web", action="store_true", help="open the local web page instead")
    p.add_argument("--play", type=Path, metavar="TAB",
                   help="listen to a tab in the web page; add the audio file to compare, "
                        "with --start where bar 1 begins")
    p.add_argument("--octave", type=int, default=0, choices=[-1, 0, 1],
                   help="with --play: shift the sound, not the tab")
    p.add_argument("--start", type=seconds, help="e.g. 1:15")
    p.add_argument("--end", type=seconds)
    p.add_argument("--stem", default="other",
                   choices=["other", "guitar", "piano", "bass", "vocals", "none"])
    p.add_argument("--bpm", type=float, help="estimated if omitted")
    p.add_argument("--tuning", default="standard", choices=TUNINGS)
    p.add_argument("--division", type=int, default=4,
                   help="steps per beat: 4=sixteenths, 6=sextuplets, 8=thirty-seconds")
    p.add_argument("--max-fret", type=int, default=24)
    p.add_argument("--min-note-ms", type=float, default=50)
    p.add_argument("--chords", action="store_true", help="keep simultaneous notes")
    p.add_argument("-o", "--out", type=Path, default=Path("out"))
    a = p.parse_args()
    if a.web:
        from .web import serve
        return serve()
    if a.play:
        for path in (a.play, a.audio):
            if path and not Path(path).is_file():
                p.error(f"file not found: {path}")
        from .web import serve
        return serve("/play", tab_file=a.play, original=a.audio, start=a.start or 0,
                     bpm=a.bpm, octave=a.octave)
    if not a.audio:
        p.error("give an audio file, or use --web")
    a.out.mkdir(parents=True, exist_ok=True)
    base = a.out / Path(a.audio).stem
    text, bpm, notes = run(
        a.audio, a.start, a.end, None if a.stem == "none" else a.stem, a.bpm,
        a.tuning, a.chords, a.division, a.max_fret, a.min_note_ms,
        midi=f"{base}.mid")
    Path(f"{base}.tab.txt").write_text(text + "\n", encoding="utf-8")
    print(f"{text}\n\n{len(notes)} notes, {bpm:.1f} BPM -> {base}.tab.txt, {base}.mid")
