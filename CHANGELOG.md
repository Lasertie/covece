# Journal des modifications

## Non publié

- Intégration continue (GitHub Actions) : pyflakes et tests (Python 3.11 et 3.13) à chaque
  envoi. Pour chaque tag `v*` : exécutables compilés par Nuitka (Linux : fichier unique
  et AppImage ; .exe Windows ; .app macOS),
  paquets wheel et sdist, version GitHub créée avec ces fichiers.
- Tests et documentation : valeurs tirées des tables de Composer remplacées par des
  valeurs inventées au même format (aucune donnée de Composer dans le dépôt).

- Vue 3D : cube vert en arêtes sur la zone du public (du sol à « Hauteur », 2 m par
  défaut, champ de la zone du public ; affichage seulement).

- Paquet Python renommé `covece` (`src/covece/`, `python -m covece`). Réglages dans
  `~/.config/covece/` : l'ancien `~/.config/scene-sonore/` est relu tant que le nouveau
  n'existe pas, sans être modifié. Fichiers de projet inchangés.

- Logo : un œil dont la pupille émet des ondes sonores (`ressources/covece.svg`, icône
  de l'application et du lanceur ; `covece-logo.svg` avec le nom, pour fond clair).

- Nouveau nom : **COVECE** (« Ce qu'On Voit Est Ce qu'on Entend »), sous-titre « What you
  see is what you hear » dans le README, « À propos » et le lanceur de bureau. Commande
  `covece` (l'ancienne `scene-sonore` marche toujours) ; module, réglages et fichiers de
  projet inchangés.

- Boutons Source : affichage inversé, relâché = source prise en compte, enfoncé = exclue.
- Panneau Projet élargi d'environ 1 cm (une fois ; une largeur réglée ensuite est gardée).

- Fenêtres et dialogues adaptés aux petits écrans et aux grandes polices : le contenu
  des dialogues (couverture, subs, angles, export, MVR, bibliothèque Composer) défile,
  les boutons restent visibles ; aucune fenêtre ne dépasse l'écran ; les longs libellés
  vont à la ligne, les longs chemins et listes ne forcent plus la largeur ; panneaux
  latéraux plus étroits. Largeur minimale de la fenêtre principale en police 13 pt :
  1616 → 825 px.

- Plans de coupe : le son est calculé une fois sur un volume couvrant la salle (pas =
  résolution la plus fine des plans, 0,5 m par défaut) ; chaque plan en est une tranche
  interpolée. Déplacer un plan, en ajouter un, changer son orientation, le balayer ou
  déplacer l'auditeur ne recalcule rien tant que le son ne change pas. Aperçu grossier
  (pas de 1 m) affiché d'abord, puis affiné. L'animation ne renvoie plus l'image des
  plans immobiles ; les calculs laissent un cœur libre pour l'interface. Le champ « pas »
  des plans n'est plus utilisé.
- Sources (barre Analyse) : line arrays, front fills (et enceintes ponctuelles) et subs
  séparés, sélection multiple ; réponse au point avec une courbe « Front fills ».

- Plans de coupe : la carte du public (plan fixe à hauteur d'oreille) est la première
  entrée de la liste (visible, opacité) ; option « Suivre l'auditeur » par plan et
  « Tous les plans suivent l'auditeur » (panneau et menu Plans) : chaque plan passe par
  l'auditeur selon son orientation (hauteur d'oreille, y ou x) et se déplace avec lui.

- Interface adaptée au thème du système (clair ou sombre : Breeze, Fusion, macOS,
  Windows), sans style global imposé : bandeaux d'alerte et d'information, champs « ≠ »,
  erreurs, textes grisés et éléments inactifs prennent des couleurs lisibles sur le fond
  courant ; graphiques de courbes (réponse, égalisation, angles) sur le fond et avec les
  axes du thème, couleurs de tracé ajustées pour un contraste suffisant ; changement de
  thème pris en compte à chaud. Carte de dessus, coupe et 3D gardent leur fond sombre
  (palettes de niveau faites pour lui) ; la fiche PDF / HTML reste en clair.

- Configuration rapide des subs (*Édition → Configuration des subs*, clic droit sur une
  scène ou un sub) : ligne en phase, sub seul, cardioïde (en ligne : un sub retourné et
  inversé entre deux subs face au public, délai « crd » de Composer s'il existe, sinon
  profondeur / c ; option en pile ; gain des retournés), end-fire (rangées à λ/4 de la fréquence
  visée, délai entraxe / c), arc de délais ; d'un clic (réglages déduits des subs
  actuels) ou par « Personnaliser… » avec aperçu ; délais des tables de Composer au
  choix (« ef », « crd », « ln », interprétation non validée) ; gain, EQ et rejet du
  premier sub recopiés ; « Annuler la dernière configuration ».
- Correction : deux tests croyaient couper les réflexions par `reglages.ordre` (champ
  inexistant) au lieu de `salle.ordre`.

- Barre Analyse : modes « Octave » et « Bande de fréquences » (par défaut 250 Hz – 16 kHz,
  sans le grave) ; affichage « Régularité » (niveau − médiane du public) ; écart P90 − P10
  sur la zone du public dans la barre d'état.
- Zone du public (dans *Lieu*) : automatique ou saisie, dessinée en pointillé vert.
- *Outils → Optimiser la couverture* (Ctrl+K, « Proposer… ») : angles, azimut et hauteur
  de tous les line arrays ensemble, par octave, accroche recalculée à chaque essai ;
  avant / après et application au projet. Non validé.
- Enceintes ponctuelles (front fills, délais) : deux front fills génériques dans un nouveau
  projet ; modèle L-Acoustics MTD112b d'après le manuel publié (couverture 85°, 27,5 kg).
- Boutons et menus « Régler les angles » et « Optimiser les angles » retirés (curseurs dans
  l'éditeur ; raccourcis Ctrl+J et Ctrl+Maj+K conservés).

- Fiche de réglage : dessin de profil de chaque line array (modules, angles aux charnières,
  flybar, trou du pivot ou chaînes avec charges, centre de gravité, hauteurs) relié à un
  tableau par module (angle, visée, z bas, potard d'EQ) ; sections jamais coupées entre deux
  pages (blocs mesurés avant l'impression PDF ; `break-inside: avoid` dans le navigateur).
- Préréglages d'EQ affichés comme position du potard : « 3 (C-3) » (déduction : chiffre 0 à 8
  = position du sélecteur, lettre = famille de courbure ; non confirmé).
- Curseurs des angles dans la section « Angles » de l'éditeur (inspecteur de gauche),
  pour un line array ou un groupe ; ils mettent l'éditeur à jour sans le reconstruire.
  Ctrl+J / double-clic : déplie la section. À droite, un seul panneau à la fois
  (Égalisation, Plans) : en ouvrir un remplace l'autre.
- Croisement subs / têtes : 120 Hz par défaut (au lieu de 90 Hz) pour les nouveaux
  projets ; un projet enregistré garde sa valeur.

- Fiche de réglage (*Fichier → Exporter la fiche*, Ctrl+Maj+P, bouton « Fiche ») : PDF ou
  HTML autonome avec résumé des line arrays, angles module par module (visée, hauteur du
  bas, préréglage Composer), flybar → 1, site, trou du pivot ou charges, masse et centre de
  gravité estimés, subs, signal, égaliseurs, salle, obstacles ; vue de dessus et coupe de
  chaque line array (analyse actuelle ou large bande) ; résumé texte copiable. Mention
  « non validé, aucune accroche certifiée » en tête et en pied.

- Égalisation (*Outils → Égalisation*, Ctrl+Maj+E, panneau qui suit la sélection) :
  égaliseur paramétrique par line array ou sub (cloche, plateaux grave / aigu, passe-haut,
  passe-bas), pris en compte dans tout le calcul ; interrupteur « Égalisation active » ;
  courbe des filtres et réponse au point d'écoute avec / sans ; édition en groupe.
- Préréglages d'EQ de Composer proposés module par module (angle avec le module du dessus,
  portée visée) d'après la table de votre installation : codes à régler sur l'amplificateur,
  non simulés ; interprétation non validée.

- Réglage des angles en groupe : avec plusieurs line arrays sélectionnés, un curseur
  déplacé écrit sa valeur sur tous, les autres angles restent propres à chacun ; angles
  différents marqués « ≠ » ; « Tout à 0° » et « Rétablir » agissent sur chacun ; écart au
  profil affiché pour chaque line array du groupe.

- Réglage des angles : le panneau suit la sélection, y compris lorsqu'il était caché ou
  dans un onglet de fond (repris à sa réapparition) ; une scène sélectionnée affiche son
  premier line array ; un choix fait dans le panneau sélectionne le line array dans l'arbre.

- Sélection multiple dans l'arbre (et Ctrl+clic sur la vue de dessus) ; modification
  groupée : seul le champ modifié est écrit sur chaque élément, valeurs différentes
  marquées « ≠ » ; types mélangés : réglages de signal communs ; activer, dupliquer et
  supprimer groupés ; *Édition → Sélectionner tous les…* (Ctrl+Maj+A : line arrays).
- Correction : la suppression comparait les éléments par valeur ; deux line arrays
  identiques pouvaient être confondus. Comparaison par identité.

- Réglage manuel des angles : panneau à curseurs (crans du modèle, angle flybar → 1, site
  libre ou calculé par le poids), appliqué en direct au projet, aperçu de la régularité
  par bande, « même réglage » pour les line arrays identiques, Rétablir / Tout à 0°.
- Optimiseur vérifié par recherche exhaustive (test ajouté) ; libellé « Optimiser ».
- Optimiseur : option « Forme en J » (par défaut) : angles croissants ou égaux du haut
  vers le bas ; le panneau de réglage signale une forme qui n'est pas en J.
- Gradins masqués dans l'éditeur sauf en mode avancé ou s'ils sont déjà utilisés.

- Gradins intégrés au calcul : volume plein sous la rampe (exclu des cartes, coupes et
  plans 3D), réflexion du premier ordre sur la rampe (matériau « Surface des gradins »),
  réflexions du sol plat et du bas des murs supprimées là où les gradins les cachent ;
  gradins dessinés en 3D, ligne « Gradins » dans le tableau des réflexions ; départ
  géométrique de l'optimiseur sur la pente ; alerte si le dernier rang dépasse le plafond.
  Avant : seule la hauteur des points d'écoute suivait la pente.

- Interface simplifiée et réorganisée :
  - propriétés en sections repliables (Général, Position, Angles, Accroche, Signal…),
    champs sans objet masqués, valeurs calculées en lecture seule, alertes en haut et
    détails repliés ;
  - arbre du projet avec icônes de couleur, menu contextuel, Suppr / Ctrl+D / Ctrl+E ;
  - deux barres d'outils (Projet, Analyse) ; sources et affichage en boutons, échelle
    dans un menu déroulant ; fréquence masquée en large bande ;
  - onglets réservés aux vues ; la bibliothèque Composer passe dans *Outils* ;
  - clic sur la vue de dessus : sélectionne l'élément proche, sinon déplace l'auditeur ;
    la coupe et les réflexions suivent le line array sélectionné ;
  - menus Édition et Affichage, projets récents, géométrie de fenêtre mémorisée,
    *Aide → Prise en main* ; avertissement court et toujours visible dans la barre d'état.

- Obstacles inactifs : retirés de la carte et de la vue 3D.
- Accroche 2 points : si le centre de gravité sort de l'entre-deux des points, la chaîne
  se détend et le line array pend sur l'autre point ; ce site réel est utilisé par le
  calcul acoustique et par l'optimiseur (avant : site demandé conservé à tort).
- Coupe : profil des modules, chaînes, chaîne détendue en pointillés ; chaînes en 3D.
- Flybar sans points avant / arrière connus (DRK10, DRK20, DRKM5) : accroche 1 point
  imposée, le site du line array est calculé à partir du poids ; à l'ouverture d'un
  projet, le trou le plus proche du site saisi est choisi et signalé.
- Angle flybar → module 1 (goupille de la patte arrière du flybar) : cherché par
  l'optimiseur, affiché dans le tableau des angles, signalé s'il sort des crans.
- Accroche 1 point : trou « Auto : flybar de niveau » par défaut (comme Composer) ; le
  site vient de l'angle flybar → module 1 ; l'optimiseur respecte cette règle (option).
- Optimiseur : deux départs (géométrique et actuel), angles testés aussi avec le trou qui
  garde le site, pénalité de débordement au-dessus du public.

## 0.2.0 — décembre 2026

- Obstacles (boîtes) dans la salle : masquage du son direct et des réflexions du premier
  ordre, diffraction estimée (Maekawa) ; affichés sur la carte, en 3D et dans le tableau
  des réflexions.
- Subs : position au centre du caisson, centre acoustique en face avant (un caisson
  retourné émet depuis l'arrière), rejet arrière facultatif. Cardioïde et end-fire se
  construisent avec orientation, délai et polarité ; test de cardioïde ajouté.
- Accroche estimée : flybars lus dans Composer, centre de gravité, site donné par le trou
  du pivot (1 point), répartition du poids avant / arrière (2 points) ; dessin dans la
  coupe et en 3D. Aucune charge admissible vérifiée.
- Outil « Angles et accroche » : recherche conjointe des angles et de l'accroche pour une
  répartition régulière dans le public, avec part minimale de poids par point.
- Outil « Plans de coupe » (menu Outils) : plans horizontaux et verticaux en 3D, fixes
  ou balayés, vitesse, aller-retour, opacité ; panneau et menu dédiés.
- Projet version 2 (les projets version 1 restent lisibles).
- Réorganisation pour publication : disposition `src/`, `pyproject.toml`, licence GPL-3.0
  ou ultérieure, documentation, exemple, lanceur de bureau.

## 0.1.0 — décembre 2026

Première version : lecteur strict des fichiers de Composer, scènes, salle, réflexions,
carte, coupe, 3D, réponse au point, mesures, projet JSON, import MVR minimal.
