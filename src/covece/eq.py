"""Égalisation : filtres paramétriques de l'utilisateur et préréglages de Composer.

1. Filtres paramétriques (calculés EXACTEMENT, modèle analogique) : cloche, plateaux
   grave et aigu, passe-haut et passe-bas du 2e ordre. Formules de R. Bristow-Johnson
   (« Audio EQ Cookbook ») évaluées en s = j·f/f0, donc sans la déformation près de la
   fréquence de Nyquist d'un égaliseur numérique réel. Ils entrent dans le calcul
   (module et phase) comme le gain, le délai et le croisement.

2. Préréglages d'EQ de Composer (fichiers `equalizations_<modèle>.txt`) : ce sont des
   CODES à choisir sur l'amplificateur de chaque enceinte (ex. « S-2 », « -A-3 ») ; leurs
   courbes ne sont pas dans les fichiers, ils ne sont donc PAS simulés. Le choix d'un code
   suit l'interprétation (NON validée, à comparer à Composer) :
   - chaque module a son angle : celui qui le sépare du module du dessus (module 1 :
     angle flybar → module 1, ou 0 sans flybar) ;
   - la ligne retenue est celle dont la plage de nombre de modules, la plage d'angles et,
     si la colonne existe, la plage de distance contiennent ces valeurs ; la distance est
     la portée visée (public le plus loin, en mm).
"""
from __future__ import annotations

import re
from dataclasses import dataclass

import numpy as np

TYPES = ["Cloche", "Plateau grave", "Plateau aigu", "Passe-haut", "Passe-bas"]
SANS_GAIN = {"Passe-haut", "Passe-bas"}


def filtre_defaut(type_="Cloche", f=1000.0, gain_db=0.0, q=1.0, actif=True):
    """Filtre au format du projet (dictionnaire JSON)."""
    return {"type": type_, "f": float(f), "gain_db": float(gain_db), "q": float(q),
            "actif": bool(actif)}


def valider(filtre):
    """Contrôle un filtre ; ValueError si incohérent."""
    if filtre.get("type") not in TYPES:
        raise ValueError(f"type de filtre inconnu : {filtre.get('type')!r}")
    if not filtre.get("f", 0) > 0:
        raise ValueError("la fréquence doit être positive")
    if not filtre.get("q", 0) > 0:
        raise ValueError("le Q doit être positif")


def reponse_filtre(filtre, freqs):
    """Réponse complexe (nf,) d'un filtre."""
    f = np.asarray(freqs, float)
    if not filtre.get("actif", True):
        return np.ones(f.shape, complex)
    valider(filtre)
    s = 1j * f / filtre["f"]
    q = filtre["q"]
    t = filtre["type"]
    if t == "Passe-haut":
        return s ** 2 / (s ** 2 + s / q + 1)
    if t == "Passe-bas":
        return 1 / (s ** 2 + s / q + 1)
    a = 10 ** (filtre["gain_db"] / 40)
    if t == "Cloche":
        return (s ** 2 + s * a / q + 1) / (s ** 2 + s / (a * q) + 1)
    r = np.sqrt(a) / q
    if t == "Plateau grave":
        return a * (s ** 2 + r * s + a) / (a * s ** 2 + r * s + 1)
    return a * (a * s ** 2 + r * s + 1) / (s ** 2 + r * s + a)  # plateau aigu


def reponse(filtres, freqs):
    """Réponse complexe (nf,) d'une chaîne de filtres (produit)."""
    h = np.ones(np.shape(freqs), complex)
    for flt in filtres or ():
        h = h * reponse_filtre(flt, freqs)
    return h


def resume(filtres):
    """Texte court d'une chaîne de filtres (pour l'interface et le rapport)."""
    res = []
    for flt in filtres or ():
        base = f"{flt['type']} {flt['f']:g} Hz"
        if flt["type"] not in SANS_GAIN:
            base += f" {flt['gain_db']:+g} dB"
        base += f" Q {flt['q']:g}"
        res.append(base + ("" if flt.get("actif", True) else " (inactif)"))
    return res


# --- Préréglages de Composer ------------------------------------------------------------

@dataclass
class PresetModule:
    module: int  # 1 = en haut
    angle: float  # angle qui le sépare du module du dessus
    code: str | None  # None : aucune ligne ne convient
    candidats: list  # codes possibles si plusieurs lignes conviennent
    ligne: int | None  # numéro de ligne du fichier


def lisible(code):
    """Code de préréglage en clair. DVA (« C-3 ») : le chiffre semble être la position du
    sélecteur d'EQ du module (0 à 8 dans les tables) et la lettre la famille de courbure
    (S droit, C courbé, MC entre les deux) : déduction NON confirmée par dBTechnologies.
    Autres formes (VIO « forme-eq1-eq2 ») : rendues telles quelles."""
    if not code:
        return code
    m = re.fullmatch(r"([A-Za-z]+)-(\d+)", code.strip())
    return f"{m.group(2)} ({code.strip()})" if m else code


def angles_par_module(angles, angle_flybar=None):
    """Angle de chaque module avec celui du dessus (module 1 : flybar → 1 ou 0)."""
    return [float(angle_flybar or 0.0)] + [float(a) for a in angles]


def presets_composer(table, modules, angles, angle_flybar=None, distance_m=None):
    """Code de préréglage par module (interprétation non validée, voir le module)."""
    dist = None if distance_m is None else distance_m * 1000.0
    res = []
    for i, a in enumerate(angles_par_module(angles, angle_flybar)[:modules]):
        lignes = table.chercher(modules, a, dist)
        codes = list(dict.fromkeys(l.preset for l in lignes))
        res.append(PresetModule(i + 1, a, codes[0] if len(codes) == 1 else None, codes,
                                lignes[0].ligne if len(codes) == 1 else None))
    return res
