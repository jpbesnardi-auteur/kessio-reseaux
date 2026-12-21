"""Bibliothèque de sons : vos fichiers d'abord, puis les sons synthétisés.

Recherche d'un son « epee » :
  1. sons/epee.(wav|mp3|ogg|flac)  ou des variantes sons/epee_1.wav, sons/epee_2.mp3…
     (une variante est choisie à chaque occurrence pour éviter la répétition) ;
  2. le son synthétisé du même nom (voir synth.py) ;
  3. les synonymes (« lame » -> « epee », « orage » -> « tonnerre »…).
"""
from __future__ import annotations

import json
import os
import re
import unicodedata
import urllib.request
from functools import lru_cache
from pathlib import Path

import numpy as np

from . import synth
from .audio import load, save_wav

AUDIO_EXT = (".wav", ".mp3", ".ogg", ".flac", ".m4a", ".aiff")


def slug(name: str) -> str:
    s = unicodedata.normalize("NFKD", name).encode("ascii", "ignore").decode()
    return re.sub(r"[^a-z0-9]+", "_", s.lower()).strip("_")


class SoundLibrary:
    def __init__(self, folder: str | Path | None = None):
        self.folder = Path(folder) if folder else None

    # -- fichiers utilisateur ------------------------------------------------
    def user_files(self, name: str) -> list[Path]:
        if not self.folder or not self.folder.exists():
            return []
        name = slug(name)
        files = []
        for p in sorted(self.folder.rglob("*")):
            if p.suffix.lower() not in AUDIO_EXT:
                continue
            stem = slug(p.stem)
            if stem == name or re.fullmatch(rf"{re.escape(name)}_\d+", stem):
                files.append(p)
        return files

    def catalogue(self) -> list[dict]:
        """Liste de tous les sons disponibles (pour l'interface et pour Claude)."""
        items = {}
        for name, (_, desc) in synth.SFX.items():
            items[name] = {"nom": name, "type": "bruit", "description": desc, "source": "synthèse"}
        for name, (_, desc) in synth.AMBIANCES.items():
            items[name] = {"nom": name, "type": "ambiance", "description": desc, "source": "synthèse"}
        if self.folder and self.folder.exists():
            for p in self.folder.rglob("*"):
                if p.suffix.lower() in AUDIO_EXT:
                    base = re.sub(r"_\d+$", "", slug(p.stem))
                    entry = items.setdefault(base, {"nom": base, "type": "bruit",
                                                    "description": "fichier personnel", "source": ""})
                    entry["source"] = "fichier"
                    if "ambiance" in p.parts or "ambiances" in p.parts:
                        entry["type"] = "ambiance"
        return sorted(items.values(), key=lambda d: (d["type"], d["nom"]))

    def resolve_name(self, name: str) -> str | None:
        n = slug(name)
        if self.user_files(n) or n in synth.SFX or n in synth.AMBIANCES:
            return n
        alias = synth.ALIASES.get(n)
        if alias:
            return alias
        return None

    def get(self, name: str, variant: int = 0) -> np.ndarray | None:
        """Renvoie le son demandé (mono float32) ou None s'il est inconnu."""
        n = self.resolve_name(name)
        if n is None:
            return None
        files = self.user_files(n)
        if files:
            return _load_cached(str(files[variant % len(files)]))
        return _synth_cached(n, variant % 3)

    # -- génération par IA (optionnelle) ------------------------------------
    def generate_elevenlabs(self, name: str, description: str, duration: float | None = None) -> Path:
        """Crée un bruitage réaliste via l'API Sound Effects d'ElevenLabs.

        Nécessite la variable d'environnement ELEVENLABS_API_KEY.
        Le fichier est enregistré dans sons/<nom>.mp3 et remplace la synthèse.
        """
        key = os.environ.get("ELEVENLABS_API_KEY")
        if not key:
            raise RuntimeError("Définissez ELEVENLABS_API_KEY pour générer des sons avec ElevenLabs.")
        if not self.folder:
            raise RuntimeError("Aucun dossier de sons configuré.")
        body = {"text": description}
        if duration:
            body["duration_seconds"] = float(duration)
        req = urllib.request.Request(
            "https://api.elevenlabs.io/v1/sound-generation",
            data=json.dumps(body).encode(),
            headers={"xi-api-key": key, "Content-Type": "application/json"},
            method="POST",
        )
        with urllib.request.urlopen(req, timeout=120) as r:
            data = r.read()
        self.folder.mkdir(parents=True, exist_ok=True)
        existing = self.user_files(name)
        out = self.folder / (f"{slug(name)}.mp3" if not existing else f"{slug(name)}_{len(existing) + 1}.mp3")
        out.write_bytes(data)
        return out

    def export_all(self, dest: str | Path) -> list[Path]:
        """Écrit tous les sons synthétisés en .wav (pour les écouter ou les retoucher)."""
        dest = Path(dest)
        out = []
        for name in list(synth.SFX) + list(synth.AMBIANCES):
            sub = "ambiances" if name in synth.AMBIANCES else "bruits"
            out.append(save_wav(dest / sub / f"{name}.wav", _synth_cached(name, 0)))
        return out


@lru_cache(maxsize=128)
def _load_cached(path: str) -> np.ndarray:
    return np.nan_to_num(load(path))


@lru_cache(maxsize=128)
def _synth_cached(name: str, seed: int) -> np.ndarray:
    fn = (synth.SFX.get(name) or synth.AMBIANCES.get(name))[0]
    return np.nan_to_num(fn(seed)).astype(np.float32)
