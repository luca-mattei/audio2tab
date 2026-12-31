# audio2tab

Transforme un passage d'un fichier audio en tablature de guitare (texte) et en MIDI.
Tout tourne en local.

`ffmpeg` (coupe) → [Demucs](https://pypi.org/project/demucs/) (isole la piste) →
[Basic Pitch](https://github.com/spotify/basic-pitch) (détecte les notes) →
recherche du doigté avec le moins de déplacements → tablature.

## Installation

Il faut Python 3.10+ et `ffmpeg` (`brew install ffmpeg` / `apt install ffmpeg`).

```sh
python3 -m venv .venv && . .venv/bin/activate
pip install -r requirements.txt
pip install --no-deps basic-pitch==0.4.0
```

`--no-deps` est voulu : on utilise le modèle ONNX fourni avec Basic Pitch, sans TensorFlow.
Demucs télécharge son modèle à la première utilisation.

## Utilisation

```sh
python -m audio2tab --web                                    # page locale, port 5005
python -m audio2tab morceau.flac --start 1:15 --end 1:30     # ligne de commande
```

| Option | Effet |
|---|---|
| `--stem other` | piste à isoler ; `none` si elle l'est déjà |
| `--bpm 140` | à donner si tu le connais : c'est ce qui améliore le plus le rythme |
| `--division 6` | sextolets (`4` doubles croches, `8` triples croches) |
| `--tuning drop-d` | `standard`, `eb`, `drop-d`, `d`, `drop-c`, `7` |
| `--min-note-ms 30` | plus bas pour les passages très rapides |
| `--chords` | garde les notes simultanées |

## Limites

- La tab est un premier jet à corriger à l'oreille.
- La mesure 1 commence à la première note détectée, en 4/4 et à tempo fixe.
- Pas de bends, slides ni legato. Les notes hors tessiture changent d'octave.
- N'utilise que des fichiers que tu as le droit d'utiliser.

## Tests

`pip install pytest && python -m pytest`
