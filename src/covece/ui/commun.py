"""Éléments communs aux vues : palettes, couleurs, géométrie de dessin."""
from __future__ import annotations

import numpy as np

from .. import calcul

PALETTE_NIVEAU = "CET-R4"
PALETTE_INTERF = "CET-D1A"
COUL_LA = (255, 255, 255)
COUL_SUB = (255, 170, 0)
COUL_ENCEINTE = (90, 230, 140)
COUL_AUDITEUR = (255, 60, 200)
COUL_MESURE = (80, 220, 255)


def rect(x0, y0, x1, y1):
    return np.array([x0, x1, x1, x0, x0]), np.array([y0, y0, y1, y1, y0])


def contour_plateau(sc):
    """Coins du plateau d'une scène, en coordonnées de salle (x, y)."""
    l, p, av = sc.plateau_largeur, sc.plateau_profondeur, sc.plateau_avant
    coins = [(-l / 2, av - p), (l / 2, av - p), (l / 2, av), (-l / 2, av), (-l / 2, av - p)]
    return np.array([calcul.vers_salle(sc, x, y)[:2] for x, y in coins])


def boite(centre_avant_haut, axe, haut, largeur, hauteur, profondeur):
    """Sommets et faces d'une boîte orientée (face avant à partir de l'arête avant haute)."""
    lat = np.cross(axe, haut)
    p = np.asarray(centre_avant_haut, float)
    coins = []
    for a in (0, -profondeur):
        for b in (0, -hauteur):
            for c in (-largeur / 2, largeur / 2):
                coins.append(p + a * axe + b * haut + c * lat)
    v = np.array(coins)
    f = np.array([[0, 1, 3], [0, 3, 2], [4, 6, 7], [4, 7, 5], [0, 4, 5], [0, 5, 1],
                  [2, 3, 7], [2, 7, 6], [0, 2, 6], [0, 6, 4], [1, 5, 7], [1, 7, 3]])
    return v, f


COUL_OBSTACLE = (170, 170, 170)
COUL_CDG = (255, 80, 80)


def coins_obstacle(o):
    """Quatre coins au sol (x, y) d'un obstacle tourné, dans l'ordre du contour."""
    t = np.radians(o.rotation)
    ex = np.array([np.cos(t), -np.sin(t)])
    ey = np.array([np.sin(t), np.cos(t)])
    c = np.array([o.x, o.y])
    return np.array([c + sx * o.largeur / 2 * ex + sy * o.profondeur / 2 * ey
                     for sx, sy in ((-1, -1), (1, -1), (1, 1), (-1, 1))])


def maillage_prisme(coins, z0, z1):
    """Sommets et faces d'un prisme droit de base `coins` (4 points), de z0 à z1."""
    v = np.array([[x, y, z] for z in (z0, z1) for x, y in coins])
    f = np.array([[0, 1, 2], [0, 2, 3], [4, 6, 5], [4, 7, 6], [0, 1, 5], [0, 5, 4],
                  [1, 2, 6], [1, 6, 5], [2, 3, 7], [2, 7, 6], [3, 0, 4], [3, 4, 7]])
    return v, f


def dessin_accroche(lp):
    """Points de l'accroche estimée en coordonnées de salle, ou None.
    Clés possibles : flybar (4, 3), cdg (3,), pivot (3,), avant (3,), arriere (3,)."""
    from .. import accroche
    e = lp.accroche
    if e is None:
        return None
    acc = lp.modules[0].haut_avant
    res = {}
    for cle, p in e.points.items():
        res[cle] = accroche.vers_monde(np.asarray(p), acc, lp.azimut, e.basculement)
    return res


# --- Tailles : petits écrans, grandes polices, mise à l'échelle du bureau ------------------

def corps_defilant(dialogue):
    """Met le contenu d'un dialogue dans une zone qui défile si elle ne tient pas à l'écran.
    Renvoie (corps, pied) : deux QVBoxLayout ; le pied (boutons) reste toujours visible."""
    from PySide6 import QtWidgets
    lay = QtWidgets.QVBoxLayout(dialogue)
    zone = QtWidgets.QScrollArea()
    zone.setWidgetResizable(True)
    zone.setFrameShape(QtWidgets.QFrame.NoFrame)
    interieur = QtWidgets.QWidget()
    corps = QtWidgets.QVBoxLayout(interieur)
    corps.setContentsMargins(0, 0, 0, 0)
    zone.setWidget(interieur)
    lay.addWidget(zone, 1)
    pied = QtWidgets.QVBoxLayout()
    lay.addLayout(pied)
    dialogue._zone_defilante = zone
    return corps, pied


def assouplir(racine, largeur_max=260):
    """Évite qu'un texte long impose sa largeur : les étiquettes trop larges passent à la
    ligne, les listes déroulantes ne s'élargissent plus sur leur plus long choix (le texte
    complet reste dans la liste et l'infobulle)."""
    from PySide6 import QtWidgets
    for lab in racine.findChildren(QtWidgets.QLabel):
        if not lab.wordWrap() and lab.minimumSizeHint().width() > largeur_max \
                and not isinstance(lab.parent(), QtWidgets.QStatusBar):
            lab.setWordWrap(True)
    for c in racine.findChildren(QtWidgets.QComboBox):
        if c.sizeAdjustPolicy() == QtWidgets.QComboBox.AdjustToMinimumContentsLengthWithIcon \
                or c.sizeHint().width() <= largeur_max:
            continue  # déjà réglée, ou assez courte : on n'y touche pas
        c.setSizeAdjustPolicy(QtWidgets.QComboBox.AdjustToMinimumContentsLengthWithIcon)
        c.setMinimumContentsLength(min(c.minimumContentsLength() or 12, 18))


def ajuster_taille(fenetre, largeur, hauteur):
    """Taille voulue, agrandie jusqu'à la taille utile du contenu mais jamais plus grande
    que 95 % de l'écran disponible (le contenu défile alors)."""
    from PySide6 import QtGui
    ecran = (fenetre.screen() or QtGui.QGuiApplication.primaryScreen()).availableGeometry()
    zone = getattr(fenetre, "_zone_defilante", None)
    voulu = fenetre.sizeHint()
    if zone is not None and zone.widget() is not None:
        h = zone.widget().sizeHint()
        voulu = voulu.expandedTo(h + (fenetre.sizeHint() - zone.sizeHint()))
    w = min(max(largeur, voulu.width()), int(ecran.width() * 0.95))
    h = min(max(hauteur, voulu.height()), int(ecran.height() * 0.95))
    fenetre.resize(w, h)
