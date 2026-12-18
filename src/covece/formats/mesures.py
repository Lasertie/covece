"""Import de mesures (réponse en fréquence) : REW, Open Sound Meter, texte ou CSV.

Lecture stricte : un fichier est accepté s'il contient des lignes de données
numériques de même largeur, avec des fréquences strictement croissantes. Les lignes
d'en-tête ou de commentaire (`*`, `#`, `;`, `@`, `%` ou texte non numérique avant
les données) sont ignorées ; une ligne non numérique AU MILIEU des données est
refusée.

Colonnes : 1re = fréquence (Hz), 2e = niveau (dB), 3e éventuelle = phase (°).
Si un en-tête nomme les colonnes (phase, coherence...), il est utilisé.
"""
from __future__ import annotations

import re
from dataclasses import dataclass
from pathlib import Path

import numpy as np


class ErreurMesure(ValueError):
    pass


@dataclass
class Mesure:
    freqs: np.ndarray
    niveau_db: np.ndarray
    phase_deg: np.ndarray | None
    coherence: np.ndarray | None
    source: str


_COMMENTAIRES = ("*", "#", ";", "@", "%", "//")


def _separer(ligne):
    """Renvoie (morceaux, virgule_decimale). Séparateurs reconnus : tabulation,
    point-virgule, virgule (si aucune n'est suivie d'un chiffre puis d'un espace),
    espaces. La virgule décimale n'est admise que si la virgule n'est pas séparateur."""
    l = ligne.strip()
    if "\t" in l:
        morceaux, sep = l.split("\t"), "\t"
    elif ";" in l:
        morceaux, sep = l.split(";"), ";"
    elif "," in l and not re.search(r"\d,\d+\s+\S", l):
        morceaux, sep = l.split(","), ","
    else:
        morceaux, sep = l.split(), " "
    return [m.strip() for m in morceaux if m.strip() != ""], sep != ","


def _num(t, decimale_virgule):
    if decimale_virgule:
        t = t.replace(",", ".")
    return float(t)


def lire_mesure(chemin):
    brut = Path(chemin).read_bytes()
    try:
        texte = brut.decode("utf-8-sig")
    except UnicodeDecodeError:
        texte = brut.decode("latin-1")
    entete, donnees, debut = None, [], False
    for n, ligne in enumerate(texte.splitlines(), 1):
        s = ligne.strip()
        if not s:
            continue
        if s.startswith(_COMMENTAIRES):
            if not debut:
                entete = s.lstrip("*#;@%/ ").strip() or entete
                continue
            raise ErreurMesure(f"ligne {n} : commentaire au milieu des données")
        morceaux, virgule = _separer(s)
        try:
            valeurs = [_num(m, virgule) for m in morceaux]
        except ValueError:
            if debut:
                raise ErreurMesure(f"ligne {n} : valeur non numérique {s!r}") from None
            entete = s
            continue
        debut = True
        donnees.append((n, valeurs))
    if not donnees:
        raise ErreurMesure("aucune ligne de données")
    largeur = len(donnees[0][1])
    if largeur < 2:
        raise ErreurMesure("au moins deux colonnes attendues (fréquence, niveau)")
    for n, v in donnees:
        if len(v) != largeur:
            raise ErreurMesure(f"ligne {n} : {len(v)} colonnes au lieu de {largeur}")
    tab = np.array([v for _, v in donnees])
    f = tab[:, 0]
    if np.any(f <= 0) or np.any(np.diff(f) <= 0):
        raise ErreurMesure("fréquences non strictement croissantes ou non positives")
    noms = [m.lower() for m in _separer(entete)[0]] if entete else []
    i_phase = i_coh = None
    for i, nom in enumerate(noms[:largeur]):
        if "phase" in nom:
            i_phase = i
        elif "coh" in nom:
            i_coh = i
    if i_phase is None and not noms and largeur >= 3:
        i_phase = 2
    return Mesure(f, tab[:, 1], tab[:, i_phase] if i_phase is not None else None,
                  tab[:, i_coh] if i_coh is not None else None, str(chemin))


def recaler(freqs_sim, niveau_sim, mesure: Mesure, fmin=100.0, fmax=10000.0):
    """Décalage de niveau (médiane des écarts mesure − simulation sur [fmin, fmax]).
    Renvoie (décalage dB, niveau simulé interpolé aux fréquences de mesure)."""
    sim = np.interp(np.log(mesure.freqs), np.log(freqs_sim), niveau_sim,
                    left=np.nan, right=np.nan)
    m = (mesure.freqs >= fmin) & (mesure.freqs <= fmax) & np.isfinite(sim)
    if not np.any(m):
        raise ErreurMesure("aucune fréquence commune entre mesure et simulation")
    return float(np.median(mesure.niveau_db[m] - sim[m])), sim


def lisser(freqs, niveau_db, fraction):
    """Lissage énergétique par fenêtre glissante de 1/fraction d'octave (fraction 0 : aucun)."""
    f = np.asarray(freqs, float)
    v = np.asarray(niveau_db, float)
    if not fraction:
        return v.copy()
    e = 10 ** (v / 10)
    lf = np.log2(f)
    demi = 1 / (2 * fraction)
    res = np.empty_like(v)
    for i, x in enumerate(lf):
        m = np.abs(lf - x) <= demi
        res[i] = 10 * np.log10(np.mean(e[m]))
    return res
