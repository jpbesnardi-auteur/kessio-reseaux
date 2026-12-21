"""Projet de livre audio : configuration, chapitres, chemins."""
from __future__ import annotations

import copy
import re
import shutil
from dataclasses import dataclass
from pathlib import Path

import yaml

from .manuscript import read_text, split_chapters
from .sounds import slug

DEFAULT_CONFIG = {
    "titre": "Mon roman",
    "auteur": "",
    "moteur_tts": "edge",          # edge | elevenlabs | espeak
    "voix": {
        # Voix Microsoft Edge françaises : fr-FR-HenriNeural, fr-FR-RemyMultilingualNeural,
        # fr-FR-DeniseNeural, fr-FR-EloiseNeural, fr-FR-VivienneMultilingualNeural,
        # fr-CA-AntoineNeural, fr-CA-SylvieNeural, fr-BE-GerardNeural, fr-CH-FabriceNeural…
        "narrateur": {"id": "fr-FR-HenriNeural", "vitesse": "-5%"},
        "dialogue": "fr-FR-RemyMultilingualNeural",
        "personnages": {
            # "Mirna": "fr-FR-DeniseNeural",
            # "Kragnar": {"id": "fr-FR-HenriNeural", "hauteur": "-12Hz", "vitesse": "-10%"},
        },
    },
    "mix": {
        "volume_bruits": 0.7,
        "volume_ambiance": 0.18,
        "volume_musique": 0.15,
        "ducking": 0.45,            # part du volume d'ambiance conservée pendant la voix
        "pause_phrase": 0.25,
        "pause_paragraphe": 0.7,
        "pause_fin_chapitre": 2.0,
        "ecart_bruit": 0.5,         # avance de la voix après un bruitage « normal » (s)
        "fondu_ambiance": 2.0,
        "loudness": -18,            # LUFS visés à l'export
        "debit_mp3": "128k",
    },
    "annotation": {
        "modele_claude": "claude-opus-5-5",
        "densite": "moyenne",       # faible | moyenne | forte
    },
}


def deep_merge(base: dict, over: dict) -> dict:
    out = copy.deepcopy(base)
    for k, v in (over or {}).items():
        if isinstance(v, dict) and isinstance(out.get(k), dict):
            out[k] = deep_merge(out[k], v)
        else:
            out[k] = v
    return out


@dataclass
class ChapterFile:
    index: int
    title: str
    path: Path

    @property
    def text(self) -> str:
        return self.path.read_text(encoding="utf-8")


class Project:
    def __init__(self, root: str | Path):
        self.root = Path(root)
        if not (self.root / "projet.yaml").exists():
            raise FileNotFoundError(f"Pas de projet dans {self.root} (projet.yaml manquant)")
        self.config = deep_merge(DEFAULT_CONFIG,
                                 yaml.safe_load((self.root / "projet.yaml").read_text(encoding="utf-8")) or {})

    # -- création -------------------------------------------------------------
    @classmethod
    def create(cls, root: str | Path, manuscript: str | Path | None = None,
               title: str | None = None, author: str = "") -> "Project":
        root = Path(root)
        for d in ("script", "sons/ambiances", "sortie", "manuscrit"):
            (root / d).mkdir(parents=True, exist_ok=True)
        cfg = copy.deepcopy(DEFAULT_CONFIG)
        cfg["titre"] = title or (Path(manuscript).stem if manuscript else root.name)
        cfg["auteur"] = author
        if not (root / "projet.yaml").exists():
            (root / "projet.yaml").write_text(
                "# Configuration du livre audio — modifiable à la main ou depuis l'interface\n"
                + yaml.safe_dump(cfg, allow_unicode=True, sort_keys=False), encoding="utf-8")
        (root / "sons" / "LISEZMOI.txt").write_text(
            "Déposez ici vos propres bruitages (wav, mp3, ogg, flac).\n"
            "Le nom du fichier = le nom utilisé dans les balises : epee.wav -> [bruit: epee].\n"
            "Plusieurs variantes : epee_1.wav, epee_2.wav… (alternées automatiquement).\n"
            "Les ambiances en boucle vont dans sons/ambiances/ (ex. pluie.mp3 -> [ambiance: pluie]).\n"
            "Sources libres de droits : freesound.org (licence CC0), pixabay.com/sound-effects, sonniss.com (GDC bundles).\n",
            encoding="utf-8")
        p = cls(root)
        if manuscript:
            p.import_manuscript(manuscript)
        return p

    def import_manuscript(self, manuscript: str | Path, overwrite: bool = False) -> list[ChapterFile]:
        manuscript = Path(manuscript)
        dest = self.root / "manuscrit" / manuscript.name
        if manuscript.resolve() != dest.resolve():
            shutil.copy(manuscript, dest)
        chapters = split_chapters(read_text(manuscript))
        script_dir = self.root / "script"
        if overwrite:
            for f in script_dir.glob("*.txt"):
                f.unlink()
        for i, ch in enumerate(chapters, 1):
            f = script_dir / f"{i:02d}_{slug(ch.title)[:40] or 'chapitre'}.txt"
            if not f.exists():
                f.write_text(f"# {ch.title}\n\n{ch.text}\n", encoding="utf-8")
        return self.chapters()

    # -- accès ----------------------------------------------------------------
    def save_config(self) -> None:
        (self.root / "projet.yaml").write_text(
            yaml.safe_dump(self.config, allow_unicode=True, sort_keys=False), encoding="utf-8")

    def chapters(self) -> list[ChapterFile]:
        out = []
        for f in sorted((self.root / "script").glob("*.txt")):
            m = re.match(r"(\d+)_", f.name)
            first = f.read_text(encoding="utf-8").lstrip().split("\n", 1)[0]
            title = first.lstrip("#").strip() if first.startswith("#") else f.stem
            out.append(ChapterFile(int(m.group(1)) if m else len(out) + 1, title, f))
        return out

    def chapter(self, index: int) -> ChapterFile:
        for c in self.chapters():
            if c.index == index:
                return c
        raise KeyError(f"Chapitre {index} introuvable")

    @property
    def sounds_dir(self) -> Path:
        return self.root / "sons"

    @property
    def output_dir(self) -> Path:
        return self.root / "sortie"

    @property
    def cache_dir(self) -> Path:
        return self.root / ".cache" / "tts"

    def output_for(self, ch: ChapterFile) -> Path:
        return self.output_dir / f"{ch.path.stem}.mp3"
