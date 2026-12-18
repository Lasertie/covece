"""Géométrie d'un line array : positions et visées des modules à partir des angles.

Modèle simplifié : chaque module pivote autour de l'arête avant basse du module
précédent (charnière avant), faces avant jointives. Ce modèle sert au calcul
acoustique uniquement. Il ne remplace pas la géométrie du constructeur et ne
dit rien de la mécanique (charges, points d'accroche, flybar).
"""
from __future__ import annotations

from dataclasses import dataclass

import numpy as np


@dataclass
class ModulePlace:
    centre: np.ndarray  # centre acoustique (milieu de la face avant)
    haut_avant: np.ndarray  # arête avant haute
    bas_avant: np.ndarray  # arête avant basse
    axe: np.ndarray  # direction de visée (unitaire)
    haut: np.ndarray  # vecteur « haut » du module (unitaire)
    site: float  # angle de visée sous l'horizontale (degrés, positif vers le bas)


def rotation_azimut(azimut_deg):
    """Vecteur avant horizontal : azimut 0 → +y (vers le public), positif vers +x."""
    a = np.radians(azimut_deg)
    return np.array([np.sin(a), np.cos(a), 0.0])


def placer_modules(accroche, azimut_deg, site_deg, hauteurs, angles):
    """accroche : arête avant haute du premier module (x, y, z).
    site_deg : inclinaison du premier module (positif = vers le bas).
    hauteurs : hauteur de face de chaque module (m).
    angles : angle entre modules successifs (len = n - 1), degrés."""
    hauteurs = list(hauteurs)
    angles = list(angles)
    if len(angles) != max(len(hauteurs) - 1, 0):
        raise ValueError(f"{len(hauteurs)} modules demandent {len(hauteurs) - 1} angles, "
                         f"{len(angles)} fournis")
    avant = rotation_azimut(azimut_deg)
    z = np.array([0.0, 0.0, 1.0])
    p = np.asarray(accroche, float)
    site = site_deg
    res = []
    for i, h in enumerate(hauteurs):
        t = np.radians(site)
        axe = avant * np.cos(t) - z * np.sin(t)
        bas = -avant * np.sin(t) - z * np.cos(t)  # le long de la face, vers le bas
        q = p + h * bas
        res.append(ModulePlace(p + h / 2 * bas, p.copy(), q, axe, -bas, site))
        p = q
        if i < len(angles):
            site += angles[i]
    return res


def proposer_angles(accroche, hauteurs, oreille, d_proche, d_loin,
                    angles_permis=None):
    """Proposition INDICATIVE d'angles : vise chaque module vers une distance
    horizontale répartie géométriquement entre d_loin (haut) et d_proche (bas).
    Distances comptées depuis la verticale du point d'accroche, dans l'axe.
    `oreille` : hauteur d'écoute (m), ou fonction de la distance (gradins).
    Renvoie (site du premier module, angles). À valider dans Composer."""
    n = len(hauteurs)
    if n == 0:
        return 0.0, []
    if not 0 < d_proche < d_loin:
        raise ValueError("il faut 0 < distance proche < distance lointaine")
    cibles = d_loin * (d_proche / d_loin) ** (np.arange(n) / max(n - 1, 1))
    permis = np.asarray(angles_permis if angles_permis is not None else np.arange(0, 11), float)
    angles = []
    site = site_courant = None
    z = float(accroche[2])
    d0 = 0.0  # avancée horizontale du point courant
    for i, h in enumerate(hauteurs):
        # itération : la position du centre dépend du site choisi
        s = 0.0 if site is None else site
        for _ in range(20):
            t = np.radians(s)
            zc = z - h / 2 * np.cos(t)
            dc = d0 - h / 2 * np.sin(t)
            o = oreille(cibles[i]) if callable(oreille) else oreille
            s = np.degrees(np.arctan2(zc - o, cibles[i] - dc))
        if site is None:
            site = site_courant = s
        else:
            voulu = s - site_courant
            a = float(permis[np.argmin(np.abs(permis - voulu))])
            angles.append(a)
            site_courant += a
        t = np.radians(site_courant)
        z -= h * np.cos(t)
        d0 -= h * np.sin(t)
    return float(site), angles
