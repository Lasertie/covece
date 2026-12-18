"""Orchestration : projet → sources physiques → cartes, coupes, réponses, réflexions.

Sans interface : toutes les fonctions sont testables directement.
"""
from __future__ import annotations

import os
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass

import numpy as np

from . import accroche, eq, geometrie, materiaux, obstacles, physique
from .modele import ACCROCHES, AUCUN_FLYBAR, MODELES_GENERIQUES, ORIENTATIONS, ModeleEnceinte, Projet, Sub

REFERENCE_M = 10.0  # 0 dB relatif = une source de gain 1, dans l'axe, à 10 m en champ libre


# --- Catalogue ---------------------------------------------------------------------

def catalogue(installation=None):
    """Modèles génériques + modules, subs et flybars lus dans Composer (si fourni).
    Composer fournit dimensions, masse, centre de gravité (profondeur), angles et trous
    des flybars ; la directivité reste générique."""
    from .bibliotheque import MODELES as OUVERTS
    cat = dict(MODELES_GENERIQUES) | OUVERTS
    if installation is None:
        return cat
    for m in installation.modules:
        if m.type == "flybar" and m.modele and m.masse_g and m.profondeur_mm and m.hauteur_mm:
            d = installation.flybar(m.modele)
            if d is None:
                continue
            fb = accroche.Flybar(
                m.modele, m.masse_g / 1000, m.profondeur_mm / 1000, m.hauteur_mm / 1000,
                (m.cdg_profondeur_mm if m.cdg_profondeur_mm is not None else m.profondeur_mm / 2) / 1000,
                [(t.libelle, t.x_mm / 1000) for t in d.trous], (d.crochet_mm or 0) / 1000,
                [((a[0] / 1000, a[1] / 1000), (r[0] / 1000, r[1] / 1000)) for a, r in d.prises])
            cat[m.modele] = ModeleEnceinte(
                m.modele, "flybar", m.hauteur_mm / 1000, (m.largeur_mm or 0) / 1000,
                m.profondeur_mm / 1000, m.masse_g / 1000, angles_permis=[], flybar=fb,
                monde=m.mondes, origine="fichiers de Composer (systemModules.ini, flybarbarycentres)")
            continue
        if m.type not in ("module", "sub") or not m.modele or not m.hauteur_mm:
            continue
        est_module = m.type == "module"
        cat[m.modele] = ModeleEnceinte(
            nom=m.modele, type=m.type, hauteur=m.hauteur_mm / 1000,
            largeur=(m.largeur_mm or 0) / 1000, profondeur=(m.profondeur_mm or 0) / 1000,
            masse_kg=m.masse_g / 1000 if m.masse_g else None,
            angles_permis=list(m.angles) if est_module else [],
            couverture_h=100.0 if est_module else 360.0,
            rejet_arriere_db=-15.0 if est_module else 0.0,
            cdg_profondeur=m.cdg_profondeur_mm / 1000 if m.cdg_profondeur_mm is not None else None,
            monde=m.mondes,
            origine="dimensions, masse, centre de gravité et angles : fichiers de Composer ; "
                    "directivité : générique (non sourcée)")
    return cat


def flybars_compatibles(cat, nom_module):
    m = cat.get(nom_module)
    return [n for n, f in cat.items() if f.type == "flybar"
            and (m is None or not m.monde or not f.monde or m.monde & f.monde)]


def flybar_par_defaut(cat, nom_module):
    """Flybar dont le nom finit comme le module (VIOL210 → DRK210), sinon aucun."""
    compat = flybars_compatibles(cat, nom_module)
    for n in compat:
        chiffres = "".join(ch for ch in n if ch.isdigit())
        if chiffres and nom_module.upper().endswith(chiffres) and nom_module[-len(chiffres) - 1].isalpha():
            return n
    return AUCUN_FLYBAR


def modele_de(cat, nom, type_attendu):
    m = cat.get(nom)
    if m is None or m.type != type_attendu:
        return MODELES_GENERIQUES[{"module": "Module générique", "enceinte":
                                   "Front fill générique"}.get(type_attendu, "Sub générique")]
    return m


# --- Repères -------------------------------------------------------------------------

def vers_salle(scene, x, y, z=0.0):
    """Coordonnées locales d'une scène → coordonnées de la salle."""
    t = np.radians(scene.rotation)
    return np.array([scene.x0 + x * np.cos(t) + y * np.sin(t),
                     scene.y0 - x * np.sin(t) + y * np.cos(t), z])


@dataclass
class LAPlace:
    scene: object
    la: object
    modele: ModeleEnceinte
    modules: list  # [geometrie.ModulePlace]
    accroche: object = None  # accroche.EtatAccroche (estimation) ou None
    site: float = 0.0  # site du module 1 réellement utilisé

    @property
    def azimut(self):
        return self.scene.rotation + self.la.azimut

    @property
    def point_accroche(self):
        return vers_salle(self.scene, self.la.x, self.la.y, self.la.z)


def flybar_de(cat, la):
    f = cat.get(la.flybar)
    return f.flybar if f is not None and f.type == "flybar" else None


def etat_accroche(la, cat, site=None, angles=None, trou="du line array", angle_flybar=None):
    """État d'accroche estimé du line array (None si la masse des modules est inconnue).
    En accroche 1 point, le site est celui que donne le trou choisi ; trou=None : le trou
    dont le site est le plus proche de `site`."""
    if trou == "du line array":
        trou = la.trou or accroche.TROU_NIVEAU
    m = modele_de(cat, la.modele, "module")
    if not m.masse_kg:
        return None
    cdg = m.cdg_profondeur if m.cdg_profondeur is not None else m.profondeur / 2
    return accroche.etat(m.hauteur, m.masse_kg, cdg, la.angles if angles is None else angles,
                         flybar_de(cat, la), la.accroche == ACCROCHES[1],
                         la.site if site is None else site, trou,
                         la.angle_flybar if angle_flybar is None else angle_flybar,
                         la.jeu_prises)


def accroches_possibles(cat, la):
    """Modes d'accroche proposés : sans points avant / arrière connus, 1 point seulement."""
    fb = flybar_de(cat, la)
    if fb is not None and not fb.prises:
        return [ACCROCHES[1]]
    return list(ACCROCHES)


def normaliser_accroches(projet: Projet, cat):
    """Met chaque line array dans un mode d'accroche possible ; en 1 point sans trou
    choisi, prend le trou automatique (flybar de niveau) et recalcule le site. Renvoie la
    liste des changements (texte)."""
    changes = []
    for sc in projet.scenes:
        for la in sc.line_arrays:
            possibles = accroches_possibles(cat, la)
            if la.accroche not in possibles:
                la.accroche = possibles[0]
                changes.append(f"{sc.nom} / {la.nom} : accroche 1 point ({la.flybar})")
            if la.accroche == ACCROCHES[1] and flybar_de(cat, la) is not None:
                try:
                    e = etat_accroche(la, cat)
                except ValueError:
                    continue
                if e is None:
                    continue
                if not la.trou:
                    la.trou = accroche.TROU_NIVEAU
                if abs(e.site_module1 - la.site) > 0.05:
                    changes.append(f"{sc.nom} / {la.nom} : trou « {e.trou} », site "
                                   f"{la.site:g}° → {e.site_module1:.1f}° (poids)")
                    la.site = round(e.site_module1, 2)
    return changes


def placer_line_arrays(projet: Projet, cat):
    res = []
    for sc in projet.scenes:
        if not sc.actif:
            continue
        for la in sc.line_arrays:
            la.ajuster_angles()
            m = modele_de(cat, la.modele, "module")
            try:
                ea = etat_accroche(la, cat)
            except ValueError:
                ea = None
            # site réellement obtenu : trou du pivot (1 point) ou équilibre sur un seul point
            # si une chaîne se détend (2 points) ; sinon le site réglé
            site = ea.site_module1 if ea is not None else la.site
            mods = geometrie.placer_modules(vers_salle(sc, la.x, la.y, la.z),
                                            sc.rotation + la.azimut, site,
                                            [m.hauteur] * la.modules, la.angles)
            res.append(LAPlace(sc, la, m, mods, ea, site))
    return res


def subs_places(projet: Projet, cat):
    """[(scène, sub, modèle, centre du caisson, azimut)] en coordonnées de salle."""
    res = []
    for sc in projet.scenes:
        if sc.actif:
            for s in sc.subs:
                res.append((sc, s, modele_de(cat, s.modele, "sub"),
                            vers_salle(sc, s.x, s.y, s.z), sc.rotation + s.azimut))
    return res


def enceintes_placees(projet: Projet, cat):
    """[(scène, enceinte, modèle, position, azimut, axe, haut)] en coordonnées de salle."""
    res = []
    for sc in projet.scenes:
        if not sc.actif:
            continue
        for e in sc.enceintes:
            m = modele_de(cat, e.modele, "enceinte")
            az = sc.rotation + e.azimut
            av = geometrie.rotation_azimut(az)
            t = np.radians(e.site)
            axe = av * np.cos(t) - np.array([0.0, 0.0, 1.0]) * np.sin(t)
            haut = av * np.sin(t) + np.array([0.0, 0.0, 1.0]) * np.cos(t)
            res.append((sc, e, m, vers_salle(sc, e.x, e.y, e.z), az, axe, haut))
    return res


def directivite_enceinte(m):
    return physique.Directivite(0.0, m.couverture_h, m.f_controle, m.rejet_arriere_db,
                                m.couverture_v)


def centre_acoustique_sub(modele, centre, azimut):
    """Milieu de la face avant : un caisson retourné a son centre acoustique derrière."""
    return np.asarray(centre, float) + geometrie.rotation_azimut(azimut) * modele.profondeur / 2


# --- Sources ---------------------------------------------------------------------------

def directivite_module(m):
    return physique.Directivite(m.hauteur, m.couverture_h, m.f_controle, m.rejet_arriere_db)


def sources_line_array(la, m, modules, reglages):
    d = directivite_module(m)
    return [physique.Source(
        mod.centre, mod.axe, mod.haut, d, la.gain_db, -1 if la.inverse else 1,
        la.dephasage, la.delai_ms,
        ("ph", reglages.f_croisement) if reglages.croisement else None,
        f"{la.nom} #{i + 1}", "la", la.eq if la.eq_active else None)
        for i, mod in enumerate(modules)]


CATEGORIES = ("la", "ff", "sub")  # line arrays, front fills et enceintes, subs


def categories(filtre):
    """Filtre de sources → ensemble de catégories. 'tout' ; 'la' (line arrays et front
    fills : tout ce qui est au-dessus du croisement) ; 'sub' ; ou un ensemble / une liste
    de catégories parmi CATEGORIES."""
    if isinstance(filtre, str):
        return {"tout": set(CATEGORIES), "la": {"la", "ff"}, "sub": {"sub"},
                "ff": {"ff"}}[filtre]
    return set(filtre) & set(CATEGORIES)


def sources(projet: Projet, cat, filtre="tout"):
    """filtre : voir `categories`."""
    r = projet.reglages
    res = []
    cats = categories(filtre)
    if "la" in cats:
        for lp in placer_line_arrays(projet, cat):
            if lp.la.actif:
                res += sources_line_array(lp.la, lp.modele, lp.modules, r)
    if "ff" in cats:
        for sc, e, m, pos, az, axe, haut in enceintes_placees(projet, cat):
            if e.actif:
                res.append(physique.Source(
                    pos, axe, haut, directivite_enceinte(m), e.gain_db,
                    -1 if e.inverse else 1, e.dephasage, e.delai_ms,
                    ("ph", r.f_croisement) if r.croisement else None, e.nom, "la",
                    e.eq if e.eq_active else None))
    if "sub" in cats:
        for sc, s, m, pos, az in subs_places(projet, cat):
            if not s.actif:
                continue
            # rejet arrière propre au caisson, appliqué à toutes les fréquences (f_controle 0)
            d = physique.Directivite(0.0, 360.0, 0.0, min(s.rejet_arriere_db, 0.0))
            res.append(physique.Source(
                centre_acoustique_sub(m, pos, az), geometrie.rotation_azimut(az), [0, 0, 1], d, s.gain_db,
                -1 if s.inverse else 1, s.dephasage, s.delai_ms,
                ("pb", r.f_croisement) if r.croisement else None, s.nom, "sub",
                s.eq if s.eq_active else None))
    return res


def salle_physique(projet: Projet):
    s = projet.salle
    return physique.SalleBoite(
        s.largeur, s.profondeur, s.hauteur,
        lambda nom, f: materiaux.coefficient_reflexion(s.materiau(nom), f),
        (s.gradin_debut, s.gradin_pente) if s.avec_gradins else None)


def obstacles_physiques(projet: Projet):
    res = []
    for o in projet.obstacles:
        if o.actif:
            res.append(obstacles.Boite([o.x, o.y, o.z + o.hauteur / 2],
                                       [o.largeur / 2, o.profondeur / 2, o.hauteur / 2],
                                       o.rotation, contourner_dessous=o.z > 0.05))
    return res


def dans_obstacles(projet: Projet, points):
    """Masque (forme des points sans la dernière dimension) : points à l'intérieur d'un
    volume plein (obstacle actif, ou sous la pente des gradins)."""
    pts = np.asarray(points, float)
    m = pts[..., 2] < projet.salle.z_sol(pts[..., 1]) - 1e-6
    for b in obstacles_physiques(projet):
        m |= b.contient(pts)
    return m


def celerite(projet):
    return physique.celerite(projet.reglages.temperature)


def _air(projet):
    r = projet.reglages
    return (r.temperature, r.humidite) if r.absorption_air else None


# --- Fréquences ------------------------------------------------------------------------

def frequences(mode, f, fmin=40.0, fmax=16000.0):
    """mode : 'unique' (f), 'tiers' ou 'octave' (bande centrée sur f), 'bande' (f = (fmin,
    fmax), trois fréquences par tiers d'octave… soit 9 par octave), 'large' (fmin à fmax)."""
    if mode == "unique":
        return np.array([float(f)])
    if mode == "tiers":
        return physique.frequences_bande(f, 3, 5)
    if mode == "octave":
        return physique.frequences_bande(f, 1, 9)
    if mode == "bande":
        a, b = sorted(float(x) for x in f)
        return physique.frequences_large_bande(a, max(b, a * 1.01), 6)
    if mode == "large":
        return physique.frequences_large_bande(fmin, fmax, 3)
    raise ValueError(mode)


# --- Calculs ---------------------------------------------------------------------------

@dataclass
class Resultat:
    total: np.ndarray  # (nf, n) pression complexe
    incoherent: np.ndarray  # (nf, n) Σ|p_source|²

    def niveau_db(self):
        """dB relatifs (0 dB = source de gain 1 à 10 m), moyenne énergétique en fréquence."""
        return physique.db(physique.somme_energetique(self.total) * REFERENCE_M)

    def interferences_db(self):
        """0 dB = sommation énergétique ; > 0 renforcement, < 0 annulation."""
        e_coh = np.mean(np.abs(self.total) ** 2, axis=0)
        e_inc = np.mean(self.incoherent, axis=0)
        return 10 * np.log10(np.maximum(e_coh, 1e-30) / np.maximum(e_inc, 1e-30))


def calculer(projet: Projet, cat, points, freqs, filtre="tout", srcs=None, annule=None):
    """Pression totale et somme incohérente aux points. Les modules d'un même line
    array sont sommés de façon cohérente entre eux (un « groupe »). Calcul réparti
    par blocs de points sur plusieurs fils (numpy libère le GIL).
    annule : fonction sans argument ; si elle renvoie vrai, le calcul s'interrompt."""
    srcs = sources(projet, cat, filtre) if srcs is None else srcs
    pts = np.asarray(points, float).reshape(-1, 3)
    freqs = np.atleast_1d(np.asarray(freqs, float))
    salle = salle_physique(projet)
    c, air, ordre = celerite(projet), _air(projet), projet.salle.ordre
    obs = obstacles_physiques(projet)
    groupes = {}
    for s in srcs:
        groupes.setdefault(s.etiquette.split(" #")[0], []).append(s)

    def bloc(sl):
        tot = np.zeros((len(freqs), sl.stop - sl.start), complex)
        inc = np.zeros(tot.shape)
        for g in groupes.values():
            if annule and annule():
                raise InterruptedError
            p = physique.pression(pts[sl], g, freqs, salle, ordre, c, air, obs)
            tot += p
            inc += np.abs(p) ** 2
        return sl, tot, inc

    total = np.zeros((len(freqs), len(pts)), complex)
    incoherent = np.zeros(total.shape)
    fils = max(1, (os.cpu_count() or 2) - 1)  # un cœur reste libre pour l'interface
    taille = max(4096, int(np.ceil(len(pts) / fils)))
    tranches = [slice(i, min(i + taille, len(pts))) for i in range(0, len(pts), taille)]
    with ThreadPoolExecutor(max_workers=fils) as ex:
        for sl, t, i in ex.map(bloc, tranches):
            total[:, sl], incoherent[:, sl] = t, i
    return Resultat(total, incoherent)


def grille_dessus(projet: Projet, resolution=None):
    s = projet.salle
    res = resolution or projet.reglages.resolution
    x = np.arange(-s.largeur / 2, s.largeur / 2 + 1e-9, res)
    y = np.arange(0, s.profondeur + 1e-9, res)
    gx, gy = np.meshgrid(x, y)
    gz = s.z_sol(gy) + projet.auditeur.oreille
    return x, y, np.stack([gx, gy, gz], axis=-1)


def grille_coupe(projet: Projet, lp: LAPlace, resolution=None, arriere=15.0):
    """Plan vertical passant par l'accroche du line array, dans son azimut.
    s < 0 : derrière le line array."""
    res = resolution or projet.reglages.resolution
    origine = lp.modules[0].haut_avant
    avant = geometrie.rotation_azimut(lp.azimut)
    s = np.arange(-arriere, projet.salle.profondeur + 1e-9, res)
    z = np.arange(0, projet.salle.hauteur + 1e-9, res)
    gs, gz = np.meshgrid(s, z)
    pts = np.zeros(gs.shape + (3,))
    pts[..., 0] = origine[0] + gs * avant[0]
    pts[..., 1] = origine[1] + gs * avant[1]
    pts[..., 2] = gz
    return s, z, pts


def grille_plan(projet: Projet, plan, position=None):
    """Points d'un plan de coupe (modele.PlanCoupe) à la position donnée.
    Renvoie (u, v, points (nv, nu, 3), origine, direction_u, direction_v)."""
    s = projet.salle
    res = plan.resolution
    pos = plan.position if position is None else position
    xs = np.arange(-s.largeur / 2, s.largeur / 2 + 1e-9, res)
    ys = np.arange(0, s.profondeur + 1e-9, res)
    zs = np.arange(0, s.hauteur + 1e-9, res)
    i = ORIENTATIONS.index(plan.orientation)
    if i == 0:
        u, v = xs, ys
        gu, gv = np.meshgrid(u, v)
        pts = np.stack([gu, gv, np.full(gu.shape, pos)], -1)
        du, dv = np.array([1.0, 0, 0]), np.array([0, 1.0, 0])
    elif i == 1:
        u, v = xs, zs
        gu, gv = np.meshgrid(u, v)
        pts = np.stack([gu, np.full(gu.shape, pos), gv], -1)
        du, dv = np.array([1.0, 0, 0]), np.array([0, 0, 1.0])
    else:
        u, v = ys, zs
        gu, gv = np.meshgrid(u, v)
        pts = np.stack([np.full(gu.shape, pos), gu, gv], -1)
        du, dv = np.array([0, 1.0, 0]), np.array([0, 0, 1.0])
    return u, v, pts, pts[0, 0], du, dv


def positions_plan(projet: Projet, plan):
    """Positions calculées pour un plan : une seule (plan fixe ou qui suit l'auditeur) ou
    la série du balayage, limitée à la salle."""
    s = projet.salle
    i = ORIENTATIONS.index(plan.orientation)
    bornes = [(0.0, s.hauteur), (0.0, s.profondeur), (-s.largeur / 2, s.largeur / 2)][i]
    if plan.suivre_auditeur:  # plan passant par l'auditeur (z, y ou x selon l'orientation)
        a = point_auditeur(projet)
        return np.array([float(np.clip(a[[2, 1, 0][i]], *bornes))])
    if not plan.balayage:
        return np.array([float(np.clip(plan.position, *bornes))])
    a, b = sorted((plan.debut, plan.fin))
    a, b = max(a, bornes[0]), min(b, bornes[1])
    if b <= a:
        return np.array([a])
    n = max(2, int(np.ceil((b - a) / plan.pas)) + 1)
    return np.linspace(a, b, n)


def zone_public(projet: Projet):
    """(x_min, x_max, y_min, y_max) de la zone du public, coordonnées de salle."""
    z, s = projet.zone_public, projet.salle
    if not z.auto:
        return (min(z.x_min, z.x_max), max(z.x_min, z.x_max),
                min(z.y_min, z.y_max), max(z.y_min, z.y_max))
    y0 = 0.5
    sc = next((x for x in projet.scenes if x.actif), None)
    if sc is not None:  # devant le nez de scène (scène tournée : coin le plus avancé)
        coins = [vers_salle(sc, x, sc.plateau_avant)[1]
                 for x in (-sc.plateau_largeur / 2, sc.plateau_largeur / 2)]
        if abs(sc.rotation) < 45:
            y0 = max(coins) + 1.0
    return (-s.largeur / 2 + 0.5, s.largeur / 2 - 0.5, min(y0, s.profondeur - 1.0),
            s.profondeur - 0.5)


def masque_zone(projet: Projet, x, y):
    """Booléens (ny, nx) : points de la grille de dessus dans la zone du public."""
    x0, x1, y0, y1 = zone_public(projet)
    X, Y = np.meshgrid(x, y)
    return (X >= x0) & (X <= x1) & (Y >= y0) & (Y <= y1)


def regularite(valeurs_db, masque):
    """Statistiques de régularité sur la zone : dict(p10, p90, ecart, mediane, n), ou None.
    ecart = P90 − P10 : la place la moins bien servie d'un dixième du public comparée à
    la mieux servie d'un dixième."""
    v = np.asarray(valeurs_db)[np.asarray(masque)]
    v = v[np.isfinite(v)]
    if v.size < 5:
        return None
    p10, p50, p90 = np.percentile(v, [10, 50, 90])
    return {"p10": float(p10), "p90": float(p90), "ecart": float(p90 - p10),
            "mediane": float(p50), "n": int(v.size)}


def point_auditeur(projet: Projet):
    a = projet.auditeur
    return np.array([a.x, a.y, float(projet.salle.z_sol(a.y)) + a.oreille])


def frequences_reponse(fmin=20.0, fmax=20000.0, par_octave=24):
    return physique.frequences_large_bande(fmin, fmax, par_octave)


def reponse(projet: Projet, cat, point, freqs=None, filtre="tout"):
    """Réponse en fréquence (dB relatifs) au point."""
    freqs = frequences_reponse() if freqs is None else freqs
    r = calculer(projet, cat, np.asarray(point)[None, :], freqs, filtre)
    return freqs, physique.db(r.total[:, 0] * REFERENCE_M)


# --- Réflexions --------------------------------------------------------------------------

@dataclass
class Trajet:
    surface: str
    materiau: str
    impact: np.ndarray | None
    incidence: float | None
    longueur: float
    retard_ms: float
    attenuation_db: dict  # {fréquence: dB par rapport au direct non masqué}
    masque: bool = False  # trajet traversant un obstacle (diffraction estimée incluse)


def trajets(projet: Projet, source_pos, point, bandes=(125, 1000, 4000)):
    """Trajet direct et réflexions spéculaires du premier ordre."""
    salle = projet.salle
    c = celerite(projet)
    src, aud = np.asarray(source_pos, float), np.asarray(point, float)
    direct = float(np.linalg.norm(aud - src))
    obs = obstacles_physiques(projet)
    fb = np.array(bandes, float)

    def masquage(*segments):
        k = np.ones(len(fb))
        touche = False
        for a, b in segments:
            m = obstacles.facteur_trajet(a, np.asarray(b)[None, :], obs, fb, c) if obs else None
            if m is not None:
                k = k * np.abs(m[:, 0])
                touche = touche or bool(np.any(np.abs(m[:, 0]) < 1))
        return k, touche

    k0, m0 = masquage((src, aud))
    res = [Trajet("Direct", "", None, None, direct, 0.0,
                  {f: float(physique.db(k)) for f, k in zip(bandes, k0)}, m0)]
    sb = salle_physique(projet)
    for im in physique.images(src, sb, 1):
        if im.ordre != 1:
            continue
        nom = im.impacts[0][0]
        if sb.gradins is not None and not physique.reflexion_valide(sb, src, im, aud[None, :])[0]:
            continue  # impact caché par les gradins (ou hors de la rampe)
        point_i = physique.impact_ordre1(src, im, aud[None, :])[0]
        if not np.all(np.isfinite(point_i)):
            continue
        v = aud - im.position
        n = im.plan[1] if im.plan is not None else np.abs(np.sign(im.position - src))
        angle = float(np.degrees(np.arccos(min(1.0, abs(v @ n) / np.linalg.norm(v)))))
        mat = salle.materiau(nom)
        long_ = float(np.linalg.norm(v))
        coef = materiaux.coefficient_reflexion(mat, fb)
        km, mq = masquage((src, point_i), (point_i, aud))
        coef = coef * km
        att = {f: float(physique.db(k * direct / long_)) if k > 0 else -np.inf
               for f, k in zip(bandes, coef)}
        res.append(Trajet(nom, mat, point_i, angle, long_,
                          (long_ - direct) / c * 1000, att, mq))
    return res


def avant_arriere(projet: Projet, cat, lp: LAPlace, distance=5.0,
                  bandes=(63, 125, 250, 500, 1000, 2000, 4000, 8000)):
    """Niveau estimé derrière le line array (à `distance` m, sur le plateau, hauteur
    d'oreille) comparé au niveau devant (même distance horizontale, hauteur d'oreille
    du public). Champ libre, ce line array seul. Estimation : la directivité arrière
    est générique."""
    avant = geometrie.rotation_azimut(lp.azimut)
    o = lp.modules[0].haut_avant
    p_av = np.array([o[0] + distance * avant[0], o[1] + distance * avant[1],
                     projet.auditeur.oreille])
    p_ar = np.array([o[0] - distance * avant[0], o[1] - distance * avant[1],
                     lp.scene.plateau_hauteur + projet.auditeur.oreille])
    srcs = [s for s in sources(projet, cat, "la") if s.etiquette.startswith(lp.la.nom + " #")]
    res = {}
    for f in bandes:
        fr = physique.frequences_bande(f, 1, 9)
        p = physique.pression(np.stack([p_av, p_ar]), srcs, fr, None, 0,
                              celerite(projet), _air(projet))
        e = physique.somme_energetique(p)
        res[f] = (float(physique.db(e[0] * REFERENCE_M)), float(physique.db(e[1] * REFERENCE_M)))
    return res


# --- Subs depuis une table de Composer (interprétation) ----------------------------------

def subs_depuis_ligne(ligne, modele, x, y, z=0.3, prefixe="Sub", largeur=0.0):
    """Crée des subs à partir d'une ligne de table de délais de Composer.

    INTERPRÉTATION NON VALIDÉE (le sens exact des colonnes n'est pas documenté) :
    - 'ln' : subs alignés en largeur ; l'écart (mm) est l'ESPACE entre caissons voisins
      (entraxe = largeur du caisson + écart), délai (ms) propre à chaque sub ;
    - 'ef' : end-fire, subs en colonne vers le public ; l'écart est l'ENTRAXE (il ne vaut PAS
      délai × c dans les tables), délai constant entre rangées, sub arrière sans délai.
    Les autres configurations ne sont pas créées automatiquement."""
    if ligne.conf == "ln":
        if not ligne.subs or len(ligne.delais_ms) != ligne.subs or len(ligne.ecarts_mm) != ligne.subs:
            raise ValueError("ligne « ln » incomplète ou incohérente : création refusée")
        pas = np.array(ligne.ecarts_mm) / 1000 + np.r_[0.0, [largeur] * (ligne.subs - 1)]
        xs = np.cumsum(pas)
        xs = xs - xs.mean() + x
        return [Sub(nom=f"{prefixe} {i + 1}", modele=modele, x=float(xi), y=y, z=z,
                    delai_ms=float(d)) for i, (xi, d) in enumerate(zip(xs, ligne.delais_ms))]
    if ligne.conf == "ef":
        if not ligne.subs or len(ligne.delais_ms) != 1 or len(ligne.ecarts_mm) != 1:
            raise ValueError("ligne « ef » incomplète : création refusée")
        pas_m, pas_ms = ligne.ecarts_mm[0] / 1000, ligne.delais_ms[0]
        return [Sub(nom=f"{prefixe} {i + 1}", modele=modele, x=x,
                    y=y - (ligne.subs - 1 - i) * pas_m, z=z, delai_ms=i * pas_ms)
                for i in range(ligne.subs)]
    raise ValueError(f"création automatique non prise en charge pour « {ligne.conf} »")


# --- Préréglages d'EQ de Composer --------------------------------------------------------

def portee_defaut(projet: Projet, scene, la):
    """Distance horizontale du public le plus loin, dans l'axe (m) : fond de salle − 1 m."""
    d = vers_salle(scene, la.x, la.y, la.z)
    return max(10.0, projet.salle.profondeur - d[1] - 1.0)


def presets_eq(inst, projet: Projet, cat, scene, la, distance=None):
    """Préréglages d'EQ de Composer par module (interprétation NON validée, voir eq.py).
    Renvoie (portée en m, [eq.PresetModule]) ou (None, None) sans table pour ce modèle."""
    if inst is None:
        return None, None
    try:
        table = inst.eq(la.modele)
    except (OSError, ValueError):
        return None, None
    dist = portee_defaut(projet, scene, la) if distance is None else distance
    af = la.angle_flybar if flybar_de(cat, la) is not None else None
    return dist, eq.presets_composer(table, la.modules, la.angles, af, dist)
