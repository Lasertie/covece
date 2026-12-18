import zipfile

import numpy as np
import pytest

from covece import calcul, modele, physique
from covece.formats import mesures, mvr


def test_projet_defaut_deux_la_deux_subs():
    p = modele.projet_defaut()
    sc = p.scenes[0]
    assert len(sc.line_arrays) == 2 and len(sc.subs) == 2
    assert all(la.z > 3 for la in sc.line_arrays)
    assert all(s.z < 1 for s in sc.subs)
    assert sc.line_arrays[0].x < 0 < sc.line_arrays[1].x
    assert abs(sc.subs[0].x) < 2 and abs(sc.subs[1].x) < 2


def test_json_aller_retour(tmp_path):
    p = modele.projet_defaut()
    p.scenes[0].line_arrays[0].angles[2] = 7.5
    p.mesures.append(modele.Mesure(nom="M1", fichier="/x.txt"))
    f = tmp_path / "p.json"
    p.enregistrer(f)
    q = modele.Projet.ouvrir(f)
    assert q == p


def test_json_champ_inconnu_refuse():
    d = modele.projet_defaut().vers_dict()
    d["salle"]["volume"] = 3
    with pytest.raises(ValueError, match="volume"):
        modele.Projet.depuis_dict(d)


def test_angles_ajustes_au_nombre_de_modules():
    la = modele.LineArray(modules=4, angles=[1, 2])
    assert la.angles == [1, 2, 2]
    la.modules = 2
    la.ajuster_angles()
    assert la.angles == [1]


def test_symetrie_du_projet_defaut():
    """Projet symétrique : niveaux identiques en (x, y) et (-x, y)."""
    p = modele.projet_defaut()
    cat = calcul.catalogue()
    pts = np.array([[5.0, 20, 1.6], [-5.0, 20, 1.6]])
    r = calcul.calculer(p, cat, pts, np.array([125.0, 1000.0]))
    n = r.niveau_db()
    assert n[0] == pytest.approx(n[1], abs=1e-6)


def test_interferences_zero_pour_une_source():
    p = modele.projet_defaut()
    p.scenes[0].line_arrays = []
    p.scenes[0].enceintes = []
    p.scenes[0].subs = p.scenes[0].subs[:1]
    p.salle.ordre = 0
    r = calcul.calculer(p, calcul.catalogue(), np.array([[3.0, 15, 1.6]]), np.array([80.0]))
    assert r.interferences_db()[0] == pytest.approx(0.0, abs=1e-9)


def test_rotation_de_scene():
    sc = modele.Scene(x0=10, y0=5, rotation=90)
    assert np.allclose(calcul.vers_salle(sc, 0, 1), [11, 5, 0])


def test_arriere_plus_faible_que_l_avant_en_aigu():
    p = modele.projet_defaut()
    cat = calcul.catalogue()
    lp = calcul.placer_line_arrays(p, cat)[0]
    r = calcul.avant_arriere(p, cat, lp)
    assert r[4000][1] < r[4000][0] - 10
    assert abs(r[63][1] - r[63][0]) < abs(r[4000][1] - r[4000][0])


def test_trajets_premier_ordre():
    p = modele.projet_defaut()
    t = calcul.trajets(p, [0, 2, 6], [0, 20, 1.6])
    noms = [x.surface for x in t]
    assert noms[0] == "Direct" and "Sol" in noms and "Plafond" in noms
    sol = t[noms.index("Sol")]
    assert sol.retard_ms > 0
    # mur de scène : source et auditeur du même côté → réflexion présente
    assert "Mur de scène" in noms


def test_subs_depuis_ligne_ef_cardioide_devant():
    from covece.formats.composer import LigneDelai
    c = physique.celerite(20)
    gap = 1.5
    ligne = LigneDelai(1, "ef", 2, 63, 2, [], [gap / c * 1000], [gap * 1000])
    subs = calcul.subs_depuis_ligne(ligne, "Sub générique", 0, 10)
    assert subs[1].y - subs[0].y == pytest.approx(gap) and subs[1].delai_ms > 0
    p = modele.projet_defaut()
    p.scenes[0].line_arrays, p.scenes[0].subs, p.scenes[0].enceintes = [], subs, []
    p.salle.ordre, p.reglages.absorption_air, p.reglages.croisement = 0, False, False
    pts = np.array([[0, 30.0, 0.3], [0, -10.0, 0.3]])
    r = calcul.calculer(p, calcul.catalogue(), pts, np.array([63.0]))
    assert r.interferences_db()[0] == pytest.approx(10 * np.log10(2), abs=0.05)  # +3 dB / énergie
    assert r.interferences_db()[1] < -3


def test_mesure_rew(tmp_path):
    f = tmp_path / "rew.txt"
    f.write_text("* Measurement data\n* Freq(Hz) SPL(dB) Phase(degrees)\n"
                 "20.0 80.0 10\n40.0 85.5 -20\n80.0 90.0 30\n")
    m = mesures.lire_mesure(f)
    assert list(m.freqs) == [20, 40, 80] and m.phase_deg[1] == -20


def test_mesure_csv_virgule_decimale(tmp_path):
    f = tmp_path / "osm.csv"
    f.write_text("Frequency;Magnitude;Coherence\n20,5;80,1;0,9\n40;81;0,95\n")
    m = mesures.lire_mesure(f)
    assert m.freqs[0] == 20.5 and m.coherence[1] == 0.95 and m.phase_deg is None


def test_mesure_refus(tmp_path):
    f = tmp_path / "x.txt"
    f.write_text("20 80\n10 81\n")
    with pytest.raises(mesures.ErreurMesure):
        mesures.lire_mesure(f)
    f.write_text("20 80\nabc def\n40 81\n")
    with pytest.raises(mesures.ErreurMesure, match="ligne 2"):
        mesures.lire_mesure(f)


def test_recalage():
    fs = np.geomspace(20, 20000, 100)
    sim = np.zeros_like(fs)
    m = mesures.Mesure(fs[::3], np.full(len(fs[::3]), 7.0), None, None, "")
    dec, _ = mesures.recaler(fs, sim, m)
    assert dec == pytest.approx(7.0)


def test_mvr(tmp_path):
    xml = ('<?xml version="1.0"?><GeneralSceneDescription><Scene><Layers>'
           '<Layer name="L"><ChildList>'
           '<SceneObject name="PA gauche"><Matrix>{1,0,0}{0,1,0}{0,0,1}{-7000,2000,8000}</Matrix>'
           '</SceneObject></ChildList></Layer></Layers></Scene></GeneralSceneDescription>')
    f = tmp_path / "s.mvr"
    with zipfile.ZipFile(f, "w") as z:
        z.writestr("GeneralSceneDescription.xml", xml)
    objs = mvr.lire_mvr(f)
    assert len(objs) == 1 and objs[0].nom == "PA gauche"
    assert np.allclose(objs[0].position, [-7, 2, 8])


def test_subs_depuis_ligne_ln_entraxe():
    from covece.formats.composer import LigneDelai
    ligne = LigneDelai(1, "ln", 3, 63, 1, [], [1, 0, 1], [0, 200, 200])
    subs = calcul.subs_depuis_ligne(ligne, "Sub générique", 0, 10, largeur=0.7)
    assert [round(s.x, 3) for s in subs] == [-0.9, 0.0, 0.9]
    assert [s.delai_ms for s in subs] == [1, 0, 1]


def test_lissage():
    f = np.geomspace(20, 20000, 300)
    v = np.full(f.size, 80.0)
    assert np.allclose(mesures.lisser(f, v, 3), 80.0)
    w = v.copy()
    w[150] = 90.0
    l6, l3 = mesures.lisser(f, w, 6), mesures.lisser(f, w, 3)
    assert l3[150] < l6[150] < 90.0
    assert np.array_equal(mesures.lisser(f, w, 0), w)


def test_sections_editeur_couvrent_tous_les_champs():
    """Chaque champ éditable apparaît exactement une fois dans les sections de l'éditeur."""
    import dataclasses
    for nom_classe, sections in modele.SECTIONS.items():
        cls = getattr(modele, nom_classe)
        editables = {f.name for f in dataclasses.fields(cls) if f.metadata.get("libelle")}
        ranges = [n for _, noms, _ in sections for n in noms]
        assert sorted(ranges) == sorted(editables), nom_classe


def test_config_relit_l_ancien_dossier(tmp_path, monkeypatch):
    """Avant le nom COVECE, les réglages étaient dans scene-sonore/ : relus, jamais touchés."""
    import json
    from covece import config
    monkeypatch.setenv("XDG_CONFIG_HOME", str(tmp_path))
    ancien = tmp_path / "scene-sonore" / "config.json"
    ancien.parent.mkdir()
    ancien.write_text(json.dumps({"dossier_composer": "/x"}), encoding="utf-8")
    assert config.lire() == {"dossier_composer": "/x"}
    config.ecrire(projet_elargi=True)
    assert json.loads((tmp_path / "covece" / "config.json").read_text(encoding="utf-8")) == \
        {"dossier_composer": "/x", "projet_elargi": True}
    assert json.loads(ancien.read_text(encoding="utf-8")) == {"dossier_composer": "/x"}


def test_cube_du_public():
    """12 arêtes : 4 au sol, 4 à la hauteur choisie, 4 verticales, sur la zone du public."""
    import numpy as np
    from covece import calcul, modele
    from covece.ui.vue3d import aretes_public
    p = modele.projet_defaut()
    p.zone_public.hauteur = 2.5
    a = aretes_public(p)
    assert a.shape == (24, 3)
    x0, x1, y0, y1 = calcul.zone_public(p)
    assert np.allclose([a[:, 0].min(), a[:, 0].max(), a[:, 1].min(), a[:, 1].max()],
                       [x0, x1, y0, y1])
    assert set(np.round(a[:, 2], 6)) == {0.0, 2.5}
    verticales = [(a[i], a[i + 1]) for i in range(0, 24, 2) if a[i][2] != a[i + 1][2]]
    assert len(verticales) == 4
    assert modele.Projet.depuis_dict(p.vers_dict()).zone_public.hauteur == 2.5
