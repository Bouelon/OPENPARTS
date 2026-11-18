---
version: 1
slug: "web-src-app"
primary_target: "web/src/app"
related_targets: []
---

# Site OpenParts (web)

Portée : tout le site public (accueil, recherche, fiche pièce, 404). Mode : Operate.
Public : makers qui impriment ; tâche : trouver une pièce qui s'imprime, la vérifier,
la télécharger ou l'ouvrir dans le trancheur. Contraintes : SSR Angular, mobile d'abord,
WCAG 2.2 AA, français, données réelles de l'API uniquement.

## Direction contract

THESIS: le standard de la catégorie (MakerWorld, Thingiverse, GitHub), exécuté sans
défaut : recherche d'abord, grille de vignettes, fiche complète. Refus : la page
d'accueil promotionnelle à grand visuel qui repousse la recherche sous la ligne de flottaison.

OWN-WORLD: fond blanc (gris ardoise très sombre en thème sombre), texte encre
neutre, un seul accent bleu pour actions, liens, sélection et focus ; couleurs d'état
vert (validée), ambre (à vérifier), rouge (échec) seulement là où elles portent un
sens. Police système unique, chiffres tabulaires pour les données. Cartes à vignette
carrée, coins 8 px, bordure fine, aucune ombre décorative.

STORY: le visiteur comprend qu'il peut chercher une pièce imprimable, voit tout de
suite ce que la plateforme a vérifié (étanche, dimensions, temps, filament), et
repart avec le fichier ou le trancheur ouvert.

FIRST VIEWPORT: barre supérieure (logo OpenParts, lien Catalogue, champ de recherche
compact sur grand écran, masqué sur l'accueil et sur /recherche, qui portent déjà
un grand champ : pas de doublon). Accueil : titre court et grand champ de recherche, puis une
rangée de filtres rapides (matières, tags fréquents), puis la grille « Dernières pièces »
dès le premier écran sur ordinateur. Fiche : visionneuse 3D à gauche (pleine largeur
sur mobile), à droite le titre, la licence, le verdict de validation et les boutons
Télécharger et Ouvrir dans le trancheur.

FORM: standard de la catégorie (porte de sortie), choisi par l'utilisateur hors du
tirage, position : hors liste. seed:fbbaad2a6bc98954

FINISH: unreviewed and undocumented is unfinished; this build ends with the finish review, the verdict, DESIGN.md, and every shipping raster carrying its provenance
