# 🎧 Kessio Audio : votre roman en livre audio, avec bruitages

L'application lit votre manuscrit, le découpe en chapitres et pose les bruitages et les ambiances : lames qui s'entrechoquent, tonnerre, galop, taverne, pluie… Elle fait lire le texte par des voix de synthèse (une voix par personnage si vous le souhaitez), mixe le tout et produit un MP3 par chapitre, puis un livre audio `.m4b` complet avec ses chapitres.

```
manuscrit.docx ─► chapitres ─► balises de bruitage ─► voix + sons + ambiances ─► MP3 / M4B
                               (auto ou Claude,          (mixage, baisse auto
                                relues par vous)          de l'ambiance sous la voix)
```

## 1. Installation

### Sur Mac
1. **Une seule fois**, ouvrez l'application **Terminal** (dans Applications › Utilitaires) et collez ces deux lignes, l'une après l'autre :
   ```bash
   /bin/bash -c "$(curl -fsSL https://raw.githubusercontent.com/Homebrew/install/HEAD/install.sh)"
   brew install python ffmpeg
   ```
   La première ligne installe Homebrew : elle demande votre mot de passe de session, et rien ne s'affiche pendant que vous le tapez, c'est normal.
2. Double-cliquez sur **`Lancer Kessio Audio.command`**. Si le Mac refuse de l'ouvrir (« développeur non identifié »), faites un clic droit sur le fichier, puis **Ouvrir**, puis **Ouvrir**.
3. Au premier lancement, les dépendances s'installent pendant quelques minutes, puis l'interface s'ouvre dans votre navigateur. Laissez la fenêtre du Terminal ouverte pendant que vous travaillez.

### Sur Windows / Linux
Installez Python 3.10 ou plus récent et ffmpeg (`winget install ffmpeg` sous Windows), puis double-cliquez sur `lancer.bat` (Windows) ou lancez `./lancer.sh` (Linux).

## 2. Utilisation avec l'interface (recommandé)

1. **Barre latérale.** Choisissez un dossier de projet, importez votre manuscrit (`.docx`, `.txt` ou `.md`), puis cliquez sur *Créer le projet*. Les chapitres sont détectés automatiquement à partir des lignes « Chapitre … », « Prologue », « Épilogue » et des titres Word.
2. **✍️ Script & bruitages.** Pour chaque chapitre, deux boutons posent les balises :
   - *Annoter (mots-clés)* : gratuit et hors-ligne, mais approximatif ;
   - *Annoter avec Claude ✨* : Claude lit le chapitre comme un ingénieur du son. Il rythme les combats, change d'ambiance à chaque changement de scène, ajoute des silences dramatiques et indique **qui parle** dans les dialogues. Il liste aussi les personnages avec une description de leur voix.

   Vous relisez et corrigez ensuite le texte annoté, puis vous **écoutez un extrait** avant de lancer la production.
3. **🗣️ Voix.** Choisissez la voix du narrateur, celle des dialogues et une voix par personnage, puis testez chacune.
4. **🔊 Sons.** Écoutez les 34 sons intégrés et importez vos propres enregistrements.
5. **🎬 Production.** Générez les chapitres, écoutez-les, téléchargez-les, puis assemblez le livre `.m4b`. Pour ajouter une couverture, placez `couverture.jpg` dans le dossier du projet.

## 3. Les balises

Le texte de votre roman n'est **jamais modifié**. On y ajoute seulement des balises entre crochets :

| Balise | Effet |
|---|---|
| `[bruit: epee]` | bruitage ponctuel à cet endroit |
| `[bruit: tonnerre, attendre]` | la voix attend la fin du son avant de reprendre |
| `[bruit: galop, fond]` | joué sous la voix, sans pause |
| `[bruit: coup, vol=0.5]` | volume réduit de moitié |
| `[ambiance: taverne]` … `[ambiance: stop]` | fond sonore en boucle, avec fondus |
| `[musique: tension]` … `[musique: stop]` | seconde nappe, indépendante de l'ambiance |
| `[pause: 2]` | silence de 2 secondes |
| `[voix: Mirna]` | les répliques du paragraphe sont lues par la voix de Mirna |
| `[narrateur: Mirna]` | narration à la première personne lue par Mirna |
| `% une note` | commentaire ignoré à la lecture |

Exemple :

```
[ambiance: bataille] Les deux armées se heurtèrent dans un fracas de fer. [bruit: combat_epees]

[voix: Kragnar] — Tenez la ligne ! [bruit: corne, attendre]

Une flèche siffla à son oreille. [bruit: fleche] Il leva son bouclier juste à temps. [bruit: bouclier]

Puis le silence retomba sur la plaine. [ambiance: stop] [pause: 2]
```

Les dialogues sont reconnus tout seuls, qu'ils commencent par un tiret cadratin (« — ») ou qu'ils soient entre guillemets (« … »).

## 4. Les voix

| Moteur | Prix | Qualité | Réglage |
|---|---|---|---|
| `edge` (par défaut) | gratuit | voix neuronales naturelles, Internet requis | aucun |
| `elevenlabs` | payant | la plus expressive, idéale pour la fantasy | variable `ELEVENLABS_API_KEY` |
| `espeak` | gratuit | robotique, hors-ligne, pour tester | installer `espeak-ng` |

Voici un exemple de configuration dans `projet.yaml` (modifiable aussi dans l'onglet Voix) :

```yaml
moteur_tts: edge
voix:
  narrateur: {id: fr-FR-HenriNeural, vitesse: "-5%"}
  dialogue: fr-FR-RemyMultilingualNeural
  personnages:
    Mirna: fr-FR-DeniseNeural
    Kragnar: {id: fr-FR-HenriNeural, hauteur: "-15Hz", vitesse: "-10%"}   # voix plus grave
    Elias: {id: fr-CA-AntoineNeural}
    Iraskhor: {id: "VOIX_ELEVENLABS_ID", moteur: elevenlabs}             # un moteur différent par personnage
```

Pour lister toutes les voix françaises Edge : `python -m kessio_audio voix`.

Chaque phrase synthétisée est **mise en cache**. Quand vous corrigez un bruitage, seules les phrases modifiées sont régénérées : vous ne payez pas deux fois la même phrase sur ElevenLabs.

## 5. Les sons

Les **34 sons intégrés** sont synthétisés par le programme. Ils fonctionnent immédiatement, sans aucun fichier.

- **Bruitages** : epee, combat_epees, degainer, coup, bouclier, fleche, explosion, tonnerre, pas, galop, porte, porte_claque, coeur, magie, cloche, verre, chute, grondement, plouf, hurlement, corne, tambours, clameur.
- **Ambiances** : pluie, vent, feu, foret, nuit, bataille, taverne, mer, grotte, village, tension.
- **Synonymes acceptés** : lame, orage, cheval, loup, sortilège, auberge…

**Pour un rendu professionnel, remplacez-les par de vrais enregistrements.** Déposez `epee.mp3` dans `sons/` et il remplace automatiquement le son synthétisé. Si vous déposez plusieurs variantes (`epee_1.wav`, `epee_2.wav`…), elles sont alternées pour éviter l'effet répétitif. Les ambiances vont dans `sons/ambiances/`. Vous pouvez aussi créer de **nouveaux sons** : `dragon.mp3` donne la balise `[bruit: dragon]`.

Où trouver des sons libres de droits : [freesound.org](https://freesound.org) (licence CC0), [pixabay.com/sound-effects](https://pixabay.com/sound-effects), et les bundles gratuits de [sonniss.com](https://sonniss.com/gameaudiogdc).

Vous pouvez aussi générer un son par IA avec ElevenLabs (option payante) :

```bash
python -m kessio_audio sons projets/mon_roman --generer dragon --description "huge dragon roar, cave reverb" --duree 4
```

## 6. Annotation par Claude

L'annotation par Claude demande un compte sur la plateforme Claude (console.anthropic.com) :

```bash
ant auth login        # connexion par le navigateur, ou bien : export ANTHROPIC_API_KEY=...
```

Elle utilise le modèle `claude-opus-5-5`, que vous pouvez changer dans `projet.yaml` → `annotation.modele_claude`. À titre indicatif, un chapitre de 5 000 mots coûte quelques centimes.

## 7. Ligne de commande (optionnel)

```bash
python -m kessio_audio nouveau projets/kessio -m Kessio.docx --titre "Kessio" --auteur "JP"
python -m kessio_audio annoter projets/kessio --methode claude --densite moyenne
python -m kessio_audio essai-voix projets/kessio Kragnar "Tenez la ligne !"
python -m kessio_audio produire projets/kessio --chapitre 1-3
python -m kessio_audio produire projets/kessio --m4b          # tous les chapitres + livre complet
python -m kessio_audio sons --exporter mes_sons               # exporte les sons intégrés en .wav
```

## 8. Réglages du mixage (`projet.yaml` → `mix`)

| Réglage | Défaut | Rôle |
|---|---|---|
| `volume_bruits` | 0.7 | volume des bruitages |
| `volume_ambiance` | 0.18 | volume des ambiances |
| `ducking` | 0.45 | part de l'ambiance conservée quand quelqu'un parle |
| `pause_paragraphe` | 0.7 s | silence entre deux paragraphes |
| `ecart_bruit` | 0.5 s | délai avant que la voix reprenne après un bruitage |
| `loudness` | -18 LUFS | volume final normalisé, adapté aux plateformes de livres audio |

## Organisation d'un projet

```
projets/mon_roman/
├── projet.yaml        configuration (voix, mixage)
├── manuscrit/         copie du manuscrit d'origine
├── script/            un fichier .txt annoté par chapitre (à relire / corriger)
├── sons/              vos bruitages ; sons/ambiances/ pour les boucles
├── sortie/            MP3 par chapitre + livre .m4b
└── couverture.jpg     (optionnel)
```

## Tests

```bash
python -m pytest -q tests
```
