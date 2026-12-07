"""Ligne de commande : python -m kessio_audio <commande> …"""
from __future__ import annotations

import argparse
import subprocess
import sys
from pathlib import Path


def _progress(frac: float, msg: str) -> None:
    bar = "█" * int(frac * 30)
    sys.stderr.write(f"\r[{bar:<30}] {int(frac * 100):3d}%  {msg[:60]:<60}")
    sys.stderr.flush()


def _select(project, chapitre: str | None):
    chs = project.chapters()
    if not chapitre or chapitre == "tous":
        return chs
    wanted = set()
    for part in chapitre.split(","):
        if "-" in part:
            a, b = part.split("-")
            wanted |= set(range(int(a), int(b) + 1))
        else:
            wanted.add(int(part))
    return [c for c in chs if c.index in wanted]


def cmd_nouveau(a):
    from .project import Project
    p = Project.create(a.dossier, a.manuscrit, a.titre, a.auteur or "")
    chs = p.chapters()
    print(f"Projet créé dans {p.root}")
    print(f"{len(chs)} chapitre(s) détecté(s) :")
    for c in chs:
        print(f"  {c.index:2d}. {c.title}  ({len(c.text.split())} mots)")
    print("\nÉtape suivante : python -m kessio_audio annoter", a.dossier)


def cmd_annoter(a):
    from .annotate import annotate_claude, annotate_rules, has_tags
    from .project import Project
    from .sounds import SoundLibrary
    p = Project(a.dossier)
    lib = SoundLibrary(p.sounds_dir)
    densite = a.densite or p.config["annotation"]["densite"]
    for ch in _select(p, a.chapitre):
        text = ch.text
        if has_tags(text) and not a.ecraser:
            print(f"- {ch.title} : déjà annoté (utilisez --ecraser pour refaire)")
            continue
        if a.methode == "claude":
            print(f"- {ch.title} : analyse par Claude…", flush=True)
            new, notes, persos = annotate_claude(text, lib, densite, p.config["annotation"]["modele_claude"])
            if persos:
                print("  Personnages :")
                for pe in persos:
                    print(f"    · {pe['nom']} — {pe['description']}")
        else:
            from .script import strip_tags
            new, notes = annotate_rules(strip_tags(text), densite)
        ch.path.with_suffix(".bak").write_text(text, encoding="utf-8")
        ch.path.write_text(new, encoding="utf-8")
        print(f"- {ch.title} : {len(notes)} indication(s) posée(s) -> {ch.path}")
        if a.details:
            for n in notes:
                print("    ", n)


def cmd_produire(a):
    from .project import Project
    from .render import Producer, build_m4b
    p = Project(a.dossier)
    if a.moteur:
        p.config["moteur_tts"] = a.moteur
    prod = Producer(p, progress=_progress)
    for ch in _select(p, a.chapitre):
        print(f"\n▶ {ch.title}")
        out, res = prod.render_chapter(ch)
        sys.stderr.write("\n")
        print(f"  {out}  ({res.duration / 60:.1f} min, {len(res.cues)} effets)")
        for w in res.warnings:
            print("  ⚠", w)
    if a.m4b:
        print("\nAssemblage du livre complet…")
        print("  ", build_m4b(p))


def cmd_sons(a):
    from .audio import save_wav
    from .sounds import SoundLibrary
    folder = Path(a.dossier) / "sons" if a.dossier else None
    lib = SoundLibrary(folder)
    if a.exporter:
        files = lib.export_all(a.exporter)
        print(f"{len(files)} sons écrits dans {a.exporter}")
        return
    if a.ecouter:
        x = lib.get(a.ecouter)
        if x is None:
            sys.exit(f"Son inconnu : {a.ecouter}")
        print(save_wav(f"{a.ecouter}.wav", x))
        return
    if a.generer:
        out = lib.generate_elevenlabs(a.generer, a.description or a.generer, a.duree)
        print(f"Son généré : {out}")
        return
    for s in lib.catalogue():
        print(f"  {s['type']:<9} {s['nom']:<15} {s['description']}  [{s['source']}]")


def cmd_voix(a):
    try:
        out = subprocess.run([sys.executable, "-m", "edge_tts", "--list-voices"],
                             capture_output=True, text=True, check=True).stdout
    except Exception as e:  # noqa: BLE001
        sys.exit(f"Impossible de lister les voix Edge : {e}")
    for line in out.splitlines():
        if line.startswith(("Name", "----")) or line.split(" ")[0].startswith(a.langue):
            print(line)


def cmd_essai_voix(a):
    from .audio import export
    from .project import Project
    from .render import Producer
    p = Project(a.dossier)
    prod = Producer(p)
    warnings = []
    x = prod.speak(a.texte, prod.voice_for(a.voix, warnings))
    out = export(p.output_dir / f"essai_{a.voix}.mp3", x, loudness=None)
    print(out, *warnings, sep="\n")


def cmd_interface(a):
    app = Path(__file__).with_name("webapp.py")
    args = [sys.executable, "-m", "streamlit", "run", str(app), "--server.port", str(a.port)]
    if a.dossier:
        args += ["--", a.dossier]
    subprocess.run(args)


def main(argv=None):
    ap = argparse.ArgumentParser(prog="kessio_audio", description="Roman -> livre audio avec bruitages")
    sub = ap.add_subparsers(dest="cmd", required=True)

    s = sub.add_parser("nouveau", help="créer un projet à partir d'un manuscrit (.txt, .md, .docx)")
    s.add_argument("dossier")
    s.add_argument("--manuscrit", "-m")
    s.add_argument("--titre")
    s.add_argument("--auteur")
    s.set_defaults(func=cmd_nouveau)

    s = sub.add_parser("annoter", help="poser automatiquement les balises de bruitage")
    s.add_argument("dossier")
    s.add_argument("--chapitre", "-c", help="ex. 3, 1-5, 2,4 ou tous (défaut)")
    s.add_argument("--methode", choices=["regles", "claude"], default="regles")
    s.add_argument("--densite", choices=["faible", "moyenne", "forte"])
    s.add_argument("--ecraser", action="store_true", help="refaire même si déjà annoté")
    s.add_argument("--details", action="store_true")
    s.set_defaults(func=cmd_annoter)

    s = sub.add_parser("produire", help="générer l'audio des chapitres")
    s.add_argument("dossier")
    s.add_argument("--chapitre", "-c")
    s.add_argument("--moteur", choices=["edge", "elevenlabs", "espeak"])
    s.add_argument("--m4b", action="store_true", help="assembler le livre complet (.m4b avec chapitres)")
    s.set_defaults(func=cmd_produire)

    s = sub.add_parser("sons", help="lister / écouter / générer des bruitages")
    s.add_argument("dossier", nargs="?")
    s.add_argument("--ecouter", metavar="NOM")
    s.add_argument("--exporter", metavar="DOSSIER")
    s.add_argument("--generer", metavar="NOM", help="créer un son avec ElevenLabs")
    s.add_argument("--description", help="description du son à générer (en anglais de préférence)")
    s.add_argument("--duree", type=float)
    s.set_defaults(func=cmd_sons)

    s = sub.add_parser("voix", help="lister les voix Edge disponibles")
    s.add_argument("--langue", default="fr-")
    s.set_defaults(func=cmd_voix)

    s = sub.add_parser("essai-voix", help="écouter une voix du projet")
    s.add_argument("dossier")
    s.add_argument("voix", help="narrateur, dialogue ou nom d'un personnage")
    s.add_argument("texte", nargs="?", default="Le vent se leva sur les remparts, et les lames sortirent des fourreaux.")
    s.set_defaults(func=cmd_essai_voix)

    s = sub.add_parser("interface", help="ouvrir l'interface web")
    s.add_argument("dossier", nargs="?")
    s.add_argument("--port", type=int, default=8501)
    s.set_defaults(func=cmd_interface)

    a = ap.parse_args(argv)
    a.func(a)


if __name__ == "__main__":
    main()
