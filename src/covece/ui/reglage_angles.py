"""Réglage manuel des angles d'un ou plusieurs line arrays, avec aperçu instantané.

Le panneau est placé dans la section « Angles » de l'éditeur de gauche quand un line
array (ou un groupe de line arrays) est sélectionné ; il suit donc la sélection.

Un curseur par angle, calé sur les crans permis du modèle (et l'angle flybar → module 1
s'il y a un flybar) ; le site est réglable en accroche libre, calculé à partir du poids
en accroche 1 point. Chaque changement est appliqué au projet (les vues se recalculent)
et la répartition le long du public est tracée aussitôt, bande par bande.

Sélection multiple (plusieurs line arrays dans l'arbre) : les curseurs montrent le line
array de référence (le dernier cliqué) ; un curseur déplacé écrit SA valeur sur tous les
line arrays du groupe, les autres angles restent propres à chacun. Un angle dont les
valeurs diffèrent est marqué « ≠ ».

L'aperçu utilise le même calcul que l'optimiseur : champ libre, chaque line array seul,
directivité générique. ESTIMATION non validée.
"""
from __future__ import annotations

import numpy as np
import pyqtgraph as pg
from PySide6 import QtCore, QtWidgets

from .. import calcul, modele, optimisation
from .dialogues import COULEURS_BANDES
from . import theme

PAS_SITE = 0.5  # degrés par cran du curseur de site
SITE_MIN, SITE_MAX = -15.0, 30.0


def _site_cran(v):
    return round(v / PAS_SITE) * PAS_SITE


class _Ligne:
    """Curseur à crans discrets + valeur affichée."""

    def __init__(self, grille, rang, libelle, valeurs, valeur, aide=""):
        self.libelle, self.aide = libelle, aide
        self.mixte = None
        self.valeurs = sorted(set(float(v) for v in valeurs) | {float(valeur)})
        self.lab = QtWidgets.QLabel(libelle)
        self.curseur = QtWidgets.QSlider(QtCore.Qt.Horizontal)
        self.curseur.setRange(0, len(self.valeurs) - 1)
        self.curseur.setPageStep(1)
        self.curseur.setTickPosition(QtWidgets.QSlider.TicksBelow)
        self.curseur.setTickInterval(1)
        self.curseur.setMinimumWidth(160)
        self.val = QtWidgets.QLabel()
        self.val.setMinimumWidth(52)
        self.val.setAlignment(QtCore.Qt.AlignRight | QtCore.Qt.AlignVCenter)
        grille.addWidget(self.lab, rang, 0)
        grille.addWidget(self.curseur, rang, 1)
        grille.addWidget(self.val, rang, 2)
        self.marquer(None)
        self.regler(valeur)

    def valeur(self):
        return self.valeurs[self.curseur.value()]

    def regler(self, v):
        v = float(v)
        if v not in self.valeurs:  # valeur hors crans : ajoutée pour ne rien perdre
            self.valeurs = sorted(set(self.valeurs) | {v})
            self.curseur.setRange(0, len(self.valeurs) - 1)
        self.curseur.blockSignals(True)
        self.curseur.setValue(self.valeurs.index(v))
        self.curseur.blockSignals(False)
        self.maj_texte()

    def marquer(self, mixte):
        """mixte : texte des valeurs différentes du groupe, ou None."""
        self.mixte = mixte
        self.lab.setText(("≠ " if mixte else "") + self.libelle)
        self.lab.setStyleSheet(f"color: {theme.couleur('mixte')};" if mixte else "")
        aide = self.aide
        if mixte:
            aide = (f"Valeurs différentes : {mixte}\nDéplacer le curseur écrit sa valeur sur "
                    "tous les line arrays sélectionnés.") + (f"\n{aide}" if aide else "")
        for w in (self.lab, self.curseur):
            w.setToolTip(aide)

    def maj_texte(self, hors_crans=False):
        self.val.setText(f"{self.valeur():g}°" + (" ⚠" if hors_crans else ""))


class ReglageAngles(QtWidgets.QWidget):
    def __init__(self, fenetre):
        super().__init__()
        self.setObjectName("reglage_angles")
        self.fen = fenetre
        self.la = None  # line array de référence (curseurs, courbes)
        self.scene = None
        self.groupe = []  # line arrays modifiés ensemble (≥ 2), sinon vide
        self.initiaux = {}  # id(line array) → (angles, angle flybar, site) pour « Rétablir »
        self._applique = False
        self.lignes = []
        self.ligne_flybar = None
        self.ligne_site = None
        self.structure = None

        lay = QtWidgets.QVBoxLayout(self)
        lay.setContentsMargins(0, 4, 0, 4)
        # liste des line arrays : interne (le panneau suit la sélection de l'arbre)
        self.choix = QtWidgets.QComboBox(self)
        self.choix.currentIndexChanged.connect(self._choisir)
        self.choix.hide()
        self.bandeau = QtWidgets.QLabel()
        self.bandeau.setWordWrap(True)
        theme.style(self.bandeau, theme.feuille_info)
        lay.addWidget(self.bandeau)
        self.jumeaux = QtWidgets.QCheckBox()
        self.jumeaux.setChecked(True)
        self.jumeaux.toggled.connect(lambda *_: self._appliquer())
        lay.addWidget(self.jumeaux)

        self.boite = QtWidgets.QWidget()
        self.grille = QtWidgets.QGridLayout(self.boite)
        self.grille.setContentsMargins(0, 4, 0, 4)
        self.grille.setColumnStretch(1, 1)
        lay.addWidget(self.boite)

        boutons = QtWidgets.QHBoxLayout()
        for texte, fn, aide in (
                ("Tout à 0°", self._tout_zero, "Line array droit (tous ceux du groupe)"),
                ("Rétablir", self._retablir, "Revenir au réglage d'avant (chacun le sien)"),
                ("Proposer…", self._proposer, "Optimiser la couverture du public")):
            b = QtWidgets.QPushButton(texte)
            b.setToolTip(aide)
            b.clicked.connect(fn)
            boutons.addWidget(b)
        self.bouton_proposer = b
        lay.addLayout(boutons)

        zone = QtWidgets.QHBoxLayout()
        zone.addWidget(QtWidgets.QLabel("Public de"))
        self.proche, self.loin = QtWidgets.QDoubleSpinBox(), QtWidgets.QDoubleSpinBox()
        for s in (self.proche, self.loin):
            s.setRange(0.5, 500)
            s.setSuffix(" m")
            s.setDecimals(1)
            s.setKeyboardTracking(False)
            s.valueChanged.connect(lambda *_: self.maj_apercu())
        zone.addWidget(self.proche)
        zone.addWidget(QtWidgets.QLabel("à"))
        zone.addWidget(self.loin)
        zone.addStretch(1)
        lay.addLayout(zone)

        self.plot = pg.PlotWidget()
        self.plot.setLabel("bottom", "Distance horizontale depuis l'accroche (m)")
        self.plot.setLabel("left", "Écart à la moyenne de la bande (dB)")
        self.plot.showGrid(True, True, 0.2)
        self.plot.setYRange(-9, 6)
        self.plot.setFixedHeight(210)
        self.plot.addLegend(offset=(-5, 5), labelTextSize="8pt")
        theme.styler_plot(self.plot)
        lay.addWidget(self.plot)
        self.info = QtWidgets.QLabel()
        self.info.setWordWrap(True)
        self.info.setTextInteractionFlags(QtCore.Qt.TextSelectableByMouse)
        lay.addWidget(self.info)
        self.hide()

    def showEvent(self, ev):
        """Placé dans l'éditeur (ou section dépliée) : reprend la sélection courante."""
        super().showEvent(ev)
        QtCore.QTimer.singleShot(0, self._reapparition)

    # --- Liste, choix et sélection de la fenêtre -----------------------------------------

    def _tous(self):
        return [(sc, la) for sc in self.fen.projet.scenes for la in sc.line_arrays]

    def _cibles(self):
        return self.groupe if self.groupe else ([self.la] if self.la is not None else [])

    def suivre(self, la, groupe=(), force=False):
        """Sélection changée dans la fenêtre. la None (sub, salle…) : on garde le line array
        affiché. groupe : line arrays sélectionnés (édités ensemble s'il y en a au moins 2).
        Panneau caché ou dans un onglet de fond : repris à la réapparition."""
        if la is None or not self.isVisible():
            return
        groupe = list(groupe) if len(groupe) > 1 else []
        if not force and la is self.la and \
                [id(x) for x in groupe] == [id(x) for x in self.groupe]:
            return
        self.groupe = groupe
        self.recharger(la)

    def _reapparition(self):
        if not self.isVisible():
            return
        la = self.fen.la_de_selection()
        if la is not None:
            self.suivre(la, self.fen.las_selectionnes(), force=True)
        else:
            self.synchroniser()

    def ouvrir(self, la=None):
        """Montre les curseurs dans l'éditeur : sélectionne `la` si besoin, déplie la
        section Angles et la fait défiler à l'écran."""
        if la is not None and not any(o is la for o in self.fen._objets_selectionnes()):
            self.fen.selectionner(la)
            QtWidgets.QApplication.processEvents()
        self.fen.dock_projet.show()
        if self.fen.editeur.deplier("Angles") is None:
            return
        QtWidgets.QApplication.processEvents()  # mise en page de la section dépliée
        sec = self.fen.editeur.sections["Angles"]
        self.fen.defile_editeur.verticalScrollBar().setValue(sec.y())
        if self.isVisible():
            self._reapparition()

    def recharger(self, la=None):
        tous = self._tous()
        cible = la if la is not None else self.la
        self.choix.blockSignals(True)
        self.choix.clear()
        multi = len(self.fen.projet.scenes) > 1
        for sc, x in tous:
            self.choix.addItem(f"{sc.nom} / {x.nom}" if multi else x.nom)
        i = next((k for k, (_, x) in enumerate(tous) if x is cible), 0)
        self.choix.setCurrentIndex(i if tous else -1)
        self.choix.blockSignals(False)
        self._choisir(self.choix.currentIndex())

    def _choisir(self, i):
        tous = self._tous()
        if not 0 <= i < len(tous):
            self.la = self.scene = None
            self.groupe = []
            self._construire()
            return
        sc, la = tous[i]
        if not any(x is la for x in self.groupe):
            self.groupe = []
        if la is not self.la:
            d = calcul.vers_salle(sc, la.x, la.y, la.z)
            self.proche.blockSignals(True)
            self.loin.blockSignals(True)
            self.proche.setValue(round(max(2.0, sc.plateau_avant - la.y + 2.0), 1))
            self.loin.setValue(round(max(10.0, self.fen.projet.salle.profondeur - d[1] - 1.0), 1))
            self.proche.blockSignals(False)
            self.loin.blockSignals(False)
        self.la, self.scene = la, sc
        for x in self._cibles():
            self.initiaux.setdefault(id(x), (list(x.angles), x.angle_flybar, x.site))
        self._construire()

    def _jumeaux(self):
        """Line arrays de la même scène, même modèle et même nombre de modules."""
        if self.la is None or self.groupe:
            return []
        return [x for x in self.scene.line_arrays if x is not self.la
                and x.modele == self.la.modele and x.modules == self.la.modules
                and x.flybar == self.la.flybar]

    # --- Construction des curseurs ------------------------------------------------------

    def _structure(self):
        if self.la is None:
            return None
        return tuple((id(x), x.modele, x.modules, x.flybar, x.accroche)
                     for x in [self.la] + self.groupe)

    def _un_point(self, x):
        return x.accroche == modele.ACCROCHES[1] and calcul.flybar_de(self.fen.cat, x) is not None

    def _construire(self):
        while self.grille.count():
            it = self.grille.takeAt(0)
            if it.widget():
                it.widget().hide()
                it.widget().deleteLater()
        self.lignes, self.ligne_flybar, self.ligne_site = [], None, None
        self.structure = self._structure()
        la = self.la
        if la is None:
            self.jumeaux.hide()
            self.bandeau.hide()
            self.info.setText("Aucun line array dans le projet.")
            self.plot.clear()
            return
        cat = self.fen.cat
        m = calcul.modele_de(cat, la.modele, "module")
        self.permis = sorted(set(float(a) for a in (m.angles_permis or range(0, 11))))
        for x in self._cibles():
            x.ajuster_angles()
        rang = 0
        if calcul.flybar_de(cat, la) is not None:
            self.ligne_flybar = _Ligne(self.grille, rang, "Flybar → 1", self.permis,
                                       la.angle_flybar, "Goupille de la patte arrière du flybar")
            self.ligne_flybar.curseur.valueChanged.connect(
                lambda *_: self._modifie(("flybar",)))
            rang += 1
        for i, a in enumerate(la.angles):
            ligne = _Ligne(self.grille, rang, f"{i + 1} → {i + 2}", self.permis, a)
            ligne.curseur.valueChanged.connect(lambda *_, i=i: self._modifie(("angle", i)))
            self.lignes.append(ligne)
            rang += 1
        if self._un_point(la):
            self.site_calcule = QtWidgets.QLabel()
            self.site_calcule.setToolTip("Accroche 1 point : le site vient du poids "
                                         "(trou du pivot et angle flybar → 1)")
            self.grille.addWidget(QtWidgets.QLabel("Site (poids)"), rang, 0)
            self.grille.addWidget(self.site_calcule, rang, 1, 1, 2)
        else:
            sites = np.arange(SITE_MIN, SITE_MAX + 1e-9, PAS_SITE)
            self.ligne_site = _Ligne(self.grille, rang, "Site du module 1", sites,
                                     _site_cran(la.site), "Positif vers le bas")
            self.ligne_site.curseur.setTickInterval(int(5 / PAS_SITE))
            self.ligne_site.curseur.valueChanged.connect(lambda *_: self._modifie(("site",)))
        jum = self._jumeaux()
        self.jumeaux.setVisible(bool(jum))
        self.jumeaux.setText("Même réglage pour " + ", ".join(x.nom for x in jum))
        if self.groupe:
            self.bandeau.setText(
                f"<b>Modification groupée : {len(self.groupe)} line arrays</b> "
                f"({', '.join(x.nom for x in self.groupe)}). Les curseurs montrent "
                f"« {la.nom} » ; un curseur déplacé s'applique à tous, les autres angles "
                "restent propres à chacun.")
            self.bandeau.show()
        else:
            self.bandeau.hide()
        self.bouton_proposer.setEnabled(not self.groupe)
        self._marquer_mixtes()
        self._maj_textes()
        self.maj_apercu()

    def _valeurs(self, cle):
        """Valeurs de `cle` dans le groupe, pour les line arrays concernés."""
        cat = self.fen.cat
        if cle[0] == "angle":
            return [x.angles[cle[1]] for x in self.groupe if cle[1] < len(x.angles)]
        if cle[0] == "flybar":
            return [x.angle_flybar for x in self.groupe if calcul.flybar_de(cat, x) is not None]
        return [_site_cran(x.site) for x in self.groupe if not self._un_point(x)]

    def _ligne_de(self, cle):
        if cle[0] == "angle":
            return self.lignes[cle[1]] if cle[1] < len(self.lignes) else None
        return self.ligne_flybar if cle[0] == "flybar" else self.ligne_site

    def _marquer_mixtes(self):
        cles = [("angle", i) for i in range(len(self.lignes))] + [("flybar",), ("site",)]
        for cle in cles:
            ligne = self._ligne_de(cle)
            if ligne is None:
                continue
            vals = self._valeurs(cle) if self.groupe else []
            uniques = sorted(set(vals))
            ligne.marquer(" | ".join(f"{v:g}°" for v in uniques) if len(uniques) > 1 else None)

    def _maj_textes(self):
        p = set(self.permis)
        for ligne in self.lignes + ([self.ligne_flybar] if self.ligne_flybar else []):
            ligne.maj_texte(hors_crans=ligne.valeur() not in p)
        if self.ligne_site:
            self.ligne_site.maj_texte()

    # --- Application au projet ----------------------------------------------------------

    def _modifie(self, cle=None):
        self._maj_textes()
        self._appliquer(cle)

    def _ecrire(self, x, cle):
        """Écrit la valeur du curseur `cle` sur le line array x (si elle le concerne)."""
        ligne = self._ligne_de(cle)
        if ligne is None:
            return
        v = ligne.valeur()
        if cle[0] == "angle":
            if cle[1] < len(x.angles):
                x.angles = x.angles[:cle[1]] + [v] + x.angles[cle[1] + 1:]
        elif cle[0] == "flybar":
            if calcul.flybar_de(self.fen.cat, x) is not None:
                x.angle_flybar = v
        elif not self._un_point(x):
            x.site = v

    def _appliquer(self, cle=None):
        la = self.la
        if la is None or not self.lignes and self.ligne_flybar is None and self.ligne_site is None:
            return
        self._applique = True
        try:
            if self.groupe:
                # seul le curseur déplacé est écrit (cle None : tous les curseurs)
                cles = [cle] if cle else ([("angle", i) for i in range(len(self.lignes))]
                                          + [("flybar",), ("site",)])
                for x in self.groupe:
                    for c in cles:
                        self._ecrire(x, c)
                    self.fen._propriete_modifiee(x, "angles")
                for c in cles:
                    ligne = self._ligne_de(c)
                    if ligne is not None:
                        ligne.marquer(None)
            else:
                for x in [la] + (self._jumeaux() if self.jumeaux.isChecked() else []):
                    x.angles = [ligne.valeur() for ligne in self.lignes]
                    if self.ligne_flybar:
                        x.angle_flybar = self.ligne_flybar.valeur()
                    if self.ligne_site:
                        x.site = self.ligne_site.valeur()
                    self.fen._propriete_modifiee(x, "angles")
        finally:
            self._applique = False
        self.maj_apercu()

    def _tout_zero(self):
        for ligne in self.lignes:
            ligne.regler(0.0)
        if self.groupe:  # chaque line array, quel que soit son nombre de modules
            self._applique = True
            try:
                for x in self.groupe:
                    x.angles = [0.0] * len(x.angles)
                    self.fen._propriete_modifiee(x, "angles")
            finally:
                self._applique = False
            self._marquer_mixtes()
            self._maj_textes()
            self.maj_apercu()
        else:
            self._modifie()

    def _retablir(self):
        cibles = self._cibles() + self._jumeaux()
        if not cibles:
            return
        self._applique = True
        try:
            for x in cibles:
                if id(x) in self.initiaux:
                    angles, af, site = self.initiaux[id(x)]
                    x.angles, x.angle_flybar, x.site = list(angles), af, site
                    self.fen._propriete_modifiee(x, "angles")
        finally:
            self._applique = False
        self.synchroniser(force=True)

    def _proposer(self):
        self.fen.optimiser_couverture()

    def synchroniser(self, force=False):
        """Appelé quand le projet change ailleurs (éditeur, optimiseur, ouverture)."""
        if self._applique or not (self.isVisible() or force):
            return
        tous = [x for _, x in self._tous()]
        self.groupe = [x for x in self.groupe if any(x is y for y in tous)]
        if len(self.groupe) < 2:
            self.groupe = []
        if self.la is None or not any(x is self.la for x in tous) or \
                self.choix.count() != len(tous):
            self.recharger(self.la if any(x is self.la for x in tous) else None)
            return
        if self._structure() != self.structure:
            self._construire()
            return
        for ligne, a in zip(self.lignes, self.la.angles):
            ligne.regler(a)
        if self.ligne_flybar:
            self.ligne_flybar.regler(self.la.angle_flybar)
        if self.ligne_site:
            self.ligne_site.regler(_site_cran(self.la.site))
        self._marquer_mixtes()
        self._maj_textes()
        self.maj_apercu()

    # --- Aperçu -------------------------------------------------------------------------

    def _evaluer(self, x, obj, scene):
        """(site réel, rms, niveaux, évaluateur, état d'accroche, alerte) du line array x."""
        cat = self.fen.cat
        try:
            e = calcul.etat_accroche(x, cat)
            alerte = ""
        except ValueError as err:
            e, alerte = None, f"⚠ Accroche ({x.nom}) : {err}"
        site = e.site_module1 if e is not None else x.site
        ev = optimisation.Evaluateur(self.fen.projet, cat, x, obj, scene)
        _, rms, niv = ev.score(site, list(x.angles))
        return site, rms, niv, ev, e, alerte

    def maj_apercu(self):
        la = self.la
        self.plot.clear()
        if la is None:
            return
        if not 0 < self.proche.value() < self.loin.value():
            self.info.setText("⚠ Le public le plus proche doit être avant le plus loin.")
            return
        obj = optimisation.Objectif(self.proche.value(), self.loin.value())
        site, rms, niv, ev, e, alerte = self._evaluer(la, obj, self.scene)
        if e is not None and self._un_point(la) and self.ligne_site is None:
            self.site_calcule.setText(f"<b>{site:.1f}°</b>" + (f"  (trou « {e.trou} »)"
                                                              if e.trou else ""))
        ecart = niv - ev.cible[None, :]
        ecart -= ecart.mean(axis=1, keepdims=True)
        for k, b in enumerate(obj.bandes):
            c = theme.lisible(COULEURS_BANDES[k % len(COULEURS_BANDES)])
            self.plot.plot(ev.d, ecart[k], pen=pg.mkPen(c, width=2),
                           name=f"{b / 1000:g} kHz" if b >= 1000 else f"{b:g} Hz")
        for y in (-3, 3):
            self.plot.addItem(pg.InfiniteLine(pos=y, angle=0, pen=pg.mkPen(
                theme.grise(), width=1, style=QtCore.Qt.DashLine)))
        moyen = float(niv.mean())
        pour = f" ({la.nom})" if self.groupe else ""
        lignes = [f"<b>Écart au profil plat{pour} : {rms:.2f} dB RMS</b> (plus petit = plus "
                  f"régulier) ; niveau moyen {moyen:.1f} dB rel."]
        if e is not None:
            lignes.append(f"Site du module 1 : {site:.1f}° ; masse estimée {e.masse_kg:.0f} kg.")
            if e.charge_avant_kg is not None:
                pa, pr = e.repartition
                lignes.append(f"Répartition : avant {100 * pa:.0f} %, arrière {100 * pr:.0f} %.")
            lignes += ["⚠ " + a for a in e.avertissements]
        if alerte:
            lignes.append(alerte)
        if self.groupe:
            # chaque line array avec sa propre ligne d'écoute (même zone de distances)
            autres = []
            for x in self.groupe:
                if x is la:
                    continue
                sc = next(s for s in self.fen.projet.scenes
                          if any(y is x for y in s.line_arrays))
                s_x, r_x, _, _, e_x, a_x = self._evaluer(x, obj, sc)
                autres.append(f"{x.nom} {r_x:.2f} dB (site {s_x:.1f}°)")
                if a_x:
                    lignes.append(a_x)
                if e_x is not None:
                    lignes += [f"⚠ {x.nom} : {a}" for a in e_x.avertissements]
            lignes.append("Autres : " + " ; ".join(autres) + ".")
            if len({x.modele for x in self.groupe}) > 1:
                lignes.append("⚠ Modèles différents dans le groupe : crans du modèle de "
                              f"« {la.nom} » ; vérifiez ceux des autres.")
        for x in self._cibles():
            baisse = [f"{i + 2} → {i + 3}" for i in range(len(x.angles) - 1)
                      if x.angles[i + 1] < x.angles[i]]
            if baisse:
                lignes.append(f"Pas en J{' (' + x.nom + ')' if self.groupe else ''} : l'angle "
                              "diminue en descendant à " + ", ".join(baisse)
                              + " (le module 1 est en haut).")
        hors = [a for a in la.angles if a not in self.permis]
        if hors:
            lignes.append(f"⚠ Angles hors des crans du modèle : {hors}")
        lignes.append("<i>Champ libre, chaque line array seul, directivité générique : "
                      "estimation non validée. Angles et accroche à vérifier dans Composer.</i>")
        self.info.setText("<br>".join(lignes))
