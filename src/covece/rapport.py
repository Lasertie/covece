"""Fiche de réglage : tout ce qu'il faut pour refaire le système sur place.

Produit un document HTML autonome (images incluses en base64), lisible dans un
navigateur, imprimable, et convertible en PDF par l'interface (QTextDocument). Le HTML
reste simple (tableaux à attributs, peu de CSS) pour que les deux rendus se ressemblent.
Le document est une suite de blocs insécables (`blocs`) : l'interface mesure chacun et
place les sauts de page entre les blocs ; un navigateur suit `break-inside: avoid`.
Le profil de chaque line array (`profil`) est dessiné par l'interface (ui/export.py).

Rien ici n'est validé : la fiche le dit en tête et en pied de page.
"""
from __future__ import annotations

import base64
import html
from dataclasses import dataclass, field
from datetime import datetime

import numpy as np

from . import __version__, accroche, calcul, eq
from .geometrie import rotation_azimut
from .modele import ACCROCHES, Projet

ENTETE = ("Estimations NON validées. COVECE ne certifie aucune accroche : angles, "
          "site, trou du pivot et répartition du poids sont à vérifier dans dBTechnologies "
          "Composer par le responsable de la prestation avant tout levage.")


@dataclass
class Image:
    titre: str
    png: bytes
    legende: str = ""


@dataclass
class Fiche:
    """Contenu de la fiche, indépendant de la mise en page (testable)."""
    titre: str
    date: str
    analyse: str = ""
    line_arrays: list = field(default_factory=list)  # [dict]
    subs: list = field(default_factory=list)  # [dict]
    enceintes: list = field(default_factory=list)  # [dict]
    alertes: list = field(default_factory=list)  # [str]


def _e(x):
    return html.escape(str(x))


def _m(v, d=2):
    return f"{v:.{d}f}".replace(".", ",")


def _deg(v, d=1):
    s = f"{v:.{d}f}".rstrip("0").rstrip(",.") if d else f"{v:.0f}"
    return s.replace(".", ",") + "°"


def _signal(obj):
    gain = f"{obj.gain_db:+.1f} dB".replace(".", ",")
    lignes = [("Délai", f"{_m(obj.delai_ms, 2)} ms"), ("Gain", gain),
              ("Polarité", "INVERSÉE" if obj.inverse else "normale")]
    if obj.dephasage:
        lignes.append(("Déphasage", _deg(obj.dephasage, 0)))
    if obj.eq:
        etat = "" if obj.eq_active else " (désactivée dans la simulation)"
        lignes.append(("Égaliseur" + etat, " ; ".join(eq.resume(obj.eq))))
    return lignes


def donnees_line_array(projet: Projet, cat, inst, lp: calcul.LAPlace):
    """Dictionnaire de tout ce qui sert à refaire un line array."""
    la, sc, m = lp.la, lp.scene, lp.modele
    fb = calcul.flybar_de(cat, la)
    alertes = []
    permis = set(m.angles_permis)
    hors = [a for a in la.angles if permis and a not in permis]
    if hors:
        alertes.append(f"angles hors des crans du modèle : {', '.join(_deg(a) for a in hors)}")
    try:
        e = lp.accroche if lp.accroche is not None else calcul.etat_accroche(la, cat)
    except ValueError as err:
        e = None
        alertes.append(f"accroche : {err}")
    dist, presets = calcul.presets_eq(inst, projet, cat, sc, la)
    presets = presets or []
    par_module = eq.angles_par_module(la.angles, la.angle_flybar if fb is not None else None)
    modules = []
    for i, mp in enumerate(lp.modules):
        pr = presets[i] if i < len(presets) else None
        code = ""
        if pr is not None:
            code = eq.lisible(pr.code) or ("/".join(pr.candidats) if pr.candidats else "aucun")
        modules.append({
            "n": i + 1,
            "angle": None if (i == 0 and fb is None) or i >= len(par_module) else par_module[i],
            "site": mp.site,
            "z_bas": float(mp.bas_avant[2]),
            "preset": code,
        })
    pa = lp.point_accroche
    profil = profil_line_array(lp, m, e)
    acc = {"flybar": la.flybar if fb is not None else "aucun",
           "mode": la.accroche, "angle_flybar": la.angle_flybar if fb is not None else None}
    if e is not None:
        acc.update(masse=e.masse_kg, cdg=(-e.cdg_local[0] * 1000, -e.cdg_local[1] * 1000),
                   trou=e.trou, trou_auto=e.trou_auto, basculement=e.basculement,
                   avant=e.charge_avant_kg, arriere=e.charge_arriere_kg,
                   repartition=e.repartition, detendu=e.point_detendu)
        if la.accroche == ACCROCHES[0] and e.charge_avant_kg is not None:
            acc["jeu_prises"] = la.jeu_prises
        alertes += e.avertissements
    else:
        acc["masse"] = None
    return {
        "nom": la.nom, "scene": sc.nom, "modele": la.modele, "modules_n": la.modules,
        "origine": m.origine, "actif": la.actif,
        "position_scene": (la.x, la.y, la.z), "position_salle": tuple(float(v) for v in pa),
        "azimut": la.azimut, "azimut_salle": lp.azimut, "site": lp.site,
        "site_saisi": la.site,
        "bas": float(lp.modules[-1].bas_avant[2]) if lp.modules else None,
        "angles": list(la.angles), "modules": modules, "portee_presets": dist,
        "accroche": acc, "signal": _signal(la), "alertes": alertes, "profil": profil,
    }


def profil_line_array(lp, m, e):
    """Profil dans le plan vertical du line array, en mètres : s horizontal vers l'avant
    (0 : arête avant haute du module 1), z hauteur dans la salle.
    Clés : modules [[4 coins (s, z)]] (avant haut, avant bas, arrière bas, arrière haut),
    et selon l'accroche : flybar (4 coins), cdg, pivot, avant, arriere."""
    av = rotation_azimut(lp.azimut)[:2]
    o = lp.modules[0].haut_avant

    def sz(p):
        return (float((p[0] - o[0]) * av[0] + (p[1] - o[1]) * av[1]), float(p[2]))

    prof = max(m.profondeur or 0.0, 0.2)
    res = {"modules": [[sz(c) for c in (mp.haut_avant, mp.bas_avant,
                                        mp.bas_avant - prof * mp.axe,
                                        mp.haut_avant - prof * mp.axe)]
                       for mp in lp.modules]}
    if e is not None:
        for cle, p in e.points.items():
            q = np.atleast_2d(accroche.vers_monde(np.asarray(p, float), o, lp.azimut,
                                                  e.basculement))
            res[cle] = [sz(x) for x in q] if cle == "flybar" else sz(q[0])
    return res


def donnees_sub(sc, s, m, centre, azimut):
    return {"nom": s.nom, "scene": sc.nom, "modele": s.modele, "origine": m.origine,
            "position_scene": (s.x, s.y, s.z), "position_salle": tuple(float(v) for v in centre),
            "azimut": azimut, "rejet": s.rejet_arriere_db, "signal": _signal(s),
            "actif": s.actif}


def construire(projet: Projet, cat, inst=None, titre="Projet", analyse="") -> Fiche:
    fiche = Fiche(titre=titre, date=datetime.now().strftime("%d/%m/%Y %H:%M"),
                  analyse=analyse)
    for lp in calcul.placer_line_arrays(projet, cat):
        d = donnees_line_array(projet, cat, inst, lp)
        fiche.line_arrays.append(d)
        fiche.alertes += [f"{d['nom']} ({d['scene']}) : {a}" for a in d["alertes"]]
    for sc, s, m, c, az in calcul.subs_places(projet, cat):
        fiche.subs.append(donnees_sub(sc, s, m, c, az))
    for sc, e, m, pos, az, _, _ in calcul.enceintes_placees(projet, cat):
        fiche.enceintes.append({"nom": e.nom, "scene": sc.nom, "modele": e.modele,
                                "position_scene": (e.x, e.y, e.z), "azimut": az, "site": e.site,
                                "couverture": (m.couverture_h, m.couverture_v),
                                "signal": _signal(e), "actif": e.actif})
    return fiche


# --- Mise en page ------------------------------------------------------------------------

CSS = """
body { font-family: 'DejaVu Sans', Arial, sans-serif; font-size: 10pt; color: #111; }
h1 { font-size: 17pt; margin-bottom: 2px; }
h2 { font-size: 13pt; margin-top: 18px; border-bottom: 2px solid #333; }
h3 { font-size: 11.5pt; margin-top: 12px; margin-bottom: 4px; }
table { border-collapse: collapse; margin-bottom: 6px; }
td, th { border: 1px solid #888; padding: 3px 6px; vertical-align: top; }
th { background: #e4e4e4; text-align: left; }
td.n { text-align: right; }
.alerte { background: #fff1c2; border: 1px solid #b08800; padding: 6px; }
.petit { font-size: 8.5pt; color: #444; }
.gros { font-size: 12pt; font-weight: bold; }
img { max-width: 100%; }
.bloc { break-inside: avoid; page-break-inside: avoid; }
"""


def _table(lignes, entetes=None, classes=None, large=False):
    h = ['<table border="1" cellspacing="0" cellpadding="3"'
         + (' width="100%">' if large else ">")]
    if entetes:
        h.append("<tr>" + "".join(f"<th>{_e(x)}</th>" for x in entetes) + "</tr>")
    for ligne in lignes:
        cel = []
        for j, x in enumerate(ligne):
            cl = f' class="{classes[j]}"' if classes and classes[j] else ""
            cel.append(f"<td{cl}>{x}</td>")
        h.append("<tr>" + "".join(cel) + "</tr>")
    h.append("</table>")
    return "\n".join(h)


def _cle_valeur(paires):
    return _table([(f"<b>{_e(k)}</b>", _e(v)) for k, v in paires])


def _xyz(p):
    return " ; ".join(_m(v) for v in p) + " m"


def _html_line_array(d, dessin=None):
    a = d["accroche"]
    h = [f"<h3>{_e(d['nom'])} — {d['modules_n']} × {_e(d['modele'])}, flybar "
         f"{_e(a['flybar'])}{'' if d['actif'] else ' (INACTIF)'}</h3>"]
    if dessin is not None:
        h.append(_img(dessin, LARGEUR_DESSIN))
    # réglages d'accroche et position : tableau à deux colonnes de paires
    paires = [("Scène", d["scene"]), ("Accroche", a["mode"])]
    if a.get("angle_flybar") is not None:
        paires.append(("Flybar → module 1", _deg(a["angle_flybar"], 2)))
    paires.append(("Angles (haut → bas)", " ; ".join(_deg(x, 2) for x in d["angles"]) or "—"))
    if a.get("trou"):
        paires.append(("Trou du pivot", a["trou"] + (" (flybar de niveau)"
                                                      if a.get("trou_auto") else "")))
        paires.append(("Inclinaison du flybar", f"{a['basculement']:+.1f}°".replace(".", ",")))
    if a.get("jeu_prises"):
        paires.append(("Points de levage (jeu)", a["jeu_prises"]))
    if a.get("avant") is not None:
        pa, pr = a["repartition"]
        paires.append(("Avant / arrière", f"{a['avant']:.0f} kg ({100 * pa:.0f} %) / "
                                          f"{a['arriere']:.0f} kg ({100 * pr:.0f} %)"))
        if a.get("detendu"):
            paires.append(("Chaîne détendue", a["detendu"]))
    paires.append(("Site du module 1", _deg(d["site"], 2)
                   + ("" if abs(d["site"] - d["site_saisi"]) < 0.05 or a.get("trou")
                      else f" (saisi : {_deg(d['site_saisi'], 2)})")))
    if a.get("masse") is not None:
        paires.append(("Masse estimée", f"{_m(a['masse'], 1)} kg"))
        paires.append(("Centre de gravité", f"{a['cdg'][0]:.0f} mm derrière, "
                                            f"{a['cdg'][1]:.0f} mm sous le haut"))
    else:
        paires.append(("Répartition du poids", "non calculée (masse inconnue)"))
    paires += [("Position scène x ; y ; z", _xyz(d["position_scene"])),
               ("Position salle x ; y ; z", _xyz(d["position_salle"])),
               ("Azimut", f"{_deg(d['azimut'])} (salle {_deg(d['azimut_salle'])})"),
               ("z bas du line array", f"{_m(d['bas'])} m" if d["bas"] is not None else "—")]
    paires += d["signal"]
    lignes = []
    for n in range(0, len(paires), 2):
        rang = paires[n:n + 2] + [("", "")] * (2 - len(paires[n:n + 2]))
        lignes.append(tuple(x for k, v in rang for x in (f"<b>{_e(k)}</b>", _e(v))))
    h.append(_table(lignes, large=True))
    portee = d["portee_presets"]
    note = ("Accroche estimée, non validée ; masse sans manilles, élingues ni moteurs. "
            "z : arête avant haute du module 1 ; site positif vers le bas. ")
    if portee is not None:
        note += (f"Préréglages : codes de votre installation de Composer pour une portée de "
                 f"{_m(portee, 0)} m, interprétation non validée, non simulés.")
    h.append(f'<p class="petit">{_e(note)}</p>')
    if d["alertes"]:
        h.append('<p class="alerte">⚠ ' + "<br>⚠ ".join(_e(x) for x in d["alertes"]) + "</p>")
    return "\n".join(h)


def _html_subs(subs):
    plusieurs = len({s["scene"] for s in subs}) > 1
    lignes = []
    for s in subs:
        sig = dict(s["signal"])
        lignes.append(("<b>" + _e(s["nom"]) + "</b>" + ("" if s["actif"] else " (inactif)"),
                       _e(s["scene"]) if plusieurs else None, _e(s["modele"]),
                       _xyz(s["position_scene"]).replace(" ", "&nbsp;"),
                       _deg(s["azimut"]), _e(sig["Délai"]).replace(" ", "&nbsp;"),
                       _e(sig["Gain"]).replace(" ", "&nbsp;"), _e(sig["Polarité"]),
                       _e(next((v for k, v in sig.items() if k.startswith("Égaliseur")), "—"))))
    entetes = ["Nom", "Scène", "Modèle", "Centre x ; y ; z (scène)", "Orient.", "Délai",
               "Gain", "Polarité", "Égaliseur"]
    classes = ["", "", "", "n", "n", "n", "n", "", ""]
    if not plusieurs:  # une seule scène : colonne inutile, place pour les valeurs
        lignes = [tuple(x for x in ligne if x is not None) for ligne in lignes]
        del entetes[1], classes[1]
    return (_table(lignes, entetes, classes, large=True)
            + '\n<p class="petit">Centre du caisson dans le repère de la scène ; '
              "orientation : azimut, 180° = tourné vers la scène.</p>")


def _html_enceintes(liste):
    lignes = []
    for e in liste:
        sig = dict(e["signal"])
        lignes.append(("<b>" + _e(e["nom"]) + "</b>" + ("" if e["actif"] else " (inactif)"),
                       _e(e["modele"]), _xyz(e["position_scene"]).replace(" ", "&nbsp;"),
                       _deg(e["azimut"]), _deg(e["site"]),
                       _e(sig["Délai"]).replace(" ", "&nbsp;"),
                       _e(sig["Gain"]).replace(" ", "&nbsp;"), _e(sig["Polarité"]),
                       _e(next((v for k, v in sig.items() if k.startswith("Égaliseur")), "—"))))
    return (_table(lignes, ["Nom", "Modèle", "x ; y ; z (scène)", "Azimut", "Site", "Délai",
                            "Gain", "Polarité", "Égaliseur"],
                   ["", "", "n", "n", "n", "n", "n", "", ""], large=True)
            + '\n<p class="petit">z : centre acoustique ; site positif vers le bas.</p>')


def _html_salle(projet: Projet):
    s, r = projet.salle, projet.reglages
    h = [_cle_valeur([
        ("Dimensions (l × p × h)", f"{_m(s.largeur, 1)} × {_m(s.profondeur, 1)} × "
                                   f"{_m(s.hauteur, 1)} m"),
        ("Sol / plafond", f"{s.sol} / {s.plafond}"),
        ("Murs gauche / droit", f"{s.mur_gauche} / {s.mur_droit}"),
        ("Mur de scène / du fond", f"{s.mur_scene} / {s.mur_fond}"),
        ("Ordre des réflexions", s.ordre),
        ("Air", f"{r.temperature:g} °C, {r.humidite:g} %"
                + ("" if r.absorption_air else " (absorption non calculée)")),
        ("Croisement subs / têtes", f"{r.f_croisement:g} Hz (LR 24 dB/oct)" if r.croisement
         else "non simulé"),
        ("Point d'écoute", f"x {_m(projet.auditeur.x)} ; y {_m(projet.auditeur.y)} ; "
                           f"oreille {_m(projet.auditeur.oreille)} m"),
    ])]
    if s.avec_gradins:
        h.append(f"<p>Gradins : depuis y = {_m(s.gradin_debut, 1)} m, pente "
                 f"{_deg(s.gradin_pente)}, surface {_e(s.gradin_materiau)}.</p>")
    obs = [o for o in projet.obstacles if o.actif]
    if obs:
        h.append("<p><b>Obstacles</b></p>")
        h.append(_table([(_e(o.nom), f"{_m(o.x)} ; {_m(o.y)} ; {_m(o.z)}",
                          f"{_m(o.largeur)} × {_m(o.profondeur)} × {_m(o.hauteur)}",
                          _deg(o.rotation, 0)) for o in obs],
                        ["Nom", "Centre x ; y ; base z (m)", "l × p × h (m)", "Rotation"]))
    return "\n".join(h)


LARGEUR_IMAGE = 700
LARGEUR_DESSIN = 660


def _taille_png(png):
    """(largeur, hauteur) lues dans l'en-tête IHDR d'un PNG."""
    if png[:8] != b"\x89PNG\r\n\x1a\n":
        return 4, 3
    return int.from_bytes(png[16:20], "big"), int.from_bytes(png[20:24], "big")


def _img(png, largeur):
    larg, haut = _taille_png(png)
    b64 = base64.b64encode(png).decode("ascii")
    return (f'<p><img src="data:image/png;base64,{b64}" width="{largeur}" '
            f'height="{round(largeur * haut / larg)}"></p>')


def _resume(fiche: Fiche):
    h = ["<h2>Résumé des line arrays</h2>"]
    lignes = []
    for d in fiche.line_arrays:
        a = d["accroche"]
        regl = a.get("trou") or (
            f"av. {a['avant']:.0f} / ar. {a['arriere']:.0f} kg"
            if a.get("avant") is not None else "—")
        af = "" if a.get("angle_flybar") is None else _deg(a["angle_flybar"], 2) + " | "
        af = af.replace(" ", "&nbsp;")
        lignes.append((f"<b>{_e(d['nom'])}</b>", _e(d["scene"]),
                       f"{d['modules_n']} × {_e(d['modele'])}", _e(a["flybar"]),
                       af + " ; ".join(_deg(x, 2) for x in d["angles"]),
                       _deg(d["site"], 2), _e(regl).replace(" ", "&nbsp;"),
                       f"{_m(d['position_salle'][2])}",
                       f"{_m(d['bas'])}" if d["bas"] is not None else "—"))
    h.append(_table(lignes, ["Line array", "Scène", "Modules", "Flybar",
                             "Flybar→1 | angles", "Site 1", "Trou / charges",
                             "z haut", "z bas"],
                    ["", "", "", "", "", "n", "", "n", "n"], large=True))
    h.append('<p class="petit">Angles du haut vers le bas ; site du module 1 positif vers le '
             "bas ; z en m (arête avant haute du module 1, bas du dernier module).</p>")
    return "\n".join(h)


def blocs(fiche: Fiche, projet: Projet, images=(), dessins=None):
    """Blocs HTML insécables, dans l'ordre. dessins : {indice du line array: PNG}."""
    dessins = dessins or {}
    b = [f"<h1>Fiche de réglage — {_e(fiche.titre)}</h1>\n"
         f'<p class="petit">COVECE {_e(__version__)} — {_e(fiche.date)}</p>\n'
         f'<p class="alerte"><b>⚠ {_e(ENTETE)}</b></p>'
         + ("\n" + _resume(fiche) if fiche.line_arrays else "")]
    if not fiche.line_arrays:
        b.append("<h2>Line arrays</h2><p>Aucun line array actif.</p>")
    for i, d in enumerate(fiche.line_arrays):
        b.append(("<h2>Line arrays : détail</h2>\n" if i == 0 else "")
                 + _html_line_array(d, dessins.get(i)))
    b.append("<h2>Subs</h2>\n" + (_html_subs(fiche.subs) if fiche.subs
                                  else "<p>Aucun sub actif.</p>"))
    if fiche.enceintes:
        b.append("<h2>Front fills et enceintes</h2>\n" + _html_enceintes(fiche.enceintes))
    for i, im in enumerate(images):
        tete = ""
        if i == 0:
            tete = "<h2>Simulation</h2>\n" + (f'<p class="petit">{_e(fiche.analyse)}</p>\n'
                                              if fiche.analyse else "")
        b.append(tete + f"<h3>{_e(im.titre)}</h3>\n" + _img(im.png, LARGEUR_IMAGE)
                 + (f'\n<p class="petit">{_e(im.legende)}</p>' if im.legende else ""))
    b.append("<h2>Salle et réglages de calcul</h2>\n" + _html_salle(projet))
    b.append("<h2>Limites</h2>\n"
             '<p class="petit">Directivité générique (non mesurée), absorption des matériaux '
             "provisoire, réflexions spéculaires, diffraction des obstacles estimée. Les cartes "
             "montrent des niveaux relatifs (dB rel.), pas des SPL absolus. Masse, centre de "
             "gravité et répartition du poids sont estimés à partir des fichiers de votre "
             "installation de Composer ; aucune charge admissible n'est vérifiée.</p>\n"
             f'<p class="alerte">{_e(ENTETE)}</p>')
    return b


def page_html(fiche: Fiche, corps):
    return ("<!DOCTYPE html>\n<html lang=\"fr\"><head><meta charset=\"utf-8\">\n"
            f"<title>Fiche de réglage — {_e(fiche.titre)}</title>\n"
            f"<style>{CSS}</style></head><body>\n{corps}\n</body></html>")


def assembler(fiche: Fiche, liste, sauts=()):
    """Page complète ; sauts : indices des blocs qui commencent une nouvelle page."""
    parties = []
    for i, x in enumerate(liste):
        style = ' style="page-break-before: always"' if i in sauts else ""
        parties.append(f'<div class="bloc"{style}>\n{x}\n</div>')
    return page_html(fiche, "\n".join(parties))


def html_fiche(fiche: Fiche, projet: Projet, images=(), dessins=None, sauts=()):
    return assembler(fiche, blocs(fiche, projet, images, dessins), sauts)


def resume_texte(fiche: Fiche):
    """Version texte courte (presse-papiers, message) : angles et accroche par line array."""
    lignes = [f"Fiche de réglage — {fiche.titre} ({fiche.date})", "NON VALIDÉ : vérifier "
              "dans Composer avant levage.", ""]
    for d in fiche.line_arrays:
        a = d["accroche"]
        lignes.append(f"{d['nom']} ({d['scene']}) : {d['modules_n']} × {d['modele']}, "
                      f"flybar {a['flybar']}")
        if a.get("angle_flybar") is not None:
            lignes.append(f"  flybar → 1 : {_deg(a['angle_flybar'], 2)}")
        lignes.append("  angles : " + " ; ".join(_deg(x, 2) for x in d["angles"]))
        regl = f"  site module 1 : {_deg(d['site'], 2)}"
        if a.get("trou"):
            regl += f", trou {a['trou']}"
        if a.get("avant") is not None:
            regl += f", avant {a['avant']:.0f} kg / arrière {a['arriere']:.0f} kg"
        lignes.append(regl)
        codes = [m["preset"] for m in d["modules"] if m["preset"]]
        if codes:
            lignes.append("  préréglages (non validé) : " + " ; ".join(codes))
        lignes.append(f"  z accroche {_m(d['position_salle'][2])} m, délai "
                      f"{dict(d['signal'])['Délai']}, gain {dict(d['signal'])['Gain']}")
    if fiche.subs:
        lignes.append("")
    for s in fiche.subs:
        sig = dict(s["signal"])
        lignes.append(f"{s['nom']} ({s['scene']}) : {s['modele']}, orientation "
                      f"{_deg(s['azimut'])}, délai {sig['Délai']}, gain {sig['Gain']}, "
                      f"polarité {sig['Polarité']}")
    return "\n".join(lignes)


__all__ = ["Image", "Fiche", "construire", "html_fiche", "resume_texte", "ENTETE"]
