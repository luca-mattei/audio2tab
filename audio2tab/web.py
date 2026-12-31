"""Local web page: drop a file, get the tab."""
import base64
import tempfile
from pathlib import Path

from .audio import seconds
from .pipeline import run
from .play import mix
from .tab import TUNINGS

PLAYER = Path(__file__).with_name("player.html")
PAGE = """<!doctype html><html lang="fr"><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1"><title>audio2tab</title>
<style>
body{font:16px system-ui;max-width:960px;margin:auto;padding:24px 16px;background:#141414;color:#eee}
form{display:grid;grid-template-columns:repeat(auto-fit,minmax(150px,1fr));gap:12px}
label{display:grid;gap:4px;font-size:14px;color:#bbb}
input,select,button{font:inherit;padding:10px;border-radius:6px;border:1px solid #555;background:#222;color:#eee;min-width:0}
button{background:#eee;color:#111;cursor:pointer}pre{overflow-x:auto;font-size:14px;line-height:1.35}
a{color:#9cf}</style>
<h1>audio2tab</h1><p><a href="play">Écouter une tablature →</a></p><form id="f">
<label>Fichier audio<input type="file" name="audio" accept="audio/*" required></label>
<label>Début<input name="start" placeholder="1:15"></label>
<label>Fin<input name="end" placeholder="1:30"></label>
<label>BPM (vide = auto)<input name="bpm" inputmode="decimal"></label>
<label>Piste<select name="stem"><option value="other">Synthé / lead</option><option value="guitar">Guitare</option>
<option value="piano">Piano</option><option value="bass">Basse</option><option value="vocals">Voix</option>
<option value="none">Déjà isolée</option></select></label>
<label>Accordage<select name="tuning">__TUNINGS__</select></label>
<label>Grille<select name="division"><option value="4">Doubles croches</option>
<option value="6">Sextolets</option><option value="8">Triples croches</option></select></label>
<button>Transcrire</button></form><p id="s" role="status"></p><pre id="t"></pre>
<script>
f.onsubmit=async e=>{e.preventDefault();const b=f.querySelector('button');b.disabled=true;
t.textContent='';s.textContent='Transcription en cours…';
try{const r=await fetch('tab',{method:'POST',body:new FormData(f)}),j=await r.json();
if(!r.ok)throw Error(j.error);t.textContent=j.tab;s.textContent=`${j.notes} notes, ${j.bpm} BPM. `;
const a=document.createElement('a');a.href='data:audio/midi;base64,'+j.midi;a.download='lead.mid';
a.textContent='Télécharger le MIDI';const p=document.createElement('a');p.href='play';
p.textContent='Écouter la tab';p.onclick=()=>sessionStorage.setItem('tab',JSON.stringify({tab:j.tab,bpm:j.bpm}));
s.append(a,' · ',p)}
catch(x){s.textContent='Erreur : '+x.message}b.disabled=false}
</script></html>""".replace(
    "__TUNINGS__", "".join(f"<option>{t}</option>" for t in TUNINGS))


def create_app(tab_file=None, original=None, start=0, bpm=None, octave=0):
    """tab_file, original, start, bpm and octave prefill the listening page."""
    from flask import Flask, jsonify, request

    app = Flask(__name__)
    app.config["MAX_CONTENT_LENGTH"] = 200 * 1024 * 1024

    @app.get("/")
    def index():
        return PAGE

    @app.post("/tab")
    def tab():
        form = request.form
        try:
            with tempfile.TemporaryDirectory() as tmp:
                source, midi = Path(tmp) / "input", Path(tmp) / "lead.mid"
                request.files["audio"].save(source)
                stem = form.get("stem", "other")
                text, bpm, notes = run(
                    source,
                    seconds(form["start"]) if form.get("start") else None,
                    seconds(form["end"]) if form.get("end") else None,
                    None if stem == "none" else stem,
                    float(form["bpm"]) if form.get("bpm") else None,
                    form.get("tuning", "standard"),
                    division=int(form.get("division", 4)), midi=midi)
                data = base64.b64encode(midi.read_bytes()).decode()
            return jsonify(tab=text, bpm=round(bpm, 1), notes=len(notes), midi=data)
        except Exception as error:
            app.logger.exception("transcription failed")
            return jsonify(error=str(error)), 400

    @app.get("/play")
    def player():
        return PLAYER.read_text(encoding="utf-8")

    @app.get("/play/initial")
    def initial():
        if not tab_file:
            return jsonify({})
        return jsonify(tab=Path(tab_file).read_text(encoding="utf-8"), name=Path(tab_file).name,
                       original=original and Path(original).name, start=start, bpm=bpm,
                       octave=octave)

    @app.post("/play/render")
    def render():
        form = request.form
        try:
            with tempfile.TemporaryDirectory() as tmp:
                # the prefilled original only goes with the prefilled tab
                source = original if form.get("preset") else None
                wav = Path(tmp) / "mix.wav"
                if request.files.get("audio"):
                    source = Path(tmp) / "input"
                    request.files["audio"].save(source)
                used, steps = mix(
                    form.get("tab", ""), wav, float(form["bpm"]) if form.get("bpm") else None,
                    int(form.get("octave", 0)), source, seconds(form.get("start") or 0))
                data = base64.b64encode(wav.read_bytes()).decode()
            return jsonify(wav=data, steps=steps, bpm=round(used, 1), original=bool(source),
                           notes=sum(len(s["pitches"]) for s in steps))
        except Exception as error:
            app.logger.exception("rendering failed")
            return jsonify(error=str(error)), 400

    return app


def serve(path="/", **prefill):
    print(f"http://127.0.0.1:5005{path}")
    create_app(**prefill).run("127.0.0.1", 5005)
