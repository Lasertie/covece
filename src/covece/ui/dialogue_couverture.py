"""Fenêtre « Optimiser la couverture » : réglages proposés pour toute la zone du public."""
from __future__ import annotations

from PySide6 import QtCore, QtGui, QtWidgets

from .. import calcul, couverture
from .commun import ajuster_taille, assouplir, corps_defilant

OCTAVES = (125.0, 250.0, 500.0, 1000.0, 2000.0, 4000.0, 8000.0)


def _f(v, d=1):
    return f"{v:.{d}f}".replace(".", ",")


def _g(v):
    return f"{v:g}".replace(".", ",")


class DialogueCouverture(QtWidgets.QDialog):
    def __init__(self, fen):
        super().__init__(fen)
        self.fen = fen
        self.resultat = None
        self._arret = False
        self.setWindowTitle("Optimiser la couverture du public")
        lay, pied = corps_defilant(self)
        intro = QtWidgets.QLabel(
            "Cherche ensemble, pour tous les line arrays actifs, les réglages qui rendent le "
            "niveau le plus égal possible sur la zone du public (rectangle pointillé vert), "
            "bande d'octave par bande d'octave. L'accroche (trou, site, répartition du poids) "
            "est recalculée à chaque essai. Estimation non validée : à vérifier dans Composer.")
        intro.setWordWrap(True)
        lay.addWidget(intro)
        x0, x1, y0, y1 = calcul.zone_public(fen.projet)
        zone = QtWidgets.QLabel(f"Zone du public : x de {_f(x0)} à {_f(x1)} m, y de {_f(y0)} à "
                                f"{_f(y1)} m (modifiable : « Zone du public » dans l'arbre).")
        zone.setForegroundRole(QtGui.QPalette.PlaceholderText)
        lay.addWidget(zone)

        boite = QtWidgets.QGroupBox("Réglages à chercher")
        g = QtWidgets.QGridLayout(boite)
        self.angles = QtWidgets.QCheckBox("Angles (et flybar → module 1)")
        self.angles.setChecked(True)
        self.forme_j = QtWidgets.QCheckBox("Forme en J (haut droit, bas courbé)")
        self.forme_j.setChecked(True)
        self.azimut = QtWidgets.QCheckBox("Azimut, jusqu'à ±")
        self.azimut.setChecked(True)
        self.az_max = QtWidgets.QSpinBox()
        self.az_max.setRange(5, 90)
        self.az_max.setValue(60)
        self.az_max.setSuffix(" °")
        self.hauteur = QtWidgets.QCheckBox("Hauteur d'accroche, de")
        self.z_min, self.z_max = QtWidgets.QDoubleSpinBox(), QtWidgets.QDoubleSpinBox()
        h = fen.projet.salle.hauteur
        for s, v in ((self.z_min, 3.0), (self.z_max, min(10.0, h - 1.0))):
            s.setRange(1.0, h)
            s.setSingleStep(0.5)
            s.setValue(v)
            s.setSuffix(" m")
        g.addWidget(self.angles, 0, 0)
        g.addWidget(self.forme_j, 0, 1, 1, 3)
        g.addWidget(self.azimut, 1, 0)
        g.addWidget(self.az_max, 1, 1)
        g.addWidget(self.hauteur, 2, 0)
        g.addWidget(self.z_min, 2, 1)
        g.addWidget(QtWidgets.QLabel("à"), 2, 2)
        g.addWidget(self.z_max, 2, 3)
        lay.addWidget(boite)

        bb = QtWidgets.QGroupBox("Bandes d'octave jugées (sans le grave par défaut : subs et "
                                 "têtes y interfèrent quoi qu'on fasse)")
        bl = QtWidgets.QHBoxLayout(bb)
        self.bandes = {}
        for f in OCTAVES:
            c = QtWidgets.QCheckBox(f"{f:g} Hz" if f < 1000 else f"{f / 1000:g} kHz")
            c.setChecked(f >= 500)
            bl.addWidget(c)
            self.bandes[f] = c
        lay.addWidget(bb)

        haut = QtWidgets.QHBoxLayout()
        self.bouton = QtWidgets.QPushButton("Chercher")
        self.bouton.setDefault(True)
        self.bouton.clicked.connect(self.chercher)
        self.barre = QtWidgets.QProgressBar()
        self.barre.setTextVisible(True)
        haut.addWidget(self.bouton)
        haut.addWidget(self.barre, 1)
        lay.addLayout(haut)

        self.table_bandes = QtWidgets.QTableWidget(0, 3)
        self.table_bandes.setHorizontalHeaderLabels(["Bande", "Écart avant", "Écart après"])
        self.table_bandes.verticalHeader().hide()
        self.table_bandes.horizontalHeader().setSectionResizeMode(QtWidgets.QHeaderView.Stretch)
        self.table_bandes.setMinimumHeight(200)
        lay.addWidget(self.table_bandes)
        self.table = QtWidgets.QTableWidget(0, 6)
        self.table.setHorizontalHeaderLabels(["Line array", "Azimut", "Hauteur", "Flybar → 1",
                                              "Angles (haut → bas)", "Site (trou)"])
        self.table.verticalHeader().hide()
        self.table.horizontalHeader().setSectionResizeMode(QtWidgets.QHeaderView.ResizeToContents)
        self.table.horizontalHeader().setStretchLastSection(True)
        lay.addWidget(self.table, 1)
        self.info = QtWidgets.QLabel()
        self.info.setWordWrap(True)
        lay.addWidget(self.info)

        boutons = QtWidgets.QDialogButtonBox()
        self.b_appliquer = boutons.addButton("Appliquer au projet",
                                             QtWidgets.QDialogButtonBox.AcceptRole)
        self.b_appliquer.setEnabled(False)
        boutons.addButton("Fermer", QtWidgets.QDialogButtonBox.RejectRole)
        boutons.accepted.connect(self.appliquer)
        boutons.rejected.connect(self.reject)
        pied.addWidget(boutons)
        assouplir(self)
        ajuster_taille(self, 860, 820)

    def options(self):
        return couverture.Options(
            bandes=tuple(f for f, c in self.bandes.items() if c.isChecked()) or (1000.0,),
            angles=self.angles.isChecked(), azimut=self.azimut.isChecked(),
            hauteur=self.hauteur.isChecked(), z_min=self.z_min.value(),
            z_max=max(self.z_max.value(), self.z_min.value()), azimut_max=self.az_max.value(),
            forme_j=self.forme_j.isChecked())

    def chercher(self):
        if self.bouton.text() == "Arrêter":
            self._arret = True
            return
        self._arret = False
        self.bouton.setText("Arrêter")
        opt = self.options()
        self.barre.setRange(0, opt.passes)
        self.barre.setValue(0)

        def rappel(passe, passes, score):
            self.barre.setValue(passe)
            self.barre.setFormat(f"passe {passe} — écart moyen {_f(score)} dB")
            QtWidgets.QApplication.processEvents()
            return self._arret

        QtWidgets.QApplication.setOverrideCursor(QtCore.Qt.BusyCursor)
        try:
            self.resultat = couverture.optimiser(self.fen.projet, self.fen.cat, opt, rappel)
        finally:
            QtWidgets.QApplication.restoreOverrideCursor()
            self.bouton.setText("Chercher")
        self.barre.setValue(self.barre.maximum())
        self._afficher()

    def _afficher(self):
        r = self.resultat
        self.table_bandes.setRowCount(len(r.avant.ecarts) + 1)
        for i, f in enumerate(r.avant.ecarts):
            for c, v in enumerate((f"{f:g} Hz", f"{_f(r.avant.ecarts[f])} dB",
                                   f"{_f(r.apres.ecarts[f])} dB")):
                self.table_bandes.setItem(i, c, QtWidgets.QTableWidgetItem(v))
        n = len(r.avant.ecarts)
        moy_av = sum(r.avant.ecarts.values()) / n
        moy_ap = sum(r.apres.ecarts.values()) / n
        for c, v in enumerate(("Moyenne", f"{_f(moy_av)} dB", f"{_f(moy_ap)} dB")):
            it = QtWidgets.QTableWidgetItem(v)
            f = it.font()
            f.setBold(True)
            it.setFont(f)
            self.table_bandes.setItem(n, c, it)
        p = self.fen.projet
        lignes = [(k, j, d) for k, j, d in r.reglages
                  if p.scenes[k].actif and p.scenes[k].line_arrays[j].actif]
        self.table.setRowCount(len(lignes))
        multi = len(p.scenes) > 1
        for i, (k, j, d) in enumerate(lignes):
            la = p.scenes[k].line_arrays[j]

            def chg(avant, apres, fmt):
                return fmt(apres) if abs(avant - apres) < 1e-6 else f"{fmt(avant)} → {fmt(apres)}"
            ang = " ; ".join(_g(a) for a in d["angles"])
            if ang != " ; ".join(_g(a) for a in la.angles):
                ang = " ; ".join(_g(a) for a in la.angles) + "  →  " + ang
            site = f"{_f(d['site'], 2)}°" + (f" (trou {d['_trou']})" if d.get("_trou") else "")
            vals = [(f"{p.scenes[k].nom} / " if multi else "") + la.nom,
                    chg(la.azimut, d["azimut"], lambda v: f"{_g(v)}°"),
                    chg(la.z, d["z"], lambda v: f"{_f(v, 2)} m"),
                    chg(la.angle_flybar, d["angle_flybar"], lambda v: f"{_g(v)}°"), ang, site]
            for c, v in enumerate(vals):
                self.table.setItem(i, c, QtWidgets.QTableWidgetItem(v))
        dm = r.apres.mediane - r.avant.mediane
        self.info.setText(
            f"Écart = P90 − P10 du niveau sur la zone (80 % du public dans cet écart). "
            f"Niveau médian : {'+' if dm >= 0 else ''}{_f(dm)} dB. {r.evaluations} calculs. "
            "Optimum local à partir des réglages actuels (descente coordonnée) ; directivité "
            "générique ; non validé. « Appliquer » remplace les réglages des line arrays : "
            "vérifiez ensuite l'accroche dans Composer.")
        self.b_appliquer.setEnabled(True)

    def appliquer(self):
        if self.resultat is None:
            return
        fen = self.fen
        couverture.appliquer(fen.projet, self.resultat)
        fen._normaliser_accroches()
        sel = fen._objets_selectionnes()
        fen.reconstruire_arbre(sel[0] if len(sel) == 1 else None)
        fen.marquer_modifie()
        self.fen.statusBar().showMessage("Réglages de couverture appliqués (non validés).", 5000)
        self.accept()
