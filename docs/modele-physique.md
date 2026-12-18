# Modèle physique

Chaque grandeur est classée : **exacte** (calcul fidèle à la physique retenue),
**estimée** (modèle simplifié ou valeur provisoire), **lue** (fichier du fabricant, sens
parfois interprété). Rien n'est encore comparé à Composer ni à des mesures : tout
résultat est donc « non validé ».

## Propagation (exacte)

Pression complexe en régime harmonique, sommée sur toutes les sources et leurs images :

    p(f) = Σ H(f) · g_image(f) · D(f, direction) · M(f) · exp(−(α + jk)·r) / r

- `H(f)` : gain, polarité, déphasage, délai, filtre Linkwitz-Riley 24 dB/oct ;
- `k = 2πf/c`, `c = 331,3·√(1 + T/273,15)` ;
- `α` : absorption de l'air selon ISO 9613-1 (vérifiée contre le tableau de la norme) ;
- `r` borné à 0,5 m pour éviter la singularité.

0 dB relatif = une source de gain 1, dans l'axe, à 10 m en champ libre.

Les modules d'un même line array sont sommés de façon cohérente ; l'affichage
« interférences » compare la somme cohérente de tous les groupes à leur somme
énergétique (0 dB = sommation énergétique).

## Réflexions (images exactes, absorption estimée)

Sources images d'une salle parallélépipédique jusqu'à l'ordre 3. Coefficient de
réflexion en pression √(1 − α) par bande d'octave. Les valeurs α de `materiaux.py` sont
des **ordres de grandeur provisoires**, à remplacer par des valeurs sourcées. Réflexion
spéculaire sans phase propre de la paroi ni diffusion.

## Gradins (géométrie exacte, simplifications listées)

Rampe pleine z = (y − y₀)·tan(pente) de y₀ jusqu'au mur du fond, sur toute la largeur ;
le volume dessous est plein (points exclus des cartes, coupes et plans).

- Le public est placé sur la rampe (hauteur d'oreille comptée depuis la rampe).
- Premier ordre : source image par symétrie sur le plan de la rampe (surface
  « Gradins », matériau au choix) ; la directivité est symétrisée par la même matrice.
- Une réflexion du premier ordre n'est gardée que si son point d'impact est au-dessus du
  sol réel : le sol plat ne réfléchit que devant les gradins, le bas des murs caché par
  les gradins ne réfléchit pas. Bascule nette à l'arête (diffraction de l'arête non
  modélisée).
- Le profil sol + rampe est convexe : un segment entre deux points situés au-dessus ne
  le traverse jamais ; le son direct n'est donc jamais masqué par les gradins.
- Simplifications : pas de marches (la rampe est lisse), ordres ≥ 2 calculés comme dans
  une boîte à sol plat.

## Égalisation (filtres exacts, préréglages non simulés)

Chaque line array ou sub porte une liste de filtres paramétriques (`eq.py`) multipliée à
la fonction de transfert de ses sources. Les filtres sont les prototypes **analogiques**
du « Audio EQ Cookbook » (R. Bristow-Johnson), avec s = j f / f0 :

- cloche : (s² + s·A/Q + 1) / (s² + s/(A·Q) + 1), A = 10^(G/40) ;
- plateau grave : A (s² + r s + A) / (A s² + r s + 1), r = √A / Q ;
- plateau aigu : A (A s² + r s + 1) / (s² + r s + A) ;
- passe-haut / passe-bas du second ordre : s² / (s² + s/Q + 1), 1 / (s² + s/Q + 1).

Ces réponses sont exactes pour des filtres analogiques ; un processeur numérique s'en
écarte près de la moitié de sa fréquence d'échantillonnage (déformation bilinéaire), et
les filtres d'un amplificateur donné peuvent suivre une autre définition de Q.

Les préréglages de Composer (S-2, C-3…) ne sont que des **codes** lus dans
`equalizations_<modèle>.txt` : leur courbe n'est pas publiée, ils ne sont donc **pas
simulés**. Interprétation non validée : l'angle d'un module est celui avec le module du
dessus (module 1 : angle flybar → 1), et la ligne est choisie par nombre de modules, angle
et, pour les modèles qui l'ont, distance (portée visée, par défaut jusqu'au fond de salle).

## Directivité (estimée)

- module de line array : ligne verticale de hauteur h (sinc exact en champ lointain),
  lobe horizontal réglé pour −6 dB au demi-angle de couverture au-dessus de
  `f_controle`, rejet arrière croissant avec la fréquence (générique : −15 dB) ;
- sub : omnidirectionnel par défaut ; un rejet arrière saisi par l'utilisateur
  s'applique à toutes les fréquences selon `r + (1 − r)·cos²(φ/2)` ;
- enceinte ponctuelle (front fill, MTD112b) : lobe horizontal comme ci-dessus, et lobe
  vertical `cos²(θ/2)^m` (θ : élévation par rapport à l'axe) avec m tel que −6 dB au
  demi-angle de `couverture_v`, pondéré par f²/(f² + f_controle²) (omnidirectionnel en
  basse fréquence). Forme du lobe générique, non mesurée.

Pas de données du fabricant : les ballons de directivité (GLL, mesures) restent à
intégrer avec une source autorisée.

## Subs : cardioïde, end-fire

Aucun « mode » dédié : chaque caisson a sa position (centre du caisson), son orientation,
son délai, sa polarité et son gain. Le centre acoustique est au milieu de la face avant :
un caisson retourné (azimut 180°) émet donc depuis l'arrière de son emplacement. Un test
vérifie qu'un montage cardioïde classique (caisson arrière retourné, inversé, retardé du
trajet entre centres acoustiques) donne plus de 25 dB d'écart avant / arrière de 50 à
80 Hz avec des caissons omnidirectionnels.

Configuration rapide (*Édition → Configuration des subs*, `subs_rapides.py`), délais
exacts pour des caissons omnidirectionnels en champ lointain dans l'axe :

- cardioïde en ligne (par défaut, pratique de l'utilisateur) : subs face au public et un
  sub retourné, inversé, entre chaque paire ; retard profondeur / c (distance entre les
  faces avant ; 2,04 ms pour un S20DP de 0,70 m) ou le délai de la documentation du
  fabricant (3 ms selon l'utilisateur), ou celui de la table « crd » de Composer si elle
  est installée.
  À caissons identiques omnidirectionnels, 2 devant pour 1 retourné : niveau arrière
  |2 − g| / 2, soit −6 dB à gain égal, annulation si le retourné a +6 dB (testé). Le
  délai de 3 ms correspond à 1,03 m : centre acoustique plus profond que la face avant
  ou réglage visant 50 – 63 Hz, à confirmer. En pile (option) : un retourné posé sur
  chaque sub, annulation à toutes les fréquences dans l'axe arrière ;
- end-fire : rangées espacées de λ/4 à la fréquence visée (c / 4f, 80 Hz → 1,07 m ;
  Composer donne 1,118 m pour S20DP), retard entraxe / c par rangée en partant de la
  scène : sommation en phase vers le public à toutes les fréquences, rejet arrière
  maximal à la fréquence visée ;
- arc de délais : caissons en ligne droite retardés du recul qu'ils auraient sur un arc
  virtuel de rayon R = demi-largeur / sin(ouverture / 2).

Vérifié par des tests (cardioïde ≤ −25 dB derrière ; end-fire 4 rangées : +12 dB devant
à ± 0,5 dB de 50 à 100 Hz, ≤ −20 dB derrière à 80 Hz). Non validé : directivité propre
des caissons, couplage au sol et aux murs, valeurs de Composer.

## Obstacles (estimée)

Boîtes opaques (position, dimensions, rotation). Un trajet qui traverse une boîte est
remplacé par le plus court contournement estimé (dessus, côtés, dessous si la boîte ne
touche pas le sol ; une ou deux arêtes selon l'épaisseur). Atténuation de Maekawa :

    A = 10·log10(3 + 20·N) dB,  N = 2·δ/λ,  A ≤ 20 dB

avec δ l'allongement du chemin ; la phase suit le chemin allongé. Seuls le son direct et
les réflexions du premier ordre sont masqués. Ni réflexion ni transmission par
l'obstacle.

## Accroche (estimée ; aucune charge admissible vérifiée)

Corps rigide formé du flybar et des modules, angles fixés. Masses et profondeur du centre
de gravité lues dans Composer ; centre de gravité des modules supposé à mi-hauteur.

- **1 point** : l'ensemble tourne jusqu'à placer le centre de gravité à la verticale du
  pivot ; chaque trou du flybar donne un site. Par défaut (« Auto : flybar de niveau »,
  comme Composer), le trou retenu est celui qui laisse le flybar le plus à plat ; le site
  vient alors de l'angle flybar → module 1, à l'inclinaison résiduelle près (pas entre
  deux trous).
- **2 points** : le site est réglé par les moteurs ; le poids se répartit selon les
  bras de levier horizontaux :
  `F_avant = P·(x_arrière − x_G)/(x_arrière − x_avant)`, `F_arrière = P − F_avant`.
  Si une charge devient négative, le site demandé est impossible : la chaîne se détend et
  l'ensemble pend sur l'autre point seul (centre de gravité à sa verticale). Ce site réel
  est celui qu'utilise le calcul acoustique. L'élingue de rappel n'est pas modélisée.

Hypothèses à comparer à Composer : avant du flybar aligné sur la face avant du module 1,
angle flybar / module 1 (0 par défaut), point de pivot au-dessus du flybar à la distance
du fichier, position des trous sans tenir compte du sens du pivot (VA / VD). Manilles,
élingues et moteurs ne sont pas comptés.

## Angles proposés (estimés)

Dans le plan vertical du line array, le long de la ligne d'écoute (sol, gradins, hauteur
d'oreille) entre le public le plus proche et le plus lointain, on minimise :

- l'écart RMS du niveau par bande d'octave à une pente visée (0 dB par doublement =
  niveau constant) ;
- moins un faible bonus de niveau moyen ;
- plus une pénalité de débordement : niveau moyen de 3 à 8 m au-dessus des oreilles sur
  le dernier tiers de la zone, s'il dépasse celui du public.

Variables : angles entre modules (crans permis du modèle), angle flybar → module 1
(goupille de la patte arrière du flybar), et site (2 points, avec la part minimale de
poids par point comme contrainte) ou trou du pivot (1 point, le site découle alors du
poids). Recherche par descente coordonnée à partir de deux départs (visée géométrique et
réglage actuel), le meilleur est gardé. Calcul en champ libre, line array seul,
directivité générique.

Vérification de la recherche (pas du modèle) : sur 4 × T4 en accroche 1 point, flybar de
niveau, la recherche exhaustive des 2 401 combinaisons (3 angles et angle flybar → 1,
7 crans chacun) donne le même optimum que l'optimiseur ; un test compare aussi à une
recherche exhaustive à site fixe. Les réglages voisins diffèrent souvent de moins de
0,2 dB RMS : écart non significatif vu les incertitudes du modèle. Ce qui n'est PAS
vérifié : que le critère et la directivité générique reflètent la répartition réelle
(comparaison à Composer ou à une mesure à faire).

Forme en J (option par défaut) : chaque angle est supérieur ou égal à celui du dessus ;
la recherche projette chaque essai sur cette contrainte (contrôlée par recherche exhaustive
dans les tests). Sur un line array court (4 × T4, 0,96 m de haut), la forme ne règle
surtout le haut du spectre : sous ≈ 700 Hz, l'ensemble (≈ 1,4 λ à 500 Hz) est trop court pour diriger le son
verticalement, et un J prononcé surexpose le premier rang.

Réglage manuel (*Régler les angles*) : un curseur par angle sur les crans du modèle ;
l'aperçu affiche, par bande, l'écart à la moyenne le long du public (même calcul que
l'optimiseur), et l'écart RMS.

## Régularité et optimiseur de couverture (estimés)

Zone du public : rectangle (auto : largeur de la salle moins 0,5 m de chaque côté, du
bord du plateau + 1 m jusqu'au mur du fond − 0,5 m), à hauteur d'oreille, points dans
les obstacles exclus.

Régularité : écart P90 − P10 du niveau sur la zone (80 % des places dans cet écart).
L'affichage « Régularité » montre le niveau moins la médiane de la zone.

Optimiseur : pour chaque bande d'octave choisie (500 Hz à 8 kHz par défaut, 3 fréquences
par octave, moyenne énergétique), on calcule P90 − P10 sur la zone avec les line arrays
et enceintes seuls (réflexions comprises selon les réglages). Score = moyenne des écarts
+ 0,5 × la baisse du niveau médian par rapport au départ (évite de « régulariser » en
visant les murs). Variables : angle flybar → 1, angles (crans permis, forme en J en
option), site (2 points) ou trou (1 point, site imposé par le poids), azimut (±
azimut_max autour du départ), hauteur (bornes choisies). Descente coordonnée avec
recherche linéaire, pas d'azimut 5° → 1°, de hauteur 1 m → 0,25 m. Optimum local à
partir des réglages actuels. Exemple (projet réel de l'utilisateur, 2 × 4 × T4) : écart
moyen 13,4 → 7,2 dB, hauteur libre 6,6 dB. Rien de cela n'est comparé à Composer ou à
une mesure : non validé.

## Mécanique d'accroche représentée (DVA, VIO et semblables)

- crochet sur le pont dans un des trous du dessus du flybar : seul point porteur en
  accroche 1 point ;
- pattes avant : charnières ; chaque module tourne autour de l'arête avant du précédent,
  le module 1 sous l'avant du flybar ;
- pattes arrière à goupilles : fixent l'angle entre le flybar et le module 1 puis entre
  modules ; une fois goupillé, l'ensemble est un corps rigide.
