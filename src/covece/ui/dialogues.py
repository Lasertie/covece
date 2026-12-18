"""Fenêtres de dialogue : angles et accroche, import MVR."""
from __future__ import annotations

import copy
import traceback

import numpy as np
import pyqtgraph as pg
from PySide6 import QtCore, QtWidgets

from .. import accroche, calcul, modele, optimisation
from . import theme
from .commun import ajuster_taille, assouplir, corps_defilant

AVERT_ACCROCHE = (
    "PROPOSITION NON VALIDÉE. Angles, site et répartition du poids sont estimés (directivité "
    "générique, géométrie et centres de gravité simplifiés). Aucune charge admissible n'est "
    "vérifiée. L'accroche se valide dans Composer et par le responsable de la prestation.")

COULEURS_BANDES = [(90, 140, 255), (80, 200, 255), (80, 230, 140), (240, 220, 80),
                   (255, 150, 60), (255, 80, 80), (220, 120, 255), (200, 200, 200)]


class _Travail(QtCore.QThread):
    fini = QtCore.Signal(object)
    erreur = QtCore.Signal(str)

    def __init__(self, fn, parent=None):
        super().__init__(parent)
        self.fn = fn

    def run(self):
        try:
            self.fini.emit(self.fn())
        except Exception:
            self.erreur.emit(traceback.format_exc())


class DialogueAngles(QtWidgets.QDialog):
    """Calcul conjoint des angles et de l'accroche d'un line array."""

    def __init__(self, fenetre, la, scene):
        super().__init__(fenetre)
        self.setWindowTitle(f"Angles et accroche — {la.nom}")
        self.fen, self.la_orig, self.scene = fenetre, la, scene
        self.la = copy.deepcopy(la)
        self.cat = fenetre.cat
        self.proposition = None
        self.travail = None
        m = calcul.modele_de(self.cat, la.modele, "module")
        self.modele = m

        lay, pied = corps_defilant(self)
        av = QtWidgets.QLabel("⚠ " + AVERT_ACCROCHE)
        av.setWordWrap(True)
        theme.style(av, lambda: f"color:{theme.couleur('attention')};")
        lay.addWidget(av)
        corps = QtWidgets.QHBoxLayout()
        lay.addLayout(corps, 1)

        gauche = QtWidgets.QWidget()
        f = QtWidgets.QFormLayout(gauche)
        f.addRow(QtWidgets.QLabel(f"<b>{la.modules} × {la.modele}</b>"))
        self.flybar = QtWidgets.QComboBox()
        self.flybar.addItems([modele.AUCUN_FLYBAR] + calcul.flybars_compatibles(self.cat, la.modele))
        self.flybar.setCurrentText(la.flybar)
        f.addRow("Flybar", self.flybar)
        self.mode = QtWidgets.QComboBox()
        self.mode.addItems(modele.ACCROCHES)
        self.mode.setCurrentText(la.accroche)
        f.addRow("Accroche", self.mode)
        self.jeu = QtWidgets.QSpinBox()
        self.jeu.setRange(1, 4)
        self.jeu.setValue(la.jeu_prises)
        f.addRow("Points de levage (jeu)", self.jeu)
        self.angle_fb = QtWidgets.QDoubleSpinBox()
        self.angle_fb.setRange(-10, 10)
        self.angle_fb.setSingleStep(0.5)
        self.angle_fb.setSuffix(" °")
        self.angle_fb.setValue(la.angle_flybar)
        f.addRow("Angle flybar → module 1", self.angle_fb)
        self.varier_af = QtWidgets.QCheckBox("Chercher aussi l'angle flybar → module 1")
        self.varier_af.setChecked(True)
        self.varier_af.setToolTip("goupille de la patte arrière du flybar ; avec un seul point "
                                  "d'accroche, cet angle change le site obtenu")
        f.addRow(self.varier_af)
        self.forme_j = QtWidgets.QCheckBox("Forme en J (angles croissants vers le bas)")
        self.forme_j.setChecked(True)
        self.forme_j.setToolTip("chaque angle est supérieur ou égal à celui du dessus, "
                                "comme on accroche en pratique")
        f.addRow(self.forme_j)
        self.niveau = QtWidgets.QCheckBox("Flybar de niveau (1 point)")
        self.niveau.setChecked(True)
        self.niveau.setToolTip("En accroche 1 point, garder le flybar de niveau, comme Composer : "
                               "le trou est choisi au-dessus du centre de gravité ; le site vient "
                               "de l'angle flybar → module 1")
        f.addRow(self.niveau)
        f.addRow(QtWidgets.QLabel("<b>Zone à couvrir</b> (distances horizontales depuis "
                                  "l'accroche, dans l'axe)"))
        s = fenetre.projet.salle
        acc = calcul.vers_salle(scene, la.x, la.y, la.z)
        self.proche, self.loin = QtWidgets.QDoubleSpinBox(), QtWidgets.QDoubleSpinBox()
        for w, v in ((self.proche, max(2.0, scene.plateau_avant - la.y + 2.0)),
                     (self.loin, max(10.0, s.profondeur - acc[1] - 1.0))):
            w.setRange(0.5, 500)
            w.setSuffix(" m")
            w.setValue(round(v, 1))
        f.addRow("Public le plus proche", self.proche)
        f.addRow("Public le plus loin", self.loin)
        self.pente = QtWidgets.QDoubleSpinBox()
        self.pente.setRange(-6, 3)
        self.pente.setSingleStep(0.5)
        self.pente.setSuffix(" dB / doublement")
        self.pente.setValue(0.0)
        self.pente.setToolTip("0 = même niveau partout ; −3 = baisse de 3 dB à chaque doublement "
                              "de distance")
        f.addRow("Pente visée", self.pente)
        self.part_min = QtWidgets.QDoubleSpinBox()
        self.part_min.setRange(0, 50)
        self.part_min.setSuffix(" %")
        self.part_min.setValue(10)
        self.part_min.setToolTip("Accroche 2 points : part minimale du poids que chaque point "
                                 "doit porter (choix du régisseur)")
        f.addRow("Part minimale par point", self.part_min)
        self.bandes = QtWidgets.QLineEdit("; ".join(f"{b:g}" for b in optimisation.BANDES))
        f.addRow("Bandes d'octave (Hz)", self.bandes)
        self.depart = QtWidgets.QComboBox()
        self.depart.addItems(["Les deux (garder le meilleur)", "Visée géométrique", "Angles actuels"])
        f.addRow("Point de départ", self.depart)
        self.bouton = QtWidgets.QPushButton("Calculer")
        self.bouton.clicked.connect(self.calculer)
        f.addRow(self.bouton)
        gauche.setMaximumWidth(420)
        corps.addWidget(gauche)

        droite = QtWidgets.QVBoxLayout()
        self.plot = pg.PlotWidget()
        self.plot.setLabel("bottom", "Distance horizontale (m)")
        self.plot.setLabel("left", "Niveau (dB relatifs)")
        self.plot.showGrid(True, True, 0.2)
        self.plot.addLegend(offset=(-10, 10))
        theme.styler_plot(self.plot)
        droite.addWidget(self.plot, 2)
        self.table = QtWidgets.QTableWidget(0, 3)
        self.table.setHorizontalHeaderLabels(["Entre modules", "Actuel (°)", "Proposé (°)"])
        self.table.horizontalHeader().setSectionResizeMode(QtWidgets.QHeaderView.Stretch)
        self.table.setEditTriggers(QtWidgets.QAbstractItemView.NoEditTriggers)
        droite.addWidget(self.table, 1)
        self.resultat = QtWidgets.QLabel()
        self.resultat.setWordWrap(True)
        self.resultat.setTextInteractionFlags(QtCore.Qt.TextSelectableByMouse)
        droite.addWidget(self.resultat)
        corps.addLayout(droite, 1)

        bb = QtWidgets.QDialogButtonBox()
        self.appliquer = bb.addButton("Appliquer au line array", QtWidgets.QDialogButtonBox.AcceptRole)
        self.appliquer.setEnabled(False)
        bb.addButton(QtWidgets.QDialogButtonBox.Close)
        bb.accepted.connect(self.accept)
        bb.rejected.connect(self.reject)
        pied.addWidget(bb)
        assouplir(self)
        ajuster_taille(self, 1150, 720)

        for w in (self.flybar, self.mode):
            w.currentIndexChanged.connect(self._maj_etat)
        for w in (self.jeu, self.angle_fb):
            w.valueChanged.connect(self._maj_etat)
        self._maj_etat()

    # --- État courant -------------------------------------------------------------------

    def _lire(self):
        la = self.la
        la.flybar = self.flybar.currentText()
        la.accroche = self.mode.currentText()
        la.jeu_prises = self.jeu.value()
        la.angle_flybar = self.angle_fb.value()
        try:
            bandes = tuple(float(b.replace(",", ".")) for b in self.bandes.text().split(";")
                           if b.strip())
        except ValueError:
            raise ValueError("bandes : nombres séparés par « ; » attendus")
        if not bandes:
            raise ValueError("indiquez au moins une bande")
        if not 0 < self.proche.value() < self.loin.value():
            raise ValueError("le public le plus proche doit être avant le plus loin")
        return optimisation.Objectif(self.proche.value(), self.loin.value(), self.pente.value(),
                                     bandes, part_min=self.part_min.value() / 100,
                                     varier_angle_flybar=self.varier_af.isChecked(),
                                     flybar_niveau=self.niveau.isChecked(),
                                     forme_j=self.forme_j.isChecked())

    def _maj_etat(self, *_):
        self.la.flybar = self.flybar.currentText()
        fb = calcul.flybar_de(self.cat, self.la)
        self.jeu.setEnabled(fb is not None and len(fb.prises) > 1)
        un_point = self.mode.currentText() == modele.ACCROCHES[1]
        self.part_min.setEnabled(not un_point)
        if fb is None and self.flybar.currentText() != modele.AUCUN_FLYBAR:
            self.resultat.setText("Flybar inconnu dans le catalogue.")
        if fb is None:
            self.part_min.setEnabled(False)

    # --- Calcul --------------------------------------------------------------------------------

    def calculer(self):
        try:
            obj = self._lire()
        except ValueError as e:
            QtWidgets.QMessageBox.warning(self, "Angles et accroche", str(e))
            return
        if self.la.accroche == modele.ACCROCHES[1] and calcul.flybar_de(self.cat, self.la) is None:
            QtWidgets.QMessageBox.warning(self, "Angles et accroche",
                                          "L'accroche 1 point demande un flybar connu "
                                          "(données lues dans Composer).")
            return
        projet, la, cat, sc = self.fen.projet, copy.deepcopy(self.la), self.cat, self.scene
        depart = ["tous", "geometrique", "actuel"][self.depart.currentIndex()]

        def travail():
            actuel = optimisation.profil_actuel(projet, cat, la, obj, sc)
            prop = optimisation.optimiser(projet, cat, la, obj, depart, scene=sc)
            return actuel, prop, obj
        self.bouton.setEnabled(False)
        self.bouton.setText("Calcul en cours…")
        self.travail = _Travail(travail, self)
        self.travail.fini.connect(self._fini)
        self.travail.erreur.connect(self._erreur)
        self.travail.start()

    def _erreur(self, texte):
        self.bouton.setEnabled(True)
        self.bouton.setText("Calculer")
        QtWidgets.QMessageBox.critical(self, "Angles et accroche", texte[-2500:])

    def _fini(self, res):
        self.bouton.setEnabled(True)
        self.bouton.setText("Calculer")
        (d, niv_actuel, rms_actuel), prop, obj = res
        self.proposition = prop
        self.plot.clear()
        for k, b in enumerate(obj.bandes):
            c = theme.lisible(COULEURS_BANDES[k % len(COULEURS_BANDES)])
            self.plot.plot(prop.distances, prop.niveaux[k], pen=pg.mkPen(c, width=2.5),
                           name=f"{b:g} Hz proposé")
            self.plot.plot(d, niv_actuel[k], pen=pg.mkPen(c, width=1, style=QtCore.Qt.DashLine))
        lignes_t = [("flybar – 1", self.la_orig.angle_flybar, prop.angle_flybar)]
        lignes_t += [(f"{i + 1} – {i + 2}", self.la_orig.angles[i] if i < len(self.la_orig.angles)
                      else None, a) for i, a in enumerate(prop.angles)]
        self.table.setRowCount(len(lignes_t))
        for r, (nom, avant, apres) in enumerate(lignes_t):
            vals = [nom, "" if avant is None else f"{avant:g}", f"{apres:g}"]
            for c, v in enumerate(vals):
                it = QtWidgets.QTableWidgetItem(v)
                if c == 2 and avant is not None and apres != avant:
                    it.setForeground(theme.qcouleur("attention"))
                self.table.setItem(r, c, it)
        lignes = [f"<b>Site du module 1 : {prop.site:.1f}°</b>"
                  + (f" (trou « {prop.trou} »)" if prop.trou else ""),
                  f"Écart au profil visé : {prop.ecart_db:.2f} dB RMS "
                  f"(actuel : {rms_actuel:.2f} dB) ; {prop.evaluations} configurations essayées."]
        if prop.accroche is not None:
            lignes += accroche.resume(prop.accroche)
        if not prop.contrainte_ok:
            lignes.append("⚠ La part minimale par point n'a pas pu être respectée.")
        lignes.append("Pointillés : réglage actuel. Champ libre, ce line array seul.")
        self.resultat.setText("<br>".join(lignes))
        self.appliquer.setEnabled(True)

    def accept(self):
        p = self.proposition
        if p is None:
            return
        la = self.la_orig
        la.flybar, la.accroche = self.la.flybar, self.la.accroche
        la.jeu_prises, la.angle_flybar = self.la.jeu_prises, p.angle_flybar
        la.angles = list(p.angles)
        la.site = round(p.site, 2)
        la.trou = accroche.TROU_NIVEAU if p.trou_auto else (p.trou or la.trou)
        super().accept()

    def done(self, r):
        if self.travail is not None and self.travail.isRunning():
            self.travail.wait()
        super().done(r)


class DialogueMVR(QtWidgets.QDialog):
    """Choix des objets MVR à importer comme line arrays ou subs (positions seulement)."""

    def __init__(self, parent, objets):
        super().__init__(parent)
        self.setWindowTitle("Import MVR (expérimental) : positions seulement")
        lay = QtWidgets.QVBoxLayout(self)
        lay.addWidget(QtWidgets.QLabel("Choisissez quels objets deviennent des line arrays, des subs "
                                       "ou des obstacles (position seulement ; le reste est à régler)."))
        t = QtWidgets.QTableWidget(len(objets), 3)
        t.setHorizontalHeaderLabels(["Objet", "Position (m)", "Importer comme"])
        t.horizontalHeader().setSectionResizeMode(QtWidgets.QHeaderView.Stretch)
        self.combos = []
        for i, o in enumerate(objets):
            t.setItem(i, 0, QtWidgets.QTableWidgetItem(f"{o.nom} ({o.classe})"))
            t.setItem(i, 1, QtWidgets.QTableWidgetItem("({:.2f}, {:.2f}, {:.2f})".format(*o.position)))
            c = QtWidgets.QComboBox()
            c.addItems(["Ignorer", "Line array", "Sub", "Obstacle"])
            t.setCellWidget(i, 2, c)
            self.combos.append(c)
        lay.addWidget(t)
        bb = QtWidgets.QDialogButtonBox(QtWidgets.QDialogButtonBox.Ok | QtWidgets.QDialogButtonBox.Cancel)
        bb.accepted.connect(self.accept)
        bb.rejected.connect(self.reject)
        lay.addWidget(bb)
        assouplir(self)
        ajuster_taille(self, 700, 400)

    def choix(self):
        return [c.currentIndex() for c in self.combos]


def appliquer_mvr(projet, scene, objets, choix):
    """Ajoute au projet les objets MVR choisis (1 line array, 2 sub, 3 obstacle)."""
    tr = np.radians(scene.rotation)
    for o, c in zip(objets, choix):
        if c == 0:
            continue
        if c == 3:
            projet.obstacles.append(modele.Obstacle(nom=o.nom, x=float(o.position[0]),
                                                    y=float(o.position[1]), z=float(o.position[2])))
            continue
        dx, dy = o.position[0] - scene.x0, o.position[1] - scene.y0
        lx = dx * np.cos(tr) - dy * np.sin(tr)
        ly = dx * np.sin(tr) + dy * np.cos(tr)
        if c == 1:
            scene.line_arrays.append(modele.LineArray(nom=o.nom, x=float(lx), y=float(ly),
                                                      z=float(o.position[2])))
        else:
            scene.subs.append(modele.Sub(nom=o.nom, x=float(lx), y=float(ly), z=float(o.position[2])))
