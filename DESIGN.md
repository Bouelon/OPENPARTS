---
name: OpenParts
description: Catalogue open source de pièces imprimables en 3D, construites et vérifiées à partir de leur code OpenSCAD.
colors:
  bg: "#ffffff"
  bg-subtle: "#f5f7f9"
  surface: "#ffffff"
  surface-sunken: "#eef1f4"
  border: "#d9dee4"
  border-strong: "#b9c1cb"
  text: "#1a1f25"
  text-muted: "#56606c"
  accent: "#1d5bc9"
  accent-hover: "#164aa6"
  accent-soft: "#e6eefc"
  on-accent: "#ffffff"
  success: "#17703f"
  success-soft: "#e3f4ea"
  warning: "#7f5300"
  warning-soft: "#fcf1d6"
  danger: "#b2271b"
  danger-soft: "#fdeceb"
  viewer-bg: "#eef1f4"
  thumb-bg: "#f8f8f8"
  model: "#4a78b8"
  bg-dark: "#0f1318"
  bg-subtle-dark: "#151a20"
  surface-dark: "#171c23"
  surface-sunken-dark: "#1d242c"
  border-dark: "#2b333d"
  border-strong-dark: "#3d4753"
  text-dark: "#e7eaee"
  text-muted-dark: "#9ea8b4"
  accent-dark: "#78a6ff"
  accent-hover-dark: "#9bbcff"
  accent-soft-dark: "#1b2a45"
  on-accent-dark: "#0b1424"
  success-dark: "#5cc98d"
  success-soft-dark: "#15291f"
  warning-dark: "#f0bd52"
  warning-soft-dark: "#2c2312"
  danger-dark: "#ff8278"
  danger-soft-dark: "#331816"
  viewer-bg-dark: "#1b2129"
typography:
  display:
    fontFamily: "system-ui, -apple-system, 'Segoe UI', Roboto, 'Noto Sans', Ubuntu, Cantarell, 'Helvetica Neue', Arial, sans-serif"
    fontSize: "1.75rem"
    fontWeight: 700
    lineHeight: 1.2
    letterSpacing: "-0.01em"
  headline:
    fontFamily: "system-ui, -apple-system, 'Segoe UI', Roboto, 'Noto Sans', Ubuntu, Cantarell, 'Helvetica Neue', Arial, sans-serif"
    fontSize: "1.375rem"
    fontWeight: 650
    lineHeight: 1.2
    letterSpacing: "-0.01em"
  title:
    fontFamily: "system-ui, -apple-system, 'Segoe UI', Roboto, 'Noto Sans', Ubuntu, Cantarell, 'Helvetica Neue', Arial, sans-serif"
    fontSize: "1rem"
    fontWeight: 650
    lineHeight: 1.3
    letterSpacing: "-0.01em"
  lead:
    fontFamily: "system-ui, -apple-system, 'Segoe UI', Roboto, 'Noto Sans', Ubuntu, Cantarell, 'Helvetica Neue', Arial, sans-serif"
    fontSize: "1.125rem"
    fontWeight: 400
    lineHeight: 1.5
  body:
    fontFamily: "system-ui, -apple-system, 'Segoe UI', Roboto, 'Noto Sans', Ubuntu, Cantarell, 'Helvetica Neue', Arial, sans-serif"
    fontSize: "1rem"
    fontWeight: 400
    lineHeight: 1.5
  body-sm:
    fontFamily: "system-ui, -apple-system, 'Segoe UI', Roboto, 'Noto Sans', Ubuntu, Cantarell, 'Helvetica Neue', Arial, sans-serif"
    fontSize: "0.875rem"
    fontWeight: 400
    lineHeight: 1.5
  label:
    fontFamily: "system-ui, -apple-system, 'Segoe UI', Roboto, 'Noto Sans', Ubuntu, Cantarell, 'Helvetica Neue', Arial, sans-serif"
    fontSize: "0.875rem"
    fontWeight: 600
    lineHeight: 1.5
  badge:
    fontFamily: "system-ui, -apple-system, 'Segoe UI', Roboto, 'Noto Sans', Ubuntu, Cantarell, 'Helvetica Neue', Arial, sans-serif"
    fontSize: "0.8125rem"
    fontWeight: 600
    lineHeight: 1.4
  data:
    fontFamily: "system-ui, -apple-system, 'Segoe UI', Roboto, 'Noto Sans', Ubuntu, Cantarell, 'Helvetica Neue', Arial, sans-serif"
    fontSize: "0.875rem"
    fontWeight: 600
    lineHeight: 1.5
    fontFeature: "tnum"
  brand:
    fontFamily: "system-ui, -apple-system, 'Segoe UI', Roboto, 'Noto Sans', Ubuntu, Cantarell, 'Helvetica Neue', Arial, sans-serif"
    fontSize: "1.125rem"
    fontWeight: 750
    lineHeight: 1.5
    letterSpacing: "-0.02em"
  mono:
    fontFamily: "ui-monospace, 'SFMono-Regular', 'Cascadia Mono', 'DejaVu Sans Mono', Menlo, monospace"
    fontSize: "0.92em"
rounded:
  sm: "6px"
  md: "8px"
  pill: "999px"
spacing:
  "1": "0.25rem"
  "2": "0.5rem"
  "3": "0.75rem"
  "4": "1rem"
  "5": "1.5rem"
  "6": "2rem"
  "7": "3rem"
  "8": "4rem"
components:
  button-primary:
    backgroundColor: "{colors.accent}"
    textColor: "{colors.on-accent}"
    typography: "{typography.label}"
    rounded: "{rounded.md}"
    padding: "0 1rem"
    height: "2.75rem"
  button-primary-hover:
    backgroundColor: "{colors.accent-hover}"
    textColor: "{colors.on-accent}"
  button-secondary:
    backgroundColor: "{colors.surface}"
    textColor: "{colors.text}"
    typography: "{typography.label}"
    rounded: "{rounded.md}"
    padding: "0 1rem"
    height: "2.75rem"
  button-secondary-hover:
    backgroundColor: "{colors.surface-sunken}"
    textColor: "{colors.text}"
  input-search:
    backgroundColor: "{colors.surface}"
    textColor: "{colors.text}"
    typography: "{typography.body}"
    rounded: "{rounded.md}"
    height: "2.5rem"
  input-search-large:
    backgroundColor: "{colors.surface}"
    textColor: "{colors.text}"
    typography: "{typography.lead}"
    rounded: "{rounded.md}"
    height: "3.25rem"
  select:
    backgroundColor: "{colors.surface}"
    textColor: "{colors.text}"
    typography: "{typography.body-sm}"
    rounded: "{rounded.sm}"
    padding: "0 0.75rem"
    height: "2.5rem"
  chip:
    backgroundColor: "{colors.surface}"
    textColor: "{colors.text}"
    typography: "{typography.body-sm}"
    rounded: "{rounded.pill}"
    padding: "0 0.75rem"
    height: "2rem"
  chip-hover:
    textColor: "{colors.accent}"
  badge-success:
    backgroundColor: "{colors.success-soft}"
    textColor: "{colors.success}"
    typography: "{typography.badge}"
    rounded: "{rounded.sm}"
    padding: "0.125rem 0.5rem"
  badge-warning:
    backgroundColor: "{colors.warning-soft}"
    textColor: "{colors.warning}"
    typography: "{typography.badge}"
    rounded: "{rounded.sm}"
    padding: "0.125rem 0.5rem"
  badge-danger:
    backgroundColor: "{colors.danger-soft}"
    textColor: "{colors.danger}"
    typography: "{typography.badge}"
    rounded: "{rounded.sm}"
    padding: "0.125rem 0.5rem"
  badge-neutral:
    backgroundColor: "{colors.surface-sunken}"
    textColor: "{colors.text-muted}"
    typography: "{typography.badge}"
    rounded: "{rounded.sm}"
    padding: "0.125rem 0.5rem"
  card:
    backgroundColor: "{colors.surface}"
    textColor: "{colors.text}"
    rounded: "{rounded.md}"
    padding: "0.75rem 0.75rem 1rem"
  card-media:
    backgroundColor: "{colors.thumb-bg}"
    padding: "6%"
  nav-link:
    textColor: "{colors.text-muted}"
    typography: "{typography.label}"
    height: "2.75rem"
  nav-link-active:
    textColor: "{colors.text}"
  pager-link:
    textColor: "{colors.text}"
    rounded: "{rounded.sm}"
    size: "2.75rem"
  pager-link-current:
    backgroundColor: "{colors.accent}"
    textColor: "{colors.on-accent}"
  menu-panel:
    backgroundColor: "{colors.surface}"
    rounded: "{rounded.md}"
    padding: "0.5rem"
    width: "20rem"
  menu-item:
    textColor: "{colors.text}"
    typography: "{typography.label}"
    rounded: "{rounded.sm}"
    padding: "0 0.75rem"
    height: "2.75rem"
  notice:
    backgroundColor: "{colors.bg-subtle}"
    textColor: "{colors.text}"
    rounded: "{rounded.md}"
    padding: "1rem"
  notice-warning:
    backgroundColor: "{colors.warning-soft}"
    textColor: "{colors.warning}"
  empty-state:
    backgroundColor: "{colors.bg-subtle}"
    rounded: "{rounded.md}"
    padding: "2rem 1.5rem"
  viewer-stage:
    backgroundColor: "{colors.viewer-bg}"
    rounded: "{rounded.md}"
  table-head:
    backgroundColor: "{colors.bg-subtle}"
    textColor: "{colors.text-muted}"
    typography: "{typography.label}"
    padding: "0.5rem 0.75rem"
  footer:
    backgroundColor: "{colors.bg-subtle}"
    textColor: "{colors.text-muted}"
    typography: "{typography.body-sm}"
---

# Design System: OpenParts

## Overview

**Creative North Star: "Le catalogue d'atelier"**

OpenParts est le standard de la catégorie (MakerWorld, Thingiverse, GitHub) exécuté sans défaut : un catalogue d'atelier bien tenu, où chaque pièce est posée sur fond blanc, étiquetée, mesurée, et où rien ne parle plus fort que la pièce elle-même. Le système ne cherche pas d'univers propre ; sa personnalité tient à la propreté de l'exécution : une police système, une encre neutre, un seul bleu, des bordures fines au lieu d'ombres, des données alignées en chiffres tabulaires.

La densité est celle d'un outil, pas d'une vitrine. La recherche vient d'abord, la grille de vignettes carrées ensuite, puis la fiche complète : visionneuse 3D, verdict de validation, faits mesurés, paramètres, versions, licence. Les couleurs d'état (vert, ambre, rouge) n'apparaissent que là où elles portent un verdict ; tout le reste est gris ardoise et blanc. Le thème sombre suit la préférence du système et redéfinit chaque jeton, sans changer la structure.

Rejet confirmé : la page d'accueil promotionnelle à grand visuel qui repousse la recherche sous la ligne de flottaison.

**Key Characteristics:**
- Fond blanc, encre neutre ardoise, un seul accent bleu pour actions, liens, sélection et focus.
- Police système unique ; monospace réservée au code, aux versions et aux noms de paramètres ; chiffres tabulaires pour les données.
- Vignettes carrées sur fond gris très clair, la pièce toujours dans le même bleu acier, de la carte à la visionneuse.
- Coins de 8 px, bordures de 1 px, aucune ombre décorative.
- Thèmes clair et sombre complets, pilotés par `prefers-color-scheme`.
- Cibles tactiles de 44 px (2,75rem) pour toute action principale.

## Colors

Une palette d'outil : blanc et gris ardoise pour la structure, un bleu franc pour agir, trois couleurs d'état qui ne servent qu'à dire un verdict.

### Primary
- **Bleu atelier** (`accent`) : seule couleur d'action. Bouton principal, liens, page courante de la pagination, soulignement de la navigation active, marque du logo, anneau de focus, curseur et `accent-color` des cases à cocher. En sombre, il s'éclaircit (`accent-dark`) et le texte posé dessus devient presque noir (`on-accent-dark`).
- **Bleu atelier appuyé** (`accent-hover`) : survol du bouton principal et des liens.
- **Voile bleu** (`accent-soft`) : fond de la sélection de texte et halo de focus du champ de recherche. Jamais un fond de bloc.

### Secondary
- **Bleu acier de la pièce** (`model`) : couleur du modèle dans les vignettes produites par le worker OpenSCAD et dans la visionneuse three.js. Distinct de l'accent pour que la pièce ne se confonde jamais avec une action. Inchangé en thème sombre.

### Tertiary
- **Vert validée** (`success`, sur `success-soft`) : verdict « Validée » et liste des contrôles réussis.
- **Ambre à vérifier** (`warning`, sur `warning-soft`) : verdict « À vérifier », problèmes détectés, avis (dépôt d'origine introuvable, tag déplacé ou supprimé) et erreurs de chargement.
- **Rouge échec** (`danger`, sur `danger-soft`) : réservé à l'échec franc ; défini avec son badge mais pas encore employé dans les écrans livrés.

### Neutral
- **Blanc** (`bg`, `surface`) : fond de page et des surfaces (cartes, champs, boutons secondaires, menus).
- **Gris brume** (`bg-subtle`) : pied de page, en-têtes de tableau, blocs d'avis et états vides.
- **Gris creusé** (`surface-sunken`) : survol des boutons secondaires et des éléments de menu, badge neutre, squelettes de chargement.
- **Gris plateau** (`viewer-bg`) : fond de la scène 3D. **Gris vignette** (`thumb-bg`) : fond des vignettes PNG et de l'affiche de la visionneuse, fixé par le rendu du worker.
- **Filet** (`border`) : bordures de cartes, séparateurs de listes de faits, de versions et de tableaux.
- **Filet appuyé** (`border-strong`) : contour des boutons secondaires, des champs, du sélecteur de tri ; bordure de carte au survol ; barre de défilement.
- **Encre** (`text`) : texte courant et titres. **Encre douce** (`text-muted`) : métadonnées, libellés de faits, compteurs, navigation au repos.

### Named Rules
**The One Blue Rule.** Le bleu d'accent est la seule couleur qui signifie « on peut agir ici » : actions, liens, sélection, focus. Il n'habille jamais un fond, un titre ou une illustration.

**The Verdict Color Rule.** Vert, ambre et rouge ne s'emploient que pour un verdict de validation ou un avis, toujours en texte foncé sur fond doux de la même teinte, toujours accompagnés d'un libellé (et d'une icône quand il y en a une). Une couleur d'état sans sens à porter est une erreur.

**The Steel Part Rule.** La pièce imprimable garde le même bleu acier (`model`) sur fond gris vignette, de la carte de la grille à la visionneuse : le visiteur reconnaît l'objet, pas l'interface.

## Typography

**Display Font:** police système (system-ui, -apple-system, Segoe UI, Roboto, Noto Sans… jusqu'à sans-serif)
**Body Font:** la même police système
**Label/Mono Font:** ui-monospace (SFMono-Regular, Cascadia Mono, DejaVu Sans Mono, Menlo)

**Character:** une seule famille, celle de la plateforme du visiteur, comme sur GitHub : la hiérarchie vient du poids (400, 600, 650, 700) et de la taille, jamais d'une seconde voix. La monospace n'est pas un costume « technique » : elle marque le code, les numéros de version, les noms de paramètres et de fichiers source.

### Hierarchy
- **Display** (700, 1,75rem puis 2,25rem dès 48rem, interligne 1,2, approche -0,01em) : titre de page unique (h1), accueil et fiche pièce.
- **Headline** (650, 1,375rem, 1,2) : titres de section de la fiche (Validation, Paramètres, Versions, Licence) et « Dernières pièces ».
- **Title** (650, 1rem, 1,3) : titre de carte pièce, titre de filtre, h3.
- **Lead** (400, 1,125rem, 1,5, encre douce) : phrase d'introduction de l'accueil, 40rem au plus.
- **Body** (400, 1rem, 1,5) : texte courant, description de pièce limitée à 65ch.
- **Body-sm** (400, 0,875rem, 1,5) : métadonnées, faits, tableaux, fil d'Ariane, pied de page.
- **Label** (600, 0,875rem) : boutons, liens de navigation, légendes de facettes, titres de groupes de filtres.
- **Badge** (600, 0,8125rem, 1,4) : verdicts et licences.
- **Data** (600, 0,875rem, chiffres tabulaires) : valeurs des listes de faits (dimensions, temps, filament).
- **Brand** (750, 1,125rem, -0,02em) : le mot-symbole OpenParts dans la barre supérieure, seul usage de ce poids.

### Named Rules
**The Platform Face Rule.** Une seule famille, la police système ; aucune fonte web. Le contraste vient du poids et de la taille.

**The Tabular Data Rule.** Tout nombre comparé d'une ligne à l'autre (dimensions, durées, masses, compteurs de facettes, volumes) s'affiche en chiffres tabulaires.

**The Code Is Mono Rule.** La monospace (0,92em) marque exclusivement ce qui vient du code : version, nom de paramètre, chemin de fichier, commit.

## Layout

Un conteneur unique de 75rem centré, avec une gouttière de 1rem sur mobile et 2rem dès 48rem. L'espacement suit une échelle en multiples de 4 px (0,25rem à 4rem) : groupes serrés en 0,25–0,5rem, blocs d'une même zone en 1–1,5rem, sections séparées de 3rem, et 4rem avant le pied de page.

Les grilles sont mobiles d'abord. La grille de cartes remplit automatiquement des colonnes d'au moins 14rem (une colonne sur téléphone) avec 1rem d'écart. La recherche passe d'une pile (filtres repliés derrière un bouton) à une barre latérale de 15rem dès 64rem. La fiche pièce passe d'une pile à deux colonnes 7/5 dès 64rem, la visionneuse restant collée sous la barre supérieure. Sous 37,5rem, les boutons d'action de la fiche prennent toute la largeur ; sous 40rem, les tableaux s'empilent ligne par ligne avec leurs libellés ; sous 30rem, le bouton du grand champ de recherche ne garde que son icône.

**The Search First Rule.** La recherche est toujours à portée du premier écran : grand champ en tête de l'accueil et de /recherche, champ compact dans la barre supérieure ailleurs, jamais les deux en même temps.

## Elevation & Depth

Le système est plat. La profondeur vient de trois gris (blanc, brume, creusé) et de filets de 1 px ; une carte se distingue par sa bordure, pas par une ombre. La barre supérieure collante reste presque opaque (fond à 92 %) avec un léger flou pour garder la lisibilité au défilement. Une seule ombre existe, pour ce qui flotte réellement au-dessus de la page.

### Shadow Vocabulary
- **Panneau flottant** (`box-shadow: 0 1px 2px rgb(16 24 40 / 6%), 0 4px 12px rgb(16 24 40 / 8%)` ; en sombre `0 1px 2px rgb(0 0 0 / 30%), 0 6px 16px rgb(0 0 0 / 35%)`) : menu déroulant « Ouvrir dans le trancheur ».
- **Halo de focus du champ** (`box-shadow: 0 0 0 3px` voile bleu) : état focalisé du champ de recherche, avec bordure bleue. C'est un indicateur d'état, pas un relief.

### Named Rules
**The Border Before Shadow Rule.** Au repos, tout est plat et délimité par un filet de 1 px. L'ombre est réservée aux panneaux qui flottent (menus) ; une carte, un bouton ou un bloc n'en portent jamais.

**The Visible Focus Rule.** Tout élément focalisable au clavier montre un contour bleu de 3 px décalé de 2 px ; la carte entière passe en bordure bleue quand son lien a le focus.

## Shapes

Des rectangles doucement arrondis : 8 px (`rounded.md`) pour tout ce qui contient (cartes, champs, boutons, menus, scène 3D, avis, tableaux), 6 px (`rounded.sm`) pour les petits éléments internes (badges, éléments de menu, pagination, sélecteur de tri, squelettes, lien d'évitement). La forme de pilule complète (`rounded.pill`) est réservée aux pastilles de filtre. Les vignettes et la visionneuse sont carrées (rapport 1:1), la pièce posée avec 6 % de marge intérieure. Les bordures font toujours 1 px ; l'état vide se signale par une bordure en tirets.

**The Eight Pixel Rule.** Un conteneur prend 8 px, un élément qu'il contient prend 6 px, une pastille de filtre est une pilule. Aucun autre rayon.

## Components

### Buttons
Une seule famille de formes, sobre et ferme.
- **Shape:** coins doux (8 px), 2,75rem de haut, contour de 1 px.
- **Primary:** fond bleu atelier, texte blanc (presque noir en sombre), libellé 600 à 0,875rem, marge latérale 1rem, icône de 18 px à gauche séparée de 0,5rem. Une seule action principale par zone : Rechercher, Télécharger le 3MF.
- **Hover / Focus:** le fond passe au bleu appuyé en 150 ms (courbe ease-out exponentielle) ; focus par contour bleu de 3 px.
- **Secondary:** fond blanc, contour filet appuyé, texte encre ; au survol, fond gris creusé. Sert aux actions d'accompagnement (Ouvrir dans le trancheur, Recentrer, Filtres, Effacer les filtres).
- **Disabled:** opacité 0,55, curseur interdit.

### Chips
- **Style:** pilule de 2rem de haut, fond blanc, filet de 1 px, texte 0,875rem, compteur en encre douce et chiffres tabulaires.
- **State:** au survol, bordure et texte passent au bleu. Filtres rapides de l'accueil et filtres actifs de la recherche (avec icône de fermeture de 14 px).

### Badges
- **Style:** rectangle à coins de 6 px, 0,8125rem en 600, fond doux et texte foncé de la même teinte.
- **Verdicts:** « Validée » (vert, coche), « À vérifier » (ambre, triangle), « Non validée » (neutre, sans icône). Le badge neutre sert aussi à la licence et à « Dernière ».
- **État du tag:** « Tag déplacé » et « Tag supprimé » en ambre, dans l'historique des versions ; l'explication complète suit l'étiquette, masquée à l'écran et lue par les lecteurs d'écran. Rien n'est affiché pour un tag présent.

### Cards / Containers
- **Corner Style:** 8 px, contenu rogné.
- **Background:** blanc ; zone média carrée sur gris vignette, image en `contain` avec 6 % de marge.
- **Shadow Strategy:** aucune (voir Elevation & Depth).
- **Border:** filet de 1 px ; filet appuyé au survol ; bleu quand le lien a le focus.
- **Internal Padding:** 0,75rem sur les côtés et en haut, 1rem en bas ; titre, ligne version · matières en monospace et encre douce, puis faits (badge, temps, filament) avec icônes de 15 px.
- **Behavior:** toute la carte est cliquable par extension du lien du titre, qui reste le seul élément focalisable.

### Inputs / Fields
- **Style:** fond blanc, contour filet appuyé, coins de 8 px ; icône loupe en encre douce à gauche ; bouton principal intégré à droite. Compact : 2,5rem. Grand : 3,25rem et texte 1,125rem.
- **Focus:** bordure bleue et halo de 3 px en voile bleu ; le champ lui-même n'a pas de contour propre.
- **Select:** même contour, coins de 6 px, 2,5rem de haut. Cases à cocher natives de 18 px teintées par `accent-color`.

### Navigation
- **Barre supérieure:** collante, fond blanc à 92 % avec léger flou, filet inférieur ; mot-symbole OpenParts avec cube bleu de 24 px ; lien Catalogue en label encre douce, encre au survol, souligné bleu de 2 px décalé quand il est actif. Champ compact de 22rem aligné à droite dès 48rem, en pleine largeur dessous ; masqué sur l'accueil et sur /recherche.
- **Fil d'Ariane:** body-sm encre douce, séparateur « / ».
- **Pagination:** cases de 44 px à coins de 6 px, page courante en fond bleu.
- **Pied de page:** fond brume, filet supérieur, texte body-sm encre douce.
- **Lien d'évitement:** pastille bleue qui apparaît au focus en haut à gauche.

### Fiche de faits (Signature)
La liste de faits mesurés est la preuve du produit : grille deux colonnes (libellé en encre douce d'au moins 9rem, valeur en 600 à chiffres tabulaires), lignes séparées par des filets, sans fond ni cadre. Elle porte dimensions, temps et filament estimés, matières et réglages conseillés.

### Visionneuse 3D (Signature)
Scène carrée à coins de 8 px et filet, fond gris plateau, pièce en bleu acier sur une grille de plateau tracée avec les deux gris de filet. Une affiche (la vignette PNG) occupe la scène jusqu'au chargement puis s'efface en 250 ms. Légende d'usage en body-sm et bouton secondaire Recentrer sous la scène.

### Personnalisateur
Sous la table des paramètres, intertitre « Personnaliser cette pièce » séparé par un filet. Deux colonnes dès 56rem : formulaire à gauche, résultat à droite ; empilés sur téléphone. Un champ par paramètre : nom en monospace et 600, aide en encre douce, erreur en rouge 600 sous le champ (bordure rouge, `aria-invalid`). Nombre avec bornes : curseur et saisie de 7rem côte à côte (le curseur est un raccourci visuel, hors tabulation : la saisie porte le libellé). Booléen : case de 20 px et libellé sur une ligne. Choix : liste déroulante. Actions : bouton principal « Générer cette variante », secondaire « Valeurs par défaut ». Résultat : cadre pointillé d'explication avant la première demande ; avis d'attente (horloge) pendant la construction ; puis visionneuse, verdict, fiche de faits et 3MF avec le menu du trancheur, comme en tête de fiche.

### Mémoire des pièces
- **Dépôt introuvable:** avis ambre en tête de fiche, une phrase qui rassure (la pièce reste imprimable et téléchargeable) ; le nom du dépôt n'est plus un lien.
- **Source archivée:** lien texte « Télécharger la source de cette version » sous la ligne Source, suivi de la taille et du format en encre douce. Proposé même si le build a échoué.
- **Gestion par l'auteur:** divulgation `<details>` fermée sous l'historique des versions (« Vous êtes l'auteur ? Gérez cette pièce »), résumé en lien bleu de 44 px de haut, ouverte d'office au retour de la forge ou sur une pièce retirée. Elle réunit l'adresse du webhook et les commandes git (monospace sur fond brume, filet et coins de 6 px, sélectionnables d'un clic), les preuves de gestion (bouton principal « Vérifier avec <forge> », puis bouton secondaire pour le tag), et pour un gestionnaire : relecture, puis retrait séparé par un filet, avec raison obligatoire. Chargée par le navigateur seulement : la page servie est la même pour tous.
- **Compte dans l'en-tête:** lien bleu « Se connecter », ou login (avec avatar rond de 24 px) et bouton-lien « Se déconnecter » ; à droite de la recherche dès 48rem. Page /connexion : un bouton par forge, pleine largeur, hôte en encre douce à droite.
- **Dérivées:** section « Dérivées » sur la fiche, liste d'icônes branche, nom en 600 et slug en monospace doux ; « Dérivée de » renvoie à la fiche d'origine si elle est au catalogue.

### Icons
Jeu d'icônes au trait dessinées pour OpenParts : grille 24 × 24, trait 1,75, extrémités et jonctions arrondies, couleur héritée du texte, 18 px par défaut (14–15 px dans les badges et faits, 24–32 px pour la marque et les états vides). Décoratives : toujours doublées d'un libellé.

## Do's and Don'ts

### Do:
- **Do** réserver le bleu d'accent (`accent`) aux actions, liens, sélection et focus, et n'avoir qu'un bouton principal par zone.
- **Do** montrer chaque verdict de validation par un badge doux libellé (Validée, À vérifier, Non validée), jamais par la couleur seule.
- **Do** délimiter cartes, champs et tableaux par un filet de 1 px (`border`) et des coins de 8 px.
- **Do** afficher dimensions, durées, masses et compteurs en chiffres tabulaires.
- **Do** garder la pièce en bleu acier (`model`) sur gris vignette (`thumb-bg`), de la carte à la visionneuse.
- **Do** donner 2,75rem de haut à tout bouton, lien de navigation, élément de menu ou case de pagination.
- **Do** redéfinir pour le thème sombre chaque nouveau jeton de surface, de texte ou d'état (seules les couleurs fixées par le rendu du worker, `model` et `thumb-bg`, n'en ont pas), et respecter `prefers-reduced-motion`.

### Don't:
- **Don't** pousser la recherche sous un grand visuel promotionnel en tête de l'accueil.
- **Don't** poser une ombre sur une carte, un bouton ou un bloc : l'ombre `shadow-raised` est réservée aux panneaux flottants.
- **Don't** employer le vert, l'ambre ou le rouge hors d'un verdict ou d'un avis.
- **Don't** introduire une fonte web ou une seconde famille de texte ; la monospace reste réservée au code.
- **Don't** utiliser un autre rayon que 6 px, 8 px ou la pilule des pastilles.
- **Don't** remplacer une icône au trait par un caractère Unicode ou un emoji.
