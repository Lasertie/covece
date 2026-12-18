<p align="center"><img src="src/covece/ressources/covece-logo.svg" alt="COVECE" width="360"></p>

# COVECE

*What you see is what you hear* — « Ce qu'On Voit Est Ce qu'on Entend ».

Prédiction acoustique open source pour line arrays et subs : répartition du son dans une
salle en 2D et en 3D, interférences, réflexions, obstacles, angles et accroche.
Python, Qt (PySide6), pyqtgraph ; Linux d'abord, multiplateforme.

> **Avertissement.** Les résultats sont des **estimations non validées**. L'application
> ne certifie **aucune accroche** : la répartition du poids qu'elle affiche est estimée
> et aucune charge admissible n'est vérifiée. Angles et accroche se valident dans le
> logiciel du fabricant (par exemple dBTechnologies Composer) par le responsable de la
> prestation.

## Installation

```sh
git clone <dépôt> covece && cd covece
python3 -m venv .venv
.venv/bin/pip install -e ".[dev]"
./lancer.sh                                  # application
./lancer.sh exemples/salle-exemple.scene.json
.venv/bin/python -m pytest                   # tests
```

Après `pip install`, la commande `covece` (ou `scene-sonore`) lance aussi l'application. Un lanceur de
bureau est fourni dans `packaging/covece.desktop`. Pour son icône :
`xdg-icon-resource install --novendor --size 128 covece.png covece` (PNG tiré de
`src/covece/ressources/covece.svg`), ou remplacer `Icon=covece` par le chemin
complet du SVG.

### Exécutable compilé

Chaque version publiée (page *Releases* du dépôt) contient pour Linux x86_64 un
exécutable en un seul fichier et une AppImage (icône et lanceur intégrés), un `.exe` pour Windows x86_64 et une application `.app` (zippée) pour macOS
Apple Silicon, compilés par
[Nuitka](https://nuitka.net) : le code Python est traduit en C puis compilé ; aucun
Python n'est à installer. Les exécutables ne sont pas signés.

Compiler soi-même (Linux : `patchelf` et un compilateur C nécessaires ; environ 10 min,
exécutable d'environ 57 Mo) :

```bash
.venv/bin/pip install -e ".[build]" "PyOpenGL<4"   # PyOpenGL 4 refusé par Nuitka 4.4
.venv/bin/python -m nuitka --mode=onefile --enable-plugin=pyside6 \
  --include-qt-plugins=imageformats,iconengines --include-package=pyqtgraph.opengl \
  --include-package-data=covece --nofollow-import-to=pytest \
  --nofollow-import-to=pyqtgraph.examples --nofollow-import-to=pyqtgraph.jupyter \
  --output-filename=covece packaging/covece_app.py
```

AppImage à partir du dossier `covece_app.dist` que la compilation ci-dessus laisse à côté
de l'exécutable (`appimagetool` et `rsvg-convert` nécessaires) :
`packaging/appimage.sh covece_app.dist COVECE-x86_64.AppImage`.

Publier une version : mettre à jour `__version__` et le CHANGELOG, puis
`git tag v0.2.0 && git push origin v0.2.0` ; le workflow `.github/workflows/ci.yml`
teste, compile pour les trois systèmes et crée la version avec les fichiers attachés.

Si la vue 3D reste noire sous Wayland : `QT_QPA_PLATFORM=xcb ./lancer.sh`.

## Interface

- **Panneau Projet** (à gauche) : le lieu (salle, auditeur, réglages, obstacles), les
  scènes et leur contenu, les mesures. Clic droit sur un élément : activer, dupliquer,
  supprimer, angles et accroche. En dessous, les propriétés rangées en sections
  repliables ; les champs sans objet sont masqués, les valeurs calculées (ex. site imposé
  par le poids en accroche 1 point) sont grisées, les alertes apparaissent en haut.
- **Sélection multiple** (Ctrl+clic, Maj+clic dans l'arbre ou sur la vue de dessus ;
  *Édition → Sélectionner tous les* line arrays, subs, obstacles) : un réglage modifié
  s'applique à tous les éléments sélectionnés, les autres gardent leur valeur propre.
  Les champs dont les valeurs diffèrent sont marqués « ≠ » et ne sont jamais écrits sans
  action. Line arrays et subs ensemble : gain, délai, polarité, déphasage, actif.
  Activer, dupliquer et supprimer agissent sur toute la sélection.
- **Barre Projet** : nouveau, ouvrir, enregistrer, *Ajouter* (line array, sub, obstacle,
  enceinte, scène), dupliquer, supprimer, *Égalisation*, *Plans de coupe 3D*, *Fiche*.
- **Barre Analyse** : une fréquence, tiers d'octave, octave ou **bande de fréquences**
  (par défaut 250 Hz – 16 kHz : sans le grave où subs et têtes interfèrent) ; sources
  prises en compte ; affichage niveau, **régularité** (écart à la médiane du public) ou
  interférences. La barre d'état donne l'écart P90 − P10 du niveau sur la zone du public.
- **Vues** : dessus, coupe, 3D, réponse au point, réflexions (Ctrl+1 à Ctrl+5). Sur la vue
  de dessus, un clic sur un élément le sélectionne, ailleurs il déplace l'auditeur ; la
  coupe suit le line array sélectionné.
- **Réglage des angles** (section « Angles » de l'éditeur ; Ctrl+J ou double-clic la déplie) : un curseur par angle
  calé sur les crans du modèle (et l'angle flybar → module 1), site réglable ou calculé
  par le poids, aperçu immédiat de la régularité le long du public ; option « même
  réglage » pour les line arrays identiques de la scène. Avec plusieurs line arrays
  sélectionnés, un curseur déplacé s'applique à tous (angles différents marqués « ≠ »).
- **Outils** : optimiser la couverture (Ctrl+K), égalisation, plans 3D (Ctrl+P),
  bibliothèque Composer. L'ancien optimiseur d'un line array seul reste sur Ctrl+Maj+K.
- *Aide → Prise en main* résume la démarche. Projets récents, taille de la fenêtre et
  disposition des panneaux sont mémorisés dans `~/.config/covece/config.json`.

## Fonctions

- **Salle** : parallélépipède, matériau par surface, gradins, **obstacles** (régie,
  poteaux, écrans, tours de délais) qui masquent le son direct et les premières
  réflexions (diffraction estimée).
- **Scènes** : plateau, line arrays, subs ; plusieurs scènes en mode avancé (festival).
  Par défaut : deux line arrays en hauteur sur les côtés, deux subs au sol au centre.
- **Line arrays** : modèle, nombre de modules, angles, site, azimut, délai, déphasage,
  polarité, gain ; flybar et mode d'accroche.
- **Zone du public** (dans *Lieu*) : rectangle calculé d'après la salle et le bord du
  plateau, ou saisi ; sert à l'indicateur de régularité et à l'optimiseur de couverture.
- **Optimiser la couverture** (*Outils*, Ctrl+K, bouton « Proposer… » des curseurs) :
  angles, azimut et, en option, hauteur de **tous les line arrays ensemble** pour un
  niveau le plus égal possible sur la zone du public, bande d'octave par bande d'octave ;
  l'accroche (trou ou site, répartition du poids) est recalculée à chaque essai.
  Tableau avant / après, « Appliquer au projet ». Estimation non validée.
- **Front fills et enceintes** : deux front fills génériques au bord du plateau dans un
  nouveau projet ; modèle « Front fill générique » (90° × 60°, estimé) et L-Acoustics
  MTD112b (dimensions, masse, couverture 85° d'après le manuel publié par le fabricant ;
  fréquence de contrôle et rejet arrière estimés).
- **Angles et accroche** (outil d'un line array seul) : recherche des angles qui donnent la répartition la
  plus régulière dans le public, **en même temps** que l'accroche : trou du pivot
  (1 point) ou site et répartition du poids avant / arrière (2 points), avec une part
  minimale par point choisie par l'utilisateur. Centre de gravité et masse estimés.
- **Configuration rapide des subs** (*Édition → Configuration des subs*, clic droit sur
  une scène ou un sub) : ligne en phase, sub seul, cardioïde (sub retourné entre deux
  subs face au public, ou en pile), end-fire, arc de délais, d'un clic ou par « Personnaliser… » avec aperçu des
  positions et des délais ; délais calculés ou tirés des tables de Composer ;
  « Annuler la dernière configuration ». Non validé.
- **Subs** : position du caisson, orientation, délai, polarité, gain, rejet arrière
  facultatif. Cardioïde, end-fire, arcs… se construisent librement en combinant ces
  réglages ; création possible depuis les tables de délais de Composer.
- **Égalisation** (*Outils → Égalisation*) : égaliseur paramétrique par line array ou
  sub (cloche, plateaux, passe-haut, passe-bas), simulé dans tout le calcul, avec la
  réponse au point d'écoute avec / sans ; préréglages de Composer proposés module par
  module d'après votre installation (codes à régler, non simulés, non validés).
- **Calcul** : somme complexe de toutes les sources (phases, délais, polarités,
  déphasage), croisement Linkwitz-Riley 24 dB/oct, réflexions par sources images
  (ordre 0 à 3), absorption de l'air ISO 9613-1 ; fréquence unique, tiers d'octave ou
  large bande.
- **Vues** : carte de dessus (niveau ou interférences), coupe verticale dans l'axe d'un
  line array (y compris derrière, avec flybar, centre de gravité et charges), 3D,
  réponse en fréquence au point, tableau des réflexions, niveau derrière les line arrays.
- **Plans de coupe 3D** (menu *Outils*) : plans horizontaux et verticaux, fixes ou
  **balayés** (hauteur, profondeur, largeur) avec vitesse, aller-retour et opacité
  réglables, ou **suivant l'auditeur** (un plan ou tous) ; la carte du public y figure
  comme plan fixe ; l'outil ajoute un panneau et un menu *Plans*.
- **Fiche de réglage** (*Fichier → Exporter la fiche*, Ctrl+Maj+P) : PDF ou page HTML
  à emporter sur place : dessin de profil annoté de chaque line array, résumé des line arrays (angles, flybar → 1, site, trou ou
  charges, hauteurs), détail module par module (visée, hauteur, préréglage Composer),
  accroche estimée, subs, délais, polarités, égaliseurs, salle, vue de dessus et coupes ;
  « Copier le résumé texte » pour un message. Tout y est marqué non validé.
- **Mesures** : import REW, Open Sound Meter, CSV ; superposition et recalage.
- **Échange** : projet JSON ; import MVR des positions (expérimental).

Ce qui est exact, ce qui est estimé et les formules utilisées : voir
[docs/modele-physique.md](docs/modele-physique.md) et *Aide → Limites du modèle*.

## Données de Composer

L'application peut lire les fichiers `ini/` **de votre propre installation** de
dBTechnologies Composer (détectée dans `~/.wine-composer`, `~/.wine` ou les préfixes
Proton, ou choisie par *Outils → Dossier de Composer*). Elle en tire dimensions, masses, centres
de gravité, angles permis, trous des flybars et tables de délais de subs.

Ces données **ne sont jamais copiées dans le dépôt ni redistribuées** : la licence du
fabricant l'interdit. L'exécutable n'est ni décompilé ni désassemblé. Le lecteur est
strict : une ligne qu'il ne sait pas interpréter est refusée et signalée ; les lignes
contradictoires sont signalées, jamais tranchées. Détails :
[docs/donnees-composer.md](docs/donnees-composer.md).

Sans Composer, l'application fonctionne avec des modèles génériques.

## Organisation

```
src/covece/
  physique.py       propagation, directivité, filtres, sources images, air
  eq.py             égaliseur paramétrique, préréglages de Composer par module
  rapport.py        fiche de réglage (HTML autonome, résumé texte)
  subs_rapides.py   configurations types des subs (ligne, cardioïde, end-fire, arc)
  couverture.py     optimiseur de couverture de la zone du public (tous les line arrays)
  bibliotheque.py   modèles ouverts (sources publiques citées), ex. L-Acoustics MTD112b
  obstacles.py      masquage et diffraction (Maekawa)
  geometrie.py      géométrie d'un line array, visée géométrique
  accroche.py       centre de gravité, trou du pivot, répartition du poids
  optimisation.py   recherche conjointe des angles et de l'accroche
  materiaux.py      coefficients d'absorption (PROVISOIRES)
  modele.py         projet, salle, scènes, line arrays, subs, obstacles, plans ; JSON
  calcul.py         projet → sources → cartes, coupes, plans, réponses, trajets
  config.py         réglages utilisateur (~/.config/covece/)
  formats/          lecteurs : Composer (lecture seule), mesures, MVR
  ui/               interface Qt (fenêtre, vues, outil Plans, dialogues)
tests/              tests pytest (cas à réponse connue, lecteurs synthétiques)
docs/               modèle physique, formats, plan de développement
exemples/           projets d'exemple (modèles génériques)
packaging/          lanceur de bureau
```

## Contribuer

Voir [CONTRIBUTING.md](CONTRIBUTING.md). Toute nouvelle grandeur doit dire si elle est
mesurée, calculée exactement ou estimée, et être couverte par un test à réponse connue.

## Licence

GNU GPL version 3 ou ultérieure : voir [LICENSE](LICENSE).
