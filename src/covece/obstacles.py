"""Obstacles : boîtes opaques qui masquent un trajet sonore.

Modèle (ESTIMATION, non validée) : un trajet qui traverse une boîte est remplacé par
un trajet diffracté autour de l'arête la plus favorable (par-dessus, par un côté, ou
par-dessous si la boîte ne touche pas le sol). L'atténuation suit la formule de
Maekawa pour une barrière mince :

    A = 10·log10(3 + 20·N) dB,  N = 2·δ/λ  (nombre de Fresnel),  A plafonnée à 20 dB,

où δ est l'allongement du chemin de contournement estimé. Le trajet diffracté garde la
phase du chemin allongé (retard δ/c). Ne sont PAS modélisés : la réflexion sur
l'obstacle, la transmission à travers lui, l'épaisseur de la boîte (double
diffraction). Dans le calcul de la salle, seuls le son direct et les réflexions du
premier ordre sont masqués.
"""
from __future__ import annotations

from dataclasses import dataclass

import numpy as np

A_MAX_DB = 20.0  # plafond de l'atténuation par diffraction simple (ordre de grandeur usuel)


@dataclass
class Boite:
    centre: np.ndarray  # (3,) centre géométrique, coordonnées de la salle
    demi: np.ndarray  # (3,) demi-largeur (x local), demi-profondeur (y local), demi-hauteur
    rotation: float = 0.0  # degrés autour de z, même sens que l'azimut (positif vers +x)
    contourner_dessous: bool = False  # vrai si la boîte ne touche pas le sol

    def __post_init__(self):
        self.centre = np.asarray(self.centre, float)
        self.demi = np.abs(np.asarray(self.demi, float))
        t = np.radians(self.rotation)
        # axes locaux exprimés dans la salle : x local (largeur), y local (profondeur), z
        self.axes = np.array([[np.cos(t), -np.sin(t), 0.0],
                              [np.sin(t), np.cos(t), 0.0],
                              [0.0, 0.0, 1.0]])

    def vers_local(self, p):
        return (np.asarray(p, float) - self.centre) @ self.axes.T

    def contient(self, p):
        q = self.vers_local(p)
        return np.all(np.abs(q) <= self.demi, axis=-1)


def traversee(a, b, demi, marge=1e-6):
    """Segments a→b (coordonnées locales, (n, 3) ou (3,)) contre la boîte centrée
    [-demi, demi]. Renvoie (bloqué (n,), t_entrée (n,), t_sortie (n,)) avec t ∈ [0, 1]."""
    a = np.atleast_2d(a)
    b = np.atleast_2d(b)
    a, b = np.broadcast_arrays(a, b)
    d = b - a
    with np.errstate(divide="ignore", invalid="ignore"):
        t1 = (-demi - a) / d
        t2 = (demi - a) / d
    parallele = np.abs(d) < 1e-12
    dedans = np.abs(a) <= demi
    tmin_ax = np.where(parallele, np.where(dedans, -np.inf, np.inf), np.minimum(t1, t2))
    tmax_ax = np.where(parallele, np.where(dedans, np.inf, -np.inf), np.maximum(t1, t2))
    t0 = np.maximum(tmin_ax.max(axis=1), 0.0)
    t1_ = np.minimum(tmax_ax.min(axis=1), 1.0)
    return t1_ - t0 > marge, t0, t1_


def detour(a, b, demi, t0, t1, dessous=False):
    """Allongement δ (m) du plus court contournement estimé (coordonnées locales).

    Pour chaque face candidate (dessus, quatre côtés, dessous si permis), les points
    d'entrée et de sortie de la traversée sont reportés sur le plan de cette face ; le
    chemin passe par l'un, l'autre ou les deux (boîte épaisse). Seuls les chemins dont
    aucun segment ne traverse la boîte sont retenus. Si aucun ne convient (cas
    dégénéré), δ est pris comme le contournement par-dessus à deux points."""
    d = b - a
    e0 = a + t0[:, None] * d
    e1 = a + t1[:, None] * d
    n = len(a)
    faces = [(2, 1.0), (0, 1.0), (0, -1.0), (1, 1.0), (1, -1.0)] + ([(2, -1.0)] if dessous else [])
    nf = len(faces)
    p0 = np.repeat(e0[None], nf, 0)
    p1 = np.repeat(e1[None], nf, 0)
    for k, (axe, signe) in enumerate(faces):
        p0[k, :, axe] = p1[k, :, axe] = signe * demi[axe] * (1 + 1e-6)
    A = np.broadcast_to(a, p0.shape)
    B = np.broadcast_to(b, p0.shape)
    # cinq segments par face, testés en un seul appel : a-p0, p0-b, a-p1, p1-b, p0-p1
    deb = np.stack([A, p0, A, p1, p0]).reshape(-1, 3)
    fin = np.stack([p0, B, p1, B, p1]).reshape(-1, 3)
    libre = (~traversee(deb, fin, demi * (1 - 1e-9))[0]).reshape(5, nf, n)
    lg = np.linalg.norm(fin - deb, axis=1).reshape(5, nf, n)
    l_a0, l_0b, l_a1, l_1b, l_01 = lg
    a0, b0, a1, b1, m01 = libre
    inf = np.inf
    cand = np.stack([np.where(a0 & b0, l_a0 + l_0b, inf), np.where(a1 & b1, l_a1 + l_1b, inf),
                     np.where(a0 & m01 & b1, l_a0 + l_01 + l_1b, inf)])
    best = cand.min(axis=(0, 1))
    secours = l_a0[0] + l_01[0] + l_1b[0]  # par-dessus, deux arêtes
    best = np.where(np.isfinite(best), best, secours)
    return np.maximum(best - np.linalg.norm(d, axis=1), 0.0)


def facteur_maekawa(delta, freqs, c):
    """Facteur complexe (nf, n) d'un trajet diffracté d'allongement δ (n,)."""
    f = np.asarray(freqs, float)[:, None]
    n_fresnel = 2 * delta[None, :] * f / c
    a_db = np.minimum(10 * np.log10(3 + 20 * n_fresnel), A_MAX_DB)
    return 10 ** (-a_db / 20) * np.exp(-2j * np.pi * f * delta[None, :] / c)


def facteur_trajet(a, b, boites, freqs, c):
    """Facteur complexe (nf, n) appliqué au trajet a → b par les obstacles.
    a : (3,) ou (n, 3) ; b : (n, 3). 1 là où rien ne masque le trajet."""
    b = np.atleast_2d(np.asarray(b, float))
    a = np.broadcast_to(np.asarray(a, float), b.shape)
    freqs = np.atleast_1d(np.asarray(freqs, float))
    res = None
    for bt in boites:
        # tri rapide : boîtes englobantes (axes de la salle) du segment et de l'obstacle
        r = np.abs(bt.axes).T @ bt.demi
        lo, hi = bt.centre - r, bt.centre + r
        proche = np.ones(b.shape[0], bool)
        for k in range(3):
            ak, bk = a[:, k], b[:, k]
            proche &= (np.minimum(ak, bk) <= hi[k]) & (np.maximum(ak, bk) >= lo[k])
        j = np.nonzero(proche)[0]
        if j.size == 0:
            continue
        la, lb = bt.vers_local(a[j]), bt.vers_local(b[j])
        bloque, t0, t1 = traversee(la, lb, bt.demi)
        if not np.any(bloque):
            continue
        if res is None:
            res = np.ones((freqs.size, b.shape[0]), complex)
        sel = np.nonzero(bloque)[0]
        la, lb, t0, t1 = la[sel], lb[sel], t0[sel], t1[sel]
        i = j[sel]
        delta = detour(la, lb, bt.demi, t0, t1, bt.contourner_dessous)
        res[:, i] *= facteur_maekawa(delta, freqs, c)
    return res  # None : aucun trajet masqué
