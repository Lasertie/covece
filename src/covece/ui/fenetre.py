"""Fenêtre principale.

Organisation :
- à gauche, le panneau « Projet » : arbre (clic droit pour les actions) et propriétés ;
- en haut, deux barres : actions sur le projet, puis réglages de l'analyse ;
- au centre, les vues seulement (dessus, coupe, 3D, réponse, réflexions) ;
- les outils (angles et accroche, plans 3D, bibliothèque Composer) dans le menu Outils.
"""
from __future__ import annotations

import copy
import dataclasses
import traceback
from pathlib import Path

import numpy as np
from PySide6 import QtCore, QtGui, QtWidgets

from .. import AVERTISSEMENT, __version__, accroche, calcul, config, eq, modele
from .. import subs_rapides
from ..formats import composer, mesures, mvr
from ..physique import BANDES_TIERS
from . import theme
from .composer_panneau import PanneauComposer
from .dialogues import DialogueAngles, DialogueMVR, appliquer_mvr
from .plans import OutilPlans
from .proprietes import EditeurProprietes
from .egalisation import Egalisation
from .reglage_angles import ReglageAngles
from .carte import Carte
from .commun import (COUL_AUDITEUR, COUL_ENCEINTE, COUL_LA, COUL_MESURE, COUL_OBSTACLE, COUL_SUB,
                     PALETTE_INTERF, PALETTE_NIVEAU, ajuster_taille, assouplir, corps_defilant)
from .coupe import Coupe
from .reponse import Reponse
from .vue3d import Vue3D

SOURCES = [("la", "Line arrays"), ("ff", "Front fills"), ("sub", "Subs")]
MODES_F = {"Une fréquence": "unique", "Tiers d'octave": "tiers", "Octave": "octave",
           "Bande de fréquences": "bande"}
MAX_RECENTS = 8
RAYON_SELECTION = 1.2  # m : un clic sur la vue de dessus à moins de cette distance sélectionne
COUL_SCENE = (190, 140, 255)
# champs modifiables ensemble quand la sélection mélange plusieurs types
CHAMPS_COMMUNS = ("actif", "gain_db", "delai_ms", "inverse", "dephasage")
PLURIELS = {"Line array": "line arrays", "Sub": "subs", "Obstacle": "obstacles",
            "Enceinte": "enceintes",
            "Scène": "scènes", "Mesure": "mesures"}


def _contient(liste, obj):
    return any(x is obj for x in liste)


def _retirer(liste, obj):
    """Retire `obj` par identité (deux éléments identiques ne sont pas confondus)."""
    for i, x in enumerate(liste):
        if x is obj:
            del liste[i]
            return True
    return False


def _icone(couleur, forme="carre"):
    pm = QtGui.QPixmap(16, 16)
    pm.fill(QtCore.Qt.transparent)
    p = QtGui.QPainter(pm)
    p.setRenderHint(QtGui.QPainter.Antialiasing)
    p.setBrush(QtGui.QColor(*couleur))
    p.setPen(QtGui.QPen(QtGui.QColor(30, 30, 30), 1))
    if forme == "contour":
        p.setBrush(QtCore.Qt.NoBrush)
        p.setPen(QtGui.QPen(QtGui.QColor(*couleur), 2))
        p.drawRect(2, 3, 12, 10)
    elif forme == "plus":
        p.setPen(QtGui.QPen(QtGui.QColor(*couleur), 3))
        p.drawLine(8, 2, 8, 14)
        p.drawLine(2, 8, 14, 8)
    elif forme == "rond":
        p.drawEllipse(3, 3, 10, 10)
    elif forme == "colonne":
        for k in range(4):
            p.drawRect(5, 1 + 3.6 * k, 6, 3)
    elif forme == "triangle":
        p.drawPolygon(QtGui.QPolygonF([QtCore.QPointF(8, 2), QtCore.QPointF(14, 14),
                                       QtCore.QPointF(2, 14)]))
    else:
        p.drawRect(2, 2, 12, 12)
    p.end()
    return QtGui.QIcon(pm)


def _fmt_valeur(v):
    if isinstance(v, bool):
        return "oui" if v else "non"
    if isinstance(v, float):
        return f"{v:g}"
    if isinstance(v, list):
        return "; ".join(f"{x:g}" for x in v)
    return str(v)


class Segments(QtWidgets.QWidget):
    """Boutons exclusifs (interface proche d'un QComboBox : currentIndex, currentText)."""

    currentIndexChanged = QtCore.Signal(int)

    def __init__(self, libelles, parent=None):
        super().__init__(parent)
        lay = QtWidgets.QHBoxLayout(self)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.setSpacing(0)
        self.groupe = QtWidgets.QButtonGroup(self)
        self.groupe.setExclusive(True)
        for i, t in enumerate(libelles):
            b = QtWidgets.QToolButton()
            b.setText(t)
            b.setCheckable(True)
            b.setAutoRaise(False)
            self.groupe.addButton(b, i)
            lay.addWidget(b)
        self.groupe.button(0).setChecked(True)
        self.groupe.idToggled.connect(lambda i, on: on and self.currentIndexChanged.emit(i))

    def currentIndex(self):
        return self.groupe.checkedId()

    def setCurrentIndex(self, i):
        self.groupe.button(i).setChecked(True)

    def currentText(self):
        return self.groupe.checkedButton().text()


class ChoixSources(QtWidgets.QWidget):
    """Sources prises en compte : « Tout » ou toute combinaison de line arrays, front fills
    (et enceintes ponctuelles) et subs. Au moins une catégorie reste prise en compte.
    Affichage inversé (demande de l'utilisateur) : un bouton relâché = source prise en
    compte, enfoncé = source exclue ; « Tout » est relâché quand tout est pris en compte."""

    currentIndexChanged = QtCore.Signal(int)  # même nom que Segments : « a changé »

    def __init__(self, parent=None):
        super().__init__(parent)
        lay = QtWidgets.QHBoxLayout(self)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.setSpacing(0)
        self.tout = QtWidgets.QToolButton()
        self.tout.setText("Tout")
        self.tout.setCheckable(True)
        self.tout.setToolTip("Toutes les sources (relâché : toutes prises en compte)")
        self.tout.clicked.connect(lambda *_: self.choisir({c for c, _ in SOURCES}))
        lay.addWidget(self.tout)
        self.boutons = {}
        for cle, nom in SOURCES:
            b = QtWidgets.QToolButton()
            b.setText(nom)
            b.setCheckable(True)
            b.setToolTip(f"{nom} : relâché = pris en compte, enfoncé = exclu "
                         "(plusieurs choix possibles)")
            b.clicked.connect(lambda enfonce, c=cle: self._basculer(c, not enfonce))
            lay.addWidget(b)
            self.boutons[cle] = b
        self.choix = {c for c, _ in SOURCES}
        self._maj()

    def _basculer(self, cle, on):
        choix = (self.choix | {cle}) if on else (self.choix - {cle})
        self.choisir(choix or {cle})  # jamais vide : la dernière source reste prise

    def choisir(self, choix):
        choix = set(choix) & {c for c, _ in SOURCES}
        change = choix != self.choix
        self.choix = choix
        self._maj()
        if change:
            self.currentIndexChanged.emit(0)

    def _maj(self):
        for c, b in self.boutons.items():
            b.setChecked(c not in self.choix)
        self.tout.setChecked(len(self.choix) != len(SOURCES))

    def valeur(self):
        return "tout" if len(self.choix) == len(SOURCES) else frozenset(self.choix)

    def currentText(self):
        if len(self.choix) == len(SOURCES):
            return "Tout"
        return " + ".join(n for c, n in SOURCES if c in self.choix)


class _Signaux(QtCore.QObject):
    fini = QtCore.Signal(str, int, object)
    erreur = QtCore.Signal(str, int, str)


class _Annule:
    """Passé aux fonctions de calcul : appelé, dit si le calcul est périmé ; `partiel(res)`
    envoie un résultat intermédiaire (aperçu) à la fenêtre."""

    def __init__(self, tache):
        self.t = tache

    def __call__(self):
        return self.t.courante(self.t.nature) != self.t.gen

    def partiel(self, res):
        if not self():
            try:
                self.t.signaux.fini.emit(self.t.nature, self.t.gen, res)
            except RuntimeError:
                pass


class _Tache(QtCore.QRunnable):
    def __init__(self, nature, gen, fn, signaux, courante):
        super().__init__()
        self.nature, self.gen, self.fn, self.signaux, self.courante = nature, gen, fn, signaux, courante

    def run(self):
        try:
            res = self.fn(_Annule(self))
        except InterruptedError:
            return
        except Exception:
            res, erreur = None, traceback.format_exc()
        else:
            erreur = None
        try:
            if erreur:
                self.signaux.erreur.emit(self.nature, self.gen, erreur)
            else:
                self.signaux.fini.emit(self.nature, self.gen, res)
        except RuntimeError:
            pass  # fenêtre fermée pendant le calcul


class Fenetre(QtWidgets.QMainWindow):
    def __init__(self, projet=None, chemin=None):
        super().__init__()
        self.projet = projet or modele.projet_defaut()
        self.chemin = Path(chemin) if chemin else None
        self.modifie = False
        self.inst = None
        self.cat = calcul.catalogue()
        self.gens = {}
        self.objets = {}
        self.pool = QtCore.QThreadPool.globalInstance()
        self.signaux = _Signaux()
        self.signaux.fini.connect(self._resultat)
        self.signaux.erreur.connect(self._erreur_calcul)
        self.derniere_carte = None
        self._groupe = None  # objets modifiés ensemble (sélection multiple)
        self._proxy = None  # représentant affiché dans l'éditeur
        # rafraîchissements différés, regroupés (le widget émetteur ne doit pas être détruit
        # pendant son propre signal ; une modification groupée n'en demande qu'un)
        self.t_editeur = QtCore.QTimer(self, singleShot=True, interval=0)
        self.t_editeur.timeout.connect(self._selection)
        self.t_en_place = QtCore.QTimer(self, singleShot=True, interval=0)
        self.t_en_place.timeout.connect(self._maj_editeur_en_place)
        self.t_arbre = QtCore.QTimer(self, singleShot=True, interval=0)
        self.t_arbre.timeout.connect(lambda: self.reconstruire_arbre(self._objets_selectionnes()))

        self._construire_actions()
        theme.quand_change(self._theme_change, self)
        self._construire_panneau_projet()
        self._construire_centre()
        self._construire_composer()
        self._construire_barres()
        self.outil_plans = OutilPlans(self)
        self.reglage_angles = ReglageAngles(self)
        self.egalisation = Egalisation(self)
        # à droite, un seul panneau à la fois : ouvrir l'un remplace l'autre
        self.docks_droite = [self.egalisation, self.outil_plans.dock]
        for d in self.docks_droite:
            d.visibilityChanged.connect(lambda v, d=d: v and self._seul_a_droite(d))
        self._construire_menus()
        self._construire_etat()
        # les longs libellés vont à la ligne : la fenêtre tient dans un écran étroit
        assouplir(self)
        ajuster_taille(self, 1500, 920)
        self._restaurer_fenetre()
        self._ranger_docks()
        QtCore.QTimer.singleShot(0, self._elargir_projet_une_fois)

        self.minuterie = QtCore.QTimer(self, singleShot=True, interval=200)
        self.minuterie.timeout.connect(self.recalculer)

        dossier = self.projet.dossier_composer or config.lire().get("dossier_composer") \
            or (str(composer.detecter_dossier() or ""))
        if dossier:
            self.charger_composer(dossier, silencieux=True)
        else:
            self.panneau_composer.charger(None)
            self._maj_etat_composer()
        self._normaliser_accroches()
        self.reconstruire_arbre()
        self.maj_titre()
        if self.chemin:
            self._ajouter_recent(self.chemin)
        self.planifier()

    # --- Construction ----------------------------------------------------------------

    def _action(self, texte, fn, raccourci=None, icone=None, aide=""):
        a = QtGui.QAction(texte, self)
        a.triggered.connect(lambda *_: fn())
        if raccourci:
            a.setShortcut(QtGui.QKeySequence(raccourci))
        if icone is not None:
            a.setIcon(icone)
        if aide:
            a.setToolTip(aide)
            a.setStatusTip(aide)
        return a

    def _construire_actions(self):
        st = self.style()
        sp = QtWidgets.QStyle
        A = self._action
        self.a_nouveau = A("Nouveau", self.nouveau, QtGui.QKeySequence.New,
                           st.standardIcon(sp.SP_FileIcon), "Nouveau projet")
        self.a_ouvrir = A("Ouvrir…", self.ouvrir, QtGui.QKeySequence.Open,
                          st.standardIcon(sp.SP_DialogOpenButton), "Ouvrir un projet")
        self.a_enregistrer = A("Enregistrer", self.enregistrer, QtGui.QKeySequence.Save,
                               st.standardIcon(sp.SP_DialogSaveButton), "Enregistrer le projet")
        self.a_enregistrer_sous = A("Enregistrer sous…", self.enregistrer_sous,
                                    QtGui.QKeySequence.SaveAs)
        self.a_la = A("Line array", self.ajouter_la, "Ctrl+Shift+L", _icone(COUL_LA, "colonne"),
                      "Ajouter un line array à la scène courante")
        self.a_sub = A("Sub", self.ajouter_sub, "Ctrl+Shift+B", _icone(COUL_SUB),
                       "Ajouter un sub à la scène courante")
        self.a_enceinte = A("Enceinte (front fill, délai)", self.ajouter_enceinte, None,
                            _icone(COUL_ENCEINTE, "triangle"),
                            "Ajouter une enceinte ponctuelle à la scène courante")
        self.a_obstacle = A("Obstacle", self.ajouter_obstacle, "Ctrl+Shift+O",
                            _icone(COUL_OBSTACLE), "Ajouter un obstacle (régie, pilier, tour…)")
        self.a_scene = A("Scène (mode avancé)", self.ajouter_scene, None, _icone(COUL_SCENE),
                         "Ajouter une scène (festival) : activez d'abord le mode avancé "
                         "dans les réglages")
        self.menu_ajouter = QtWidgets.QMenu("Ajouter", self)
        self.menu_ajouter.setIcon(_icone((60, 170, 90), "plus"))
        for a in (self.a_la, self.a_sub, self.a_enceinte, self.a_obstacle, self.a_scene):
            self.menu_ajouter.addAction(a)
        self.menu_subs = QtWidgets.QMenu("Configuration des subs", self)
        self.menu_subs.setIcon(_icone(COUL_SUB))
        self.menu_subs.setToolTipsVisible(True)
        for cle, nom in subs_rapides.CONFIGS:
            a = self.menu_subs.addAction(nom)
            a.setToolTip("Remplace les subs de la scène courante (Annuler possible)")
            a.triggered.connect(lambda *_, c=cle: self.configurer_subs(c))
        self.menu_subs.addSeparator()
        self.menu_subs.addAction("Personnaliser…").triggered.connect(
            lambda *_: self.configurer_subs(None))
        self.menu_subs.addSeparator()
        self.a_annuler_subs = self.menu_subs.addAction("Annuler la dernière configuration")
        self.a_annuler_subs.triggered.connect(self.annuler_config_subs)
        self.a_annuler_subs.setEnabled(False)
        self._subs_avant = None
        self.a_dupliquer = A("Dupliquer", self.dupliquer, "Ctrl+D", None,
                             "Dupliquer l'élément sélectionné (un line array est copié en miroir)")
        self.a_supprimer = A("Supprimer", self.supprimer, QtGui.QKeySequence.Delete,
                             st.standardIcon(sp.SP_TrashIcon), "Supprimer l'élément sélectionné")
        self.a_actif = A("Actif", self.basculer_actif, "Ctrl+E", None,
                         "Activer ou désactiver l'élément (exclu du calcul et des vues)")
        self.a_actif.setCheckable(True)
        self.a_regler = A("Régler les angles", self.regler_angles, "Ctrl+J", None,
                          "Curseurs pour chaque angle, aperçu immédiat de la répartition "
                          "(double-clic sur un line array)")
        self.a_angles = A("Optimiser angles et accroche…", self.proposer_angles, "Ctrl+Shift+K", None,
                          "Chercher les angles et l'accroche qui donnent la répartition la "
                          "plus régulière (estimation non validée)")
        self.a_angles.setIconText("Optimiser les angles")
        # ni bouton ni menu (curseurs dans l'éditeur, « Proposer… ») : raccourcis seulement
        self.addAction(self.a_regler)
        self.addAction(self.a_angles)
        self.a_couverture = A("Optimiser la couverture…", self.optimiser_couverture, "Ctrl+K",
                              None, "Angles, azimut et hauteur de tous les line arrays ensemble "
                              "pour un niveau le plus égal possible sur la zone du public, "
                              "par octave (estimation non validée)")
        self.a_eq = A("Égalisation", self.ouvrir_egalisation, "Ctrl+Shift+E", None,
                      "Préréglages d'EQ de Composer par module et égaliseur paramétrique "
                      "(line array ou sub sélectionné)")
        self.a_plans = A("Plans de coupe 3D…", lambda: self.outil_plans.ouvrir(), "Ctrl+P", None,
                         "Plans horizontaux et verticaux, balayage animé dans la vue 3D")
        self.a_fiche = A("Exporter la fiche de réglage…", self.exporter_fiche, "Ctrl+Shift+P",
                         None, "Fiche PDF ou HTML à emporter : angles, flybar, site, trou ou "
                         "charges, préréglages par module, subs, délais, EQ, images")
        self.a_fiche.setIconText("Fiche")
        self.a_composer = A("Bibliothèque Composer…", self.montrer_composer, None, None,
                            "Données lues dans votre installation de Composer : modèles, "
                            "délais de subs, préréglages d'EQ")

    def _construire_panneau_projet(self):
        dock = self.dock_projet = QtWidgets.QDockWidget("Projet", self)
        dock.setObjectName("dock_projet")
        dock.setFeatures(QtWidgets.QDockWidget.DockWidgetMovable |
                         QtWidgets.QDockWidget.DockWidgetClosable)
        self.arbre = QtWidgets.QTreeWidget()
        self.arbre.setHeaderHidden(True)
        self.arbre.setIconSize(QtCore.QSize(16, 16))
        self.arbre.setContextMenuPolicy(QtCore.Qt.CustomContextMenu)
        self.arbre.customContextMenuRequested.connect(self._menu_contextuel)
        self.arbre.setSelectionMode(QtWidgets.QAbstractItemView.ExtendedSelection)
        self.arbre.itemSelectionChanged.connect(self._selection)
        self.arbre.itemDoubleClicked.connect(self._double_clic)
        # Suppr et Ctrl+D n'agissent que lorsque l'arbre a le focus (pas dans un champ de saisie)
        for a in (self.a_supprimer, self.a_dupliquer, self.a_actif):
            a.setShortcutContext(QtCore.Qt.WidgetWithChildrenShortcut)
            self.arbre.addAction(a)
        self.editeur = EditeurProprietes()
        self.editeur.modifie.connect(self._edition)
        defile = QtWidgets.QScrollArea()
        defile.setWidgetResizable(True)
        defile.setFrameShape(QtWidgets.QFrame.NoFrame)
        defile.setWidget(self.editeur)
        self.defile_editeur = defile
        sep = QtWidgets.QSplitter(QtCore.Qt.Vertical)
        sep.addWidget(self.arbre)
        sep.addWidget(defile)
        sep.setSizes([260, 560])
        dock.setWidget(sep)
        dock.setMinimumWidth(260)
        self.addDockWidget(QtCore.Qt.LeftDockWidgetArea, dock)

    def _construire_centre(self):
        self.onglets = QtWidgets.QTabWidget()
        self.onglets.setDocumentMode(True)
        self.carte = Carte()
        self.carte.clic.connect(self._clic_carte)
        self.carte.lecture.setText("Survolez la carte pour lire une valeur ; clic sur un élément : "
                                   "le sélectionner ; ailleurs : déplacer l'auditeur.")
        self.coupe = Coupe()
        self.coupe.choix.currentIndexChanged.connect(lambda *_: self.planifier())
        self.vue3d = Vue3D()
        self.reponse = Reponse()
        self.reponse.choix.currentIndexChanged.connect(lambda *_: self.maj_reponse())
        self.reponse.recaler.toggled.connect(lambda *_: self.maj_reponse())
        self.reponse.lissage.currentIndexChanged.connect(lambda *_: self.maj_reponse())
        self.reflexions = self._construire_reflexions()
        self.vues = [(self.carte, "Vue de dessus"), (self.coupe, "Coupe"), (self.vue3d, "3D"),
                     (self.reponse, "Réponse au point"), (self.reflexions, "Réflexions")]
        for w, nom in self.vues:
            self.onglets.addTab(w, nom)
        self.onglets.currentChanged.connect(lambda *_: self.planifier())
        self.setCentralWidget(self.onglets)

    def _construire_composer(self):
        self.panneau_composer = PanneauComposer()
        self.panneau_composer.dossier_choisi.connect(self.charger_composer)
        self.panneau_composer.creer_subs.connect(self.creer_subs_composer)
        d = self.dialogue_composer = QtWidgets.QDialog(self)
        d.setWindowTitle("Bibliothèque Composer (lecture seule)")
        lay, _ = corps_defilant(d)
        lay.addWidget(self.panneau_composer)
        assouplir(d)
        ajuster_taille(d, 1000, 700)

    def montrer_composer(self):
        self.dialogue_composer.show()
        self.dialogue_composer.raise_()
        self.dialogue_composer.activateWindow()

    def _construire_reflexions(self):
        w = QtWidgets.QWidget()
        lay = QtWidgets.QVBoxLayout(w)
        h = QtWidgets.QHBoxLayout()
        h.addWidget(QtWidgets.QLabel("Source : module central de"))
        self.refl_choix = QtWidgets.QComboBox()
        self.refl_choix.currentIndexChanged.connect(lambda *_: self.maj_reflexions())
        h.addWidget(self.refl_choix, 1)
        lay.addLayout(h)
        lay.addWidget(QtWidgets.QLabel("Trajets du premier ordre vers l'auditeur "
                                       "(réflexion spéculaire, absorption provisoire) :"))
        self.refl_table = QtWidgets.QTableWidget(0, 9)
        self.refl_table.setHorizontalHeaderLabels(
            ["Trajet", "Matériau", "Point d'impact (m)", "Incidence (°)", "Longueur (m)",
             "Retard / direct (ms)", "Niveau / direct à 125 Hz", "à 1 kHz / 4 kHz", "Obstacle"])
        self.refl_table.horizontalHeader().setSectionResizeMode(QtWidgets.QHeaderView.ResizeToContents)
        self.refl_table.setEditTriggers(QtWidgets.QAbstractItemView.NoEditTriggers)
        lay.addWidget(self.refl_table, 1)
        lay.addWidget(QtWidgets.QLabel(
            "Niveau derrière chaque line array (5 m derrière, sur le plateau) comparé à 5 m devant, "
            "champ libre. ESTIMATION : directivité arrière générique, non mesurée."))
        self.arriere_table = QtWidgets.QTableWidget(0, 9)
        self.arriere_table.setHorizontalHeaderLabels(
            ["Line array"] + [f"{f:g} Hz" for f in (63, 125, 250, 500, 1000, 2000, 4000, 8000)])
        self.arriere_table.horizontalHeader().setSectionResizeMode(QtWidgets.QHeaderView.Stretch)
        self.arriere_table.setEditTriggers(QtWidgets.QAbstractItemView.NoEditTriggers)
        lay.addWidget(self.arriere_table, 1)
        return w

    def _construire_barres(self):
        # Barre 1 : projet et outils
        b = self.barre_projet = self.addToolBar("Projet")
        b.setObjectName("barre_projet")
        b.setToolButtonStyle(QtCore.Qt.ToolButtonTextBesideIcon)
        b.setIconSize(QtCore.QSize(16, 16))
        for a in (self.a_nouveau, self.a_ouvrir, self.a_enregistrer, self.a_fiche):
            b.addAction(a)
        b.addSeparator()
        ajout = QtWidgets.QToolButton()
        ajout.setText("Ajouter")
        ajout.setIcon(self.menu_ajouter.icon())
        ajout.setToolButtonStyle(QtCore.Qt.ToolButtonTextBesideIcon)
        ajout.setPopupMode(QtWidgets.QToolButton.InstantPopup)
        ajout.setMenu(self.menu_ajouter)
        b.addWidget(ajout)
        b.addAction(self.a_dupliquer)
        b.addAction(self.a_supprimer)
        b.addSeparator()
        b.addAction(self.a_eq)
        b.addAction(self.a_plans)

        # Barre 2 : analyse
        b = self.barre_analyse = self.addToolBar("Analyse")
        b.setObjectName("barre_analyse")
        self.mode_f = QtWidgets.QComboBox()
        self.mode_f.addItems(list(MODES_F))
        self.mode_f.setCurrentText("Bande de fréquences")
        self.mode_f.setToolTip("Une fréquence : rapide, montre les interférences.\n"
                               "Tiers d'octave, octave : moyenne énergétique de la bande "
                               "centrée sur la fréquence choisie.\n"
                               "Bande de fréquences : moyenne énergétique de X à Y Hz "
                               "(par défaut sans le grave, où subs et têtes interfèrent).")
        self.freq = QtWidgets.QComboBox()
        self.freq.addItems([f"{f:g} Hz" for f in BANDES_TIERS])
        self.freq.setCurrentText("1000 Hz")
        self.bande = QtWidgets.QWidget()
        bl = QtWidgets.QHBoxLayout(self.bande)
        bl.setContentsMargins(0, 0, 0, 0)
        self.f_min, self.f_max = QtWidgets.QSpinBox(), QtWidgets.QSpinBox()
        for s, v, aide in ((self.f_min, 250, "Fréquences en dessous ignorées"),
                           (self.f_max, 16000, "Fréquences au-dessus ignorées")):
            s.setRange(20, 20000)
            s.setValue(v)
            s.setSuffix(" Hz")
            s.setSingleStep(10)
            s.setStepType(QtWidgets.QAbstractSpinBox.AdaptiveDecimalStepType)
            s.setKeyboardTracking(False)
            s.setToolTip(aide)
            s.valueChanged.connect(lambda *_: self.planifier())
        bl.addWidget(QtWidgets.QLabel("de"))
        bl.addWidget(self.f_min)
        bl.addWidget(QtWidgets.QLabel("à"))
        bl.addWidget(self.f_max)
        self.filtre = ChoixSources()
        self.affichage = Segments(["Niveau", "Régularité", "Interférences"])
        self.affichage.setToolTip("Niveau : dB relatifs.\nRégularité : écart au niveau médian "
                                  "de la zone du public (blanc = médiane, bleu = moins de son, "
                                  "rouge = plus).\nInterférences : écart à la somme "
                                  "énergétique (bleu = annulation, rouge = sommation).")
        b.addWidget(QtWidgets.QLabel(" Analyse "))
        b.addWidget(self.mode_f)
        self.action_freq = b.addWidget(self.freq)
        self.action_bande = b.addWidget(self.bande)
        b.addSeparator()
        b.addWidget(QtWidgets.QLabel(" Sources "))
        b.addWidget(self.filtre)
        b.addSeparator()
        b.addWidget(QtWidgets.QLabel(" Afficher "))
        b.addWidget(self.affichage)
        b.addSeparator()
        for w in (self.mode_f, self.freq, self.filtre, self.affichage):
            w.currentIndexChanged.connect(lambda *_: self.planifier())
        self.mode_f.currentIndexChanged.connect(self._maj_mode_f)
        self._maj_mode_f()

        # Échelle : bouton avec panneau déroulant
        self.auto = QtWidgets.QCheckBox("Automatique")
        self.auto.setChecked(True)
        self.n_min, self.n_max = QtWidgets.QDoubleSpinBox(), QtWidgets.QDoubleSpinBox()
        for s, v in ((self.n_min, -10), (self.n_max, 20)):
            s.setRange(-200, 200)
            s.setValue(v)
            s.setSuffix(" dB")
            s.setKeyboardTracking(False)
            s.valueChanged.connect(lambda *_: (self._maj_echelle(), self.planifier()))
        self.auto.toggled.connect(lambda *_: (self._maj_echelle(), self.planifier()))
        panneau = QtWidgets.QWidget()
        f = QtWidgets.QFormLayout(panneau)
        f.addRow(self.auto)
        f.addRow("Minimum", self.n_min)
        f.addRow("Maximum", self.n_max)
        menu = QtWidgets.QMenu(self)
        wa = QtWidgets.QWidgetAction(menu)
        wa.setDefaultWidget(panneau)
        menu.addAction(wa)
        self.bouton_echelle = QtWidgets.QToolButton()
        self.bouton_echelle.setPopupMode(QtWidgets.QToolButton.InstantPopup)
        self.bouton_echelle.setMenu(menu)
        self.bouton_echelle.setToolTip("Échelle de couleurs")
        b.addWidget(self.bouton_echelle)
        self._maj_echelle()

    def _maj_mode_f(self, *_):
        bande = MODES_F[self.mode_f.currentText()] == "bande"
        self.action_freq.setVisible(not bande)
        self.action_bande.setVisible(bande)

    def _maj_echelle(self):
        if self.auto.isChecked():
            t = "Échelle : auto"
        else:
            t = f"Échelle : {self.n_min.value():g} … {self.n_max.value():g} dB"
        self.n_min.setEnabled(not self.auto.isChecked())
        self.n_max.setEnabled(not self.auto.isChecked())
        self.bouton_echelle.setText(t)

    def _construire_menus(self):
        mb = self.menuBar()
        m = mb.addMenu("&Fichier")
        for a in (self.a_nouveau, self.a_ouvrir):
            m.addAction(a)
        self.menu_recents = m.addMenu("Projets récents")
        self.menu_recents.aboutToShow.connect(self._remplir_recents)
        m.addSeparator()
        m.addAction(self.a_enregistrer)
        m.addAction(self.a_enregistrer_sous)
        m.addSeparator()
        imp = m.addMenu("Importer")
        imp.addAction("Mesure (REW, Open Sound Meter, CSV)…").triggered.connect(self.importer_mesure)
        imp.addAction("Positions MVR (expérimental)…").triggered.connect(self.importer_mvr)
        m.addAction(self.a_fiche)
        m.addAction("Exporter la vue en image…").triggered.connect(self.exporter_image)
        m.addSeparator()
        m.addAction(self._action("Quitter", self.close, QtGui.QKeySequence.Quit))

        e = mb.addMenu("&Édition")
        e.addMenu(self.menu_ajouter)
        e.addMenu(self.menu_subs)
        e.addAction(self.a_dupliquer)
        e.addAction(self.a_supprimer)
        e.addAction(self.a_actif)
        e.addSeparator()
        sel = e.addMenu("Sélectionner tous les")
        for texte, cls, raccourci in (("Line arrays", modele.LineArray, "Ctrl+Shift+A"),
                                      ("Subs", modele.Sub, None),
                                      ("Enceintes", modele.Enceinte, None),
                                      ("Obstacles", modele.Obstacle, None)):
            a = sel.addAction(texte)
            a.triggered.connect(lambda *_, c=cls: self.selectionner_tous(c))
            if raccourci:
                a.setShortcut(QtGui.QKeySequence(raccourci))
        e.addSeparator()
        e.addAction("Salle…").triggered.connect(lambda: self.selectionner(self.projet.salle))
        e.addAction("Auditeur…").triggered.connect(lambda: self.selectionner(self.projet.auditeur))
        e.addAction("Réglages de calcul…").triggered.connect(
            lambda: self.selectionner(self.projet.reglages))

        v = self.menu_affichage = mb.addMenu("&Affichage")
        for k, (w, nom) in enumerate(self.vues):
            a = v.addAction(nom)
            a.setShortcut(QtGui.QKeySequence(f"Ctrl+{k + 1}"))
            a.triggered.connect(lambda *_, w=w: self.onglets.setCurrentWidget(w))
        v.addSeparator()
        v.addAction(self.dock_projet.toggleViewAction())
        self.dock_projet.toggleViewAction().setText("Panneau Projet")
        v.addAction(self.egalisation.toggleViewAction())
        v.addAction(self.barre_projet.toggleViewAction())
        v.addAction(self.barre_analyse.toggleViewAction())

        o = mb.addMenu("&Outils")
        o.addAction(self.a_couverture)
        o.addAction(self.a_eq)
        o.addAction(self.a_plans)
        o.addSeparator()
        o.addAction(self.a_composer)
        o.addAction("Dossier de Composer…").triggered.connect(self.panneau_composer._choisir)

        self.menu_aide = aide = mb.addMenu("Ai&de")
        aide.addAction(self._action("Prise en main", self.prise_en_main, QtGui.QKeySequence.HelpContents))
        aide.addAction("Limites du modèle").triggered.connect(self.limites)
        aide.addAction("À propos").triggered.connect(self.a_propos)

    def _construire_etat(self):
        etat = self.statusBar()
        av = QtWidgets.QLabel()

        def badge():  # couleurs du thème courant (clair ou sombre), recalculées à chaud
            av.setText('⚠ Non validé — aucune accroche certifiée. '
                       f'<a href="#" style="color:{theme.couleur("alerte_texte")};">Détails…</a>')
            av.setStyleSheet(theme.feuille_alerte("padding:2px 8px; border-radius:4px;"))
        badge()
        theme.quand_change(badge, av)
        av.setToolTip(AVERTISSEMENT)
        av.linkActivated.connect(lambda *_: self.limites())
        etat.addPermanentWidget(av)
        self.etat_composer = QtWidgets.QLabel()
        self.etat_composer.setForegroundRole(QtGui.QPalette.PlaceholderText)
        self.etat_composer.setSizePolicy(QtWidgets.QSizePolicy.Ignored,
                                         QtWidgets.QSizePolicy.Preferred)
        self.etat_composer.setMinimumWidth(60)  # texte coupé si la fenêtre est étroite
        self.etat_composer.setContentsMargins(12, 0, 0, 0)
        etat.addPermanentWidget(self.etat_composer)
        self.etat_regularite = QtWidgets.QLabel()
        self.etat_regularite.setStyleSheet("padding-left: 12px; font-weight: bold;")
        etat.addPermanentWidget(self.etat_regularite)
        self.etat_calcul = QtWidgets.QLabel()
        self.etat_calcul.setStyleSheet("padding-left: 12px;")
        etat.addPermanentWidget(self.etat_calcul)

    def _maj_etat_composer(self):
        if self.inst is None:
            self.etat_composer.setText("Composer : non trouvé (modèles génériques)")
        else:
            self.etat_composer.setText(f"Composer : {self.inst.dossier.name}")
            self.etat_composer.setToolTip(str(self.inst.dossier))

    def _restaurer_fenetre(self):
        c = config.lire()
        try:
            if c.get("geometrie"):
                self.restoreGeometry(QtCore.QByteArray.fromBase64(c["geometrie"].encode()))
            if c.get("etat_fenetre"):
                self.restoreState(QtCore.QByteArray.fromBase64(c["etat_fenetre"].encode()))
        except (TypeError, ValueError, AttributeError):
            pass

    def _ranger_docks(self):
        """Un seul panneau visible à droite (corrige aussi une disposition enregistrée par
        une version précédente)."""
        for d in self.docks_droite:
            if self.dockWidgetArea(d) != QtCore.Qt.RightDockWidgetArea and not d.isFloating():
                self.addDockWidget(QtCore.Qt.RightDockWidgetArea, d)
        visibles = [d for d in self.docks_droite if d.isVisible() and not d.isFloating()]
        for d in visibles[1:]:
            d.hide()

    def _elargir_projet_une_fois(self):
        """Panneau Projet élargi d'environ 1 cm par rapport à l'ancienne largeur par défaut,
        une seule fois (une largeur réglée ensuite à la main est gardée)."""
        if config.lire().get("projet_elargi") or self.dock_projet.isFloating() \
                or not self.dock_projet.isVisible():
            return
        cm = round(self.logicalDpiX() / 2.54)
        self.resizeDocks([self.dock_projet], [self.dock_projet.width() + cm],
                         QtCore.Qt.Horizontal)
        config.ecrire(projet_elargi=True)

    def _seul_a_droite(self, dock):
        if dock.isFloating():
            return
        for d in self.docks_droite:
            if d is not dock and not d.isFloating() and d.isVisible():
                d.hide()

    def _sauver_fenetre(self):
        config.ecrire(geometrie=bytes(self.saveGeometry().toBase64()).decode(),
                      etat_fenetre=bytes(self.saveState().toBase64()).decode())

    # --- Arbre du projet ---------------------------------------------------------------

    def reconstruire_arbre(self, selection=None):
        """selection : objet, liste d'objets ou None ; resélectionnés après reconstruction."""
        if selection is None:
            sel = []
        elif isinstance(selection, (list, tuple)):
            sel = list(selection)
        else:
            sel = [selection]

        def voulu(o):
            return _contient(sel, o)
        self.arbre.blockSignals(True)
        self.arbre.clear()
        self.objets = {}

        def item(parent, texte, obj, titre, icone=None):
            it = QtWidgets.QTreeWidgetItem(parent, [texte])
            self.objets[id(it)] = (obj, titre)
            it.setData(0, QtCore.Qt.UserRole, id(it))
            if icone is not None:
                it.setIcon(0, icone)
            if not getattr(obj, "actif", True):
                it.setForeground(0, QtGui.QBrush(theme.grise()))
                it.setText(0, texte + "  (inactif)")
            return it

        def groupe(texte):
            g = QtWidgets.QTreeWidgetItem(self.arbre, [texte])
            g.setFlags(QtCore.Qt.ItemIsEnabled)
            f = g.font(0)
            f.setBold(True)
            g.setFont(0, f)
            return g

        p = self.projet
        trouve = []
        ig = groupe("Lieu")
        for obj, texte, titre, ic in (
                (p.salle, f"Salle  ({p.salle.largeur:g} × {p.salle.profondeur:g} × "
                          f"{p.salle.hauteur:g} m)", "Salle", _icone((90, 150, 230), "contour")),
                (p.auditeur, "Auditeur", "Auditeur", _icone(COUL_AUDITEUR, "rond")),
                (p.zone_public, "Zone du public", "Zone du public",
                 _icone((120, 200, 120), "contour")),
                (p.reglages, "Réglages de calcul", "Réglages", _icone((150, 150, 150), "rond"))):
            it = item(ig, texte, obj, titre, ic)
            if voulu(obj):
                trouve.append(it)
        for o in p.obstacles:
            it = item(ig, o.nom, o, "Obstacle", _icone(COUL_OBSTACLE))
            if voulu(o):
                trouve.append(it)
        ig.setExpanded(True)
        for sc in p.scenes:
            isc = groupe(sc.nom if len(p.scenes) == 1 else f"Scène : {sc.nom}")
            # la scène elle-même est sélectionnable
            isc.setFlags(QtCore.Qt.ItemIsEnabled | QtCore.Qt.ItemIsSelectable)
            self.objets[id(isc)] = (sc, "Scène")
            isc.setData(0, QtCore.Qt.UserRole, id(isc))
            isc.setIcon(0, _icone(COUL_SCENE))
            if not sc.actif:
                isc.setForeground(0, QtGui.QBrush(theme.grise()))
            if voulu(sc):
                trouve.append(isc)
            for la in sc.line_arrays:
                it = item(isc, f"{la.nom}  ({la.modules} × {la.modele})", la, "Line array",
                          _icone(COUL_LA, "colonne"))
                if voulu(la):
                    trouve.append(it)
            for s in sc.subs:
                it = item(isc, f"{s.nom}  ({s.modele})", s, "Sub", _icone(COUL_SUB))
                if voulu(s):
                    trouve.append(it)
            for e in sc.enceintes:
                it = item(isc, f"{e.nom}  ({e.modele})", e, "Enceinte",
                          _icone(COUL_ENCEINTE, "triangle"))
                if voulu(e):
                    trouve.append(it)
            isc.setExpanded(True)
        if p.mesures:
            im = groupe("Mesures")
            for m in p.mesures:
                it = item(im, m.nom, m, "Mesure", _icone(COUL_MESURE, "triangle"))
                if voulu(m):
                    trouve.append(it)
            im.setExpanded(True)
        if trouve:
            self.arbre.setCurrentItem(trouve[0], 0, QtCore.QItemSelectionModel.NoUpdate)
            for it in trouve:
                it.setSelected(True)
        self.arbre.blockSignals(False)
        self.a_scene.setEnabled(p.reglages.mode_avance)
        self._maj_listes()
        self._selection()

    def selectionner(self, obj, ajouter=False):
        """Sélectionne `obj` ; ajouter=True : l'ajoute à la sélection ou l'en retire."""
        it = self._item_de(obj)
        if it is None:
            return
        if ajouter:
            it.setSelected(not it.isSelected())
        else:
            self.arbre.setCurrentItem(it)
        self.dock_projet.show()

    def selectionner_tous(self, classe):
        """Sélectionne tous les éléments d'un type (ex. tous les line arrays)."""
        items = [self._item_de(o) for o in self._tous_les(classe)]
        items = [it for it in items if it is not None]
        if not items:
            return
        self.arbre.blockSignals(True)
        self.arbre.clearSelection()
        self.arbre.setCurrentItem(items[0], 0, QtCore.QItemSelectionModel.NoUpdate)
        for it in items:
            it.setSelected(True)
        self.arbre.blockSignals(False)
        self._selection()
        self.dock_projet.show()

    def _tous_les(self, classe):
        p = self.projet
        if classe is modele.LineArray:
            return [la for sc in p.scenes for la in sc.line_arrays]
        if classe is modele.Sub:
            return [x for sc in p.scenes for x in sc.subs]
        if classe is modele.Enceinte:
            return [x for sc in p.scenes for x in sc.enceintes]
        if classe is modele.Obstacle:
            return list(p.obstacles)
        return []

    def _item_de(self, obj):
        for it in self.arbre.findItems("", QtCore.Qt.MatchContains | QtCore.Qt.MatchRecursive):
            o = self.objets.get(it.data(0, QtCore.Qt.UserRole))
            if o is not None and o[0] is obj:
                return it
        return None

    def _menu_contextuel(self, pos):
        it = self.arbre.itemAt(pos)
        if it is not None and it.data(0, QtCore.Qt.UserRole) in self.objets \
                and not it.isSelected():
            self.arbre.setCurrentItem(it)
        obj, _ = self._courant()
        m = QtWidgets.QMenu(self)
        n = len(self._objets_selectionnes())
        if n > 1:
            m.addSection(f"{n} éléments sélectionnés")
            for a in (self.a_actif, self.a_dupliquer, self.a_supprimer):
                m.addAction(a)
            m.exec(self.arbre.viewport().mapToGlobal(pos))
            return
        if isinstance(obj, modele.LineArray):
            m.addAction(self.a_eq)
            m.addSeparator()
        if isinstance(obj, (modele.Sub, modele.Enceinte)):
            m.addAction(self.a_eq)
            if isinstance(obj, modele.Sub):
                m.addMenu(self.menu_subs)
            m.addSeparator()
        if isinstance(obj, modele.Scene):
            m.addAction(self.a_la)
            m.addAction(self.a_sub)
            m.addAction(self.a_enceinte)
            m.addMenu(self.menu_subs)
            m.addSeparator()
        if isinstance(obj, (modele.LineArray, modele.Sub, modele.Enceinte, modele.Obstacle,
                            modele.Scene)):
            m.addAction(self.a_actif)
            m.addAction(self.a_dupliquer)
            m.addAction(self.a_supprimer)
        elif isinstance(obj, modele.Mesure):
            m.addAction(self.a_supprimer)
        else:
            m.addMenu(self.menu_ajouter)
        m.exec(self.arbre.viewport().mapToGlobal(pos))

    def _maj_listes(self):
        noms = [f"{lp.scene.nom} / {lp.la.nom}"
                for lp in calcul.placer_line_arrays(self.projet, self.cat)]
        for combo in (self.coupe.choix, self.refl_choix):
            i = combo.currentIndex()
            combo.blockSignals(True)
            combo.clear()
            combo.addItems(noms)
            combo.setCurrentIndex(min(max(i, 0), len(noms) - 1))
            combo.blockSignals(False)
        i = self.reponse.choix.currentIndex()
        self.reponse.choix.blockSignals(True)
        self.reponse.choix.clear()
        self.reponse.choix.addItem("Auditeur")
        self.reponse.choix.addItems([f"Mesure : {m.nom}" for m in self.projet.mesures])
        self.reponse.choix.setCurrentIndex(min(max(i, 0), self.reponse.choix.count() - 1))
        self.reponse.choix.blockSignals(False)

    def _courant(self):
        """Élément courant : le seul sélectionné, ou le dernier cliqué d'une sélection."""
        it = self.arbre.currentItem()
        if it is None or not it.isSelected():
            sel = self._selectionnes()
            return sel[-1] if sel else (None, None)
        return self.objets.get(it.data(0, QtCore.Qt.UserRole), (None, None))

    def _selectionnes(self):
        """[(objet, titre)] sélectionnés, dans l'ordre de l'arbre."""
        res = []
        it = QtWidgets.QTreeWidgetItemIterator(self.arbre, QtWidgets.QTreeWidgetItemIterator.Selected)
        while it.value():
            o = self.objets.get(it.value().data(0, QtCore.Qt.UserRole))
            if o is not None:
                res.append(o)
            it += 1
        return res

    def _objets_selectionnes(self):
        return [o for o, _ in self._selectionnes()]

    def _scene_de(self, obj):
        for sc in self.projet.scenes:
            if obj is sc or _contient(sc.line_arrays, obj) or _contient(sc.subs, obj) \
                    or _contient(sc.enceintes, obj):
                return sc
        return None

    def _scene_courante(self):
        obj, _ = self._courant()
        sc = self._scene_de(obj)
        return sc or (self.projet.scenes[0] if self.projet.scenes else None)

    def _maj_actions(self):
        obj, _ = self._courant()
        objs = self._objets_selectionnes() or ([obj] if obj is not None else [])
        types = (modele.LineArray, modele.Sub, modele.Enceinte, modele.Obstacle, modele.Scene)
        editables = bool(objs) and all(isinstance(o, types) for o in objs)
        scenes = [o for o in objs if isinstance(o, modele.Scene)]
        self.a_dupliquer.setEnabled(editables and (not scenes or self.projet.reglages.mode_avance))
        self.a_supprimer.setEnabled(bool(objs) and all(isinstance(o, types + (modele.Mesure,))
                                                       for o in objs)
                                    and len(self.projet.scenes) - len(scenes) >= 1)
        self.a_actif.setEnabled(editables)
        self.a_actif.blockSignals(True)
        self.a_actif.setChecked(editables and all(getattr(o, "actif", False) for o in objs))
        self.a_actif.blockSignals(False)
        self.a_angles.setEnabled(isinstance(obj, modele.LineArray) and len(objs) <= 1)
        self.egalisation.suivre(*self.element_eq())

    def _selection(self, *_):
        self.t_editeur.stop()
        sel = self._selectionnes()
        self._maj_actions()
        if len(sel) > 1:
            self._afficher_groupe(sel)
            return
        self._groupe = self._proxy = None
        obj, titre = sel[0] if sel else (None, None)
        if obj is None:
            self.editeur.afficher(None)
            return
        choix, note, resume, masques, ls = self._config_editeur(obj)
        if isinstance(obj, modele.LineArray):
            self._synchroniser_vues(obj)
        inserts = {"Angles": self.reglage_angles} if isinstance(obj, modele.LineArray) else None
        self.editeur.afficher(obj, titre, choix, note, masques=masques, lecture_seule=ls,
                              resume=resume, inserts=inserts)

    def _afficher_groupe(self, sel):
        """Éditeur commun : un champ modifié s'applique à tous, les autres ne bougent pas."""
        objs = [o for o, _ in sel]
        titres = [t for _, t in sel]
        n = len(objs)
        meme_type = len({type(o) for o in objs}) == 1
        proxy = copy.deepcopy(objs[0])
        noms = [f.name for f in dataclasses.fields(proxy) if f.metadata.get("libelle")]
        if meme_type:
            choix, _, _, masques, ls = self._config_editeur(objs[0])
            for o in objs[1:]:
                _, _, _, m2, l2 = self._config_editeur(o)
                masques |= m2
                ls |= l2
            masques.add("nom")
            titre = f"{n} {PLURIELS.get(titres[0], 'éléments')}"
        else:
            communs = [c for c in CHAMPS_COMMUNS if all(hasattr(o, c) for o in objs)]
            choix, ls = {}, set()
            masques = set(noms) - set(communs)
            titre = f"{n} éléments de types différents"
        if not set(noms) - masques:
            self._groupe = self._proxy = None
            self.editeur.afficher(proxy, titre, note="Aucun réglage commun à modifier ensemble.",
                                  masques=set(noms))
            return
        mixtes = {}
        for nom in [x for x in noms if x not in masques]:
            vals = [getattr(o, nom) for o in objs]
            if any(v != vals[0] for v in vals[1:]):
                uniques = []
                for v in vals:
                    if v not in uniques:
                        uniques.append(v)
                texte = " | ".join(_fmt_valeur(v) for v in uniques[:6])
                mixtes[nom] = texte + (" …" if len(uniques) > 6 else "")
        alertes = []
        if meme_type and isinstance(objs[0], modele.LineArray):
            if any(calcul.flybar_de(self.cat, o) is not None for o in objs):
                alertes.append("Accroche ESTIMÉE, non validée : aucune charge admissible "
                               "vérifiée. À contrôler dans Composer.")
            for o in objs:
                note, _ = self._note_line_array(o)
                alertes += [f"{o.nom} : {x.removeprefix('⚠ ')}" for x in note.split("\n")
                            if x.startswith("⚠")]
        resume = ("Modification groupée : chaque réglage modifié s'applique aux "
                  f"{n} éléments ; les autres gardent leur valeur propre. « ≠ » : valeurs "
                  "différentes (survolez pour les voir), jamais écrites sans action de votre part.\n"
                  "Éléments : " + ", ".join(getattr(o, "nom", "?") for o in objs))
        self._groupe, self._proxy = objs, proxy
        inserts = ({"Angles": self.reglage_angles}
                   if meme_type and isinstance(objs[0], modele.LineArray) else None)
        self.editeur.afficher(proxy, titre, choix, "\n".join(alertes), masques=masques,
                              lecture_seule=ls, resume=resume, mixtes=mixtes, inserts=inserts)

    def _maj_editeur_en_place(self):
        """Angles changés par les curseurs : l'éditeur relit les valeurs sans se reconstruire
        (une reconstruction couperait le curseur en cours de déplacement)."""
        noms = ["angles", "site", "angle_flybar"]
        obj = self.editeur.objet
        if obj is None:
            return
        if self._groupe is not None and obj is self._proxy:
            for nom in noms:
                vals = [getattr(o, nom) for o in self._groupe]
                if all(v == vals[0] for v in vals[1:]):
                    setattr(obj, nom, copy.deepcopy(vals[0]))
                    self.editeur.uniformiser(nom)
            self.editeur.rafraichir(noms)
            return
        self.editeur.rafraichir(noms)
        if isinstance(obj, modele.LineArray):
            _, note, resume, _, _ = self._config_editeur(obj)
            self.editeur.maj_textes(note, resume)

    def _edition(self, obj, nom):
        """Signal de l'éditeur : objet seul, ou représentant d'une sélection multiple."""
        if self._groupe is not None and obj is self._proxy:
            val = getattr(obj, nom)
            for o in self._groupe:
                setattr(o, nom, copy.deepcopy(val))
            self.editeur.uniformiser(nom)
            for o in self._groupe:
                self._propriete_modifiee(o, nom)
            self.statusBar().showMessage(
                f"« {self.editeur.libelles[nom].text() if nom in self.editeur.libelles else nom} »"
                f" appliqué à {len(self._groupe)} éléments.", 3000)
        else:
            self._propriete_modifiee(obj, nom)

    def _config_editeur(self, obj):
        """(choix, note, résumé, champs masqués, champs en lecture seule) pour `obj`."""
        choix, note, resume, masques, ls = {}, "", "", set(), set()
        if isinstance(obj, modele.LineArray):
            choix["modele"] = [n for n, m in self.cat.items() if m.type == "module"]
            choix["flybar"] = [modele.AUCUN_FLYBAR] + calcul.flybars_compatibles(self.cat, obj.modele)
            fb = calcul.flybar_de(self.cat, obj)
            choix["trou"] = [accroche.TROU_NIVEAU] + ([t for t, _ in fb.trous] if fb else [])
            choix["accroche"] = calcul.accroches_possibles(self.cat, obj)
            note, resume = self._note_line_array(obj)
            un_point = obj.accroche == modele.ACCROCHES[1]
            if fb is None:
                masques |= {"accroche", "trou", "angle_flybar", "jeu_prises"}
            else:
                if not un_point:
                    masques.add("trou")
                if un_point or len(fb.prises) < 2:
                    masques.add("jeu_prises")
                if un_point:
                    ls.add("site")
        elif isinstance(obj, modele.Sub):
            choix["modele"] = [n for n, m in self.cat.items() if m.type == "sub"]
            resume = (f"Modèle : {calcul.modele_de(self.cat, obj.modele, 'sub').origine}.\n"
                      "x, y, z : centre du caisson ; le centre acoustique est au milieu de la "
                      "face avant.\nCardioïde, end-fire, arc : combinez position, orientation "
                      "(azimut 180 = retourné), délai et polarité de chaque caisson.")
        elif isinstance(obj, modele.ZonePublic):
            if obj.auto:  # valeurs calculées affichées ; reprises si l'on passe en manuel
                obj.x_min, obj.x_max, obj.y_min, obj.y_max = (
                    round(v, 2) for v in calcul.zone_public(self.projet))
                ls |= {"x_min", "x_max", "y_min", "y_max"}
            resume = ("Rectangle pointillé vert sur la vue de dessus, cube vert en arêtes "
                      "dans la vue 3D. Sert à l'indicateur de "
                      "régularité (barre d'état), à l'affichage « Régularité » et à "
                      "Outils → Optimiser la couverture.")
        elif isinstance(obj, modele.Enceinte):
            choix["modele"] = [n for n, m in self.cat.items() if m.type == "enceinte"]
            m = calcul.modele_de(self.cat, obj.modele, "enceinte")
            resume = (f"Modèle : {m.origine}.\nCouverture : {m.couverture_h:g}° × "
                      f"{m.couverture_v:g}° (-6 dB) au-dessus de {m.f_controle:g} Hz.\n"
                      "x, y, z : centre acoustique, repère de la scène. Filtrée comme les "
                      "têtes (passe-haut du croisement). Pour un front fill : délai pour "
                      "s'aligner sur les line arrays au premier rang.")
        elif isinstance(obj, modele.Obstacle):
            resume = ("Boîte opaque : elle masque le son direct et les réflexions du premier ordre "
                      "(diffraction estimée par la formule de Maekawa). Pas de réflexion sur "
                      "l'obstacle. Points à l'intérieur : non affichés.")
        elif isinstance(obj, modele.Salle):
            note = "Coefficients d'absorption PROVISOIRES (ordres de grandeur, non sourcés)."
            if not obj.avec_gradins and not self.projet.reglages.mode_avance:
                masques |= {"gradin_pente", "gradin_debut", "gradin_materiau"}
            if obj.avec_gradins:
                haut = float(obj.z_sol(obj.profondeur))
                if haut + self.projet.auditeur.oreille > obj.hauteur:
                    note += (f"\n⚠ Les gradins montent à {haut:.1f} m au fond : les oreilles du "
                             "dernier rang dépassent le plafond.")
            resume = "" if not obj.avec_gradins else ("Gradins : rampe pleine de « début » jusqu'au mur du fond, sur toute la "
                      "largeur. Elle porte le public, réfléchit le son (surface « Gradins ») et "
                      "cache le bas des murs. Marches non modélisées ; réflexions d'ordre ≥ 2 "
                      "calculées comme sur un sol plat (approximation).")
        elif isinstance(obj, modele.Scene):
            if not self.projet.reglages.mode_avance:
                masques |= {"x0", "y0", "rotation"}
            resume = ("x, y des line arrays et des subs : repère de la scène (x vers la droite "
                      "vue du public, y vers le public, origine au centre du nez de scène).")
        return choix, note, resume, masques, ls

    def _double_clic(self, item, _col):
        obj = self.objets.get(item.data(0, QtCore.Qt.UserRole), (None, None))[0]
        if isinstance(obj, modele.LineArray):
            self.reglage_angles.ouvrir(obj)

    def la_de_selection(self):
        """Line array que suit le panneau des angles : l'élément courant s'il en est un,
        sinon le premier line array de la scène sélectionnée ; None sinon."""
        obj, _ = self._courant()
        if isinstance(obj, modele.LineArray):
            return obj
        if isinstance(obj, modele.Scene) and obj.line_arrays:
            return obj.line_arrays[0]
        return None

    def element_eq(self):
        """(élément courant si line array ou sub, éléments sélectionnés de ce type)."""
        obj, _ = self._courant()
        if not isinstance(obj, (modele.LineArray, modele.Sub, modele.Enceinte)):
            return None, []
        return obj, [o for o in self._objets_selectionnes() if type(o) is type(obj)]

    def ouvrir_egalisation(self):
        self.egalisation.ouvrir()

    def las_selectionnes(self):
        """Line arrays sélectionnés (ordre de l'arbre)."""
        return [o for o in self._objets_selectionnes() if isinstance(o, modele.LineArray)]

    def regler_angles(self):
        if self.la_de_selection() is not None:
            self.reglage_angles.ouvrir()  # sélection courante, groupe compris
        else:
            self.reglage_angles.ouvrir(
                next((la for sc in self.projet.scenes for la in sc.line_arrays), None))

    def _synchroniser_vues(self, la):
        """La coupe et les réflexions suivent le line array sélectionné."""
        for i, lp in enumerate(calcul.placer_line_arrays(self.projet, self.cat)):
            if lp.la is la:
                for combo in (self.coupe.choix, self.refl_choix):
                    if combo.currentIndex() != i and i < combo.count():
                        combo.setCurrentIndex(i)
                return

    def _note_line_array(self, la):
        """Renvoie (alertes, détails) pour l'éditeur."""
        m = calcul.modele_de(self.cat, la.modele, "module")
        details = [f"Modèle : {m.origine}.",
                   f"Angles permis : {', '.join(f'{a:g}' for a in m.angles_permis) or '—'} °."]
        sc = self._scene_de(la)
        if sc is not None:
            dist, presets = calcul.presets_eq(self.inst, self.projet, self.cat, sc, la)
            if presets:
                codes = [eq.lisible(p.code) or "?" for p in presets]
                details.append(f"Potards d'EQ, préréglages Composer (haut → bas, portée "
                               f"{dist:.0f} m, non validé) : {', '.join(codes)}.")
        if la.eq and la.eq_active:
            details.append("Égaliseur : " + " ; ".join(eq.resume(la.eq)) + ".")
        alertes = []
        permis = set(m.angles_permis)
        hors = [a for a in la.angles if permis and a not in permis]
        if hors:
            alertes.append(f"⚠ Angles hors de la liste du modèle : {hors}")
        fb = calcul.flybar_de(self.cat, la)
        if fb is not None and permis and la.angle_flybar not in permis:
            alertes.append(f"⚠ Angle flybar → module 1 ({la.angle_flybar:g}°) hors des crans "
                           "du modèle")
        try:
            e = calcul.etat_accroche(la, self.cat)
        except ValueError as err:
            alertes.append(f"⚠ Accroche : {err}")
            return "\n".join(alertes), "\n".join(details)
        if e is None:
            details.append("Masse du module inconnue : répartition du poids non calculée.")
            return "\n".join(alertes), "\n".join(details)
        lignes = accroche.resume(e)
        alertes += [x for x in lignes if x.startswith("⚠")]
        alertes.insert(0, "Accroche ESTIMÉE, non validée : aucune charge admissible vérifiée. "
                          "À contrôler dans Composer.")
        details.append("")
        details += [x for x in lignes if not x.startswith("⚠")]
        return "\n".join(alertes), "\n".join(details)

    def _propriete_modifiee(self, obj, nom):
        if isinstance(obj, modele.LineArray):
            if nom == "modele":
                compat = calcul.flybars_compatibles(self.cat, obj.modele)
                if obj.flybar not in compat:
                    obj.flybar = calcul.flybar_par_defaut(self.cat, obj.modele)
                    obj.trou = accroche.TROU_NIVEAU
            if nom == "flybar":
                obj.trou = accroche.TROU_NIVEAU
            if obj.accroche not in calcul.accroches_possibles(self.cat, obj):
                obj.accroche = modele.ACCROCHES[1]
            if obj.accroche == modele.ACCROCHES[1]:
                try:
                    e = calcul.etat_accroche(obj, self.cat)
                except ValueError:
                    e = None
                if e is not None and e.trou:
                    obj.site = round(e.site_module1, 2)
            if nom in ("modules", "modele", "angles", "flybar", "accroche", "trou", "jeu_prises",
                       "angle_flybar", "site"):
                obj.ajuster_angles()
                if self.reglage_angles._applique and nom == "angles":
                    self.t_en_place.start()  # curseurs : pas de reconstruction
                else:
                    self.t_editeur.start()  # choix et alertes dépendent de ces champs
        if isinstance(obj, modele.ZonePublic) and nom == "auto":
            self.t_editeur.start()  # champs en lecture seule ou non
        if isinstance(obj, modele.Salle) and nom.startswith("gradin"):
            self.t_editeur.start()  # alerte de hauteur à jour
        if isinstance(obj, modele.Reglages) and nom == "mode_avance":
            self.t_editeur.start()
        if nom in ("nom", "modele", "modules", "actif", "mode_avance", "largeur", "profondeur",
                   "hauteur") or isinstance(obj, modele.Mesure):
            self.t_arbre.start()  # garde la sélection courante (simple ou multiple)
        self.marquer_modifie()

    def marquer_modifie(self):
        self.modifie = True
        self.maj_titre()
        self.planifier()
        self.reglage_angles.synchroniser()
        self.egalisation.synchroniser()

    def maj_titre(self):
        nom = self.chemin.name if self.chemin else "Sans titre"
        self.setWindowTitle(f"{'• ' if self.modifie else ''}{nom} — COVECE {__version__}")

    # --- Édition --------------------------------------------------------------------------

    def ajouter_la(self):
        sc = self._scene_courante()
        if sc is None:
            return
        la = modele.LineArray(nom=f"LA {len(sc.line_arrays) + 1}", x=0.0, y=sc.plateau_avant - 0.5)
        sc.line_arrays.append(la)
        self._normaliser_accroches()
        self.reconstruire_arbre(la)
        self.marquer_modifie()

    def ajouter_sub(self):
        sc = self._scene_courante()
        if sc is None:
            return
        s = modele.Sub(nom=f"Sub {len(sc.subs) + 1}", y=sc.plateau_avant + 0.4)
        sc.subs.append(s)
        self.reconstruire_arbre(s)
        self.marquer_modifie()

    def ajouter_enceinte(self):
        sc = self._scene_courante()
        if sc is None:
            return
        e = modele.Enceinte(nom=f"Front fill {len(sc.enceintes) + 1}",
                            y=sc.plateau_avant - 0.3, z=round(sc.plateau_hauteur + 0.2, 2))
        sc.enceintes.append(e)
        self.reconstruire_arbre(e)
        self.marquer_modifie()

    def ajouter_obstacle(self):
        a = self.projet.auditeur
        o = modele.Obstacle(nom=f"Obstacle {len(self.projet.obstacles) + 1}", x=a.x, y=a.y + 3)
        self.projet.obstacles.append(o)
        self.reconstruire_arbre(o)
        self.marquer_modifie()

    def ajouter_scene(self):
        if not self.projet.reglages.mode_avance:
            return
        sc = modele.Scene(nom=f"Scène {len(self.projet.scenes) + 1}",
                          x0=self.projet.salle.largeur / 4)
        self.projet.scenes.append(sc)
        self.reconstruire_arbre(sc)
        self.marquer_modifie()

    def dupliquer(self):
        nouveaux = [n for n in (self._dupliquer_un(o) for o in self._objets_selectionnes())
                    if n is not None]
        if nouveaux:
            self.reconstruire_arbre(nouveaux)
            self.marquer_modifie()

    def _dupliquer_un(self, obj):
        sc = self._scene_de(obj)
        if isinstance(obj, modele.LineArray):
            n = copy.deepcopy(obj)
            n.nom += " (copie)"
            n.x = -obj.x if obj.x else obj.x + 2
            sc.line_arrays.append(n)
        elif isinstance(obj, modele.Sub):
            n = copy.deepcopy(obj)
            n.nom += " (copie)"
            n.x += 1
            sc.subs.append(n)
        elif isinstance(obj, modele.Enceinte):
            n = copy.deepcopy(obj)
            n.nom += " (copie)"
            n.x = -obj.x if obj.x else obj.x + 1  # miroir, comme un line array
            sc.enceintes.append(n)
        elif isinstance(obj, modele.Obstacle):
            n = copy.deepcopy(obj)
            n.nom += " (copie)"
            n.x += obj.largeur + 1
            self.projet.obstacles.append(n)
        elif isinstance(obj, modele.Scene) and self.projet.reglages.mode_avance:
            n = copy.deepcopy(obj)
            n.nom += " (copie)"
            n.x0 += 10
            self.projet.scenes.append(n)
        else:
            return None
        return n

    def supprimer(self):
        sel = self._selectionnes()
        if not sel or not self.a_supprimer.isEnabled():
            return
        scenes = [o for o, _ in sel if isinstance(o, modele.Scene)]
        if len(sel) > 1 or scenes:
            noms = ", ".join(f"« {getattr(o, 'nom', '')} »" for o, _ in sel[:8])
            r = QtWidgets.QMessageBox.question(
                self, "Supprimer", f"Supprimer {len(sel)} élément(s) : {noms}"
                + (" …" if len(sel) > 8 else "")
                + (" ?\nLes scènes sont supprimées avec tout leur contenu." if scenes else " ?"))
            if r != QtWidgets.QMessageBox.Yes:
                return
        p = self.projet
        for obj, _ in sel:
            for sc in p.scenes:
                _retirer(sc.line_arrays, obj) or _retirer(sc.subs, obj) \
                    or _retirer(sc.enceintes, obj)
            if isinstance(obj, modele.Scene) and len(p.scenes) > 1:
                _retirer(p.scenes, obj)
            _retirer(p.mesures, obj) or _retirer(p.obstacles, obj)
        self.reconstruire_arbre()
        self.marquer_modifie()
        obj, titre = sel[0]
        self.statusBar().showMessage(
            f"{titre} « {getattr(obj, 'nom', '')} » supprimé." if len(sel) == 1
            else f"{len(sel)} éléments supprimés.", 5000)

    def basculer_actif(self):
        objs = [o for o in self._objets_selectionnes() if hasattr(o, "actif")]
        if not objs:
            return
        etat = not all(o.actif for o in objs)  # tous actifs → tous inactifs, sinon tous actifs
        for o in objs:
            o.actif = etat
        self.reconstruire_arbre(objs)
        self.marquer_modifie()

    def proposer_angles(self):
        obj, _ = self._courant()
        if not isinstance(obj, modele.LineArray):
            las = [la for sc in self.projet.scenes for la in sc.line_arrays]
            if len(las) == 1:
                obj = las[0]
                self.selectionner(obj)
            else:
                QtWidgets.QMessageBox.information(self, "Angles et accroche",
                                                  "Sélectionnez d'abord un line array.")
                return
        sc = self._scene_courante()
        d = DialogueAngles(self, obj, sc)
        if d.exec() == QtWidgets.QDialog.Accepted:
            obj.ajuster_angles()
            self.reconstruire_arbre(obj)
            self.marquer_modifie()

    def optimiser_couverture(self):
        if not any(la.actif for sc in self.projet.scenes if sc.actif for la in sc.line_arrays):
            QtWidgets.QMessageBox.information(self, "Couverture", "Aucun line array actif.")
            return
        from .dialogue_couverture import DialogueCouverture
        DialogueCouverture(self).exec()

    def configurer_subs(self, config=None):
        """Remplace les subs de la scène courante par une configuration type. config :
        clé de subs_rapides.CONFIGS (appliquée d'un clic, réglages déduits des subs actuels)
        ou None (dialogue)."""
        sc = self._scene_courante()
        if sc is None:
            return
        if config is None:
            from .dialogue_subs import DialogueSubs
            d = DialogueSubs(self, sc)
            if d.exec() != QtWidgets.QDialog.Accepted:
                return
            res, config = d.resultat(), d.params().config
        else:
            p = subs_rapides.un_clic(sc, config)
            if config == "cardio":  # délai de la table de Composer s'il y en a une
                from .dialogue_subs import table_composer
                opts = subs_rapides.options_composer(table_composer(self.inst, p.modele),
                                                     "cardio")
                for k, v in (opts[0][1] if opts else {}).items():
                    setattr(p, k, v)
            m = calcul.modele_de(self.cat, p.modele, "sub")
            res = subs_rapides.construire(p, m, calcul.celerite(self.projet))
        if sc.subs:  # le réglage commun (gain, EQ, rejet) du premier sub est conservé
            ref = sc.subs[0]
            for s in res.subs:
                s.gain_db, s.eq_active, s.rejet_arriere_db = (s.gain_db + ref.gain_db,
                                                              ref.eq_active,
                                                              ref.rejet_arriere_db)
                s.eq = copy.deepcopy(ref.eq)
        self._subs_avant = (sc, sc.subs)
        sc.subs = res.subs
        self.a_annuler_subs.setEnabled(True)
        self.reconstruire_arbre(res.subs[0] if res.subs else sc)
        self.marquer_modifie()
        nom = subs_rapides.NOMS[config]
        self.statusBar().showMessage(
            f"Subs de « {sc.nom} » : {nom}, {len(res.subs)} caissons (non validé). "
            + " ".join(res.notes), 20000)

    def annuler_config_subs(self):
        if self._subs_avant is None:
            return
        sc, subs = self._subs_avant
        self._subs_avant = None
        self.a_annuler_subs.setEnabled(False)
        if not any(sc is x for x in self.projet.scenes):
            return
        sc.subs = subs
        self.reconstruire_arbre(subs[0] if subs else sc)
        self.marquer_modifie()
        self.statusBar().showMessage("Configuration des subs annulée.", 5000)

    def creer_subs_composer(self, ligne, modele_sub):
        sc = self._scene_courante()
        if sc is None:
            return
        rep = QtWidgets.QMessageBox.question(
            self, "Créer des subs",
            "Les colonnes de la table de Composer ne sont pas documentées. Interprétation "
            "utilisée :\n• « ln » : subs alignés en largeur ; l'écart est l'espace entre caissons "
            "(entraxe = largeur + écart) ; un délai par sub ;\n"
            "• « ef » : subs en colonne vers le public ; l'écart est l'entraxe ; délai constant "
            "entre rangées.\n\nÀ vérifier dans Composer. "
            "Les subs existants de la scène seront remplacés. Continuer ?")
        if rep != QtWidgets.QMessageBox.Yes:
            return
        nom = modele_sub if modele_sub in self.cat else "Sub générique"
        try:
            subs = calcul.subs_depuis_ligne(ligne, nom, 0.0, sc.plateau_avant + 0.5,
                                            largeur=self.cat[nom].largeur)
        except ValueError as e:
            QtWidgets.QMessageBox.warning(self, "Créer des subs", str(e))
            return
        sc.subs = subs
        self.reconstruire_arbre(subs[0])
        self.marquer_modifie()

    def _objet_proche(self, x, y):
        """Line array, sub ou obstacle le plus proche du point cliqué (vue de dessus)."""
        p = np.array([x, y])
        candidats = []
        for lp in calcul.placer_line_arrays(self.projet, self.cat):
            candidats.append((np.linalg.norm(lp.point_accroche[:2] - p), lp.la))
        for sc in self.projet.scenes:
            for s in sc.subs:
                candidats.append((np.linalg.norm(calcul.vers_salle(sc, s.x, s.y)[:2] - p), s))
            for e in sc.enceintes:
                candidats.append((np.linalg.norm(calcul.vers_salle(sc, e.x, e.y)[:2] - p), e))
        for o in self.projet.obstacles:
            t = np.radians(o.rotation)
            d = p - np.array([o.x, o.y])
            u = abs(d[0] * np.cos(t) + d[1] * np.sin(t)) - o.largeur / 2
            v = abs(-d[0] * np.sin(t) + d[1] * np.cos(t)) - o.profondeur / 2
            candidats.append((max(u, v, 0.0), o))
        candidats = [c for c in candidats if c[0] <= RAYON_SELECTION]
        return min(candidats, key=lambda c: c[0])[1] if candidats else None

    def _clic_carte(self, x, y):
        obj = self._objet_proche(x, y)
        if obj is not None:
            mods = QtWidgets.QApplication.keyboardModifiers()
            self.selectionner(obj, ajouter=bool(mods & (QtCore.Qt.ControlModifier
                                                        | QtCore.Qt.ShiftModifier)))
            return
        s = self.projet.salle
        if -s.largeur / 2 <= x <= s.largeur / 2 and 0 <= y <= s.profondeur:
            self.projet.auditeur.x, self.projet.auditeur.y = round(x, 2), round(y, 2)
            obj, _ = self._courant()
            if obj is self.projet.auditeur:
                self._selection()
            self.marquer_modifie()

    # --- Composer ----------------------------------------------------------------------------

    def charger_composer(self, dossier, silencieux=False):
        try:
            inst = composer.Installation(dossier)
            cat = calcul.catalogue(inst)
        except (OSError, composer.ErreurFormat) as e:
            if not silencieux:
                QtWidgets.QMessageBox.warning(self, "Composer", f"Lecture impossible :\n{e}")
            self.panneau_composer.charger(None)
            self._maj_etat_composer()
            return
        self.inst, self.cat = inst, cat
        self.projet.dossier_composer = str(inst.dossier)
        config.ecrire(dossier_composer=str(inst.dossier))
        self.panneau_composer.charger(inst)
        self._maj_etat_composer()
        if not silencieux:
            if self._normaliser_accroches():
                self.maj_titre()
            self.reconstruire_arbre()
            self.planifier()

    # --- Calcul --------------------------------------------------------------------------------

    def _theme_change(self):
        """Thème du système changé (clair ↔ sombre) : textes grisés de l'arbre, éditeur
        (alertes, champs « ≠ ») et courbes recalculés avec les nouvelles couleurs."""
        self.t_arbre.start()
        self.t_editeur.start()
        self.reglage_angles.synchroniser()
        self.planifier()

    def planifier(self):
        self.minuterie.start()

    def _parametres(self):
        mode = MODES_F[self.mode_f.currentText()]
        f = ((self.f_min.value(), self.f_max.value()) if mode == "bande"
             else float(self.freq.currentText().split()[0]))
        return mode, f, self.filtre.valeur(), \
            self.affichage.currentText() == "Interférences"

    def _ecart_public(self):
        return self.affichage.currentText() == "Régularité"

    def _lancer(self, nature, fn):
        self.gens[nature] = self.gens.get(nature, 0) + 1
        gen = self.gens[nature]
        self.pool.start(_Tache(nature, gen, fn, self.signaux, lambda n: self.gens.get(n)))
        self.etat_calcul.setText("Calcul des plans…" if nature == "plans" else "Calcul…")

    def recalculer(self):
        projet = copy.deepcopy(self.projet)
        cat = self.cat
        mode, f, filtre, interf = self._parametres()
        freqs = calcul.frequences(mode, f)
        onglet = self.onglets.currentWidget()
        self.carte.afficher_scene(projet, cat)

        ecart = self._ecart_public()

        def carte(annule):
            x, y, pts = calcul.grille_dessus(projet)
            r = calcul.calculer(projet, cat, pts, freqs, filtre, annule=annule)
            masque_obs = calcul.dans_obstacles(projet, pts)
            niveau = r.niveau_db().reshape(len(y), len(x))
            niveau[masque_obs] = np.nan
            stats = calcul.regularite(niveau, calcul.masque_zone(projet, x, y))
            if interf:
                v = r.interferences_db().reshape(len(y), len(x))
                v[masque_obs] = np.nan
            elif ecart and stats is not None:
                v = niveau - stats["mediane"]
            else:
                v = niveau
            return x, y, v, pts[..., 2], stats

        if onglet in (self.carte, self.vue3d):
            self._lancer("carte", carte)
        if onglet is self.coupe:
            las = calcul.placer_line_arrays(projet, cat)
            i = self.coupe.choix.currentIndex()
            if 0 <= i < len(las):
                lp = las[i]

                def coupe(annule):
                    s, z, pts = calcul.grille_coupe(projet, lp)
                    r = calcul.calculer(projet, cat, pts, freqs, filtre, annule=annule)
                    v = r.interferences_db() if interf else r.niveau_db()
                    v = v.reshape(len(z), len(s))
                    v[calcul.dans_obstacles(projet, pts)] = np.nan  # obstacles, gradins
                    return s, z, v, projet, lp
                self._lancer("coupe", coupe)
        if onglet is self.vue3d and self.derniere_carte is None:
            self.vue3d.afficher(projet, cat)
        if onglet is self.vue3d and self.outil_plans.ouvert:
            self._lancer("plans", self.outil_plans.fonction_calcul(projet, cat, freqs, filtre, interf))
        if onglet is self.reponse:
            self.maj_reponse()
        if onglet is self.reflexions:
            self.maj_reflexions()

    def _niveaux(self, v, interf):
        if not self.auto.isChecked():
            return self.n_min.value(), self.n_max.value()
        if interf:
            return -12.0, 12.0  # symétrique : blanc = sommation énergétique
        fini = v[np.isfinite(v)]
        if fini.size == 0:
            return 0.0, 1.0
        haut = float(np.percentile(fini, 99.5))
        return haut - 30, haut

    def _resultat(self, nature, gen, res):
        if self.gens.get(nature) != gen:
            return
        self.etat_calcul.setText("")
        _, _, _, interf = self._parametres()
        palette = PALETTE_INTERF if interf else PALETTE_NIVEAU
        unite = "dB (interf.)" if interf else "dB rel."
        if nature == "carte":
            x, y, v, z, stats = res
            self._maj_regularite(stats)
            if self._ecart_public() and not interf:
                palette, unite = PALETTE_INTERF, "dB / médiane du public"
                niv = (-9.0, 9.0) if self.auto.isChecked() else self._niveaux(v, False)
            else:
                niv = self._niveaux(v, interf)
            self.carte.afficher_valeurs(x, y, v, niv, palette, unite)
            self.derniere_carte = (x, y, v, z)
            if self.onglets.currentWidget() is self.vue3d:
                self.vue3d.afficher(self.projet, self.cat, (x, y, v, z + 0.02), palette, niv)
        elif nature == "coupe":
            s, z, v, projet, lp = res
            self.coupe.afficher(s, z, v, self._niveaux(v, interf), palette, unite, projet, lp)
        elif nature == "plans":
            niv = self._niveaux(res["valeurs"], interf) if res is not None else (0.0, 1.0)
            self.outil_plans.recevoir(res, palette, niv)

    def _maj_regularite(self, stats):
        if stats is None:
            self.etat_regularite.setText("")
            return
        mode, f, _, _ = self._parametres()
        bande = (f"{f[0]:g}–{f[1]:g} Hz" if mode == "bande"
                 else f"{self.mode_f.currentText().lower()} {f:g} Hz")
        self.etat_regularite.setText("Public : écart " + f"{stats['ecart']:.1f}".replace(".", ",") + " dB")
        self.etat_regularite.setToolTip(
            f"Régularité sur la zone du public ({bande}) : 80 % des places entre "
            f"{stats['p10']:.1f} et {stats['p90']:.1f} dB rel. (écart P10–P90 "
            f"{stats['ecart']:.1f} dB ; plus petit = plus régulier).\nSimulation non "
            "validée ; affichage « Régularité » pour voir où.")

    def _erreur_calcul(self, nature, gen, texte):
        self.etat_calcul.setText(f"Erreur de calcul ({nature})")
        QtWidgets.QMessageBox.critical(self, "Erreur de calcul", texte[-3000:])

    def maj_reponse(self):
        p, cat = self.projet, self.cat
        i = self.reponse.choix.currentIndex()
        mes = p.mesures[i - 1] if i >= 1 and i - 1 < len(p.mesures) else None
        point = np.array([mes.x, mes.y, mes.z]) if mes else calcul.point_auditeur(p)
        freqs = calcul.frequences_reponse(par_octave=48)
        fraction = [0, 24, 12, 6, 3][self.reponse.lissage.currentIndex()]

        def lisse(f, v):
            return mesures.lisser(f, v, fraction)
        courbes, info = [], f"Point : x = {point[0]:.1f} m, y = {point[1]:.1f} m, z = {point[2]:.1f} m. "
        f, tot = calcul.reponse(p, cat, point, freqs)
        tot = lisse(f, tot)
        courbes.append(("Total", f, tot, (255, 255, 255), None))
        parties = [("Line arrays", {"la"}, (120, 200, 255)), ("Subs", {"sub"}, COUL_SUB)]
        if any(e.actif for sc in p.scenes if sc.actif for e in sc.enceintes):
            parties.insert(1, ("Front fills", {"ff"}, COUL_ENCEINTE))
        for nom, filtre, coul in parties:
            _, v = calcul.reponse(p, cat, point, freqs, filtre)
            courbes.append((nom, f, lisse(f, v), coul, QtCore.Qt.DashLine))
        if mes:
            try:
                m = mesures.lire_mesure(mes.fichier)
                dec = 0.0
                if self.reponse.recaler.isChecked():
                    dec, _ = mesures.recaler(f, tot, mesures.Mesure(
                        m.freqs, lisse(m.freqs, m.niveau_db), None, None, m.source))
                    info += f"Mesure recalée de {-dec:+.1f} dB (médiane des écarts 100 Hz – 10 kHz). "
                courbes.append((f"Mesure : {mes.nom}", m.freqs, lisse(m.freqs, m.niveau_db) - dec,
                                (80, 255, 120), None))
            except (OSError, mesures.ErreurMesure) as e:
                info += f"Mesure illisible : {e}. "
        if fraction:
            info += f"Lissage 1/{fraction} d'octave (énergétique). "
        info += "Simulation : estimation non validée (directivité générique, réflexions spéculaires)."
        self.reponse.afficher(courbes, info)

    def maj_reflexions(self):
        p, cat = self.projet, self.cat
        las = calcul.placer_line_arrays(p, cat)
        i = self.refl_choix.currentIndex()
        t = self.refl_table
        if not (0 <= i < len(las)):
            t.setRowCount(0)
        else:
            src = las[i].modules[len(las[i].modules) // 2].centre
            trajets = calcul.trajets(p, src, calcul.point_auditeur(p))
            t.setRowCount(len(trajets))

            def fdb(v):
                return "aucune" if not np.isfinite(v) else f"{v:+.1f} dB"
            for r, tr in enumerate(trajets):
                vals = [tr.surface, tr.materiau,
                        "" if tr.impact is None else "({:.1f}, {:.1f}, {:.1f})".format(*tr.impact),
                        "" if tr.incidence is None else f"{tr.incidence:.1f}",
                        f"{tr.longueur:.2f}", f"{tr.retard_ms:.2f}", fdb(tr.attenuation_db[125]),
                        f"{fdb(tr.attenuation_db[1000])} / {fdb(tr.attenuation_db[4000])}",
                        "masqué (diffraction estimée)" if tr.masque else ""]
                for c, v in enumerate(vals):
                    t.setItem(r, c, QtWidgets.QTableWidgetItem(v))
        a = self.arriere_table
        a.setRowCount(len(las))
        for r, lp in enumerate(las):
            a.setItem(r, 0, QtWidgets.QTableWidgetItem(lp.la.nom))
            for c, (f, (av, ar)) in enumerate(calcul.avant_arriere(p, cat, lp).items(), 1):
                a.setItem(r, c, QtWidgets.QTableWidgetItem(f"{ar - av:+.1f} dB"))

    # --- Fichiers ----------------------------------------------------------------------------------

    def _confirmer_abandon(self):
        if not self.modifie:
            return True
        r = QtWidgets.QMessageBox.question(
            self, "Projet modifié", "Enregistrer les modifications ?",
            QtWidgets.QMessageBox.Save | QtWidgets.QMessageBox.Discard | QtWidgets.QMessageBox.Cancel)
        if r == QtWidgets.QMessageBox.Save:
            return self.enregistrer()
        return r == QtWidgets.QMessageBox.Discard

    def _remplacer_projet(self, projet, chemin):
        self.projet, self.chemin, self.modifie = projet, chemin, False
        self.derniere_carte = None
        self._subs_avant = None
        self.a_annuler_subs.setEnabled(False)
        self.outil_plans.projet_remplace()
        if projet.dossier_composer and (self.inst is None or
                                        str(self.inst.dossier) != projet.dossier_composer):
            self.charger_composer(projet.dossier_composer, silencieux=True)
        self._normaliser_accroches()
        self.reconstruire_arbre()
        self.maj_titre()
        self.planifier()
        self.reglage_angles.synchroniser()
        self.egalisation.synchroniser()

    def _normaliser_accroches(self):
        changes = calcul.normaliser_accroches(self.projet, self.cat)
        if changes:
            self.modifie = True
            self.statusBar().showMessage("Accroche recalculée (poids) : " + " ; ".join(changes),
                                         20000)
        return changes

    def nouveau(self):
        if self._confirmer_abandon():
            self._remplacer_projet(modele.projet_defaut(), None)

    def ouvrir(self):
        if not self._confirmer_abandon():
            return
        dossier = str(self.chemin.parent) if self.chemin else ""
        f, _ = QtWidgets.QFileDialog.getOpenFileName(self, "Ouvrir un projet", dossier,
                                                     "Projet COVECE (*.scene.json *.json)")
        if f:
            self.ouvrir_fichier(f, confirmer=False)

    def ouvrir_fichier(self, f, confirmer=True):
        if confirmer and not self._confirmer_abandon():
            return
        try:
            self._remplacer_projet(modele.Projet.ouvrir(f), Path(f))
        except (OSError, ValueError, TypeError) as e:
            QtWidgets.QMessageBox.warning(self, "Ouvrir", f"Projet illisible :\n{e}")
            return
        self._ajouter_recent(f)

    def _ajouter_recent(self, f):
        f = str(Path(f).resolve())
        r = [x for x in config.lire().get("recents", []) if x != f]
        config.ecrire(recents=[f] + r[:MAX_RECENTS - 1])

    def _remplir_recents(self):
        m = self.menu_recents
        m.clear()
        recents = [x for x in config.lire().get("recents", []) if Path(x).exists()]
        for k, f in enumerate(recents):
            a = m.addAction(f"&{k + 1}  {Path(f).name}")
            a.setToolTip(f)
            a.setStatusTip(f)
            a.triggered.connect(lambda *_, f=f: self.ouvrir_fichier(f))
        if not recents:
            m.addAction("(aucun)").setEnabled(False)
        else:
            m.addSeparator()
            m.addAction("Vider la liste").triggered.connect(lambda: config.ecrire(recents=[]))

    def enregistrer(self):
        if self.chemin is None:
            return self.enregistrer_sous()
        try:
            self.projet.enregistrer(self.chemin)
        except OSError as e:
            QtWidgets.QMessageBox.warning(self, "Enregistrer", f"Échec de l'enregistrement :\n{e}")
            return False
        self.modifie = False
        self.maj_titre()
        self._ajouter_recent(self.chemin)
        self.statusBar().showMessage(f"Enregistré : {self.chemin}", 4000)
        return True

    def enregistrer_sous(self):
        defaut = str(self.chemin) if self.chemin else "projet.scene.json"
        f, _ = QtWidgets.QFileDialog.getSaveFileName(self, "Enregistrer le projet", defaut,
                                                     "Projet COVECE (*.scene.json)")
        if not f:
            return False
        if not f.endswith(".json"):
            f += ".scene.json"
        self.chemin = Path(f)
        return self.enregistrer()

    def importer_mesure(self):
        f, _ = QtWidgets.QFileDialog.getOpenFileName(
            self, "Importer une mesure", "", "Mesures (*.txt *.csv *.tsv *.frd);;Tous (*)")
        if not f:
            return
        try:
            mesures.lire_mesure(f)
        except (OSError, mesures.ErreurMesure) as e:
            QtWidgets.QMessageBox.warning(self, "Importer une mesure", f"Fichier refusé :\n{e}")
            return
        a = calcul.point_auditeur(self.projet)
        m = modele.Mesure(nom=Path(f).stem, fichier=f, x=float(a[0]), y=float(a[1]), z=float(a[2]))
        self.projet.mesures.append(m)
        self.reconstruire_arbre(m)
        self.marquer_modifie()
        QtWidgets.QMessageBox.information(
            self, "Mesure importée", "Indiquez la position du micro dans les propriétés de la "
            "mesure, puis ouvrez la vue « Réponse au point ».")

    def importer_mvr(self):
        f, _ = QtWidgets.QFileDialog.getOpenFileName(self, "Importer un fichier MVR", "", "MVR (*.mvr)")
        if not f:
            return
        try:
            objets = mvr.lire_mvr(f)
        except (OSError, ValueError, Exception) as e:
            QtWidgets.QMessageBox.warning(self, "MVR", f"Fichier refusé :\n{e}")
            return
        d = DialogueMVR(self, objets)
        if d.exec() != QtWidgets.QDialog.Accepted:
            return
        appliquer_mvr(self.projet, self._scene_courante(), objets, d.choix())
        self.reconstruire_arbre()
        self.marquer_modifie()

    def exporter_fiche(self):
        from .export import DialogueExport
        DialogueExport(self).exec()

    def exporter_image(self):
        f, _ = QtWidgets.QFileDialog.getSaveFileName(self, "Exporter la vue courante", "vue.png",
                                                     "PNG (*.png)")
        if f:
            self.onglets.currentWidget().grab().save(f)

    def prise_en_main(self):
        QtWidgets.QMessageBox.information(self, "Prise en main", PRISE_EN_MAIN)

    def limites(self):
        QtWidgets.QMessageBox.information(self, "Limites du modèle", LIMITES)

    def a_propos(self):
        QtWidgets.QMessageBox.about(self, "À propos", f"COVECE {__version__}\n"
                                    "What you see is what you hear\n"
                                    "(Ce qu'On Voit Est Ce qu'on Entend)\n\n"
                                    "Prédiction acoustique open source pour line arrays et subs.\n\n"
                                    + AVERTISSEMENT)

    def closeEvent(self, ev):
        if self._confirmer_abandon():
            for k in self.gens:  # les calculs en cours s'interrompent au prochain bloc
                self.gens[k] += 1
            self.outil_plans.fermer()
            self.dialogue_composer.close()
            self._sauver_fenetre()
            ev.accept()
        else:
            ev.ignore()



PRISE_EN_MAIN = """1. Lieu : réglez la salle (dimensions, matériaux) et ajoutez les obstacles éventuels.
2. Scène : choisissez le modèle et le nombre de modules de chaque line array ; placez les subs.
   Sélectionnez un élément dans le panneau Projet ou cliquez dessus dans la vue de dessus.
3. Angles : « Régler les angles » (Ctrl+J, ou double-clic sur un line array) donne un curseur
   par angle et montre aussitôt la répartition le long du public ; « Optimiser » (Ctrl+K)
   cherche le réglage le plus régulier. La répartition du poids est calculée en même temps.
4. Analyse : choisissez la fréquence (ou une bande) et ce qui est affiché dans la barre Analyse.
   Vues : Ctrl+1 dessus, Ctrl+2 coupe, Ctrl+3 3D, Ctrl+4 réponse au point, Ctrl+5 réflexions.
5. Plans 3D (Ctrl+P) : coupes horizontales ou verticales, balayage animé.

Clic droit sur un élément du panneau Projet : actions (activer, dupliquer, supprimer…).
Clic sur la vue de dessus hors des éléments : déplace l'auditeur.

Tous les résultats sont des estimations non validées ; aucune accroche n'est certifiée :
les angles et l'accroche se vérifient dans Composer et par le responsable de la prestation."""

LIMITES = """Ce qui est calculé exactement :
• propagation sphérique, retards, sommes de phases, polarités, délais ;
• filtres de croisement Linkwitz-Riley 24 dB/oct ;
• sources images d'une salle parallélépipédique (ordre 0 à 3) ;
• absorption de l'air (ISO 9613-1).

Ce qui est estimé (non validé) :
• directivité des enceintes : modèle générique (ligne verticale + lobe horizontal + rejet arrière),
  pas de mesures du fabricant ; le niveau derrière les line arrays est une estimation ;
  les subs sont omnidirectionnels sauf rejet arrière saisi par l'utilisateur ;
• géométrie du line array : charnière avant simplifiée ;
• obstacles : diffraction par la formule de Maekawa (barrière mince, plafond 20 dB) sur le son
  direct et les réflexions du premier ordre ; ni réflexion ni transmission par l'obstacle ;
• absorption des surfaces : valeurs provisoires non sourcées ; réflexion sans phase ;
• gradins : rampe pleine (sans marches) jusqu'au fond ; réflexion du premier ordre sur la
  rampe et bas des murs caché ; ordres supérieurs calculés comme sur un sol plat ;
• accroche : centre de gravité (modules à mi-hauteur), position du flybar par rapport au
  module 1, point de pivot : hypothèses simplificatrices ; masses de Composer ; en 2 points,
  si une chaîne se détend, le site réel est celui de l'équilibre sur l'autre point
  (élingue de rappel non modélisée) ;
• angles proposés : optimisation en champ libre d'un line array seul, directivité générique.

Non modélisé : salles non rectangulaires, réflexions sur le plateau, EQ des préréglages,
phase propre des enceintes, vent et gradients de température.

AUCUNE vérification de charge admissible : la répartition du poids est une estimation ;
angles et accroche se valident dans Composer et par le responsable de la prestation."""
