"""Accroche : centre de gravité, site obtenu par le trou du pivot, répartition du poids.

ESTIMATION NON VALIDÉE. Ce module ne vérifie AUCUNE charge admissible : il calcule
seulement où se trouve le centre de gravité et comment le poids se répartit. La
validation de l'accroche reste au responsable de la prestation (et à Composer).

Modèle statique d'un corps rigide (flybar + modules, angles fixés) :
- 1 point (pivot) : l'ensemble tourne jusqu'à ce que le centre de gravité soit à la
  verticale du point d'accroche ; chaque trou donne donc un site ;
- 2 points (avant et arrière) : le site est réglé par les moteurs ; le poids se répartit
  selon les bras de levier horizontaux :
      F_avant = P · (x_arrière − x_G) / (x_arrière − x_avant),  F_arrière = P − F_avant.

Hypothèses (à comparer à Composer) :
- l'avant du flybar est aligné sur la face avant du premier module ;
- le centre de gravité de chaque module est à mi-hauteur, à `cdg_profondeur` de la face
  avant (Composer fournit cette profondeur, pas la hauteur) ; celui du flybar à
  mi-hauteur du flybar ;
- le point de pivot est au-dessus du flybar, à `crochet` (mm) de sa face supérieure ;
- les positions des trous (x depuis l'avant) sont celles du fichier, sans tenir compte
  du sens du pivot (VA / VD) ;
- manilles, élingues, moteurs, câbles et accessoires ne sont pas comptés.

Repère local : u vers l'avant, w vers le haut, en mètres ; origine à l'arête avant haute
du premier module ; flybar horizontal quand le basculement vaut 0.
"""
from __future__ import annotations

from dataclasses import dataclass, field

import numpy as np

from . import geometrie

G = 9.81
TROU_NIVEAU = "Auto : flybar de niveau"  # trou choisi pour que le flybar pende à plat


@dataclass
class Flybar:
    nom: str
    masse_kg: float
    profondeur: float  # m
    hauteur: float  # m
    cdg_profondeur: float  # m depuis l'avant
    trous: list  # [(libellé, x en m depuis l'avant)]
    crochet: float = 0.0  # m au-dessus de la face supérieure
    prises: list = field(default_factory=list)  # [((x_av, y_av), (x_ar, y_ar))] m, y depuis le dessus


@dataclass
class EtatAccroche:
    masse_kg: float
    cdg_local: np.ndarray  # (u, w)
    basculement: float  # degrés, positif = avant vers le bas (flybar)
    site_module1: float
    trou: str | None = None
    sites_par_trou: list = field(default_factory=list)  # [(libellé, site du module 1)]
    charge_avant_kg: float | None = None
    charge_arriere_kg: float | None = None
    points: dict = field(default_factory=dict)  # repères locaux utiles au dessin
    avertissements: list = field(default_factory=list)
    site_demande: float | None = None  # 2 points : site réglé ; diffère si une chaîne se détend
    trou_auto: bool = False  # trou choisi automatiquement pour garder le flybar de niveau
    point_detendu: str | None = None  # 'avant' ou 'arriere' : chaîne sans charge

    @property
    def repartition(self):
        """(part avant, part arrière) en fraction, ou None."""
        if self.charge_avant_kg is None:
            return None
        return self.charge_avant_kg / self.masse_kg, self.charge_arriere_kg / self.masse_kg


def tourner(v, basculement_deg):
    """Rotation du repère local (u, w) d'un basculement (avant vers le bas si positif)."""
    t = np.radians(basculement_deg)
    v = np.asarray(v, float)
    return np.stack([v[..., 0] * np.cos(t) + v[..., 1] * np.sin(t),
                     -v[..., 0] * np.sin(t) + v[..., 1] * np.cos(t)], axis=-1)


def masses_locales(hauteur_module, masse_module, cdg_module, angles, angle_flybar=0.0,
                   flybar: Flybar | None = None):
    """Liste [(masse kg, (u, w))] des éléments, flybar horizontal."""
    mods = geometrie.placer_modules([0, 0, 0], 0.0, angle_flybar,
                                    [hauteur_module] * (len(angles) + 1), angles)
    res = []
    for m in mods:
        c = m.centre - cdg_module * m.axe  # axe : direction de visée (repère y avant, z haut)
        res.append((masse_module, np.array([c[1], c[2]])))
    if flybar is not None:
        res.append((flybar.masse_kg, np.array([-flybar.cdg_profondeur, flybar.hauteur / 2])))
    return res, mods


def centre_gravite(elements):
    m = sum(e[0] for e in elements)
    return m, sum(e[0] * e[1] for e in elements) / m


def basculement_pivot(cdg, pivot):
    """Basculement (degrés) qui place le centre de gravité à la verticale du pivot."""
    du, dw = cdg[0] - pivot[0], cdg[1] - pivot[1]
    if dw >= 0:
        raise ValueError("centre de gravité au-dessus du pivot : équilibre instable")
    return float(np.degrees(np.arctan2(du, -dw)))


def repartition_deux_points(cdg, avant, arriere, basculement, masse):
    """Charges (kg) sur les points avant et arrière pour un basculement donné."""
    xg, xa, xr = (tourner(p, basculement)[0] for p in (cdg, avant, arriere))
    if abs(xr - xa) < 1e-6:
        raise ValueError("points avant et arrière confondus à l'horizontale")
    fa = masse * (xr - xg) / (xr - xa)
    return float(fa), float(masse - fa)


def etat(hauteur_module, masse_module, cdg_module, angles, flybar: Flybar | None,
         mode_1_point, site=0.0, trou=None, angle_flybar=0.0, jeu_prises=1):
    """État d'accroche estimé. `site` : site du module 1 voulu (2 points / manuel).
    `trou` : libellé du trou (1 point) ; None → le trou dont le site est le plus proche ;
    TROU_NIVEAU → le trou qui laisse le flybar le plus à plat (le site vient alors de
    l'angle flybar → module 1)."""
    elements, _ = masses_locales(hauteur_module, masse_module, cdg_module, angles,
                                 angle_flybar, flybar)
    masse, cdg = centre_gravite(elements)
    av = []
    pts = {"cdg": cdg}
    if flybar is None:
        av.append("Pas de flybar : seul le centre de gravité des modules est calculé.")
        return EtatAccroche(masse, cdg, site - angle_flybar, site, points=pts, avertissements=av)
    pts["flybar"] = np.array([[0, 0], [0, flybar.hauteur], [-flybar.profondeur, flybar.hauteur],
                              [-flybar.profondeur, 0]], float)
    if not mode_1_point and not flybar.prises and flybar.trous:
        # sans points avant / arrière connus, ce flybar ne se pend que par le pivot :
        # le site est imposé par le poids
        mode_1_point = True
        av.append(f"{flybar.nom} : pas de points de levage avant/arrière connus ; "
                  "accroche calculée sur 1 point (trou du pivot).")
    if mode_1_point:
        if not flybar.trous:
            raise ValueError(f"{flybar.nom} : aucun trou de pivot connu")
        sites = []
        for lib, x in flybar.trous:
            b = basculement_pivot(cdg, (-x, flybar.hauteur + flybar.crochet))
            sites.append((lib, b + angle_flybar))
        auto = trou == TROU_NIVEAU
        if auto:
            trou = min(sites, key=lambda s: abs(s[1] - angle_flybar))[0]
        elif trou is None or trou not in dict(sites):
            if trou:
                av.append(f"Trou « {trou} » inconnu pour {flybar.nom} : trou le plus proche choisi.")
            trou = min(sites, key=lambda s: abs(s[1] - site))[0]
        x = dict(flybar.trous)[trou]
        pts["pivot"] = np.array([-x, flybar.hauteur + flybar.crochet])
        s1 = dict(sites)[trou]
        e = EtatAccroche(masse, cdg, s1 - angle_flybar, s1, trou, sites, points=pts,
                         avertissements=av, trou_auto=auto)
        if auto and abs(e.basculement) > 1.0:
            av.append(f"Aucun trou ne met le flybar de niveau (reste {e.basculement:+.1f}°).")
        if not auto and (trou == sites[0][0] or trou == sites[-1][0]):
            av.append("Trou en bout de flybar : le site voulu est peut-être hors de portée.")
        return e
    b = site - angle_flybar
    e = EtatAccroche(masse, cdg, b, site, points=pts, avertissements=av)
    if not flybar.prises:
        av.append(f"{flybar.nom} : points de levage avant/arrière inconnus ; "
                  "répartition non calculée.")
        return e
    j = min(max(jeu_prises, 1), len(flybar.prises)) - 1
    (xa, ya), (xr, yr) = flybar.prises[j]
    pa = np.array([-xa, flybar.hauteur - ya])
    pr = np.array([-xr, flybar.hauteur - yr])
    pts["avant"], pts["arriere"] = pa, pr
    e.site_demande = site
    fa, fr = repartition_deux_points(cdg, pa, pr, b, masse)
    if fa >= 0 and fr >= 0:
        e.charge_avant_kg, e.charge_arriere_kg = fa, fr
        return e
    # Une chaîne travaillerait en poussée : en réalité elle se détend et l'ensemble pend
    # sur l'autre point seul, centre de gravité à sa verticale.
    porteur, detendu = (pr, "avant") if fa < 0 else (pa, "arriere")
    b_reel = basculement_pivot(cdg, porteur)
    e.basculement, e.site_module1, e.point_detendu = b_reel, b_reel + angle_flybar, detendu
    e.charge_avant_kg = 0.0 if detendu == "avant" else masse
    e.charge_arriere_kg = masse - e.charge_avant_kg
    nom = "avant" if detendu == "avant" else "arrière"
    av.append(f"Site demandé {site:.1f}° impossible : le centre de gravité sort de l'entre-deux "
              f"des points, la chaîne {nom} se détend et le line array pend sur l'autre point "
              f"seul (site réel {e.site_module1:.1f}°). Il faudrait une élingue de rappel "
              "(non modélisée) ou d'autres angles.")
    return e


def vers_monde(points_locaux, accroche, azimut_deg, basculement):
    """Repère local → coordonnées de la salle (accroche = arête avant haute du module 1)."""
    p = tourner(points_locaux, basculement)
    avant = geometrie.rotation_azimut(azimut_deg)
    acc = np.asarray(accroche, float)
    return acc + p[..., 0:1] * avant + p[..., 1:2] * np.array([0.0, 0.0, 1.0])


def resume(e: EtatAccroche, flybar_nom=None):
    """Lignes de texte décrivant l'état estimé (pour l'interface)."""
    lignes = [f"Masse estimée : {e.masse_kg:.1f} kg (flybar et modules ; manilles, "
              "élingues et moteurs non comptés)"]
    lignes.append(f"Centre de gravité : {-e.cdg_local[0] * 1000:.0f} mm derrière la face avant "
                  f"du module 1, {-e.cdg_local[1] * 1000:.0f} mm sous son arête haute")
    if e.trou is not None:
        pourquoi = " (choisi pour un flybar de niveau)" if e.trou_auto else ""
        lignes.append(f"Accroche 1 point, trou « {e.trou} »{pourquoi} → site du module 1 : "
                      f"{e.site_module1:.1f}° (inclinaison du flybar {e.basculement:+.1f}°)")
    elif e.charge_avant_kg is not None:
        pa, pr = e.repartition
        lignes.append(f"Accroche 2 points, site {e.site_module1:.1f}° : avant "
                      f"{e.charge_avant_kg:.0f} kg ({100 * pa:.0f} %), arrière "
                      f"{e.charge_arriere_kg:.0f} kg ({100 * pr:.0f} %)")
    lignes += ["⚠ " + a for a in e.avertissements]
    return lignes
