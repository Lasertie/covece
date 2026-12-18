import numpy as np
import pytest

from covece import geometrie as g


def test_line_array_droit():
    mods = g.placer_modules([0, 0, 10], 0, 0, [0.5] * 4, [0, 0, 0])
    assert np.allclose(mods[-1].bas_avant, [0, 0, 8])
    for m in mods:
        assert np.allclose(m.axe, [0, 1, 0])
        assert np.allclose(m.haut, [0, 0, 1])
    assert np.allclose(mods[0].centre, [0, 0, 9.75])


def test_angles_cumules_et_faces_jointives():
    mods = g.placer_modules([1, 2, 10], 30, 2, [0.4] * 4, [1, 2, 3])
    assert [m.site for m in mods] == [2, 3, 5, 8]
    for a, b in zip(mods, mods[1:]):
        assert np.allclose(a.bas_avant, b.haut_avant)
    for m in mods:
        assert np.linalg.norm(m.bas_avant - m.haut_avant) == pytest.approx(0.4)
        assert np.dot(m.axe, m.haut) == pytest.approx(0)
        t = np.radians(m.site)
        assert m.axe[2] == pytest.approx(-np.sin(t))


def test_azimut():
    assert np.allclose(g.rotation_azimut(90), [1, 0, 0])
    m = g.placer_modules([0, 0, 5], -90, 0, [0.3], [])[0]
    assert np.allclose(m.axe, [-1, 0, 0])


def test_nombre_d_angles_controle():
    with pytest.raises(ValueError):
        g.placer_modules([0, 0, 5], 0, 0, [0.3] * 3, [1])


def test_proposition_angles_croissants_et_permis():
    site, angles = g.proposer_angles([0, 0, 9], [0.35] * 8, 1.6, 5, 35,
                                     angles_permis=[0, 1, 2, 3, 4, 5, 6, 7, 8, 9, 10])
    assert len(angles) == 7
    assert all(a in range(11) for a in angles)
    assert 0 < site < 20
    assert angles[-1] >= angles[0]  # plus d'ouverture vers le bas
