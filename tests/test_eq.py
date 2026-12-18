"""Égalisation : cas connus (filtres exacts) et choix de préréglage sur une table INVENTÉE
(aucune donnée de Composer dans le dépôt)."""
import numpy as np
import pytest

from covece import eq, physique
from covece.formats import composer


def db(h):
    return 20 * np.log10(np.abs(h))


def test_cloche_gain_au_centre_et_neutre_loin():
    f = eq.filtre_defaut("Cloche", 1000, 6.0, 2.0)
    h = eq.reponse([f], [1000.0, 10.0, 100000.0])
    assert db(h[0]) == pytest.approx(6.0, abs=1e-9)
    assert abs(db(h[1])) < 0.01 and abs(db(h[2])) < 0.01


def test_plateaux_et_coupures():
    grave = eq.filtre_defaut("Plateau grave", 200, -4.0, 0.707)
    aigu = eq.filtre_defaut("Plateau aigu", 5000, 3.0, 0.707)
    hg = eq.reponse([grave], [1.0, 200.0, 1e6])
    ha = eq.reponse([aigu], [1.0, 5000.0, 1e7])
    assert db(hg[0]) == pytest.approx(-4.0, abs=0.01) and db(hg[1]) == pytest.approx(-2.0, abs=1e-9)
    assert abs(db(hg[2])) < 0.01
    assert db(ha[2]) == pytest.approx(3.0, abs=0.01) and db(ha[1]) == pytest.approx(1.5, abs=1e-9)
    ph = eq.filtre_defaut("Passe-haut", 80, 0, 1 / np.sqrt(2))
    pb = eq.filtre_defaut("Passe-bas", 80, 0, 1 / np.sqrt(2))
    assert db(eq.reponse([ph], [80.0]))[0] == pytest.approx(-3.0103, abs=1e-3)
    assert db(eq.reponse([pb], [80.0]))[0] == pytest.approx(-3.0103, abs=1e-3)
    # Butterworth : somme des puissances = 1 à toute fréquence
    f = np.geomspace(10, 1000, 50)
    assert np.allclose(np.abs(eq.reponse([ph], f)) ** 2 + np.abs(eq.reponse([pb], f)) ** 2, 1)


def test_filtre_inactif_et_invalide():
    f = eq.filtre_defaut("Cloche", 1000, 12.0, 1.0, actif=False)
    assert np.allclose(eq.reponse([f], [1000.0]), 1)
    with pytest.raises(ValueError):
        eq.reponse([eq.filtre_defaut("Cloche", -5)], [100.0])


def test_eq_dans_la_source():
    """+6 dB à 1 kHz sur la source : pression doublée en ce point de fréquence."""
    s0 = physique.Source(np.zeros(3))
    s1 = physique.Source(np.zeros(3), eq=[eq.filtre_defaut("Cloche", 1000, 20 * np.log10(2), 1)])
    pt = np.array([[0.0, 5.0, 0.0]])
    p0 = physique.pression(pt, [s0], [1000.0])
    p1 = physique.pression(pt, [s1], [1000.0])
    assert abs(p1[0, 0] / p0[0, 0]) == pytest.approx(2.0, rel=1e-12)


def test_presets_par_module(tmp_path):
    t = tmp_path / "equalizations_test.txt"
    t.write_text("@ modules number|angle values\t|equ values \r\n\r\n"
                 "1-4\t\t|0-2\t\t|X-1\r\n1-4\t\t|3-10\t\t|Y-2\r\n5-8\t\t|0-10\t\t|Z-3\r\n",
                 encoding="latin-1")
    table = composer.lire_eq(t)
    res = eq.presets_composer(table, 4, [1.0, 2.0, 5.0], angle_flybar=4.0)
    assert [r.code for r in res] == ["Y-2", "X-1", "X-1", "Y-2"]
    assert [r.angle for r in res] == [4.0, 1.0, 2.0, 5.0]
    res = eq.presets_composer(table, 6, [0, 0, 0, 0, 0])
    assert {r.code for r in res} == {"Z-3"}
