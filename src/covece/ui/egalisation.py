"""Panneau « Égalisation » : préréglages de Composer et égaliseur paramétrique.

- Préréglages de Composer : code à régler sur l'amplificateur de chaque module, lu dans
  la table du modèle (interprétation NON validée, voir eq.py). Non simulés : leurs
  courbes ne sont pas dans les fichiers.
- Égaliseur paramétrique : filtres de l'utilisateur, calculés exactement et pris en
  compte dans toutes les vues. Courbe du filtre et réponse à l'auditeur avec / sans.

Le panneau suit la sélection (line array ou sub). Avec plusieurs éléments sélectionnés,
une modification remplace l'égalisation de chacun par celle affichée.
"""
from __future__ import annotations

import copy

import numpy as np
import pyqtgraph as pg
from PySide6 import QtCore, QtWidgets

from .. import calcul, eq, modele
from ..formats import mesures
from . import theme

FREQS_COURBE = np.geomspace(20, 20000, 400)


class Egalisation(QtWidgets.QDockWidget):
    def __init__(self, fenetre):
        super().__init__("Égalisation", fenetre)
        self.setObjectName("dock_egalisation")
        self.fen = fenetre
        self.obj = None  # référence affichée (LineArray ou Sub)
        self.groupe = []  # éléments modifiés ensemble (≥ 2)
        self.scene = None
        self._applique = False
        self._remplissage = False

        w = QtWidgets.QWidget()
        lay = QtWidgets.QVBoxLayout(w)
        lay.setContentsMargins(6, 6, 6, 6)
        self.titre = QtWidgets.QLabel()
        self.titre.setStyleSheet("font-weight: bold; font-size: 13px;")
        lay.addWidget(self.titre)
        self.bandeau = QtWidgets.QLabel()
        self.bandeau.setWordWrap(True)
        theme.style(self.bandeau, theme.feuille_info)
        lay.addWidget(self.bandeau)

        # --- préréglages de Composer
        self.boite_presets = QtWidgets.QGroupBox("Préréglages Composer (à régler sur les modules)")
        bp = QtWidgets.QVBoxLayout(self.boite_presets)
        ligne = QtWidgets.QHBoxLayout()
        ligne.addWidget(QtWidgets.QLabel("Portée visée"))
        self.portee = QtWidgets.QDoubleSpinBox()
        self.portee.setRange(1, 500)
        self.portee.setSuffix(" m")
        self.portee.setDecimals(1)
        self.portee.setKeyboardTracking(False)
        self.portee.setToolTip("Distance horizontale du public le plus loin (colonne « distance » "
                               "des tables VIO / K5)")
        self.portee.valueChanged.connect(lambda *_: self._maj_presets())
        ligne.addWidget(self.portee)
        self.portee_auto = QtWidgets.QPushButton("Fond de salle")
        self.portee_auto.setToolTip("Fond de salle − 1 m, dans l'axe du line array")
        self.portee_auto.clicked.connect(self._portee_defaut)
        ligne.addWidget(self.portee_auto)
        ligne.addStretch(1)
        bp.addLayout(ligne)
        self.table_presets = QtWidgets.QTableWidget(0, 3)
        self.table_presets.setHorizontalHeaderLabels(["Module", "Angle (au-dessus)", "Potard (code)"])
        self.table_presets.horizontalHeader().setSectionResizeMode(QtWidgets.QHeaderView.Stretch)
        self.table_presets.verticalHeader().hide()
        self.table_presets.setEditTriggers(QtWidgets.QAbstractItemView.NoEditTriggers)
        self.table_presets.setMaximumHeight(170)
        bp.addWidget(self.table_presets)
        self.note_presets = QtWidgets.QLabel()
        self.note_presets.setWordWrap(True)
        self.note_presets.setStyleSheet("font-size: 11px;")
        bp.addWidget(self.note_presets)
        lay.addWidget(self.boite_presets)

        # --- égaliseur paramétrique
        boite = QtWidgets.QGroupBox("Égaliseur paramétrique (simulé)")
        bl = QtWidgets.QVBoxLayout(boite)
        self.active = QtWidgets.QCheckBox("Égalisation active")
        self.active.toggled.connect(self._basculer_active)
        bl.addWidget(self.active)
        self.table = QtWidgets.QTableWidget(0, 5)
        self.table.setHorizontalHeaderLabels(["", "Type", "Fréquence", "Gain", "Q"])
        h = self.table.horizontalHeader()
        h.setSectionResizeMode(QtWidgets.QHeaderView.Interactive)
        h.setStretchLastSection(True)
        self.table.verticalHeader().hide()
        self.table.setSelectionBehavior(QtWidgets.QAbstractItemView.SelectRows)
        self.table.setMinimumHeight(120)
        bl.addWidget(self.table)
        boutons = QtWidgets.QHBoxLayout()
        for texte, fn, aide in (
                ("+ Filtre", self._ajouter, "Ajouter une cloche à 1 kHz"),
                ("Supprimer", self._supprimer, "Supprimer le filtre sélectionné"),
                ("Tout effacer", self._effacer, "Retirer tous les filtres")):
            b = QtWidgets.QPushButton(texte)
            b.setToolTip(aide)
            b.clicked.connect(fn)
            boutons.addWidget(b)
        bl.addLayout(boutons)
        lay.addWidget(boite)

        self.plot = pg.PlotWidget()
        self.plot.setLogMode(x=True, y=False)
        self.plot.setLabel("bottom", "Fréquence (Hz)")
        self.plot.setLabel("left", "dB")
        self.plot.showGrid(True, True, 0.2)
        self.plot.setMinimumHeight(220)
        self.plot.addLegend(offset=(-5, 5), labelTextSize="8pt")
        theme.styler_plot(self.plot)
        theme.quand_change(self._maj_courbes, self.plot)
        lay.addWidget(self.plot, 1)
        self.info = QtWidgets.QLabel()
        self.info.setWordWrap(True)
        self.info.setStyleSheet("font-size: 11px;")
        lay.addWidget(self.info)

        defile = QtWidgets.QScrollArea()
        defile.setWidgetResizable(True)
        defile.setFrameShape(QtWidgets.QFrame.NoFrame)
        defile.setWidget(w)
        self.setWidget(defile)
        self.setMinimumWidth(280)
        self.minuterie = QtCore.QTimer(self, singleShot=True, interval=150)
        self.minuterie.timeout.connect(self._maj_courbes)
        fenetre.addDockWidget(QtCore.Qt.RightDockWidgetArea, self)
        self.hide()
        self.visibilityChanged.connect(lambda v: v and self._reapparition())

    # --- Cible ---------------------------------------------------------------------------

    def _cibles(self):
        return self.groupe if self.groupe else ([self.obj] if self.obj is not None else [])

    def suivre(self, obj, groupe=(), force=False):
        """obj : line array ou sub courant (None : on garde l'affichage) ; groupe : éléments
        de même type sélectionnés. Panneau caché : repris à la réapparition."""
        if obj is None or not self.isVisible():
            return
        groupe = [g for g in groupe if type(g) is type(obj)]
        groupe = groupe if len(groupe) > 1 else []
        if not force and obj is self.obj and [id(x) for x in groupe] == [id(x) for x in self.groupe]:
            return
        self.obj, self.groupe = obj, groupe
        self.scene = next((sc for sc in self.fen.projet.scenes
                           if any(x is obj for x in sc.line_arrays + sc.subs + sc.enceintes)), None)
        if isinstance(obj, modele.LineArray) and self.scene is not None:
            self.portee.blockSignals(True)
            self.portee.setValue(round(calcul.portee_defaut(self.fen.projet, self.scene, obj), 1))
            self.portee.blockSignals(False)
        self._construire()

    def _reapparition(self):
        obj, groupe = self.fen.element_eq()
        if obj is not None:
            self.suivre(obj, groupe, force=True)
        else:
            self.synchroniser()

    def ouvrir(self):
        self.show()
        self.raise_()
        self._reapparition()
        if self.obj is None:
            self._construire()

    def synchroniser(self):
        """Projet changé ailleurs : relire l'élément affiché."""
        if self._applique or not self.isVisible():
            return
        tous = [x for sc in self.fen.projet.scenes for x in sc.line_arrays + sc.subs + sc.enceintes]
        if self.obj is not None and not any(x is self.obj for x in tous):
            self.obj, self.groupe = None, []
        self.groupe = [g for g in self.groupe if any(x is g for x in tous)]
        if len(self.groupe) < 2:
            self.groupe = []
        self._construire()

    # --- Construction --------------------------------------------------------------------

    def _construire(self):
        obj = self.obj
        if obj is None:
            self.titre.setText("Sélectionnez un line array ou un sub.")
            self.bandeau.hide()
            self.boite_presets.hide()
            self.table.setRowCount(0)
            self.plot.clear()
            self.info.setText("")
            return
        n = len(self.groupe)
        self.titre.setText(f"{n} éléments" if n else obj.nom)
        if n:
            differentes = any(g.eq != obj.eq or g.eq_active != obj.eq_active for g in self.groupe)
            self.bandeau.setText(
                f"<b>Modification groupée : {n} éléments</b> "
                f"({', '.join(g.nom for g in self.groupe)}). Égalisation affichée : « {obj.nom} »."
                + (" <b>≠ Égalisations différentes</b> : la première modification remplacera "
                   "celle de chacun par celle-ci." if differentes else ""))
            self.bandeau.show()
        else:
            self.bandeau.hide()
        self.boite_presets.setVisible(isinstance(obj, modele.LineArray))
        self.active.blockSignals(True)
        self.active.setChecked(obj.eq_active)
        self.active.blockSignals(False)
        self._remplir_table()
        self._maj_presets()
        self._maj_courbes_bientot()

    def _remplir_table(self):
        self._remplissage = True
        filtres = self.obj.eq
        self.table.setRowCount(len(filtres))
        for r, flt in enumerate(filtres):
            actif = QtWidgets.QCheckBox()
            actif.setChecked(flt.get("actif", True))
            actif.setToolTip("Filtre actif")
            actif.toggled.connect(lambda v, r=r: self._changer(r, "actif", bool(v)))
            type_ = QtWidgets.QComboBox()
            type_.addItems(eq.TYPES)
            type_.setCurrentText(flt["type"])
            type_.currentTextChanged.connect(lambda v, r=r: self._changer(r, "type", v))
            f = QtWidgets.QDoubleSpinBox()
            f.setRange(10, 20000)
            f.setDecimals(0)
            f.setSuffix(" Hz")
            f.setStepType(QtWidgets.QAbstractSpinBox.AdaptiveDecimalStepType)
            f.setValue(flt["f"])
            g = QtWidgets.QDoubleSpinBox()
            g.setRange(-30, 30)
            g.setDecimals(1)
            g.setSingleStep(0.5)
            g.setSuffix(" dB")
            g.setValue(flt["gain_db"])
            g.setEnabled(flt["type"] not in eq.SANS_GAIN)
            q = QtWidgets.QDoubleSpinBox()
            q.setRange(0.1, 30)
            q.setDecimals(2)
            q.setSingleStep(0.1)
            q.setValue(flt["q"])
            type_.setMinimumWidth(118)
            for w, cle, larg in ((f, "f", 92), (g, "gain_db", 80), (q, "q", 66)):
                w.setMinimumWidth(larg)
                w.setKeyboardTracking(False)
                w.valueChanged.connect(lambda v, r=r, c=cle: self._changer(r, c, float(v)))
            for c, w in enumerate((actif, type_, f, g, q)):
                self.table.setCellWidget(r, c, w)
        # les widgets de cellule ne comptent pas dans ResizeToContents : largeur à la main
        h = self.table.horizontalHeader()
        for c in range(self.table.columnCount()):
            larg = h.sectionSizeHint(c)
            for r in range(self.table.rowCount()):
                w = self.table.cellWidget(r, c)
                if w is not None:
                    larg = max(larg, w.sizeHint().width() + 4)
            self.table.setColumnWidth(c, larg)
        self._remplissage = False

    # --- Préréglages Composer ------------------------------------------------------------

    def _portee_defaut(self):
        if isinstance(self.obj, modele.LineArray) and self.scene is not None:
            self.portee.setValue(round(calcul.portee_defaut(self.fen.projet, self.scene,
                                                            self.obj), 1))

    def _maj_presets(self):
        la = self.obj
        if not isinstance(la, modele.LineArray) or self.scene is None:
            return
        dist, presets = calcul.presets_eq(self.fen.inst, self.fen.projet, self.fen.cat,
                                          self.scene, la, self.portee.value())
        t = self.table_presets
        if presets is None:
            t.setRowCount(0)
            self.note_presets.setText("Pas de table d'EQ de Composer pour ce modèle "
                                      "(ou dossier de Composer non trouvé).")
            return
        t.setRowCount(len(presets))
        for r, p in enumerate(presets):
            code = eq.lisible(p.code) or (" ou ".join(p.candidats) + " (ambigu)" if p.candidats
                              else "aucun")
            for c, v in enumerate((f"{p.module}", f"{p.angle:g}°", code)):
                it = QtWidgets.QTableWidgetItem(v)
                if c == 2 and p.code is None:
                    it.setForeground(theme.qcouleur("attention"))
                t.setItem(r, c, it)
        self.note_presets.setText(
            "Codes lus dans la table du modèle (votre installation de Composer). Le chiffre "
            "semble être la position du sélecteur d'EQ du module (0 à 8), la lettre la famille "
            "de courbure (S droit, C courbé) : déduction non confirmée. Angle d'un module : "
            "avec celui du dessus (module 1 : flybar → 1). Interprétation NON validée, "
            "préréglages non simulés.")

    # --- Édition des filtres -------------------------------------------------------------

    def _appliquer(self, filtres=None, active=None):
        """Écrit la liste de filtres (et l'état actif) sur la ou les cibles."""
        filtres = self.obj.eq if filtres is None else filtres
        active = self.obj.eq_active if active is None else active
        self._applique = True
        try:
            for x in self._cibles():
                x.eq = copy.deepcopy(filtres)
                x.eq_active = active
                self.fen._propriete_modifiee(x, "eq")
        finally:
            self._applique = False
        if self.groupe:
            self._construire()  # le bandeau « ≠ » disparaît
        else:
            self._maj_courbes_bientot()

    def _changer(self, r, cle, valeur):
        if self._remplissage or self.obj is None or r >= len(self.obj.eq):
            return
        filtres = copy.deepcopy(self.obj.eq)
        filtres[r][cle] = valeur
        try:
            eq.valider(filtres[r])
        except ValueError:
            return
        self._appliquer(filtres)
        if cle == "type":
            w = self.table.cellWidget(r, 3)
            if w is not None:
                w.setEnabled(valeur not in eq.SANS_GAIN)

    def _ajouter(self):
        if self.obj is None:
            return
        f = 60.0 if isinstance(self.obj, modele.Sub) else 1000.0
        self._appliquer(self.obj.eq + [eq.filtre_defaut("Cloche", f, 0.0, 1.0)])
        self._remplir_table()

    def _supprimer(self):
        r = self.table.currentRow()
        if self.obj is None or not 0 <= r < len(self.obj.eq):
            return
        self._appliquer(self.obj.eq[:r] + self.obj.eq[r + 1:])
        self._remplir_table()

    def _effacer(self):
        if self.obj is not None and self.obj.eq:
            self._appliquer([])
            self._remplir_table()

    def _basculer_active(self, v):
        if self.obj is not None:
            self._appliquer(active=bool(v))

    # --- Courbes -------------------------------------------------------------------------

    def _maj_courbes_bientot(self):
        self.minuterie.start()

    def _maj_courbes(self):
        obj = self.obj
        self.plot.clear()
        if obj is None:
            return
        h = eq.reponse(obj.eq if obj.eq_active else [], FREQS_COURBE)
        self.plot.plot(FREQS_COURBE, 20 * np.log10(np.abs(h)), pen=pg.mkPen(theme.lisible((255, 210, 80)), width=2.5),
                       name="Filtres")
        # réponse de tout le système à l'auditeur, avec et sans l'égalisation de la cible
        p = self.fen.projet
        pt = calcul.point_auditeur(p)
        f = calcul.frequences_reponse(par_octave=24)
        try:
            _, avec = calcul.reponse(p, self.fen.cat, pt, f)
            sauve = [(x, x.eq_active) for x in self._cibles()]
            for x, _ in sauve:
                x.eq_active = False
            try:
                _, sans = calcul.reponse(p, self.fen.cat, pt, f)
            finally:
                for x, a in sauve:
                    x.eq_active = a
        except Exception as e:  # le calcul ne doit pas casser le panneau
            self.info.setText(f"Réponse non calculée : {e}")
            return
        avec, sans = mesures.lisser(f, avec, 6), mesures.lisser(f, sans, 6)
        ref = float(np.median(sans[(f > 100) & (f < 10000)]))
        self.plot.plot(f, sans - ref, pen=pg.mkPen(theme.grise(), width=1.5,
                                                   style=QtCore.Qt.DashLine),
                       name="Auditeur sans")
        self.plot.plot(f, avec - ref, pen=pg.mkPen(theme.lisible((120, 200, 255)), width=2), name="Auditeur avec")
        self.plot.setYRange(-24, 12)
        self.info.setText(
            "Jaune : filtres de « " + obj.nom + " ». Bleu / gris : tout le système à l'auditeur "
            "avec / sans cette égalisation (lissage 1/6 d'octave, 0 dB = médiane 100 Hz – 10 kHz "
            "sans EQ). Filtres exacts ; réponse du système : estimation non validée "
            "(directivité générique).")
