"""Front fills, modes de fréquence, zone du public, régularité, optimiseur de couverture."""
import numpy as np

from covece import calcul, couverture, modele, physique


def _dir(az_deg, el_deg):
    a, e = np.radians(az_deg), np.radians(el_deg)
    return np.array([[np.cos(e) * np.cos(a), np.cos(e) * np.sin(a), np.sin(e)]])


def test_directivite_ponctuelle_moins_6_db_au_demi_angle():
    d = physique.Directivite(0, 90.0, f_controle=-1, rejet_arriere_db=-15.0, couverture_v=60.0)
    axe, haut = np.array([1.0, 0, 0]), np.array([0, 0, 1.0])
    f = np.array([4000.0])
    assert abs(d.evaluer(f, _dir(0, 0), axe, haut, 343)[0, 0] - 1) < 1e-9
    assert abs(d.evaluer(f, _dir(45, 0), axe, haut, 343)[0, 0] - 0.5) < 1e-6
    assert abs(d.evaluer(f, _dir(0, 30), axe, haut, 343)[0, 0] - 0.5) < 1e-6
    assert abs(d.evaluer(f, _dir(0, -30), axe, haut, 343)[0, 0] - 0.5) < 1e-6


def test_enceintes_aller_retour_et_sources():
    p = modele.projet_defaut()
    assert len(p.scenes[0].enceintes) == 2
    p.scenes[0].enceintes[0].delai_ms = 3.5
    q = modele.Projet.depuis_dict(p.vers_dict())
    assert [e.nom for e in q.scenes[0].enceintes] == ["Front fill 1", "Front fill 2"]
    assert q.scenes[0].enceintes[0].delai_ms == 3.5
    cat = calcul.catalogue()
    n_avec = len(calcul.sources(p, cat, "la"))
    p.scenes[0].enceintes.clear()
    assert len(calcul.sources(p, cat, "la")) == n_avec - 2
    assert len(calcul.sources(p, cat, "sub")) == len(calcul.sources(q, cat, "sub"))


def test_catalogue_mtd112b():
    m = calcul.catalogue()["L-Acoustics MTD112b"]
    assert m.type == "enceinte" and m.couverture_h == 85.0 and "MTD" in m.origine


def test_frequences_octave_et_bande():
    f = calcul.frequences("octave", 1000.0)
    assert f.min() > 1000 / 2 ** 0.5 - 1 and f.max() < 1000 * 2 ** 0.5 + 1
    b = calcul.frequences("bande", (250.0, 16000.0))
    assert b.min() >= 250 * 0.89 and b.max() <= 16000 * 1.13 and len(b) > 30


def test_zone_et_regularite():
    p = modele.projet_defaut()
    x0, x1, y0, y1 = calcul.zone_public(p)
    assert x0 < 0 < x1 and y0 < y1 <= p.salle.profondeur
    x, y = np.linspace(-20, 20, 41), np.linspace(0, 50, 51)
    m = calcul.masque_zone(p, x, y)
    assert m.shape == (51, 41) and 0 < m.sum() < m.size
    v = np.zeros(m.shape)
    assert calcul.regularite(v, m)["ecart"] == 0
    v[:] = np.arange(m.shape[1])[None, :]  # rampe de 1 dB par mètre en x
    st = calcul.regularite(v, m)
    assert st["ecart"] > 0 and st["p10"] < st["mediane"] < st["p90"]
    p.zone_public.auto = False
    p.zone_public.x_min, p.zone_public.x_max = -1.0, 1.0
    assert calcul.zone_public(p)[:2] == (-1.0, 1.0)


def test_optimiseur_couverture_ameliore_un_cas_desaxe():
    p = modele.projet_defaut()
    p.salle.ordre = 0
    sc = p.scenes[0]
    sc.enceintes.clear()
    for la in sc.line_arrays:
        la.azimut = 40.0 if la.x > 0 else -40.0  # visées vers les murs
    cat = calcul.catalogue()
    opt = couverture.Options(bandes=(1000.0, 4000.0), hauteur=False, resolution=3.0, passes=4)
    res = couverture.optimiser(p, cat, opt)
    assert res.apres.score < res.avant.score
    assert [la.azimut for la in sc.line_arrays] in ([40.0, -40.0], [-40.0, 40.0])  # copie
    couverture.appliquer(p, res)
    for k, j, d in res.reglages:
        assert p.scenes[k].line_arrays[j].azimut == d["azimut"]
