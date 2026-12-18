"""Lecteur STRICT et en lecture seule des fichiers texte `ini/` de dBTechnologies Composer.

Les données ne sont jamais copiées dans le dépôt : elles sont lues depuis le dossier
d'installation indiqué par l'utilisateur. Le lecteur refuse toute ligne qu'il ne sait
pas interpréter (ErreurFormat avec fichier et numéro de ligne) et signale les doublons
contradictoires au lieu de les trancher.

Les valeurs sont restituées telles quelles ; leur sens exact (unités, usage dans les
formules de Composer) n'est pas documenté par le fabricant : « lu, non interprété ».
"""
from __future__ import annotations

import re
from dataclasses import dataclass, field
from pathlib import Path


class ErreurFormat(ValueError):
    def __init__(self, chemin, ligne, message):
        self.chemin, self.ligne = Path(chemin), ligne
        super().__init__(f"{Path(chemin).name}, ligne {ligne} : {message}")


_NOMBRE = re.compile(r"^-?\d+([.,]\d+)?$")


def nombre(texte, chemin="?", ligne=0):
    t = texte.strip()
    if not _NOMBRE.match(t):
        raise ErreurFormat(chemin, ligne, f"nombre attendu, trouvé {texte!r}")
    return float(t.replace(",", "."))


def entier(texte, chemin="?", ligne=0):
    v = nombre(texte, chemin, ligne)
    if v != int(v):
        raise ErreurFormat(chemin, ligne, f"entier attendu, trouvé {texte!r}")
    return int(v)


def liste_nombres(texte, chemin="?", ligne=0, sep="-"):
    """'3,5-0-0,5' → [3.5, 0.0, 0.5]. Les nombres négatifs sont donc impossibles ici."""
    morceaux = [m.strip() for m in texte.split(sep)]
    if any(m == "" for m in morceaux):
        raise ErreurFormat(chemin, ligne, f"liste mal formée : {texte!r}")
    return [nombre(m, chemin, ligne) for m in morceaux]


def lire_lignes(chemin):
    """Décode (UTF-8 avec BOM si valide, sinon latin-1) et renvoie [(n°, ligne)]."""
    brut = Path(chemin).read_bytes()
    try:
        texte = brut.decode("utf-8-sig")
    except UnicodeDecodeError:
        texte = brut.decode("latin-1")
    return list(enumerate(texte.replace("\r\n", "\n").replace("\r", "\n").split("\n"), 1))


def _sans_commentaire(ligne):
    return ligne.split("@", 1)[0]


def lignes_tableau(chemin, sep="|"):
    """Lignes de données d'un fichier en colonnes : [(n°, [cellules])].
    Ignore lignes vides et commentaires `@`."""
    res = []
    for n, brut in lire_lignes(chemin):
        if brut.lstrip().startswith("@") or not brut.strip():
            continue
        res.append((n, [c.strip() for c in _sans_commentaire(brut).split(sep)]))
    return res


# --- systemModules.ini ------------------------------------------------------------

TYPOLOGIES = {0: "flybar", 1: "sub", 2: "module", 3: "chariot", 4: "accessoire"}


@dataclass
class ModuleComposer:
    section: str
    nom: str
    modele: str
    typologie: int
    largeur_mm: float | None
    hauteur_mm: float | None
    profondeur_mm: float | None
    masse_g: float | None
    directivite: float | None
    angles: list
    max_spl: list  # une ou plusieurs valeurs, sens non documenté
    cdg_profondeur_mm: float | None = None  # DepthBarycentre : depuis l'avant (interprétation)
    mondes: frozenset = frozenset()  # « world » : familles de systèmes compatibles
    brut: dict = field(repr=False, default_factory=dict)

    @property
    def type(self):
        return TYPOLOGIES.get(self.typologie, "?")


def lire_ini(chemin):
    """INI simple : {section: {clé_minuscule: (valeur, n°)}}. Doublons refusés."""
    sections, courante = {}, None
    for n, brut in lire_lignes(chemin):
        ligne = _sans_commentaire(brut).strip()
        if not ligne or ligne.startswith(";"):
            continue
        if ligne.startswith("[") and ligne.endswith("]"):
            courante = ligne[1:-1].strip()
            if courante in sections:
                raise ErreurFormat(chemin, n, f"section répétée [{courante}]")
            sections[courante] = {}
            continue
        if "=" not in ligne or courante is None:
            raise ErreurFormat(chemin, n, f"ligne non reconnue : {brut.strip()!r}")
        cle, val = (t.strip() for t in ligne.split("=", 1))
        cle = cle.lower()
        if cle in sections[courante]:
            raise ErreurFormat(chemin, n, f"clé répétée {cle!r} dans [{courante}]")
        sections[courante][cle] = (val, n)
    return sections


def lire_modules(chemin):
    res = []
    for sec, cles in lire_ini(chemin).items():
        if not sec.lower().startswith("module"):
            continue

        def opt(cle, conv=nombre):
            if cle not in cles or cles[cle][0] == "":
                return None
            return conv(cles[cle][0], chemin, cles[cle][1])

        for obligatoire in ("typology", "name"):
            if obligatoire not in cles:
                raise ErreurFormat(chemin, 0, f"[{sec}] sans clé {obligatoire!r}")
        angles = opt("splayangles", liste_nombres) or []
        res.append(ModuleComposer(
            section=sec, nom=cles["name"][0], modele=cles.get("model", ("", 0))[0],
            typologie=opt("typology", entier), largeur_mm=opt("width"),
            hauteur_mm=opt("height"), profondeur_mm=opt("depth"), masse_g=opt("weight"),
            directivite=opt("directivity"), angles=angles, max_spl=opt("maxspl", liste_nombres) or [],
            cdg_profondeur_mm=opt("depthbarycentre"),
            mondes=frozenset(int(v) for v in (opt("world", liste_nombres) or [])),
            brut={k: v for k, (v, _) in cles.items()}))
    return res


# --- delays_<modèle>.txt ------------------------------------------------------------

@dataclass
class LigneDelai:
    ligne: int
    conf: str  # ef, crd, ln, c, lr...
    subs: int | None
    attenuation_hz: float | None
    mode_delai: int | None
    croisements_hz: list
    delais_ms: list
    ecarts_mm: list
    supplementaires: list = field(default_factory=list)  # colonnes non documentées

    @property
    def cle(self):
        return (self.conf, self.subs, self.attenuation_hz, self.mode_delai)


@dataclass
class TableDelais:
    chemin: Path
    lignes: list
    ambiguites: list  # [(clé, [LigneDelai...])]
    avertissements: list

    def chercher(self, conf, subs=None, attenuation_hz=None, mode_delai=None):
        """Lignes correspondantes. Plus d'une ligne distincte = ambiguïté à montrer."""
        res = [l for l in self.lignes if l.conf == conf
               and (subs is None or l.subs == subs)
               and (attenuation_hz is None or l.attenuation_hz == attenuation_hz)
               and (mode_delai is None or l.mode_delai == mode_delai)]
        return _dedoublonner(res)


def _dedoublonner(lignes):
    vus, res = set(), []
    for l in lignes:
        v = (l.cle, tuple(l.delais_ms), tuple(l.ecarts_mm), tuple(l.croisements_hz))
        if v not in vus:
            vus.add(v)
            res.append(l)
    return res


def lire_delais(chemin):
    lignes = []
    for n, c in lignes_tableau(chemin):
        if all(x == "" for x in c):
            continue
        if len(c) < 5:
            raise ErreurFormat(chemin, n, f"{len(c)} colonnes, au moins 5 attendues")
        c = c + [""] * max(0, 7 - len(c))
        conf, subs, att, mod, xo, dv, gap = c[:7]
        extra = [liste_nombres(x, chemin, n) for x in c[7:] if x]
        if not re.fullmatch(r"[a-z]+", conf):
            raise ErreurFormat(chemin, n, f"configuration inconnue {conf!r}")
        lignes.append(LigneDelai(
            n, conf, entier(subs, chemin, n) if subs else None,
            nombre(att, chemin, n) if att else None,
            entier(mod, chemin, n) if mod else None,
            liste_nombres(xo, chemin, n) if xo else [],
            liste_nombres(dv, chemin, n) if dv else [],
            liste_nombres(gap, chemin, n) if gap else [], extra))
    groupes = {}
    for l in lignes:
        groupes.setdefault(l.cle, []).append(l)
    ambiguites = [(k, g) for k, g in groupes.items() if len(_dedoublonner(g)) > 1]
    avert = []
    for l in lignes:
        if l.conf == "ln" and l.delais_ms and l.delais_ms != l.delais_ms[::-1]:
            avert.append(f"ligne {l.ligne} : délais « ln » non symétriques {l.delais_ms} "
                         "(faute de frappe possible dans le fichier)")
        if l.subs and l.conf == "ln":
            for nom, v in (("délais", l.delais_ms), ("écarts", l.ecarts_mm)):
                if v and len(v) != l.subs:
                    avert.append(f"ligne {l.ligne} : {len(v)} {nom} pour {l.subs} subs")
    return TableDelais(Path(chemin), lignes, ambiguites, avert)


# --- equalizations_<modèle>.txt -------------------------------------------------------

def _plage(texte, chemin, n):
    """'1-6' → (1, 6) ; '61000-n' → (61000, inf) ; '20999' → (None, 20999) (limite seule)."""
    t = texte.strip()
    m = re.fullmatch(r"(\d+(?:,\d+)?)\s*-\s*(\d+(?:,\d+)?|n)", t)
    if m:
        haut = float("inf") if m.group(2) == "n" else nombre(m.group(2), chemin, n)
        return nombre(m.group(1), chemin, n), haut
    if _NOMBRE.match(t):
        return None, nombre(t, chemin, n)
    raise ErreurFormat(chemin, n, f"plage attendue (a-b), trouvé {texte!r}")


@dataclass
class LigneEQ:
    """Ligne d'EQ telle que lue. `angles`, `distance_mm` et `decalage_oreille` peuvent
    manquer selon la famille d'enceintes ; une distance (None, x) est une limite seule
    (proche/lointain selon le préréglage N-/F-, interprétation laissée à l'utilisateur)."""
    ligne: int
    modules: tuple
    angles: tuple | None
    preset: str
    distance_mm: tuple | None
    decalage_oreille: float | None


@dataclass
class TableEQ:
    chemin: Path
    lignes: list

    def chercher(self, modules, angle=None, distance_mm=None):
        """Lignes candidates. Les colonnes absentes du fichier ne filtrent rien ;
        une limite seule ne filtre rien non plus (sens non documenté)."""
        def dans(plage, v):
            if plage is None or v is None or plage[0] is None:
                return True
            return plage[0] <= v <= plage[1]
        return [l for l in self.lignes if l.modules[0] <= modules <= l.modules[1]
                and dans(l.angles, angle) and dans(l.distance_mm, distance_mm)]


def lire_eq(chemin):
    lignes = []
    for n, c in lignes_tableau(chemin):
        if len(c) not in (3, 5):
            raise ErreurFormat(chemin, n, f"{len(c)} colonnes, 3 ou 5 attendues")
        c = c + ["", ""] if len(c) == 3 else c
        if not c[2] or "|" in c[2]:
            raise ErreurFormat(chemin, n, f"préréglage vide ou mal formé {c[2]!r}")
        modules = _plage(c[0], chemin, n)
        if modules[0] is None:
            raise ErreurFormat(chemin, n, f"plage de modules attendue, trouvé {c[0]!r}")
        lignes.append(LigneEQ(n, modules, _plage(c[1], chemin, n) if c[1] else None, c[2],
                              _plage(c[3], chemin, n) if c[3] else None,
                              nombre(c[4], chemin, n) if c[4] else None))
    return TableEQ(Path(chemin), lignes)


# --- coefficients_<modèle>.txt ----------------------------------------------------------

@dataclass
class LigneCoef:
    ligne: int
    forme: str
    caissons: str  # '8' ou combinaison '2+4', '4+n'
    hauteur: float
    coefficients: list


def lire_coefficients(chemin):
    res = []
    for n, c in lignes_tableau(chemin):
        if (len(c) != 4 or not re.fullmatch(r"[A-Z]+", c[0])
                or not re.fullmatch(r"\d+(\+(\d+|n))?", c[1])):
            raise ErreurFormat(chemin, n, f"ligne non reconnue {'|'.join(c)!r}")
        res.append(LigneCoef(n, c[0], c[1], nombre(c[2], chemin, n),
                             liste_nombres(c[3], chemin, n)))
    return res


# --- spls_<modèle>.txt -------------------------------------------------------------------

@dataclass
class BlocSPL:
    """Bloc de valeurs SPL par fréquence. Deux formats existent :
    'f || v - v - v' (têtes) et 'f | x | v' (subs, colonne x non documentée)."""
    titre: str
    colonnes: list
    frequences: list = field(default_factory=list)
    intermediaires: list = field(default_factory=list)
    valeurs: list = field(default_factory=list)


def lire_spls(chemin):
    blocs, entetes = [], []
    for n, brut in lire_lignes(chemin):
        s = brut.strip()
        if not s:
            continue
        if s.startswith("@"):
            entetes.append(s[1:].strip())
            continue
        if entetes or not blocs:
            titre = entetes[0].split("||")[-1].strip() if entetes else ""
            cols = [x.strip() for x in entetes[-1].split("-")] if len(entetes) > 1 else []
            blocs.append(BlocSPL(titre, cols))
            entetes = []
        if "||" in s:
            f, v = s.split("||", 1)
            inter = []
        else:
            morceaux = [x.strip() for x in s.split("|")]
            if len(morceaux) < 2:
                raise ErreurFormat(chemin, n, f"séparateur '|' ou '||' attendu : {s!r}")
            f, *inter, v = morceaux
            inter = [nombre(x, chemin, n) for x in inter]
        b = blocs[-1]
        vals = liste_nombres(v, chemin, n)
        if b.colonnes and len(vals) != len(b.colonnes):
            raise ErreurFormat(chemin, n, f"{len(vals)} valeurs pour {len(b.colonnes)} colonnes")
        if b.valeurs and len(vals) != len(b.valeurs[0]):
            raise ErreurFormat(chemin, n, "nombre de valeurs différent des lignes précédentes")
        b.frequences.append(nombre(f, chemin, n))
        b.intermediaires.append(inter)
        b.valeurs.append(vals)
    return blocs


# --- directivities.txt ---------------------------------------------------------------------

@dataclass
class TableDirectivites:
    modeles: list
    lignes: list  # [(freq_affichee, freq_utilisee, {modèle: angle}, défaut)]


def lire_directivites(chemin):
    modeles, lignes = None, []
    for n, brut in lire_lignes(chemin):
        s = brut.strip()
        if not s:
            continue
        if s.startswith("@"):
            if modeles is None and "|" in s:
                noms = [x.strip() for x in s.split("|", 1)[1].split("-")]
                if len(noms) < 3:
                    raise ErreurFormat(chemin, n, "en-tête de colonnes illisible")
                modeles = noms[1:-1]  # sans « freq used » ni « default vis. freq used »
            continue
        if modeles is None:
            raise ErreurFormat(chemin, n, "données avant l'en-tête")
        if "|" not in s:
            raise ErreurFormat(chemin, n, f"séparateur '|' attendu : {s!r}")
        fa, reste = s.split("|", 1)
        val = [x.strip() for x in reste.split("-")]
        defaut = val[-1] == "def"
        if defaut:
            val = val[:-1]
        if len(val) != len(modeles) + 1:
            raise ErreurFormat(chemin, n, f"{len(val)} valeurs pour {len(modeles) + 1} colonnes")
        nums = [nombre(x, chemin, n) for x in val]
        lignes.append((nombre(fa, chemin, n), nums[0], dict(zip(modeles, nums[1:])), defaut))
    return TableDirectivites(modeles or [], lignes)


def lire_configuration(chemin):
    """configurations_<modèle>.txt. Renvoie un entier (nombre minimal de modules
    recommandé) si le fichier ne contient qu'une valeur, une liste de combinaisons
    ('2+4') pour les systèmes mixtes, sinon le tableau brut
    [(n°, [cellules])] (format à colonnes des fichiers stack_*)."""
    utiles = [(n, _sans_commentaire(l).strip()) for n, l in lire_lignes(chemin)]
    utiles = [(n, v) for n, v in utiles if v and v != "n"]
    if len(utiles) == 1 and "|" not in utiles[0][1]:
        return entier(utiles[0][1], chemin, utiles[0][0])
    if utiles and all(re.fullmatch(r"\d+\+\d+", v) for _, v in utiles):
        return [v for _, v in utiles]  # combinaisons minimales (ex. '2+4')
    tableau = lignes_tableau(chemin)
    largeurs = {len(c) for _, c in tableau if any(c)}
    if len(largeurs) > 1 or any(len(c) < 2 for _, c in tableau):
        n = tableau[0][0] if tableau else 0
        raise ErreurFormat(chemin, n, f"tableau irrégulier (colonnes : {sorted(largeurs)})")
    return tableau


# --- Dossier d'installation ------------------------------------------------------------------

EMPLACEMENTS_PROBABLES = [
    "~/.wine-composer/drive_c/Program Files/dBTechnologies/dBTechnologies Composer",
    "~/.wine/drive_c/Program Files/dBTechnologies/dBTechnologies Composer",
    "~/.wine/drive_c/Program Files (x86)/dBTechnologies/dBTechnologies Composer",
]


def detecter_dossier():
    for e in EMPLACEMENTS_PROBABLES:
        p = Path(e).expanduser()
        if (p / "ini" / "general" / "systemModules.ini").is_file():
            return p
    racine = Path("~/.steam/steam/steamapps/compatdata").expanduser()
    if racine.is_dir():
        for p in racine.glob("*/pfx/drive_c/Program Files*/dBTechnologies/dBTechnologies Composer"):
            if (p / "ini" / "general" / "systemModules.ini").is_file():
                return p
    return None


# --- flybarbarycentres_<flybar>.txt ------------------------------------------------

@dataclass
class TrouPivot:
    x_mm: float  # depuis l'avant du flybar
    libelle: str  # numéro(s) du trou et sens du pivot (VA / VD), tel quel
    capacite: str  # texte brut, non interprété (la charge admissible reste à Composer)


@dataclass
class DonneesFlybar:
    chemin: Path
    trous: list  # [TrouPivot]
    decalage_mm: float | None  # [offset] : demi-distance entre centres des trous
    crochet_mm: float | None  # [pivothookingpointdistance]
    prises: list  # [((x_av, y_av), (x_ar, y_ar))] en mm ; y depuis le dessus du flybar
    sections: dict = field(repr=False, default_factory=dict)  # lignes brutes par section


def lire_flybar(chemin):
    """Trous du pivot et points de levage d'un flybar. Les capacités et limites de force
    sont gardées en texte brut et ne sont pas utilisées."""
    sections, courante = {}, None
    for n, brut in lire_lignes(chemin):
        ligne = _sans_commentaire(brut).strip()
        if not ligne:
            continue
        if ligne.startswith("[") and ligne.endswith("]"):
            courante = ligne[1:-1].strip().lower()
            if courante in sections:
                raise ErreurFormat(chemin, n, f"section répétée [{courante}]")
            sections[courante] = []
            continue
        if courante is None:
            raise ErreurFormat(chemin, n, f"donnée hors section : {brut.strip()!r}")
        sections[courante].append((n, [c.strip() for c in ligne.split("|")]))
    if "pivotpositions" not in sections:
        raise ErreurFormat(chemin, 0, "section [pivotpositions] absente")
    trous = []
    for n, cel in sections["pivotpositions"]:
        cel = [c for c in cel if c != ""]
        if len(cel) < 2:
            raise ErreurFormat(chemin, n, f"ligne de trou incomplète : {cel}")
        trous.append(TrouPivot(nombre(cel[0], chemin, n), cel[1], " | ".join(cel[2:])))
    xs = [t.x_mm for t in trous]
    if xs != sorted(xs) or len(set(xs)) != len(xs):
        raise ErreurFormat(chemin, 0, "positions de trous non strictement croissantes")

    def scalaire(nom):
        lignes = sections.get(nom, [])
        if not lignes:
            return None
        if len(lignes) != 1 or len(lignes[0][1]) != 1:
            raise ErreurFormat(chemin, lignes[0][0], f"[{nom}] : une seule valeur attendue")
        return nombre(lignes[0][1][0], chemin, lignes[0][0])

    prises = []
    for n, cel in sections.get("pickuppoints", []):
        cel = [c for c in cel if c != ""]
        if len(cel) != 2:
            raise ErreurFormat(chemin, n, f"points de levage : 2 colonnes attendues, {cel}")
        paire = []
        for c in cel:
            xy = c.split("/")
            if len(xy) != 2:
                raise ErreurFormat(chemin, n, f"point x/y attendu, trouvé {c!r}")
            paire.append((nombre(xy[0], chemin, n), nombre(xy[1], chemin, n)))
        prises.append(tuple(paire))
    return DonneesFlybar(Path(chemin), trous, scalaire("offset"),
                         scalaire("pivothookingpointdistance"), prises, sections)


class Installation:
    """Accès paresseux aux fichiers d'une installation de Composer."""

    def __init__(self, dossier):
        self.dossier = Path(dossier).expanduser()
        self.ini = self.dossier / "ini" if (self.dossier / "ini").is_dir() else self.dossier
        if not (self.ini / "general" / "systemModules.ini").is_file():
            raise FileNotFoundError(f"systemModules.ini introuvable sous {self.ini}")
        self._modules = None

    @property
    def modules(self):
        if self._modules is None:
            self._modules = lire_modules(self.ini / "general" / "systemModules.ini")
        return self._modules

    def fichiers(self, categorie):
        return sorted((self.ini / categorie).glob("*.txt"))

    def delais(self, modele):
        return lire_delais(self.ini / "delays" / f"delays_{modele.lower()}.txt")

    def eq(self, modele, pile=False):
        nom = f"{'stack_' if pile else ''}equalizations_{modele.lower()}.txt"
        return lire_eq(self.ini / "equalizations" / nom)

    def modeles_delais(self):
        return [p.stem.removeprefix("delays_") for p in self.fichiers("delays")]

    def flybar(self, modele):
        """Données de flybar, ou None si le fichier n'existe pas."""
        p = self.ini / "flybarbarycentres" / f"flybarbarycentres_{modele.lower()}.txt"
        return lire_flybar(p) if p.is_file() else None

    def modeles_eq(self):
        return [p.stem.removeprefix("equalizations_") for p in self.fichiers("equalizations")
                if not p.stem.startswith("stack_")]
