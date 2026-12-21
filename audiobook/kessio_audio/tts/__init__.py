"""Moteurs de synthèse vocale.

  edge        voix neuronales Microsoft (gratuit, Internet requis) — par défaut
  elevenlabs  voix très expressives (payant, ELEVENLABS_API_KEY)
  espeak      voix robotique hors-ligne (pour tester sans Internet)
"""
from __future__ import annotations

import asyncio
import hashlib
import json
import os
import shutil
import subprocess
import tempfile
import urllib.request
from dataclasses import dataclass, field
from pathlib import Path

import numpy as np

from ..audio import load, save_wav


@dataclass
class VoiceSpec:
    id: str
    moteur: str | None = None          # surcharge le moteur global pour cette voix
    vitesse: str = "+0%"               # edge : "-10%", "+5%"…
    hauteur: str = "+0Hz"              # edge : "-5Hz"…
    stabilite: float = 0.45            # elevenlabs
    style: float = 0.3                 # elevenlabs
    extra: dict = field(default_factory=dict)

    @classmethod
    def from_config(cls, value) -> "VoiceSpec":
        if isinstance(value, str):
            return cls(id=value)
        value = dict(value)
        known = {k: value.pop(k) for k in list(value) if k in cls.__dataclass_fields__ and k != "extra"}
        return cls(**known, extra=value)


class TTSEngine:
    name = "base"

    def synth_to_file(self, text: str, voice: VoiceSpec, out: Path) -> None:
        raise NotImplementedError


class EdgeEngine(TTSEngine):
    name = "edge"

    def synth_to_file(self, text, voice, out):
        try:
            import edge_tts
        except ImportError as e:
            raise RuntimeError("pip install edge-tts") from e

        async def run():
            com = edge_tts.Communicate(text, voice.id, rate=voice.vitesse, pitch=voice.hauteur)
            await com.save(str(out))

        asyncio.run(run())


class ElevenLabsEngine(TTSEngine):
    name = "elevenlabs"

    def synth_to_file(self, text, voice, out):
        key = os.environ.get("ELEVENLABS_API_KEY")
        if not key:
            raise RuntimeError("Définissez ELEVENLABS_API_KEY pour utiliser ElevenLabs.")
        body = {
            "text": text,
            "model_id": voice.extra.get("modele", "eleven_multilingual_v2"),
            "voice_settings": {"stability": voice.stabilite, "similarity_boost": 0.8, "style": voice.style},
        }
        req = urllib.request.Request(
            f"https://api.elevenlabs.io/v1/text-to-speech/{voice.id}?output_format=mp3_44100_128",
            data=json.dumps(body).encode(),
            headers={"xi-api-key": key, "Content-Type": "application/json"},
            method="POST",
        )
        with urllib.request.urlopen(req, timeout=300) as r:
            out.write_bytes(r.read())


class EspeakEngine(TTSEngine):
    name = "espeak"

    def synth_to_file(self, text, voice, out):
        exe = shutil.which("espeak-ng") or shutil.which("espeak")
        if not exe:
            raise RuntimeError("espeak-ng n'est pas installé.")
        speed = 165
        try:
            speed = int(165 * (1 + int(voice.vitesse.strip("%")) / 100))
        except ValueError:
            pass
        vid = voice.id if not voice.id.startswith("fr-FR-") else "fr"
        subprocess.run([exe, "-v", vid, "-s", str(speed), "-w", str(out), text],
                       check=True, capture_output=True)


ENGINES = {e.name: e for e in (EdgeEngine, ElevenLabsEngine, EspeakEngine)}


class VoiceRenderer:
    """Synthétise du texte avec cache disque (une phrase déjà lue n'est jamais refacturée)."""

    def __init__(self, default_engine: str, cache_dir: str | Path):
        self.default_engine = default_engine
        self.cache_dir = Path(cache_dir)
        self.cache_dir.mkdir(parents=True, exist_ok=True)
        self._engines: dict[str, TTSEngine] = {}

    def engine(self, name: str) -> TTSEngine:
        if name not in ENGINES:
            raise ValueError(f"Moteur inconnu « {name} ». Choix : {', '.join(ENGINES)}")
        if name not in self._engines:
            self._engines[name] = ENGINES[name]()
        return self._engines[name]

    def render(self, text: str, voice: VoiceSpec) -> np.ndarray:
        engine = voice.moteur or self.default_engine
        key = json.dumps([engine, voice.id, voice.vitesse, voice.hauteur,
                          voice.stabilite, voice.style, sorted(voice.extra.items()), text],
                         ensure_ascii=False)
        h = hashlib.sha1(key.encode()).hexdigest()[:20]
        cached = self.cache_dir / f"{h}.wav"
        if cached.exists():
            return load(cached)
        with tempfile.TemporaryDirectory() as d:
            raw = Path(d) / ("voix.wav" if engine == "espeak" else "voix.mp3")
            self.engine(engine).synth_to_file(text, voice, raw)
            x = load(raw)
        x = _trim_silence(x)
        save_wav(cached, x)
        return x


def _trim_silence(x: np.ndarray, thresh: float = 0.01) -> np.ndarray:
    idx = np.where(np.abs(x) > thresh)[0]
    if len(idx) == 0:
        return x
    pad = 2205  # 50 ms
    return x[max(0, idx[0] - pad): idx[-1] + pad]
