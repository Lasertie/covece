"""Dessin de profil d'un line array pour la fiche de réglage (QPainter → PNG).

Entrée : le dictionnaire de `rapport.donnees_line_array` (clé « profil » en mètres).
Le line array est vu de côté, l'avant (le public) à droite ; à droite du dessin, un
tableau relié à chaque module : angle avec le module du dessus, visée, hauteur du bas,
potard d'EQ (préréglage Composer).
"""
from __future__ import annotations

from PySide6 import QtCore, QtGui

LARGEUR = 1400
BLEU = QtGui.QColor("#1f5fa8")
ROUGE = QtGui.QColor("#c0392b")
GRIS = QtGui.QColor("#666666")
NOIR = QtGui.QColor("#111111")

# colonnes du tableau : (titre, x gauche, x droite)
COLONNES = [("Module", 700, 790), ("Angle", 800, 910), ("Visée ↓", 920, 1030),
            ("z bas", 1040, 1150), ("Potard EQ", 1170, 1390)]


def _num(v, d=1):
    s = f"{v:.{d}f}"
    if "." in s:
        s = s.rstrip("0").rstrip(".")
    return s.replace(".", ",")


def _police(px, gras=False):
    f = QtGui.QFont("DejaVu Sans")
    f.setPixelSize(px)
    f.setBold(gras)
    return f


def _texte(p, x, y, texte, aligne=QtCore.Qt.AlignLeft, px=20, gras=False, coul=NOIR):
    """Texte centré verticalement sur y ; x : bord gauche, droit ou centre selon aligne."""
    p.setFont(_police(px, gras))
    p.setPen(coul)
    larg = LARGEUR
    if aligne & QtCore.Qt.AlignRight:
        r = QtCore.QRectF(x - larg, y - px, larg, 2 * px)
    elif aligne & QtCore.Qt.AlignHCenter:
        r = QtCore.QRectF(x - larg / 2, y - px, larg, 2 * px)
    else:
        r = QtCore.QRectF(x, y - px, larg, 2 * px)
    p.drawText(r, int(aligne | QtCore.Qt.AlignVCenter), texte)


def dessin_line_array(d):
    """PNG (octets) du profil annoté."""
    pr = d["profil"]
    mods = pr["modules"]
    n = len(mods)
    hauteur = max(660, 150 + 34 * n + 90)
    img = QtGui.QImage(LARGEUR, hauteur, QtGui.QImage.Format_ARGB32)
    img.fill(QtGui.QColor("white"))
    p = QtGui.QPainter(img)
    p.setRenderHint(QtGui.QPainter.Antialiasing)
    p.setRenderHint(QtGui.QPainter.TextAntialiasing)

    # --- échelle : le line array, le flybar et le départ des chaînes dans la zone gauche
    pts = [c for m in mods for c in m] + list(pr.get("flybar", []))
    for cle in ("pivot", "avant", "arriere"):
        if cle in pr:
            pts.append((pr[cle][0], pr[cle][1] + 0.25))
    smin, smax = min(x for x, _ in pts), max(x for x, _ in pts)
    zmin, zmax = min(z for _, z in pts), max(z for _, z in pts)
    zone = QtCore.QRectF(230, 150, 400, hauteur - 260)
    k = min(zone.width() / max(smax - smin, 1e-3), zone.height() / max(zmax - zmin, 1e-3),
            700.0)
    x0 = zone.center().x() - (smin + smax) / 2 * k
    y0 = zone.center().y() + (zmin + zmax) / 2 * k

    def P(s, z):
        return QtCore.QPointF(x0 + s * k, y0 - z * k)

    # --- flybar
    if "flybar" in pr:
        p.setPen(QtGui.QPen(QtGui.QColor("#555555"), 2))
        p.setBrush(QtGui.QColor("#d8d1a3"))
        p.drawPolygon(QtGui.QPolygonF([P(*c) for c in pr["flybar"]]))

    # --- modules
    for i, m in enumerate(mods):
        p.setPen(QtGui.QPen(QtGui.QColor("#333333"), 1.5))
        p.setBrush(QtGui.QColor("#e3e7ec"))
        poly = QtGui.QPolygonF([P(*c) for c in m])
        p.drawPolygon(poly)
        p.setPen(QtGui.QPen(NOIR, 6, QtCore.Qt.SolidLine, QtCore.Qt.FlatCap))
        p.drawLine(P(*m[0]), P(*m[1]))
        c = poly.boundingRect().center()
        _texte(p, c.x(), c.y(), str(i + 1), QtCore.Qt.AlignHCenter, 20, True, GRIS)

    # --- angles aux charnières, côté arrière
    angles = [x["angle"] for x in d["modules"]]
    for i in range(n):
        if angles[i] is None:
            continue
        if i == 0:
            if "flybar" not in pr:
                continue
            # à gauche de l'arrière du flybar, qui dépasse souvent des modules
            fb = [P(*c) for c in pr["flybar"]]
            pt = QtCore.QPointF(min(min(q.x() for q in fb), P(*mods[0][3]).x()),
                                P(*mods[0][3]).y())
            texte = f"flybar→1 : {_num(angles[0], 2)}°"
        else:
            pt = (P(*mods[i - 1][2]) + P(*mods[i][3])) / 2
            texte = f"{_num(angles[i], 2)}°"
        p.setPen(QtGui.QPen(BLEU, 1.5))
        p.drawLine(pt, pt + QtCore.QPointF(-14, 0))
        _texte(p, pt.x() - 18, pt.y(), texte, QtCore.Qt.AlignRight, 21, True, BLEU)

    # --- accroche : pivot ou deux points, centre de gravité
    a = d["accroche"]
    if "pivot" in pr:
        pv = P(*pr["pivot"])
        haut = QtCore.QPointF(pv.x(), 70)
        p.setPen(QtGui.QPen(ROUGE, 3))
        p.drawLine(pv, haut)
        p.setBrush(ROUGE)
        p.drawEllipse(pv, 7, 7)
        txt = f"Trou {a.get('trou') or '?'}"
        if a.get("trou_auto"):
            txt += " (flybar de niveau)"
        _texte(p, haut.x(), 48, txt, QtCore.Qt.AlignHCenter, 24, True, ROUGE)
        if a.get("basculement") is not None:
            _texte(p, haut.x(), 98, f"flybar {_num(a['basculement'], 1)}°",
                   QtCore.Qt.AlignLeft, 18, False, GRIS)
    for cle, nom, charge in (("avant", "avant", a.get("avant")),
                             ("arriere", "arrière", a.get("arriere"))):
        if cle not in pr or charge is None:
            continue
        q = P(*pr[cle])
        detendu = a.get("detendu") == cle
        stylo = QtGui.QPen(ROUGE, 3, QtCore.Qt.DashLine if detendu else QtCore.Qt.SolidLine)
        p.setPen(stylo)
        p.drawLine(q, QtCore.QPointF(q.x(), 70))
        p.setBrush(ROUGE)
        p.drawEllipse(q, 6, 6)
        masse = a.get("masse") or 1.0
        txt = (f"{nom} : détendue" if detendu
               else f"{nom} {charge:.0f} kg ({100 * charge / masse:.0f} %)")
        _texte(p, q.x(), 48, txt, QtCore.Qt.AlignHCenter, 20, True, ROUGE)
    if "cdg" in pr:
        g = P(*pr["cdg"])
        p.setPen(QtGui.QPen(BLEU, 3))
        p.drawLine(g + QtCore.QPointF(-9, -9), g + QtCore.QPointF(9, 9))
        p.drawLine(g + QtCore.QPointF(-9, 9), g + QtCore.QPointF(9, -9))
        if "pivot" in pr:
            p.setPen(QtGui.QPen(BLEU, 1, QtCore.Qt.DotLine))
            p.drawLine(g, P(*pr["pivot"]))
        # légende en haut à gauche : une étiquette près de la croix gênerait les angles
        p.drawLine(QtCore.QPointF(15, 132), QtCore.QPointF(31, 148))
        p.drawLine(QtCore.QPointF(15, 148), QtCore.QPointF(31, 132))
        txt = "centre de gravité" + (f" ({a['masse']:.0f} kg)" if a.get("masse") else "")
        _texte(p, 40, 140, txt, QtCore.Qt.AlignLeft, 18, False, BLEU)

    # --- hauteurs (à gauche) et sens du public
    z_haut, z_bas = mods[0][0][1], mods[-1][1][1]
    p.setPen(QtGui.QPen(QtGui.QColor("#bbbbbb"), 1, QtCore.Qt.DashLine))
    for z in (z_haut, z_bas):
        yy = P(0, z).y()
        p.drawLine(QtCore.QPointF(150, yy), QtCore.QPointF(P(*mods[0][0]).x(), yy))
    _texte(p, 15, P(0, z_haut).y(), f"z {_num(z_haut, 2)} m", QtCore.Qt.AlignLeft, 19)
    _texte(p, 15, P(0, z_bas).y(), f"z bas {_num(z_bas, 2)} m", QtCore.Qt.AlignLeft, 19)
    yb = hauteur - 50
    p.setPen(QtGui.QPen(GRIS, 2))
    p.drawLine(QtCore.QPointF(470, yb), QtCore.QPointF(600, yb))
    p.drawLine(QtCore.QPointF(600, yb), QtCore.QPointF(588, yb - 7))
    p.drawLine(QtCore.QPointF(600, yb), QtCore.QPointF(588, yb + 7))
    _texte(p, 465, yb, "public", QtCore.Qt.AlignRight, 18, False, GRIS)

    # --- tableau relié aux modules
    yt = 130
    for titre, xa, xb in COLONNES:
        _texte(p, xb if titre != "Potard EQ" else xa, yt, titre,
               QtCore.Qt.AlignRight if titre != "Potard EQ" else QtCore.Qt.AlignLeft,
               19, True, GRIS)
    p.setPen(QtGui.QPen(GRIS, 1))
    p.drawLine(QtCore.QPointF(COLONNES[0][1], yt + 18), QtCore.QPointF(LARGEUR - 10, yt + 18))
    # lignes : à hauteur de leur module si possible, au moins 34 px d'écart
    voulu = [(P(*m[0]).y() + P(*m[1]).y()) / 2 for m in mods]
    ys, y = [], yt + 50
    for v in voulu:
        y = max(v, y)
        ys.append(y)
        y += 34
    depasse = ys[-1] - (hauteur - 90) if ys else 0
    if depasse > 0:  # remonter le tout sans repasser au-dessus de l'en-tête
        ys = [max(yt + 50 + 34 * i, v - depasse) for i, v in enumerate(ys)]
    for i, (m, ym) in enumerate(zip(d["modules"], ys)):
        avant = (P(*mods[i][0]) + P(*mods[i][1])) / 2
        p.setPen(QtGui.QPen(QtGui.QColor("#aaaaaa"), 1))
        p.drawPolyline([avant + QtCore.QPointF(6, 0), QtCore.QPointF(660, ym),
                        QtCore.QPointF(COLONNES[0][1] - 6, ym)])
        if i % 2 == 0:
            p.fillRect(QtCore.QRectF(COLONNES[0][1] - 4, ym - 16, LARGEUR - COLONNES[0][1] - 6,
                                     32), QtGui.QColor("#f1f3f6"))
        ang = "—" if m["angle"] is None else (
            f"{_num(m['angle'], 2)}°" + (" *" if i == 0 else ""))
        valeurs = [str(m["n"]), ang, f"{_num(m['site'], 1)}°", f"{_num(m['z_bas'], 2)} m",
                   m["preset"] or "—"]
        for j, ((_, xa, xb), v) in enumerate(zip(COLONNES, valeurs)):
            gras = j in (1, 4)
            coul = BLEU if j == 1 else (ROUGE if j == 4 else NOIR)
            if j == 4:
                _texte(p, xa, ym, v, QtCore.Qt.AlignLeft, 21, gras, coul)
            else:
                _texte(p, xb, ym, v, QtCore.Qt.AlignRight, 21, gras, coul)
    pied = "Angle avec le module du dessus" + (" (* : flybar → module 1)" if "flybar" in pr
                                               else "") + " ; visée vers le bas. Non validé."
    _texte(p, COLONNES[0][1], hauteur - 22, pied, QtCore.Qt.AlignLeft, 16, False, GRIS)
    p.end()

    ba = QtCore.QByteArray()
    buf = QtCore.QBuffer(ba)
    buf.open(QtCore.QIODevice.WriteOnly)
    img.save(buf, "PNG")
    return bytes(ba)
