"""Le « script » : le texte du chapitre enrichi de balises de mise en scène.

Balises reconnues (insensibles à la casse et aux accents) :

  [bruit: epee]                 bruitage ponctuel (synonymes : sfx, son)
  [bruit: epee, vol=0.6]        volume relatif (0 à 1, ou 60%)
  [bruit: tonnerre, attendre]   la voix attend la fin du bruitage
  [bruit: pas, fond]            joué sous la voix, sans pause
  [ambiance: pluie]             démarre une ambiance en boucle (remplace la précédente)
  [ambiance: pluie, vol=0.3]
  [ambiance: stop]  ou [/ambiance]   arrête l'ambiance (fondu)
  [musique: tension] / [musique: stop]   seconde couche de fond, indépendante
  [pause: 1.5]                  silence en secondes
  [voix: Mirna]                 voix des répliques suivantes du paragraphe
  [narrateur: Mirna]            voix de la narration suivante du paragraphe

Les lignes commençant par « % » sont des commentaires (non lus).
Une ligne « # Titre » est lue comme titre du chapitre.
"""
from __future__ import annotations

import re
import unicodedata
from dataclasses import dataclass, field

TAG_RE = re.compile(r"\[\s*(/?)\s*([A-Za-zÀ-ÿ_]+)\s*(?::\s*([^\]]*))?\]")

SFX_TAGS = {"bruit", "sfx", "son", "bruitage"}
BED_TAGS = {"ambiance": "ambiance", "amb": "ambiance", "musique": "musique", "music": "musique"}
STOP_WORDS = {"stop", "fin", "off", "aucune", "silence", "none"}


@dataclass
class Speech:
    text: str
    voice: str = "narrateur"          # narrateur | dialogue | nom d'un personnage


@dataclass
class Pause:
    seconds: float


@dataclass
class Sfx:
    name: str
    volume: float = 1.0
    mode: str = "normal"              # normal | attendre | fond


@dataclass
class Bed:
    layer: str                        # ambiance | musique
    name: str | None                  # None = arrêt
    volume: float | None = None


@dataclass
class ParagraphBreak:
    pass


@dataclass
class Script:
    title: str
    events: list = field(default_factory=list)


def _norm(s: str) -> str:
    s = unicodedata.normalize("NFKD", s).encode("ascii", "ignore").decode()
    return s.lower().strip()


def _parse_options(raw: str) -> tuple[str, dict]:
    parts = [p.strip() for p in re.split(r"[,|;]", raw or "") if p.strip()]
    name = parts[0] if parts else ""
    opts: dict = {}
    for p in parts[1:]:
        if "=" in p:
            k, v = (x.strip() for x in p.split("=", 1))
            opts[_norm(k)] = v
        else:
            opts[_norm(p)] = True
    return name, opts


def _volume(opts: dict) -> float | None:
    v = opts.get("vol", opts.get("volume"))
    if v is None or v is True:
        return None
    v = str(v).strip()
    try:
        return float(v[:-1]) / 100 if v.endswith("%") else float(v.replace(",", "."))
    except ValueError:
        return None


DASH_RE = re.compile(r"^\s*[—–-]\s*")
QUOTE_RE = re.compile(r"«\s*(.*?)\s*»", re.S)


def _split_dialogue(chunk: str, dash_paragraph: bool) -> list[tuple[str, str]]:
    """Découpe un morceau de texte en (type, texte) : narration ou dialogue."""
    if dash_paragraph:
        return [("dialogue", DASH_RE.sub("", chunk))]
    out, pos = [], 0
    for m in QUOTE_RE.finditer(chunk):
        if m.start() > pos:
            out.append(("narration", chunk[pos:m.start()]))
        out.append(("dialogue", m.group(1)))
        pos = m.end()
    if pos < len(chunk):
        out.append(("narration", chunk[pos:]))
    return out


def parse(text: str, default_title: str = "") -> Script:
    script = Script(title=default_title)
    lines = [l for l in text.replace("\r\n", "\n").split("\n") if not l.lstrip().startswith("%")]
    paragraphs = re.split(r"\n\s*\n", "\n".join(lines))

    for para in paragraphs:
        para = para.strip()
        if not para:
            continue
        if para.startswith("#"):
            title = para.lstrip("#").strip()
            script.title = script.title or title
            script.events += [Speech(title, "narrateur"), Pause(1.2)]
            continue

        visible = TAG_RE.sub("", para).strip()
        # Réplique introduite par un tiret cadratin : tout le paragraphe est dialogue.
        dash_paragraph = bool(re.match(r"^(?:[—–]|-\s)", visible))
        dialogue_voice, narration_voice = "dialogue", "narrateur"
        pos = 0
        for m in list(TAG_RE.finditer(para)) + [None]:
            chunk = para[pos:m.start()] if m else para[pos:]
            for kind, piece in _split_dialogue(chunk, dash_paragraph):
                piece = re.sub(r"\s+", " ", piece).strip()
                if re.search(r"\w", piece):
                    voice = dialogue_voice if kind == "dialogue" else narration_voice
                    script.events.append(Speech(piece, voice))
            if m is None:
                break
            pos = m.end()
            closing, tag, raw = m.group(1), _norm(m.group(2)), m.group(3) or ""
            name, opts = _parse_options(raw)

            if tag in BED_TAGS:
                layer = BED_TAGS[tag]
                stop = closing or _norm(name) in STOP_WORDS or not name
                script.events.append(Bed(layer, None if stop else name, _volume(opts)))
            elif tag in SFX_TAGS and name:
                mode = "attendre" if opts.get("attendre") or opts.get("wait") else (
                    "fond" if opts.get("fond") or opts.get("dessous") else "normal")
                vol = _volume(opts)
                script.events.append(Sfx(name, 1.0 if vol is None else vol, mode))
            elif tag == "pause":
                try:
                    script.events.append(Pause(float((name or "1").replace(",", "."))))
                except ValueError:
                    script.events.append(Pause(1.0))
            elif tag in ("voix", "voice", "personnage"):
                dialogue_voice = name or "dialogue"
            elif tag == "narrateur":
                narration_voice = name or "narrateur"
            # balise inconnue : ignorée silencieusement
        script.events.append(ParagraphBreak())
    return script


def strip_tags(text: str) -> str:
    return TAG_RE.sub("", text)


def tags_used(text: str) -> list[tuple[str, str]]:
    return [(_norm(m.group(2)), _parse_options(m.group(3) or "")[0]) for m in TAG_RE.finditer(text)]
