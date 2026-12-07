#!/usr/bin/env bash
# Lance l'interface (Mac / Linux). Premier lancement : installe les dépendances.
cd "$(dirname "$0")"
if [ ! -d .venv ]; then
  python3 -m venv .venv && .venv/bin/pip install -q -r requirements.txt
fi
.venv/bin/python -m kessio_audio interface "${1:-projets/mon_roman}"
