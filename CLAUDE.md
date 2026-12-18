# COVECE : contexte du projet

Nom (décembre 2026) : **COVECE** (« Ce qu'On Voit Est Ce qu'on Entend »), choisi par l'utilisateur ; ancien nom « Scène sonore ». Sous-titre « What you see is what you hear » **seulement** dans le README, « À propos » et le lanceur de bureau (les deux côte à côte ailleurs font bizarre). Ne pas utiliser WYSIWYG / WYSIWYH comme nom : marques « WYSIWYG » de CAST Group enregistrées dans l'UE (009242447 verbale, classes 35/38/41/42 ; 010184133 figurative, classes 9/41/42). Module Python `covece` (`src/covece/`, ancien `scene_sonore`) ; réglages `~/.config/covece/` (l'ancien `~/.config/scene-sonore/` est relu tant que le nouveau n'existe pas, jamais modifié) ; fichiers `.scene.json` inchangés ; commande `covece` (alias `scene-sonore`). Le dossier du projet reste `~/Documents/scene-sonore`.

Ce fichier donne à une session Claude Code tout le contexte de la conversation d'origine. Réponds en **français**, de façon concise et honnête sur les limites du modèle.

## Objectif

Remplacer à terme **dBTechnologies Composer** (logiciel Windows de prédiction pour line arrays VIO/DVA, écrit en VB6) par une application **open source, multiplateforme, belle, rapide et fiable**. L'utilisateur aime l'open source et travaille sous Linux (Ubuntu/Debian, VSCodium, Python 3.13, session Wayland ou X11).

Fonctions voulues :
- visualiser la répartition sonore en 2D et en 3D ;
- construire la salle, avec un **matériau par surface** (béton, contreplaqué, carton, bâche, rideau, public...) et calculer **angles et retards de réflexion** ;
- placer des **scènes complètes** (plateau, line arrays, subs), avec plusieurs scènes en option avancée (festival) ;
- calculer les **interférences**, avec un coefficient de déphasage entre line arrays (0 par défaut), des délais et des inversions de polarité ;
- estimer le son **derrière les line arrays** ;
- plus tard : import d'une scène depuis un format d'échange (ex. MVR) pour une compatibilité « WYSIWYG light » ; import de mesures (ex. Open Sound Meter, REW) pour comparer simulation et réalité.

Configuration par défaut voulue : deux line arrays en hauteur sur les côtés, deux subs au sol au centre.

Contexte d'usage : l'utilisateur travaille sur de grosses prestations (RTA et réglages sur place). Les accroches sont **vérifiées ensuite dans le logiciel original** par le responsable de la prestation.

## Règles de conduite

- **Sécurité** : les angles et charges d'accroche concernent des enceintes suspendues au-dessus de personnes. Ne jamais présenter un calcul comme validé. L'application doit afficher clairement qu'elle **ne certifie aucune accroche** ; la validation de charge reste à Composer.
- **Accroche (demande de l'utilisateur, décembre 2026)** : ce qui compte est la **répartition du poids** (centre de gravité, trou du pivot, part avant / arrière), calculée **en même temps** que les angles ; la charge maximale admissible est l'affaire des régisseurs et techniciens : ne pas la vérifier ni l'afficher comme critère. Le but des simulations : les angles et l'accroche qui donnent la meilleure répartition du son dans la salle.
- **Exactitude** : distinguer ce qui est mesuré, calculé exactement et estimé. Marquer « non validé » tout résultat non comparé à Composer ou à une mesure. Tester par de petits cas dont on connaît la réponse (ex. deux sources identiques à égale distance : 0 dB d'écart ; délai de 5 ms à 100 Hz : annulation).
- **Licence et données** : la licence de Composer interdit de décompiler, désassembler et céder le logiciel à des tiers. L'utilisateur lit les fichiers texte de sa propre installation (pas de décompilation). **Ne jamais copier, intégrer ni redistribuer ces données dans le dépôt** : l'application doit les lire depuis le dossier d'installation de Composer indiqué par l'utilisateur. Ajouter `ini/`, `images/`, `icons/` et tout ce qui vient de Composer au `.gitignore`. Ne pas décompiler l'exécutable. Pistes légales pour des données ouvertes : demander l'autorisation à AEB Industriale (info@dbtechnologies-aeb.com), utiliser des mesures propres, ou les fichiers GLL publiés par dBTechnologies pour EASE Focus 3. L'utilisateur n'est pas juriste et moi non plus : rester prudent avant toute publication.
- Ne pas inventer de données acoustiques. Les coefficients d'absorption actuels sont des **ordres de grandeur provisoires** à remplacer par des valeurs sourcées.

## Environnement

- Dossier de travail : `~/Documents/scene-sonore/`, disposition `src/` ; `.venv` avec le paquet installé en mode éditable (`.venv/bin/pip install -e ".[dev]"` : PySide6, pyqtgraph, PyOpenGL, numpy, pytest, pyflakes). Pas encore de dépôt git.
- Lancer : `./lancer.sh` (application, `python -m covece`) ou `./lancer.sh projet.scene.json`. Le script retire `LD_LIBRARY_PATH` et `PYTHONPATH`, car un PySide6 installé dans `~/.local` provoquait une erreur de symbole Qt.
- Tests : `.venv/bin/python -m pytest` (127 tests, dont 16 d'interface sans écran ; un test relit toute l'installation de Composer si elle est présente) et `.venv/bin/python -m pyflakes src tests`.
- Si la 3D reste noire sous Wayland : `QT_QPA_PLATFORM=xcb`.
- Test d'interface sans écran : lancer avec `XDG_CONFIG_HOME` dans le scratchpad pour ne pas toucher la configuration de l'utilisateur ; `QT_QPA_PLATFORM=offscreen` suffit pour tout sauf le rendu 3D (xvfb-run n'est pas installé). Pour la 3D, utiliser `QT_QPA_PLATFORM=xcb` sur l'écran et capturer avec `fenetre.grab()` : `grabFramebuffer()` renvoie une image noire dans les onglets.
- Réglages utilisateur : `~/.config/covece/config.json` (dossier de Composer ; ancien emplacement `~/.config/scene-sonore/` relu si besoin).
- Anciens prototypes déplacés hors du projet : `~/Documents/scene-sonore-archives/prototypes/`.

## Code (version 0.2, décembre 2026)

Voir `README.md` (organisation), `docs/modele-physique.md` (formules, exact / estimé), `docs/donnees-composer.md` (formats) et `docs/PLAN.md`. Points clés :

- `physique.py` : `pression(points, sources, freqs, salle, ordre, c, air, obstacles)` renvoie la pression complexe (nf, n). Sources images d'ordre ≤ 3 dans une `SalleBoite` ; `Directivite` paramétrique (sinc vertical, lobe horizontal à −6 dB au demi-angle, rejet arrière ; `f_controle ≤ 0` = rejet à toutes les fréquences ; axes par direction acceptés) ; Linkwitz-Riley 4 (croisement 120 Hz par défaut, demande de l'utilisateur) ; ISO 9613-1.
- Gradins : `SalleBoite.gradins = (y0, pente)` ; rampe pleine, image d'ordre 1 sur le plan incliné (`Image.plan`, `matrice`), réflexions d'ordre 1 gardées seulement si l'impact est au-dessus du sol réel (`reflexion_valide`) ; ordres ≥ 2 à sol plat ; `dans_obstacles` exclut aussi le dessous de la rampe.
- `obstacles.py` : boîtes ; masquage du direct et des réflexions d'ordre 1 ; contournement par une ou deux arêtes ; Maekawa plafonné à 20 dB. Vectorisé (un seul appel `traversee` par `detour`) : les petits appels numpy répétés ruinent le parallélisme (GIL).
- `accroche.py` : repère local (u avant, w haut, origine arête avant haute du module 1) ; 1 point → site par trou ; 2 points → charges avant / arrière ; hypothèses listées dans le module.
- `optimisation.py` : descente coordonnée sur angles permis + site (2 points, contrainte `part_min`) ou trou (1 point) ; évaluation vectorisée en champ libre (≈ 1 à 2 s pour 12 modules).
- `calcul.py` : groupes cohérents par line array ; `placer_line_arrays` utilise le site imposé par le trou en accroche 1 point ; subs : `centre_acoustique_sub` = centre du caisson + demi-profondeur dans l'axe ; `grille_plan` / `positions_plan` pour l'outil Plans. Calcul réparti par blocs ≥ 4096 points.
- `rapport.py` : fiche de réglage (`construire` → `Fiche` de dictionnaires, `html_fiche` HTML autonome, images en base64, `resume_texte`) ; `blocs` = sections insécables, `assembler(fiche, blocs, sauts)` ; `profil_line_array` donne le profil (s, z) en mètres pour le dessin.
- `modele.py` : `SECTIONS` range les champs de chaque classe pour l'éditeur (sections repliables ; `proprietes.afficher(..., masques, lecture_seule, resume)`) ; projet version 2 (lit la version 1) ; `Obstacle`, `PlanCoupe`, champs d'accroche du `LineArray` (flybar, accroche, trou, jeu_prises, angle_flybar), `Sub.rejet_arriere_db`.
- `couverture.py` : optimiseur de couverture de la zone du public (`calcul.zone_public`, `masque_zone`, `regularite` = P90 − P10) ; tous les line arrays ensemble, par octave, variables angles / flybar / site ou trou / azimut / hauteur ; travaille sur une copie, `appliquer` recopie (clés « _ » ignorées). Dialogue `ui/dialogue_couverture.py` (Outils, Ctrl+K, bouton « Proposer… »).
- `subs_rapides.py` : configurations types des subs (`Params`, `construire(p, modele, c)` → subs + notes, `options_composer(table, config, colonnes)`, `depuis_scene`) ; menu `fen.menu_subs` (Édition, clic droit scène / sub), `configurer_subs(config | None)`, `annuler_config_subs` (garde la liste d'avant) ; dialogue `ui/dialogue_subs.py`. Tables « ef » : écart ≠ délai × c (valeurs reprises telles quelles).
- `ui/theme.py` : couleurs suivant le thème (`sombre()`, `couleur(nom)` clair / sombre, `style(widget, fabrique)` recalculé à chaud, `quand_change`, `lisible(rgb)` contraste WCAG ≥ 3 sur le fond, `styler_plot`) ; surveillance d'`ApplicationPaletteChange` et de `colorSchemeChanged`. Ne jamais coder une couleur d'interface en dur : passer par ce module. Carte, coupe, 3D : fond sombre volontaire ; fiche : toujours claire.
- `ui/commun.py`, tailles : `corps_defilant(dialogue)` → (corps défilant, pied fixe pour les boutons), `assouplir(racine)` (libellés longs à la ligne, longues listes réduites), `ajuster_taille(fenetre, l, h)` (≤ 95 % de l'écran). À utiliser pour tout nouveau dialogue ; texte long d'une case à cocher → infobulle.
- Sources : `calcul.categories(filtre)` → {« la », « ff », « sub »} ; anciens filtres texte gardés (« la » = line arrays + front fills) ; barre Analyse `ChoixSources` (sélection multiple, `valeur()`).
- `bibliotheque.py` : modèles ouverts tirés de documents publics cités (L-Acoustics MTD112b, manuel MTD v1.2) ; `Enceinte` (front fill, délai) avec `Directivite.couverture_v` (lobe vertical ponctuel) ; `ZonePublic` dans `Projet` ; modes de fréquence `octave` et `bande` (fmin, fmax).
- `ui/` : `fenetre.py` (barres Projet et Analyse, arbre avec menu contextuel, onglets = vues seulement, bibliothèque Composer en dialogue, `docks_droite` : un seul panneau visible à droite (`_seul_a_droite`, `_ranger_docks` corrige une disposition enregistrée), récents et géométrie dans config.json ; `selectionner(obj, ajouter)`, sélection multiple : `_afficher_groupe` édite un représentant (`_proxy`) et `_edition` recopie le seul champ modifié sur chaque objet ; rafraîchissements par les minuteries `t_editeur` / `t_arbre` ; retraits par identité `_retirer`), `carte.py`, `coupe.py`, `vue3d.py`, `reponse.py`, `reglage_angles.py` (QWidget de curseurs inséré dans la section « Angles » de l'éditeur via `afficher(..., inserts=)` ; les changements venant des curseurs passent par `_maj_editeur_en_place` / `editeur.rafraichir` au lieu de reconstruire l'éditeur ; appliqué en direct via `_propriete_modifiee`, aperçu par `optimisation.Evaluateur` ; `synchroniser()` appelé par `marquer_modifie`), `egalisation.py` (dock EQ : préréglages Composer par module, égaliseur paramétrique `eq.py` en filtres analogiques RBJ, courbes avec / sans), `export.py` (fiche de réglage : images hors écran de `Carte` / `Coupe`, PDF par `QTextDocument` + `QPdfWriter` à 96 dpi avec taille de page explicite ; `paginer` mesure ensemble les blocs d'une page et place les sauts), `dessin_la.py` (profil annoté d'un line array, QPainter), `plans.py` (outil Plans : dock + menu ajouté à l'ouverture ; ligne 0 de la liste = carte du public (`CartePublic`, non enregistrée), plans du projet décalés d'une ligne ; `PlanCoupe.suivre_auditeur` traité par `calcul.positions_plan` ; volume `calcul_volume` (grille de toute la salle, pas `pas_volume`, aperçu `APERCU` = 1 m envoyé par `annule.partiel`) réutilisé tant que `cle_calcul` (projet sans auditeur / plans / zone / mesures + fréquences + sources) ne change pas ; plans = tranches (`tranche`, interpolation entre deux couches) ; `_image` ne renvoie que les plans qui ont bougé ; animation par `GLImageItem` et matrice de transformation), `dialogues.py` (angles et accroche, MVR), `proprietes.py`, `composer_panneau.py`.
- Interprétations NON validées (à confirmer dans Composer) : tables « ln » / « ef » ; sens de l'angle des tables d'EQ ; code DVA « C-3 » = potard 3 (0 à 8, 9 positions comme sur le module selon l'utilisateur) ; colonne du milieu des SPL de subs ; `DepthBarycentre` depuis l'avant ; avant du flybar aligné sur le module 1 ; trous sans le sens VA / VD.

**Limites actuelles** : directivité générique (subs omnidirectionnels sauf saisie), absorption provisoire, réflexions spéculaires sans phase, diffraction des obstacles estimée et limitée à l'ordre 1, salle rectangulaire seulement, optimiseur de couverture = optimum local d'un critère estimé, préréglages d'EQ de Composer proposés mais non simulés (égaliseur paramétrique simulé), pas d'élingue de rappel, aucune charge admissible vérifiée (volontaire).

**Pièges pyqtgraph** : `GLSurfacePlotItem` attend `colors` en forme `(N, 4)` dans l'ordre (nx, ny) : transposer la carte (ny, nx) avant `.reshape(-1, 4)`. `GLImageItem` attend (nx, ny, 4) uint8. Les points `GLScatterPlotItem` utilisent `glOptions='translucent'`.

## Données de Composer (lecture seule, dossier `ini/` de l'installation)

Fichiers texte, souvent en latin-1 (lire avec `encoding="latin-1"`), fins de ligne CRLF, **virgule décimale** (`0,55`), commentaires commençant par `@`, colonnes séparées par `|` ou des tabulations.

- `ini/delays/delays_<modèle>.txt` : configurations de subs (end-fire, cardioïde...) avec fréquence d'atténuation, mode de délai, fréquences de croisement, délai en ms, écart en mm.
- `ini/equalizations/equalizations_<modèle>.txt` : préréglages d'EQ selon le nombre de modules, la plage d'angle, la distance et le décalage d'oreille.
- `ini/coefficients/coefficients_<modèle>.txt` : coefficients de forme du line array (J, spirale, J-spirale) selon le nombre de caissons et la hauteur.
- `ini/spls/spls_<modèle>.txt` : niveaux SPL par fréquence (valeurs séparées par `-`).
- `ini/directivities/directivities.txt` : angles de couverture par fréquence et par modèle (tableau grossier).
- `ini/flybarbarycentres/*.txt` : trous du pivot, capacités et centres de gravité des flybars.
- `ini/configurations/*.txt` : nombre minimal de modules recommandé, etc.
- `ini/general/startup.ini` : facteurs de correspondance entre modèles, échelle de couleurs SPL (90 à 135 dB), langue.

Les formules de prédiction (angles, SPL) sont dans l'exécutable : on ne les lit pas. Elles devront être reconstituées par la physique puis comparées à Composer.

## Historique : faire tourner Composer 6.7.0 sous Linux

Composer est un exécutable **PE32 en VB6** qui utilise `MSVBVM60`, `mscomctl`, `mscomct2`, `MSFlxGrd`, `MSChrt20` et `ComDlg32`. Symptôme d'origine sous Proton 11 (Steam, jeu non-Steam, préfixe `compatdata/3079086087`) : la colonne « System Models » s'affiche **mais reste vide**, donc les enceintes sont impossibles à choisir.

Essayé sans succès :
- `vb6run`, `comctl32ocx`, `comdlg32ocx`, `msflxgrd` dans le préfixe Proton (avec le Wine de Proton, car celui de Debian refuse un préfixe wow64) : les contrôles se chargent tous en version native ;
- le log Proton signalait `msdatsrc.tlb` introuvable ; un préfixe **Wine 32 bits neuf** (`~/.wine-composer`, Wine 10) avec `vb6run comctl32ocx comdlg32ocx msflxgrd mdac28` puis l'installeur `dbc_setup_6.7.0.exe` a supprimé cette erreur, mais la colonne reste vide.

Non encore testé : les choix « Series » et « Typology » (Flown / Ground Stacked) à faire avant que la liste se remplisse, les paramètres régionaux anglais (`LC_ALL=en_US.UTF-8`), une session X11 pure, un bureau virtuel Wine (`wine explorer /desktop=...`). Les exceptions `c000008f` dans les logs sont gérées par le programme et ne prouvent rien.

Ce blocage ne gêne pas le nouveau projet : les fichiers `ini/` sont lisibles directement.

## Feuille de route

Voir `docs/PLAN.md`. Fait : v0.1 (lecteur, scènes, salle, vues, mesures, JSON, MVR) et v0.2 (obstacles, subs cardioïde / end-fire possibles, accroche et répartition du poids, optimiseur d'angles, outil Plans 3D, réorganisation publiable).

Prochaines étapes : comparer à Composer (site obtenu par un trou, centre de gravité, angles, SPL) ; matériaux sourcés ; directivité autorisée (GLL, mesures) ; courbes des préréglages d'EQ ; salles non rectangulaires ; élingue de rappel ; export MVR.

Question en suspens : quel système l'utilisateur utilise le plus (VIO L210, DVA T12, autre), pour choisir les premiers cas à comparer.
