"""Scène 3D : salle, plateau, line arrays, flybars, subs, obstacles, carte du public et
plans de coupe (fixes ou balayés)."""
from __future__ import annotations

import numpy as np
import pyqtgraph as pg
from PySide6 import QtGui, QtWidgets

try:
    import pyqtgraph.opengl as gl
except Exception:  # OpenGL absent : la vue 3D sera remplacée par un message
    gl = None

from .. import calcul
from .commun import PALETTE_NIVEAU, boite, coins_obstacle, contour_plateau, dessin_accroche, maillage_prisme


def aretes_public(projet):
    """Les 12 arêtes du cube du public (zone du public, du sol à sa hauteur), en paires de
    points pour un tracé en segments : même vert que le cadre de la carte de dessus."""
    x0, x1, y0, y1 = calcul.zone_public(projet)
    h = projet.zone_public.hauteur
    coins = [(x0, y0), (x1, y0), (x1, y1), (x0, y1)]
    seg = []
    for z in (0.0, h):
        for i in range(4):
            seg += [[*coins[i], z], [*coins[(i + 1) % 4], z]]
    for x, y in coins:
        seg += [[x, y, 0.0], [x, y, h]]
    return np.array(seg, float)


def couleurs_rgba(valeurs, palette, niveaux):
    """Valeurs (…) → couleurs RGB uint8 (…, 3) et masque des valeurs finies."""
    cm = pg.colormap.get(palette)
    fini = np.isfinite(valeurs)
    norm = np.clip((np.where(fini, valeurs, niveaux[0]) - niveaux[0])
                   / max(niveaux[1] - niveaux[0], 1e-9), 0, 1)
    rgb = cm.map(norm.ravel(), mode="byte")[:, :3].reshape(valeurs.shape + (3,))
    return rgb, fini


class Vue3D(QtWidgets.QWidget):
    def __init__(self, parent=None):
        super().__init__(parent)
        lay = QtWidgets.QVBoxLayout(self)
        lay.setContentsMargins(0, 0, 0, 0)
        self.vue = None
        self.plans = {}  # clé → GLImageItem
        self.carte_visible = True
        self.carte_opacite = 0.85
        if gl is None:
            lay.addWidget(QtWidgets.QLabel("OpenGL indisponible : vue 3D désactivée."))
            return
        self.vue = gl.GLViewWidget()
        self.vue.setBackgroundColor((25, 25, 30))
        lay.addWidget(self.vue, 1)
        aide = QtWidgets.QLabel("Glisser : tourner ; molette : zoom ; Ctrl/Maj + glisser : déplacer. "
                                "Plans de coupe : menu Outils. "
                                "Si la vue reste noire sous Wayland : QT_QPA_PLATFORM=xcb.")
        aide.setSizePolicy(QtWidgets.QSizePolicy.Ignored, QtWidgets.QSizePolicy.Fixed)
        lay.addWidget(aide)
        self.items = []
        self.camera_placee = False

    # --- Scène fixe ------------------------------------------------------------------

    def afficher(self, projet, cat, carte=None, palette=PALETTE_NIVEAU, niveaux=(0, 1)):
        if self.vue is None:
            return
        for it in self.items:
            self.vue.removeItem(it)
        self.items = []

        def ajouter(it):
            self.vue.addItem(it)
            self.items.append(it)

        def maillage(v, f, coul, bord=(0, 0, 0, 1)):
            ajouter(gl.GLMeshItem(vertexes=v, faces=f, color=coul, smooth=False, shader=None,
                                  drawEdges=True, edgeColor=bord))

        s = projet.salle
        L, P, H = s.largeur / 2, s.profondeur, s.hauteur
        aretes = []
        for z in (0, H):
            aretes += [[-L, 0, z], [L, 0, z], [L, 0, z], [L, P, z], [L, P, z], [-L, P, z],
                       [-L, P, z], [-L, 0, z]]
        for x, y in ((-L, 0), (L, 0), (L, P), (-L, P)):
            aretes += [[x, y, 0], [x, y, H]]
        ajouter(gl.GLLinePlotItem(pos=np.array(aretes, float), mode="lines",
                                  color=(0.8, 0.8, 0.8, 0.6), width=1))
        ajouter(gl.GLLinePlotItem(pos=aretes_public(projet), mode="lines",
                                  color=(0.47, 0.9, 0.47, 0.9), width=1.5))
        for sc in projet.scenes:
            if sc.actif:
                v, f = maillage_prisme(contour_plateau(sc)[:4], 0, sc.plateau_hauteur)
                maillage(v, f, (0.22, 0.22, 0.38, 1), (0.6, 0.6, 0.9, 1))
        sa = projet.salle
        if sa.avec_gradins:
            # coin : rampe de y_debut (z = 0) au mur du fond (z = h)
            l2, y0, y1 = sa.largeur / 2, sa.gradin_debut, sa.profondeur
            h = float(sa.z_sol(y1))
            v = np.array([[-l2, y0, 0], [l2, y0, 0], [l2, y1, 0], [-l2, y1, 0],
                          [l2, y1, h], [-l2, y1, h]], float)
            f = np.array([[0, 1, 4], [0, 4, 5], [2, 3, 5], [2, 5, 4], [1, 2, 4], [0, 5, 3]])
            maillage(v, f, (0.30, 0.27, 0.22, 1), (0.7, 0.65, 0.55, 1))
        for o in [o for o in projet.obstacles if o.actif]:
            v, f = maillage_prisme(coins_obstacle(o), o.z, o.z + o.hauteur)
            maillage(v, f, (0.45, 0.45, 0.45, 1) if o.actif else (0.25, 0.25, 0.25, 1),
                     (0.8, 0.8, 0.8, 1))
        las = calcul.placer_line_arrays(projet, cat)
        for lp in las:
            for m in lp.modules:
                v, f = boite(m.haut_avant, m.axe, m.haut, max(lp.modele.largeur, 0.3),
                             np.linalg.norm(m.bas_avant - m.haut_avant),
                             max(lp.modele.profondeur, 0.3))
                maillage(v, f, (0.9, 0.9, 0.9, 1) if lp.la.actif else (0.4, 0.4, 0.4, 1))
            d = dessin_accroche(lp)
            fb = calcul.flybar_de(cat, lp.la)
            if d is not None and "flybar" in d and fb is not None:
                coin = d["flybar"][1]  # arête avant haute
                axe = d["flybar"][0] - d["flybar"][3]
                axe /= np.linalg.norm(axe)
                haut = d["flybar"][1] - d["flybar"][0]
                haut /= np.linalg.norm(haut)
                v, f = boite(coin, axe, haut, max(lp.modele.largeur, 0.3), fb.hauteur, fb.profondeur)
                maillage(v, f, (0.75, 0.75, 0.35, 1))
                ajouter(gl.GLScatterPlotItem(pos=d["cdg"][None, :], color=(1, 0.3, 0.3, 1),
                                             size=10, glOptions="translucent"))
                # chaînes : verticales au-dessus des points porteurs (pas la chaîne détendue)
                for cle in ("pivot", "avant", "arriere"):
                    if cle in d and lp.accroche.point_detendu != cle:
                        q = d[cle]
                        ajouter(gl.GLLinePlotItem(pos=np.array([q, q + [0, 0, 1.5]]),
                                                  color=(0.85, 0.85, 0.85, 1), width=2))
        for sc, sub, m, pos, az in calcul.subs_places(projet, cat):
            axe = np.array([np.sin(np.radians(az)), np.cos(np.radians(az)), 0])
            h = max(m.hauteur, 0.3)
            coin = pos + axe * m.profondeur / 2 + np.array([0, 0, h / 2])
            v, f = boite(coin, axe, np.array([0, 0, 1.0]), max(m.largeur, 0.3), h,
                         max(m.profondeur, 0.3))
            maillage(v, f, (1, 0.65, 0, 1) if sub.actif else (0.4, 0.4, 0.4, 1))
        for sc, e, m, pos, az, axe, haut in calcul.enceintes_placees(projet, cat):
            h, prof = max(m.hauteur, 0.2), max(m.profondeur, 0.2)
            coin = pos + haut * h / 2  # arête avant haute
            v, f = boite(coin, axe, haut, max(m.largeur, 0.2), h, prof)
            maillage(v, f, (0.35, 0.9, 0.55, 1) if e.actif else (0.4, 0.4, 0.4, 1))
        a = calcul.point_auditeur(projet)
        ajouter(gl.GLScatterPlotItem(pos=a[None, :], color=(1, 0.25, 0.8, 1), size=14,
                                     glOptions="translucent"))
        if projet.mesures:
            ajouter(gl.GLScatterPlotItem(pos=np.array([[m.x, m.y, m.z] for m in projet.mesures]),
                                         color=(0.3, 0.85, 1, 1), size=10, glOptions="translucent"))
        # trajets des premières réflexions depuis le module central du premier line array
        if las:
            src = las[0].modules[len(las[0].modules) // 2].centre
            segs = []
            for t in calcul.trajets(projet, src, a)[1:]:
                if t.impact is not None and np.isfinite(list(t.attenuation_db.values())[0]):
                    segs += [src, t.impact, t.impact, a]
            if segs:
                ajouter(gl.GLLinePlotItem(pos=np.array(segs), mode="lines",
                                          color=(1, 0.9, 0.2, 0.7), width=1.5))
            ajouter(gl.GLLinePlotItem(pos=np.array([src, a]), color=(1, 1, 1, 0.9), width=2))
        if carte is not None and self.carte_visible:
            x, y, valeurs, z = carte
            cm = pg.colormap.get(palette)
            norm = np.clip((valeurs - niveaux[0]) / max(niveaux[1] - niveaux[0], 1e-9), 0, 1)
            couleurs = cm.map(np.nan_to_num(norm).ravel(), mode="float")
            couleurs[:, 3] = np.where(np.isfinite(valeurs.ravel()), self.carte_opacite, 0)
            # GLSurfacePlotItem : x (nx), y (ny), z (nx, ny) ; couleurs (N, 4) dans l'ordre (nx, ny)
            surf = gl.GLSurfacePlotItem(x=x, y=y, z=z.T, colors=couleurs.reshape(len(y), len(x), 4)
                                        .transpose(1, 0, 2).reshape(-1, 4), shader=None,
                                        glOptions="translucent")
            ajouter(surf)
        if not self.camera_placee:
            self.vue.setCameraPosition(distance=max(L * 2, P) * 1.6, elevation=28, azimuth=-60)
            self.vue.opts["center"] = QtGui.QVector3D(0, P / 2, 0)
            self.camera_placee = True

    # --- Plans de coupe (texture mise à jour à chaque image de l'animation) -------------

    def maj_plan(self, cle, rgba, origine, du, dv):
        """rgba : (nu, nv, 4) uint8 ; origine : centre de la première cellule ;
        du, dv : pas de grille (vecteurs 3D, m)."""
        if self.vue is None:
            return
        it = self.plans.get(cle)
        if it is None:
            it = gl.GLImageItem(rgba, smooth=True, glOptions="translucent")
            self.vue.addItem(it)
            self.plans[cle] = it
        else:
            it.setData(rgba)
        o = np.asarray(origine, float) - (np.asarray(du) + np.asarray(dv)) / 2
        m = QtGui.QMatrix4x4(du[0], dv[0], 0, o[0],
                             du[1], dv[1], 0, o[1],
                             du[2], dv[2], 1, o[2],
                             0, 0, 0, 1)
        it.setTransform(m)

    def garder_plans(self, cles):
        if self.vue is None:
            return
        for c in list(self.plans):
            if c not in cles:
                self.vue.removeItem(self.plans.pop(c))

