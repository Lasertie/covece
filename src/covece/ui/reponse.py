"""Réponse en fréquence au point d'écoute ou de mesure."""
from __future__ import annotations

import numpy as np
import pyqtgraph as pg
from PySide6 import QtCore, QtWidgets

from . import theme



class Reponse(QtWidgets.QWidget):
    """Réponse en fréquence au point d'écoute ou au point de mesure."""

    def __init__(self, parent=None):
        super().__init__(parent)
        lay = QtWidgets.QVBoxLayout(self)
        lay.setContentsMargins(0, 0, 0, 0)
        haut = QtWidgets.QHBoxLayout()
        haut.addWidget(QtWidgets.QLabel("Point :"))
        self.choix = QtWidgets.QComboBox()
        # les noms de points longs ne doivent pas élargir toute la fenêtre
        self.choix.setSizeAdjustPolicy(QtWidgets.QComboBox.AdjustToMinimumContentsLengthWithIcon)
        self.choix.setMinimumContentsLength(8)
        haut.addWidget(self.choix, 1)
        haut.addWidget(QtWidgets.QLabel("Lissage"))
        self.lissage = QtWidgets.QComboBox()
        self.lissage.addItems(["Aucun", "1/24 oct", "1/12 oct", "1/6 oct", "1/3 oct"])
        self.lissage.setCurrentIndex(3)
        haut.addWidget(self.lissage)
        self.recaler = QtWidgets.QCheckBox("Recaler sur la mesure")
        self.recaler.setToolTip("Décale la simulation pour que sa médiane entre 100 Hz et "
                                "10 kHz égale celle de la mesure")
        self.recaler.setChecked(True)
        haut.addWidget(self.recaler)
        lay.addLayout(haut)
        self.plot = pg.PlotWidget()
        self.plot.setLogMode(x=True, y=False)
        self.plot.setLabel("bottom", "Fréquence (Hz)")
        self.plot.setLabel("left", "Niveau (dB relatifs)")
        self.plot.showGrid(True, True, 0.2)
        self.plot.addLegend(offset=(-10, 10))
        theme.styler_plot(self.plot)
        graduations = [(np.log10(v), t) for v, t in (
            (20, "20"), (50, "50"), (100, "100"), (200, "200"), (500, "500"), (1000, "1k"),
            (2000, "2k"), (5000, "5k"), (10000, "10k"), (20000, "20k"))]
        self.plot.getAxis("bottom").setTicks([graduations, []])
        lay.addWidget(self.plot)
        self.info = QtWidgets.QLabel()
        self.info.setWordWrap(True)
        lay.addWidget(self.info)

    def afficher(self, courbes, info=""):
        """courbes : [(nom, freqs, dB, couleur, style)] ; la première est tracée au-dessus."""
        self.plot.clear()
        for nom, f, v, coul, style in reversed(courbes):
            self.plot.plot(f, v, name=nom, pen=pg.mkPen(theme.lisible(coul), width=2.5 if style is None else 1.5,
                                                        style=style or QtCore.Qt.SolidLine))
        tous = np.concatenate([np.asarray(c[2])[np.isfinite(c[2])] for c in courbes])
        if tous.size:
            haut = float(np.max(tous))
            self.plot.setYRange(haut - 60, haut + 5, padding=0)
        self.plot.setXRange(np.log10(20), np.log10(20000), padding=0.02)
        self.info.setText(info)
