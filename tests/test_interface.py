"""Interface : sélection multiple et modification groupée (sans écran)."""
import os

import pytest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
QtWidgets = pytest.importorskip("PySide6.QtWidgets")


@pytest.fixture
def fenetre(tmp_path, monkeypatch):
    monkeypatch.setenv("XDG_CONFIG_HOME", str(tmp_path))  # pas de config ni de Composer réels
    monkeypatch.setattr("covece.formats.composer.detecter_dossier", lambda: None)
    app = QtWidgets.QApplication.instance() or QtWidgets.QApplication([])
    monkeypatch.setattr(QtWidgets.QMessageBox, "question",
                        staticmethod(lambda *a, **k: QtWidgets.QMessageBox.Yes))
    from covece import modele
    from covece.ui.fenetre import Fenetre
    p = modele.projet_defaut()
    f = Fenetre(p)
    f.show()
    app.processEvents()
    yield f, p, app
    f.modifie = False
    f.close()


def test_modification_groupee(fenetre):
    from covece import modele
    f, p, app = fenetre
    las = p.scenes[0].line_arrays
    assert len(las) == 2
    f.selectionner_tous(modele.LineArray)
    app.processEvents()
    assert f._groupe is not None and len(f._groupe) == 2
    e = f.editeur
    assert "nom" not in e.widgets          # le nom reste individuel
    assert "x" in e.mixtes                 # gauche / droite : positions différentes
    xs = [la.x for la in las]
    e.widgets["z"].setValue(9.5)
    app.processEvents()
    assert [la.z for la in las] == [9.5, 9.5]
    assert [la.x for la in las] == xs      # champ non touché : valeurs propres gardées
    f.basculer_actif()
    assert not any(la.actif for la in las)


def test_types_melanges_et_suppression_par_identite(fenetre):
    import copy
    from covece import modele
    f, p, app = fenetre
    sc = p.scenes[0]
    la, sub = sc.line_arrays[0], sc.subs[0]
    f.selectionner(la)
    f.selectionner(sub, ajouter=True)
    app.processEvents()
    assert sorted(f.editeur.widgets) == sorted(["actif", "delai_ms", "dephasage", "gain_db",
                                                "inverse"])
    f.editeur.widgets["delai_ms"].setValue(3.0)
    app.processEvents()
    assert la.delai_ms == sub.delai_ms == 3.0
    # deux line arrays égaux en valeur : seul celui sélectionné est supprimé
    jumeau = copy.deepcopy(la)
    sc.line_arrays.append(jumeau)
    f.reconstruire_arbre(jumeau)
    f.supprimer()
    assert any(x is la for x in sc.line_arrays) and not any(x is jumeau for x in sc.line_arrays)
    assert isinstance(sc.line_arrays[0], modele.LineArray)


def test_reglage_angles_suit_la_selection(fenetre):
    f, p, app = fenetre
    r = f.reglage_angles
    gauche, droit = p.scenes[0].line_arrays
    f.selectionner(gauche)
    app.processEvents()
    app.processEvents()
    # curseurs dans la section « Angles » de l'éditeur de gauche
    assert r.isVisible() and f.editeur.sections["Angles"].isAncestorOf(r)
    assert r.la is gauche
    f.selectionner(droit)
    app.processEvents()
    app.processEvents()
    assert r.la is droit
    # sub sélectionné : pas de curseurs
    f.selectionner(p.scenes[0].subs[0])
    app.processEvents()
    assert not r.isVisible()
    # un curseur déplacé ne reconstruit pas l'éditeur (le glissement continuerait)
    f.selectionner(gauche)
    app.processEvents()
    app.processEvents()
    champ = f.editeur.widgets["angles"]
    ligne = r.lignes[1]
    ligne.curseur.setValue(min(ligne.curseur.value() + 1, ligne.curseur.maximum()))
    app.processEvents()
    assert f.editeur.widgets["angles"] is champ and r.isVisible()
    assert champ.text() == "; ".join(f"{x:g}" for x in gauche.angles)
    # section repliée puis Ctrl+J : dépliée de nouveau
    f.editeur.sections["Angles"].bouton.setChecked(False)
    assert not r.isVisible()
    f.regler_angles()
    app.processEvents()
    assert r.isVisible()


def test_reglage_angles_en_groupe(fenetre):
    from covece import modele
    f, p, app = fenetre
    r = f.reglage_angles
    sc = p.scenes[0]
    g, d = sc.line_arrays
    g.angles = [0.0, 1.0, 1.0, 2.0, 3.0, 4.0, 6.0]
    d.angles = [0.0, 1.0, 2.0, 2.0, 3.0, 4.0, 8.0]
    d.modules = 8
    f.reconstruire_arbre([g, d])
    f.regler_angles()
    app.processEvents()
    app.processEvents()   # éditeur reconstruit, puis le panneau reprend la sélection
    assert len(r.groupe) == 2 and r.la is f._courant()[0]  # référence : élément courant
    assert not r.jumeaux.isVisible() and r.bandeau.isVisible()
    assert r.lignes[2].mixte and r.lignes[6].mixte and not r.lignes[0].mixte
    # un curseur déplacé : seul cet angle est écrit sur les deux
    l3 = r.lignes[3]
    l3.curseur.setValue(l3.valeurs.index(5.0) if 5.0 in l3.valeurs else l3.curseur.value() + 1)
    app.processEvents()
    v = l3.valeur()
    assert g.angles[3] == d.angles[3] == v
    assert g.angles[2] == 1.0 and d.angles[2] == 2.0   # angles mixtes non touchés
    assert g.angles[6] == 6.0 and d.angles[6] == 8.0
    r._retablir()
    assert g.angles[3] == 2.0 and d.angles[3] == 2.0
    # sélection simple : fin du groupe
    f.selectionner(g)
    app.processEvents()
    app.processEvents()
    assert r.groupe == [] and r.la is g
    assert isinstance(g, modele.LineArray)


def test_egalisation_simple_et_groupee(fenetre):
    from covece import modele
    f, p, app = fenetre
    e = f.egalisation
    g, d = p.scenes[0].line_arrays
    f.selectionner(g)
    f.ouvrir_egalisation()
    app.processEvents()
    assert e.obj is g and e.groupe == []
    e._ajouter()
    assert len(g.eq) == 1 and d.eq == []
    e.table.cellWidget(0, 3).setValue(-6.0)      # gain
    app.processEvents()
    assert g.eq[0]["gain_db"] == -6.0
    e._maj_courbes()                              # réponse avec / sans calculée sans erreur
    # groupe : la modification remplace l'EQ de chacun
    f.reconstruire_arbre([g, d])
    app.processEvents()
    assert len(e.groupe) == 2 and "≠" in e.bandeau.text()
    e.table.cellWidget(0, 2).setValue(250.0)     # fréquence
    app.processEvents()
    assert d.eq == g.eq and d.eq[0]["f"] == 250.0 and d.eq[0]["gain_db"] == -6.0
    # sub : pas de préréglages Composer
    f.selectionner(p.scenes[0].subs[0])
    app.processEvents()
    assert isinstance(e.obj, modele.Sub) and not e.boite_presets.isVisible()
    # aller-retour JSON
    q = modele.Projet.depuis_dict(p.vers_dict())
    assert q.scenes[0].line_arrays[1].eq == d.eq


def test_export_fiche(fenetre, tmp_path):
    from covece.ui.export import DialogueExport
    f, p, app = fenetre
    p.scenes[0].line_arrays[0].angles = [1.0] * (p.scenes[0].line_arrays[0].modules - 1)
    d = DialogueExport(f)
    d.coupes.setChecked(False)  # une seule image : test rapide
    assert d.ecrire(tmp_path / "fiche.html")
    html = (tmp_path / "fiche.html").read_text(encoding="utf-8")
    assert "ne certifie aucune accroche" in html and "data:image/png;base64," in html
    assert p.scenes[0].line_arrays[0].nom in html
    assert d.ecrire(tmp_path / "fiche.pdf")
    assert (tmp_path / "fiche.pdf").read_bytes()[:5] == b"%PDF-"
    d.copier()
    assert "NON VALIDÉ" in QtWidgets.QApplication.clipboard().text()


def test_panneaux_droite(fenetre):
    f, p, app = fenetre
    f.ouvrir_egalisation()
    app.processEvents()
    assert f.egalisation.isVisible()
    f.outil_plans.ouvrir()   # remplace l'égalisation à droite
    app.processEvents()
    assert f.outil_plans.dock.isVisible() and not f.egalisation.isVisible()
    f.ouvrir_egalisation()
    app.processEvents()
    assert f.egalisation.isVisible() and not f.outil_plans.dock.isVisible()


def test_code_potard():
    from covece import eq
    assert eq.lisible("C-3") == "3 (C-3)"
    assert eq.lisible("MC-7") == "7 (MC-7)"
    assert eq.lisible("-A-3") == "-A-3"   # VIO : forme-eq1-eq2, rendu tel quel


def test_dialogue_couverture(fenetre):
    f, p, app = fenetre
    from covece.ui.dialogue_couverture import DialogueCouverture
    p.salle.ordre = 0
    for la in p.scenes[0].line_arrays:
        la.azimut = 40.0 if la.x > 0 else -40.0
    d = DialogueCouverture(f)
    for fq, c in d.bandes.items():
        c.setChecked(fq == 2000.0)
    d.hauteur.setChecked(False)
    opt = d.options()
    assert opt.bandes == (2000.0,) and not opt.hauteur
    d.chercher()
    assert d.resultat is not None and d.b_appliquer.isEnabled()
    assert d.table.rowCount() == len(p.scenes[0].line_arrays)
    assert d.resultat.apres.score <= d.resultat.avant.score
    d.appliquer()
    k, j, r = d.resultat.reglages[0]
    assert p.scenes[k].line_arrays[j].azimut == r["azimut"] and f.modifie


def test_configuration_rapide_des_subs(fenetre, monkeypatch):
    f, p, app = fenetre
    sc = p.scenes[0]
    sc.subs[0].gain_db = -3.0
    avant = list(sc.subs)
    f.selectionner(sc)
    noms = [a.text() for a in f.menu_subs.actions()]
    assert "Personnaliser…" in noms and f.menu_subs in [
        a.menu() for a in f.menuBar().actions()[1].menu().actions() if a.menu()]
    f.configurer_subs("cardio")  # un clic : 2 subs → 2 face au public + 1 retourné
    assert len(sc.subs) == 3 and [s.inverse for s in sc.subs] == [False, True, False]
    assert all(s.gain_db == -3.0 for s in sc.subs) and f.modifie
    assert f.a_annuler_subs.isEnabled()
    f.annuler_config_subs()
    assert sc.subs == avant and all(a is b for a, b in zip(sc.subs, avant))
    from covece.ui.dialogue_subs import DialogueSubs
    d = DialogueSubs(f, sc)
    d.config.setCurrentIndex([c for c, _ in __import__(
        "covece.subs_rapides", fromlist=["CONFIGS"]).CONFIGS].index("endfire"))
    d.rangees.setValue(3)
    d.colonnes.setValue(2)
    assert d.form.isRowVisible(d.rangees) and not d.form.isRowVisible(d.ouverture)
    assert d.apercu.toPlainText().count("Sub R") == 6 and d.b_ok.isEnabled()
    d.exec = lambda: QtWidgets.QDialog.Accepted
    monkeypatch.setattr("covece.ui.dialogue_subs.DialogueSubs", lambda *a, **k: d)
    f.configurer_subs(None)
    assert len(sc.subs) == 6 and max(s.delai_ms for s in sc.subs) > 0


def _palette_sombre():
    from PySide6 import QtGui
    p = QtGui.QPalette()
    C, R = QtGui.QColor, QtGui.QPalette
    for role, c in ((R.Window, C(45, 45, 48)), (R.WindowText, C(230, 230, 230)),
                    (R.Base, C(30, 30, 32)), (R.Text, C(230, 230, 230)),
                    (R.Button, C(53, 53, 56)), (R.ButtonText, C(230, 230, 230)),
                    (R.PlaceholderText, C(150, 150, 150))):
        p.setColor(role, c)
    return p


def _contraste(a, b):
    """Rapport de contraste WCAG entre deux QColor (1 à 21)."""
    def lum(c):
        def canal(v):
            v = v / 255
            return v / 12.92 if v <= 0.03928 else ((v + 0.055) / 1.055) ** 2.4
        return 0.2126 * canal(c.red()) + 0.7152 * canal(c.green()) + 0.0722 * canal(c.blue())
    la, lb = sorted((lum(a), lum(b)), reverse=True)
    return (la + 0.05) / (lb + 0.05)


def _couleurs_feuille(feuille):
    import re
    from PySide6 import QtGui
    d = dict(re.findall(r"(background|color)\s*:\s*(#[0-9a-fA-F]{6})", feuille))
    return QtGui.QColor(d["background"]), QtGui.QColor(d["color"])


def test_theme_sombre_et_clair_lisibles(fenetre):
    """Palette sombre puis claire appliquées à chaud : bandeaux d'alerte, éditeur et
    graphiques suivent le thème ; aucun texte trop proche de son fond."""
    from PySide6 import QtGui
    from covece.ui import theme
    f, p, app = fenetre
    ancienne = QtGui.QPalette(app.palette())

    def attendre():
        for _ in range(5):
            app.processEvents()

    badge = next(w for w in f.statusBar().findChildren(QtWidgets.QLabel)
                 if "aucune accroche certifiée" in w.text())
    try:
        for pal, sombre in ((_palette_sombre(), True), (app.style().standardPalette(), False)):
            app.setPalette(pal)
            attendre()
            assert theme.sombre() is sombre
            fond, texte = _couleurs_feuille(badge.styleSheet())
            assert (fond.lightness() < 128) is sombre and _contraste(fond, texte) >= 4.5
            for feuille in (theme.feuille_alerte(), theme.feuille_info()):
                fond, texte = _couleurs_feuille(feuille)
                assert (fond.lightness() < 128) is sombre and _contraste(fond, texte) >= 4.5
            for nom in ("mixte", "erreur", "attention"):
                assert _contraste(theme.qcouleur(nom), pal.color(QtGui.QPalette.Base)) >= 3
            plot = f.reponse.plot
            fond_plot = plot.backgroundBrush().color()
            assert fond_plot == pal.color(QtGui.QPalette.Base)
            ax = plot.getAxis("left").textPen().color()
            assert _contraste(fond_plot, ax) >= 4.5
            for c in ((255, 210, 80), (120, 200, 255), (90, 140, 255)):
                assert _contraste(QtGui.QColor(*theme.lisible(c)[:3]), fond_plot) >= 3
    finally:
        app.setPalette(ancienne)
        attendre()


def test_plans_carte_fixe_et_suivre_auditeur(fenetre):
    f, p, app = fenetre
    o = f.outil_plans
    o.ouvrir()
    app.processEvents()
    assert o.liste.item(0).text().endswith("(fixe, hauteur d'oreille)")
    assert o.liste.count() == len(p.plans) + 1
    o.liste.setCurrentRow(0)
    assert type(o.editeur.objet).__name__ == "CartePublic"
    o.carte.visible = False
    o._modifie(o.carte, "visible")
    assert f.vue3d.carte_visible is False
    o.ajouter(2)
    o.suivre_tous.click()
    assert all(pl.suivre_auditeur for pl in p.plans) and o.action_suivre.isChecked()
    assert "suit l'auditeur" in o.liste.item(1).text()
    o.liste.setCurrentRow(1)
    assert "position" not in o.editeur.widgets and "balayage" not in o.editeur.widgets
    n = len(p.plans)
    o.liste.setCurrentRow(0)
    o.supprimer()  # la carte du public ne se supprime pas
    assert len(p.plans) == n
    o.action_suivre.trigger()
    assert not any(pl.suivre_auditeur for pl in p.plans)


def test_sources_multiples_et_volume_reutilise(fenetre):
    f, p, app = fenetre
    ch = f.filtre
    # affichage inversé : relâché = pris en compte
    assert ch.valeur() == "tout" and not ch.tout.isChecked()
    assert not any(b.isChecked() for b in ch.boutons.values())
    ch.boutons["ff"].click()  # retirer les front fills
    assert ch.valeur() == frozenset({"la", "sub"}) and ch.tout.isChecked()
    assert ch.boutons["ff"].isChecked()
    assert ch.currentText() == "Line arrays + Subs"
    ch.boutons["la"].click()
    ch.boutons["sub"].click()  # dernier coché : reste coché
    assert ch.valeur() == frozenset({"sub"}) and not ch.boutons["sub"].isChecked()
    ch.tout.click()
    assert ch.valeur() == "tout"
    assert f._parametres()[2] == "tout"
    # plans : volume calculé une fois, réutilisé quand seul l'auditeur bouge
    from covece import calcul
    from covece.ui.plans import calcul_volume
    o = f.outil_plans
    p.salle.ordre = 0
    p.plans = [modele_plan(resolution=3.0, suivre_auditeur=True)]
    freqs = [1000.0]
    vol = calcul_volume(p, f.cat, freqs, "tout", False)
    o.ouvert = True
    o.recevoir(vol, "CET-R4", (-20.0, 10.0))
    p.auditeur.y += 4.0
    fn = o.fonction_calcul(p, f.cat, freqs, "tout", False)
    assert fn(None) is vol  # pas de nouveau calcul
    p.scenes[0].line_arrays[0].gain_db -= 3.0
    assert o.fonction_calcul(p, f.cat, freqs, "tout", False)(None) is not vol
    assert calcul.categories(f._parametres()[2]) == set(calcul.CATEGORIES)


def modele_plan(**k):
    from covece import modele
    return modele.PlanCoupe(**k)


def test_plans_apercu_puis_volume_fin(fenetre):
    f, p, app = fenetre
    p.salle.ordre = 0
    p.salle.largeur, p.salle.profondeur, p.salle.hauteur = 8.0, 10.0, 4.0
    p.plans = [modele_plan(resolution=0.5)]
    recus = []

    class Annule:
        def __call__(self):
            return False

        def partiel(self, res):
            recus.append(res)
    fin = f.outil_plans.fonction_calcul(p, f.cat, [1000.0], "tout", False)(Annule())
    assert [r["pas"] for r in recus] == [1.0] and fin["pas"] == 0.5


def test_fenetres_tiennent_avec_grande_police(fenetre):
    """Police de 13 pt : la fenêtre principale et les dialogues restent assez étroits pour un
    écran de portable, et aucun dialogue ne dépasse l'écran (le contenu défile)."""
    from PySide6 import QtGui
    from covece import modele
    from covece.ui.dialogue_couverture import DialogueCouverture
    from covece.ui.dialogue_subs import DialogueSubs
    from covece.ui.dialogues import DialogueAngles
    from covece.ui.export import DialogueExport
    from covece.ui.fenetre import Fenetre
    _, _, app = fenetre
    ancienne = QtGui.QFont(app.font())
    grande = QtGui.QFont(ancienne)
    grande.setPointSizeF(13.0)
    app.setFont(grande)
    try:
        p = modele.projet_defaut()
        f = Fenetre(p)
        f.show()
        app.processEvents()
        assert f.minimumSizeHint().width() <= 1000
        ecran = app.primaryScreen().availableGeometry()
        sc = p.scenes[0]
        for d in (DialogueCouverture(f), DialogueSubs(f, sc),
                  DialogueAngles(f, sc.line_arrays[0], sc), DialogueExport(f)):
            assert d.width() <= ecran.width() and d.height() <= ecran.height(), type(d).__name__
            assert d.minimumSizeHint().width() <= 500, type(d).__name__
            d.deleteLater()
        f.modifie = False
        f.close()
    finally:
        app.setFont(ancienne)


def test_panneau_projet_elargi_une_fois(fenetre):
    """Le panneau Projet gagne environ 1 cm une seule fois (drapeau dans la configuration)."""
    from covece import config
    f, p, app = fenetre
    app.processEvents()
    assert config.lire().get("projet_elargi")
    largeur = f.dock_projet.width()
    f._elargir_projet_une_fois()
    app.processEvents()
    assert f.dock_projet.width() == largeur
