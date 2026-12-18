"""Tests du lecteur strict sur des fichiers SYNTHÉTIQUES (valeurs inventées pour le test,
aucune donnée de Composer dans le dépôt). Un test optionnel parcourt l'installation
réelle si elle est trouvée sur la machine (lecture seule)."""
import pytest

from covece.formats import composer as c


def ecrire(tmp_path, nom, texte, encodage="latin-1"):
    p = tmp_path / nom
    p.write_bytes(texte.replace("\n", "\r\n").encode(encodage))
    return p


def test_nombres():
    assert c.nombre("3,96") == 3.96
    assert c.nombre("12") == 12
    assert c.liste_nombres("1,5-0-2") == [1.5, 0, 2]
    for faux in ("1,2,3", "abc", "", "1-"):
        with pytest.raises(c.ErreurFormat):
            c.nombre(faux)


def test_modules(tmp_path):
    p = ecrire(tmp_path, "systemModules.ini", (
        "; commentaire\n[module0]\nTypology = 2\nName = TEST A\nModel = TA\n"
        "Height = 300\nWeight = 20000 @ commentaire en ligne\nsplayAngles = 0-1-2\n"
        "MaxSpl = 130,5-131\n\n[module1]\nTypology = 1\nName = SUB B\nmodel = SB\n"),
        "utf-8-sig")
    a, b = c.lire_modules(p)
    assert (a.modele, a.type, a.hauteur_mm, a.masse_g, a.angles, a.max_spl) == \
        ("TA", "module", 300, 20000, [0, 1, 2], [130.5, 131])
    assert b.modele == "SB" and b.type == "sub" and b.angles == []


def test_modules_cle_repetee_refusee(tmp_path):
    p = ecrire(tmp_path, "m.ini", "[module0]\nTypology = 2\nName = X\nName = Y\n")
    with pytest.raises(c.ErreurFormat, match="ligne 4"):
        c.lire_modules(p)


def test_modules_ligne_inconnue_refusee(tmp_path):
    p = ecrire(tmp_path, "m.ini", "[module0]\nTypology = 2\nligne sans egal\n")
    with pytest.raises(c.ErreurFormat, match="ligne 3"):
        c.lire_modules(p)


# Valeurs inventées, au seul format des tables de Composer (aucune donnée de Composer
# dans le dépôt : licence).
DELAIS = """@ conf |subs |att |d. mod |xover |d. val |gap

ef |2 |40 |2 |50-80 |5 |1700
ef |2 |40 |2 |50-80 |5,2 |1700
crd | |40 | |50-80 |2 |
ln |3 |55 |1 |50-80 |2-0-2 |0-250-250
ln |3 |55 |2 |50-80 |2-0-6 |0-250-250
c | | | |50-80
"""


def test_delais_ambiguite_et_symetrie(tmp_path):
    t = c.lire_delais(ecrire(tmp_path, "delays_x.txt", DELAIS))
    assert len(t.lignes) == 6
    assert len(t.ambiguites) == 1  # deux 'ef 2 50 2' contradictoires
    assert len(t.chercher("ef", 2, 40, 2)) == 2
    assert t.chercher("crd")[0].delais_ms == [2.0]
    assert any("non symétriques" in a for a in t.avertissements)
    assert t.chercher("c")[0].croisements_hz == [50, 80]


def test_delais_ligne_mal_formee(tmp_path):
    with pytest.raises(c.ErreurFormat, match="ligne 2"):
        c.lire_delais(ecrire(tmp_path, "d.txt", "@ x\nef |2 |5O |2 |60 |4 |1400\n"))


def test_eq(tmp_path):
    t = c.lire_eq(ecrire(tmp_path, "e.txt", (
        "@ en-tête\n1-6 |0-10 |-A-2 |0-5999 |0\n1-6 |0-10 |-A-3 |6000-n |0\n"
        "7-9 | |N-B-1 |20999 |750\n7-9 | |F-B-2\n")))
    assert [l.preset for l in t.chercher(4, 5, 8000)] == ["-A-3"]
    assert [l.preset for l in t.chercher(8)] == ["N-B-1", "F-B-2"]
    assert t.lignes[2].distance_mm == (None, 20999)


def test_coefficients(tmp_path):
    lignes = c.lire_coefficients(ecrire(tmp_path, "k.txt", "@ x\nJ |4 |7 |1-2,5-3\nJS |2+4 |7 |1-1-1\n"))
    assert lignes[0].coefficients == [1, 2.5, 3] and lignes[1].caissons == "2+4"


def test_spls_deux_formats(tmp_path):
    a = c.lire_spls(ecrire(tmp_path, "a.txt", "@f || titre\n@ A - B\n100 || 120 - 121\n"))
    assert a[0].colonnes == ["A", "B"] and a[0].valeurs == [[120, 121]]
    b = c.lire_spls(ecrire(tmp_path, "b.txt", "@ Sub\n25|60|100\n31|60|110\n"))
    assert b[0].frequences == [25, 31] and b[0].intermediaires[0] == [60]


def test_directivites(tmp_path):
    t = c.lire_directivites(ecrire(tmp_path, "d.txt", (
        "@f |freq used - M1 - M2 - default\n100 |50 - 90 - 80\n2000 |1000 - 20 - 10 - def\n")))
    assert t.modeles == ["M1", "M2"]
    assert t.lignes[1] == (2000, 1000, {"M1": 20, "M2": 10}, True)


def test_configuration(tmp_path):
    assert c.lire_configuration(ecrire(tmp_path, "c.txt", "@ min\n\n4\nn\n")) == 4
    assert c.lire_configuration(ecrire(tmp_path, "d.txt", "2+4\n3+6\n")) == ["2+4", "3+6"]


INSTALLATION = c.detecter_dossier()


@pytest.mark.skipif(INSTALLATION is None, reason="Composer non installé sur cette machine")
def test_installation_reelle_lisible():
    """Tous les fichiers de l'installation locale se lisent, sauf refus documentés."""
    inst = c.Installation(INSTALLATION)
    assert any(m.type == "module" for m in inst.modules)
    refus = []
    for cat, f in [("delays", c.lire_delais), ("equalizations", c.lire_eq),
                   ("coefficients", c.lire_coefficients), ("spls", c.lire_spls),
                   ("directivities", c.lire_directivites), ("configurations", c.lire_configuration)]:
        for p in inst.fichiers(cat):
            try:
                f(p)
            except c.ErreurFormat:
                refus.append(p.name)
    # spls_k5.txt : deux groupes de colonnes sans en-tête, ambigu → refus voulu
    assert set(refus) <= {"spls_k5.txt"}
