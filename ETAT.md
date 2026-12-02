# État du projet OpenParts

Point d'étape pour reprendre le travail (personne ou session Claude Code),
notamment sur le serveur de production. Mis à jour le 18 novembre 2026.

> **Où est le code ?** Tout le travail est sur la branche
> `ccr-51996444-rgmjn4` du dépôt `Bouelon/OPENPARTS` (aucune pull request,
> rien de fusionné dans `main`). Pour la mise en ligne : partir de cette
> branche, ou la fusionner dans `main` d'abord.

## En bref

OpenParts est un catalogue open source de pièces imprimables en 3D (« GitHub
de l'impression 3D »). Une pièce est un dépôt git public, sur n'importe quelle
forge (GitHub, GitLab, Codeberg, Forgejo, Gitea…), qui contient du code
OpenSCAD et un manifeste `piece.yaml`. La plateforme lit les tags, archive la
source, construit la pièce dans un bac à sable (STL, 3MF, vignette), la valide
(maillage, tranchage PrusaSlicer) et la publie sur un site avec visionneuse 3D,
personnalisateur et bouton « Ouvrir dans le trancheur ».

**Principes non négociables** (cahier des charges d'origine) :

- la source paramétrique (OpenSCAD) est la vérité ; STL et 3MF ne sont qu'un
  cache régénérable. **Tout reste paramétrique** (décision confirmée : pas de
  pièces « STL seul ») ;
- chaque build tourne dans un conteneur jetable : sans réseau, racine en
  lecture seule, utilisateur non root, limites CPU, mémoire, durée (120 s) ;
- OpenSCAD uniquement, aucune exécution de Python utilisateur ;
- taille des dépôts et des fichiers produits plafonnée ;
- URL de dépôt validée (https, nom de domaine public, résolution DNS vérifiée
  et imposée : pas de requête vers le réseau interne) ;
- aucun secret dans le dépôt : tout passe par les variables d'environnement,
  avec `.env.example` ;
- pas de forge git maison, pas de commentaires ni de likes, pas de paiement,
  pas de CadQuery/build123d ;
- licence de la plateforme : AGPL-3.0.

## Démarrer

```sh
make install       # environnement Python (uv)
make web-install   # dépendances du site (npm ci)
make up            # toute la pile Docker ; crée .env avec des secrets aléatoires
make e2e           # pile + 3 pièces d'exemple, de l'URL aux fichiers
make web-e2e       # Playwright (après make e2e)
make check         # tout ce que vérifie la CI : ruff, mypy, pytest, site
make help          # toutes les cibles
```

Site : <http://localhost:8080> · API : <http://localhost:8080/api/docs>.

Documentation : [README.md](README.md) (usage), [docs/architecture.md](docs/architecture.md)
(fonctionnement, sécurité, données), [docs/contributing.md](docs/contributing.md)
(règles, tests, migrations), [docs/roadmap.md](docs/roadmap.md) (idées hors
périmètre), [DESIGN.md](DESIGN.md) (interface), [spec/README.md](spec/README.md)
(manifeste), [THIRD_PARTY.md](THIRD_PARTY.md) (logiciels tiers).

## Pile technique

| Rôle | Brique |
|---|---|
| API | Python 3.13, FastAPI, SQLAlchemy 2 async, Alembic, Pydantic v2 |
| Données | PostgreSQL 18, Valkey 9 (file Dramatiq, limite de débit), Meilisearch 1.57 |
| Stockage | S3 : Garage en local, Cloudflare R2 prévu en production |
| Build | OpenSCAD 2026.11 (Manifold), trimesh, PrusaSlicer 2.9, conteneurs jetables via `runner` + `socket-proxy` |
| Site | Angular 22 (standalone, zoneless, rendu serveur), three.js |
| Entrée | Caddy 2.11 (site, `/api`, téléchargements, même origine) |
| Tests | pytest (≈ 724), Vitest (≈ 47), Playwright + axe (≈ 41) |

Services Docker Compose : `api`, `worker`, `scheduler`, `runner`,
`socket-proxy`, `web`, `caddy`, `postgres`, `valkey`, `meilisearch`, `garage`
(+ `garage-init`, `migrate`), images de bac à sable `sandbox-openscad` et
`sandbox-slicer`, et `git-examples` (profil `examples`, développement seulement).

## Fait

### MVP (cahier des charges)

- [x] **Phase 1 — Socle** : monorepo, Docker Compose, modèles et migrations,
      manifeste `piece.yaml` (Pydantic strict, YAML sûr, erreurs en français
      avec numéro de ligne, licences SPDX, JSON Schema).
- [x] **Phase 2 — Indexation et build** : `POST /pieces`, une version par tag
      semver, bac à sable (runner, socket-proxy, conteneurs sans réseau),
      OpenSCAD (STL, 3MF, vignette PNG), validation trimesh + PrusaSlicer,
      journaux et statut des jobs.
- [x] **Phase 3 — API de consultation** : liste, fiche, versions,
      téléchargement par URL signée (`/files/{id}/{nom}`), recherche
      Meilisearch avec facettes.
- [x] **Phase 4 — Site** : Angular SSR, accueil, recherche, fiche, visionneuse
      three.js, « Ouvrir dans le trancheur » (PrusaSlicer, OrcaSlicer, Bambu
      Studio), WCAG 2.2 AA, Caddy en point d'entrée unique.
- [x] **Phase 5.1 — Toutes les forges et mémoire des pièces** : toute forge
      publique (liste de blocage), webhook générique sans secret, vérification
      périodique (`scheduler`), archive de la source de chaque version, état
      du dépôt d'origine et des tags, retrait par l'administration
      (`openparts-admin retirer|republier`).
- [x] **Phase 5.2 — Comptes et forks** : connexion OAuth2 + PKCE (GitHub,
      GitLab, Forgejo, Gitea ; jetons des forges jamais conservés), preuve de
      gestion d'un dépôt (par la forge ou par un tag `openparts-verify-…`),
      relecture, retrait et republication par l'auteur, forks reliés via
      `forked_from`.
- [x] **Phase 5.3 — Limite de débit** par adresse IP (Valkey), adresse du
      visiteur transmise par Caddy et par le rendu serveur.

### Après le MVP

- [x] **Personnalisateur** : variantes construites à la demande par le bac à
      sable (mêmes garanties que la version), cache par empreinte des
      valeurs, plafond de variantes en construction, interface sur la fiche.

## À faire

### 1. Mise en ligne (en cours)

**En ligne depuis le 27 novembre 2026 : <https://openparts.nexiondev.com>**,
sur le VPS OVH qui héberge d'autres sites. nginx-proxy (+ acme-companion)
termine le HTTPS et Caddy reste en HTTP derrière lui :
`CADDY_TRUSTED_PROXIES` = réseau du proxy, `compose.override.yaml` local
(non commité : Caddy sur le réseau du proxy, aucun port publié sur l'hôte,
`VIRTUAL_HOST`/`LETSENCRYPT_HOST`). Docker 28.5 (API ≥ 1.45), builds sous
gVisor (`OPENPARTS_SANDBOX_RUNTIME=runsc`, OpenSCAD et PrusaSlicer vérifiés).
Fait : hébergeur, domaine et DNS, HTTPS et HSTS (par nginx-proxy), `.env` de
production, API non publiée, gVisor. Restent les cases ci-dessous non cochées
qui ne concernent pas ces points (stockage, sauvegardes, alertes, CI, pare-feu,
OAuth, légal, contenu).

Infrastructure :

- [ ] Choisir l'hébergeur et le serveur (Docker requis ; prévoir assez de
      CPU et de mémoire pour les builds : 1 CPU et 1 Go par build par défaut).
- [ ] Nom de domaine, DNS.
- [ ] **Caddy en https** : aujourd'hui `infra/caddy/Caddyfile` écoute sur `:80`
      avec `auto_https off` (local). En production : bloc `{$SITE_DOMAIN}`
      avec certificat automatique, ports 80/443 publiés (aujourd'hui seul
      `127.0.0.1:${HTTP_PORT}` est publié), HSTS. Vérifier que Caddy écrase
      toujours `X-Forwarded-For` (pas de `trusted_proxies`, sauf CDN devant).
- [ ] `.env` de production : `OPENPARTS_ENVIRONMENT=production` (refuse les
      hôtes git « insecure »), `SITE_URL=https://…`, `NG_ALLOWED_HOSTS=<domaine>`,
      secrets générés (`make env`), `OPENPARTS_SECRET_KEY`.
- [ ] Ne pas publier l'API directe (`API_PORT`, 127.0.0.1:8000) en production,
      ni le profil `examples`.
- [ ] Stockage : Cloudflare R2 (bucket, clés, `OPENPARTS_S3_*`), ou garder
      Garage avec sauvegarde. Les URL signées doivent rester joignables par les
      navigateurs (`OPENPARTS_S3_PUBLIC_ENDPOINT_URL`) ; si R2, les téléchargements
      ne passent plus par Caddy (vérifier CORS pour la visionneuse 3D).
- [ ] **gVisor** pour les builds : installer `runsc` sur l'hôte et régler
      `OPENPARTS_SANDBOX_RUNTIME=runsc` (fortement recommandé : les builds
      exécutent du code d'inconnus).
- [ ] Sauvegardes PostgreSQL (dump quotidien chiffré, hors serveur) et du
      stockage objet si Garage ; tester une restauration.
- [ ] Journaux et alertes (au minimum : `/api/health` surveillé de
      l'extérieur, espace disque, file de jobs).
- [ ] Déploiement automatique depuis la CI (`.github/workflows/ci.yml` fait
      déjà lint, types, tests, build du site, pile Compose + e2e).
- [ ] Mises à jour de sécurité de l'hôte, pare-feu (80/443 seulement).

Comptes et services externes :

- [x] Connexion par Codeberg (application OAuth de l'organisation `openparts`),
      active depuis le 27 novembre 2026.
- [ ] Autres forges (GitHub, GitLab…) : application OAuth, adresse de retour
      `https://<domaine>/api/auth/callback/<id>`, puis `OPENPARTS_OAUTH_PROVIDERS`
      (voir README, « Activer la connexion »).
- [ ] Demander à Prusa l'approbation du domaine pour `prusaslicer://`
      (sinon le bouton propose le téléchargement).

Légal (France, comptes stockés) :

- [x] Mentions légales (`/mentions-legales`).
- [x] Politique de confidentialité (RGPD, `/confidentialite`) : comptes (login, nom, avatar,
      profil de la forge), sessions, adresses IP (limite de débit, journaux),
      durées de conservation.
- [x] Conditions d'utilisation (`/conditions`).
- [x] Contact et procédure de retrait (demandes légales) ; l'outil existe
      (`openparts-admin retirer`).

Contenu et sécurité du site :

- [x] Premier catalogue de vraies pièces : 13 pièces dans l'organisation
      Codeberg [`openparts`](https://codeberg.org/openparts) (un dépôt par
      pièce, les 3 exemples et 10 pièces CC0), toutes construites et validées
      en production le 27 novembre 2026. Sources de travail : `~/openparts-catalogue`
      sur le serveur.
- [x] Récolte de pièces libres d'autres auteurs (OpenSCAD, licence libre
      explicite, crédit + licence d'origine + `forked_from`) : 192 pièces,
      87 sur Codeberg `openparts` (plafond de 100 dépôts par organisation
      atteint) et 105 sur notre Forgejo [git.nexiondev.com/openparts](https://git.nexiondev.com/openparts)
      (`~/forgejo` sur le serveur, inscriptions fermées, sauvegardé chaque
      nuit). Catalogue à 205 pièces, toutes construites, le 29 novembre 2026 ;
      36 n'ont pas le badge « validée » parce que leur maillage n'est pas
      étanche (elles se tranchent quand même, sauf `puzzle`, qui dépasse le
      délai de 120 s).
      L'API limite les soumissions à 30 par heure : un gros lot se soumet
      en plusieurs heures. Toutes ont un nom et une description en anglais
      (version 1.0.1, 30 novembre 2026). Licence corrigée sur 32 pièces : la
      détection prenait des GPL pour des AGPL ou des LGPL (le texte de la
      GPLv3 cite l'AGPL, celui de la GPLv2 cite la LGPL).
- [ ] Lot 7 : 220 pièces de plus (dont 54 pour drones, FPV et
      radiocommande), toutes construites et vérifiées, en cours de
      publication sur git.nexiondev.com depuis le 30 novembre 2026 (environ
      8 h au rythme de 30 par heure).
- [ ] Prévenir les auteurs des pièces reprises : 172 messages, un par dépôt
      source. Les 8 de Codeberg sont envoyés (29 novembre 2026) ; GitHub (152)
      et GitLab (12) attendent un compte et un jeton.
- [x] Mesure de fréquentation sans traceur : rapport GoAccess nocturne tiré
      des journaux de nginx-proxy, adresses IP tronquées, robots écartés,
      journaux gardés 13 mois (page de confidentialité). Rapport privé sur
      stats.nexiondev.com ; détails dans `~/ops/README.md` sur le serveur.
- [x] Recommandations d'impression attribuées : champ `recommended_by`
      (author | maintainer) ; absent, une copie (`forked_from`) vaut
      maintainer et la fiche affiche « suggérés (non testés par l'auteur) ».
      Demandé par un auteur repris (2 décembre 2026).
- [x] Image fournie par l'auteur pour la vignette : champ `image` du
      manifeste (PNG, JPEG ou WebP, 5 Mo), fichier de type « image »,
      préféré au rendu (migration 0008). Première utilisation : `piece-store`
      v1.0.2, à la demande de gabrielkrell (2 décembre 2026).
- [ ] Politique de sécurité du contenu (CSP) stricte : demande un nonce par
      requête dans le serveur de rendu Angular.

### 2. Produit (après la mise en ligne)

- [x] **Site en français et en anglais** (i18n intégré d'Angular, anglais sous
      `/en/`, sélecteur de langue, `hreflang`, retour de connexion dans la même
      langue ; voir web/README.md, « Langues »). En ligne le 29 novembre 2026.
- [x] Messages d'erreur de l'API en anglais : l'API traduit le « detail »
      selon Accept-Language, le site envoie la langue de la page
      (`api/src/openparts/api/messages.py`). En ligne. Restent en
      français : les erreurs de validation du manifeste dans le journal des jobs.
- [x] Nom et description des pièces en plusieurs langues : champ facultatif
      `translations` du manifeste (spec/README.md), affiché par le site et
      cherché par Meilisearch. En ligne ; toutes les pièces de la récolte
      sont traduites.

- [x] **Pièces semblables**, en ligne le 1er décembre 2026. À la
      validation, la vignette passe dans un troisième conteneur du bac à
      sable (`infra/sandbox/embed`, DINOv2-small en ONNX, sans réseau) qui
      en tire un vecteur, rangé dans `versions.embedding` (migration 0005) ;
      `GET /pieces/{id}/similar` renvoie les plus proches (cosinus, seuil
      0,6) et la fiche affiche jusqu'à 6 cartes. Les pièces publiées avant
      ont été rattrapées par `openparts-admin similarite --limite N`
      (relance leur validation, ~35 s chacune : lancer par petits lots
      quand la file est vide). Une copie donne 1,00, une variante du même
      dépôt 0,85 à 0,96. Test Playwright ajouté dans `e2e/fiche.spec.ts`,
      pas encore lancé (`make e2e` redémarre la pile de production).
- [x] **Page « Comment ça marche »** (`/comment-ca-marche`, 1er décembre
      2026) : pourquoi OpenParts (problème, solution, comparaison avec
      Thingiverse, Printables, MakerWorld…, pourquoi participer), principe, fiche d'une pièce, origine des pièces (récolte,
      retrait sur demande), publier sa pièce (manifeste, tag, `POST
      /pieces`), réclamer une pièce, autres façons d'aider. Liens dans
      l'en-tête, le pied de page et l'accueil vide. Test Playwright
      `e2e/guide.spec.ts` pas encore lancé. Le lien « Code source de la
      plateforme » du pied de page mène au dépôt GitHub privé (404 pour
      les visiteurs).
- [x] **Retours d'une revue externe (1er décembre 2026)** : `robots.txt` et
      `sitemap.xml` (servis par l'API, routés par Caddy, fiches en fr/en avec
      hreflang) ; auteur, licence et source exacte (dépôt, tag, commit,
      paramètres) inscrits dans chaque 3MF (`export-3mf/meta-data-…`) ;
      avertissement « valeurs non essayées par l'auteur » dans le
      personnalisateur. Reste à décider : nom et domaine propres, champ
      « compatibilité produit » (marque, modèle, référence d'origine) pour
      les pièces de réparation, bornes estimées signalées paramètre par
      paramètre (champ de manifeste + republication des pièces récoltées).
- [x] **Compteur de téléchargements** (2 décembre 2026) : l'aperçu 3D charge
      le même STL que le lien de téléchargement, les journaux ne distinguent
      donc pas les deux. Le site signale lui-même les clics « Télécharger » et
      « Ouvrir dans le trancheur » (`POST /files/{id}/clicks`, `sendBeacon`) ;
      table `click_counts` (total par fichier, jour et geste, sans IP ni
      cookie ; migration 0006). Lecture : `openparts-admin telechargements
      --jours 7`. Page de confidentialité mise à jour. Les totaux ne sont pas
      affichés publiquement (un script pourrait les gonfler).
- [x] **Recherches comptées** (2 décembre 2026) : chaque recherche (page 1,
      texte non vide) ajoute 1 au total du jour de son texte normalisé, avec
      le nombre de résultats (table `search_counts`, migration 0007, sans IP).
      Le planificateur efface les lignes de plus de 13 mois. Lecture :
      `openparts-admin recherches --jours 30 [--sans-resultat]` — les
      recherches sans résultat guident la veille et la récolte de pièces.
      Page de confidentialité mise à jour.
- [ ] **Second moteur de CAO : SolidCraft** (piste privilégiée pour la
      modélisation à la souris, à la place d'un éditeur maison). Voir
      « Piste SolidCraft » plus bas. Commencer par l'essai décrit, après la
      mise en ligne.
- [ ] Éditeur « dessiner et tirer » maison (esprit SketchUp) qui écrirait
      de l'OpenSCAD : solution de repli si SolidCraft ne convient pas.
- [ ] Aperçu instantané dans le navigateur (OpenSCAD WebAssembly) en
      complément du personnalisateur — **uniquement avec le binaire officiel
      d'OpenSCAD, épinglé par son empreinte** (les paquets npm existants sont
      des reconditionnements de tiers ; `files.openscad.org` n'était pas
      joignable depuis l'environnement de développement).
- [ ] Lien de partage d'une variante ; ménage des variantes peu demandées.
- [ ] Profils d'imprimante (temps et filament par machine et matière).
- [ ] Comptes multi-forges (relier plusieurs identités à un compte).
- [ ] Copie de secours chez Software Heritage.
- [ ] Impression directe (OctoPrint, PrusaLink… ; demande un agent local).
- [ ] Dépôts en sous-chemin ou en sous-groupe GitLab.

Liste complète et explications : [docs/roadmap.md](docs/roadmap.md).

### Piste SolidCraft

[SolidCraft](https://github.com/tangency-labs/solidcraft) (Tangency Labs) est un
logiciel de CAO 3D **paramétrique** libre (MIT ou Apache-2.0), en Rust :
esquisses avec contraintes et cotes, extrusion, révolution, congés, coque,
perçages, filetages, sur un historique ; paramètres nommés avec unités et
expressions ; application de bureau, **application dans le navigateur**,
**ligne de commande sans interface** (`solidcraft-cli run`, scripts JSON des
mêmes commandes que l'interface) et serveur MCP ; export STL, 3MF, STEP.
Jeune (« utilisable pour des pièces simples », 75 pièces de référence sur 76
conformes), versions quotidiennes, noyau géométrique en migration.

Intérêt : un **second moteur** à côté d'OpenSCAD, pour ceux qui dessinent
plutôt que de coder (esprit SketchUp), sans renoncer aux principes :

- **tout paramétrique** : la source publiée serait le fichier de conception
  SolidCraft (`.sc`, historique et paramètres), jamais un STL seul ;
- **bac à sable** : build par la ligne de commande dans le même conteneur
  jetable sans réseau ; un fichier de conception est une donnée ; les
  extensions (plugins WebAssembly) ne s'exécutent qu'avec une approbation
  explicite, à laisser désactivées ;
- **personnalisateur** : les paramètres SolidCraft deviendraient les champs
  du formulaire, comme ceux d'OpenSCAD.

À vérifier avant de s'engager :

1. **Format qui évolue vite** : une version ancienne refuse un fichier
   enregistré par une plus récente (format 35 en 0.22.0). Il faudrait figer
   la version de SolidCraft par image de build, et que le manifeste déclare
   la version attendue (par exemple `engine: solidcraft@0.22`).
2. Le fichier `.sc` est-il du **texte lisible dans git** ou un conteneur
   binaire (le dossier `plugins/` réservé dans un « design container » laisse
   penser à une archive) ?
3. La ligne de commande permet-elle de **changer un paramètre avant
   l'export** (indispensable au personnalisateur) ?
4. **Licence de la marque** (`LICENSE-BRAND`) : l'interface, les icônes, les
   thèmes, le nom et le logo demandent l'accord écrit des auteurs hors de
   SolidCraft. Un lien « Modifier dans SolidCraft » est possible ; reprendre
   leur interface dans le site ne l'est pas sans accord.
5. **Stabilité géométrique** entre versions (migration du noyau de truck vers
   SMLib en cours).

Essai proposé (un à deux jours, après la mise en ligne) : construire
`solidcraft-cli` dans une image Docker épinglée, exporter une pièce d'exemple
en 3MF en changeant un paramètre, regarder le format `.sc`, mesurer la durée
et le comportement dans le bac à sable (sans réseau, racine en lecture
seule, utilisateur non root). Décider ensuite de l'intégration (champ
`engine` du manifeste, image `sandbox-solidcraft`, tâche du runner).

Documentation lue le 19 novembre 2026 : README, `ROADMAP.md`,
`docs/scripts.md`, `docs/architecture.md`, `LICENSE-BRAND` du dépôt.

### 3. Technique

- [ ] Test de bout en bout de la connexion OAuth avec une forge simulée dans
      Docker Compose (aujourd'hui : testée au niveau de l'API et des composants).
- [ ] Un test Python a échoué une fois sans pouvoir être reproduit
      (8 relances complètes vertes) : à identifier s'il revient.

## Points d'attention

- **Variables ajoutées au fil des phases** : un `.env` créé avant une phase
  ne les a pas. Comparer avec `.env.example` (notamment
  `OPENPARTS_ALLOWED_GIT_HOSTS=*`, `OPENPARTS_SECRET_KEY`,
  `OPENPARTS_OAUTH_PROVIDERS`, `OPENPARTS_RATE_LIMIT_*`,
  `OPENPARTS_VARIANT_QUEUE_LIMIT`).
- **Adresse des visiteurs** : Angular retire les en-têtes `X-Forwarded-*`
  non déclarés ; le service `web` a `NG_TRUST_PROXY_HEADERS=x-forwarded-for`.
  L'API ne croit `X-Forwarded-For` que depuis `OPENPARTS_TRUSTED_PROXIES`
  (réseaux privés par défaut). Avec un CDN devant Caddy : ajouter ses
  adresses et le configurer pour transmettre l'adresse du client.
- **Limites du tranchage** : 1 CPU, 1 Go et 120 s comme les builds. Une très
  grosse pièce (bac de 200 × 200 × 100 mm à 100 cases) dépasse la mémoire et
  sa validation échoue : la signaler aux auteurs, ou relever ces limites
  pour le seul tranchage.
- **Migrations** : appliquées par le service `migrate` au démarrage
  (`alembic upgrade head`). Le test `test_migrations.py` vérifie qu'elles
  correspondent exactement aux modèles.
- **Contrat de l'API** : après une modification, `make openapi` régénère
  `spec/openapi.json` et les types du site (un test échoue sinon).
- **Environnement de développement d'origine** (sans objet sur un vrai
  serveur) : le développement s'est fait dans un conteneur cloud avec un proxy
  TLS ; un `compose.override.yaml` local (non commité) injectait son
  certificat dans les builds, et `dockerd` devait être lancé à la main.
  Les tests de base de données utilisaient `OPENPARTS_TEST_DATABASE_URL`
  (sinon testcontainers lance un PostgreSQL jetable).

## Façon de travailler

- Une étape à la fois : tests verts, commit, résumé, validation avant la
  suite.
- Commits petits et explicites, en français, au présent.
- Pas de fonctionnalité sans test ; typage strict (mypy, TypeScript strict) ;
  ruff et ESLint ; README et docs à jour.
- Messages destinés aux utilisateurs en français.
- Si une brique de la pile pose problème : l'expliquer et proposer une
  alternative avant de changer.
