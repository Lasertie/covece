"""Coefficients d'absorption par bande d'octave.

ATTENTION : valeurs PROVISOIRES, ordres de grandeur seulement, à remplacer par des
valeurs sourcées (normes, fiches fabricants, mesures). Chaque matériau porte un
champ `source` ; tant qu'il vaut "provisoire", les résultats qui en dépendent
restent des estimations.
"""
from __future__ import annotations

import numpy as np

BANDES_OCTAVE = np.array([63, 125, 250, 500, 1000, 2000, 4000, 8000], float)

MATERIAUX = {
    "Béton": {"alpha": [.01, .01, .01, .02, .02, .02, .03, .03], "source": "provisoire"},
    "Contreplaqué": {"alpha": [.30, .28, .22, .17, .09, .10, .11, .11], "source": "provisoire"},
    "Carton": {"alpha": [.35, .30, .20, .15, .10, .10, .10, .10], "source": "provisoire"},
    "Bâche tendue": {"alpha": [.10, .10, .12, .15, .20, .25, .25, .25], "source": "provisoire"},
    "Rideau lourd": {"alpha": [.08, .14, .35, .55, .72, .70, .65, .65], "source": "provisoire"},
    "Public": {"alpha": [.20, .35, .55, .75, .85, .90, .90, .90], "source": "provisoire"},
    "Ouvert (plein air)": {"alpha": [1.0] * 8, "source": "exact (aucune réflexion)"},
}


def alpha(nom, freqs):
    """Absorption interpolée en fréquence (log), bornée aux bandes extrêmes."""
    if nom not in MATERIAUX:
        raise KeyError(f"matériau inconnu : {nom!r}")
    a = np.asarray(MATERIAUX[nom]["alpha"], float)
    return np.interp(np.log(np.asarray(freqs, float)), np.log(BANDES_OCTAVE), a)


def coefficient_reflexion(nom, freqs):
    """Coefficient de réflexion en pression √(1 − α), sans phase (incidence aléatoire)."""
    return np.sqrt(np.clip(1 - alpha(nom, freqs), 0, 1))
