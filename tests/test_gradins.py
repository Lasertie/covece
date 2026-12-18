"""Gradins : rampe pleine qui réfléchit et cache le bas des murs (cas connus)."""
import numpy as np

from covece import calcul, modele, physique


def _salle(seulement=None, gradins=(10.0, 30.0)):
    """Salle 20 × 40 × 15 m ; seule la surface `seulement` réfléchit (coefficient 1)."""
    def refl(nom, f):
        return np.ones(len(f)) if nom == seulement else np.zeros(len(f))
    return physique.SalleBoite(20.0, 40.0, 15.0, refl, gradins)


def _omni(pos):
    return physique.Source(position=np.array(pos, float))


def test_reflexion_sur_la_rampe_egale_source_image():
    """Seule la rampe réfléchit : p = direct + image miroir par rapport au plan."""
    salle = _salle("Gradins")
    src = np.array([0.0, 2.0, 6.0])
    pt = np.array([[1.0, 25.0, 15 * np.tan(np.radians(30)) + 1.6]])
    f, c = 100.0, 343.0
    p = physique.pression(pt, [_omni(src)], [f], salle, 1, c)
    p0, n = salle.plan_gradins()
    img = src - 2 * ((src - p0) @ n) * n
    k = 2 * np.pi * f / c
    attendu = sum(np.exp(-1j * k * r) / r for r in
                  (np.linalg.norm(pt[0] - src), np.linalg.norm(pt[0] - img)))
    assert abs(p[0, 0] - attendu) < 1e-9


def test_sol_plat_cache_sous_les_gradins():
    """Sur les gradins, la réflexion du sol plat (impact sous la rampe) disparaît ;
    devant les gradins, elle reste."""
    salle = _salle("Sol")
    src = [0.0, 2.0, 6.0]
    loin = np.array([[0.0, 30.0, 20 * np.tan(np.radians(30)) + 1.6]])
    pres = np.array([[0.0, 6.0, 1.6]])
    f = [100.0]
    direct = physique.pression(np.vstack([loin, pres]), [_omni(src)], f, None, 0)
    avec = physique.pression(np.vstack([loin, pres]), [_omni(src)], f, salle, 1)
    assert abs(avec[0, 0] - direct[0, 0]) < 1e-12
    assert abs(avec[0, 1] - direct[0, 1]) > 1e-3


def test_impact_sur_la_rampe_et_angles_egaux():
    salle = _salle("Gradins")
    src = np.array([2.0, 3.0, 7.0])
    pt = np.array([[-3.0, 28.0, 12.0]])
    img = [i for i in physique.images(src, salle, 1) if i.plan is not None][0]
    q = physique.impact_ordre1(src, img, pt)[0]
    p0, n = img.plan
    assert abs((q - p0) @ n) < 1e-9
    assert physique.reflexion_valide(salle, src, img, pt)[0]
    a1 = (src - q) / np.linalg.norm(src - q)
    a2 = (pt[0] - q) / np.linalg.norm(pt[0] - q)
    assert abs(a1 @ n - a2 @ n) < 1e-9


def test_sans_pente_rien_ne_change():
    pts = np.array([[1.0, 20.0, 1.6], [-4.0, 33.0, 1.6]])
    a = physique.pression(pts, [_omni([0, 2, 6])], [125.0], _salle("Sol", None), 2)
    b = physique.pression(pts, [_omni([0, 2, 6])], [125.0], _salle("Sol", (10.0, 0.0)), 2)
    assert np.allclose(a, b)


def test_points_sous_les_gradins_exclus():
    p = modele.projet_defaut()
    p.salle.gradin_debut, p.salle.gradin_pente = 10.0, 20.0
    h = np.tan(np.radians(20)) * 20
    pts = np.array([[0.0, 30.0, h - 0.5], [0.0, 30.0, h + 0.5], [0.0, 10.0, 0.5]])
    assert list(calcul.dans_obstacles(p, pts)) == [True, False, False]
    assert calcul.salle_physique(p).gradins == (10.0, 20.0)
    noms = [t.surface for t in calcul.trajets(p, np.array([0.0, 2.0, 7.0]),
                                             np.array([0.0, 32.0, 22 * np.tan(np.radians(20)) + 1.6]))]
    assert "Gradins" in noms and "Sol" not in noms
