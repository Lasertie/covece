"""Coupe verticale dans l'axe d'un line array."""
from __future__ import annotations

import numpy as np
import pyqtgraph as pg
from PySide6 import QtCore, QtWidgets

from .. import calcul
from .commun import COUL_AUDITEUR, COUL_CDG, PALETTE_NIVEAU, dessin_accroche


class Coupe(QtWidgets.QWidget):
    """Coupe verticale dans l'axe d'un line array (s < 0 : derrière)."""

    def __init__(self, parent=None):
        super().__init__(parent)
        lay = QtWidgets.QVBoxLayout(self)
        lay.setContentsMargins(0, 0, 0, 0)
        haut = QtWidgets.QHBoxLayout()
        haut.addWidget(QtWidgets.QLabel("Line array :"))
        self.choix = QtWidgets.QComboBox()
        haut.addWidget(self.choix, 1)
        lay.addLayout(haut)
        self.plot = pg.PlotWidget()
        self.plot.setAspectLocked(True)
        self.plot.setLabel("bottom", "Distance dans l'axe (m) — négatif : derrière le line array")
        self.plot.setLabel("left", "Hauteur z (m)")
        self.plot.showGrid(True, True, 0.15)
        lay.addWidget(self.plot)
        self.lecture = QtWidgets.QLabel()
        lay.addWidget(self.lecture)
        self.image = pg.ImageItem(axisOrder="row-major")
        self.plot.addItem(self.image)
        self.barre = pg.ColorBarItem(colorMap=pg.colormap.get(PALETTE_NIVEAU),
                                     interactive=False)
        self.barre.setImageItem(self.image, insert_in=self.plot.getPlotItem())
        self.decor = []
        self.donnees = None
        self.plot.scene().sigMouseMoved.connect(self._survol)

    def afficher(self, s, z, valeurs, niveaux, palette, unite, projet, lp):
        self.donnees = (s, z, valeurs, unite)
        self.image.setImage(valeurs, autoLevels=False, levels=niveaux)
        ds, dz = s[1] - s[0], z[1] - z[0]
        self.image.setRect(QtCore.QRectF(s[0] - ds / 2, z[0] - dz / 2, len(s) * ds, len(z) * dz))
        self.barre.setColorMap(pg.colormap.get(palette))
        self.barre.setLevels(niveaux)
        self.barre.axis.setLabel(unite)
        for it in self.decor:
            self.plot.removeItem(it)
        self.decor = []

        def ajouter(it):
            it.setZValue(10)
            self.plot.addItem(it)
            self.decor.append(it)

        o = lp.modules[0].haut_avant
        av = np.array([np.sin(np.radians(lp.azimut)), np.cos(np.radians(lp.azimut))])

        def s_de(p):
            return (p[0] - o[0]) * av[0] + (p[1] - o[1]) * av[1]

        prof = max(lp.modele.profondeur, 0.2)
        for m in lp.modules:
            # profil latéral du module (face avant épaisse, caisson en trait fin)
            coins = [m.haut_avant, m.bas_avant, m.bas_avant - prof * m.axe,
                     m.haut_avant - prof * m.axe, m.haut_avant]
            ajouter(pg.PlotDataItem([s_de(c) for c in coins], [c[2] for c in coins],
                                    pen=pg.mkPen((230, 230, 230), width=1)))
            ajouter(pg.PlotDataItem([s_de(m.haut_avant), s_de(m.bas_avant)],
                                    [m.haut_avant[2], m.bas_avant[2]], pen=pg.mkPen("w", width=4)))
            fin = m.centre + 3 * m.axe
            ajouter(pg.PlotDataItem([s_de(m.centre), s_de(fin)], [m.centre[2], fin[2]],
                                    pen=pg.mkPen((255, 255, 255, 120), width=1)))
        d = dessin_accroche(lp)
        if d is not None:
            e = lp.accroche
            if "flybar" in d:
                fb = np.vstack([d["flybar"], d["flybar"][:1]])
                ajouter(pg.PlotDataItem([s_de(p) for p in fb], fb[:, 2],
                                        pen=pg.mkPen((200, 200, 120), width=2)))
            g = d["cdg"]
            ajouter(pg.ScatterPlotItem([s_de(g)], [g[2]], size=14, symbol="x",
                                       pen=pg.mkPen(COUL_CDG, width=3), brush=None))
            t = pg.TextItem(f"CdG  {e.masse_kg:.0f} kg", color=COUL_CDG, anchor=(-0.1, 0.5))
            t.setPos(s_de(g), g[2])
            ajouter(t)
            if "pivot" in d:
                pv = d["pivot"]
                ajouter(pg.PlotDataItem([s_de(pv), s_de(pv)], [pv[2], pv[2] + 1.0],
                                        pen=pg.mkPen((230, 230, 230), width=1.5)))
                ajouter(pg.PlotDataItem([s_de(pv), s_de(g)], [pv[2], g[2]],
                                        pen=pg.mkPen(COUL_CDG, width=1, style=QtCore.Qt.DotLine)))
                t = pg.TextItem(f"trou {e.trou} → site {e.site_module1:.1f}°",
                                color=(230, 230, 230), anchor=(0.5, 1.2))
                t.setPos(s_de(pv), pv[2] + 1.0)
                ajouter(t)
            if e.point_detendu is not None:
                porteur = d["arriere" if e.point_detendu == "avant" else "avant"]
                ajouter(pg.PlotDataItem([s_de(porteur), s_de(g)], [porteur[2], g[2]],
                                        pen=pg.mkPen(COUL_CDG, width=1, style=QtCore.Qt.DotLine)))
            for cle, nom, charge, ancre in (("avant", "avant", e.charge_avant_kg, (0.0, 1.1)),
                                            ("arriere", "arrière", e.charge_arriere_kg, (1.0, 1.1))):
                if cle in d and charge is not None:
                    q = d[cle]
                    detendu = e.point_detendu == cle
                    coul = (255, 110, 90) if detendu else (230, 230, 230)
                    ajouter(pg.PlotDataItem([s_de(q), s_de(q)], [q[2], q[2] + 1.0],
                                            pen=pg.mkPen(coul, width=1.5, style=QtCore.Qt.DashLine
                                                         if detendu else QtCore.Qt.SolidLine)))
                    texte = (f"{nom} : chaîne détendue" if detendu else
                             f"{nom} {charge:.0f} kg ({100 * charge / e.masse_kg:.0f} %)")
                    t = pg.TextItem(texte, color=coul, anchor=ancre)
                    t.setPos(s_de(q), q[2] + 1.0)
                    ajouter(t)
        ys = o[1] + s * av[1]
        sol = projet.salle.z_sol(ys)
        ajouter(pg.PlotDataItem(s, sol, pen=pg.mkPen((200, 200, 200), width=2)))
        ajouter(pg.PlotDataItem(s, sol + projet.auditeur.oreille,
                                pen=pg.mkPen(COUL_AUDITEUR, width=1, style=QtCore.Qt.DashLine)))
        sc = lp.scene
        # plateau : approximation dans le plan de coupe
        nez = calcul.vers_salle(sc, lp.la.x, sc.plateau_avant)
        s_nez = s_de(nez)
        ajouter(pg.PlotDataItem([s_nez - sc.plateau_profondeur, s_nez, s_nez],
                                [sc.plateau_hauteur, sc.plateau_hauteur, 0],
                                pen=pg.mkPen((150, 150, 255), width=2)))

    def _survol(self, pos):
        if self.donnees is None:
            return
        s, z, v, unite = self.donnees
        p = self.plot.getPlotItem().vb.mapSceneToView(pos)
        i = int(round((p.y() - z[0]) / (z[1] - z[0])))
        j = int(round((p.x() - s[0]) / (s[1] - s[0])))
        if 0 <= i < v.shape[0] and 0 <= j < v.shape[1]:
            self.lecture.setText(f"distance = {p.x():.1f} m, z = {p.y():.1f} m : {v[i, j]:.1f} {unite}")
