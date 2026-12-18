"""Carte vue de dessus."""
from __future__ import annotations

import numpy as np
import pyqtgraph as pg
from PySide6 import QtCore, QtGui, QtWidgets

from .. import calcul
from .commun import (COUL_AUDITEUR, COUL_ENCEINTE, COUL_LA, COUL_MESURE, COUL_OBSTACLE, COUL_SUB,
                     PALETTE_NIVEAU,
                     coins_obstacle, contour_plateau, rect)


class Carte(QtWidgets.QWidget):
    """Carte vue de dessus (à hauteur d'oreille, gradins compris)."""
    clic = QtCore.Signal(float, float)

    def __init__(self, parent=None):
        super().__init__(parent)
        lay = QtWidgets.QVBoxLayout(self)
        lay.setContentsMargins(0, 0, 0, 0)
        self.plot = pg.PlotWidget()
        self.plot.setAspectLocked(True)
        self.plot.setLabel("bottom", "Largeur x (m)")
        self.plot.setLabel("left", "Profondeur y (m)")
        self.plot.showGrid(True, True, 0.15)
        lay.addWidget(self.plot)
        self.lecture = QtWidgets.QLabel("Survolez la carte pour lire une valeur ; "
                                        "clic : déplacer l'auditeur.")
        lay.addWidget(self.lecture)
        self.image = pg.ImageItem(axisOrder="row-major")
        self.plot.addItem(self.image)
        self.barre = pg.ColorBarItem(colorMap=pg.colormap.get(PALETTE_NIVEAU),
                                     interactive=False)
        self.barre.setImageItem(self.image, insert_in=self.plot.getPlotItem())
        self.decor = []
        self.donnees = None
        self.plot.scene().sigMouseClicked.connect(self._clic)
        self.plot.scene().sigMouseMoved.connect(self._survol)

    def afficher_valeurs(self, x, y, valeurs, niveaux, palette, unite):
        self.donnees = (x, y, valeurs, unite)
        self.image.setImage(valeurs, autoLevels=False, levels=niveaux)
        dx = x[1] - x[0] if len(x) > 1 else 1
        dy = y[1] - y[0] if len(y) > 1 else 1
        self.image.setRect(QtCore.QRectF(x[0] - dx / 2, y[0] - dy / 2, len(x) * dx, len(y) * dy))
        self.barre.setColorMap(pg.colormap.get(palette))
        self.barre.setLevels(niveaux)
        self.barre.axis.setLabel(unite)

    def afficher_scene(self, projet, cat):
        for it in self.decor:
            self.plot.removeItem(it)
        self.decor = []

        def ajouter(it):
            it.setZValue(10)
            self.plot.addItem(it)
            self.decor.append(it)

        s = projet.salle
        ajouter(pg.PlotDataItem(*rect(-s.largeur / 2, 0, s.largeur / 2, s.profondeur),
                                pen=pg.mkPen((200, 200, 200), width=2)))
        if s.gradin_pente > 0:
            ajouter(pg.PlotDataItem([-s.largeur / 2, s.largeur / 2], [s.gradin_debut] * 2,
                                    pen=pg.mkPen((160, 160, 160), style=QtCore.Qt.DashLine)))
        for sc in projet.scenes:
            if sc.actif:
                c = contour_plateau(sc)
                ajouter(pg.PlotDataItem(c[:, 0], c[:, 1], pen=pg.mkPen((150, 150, 255), width=1.5)))
        x0, x1, y0, y1 = calcul.zone_public(projet)
        ajouter(pg.PlotDataItem([x0, x1, x1, x0, x0], [y0, y0, y1, y1, y0],
                                pen=pg.mkPen((120, 230, 120), width=1.5,
                                             style=QtCore.Qt.DashLine)))
        for lp in calcul.placer_line_arrays(projet, cat):
            haut = np.array([m.haut_avant for m in lp.modules] + [lp.modules[-1].bas_avant])
            axe = lp.modules[len(lp.modules) // 2].axe
            p0 = lp.modules[0].haut_avant
            fl = p0 + 4 * np.array([axe[0], axe[1], 0]) / max(np.hypot(axe[0], axe[1]), 1e-9)
            coul = COUL_LA if lp.la.actif else (110, 110, 110)
            ajouter(pg.PlotDataItem([p0[0], fl[0]], [p0[1], fl[1]], pen=pg.mkPen(coul, width=2)))
            ajouter(pg.ScatterPlotItem([haut[:, 0].mean()], [haut[:, 1].mean()], size=14,
                                       symbol="s", brush=pg.mkBrush(coul), pen=pg.mkPen("k")))
            t = pg.TextItem(lp.la.nom, color=coul, anchor=(0.5, 1.3))
            t.setPos(p0[0], p0[1])
            ajouter(t)
        for o in [o for o in projet.obstacles if o.actif]:
            c = coins_obstacle(o)
            coul = COUL_OBSTACLE if o.actif else (90, 90, 90)
            poly = QtWidgets.QGraphicsPolygonItem(
                QtGui.QPolygonF([QtCore.QPointF(float(x), float(y)) for x, y in c]))
            poly.setPen(pg.mkPen(coul, width=2))
            poly.setBrush(pg.mkBrush(*coul, 110))
            ajouter(poly)
            t = pg.TextItem(o.nom, color=coul, anchor=(0.5, 0.5))
            t.setPos(o.x, o.y)
            ajouter(t)
        for sc, sub, m, pos, az in calcul.subs_places(projet, cat):
            coul = COUL_SUB if sub.actif else (110, 110, 110)
            ajouter(pg.ScatterPlotItem([pos[0]], [pos[1]], size=12, symbol="s",
                                       brush=pg.mkBrush(coul), pen=pg.mkPen("k")))
            # orientation : trait vers la face avant (centre acoustique)
            ac = calcul.centre_acoustique_sub(m, pos, az)
            bout = pos + 2.5 * (ac - pos) / max(np.linalg.norm(ac - pos), 1e-9) * 0.4
            ajouter(pg.PlotDataItem([pos[0], bout[0]], [pos[1], bout[1]],
                                    pen=pg.mkPen(coul, width=2)))
        for sc, e, m, pos, az, axe, haut in calcul.enceintes_placees(projet, cat):
            coul = COUL_ENCEINTE if e.actif else (110, 110, 110)
            ajouter(pg.ScatterPlotItem([pos[0]], [pos[1]], size=12, symbol="t1",
                                       brush=pg.mkBrush(coul), pen=pg.mkPen("k")))
            # couverture horizontale nominale : deux traits à ± demi-angle
            for s in (-1, 1):
                a_ = np.radians(az + s * m.couverture_h / 2)
                bout = pos[:2] + 2.0 * np.array([np.sin(a_), np.cos(a_)])
                ajouter(pg.PlotDataItem([pos[0], bout[0]], [pos[1], bout[1]],
                                        pen=pg.mkPen(coul, width=1, style=QtCore.Qt.DashLine)))
        a = calcul.point_auditeur(projet)
        ajouter(pg.ScatterPlotItem([a[0]], [a[1]], size=16, symbol="+",
                                   pen=pg.mkPen(COUL_AUDITEUR, width=3), brush=None))
        for m in projet.mesures:
            ajouter(pg.ScatterPlotItem([m.x], [m.y], size=12, symbol="t",
                                       brush=pg.mkBrush(COUL_MESURE), pen=pg.mkPen("k")))

    def _vers_vue(self, pos):
        return self.plot.getPlotItem().vb.mapSceneToView(pos)

    def _clic(self, ev):
        if ev.button() != QtCore.Qt.LeftButton:
            return
        p = self._vers_vue(ev.scenePos())
        if self.plot.getPlotItem().vb.sceneBoundingRect().contains(ev.scenePos()):
            self.clic.emit(p.x(), p.y())

    def _survol(self, pos):
        if self.donnees is None:
            return
        x, y, v, unite = self.donnees
        p = self._vers_vue(pos)
        i = int(round((p.y() - y[0]) / (y[1] - y[0]))) if len(y) > 1 else 0
        j = int(round((p.x() - x[0]) / (x[1] - x[0]))) if len(x) > 1 else 0
        if 0 <= i < v.shape[0] and 0 <= j < v.shape[1]:
            self.lecture.setText(f"x = {p.x():.1f} m, y = {p.y():.1f} m : {v[i, j]:.1f} {unite}")
