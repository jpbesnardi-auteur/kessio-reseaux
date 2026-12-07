"""Pose automatique des balises de bruitage dans un chapitre.

Deux méthodes :
  - « regles »  : mots-clés français (gratuit, hors-ligne, approximatif) ;
  - « claude »  : Claude lit le chapitre comme un ingénieur du son et propose
                  bruitages, ambiances, pauses dramatiques et voix des personnages.

Dans les deux cas le texte du roman n'est jamais modifié : seules des balises
sont ajoutées, et vous pouvez les relire et les corriger avant la production.
"""
from __future__ import annotations

import json
import re
from dataclasses import dataclass, field

from .script import TAG_RE
from .sounds import SoundLibrary

# --------------------------------------------------------------------------
# Découpage en phrases (positions conservées pour réinsérer à l'identique)
# --------------------------------------------------------------------------

SENT_END_RE = re.compile(r"[.!?…]+[»\"”’)]*(?=\s+|$)")


@dataclass
class Paragraph:
    text: str
    sentences: list[tuple[int, int]] = field(default_factory=list)
    is_heading: bool = False
    before: dict[int, list[str]] = field(default_factory=dict)
    after: dict[int, list[str]] = field(default_factory=dict)

    def sentence(self, i: int) -> str:
        s, e = self.sentences[i]
        return self.text[s:e]

    def render(self) -> str:
        if self.is_heading or not self.sentences:
            return self.text
        out, pos = [], 0
        for i, (s, e) in enumerate(self.sentences):
            out.append(self.text[pos:s])
            for tag in self.before.get(i, []):
                out.append(tag + " ")
            out.append(self.text[s:e])
            for tag in self.after.get(i, []):
                out.append(" " + tag)
            pos = e
        out.append(self.text[pos:])
        return "".join(out)


def segment(text: str) -> list[Paragraph]:
    paras = []
    for raw in re.split(r"\n\s*\n", text.strip()):
        raw = raw.strip("\n")
        if not raw.strip():
            continue
        p = Paragraph(raw, is_heading=raw.lstrip().startswith(("#", "%")))
        if not p.is_heading:
            pos = len(raw) - len(raw.lstrip())
            for m in SENT_END_RE.finditer(raw):
                if m.end() > pos:
                    p.sentences.append((pos, m.end()))
                    pos = m.end()
                    while pos < len(raw) and raw[pos].isspace():
                        pos += 1
            if pos < len(raw.rstrip()):
                p.sentences.append((pos, len(raw.rstrip())))
        paras.append(p)
    return paras


def join(paras: list[Paragraph]) -> str:
    return "\n\n".join(p.render() for p in paras) + "\n"


def has_tags(text: str) -> bool:
    return bool(TAG_RE.search(text))


def _narration_only(s: str) -> str:
    """Retire les répliques (le personnage qui *parle* d'une épée ne déclenche rien)."""
    if re.match(r"^\s*(?:[—–]|-\s)", s):
        return ""
    return re.sub(r"«.*?»", " ", s, flags=re.S)


# --------------------------------------------------------------------------
# Méthode 1 : règles par mots-clés
# --------------------------------------------------------------------------

SFX_RULES: list[tuple[str, str]] = [
    (r"\b(?:d[ée]gain(?:a|e|èrent|ait)|tir(?:a|e) (?:son|sa|leur)s? (?:épée|lame|sabre|dague))", "degainer"),
    (r"\b(?:lames?|épées?|sabres?|fers?)\b[^.]{0,60}\b(?:s'entrechoqu|se crois|se heurt|tint(?:a|èrent)|résonn|fracass)", "combat_epees"),
    (r"\b(?:s'entrechoqu\w+|cliquetis|croisèrent le fer|parade|para le coup|para l'attaque)", "epee"),
    (r"\b(?:frapp\w+|cogn\w+|coup de poing|percuta|heurta|assén\w+)", "coup"),
    (r"\bboucliers?\b", "bouclier"),
    (r"\b(?:flèches?|carreaux?|décoch\w+|arbalète)", "fleche"),
    (r"\b(?:explos\w+|déflagration|détonation|vol(?:a|èrent) en éclats)", "explosion"),
    (r"\b(?:tonnerre|éclair|foudre|orage éclata)", "tonnerre"),
    (r"\b(?:galop\w*|cavalcade|chevauch\w+)", "galop"),
    (r"\bporte\b[^.]{0,40}\b(?:claqu\w+|se referm\w+|fracass\w+)", "porte_claque"),
    (r"\bporte\b[^.]{0,40}\b(?:grinç\w+|s'ouvri\w+|pouss\w+)", "porte"),
    (r"\b(?:cœur|coeur)\b[^.]{0,30}\b(?:battait|cognait|tambourinait|s'emballa)", "coeur"),
    (r"\b(?:sortilège|incantation|sort\b|rune\w* (?:s'illumin|brill)|magie (?:jaillit|crépita)|enchantement)", "magie"),
    (r"\b(?:cloches?|tocsin|glas)\b", "cloche"),
    (r"\b(?:vitre|verre|vitrail)\b[^.]{0,30}\b(?:bris\w+|éclat\w+|vol\w+ en éclats)", "verre"),
    (r"\b(?:s'effondr\w+|s'écroul\w+|tomba (?:à|a) terre|s'affaissa)", "chute"),
    (r"\b(?:grond\w+|rugi\w+|la terre trembla)", "grondement"),
    (r"\b(?:plongea|tomba dans l'eau|éclabouss\w+)", "plouf"),
    (r"\b(?:hurlement|hurla(?:it)? à la lune|loups? hurl)", "hurlement"),
    (r"\b(?:cor de guerre|corne|sonna la charge|sonnèrent la charge)", "corne"),
    (r"\b(?:tambours?)\b", "tambours"),
    (r"\b(?:clameur|vivats|l'armée (?:hurla|rugit)|cri de guerre)", "clameur"),
    (r"\b(?:pas (?:résonn|lourds|précipités)|bruit de pas|s'approch\w+ à pas)", "pas"),
]

AMB_RULES: list[tuple[str, str]] = [
    (r"\b(?:taverne|auberge|tripot)\b", "taverne"),
    (r"\b(?:champ de bataille|mêlée|la bataille|les combats faisaient rage)\b", "bataille"),
    (r"\b(?:pluie|averse|il pleuvait|bruine)\b", "pluie"),
    (r"\b(?:forêt|sous-bois|futaie|clairière)\b", "foret"),
    (r"\b(?:grotte|caverne|souterrain|galerie)\b", "grotte"),
    (r"\b(?:feu de camp|âtre|cheminée|brasier)\b", "feu"),
    (r"\b(?:la mer|vagues|rivage|navire|pont du bateau)\b", "mer"),
    (r"\b(?:bourrasque|le vent (?:souffl|hurl|sifflait))", "vent"),
    (r"\b(?:la nuit était tombée|nuit noire|sous les étoiles)\b", "nuit"),
    (r"\b(?:place du village|marché|ruelles)\b", "village"),
]

# Mode par défaut de certains sons (voir script.py)
DEFAULT_MODES = {"tonnerre": "attendre", "explosion": "attendre", "corne": "attendre",
                 "cloche": "attendre", "galop": "fond", "pas": "fond", "tambours": "fond"}

DENSITY = {"faible": 1, "moyenne": 2, "forte": 4}   # bruitages max par paragraphe


def annotate_rules(text: str, densite: str = "moyenne") -> tuple[str, list[str]]:
    paras = segment(text)
    per_para = DENSITY.get(densite, 2)
    current_amb, since_change, notes = None, 99, []
    sfx_rules = [(re.compile(p, re.I), n) for p, n in SFX_RULES]
    amb_rules = [(re.compile(p, re.I), n) for p, n in AMB_RULES]
    for p in paras:
        if p.is_heading or not p.sentences:
            continue
        since_change += 1
        narr = _narration_only(p.text)
        for rx, name in amb_rules:
            if rx.search(narr) and name != current_amb and since_change >= 3:
                p.before.setdefault(0, []).append(f"[ambiance: {name}]")
                current_amb, since_change = name, 0
                notes.append(f"ambiance {name} : « {p.sentence(0)[:50]}… »")
                break
        count = 0
        for i in range(len(p.sentences)):
            if count >= per_para:
                break
            s = _narration_only(p.sentence(i))
            for rx, name in sfx_rules:
                if rx.search(s):
                    mode = DEFAULT_MODES.get(name)
                    p.after.setdefault(i, []).append(f"[bruit: {name}, {mode}]" if mode else f"[bruit: {name}]")
                    notes.append(f"bruit {name} : « {p.sentence(i)[:50]}… »")
                    count += 1
                    break
    return join(paras), notes


# --------------------------------------------------------------------------
# Méthode 2 : Claude
# --------------------------------------------------------------------------

SYSTEM_PROMPT = """Tu es ingénieur du son et réalisateur de livres audio de fiction (fantasy, aventure, \
dark fantasy). On te confie un chapitre de roman en français, découpé en phrases numérotées \
(P = paragraphe, S = phrase). Tu proposes la mise en son qui servira le récit sans jamais \
couvrir ni distraire de la voix du narrateur.

Principes :
- Les bruitages ponctuent les moments forts : combats (lames, boucliers, flèches, coups), \
événements (tonnerre, explosion, porte, chute, cloche, magie), présences (galop, hurlement, cor). \
Place-les juste APRÈS la phrase qui décrit l'action, ou AVANT si le son doit surprendre le lecteur.
- Un combat se rythme : alterne quelques sons variés, n'en mets pas à chaque phrase.
- Les ambiances posent le décor d'une scène (taverne, forêt, pluie, bataille…). Change-les quand \
le lieu ou l'atmosphère change, arrête-les (valeur « stop ») quand la scène se termine ou qu'un \
silence sert mieux le texte. La couche « musique » sert aux nappes (ex. « tension ») des passages angoissants.
- « pause » (valeur en secondes, ex. « 1.5 ») crée un silence dramatique après une révélation ou une mort.
- « voix » : pour chaque paragraphe de dialogue dont le locuteur est clair d'après le contexte, \
indique son nom (tel qu'écrit dans le roman) AVANT la première phrase de la réplique. \
N'invente pas de locuteur en cas de doute.
- Mode des bruitages : « attendre » si le son doit être entendu seul avant que la voix reprenne \
(tonnerre, explosion, cor), « fond » s'il accompagne la lecture (pas, galop), sinon « normal ».
- Pour bruit, ambiance et musique, utilise UNIQUEMENT les noms du catalogue fourni.
- Densité demandée : {densite}. Faible ≈ seulement les moments clés ; forte ≈ immersion riche.
- Liste aussi les personnages qui parlent dans ce chapitre avec une courte description vocale \
(genre, âge apparent, timbre, caractère) pour aider au choix des voix."""

SCHEMA = {
    "type": "object",
    "properties": {
        "personnages": {
            "type": "array",
            "items": {
                "type": "object",
                "properties": {"nom": {"type": "string"}, "description": {"type": "string"}},
                "required": ["nom", "description"],
                "additionalProperties": False,
            },
        },
        "indications": {
            "type": "array",
            "items": {
                "type": "object",
                "properties": {
                    "phrase": {"type": "string", "description": "identifiant, ex. P3.S2"},
                    "position": {"type": "string", "enum": ["avant", "apres"]},
                    "balise": {"type": "string", "enum": ["bruit", "ambiance", "musique", "pause", "voix"]},
                    "valeur": {"type": "string"},
                    "volume": {"anyOf": [{"type": "number"}, {"type": "null"}]},
                    "mode": {"anyOf": [{"type": "string", "enum": ["normal", "attendre", "fond"]},
                                       {"type": "null"}]},
                    "raison": {"type": "string"},
                },
                "required": ["phrase", "position", "balise", "valeur", "volume", "mode", "raison"],
                "additionalProperties": False,
            },
        },
    },
    "required": ["personnages", "indications"],
    "additionalProperties": False,
}


def _numbered(paras: list[Paragraph]) -> tuple[str, dict[str, tuple[int, int]]]:
    lines, index = [], {}
    pnum = 0
    for pi, p in enumerate(paras):
        if p.is_heading:
            lines.append(f"(titre) {p.text.lstrip('#% ').strip()}")
            continue
        pnum += 1
        for si in range(len(p.sentences)):
            sid = f"P{pnum}.S{si + 1}"
            index[sid] = (pi, si)
            lines.append(f"[{sid}] {p.sentence(si)}")
        lines.append("")
    return "\n".join(lines), index


def _tag(ind: dict) -> str | None:
    b, v = ind["balise"], (ind.get("valeur") or "").strip()
    if not v:
        return None
    if b == "pause":
        return f"[pause: {v}]"
    if b == "voix":
        return f"[voix: {v}]"
    opts = []
    if ind.get("volume") is not None:
        opts.append(f"vol={max(0.05, min(1.0, float(ind['volume']))):.2f}")
    if b == "bruit" and ind.get("mode") in ("attendre", "fond"):
        opts.append(ind["mode"])
    return f"[{b}: {', '.join([v] + opts)}]"


def annotate_claude(text: str, library: SoundLibrary, densite: str = "moyenne",
                    model: str = "claude-opus-5-5") -> tuple[str, list[str], list[dict]]:
    """Renvoie (texte annoté, notes, personnages)."""
    try:
        import anthropic
    except ImportError as e:
        raise RuntimeError("pip install anthropic") from e

    clean = TAG_RE.sub("", text)
    paras = segment(clean)
    numbered, index = _numbered(paras)
    catalogue = "\n".join(f"- {s['nom']} ({s['type']}) : {s['description']}" for s in library.catalogue())

    client = anthropic.Anthropic()
    with client.beta.messages.stream(
        model=model,
        max_tokens=32000,
        betas=["server-side-fallback-2026-07-01"],
        fallbacks="default",
        system=SYSTEM_PROMPT.format(densite=densite),
        output_config={"effort": "medium", "format": {"type": "json_schema", "schema": SCHEMA}},
        messages=[{
            "role": "user",
            "content": f"Catalogue des sons disponibles :\n{catalogue}\n\n"
                       f"Chapitre :\n<chapitre>\n{numbered}\n</chapitre>",
        }],
    ) as stream:
        msg = stream.get_final_message()

    if msg.stop_reason == "refusal":
        raise RuntimeError("Claude a décliné l'analyse de ce chapitre. Utilisez la méthode « regles » "
                           "ou annotez-le à la main.")
    if msg.stop_reason == "max_tokens":
        raise RuntimeError("Réponse tronquée : chapitre trop long, découpez-le en deux.")
    raw = next(b.text for b in msg.content if b.type == "text")
    data = json.loads(raw)

    valid_sounds = {s["nom"] for s in library.catalogue()}
    notes = []
    for ind in data.get("indications", []):
        sid = ind.get("phrase", "").strip("[] ")
        if sid not in index:
            notes.append(f"ignoré (phrase {sid} introuvable) : {ind}")
            continue
        if ind["balise"] in ("bruit", "ambiance", "musique") and ind["valeur"] not in ("stop",):
            if library.resolve_name(ind["valeur"]) is None and ind["valeur"] not in valid_sounds:
                notes.append(f"ignoré (son inconnu « {ind['valeur']} »)")
                continue
        tag = _tag(ind)
        if not tag:
            continue
        pi, si = index[sid]
        target = paras[pi].before if ind["position"] == "avant" else paras[pi].after
        target.setdefault(si, []).append(tag)
        notes.append(f"{sid} {tag} — {ind.get('raison', '')}")
    return join(paras), notes, data.get("personnages", [])
