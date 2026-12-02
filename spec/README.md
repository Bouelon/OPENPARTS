# Le manifeste `piece.yaml`

Chaque pièce du catalogue est un dépôt git qui contient, à sa racine, un
fichier `piece.yaml`. Ce fichier décrit la pièce : son nom, sa licence, son
fichier OpenSCAD principal et ses paramètres.

La source paramétrique (`.scad`) est la vérité. Les fichiers STL, 3MF et les
vignettes sont régénérés par la plateforme à partir de ce manifeste : ne les
committez pas.

- Schéma JSON : [`piece.schema.json`](piece.schema.json) (draft 2020-12),
  généré depuis le modèle Pydantic `openparts.manifest.Manifest`.
- Exemples : [`examples/valid`](examples/valid) et
  [`examples/invalid`](examples/invalid) (chaque exemple invalide décrit
  l'erreur attendue).

## Exemple

```yaml
name: Support mural pour outils
version: 2.1.0
license: CC-BY-SA-4.0
description: Support à visser au mur, avec crochets réglables.
entrypoint: src/support.scad
authors:
  - Camille Martin <camille@example.org>

parameters:
  - name: largeur
    type: number
    default: 120
    min: 60
    max: 250
    description: Largeur totale, en mm.

material: [PETG, PLA]
tolerance_mm: 0.2
print:
  layer_height_mm: 0.2
  infill_percent: 30
  supports: none
tags: [atelier, rangement]
```

Le manifeste complet de référence est
[`examples/valid/complet.yaml`](examples/valid/complet.yaml).

## Champs obligatoires

| Champ | Type | Règles |
|---|---|---|
| `name` | texte | Nom d'affichage, une ligne, 100 caractères au plus. |
| `version` | texte | [Semver](https://semver.org/lang/fr/) strict, sans « v » : `1.0.0`, `2.1.0-beta.1`. |
| `license` | texte | Expression [SPDX](https://spdx.org/licenses/) parmi les licences acceptées (voir plus bas). |
| `description` | texte | À quoi sert la pièce, 2 000 caractères au plus. |
| `entrypoint` | texte | Chemin du fichier OpenSCAD principal, relatif à la racine du dépôt, avec `/` comme séparateur, extension `.scad`. Ne peut pas sortir du dépôt (`..`). |
| `authors` | liste | Au moins un auteur (voir plus bas). |

## Champs facultatifs

| Champ | Type | Règles |
|---|---|---|
| `parameters` | liste | Paramètres modifiables, 100 au plus (voir plus bas). |
| `material` | liste | Matières conseillées, par ordre de préférence, parmi : `PLA`, `PLA-CF`, `PETG`, `PETG-CF`, `ABS`, `ASA`, `TPU`, `PA`, `PA-CF`, `PC`, `HIPS`, `PVA`, `RESIN`. Sans doublon. |
| `tolerance_mm` | nombre | Jeu d'assemblage prévu par le modèle, en mm, entre 0 (exclu) et 5. |
| `print` | objet | Réglages recommandés : `layer_height_mm` (0 exclu à 1), `infill_percent` (entier, 0 à 100), `supports` (`none`, `buildplate` ou `everywhere`). |
| `image` | texte | Chemin relatif d'une image de la pièce (PNG, JPEG ou WebP, 5 Mo au plus), affichée comme vignette à la place du rendu automatique. Le rendu reste calculé (pièces semblables). Une image absente fait refuser le tag ; un fichier qui n'est pas une image est ignoré et signalé dans le journal du build. |
| `recommended_by` | texte | Qui propose `material` et `print` : `author` (l'auteur du modèle, qui les a essayés) ou `maintainer` (le mainteneur du dépôt, sans essai de l'auteur). Absent : `maintainer` si `forked_from` est renseigné, sinon `author`. Le site affiche « suggérés, non testés par l'auteur » pour `maintainer`. |
| `tags` | liste | Mots-clés, 20 au plus : minuscules, chiffres et tirets, 32 caractères au plus, sans doublon. |
| `forked_from` | texte | URL `https://` du dépôt d'origine, si la pièce est un fork. |
| `translations` | objet | Nom et description dans d'autres langues (voir plus bas), 20 langues au plus. |

### Traductions

`name` et `description` sont écrits dans la langue de votre choix. Pour les
autres langues, ajoutez une entrée par code de langue ISO 639 en minuscules
(`en`, `de`, `es`… ; pas `en-GB`). Chaque entrée donne le nom, la description
ou les deux. Le site affiche la traduction de sa langue si elle existe, sinon
`name` et `description`.

```yaml
name: Cale de porte
description: Cale pour bloquer une porte, hauteur réglable.
translations:
  en:
    name: Door wedge
    description: Wedge to hold a door open, adjustable height.
```

### Auteurs

Deux formes, que l'on peut mélanger :

```yaml
authors:
  - Camille Martin                        # forme courte
  - Ada Lovelace <ada@example.org>        # forme courte avec courriel
  - name: Atelier Partagé                 # forme objet
    email: contact@atelier.example.org    # facultatif
    url: https://atelier.example.org      # facultatif, https uniquement
```

### Paramètres

Un paramètre correspond à une variable de premier niveau du fichier OpenSCAD.
La plateforme construit la pièce avec les valeurs par défaut.

| Clé | Obligatoire | Règles |
|---|---|---|
| `name` | oui | Nom de la variable OpenSCAD : lettre ou `_`, puis lettres, chiffres, `_`. Pas de mot réservé (`module`, `for`…). Unique dans le manifeste. |
| `type` | oui | `number`, `integer`, `boolean`, `string` ou `enum`. |
| `default` | oui | Valeur du type déclaré. |
| `min`, `max` | non | Bornes, pour `number` et `integer` uniquement. `min ≤ default ≤ max`. |
| `choices` | pour `enum` | Liste non vide de textes ou de nombres, sans doublon. `default` doit en faire partie. |
| `description` | non | Rôle du paramètre, unité comprise. |

Les types sont stricts : `default: "10"` (texte) est refusé pour un `number`,
et `default: 2.5` est refusé pour un `integer`.

## Licences

Le catalogue n'accepte que des licences libres ou ouvertes. Une expression
peut combiner plusieurs licences (`MIT OR Apache-2.0`). Les identifiants sont
insensibles à la casse et normalisés (`mit` devient `MIT`).

- **Libres** : `CC0-1.0`, `Unlicense`, `0BSD`, `CC-BY-3.0`, `CC-BY-4.0`,
  `CC-BY-SA-3.0`, `CC-BY-SA-4.0`, `MIT`, `ISC`, `BSD-2-Clause`, `BSD-3-Clause`,
  `Apache-2.0`, `Zlib`, `MPL-2.0`, `LGPL-2.1-only`, `LGPL-2.1-or-later`,
  `LGPL-3.0-only`, `LGPL-3.0-or-later`, `GPL-2.0-only`, `GPL-2.0-or-later`,
  `GPL-3.0-only`, `GPL-3.0-or-later`, `AGPL-3.0-only`, `AGPL-3.0-or-later`,
  `CERN-OHL-P-2.0`, `CERN-OHL-W-2.0`, `CERN-OHL-S-2.0`, `TAPR-OHL-1.0`,
  `SHL-0.51`.
- **Acceptées mais non libres** (usage commercial interdit, signalé sur la
  fiche de la pièce) : `CC-BY-NC-3.0`, `CC-BY-NC-4.0`, `CC-BY-NC-SA-3.0`,
  `CC-BY-NC-SA-4.0`.
- **Refusées** : toute autre licence, en particulier les licences « ND » (pas
  de modification), incompatibles avec les forks, et les licences
  propriétaires (`LicenseRef-…`).

## Erreurs

Un manifeste invalide est refusé avec la liste complète des erreurs, chacune
avec sa ligne et son emplacement :

```text
piece.yaml : 2 erreurs
  - piece.yaml, ligne 3, version : doit être un texte (reçu : nombre 1.5) ; mettez la version entre guillemets si besoin, par exemple « "1.0.0" »
  - piece.yaml, ligne 9, parameters[0] : min doit être inférieur ou égal à max (50 > 30)
```

Un champ inconnu est une erreur : c'est presque toujours une faute de frappe
(`licence` au lieu de `license`).

### Pièges YAML courants

- `version: 1.5` est lu comme un nombre : écrivez `version: 1.5.0` ou
  `version: "1.5.0"`.
- Une valeur qui contient `: ` doit être entre guillemets.
- Indentez avec des espaces, jamais avec des tabulations.

## Limites de sécurité

Le manifeste vient d'un dépôt tiers et il est lu comme une donnée non fiable :

- 64 Kio au plus, encodé en UTF-8 ;
- un seul document YAML ;
- pas d'ancres ni d'alias (`&`, `*`) ;
- pas d'étiquettes explicites (`!!python/…`, `!perso`) ;
- 16 niveaux d'imbrication au plus ;
- pas de clé dupliquée.

## Versions et tags git

Chaque tag git de version (`v1.2.0` ou `1.2.0`) devient une version de la
pièce. Le champ `version` du manifeste de ce tag doit être le numéro du tag,
sans le « v » : un tag `v1.2.0` dont le manifeste annonce `1.1.0` est
refusé avec une erreur lisible. Les autres tags (`brouillon`, `v2`) sont
ignorés. Une version publiée est immuable : déplacer son tag n'a aucun
effet, publiez un nouveau numéro.

## Valider un manifeste en local

```sh
uv run openparts-manifest validate chemin/vers/piece.yaml
```

Après une modification du modèle, régénérez le schéma (un test échoue sinon) :

```sh
make schema
```
