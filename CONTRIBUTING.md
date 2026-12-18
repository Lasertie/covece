# Contribuer

Merci de votre intérêt. Quelques règles, parce que l'application touche à la sécurité
des personnes (enceintes suspendues) et à la licence d'un logiciel tiers.

## Sécurité

- Ne jamais présenter un résultat comme validé. Toute grandeur nouvelle dit si elle est
  **mesurée**, **calculée exactement** ou **estimée**, et l'interface l'affiche.
- L'application ne vérifie aucune charge admissible et ne doit pas commencer à le faire :
  la validation d'une accroche reste au fabricant et au responsable de la prestation.

## Données de tiers

- Ne jamais ajouter au dépôt de fichier provenant de dBTechnologies Composer (ou d'un
  autre logiciel propriétaire), ni de valeur recopiée de ces fichiers. Les tests
  utilisent des fichiers synthétiques.
- Ne pas décompiler ni désassembler de logiciel propriétaire.
- Données acoustiques (absorption, directivité) : citer la source ; à défaut, marquer
  « provisoire ».

## Code

- Python ≥ 3.11 ; le calcul (`src/covece/*.py`) ne dépend pas de l'interface.
- Tests à réponse connue (par exemple : deux sources identiques à égale distance donnent
  +6 dB ; un délai de 5 ms à 100 Hz annule deux sources identiques).
- Avant d'envoyer une modification :

```sh
.venv/bin/python -m pytest
.venv/bin/python -m pyflakes src tests
```

- Textes de l'interface et documentation en français.
