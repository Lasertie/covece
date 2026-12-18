"""Réglages utilisateur persistants (~/.config/covece/config.json).

Ancien emplacement (avant le nom COVECE) : ~/.config/scene-sonore/config.json. Il est lu
tant que le nouveau fichier n'existe pas ; la première écriture crée le nouveau fichier
avec son contenu. L'ancien fichier n'est jamais modifié ni supprimé."""
from __future__ import annotations

import json
import os
from pathlib import Path


def _base():
    return Path(os.environ.get("XDG_CONFIG_HOME", Path.home() / ".config"))


def chemin():
    return _base() / "covece" / "config.json"


def ancien_chemin():
    return _base() / "scene-sonore" / "config.json"


def lire():
    for p in (chemin(), ancien_chemin()):
        if p.exists():
            try:
                return json.loads(p.read_text(encoding="utf-8"))
            except (OSError, ValueError):
                return {}
    return {}


def ecrire(**valeurs):
    d = lire()
    d.update(valeurs)
    p = chemin()
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(json.dumps(d, ensure_ascii=False, indent=2), encoding="utf-8")
