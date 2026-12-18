#!/bin/sh
# Lance COVECE depuis le dossier du projet (environnement .venv).
#   ./lancer.sh                    application
#   ./lancer.sh projet.scene.json  ouvrir un projet
# Installation préalable : python3 -m venv .venv && .venv/bin/pip install -e ".[dev]"
cd "$(dirname "$0")" || exit 1
# Un PySide6 installé ailleurs (~/.local) peut provoquer une erreur de symbole Qt.
unset LD_LIBRARY_PATH PYTHONPATH
if [ ! -x .venv/bin/python ]; then
  echo "Environnement absent : python3 -m venv .venv && .venv/bin/pip install -e '.[dev]'" >&2
  exit 1
fi
exec .venv/bin/python -m covece "$@"
