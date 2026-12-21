#!/bin/bash
# Double-cliquez sur ce fichier dans le Finder pour ouvrir Kessio Audio (Mac).
cd "$(dirname "$0")"

# Homebrew installe ses outils ici (Mac Apple Silicon ou Intel)
export PATH="/opt/homebrew/bin:/usr/local/bin:$PATH"

manque=0
if ! command -v ffmpeg >/dev/null 2>&1; then
  echo "❌ ffmpeg n'est pas installé."
  manque=1
fi
PY=""
for p in python3.13 python3.12 python3.11 python3; do
  if command -v $p >/dev/null 2>&1 && $p -c 'import sys; sys.exit(0 if sys.version_info >= (3, 10) else 1)' 2>/dev/null; then
    PY=$p; break
  fi
done
if [ -z "$PY" ]; then
  echo "❌ Python 3.10 ou plus récent n'est pas installé."
  manque=1
fi
if [ $manque = 1 ]; then
  echo ""
  echo "Ouvrez l'application Terminal et collez ces deux lignes :"
  echo '  /bin/bash -c "$(curl -fsSL https://raw.githubusercontent.com/Homebrew/install/HEAD/install.sh)"'
  echo "  brew install python ffmpeg"
  echo ""
  echo "Puis double-cliquez de nouveau sur « Lancer Kessio Audio »."
  read -n 1 -s -r -p "Appuyez sur une touche pour fermer…"
  exit 1
fi

if [ ! -x .venv/bin/python ]; then
  echo "Première utilisation : installation (quelques minutes)…"
  "$PY" -m venv .venv && .venv/bin/pip install -q --upgrade pip && .venv/bin/pip install -q -r requirements.txt || {
    echo "❌ L'installation a échoué."; read -n 1 -s -r -p "Appuyez sur une touche…"; exit 1; }
fi

mkdir -p projets
echo "✅ Kessio Audio s'ouvre dans votre navigateur. Laissez cette fenêtre ouverte pendant l'utilisation."
.venv/bin/python -m kessio_audio interface "projets/mon_roman"
