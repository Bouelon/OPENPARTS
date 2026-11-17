# Pièces d'exemple

Trois pièces qui servent à vérifier toute la chaîne, de l'URL du dépôt aux
fichiers téléchargeables (`make e2e`), et de modèles pour les contributeurs.

| Dossier | Ce qu'elle montre | Licence |
|---|---|---|
| `cale-de-porte` | deux versions (`versions/1.0.0` puis 1.1.0), paramètres booléen et numériques | CC0-1.0 |
| `crochet-mural` | point d'entrée dans un sous-dossier, `include`, paramètres enum et entier | CC-BY-SA-4.0 |
| `boite-parametrique` | deux corps, texte gravé (paramètre texte), jeu d'assemblage | MIT |

En développement, le service Compose `git-examples` (profil `examples`) sert
chaque dossier comme un dépôt git : `http://git-examples:8080/openparts/<dossier>`,
avec un tag `v<version>` par version. Les commits ont une date fixe : les SHA
ne changent pas d'un démarrage à l'autre.

Dans un vrai dépôt, seul le contenu du dossier (sans `versions/`) est à la
racine, et chaque version est un tag git.

Format du manifeste : [spec/README.md](../spec/README.md).
