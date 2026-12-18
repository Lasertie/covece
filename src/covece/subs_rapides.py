"""Configuration rapide des subs d'une scène : ligne, seul, cardioïde, end-fire, arc.

Coordonnées locales de la scène : x en largeur, y vers le public, z en hauteur ; `y` est le
centre des caissons de la rangée la plus proche du public. Calcul physique par défaut ;
délais tirés d'une table de Composer si l'utilisateur en choisit une ligne.

Ce qui est exact : géométrie et délais d'alignement (distance / c) pour une sommation en
phase (end-fire vers l'avant) ou une opposition (cardioïde vers l'arrière) en champ
lointain dans l'axe, pour des caissons identiques et omnidirectionnels. Ce qui n'est PAS
validé : le comportement réel (directivité propre des caissons, couplage, sol), le sens
des tables de Composer (voir docs/donnees-composer.md).
"""
from __future__ import annotations

import math
import re
from dataclasses import dataclass, field

from .modele import Sub

CONFIGS = [
    ("normal", "Ligne en phase"),
    ("seul", "Un seul sub au centre"),
    ("cardio", "Cardioïde (sub retourné entre deux subs face au public)"),
    ("endfire", "End-fire (rangées vers le public)"),
    ("arc", "Arc de délais (ligne droite, délais croissants vers les bords)"),
]
NOMS = dict(CONFIGS)


@dataclass
class Params:
    config: str = "normal"
    modele: str = "Sub générique"
    colonnes: int = 2  # caissons en largeur ; cardioïde : subs face au public
    rangees: int = 3  # end-fire : rangées vers le public
    ecart: float = 0.3  # espace libre entre caissons voisins en largeur (m)
    x: float = 0.0  # centre de la ligne (m)
    y: float = 9.4  # centre des caissons de la rangée avant (m)
    f_visee: float = 80.0  # end-fire : fréquence de plus fort rejet arrière (Hz)
    ouverture: float = 60.0  # arc : ouverture totale de l'arc virtuel (°)
    # valeurs imposées (table de Composer) ; None = calcul physique
    ecart_rangees: float | None = None  # end-fire : entraxe entre rangées (m)
    delai_rangees_ms: float | None = None  # end-fire : délai entre rangées (ms)
    delai_cardio_ms: float | None = None  # cardioïde : délai du caisson retourné (ms)
    cardio_pile: bool = False  # cardioïde : retourné posé sur chaque sub (sinon en ligne)
    gain_retourne_db: float = 0.0  # cardioïde : gain des subs retournés
    delais_arc_ms: list | None = None  # arc : un délai par caisson
    ecarts_arc_m: list | None = None  # arc : espace avant chaque caisson (le 1er ignoré)
    origine: str = "calcul"  # texte : d'où viennent les délais


@dataclass
class Resultat:
    subs: list
    notes: list = field(default_factory=list)


def _xs(p: Params, largeur):
    if p.ecarts_arc_m is not None:
        pas = [0.0] + [largeur + e for e in p.ecarts_arc_m[1:]]
        xs, acc = [], 0.0
        for d in pas:
            acc += d
            xs.append(acc)
        moy = sum(xs) / len(xs)
        return [p.x + v - moy for v in xs]
    n, entraxe = p.colonnes, largeur + p.ecart
    return [p.x + (i - (n - 1) / 2) * entraxe for i in range(n)]


def construire(p: Params, m, c: float) -> Resultat:
    """Subs (modèle `m`, ModeleEnceinte) pour la configuration `p` ; c en m/s."""
    if p.config not in NOMS:
        raise ValueError(f"configuration inconnue : {p.config}")
    z0 = round(m.hauteur / 2, 3)  # centre d'un caisson posé au sol
    r3 = lambda v: round(v, 3)  # noqa: E731
    notes = []
    if p.config == "seul":
        return Resultat([Sub(nom="Sub", modele=p.modele, x=r3(p.x), y=r3(p.y), z=z0)],
                        ["Un caisson au centre."])
    if p.config == "arc" and p.delais_arc_ms is not None:
        n = len(p.delais_arc_ms)
        p = Params(**{**p.__dict__, "colonnes": n})
    if p.colonnes < 1:
        raise ValueError("au moins un caisson")
    xs = _xs(p, m.largeur)
    subs = []
    if p.config == "normal":
        subs = [Sub(nom=f"Sub {i + 1}", modele=p.modele, x=r3(x), y=r3(p.y), z=z0)
                for i, x in enumerate(xs)]
        notes.append(f"{len(subs)} caissons alignés, même délai, même polarité.")
    elif p.config == "cardio":
        d = (p.delai_cardio_ms if p.delai_cardio_ms is not None
             else m.profondeur / c * 1000)
        g = p.gain_retourne_db

        def retourne(nom, x, z):
            return Sub(nom=nom, modele=p.modele, x=r3(x), y=r3(p.y), z=r3(z), azimut=180.0,
                       inverse=True, delai_ms=round(d, 3), gain_db=g)
        if p.cardio_pile:
            for i, x in enumerate(xs):
                subs.append(Sub(nom=f"Sub {i + 1}", modele=p.modele, x=r3(x), y=r3(p.y),
                                z=z0))
                subs.append(retourne(f"Sub {i + 1} retourné", x, z0 + m.hauteur))
            n_av, n_ret = len(xs), len(xs)
            notes.append("Piles : un sub retourné posé sur chaque sub face au public.")
        else:  # ligne : avant, retourné, avant, retourné… avant
            n_av = p.colonnes
            ligne = _xs(Params(**{**p.__dict__, "colonnes": 2 * n_av - 1}), m.largeur)
            for i, x in enumerate(ligne):
                if i % 2 == 0:
                    subs.append(Sub(nom=f"Sub {i // 2 + 1}", modele=p.modele, x=r3(x),
                                    y=r3(p.y), z=z0))
                else:
                    subs.append(retourne(f"Sub retourné {i // 2 + 1}", x, z0))
            n_ret = n_av - 1
            notes.append(f"En ligne : {n_av} subs face au public, {n_ret} retourné(s) entre "
                         "eux (azimut 180°, polarité inversée).")
        if p.delai_cardio_ms is None:
            notes.append(f"Délai des retournés {d:.2f} ms = profondeur {m.profondeur:.2f} m / c "
                         "(écart entre les faces avant).")
        else:
            notes.append(f"Délai des retournés tiré de Composer : {d:g} ms (disposition "
                         "prévue par Composer non documentée).")
        if n_ret:
            arr = abs(n_av - n_ret * 10 ** (g / 20)) / n_av
            notes.append(
                "Caissons identiques omnidirectionnels, délai d'alignement "
                f"({m.profondeur / c * 1000:.2f} ms) : niveau derrière "
                + (f"{20 * math.log10(arr):+.1f} dB" if arr > 1e-3 else "annulé")
                + " par rapport aux seuls subs face au public. Annulation complète si les "
                "retournés rayonnent autant vers l'arrière que les autres : gain "
                f"{20 * math.log10(n_av / n_ret):+.1f} dB ici, ou préréglage cardioïde de "
                "l'amplificateur.")
    elif p.config == "endfire":
        e = p.ecart_rangees if p.ecart_rangees is not None else c / (4 * p.f_visee)
        if e < m.profondeur:
            notes.append(f"Entraxe {e:.2f} m plus petit que la profondeur du caisson : "
                         f"porté à {m.profondeur:.2f} m.")
            e = m.profondeur
        tau = p.delai_rangees_ms if p.delai_rangees_ms is not None else e / c * 1000
        r = max(1, p.rangees)
        for k in range(r):  # k = 0 : rangée arrière (côté scène), sans délai
            y = p.y - (r - 1 - k) * e
            for i, x in enumerate(xs):
                nom = f"Sub R{k + 1}" + (f"-{i + 1}" if len(xs) > 1 else "")
                subs.append(Sub(nom=nom, modele=p.modele, x=r3(x), y=r3(y), z=z0,
                                delai_ms=round(k * tau, 3)))
        if p.ecart_rangees is None:
            notes.append(f"Entraxe entre rangées {e:.2f} m = λ/4 à {p.f_visee:g} Hz ; délai "
                         f"{tau:.2f} ms par rangée (entraxe / c) : sommation en phase vers le "
                         "public, rejet arrière maximal à la fréquence visée.")
        else:
            notes.append(f"Entraxe {e:.3f} m et délai {tau:g} ms par rangée tirés de "
                         "Composer.")
        notes.append("R1 = rangée côté scène (sans délai) ; la dernière est la plus proche "
                     "du public.")
    elif p.config == "arc":
        if p.delais_arc_ms is not None:
            delais = list(p.delais_arc_ms)
            notes.append("Délais et écarts tirés de Composer (table « ln »).")
        else:
            w = max((abs(x - p.x) for x in xs), default=0.0)
            if len(xs) < 2 or p.ouverture <= 0 or w <= 0:
                delais = [0.0] * len(xs)
            else:
                rayon = w / math.sin(math.radians(min(p.ouverture, 179.0)) / 2)
                delais = [(rayon - math.sqrt(max(rayon ** 2 - (x - p.x) ** 2, 0.0))) / c * 1000
                          for x in xs]
                notes.append(f"Arc virtuel de rayon {rayon:.1f} m, ouverture {p.ouverture:g}° : "
                             f"délai = recul de chaque caisson sur l'arc / c (bords "
                             f"{max(delais):.2f} ms).")
        subs = [Sub(nom=f"Sub {i + 1}", modele=p.modele, x=r3(x), y=r3(p.y), z=z0,
                    delai_ms=round(d, 3)) for i, (x, d) in enumerate(zip(xs, delais))]
    return Resultat(subs, [re.sub(r"(\d)\.(\d)", r"\1,\2", n) for n in notes])


# --- Tables de Composer -------------------------------------------------------------------

def options_composer(table, config, colonnes=None):
    """[(libellé, {champs de Params})] tirés d'une table de délais de Composer
    (formats.composer.TableDelais). Interprétation NON validée."""
    if table is None:
        return []
    res, vus = [], set()
    fmt = lambda v: f"{v:g}".replace(".", ",")  # noqa: E731
    for l in table.lignes:
        if config == "endfire" and l.conf == "ef" and len(l.delais_ms) == 1 \
                and len(l.ecarts_mm) == 1:
            cle = (l.attenuation_hz, l.mode_delai, l.delais_ms[0], l.ecarts_mm[0])
            if cle in vus:
                continue
            vus.add(cle)
            res.append((f"Composer : atténuation {fmt(l.attenuation_hz or 0)} Hz, mode "
                        f"{l.mode_delai} — {fmt(l.ecarts_mm[0] / 1000)} m, "
                        f"{fmt(l.delais_ms[0])} ms",
                        {"ecart_rangees": l.ecarts_mm[0] / 1000,
                         "delai_rangees_ms": l.delais_ms[0]}))
        elif config == "cardio" and l.conf == "crd" and len(l.delais_ms) == 1:
            cle = (l.attenuation_hz, l.delais_ms[0])
            if cle in vus:
                continue
            vus.add(cle)
            res.append((f"Composer « crd » : atténuation {fmt(l.attenuation_hz or 0)} Hz — "
                        f"{fmt(l.delais_ms[0])} ms", {"delai_cardio_ms": l.delais_ms[0]}))
        elif config == "arc" and l.conf == "ln" and l.subs \
                and (colonnes is None or l.subs == colonnes) \
                and len(l.delais_ms) == l.subs and len(l.ecarts_mm) == l.subs:
            res.append((f"Composer « ln » {l.subs} subs, mode {l.mode_delai} — délais "
                        f"{' ; '.join(fmt(d) for d in l.delais_ms)} ms",
                        {"delais_arc_ms": list(l.delais_ms),
                         "ecarts_arc_m": [e / 1000 for e in l.ecarts_mm]}))
    return res


def un_clic(scene, config):
    """Params d'une application en un clic : réglages déduits des subs actuels. Cardioïde
    en ligne : autant de caissons qu'avant si leur nombre est impair (3 → 2 + 1 retourné)."""
    p = depuis_scene(scene)
    p.config = config
    if config == "cardio":
        p.colonnes = max(2, math.ceil(len(scene.subs) / 2))
    return p


def depuis_scene(scene, cat_subs_defaut="Sub générique"):
    """Params de départ d'après les subs actuels de la scène (modèle, centre, rangée avant)."""
    p = Params()
    subs = list(scene.subs)
    if subs:
        p.modele = subs[0].modele
        p.x = round(sum(s.x for s in subs) / len(subs), 2)
        p.y = round(max(s.y for s in subs), 2)
        p.colonnes = max(1, len({round(s.x, 2) for s in subs}))
    else:
        p.modele = cat_subs_defaut
        p.y = round(scene.plateau_avant + 0.4, 2)
    return p
