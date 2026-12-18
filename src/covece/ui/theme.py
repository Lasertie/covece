"""Couleurs qui suivent le thème du système (clair ou sombre), changement à chaud.

Aucun style global n'est imposé : l'application garde le style et la palette du bureau
(Breeze, Fusion, macOS, Windows…). Ce module fournit seulement :
- `sombre()` : le thème courant est-il sombre (luminosité du fond des fenêtres) ;
- `couleur(nom)` : couleurs sémantiques (alerte, information, erreur…) lisibles sur le
  fond courant ;
- `style(widget, fabrique)` : feuille de style recalculée à chaque changement de thème ;
- `quand_change(fonction)` : rappel au changement de thème ;
- `lisible(rgb)` : couleur de tracé ajustée pour rester visible sur le fond des courbes ;
- `styler_plot(plot)` : fond et axes d'un graphique pyqtgraph aux couleurs du thème.

Les vues de données (carte de dessus, coupe, 3D) gardent volontairement un fond sombre :
leurs palettes (niveau, interférences) et leurs symboles blancs sont faits pour lui.
"""
from __future__ import annotations

import colorsys
import weakref

from PySide6 import QtCore, QtGui, QtWidgets

# (clair, sombre)
COULEURS = {
    "alerte_fond": ("#fff1c2", "#5a4310"),
    "alerte_texte": ("#5a3e00", "#ffe9a8"),
    "info_fond": ("#dcebf8", "#24405a"),
    "info_texte": ("#13324d", "#d8ecff"),
    "erreur": ("#b00020", "#ff8080"),
    "attention": ("#8a5a00", "#ffcf70"),
    "mixte": ("#a05c00", "#d08a20"),
    "champ_erreur": ("#f6c8c8", "#702020"),
}


def palette():
    app = QtWidgets.QApplication.instance()
    return app.palette() if app is not None else QtGui.QPalette()


def sombre(pal=None) -> bool:
    return (pal or palette()).color(QtGui.QPalette.Window).lightness() < 128


def couleur(nom: str) -> str:
    clair, fonce = COULEURS[nom]
    return fonce if sombre() else clair


def qcouleur(nom: str) -> QtGui.QColor:
    return QtGui.QColor(couleur(nom))


def grise() -> QtGui.QColor:
    """Texte secondaire (valeurs grisées, éléments inactifs)."""
    return palette().color(QtGui.QPalette.PlaceholderText)


def nom_couleur(role) -> str:
    return palette().color(role).name()


def contraste(a: QtGui.QColor, b: QtGui.QColor) -> float:
    """Rapport de contraste WCAG 2 entre deux couleurs (1 à 21)."""
    def lum(c):
        def canal(v):
            return v / 12.92 if v <= 0.03928 else ((v + 0.055) / 1.055) ** 2.4
        return 0.2126 * canal(c.redF()) + 0.7152 * canal(c.greenF()) + 0.0722 * canal(c.blueF())
    hi, lo = sorted((lum(a), lum(b)), reverse=True)
    return (hi + 0.05) / (lo + 0.05)


def lisible(rgb, fond=None, mini=3.0):
    """Couleur de tracé de même teinte, assombrie (fond clair) ou éclaircie (fond sombre)
    juste assez pour un contraste WCAG ≥ `mini` avec le fond (Base de la palette par
    défaut). Alpha éventuel conservé ; renvoie (r, g, b, a)."""
    c = QtGui.QColor(*rgb) if isinstance(rgb, (tuple, list)) else QtGui.QColor(rgb)
    f = fond or palette().color(QtGui.QPalette.Base)
    h, l, s = colorsys.rgb_to_hls(c.redF(), c.greenF(), c.blueF())
    pas = -0.02 if f.lightness() >= 128 else 0.02
    q = QtGui.QColor(c)
    for _ in range(60):
        r, g, b = colorsys.hls_to_rgb(h, l, s)
        q.setRgbF(r, g, b, c.alphaF())
        if contraste(q, f) >= mini or not 0 < l < 1:
            break
        l = min(1.0, max(0.0, l + pas))
    return (q.red(), q.green(), q.blue(), c.alpha())


class _Surveillant(QtCore.QObject):
    change = QtCore.Signal()

    def __init__(self, app):
        super().__init__(app)
        self._sombre = sombre(app.palette())
        app.installEventFilter(self)
        hints = app.styleHints()
        if hasattr(hints, "colorSchemeChanged"):
            hints.colorSchemeChanged.connect(lambda *_: self._verifier(force=True))

    def eventFilter(self, obj, ev):
        if obj is QtWidgets.QApplication.instance() and ev.type() in (
                QtCore.QEvent.ApplicationPaletteChange, QtCore.QEvent.PaletteChange):
            QtCore.QTimer.singleShot(0, self._verifier)
        return False

    def _verifier(self, force=False):
        self._sombre = sombre()
        self.change.emit()


_surveillant = None


def surveillant():
    global _surveillant
    app = QtWidgets.QApplication.instance()
    if _surveillant is None or _surveillant.parent() is not app:
        _surveillant = _Surveillant(app)
    return _surveillant


def quand_change(fonction, proprietaire=None):
    """Appelle `fonction()` à chaque changement de thème (tant que `proprietaire`, s'il
    est donné, existe)."""
    sig = surveillant().change
    if proprietaire is None:
        sig.connect(fonction)
        return
    ref = weakref.ref(proprietaire)

    def rappel():
        if ref() is not None:
            try:
                fonction()
            except RuntimeError:  # objet C++ détruit
                pass
    sig.connect(rappel)
    proprietaire.destroyed.connect(lambda *_: _deconnecter(sig, rappel))


def _deconnecter(sig, rappel):
    try:
        sig.disconnect(rappel)
    except (RuntimeError, TypeError):
        pass


def style(widget, fabrique):
    """widget.setStyleSheet(fabrique()) maintenant et à chaque changement de thème."""
    widget.setStyleSheet(fabrique())
    quand_change(lambda: widget.setStyleSheet(fabrique()), widget)


def feuille_alerte(extra="padding:4px 6px; border-radius:4px;"):
    return f"background:{couleur('alerte_fond')}; color:{couleur('alerte_texte')}; {extra}"


def feuille_info(extra="padding:4px 6px; border-radius:4px;"):
    return f"background:{couleur('info_fond')}; color:{couleur('info_texte')}; {extra}"


def styler_plot(plot):
    """Fond, axes, grille et légende d'un PlotWidget aux couleurs du thème (à chaud)."""
    def appliquer():
        pal = palette()
        fond, texte = pal.color(QtGui.QPalette.Base), pal.color(QtGui.QPalette.Text)
        plot.setBackground(fond)
        for nom in ("left", "bottom", "right", "top"):
            ax = plot.getAxis(nom)
            if ax is None:
                continue
            ax.setPen(texte)
            ax.setTextPen(texte)
        leg = plot.getPlotItem().legend
        if leg is not None:
            leg.setLabelTextColor(texte)
            b = QtGui.QColor(fond)
            b.setAlpha(200)
            leg.setBrush(b)
    appliquer()
    quand_change(appliquer, plot)
