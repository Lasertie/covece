"""Export de la fiche de réglage (HTML ou PDF) avec les images de simulation."""
from __future__ import annotations

import copy
from pathlib import Path

import numpy as np
from PySide6 import QtCore, QtGui, QtWidgets

from .. import calcul, rapport
from .carte import Carte
from .commun import (PALETTE_INTERF, PALETTE_NIVEAU, ajuster_taille, assouplir,
                     corps_defilant)
from .coupe import Coupe
from .dessin_la import dessin_line_array

TAILLE_DESSUS = QtCore.QSize(1000, 900)
TAILLE_COUPE = QtCore.QSize(1300, 560)
LARGE = "Bande 250 Hz – 16 kHz, niveau (sans le grave)"


def _grossir(widget):
    """Textes des axes plus grands : l'image est réduite de moitié dans la fiche."""
    police = QtGui.QFont()
    police.setPointSize(15)
    for ax in [widget.plot.getAxis(n) for n in ("left", "bottom")] + [widget.barre.axis]:
        ax.setStyle(tickFont=police, tickTextOffset=6)
        if ax is not widget.barre.axis:  # titre de la barre : chevaucherait les valeurs
            ax.label.setFont(police)


def _png(widget, taille):
    """Rendu hors écran d'un widget en PNG."""
    _grossir(widget)
    widget.setAttribute(QtCore.Qt.WA_DontShowOnScreen)
    widget.resize(taille)
    widget.show()
    QtWidgets.QApplication.processEvents()
    pix = widget.grab()
    widget.close()
    ba = QtCore.QByteArray()
    buf = QtCore.QBuffer(ba)
    buf.open(QtCore.QIODevice.WriteOnly)
    pix.save(buf, "PNG")
    return bytes(ba)


def _document(html, largeur):
    doc = QtGui.QTextDocument()
    doc.setDefaultFont(QtGui.QFont("DejaVu Sans", 9))
    doc.setDocumentMargin(0)
    doc.setTextWidth(largeur)
    doc.setHtml(html)
    return doc


def paginer(fiche, liste, largeur, hauteur):
    """Indices des blocs à commencer sur une nouvelle page, pour qu'aucun bloc ne soit
    coupé (sauf s'il dépasse une page entière). Les blocs d'une page sont mesurés
    ensemble : les marges entre blocs comptent."""
    sauts, debut = set(), 0
    for i in range(1, len(liste)):
        h = _document(rapport.assembler(fiche, liste[debut:i + 1]), largeur).size().height()
        if h > hauteur - 12:
            sauts.add(i)
            debut = i
    return sauts


def ecrire_pdf(fiche, liste, chemin):
    pdf = QtGui.QPdfWriter(str(chemin))
    pdf.setResolution(96)  # mêmes unités que le HTML (largeur des images en px)
    pdf.setPageSize(QtGui.QPageSize(QtGui.QPageSize.A4))
    pdf.setPageMargins(QtCore.QMarginsF(12, 12, 12, 12), QtGui.QPageLayout.Millimeter)
    page = pdf.pageLayout().paintRectPixels(96).size()
    sauts = paginer(fiche, liste, page.width(), page.height())
    doc = _document(rapport.assembler(fiche, liste, sauts), page.width())
    # taille de page explicite : sinon Qt ajoute ses propres marges de 2 cm
    doc.setPageSize(QtCore.QSizeF(page))
    pdf.setTitle(f"Fiche de réglage — {fiche.titre}")
    doc.print_(pdf)
    return sauts


class DialogueExport(QtWidgets.QDialog):
    def __init__(self, fen):
        super().__init__(fen)
        self.fen = fen
        self.setWindowTitle("Exporter la fiche de réglage")
        lay, pied = corps_defilant(self)
        intro = QtWidgets.QLabel(
            "Fiche à emporter sur place : résumé des line arrays (angles, flybar → 1, site, "
            "trou du pivot ou charges, hauteurs), détail module par module avec les "
            "préréglages Composer, subs (positions, délais, polarités), égaliseurs, salle, "
            "et images de la simulation. Toutes les valeurs y sont marquées non validées.")
        intro.setWordWrap(True)
        lay.addWidget(intro)
        boite = QtWidgets.QGroupBox("Images")
        f = QtWidgets.QFormLayout(boite)
        self.dessus = QtWidgets.QCheckBox("Vue de dessus")
        self.dessus.setChecked(True)
        self.coupes = QtWidgets.QCheckBox("Coupe dans l'axe de chaque line array")
        self.coupes.setChecked(True)
        f.addRow(self.dessus)
        f.addRow(self.coupes)
        self.analyse = QtWidgets.QComboBox()
        mode, fq, _, interf = fen._parametres()
        self.actuelle = (f"Analyse actuelle ({fen.mode_f.currentText()}"
                         + (f", {fq[0]:g} – {fq[1]:g} Hz" if mode == "bande"
                            else f", {fq:g} Hz")
                         + f", {fen.filtre.currentText()}, "
                         + ("interférences" if interf else "niveau") + ")")
        self.analyse.addItems([self.actuelle, LARGE])
        f.addRow("Calcul :", self.analyse)
        lay.addWidget(boite)
        self.format = QtWidgets.QComboBox()
        self.format.addItems(["PDF", "Page HTML (navigateur, imprimable)"])
        fl = QtWidgets.QFormLayout()
        fl.addRow("Format :", self.format)
        lay.addLayout(fl)
        boutons = QtWidgets.QDialogButtonBox()
        self.b_copier = boutons.addButton("Copier le résumé texte",
                                          QtWidgets.QDialogButtonBox.ActionRole)
        self.b_copier.setToolTip("Angles, site et accroche par line array, à coller dans un "
                                 "message")
        self.b_copier.clicked.connect(self.copier)
        boutons.addButton("Exporter…", QtWidgets.QDialogButtonBox.AcceptRole)
        boutons.addButton(QtWidgets.QDialogButtonBox.Cancel)
        boutons.accepted.connect(self.exporter)
        boutons.rejected.connect(self.reject)
        pied.addWidget(boutons)
        assouplir(self)
        ajuster_taille(self, 560, 300)

    def _titre(self):
        return self.fen.chemin.name.split(".")[0] if self.fen.chemin else "Sans titre"

    def _fiche(self, analyse=""):
        return rapport.construire(self.fen.projet, self.fen.cat, self.fen.inst, self._titre(),
                                  analyse)

    def copier(self):
        QtWidgets.QApplication.clipboard().setText(rapport.resume_texte(self._fiche()))
        self.b_copier.setText("Copié ✓")

    def images(self, progres):
        """Calcule et rend les images demandées. Renvoie ([rapport.Image], texte d'analyse)."""
        fen = self.fen
        projet, cat = copy.deepcopy(fen.projet), fen.cat
        mode, fq, filtre, interf = fen._parametres()
        if self.analyse.currentText() == LARGE:
            mode, fq, interf = "bande", (250.0, 16000.0), False
            texte = "Bande 250 Hz – 16 kHz, niveau"
        else:
            texte = self.actuelle.removeprefix("Analyse actuelle (").removesuffix(")")
        freqs = calcul.frequences(mode, fq)
        palette = PALETTE_INTERF if interf else PALETTE_NIVEAU
        unite = "dB (interf.)" if interf else "dB rel."
        texte = (f"Images : {texte}. Niveaux relatifs (dB rel.), simulation non validée ; "
                 "haut-parleurs à directivité générique.")
        las = calcul.placer_line_arrays(projet, cat) if self.coupes.isChecked() else []
        etapes = int(self.dessus.isChecked()) + len(las)
        progres.setMaximum(max(etapes, 1))
        res, k = [], 0

        def annule():
            QtWidgets.QApplication.processEvents()
            return progres.wasCanceled()

        def valeurs(r, forme):
            v = r.interferences_db() if interf else r.niveau_db()
            return v.reshape(forme)

        if self.dessus.isChecked():
            progres.setLabelText("Vue de dessus…")
            x, y, pts = calcul.grille_dessus(projet)
            v = valeurs(calcul.calculer(projet, cat, pts, freqs, filtre, annule=annule),
                        (len(y), len(x)))
            v[calcul.dans_obstacles(projet, pts)] = np.nan
            c = Carte()
            c.lecture.hide()
            c.afficher_scene(projet, cat)
            c.afficher_valeurs(x, y, v, fen._niveaux(v, interf), palette, unite)
            res.append(rapport.Image("Vue de dessus", _png(c, TAILLE_DESSUS),
                                     "À hauteur d'oreille ; carrés blancs : modules, "
                                     "orange : subs."))
            k += 1
            progres.setValue(k)
        for lp in las:
            progres.setLabelText(f"Coupe : {lp.la.nom}…")
            s, z, pts = calcul.grille_coupe(projet, lp)
            v = valeurs(calcul.calculer(projet, cat, pts, freqs, filtre, annule=annule),
                        (len(z), len(s)))
            v[calcul.dans_obstacles(projet, pts)] = np.nan
            c = Coupe()
            c.lecture.hide()
            for i in range(c.layout().count()):
                it = c.layout().itemAt(i)
                if it.layout() is not None:  # rangée du choix
                    for j in range(it.layout().count()):
                        w = it.layout().itemAt(j).widget()
                        if w is not None:
                            w.hide()
            c.afficher(s, z, v, fen._niveaux(v, interf), palette, unite, projet, lp)
            titre = f"Coupe — {lp.la.nom} ({lp.scene.nom})"
            res.append(rapport.Image(titre, _png(c, TAILLE_COUPE),
                                     "Dans l'axe du line array ; distances négatives : "
                                     "derrière."))
            k += 1
            progres.setValue(k)
        return res, texte

    def exporter(self):
        pdf = self.format.currentIndex() == 0
        ext = ".pdf" if pdf else ".html"
        base = (self.fen.chemin.parent / (self._titre() + "-fiche" + ext) if self.fen.chemin
                else Path.home() / ("fiche" + ext))
        f, _ = QtWidgets.QFileDialog.getSaveFileName(
            self, "Exporter la fiche de réglage", str(base),
            "PDF (*.pdf)" if pdf else "Page HTML (*.html)")
        if not f:
            return
        chemin = Path(f)
        if chemin.suffix.lower() != ext:
            chemin = chemin.with_suffix(ext)
        if not self.ecrire(chemin):
            return
        self.accept()
        self.fen.statusBar().showMessage(f"Fiche exportée : {chemin}", 8000)
        QtGui.QDesktopServices.openUrl(QtCore.QUrl.fromLocalFile(str(chemin)))

    def ecrire(self, chemin):
        """Calcule les images et écrit la fiche (PDF selon l'extension). Vrai si écrite."""
        chemin = Path(chemin)
        progres = QtWidgets.QProgressDialog("Calcul des images…", "Annuler", 0, 1, self)
        progres.setWindowModality(QtCore.Qt.WindowModal)
        progres.setMinimumDuration(0)
        QtWidgets.QApplication.setOverrideCursor(QtCore.Qt.WaitCursor)
        try:
            images, analyse = self.images(progres)
            fiche = self._fiche(analyse)
            dessins = {i: dessin_line_array(d) for i, d in enumerate(fiche.line_arrays)}
            liste = rapport.blocs(fiche, self.fen.projet, images, dessins)
            if chemin.suffix.lower() == ".pdf":
                ecrire_pdf(fiche, liste, chemin)
            else:
                chemin.write_text(rapport.assembler(fiche, liste), encoding="utf-8")
        except InterruptedError:
            return False
        except OSError as e:
            QtWidgets.QMessageBox.warning(self, "Export", f"Écriture impossible :\n{e}")
            return False
        finally:
            progres.close()
            QtWidgets.QApplication.restoreOverrideCursor()
        return True
