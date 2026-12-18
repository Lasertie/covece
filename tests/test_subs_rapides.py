"""Configuration rapide des subs : cas à réponse connue (champ libre, caissons omni)."""
import numpy as np
import pytest

from covece import calcul, modele, subs_rapides as sr


def _projet(subs):
    p = modele.projet_defaut()
    p.salle.ordre = 0
    p.reglages.absorption_air = False
    sc = p.scenes[0]
    sc.line_arrays.clear()
    sc.enceintes.clear()
    sc.subs = subs
    return p, sc


def _niveaux(p, sc, f, distances):
    """Niveau (dB) aux points de l'axe de la scène, à 1,2 m, pour chaque distance (+ devant)."""
    cat = calcul.catalogue()
    pts = [calcul.vers_salle(sc, 0.0, 9.4 + d, 1.2) for d in distances]
    r = calcul.calculer(p, cat, np.array(pts), [f], "sub")
    return 20 * np.log10(np.abs(r.total[0]))


def _construire(**k):
    cat = calcul.catalogue()
    pr = sr.Params(**k)
    return sr.construire(pr, cat[pr.modele], 343.0)


def test_seul_et_ligne():
    assert len(_construire(config="seul").subs) == 1
    s = _construire(config="normal", colonnes=4, ecart=0.3).subs
    m = calcul.catalogue()["Sub générique"]
    xs = [x.x for x in s]
    assert len(s) == 4 and abs(sum(xs)) < 1e-9
    assert xs[1] - xs[0] == pytest.approx(m.largeur + 0.3, abs=1e-3)
    assert all(x.delai_ms == 0 and not x.inverse for x in s)


def test_cardioide_rejet_arriere():
    res = _construire(config="cardio", colonnes=1, cardio_pile=True)
    avant, arriere = res.subs
    assert arriere.azimut == 180 and arriere.inverse and not avant.inverse
    p, sc = _projet(res.subs)
    p.reglages.temperature = 20.0
    c = calcul.celerite(p)
    m = calcul.catalogue()["Sub générique"]
    arriere.delai_ms = m.profondeur / c * 1000  # délai exact pour la célérité du projet
    seul, sc1 = _projet([modele.Sub(x=avant.x, y=avant.y, z=avant.z)])
    for f in (40.0, 63.0, 80.0):
        card = _niveaux(p, sc, f, [30.0, -30.0])
        ref = _niveaux(seul, sc1, f, [30.0, -30.0])
        assert card[1] - ref[1] < -25  # derrière : annulation (champ lointain, dans l'axe)
        assert card[0] - ref[0] > -3  # devant : pas d'annulation à ces fréquences


@pytest.mark.parametrize("gain, attendu", [(0.0, -6.0), (20 * np.log10(2), None)])
def test_cardioide_en_ligne(gain, attendu):
    """2 subs face au public, 1 retourné au milieu : derrière, |2 − g| / 2 (−6 dB à gain
    égal), annulation si le retourné a +6 dB."""
    p0 = modele.projet_defaut()
    c = calcul.celerite(p0)
    res = sr.construire(sr.Params(config="cardio", colonnes=2, gain_retourne_db=gain),
                        calcul.catalogue()["Sub générique"], c)
    s1, r, s2 = res.subs
    assert (s1.inverse, r.inverse, s2.inverse) == (False, True, False)
    assert r.azimut == 180 and r.x == pytest.approx((s1.x + s2.x) / 2) and r.y == s1.y
    assert r.gain_db == pytest.approx(gain)
    p, sc = _projet(res.subs)
    ref, sc1 = _projet([s1, s2])
    for f in (40.0, 63.0, 80.0):
        ecart = _niveaux(p, sc, f, [-30.0])[0] - _niveaux(ref, sc1, f, [-30.0])[0]
        if attendu is None:
            assert ecart < -25
        else:
            assert ecart == pytest.approx(attendu, abs=1.0)


def test_un_clic_cardio_garde_trois_caissons():
    p = modele.projet_defaut()
    sc = p.scenes[0]
    sc.subs.append(modele.Sub(x=0.0, y=9.4))
    assert sr.un_clic(sc, "cardio").colonnes == 2  # 3 subs → 2 + 1 retourné
    sc.subs = sc.subs[:1]
    assert sr.un_clic(sc, "cardio").colonnes == 2


def test_end_fire_somme_en_phase_devant():
    p0 = modele.projet_defaut()
    c = calcul.celerite(p0)
    res = sr.construire(sr.Params(config="endfire", colonnes=1, rangees=4, f_visee=80.0),
                        calcul.catalogue()["Sub générique"], c)
    assert len(res.subs) == 4
    ys = sorted(s.y for s in res.subs)
    assert ys[1] - ys[0] == pytest.approx(c / 320, abs=1e-3)
    p, sc = _projet(res.subs)
    seul, sc1 = _projet([modele.Sub(x=0.0, y=9.4, z=res.subs[0].z)])
    for f in (50.0, 80.0, 100.0):
        ef = _niveaux(p, sc, f, [40.0, -40.0])
        ref = _niveaux(seul, sc1, f, [40.0, -40.0])
        assert ef[0] - ref[0] == pytest.approx(20 * np.log10(4), abs=0.5)  # 4 en phase
    ef = _niveaux(p, sc, 80.0, [40.0, -40.0])
    assert ef[1] - ef[0] < -20  # rejet arrière à la fréquence visée


def test_arc_delais_symetriques():
    s = _construire(config="arc", colonnes=5, ouverture=60.0).subs
    d = [x.delai_ms for x in s]
    assert d[2] == 0 and d[0] == d[4] > d[1] == d[3] > 0
    # bord : recul = R(1 − cos 30°), R = demi-largeur / sin 30°
    m = calcul.catalogue()["Sub générique"]
    w = 2 * (m.largeur + 0.3)
    assert d[0] == pytest.approx(2 * w * (1 - np.cos(np.radians(30))) / 343 * 1000, abs=1e-3)


class _Ligne:
    def __init__(self, conf, subs, att, mode, delais, ecarts):
        self.conf, self.subs, self.attenuation_hz, self.mode_delai = conf, subs, att, mode
        self.delais_ms, self.ecarts_mm = delais, ecarts


class _Table:  # valeurs inventées (aucune donnée de Composer dans le dépôt)
    lignes = [_Ligne("ef", 2, 70.0, 1, [4.0], [1250.0]), _Ligne("ef", 4, 70.0, 1, [4.0], [1250.0]),
              _Ligne("crd", None, 45.0, None, [2.5], []),
              _Ligne("ln", 4, 63.0, 1, [1.0, 0.0, 0.0, 1.0], [0.0, 400.0, 400.0, 400.0])]


def test_options_composer():
    ef = sr.options_composer(_Table, "endfire")
    assert len(ef) == 1 and ef[0][1] == {"ecart_rangees": 1.25, "delai_rangees_ms": 4.0}
    assert sr.options_composer(_Table, "cardio")[0][1] == {"delai_cardio_ms": 2.5}
    assert sr.options_composer(_Table, "arc", 5) == []
    lab, arc = sr.options_composer(_Table, "arc", 4)[0]
    s = _construire(config="arc", **arc).subs
    m = calcul.catalogue()["Sub générique"]
    assert [x.delai_ms for x in s] == [1.0, 0.0, 0.0, 1.0]
    assert s[1].x - s[0].x == pytest.approx(m.largeur + 0.4, abs=1e-3)
    s = _construire(config="endfire", rangees=2, colonnes=1, **ef[0][1]).subs
    assert [x.delai_ms for x in s] == [0.0, 4.0] and s[1].y - s[0].y == pytest.approx(1.25)
