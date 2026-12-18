import numpy as np

from covece import calcul, modele, obstacles, physique


def boite_mur():
    # mur de 0,2 m d'épaisseur, 20 m de large, 3 m de haut, centré en y = 10
    return obstacles.Boite([0, 10, 1.5], [10, 0.1, 1.5])


def test_trajet_libre_non_modifie():
    f = obstacles.facteur_trajet([0, 0, 5], np.array([[0, 20, 5]]), [boite_mur()], [1000], 343)
    assert f is None  # passe au-dessus du mur


def test_maekawa_valeurs_connues():
    # N = 0 (rasant) : 10·log10(3) ≈ 4,8 dB ; N grand : plafond 20 dB
    f0 = obstacles.facteur_maekawa(np.array([0.0]), [1000], 343)
    assert abs(physique.db(f0[0, 0]) + 10 * np.log10(3)) < 1e-9
    f1 = obstacles.facteur_maekawa(np.array([10.0]), [1000], 343)
    assert abs(physique.db(f1[0, 0]) + obstacles.A_MAX_DB) < 1e-9


def test_mur_attenue_plus_en_aigu():
    b = boite_mur()
    f = obstacles.facteur_trajet([0, 0, 1], np.array([[0, 20, 1]]), [b], [100, 4000], 343)
    a = -physique.db(np.abs(f[:, 0]))
    assert 4.7 < a[0] < a[1] <= obstacles.A_MAX_DB + 1e-9
    # détour par-dessus les deux arêtes du mur épais de 0,2 m : δ = 2·√(9,9² + 2²) + 0,2 − 20
    delta = 2 * np.hypot(9.9, 2) + 0.2 - 20
    n = 2 * delta * 100 / 343
    assert abs(a[0] - 10 * np.log10(3 + 20 * n)) < 1e-4


def test_detour_par_le_cote_si_plus_court():
    # poteau étroit et haut : on contourne par le côté
    b = obstacles.Boite([0, 10, 10], [0.2, 0.2, 10])
    la, lb = b.vers_local(np.array([[0, 0, 1.0]])), b.vers_local(np.array([[0, 20, 1.0]]))
    bloque, t0, t1 = obstacles.traversee(la, lb, b.demi)
    assert bloque[0]
    d = obstacles.detour(la, lb, b.demi, t0, t1)[0]
    # par le côté, en passant les deux arêtes verticales du poteau de 0,4 m
    assert abs(d - (2 * np.hypot(9.8, 0.2) + 0.4 - 20)) < 1e-6


def test_rotation_de_l_obstacle():
    # boîte longue en x tournée de 90° : elle barre alors l'axe x, pas l'axe y
    b = obstacles.Boite([0, 0, 1], [5, 0.1, 1], rotation=90)
    assert b.contient(np.array([0, 4, 1]))
    assert not b.contient(np.array([4, 0, 1]))


def test_projet_obstacle_masque_la_carte():
    p = modele.projet_defaut()
    p.salle.ordre = 0
    for sc in p.scenes:
        sc.subs = []
        sc.enceintes = []  # front fills : ils passeraient à côté de l'obstacle
    cat = calcul.catalogue()
    pt = np.array([[-7, 30, 1.6]])
    sans = calcul.calculer(p, cat, pt, [2000]).niveau_db()[0]
    p.obstacles.append(modele.Obstacle(x=-7, y=20, z=0, largeur=4, profondeur=1, hauteur=12))
    avec = calcul.calculer(p, cat, pt, [2000]).niveau_db()[0]
    assert avec < sans - 5
    assert calcul.dans_obstacles(p, np.array([[-7, 20, 1]]))[0]


def test_reflexion_premier_ordre_masquee():
    p = modele.projet_defaut()
    p.obstacles.append(modele.Obstacle(x=14, y=15, z=0, largeur=1, profondeur=30, hauteur=12))
    tr = {t.surface: t for t in calcul.trajets(p, [7, 8, 8], [7, 30, 1.6])}
    assert tr["Mur droit"].masque and not tr["Direct"].masque
    assert tr["Mur droit"].attenuation_db[1000] < tr["Mur gauche"].attenuation_db[1000] - 3
