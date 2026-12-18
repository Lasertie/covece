"""Dialogue « Configuration des subs » : réglages, aperçu des positions et des délais."""
from __future__ import annotations

from PySide6 import QtWidgets

from .. import calcul, subs_rapides as sr
from ..formats import composer
from .commun import ajuster_taille, assouplir, corps_defilant


def _f(v, d=2):
    return f"{v:.{d}f}".replace(".", ",")


def table_composer(inst, modele):
    """Table de délais de Composer pour ce modèle de sub, ou None."""
    if inst is None:
        return None
    try:
        return inst.delais(modele)
    except (OSError, composer.ErreurFormat):
        return None


def apercu(res):
    lignes = [f"{'Caisson':<16}{'x':>8}{'y':>8}{'z':>7}{'azimut':>9}{'délai':>10}  polarité"]
    for s in res.subs:
        lignes.append(f"{s.nom:<16}{_f(s.x):>8}{_f(s.y):>8}{_f(s.z):>7}{s.azimut:>8g}°"
                      f"{_f(s.delai_ms):>7} ms  {'inversée' if s.inverse else 'normale'}")
    return "\n".join(lignes)


class DialogueSubs(QtWidgets.QDialog):
    def __init__(self, fen, scene, config="normal"):
        super().__init__(fen)
        self.fen, self.scene = fen, scene
        self.setWindowTitle(f"Configuration des subs — {scene.nom}")
        depart = sr.un_clic(scene, config)
        lay, pied = corps_defilant(self)
        form = QtWidgets.QFormLayout()
        self.config = QtWidgets.QComboBox()
        for cle, nom in sr.CONFIGS:
            self.config.addItem(nom, cle)
        self.config.setCurrentIndex([c for c, _ in sr.CONFIGS].index(config))
        self.modele = QtWidgets.QComboBox()
        noms = [n for n, m in fen.cat.items() if m.type == "sub"]
        self.modele.addItems(noms)
        if depart.modele in noms:
            self.modele.setCurrentText(depart.modele)

        def spin(mini, maxi, val, suffixe="", pas=1.0, dec=2):
            s = QtWidgets.QDoubleSpinBox() if dec else QtWidgets.QSpinBox()
            s.setRange(mini, maxi)
            if dec:
                s.setDecimals(dec)
                s.setSingleStep(pas)
            s.setValue(val)
            s.setSuffix(suffixe)
            return s
        self.colonnes = spin(1, 32, depart.colonnes, dec=0)
        self.rangees = spin(2, 8, depart.rangees, dec=0)
        self.ecart = spin(0, 10, depart.ecart, " m", 0.05)
        self.x = spin(-200, 200, depart.x, " m", 0.1)
        self.y = spin(-200, 200, depart.y, " m", 0.1)
        self.f_visee = spin(20, 200, depart.f_visee, " Hz", 1, 0)
        self.ouverture = spin(0, 170, depart.ouverture, " °", 5, 0)
        self.pile = QtWidgets.QCheckBox("Retourné posé dessus")
        self.pile.setToolTip("Un sub retourné posé sur chaque sub face au public ; "
                             "sinon, en ligne entre deux subs")
        self.gain_ret = spin(-20, 12, 0.0, " dB", 0.5, 1)
        self.source = QtWidgets.QComboBox()
        self.lignes = {}
        for nom, w in (("Configuration", self.config), ("Modèle", self.modele),
                       ("Caissons en largeur", self.colonnes),
                       ("Rangées vers le public", self.rangees),
                       ("Espace entre caissons (largeur)", self.ecart),
                       ("Centre x", self.x), ("Rangée avant : centre y", self.y),
                       ("Fréquence visée (rejet arrière)", self.f_visee),
                       ("Ouverture de l'arc", self.ouverture),
                       ("Cardioïde en pile", self.pile),
                       ("Gain des subs retournés", self.gain_ret), ("Délais", self.source)):
            form.addRow(nom, w)
            self.lignes[w] = nom
        self.form = form
        lay.addLayout(form)
        self.apercu = QtWidgets.QPlainTextEdit()
        self.apercu.setReadOnly(True)
        f = self.apercu.font()
        f.setFamily("monospace")
        f.setStyleHint(f.StyleHint.Monospace)
        self.apercu.setFont(f)
        lay.addWidget(self.apercu, 1)
        self.notes = QtWidgets.QLabel()
        self.notes.setWordWrap(True)
        lay.addWidget(self.notes)
        avert = QtWidgets.QLabel(
            f"Remplace les {len(scene.subs)} subs de la scène (gain, égalisation et rejet "
            "arrière du premier sont recopiés). Réglages calculés pour des caissons "
            "omnidirectionnels en champ libre : non validés, à vérifier dans Composer et sur "
            "place. Édition → Configuration des subs → Annuler revient en arrière.")
        avert.setWordWrap(True)
        avert.setEnabled(False)
        lay.addWidget(avert)
        bb = QtWidgets.QDialogButtonBox()
        self.b_ok = bb.addButton("Appliquer", QtWidgets.QDialogButtonBox.AcceptRole)
        bb.addButton("Annuler", QtWidgets.QDialogButtonBox.RejectRole)
        bb.accepted.connect(self.accept)
        bb.rejected.connect(self.reject)
        pied.addWidget(bb)

        self.config.currentIndexChanged.connect(self._maj_sources)
        self.modele.currentIndexChanged.connect(self._maj_sources)
        self.colonnes.valueChanged.connect(self._maj_sources)
        for w in (self.rangees, self.ecart, self.x, self.y, self.f_visee, self.ouverture,
                  self.gain_ret):
            w.valueChanged.connect(self._maj)
        self.pile.toggled.connect(self._maj)
        self.source.currentIndexChanged.connect(self._maj)
        self._maj_sources()
        assouplir(self)
        ajuster_taille(self, 640, 600)

    def _maj_sources(self, *_):
        cfg = self.config.currentData()
        table = table_composer(self.fen.inst, self.modele.currentText())
        opts = sr.options_composer(table, cfg, self.colonnes.value())
        avant = (cfg, self.modele.currentText(), self.source.currentText())
        self.source.blockSignals(True)
        self.source.clear()
        self.source.addItem("Calcul physique", {})
        for lab, d in opts:
            self.source.addItem(lab, d)
        self.source.blockSignals(False)
        self.source.setToolTip("Lignes des tables de délais de votre installation de Composer "
                               "(interprétation non validée)" if opts else
                               "Aucune ligne de Composer pour ce modèle et cette configuration")
        visibles = {
            "normal": {self.colonnes, self.ecart},
            "seul": set(),
            "cardio": {self.colonnes, self.ecart, self.pile, self.gain_ret},
            "endfire": {self.colonnes, self.ecart, self.rangees, self.f_visee},
            "arc": {self.colonnes, self.ecart, self.ouverture},
        }[cfg] | {self.config, self.modele, self.x, self.y, self.source}
        for w in self.lignes:
            self.form.setRowVisible(w, w in visibles)
        self.form.labelForField(self.colonnes).setText(
            "Subs face au public" if cfg == "cardio" else "Caissons en largeur")
        self.source.blockSignals(True)
        i = self.source.findText(avant[2])
        if getattr(self, "_source_avant", None) == avant[:2] and i >= 0:
            self.source.setCurrentIndex(i)  # choix de l'utilisateur gardé
        elif cfg == "cardio" and opts:
            self.source.setCurrentIndex(1)  # délai de Composer proposé d'abord
        self._source_avant = avant[:2]
        self.source.blockSignals(False)
        self._maj()

    def params(self):
        p = sr.Params(config=self.config.currentData(), modele=self.modele.currentText(),
                      colonnes=self.colonnes.value(), rangees=self.rangees.value(),
                      ecart=self.ecart.value(), x=self.x.value(), y=self.y.value(),
                      f_visee=self.f_visee.value(), ouverture=self.ouverture.value(),
                      cardio_pile=self.pile.isChecked(), gain_retourne_db=self.gain_ret.value())
        for k, v in (self.source.currentData() or {}).items():
            setattr(p, k, v)
        if self.source.currentIndex() > 0:
            p.origine = self.source.currentText()
        return p

    def resultat(self):
        p = self.params()
        m = calcul.modele_de(self.fen.cat, p.modele, "sub")
        return sr.construire(p, m, calcul.celerite(self.fen.projet))

    def _maj(self, *_):
        try:
            res = self.resultat()
        except ValueError as e:
            self.apercu.setPlainText(str(e))
            self.b_ok.setEnabled(False)
            return
        self.b_ok.setEnabled(True)
        self.apercu.setPlainText(apercu(res))
        self.notes.setText("\n".join(res.notes))
