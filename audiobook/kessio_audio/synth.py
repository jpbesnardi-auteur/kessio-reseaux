"""Bruitages et ambiances synthétisés (aucun fichier externe nécessaire).

Ces sons servent de base : pour un rendu professionnel, déposez vos propres
enregistrements dans le dossier `sons/` du projet (ils remplacent ceux-ci).
Chaque fonction prend un `seed` pour produire des variantes.
"""
from __future__ import annotations

from typing import Callable

import numpy as np

from .audio import SR, bandpass, fade, peak_normalize, reverb, seconds


# --------------------------------------------------------------------------
# Briques élémentaires
# --------------------------------------------------------------------------

def _t(dur: float) -> np.ndarray:
    return np.arange(seconds(dur), dtype=np.float32) / SR


def _noise(dur: float, rng: np.random.Generator) -> np.ndarray:
    return rng.standard_normal(seconds(dur)).astype(np.float32)


def _decay(dur: float, tau: float) -> np.ndarray:
    return np.exp(-_t(dur) / tau).astype(np.float32)


def _place(buf: np.ndarray, x: np.ndarray, at: float, gain: float = 1.0) -> None:
    i = seconds(at)
    if i >= len(buf):
        return
    j = min(len(buf), i + len(x))
    buf[i:j] += gain * x[: j - i]


def _thump(freq: float = 70, dur: float = 0.35, rng=None, click: float = 0.3) -> np.ndarray:
    rng = rng or np.random.default_rng(0)
    t = _t(dur)
    f = freq * (1 + 1.5 * np.exp(-t / 0.02))          # légère chute de hauteur
    body = np.sin(2 * np.pi * np.cumsum(f) / SR) * np.exp(-t / (dur / 4))
    hit = bandpass(_noise(dur, rng), 80, 1500) * np.exp(-t / 0.015) * click
    return (body + hit).astype(np.float32)


def _ring(freqs, dur: float, tau: float, rng) -> np.ndarray:
    t = _t(dur)
    x = np.zeros_like(t)
    for k, f in enumerate(freqs):
        f = f * (1 + rng.uniform(-0.02, 0.02))
        x += np.sin(2 * np.pi * f * t + rng.uniform(0, 6.28)) * np.exp(-t / (tau / (1 + 0.3 * k))) / (1 + 0.4 * k)
    return x.astype(np.float32)


def _whoosh(dur: float, rng, lo=300, hi=3000) -> np.ndarray:
    n = _noise(dur, rng)
    t = _t(dur)
    bell = np.sin(np.pi * t / dur) ** 2
    a = bandpass(n, lo, hi)
    b = bandpass(n, hi, hi * 2.5)
    shift = np.clip(t / dur, 0, 1)
    return ((a * (1 - shift) + b * shift) * bell).astype(np.float32)


def _chirp(f0: float, f1: float, dur: float) -> np.ndarray:
    t = _t(dur)
    f = f0 + (f1 - f0) * t / dur
    return (np.sin(2 * np.pi * np.cumsum(f) / SR) * np.sin(np.pi * t / dur)).astype(np.float32)


# --------------------------------------------------------------------------
# Bruitages ponctuels
# --------------------------------------------------------------------------

def epee(seed=0):
    """Choc de deux lames métalliques."""
    rng = np.random.default_rng(seed)
    dur = 1.4
    base = rng.uniform(1900, 2600)
    ring = _ring([base, base * 1.37, base * 1.93, base * 2.61, base * 3.4], dur, 0.35, rng)
    click = bandpass(_noise(dur, rng), 2000, 12000) * _decay(dur, 0.006) * 3
    return peak_normalize(reverb(ring * 0.6 + click, 0.9, 0.2, seed))


def combat_epees(seed=0):
    """Échange de plusieurs coups d'épée."""
    rng = np.random.default_rng(seed)
    buf = np.zeros(seconds(3.2), dtype=np.float32)
    t = 0.0
    for i in range(rng.integers(4, 6)):
        _place(buf, epee(seed * 10 + i), t, rng.uniform(0.6, 1.0))
        if rng.random() < 0.5:
            _place(buf, _whoosh(0.25, rng, 400, 2500) * 0.4, max(0, t - 0.2))
        t += rng.uniform(0.35, 0.7)
    return peak_normalize(fade(buf, 0, 0.6))


def degainer(seed=0):
    """Lame tirée du fourreau."""
    rng = np.random.default_rng(seed)
    dur = 0.9
    t = _t(dur)
    scrape = bandpass(_noise(dur, rng), 3000, 9000) * np.clip(t / 0.6, 0, 1) * (t < 0.65)
    ring = _ring([3200, 4400, 6100], dur, 0.25, rng)
    ring[: seconds(0.6)] = 0
    return peak_normalize((scrape * 0.5 + ring * 0.6).astype(np.float32))


def coup(seed=0):
    """Impact sourd : coup de poing, de masse, de pommeau."""
    rng = np.random.default_rng(seed)
    return peak_normalize(_thump(rng.uniform(60, 90), 0.4, rng, click=0.6))


def bouclier(seed=0):
    """Coup porté sur un bouclier de bois cerclé de fer."""
    rng = np.random.default_rng(seed)
    dur = 0.8
    wood = bandpass(_noise(dur, rng), 250, 1800) * _decay(dur, 0.05)
    thud = _thump(120, dur, rng, 0.2)
    ring = _ring([780, 1240, 1810], dur, 0.2, rng) * 0.25
    return peak_normalize(reverb(wood + thud + ring, 0.6, 0.15, seed))


def fleche(seed=0):
    """Sifflement d'une flèche puis impact."""
    rng = np.random.default_rng(seed)
    buf = np.zeros(seconds(0.9), dtype=np.float32)
    _place(buf, _whoosh(0.45, rng, 1500, 5000), 0.0)
    _place(buf, _thump(140, 0.3, rng, 0.8) * 0.8, 0.43)
    return peak_normalize(buf)


def explosion(seed=0):
    rng = np.random.default_rng(seed)
    dur = 3.5
    t = _t(dur)
    crack = bandpass(_noise(dur, rng), 100, 8000) * _decay(dur, 0.05)
    rumble = bandpass(_noise(dur, rng), 20, 300) * _decay(dur, 0.9) * 3
    sub = np.sin(2 * np.pi * 38 * t) * _decay(dur, 0.7)
    return peak_normalize(reverb(crack + rumble + sub, 2.0, 0.3, seed))


def tonnerre(seed=0):
    rng = np.random.default_rng(seed)
    dur = 5.0
    t = _t(dur)
    crack = bandpass(_noise(dur, rng), 500, 9000) * _decay(dur, 0.04) * (t > 0.02)
    mod = 0.6 + 0.4 * np.sin(2 * np.pi * rng.uniform(1.5, 3) * t + rng.uniform(0, 6))
    roll = bandpass(_noise(dur, rng), 25, 400) * mod * _decay(dur, 1.4) * np.clip(t / 0.15, 0, 1) * 3
    return peak_normalize(fade(reverb(crack + roll, 2.5, 0.35, seed), 0, 1.0))


def pas(seed=0):
    """Quelques pas sur un sol de pierre/terre."""
    rng = np.random.default_rng(seed)
    buf = np.zeros(seconds(2.6), dtype=np.float32)
    for i in range(5):
        step = bandpass(_noise(0.15, rng), 100, 2500) * _decay(0.15, 0.025)
        step += _thump(90, 0.15, rng, 0.1) * 0.5
        _place(buf, step, 0.1 + i * 0.5 + rng.uniform(-0.03, 0.03), rng.uniform(0.6, 1))
    return peak_normalize(buf)


def galop(seed=0):
    """Cheval au galop (rythme à trois temps)."""
    rng = np.random.default_rng(seed)
    dur = 4.0
    buf = np.zeros(seconds(dur), dtype=np.float32)
    t = 0.0
    while t < dur - 0.3:
        for off in (0.0, 0.09, 0.2):
            _place(buf, _thump(rng.uniform(90, 130), 0.18, rng, 0.9), t + off, rng.uniform(0.6, 1))
        t += 0.42
    env = np.clip(_t(dur) / 1.2, 0, 1) * np.clip((dur - _t(dur)) / 1.0, 0, 1)
    return peak_normalize((buf * env).astype(np.float32))


def porte(seed=0):
    """Porte qui grince puis se referme."""
    rng = np.random.default_rng(seed)
    dur = 1.4
    t = _t(dur)
    f = 220 + 120 * np.sin(2 * np.pi * 0.7 * t) + rng.normal(0, 25, len(t)).cumsum() * 0.002
    saw = 2 * ((np.cumsum(f) / SR) % 1) - 1
    creak = bandpass(saw.astype(np.float32), 300, 3000) * np.sin(np.pi * t / dur) * 0.5
    buf = np.zeros(seconds(2.2), dtype=np.float32)
    _place(buf, creak, 0)
    _place(buf, porte_claque(seed), 1.35)
    return peak_normalize(buf)


def porte_claque(seed=0):
    rng = np.random.default_rng(seed)
    x = _thump(75, 0.6, rng, 0.7) + bandpass(_noise(0.6, rng), 200, 2000) * _decay(0.6, 0.04) * 0.5
    return peak_normalize(reverb(x, 0.8, 0.25, seed))


def coeur(seed=0):
    """Battements de cœur (tension)."""
    rng = np.random.default_rng(seed)
    buf = np.zeros(seconds(3.6), dtype=np.float32)
    for i in range(4):
        _place(buf, _thump(50, 0.25, rng, 0.05), 0.1 + i * 0.85)
        _place(buf, _thump(45, 0.25, rng, 0.05) * 0.7, 0.1 + i * 0.85 + 0.22)
    return peak_normalize(bandpass(buf, None, 300))


def magie(seed=0):
    """Scintillement magique / sortilège."""
    rng = np.random.default_rng(seed)
    dur = 2.5
    buf = np.zeros(seconds(dur), dtype=np.float32)
    for _ in range(40):
        f = rng.uniform(1200, 5000)
        _place(buf, _ring([f, f * 2.01], 0.8, 0.25, rng) * rng.uniform(0.2, 0.5), rng.uniform(0, dur - 0.8))
    swell = _whoosh(dur, rng, 600, 4000) * 0.4
    return peak_normalize(reverb(fade(buf + swell, 0.3, 0.6), 1.5, 0.4, seed))


def cloche(seed=0):
    rng = np.random.default_rng(seed)
    f = rng.uniform(300, 420)
    partials = [f * r for r in (0.56, 0.92, 1.19, 1.71, 2.0, 2.74, 3.0, 3.76)]
    return peak_normalize(reverb(_ring(partials, 5.0, 2.0, rng), 2.0, 0.3, seed))


def verre(seed=0):
    """Verre ou vitrail qui se brise."""
    rng = np.random.default_rng(seed)
    dur = 1.5
    buf = bandpass(_noise(dur, rng), 2500, 12000) * _decay(dur, 0.08)
    for _ in range(25):
        f = rng.uniform(3000, 8000)
        _place(buf, _ring([f], 0.3, 0.06, rng) * 0.3, rng.uniform(0, 0.9))
    return peak_normalize(buf)


def chute(seed=0):
    """Corps qui s'effondre au sol."""
    rng = np.random.default_rng(seed)
    buf = np.zeros(seconds(1.2), dtype=np.float32)
    _place(buf, _thump(70, 0.5, rng, 0.5), 0.0)
    _place(buf, _thump(60, 0.5, rng, 0.4) * 0.7, 0.18)
    _place(buf, bandpass(_noise(0.6, rng), 300, 3000) * _decay(0.6, 0.15) * 0.3, 0.05)
    return peak_normalize(buf)


def grondement(seed=0):
    """Grondement sourd : terre qui tremble, bête tapie, menace."""
    rng = np.random.default_rng(seed)
    dur = 4.0
    t = _t(dur)
    x = bandpass(_noise(dur, rng), 20, 180) * (0.7 + 0.3 * np.sin(2 * np.pi * 0.8 * t))
    return peak_normalize(fade(x, 1.0, 1.5))


def plouf(seed=0):
    rng = np.random.default_rng(seed)
    dur = 1.5
    buf = bandpass(_noise(dur, rng), 200, 4000) * _decay(dur, 0.12)
    for _ in range(12):
        f = rng.uniform(400, 1200)
        _place(buf, _chirp(f, f * 1.8, 0.05) * 0.3, rng.uniform(0.1, 1.2))
    return peak_normalize(buf)


def hurlement(seed=0):
    """Hurlement de loup (ou de bête)."""
    rng = np.random.default_rng(seed)
    dur = 3.5
    t = _t(dur)
    f = 380 + 300 * np.clip(np.sin(np.pi * np.clip(t / 2.6, 0, 1)), 0, 1) ** 0.7 - 80 * (t > 2.6) * (t - 2.6)
    f = f * (1 + 0.01 * np.sin(2 * np.pi * 5.5 * t))
    ph = 2 * np.pi * np.cumsum(f) / SR
    x = np.sin(ph) + 0.3 * np.sin(2 * ph) + 0.1 * np.sin(3 * ph)
    x = x * np.clip(np.sin(np.pi * t / dur), 0, 1) ** 0.5 + bandpass(_noise(dur, rng), 500, 3000) * 0.03
    return peak_normalize(reverb(x.astype(np.float32), 2.5, 0.45, seed))


def corne(seed=0):
    """Corne de guerre."""
    rng = np.random.default_rng(seed)
    dur = 3.0
    t = _t(dur)
    f = 110 * (1 + 0.004 * np.sin(2 * np.pi * 4 * t))
    saw = 2 * ((np.cumsum(f) / SR) % 1) - 1
    x = bandpass(saw.astype(np.float32), 80, 1400) * np.clip(t / 0.4, 0, 1)
    return peak_normalize(reverb(fade(x, 0, 0.8), 2.5, 0.4, seed))


def tambours(seed=0):
    """Tambours de guerre."""
    rng = np.random.default_rng(seed)
    dur = 4.0
    buf = np.zeros(seconds(dur), dtype=np.float32)
    pattern = [0, 0.5, 0.75, 1.0, 1.5, 1.75]
    for bar in range(2):
        for p in pattern:
            _place(buf, _thump(55, 0.6, rng, 0.4), bar * 2 + p, rng.uniform(0.7, 1))
    return peak_normalize(reverb(buf, 1.5, 0.3, seed))


def cri_foule(seed=0):
    """Clameur de foule / d'armée (texture, pas de voix réelle)."""
    rng = np.random.default_rng(seed)
    dur = 3.0
    t = _t(dur)
    x = np.zeros_like(t)
    for _ in range(30):
        f = rng.uniform(150, 450)
        x += bandpass(_noise(dur, rng), f, f * 3) * (0.5 + 0.5 * np.sin(2 * np.pi * rng.uniform(2, 6) * t))
    return peak_normalize(fade(x.astype(np.float32), 0.5, 1.0))


# --------------------------------------------------------------------------
# Ambiances (boucles d'environ 12 s)
# --------------------------------------------------------------------------

AMB = 12.0


def pluie(seed=0):
    rng = np.random.default_rng(seed)
    bed = bandpass(_noise(AMB, rng), 400, 9000) * 0.4
    for _ in range(400):
        f = rng.uniform(2000, 7000)
        _place(bed, _ring([f], 0.03, 0.006, rng) * rng.uniform(0.1, 0.5), rng.uniform(0, AMB))
    return peak_normalize(bed, 0.7)


def vent(seed=0):
    rng = np.random.default_rng(seed)
    t = _t(AMB)
    lo = bandpass(_noise(AMB, rng), 150, 600)
    hi = bandpass(_noise(AMB, rng), 600, 2000)
    m = 0.5 + 0.5 * np.sin(2 * np.pi * t / AMB * 2 + rng.uniform(0, 6))
    return peak_normalize((lo * (0.4 + 0.6 * m) + hi * m * 0.6).astype(np.float32), 0.7)


def feu(seed=0):
    rng = np.random.default_rng(seed)
    bed = bandpass(_noise(AMB, rng), 40, 500) * 0.5
    for _ in range(250):
        c = bandpass(_noise(0.02, rng), 1000, 8000) * _decay(0.02, 0.003)
        _place(bed, c, rng.uniform(0, AMB), rng.uniform(0.3, 1.5))
    return peak_normalize(bed, 0.7)


def foret(seed=0):
    rng = np.random.default_rng(seed)
    bed = vent(seed) * 0.35
    for _ in range(18):
        f = rng.uniform(2500, 5000)
        at = rng.uniform(0, AMB - 1)
        for k in range(rng.integers(2, 5)):
            _place(bed, _chirp(f, f * rng.uniform(1.1, 1.4), 0.08) * 0.25, at + k * 0.12)
    return peak_normalize(bed, 0.6)


def nuit(seed=0):
    rng = np.random.default_rng(seed)
    t = _t(AMB)
    bed = vent(seed) * 0.2
    for k in range(3):
        f = rng.uniform(4200, 5200)
        pulse = (np.sin(2 * np.pi * rng.uniform(1.5, 3) * t + k) > 0.6).astype(np.float32)
        bed += np.sin(2 * np.pi * f * t) * pulse * (0.5 + 0.5 * (np.sin(2 * np.pi * 30 * t) > 0)) * 0.08
    return peak_normalize(bed.astype(np.float32), 0.5)


def bataille(seed=0):
    rng = np.random.default_rng(seed)
    bed = bandpass(_noise(AMB, rng), 30, 250) * 0.6 + cri_foule_long(rng) * 0.4
    for i in range(14):
        _place(bed, bandpass(epee(seed + i), None, 5000) * 0.25, rng.uniform(0, AMB - 1.5))
    for i in range(10):
        _place(bed, _thump(60, 0.4, rng, 0.3) * 0.4, rng.uniform(0, AMB - 0.5))
    return peak_normalize(reverb(bed, 1.5, 0.35, seed)[: seconds(AMB)], 0.7)


def cri_foule_long(rng):
    t = _t(AMB)
    x = np.zeros_like(t)
    for _ in range(20):
        f = rng.uniform(150, 450)
        x += bandpass(_noise(AMB, rng), f, f * 3) * (0.5 + 0.5 * np.sin(2 * np.pi * rng.uniform(0.3, 1.5) * t))
    return peak_normalize(x.astype(np.float32))


def taverne(seed=0):
    rng = np.random.default_rng(seed)
    t = _t(AMB)
    bed = np.zeros_like(t)
    for _ in range(12):     # murmures de conversation
        f = rng.uniform(200, 500)
        syl = np.clip(np.sin(2 * np.pi * rng.uniform(3, 5) * t + rng.uniform(0, 6)), 0, 1)
        phrase = np.clip(np.sin(2 * np.pi * rng.uniform(0.1, 0.3) * t + rng.uniform(0, 6)), 0, 1)
        bed += bandpass(_noise(AMB, rng), f, f * 2.5) * syl * phrase
    bed = peak_normalize(bed.astype(np.float32), 0.5)
    for _ in range(8):      # chopes et couverts
        f = rng.uniform(1500, 3500)
        _place(bed, _ring([f, f * 1.5], 0.4, 0.08, rng) * 0.2, rng.uniform(0, AMB - 0.5))
    return peak_normalize(reverb(bed, 0.8, 0.3, seed)[: seconds(AMB)], 0.6)


def mer(seed=0):
    rng = np.random.default_rng(seed)
    t = _t(AMB)
    wave = np.clip(np.sin(2 * np.pi * t / 6 + rng.uniform(0, 6)), 0, 1) ** 1.5
    x = bandpass(_noise(AMB, rng), 100, 3000) * (0.15 + wave)
    return peak_normalize(x.astype(np.float32), 0.7)


def grotte(seed=0):
    rng = np.random.default_rng(seed)
    bed = bandpass(_noise(AMB, rng), 20, 120) * 0.3
    for _ in range(10):
        f = rng.uniform(900, 1800)
        _place(bed, _chirp(f, f * 1.6, 0.04), rng.uniform(0, AMB - 0.5), 0.5)
    return peak_normalize(reverb(bed, 2.5, 0.6, seed)[: seconds(AMB)], 0.6)


def village(seed=0):
    rng = np.random.default_rng(seed)
    bed = taverne(seed) * 0.3 + vent(seed) * 0.3
    for _ in range(6):
        _place(bed, pas(seed + 7)[: seconds(1.2)] * 0.3, rng.uniform(0, AMB - 1.5))
    return peak_normalize(bed, 0.6)


def tension(seed=0):
    """Nappe sombre et inquiétante (drone grave)."""
    rng = np.random.default_rng(seed)
    t = _t(AMB)
    x = sum(np.sin(2 * np.pi * f * t + rng.uniform(0, 6)) * (0.6 + 0.4 * np.sin(2 * np.pi * 0.07 * (k + 1) * t))
            for k, f in enumerate((55, 58.3, 82.4, 110.5)))
    x = x + bandpass(_noise(AMB, rng), 60, 400) * 0.3
    return peak_normalize(x.astype(np.float32), 0.6)


# --------------------------------------------------------------------------
# Catalogue
# --------------------------------------------------------------------------

SFX: dict[str, tuple[Callable, str]] = {
    "epee": (epee, "choc de deux lames"),
    "combat_epees": (combat_epees, "échange de plusieurs coups d'épée"),
    "degainer": (degainer, "lame tirée du fourreau"),
    "coup": (coup, "impact sourd, coup de poing ou de masse"),
    "bouclier": (bouclier, "coup sur un bouclier"),
    "fleche": (fleche, "flèche qui siffle puis se plante"),
    "explosion": (explosion, "explosion, déflagration"),
    "tonnerre": (tonnerre, "coup de tonnerre"),
    "pas": (pas, "bruits de pas"),
    "galop": (galop, "cheval au galop"),
    "porte": (porte, "porte qui grince et se ferme"),
    "porte_claque": (porte_claque, "porte qui claque"),
    "coeur": (coeur, "battements de cœur"),
    "magie": (magie, "sortilège, scintillement magique"),
    "cloche": (cloche, "cloche qui sonne"),
    "verre": (verre, "verre qui se brise"),
    "chute": (chute, "corps qui tombe au sol"),
    "grondement": (grondement, "grondement sourd, menace"),
    "plouf": (plouf, "chute dans l'eau, éclaboussure"),
    "hurlement": (hurlement, "hurlement de loup ou de bête"),
    "corne": (corne, "corne de guerre"),
    "tambours": (tambours, "tambours de guerre"),
    "clameur": (cri_foule, "clameur d'une foule ou d'une armée"),
}

AMBIANCES: dict[str, tuple[Callable, str]] = {
    "pluie": (pluie, "pluie"),
    "vent": (vent, "vent"),
    "feu": (feu, "feu de camp, cheminée"),
    "foret": (foret, "forêt, oiseaux"),
    "nuit": (nuit, "nuit, grillons"),
    "bataille": (bataille, "champ de bataille au loin"),
    "taverne": (taverne, "taverne, auberge animée"),
    "mer": (mer, "vagues, bord de mer"),
    "grotte": (grotte, "grotte, gouttes qui résonnent"),
    "village": (village, "village, place animée"),
    "tension": (tension, "nappe sombre et inquiétante"),
}

# Synonymes acceptés dans les balises
ALIASES = {
    "lame": "epee", "epees": "combat_epees", "combat": "combat_epees", "duel": "combat_epees",
    "degaine": "degainer", "degainage": "degainer", "poing": "coup", "impact": "coup",
    "fleches": "fleche", "arc": "fleche", "orage": "tonnerre", "eclair": "tonnerre",
    "cheval": "galop", "chevaux": "galop", "claque": "porte_claque", "coeur_bat": "coeur",
    "sort": "magie", "sortilege": "magie", "glas": "cloche", "bris": "verre",
    "loup": "hurlement", "bete": "grondement", "seisme": "grondement",
    "cor": "corne", "tambour": "tambours", "foule": "clameur", "armee": "clameur",
    "eau": "plouf", "cheminee": "feu", "flammes": "feu", "auberge": "taverne",
    "bois": "foret", "ocean": "mer", "caverne": "grotte", "inquietude": "tension",
    "angoisse": "tension", "guerre": "bataille",
}
