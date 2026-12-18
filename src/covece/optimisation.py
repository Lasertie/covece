"""Recherche des angles d'un line array pour la meilleure répartition dans le public,
en même temps que l'accroche (trou du pivot ou site réglé par deux moteurs).

Critère (ESTIMATION, non validé contre Composer) : dans le plan vertical du line array,
le long de la ligne d'écoute (sol + gradins + hauteur d'oreille) entre la distance la
plus proche et la plus lointaine, le niveau par bande d'octave doit suivre une pente
cible (0 dB par doublement de distance = niveau constant). Score à minimiser :

    écart RMS au profil cible (toutes bandes, décalage libre par bande)
    − poids_niveau × niveau moyen (évite de « viser à côté » pour lisser)

Calcul en champ libre (sans réflexions ni obstacles), directivité générique des modules,
absorption de l'air comprise. Recherche par descente coordonnée sur les angles permis du
modèle, et sur le site (2 points) ou le trou du pivot (1 point), à partir d'une visée
géométrique ou des angles actuels.

Option `forme_j` (par défaut) : les angles ne diminuent jamais du haut vers le bas (J ou
arc progressif), forme habituelle sur le terrain ; sans elle, l'optimum peut avoir une
forme irrégulière pour un gain inférieur à l'incertitude du modèle.

Le résultat est une PROPOSITION : angles, site et répartition du poids restent à
vérifier et à valider dans Composer par le responsable de l'accroche.
"""
from __future__ import annotations

from dataclasses import dataclass, field

import numpy as np

from . import geometrie, physique
from .modele import ACCROCHES

BANDES = (250.0, 500.0, 1000.0, 2000.0, 4000.0, 8000.0)


@dataclass
class Objectif:
    d_proche: float
    d_loin: float
    pente_db: float = 0.0  # dB par doublement de distance (0 = niveau constant)
    bandes: tuple = BANDES
    poids_niveau: float = 0.1
    n_points: int = 48
    site_min: float = -15.0
    site_max: float = 45.0
    part_min: float = 0.0  # 2 points : part minimale du poids sur chaque point (0 à 0,5)
    varier_angle_flybar: bool = True  # chercher aussi l'angle flybar → module 1
    flybar_niveau: bool = True  # 1 point : trou choisi pour un flybar à plat (comme Composer)
    poids_debordement: float = 0.5  # pénalise le niveau au-dessus du public (fond de salle)
    forme_j: bool = True  # angles croissants (ou égaux) du haut vers le bas, comme en pratique


@dataclass
class Proposition:
    site: float
    angles: list
    trou: str | None
    score: float
    ecart_db: float  # écart RMS au profil cible
    distances: np.ndarray
    niveaux: np.ndarray  # (nb bandes, n points) dB relatifs
    evaluations: int = 0
    historique: list = field(default_factory=list)
    accroche: object = None  # accroche.EtatAccroche correspondant
    contrainte_ok: bool = True
    angle_flybar: float = 0.0
    trou_auto: bool = False


class Evaluateur:
    """Calcule les profils de niveau d'un line array le long de sa ligne d'écoute."""

    def __init__(self, projet, cat, la, objectif: Objectif, scene=None):
        from . import calcul
        self.cat, self.la, self.obj = cat, la, objectif
        sc = scene or next(s for s in projet.scenes if any(x is la for x in s.line_arrays))
        self.modele = calcul.modele_de(cat, la.modele, "module")
        self.accroche = calcul.vers_salle(sc, la.x, la.y, la.z)
        self.azimut = sc.rotation + la.azimut
        av = geometrie.rotation_azimut(self.azimut)
        self.d = np.geomspace(objectif.d_proche, objectif.d_loin, objectif.n_points)
        xy = self.accroche[:2] + self.d[:, None] * av[:2]
        z = projet.salle.z_sol(xy[:, 1]) + projet.auditeur.oreille
        self.points = np.column_stack([xy, z])
        # points de débordement : 3 à 8 m au-dessus des oreilles, sur le dernier tiers
        loin = self.d >= self.d[0] + 2 * (self.d[-1] - self.d[0]) / 3
        haut = [np.column_stack([xy[loin], z[loin] + h]) for h in (3.0, 5.5, 8.0)]
        self.n_public = len(self.points)
        self.points = np.vstack([self.points] + haut)
        self.freqs = np.concatenate([physique.frequences_bande(f, 1, 3) for f in objectif.bandes])
        self.nb = len(objectif.bandes)
        self.c = calcul.celerite(projet)
        r = projet.reglages
        att = (physique.absorption_air_db_m(self.freqs, r.temperature, r.humidite)
               if r.absorption_air else np.zeros_like(self.freqs))
        self.gamma = (att * np.log(10) / 20 + 2j * np.pi * self.freqs / self.c)[:, None]
        self.dir = calcul.directivite_module(self.modele)
        self.cible = objectif.pente_db * np.log2(self.d / self.d[0])
        self.n = 0

    def niveaux(self, site, angles):
        mods = geometrie.placer_modules(self.accroche, self.azimut, site,
                                        [self.modele.hauteur] * (len(angles) + 1), angles)
        pos = np.array([m.centre for m in mods])
        axes = np.array([m.axe for m in mods])
        hauts = np.array([m.haut for m in mods])
        ns, npts = len(mods), len(self.points)
        dv = (self.points[None, :, :] - pos[:, None, :]).reshape(-1, 3)
        r = np.maximum(np.linalg.norm(dv, axis=1), physique.R_MIN)
        u = dv / r[:, None]
        dirs = self.dir.evaluer(self.freqs, u, np.repeat(axes, npts, 0),
                                np.repeat(hauts, npts, 0), self.c)
        p = dirs * np.exp(-self.gamma * r[None, :]) / r[None, :]
        p = p.reshape(len(self.freqs), ns, npts).sum(axis=1)
        e = (np.abs(p) ** 2).reshape(self.nb, -1, npts).mean(axis=1)
        self.n += 1
        return physique.db(np.sqrt(e) * 10.0)  # même référence que calcul.REFERENCE_M

    def score(self, site, angles):
        tout = self.niveaux(site, angles)
        niv, haut = tout[:, :self.n_public], tout[:, self.n_public:]
        debord = max(0.0, float(haut.mean() - niv[:, -haut.shape[1] // 3:].mean()))
        ecart = niv - self.cible[None, :]
        ecart = ecart - ecart.mean(axis=1, keepdims=True)
        rms = float(np.sqrt(np.mean(ecart ** 2)))
        return (rms - self.obj.poids_niveau * float(niv.mean())
                + self.obj.poids_debordement * debord), rms, niv


def optimiser(projet, cat, la, objectif: Objectif, depart="tous", rappel=None, scene=None):
    """Proposition d'angles et d'accroche. depart : 'geometrique', 'actuel' ou 'tous'
    (les deux départs, le meilleur résultat est gardé)."""
    if depart != "tous":
        return _optimiser(projet, cat, la, objectif, depart, rappel, scene)
    res = [_optimiser(projet, cat, la, objectif, d, rappel, scene)
           for d in ("geometrique", "actuel")]
    meilleur = min(res, key=lambda r: r.score + (0 if r.contrainte_ok else 1e6))
    meilleur.evaluations = sum(r.evaluations for r in res)
    return meilleur


def _optimiser(projet, cat, la, objectif: Objectif, depart="geometrique", rappel=None,
               scene=None):
    """Proposition d'angles et d'accroche pour `la`. depart : 'geometrique' ou 'actuel'.
    rappel(i, n) : progression (facultatif). scene : scène du line array si `la` est une
    copie qui n'appartient pas au projet."""
    from . import calcul
    from .accroche import TROU_NIVEAU
    ev = Evaluateur(projet, cat, la, objectif, scene)
    m = ev.modele
    n = la.modules
    permis = sorted(set(float(a) for a in (m.angles_permis or range(0, 11))))
    un_point = la.accroche == ACCROCHES[1] and calcul.flybar_de(cat, la) is not None \
        and bool(m.masse_kg)
    deux_points = not un_point and calcul.flybar_de(cat, la) is not None and bool(m.masse_kg)

    if depart == "actuel" and len(la.angles) == n - 1:
        angles = [min(permis, key=lambda p: abs(p - a)) for a in la.angles]
        site = la.site
    else:
        av = geometrie.rotation_azimut(ev.azimut)

        def oreille(d):
            y = ev.accroche[1] + d * av[1]
            return float(projet.salle.z_sol(y)) + projet.auditeur.oreille
        site, angles = geometrie.proposer_angles(ev.accroche, [m.hauteur] * n,
                                                 oreille, objectif.d_proche,
                                                 objectif.d_loin, permis)

    if objectif.forme_j:
        angles = [float(a) for a in np.maximum.accumulate(angles)] if angles else []

    fb = calcul.flybar_de(cat, la)
    af = float(la.angle_flybar)
    # angles flybar → module 1 essayés (goupille de la patte arrière du flybar)
    choix_af = sorted(set(permis) | {af}) if fb is not None and objectif.varier_angle_flybar \
        else [af]

    niveau = un_point and objectif.flybar_niveau

    def etat(angles, af, **k):
        return calcul.etat_accroche(la, cat, angles=angles, angle_flybar=af, **k)

    def site_et_trou(angles, af, site_voulu, trou=None):
        """Site réellement obtenu (1 point : imposé par le trou)."""
        if not un_point:
            s = float(np.clip(site_voulu, objectif.site_min, objectif.site_max))
            if deux_points:  # site réel : équilibre sur un point si une chaîne se détend
                e = etat(angles, af, site=s)
                if e is not None:
                    s = e.site_module1
            return s, None
        if niveau:
            trou = TROU_NIVEAU
        e = etat(angles, af, site=site_voulu, trou=trou)
        return e.site_module1, e.trou

    def penalite(angles, af, s):
        """2 points : la répartition du poids doit laisser `part_min` sur chaque point."""
        if not deux_points:
            return 0.0
        e = etat(angles, af, site=s)
        if e is None or e.repartition is None:
            return 0.0
        manque = objectif.part_min - min(e.repartition)
        return 0.0 if manque <= 0 else 10.0 + 100.0 * manque

    def evaluer(angles, af, site_voulu, trou=None):
        s, t = site_et_trou(angles, af, site_voulu, trou)
        sc, rms, niv = ev.score(s, angles)
        return sc + penalite(angles, af, s), s, t, rms, niv

    meilleur = evaluer(angles, af, site)
    historique = [meilleur[0]]
    for passe in range(8):
        ameliore = False
        # 1) site (2 points) ou trou du pivot (1 point)
        if un_point:
            e = etat(angles, af, site=meilleur[1], trou=None)
            for lib, _ in ([] if niveau else e.sites_par_trou):
                cand = evaluer(angles, af, meilleur[1], lib)
                if cand[0] < meilleur[0] - 1e-9:
                    meilleur, ameliore = cand, True
            # angle flybar → module 1 : avec un seul point, il change le site obtenu
            for a in choix_af:
                if a == af:
                    continue
                for trou in (meilleur[2], None):
                    cand = evaluer(angles, a, meilleur[1], trou)
                    if cand[0] < meilleur[0] - 1e-9:
                        meilleur, af, ameliore = cand, a, True
        else:
            for pas in (4.0, 2.0, 1.0, 0.5):
                for sg in (-1, 1):
                    cand = evaluer(angles, af, meilleur[1] + sg * pas)
                    while cand[0] < meilleur[0] - 1e-9:
                        meilleur, ameliore = cand, True
                        cand = evaluer(angles, af, meilleur[1] + sg * pas)
        # 2) chaque angle, toutes valeurs permises
        for i in range(n - 1):
            for a in permis:
                if a == angles[i]:
                    continue
                if objectif.forme_j:
                    # projection : au-dessus pas plus grand, en dessous pas plus petit
                    essai = [min(x, a) if j < i else max(x, a) if j > i else a
                             for j, x in enumerate(angles)]
                else:
                    essai = angles[:i] + [a] + angles[i + 1:]
                # 1 point : même trou, ou trou qui garde le site le plus proche
                for trou in ((meilleur[2], None) if un_point else (None,)):
                    cand = evaluer(essai, af, meilleur[1], trou)
                    if cand[0] < meilleur[0] - 1e-9:
                        meilleur, ameliore = cand, True
                        angles = essai
        historique.append(meilleur[0])
        if rappel:
            rappel(passe + 1, 8)
        if not ameliore:
            break
    sc, s, t, rms, niv = meilleur
    try:
        e_fin = etat(angles, af, site=s, trou=TROU_NIVEAU if niveau else t)
    except ValueError:
        e_fin = None
    return Proposition(s, list(angles), t, sc, rms, ev.d, niv, ev.n, historique, e_fin,
                       penalite(angles, af, s) == 0.0, af, niveau)


def profil_actuel(projet, cat, la, objectif: Objectif, scene=None):
    """Profils du réglage actuel (site réellement utilisé), pour comparaison."""
    from . import calcul
    ev = Evaluateur(projet, cat, la, objectif, scene)
    site = la.site
    try:
        e = calcul.etat_accroche(la, cat)
        if e is not None and la.accroche == ACCROCHES[1]:
            site = e.site_module1
    except ValueError:
        pass
    sc, rms, niv = ev.score(site, list(la.angles))
    return ev.d, niv, rms
