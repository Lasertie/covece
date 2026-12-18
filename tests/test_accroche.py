import numpy as np
import pytest

from covece import accroche, calcul, modele, optimisation
from covece.formats import composer


def flybar_test(**k):
    d = dict(nom="FB", masse_kg=20.0, profondeur=0.8, hauteur=0.07, cdg_profondeur=0.4,
             trous=[(str(i), 0.05 * i) for i in range(1, 16)], crochet=0.03,
             prises=[((0.05, 0.05), (0.75, 0.05))])
    d.update(k)
    return accroche.Flybar(**d)


def test_cdg_a_la_verticale_du_pivot():
    fb = flybar_test()
    e = accroche.etat(0.32, 28.0, 0.26, [1, 2, 3, 4], fb, True, trou="7")
    pivot = e.points["pivot"]
    g = accroche.tourner(e.cdg_local, e.basculement)
    p = accroche.tourner(pivot, e.basculement)
    assert abs(g[0] - p[0]) < 1e-9 and g[1] < p[1]


def test_trou_plus_arriere_bascule_vers_le_bas():
    fb = flybar_test()
    sites = [s for _, s in accroche.etat(0.32, 28.0, 0.26, [0, 0, 0], fb, True).sites_par_trou]
    assert all(b > a for a, b in zip(sites, sites[1:]))


def test_repartition_deux_points_symetrique():
    # un seul module droit, CdG au milieu des deux points : 50 / 50 à site nul
    fb = flybar_test(masse_kg=0.0, cdg_profondeur=0.4, prises=[((0.0, 0.0), (0.52, 0.0))])
    e = accroche.etat(0.32, 30.0, 0.26, [], fb, False, site=0.0)
    assert e.charge_avant_kg == pytest.approx(15.0)
    assert e.charge_arriere_kg == pytest.approx(15.0)


def test_repartition_somme_et_basculement():
    fb = flybar_test()
    e0 = accroche.etat(0.32, 28.0, 0.26, [2] * 7, fb, False, site=0.0)
    e1 = accroche.etat(0.32, 28.0, 0.26, [2] * 7, fb, False, site=6.0)
    assert e0.charge_avant_kg + e0.charge_arriere_kg == pytest.approx(e0.masse_kg)
    assert e0.masse_kg == pytest.approx(8 * 28 + 20)
    # basculer vers le bas recule le CdG (qui est sous les points) : l'avant se décharge
    assert e1.charge_avant_kg < e0.charge_avant_kg


def test_lire_flybar_synthetique(tmp_path):
    f = tmp_path / "flybarbarycentres_fb.txt"
    # valeurs inventées, au format de Composer (aucune donnée de Composer dans le dépôt)
    f.write_bytes("@ commentaire\r\n[pivotpositions]\r\n@ x\t|holes\t|capacity\r\n"
                  "60\t|1-2 VA\t|120000-480000\r\n75\t|1-2 VD\t|120000-480000\r\n"
                  "[offset]\r\n12\r\n[pivothookingpointdistance]\r\n25\r\n"
                  "[pickuppoints]\r\n40/55\t|510/48\r\n[fl]\r\n1|2|3|4\r\n".encode("latin-1"))
    d = composer.lire_flybar(f)
    assert [t.x_mm for t in d.trous] == [60, 75]
    assert d.trous[1].libelle == "1-2 VD"
    assert d.crochet_mm == 25 and d.decalage_mm == 12
    assert d.prises == [((40, 55), (510, 48))]


def test_lire_flybar_refuse_desordre(tmp_path):
    f = tmp_path / "flybarbarycentres_fb.txt"
    f.write_text("[pivotpositions]\n78|1\n64|2\n", encoding="latin-1")
    with pytest.raises(composer.ErreurFormat):
        composer.lire_flybar(f)


def cat_test():
    cat = calcul.catalogue()
    cat["MOD"] = modele.ModeleEnceinte("MOD", "module", 0.32, 0.72, 0.52, masse_kg=28.6,
                                       cdg_profondeur=0.26)
    cat["FB"] = modele.ModeleEnceinte("FB", "flybar", 0.07, 0.67, 0.8, 21.5, angles_permis=[],
                                      flybar=flybar_test())
    return cat


def test_site_impose_par_le_trou_dans_le_calcul():
    cat = cat_test()
    p = modele.projet_defaut()
    la = p.scenes[0].line_arrays[0]
    la.modele, la.flybar, la.accroche, la.trou = "MOD", "FB", modele.ACCROCHES[1], "9"
    la.site = 30.0  # ignoré en accroche 1 point
    lp = calcul.placer_line_arrays(p, cat)[0]
    assert lp.site == pytest.approx(lp.accroche.site_module1)
    assert lp.modules[0].site == pytest.approx(lp.site)
    assert lp.site != 30.0


def test_optimiseur_ameliore_et_respecte_la_repartition():
    cat = cat_test()
    p = modele.projet_defaut()
    la = p.scenes[0].line_arrays[0]
    la.modele, la.flybar, la.modules = "MOD", "FB", 10
    la.ajuster_angles()
    obj = optimisation.Objectif(4, 30, part_min=0.2)
    _, _, rms_avant = optimisation.profil_actuel(p, cat, la, obj)
    r = optimisation.optimiser(p, cat, la, obj)
    assert r.ecart_db < rms_avant
    assert r.contrainte_ok and min(r.accroche.repartition) >= 0.2 - 1e-9
    assert all(a in cat["MOD"].angles_permis for a in r.angles)
    # 1 point : le site proposé est exactement celui d'un trou
    la.accroche = modele.ACCROCHES[1]
    r1 = optimisation.optimiser(p, cat, la, obj)
    sites = dict(r1.accroche.sites_par_trou)
    assert r1.trou in sites and sites[r1.trou] == pytest.approx(r1.site)


def test_flybar_par_defaut():
    cat = calcul.catalogue()
    for n in ("DRK210", "DRK208", "DRK20"):
        cat[n] = modele.ModeleEnceinte(n, "flybar", 0.07, 0.6, 0.8, 20, angles_permis=[])
    cat["VIOL210"] = modele.ModeleEnceinte("VIOL210", "module", 0.32, 0.72, 0.52)
    assert calcul.flybar_par_defaut(cat, "VIOL210") == "DRK210"
    assert calcul.flybar_par_defaut(cat, "Module générique") == modele.AUCUN_FLYBAR
    assert np.isfinite(len(calcul.flybars_compatibles(cat, "VIOL210")))


def test_deux_points_chaine_detendue_suit_l_equilibre():
    # array très courbé : à site demandé fortement vers le bas, le CdG passe derrière le
    # point arrière ; la chaîne avant se détend et l'ensemble pend sur le point arrière
    fb = flybar_test()
    e = accroche.etat(0.32, 28.0, 0.26, [1, 2, 3, 5, 7, 10, 10, 10], fb, False, site=20.0)
    assert e.point_detendu == "avant"
    assert e.charge_avant_kg == 0 and e.charge_arriere_kg == pytest.approx(e.masse_kg)
    g = accroche.tourner(e.cdg_local, e.basculement)
    r = accroche.tourner(e.points["arriere"], e.basculement)
    assert abs(g[0] - r[0]) < 1e-9 and e.site_module1 != pytest.approx(20.0)
    assert e.site_demande == 20.0


def test_site_reel_utilise_par_le_calcul_en_deux_points():
    cat = cat_test()
    p = modele.projet_defaut()
    la = p.scenes[0].line_arrays[0]
    la.modele, la.flybar, la.modules = "MOD", "FB", 9
    la.angles = [1, 2, 3, 5, 7, 10, 10, 10]
    la.site = 20.0
    lp = calcul.placer_line_arrays(p, cat)[0]
    assert lp.accroche.point_detendu is not None
    assert lp.modules[0].site == pytest.approx(lp.accroche.site_module1)
    la.site = 2.0  # répartition possible : le site réglé est conservé
    lp = calcul.placer_line_arrays(p, cat)[0]
    assert lp.accroche.point_detendu is None
    assert lp.modules[0].site == pytest.approx(2.0)


def test_flybar_sans_points_avant_arriere_pend_sur_le_pivot():
    cat = cat_test()
    cat["FB"].flybar.prises = []
    p = modele.projet_defaut()
    la = p.scenes[0].line_arrays[0]
    la.modele, la.flybar, la.modules = "MOD", "FB", 4
    la.angles, la.site = [5, 0, 2], -5.0
    assert calcul.accroches_possibles(cat, la) == [modele.ACCROCHES[1]]
    lp = calcul.placer_line_arrays(p, cat)[0]
    assert lp.accroche.trou is not None  # site imposé par le poids, même en « site libre »
    changes = calcul.normaliser_accroches(p, cat)
    assert changes and la.accroche == modele.ACCROCHES[1]
    assert la.trou == accroche.TROU_NIVEAU
    e = calcul.placer_line_arrays(p, cat)[0].accroche
    assert la.site == pytest.approx(e.site_module1, abs=0.01)
    assert calcul.normaliser_accroches(p, cat) == []  # stable


def test_trou_auto_met_le_flybar_de_niveau():
    # trous tous les 5 cm : le meilleur laisse moins d'un pas d'inclinaison
    fb = flybar_test(trous=[(str(i), 0.05 * i) for i in range(1, 16)])
    for af in (0.0, 5.0):
        e = accroche.etat(0.32, 28.0, 0.26, [1, 2, 3, 4], fb, True, trou=accroche.TROU_NIVEAU,
                          angle_flybar=af)
        autres = [abs(s - af) for _, s in e.sites_par_trou]
        assert abs(e.basculement) == pytest.approx(min(autres))
        assert e.trou_auto and e.site_module1 == pytest.approx(af + e.basculement)
        assert abs(e.basculement) < 3


def test_optimiseur_trouve_le_meilleur_a_site_fixe():
    """Contrôle par recherche exhaustive : au site trouvé, aucune combinaison d'angles
    permis ne fait mieux que la proposition (critère de l'optimiseur)."""
    import itertools
    from covece import calcul, modele, optimisation
    p = modele.projet_defaut()
    sc = p.scenes[0]
    la = sc.line_arrays[0]
    la.modules, la.flybar = 4, modele.AUCUN_FLYBAR
    la.ajuster_angles()
    cat = calcul.catalogue()
    obj = optimisation.Objectif(4.0, 30.0, forme_j=False)
    prop = optimisation.optimiser(p, cat, la, obj, scene=sc)
    ev = optimisation.Evaluateur(p, cat, la, obj, sc)
    permis = sorted(set(calcul.modele_de(cat, la.modele, "module").angles_permis or range(11)))
    meilleur = min(ev.score(prop.site, list(a))[0]
                   for a in itertools.product(permis, repeat=la.modules - 1))
    assert prop.score <= meilleur + 1e-9


def test_forme_j_optimum_exhaustif_et_monotone():
    """Avec forme_j, la proposition est croissante et égale l'optimum exhaustif des formes
    croissantes au site trouvé."""
    import itertools
    from covece import calcul, modele, optimisation
    p = modele.projet_defaut()
    sc = p.scenes[0]
    la = sc.line_arrays[0]
    la.modules, la.flybar, la.angles = 5, modele.AUCUN_FLYBAR, [6.0, 0.0, 3.0, 1.0]
    cat = calcul.catalogue()
    obj = optimisation.Objectif(4.0, 30.0, forme_j=True)
    prop = optimisation.optimiser(p, cat, la, obj, scene=sc)
    assert all(b >= a for a, b in zip(prop.angles, prop.angles[1:]))
    ev = optimisation.Evaluateur(p, cat, la, obj, sc)
    permis = sorted(set(calcul.modele_de(cat, la.modele, "module").angles_permis or range(11)))
    meilleur = min(ev.score(prop.site, list(a))[0]
                   for a in itertools.combinations_with_replacement(permis, la.modules - 1))
    assert prop.score <= meilleur + 1e-9
