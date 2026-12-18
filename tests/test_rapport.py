"""Fiche de réglage : contenu (sans interface)."""
from covece import calcul, modele, rapport


def test_fiche_contient_les_reglages():
    p = modele.projet_defaut()
    cat = calcul.catalogue()
    la = p.scenes[0].line_arrays[0]
    la.angles = [0.0, 1.0, 2.0, 3.0, 4.0, 5.0, 6.0][:la.modules - 1]
    la.delai_ms = 2.5
    la.inverse = True
    la.eq = [{"type": "Cloche", "f": 2500.0, "gain_db": -3.0, "q": 2.0, "actif": True}]
    fiche = rapport.construire(p, cat, None, "essai")
    d = next(x for x in fiche.line_arrays if x["nom"] == la.nom)
    assert d["angles"] == la.angles
    assert len(d["modules"]) == la.modules
    # visée de chaque module : site du module 1 + somme des angles au-dessus
    sites = [m["site"] for m in d["modules"]]
    for i in range(1, la.modules):
        assert abs(sites[i] - sites[i - 1] - la.angles[i - 1]) < 1e-9
    # le bas du line array est sous l'accroche
    assert d["bas"] < d["position_salle"][2]
    html = rapport.html_fiche(fiche, p)
    assert rapport.ENTETE.split(".")[0] in html
    assert "INVERSÉE" in html and "2,50 ms" in html and "Cloche 2500 Hz -3 dB" in html
    assert len(fiche.subs) == len(p.scenes[0].subs)
    texte = rapport.resume_texte(fiche)
    assert "NON VALIDÉ" in texte and la.nom in texte


def test_taille_png():
    entete = b"\x89PNG\r\n\x1a\n" + b"\0\0\0\rIHDR" + (640).to_bytes(4, "big") + \
        (480).to_bytes(4, "big")
    assert rapport._taille_png(entete) == (640, 480)
