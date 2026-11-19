# Feuille de route

## Phases du MVP

1. **Socle** : Docker Compose, modèles et migrations, manifeste. *Terminée.*
2. **Indexation et build** : `POST /pieces`, clonage, une version par tag,
   build OpenSCAD (STL, 3MF, vignette PNG) dans un conteneur jetable,
   validation trimesh puis PrusaSlicer, statut et journaux des jobs.
   *Terminée.*
3. **API de consultation** : liste paginée, fiche, versions, téléchargement
   par URL signée, recherche Meilisearch (texte et filtres). *Terminée.*
4. **Frontend** : Angular avec rendu serveur, visionneuse three.js, mise en
   page mobile d'abord, « Ouvrir dans le trancheur ». *Terminée.*
5. **Forges, comptes et webhooks**, en deux étapes :
   1. *Toutes les forges et mémoire des pièces* : toute forge publique en
      https (GitHub, GitLab, Codeberg, Forgejo et Gitea auto-hébergés…),
      webhook générique et vérification périodique des tags, archive de la
      source de chaque version, état du dépôt d'origine et des tags sur la
      fiche, retrait d'une pièce par l'administrateur. *Terminée.*
   2. *Comptes et forks* : connexion OAuth (GitHub, GitLab, Forgejo, Gitea,
      déclarés par l'administrateur), preuve de gestion d'un dépôt par la
      forge ou par un tag (toute forge), relecture, retrait et republication
      par l'auteur, relation de fork sur la fiche. *Terminée.*
   3. *Limite de débit* par adresse IP devant l'API, adresse du visiteur
      transmise par Caddy et par le rendu serveur. *Terminée.*

## Après le MVP

1. **Personnalisateur** : régler les paramètres d'une pièce sur sa fiche ;
   la variante est construite par la plateforme, validée, puis proposée au
   téléchargement et au trancheur. *Terminé.*

## Hors périmètre du MVP

Idées notées pour plus tard. Elles ne sont **pas** codées dans le MVP.

- **Forge git intégrée** : héberger les dépôts sur la plateforme au lieu de
  pointer vers la forge de chaque auteur (GitHub, GitLab, Codeberg, Forgejo…).
- **Interactions sociales** : commentaires, likes, favoris, suivi d'auteurs.
- **Paiement** : pièces payantes, dons, rémunération des auteurs.
- **Autres moteurs CAO** : CadQuery et build123d. Ils exécutent du Python
  utilisateur et demandent un bac à sable plus strict qu'OpenSCAD.
- **SolidCraft comme second moteur** : CAO paramétrique libre (esquisses,
  extrusions, congés, paramètres), utilisable dans le navigateur, avec une
  ligne de commande pour construire sans interface. Elle permettrait de
  publier des pièces dessinées à la souris, toujours paramétriques. Points à
  vérifier et essai proposé : voir « Piste SolidCraft » dans
  [ETAT.md](../ETAT.md).
- **Aperçu instantané dans le navigateur** : en complément du personnalisateur
  (variantes construites par la plateforme, déjà en place), voir le résultat
  à chaque réglage avec OpenSCAD compilé en WebAssembly. À faire avec le
  binaire officiel d'OpenSCAD, épinglé par son empreinte (les paquets npm
  disponibles sont des reconditionnements de tiers).
- **Lien de partage d'une variante** (valeurs dans l'adresse de la fiche).
- **Ménage des variantes** : supprimer les variantes peu demandées après un
  délai (aujourd'hui, elles restent en cache).
- **Reconstruction à la demande** : relancer un build ou une validation sans
  réindexer (aujourd'hui : `POST /pieces` réindexe ; une version existante
  n'est pas reconstruite).
- **Dépôts GitLab en sous-groupes** (`gitlab.com/groupe/sous-groupe/dépôt`) :
  le MVP n'accepte que `/propriétaire/dépôt`.
- **Approbation du domaine par Prusa** : le bouton « Ouvrir dans le
  trancheur » existe (phase 4), mais PrusaSlicer n'ouvre les liens que des
  sites approuvés après revue de sécurité : demande à faire une fois le
  domaine public choisi.
- **Politique de sécurité du contenu (CSP) stricte** : Angular ne propose pas
  de CSP automatique avec le rendu serveur ; il faudrait un nonce par requête
  dans le serveur de rendu. Les autres en-têtes de sécurité sont posés par
  Caddy.
- **Lien vers le commit et notes de version** sur la fiche, à la manière de
  GitHub (dépend du format d'URL de chaque forge).
- **Impression directe** : envoi à l'imprimante de l'utilisateur, sans
  manipuler de fichier. Pistes :
  - imprimantes en réseau local (OctoPrint, Moonraker/Klipper, PrusaLink) :
    le navigateur ne peut pas joindre le réseau local depuis un site https
    (contenu mixte, protections « Private Network Access ») ; il faudrait un
    petit agent installé chez l'utilisateur, ou le trancheur comme relais ;
  - services en ligne des fabricants (Prusa Connect, Bambu, OctoEverywhere) :
    comptes à relier, API souvent fermées ou soumises à accord ;
  - le G-code dépend de l'imprimante : il faut trancher avec le profil de
    l'utilisateur (côté serveur, ou dans son trancheur) ;
  - sécurité : confirmation explicite avant toute impression, jamais
    d'impression déclenchée sans l'utilisateur devant la machine.
- **Comptes multi-forges** : relier plusieurs identités (GitHub et Codeberg,
  par exemple) à un même compte. Aujourd'hui, chaque forge donne un compte.
- **Test de bout en bout de la connexion** avec une forge simulée dans
  Docker Compose (aujourd'hui, la connexion est testée au niveau de l'API avec
  une forge simulée, et l'interface au niveau des composants).
- **Deuxième mémoire chez Software Heritage** : demander l'archivage de
  chaque dépôt soumis à [Software Heritage](https://www.softwareheritage.org/)
  (« Save code now »), l'archive mondiale du code source, pour une copie
  indépendante d'OpenParts.
- **Dépôts sous un sous-chemin** (`https://exemple.org/git/propriétaire/dépôt`) :
  le MVP exige `/propriétaire/dépôt` à la racine de la forge.
- **Profils d'imprimante** : estimations de temps et de filament par modèle
  d'imprimante et par matière (le MVP utilise un profil générique PLA).
