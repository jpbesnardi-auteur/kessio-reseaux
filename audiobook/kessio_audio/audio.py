"""Outils audio de base : lecture/écriture via ffmpeg, filtres, enveloppes.

Tout le traitement interne se fait en mono, float32, à SR Hz.
"""
from __future__ import annotations

import shutil
import subprocess
from pathlib import Path

import numpy as np

SR = 44100


def ffmpeg_bin() -> str:
    exe = shutil.which("ffmpeg")
    if not exe:
        raise RuntimeError(
            "ffmpeg est introuvable. Installez-le (https://ffmpeg.org) puis relancez."
        )
    return exe


def load(path: str | Path) -> np.ndarray:
    """Décode n'importe quel fichier audio (mp3, wav, ogg, flac...) en mono float32."""
    cmd = [ffmpeg_bin(), "-v", "error", "-i", str(path),
           "-f", "f32le", "-ac", "1", "-ar", str(SR), "-"]
    out = subprocess.run(cmd, capture_output=True, check=True).stdout
    return np.frombuffer(out, dtype=np.float32).copy()


def save_wav(path: str | Path, x: np.ndarray) -> Path:
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    pcm = (np.clip(x, -1, 1) * 32767).astype("<i2")
    import wave
    with wave.open(str(path), "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(SR)
        w.writeframes(pcm.tobytes())
    return path


def export(path: str | Path, x: np.ndarray, loudness: float | None = -18.0,
           bitrate: str = "128k") -> Path:
    """Exporte en mp3/wav/m4a selon l'extension, avec normalisation de volume."""
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(".tmp.wav")
    save_wav(tmp, x)
    cmd = [ffmpeg_bin(), "-v", "error", "-y", "-i", str(tmp)]
    if loudness is not None:
        cmd += ["-af", f"loudnorm=I={loudness}:TP=-2:LRA=11", "-ar", str(SR)]
    if path.suffix.lower() == ".mp3":
        cmd += ["-c:a", "libmp3lame", "-b:a", bitrate]
    elif path.suffix.lower() in (".m4a", ".m4b", ".aac"):
        cmd += ["-c:a", "aac", "-b:a", bitrate]
    cmd.append(str(path))
    try:
        subprocess.run(cmd, capture_output=True, check=True)
    finally:
        tmp.unlink(missing_ok=True)
    return path


def seconds(n: int | float) -> int:
    return int(round(n * SR))


def silence(sec: float) -> np.ndarray:
    return np.zeros(seconds(sec), dtype=np.float32)


def fade(x: np.ndarray, fade_in: float = 0.0, fade_out: float = 0.0) -> np.ndarray:
    x = x.copy()
    n_in, n_out = min(seconds(fade_in), len(x)), min(seconds(fade_out), len(x))
    if n_in:
        x[:n_in] *= np.linspace(0, 1, n_in, dtype=np.float32)
    if n_out:
        x[-n_out:] *= np.linspace(1, 0, n_out, dtype=np.float32)
    return x


def peak_normalize(x: np.ndarray, peak: float = 0.9) -> np.ndarray:
    m = float(np.max(np.abs(x))) if len(x) else 0.0
    return (x * (peak / m)).astype(np.float32) if m > 1e-9 else x.astype(np.float32)


def bandpass(x: np.ndarray, lo: float | None = None, hi: float | None = None) -> np.ndarray:
    """Filtre passe-bande simple dans le domaine fréquentiel (bords adoucis)."""
    n = len(x)
    if n == 0:
        return x
    spec = np.fft.rfft(x)
    f = np.fft.rfftfreq(n, 1 / SR)
    mask = np.ones_like(f)
    if lo:
        mask *= 1 / (1 + (lo / np.maximum(f, 1e-3)) ** 4)
    if hi:
        mask *= 1 / (1 + (f / hi) ** 4)
    return np.fft.irfft(spec * mask, n).astype(np.float32)


def convolve(x: np.ndarray, ir: np.ndarray) -> np.ndarray:
    n = len(x) + len(ir) - 1
    size = 1 << (n - 1).bit_length()
    y = np.fft.irfft(np.fft.rfft(x, size) * np.fft.rfft(ir, size), size)[:n]
    return y.astype(np.float32)


def reverb(x: np.ndarray, decay: float = 1.2, mix: float = 0.3, seed: int = 0) -> np.ndarray:
    rng = np.random.default_rng(seed)
    n = seconds(decay)
    t = np.arange(n) / SR
    ir = rng.standard_normal(n) * np.exp(-6.9 * t / decay)
    ir = bandpass(ir.astype(np.float32), 150, 6000)
    ir /= np.sqrt(np.sum(ir ** 2)) + 1e-9
    wet = convolve(x, ir)
    dry = np.concatenate([x, np.zeros(len(wet) - len(x), dtype=np.float32)])
    return ((1 - mix) * dry + mix * wet).astype(np.float32)


def envelope(x: np.ndarray, window: float = 0.05) -> np.ndarray:
    """Enveloppe RMS lissée (même longueur que x)."""
    w = max(1, seconds(window))
    k = np.ones(w, dtype=np.float32) / w
    return np.sqrt(np.convolve(x.astype(np.float32) ** 2, k, mode="same"))


def loop_to(x: np.ndarray, n: int, crossfade: float = 1.0) -> np.ndarray:
    """Répète un son d'ambiance jusqu'à n échantillons avec fondus enchaînés."""
    if len(x) == 0 or n <= 0:
        return np.zeros(max(n, 0), dtype=np.float32)
    cf = min(seconds(crossfade), len(x) // 3)
    if len(x) >= n:
        return x[:n].copy()
    out = np.zeros(n + len(x), dtype=np.float32)
    ramp_in = np.linspace(0, 1, cf, dtype=np.float32) if cf else None
    pos = 0
    first = True
    while pos < n:
        seg = x.copy()
        if cf and not first:
            seg[:cf] *= ramp_in
        if cf:
            seg[-cf:] *= ramp_in[::-1]
        out[pos:pos + len(seg)] += seg
        pos += len(seg) - cf
        first = False
    return out[:n]
