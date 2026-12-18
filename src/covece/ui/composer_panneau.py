"""Onglet « Composer » : catalogue et tables lues dans l'installation de l'utilisateur."""
from __future__ import annotations

from PySide6 import QtCore, QtWidgets

from ..formats import composer
from . import theme

BANNIERE = ("Données lues en lecture seule dans VOTRE installation de Composer (jamais copiées "
            "ni redistribuées). Valeurs affichées telles quelles : lues, non interprétées. "
            "Aucune vérification d'accroche ni de charge.")


def _table(entetes):
    t = QtWidgets.QTableWidget(0, len(entetes))
    t.setHorizontalHeaderLabels(entetes)
    t.horizontalHeader().setSectionResizeMode(QtWidgets.QHeaderView.ResizeToContents)
    t.horizontalHeader().setStretchLastSection(True)
    t.setEditTriggers(QtWidgets.QAbstractItemView.NoEditTriggers)
    t.setSelectionBehavior(QtWidgets.QAbstractItemView.SelectRows)
    return t


def _remplir(table, lignes, couleur=None):
    table.setRowCount(len(lignes))
    for i, ligne in enumerate(lignes):
        for j, v in enumerate(ligne):
            it = QtWidgets.QTableWidgetItem(str(v))
            if couleur and couleur(i):
                it.setForeground(theme.qcouleur("erreur"))
            table.setItem(i, j, it)


def _fmt(v):
    if isinstance(v, (list, tuple)):
        return " - ".join(_fmt(x) for x in v)
    if isinstance(v, float):
        return "n" if v == float("inf") else f"{v:g}"
    return "" if v is None else str(v)


class PanneauComposer(QtWidgets.QWidget):
    dossier_choisi = QtCore.Signal(str)
    creer_subs = QtCore.Signal(object, str)  # LigneDelai, modèle de sub

    def __init__(self, parent=None):
        super().__init__(parent)
        self.inst = None
        lay = QtWidgets.QVBoxLayout(self)
        b = QtWidgets.QLabel(BANNIERE)
        b.setWordWrap(True)
        theme.style(b, lambda: theme.feuille_alerte("padding:6px; border-radius:4px;"))
        lay.addWidget(b)
        ligne = QtWidgets.QHBoxLayout()
        self.chemin = QtWidgets.QLabel("Aucun dossier Composer.")
        self.chemin.setTextInteractionFlags(QtCore.Qt.TextSelectableByMouse)
        # un chemin ne se coupe pas : la largeur suit la fenêtre, le chemin entier en info-bulle
        self.chemin.setSizePolicy(QtWidgets.QSizePolicy.Ignored, QtWidgets.QSizePolicy.Preferred)
        self.chemin.setMinimumWidth(80)
        bouton = QtWidgets.QPushButton("Choisir le dossier de Composer…")
        bouton.clicked.connect(self._choisir)
        ligne.addWidget(self.chemin, 1)
        ligne.addWidget(bouton)
        lay.addLayout(ligne)

        onglets = QtWidgets.QTabWidget()
        lay.addWidget(onglets, 1)

        # Catalogue
        self.modules = _table(["Modèle", "Nom", "Type", "H × L × P (mm)", "Masse (kg)",
                               "Angles permis (°)", "Directivity (brut)", "MaxSpl (brut)"])
        onglets.addTab(self.modules, "Catalogue")

        # Délais de subs
        w = QtWidgets.QWidget()
        f = QtWidgets.QVBoxLayout(w)
        h = QtWidgets.QHBoxLayout()
        self.d_modele = QtWidgets.QComboBox()
        self.d_conf = QtWidgets.QComboBox()
        self.d_conf.addItems(["ef", "crd", "ln", "c", "lr"])
        self.d_subs = QtWidgets.QSpinBox()
        self.d_subs.setRange(0, 64)
        self.d_subs.setSpecialValueText("tous")
        for lab, wid in (("Sub", self.d_modele), ("Configuration", self.d_conf),
                         ("Nombre", self.d_subs)):
            h.addWidget(QtWidgets.QLabel(lab))
            h.addWidget(wid)
        self.d_creer = QtWidgets.QPushButton("Créer ces subs dans la scène…")
        self.d_creer.setToolTip("Interprétation non validée des colonnes (voir l'aide)")
        h.addWidget(self.d_creer)
        f.addLayout(h)
        self.d_table = _table(["Ligne", "Conf", "Subs", "Att. (Hz)", "Mode", "Croisements (Hz)",
                               "Délais (ms)", "Écarts (mm)", "Autres"])
        f.addWidget(self.d_table, 1)
        self.d_avert = QtWidgets.QLabel()
        self.d_avert.setWordWrap(True)
        theme.style(self.d_avert, lambda: f"color:{theme.couleur('erreur')};")
        f.addWidget(self.d_avert)
        onglets.addTab(w, "Délais de subs")
        for sig in (self.d_modele.currentTextChanged, self.d_conf.currentTextChanged):
            sig.connect(self._maj_delais)
        self.d_subs.valueChanged.connect(self._maj_delais)
        self.d_creer.clicked.connect(self._creer)

        # EQ
        w = QtWidgets.QWidget()
        f = QtWidgets.QVBoxLayout(w)
        h = QtWidgets.QHBoxLayout()
        self.e_modele = QtWidgets.QComboBox()
        self.e_pile = QtWidgets.QCheckBox("Au sol (stack)")
        self.e_n = QtWidgets.QSpinBox()
        self.e_n.setRange(1, 64)
        self.e_n.setValue(8)
        self.e_angle = QtWidgets.QDoubleSpinBox()
        self.e_angle.setRange(0, 90)
        self.e_angle.setSuffix(" °")
        self.e_angle.setSpecialValueText("—")
        self.e_dist = QtWidgets.QDoubleSpinBox()
        self.e_dist.setRange(0, 500)
        self.e_dist.setValue(25)
        self.e_dist.setSuffix(" m")
        for lab, wid in (("Modèle", self.e_modele), ("", self.e_pile), ("Modules", self.e_n),
                         ("Angle", self.e_angle), ("Distance", self.e_dist)):
            if lab:
                h.addWidget(QtWidgets.QLabel(lab))
            h.addWidget(wid)
        f.addLayout(h)
        self.e_table = _table(["Ligne", "Modules", "Angles", "Préréglage", "Distance (mm)",
                               "Décalage oreille"])
        f.addWidget(self.e_table, 1)
        note = QtWidgets.QLabel("Toutes les lignes candidates sont affichées. Le sens de l'angle "
                                "(angle total ? entre modules ?) n'est pas documenté : à vérifier "
                                "dans Composer.")
        note.setWordWrap(True)
        f.addWidget(note)
        onglets.addTab(w, "Préréglages d'EQ")
        for sig in (self.e_modele.currentTextChanged, self.e_pile.toggled, self.e_n.valueChanged,
                    self.e_angle.valueChanged, self.e_dist.valueChanged):
            sig.connect(self._maj_eq)

        # Contrôle de tous les fichiers
        self.controle = _table(["Fichier", "État"])
        onglets.addTab(self.controle, "Contrôle des fichiers")

    def _choisir(self):
        d = QtWidgets.QFileDialog.getExistingDirectory(
            self, "Dossier d'installation de Composer (contenant ini/)")
        if d:
            self.dossier_choisi.emit(d)

    def charger(self, inst):
        self.inst = inst
        if inst is None:
            self.chemin.setText("Aucun dossier Composer : seuls les modèles génériques sont "
                                "disponibles.")
            return
        self.chemin.setText(str(inst.dossier))
        self.chemin.setToolTip(str(inst.dossier))
        mods = [m for m in inst.modules if m.type in ("module", "sub")]
        _remplir(self.modules, [
            (m.modele, m.nom, m.type,
             f"{_fmt(m.hauteur_mm)} × {_fmt(m.largeur_mm)} × {_fmt(m.profondeur_mm)}",
             _fmt(m.masse_g / 1000 if m.masse_g else None), _fmt(m.angles),
             _fmt(m.directivite), _fmt(m.max_spl)) for m in mods])
        self.d_modele.blockSignals(True)
        self.d_modele.clear()
        self.d_modele.addItems(inst.modeles_delais())
        self.d_modele.blockSignals(False)
        self.e_modele.blockSignals(True)
        self.e_modele.clear()
        self.e_modele.addItems(inst.modeles_eq())
        self.e_modele.blockSignals(False)
        self._maj_delais()
        self._maj_eq()
        self._controler()

    def _controler(self):
        lecteurs = [("delays", composer.lire_delais), ("equalizations", composer.lire_eq),
                    ("coefficients", composer.lire_coefficients), ("spls", composer.lire_spls),
                    ("directivities", composer.lire_directivites),
                    ("configurations", composer.lire_configuration)]
        lignes, erreurs = [], set()
        for cat, f in lecteurs:
            for p in self.inst.fichiers(cat):
                try:
                    r = f(p)
                    etat = "lu"
                    if isinstance(r, composer.TableDelais):
                        if r.ambiguites:
                            etat = f"lu, {len(r.ambiguites)} ambiguïté(s)"
                        if r.avertissements:
                            etat += f", {len(r.avertissements)} avertissement(s)"
                except composer.ErreurFormat as e:
                    etat = f"REFUSÉ : {e}"
                    erreurs.add(len(lignes))
                lignes.append((f"{cat}/{p.name}", etat))
        _remplir(self.controle, lignes, lambda i: i in erreurs)

    def _table_delais(self):
        if not self.inst or not self.d_modele.currentText():
            return None
        try:
            return self.inst.delais(self.d_modele.currentText())
        except (OSError, composer.ErreurFormat) as e:
            self.d_avert.setText(str(e))
            return None

    def _maj_delais(self, *_):
        t = self._table_delais()
        if t is None:
            _remplir(self.d_table, [])
            return
        lignes = t.chercher(self.d_conf.currentText(), self.d_subs.value() or None)
        self._lignes_delais = lignes
        cles_ambigues = {k for k, _ in t.ambiguites}
        _remplir(self.d_table, [(l.ligne, l.conf, _fmt(l.subs), _fmt(l.attenuation_hz),
                                 _fmt(l.mode_delai), _fmt(l.croisements_hz), _fmt(l.delais_ms),
                                 _fmt(l.ecarts_mm), _fmt(l.supplementaires)) for l in lignes],
                 lambda i: lignes[i].cle in cles_ambigues)
        msgs = []
        if any(l.cle in cles_ambigues for l in lignes):
            msgs.append("En rouge : le fichier contient plusieurs lignes contradictoires pour la "
                        "même configuration. Aucune n'est choisie automatiquement.")
        msgs += t.avertissements
        self.d_avert.setText("\n".join(msgs))

    def _creer(self):
        lignes = getattr(self, "_lignes_delais", [])
        rangs = sorted({i.row() for i in self.d_table.selectedIndexes()})
        if len(rangs) != 1:
            QtWidgets.QMessageBox.information(self, "Créer des subs",
                                              "Sélectionnez une seule ligne du tableau.")
            return
        modele = self.d_modele.currentText().upper()
        self.creer_subs.emit(lignes[rangs[0]], modele)

    def _maj_eq(self, *_):
        if not self.inst or not self.e_modele.currentText():
            return
        try:
            t = self.inst.eq(self.e_modele.currentText(), self.e_pile.isChecked())
        except FileNotFoundError:
            _remplir(self.e_table, [("—", "pas de fichier pour ce mode", "", "", "", "")])
            return
        except composer.ErreurFormat as e:
            _remplir(self.e_table, [("—", str(e), "", "", "", "")])
            return
        angle = self.e_angle.value() if self.e_angle.value() > 0 else None
        lignes = t.chercher(self.e_n.value(), angle, self.e_dist.value() * 1000)
        _remplir(self.e_table, [(l.ligne, _fmt(l.modules), _fmt(l.angles), l.preset,
                                 _fmt(l.distance_mm), _fmt(l.decalage_oreille)) for l in lignes])
