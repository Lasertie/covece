"""Modèle de projet : salle, scènes, line arrays, subs, auditeur, mesures.

Repère de la salle : x en largeur (gauche négatif), y en profondeur depuis le mur de
scène vers le public, z vers le haut, en mètres. Chaque scène a son propre repère
(origine et rotation dans la salle) ; ses éléments y sont placés.

Les métadonnées des champs (libellé, bornes, unité) servent à générer l'éditeur de
propriétés de l'interface.
"""
from __future__ import annotations

import json
from dataclasses import MISSING, asdict, dataclass, field, fields
from pathlib import Path

from .accroche import TROU_NIVEAU
from .materiaux import MATERIAUX


def champ(defaut=MISSING, libelle="", mini=None, maxi=None, unite="", pas=None,
          choix=None, fabrique=MISSING, aide="", decimales=2):
    meta = dict(libelle=libelle, mini=mini, maxi=maxi, unite=unite, pas=pas,
                choix=choix, aide=aide, decimales=decimales)
    if fabrique is not MISSING:
        return field(default_factory=fabrique, metadata=meta)
    return field(default=defaut, metadata=meta)


@dataclass
class ModeleEnceinte:
    """Caractéristiques utilisées par le calcul. `origine` dit d'où elles viennent."""
    nom: str
    type: str  # 'module' ou 'sub'
    hauteur: float  # m, hauteur de face (longueur de la source linéique pour un module)
    largeur: float
    profondeur: float
    masse_kg: float | None = None
    angles_permis: list = field(default_factory=lambda: [float(a) for a in range(11)])
    couverture_h: float = 100.0
    f_controle: float = 500.0
    rejet_arriere_db: float = -15.0
    cdg_profondeur: float | None = None  # m depuis la face avant (centre de gravité)
    flybar: object = None  # accroche.Flybar si le modèle est un flybar
    couverture_v: float = 360.0  # enceinte ponctuelle : ouverture verticale à -6 dB
    monde: frozenset = frozenset()  # familles compatibles (Composer : « world »)
    origine: str = "générique (valeurs indicatives, non sourcées)"


MODELES_GENERIQUES = {
    "Module générique": ModeleEnceinte("Module générique", "module", 0.35, 0.7, 0.5),
    "Sub générique": ModeleEnceinte("Sub générique", "sub", 0.55, 0.7, 0.75,
                                    angles_permis=[], couverture_h=360,
                                    rejet_arriere_db=0.0),
    "Front fill générique": ModeleEnceinte(
        "Front fill générique", "enceinte", 0.35, 0.25, 0.25, angles_permis=[],
        couverture_h=90.0, couverture_v=60.0, f_controle=1500.0, rejet_arriere_db=-15.0),
}


ACCROCHES = ["Site libre (2 points ou réglage manuel)", "1 point : trou du pivot"]
AUCUN_FLYBAR = "Aucun"


@dataclass
class LineArray:
    nom: str = champ("Line array", "Nom")
    modele: str = champ("Module générique", "Modèle de module")
    modules: int = champ(8, "Nombre de modules", 1, 32, decimales=0)
    angles: list = champ(libelle="Angles entre modules", unite="°",
                         fabrique=lambda: [0.0, 1.0, 1.0, 2.0, 3.0, 4.0, 6.0],
                         aide="n − 1 valeurs séparées par « ; »")
    x: float = champ(-7.0, "Position x", -500, 500, " m", 0.5)
    y: float = champ(2.0, "Position y", -500, 500, " m", 0.5)
    z: float = champ(8.0, "Accroche z (haut du module 1)", 0, 60, " m", 0.25)
    azimut: float = champ(0.0, "Azimut", -180, 180, " °", 1, aide="positif vers la droite")
    site: float = champ(2.0, "Site du 1er module", -30, 60, " °", 0.5,
                        aide="positif vers le bas ; en accroche 1 point, il est calculé "
                             "à partir du trou du pivot")
    delai_ms: float = champ(0.0, "Délai", 0, 500, " ms", 0.1)
    dephasage: float = champ(0.0, "Déphasage", -180, 180, " °", 5)
    inverse: bool = champ(False, "Polarité inversée")
    gain_db: float = champ(0.0, "Gain", -40, 20, " dB", 0.5)
    eq_active: bool = champ(True, "Égalisation active",
                            aide="filtres réglés dans Outils ▸ Égalisation")
    eq: list = field(default_factory=list)  # filtres (dictionnaires, voir eq.py)
    flybar: str = champ(AUCUN_FLYBAR, "Flybar")
    accroche: str = champ(ACCROCHES[0], "Accroche", choix=ACCROCHES)
    trou: str = champ(TROU_NIVEAU, "Trou du pivot",
                      aide="accroche 1 point ; « Auto » choisit le trou au-dessus du centre de "
                           "gravité pour que le flybar pende à plat (comme Composer)")
    jeu_prises: int = champ(1, "Points de levage (jeu)", 1, 4, decimales=0,
                            aide="certains flybars ont plusieurs jeux de points avant/arrière")
    angle_flybar: float = champ(0.0, "Angle flybar → module 1", -10, 20, " °", 0.5,
                                aide="réglé par la goupille dans la patte arrière du flybar "
                                     "(mêmes crans que les angles entre modules)")
    actif: bool = champ(True, "Actif")

    def __post_init__(self):
        self.ajuster_angles()

    def ajuster_angles(self):
        n = max(self.modules - 1, 0)
        a = [float(v) for v in self.angles][:n]
        self.angles = a + [a[-1] if a else 0.0] * (n - len(a))


@dataclass
class Sub:
    nom: str = champ("Sub", "Nom")
    modele: str = champ("Sub générique", "Modèle")
    x: float = champ(0.0, "Centre du caisson x", -500, 500, " m", 0.05)
    y: float = champ(2.0, "Centre du caisson y", -500, 500, " m", 0.05)
    z: float = champ(0.3, "Centre du caisson z", 0, 60, " m", 0.05,
                     aide="hauteur du centre ; pour empiler, ajouter la hauteur du caisson")
    azimut: float = champ(0.0, "Orientation (azimut)", -180, 180, " °", 5,
                          aide="0 = face au public ; 180 = face à la scène. Le centre "
                               "acoustique est au milieu de la face avant.")
    rejet_arriere_db: float = champ(0.0, "Rejet arrière d'un caisson seul", -30, 0, " dB", 1,
                                    aide="0 = omnidirectionnel (par défaut). Valeur à mesurer "
                                         "ou à prendre chez le fabricant ; appliquée à toutes "
                                         "les fréquences.")
    delai_ms: float = champ(0.0, "Délai", 0, 500, " ms", 0.05)
    dephasage: float = champ(0.0, "Déphasage", -180, 180, " °", 5)
    inverse: bool = champ(False, "Polarité inversée")
    gain_db: float = champ(0.0, "Gain", -40, 20, " dB", 0.5)
    eq_active: bool = champ(True, "Égalisation active",
                            aide="filtres réglés dans Outils ▸ Égalisation")
    eq: list = field(default_factory=list)  # filtres (dictionnaires, voir eq.py)
    actif: bool = champ(True, "Actif")


@dataclass
class Enceinte:
    """Enceinte ponctuelle : front fill, délai, renfort latéral (une seule source)."""
    nom: str = champ("Front fill", "Nom")
    modele: str = champ("Front fill générique", "Modèle")
    x: float = champ(0.0, "Position x", -500, 500, " m", 0.1)
    y: float = champ(9.0, "Position y", -500, 500, " m", 0.1)
    z: float = champ(1.3, "Hauteur du centre acoustique", 0, 60, " m", 0.05)
    azimut: float = champ(0.0, "Azimut", -180, 180, " °", 5, aide="positif vers la droite")
    site: float = champ(0.0, "Inclinaison (site)", -90, 90, " °", 1,
                        aide="positif vers le bas ; négatif : visée vers le haut")
    delai_ms: float = champ(0.0, "Délai", 0, 500, " ms", 0.1,
                            aide="en général : aligner sur les line arrays au premier rang")
    dephasage: float = champ(0.0, "Déphasage", -180, 180, " °", 5)
    inverse: bool = champ(False, "Polarité inversée")
    gain_db: float = champ(-6.0, "Gain", -40, 20, " dB", 0.5)
    eq_active: bool = champ(True, "Égalisation active",
                            aide="filtres réglés dans Outils ▸ Égalisation")
    eq: list = field(default_factory=list)
    actif: bool = champ(True, "Actif")


@dataclass
class Scene:
    nom: str = champ("Scène", "Nom")
    x0: float = champ(0.0, "Origine x", -1000, 1000, " m", 1)
    y0: float = champ(0.0, "Origine y", -1000, 1000, " m", 1)
    rotation: float = champ(0.0, "Rotation", -180, 180, " °", 5)
    plateau_largeur: float = champ(12.0, "Largeur du plateau", 0, 200, " m", 0.5)
    plateau_profondeur: float = champ(8.0, "Profondeur du plateau", 0, 200, " m", 0.5)
    plateau_hauteur: float = champ(1.2, "Hauteur du plateau", 0, 10, " m", 0.1)
    plateau_avant: float = champ(9.0, "Nez de scène (y local)", -100, 100, " m", 0.5,
                                 aide="le plateau s'étend vers l'arrière depuis ce point")
    actif: bool = champ(True, "Active")
    line_arrays: list = field(default_factory=list)
    subs: list = field(default_factory=list)
    enceintes: list = field(default_factory=list)  # front fills, délais… (Enceinte)


@dataclass
class Obstacle:
    """Boîte opaque posée dans la salle (régie, poteau, écran, tour de délais…)."""
    nom: str = champ("Obstacle", "Nom")
    x: float = champ(0.0, "Centre x", -1000, 1000, " m", 0.25)
    y: float = champ(20.0, "Centre y", -1000, 1000, " m", 0.25)
    z: float = champ(0.0, "Base (bas de l'obstacle)", 0, 100, " m", 0.1)
    largeur: float = champ(3.0, "Largeur", 0.05, 200, " m", 0.1)
    profondeur: float = champ(2.0, "Profondeur", 0.05, 200, " m", 0.1)
    hauteur: float = champ(2.5, "Hauteur", 0.05, 100, " m", 0.1)
    rotation: float = champ(0.0, "Rotation", -180, 180, " °", 5)
    actif: bool = champ(True, "Actif")


ORIENTATIONS = ["Horizontal", "Vertical, face à la scène (y constant)",
                "Vertical, dans la longueur (x constant)"]


@dataclass
class PlanCoupe:
    """Plan de visualisation 3D, fixe ou balayé."""
    nom: str = champ("Plan", "Nom")
    orientation: str = champ(ORIENTATIONS[0], "Orientation", choix=ORIENTATIONS)
    position: float = champ(1.6, "Position (plan fixe)", -1000, 1000, " m", 0.25,
                            aide="z, y ou x selon l'orientation")
    visible: bool = champ(True, "Visible")
    opacite: float = champ(0.7, "Opacité", 0.05, 1.0, "", 0.05)
    suivre_auditeur: bool = champ(False, "Suivre l'auditeur",
                                  aide="le plan passe par l'auditeur : hauteur d'oreille "
                                       "(horizontal), y ou x de l'auditeur (vertical) ; "
                                       "remplace la position et le balayage")
    balayage: bool = champ(False, "Balayage")
    debut: float = champ(0.0, "Début du balayage", -1000, 1000, " m", 0.5)
    fin: float = champ(12.0, "Fin du balayage", -1000, 1000, " m", 0.5)
    vitesse: float = champ(1.0, "Vitesse", 0.05, 50, " m/s", 0.1)
    aller_retour: bool = champ(True, "Aller-retour")
    pas: float = 1.0  # inutilisé depuis le calcul en volume ; gardé pour les anciens projets
    resolution: float = champ(0.5, "Résolution", 0.1, 5, " m", 0.1,
                              aide="pas du volume calculé : le plus fin des plans visibles, "
                                   "agrandi si la salle est très grande")


@dataclass
class Salle:
    largeur: float = champ(30.0, "Largeur", 2, 1000, " m", 1)
    profondeur: float = champ(40.0, "Profondeur", 2, 1000, " m", 1)
    hauteur: float = champ(12.0, "Hauteur", 2, 200, " m", 0.5)
    ordre: int = champ(1, "Ordre des réflexions", 0, 3, decimales=0,
                       aide="0 = champ libre ; 3 = calcul plus lent")
    sol: str = champ("Public", "Sol", choix=list(MATERIAUX))
    plafond: str = champ("Béton", "Plafond", choix=list(MATERIAUX))
    mur_gauche: str = champ("Béton", "Mur gauche", choix=list(MATERIAUX))
    mur_droit: str = champ("Béton", "Mur droit", choix=list(MATERIAUX))
    mur_scene: str = champ("Rideau lourd", "Mur de scène", choix=list(MATERIAUX))
    mur_fond: str = champ("Béton", "Mur du fond", choix=list(MATERIAUX))
    gradin_debut: float = champ(25.0, "Début des gradins (y)", 0, 1000, " m", 1)
    gradin_pente: float = champ(0.0, "Pente des gradins", 0, 45, " °", 1,
                                aide="0 = sol plat. Le volume sous la pente est plein : "
                                     "le public est placé dessus, la pente réfléchit le son "
                                     "et masque le bas des murs ; jusqu'au mur du fond.")
    gradin_materiau: str = champ("Public", "Surface des gradins", choix=list(MATERIAUX))

    SURFACES = {"Sol": "sol", "Plafond": "plafond", "Mur gauche": "mur_gauche",
                "Mur droit": "mur_droit", "Mur de scène": "mur_scene", "Mur du fond": "mur_fond",
                "Gradins": "gradin_materiau"}

    def materiau(self, surface):
        return getattr(self, self.SURFACES[surface])

    def z_sol(self, y):
        """Hauteur du sol d'écoute (gradins) à la profondeur y."""
        import numpy as np
        if not 0 < self.gradin_pente < 89:
            return np.zeros_like(np.asarray(y, float))
        return np.maximum(0.0, (np.asarray(y, float) - self.gradin_debut)) * \
            np.tan(np.radians(self.gradin_pente))

    @property
    def avec_gradins(self):
        return 0 < self.gradin_pente < 89 and self.gradin_debut < self.profondeur


@dataclass
class ZonePublic:
    """Zone où se trouve le public : sert à juger la régularité et à l'optimiser."""
    auto: bool = champ(True, "Automatique",
                       aide="de 1 m devant le nez de la scène principale au mur du fond, "
                            "à 0,5 m des murs")
    x_min: float = champ(-14.5, "x de", -1000, 1000, " m", 0.5)
    x_max: float = champ(14.5, "x à", -1000, 1000, " m", 0.5)
    y_min: float = champ(10.0, "y de", -1000, 1000, " m", 0.5)
    y_max: float = champ(39.5, "y à", -1000, 1000, " m", 0.5)
    hauteur: float = champ(2.0, "Hauteur (cube 3D)", 0.5, 20, " m", 0.1,
                           aide="hauteur du cube qui montre le public dans la vue 3D ; "
                                "n'entre dans aucun calcul")


@dataclass
class Auditeur:
    x: float = champ(4.0, "Position x", -1000, 1000, " m", 0.5)
    y: float = champ(20.0, "Position y", -1000, 1000, " m", 0.5)
    oreille: float = champ(1.6, "Hauteur d'oreille", 0, 5, " m", 0.1)


@dataclass
class Reglages:
    temperature: float = champ(20.0, "Température", -20, 45, " °C", 1)
    humidite: float = champ(50.0, "Humidité relative", 0, 100, " %", 5)
    absorption_air: bool = champ(True, "Absorption de l'air (ISO 9613-1)")
    croisement: bool = champ(True, "Croisement subs / têtes (LR 24 dB/oct)")
    f_croisement: float = champ(120.0, "Fréquence de croisement", 30, 300, " Hz", 5)
    resolution: float = champ(0.5, "Résolution des cartes", 0.1, 5, " m", 0.1)
    mode_avance: bool = champ(False, "Mode avancé (plusieurs scènes)")


@dataclass
class Mesure:
    nom: str = champ("Mesure", "Nom")
    fichier: str = champ("", "Fichier")
    x: float = champ(0.0, "Position x", -1000, 1000, " m", 0.5)
    y: float = champ(15.0, "Position y", -1000, 1000, " m", 0.5)
    z: float = champ(1.6, "Hauteur du micro", 0, 50, " m", 0.1)


@dataclass
class Projet:
    salle: Salle = field(default_factory=Salle)
    scenes: list = field(default_factory=list)
    auditeur: Auditeur = field(default_factory=Auditeur)
    reglages: Reglages = field(default_factory=Reglages)
    mesures: list = field(default_factory=list)
    obstacles: list = field(default_factory=list)
    plans: list = field(default_factory=list)
    zone_public: ZonePublic = field(default_factory=ZonePublic)
    dossier_composer: str = ""

    VERSION = 2
    # v1 : sans obstacles ni plans ; les subs y étaient repérés par leur centre acoustique
    # (positions reprises telles quelles : écart d’une demi-profondeur de caisson)
    VERSIONS_LUES = (1, 2)

    def vers_dict(self):
        d = asdict(self)
        d["version"] = self.VERSION
        return d

    def enregistrer(self, chemin):
        Path(chemin).write_text(json.dumps(self.vers_dict(), ensure_ascii=False, indent=2),
                                encoding="utf-8")

    @classmethod
    def depuis_dict(cls, d):
        if d.get("version") not in cls.VERSIONS_LUES:
            raise ValueError(f"version de projet non prise en charge : {d.get('version')!r}")

        def construire(type_, valeurs):
            noms = {f.name for f in fields(type_)}
            inconnus = set(valeurs) - noms
            if inconnus:
                raise ValueError(f"{type_.__name__} : champs inconnus {sorted(inconnus)}")
            return type_(**valeurs)

        scenes = []
        for s in d.get("scenes", []):
            s = dict(s)
            las = [construire(LineArray, v) for v in s.pop("line_arrays", [])]
            subs = [construire(Sub, v) for v in s.pop("subs", [])]
            enc = [construire(Enceinte, v) for v in s.pop("enceintes", [])]
            scenes.append(construire(Scene, {**s, "line_arrays": las, "subs": subs,
                                             "enceintes": enc}))
        return cls(salle=construire(Salle, d.get("salle", {})), scenes=scenes,
                   auditeur=construire(Auditeur, d.get("auditeur", {})),
                   zone_public=construire(ZonePublic, d.get("zone_public", {})),
                   reglages=construire(Reglages, d.get("reglages", {})),
                   mesures=[construire(Mesure, m) for m in d.get("mesures", [])],
                   obstacles=[construire(Obstacle, o) for o in d.get("obstacles", [])],
                   plans=[construire(PlanCoupe, p) for p in d.get("plans", [])],
                   dossier_composer=d.get("dossier_composer", ""))

    @classmethod
    def ouvrir(cls, chemin):
        return cls.depuis_dict(json.loads(Path(chemin).read_text(encoding="utf-8")))


def projet_defaut():
    """Deux line arrays en hauteur sur les côtés, deux subs au sol au centre, deux front
    fills sur le nez de scène."""
    scene = Scene(nom="Scène principale")
    scene.line_arrays = [
        LineArray(nom="LA gauche", x=-7.0, y=8.5, azimut=0.0),
        LineArray(nom="LA droit", x=7.0, y=8.5, azimut=0.0),
    ]
    scene.subs = [Sub(nom="Sub gauche", x=-1.0, y=9.4), Sub(nom="Sub droit", x=1.0, y=9.4)]
    scene.enceintes = front_fills(scene)
    return Projet(scenes=[scene])


def front_fills(scene, n=2):
    """Front fills posés sur le nez de scène, répartis sur la largeur du plateau."""
    larg = scene.plateau_largeur
    xs = [larg * ((i + 0.5) / n - 0.5) for i in range(n)]
    return [Enceinte(nom=f"Front fill {i + 1}", x=round(x, 2), y=scene.plateau_avant - 0.3,
                     z=round(scene.plateau_hauteur + 0.2, 2)) for i, x in enumerate(xs)]


# Sections de l'éditeur de propriétés : (titre, champs, repliée par défaut)
SECTIONS = {
    "LineArray": [
        ("Général", ["nom", "modele", "modules", "actif"], False),
        ("Position", ["x", "y", "z", "azimut"], False),
        ("Angles", ["angles", "site"], False),
        ("Accroche", ["flybar", "accroche", "trou", "angle_flybar", "jeu_prises"], False),
        ("Signal", ["gain_db", "delai_ms", "inverse", "dephasage", "eq_active"], True),
    ],
    "Sub": [
        ("Général", ["nom", "modele", "actif"], False),
        ("Position", ["x", "y", "z", "azimut"], False),
        ("Signal", ["gain_db", "delai_ms", "inverse", "dephasage", "eq_active"], False),
        ("Directivité", ["rejet_arriere_db"], True),
    ],
    "Enceinte": [
        ("Général", ["nom", "modele", "actif"], False),
        ("Position", ["x", "y", "z", "azimut", "site"], False),
        ("Signal", ["gain_db", "delai_ms", "inverse", "dephasage", "eq_active"], False),
    ],
    "ZonePublic": [
        ("Zone du public", ["auto", "x_min", "x_max", "y_min", "y_max", "hauteur"], False),
    ],
    "Scene": [
        ("Général", ["nom", "actif"], False),
        ("Position dans la salle", ["x0", "y0", "rotation"], False),
        ("Plateau", ["plateau_largeur", "plateau_profondeur", "plateau_hauteur",
                     "plateau_avant"], True),
    ],
    "Obstacle": [
        ("Général", ["nom", "actif"], False),
        ("Position", ["x", "y", "z", "rotation"], False),
        ("Dimensions", ["largeur", "profondeur", "hauteur"], False),
    ],
    "Salle": [
        ("Dimensions", ["largeur", "profondeur", "hauteur"], False),
        ("Matériaux", ["sol", "plafond", "mur_gauche", "mur_droit", "mur_scene", "mur_fond"], False),
        ("Gradins", ["gradin_pente", "gradin_debut", "gradin_materiau"], True),
        ("Réflexions", ["ordre"], False),
    ],
    "Reglages": [
        ("Air", ["temperature", "humidite", "absorption_air"], False),
        ("Croisement subs / têtes", ["croisement", "f_croisement"], False),
        ("Cartes", ["resolution"], False),
        ("Projet", ["mode_avance"], False),
    ],
    "PlanCoupe": [
        ("Général", ["nom", "orientation", "visible", "opacite", "resolution"], False),
        ("Position", ["suivre_auditeur", "balayage", "position", "debut", "fin", "vitesse", "aller_retour"],
         False),
    ],
}
