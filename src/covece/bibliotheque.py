"""Bibliothèque ouverte : modèles d'autres marques, d'après les fiches publiées.

Chaque entrée cite sa source. Seules les caractéristiques publiées par le fabricant sont
reprises (dimensions, masse, couverture nominale) ; ce qui n'est pas publié est marqué
« estimé ». Aucune donnée de Composer ici (voir CLAUDE.md, licence).
"""
from __future__ import annotations

from .modele import ModeleEnceinte

MANUEL_MTD = ("L-Acoustics, MTD Line Operator Manual (MTD108a, MTD112b, MTD115b), "
              "version 1.2, décembre 2004")

MODELES = {
    "L-Acoustics MTD112b": ModeleEnceinte(
        "L-Acoustics MTD112b", "enceinte", hauteur=0.54, largeur=0.41, profondeur=0.375,
        masse_kg=27.5, angles_permis=[], couverture_h=85.0, couverture_v=85.0,
        f_controle=1000.0, rejet_arriere_db=-15.0,
        origine=f"{MANUEL_MTD} : coaxiale 12\" + 1,4\", directivité axisymétrique 85° "
                "(±20°) à -6 dB, 540 × 410 × 375 mm, 27,5 kg. Estimés (non publiés) : "
                "fréquence au-dessus de laquelle la couverture est tenue (1 kHz), rejet "
                "arrière (-15 dB)."),
}
