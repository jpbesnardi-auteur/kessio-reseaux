"""Production d'un chapitre : voix + bruitages + ambiances -> fichier audio."""
from __future__ import annotations

import re
import subprocess
import unicodedata
from collections import Counter
from dataclasses import dataclass, field
from pathlib import Path
from typing import Callable

import numpy as np

from .audio import SR, envelope, export, fade, ffmpeg_bin, load, loop_to, seconds
from .project import ChapterFile, Project
from .script import Bed, Pause, ParagraphBreak, Sfx, Speech, parse
from .sounds import SoundLibrary
from .tts import VoiceRenderer, VoiceSpec

MAX_TTS_CHARS = 2400


@dataclass
class Cue:
    time: float
    kind: str
    label: str


@dataclass
class RenderResult:
    audio: np.ndarray
    duration: float
    cues: list[Cue] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)


def _key(s: str) -> str:
    return unicodedata.normalize("NFKD", s).encode("ascii", "ignore").decode().lower().strip()


def _chunks(text: str, limit: int = MAX_TTS_CHARS) -> list[str]:
    if len(text) <= limit:
        return [text]
    sentences = re.split(r"(?<=[.!?…])\s+", text)
    out, cur = [], ""
    for s in sentences:
        if cur and len(cur) + len(s) + 1 > limit:
            out.append(cur)
            cur = s
        else:
            cur = f"{cur} {s}".strip()
    if cur:
        out.append(cur)
    return out


def _level(x: np.ndarray, rms_target: float = 0.1, peak_max: float = 0.85) -> np.ndarray:
    rms = float(np.sqrt(np.mean(x ** 2))) if len(x) else 0.0
    if rms < 1e-6:
        return x
    g = min(rms_target / rms, peak_max / (float(np.max(np.abs(x))) + 1e-9))
    return (x * g).astype(np.float32)


class Producer:
    def __init__(self, project: Project, progress: Callable[[float, str], None] | None = None):
        self.project = project
        cfg = project.config
        self.mix = cfg["mix"]
        self.voices = VoiceRenderer(cfg.get("moteur_tts", "edge"), project.cache_dir)
        self.library = SoundLibrary(project.sounds_dir)
        self.progress = progress or (lambda f, msg: None)

    # -- voix -------------------------------------------------------------------
    def voice_for(self, key: str, warnings: list[str]) -> VoiceSpec:
        v = self.project.config["voix"]
        if key in ("narrateur", "dialogue"):
            return VoiceSpec.from_config(v[key])
        chars = {_key(k): val for k, val in (v.get("personnages") or {}).items()}
        if _key(key) in chars:
            return VoiceSpec.from_config(chars[_key(key)])
        msg = f"Personnage « {key} » sans voix attribuée : voix de dialogue utilisée."
        if msg not in warnings:
            warnings.append(msg)
        return VoiceSpec.from_config(v["dialogue"])

    def speak(self, text: str, voice: VoiceSpec) -> np.ndarray:
        parts = [_level(self.voices.render(c, voice)) for c in _chunks(text)]
        gap = np.zeros(seconds(0.2), dtype=np.float32)
        out = []
        for i, p in enumerate(parts):
            out.append(p)
            if i < len(parts) - 1:
                out.append(gap)
        return np.concatenate(out) if out else np.zeros(0, dtype=np.float32)

    # -- chapitre ---------------------------------------------------------------
    def render_text(self, text: str, title: str = "") -> RenderResult:
        script = parse(text, title)
        m = self.mix
        warnings: list[str] = []
        cues: list[Cue] = []
        voice_clips: list[tuple[int, np.ndarray]] = []
        sfx_clips: list[tuple[int, np.ndarray]] = []
        beds: dict[str, dict] = {}                 # couche -> {name, start, vol}
        bed_segments: list[tuple[str, str, int, int, float]] = []
        variants = Counter()
        cursor = 0
        n_speech = sum(isinstance(e, Speech) for e in script.events) or 1
        done = 0

        def close_bed(layer: str, at: int):
            b = beds.pop(layer, None)
            if b and at > b["start"]:
                bed_segments.append((layer, b["name"], b["start"], at, b["vol"]))

        for ev in script.events:
            if isinstance(ev, Speech):
                done += 1
                self.progress(done / n_speech, f"Voix : {ev.text[:60]}…")
                try:
                    clip = self.speak(ev.text, self.voice_for(ev.voice, warnings))
                except Exception as e:  # noqa: BLE001 — on signale et on continue
                    warnings.append(f"Échec de synthèse vocale ({e}) pour : {ev.text[:50]}…")
                    continue
                voice_clips.append((cursor, clip))
                cursor += len(clip) + seconds(m["pause_phrase"])
            elif isinstance(ev, Pause):
                cursor += seconds(ev.seconds)
            elif isinstance(ev, ParagraphBreak):
                cursor += seconds(max(0.0, m["pause_paragraphe"] - m["pause_phrase"]))
            elif isinstance(ev, Sfx):
                clip = self.library.get(ev.name, variants[ev.name])
                variants[ev.name] += 1
                if clip is None:
                    warnings.append(f"Bruitage inconnu : « {ev.name} » (ajoutez sons/{ev.name}.wav)")
                    continue
                sfx_clips.append((cursor, clip * float(m["volume_bruits"]) * ev.volume))
                cues.append(Cue(cursor / SR, "bruit", ev.name))
                if ev.mode == "attendre":
                    cursor += len(clip)
                elif ev.mode == "normal":
                    cursor += min(len(clip), seconds(m["ecart_bruit"]))
            elif isinstance(ev, Bed):
                close_bed(ev.layer, cursor)
                if ev.name:
                    if self.library.resolve_name(ev.name) is None:
                        warnings.append(f"Ambiance inconnue : « {ev.name} » (ajoutez sons/ambiances/{ev.name}.mp3)")
                        continue
                    default = m["volume_musique"] if ev.layer == "musique" else m["volume_ambiance"]
                    vol = ev.volume if ev.volume is not None else 1.0
                    beds[ev.layer] = {"name": ev.name, "start": cursor, "vol": default * vol}
                    cues.append(Cue(cursor / SR, ev.layer, ev.name))
                else:
                    cues.append(Cue(cursor / SR, ev.layer, "stop"))

        cursor += seconds(m["pause_fin_chapitre"])
        for layer in list(beds):
            close_bed(layer, cursor)

        total = max([cursor] + [s + len(c) for s, c in voice_clips + sfx_clips])
        voice = np.zeros(total, dtype=np.float32)
        for s, c in voice_clips:
            voice[s:s + len(c)] += c
        fx = np.zeros(total, dtype=np.float32)
        for s, c in sfx_clips:
            fx[s:s + len(c)] += c[: total - s]
        bed = np.zeros(total, dtype=np.float32)
        fd = float(m["fondu_ambiance"])
        for layer, name, start, end, vol in bed_segments:
            src = self.library.get(name)
            end_tail = min(total, end + seconds(fd))
            seg = loop_to(src, end_tail - start)
            seg = fade(seg, fd, min(fd, (end_tail - start) / SR / 2)) * vol
            bed[start:end_tail] += seg

        # Ducking : l'ambiance baisse automatiquement quand quelqu'un parle.
        if np.any(bed):
            env = envelope(voice, 0.08)
            presence = np.clip(env / 0.02, 0, 1)
            k = seconds(0.4)
            presence = np.convolve(presence, np.ones(k) / k, mode="same")
            gain = 1 - (1 - float(m["ducking"])) * np.clip(presence * 1.5, 0, 1)
            bed *= gain.astype(np.float32)

        mix = voice + fx + bed
        peak = float(np.max(np.abs(mix))) if len(mix) else 0
        if peak > 0.95:
            mix = (np.tanh(mix / peak * 1.2) * 0.95 / np.tanh(1.2)).astype(np.float32)
        return RenderResult(mix.astype(np.float32), total / SR, cues, warnings)

    def render_chapter(self, ch: ChapterFile, out: Path | None = None) -> tuple[Path, RenderResult]:
        res = self.render_text(ch.text, ch.title)
        out = out or self.project.output_for(ch)
        self.progress(1.0, "Export…")
        export(out, res.audio, loudness=self.mix.get("loudness"), bitrate=self.mix.get("debit_mp3", "128k"))
        return out, res


# -- livre complet (.m4b avec chapitres) --------------------------------------

def build_m4b(project: Project, out: Path | None = None) -> Path:
    chapters = [(c, project.output_for(c)) for c in project.chapters()]
    missing = [c.title for c, f in chapters if not f.exists()]
    if missing:
        raise RuntimeError("Chapitres pas encore produits : " + ", ".join(missing))
    out = out or project.output_dir / f"{project.root.name}.m4b"
    lst = project.output_dir / "_concat.txt"
    meta = project.output_dir / "_chapitres.txt"
    lines = [";FFMETADATA1", f"title={project.config.get('titre', '')}",
             f"artist={project.config.get('auteur', '')}", "genre=Audiobook"]
    t = 0
    for c, f in chapters:
        dur_ms = int(len(load(f)) / SR * 1000)
        lines += ["[CHAPTER]", "TIMEBASE=1/1000", f"START={t}", f"END={t + dur_ms}", f"title={c.title}"]
        t += dur_ms
    meta.write_text("\n".join(lines) + "\n", encoding="utf-8")
    lst.write_text("".join(f"file '{f.resolve().as_posix()}'\n" for _, f in chapters), encoding="utf-8")
    cover = next((p for p in project.root.glob("couverture.*") if p.suffix.lower() in (".jpg", ".jpeg", ".png")), None)
    cmd = [ffmpeg_bin(), "-v", "error", "-y", "-f", "concat", "-safe", "0", "-i", str(lst), "-i", str(meta)]
    if cover:
        cmd += ["-i", str(cover), "-map", "0:a", "-map", "2:v", "-c:v", "copy", "-disposition:v", "attached_pic"]
    else:
        cmd += ["-map", "0:a"]
    cmd += ["-map_metadata", "1", "-map_chapters", "1", "-c:a", "aac", "-b:a", "96k", "-f", "mp4", str(out)]
    try:
        subprocess.run(cmd, check=True, capture_output=True)
    finally:
        lst.unlink(missing_ok=True)
        meta.unlink(missing_ok=True)
    return out
