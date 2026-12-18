# Plan de développement

Application de prédiction acoustique open source (Python, PySide6, pyqtgraph, numpy).
**Elle ne certifie aucune accroche** : la répartition du poids est estimée, aucune
charge admissible n'est vérifiée ; la validation reste à faire dans Composer.

Règle : aucun calcul dans l'interface ; tout ce qui est calculé est testable sans écran.

## Fait

**0.1** : lecteur strict des fichiers `ini/` de Composer ; consultation des tables d'EQ
et de délais ; modèle multi-scènes ; salle avec matériaux et gradins ; réflexions
jusqu'à l'ordre 3 ; carte, coupe, 3D, réponse au point ; croisement LR4 ; niveau derrière
les line arrays ; import de mesures ; projet JSON ; import MVR minimal.

**0.2** : obstacles avec diffraction estimée ; subs repérés au centre du caisson avec
centre acoustique en face avant et rejet arrière facultatif (cardioïde, end-fire
possibles sans mode dédié) ; accroche estimée (centre de gravité, trou du pivot,
répartition avant / arrière) à partir des flybars de Composer ; recherche conjointe des
angles et de l'accroche ; outil « Plans de coupe » 3D avec balayage ; réorganisation
pour publication.

## À faire

1. Comparer à Composer sur des cas simples (angles, site obtenu par un trou, centre de
   gravité, SPL) et marquer ce qui concorde.
2. Matériaux sourcés (remplacer les valeurs provisoires de `materiaux.py`).
3. Directivité et phase réalistes à partir de données autorisées (GLL publiés pour EASE
   Focus, mesures propres, accord d'AEB) ; directivité des subs.
4. Préréglages d'EQ : codes proposés par module (fait, non validé) ; les simuler si leurs courbes deviennent disponibles (mesure ou dBTechnologies).
5. Salles non rectangulaires, réflexions sur le plateau et les obstacles, marches et
   réflexions d'ordre ≥ 2 sur les gradins.
6. Élingue de rappel (pullback) dans l'accroche ; export MVR. Fait : fiche de réglage PDF / HTML (Fichier → Exporter la fiche).

7. Configuration rapide des subs : fait (Édition → Configuration des subs, clic droit) ;
   reste à confirmer le sens des tables « ef » (mode 1 / 2), « crd » (disposition) et
   « ln » de Composer.
8. Line arrays mixtes : un modèle par module (ex. T12 en haut, T4 dessous, comme la scène
   DJ du projet de référence) ; poids, centre de gravité et directivité par module.
9. Zone calme : zone à protéger (ex. coin sieste au croisement de deux scènes) dont le
   niveau doit rester bas ; indicateur dédié et critère de l'optimiseur de couverture
   (régularité dans le public, niveau minimal dans la zone calme).

## Hors d'atteinte sans données autorisées

- Directivité et phase réelles des enceintes.
- Formules d'angles et de SPL de Composer (dans l'exécutable : on ne les lit pas).
- Vérification des charges admissibles : **jamais** dans cette application.
