"""Optimisation de la couverture sur la zone du public (tous les line arrays ensemble).

Critère : pour chaque bande d'octave choisie, écart P90 − P10 du niveau sur la zone du
public (à hauteur d'oreille) ; le score est la moyenne de ces écarts, plus une pénalité
si le niveau médian baisse (sinon viser le plafond « égaliserait » en baissant tout).
Juger par bande d'octave et non en large bande : un trou dans l'aigu ne se cache pas
derrière un médium régulier.

Variables, par line array actif : angles (crans permis, forme en J en option), angle
flybar → module 1, azimut, site (accroche libre ; en accroche 1 point le site découle du
trou et du poids, recalculé à chaque essai) et, en option, hauteur d'accroche.
Méthode : descente coordonnée (un réglage à la fois, ± un cran), pas d'azimut et de
hauteur réduits quand plus rien ne progresse. Calcul complet (directivité générique,
réflexions selon l'ordre du projet, obstacles). ESTIMATION non validée.
"""
from __future__ import annotations

import copy
from dataclasses import dataclass, field

import numpy as np

from . import calcul, physique
from .modele import ACCROCHES, Projet

BANDES_DEFAUT = (500.0, 1000.0, 2000.0, 4000.0, 8000.0)
PENALITE_NIVEAU = 0.5  # dB de score par dB de baisse du niveau médian


@dataclass
class Options:
    bandes: tuple = BANDES_DEFAUT  # centres d'octave
    angles: bool = True
    azimut: bool = True
    hauteur: bool = False
    z_min: float = 3.0
    z_max: float = 10.0
    azimut_max: float = 60.0  # écart permis à l'azimut de départ (°)
    forme_j: bool = True
    resolution: float = 1.5  # m, grille de la zone
    passes: int = 25


@dataclass
class Evaluation:
    score: float
    ecarts: dict  # bande → P90 − P10 (dB)
    mediane: float  # niveau médian moyen des bandes (dB rel.)


@dataclass
class Resultat:
    avant: Evaluation
    apres: Evaluation
    reglages: list  # [(scène, indice du line array, dict des réglages proposés)]
    evaluations: int = 0
    historique: list = field(default_factory=list)


class Evaluateur:
    def __init__(self, projet: Projet, cat, options: Options):
        self.cat, self.opt = cat, options
        x0, x1, y0, y1 = calcul.zone_public(projet)
        r = options.resolution
        x = np.arange(x0, x1 + 1e-9, r)
        y = np.arange(y0, y1 + 1e-9, r)
        X, Y = np.meshgrid(x, y)
        Z = np.asarray(projet.salle.z_sol(Y), float) + projet.auditeur.oreille
        pts = np.stack([X, Y, Z], -1).reshape(-1, 3)
        self.pts = pts[~calcul.dans_obstacles(projet, pts)]
        self.freqs = [physique.frequences_bande(f, 1, 3) for f in options.bandes]
        self.tout = np.concatenate(self.freqs)
        self.n = 0
        self.ref = None  # niveau médian de départ

    def __call__(self, projet) -> Evaluation:
        self.n += 1
        r = calcul.calculer(projet, self.cat, self.pts, self.tout, "la")
        p2 = np.abs(r.total) ** 2
        ecarts, medianes, k = {}, [], 0
        for fc, f in zip(self.opt.bandes, self.freqs):
            e = p2[k:k + len(f)].mean(axis=0)
            k += len(f)
            v = 10 * np.log10(np.maximum(e, 1e-30))
            p10, p50, p90 = np.percentile(v, [10, 50, 90])
            ecarts[fc] = float(p90 - p10)
            medianes.append(p50)
        med = float(np.mean(medianes))
        if self.ref is None:
            self.ref = med
        score = float(np.mean(list(ecarts.values()))) + PENALITE_NIVEAU * max(0.0, self.ref - med)
        return Evaluation(score, ecarts, med)


def _variables(projet, cat, opt):
    """[(scène, line array, nom de variable, indice)] à optimiser."""
    res = []
    for sc in projet.scenes:
        if not sc.actif:
            continue
        for la in sc.line_arrays:
            if not la.actif:
                continue
            if opt.angles:
                if calcul.flybar_de(cat, la) is not None:
                    res.append((sc, la, "angle_flybar", None))
                res += [(sc, la, "angle", i) for i in range(len(la.angles))]
                un_point = la.accroche == ACCROCHES[1] and calcul.flybar_de(cat, la) is not None
                if not un_point:
                    res.append((sc, la, "site", None))
            if opt.azimut:
                res.append((sc, la, "azimut", None))
            if opt.hauteur:
                res.append((sc, la, "z", None))
    return res


def _permis(cat, la):
    m = calcul.modele_de(cat, la.modele, "module")
    return sorted(set(float(a) for a in (m.angles_permis or range(0, 11))))


def _essais(cat, la, nom, i, pas, opt, depart):
    """Valeurs voisines à essayer pour une variable (avec la projection en J)."""
    if nom == "angle":
        permis = _permis(cat, la)
        a = la.angles[i]
        k = min(range(len(permis)), key=lambda j: abs(permis[j] - a))
        res = []
        for v in (permis[k - 1] if k > 0 else None, permis[k + 1] if k + 1 < len(permis) else None):
            if v is None:
                continue
            ang = list(la.angles)
            ang[i] = v
            if opt.forme_j:  # angles croissants vers le bas : on pousse les voisins
                ang = [min(x, v) if j < i else max(x, v) if j > i else v
                       for j, x in enumerate(ang)]
            res.append(("angles", ang))
        return res
    if nom == "angle_flybar":
        permis = _permis(cat, la)
        k = min(range(len(permis)), key=lambda j: abs(permis[j] - la.angle_flybar))
        return [("angle_flybar", permis[j]) for j in (k - 1, k + 1) if 0 <= j < len(permis)]
    if nom == "site":
        return [("site", la.site + s * pas["site"]) for s in (-1, 1)
                if -15 <= la.site + s * pas["site"] <= 30]
    if nom == "azimut":
        return [("azimut", la.azimut + s * pas["azimut"]) for s in (-1, 1)
                if abs(la.azimut + s * pas["azimut"] - depart[id(la)]["azimut"]) <= opt.azimut_max]
    if nom == "z":
        return [("z", round(la.z + s * pas["z"], 2)) for s in (-1, 1)
                if opt.z_min <= la.z + s * pas["z"] <= opt.z_max]
    return []


def optimiser(projet: Projet, cat, opt: Options | None = None, rappel=None) -> Resultat:
    """Cherche les réglages ; ne modifie pas `projet` (travaille sur une copie).
    rappel(passe, passes, score) : progression ; s'il renvoie vrai, on s'arrête."""
    opt = opt or Options()
    p = copy.deepcopy(projet)
    ev = Evaluateur(p, cat, opt)
    for sc in p.scenes:  # angles hors crans ramenés aux crans, forme en J si demandée
        for la in sc.line_arrays:
            la.ajuster_angles()
            if opt.angles:
                permis = _permis(cat, la)
                la.angles = [min(permis, key=lambda q: abs(q - a)) for a in la.angles]
                if opt.forme_j:
                    la.angles = list(np.maximum.accumulate(la.angles)) if la.angles else []
    depart = {id(la): {"azimut": la.azimut} for sc in p.scenes for la in sc.line_arrays}
    avant = ev(copy.deepcopy(projet))
    ev.ref = avant.mediane
    courant = ev(p)
    hist = [courant.score]
    pas = {"azimut": 5.0, "z": 1.0, "site": 1.0}
    variables = _variables(p, cat, opt)
    for passe in range(opt.passes):
        progres = False
        for sc, la, nom, i in variables:
            amelioree = True
            while amelioree:  # on continue dans la direction qui progresse
                amelioree = False
                for attr, val in _essais(cat, la, nom, i, pas, opt, depart):
                    ancien = copy.deepcopy(getattr(la, attr))
                    setattr(la, attr, val)
                    e = ev(p)
                    if e.score < courant.score - 0.02:
                        courant, progres, amelioree = e, True, True
                        break
                    setattr(la, attr, ancien)
        hist.append(courant.score)
        if rappel is not None and rappel(passe + 1, opt.passes, courant.score):
            break
        if not progres:
            if pas["azimut"] <= 1.0 and pas["z"] <= 0.25 and pas["site"] <= 0.5:
                break
            pas = {"azimut": max(1.0, pas["azimut"] / 2), "z": max(0.25, pas["z"] / 2),
                   "site": max(0.5, pas["site"] / 2)}
    reglages = []
    for k, sc in enumerate(p.scenes):
        for j, la in enumerate(sc.line_arrays):
            d = {"angles": list(la.angles), "angle_flybar": la.angle_flybar,
                 "azimut": la.azimut, "site": la.site, "z": la.z}
            try:  # accroche 1 point : site et trou réellement obtenus
                e = calcul.etat_accroche(la, cat)
            except ValueError:
                e = None
            if e is not None and e.trou:
                d["site"] = round(e.site_module1, 2)
                d["_trou"] = e.trou
            reglages.append((k, j, d))
    return Resultat(avant, courant, reglages, ev.n, hist)


def appliquer(projet: Projet, res: Resultat):
    """Recopie les réglages proposés dans le projet (indices de scène et de line array)."""
    for k, j, r in res.reglages:
        la = projet.scenes[k].line_arrays[j]
        for nom, v in r.items():
            if not nom.startswith("_"):  # « _trou » : information, le trou reste « Auto »
                setattr(la, nom, copy.deepcopy(v))
