# Site OpenParts (web)

Application Angular 22 : composants autonomes, rendu côté serveur (SSR),
détection de changements sans zone.js, TypeScript strict. Visionneuse 3D
three.js chargée à la demande.

## Pages

| Adresse | Page |
|---|---|
| `/` | Accueil : recherche, filtres rapides (matières, usages), dernières pièces |
| `/recherche?q=…&matiere=…&tag=…&licence=…&libre=1&validee=1&tri=…&page=…` | Résultats, filtres et facettes |
| `/p/<hôte>/<propriétaire>/<dépôt>?v=<tag>` | Fiche : visionneuse, verdict, dimensions, temps, filament, téléchargements, « Ouvrir dans le trancheur », validation, paramètres, versions, licence |
| autre | Page introuvable (statut 404) |

Les filtres et la recherche sont de vrais formulaires `GET` : ils fonctionnent
sans JavaScript. Les pages sont rendues par le serveur à chaque requête
(titre, description, lien canonique, Open Graph), puis hydratées.

## Données

- `src/app/api/generated/` : types générés depuis `spec/openapi.json`
  (`npm run api:types`, ou `make openapi` à la racine). Ne pas modifier à la
  main ; la CI vérifie qu'ils sont à jour.
- `src/app/core/api.ts` : client de l'API. Sur le serveur, l'API est appelée en
  interne (`OPENPARTS_API_INTERNAL_URL`) ; dans le navigateur, via `/api`
  (même origine, derrière Caddy). Les réponses obtenues pendant le rendu
  serveur sont transmises au navigateur : l'hydratation ne refait pas les
  requêtes.
- `src/app/core/slicers.ts` : liens « Ouvrir dans le trancheur »
  (`prusaslicer://`, `orcaslicer://`, `bambustudio://`), vers le 3MF.

## Configuration du serveur de rendu

| Variable | Rôle | Défaut |
|---|---|---|
| `OPENPARTS_API_INTERNAL_URL` | API vue du serveur de rendu | `http://127.0.0.1:8000` |
| `OPENPARTS_SITE_URL` | Adresse publique (liens canoniques) | `http://localhost:8080` |
| `OPENPARTS_SOURCE_URL` | Code source de la plateforme (pied de page, AGPL) | dépôt GitHub du projet |
| `NG_ALLOWED_HOSTS` | Hôtes acceptés par le rendu serveur | aucun : à définir |
| `PORT` | Port d'écoute | `4000` |

## Développement

```sh
npm ci
npm start            # http://localhost:4200, /api relayé vers http://127.0.0.1:8000
npm run lint         # ESLint (dont règles d'accessibilité des modèles)
npm run typecheck    # TypeScript strict
npm test             # tests unitaires (Vitest)
npm run build        # build de production (navigateur + serveur)
```

Tests de bout en bout (Playwright, ordinateur et téléphone, audit axe
WCAG 2.2 AA) contre la pile complète :

```sh
make e2e          # à la racine : pile démarrée et pièces d'exemple indexées
npm run e2e       # BASE_URL=http://localhost:8080 par défaut
```

## Langues

Le site existe en français (langue source, à la racine) et en anglais (sous
`/en/`), avec l'i18n intégré d'Angular : `npm run build` produit un build par
langue (`dist/…/browser/` et `browser/en/`), servis par le même serveur de rendu.
Les chemins des pages sont identiques dans les deux langues ; le sélecteur de
l'en-tête et les liens `hreflang` renvoient vers la même page dans l'autre
langue (`src/app/core/i18n.ts`). Seule l'interface est traduite : le nom et la
description d'une pièce viennent de son manifeste, dans la langue de l'auteur,
et les messages d'erreur renvoyés par l'API restent en français.

- Tout texte affiché se balise : attribut `i18n="@@zone.nom"` dans les modèles,
  `` $localize`:@@zone.nom:Texte` `` dans le code, avec un identifiant explicite.
- Après un ajout ou un changement de texte :
  `npx ng extract-i18n` (met à jour `src/locale/messages.json`), puis ajouter
  ou corriger la traduction dans `src/locale/messages.en.json`. Le build
  échoue tant qu'une traduction manque.
- `npm start` sert le français ; `npx ng serve -c development-en` l'anglais.
- Pages légales : la traduction anglaise est donnée pour information, la
  version française fait foi (mention affichée sur ces pages).
- Ajouter une langue : une entrée dans `i18n.locales` d'`angular.json`, un
  fichier `messages.<code>.json`, et la langue dans `LANGUAGES` (`core/i18n.ts`).

## Interface

Le standard de la catégorie, exécuté avec soin (références : MakerWorld,
Thingiverse, GitHub) : police système, fond neutre, un seul accent bleu,
couleurs d'état réservées au sens (validée, à vérifier, échec), thèmes clair
et sombre selon le système. Les jetons sont dans `src/styles.scss` ; les
décisions de conception sont décrites dans [`DESIGN.md`](../DESIGN.md).
