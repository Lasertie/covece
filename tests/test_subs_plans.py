import json

import numpy as np
import pytest

from covece import calcul, modele, physique


def projet_subs(subs):
    p = modele.projet_defaut()
    p.salle.ordre = 0
    p.reglages.absorption_air = False
    p.reglages.croisement = False
    sc = p.scenes[0]
    sc.line_arrays, sc.subs, sc.enceintes = [], subs, []
    return p


def niveau(p, point, f):
    return calcul.calculer(p, calcul.catalogue(), np.array([point]), [f]).niveau_db()[0]


def test_centre_acoustique_en_face_avant():
    cat = calcul.catalogue()
    m = cat["Sub générique"]
    c = calcul.centre_acoustique_sub(m, [0, 5, 0.3], 180)
    assert np.allclose(c, [0, 5 - m.profondeur / 2, 0.3])


def test_cardioide_par_retournement_delai_et_polarite():
    """Deux caissons omnidirectionnels, l'arrière retourné, inversé et retardé du temps
    de parcours entre centres acoustiques : annulation derrière, somme devant."""
    m = calcul.catalogue()["Sub générique"]
    c = physique.celerite(20)
    avant = modele.Sub(nom="A", x=0, y=10, z=0.3)
    arriere = modele.Sub(nom="B", x=0, y=10 - m.profondeur, z=0.3, azimut=180, inverse=True)
    ecart = np.linalg.norm(calcul.centre_acoustique_sub(m, [0, 10, 0.3], 0)
                           - calcul.centre_acoustique_sub(m, [0, arriere.y, 0.3], 180))
    arriere.delai_ms = ecart / c * 1000
    p = projet_subs([avant, arriere])
    for f in (50, 63, 80):
        devant = niveau(p, [0, 60, 0.3], f)
        derriere = niveau(p, [0, -40, 0.3], f)
        assert devant - derriere > 25
    seul = projet_subs([modele.Sub(nom="A", x=0, y=10, z=0.3)])
    assert niveau(p, [0, -40, 0.3], 63) < niveau(seul, [0, -40, 0.3], 63) - 25


def test_rejet_arriere_d_un_caisson():
    s = modele.Sub(x=0, y=10, z=0.3, rejet_arriere_db=-6)
    p = projet_subs([s])
    devant = niveau(p, [0, 50, 0.3], 63)
    derriere = niveau(p, [0, -30, 0.3], 63)
    # mêmes distances au centre acoustique à 0,4 m près ; écart attendu ≈ 6 dB
    assert 5.0 < devant - derriere < 7.5


def test_directivite_360_avec_rejet_toutes_frequences():
    d = physique.Directivite(0, 360, 0.0, -6)
    u = np.array([[0, 1.0, 0], [0, -1.0, 0], [1.0, 0, 0]])
    v = d.evaluer([30, 3000], u, np.array([0, 1.0, 0]), np.array([0, 0, 1.0]), 343)
    assert np.allclose(v[:, 0], 1) and np.allclose(20 * np.log10(v[:, 1]), -6)
    assert np.all((v[:, 2] < 1) & (v[:, 2] > v[:, 1]))


def test_plans_positions_et_grilles():
    p = modele.projet_defaut()
    pl = modele.PlanCoupe(balayage=True, debut=-5, fin=30, pas=1.0)
    pos = calcul.positions_plan(p, pl)
    assert pos[0] == 0 and pos[-1] == p.salle.hauteur
    pl2 = modele.PlanCoupe(orientation=modele.ORIENTATIONS[1], position=15)
    u, v, pts, o, du, dv = calcul.grille_plan(p, pl2)
    assert np.allclose(pts[..., 1], 15)
    assert pts.shape == (len(v), len(u), 3)
    assert np.allclose(pts[0, 1] - pts[0, 0], du * pl2.resolution)


def test_plans_suivent_l_auditeur():
    p = modele.projet_defaut()
    p.auditeur.x, p.auditeur.y, p.auditeur.oreille = 3.0, 17.0, 1.5
    attendu = [calcul.point_auditeur(p)[2], 17.0, 3.0]
    for o, z in zip(modele.ORIENTATIONS, attendu):
        pl = modele.PlanCoupe(orientation=o, position=8.0, balayage=True,
                              suivre_auditeur=True)
        assert calcul.positions_plan(p, pl).tolist() == [z]  # balayage ignoré
        u, v, pts, *_ = calcul.grille_plan(p, pl, z)
        assert np.allclose(pts[..., [2, 1, 0][modele.ORIENTATIONS.index(o)]], z)
    p.auditeur.y = 25.0  # le plan vertical face à la scène suit
    pl = modele.PlanCoupe(orientation=modele.ORIENTATIONS[1], suivre_auditeur=True)
    assert calcul.positions_plan(p, pl).tolist() == [25.0]


def test_volume_et_tranches():
    """Les couches du volume valent le calcul direct aux mêmes points ; une tranche entre
    deux couches est leur interpolation ; formes et origines selon l'orientation."""
    from covece.ui.plans import calcul_volume, tranche
    from covece.ui.vue3d import couleurs_rgba
    p = modele.projet_defaut()
    p.salle.ordre = 0
    p.salle.largeur, p.salle.profondeur, p.salle.hauteur = 10.0, 14.0, 6.0
    p.plans = [modele.PlanCoupe(resolution=2.0)]
    cat, f = calcul.catalogue(), [500.0]
    vol = calcul_volume(p, cat, f, "tout", False)
    x, y, z, val = vol["x"], vol["y"], vol["z"], vol["valeurs"]
    assert vol["pas"] == 2.0 and val.shape == (len(z), len(y), len(x))
    gx, gy = np.meshgrid(x, y)
    pts = np.stack([gx, gy, np.full(gx.shape, z[1])], -1).reshape(-1, 3)
    direct = calcul.calculer(p, cat, pts, f, "tout").niveau_db().reshape(gx.shape)
    assert np.allclose(val[1], direct, atol=1e-3)
    rgb, fini = couleurs_rgba(val, "CET-R4", (float(np.nanmin(val)), float(np.nanmax(val))))
    attendus = [((len(x), len(y)), (x[0], y[0], 3.0)), ((len(x), len(z)), (x[0], 3.0, z[0])),
                ((len(y), len(z)), (3.0, y[0], z[0]))]
    for o, (forme, origine) in zip(modele.ORIENTATIONS, attendus):
        c, fi, org, du, dv = tranche(vol, rgb, fini, o, 3.0)  # entre deux couches (2 et 4 m)
        assert c.shape == forme + (3,) and fi.shape == forme
        assert np.allclose(org, origine) and np.isclose(np.linalg.norm(du), 2.0)
    c, *_ = tranche(vol, rgb, fini, modele.ORIENTATIONS[0], 3.0)
    moyenne = (rgb[1].astype(float) + rgb[2]) / 2
    assert np.abs(c.astype(float) - moyenne.swapaxes(0, 1)).max() <= 1


def test_categories_de_sources():
    p = modele.projet_defaut()
    cat = calcul.catalogue()
    n = {c: len(calcul.sources(p, cat, {c})) for c in calcul.CATEGORIES}
    assert n["ff"] == 2 and n["sub"] == 2 and n["la"] > 2
    assert len(calcul.sources(p, cat, "la")) == n["la"] + n["ff"]  # ancien sens gardé
    assert len(calcul.sources(p, cat, {"la", "sub"})) == n["la"] + n["sub"]
    assert len(calcul.sources(p, cat, "tout")) == sum(n.values())


def test_projet_v2_aller_retour_et_lecture_v1(tmp_path):
    p = modele.projet_defaut()
    p.obstacles.append(modele.Obstacle(nom="Régie"))
    p.plans.append(modele.PlanCoupe(nom="Balayage", balayage=True))
    f = tmp_path / "p.scene.json"
    p.enregistrer(f)
    q = modele.Projet.ouvrir(f)
    assert q.vers_dict() == p.vers_dict()
    d = json.loads(f.read_text())
    d["version"] = 1
    del d["obstacles"], d["plans"]
    assert modele.Projet.depuis_dict(d).obstacles == []
    d["version"] = 99
    with pytest.raises(ValueError):
        modele.Projet.depuis_dict(d)
