"""Import minimal de positions depuis un fichier MVR (My Virtual Rig, GDTF/MVR, DIN SPEC 15801).

EXPÉRIMENTAL : seuls le nom, la classe et la position des objets sont lus
(GeneralSceneDescription.xml, matrices en millimètres, accumulées le long des
groupes). Les modèles 3D, la géométrie GDTF et les propriétés acoustiques sont ignorés.
"""
from __future__ import annotations

import re
import zipfile
from dataclasses import dataclass
from xml.etree import ElementTree as ET

import numpy as np

OBJETS = ("SceneObject", "Fixture", "Truss", "Support", "VideoScreen", "Projector")


@dataclass
class ObjetMVR:
    nom: str
    classe: str
    position: np.ndarray  # m, repère MVR (z vers le haut)
    rotation: np.ndarray  # 3×3


def lire_matrice(texte):
    """'{u1,u2,u3}{v1,v2,v3}{w1,w2,w3}{o1,o2,o3}' → matrice 4×4 (translation en m)."""
    blocs = re.findall(r"\{([^}]*)\}", texte or "")
    if len(blocs) != 4:
        raise ValueError(f"matrice MVR mal formée : {texte!r}")
    v = [[float(x) for x in b.split(",")] for b in blocs]
    if any(len(r) != 3 for r in v):
        raise ValueError(f"matrice MVR mal formée : {texte!r}")
    m = np.eye(4)
    m[:3, :3] = np.array(v[:3]).T
    m[:3, 3] = np.array(v[3]) / 1000
    return m


def lire_mvr(chemin):
    with zipfile.ZipFile(chemin) as z:
        try:
            xml = z.read("GeneralSceneDescription.xml")
        except KeyError:
            raise ValueError("GeneralSceneDescription.xml absent : fichier MVR invalide") from None
    racine = ET.fromstring(xml)
    res = []

    def parcourir(element, parent):
        for enfant in element:
            balise = enfant.tag.split("}")[-1]
            m = parent
            mat = enfant.find("Matrix")
            if mat is not None:
                m = parent @ lire_matrice(mat.text)
            if balise in OBJETS:
                res.append(ObjetMVR(enfant.get("name", "") or balise, balise,
                                    m[:3, 3].copy(), m[:3, :3].copy()))
            parcourir(enfant, m)

    parcourir(racine, np.eye(4))
    return res
