# Fichiers de dBTechnologies Composer

L'application lit, **sans les copier**, les fichiers texte du dossier `ini/` d'une
installation de Composer fournie par l'utilisateur. La licence de Composer interdit de le
décompiler, de le désassembler et de le céder à des tiers ; aucune donnée de Composer
n'est intégrée au dépôt (voir `.gitignore`). Les formules de prédiction de Composer sont
dans l'exécutable : elles ne sont pas lues.

Pistes pour des données ouvertes : demander l'autorisation à AEB Industriale, utiliser
des mesures propres, ou les fichiers GLL publiés par le fabricant pour EASE Focus 3.

## Conventions observées

Fichiers texte souvent en latin-1 (parfois UTF-8 avec BOM), fins de ligne CRLF, **virgule
décimale**, commentaires commençant par `@` (ou `;` dans les `.ini`), colonnes séparées
par `|` ou des tabulations.

| Fichier | Contenu utilisé |
|---|---|
| `general/systemModules.ini` | modèles : type (flybar, sub, module…), dimensions (mm), masse (g), `DepthBarycentre` (profondeur du centre de gravité depuis l'avant, mm), angles permis, familles compatibles (`world`) |
| `flybarbarycentres/flybarbarycentres_<flybar>.txt` | trous du pivot (x depuis l'avant du flybar, libellé, capacité gardée en texte brut), `[offset]`, `[pivothookingpointdistance]`, `[pickuppoints]` (points de levage avant / arrière, x depuis l'avant et y depuis le dessus) |
| `delays/delays_<modèle>.txt` | configurations de subs (end-fire, ligne…) : délais et écarts |
| `equalizations/equalizations_<modèle>.txt` | préréglages d'EQ : code proposé par module (non simulé) ; DVA « C-3 » : chiffre 0 à 8 = position supposée du potard d'EQ du module, lettre = famille de courbure (S, C, MC) ; VIO : « forme-eq1-eq2 » |
| `coefficients/`, `spls/`, `directivities/`, `configurations/` | lus et contrôlés ; pas encore utilisés dans le calcul |

Les capacités et limites de force des flybars ne sont **pas** utilisées : la
vérification de charge reste à Composer et au responsable de la prestation.

## Interprétations non validées

- tables de délais « ln » : écart = espace entre caissons (entraxe = largeur + écart) ;
  « ef » : écart = entraxe entre rangées, délai par rangée. Contrairement à ce que
  supposait la version précédente, l'écart ne vaut pas délai × c (vérifié sur une table
  de sub, rapport nettement différent de c) : les deux valeurs sont reprises telles
  quelles ;
  sens de la colonne « mode » (1 ou 2) inconnu ;
- « crd » (cardioïde) : un délai sans disposition décrite ; la configuration rapide
  l'applique aux subs retournés (en ligne, entre deux subs face au public) ; il diffère du
  délai physique déduit de la profondeur du caisson : écart à comprendre ;
  « c », « lr », « lrc » : lignes sans délai ni écart, non utilisées ;
- sens de l'angle dans les tables d'EQ ; colonne du milieu des fichiers SPL de subs ;
- `DepthBarycentre` mesuré depuis la face avant ; position des trous sans le sens du
  pivot (VA / VD).

## Constats sur les fichiers (version 6.7.0)

- une table de délais VIO contient deux blocs end-fire contradictoires (délais proches
  mais différents pour la même configuration) ;
- la ligne « ln 14 » contient `15` dans une série symétrique (faute de frappe probable) ;
- `spls_k5.txt` est refusé (deux groupes de colonnes sans en-tête) ;
- `MaxSpl` peut être une liste.
