import numpy as np
import pytest

from covece import physique as ph


def src(x, y=0.0, z=0.0, **kw):
    return ph.Source([x, y, z], **kw)


def test_deux_sources_identiques_equidistantes_en_phase():
    """Deux sources identiques à égale distance : +6 dB par rapport à une seule, 0 dB d'écart."""
    pt = np.array([[0.0, 10.0, 0.0]])
    une = ph.pression(pt, [src(-2)], [100])[0, 0]
    deux = ph.pression(pt, [src(-2), src(2)], [100])[0, 0]
    assert ph.db(deux) - ph.db(une) == pytest.approx(20 * np.log10(2), abs=1e-9)
    p_g = ph.pression(pt, [src(-2)], [100])[0, 0]
    p_d = ph.pression(pt, [src(2)], [100])[0, 0]
    assert ph.db(p_g) - ph.db(p_d) == pytest.approx(0.0, abs=1e-12)


def test_delai_5ms_a_100hz_annule():
    pt = np.array([[0.0, 10.0, 0.0]])
    p = ph.pression(pt, [src(-2), src(2, delai_ms=5.0)], [100])[0, 0]
    assert abs(p) < 1e-12


def test_inversion_de_polarite_annule():
    pt = np.array([[0.0, 10.0, 0.0]])
    p = ph.pression(pt, [src(-2), src(2, polarite=-1)], [250])[0, 0]
    assert abs(p) < 1e-12


def test_dephasage_180_equivaut_a_inversion():
    pt = np.array([[3.0, 7.0, 1.0]])
    a = ph.pression(pt, [src(0, dephasage_deg=180)], [400])
    b = ph.pression(pt, [src(0, polarite=-1)], [400])
    assert np.allclose(a, b)


def test_decroissance_6db_par_doublement():
    p = ph.pression(np.array([[0, 5.0, 0], [0, 10.0, 0]]), [src(0)], [1000])[0]
    assert ph.db(p[0]) - ph.db(p[1]) == pytest.approx(6.0206, abs=1e-3)


def test_retard_de_propagation():
    """La phase correspond au temps de vol r/c."""
    c = 343.0
    p = ph.pression(np.array([[0, 34.3, 0]]), [src(0)], [10], c=c)[0, 0]
    # 34,3 m à 343 m/s = 0,1 s ; à 10 Hz : exactement 1 période → phase nulle
    assert np.angle(p) == pytest.approx(0.0, abs=1e-9)


def test_linkwitz_riley_somme_passe_tout():
    f = np.geomspace(10, 20000, 200)
    s = ph.linkwitz_riley4(f, 100, "pb") + ph.linkwitz_riley4(f, 100, "ph")
    assert np.allclose(np.abs(s), 1.0)
    assert abs(ph.linkwitz_riley4(100, 100, "pb")) == pytest.approx(0.5)  # -6 dB


def test_absorption_air_iso9613():
    # Tableau de l'ISO 9613-1 à 20 °C, 50 % HR (dB/km)
    for f, attendu in ((500, 2.73), (1000, 4.66), (4000, 29.7), (8000, 105.0)):
        assert ph.absorption_air_db_m(f, 20, 50) * 1000 == pytest.approx(attendu, rel=0.02)


def test_celerite():
    assert ph.celerite(20) == pytest.approx(343.2, abs=0.1)


def test_images_nombre_et_premier_ordre():
    salle = ph.SalleBoite(10, 20, 5, lambda nom, f: np.ones_like(f))
    assert len(ph.images([1, 2, 3], salle, 1)) == 7
    assert len(ph.images([1, 2, 3], salle, 2)) == 25
    sol = [i for i in ph.images([1, 2, 3], salle, 1) if i.impacts == [("Sol", 1)]][0]
    assert np.allclose(sol.position, [1, 2, -3])
    assert np.allclose(sol.signes, [1, 1, -1])


def test_sol_rigide_double_la_pression_au_ras_du_sol():
    """Source et récepteur au sol rigide : la source et son image coïncident → +6 dB."""
    salle = ph.SalleBoite(1000, 1000, 1000, lambda nom, f: np.ones_like(f) * (nom == "Sol"))
    pt = np.array([[0, 500.0, 0.0]])
    s = [src(0, 10.0, 0.0)]
    libre = ph.pression(pt, s, [100])[0, 0]
    avec_sol = ph.pression(pt, s, [100], salle, 1)[0, 0]
    assert ph.db(avec_sol) - ph.db(libre) == pytest.approx(6.0206, abs=1e-6)


def test_salle_ouverte_egale_champ_libre():
    salle = ph.SalleBoite(20, 30, 8, lambda nom, f: np.zeros_like(f))
    pts = np.random.default_rng(0).uniform([-9, 1, 0.5], [9, 29, 7], (50, 3))
    s = [src(0, 2, 6)]
    assert np.allclose(ph.pression(pts, s, [80, 500], salle, 3), ph.pression(pts, s, [80, 500]))


def test_reflexion_speculaire():
    point, angle = ph.reflexion_speculaire([0, 0, 2], [4, 0, 2], 2, 0)
    assert np.allclose(point, [2, 0, 0])
    assert angle == pytest.approx(45.0)
    assert ph.reflexion_speculaire([0, 0, 2], [4, 0, -1], 2, 0) is None


def test_directivite_omni_par_defaut():
    d = ph.Directivite()
    u = np.array([[1, 0, 0], [0, -1, 0]], float)
    assert np.allclose(d.evaluer([100, 5000], u, np.array([0, 1, 0.]), np.array([0, 0, 1.]), 343), 1)


def test_directivite_ligne_verticale_nul_attendu():
    """Ligne de hauteur h : premier zéro quand h·sin(θ) = λ."""
    h, f, c = 1.0, 1000.0, 343.0
    theta = np.arcsin(c / f / h)
    u = np.array([[0, np.cos(theta), np.sin(theta)]])
    d = ph.Directivite(hauteur=h).evaluer([f], u, np.array([0, 1., 0]), np.array([0, 0, 1.]), c)
    assert abs(d[0, 0]) < 1e-12


def test_directivite_couverture_et_arriere():
    d = ph.Directivite(couverture_h=90, f_controle=100, rejet_arriere_db=-20)
    axe, haut = np.array([0, 1., 0]), np.array([0, 0, 1.])
    a = np.radians(45)
    u = np.array([[0, 1, 0], [np.sin(a), np.cos(a), 0], [0, -1, 0]], float)
    v = d.evaluer([1e6], u, axe, haut, 343)[0]  # très au-dessus de f_controle
    assert v[0] == pytest.approx(1.0)
    assert 20 * np.log10(v[1]) == pytest.approx(-6.0206 + 0.0, abs=0.1)  # demi-angle 45° → -6 dB
    assert 20 * np.log10(v[2]) == pytest.approx(-20, abs=0.01)
    basse = d.evaluer([1.0], u, axe, haut, 343)[0]  # très en dessous : omni
    assert np.allclose(basse, 1, atol=1e-3)


def test_end_fire_renforce_devant_attenue_derriere():
    """Deux subs omni en end-fire (écart d, délai d/c sur l'avant) : +6 dB devant."""
    c, d, f = 343.0, 1.0, 80.0
    s = [src(0, 0.0, 0), src(0, d, 0, delai_ms=d / c * 1000)]
    loin = 1e5  # champ lointain : écart de distance négligeable
    p = ph.pression(np.array([[0, loin, 0], [0, -loin, 0]]), s, [f], c=c)[0]
    une = ph.pression(np.array([[0, loin, 0]]), [src(0, 0.0, 0)], [f], c=c)[0, 0]
    assert ph.db(p[0]) - ph.db(une) == pytest.approx(6.02, abs=0.01)
    assert ph.db(p[1]) < ph.db(p[0]) - 3
