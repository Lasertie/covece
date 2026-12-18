"""Outil « Plans de coupe » : plans horizontaux et verticaux affichés dans la vue 3D,
fixes, balayés (animation) ou qui suivent l'auditeur, avec opacité réglable.

Ouvrir l'outil (menu Outils) ajoute le panneau « Plans » et le menu « Plans ». Le son
est calculé une fois sur un volume régulier couvrant la salle ; chaque plan en est une
tranche, interpolée entre deux couches voisines. Déplacer un plan, le balayer ou déplacer
l'auditeur ne demande aucun nouveau calcul tant que le son ne change pas.
"""
from __future__ import annotations

import hashlib
import json
import time
from dataclasses import dataclass

import numpy as np
from PySide6 import QtCore, QtGui, QtWidgets

from .. import calcul, modele
from .proprietes import EditeurProprietes
from .vue3d import couleurs_rgba

NORMALES = [np.array([0, 0, 1.0]), np.array([0, 1.0, 0]), np.array([1.0, 0, 0])]
CHAMPS_CALCUL = {"resolution", "visible"}  # les autres champs ne changent que la tranche


@dataclass
class CartePublic:
    """Plan fixe : la carte de la vue de dessus, à hauteur d'oreille (passe donc toujours
    par l'auditeur). Réglages d'affichage seulement, non enregistrés dans le projet."""
    visible: bool = modele.champ(True, "Visible")
    opacite: float = modele.champ(0.85, "Opacité", 0.05, 1.0, "", 0.05)


def cle_calcul(projet, cat, freqs, filtre, interf):
    """Empreinte de tout ce qui change le son calculé : projet (sauf auditeur, plans, zone du
    public et mesures, qui ne changent pas le champ sonore), catalogue, fréquences, sources,
    nature des valeurs. Les plans dont la géométrie n'a pas changé sont alors réutilisés."""
    d = projet.vers_dict()
    for k in ("auditeur", "plans", "zone_public", "mesures"):
        d.pop(k, None)
    h = hashlib.sha1(json.dumps(d, sort_keys=True, default=str).encode())
    h.update(np.asarray(freqs, float).tobytes())
    h.update(f"{id(cat)}|{filtre}|{interf}".encode())
    return h.hexdigest()


MAX_POINTS_VOLUME = 300_000  # au-delà, le pas du volume est agrandi
APERCU = 1.0  # m : pas de l'aperçu affiché pendant le calcul fin


def pas_volume(projet):
    """Pas du volume : la résolution la plus fine des plans visibles, agrandie si le volume
    dépasse MAX_POINTS_VOLUME points."""
    r = min((pl.resolution for pl in projet.plans if pl.visible), default=0.5)
    s = projet.salle
    v = s.largeur * s.profondeur * s.hauteur
    return float(max(r, (v / MAX_POINTS_VOLUME) ** (1 / 3)))


def calcul_volume(projet, cat, freqs, filtre, interf, annule=None, resolution=None):
    """Valeurs (dB) sur une grille régulière de toute la salle : dict(cle, x, y, z, pas,
    valeurs (nz, ny, nx) float32). Les plans en sont des tranches (interpolées entre deux
    couches voisines) : déplacer, balayer ou faire suivre l'auditeur ne recalcule rien."""
    r = resolution or pas_volume(projet)
    s = projet.salle
    x = np.arange(-s.largeur / 2, s.largeur / 2 + 1e-9, r)
    y = np.arange(0, s.profondeur + 1e-9, r)
    z = np.arange(0, s.hauteur + 1e-9, r)
    gx, gy = np.meshgrid(x, y)
    val = np.empty((len(z), len(y), len(x)), np.float32)
    par_lot = max(1, 60_000 // gx.size)  # couches par lot : mémoire bornée
    for k0 in range(0, len(z), par_lot):
        zs = z[k0:k0 + par_lot]
        pts = np.stack([np.broadcast_to(gx, (len(zs),) + gx.shape),
                        np.broadcast_to(gy, (len(zs),) + gx.shape),
                        np.broadcast_to(zs[:, None, None], (len(zs),) + gx.shape)], -1)
        pts = pts.reshape(-1, 3)
        res = calcul.calculer(projet, cat, pts, freqs, filtre, annule=annule)
        v = res.interferences_db() if interf else res.niveau_db()
        v[calcul.dans_obstacles(projet, pts)] = np.nan
        val[k0:k0 + len(zs)] = v.reshape((len(zs),) + gx.shape)
    return dict(cle=(cle_calcul(projet, cat, freqs, filtre, interf), r), x=x, y=y, z=z,
                pas=r, valeurs=val)


def bornes_plan(projet, pl):
    """(début, fin) de la position d'un plan : égaux pour un plan fixe ou qui suit
    l'auditeur ; bornes du balayage (dans la salle) sinon."""
    pos = calcul.positions_plan(projet, pl)
    return float(pos[0]), float(pos[-1])


def tranche(volume, rgb, fini, orientation, position):
    """Image (nu, nv, 4 sans alpha → rgb (nu, nv, 3), fini (nu, nv)) du plan à `position`,
    interpolée entre les deux couches voisines, avec origine (premier pixel) et pas."""
    i = modele.ORIENTATIONS.index(orientation)
    axe = [volume["z"], volume["y"], volume["x"]][i]
    r = volume["pas"]
    k = float(np.clip((position - axe[0]) / r, 0, len(axe) - 1))
    k0 = int(np.floor(k))
    k1 = min(k0 + 1, len(axe) - 1)
    a = k - k0
    prendre = [lambda t, j: t[j], lambda t, j: t[:, j], lambda t, j: t[:, :, j]][i]
    c = prendre(rgb, k0) * (1 - a) + prendre(rgb, k1) * a
    f = prendre(fini, k0) & prendre(fini, k1)
    x0, y0, z0 = volume["x"][0], volume["y"][0], volume["z"][0]
    if i == 0:
        origine, du, dv = (x0, y0, position), (r, 0, 0), (0, r, 0)
    elif i == 1:
        origine, du, dv = (x0, position, z0), (r, 0, 0), (0, 0, r)
    else:
        origine, du, dv = (position, y0, z0), (0, r, 0), (0, 0, r)
    # (nv, nu) → (nu, nv) attendu par GLImageItem
    return (np.ascontiguousarray(c.swapaxes(0, 1)).astype(np.uint8),
            np.ascontiguousarray(f.swapaxes(0, 1)), np.array(origine, float),
            np.array(du, float), np.array(dv, float))


class OutilPlans(QtCore.QObject):
    def __init__(self, fenetre):
        super().__init__(fenetre)
        self.fen = fenetre
        self.ouvert = False
        self.lecture = True
        self.donnees = {}  # indice → données calculées + couleurs
        self.etat = {}  # indice → [position courante, sens]
        self.volume = None  # dernier volume calculé (réutilisé tant que le son ne change pas)
        self._couleurs = None  # (rgb (nz, ny, nx, 3), fini) du volume pour l'échelle actuelle
        self._affiche = {}  # indice → ce qui est à l'écran (évite de renvoyer l'image)
        self.minuterie = QtCore.QTimer(self, interval=33)
        self.minuterie.timeout.connect(self._image)
        self.t_prec = time.monotonic()
        self._construire_dock()
        self._construire_menu()

    # --- Construction -----------------------------------------------------------------

    def _construire_dock(self):
        d = self.dock = QtWidgets.QDockWidget("Plans de coupe", self.fen)
        d.setObjectName("dock_plans")
        w = QtWidgets.QWidget()
        lay = QtWidgets.QVBoxLayout(w)
        lay.setContentsMargins(4, 4, 4, 4)
        self.liste = QtWidgets.QListWidget()
        self.liste.currentRowChanged.connect(self._selection)
        lay.addWidget(self.liste, 1)
        self.suivre_tous = QtWidgets.QCheckBox("Tous les plans suivent l'auditeur")
        self.suivre_tous.setToolTip("Chaque plan passe par l'auditeur, quelle que soit son "
                                    "orientation ; déplacer l'auditeur déplace les plans")
        self.suivre_tous.clicked.connect(self.suivre_auditeur)
        lay.addWidget(self.suivre_tous)
        g = QtWidgets.QGridLayout()
        for k, (nom, fn) in enumerate((
                ("+ Horizontal", lambda: self.ajouter(0)),
                ("+ Vertical (y)", lambda: self.ajouter(1)),
                ("+ Vertical (x)", lambda: self.ajouter(2)),
                ("Supprimer", self.supprimer))):
            b = QtWidgets.QPushButton(nom)
            b.clicked.connect(fn)
            g.addWidget(b, k // 2, k % 2)
        lay.addLayout(g)
        self.bouton_lecture = QtWidgets.QPushButton("⏸ Pause")
        self.bouton_lecture.clicked.connect(self.basculer_lecture)
        lay.addWidget(self.bouton_lecture)
        self.editeur = EditeurProprietes()
        self.editeur.modifie.connect(self._modifie)
        defile = QtWidgets.QScrollArea()
        defile.setWidgetResizable(True)
        defile.setWidget(self.editeur)
        lay.addWidget(defile, 2)
        self.carte = CartePublic()
        self.info = QtWidgets.QLabel()
        self.info.setWordWrap(True)
        lay.addWidget(self.info)
        d.setWidget(w)
        d.setMinimumWidth(260)
        d.visibilityChanged.connect(self._visibilite)
        self.fen.addDockWidget(QtCore.Qt.RightDockWidgetArea, d)
        d.hide()

    def _construire_menu(self):
        m = self.menu = QtWidgets.QMenu("&Plans", self.fen)
        m.addAction("Ajouter un plan horizontal").triggered.connect(lambda: self.ajouter(0))
        m.addAction("Ajouter un plan vertical face à la scène").triggered.connect(lambda: self.ajouter(1))
        m.addAction("Ajouter un plan vertical dans la longueur").triggered.connect(lambda: self.ajouter(2))
        self.action_suivre = m.addAction("Tous les plans suivent l'auditeur")
        self.action_suivre.setCheckable(True)
        self.action_suivre.triggered.connect(self.suivre_auditeur)
        m.addSeparator()
        self.action_lecture = m.addAction("Lecture / pause du balayage")
        self.action_lecture.setShortcut(QtGui.QKeySequence("Ctrl+Space"))
        self.action_lecture.triggered.connect(self.basculer_lecture)
        m.addSeparator()
        m.addAction("Fermer l'outil Plans").triggered.connect(self.fermer)
        self.action_menu = None

    # --- Ouverture ------------------------------------------------------------------------

    def ouvrir(self):
        if not self.ouvert:
            self.ouvert = True
            self.action_menu = self.fen.menuBar().insertMenu(self.fen.menu_aide.menuAction(), self.menu)
            if not self.fen.projet.plans:
                self.fen.projet.plans.append(modele.PlanCoupe(
                    nom="Balayage des hauteurs", balayage=True, debut=0.0,
                    fin=self.fen.projet.salle.hauteur))
            self.recharger_liste()
            self.minuterie.start()
        self.dock.show()
        self.dock.raise_()
        self.fen.onglets.setCurrentWidget(self.fen.vue3d)
        self.fen.planifier()

    def fermer(self):
        if not self.ouvert:
            return
        self.ouvert = False
        self.minuterie.stop()
        if self.action_menu is not None:
            self.fen.menuBar().removeAction(self.action_menu)
            self.action_menu = None
        self.dock.blockSignals(True)
        self.dock.hide()
        self.dock.blockSignals(False)
        self.donnees.clear()
        self._affiche.clear()
        self.fen.vue3d.garder_plans(set())

    def _visibilite(self, visible):
        if not visible and self.ouvert and not self.dock.isFloating():
            QtCore.QTimer.singleShot(0, lambda: None if self.dock.isVisible() else self.fermer())

    def projet_remplace(self):
        self.donnees.clear()
        self._affiche.clear()
        self.etat.clear()
        self.fen.vue3d.garder_plans(set())
        if self.ouvert:
            self.recharger_liste()

    # --- Liste et édition --------------------------------------------------------------

    def recharger_liste(self, choisir=None):
        """Ligne 0 : carte du public (plan fixe) ; ligne i + 1 : plan i du projet.
        choisir : indice d'un plan du projet (None : garder la ligne courante)."""
        plans = self.fen.projet.plans
        ligne = self.liste.currentRow() if choisir is None else choisir + 1
        self.liste.blockSignals(True)
        self.liste.clear()
        self.liste.addItem(f"{'◉' if self.carte.visible else '○'} Carte du public  "
                           "(fixe, hauteur d'oreille)")
        for pl in plans:
            suit = "  · suit l'auditeur" if pl.suivre_auditeur else ""
            it = QtWidgets.QListWidgetItem(f"{'◉' if pl.visible else '○'} {pl.nom}  "
                                           f"({pl.orientation.split(',')[0].split(' ')[0]})"
                                           + suit)
            self.liste.addItem(it)
        self.liste.blockSignals(False)
        self.liste.setCurrentRow(min(max(ligne, 0), len(plans)))
        self._selection(self.liste.currentRow())
        tous = bool(plans) and all(pl.suivre_auditeur for pl in plans)
        self.suivre_tous.setChecked(tous)
        self.action_suivre.setChecked(tous)

    def _selection(self, ligne):
        plans = self.fen.projet.plans
        if ligne == 0:
            self.editeur.afficher(self.carte, "Carte du public", resume=(
                "Plan fixe : la carte de la vue de dessus, à hauteur d'oreille au-dessus du "
                "sol (et des gradins). Elle passe toujours par l'auditeur. Même calcul et "
                "même échelle de couleurs que la vue de dessus."))
        elif 0 <= ligne - 1 < len(plans):
            pl = plans[ligne - 1]
            if pl.suivre_auditeur:
                masques = {"position", "balayage", "debut", "fin", "vitesse", "aller_retour",
                           "pas"}
            elif pl.balayage:
                masques = {"position"}
            else:
                masques = {"debut", "fin", "vitesse", "aller_retour", "pas"}
            self.editeur.afficher(pl, "Plan de coupe", masques=masques, resume=(
                "« Suivre l'auditeur » : le plan passe par l'auditeur et se déplace avec lui. "
                "Le balayage parcourt les coupes calculées entre « début » et « fin ». "
                "Conseil : « Fréquence unique » pour un calcul rapide."))
        else:
            self.editeur.afficher(None)

    def suivre_auditeur(self, actif):
        """Tous les plans passent par l'auditeur (ou reprennent leur position)."""
        for pl in self.fen.projet.plans:
            pl.suivre_auditeur = bool(actif)
        self.recharger_liste()
        self.fen.marquer_modifie()

    def ajouter(self, orientation):
        s = self.fen.projet.salle
        o = modele.ORIENTATIONS[orientation]
        if orientation == 0:
            pl = modele.PlanCoupe(nom="Plan horizontal", orientation=o, position=1.6,
                                  debut=0.0, fin=s.hauteur)
        elif orientation == 1:
            pl = modele.PlanCoupe(nom="Plan face à la scène", orientation=o,
                                  position=s.profondeur / 2, debut=0.0, fin=s.profondeur)
        else:
            pl = modele.PlanCoupe(nom="Plan longitudinal", orientation=o, position=0.0,
                                  debut=-s.largeur / 2, fin=s.largeur / 2)
        pl.suivre_auditeur = self.suivre_tous.isChecked()
        self.fen.projet.plans.append(pl)
        if not self.ouvert:
            self.ouvrir()
        self.recharger_liste(len(self.fen.projet.plans) - 1)
        self.fen.marquer_modifie()

    def supprimer(self):
        i = self.liste.currentRow() - 1  # la carte du public (ligne 0) ne se supprime pas
        plans = self.fen.projet.plans
        if 0 <= i < len(plans):
            del plans[i]
            self.donnees.clear()
            self._affiche.clear()
            self.etat.clear()
            self.fen.vue3d.garder_plans(set())
            self.recharger_liste(i)
            self.fen.marquer_modifie()

    def _modifie(self, obj, nom):
        if isinstance(obj, CartePublic):
            QtCore.QTimer.singleShot(0, self.recharger_liste)
            self._carte()
            return
        if nom in ("nom", "visible", "orientation", "suivre_auditeur"):
            QtCore.QTimer.singleShot(0, self.recharger_liste)
        if nom in ("balayage", "suivre_auditeur"):
            QtCore.QTimer.singleShot(0, lambda: self._selection(self.liste.currentRow()))
        if nom == "orientation":
            # bornes du balayage adaptées à la nouvelle orientation
            s = self.fen.projet.salle
            i = modele.ORIENTATIONS.index(obj.orientation)
            obj.debut, obj.fin = [(0.0, s.hauteur), (0.0, s.profondeur),
                                  (-s.largeur / 2, s.largeur / 2)][i]
            QtCore.QTimer.singleShot(0, lambda: self._selection(self.liste.currentRow()))
        self.fen.modifie = True
        self.fen.maj_titre()
        if nom in CHAMPS_CALCUL:
            self.fen.planifier()
        else:
            self._image(force=True)

    def basculer_lecture(self):
        self.lecture = not self.lecture
        self.bouton_lecture.setText("⏸ Pause" if self.lecture else "▶ Lecture")

    def _carte(self, *_):
        self.fen.vue3d.carte_visible = self.carte.visible
        self.fen.vue3d.carte_opacite = self.carte.opacite
        self.fen.planifier()

    # --- Calcul et animation -------------------------------------------------------------

    def fonction_calcul(self, projet, cat, freqs, filtre, interf):
        if not any(pl.visible for pl in projet.plans):
            return lambda annule: None
        cle = (cle_calcul(projet, cat, freqs, filtre, interf), pas_volume(projet))
        vol = self.volume
        if vol is not None and vol["cle"] == cle:
            return lambda annule: vol  # rien n'a changé le son : pas de calcul
        def calculer(annule):
            if cle[1] < APERCU and hasattr(annule, "partiel"):  # aperçu grossier d'abord
                annule.partiel(calcul_volume(projet, cat, freqs, filtre, interf, annule,
                                             APERCU))
            return calcul_volume(projet, cat, freqs, filtre, interf, annule, cle[1])
        return calculer

    def recevoir(self, volume, palette, niveaux):
        self.donnees = {}
        self._affiche = {}
        self.volume = volume
        if volume is None:
            self._couleurs = None
            self.fen.vue3d.garder_plans(set())
            self.info.setText("Aucun plan visible.")
            return
        self._couleurs = couleurs_rgba(volume["valeurs"], palette, niveaux)
        plans = self.fen.projet.plans
        for i, pl in enumerate(plans):
            if pl.visible:
                self.donnees[i] = True
        self.fen.vue3d.garder_plans(set(self.donnees))
        n = volume["valeurs"].size
        self.info.setText(f"Volume de {n:,} points".replace(",", "\u202f")
                          + f" (pas {volume['pas']:.2f} m) ; chaque plan en est une tranche. "
                          f"Échelle : {niveaux[0]:.0f} à {niveaux[1]:.0f} dB."
                          + (" Aperçu grossier : calcul fin en cours…"
                             if volume["pas"] > pas_volume(self.fen.projet) + 1e-9 else ""))
        self._image(force=True)

    def _image(self, force=False):
        t = time.monotonic()
        dt = min(t - self.t_prec, 0.2)
        self.t_prec = t
        if not self.ouvert or self._couleurs is None or (not force and not self.lecture):
            return
        if self.fen.onglets.currentWidget() is not self.fen.vue3d and not force:
            return
        projet = self.fen.projet
        plans = projet.plans
        rgb_vol, fini_vol = self._couleurs
        for i in list(self.donnees):
            if i >= len(plans) or not plans[i].visible:
                continue
            pl = plans[i]
            a, b = bornes_plan(projet, pl)
            e = self.etat.get(i)
            if e is None or not (a <= e[0] <= b):
                e = self.etat[i] = [a, 1]
            if b > a and self.lecture and pl.balayage and not pl.suivre_auditeur:
                e[0] += e[1] * pl.vitesse * dt
                if e[0] > b or e[0] < a:
                    if pl.aller_retour:
                        e[1] = -e[1]
                        e[0] = float(np.clip(e[0], a, b))
                    else:
                        e[0] = a if e[0] > b else b
            s = float(np.clip(e[0], a, b))
            vu = (s, pl.opacite, pl.orientation, id(self._couleurs))
            if not force and self._affiche.get(i) == vu:
                continue  # rien n'a bougé : pas de nouvelle image (plans fixes, pause)
            self._affiche[i] = vu
            rgb, fini, origine, du, dv = tranche(self.volume, rgb_vol, fini_vol,
                                                 pl.orientation, s)
            alpha = (fini * pl.opacite * 255).astype(np.uint8)
            rgba = np.concatenate([rgb, alpha[..., None]], axis=-1)
            self.fen.vue3d.maj_plan(i, rgba, origine, du, dv)
