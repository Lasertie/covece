"""Éditeur de propriétés généré à partir des métadonnées des dataclasses du modèle.

Les champs sont rangés en sections repliables (``modele.SECTIONS``). La fenêtre
peut masquer des champs sans objet (ex. le trou du pivot en accroche 2 points)
et en rendre d'autres en lecture seule (ex. le site imposé par le poids).

Modification groupée : l'objet affiché est alors un représentant ; `mixtes` donne, pour
chaque champ dont les valeurs diffèrent, le texte de ces valeurs. Un champ mixte est
marqué « ≠ » et n'est jamais écrit tant que l'utilisateur ne l'a pas changé lui-même.
"""
from __future__ import annotations

import typing
from dataclasses import fields

from PySide6 import QtCore, QtGui, QtWidgets

from ..modele import SECTIONS
from . import theme


MIXTE = "≠ valeurs différentes"


def _type(objet, f):
    return typing.get_type_hints(type(objet)).get(f.name, f.type)


class Section(QtWidgets.QWidget):
    """Titre cliquable (flèche) et contenu en formulaire."""

    basculee = QtCore.Signal(bool)

    def __init__(self, titre, repliee=False, parent=None):
        super().__init__(parent)
        lay = QtWidgets.QVBoxLayout(self)
        lay.setContentsMargins(0, 2, 0, 2)
        lay.setSpacing(2)
        self.bouton = QtWidgets.QToolButton()
        self.bouton.setText(titre)
        self.bouton.setCheckable(True)
        self.bouton.setChecked(not repliee)
        self.bouton.setToolButtonStyle(QtCore.Qt.ToolButtonTextBesideIcon)
        self.bouton.setArrowType(QtCore.Qt.DownArrow if not repliee else QtCore.Qt.RightArrow)
        self.bouton.setAutoRaise(True)
        self.bouton.setStyleSheet("QToolButton { font-weight: bold; border: none; }")
        self.bouton.setSizePolicy(QtWidgets.QSizePolicy.Expanding, QtWidgets.QSizePolicy.Fixed)
        self.corps = QtWidgets.QWidget()
        self.form = QtWidgets.QFormLayout(self.corps)
        self.form.setContentsMargins(14, 0, 0, 4)
        self.form.setFieldGrowthPolicy(QtWidgets.QFormLayout.AllNonFixedFieldsGrow)
        self.corps.setVisible(not repliee)
        lay.addWidget(self.bouton)
        lay.addWidget(self.corps)
        self.bouton.toggled.connect(self._basculer)

    def _basculer(self, ouverte):
        self.bouton.setArrowType(QtCore.Qt.DownArrow if ouverte else QtCore.Qt.RightArrow)
        self.corps.setVisible(ouverte)
        self.basculee.emit(ouverte)


class EditeurProprietes(QtWidgets.QWidget):
    modifie = QtCore.Signal(object, str)  # objet, nom du champ

    def __init__(self, parent=None):
        super().__init__(parent)
        self.lay = QtWidgets.QVBoxLayout(self)
        self.lay.setContentsMargins(4, 4, 4, 4)
        self.lay.setSpacing(2)
        self.objet = None
        self.widgets = {}
        self.libelles = {}
        self.mixtes = {}
        self._ouvertes = {}  # (classe, section) -> bool, mémorisé entre deux sélections
        self._inserts = []  # widgets externes placés dans une section (jamais détruits ici)
        self.sections = {}  # titre -> Section affichée
        self.lab_note = self.lab_resume = None

    def vider(self):
        for w in self._inserts:  # rendus à leur propriétaire avant la destruction des sections
            w.hide()
            w.setParent(None)
        self._inserts = []
        self.sections = {}
        self.lab_note = self.lab_resume = None
        while self.lay.count():
            it = self.lay.takeAt(0)
            if it.widget():
                it.widget().hide()
                it.widget().deleteLater()
        self.objet = None
        self.widgets = {}
        self.libelles = {}
        self.mixtes = {}

    def afficher(self, objet, titre="", choix=None, note="", masques=(), lecture_seule=(),
                 resume="", mixtes=None, inserts=None):
        """Construit le formulaire.

        inserts : {titre de section: widget} ajouté sous les champs de la section (le widget
        appartient à l'appelant : il est détaché, pas détruit, à la reconstruction).
        choix : {champ: [valeurs]} pour des listes déroulantes dynamiques ;
        masques : champs à cacher ; lecture_seule : champs calculés ;
        note : alerte (en orange, en haut) ; resume : texte d'information repliable.
        """
        self.vider()
        self.objet = objet
        if objet is None:
            vide = QtWidgets.QLabel("Sélectionnez un élément dans la liste\n"
                                    "ou cliquez sur la vue de dessus.")
            vide.setForegroundRole(QtGui.QPalette.PlaceholderText)
            vide.setAlignment(QtCore.Qt.AlignCenter)
            self.lay.addWidget(vide)
            self.lay.addStretch(1)
            return
        choix = choix or {}
        self.mixtes = dict(mixtes or {})
        masques = set(masques)
        lecture_seule = set(lecture_seule)
        if titre:
            t = QtWidgets.QLabel(titre)
            t.setStyleSheet("font-weight: bold; font-size: 14px; padding: 2px 0 4px 0;")
            self.lay.addWidget(t)
        if note:
            n = QtWidgets.QLabel(note)
            n.setWordWrap(True)
            n.setStyleSheet(theme.feuille_alerte())
            self.lay.addWidget(n)
            self.lab_note = n
        inserts = dict(inserts or {})

        par_nom = {f.name: f for f in fields(objet) if f.metadata.get("libelle")}
        cls = type(objet).__name__
        sections = SECTIONS.get(cls) or [("Propriétés", list(par_nom), False)]
        vus = set()
        for titre_s, noms, repliee in sections:
            noms = [n for n in noms if n in par_nom and n not in masques]
            vus.update(noms)
            if not noms:
                continue
            cle = (cls, titre_s)
            sec = Section(titre_s, not self._ouvertes.get(cle, not repliee))
            sec.basculee.connect(lambda o, c=cle: self._ouvertes.__setitem__(c, o))
            for nom in noms:
                self._ajouter(sec.form, objet, par_nom[nom], choix.get(nom), nom in lecture_seule)
            if titre_s in inserts:
                w = inserts.pop(titre_s)
                sec.form.addRow(w)
                w.show()
                self._inserts.append(w)
            self.sections[titre_s] = sec
            self.lay.addWidget(sec)
        # Champs non rangés (sécurité si le modèle évolue)
        reste = [n for n in par_nom if n not in vus and n not in masques]
        if reste:
            sec = Section("Autres")
            for nom in reste:
                self._ajouter(sec.form, objet, par_nom[nom], choix.get(nom), nom in lecture_seule)
            self.lay.addWidget(sec)
        if resume:
            sec = Section("Détails", not self._ouvertes.get((cls, "Détails"), False))
            sec.basculee.connect(lambda o, c=(cls, "Détails"): self._ouvertes.__setitem__(c, o))
            lab = QtWidgets.QLabel(resume)
            lab.setWordWrap(True)
            lab.setTextInteractionFlags(QtCore.Qt.TextSelectableByMouse)
            lab.setStyleSheet("font-size: 11px;")
            lab.setForegroundRole(QtGui.QPalette.PlaceholderText)
            sec.form.addRow(lab)
            self.lay.addWidget(sec)
            self.lab_resume = lab
        self.lay.addStretch(1)

    def deplier(self, titre):
        sec = self.sections.get(titre)
        if sec is not None:
            sec.bouton.setChecked(True)
        return sec

    def rafraichir(self, noms):
        """Relit dans l'objet la valeur des champs `noms` sans reconstruire le formulaire
        (champs mixtes laissés tels quels)."""
        for nom in noms:
            w = self.widgets.get(nom)
            if w is None or nom in self.mixtes or self.objet is None:
                continue
            val = getattr(self.objet, nom)
            w.blockSignals(True)
            if isinstance(w, QtWidgets.QCheckBox):
                w.setChecked(bool(val))
            elif isinstance(w, QtWidgets.QComboBox):
                w.setCurrentText(str(val))
            elif isinstance(w, (QtWidgets.QSpinBox, QtWidgets.QDoubleSpinBox)):
                w.setValue(val)
            elif isinstance(w, QtWidgets.QLineEdit):
                w.setText("; ".join(f"{x:g}" for x in val) if isinstance(val, list) else str(val))
            w.blockSignals(False)

    def maj_textes(self, note=None, resume=None):
        """Met à jour l'alerte et les détails affichés (s'ils existent)."""
        if note is not None and self.lab_note is not None:
            self.lab_note.setText(note)
            self.lab_note.setVisible(bool(note))
        if resume is not None and self.lab_resume is not None:
            self.lab_resume.setText(resume)

    def _ajouter(self, form, objet, f, choix, lecture_seule):
        meta = f.metadata
        mixte = f.name in self.mixtes
        w = self._widget(objet, f, meta, choix, mixte)
        self.widgets[f.name] = w
        aide = meta.get("aide", "")
        if mixte:
            aide = f"Valeurs différentes : {self.mixtes[f.name]}\nUne nouvelle valeur " \
                   "s'applique à tous les éléments sélectionnés." + (f"\n{aide}" if aide else "")
        if lecture_seule:
            w.setEnabled(False)
            aide = (aide + "\n" if aide else "") + "Valeur calculée (lecture seule)."
        if aide:
            w.setToolTip(aide)
        if isinstance(w, QtWidgets.QCheckBox):
            if mixte:
                w.setText("≠ " + meta["libelle"])
                w.setStyleSheet(f"color: {theme.couleur('mixte')};")
            self.libelles[f.name] = w
            form.addRow(w)
        else:
            lab = QtWidgets.QLabel(("≠ " if mixte else "") + meta["libelle"])
            if mixte:
                lab.setStyleSheet(f"color: {theme.couleur('mixte')};")
            lab.setToolTip(aide)
            self.libelles[f.name] = lab
            form.addRow(lab, w)

    def uniformiser(self, nom):
        """Le champ vient d'être écrit sur tous les éléments : il n'est plus mixte."""
        if self.mixtes.pop(nom, None) is None:
            return
        lab = self.libelles.get(nom)
        if lab is not None:
            lab.setText(lab.text().removeprefix("≠ "))
            lab.setStyleSheet("")
        w = self.widgets.get(nom)
        if isinstance(w, QtWidgets.QComboBox) and w.itemText(0) == MIXTE:
            w.blockSignals(True)
            w.removeItem(0)
            w.blockSignals(False)
        if isinstance(w, QtWidgets.QLineEdit):
            w.setPlaceholderText("")

    def _emettre(self, nom):
        self.modifie.emit(self.objet, nom)

    def _widget(self, objet, f, meta, choix, mixte=False):
        val = getattr(objet, f.name)
        t = _type(objet, f)
        nom = f.name
        if t is bool:
            w = QtWidgets.QCheckBox(meta["libelle"])
            w.setChecked(bool(val))
            w.toggled.connect(lambda v, n=nom: (setattr(objet, n, bool(v)), self._emettre(n)))
            return w
        if choix is not None or meta.get("choix"):
            w = QtWidgets.QComboBox()
            liste = list(choix if choix is not None else meta["choix"])
            if val not in liste and not mixte:
                liste.insert(0, val)
            w.addItems([str(x) for x in liste])
            if mixte:
                w.insertItem(0, MIXTE)
                w.setCurrentIndex(0)
            else:
                w.setCurrentText(str(val))

            def choisi(v, n=nom):
                if v != MIXTE:
                    setattr(objet, n, v)
                    self._emettre(n)
            w.currentTextChanged.connect(choisi)
            return w
        if t is int:
            w = QtWidgets.QSpinBox()
            w.setRange(int(meta["mini"] if meta["mini"] is not None else -10 ** 6),
                       int(meta["maxi"] if meta["maxi"] is not None else 10 ** 6))
            w.setValue(int(val))
            w.setKeyboardTracking(False)
            w.valueChanged.connect(lambda v, n=nom: (setattr(objet, n, int(v)), self._emettre(n)))
            return w
        if t is float:
            w = QtWidgets.QDoubleSpinBox()
            w.setDecimals(meta.get("decimales", 2))
            w.setRange(meta["mini"] if meta["mini"] is not None else -1e9,
                       meta["maxi"] if meta["maxi"] is not None else 1e9)
            if meta.get("pas"):
                w.setSingleStep(meta["pas"])
            w.setSuffix(meta.get("unite", ""))
            w.setValue(float(val))
            w.setKeyboardTracking(False)
            w.valueChanged.connect(lambda v, n=nom: (setattr(objet, n, float(v)), self._emettre(n)))
            return w
        if t is list or typing.get_origin(t) is list:
            w = QtWidgets.QLineEdit("" if mixte else "; ".join(f"{x:g}" for x in val))
            w.setPlaceholderText(MIXTE + " : saisir pour tous" if mixte else meta.get("aide", ""))

            def valider(w=w, n=nom):
                if n in self.mixtes and not w.text().strip():
                    return  # champ mixte laissé vide : rien n'est écrit
                try:
                    v = [float(x.replace(",", ".")) for x in w.text().split(";") if x.strip()]
                except ValueError:
                    w.setStyleSheet(f"background: {theme.couleur('champ_erreur')};")
                    return
                w.setStyleSheet("")
                setattr(objet, n, v)
                self._emettre(n)
            w.editingFinished.connect(valider)
            return w
        w = QtWidgets.QLineEdit(str(val))
        w.editingFinished.connect(lambda w=w, n=nom: (setattr(objet, n, w.text()), self._emettre(n)))
        return w
