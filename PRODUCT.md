# Product

<!-- impeccable:product-schema 1 -->

## Platform

web

## Users

Makers qui possèdent une imprimante 3D (FDM surtout) et cherchent une pièce fiable
à imprimer : un support, une cale, une boîte, une pièce de rechange. Ils arrivent
avec un besoin concret (« crochet mural en PETG »), comparent quelques pièces,
vérifient qu'elles s'impriment bien, puis téléchargent le fichier ou l'ouvrent
dans leur trancheur. Une partie d'entre eux adaptera la pièce en modifiant ses
paramètres.

Public secondaire : les auteurs OpenSCAD qui publient leurs pièces depuis un dépôt
git (versions, forks). Il n'est pas servi en premier.

## Product Purpose

Catalogue open source de pièces imprimables en 3D, pensé comme un « GitHub de
l'impression 3D ». Chaque pièce est du code OpenSCAD versionné dans un dépôt git
public ; la plateforme l'indexe, la construit dans un bac à sable, la valide
(étanchéité, dimensions, tranchage) et rend les fichiers téléchargeables.
Succès : un maker trouve en moins d'une minute une pièce dont il sait qu'elle
s'imprime, avec les bons réglages, et l'imprime.

## Positioning

La source paramétrique est la vérité : les STL et 3MF ne sont qu'un cache
régénérable. Chaque version vient d'un tag git, est construite et validée
automatiquement (maillage étanche, dimensions, temps et filament estimés) avant
d'être proposée. Les sites de modèles 3D habituels distribuent des fichiers figés
déposés à la main, sans vérification.

## Operating Context

- Le maker consulte souvent sur téléphone, près de l'imprimante ou en cherchant
  une idée, et télécharge ou ouvre le fichier sur l'ordinateur relié au trancheur.
- Outils autour : trancheurs (PrusaSlicer, OrcaSlicer, Bambu Studio, Cura),
  imprimantes FDM, filaments (PLA, PETG, ASA, TPU…).
- Formats : STL, 3MF (préféré par les trancheurs), vignette PNG.
- Vocabulaire : pièce, version (tag), paramètres, matière, remplissage, hauteur de
  couche, supports, tolérance, licence SPDX, fork.

## Capabilities and Constraints

- API existante (FastAPI) : liste paginée, recherche plein texte avec filtres
  (tags, licence, matière, licence libre, validée) et facettes, fiche pièce,
  versions, téléchargement par lien stable (`/files/{id}/{nom}`), jobs.
- Données par pièce : nom, description, licence (libre ou non commerciale),
  auteurs, tags, matières, paramètres (nombre, entier, booléen, texte, choix),
  réglages d'impression, tolérance, dimensions, étanchéité, temps d'impression et
  filament estimés (profil générique PLA), versions, vignette PNG, STL, 3MF.
- Bouton « Ouvrir dans le trancheur » : liens d'application
  (`prusaslicer://`, `orcaslicer://`, `bambustudio://`) ; PrusaSlicer n'accepte
  que les sites approuvés par Prusa : à expliquer, avec le téléchargement en repli.
- Stack imposée : Angular (composants autonomes, SSR), three.js pour la
  visionneuse, Playwright pour les tests, TypeScript strict, ESLint.
- Interface en français.
- Hors périmètre du MVP : comptes (phase 5), commentaires, likes, paiement,
  personnalisateur de paramètres dans le navigateur.
- Le nom « OpenParts » est provisoire.

## Brand Commitments

Aucune identité visuelle existante. Nom provisoire : OpenParts. Ton : clair,
factuel, en français, sans jargon marketing.

Préférence confirmée (phase 4) : le standard de la catégorie, exécuté avec soin,
sans parti pris d'univers. Niveau de finition visé : MakerWorld et Thingiverse
pour le catalogue et les fiches, GitHub pour les versions et la lisibilité de la
source.

## Evidence on Hand

- Trois pièces d'exemple réelles (`examples/`) : cale de porte (2 versions),
  crochet mural, boîte paramétrique, avec vignettes et validations produites par
  la plateforme.
- Aucun utilisateur, témoignage, statistique d'usage ni partenariat : ne rien
  inventer de tel.

## Product Principles

1. Chercher d'abord : l'accueil sert la recherche, pas la promotion.
2. Prouver plutôt qu'affirmer : chaque pièce montre ce que la validation a mesuré
   (étanche, dimensions, temps, filament) et ce qui n'a pas pu l'être.
3. La source avant le fichier : versions, paramètres et dépôt git sont visibles,
   le fichier téléchargé n'en est qu'un produit.
4. Honnête sur les licences : libre ou non commerciale, dit clairement.
5. Utile sur téléphone autant que sur ordinateur.

## Accessibility & Inclusion

WCAG 2.2 niveau AA : contrastes, navigation au clavier, lecteurs d'écran, zoom à
200 %, cibles tactiles, mouvement réduit respecté. Vérification automatique avec
axe dans les tests Playwright.
