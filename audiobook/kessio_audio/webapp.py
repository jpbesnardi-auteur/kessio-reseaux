"""Interface web (Streamlit) : python -m kessio_audio interface [dossier]"""
from __future__ import annotations

import sys
import tempfile
from pathlib import Path

import streamlit as st
import yaml

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from kessio_audio.annotate import annotate_claude, annotate_rules, has_tags  # noqa: E402
from kessio_audio.audio import SR, save_wav  # noqa: E402
from kessio_audio.project import Project  # noqa: E402
from kessio_audio.render import Producer, build_m4b  # noqa: E402
from kessio_audio.script import strip_tags  # noqa: E402
from kessio_audio.sounds import SoundLibrary  # noqa: E402

st.set_page_config(page_title="Kessio Audio — roman en livre audio", page_icon="🎧", layout="wide")


def wav_bytes(x) -> bytes:
    with tempfile.TemporaryDirectory() as d:
        return save_wav(Path(d) / "a.wav", x).read_bytes()


# -- choix du projet -----------------------------------------------------------
default_dir = sys.argv[1] if len(sys.argv) > 1 else str(Path.cwd() / "projets" / "mon_roman")
with st.sidebar:
    st.title("🎧 Kessio Audio")
    folder = st.text_input("Dossier du projet", value=st.session_state.get("folder", default_dir))
    st.session_state["folder"] = folder
    exists = (Path(folder) / "projet.yaml").exists()
    if not exists:
        st.info("Nouveau projet : importez votre manuscrit.")
        up = st.file_uploader("Manuscrit (.docx, .txt, .md)", type=["docx", "txt", "md"])
        titre = st.text_input("Titre du livre")
        auteur = st.text_input("Auteur")
        if up and st.button("Créer le projet", type="primary"):
            tmp = Path(tempfile.mkdtemp()) / up.name
            tmp.write_bytes(up.getvalue())
            Project.create(folder, tmp, titre or None, auteur)
            st.rerun()
        st.stop()

project = Project(folder)
chapters = project.chapters()
library = SoundLibrary(project.sounds_dir)

with st.sidebar:
    st.caption(f"**{project.config['titre']}** — {len(chapters)} chapitres")
    for c in chapters:
        done = "✅" if project.output_for(c).exists() else ("🏷️" if has_tags(c.text) else "📄")
        st.caption(f"{done} {c.index}. {c.title}")
    st.caption("📄 texte brut · 🏷️ annoté · ✅ produit")

tab_script, tab_voix, tab_sons, tab_prod = st.tabs(
    ["✍️ Script & bruitages", "🗣️ Voix", "🔊 Sons", "🎬 Production"])

# -- 1. Script -----------------------------------------------------------------
with tab_script:
    if not chapters:
        st.warning("Aucun chapitre trouvé.")
        st.stop()
    labels = [f"{c.index}. {c.title}" for c in chapters]
    sel = st.selectbox("Chapitre", range(len(chapters)), format_func=lambda i: labels[i])
    ch = chapters[sel]
    col_a, col_b, col_c = st.columns([1, 1, 2])
    densite = col_c.select_slider("Densité des effets", ["faible", "moyenne", "forte"],
                                  value=project.config["annotation"]["densite"])
    if col_a.button("Annoter (mots-clés)", help="Gratuit, hors-ligne, approximatif"):
        ch.path.with_suffix(".bak").write_text(ch.text, encoding="utf-8")
        new, notes = annotate_rules(strip_tags(ch.text), densite)
        ch.path.write_text(new, encoding="utf-8")
        st.success(f"{len(notes)} indications posées.")
        st.rerun()
    if col_b.button("Annoter avec Claude ✨", help="Analyse fine : combats, ambiances, voix des personnages"):
        with st.spinner("Claude lit le chapitre…"):
            try:
                ch.path.with_suffix(".bak").write_text(ch.text, encoding="utf-8")
                new, notes, persos = annotate_claude(ch.text, library, densite,
                                                     project.config["annotation"]["modele_claude"])
                ch.path.write_text(new, encoding="utf-8")
                st.session_state["persos"] = persos
                st.session_state["notes"] = notes
                st.rerun()
            except Exception as e:  # noqa: BLE001
                st.error(f"Échec : {e}")
    if st.session_state.get("persos"):
        with st.expander("Personnages détectés par Claude (pour choisir les voix)", expanded=True):
            for pe in st.session_state["persos"]:
                st.markdown(f"- **{pe['nom']}** — {pe['description']}")
    if st.session_state.get("notes"):
        with st.expander("Justification des choix de Claude"):
            st.text("\n".join(st.session_state["notes"]))

    edited = st.text_area("Texte annoté (modifiable)", ch.text, height=520, key=f"txt_{ch.path.name}")
    c1, c2 = st.columns([1, 3])
    if c1.button("💾 Enregistrer", type="primary"):
        ch.path.write_text(edited, encoding="utf-8")
        st.success("Enregistré.")
    with c2.expander("Aide-mémoire des balises"):
        st.markdown("""
| Balise | Effet |
|---|---|
| `[bruit: epee]` | bruitage ponctuel |
| `[bruit: tonnerre, attendre]` | la voix attend la fin du son |
| `[bruit: galop, fond]` | joué sous la voix |
| `[bruit: coup, vol=0.5]` | volume réduit |
| `[ambiance: pluie]` … `[ambiance: stop]` | fond sonore en boucle |
| `[musique: tension]` … `[musique: stop]` | seconde nappe de fond |
| `[pause: 2]` | silence de 2 s |
| `[voix: Mirna]` | voix des répliques du paragraphe |
| `% note` | commentaire ignoré |
""")
    st.divider()
    st.subheader("Aperçu rapide")
    extrait = st.text_area("Extrait à écouter (collez quelques paragraphes avec leurs balises)",
                           edited[:800], height=150)
    if st.button("▶️ Écouter l'extrait"):
        with st.spinner("Synthèse…"):
            res = Producer(project).render_text(extrait)
        st.audio(wav_bytes(res.audio), format="audio/wav")
        for w in res.warnings:
            st.warning(w)

# -- 2. Voix -------------------------------------------------------------------
with tab_voix:
    st.markdown("Moteurs : **edge** (gratuit, voix naturelles Microsoft, Internet requis), "
                "**elevenlabs** (payant, très expressif, variable `ELEVENLABS_API_KEY`), "
                "**espeak** (hors-ligne, robotique, pour tester).")
    cfg = project.config
    moteur = st.selectbox("Moteur de voix", ["edge", "elevenlabs", "espeak"],
                          index=["edge", "elevenlabs", "espeak"].index(cfg.get("moteur_tts", "edge")))
    voix_yaml = st.text_area("Voix (narrateur, dialogue, personnages)",
                             yaml.safe_dump(cfg["voix"], allow_unicode=True, sort_keys=False), height=300)
    mix_yaml = st.text_area("Réglages de mixage", yaml.safe_dump(cfg["mix"], allow_unicode=True, sort_keys=False),
                            height=260)
    if st.button("💾 Enregistrer la configuration", type="primary"):
        try:
            cfg["moteur_tts"] = moteur
            cfg["voix"] = yaml.safe_load(voix_yaml)
            cfg["mix"] = yaml.safe_load(mix_yaml)
            project.save_config()
            st.success("Configuration enregistrée.")
        except yaml.YAMLError as e:
            st.error(f"Erreur de format : {e}")
    st.divider()
    names = ["narrateur", "dialogue"] + list((cfg["voix"].get("personnages") or {}).keys())
    who = st.selectbox("Tester une voix", names)
    phrase = st.text_input("Phrase", "Le vent se leva sur les remparts, et les lames sortirent des fourreaux.")
    if st.button("▶️ Écouter la voix"):
        with st.spinner("Synthèse…"):
            try:
                prod = Producer(project)
                x = prod.speak(phrase, prod.voice_for(who, []))
                st.audio(wav_bytes(x), format="audio/wav")
            except Exception as e:  # noqa: BLE001
                st.error(str(e))

# -- 3. Sons -------------------------------------------------------------------
with tab_sons:
    st.markdown("Sons synthétisés intégrés. **Pour un rendu pro, déposez vos propres enregistrements** "
                "(freesound.org, pixabay…) : un fichier `epee.mp3` remplace le son `epee`.")
    up = st.file_uploader("Ajouter un son personnel", type=["wav", "mp3", "ogg", "flac"],
                          accept_multiple_files=True)
    is_amb = st.checkbox("Ce sont des ambiances (boucles)")
    if up and st.button("Importer"):
        dest = project.sounds_dir / ("ambiances" if is_amb else "")
        dest.mkdir(parents=True, exist_ok=True)
        for f in up:
            (dest / f.name).write_bytes(f.getvalue())
        st.success(f"{len(up)} fichier(s) importé(s).")
        st.rerun()
    with st.expander("Générer un son réaliste avec ElevenLabs (optionnel)"):
        g_name = st.text_input("Nom du son (utilisé dans les balises)", "epee")
        g_desc = st.text_input("Description (en anglais de préférence)", "two steel swords clashing violently, medieval duel")
        g_dur = st.number_input("Durée (s)", 0.5, 22.0, 2.0)
        if st.button("Générer"):
            try:
                st.success(f"Créé : {library.generate_elevenlabs(g_name, g_desc, g_dur)}")
            except Exception as e:  # noqa: BLE001
                st.error(str(e))
    for kind in ("bruit", "ambiance"):
        st.subheader("Bruitages" if kind == "bruit" else "Ambiances")
        items = [s for s in library.catalogue() if s["type"] == kind]
        cols = st.columns(3)
        for i, s in enumerate(items):
            with cols[i % 3]:
                st.markdown(f"**{s['nom']}** — {s['description']} · _{s['source']}_")
                if st.button("▶️", key=f"play_{s['nom']}"):
                    x = library.get(s["nom"])
                    st.audio(wav_bytes(x[: SR * 8]), format="audio/wav")

# -- 4. Production -------------------------------------------------------------
with tab_prod:
    labels = [f"{c.index}. {c.title}" for c in chapters]
    chosen = st.multiselect("Chapitres à produire", range(len(chapters)), default=list(range(len(chapters))),
                            format_func=lambda i: labels[i])
    if st.button("🎬 Produire", type="primary"):
        bar = st.progress(0.0)
        for n, i in enumerate(chosen):
            c = chapters[i]
            prod = Producer(project, progress=lambda f, msg, n=n: bar.progress(
                min(1.0, (n + f) / len(chosen)), text=f"{c.title} — {msg}"))
            try:
                out, res = prod.render_chapter(c)
                st.success(f"{c.title} : {res.duration / 60:.1f} min")
                for w in res.warnings:
                    st.warning(w)
            except Exception as e:  # noqa: BLE001
                st.error(f"{c.title} : {e}")
        bar.empty()
    st.divider()
    for c in chapters:
        f = project.output_for(c)
        if f.exists():
            st.markdown(f"**{c.index}. {c.title}**")
            st.audio(f.read_bytes(), format="audio/mp3")
            st.download_button("Télécharger le MP3", f.read_bytes(), f.name, key=f"dl_{f.name}")
    st.divider()
    st.markdown("Ajoutez `couverture.jpg` dans le dossier du projet pour l'intégrer au livre.")
    if st.button("📚 Assembler le livre complet (.m4b avec chapitres)"):
        try:
            out = build_m4b(project)
            st.download_button("Télécharger le livre audio", out.read_bytes(), out.name)
        except Exception as e:  # noqa: BLE001
            st.error(str(e))
