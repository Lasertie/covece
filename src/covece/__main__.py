"""Point d'entrée : python -m covece [projet.scene.json]"""
import sys
from pathlib import Path

from PySide6 import QtGui, QtWidgets


def theme_sombre(app):
    app.setStyle("Fusion")
    p = QtGui.QPalette()
    c = QtGui.QColor
    for role, coul in ((QtGui.QPalette.Window, c(37, 38, 43)), (QtGui.QPalette.WindowText, c(230, 230, 230)),
                       (QtGui.QPalette.Base, c(28, 29, 33)), (QtGui.QPalette.AlternateBase, c(45, 46, 52)),
                       (QtGui.QPalette.Text, c(230, 230, 230)), (QtGui.QPalette.Button, c(50, 52, 58)),
                       (QtGui.QPalette.ButtonText, c(230, 230, 230)), (QtGui.QPalette.Highlight, c(60, 120, 200)),
                       (QtGui.QPalette.HighlightedText, c(255, 255, 255)), (QtGui.QPalette.ToolTipBase, c(50, 52, 58)),
                       (QtGui.QPalette.ToolTipText, c(230, 230, 230)), (QtGui.QPalette.PlaceholderText, c(140, 140, 140))):
        p.setColor(role, coul)
    p.setColor(QtGui.QPalette.Disabled, QtGui.QPalette.Text, c(120, 120, 120))
    p.setColor(QtGui.QPalette.Disabled, QtGui.QPalette.ButtonText, c(120, 120, 120))
    app.setPalette(p)


def lanceur_installe(nom="covece.desktop"):
    """Vrai si un lanceur covece.desktop est installé (dossiers XDG des applications)."""
    import os
    maison = os.environ.get("XDG_DATA_HOME") or str(Path.home() / ".local" / "share")
    autres = os.environ.get("XDG_DATA_DIRS") or "/usr/local/share:/usr/share"
    return any((Path(d) / "applications" / nom).is_file()
               for d in [maison, *autres.split(":")] if d)


def main(argv=None):
    argv = sys.argv if argv is None else argv
    app = QtWidgets.QApplication(argv)
    app.setApplicationName("COVECE")
    if lanceur_installe():  # sinon le portail du bureau refuse l'identifiant (avertissement)
        app.setDesktopFileName("covece")  # relie la fenêtre au lanceur covece.desktop
    app.setWindowIcon(QtGui.QIcon(str(Path(__file__).parent / "ressources" / "covece.svg")))
    theme_sombre(app)
    import pyqtgraph as pg
    pg.setConfigOptions(antialias=True, background=(25, 25, 30))
    from .modele import Projet
    from .ui.fenetre import Fenetre
    projet = chemin = None
    if len(argv) > 1:
        chemin = argv[1]
        projet = Projet.ouvrir(chemin)
    f = Fenetre(projet, chemin)
    f.show()
    return app.exec()


if __name__ == "__main__":
    sys.exit(main())
