"""Lecture du manuscrit et découpage en chapitres."""
from __future__ import annotations

import re
from dataclasses import dataclass
from pathlib import Path

CHAPTER_RE = re.compile(
    r"^\s*(?:#{1,3}\s*)?((?:chapitre|chapter|prologue|[ée]pilogue|interlude|partie)\b.*)$",
    re.IGNORECASE,
)
MD_HEADING_RE = re.compile(r"^\s*#{1,2}\s+(.+)$")


@dataclass
class Chapter:
    title: str
    text: str


def read_text(path: str | Path) -> str:
    """Lit un manuscrit .txt, .md ou .docx."""
    path = Path(path)
    if path.suffix.lower() == ".docx":
        try:
            import docx  # python-docx
        except ImportError as e:
            raise RuntimeError("Installez python-docx pour lire les fichiers .docx") from e
        d = docx.Document(str(path))
        lines = []
        for p in d.paragraphs:
            style = (p.style.name or "").lower() if p.style is not None else ""
            text = p.text.strip()
            if style.startswith(("heading 1", "titre 1", "heading 2", "titre 2")) and text:
                lines.append(f"# {text}")
            else:
                lines.append(text)
            lines.append("")  # chaque paragraphe Word = paragraphe séparé
        return "\n".join(lines)
    for enc in ("utf-8", "utf-8-sig", "cp1252", "latin-1"):
        try:
            return path.read_text(encoding=enc)
        except UnicodeDecodeError:
            continue
    raise RuntimeError(f"Impossible de lire {path}")


def split_chapters(text: str) -> list[Chapter]:
    """Découpe sur les lignes « Chapitre … », « Prologue », « # Titre »…"""
    text = text.replace("\r\n", "\n")
    chapters: list[Chapter] = []
    title, buf = None, []

    def flush():
        body = re.sub(r"\n{3,}", "\n\n", "\n".join(buf)).strip()
        if body or title:
            chapters.append(Chapter(title or "Début", body))

    for line in text.split("\n"):
        m = CHAPTER_RE.match(line) or MD_HEADING_RE.match(line)
        if m and len(line.strip()) < 120:
            if title is not None or any(l.strip() for l in buf):
                flush()
            title, buf = m.group(1).strip().strip("#").strip(), []
        else:
            buf.append(line)
    flush()
    return [c for c in chapters if c.text.strip()]
