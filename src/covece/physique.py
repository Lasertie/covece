"""Calcul acoustique pur (aucune dépendance à l'interface).

Modèle : pression complexe en régime harmonique
    p(f) = Σ_sources Σ_images  H(f) · g_image(f) · D(f, direction) · A_air(f, r) / r
           · exp(-j·2π·f·r/c)
où H(f) regroupe gain, polarité, déphasage, délai et filtre de croisement.

Ce qui est exact : propagation sphérique, retards, sommes de phases, filtres
Linkwitz-Riley, construction des sources images d'une salle parallélépipédique,
absorption atmosphérique ISO 9613-1.
Ce qui est estimé : la directivité des enceintes (modèle paramétrique générique),
les coefficients d'absorption des surfaces, la réflexion spéculaire sans phase, la
diffraction autour des obstacles (formule de Maekawa).
"""
from __future__ import annotations

from dataclasses import dataclass, field

import numpy as np

R_MIN = 0.5  # distance minimale (m), évite la singularité en 1/r
BANDES_TIERS = np.array([20, 25, 31.5, 40, 50, 63, 80, 100, 125, 160, 200, 250, 315,
                         400, 500, 630, 800, 1000, 1250, 1600, 2000, 2500, 3150,
                         4000, 5000, 6300, 8000, 10000, 12500, 16000, 20000], float)


def celerite(temperature_c: float = 20.0) -> float:
    """Célérité du son dans l'air sec (m/s)."""
    return 331.3 * np.sqrt(1 + temperature_c / 273.15)


def absorption_air_db_m(freqs, temperature_c=20.0, humidite=50.0, pression_kpa=101.325):
    """Absorption atmosphérique en dB/m selon ISO 9613-1."""
    f = np.asarray(freqs, float)
    t = temperature_c + 273.15
    t0, t01, pr = 293.15, 273.16, 101.325
    pa = pression_kpa
    psat = 10 ** (-6.8346 * (t01 / t) ** 1.261 + 4.6151)
    h = humidite * psat * pr / pa
    fro = pa / pr * (24 + 4.04e4 * h * (0.02 + h) / (0.391 + h))
    frn = pa / pr * (t / t0) ** -0.5 * (9 + 280 * h * np.exp(-4.170 * ((t / t0) ** (-1 / 3) - 1)))
    return 8.686 * f ** 2 * (
        1.84e-11 * (pr / pa) * (t / t0) ** 0.5
        + (t / t0) ** -2.5 * (0.01275 * np.exp(-2239.1 / t) / (fro + f ** 2 / fro)
                              + 0.1068 * np.exp(-3352.0 / t) / (frn + f ** 2 / frn)))


def linkwitz_riley4(freqs, fc, type_filtre):
    """Réponse complexe d'un filtre Linkwitz-Riley 24 dB/oct ('pb' passe-bas, 'ph' passe-haut).
    La somme passe-bas + passe-haut est un passe-tout (module 1)."""
    s = 1j * np.asarray(freqs, float) / fc
    b2 = 1 / (s ** 2 + np.sqrt(2) * s + 1)
    if type_filtre == "pb":
        return b2 ** 2
    if type_filtre == "ph":
        return (s ** 2 * b2) ** 2
    raise ValueError(f"type de filtre inconnu : {type_filtre!r}")


def frequences_bande(centre, fraction=3, n=7):
    """Fréquences régulièrement réparties (log) dans une bande de 1/fraction d'octave."""
    demi = 2 ** (1 / (2 * fraction))
    return np.geomspace(centre / demi, centre * demi, n)


def frequences_large_bande(fmin, fmax, par_octave=6):
    nb = max(2, int(np.ceil(np.log2(fmax / fmin) * par_octave)) + 1)
    return np.geomspace(fmin, fmax, nb)


@dataclass
class Directivite:
    """Directivité paramétrique générique (estimation, non mesurée).

    - verticale : source linéique de longueur `hauteur` (sinc exact pour une ligne
      continue en champ lointain) ;
    - horizontale : lobe dont l'ouverture à -6 dB vaut `couverture_h` au-dessus de
      `f_controle`, omnidirectionnel en dessous ;
    - arrière : niveau à 180° égal à `rejet_arriere_db` en haute fréquence, 0 dB en
      basse fréquence ;
    - verticale d'une enceinte ponctuelle (`couverture_v` < 180) : lobe en élévation à
      -6 dB au demi-angle, au-dessus de `f_controle` comme l'horizontale.
    """
    hauteur: float = 0.0
    couverture_h: float = 360.0
    f_controle: float = 500.0
    rejet_arriere_db: float = 0.0
    couverture_v: float = 360.0

    @property
    def omni(self):
        return self.hauteur <= 0 and self.couverture_h >= 360 and self.rejet_arriere_db >= 0 \
            and self.couverture_v >= 180

    def evaluer(self, freqs, u, axe, haut, c):
        """freqs (nf,), u (n,3) directions unitaires source → point ; axe et haut (3,)
        ou (n,3) (une orientation par direction). Renvoie (nf, n) réel."""
        f = np.asarray(freqs, float)[:, None]
        if self.omni:
            return np.ones((f.shape[0], u.shape[0]))
        cv = _scalaire(u, haut)
        d = np.ones((f.shape[0], u.shape[0]))
        if self.hauteur > 0:
            d = d * np.sinc(f * self.hauteur * cv[None, :] / c)
        if self.couverture_h < 360 or self.rejet_arriere_db < 0:
            lat = np.cross(axe, haut)
            # angle horizontal dans le repère de l'enceinte
            phi = np.arctan2(_scalaire(u, lat), _scalaire(u, axe))
            # w : 0 en basse fréquence (omnidirectionnel), 1 au-dessus de f_controle ;
            # f_controle ≤ 0 : directivité appliquée à toutes les fréquences
            if self.f_controle > 0:
                x2 = (f / self.f_controle) ** 2
                w = x2 / (1 + x2)
            else:
                w = np.ones_like(f)
            r_hf = 10 ** (self.rejet_arriere_db / 20)
            r = r_hf + (1 - r_hf) * (1 - w)  # niveau à 180°
            if self.couverture_h >= 360:
                m = w  # lobe cardioïde simple cos²(φ/2) entre l'avant et l'arrière
            else:
                # lobe cos²(φ/2)^m tel que r + (1 - r)·lobe = 0,5 au demi-angle de couverture
                cible = np.clip((0.5 - r) / np.maximum(1 - r, 1e-12), 1e-6, 1)
                demi = np.radians(self.couverture_h) / 4
                m = np.log(cible) / np.log(np.cos(demi) ** 2) * w
            lobe = np.cos(phi[None, :] / 2) ** (2 * m)
            d = d * (r + (1 - r) * lobe)
        if self.couverture_v < 180:
            # élévation par rapport à l'axe ; lobe cos²(θ/2)^m = 0,5 au demi-angle
            theta = np.arcsin(np.clip(cv, -1, 1))
            if self.f_controle > 0:
                x2 = (f / self.f_controle) ** 2
                wv = x2 / (1 + x2)
            else:
                wv = np.ones_like(f)
            demi = np.radians(self.couverture_v) / 4
            mv = np.log(0.5) / np.log(np.cos(demi) ** 2) * wv
            d = d * np.cos(theta[None, :] / 2) ** (2 * mv)
        return d


def _scalaire(u, v):
    v = np.asarray(v, float)
    if v.ndim == 1:
        return u[:, 0] * v[0] + u[:, 1] * v[1] + u[:, 2] * v[2]
    return np.einsum("ij,ij->i", u, v)


@dataclass
class Source:
    position: np.ndarray
    axe: np.ndarray = field(default_factory=lambda: np.array([0.0, 1.0, 0.0]))
    haut: np.ndarray = field(default_factory=lambda: np.array([0.0, 0.0, 1.0]))
    directivite: Directivite = field(default_factory=Directivite)
    gain_db: float = 0.0
    polarite: int = 1
    dephasage_deg: float = 0.0
    delai_ms: float = 0.0
    filtre: tuple | None = None  # ('pb'|'ph', fc)
    etiquette: str = ""
    groupe: str = ""  # 'la' ou 'sub'
    eq: list | None = None  # filtres paramétriques (module eq)

    def __post_init__(self):
        self.position = np.asarray(self.position, float)
        self.axe = _unitaire(self.axe)
        self.haut = _unitaire(self.haut)

    def transfert(self, freqs):
        """Gain complexe de la chaîne électrique (sans propagation)."""
        f = np.asarray(freqs, float)
        h = (self.polarite * 10 ** (self.gain_db / 20)
             * np.exp(-1j * (2 * np.pi * f * self.delai_ms / 1000 + np.radians(self.dephasage_deg))))
        if self.filtre:
            h = h * linkwitz_riley4(f, self.filtre[1], self.filtre[0])
        if self.eq:
            from .eq import reponse
            h = h * reponse(self.eq, f)
        return h


def _unitaire(v):
    v = np.asarray(v, float)
    n = np.linalg.norm(v)
    if n == 0:
        raise ValueError("vecteur nul")
    return v / n


# --- Salle parallélépipédique et sources images ---------------------------------

@dataclass
class SalleBoite:
    """Salle x ∈ [-largeur/2, largeur/2], y ∈ [0, profondeur], z ∈ [0, hauteur].
    `reflexion` : fonction (nom_surface, freqs) → coefficient de réflexion en pression.

    `gradins` : None ou (y_debut, pente en degrés). Le volume sous la rampe
    z = (y − y_debut)·tan(pente) est plein. Au premier ordre : la rampe réfléchit (surface
    « Gradins ») et une réflexion n'est gardée que si son point d'impact est au-dessus du
    sol réel (sol plat devant les gradins, partie visible des murs). Le profil sol + rampe
    étant convexe, un trajet entre deux points situés au-dessus ne traverse jamais les
    gradins. Les ordres supérieurs restent ceux d'une boîte à sol plat (approximation)."""
    largeur: float
    profondeur: float
    hauteur: float
    reflexion: callable
    gradins: tuple | None = None

    def __post_init__(self):
        if self.gradins is not None and not 0 < self.gradins[1] < 89:
            self.gradins = None

    def z_sol(self, y):
        if self.gradins is None:
            return np.zeros_like(np.asarray(y, float))
        y0, pente = self.gradins
        return np.maximum(0.0, np.asarray(y, float) - y0) * np.tan(np.radians(pente))

    def plan_gradins(self):
        """(point, normale unitaire vers le haut) de la rampe, ou None."""
        if self.gradins is None:
            return None
        y0, pente = self.gradins
        t = np.radians(pente)
        return np.array([0.0, y0, 0.0]), np.array([0.0, -np.sin(t), np.cos(t)])

    PLANS = {0: ("Mur gauche", "Mur droit"), 1: ("Mur de scène", "Mur du fond"),
             2: ("Sol", "Plafond")}

    def bornes(self, axe):
        return [(-self.largeur / 2, self.largeur / 2), (0.0, self.profondeur),
                (0.0, self.hauteur)][axe]


def _images_axe(x, a, b, ordre):
    """Images sur un axe : liste de (k, coordonnée, n_bas, n_haut).
    Réflexions alternées entre le plan bas (a) et haut (b)."""
    res = [(0, x, 0, 0)]
    for debut in (0, 1):
        coord, nb, nh = x, 0, 0
        plan = debut
        for k in range(1, ordre + 1):
            if plan == 0:
                coord, nb = 2 * a - coord, nb + 1
            else:
                coord, nh = 2 * b - coord, nh + 1
            res.append((k, coord, nb, nh))
            plan = 1 - plan
    return res


@dataclass
class Image:
    position: np.ndarray
    signes: np.ndarray  # ±1 par axe (miroir des vecteurs d'orientation)
    impacts: list  # [(nom_surface, nombre)]
    ordre: int
    plan: tuple | None = None  # (point, normale) d'un plan quelconque (ordre 1)

    @property
    def matrice(self):
        """Symétrie appliquée aux vecteurs d'orientation de la source."""
        if self.plan is None:
            return np.diag(self.signes)
        n = self.plan[1]
        return np.eye(3) - 2 * np.outer(n, n)


def impact_ordre1(src, img: Image, pts):
    """Points d'impact (n, 3) des réflexions du premier ordre img → pts
    (NaN si le trajet est parallèle au plan)."""
    src = np.asarray(src, float)
    if img.plan is not None:
        p0, n = img.plan
    else:
        axe = int(np.argmax(np.abs(img.position - src)))
        n = np.zeros(3)
        n[axe] = 1.0
        p0 = (img.position + src) / 2
    den = (pts - img.position) @ n
    with np.errstate(divide="ignore", invalid="ignore"):
        t = ((p0 - img.position) @ n) / den
    t = np.where(np.abs(den) > 1e-12, t, np.nan)
    return img.position + t[:, None] * (pts - img.position)


def reflexion_valide(salle, src, img: Image, pts, marge=1e-6):
    """Masque (n,) des réflexions du premier ordre physiquement possibles avec gradins :
    point d'impact au-dessus du sol réel et, pour la rampe, dans la salle."""
    q = impact_ordre1(src, img, pts)
    ok = np.isfinite(q[:, 2]) & (q[:, 2] >= salle.z_sol(q[:, 1]) - marge)
    if img.plan is not None:
        ok &= (q[:, 1] >= salle.gradins[0] - marge) & (q[:, 1] <= salle.profondeur + marge)
        # source et point du même côté (au-dessus) de la rampe
        p0, n = img.plan
        ok &= ((pts - p0) @ n > 0) & (float((np.asarray(src, float) - p0) @ n) > 0)
    return ok


def images(source_pos, salle: SalleBoite | None, ordre: int):
    """Sources images d'ordre ≤ `ordre` pour une salle parallélépipédique."""
    pos = np.asarray(source_pos, float)
    if salle is None or ordre <= 0:
        return [Image(pos.copy(), np.ones(3), [], 0)]
    par_axe = [_images_axe(pos[i], *salle.bornes(i), ordre) for i in range(3)]
    res = []
    for kx, x, bx, hx in par_axe[0]:
        for ky, y, by, hy in par_axe[1]:
            for kz, z, bz, hz in par_axe[2]:
                k = kx + ky + kz
                if k > ordre:
                    continue
                impacts = []
                for axe, (nb, nh) in enumerate(((bx, hx), (by, hy), (bz, hz))):
                    bas, haut = SalleBoite.PLANS[axe]
                    if nb:
                        impacts.append((bas, nb))
                    if nh:
                        impacts.append((haut, nh))
                signes = np.array([(-1) ** kx, (-1) ** ky, (-1) ** kz], float)
                res.append(Image(np.array([x, y, z]), signes, impacts, k))
    plan = salle.plan_gradins()
    if plan is not None:
        p0, n = plan
        res.append(Image(pos - 2 * ((pos - p0) @ n) * n, np.ones(3), [("Gradins", 1)], 1, plan))
    return res


def gain_image(img: Image, salle, freqs):
    g = np.ones(len(freqs))
    for nom, n in img.impacts:
        g = g * salle.reflexion(nom, freqs) ** n
    return g


def pression(points, sources, freqs, salle=None, ordre=1, c=343.0, air=None, obstacles=()):
    """Pression complexe (nf, n) aux points (…, 3).
    air : None ou (température °C, humidité %) pour l'absorption atmosphérique.
    obstacles : boîtes (module obstacles) qui masquent le son direct et les réflexions
    du premier ordre (diffraction estimée) ; les ordres supérieurs ne sont pas masqués."""
    pts = np.asarray(points, float).reshape(-1, 3)
    freqs = np.atleast_1d(np.asarray(freqs, float))
    total = np.zeros((freqs.size, pts.shape[0]), complex)
    # exposant complexe par fréquence : absorption de l'air (Np/m) + propagation
    attenuation = absorption_air_db_m(freqs, *air) * np.log(10) / 20 if air else 0.0
    gamma = (attenuation + 2j * np.pi * freqs / c)[:, None]
    for s in sources:
        h = s.transfert(freqs)
        for img in images(s.position, salle, ordre):
            g = gain_image(img, salle, freqs) if img.impacts else np.ones(freqs.size)
            if not np.any(g):
                continue
            d = pts - img.position
            r = np.maximum(np.sqrt(np.einsum("ij,ij->i", d, d)), R_MIN)
            u = d / r[:, None]
            terme = np.exp(-gamma * r[None, :])
            if not s.directivite.omni:
                m = img.matrice
                terme *= s.directivite.evaluer(freqs, u, m @ s.axe, m @ s.haut, c)
            if img.ordre == 1 and salle is not None and salle.gradins is not None:
                terme *= reflexion_valide(salle, s.position, img, pts)[None, :]
            terme *= (h * g)[:, None]
            terme *= 1 / r[None, :]
            if obstacles and img.ordre <= 1:
                masque = _masquage(s.position, img, pts, obstacles, freqs, c)
                if masque is not None:
                    terme *= masque
            total += terme
    return total


def _masquage(src, img, pts, boites, freqs, c):
    """Facteur des obstacles sur le trajet réel (direct, ou source → impact → point)."""
    from .obstacles import facteur_trajet
    if img.ordre == 0:
        return facteur_trajet(src, pts, boites, freqs, c)
    impact = impact_ordre1(src, img, pts)
    impact = np.where(np.isfinite(impact), impact, pts)
    f1 = facteur_trajet(src, impact, boites, freqs, c)
    f2 = facteur_trajet(impact, pts, boites, freqs, c)
    if f1 is None:
        return f2
    return f1 if f2 is None else f1 * f2


def somme_energetique(p):
    """Moyenne énergétique sur l'axe des fréquences : (nf, n) → (n,) en amplitude efficace."""
    return np.sqrt(np.mean(np.abs(p) ** 2, axis=0))


def db(v, plancher=1e-9):
    return 20 * np.log10(np.maximum(np.abs(v), plancher))


def reflexion_speculaire(src, aud, axe, coord):
    """Point d'impact et angle d'incidence (degrés, depuis la normale) d'une réflexion
    du premier ordre sur le plan `axe = coord`. None si le trajet est parallèle au plan
    ou si source et auditeur sont de part et d'autre du plan."""
    src = np.asarray(src, float)
    aud = np.asarray(aud, float)
    if (src[axe] - coord) * (aud[axe] - coord) < 0:
        return None
    img = src.copy()
    img[axe] = 2 * coord - img[axe]
    v = aud - img
    if abs(v[axe]) < 1e-9:
        return None
    point = img + v * (coord - img[axe]) / v[axe]
    return point, float(np.degrees(np.arccos(abs(v[axe]) / np.linalg.norm(v))))
